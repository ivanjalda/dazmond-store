"""Puesto ESCAPARATE: SEO, catálogo y calidad de las fichas. Solo datos y páginas de ESTA web."""
import collections
import json
import os
import re
from html import unescape

from nucleo import (tit, absoluta, firma, CAT_EN, categoria_en, catalogo, cfg, color_en, es_espanol, escribir, http, leer, limpio, marca, meta_de, motor, pagina,
                    paginas_html, propuesta, r, ruta, sitio, tabla, HOY)

G = "escaparate"


# ------------------------------------------------------------------ 1. SEO aplicado en vivo
def vetar_seo(prod, d, m, vistos):
    """Filtros de calidad para un título/descripción/alt reescrito. Devuelve (entrada_ok | None, motivo)."""
    corto = m["nombre_corto"].lower()
    name = prod["name_en"].strip()
    t = re.sub(r"\.\.+", ".", (d.get("title_en") or "").strip())
    mt = re.sub(r"\.\.+", ".", (d.get("meta_en") or "").strip())
    alt = re.sub(r"\.\.+", ".", (d.get("alt_en") or "").strip())
    if not (t and mt and alt and name):
        return None, "faltan campos"
    if not t.lower().startswith(name.lower()):
        return None, "el título ya no empieza por el nombre actual del producto"
    if corto not in t.lower():
        return None, "el título no lleva la marca"
    if len(t) > 65:
        return None, "título de más de 65 letras"
    resto_t = t[len(name):]
    if es_espanol(resto_t) or es_espanol(mt[len(name):]) or es_espanol(alt[len(name):]):
        return None, "mezcla español en una página en inglés"
    mt = re.sub(r"\$\d[\d,]*(?:\.\d\d)?", lambda x: f"${prod['price']:.2f}", mt)  # el precio de la descripción es siempre el actual
    if not (70 <= len(mt) <= 160):
        return None, "descripción fuera de 70-160 letras"
    if not re.search(r"[.!?]$", mt):
        return None, "la descripción no termina en frase completa"
    if len(alt) > 125 or len(alt) < 8:
        return None, "texto alternativo fuera de 8-125 letras"
    if t.lower() in vistos:
        return None, "título repetido en otra ficha"
    vistos.add(t.lower())
    return {"title": t, "meta": mt, "alt": alt}, ""


@motor("seo_titulos_aplicar", G, "Aplicador de títulos SEO", "Aplica en vivo los títulos, descripciones y textos alternativos que reescribió la Dirección (RIGEL) solo si pasan los filtros de calidad (≤65 letras, 70-160, idioma, marca, precio actual, sin repetidos).",
       "equipo/entrada_rigel/seo_titulos.json + catálogo → data/seo_aplicado.json", ventas=True)
def seo_titulos_aplicar():
    m = marca()
    ent = leer("equipo/entrada_rigel/seo_titulos.json", {}).get("productos", {})
    cat = {p["id"]: p for p in catalogo() if p["page"]}
    ok, motivos, vistos = {}, {}, set()
    for pid in sorted(ent):
        if pid not in cat:
            motivos["el producto ya no está a la venta"] = motivos.get("el producto ya no está a la venta", 0) + 1
            continue
        e, mot = vetar_seo(cat[pid], ent[pid], m, vistos)
        if e:
            ok[pid] = e
        else:
            motivos[mot] = motivos.get(mot, 0) + 1
    escribir("data/seo_aplicado.json", {"actualizado": HOY, "origen": "RIGEL (propuestas) filtrado por el equipo", "aplicados": len(ok), "rechazados": motivos, "productos": ok})
    rech = sum(motivos.values())
    return r(f"{len(ok)} fichas con título/descripción/alt reescritos y verificados en vivo; {rech} rechazadas por calidad.",
             [f"Rechazadas ({v}): {k}" for k, v in sorted(motivos.items(), key=lambda x: -x[1])[:4]],
             {"aplicados": len(ok), "rechazados": motivos, "propuestos": len(ent)},
             tabla(["Motivo de rechazo", "Fichas"], sorted(motivos.items(), key=lambda x: -x[1])))


# ------------------------------------------------------------------ 2. huecos de palabras clave
def _paginas_busqueda():
    textos = []
    for rel in paginas_html():
        if rel.startswith(("shop/", "tienda/", "colecciones/", "collections/", "es/", "regalos/", "gifts/")) or rel == "index.html":
            mt = meta_de(pagina_rel(rel))
            textos.append((mt["title"] + " " + mt["desc"] + " " + rel.replace("-", " ")).lower())
    return textos


def _cubre(pag, gen, col, cat):
    stems = [w[:5] for w in cat.lower().split() if w not in ("and", "y")]
    if not all(s in pag for s in stems):
        return False
    if col and col not in pag and COL_ES.get(col, "@@") not in pag:
        return False
    if gen.startswith("women") and "women" not in pag and "mujer" not in pag:
        return False
    if gen.startswith("men") and not re.search(r"(?<!wo)men|hombre", pag):
        return False
    return True


COL_ES = {"white": "blanc", "black": "negr", "navy": "azul", "red": "roj", "pink": "rosa", "grey": "gris", "gold": "oro"}
def pagina_rel(rel):
    return leer(rel, "", texto=True)


@motor("huecos_palabras_clave", G, "Cazador de palabras clave", "Cruza categoría × color × género de TU catálogo con las páginas de búsqueda que ya existen y lista las búsquedas de EE. UU. sin página propia (ordenadas por cuántos productos las respaldan).",
       "catálogo + títulos de shop/, colecciones/", "semanal", ventas=True)
def huecos_palabras_clave():
    m = marca()
    textos = _paginas_busqueda()
    combos = collections.Counter()
    for p in catalogo():
        gen, cat = categoria_en(p["cat"])
        col = color_en(p["color"])
        combos[(gen, cat, col)] += 1
        combos[(gen, cat, "")] += 1
    filas = []
    for (gen, cat, col), n in combos.items():
        if n < 4 or not cat:
            continue
        kw = " ".join(x for x in (gen, col, cat) if x)
        if not any(_cubre(pg, gen, col, cat) for pg in textos):
            filas.append((kw, n, [f"{kw} {mod}" for mod in m.get("modificadores", [])[:2]], (gen, cat, col)))
    filas.sort(key=lambda x: -x[1])
    md = tabla(["Búsqueda sin página propia", "Productos que la respaldan", "Variantes con intención de compra"], [(a, b, ", ".join(c)) for a, b, c, _ in filas[:40]])
    propuesta("palabras_clave_huecos.md", f"# {m['nombre']} · búsquedas sin página propia ({HOY})\n\n{md}\n\n{firma()}\n")
    return r(f"{len(filas)} búsquedas con ≥4 productos y sin página propia; la mayor: «{filas[0][0]}» ({filas[0][1]} productos)." if filas else "Sin huecos: todas las búsquedas fuertes ya tienen página.",
             [f"Crear página para «{a}» ({b} productos)" for a, b, _, _ in filas[:3]], {"huecos": [{"kw": a, "productos": b, "clave": list(k)} for a, b, _, k in filas[:60]]}, md)


# ------------------------------------------------------------------ 3. borradores de páginas nuevas
@motor("landings_nuevas", G, "Redactor de páginas de búsqueda", "Escribe el borrador completo (título, h1, texto, FAQ y productos reales) de las 5 páginas de búsqueda con más respaldo de catálogo; quedan listas para publicar tras el visto bueno de calidad.",
       "equipo/estado/huecos_palabras_clave + catálogo", "semanal", ventas=True)
def landings_nuevas():
    m = marca()
    huecos = huecos_palabras_clave()["datos"]["huecos"][:5]
    cat = catalogo()
    out, md = [], []
    for h in huecos:
        kw = h["kw"]
        gen, catn, col = h["clave"]
        elegidos = [p for p in cat if categoria_en(p["cat"]) == (gen, catn) and (not col or color_en(p["color"]) == col)]
        elegidos = sorted(elegidos, key=lambda p: (-(p["art"] or 0), p["rank"]))[:8]
        if len(elegidos) < 3:
            continue
        titulo = f"{tit(kw)} | {m['nombre_corto']}"[:65]
        meta = f"Shop {kw} by {m['nombre_corto']}. {m['promesa_envio']} {len(elegidos)}+ pieces from ${min(p['price'] for p in elegidos):.2f}."[:160]
        faq = [("How long does delivery take?", m["faq_envio"]), ("Can I return it?", m["faq_devolucion"]), ("How do I choose my size?", "Every product page lists the available sizes; check the size guide before you order.")]
        out.append({"kw": kw, "title": titulo, "meta": meta, "h1": tit(kw), "faq": faq, "productos": [p["id"] for p in elegidos]})
        md.append(f"## {kw}\n- Title ({len(titulo)}): {titulo}\n- Meta ({len(meta)}): {meta}\n- H1: {tit(kw)}\n- Productos: " + ", ".join(f"[{p['name_en']}]({sitio()}/p/{p['id']}/)" for p in elegidos) + "\n- FAQ: " + " | ".join(q for q, _ in faq))
    propuesta("landings_borradores.json", {"fecha": HOY, "paginas": out})
    propuesta("landings_borradores.md", f"# {m['nombre']} · borradores de páginas de búsqueda ({HOY})\n\n" + "\n\n".join(md) + "\n")
    return r(f"{len(out)} borradores de páginas de búsqueda listos con productos reales.", [f"Publicar «{o['kw']}» ({len(o['productos'])} productos)" for o in out[:3]], {"borradores": len(out)}, "\n".join(md[:2]))


# ------------------------------------------------------------------ 4. enlaces internos
@motor("enlaces_internos", G, "Tejedor de enlaces internos", "Mide cuántas páginas enlazan a cada ficha y localiza fichas huérfanas (nadie enlaza a ellas) y páginas de búsqueda sin enlaces desde la portada.",
       "todas las páginas HTML del repositorio", "semanal", ventas=True, pesado=True)
def enlaces_internos():
    entrantes = collections.Counter()
    paginas = paginas_html()
    for rel in paginas:
        h = pagina_rel(rel)
        for href in set(re.findall(r'href="([^"#?]+)', h)):
            mm = re.search(r"/?p/([^/]+)/?$", href)
            if mm:
                entrantes[mm.group(1)] += 1
    cat = [p for p in catalogo() if p["page"]]
    huerfanas = [p for p in cat if entrantes[p["id"]] == 0]
    escribir("equipo/memoria/enlaces_internos.json", {"fecha": HOY, "huerfanas": [p["id"] for p in huerfanas][:300]})
    por = sorted(cat, key=lambda p: entrantes[p["id"]])[:10]
    return r(f"{len(huerfanas)} fichas de {len(cat)} sin ningún enlace interno desde otras páginas (solo el mapa del sitio las apunta).",
             [f"Enlazar {len(huerfanas)} fichas huérfanas desde sus páginas de categoría y desde «productos relacionados»"] if huerfanas else [],
             {"huerfanas": len(huerfanas), "total": len(cat)}, tabla(["Ficha con menos enlaces", "Enlaces entrantes"], [(p["name_en"], entrantes[p["id"]]) for p in por]))


# ------------------------------------------------------------------ 5. textos alternativos
@motor("alt_imagenes", G, "Guardián de textos alternativos", "Revisa que cada foto de cada página tenga texto alternativo en el idioma de la página (inglés) y mide cuántas fichas ya llevan el alt reescrito.",
       "p/*/index.html", ventas=False, pesado=True)
def alt_imagenes():
    sin, es, tot, reescrito = 0, 0, 0, 0
    aplicados = leer("data/seo_aplicado.json", {}).get("productos", {})
    malos = []
    for p in catalogo():
        h = pagina(p["id"])
        if not h:
            continue
        for img in re.findall(r"<img\b[^>]*>", h):
            if 'class="logo"' in img or 'id="lbImg"' in img:
                continue
            a = re.search(r'alt="([^"]*)"', img)
            tot += 1
            if not a or not a.group(1).strip():
                sin += 1
                malos.append(p["id"])
            elif es_espanol(unescape(a.group(1))) and 'lang="es"' not in img:
                es += 1
                malos.append(p["id"])
        if p["id"] in aplicados and aplicados[p["id"]]["alt"] in h:
            reescrito += 1
    return r(f"{tot} fotos revisadas: {sin} sin alt, {es} con alt en español en página inglesa; {reescrito} fichas con alt reescrito aplicado.",
             ([f"Corregir alt en {len(set(malos))} fichas (el generador lo arregla en la próxima vuelta)"] if malos else []), {"fotos": tot, "sin_alt": sin, "alt_espanol": es, "reescritos": reescrito})


# ------------------------------------------------------------------ 6. preparación para Google Merchant (listados gratuitos)
@motor("merchant_atributos", G, "Preparador de Google Merchant", "Puntúa cada producto por los atributos que exige Google para listados gratuitos (título, descripción, imagen, precio, marca, color, tallas, material, categoría) y lista lo que falta.",
       "catálogo", ventas=True)
def merchant_atributos():
    falt = collections.Counter()
    sin_color = []
    puntos = []
    for p in catalogo():
        f = []
        if not (10 <= len(p["name_en"]) <= 150):
            f.append("título")
        if len(p["desc_en"]) < 80:
            f.append("descripción")
        if not p["imgs"] and not p["img"]:
            f.append("imagen")
        if p["price"] <= 0:
            f.append("precio")
        if not color_en(p["color"]) and not p["color"]:
            f.append("color")
        if not p["sizes"]:
            f.append("tallas")
        if not p["material"]:
            f.append("material")
        for x in f:
            falt[x] += 1
        puntos.append(7 - len([x for x in f if x != "material"]))
        if "color" in f:
            sin_color.append(p["id"])
    n = max(1, len(puntos))
    lis = sum(1 for x in puntos if x >= 6) / n * 100
    return r(f"{lis:.0f} % de los productos listos para listados gratuitos de Google; faltas más frecuentes: " + (", ".join(f"{k} ({v})" for k, v in falt.most_common(3)) or "ninguna") + ".",
             [f"Completar {k} en {v} productos" for k, v in falt.most_common(3)], {"listos_pct": round(lis, 1), "faltas": dict(falt)}, tabla(["Atributo que falta", "Productos"], falt.most_common()))


# ------------------------------------------------------------------ 7. salud de los feeds
@motor("feeds_salud", G, "Inspector de catálogos para buscadores", "Valida los catálogos XML (feeds/catalogo-*.xml): campos obligatorios, precios, enlaces a la web propia, imágenes y que coincidan con el catálogo; detecta artículos sin imagen o con precio 0.",
       "feeds/catalogo-en.xml, catalogo-es.xml", ventas=True)
def feeds_salud():
    out, acc = {}, []
    for f in ("feeds/catalogo-en.xml", "feeds/catalogo-es.xml"):
        t = leer(f, "", texto=True)
        if not t:
            acc.append(f"Falta {f}")
            continue
        items = re.findall(r"<item>(.*?)</item>", t, re.S)
        mal = collections.Counter()
        for it in items:
            for tag in ("g:id", "title", "description", "link", "g:image_link", "g:price", "g:availability"):
                if f"<{tag}>" not in it:
                    mal[f"sin {tag}"] += 1
            if re.search(r"<g:price>0(\.0+)?\s", re.sub(r"<g:shipping>.*?</g:shipping>", "", it, flags=re.S)):
                mal["precio 0"] += 1
            ln = re.search(r"<title>(.*?)</title>", it)
            if ln and len(unescape(ln.group(1))) > 150:
                mal["título >150"] += 1
            if not re.search(r"<link>https://" + re.escape(marca()["dominio"]), it):
                mal["enlace fuera de la web"] += 1
        out[f] = {"articulos": len(items), "problemas": dict(mal)}
        if mal:
            acc.append(f"{f}: {sum(mal.values())} problemas ({', '.join(f'{k} {v}' for k, v in mal.most_common(3))})")
    n_cat = len({p["id"] for p in catalogo()})
    tot = sum(v["articulos"] for v in out.values())
    return r(f"{tot} artículos en {len(out)} catálogos; {sum(sum(v['problemas'].values()) for v in out.values())} problemas; catálogo propio: {n_cat} productos.", acc, out)


# ------------------------------------------------------------------ 8. llms.txt y robots (visibilidad en buscadores de IA) — aplica en vivo
@motor("llms_robots", G, "Guía para buscadores de IA", "Genera y mantiene /llms.txt (qué es la web, colecciones, políticas y productos destacados) y comprueba que robots.txt deja pasar a Google, Bing y a los rastreadores de asistentes de IA.",
       "catálogo + config + robots.txt → llms.txt", ventas=True)
def llms_robots():
    m, c = marca(), cfg()
    cat = sorted(catalogo(), key=lambda p: (-(p["art"] or 0), p["rank"]))
    cols = collections.Counter(categoria_en(p["cat"])[1] for p in cat)
    L = [f"# {m['nombre']}", "", f"> {m['descripcion_ia']}", "", f"- Website: {sitio()}/", f"- Contact: {m['email']}", f"- Operated by: {c.get('company', 'Community16 LLC')}", "",
         "## Shop by category"]
    L += [f"- {k.title()}: {v} pieces" for k, v in cols.most_common(12)]
    L += ["", "## Policies", f"- Shipping: {sitio()}/policies/shipping/", f"- Returns: {sitio()}/policies/returns/", f"- Privacy: {sitio()}/policies/privacy/", f"- Terms: {sitio()}/policies/terms/", "",
          "## Featured products"]
    L += [f"- [{p['name_en']}]({sitio()}/p/{p['id']}/): ${p['price']:.2f}" for p in cat[:15]]
    cambio = escribir("llms.txt", "\n".join(L) + "\n")
    rob = leer("robots.txt", "", texto=True)
    bloquea = bool(re.search(r"(?im)^user-agent:\s*\*\s*\n(?:.*\n)*?disallow:\s*/\s*$", rob))
    return r(f"llms.txt {'actualizado' if cambio else 'al día'} con {len(cols)} categorías y 15 productos; robots.txt {'BLOQUEA todo' if bloquea else 'permite rastrear'}.",
             ["robots.txt bloquea todo: revisar"] if bloquea else [], {"categorias": len(cols), "bloquea": bloquea, "sitemap_en_robots": "sitemap:" in rob.lower()})


# ------------------------------------------------------------------ 9. calidad de descripciones
@motor("descripciones_calidad", G, "Revisor de descripciones", "Detecta descripciones cortas, repetidas entre productos, cortadas a mitad de frase, en MAYÚSCULAS o con idioma mezclado.",
       "catálogo", ventas=False)
def descripciones_calidad():
    vistas = collections.defaultdict(list)
    prob = collections.Counter()
    ids = collections.defaultdict(list)
    for p in catalogo():
        d = p["desc_en"].strip()
        if len(d) < 80:
            prob["corta (<80)"] += 1
            ids["corta"].append(p["id"])
        if d and not re.search(r"[.!?»\"”)]$", d):
            prob["cortada a mitad de frase"] += 1
        if d and sum(1 for c in d if c.isupper()) / max(1, len(d)) > .4:
            prob["en mayúsculas"] += 1
        if es_espanol(d):
            prob["español en descripción inglesa"] += 1
        vistas[d[:120]].append(p["id"])
    dup = sum(len(v) for k, v in vistas.items() if k and len(v) > 1)
    if dup:
        prob["repetida en otros productos"] = dup
    return r(f"{sum(prob.values())} avisos de calidad de descripción: " + (", ".join(f"{k} {v}" for k, v in prob.most_common(4)) or "ninguno") + ".",
             [f"Reescribir descripciones: {k} ({v})" for k, v in prob.most_common(2)], {"avisos": dict(prob)}, tabla(["Aviso", "Productos"], prob.most_common()))


# ------------------------------------------------------------------ 10. paridad inglés/español
@motor("traduccion_paridad", G, "Revisor de traducciones", "Comprueba que cada producto tenga nombre y descripción en inglés y en español, que no sean el mismo texto copiado y que cada idioma esté realmente en su idioma.",
       "catálogo", ventas=False)
def traduccion_paridad():
    prob = collections.Counter()
    for p in catalogo():
        if not p["name_es"] or not p["desc_es"]:
            prob["falta texto en español"] += 1
        elif p["name_es"].strip().lower() == p["name_en"].strip().lower() and p["desc_es"] == p["desc_en"]:
            prob["español idéntico al inglés"] += 1
        if p["desc_en"] and es_espanol(p["desc_en"][:200]):
            prob["inglés escrito en español"] += 1
        if p["desc_es"] and not es_espanol(p["desc_es"][:200]) and len(p["desc_es"]) > 60:
            prob["español escrito en inglés"] += 1
    return r(f"{sum(prob.values())} fichas con problema de idioma: " + (", ".join(f"{k} {v}" for k, v in prob.most_common(3)) or "ninguna") + ".",
             [f"Revisar idioma: {k} ({v})" for k, v in prob.most_common(2)], {"problemas": dict(prob)})


# ------------------------------------------------------------------ 11. duplicados
@motor("duplicados_catalogo", G, "Detector de duplicados", "Encuentra productos repetidos (misma foto principal o mismo nombre y color) que compiten entre sí en buscadores y confunden al cliente.",
       "catálogo", "semanal")
def duplicados_catalogo():
    por_img, por_nom = collections.defaultdict(list), collections.defaultdict(list)
    for p in catalogo():
        if p["img"]:
            por_img[p["img"].split("?")[0]].append(p["id"])
        por_nom[(re.sub(r"[^a-z0-9]", "", p["name_en"].lower()), color_en(p["color"]))].append(p["id"])
    d1 = {k: v for k, v in por_img.items() if len(v) > 1}
    d2 = {k: v for k, v in por_nom.items() if len(v) > 1 and k[0]}
    return r(f"{len(d1)} fotos principales repetidas y {len(d2)} nombres+color repetidos.", [f"Revisar {len(d2)} nombres repetidos (ejemplo: {list(d2.values())[0][0]})"] if d2 else [],
             {"fotos_repetidas": len(d1), "nombres_repetidos": len(d2), "ejemplos": list(d2.values())[:10]})


# ------------------------------------------------------------------ 12. galería de fotos
@motor("galeria_fotos", G, "Inspector de galerías", "Cuenta las fotos por producto: los que tienen una sola foto convierten peor; propone completar ángulos (frente, espalda, detalle, modelo).",
       "catálogo (display_images)", "semanal")
def galeria_fotos():
    cat = catalogo()
    dist = collections.Counter(min(len(p["imgs"]), 6) for p in cat)
    una = [p for p in cat if len(p["imgs"]) <= 1]
    return r(f"{len(una)} de {len(cat)} productos con 1 foto o ninguna; media {sum(len(p['imgs']) for p in cat) / max(1, len(cat)):.1f} fotos por producto.",
             [f"Completar galería de {len(una)} productos (prioridad: los de más puntuación)"] if una else [], {"distribucion": dict(dist), "con_una": len(una)},
             tabla(["Fotos", "Productos"], sorted(dist.items())))


# ------------------------------------------------------------------ 13. tallas
@motor("tallas_cobertura", G, "Revisor de tallas", "Mide qué productos tienen tabla de tallas y tallas listadas; sin guía de tallas suben las devoluciones y bajan las compras.",
       "catálogo (size_chart, sizes)", "semanal")
def tallas_cobertura():
    cat = catalogo()
    sin_t = [p for p in cat if not p["sizes"] and "decor" not in p["cat"]]
    sin_g = [p for p in cat if p["sizes"] and not p["size_chart"] and "decor" not in p["cat"]]
    return r(f"{len(sin_t)} productos sin tallas y {len(sin_g)} con tallas pero sin guía de medidas (de {len(cat)}).",
             [f"Añadir guía de medidas a {len(sin_g)} productos"] if sin_g else [], {"sin_tallas": len(sin_t), "sin_guia": len(sin_g)})


# ------------------------------------------------------------------ 14. colores
@motor("color_taxonomia", G, "Ordenador de colores", "Normaliza los nombres de color del catálogo (Blanco/White/white…) a una lista única en inglés, útil para filtros y para Google; lista los colores que no reconoce.",
       "catálogo", "semanal")
def color_taxonomia():
    cr = collections.Counter(p["color"] for p in catalogo())
    nuevos = {k: v for k, v in cr.items() if k and not color_en(k)}
    norm = collections.Counter(color_en(p["color"]) or "otro" for p in catalogo())
    return r(f"{len(cr)} nombres de color distintos se reducen a {len(norm)} colores base; {len(nuevos)} nombres sin reconocer.",
             [f"Mapear colores nuevos: {', '.join(list(nuevos)[:5])}"] if nuevos else [], {"base": dict(norm), "sin_reconocer": nuevos})
