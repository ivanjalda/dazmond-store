"""OLA 150 · parte 2 — CONVERSIÓN, SURTIDO, CONTENIDO QUE POSICIONA y PÁGINAS NUEVAS EN VIVO.
Aplican en vivo SOLO archivos nuevos propios del equipo (find/, llms-full.txt, sitemap-equipo.xml) y solo tras pasar el filtro de calidad. (/faq/, /new/, RSS por sección y migas ya los publica otro motor de la web: aquí no se duplican.)
Todo lo demás es propuesta: precios, pagos, Stripe, cupones, correos a clientes y publicaciones en redes no se tocan."""
import collections
import html as _h
import json
import os
import re
import shutil
import statistics
from datetime import datetime, timedelta

from nucleo import (HOY, NOW, absoluta, categoria_en, catalogo, cfg, color_en, doh, es_espanol, escribir, familia, fichas_html, genero, http, ia, leer, margen, marca, meta_de,
                    motor, otras_html, previo, propuesta, r, ruta, sitio, tabla, tit, todas)
from m_ventas import _vendibles, puntos, _foto_ok
from m_x1 import _top, _utm, _pie

G, O, GU, ES = "ventas", "observatorio", "guardia", "escaparate"
esc = _h.escape


# ================================================================== conversión
@motor("embudo_dispositivo_fuente", G, "Analista de fugas del embudo", "Calcula el embudo real de 7 días (visita → ficha → carrito → pago), localiza la etapa donde se pierde más gente y la cruza con dispositivo y canal para proponer UNA corrección concreta.",
       "data/medicion/resumen.json", "diario", ventas=True)
def embudo_dispositivo_fuente():
    m7 = (leer("data/medicion/resumen.json", {}) or {}).get("ultimos_7_dias") or {}
    s = m7.get("sesiones") or 0
    if not s:
        return r("Esta web aún no guarda medición propia de sesiones.", [], {})
    et = [("sesión", s), ("ficha", m7.get("sesiones_con_ficha", 0)), ("carrito", m7.get("sesiones_con_carrito", 0)), ("pago", m7.get("sesiones_con_pagar", 0))]
    pasos = [(f"{a}→{b}", (vb / va * 100 if va else 0), va, vb) for (a, va), (b, vb) in zip(et, et[1:])]
    peor = min(pasos, key=lambda x: x[1])
    disp = m7.get("dispositivo") or {}
    movil = disp.get("movil", 0) / max(1, sum(disp.values())) * 100
    cura = {"sesión→ficha": "Portada y categorías: poner 8 piezas fuertes arriba y un buscador visible", "ficha→carrito": "Ficha: botón de compra sin desplazarse, tallas claras y envío/devolución junto al precio",
            "carrito→pago": "Carrito: mostrar total con envío incluido y pagos rápidos", "pago→": ""}.get(peor[0], "")
    acc = [f"Corregir «{peor[0]}» ({peor[1]:.0f} %, {peor[3]} de {peor[2]}): {cura}"]
    if movil >= 40 and m7.get("sesiones_con_carrito", 0) == 0:
        acc.append(f"{movil:.0f} % de visitas en móvil y 0 carritos: comprar una pieza desde un móvil real, de punta a punta, y anotar cada fricción")
    return r(f"Embudo 7 días: {s} sesiones → {et[1][1]} fichas → {et[2][1]} carritos → {et[3][1]} pagos; la mayor fuga: {peor[0]}.", acc, {"etapas": et, "pasos": [(a, round(b, 1)) for a, b, _, _ in pasos], "movil_pct": round(movil)},
             tabla(["Paso", "Conversión %", "Entran", "Pasan"], [(a, round(b, 1), c, d) for a, b, c, d in pasos]))


COMPLEMENTO_TXT = {"tops": "completa con", "outer": "para combinar con", "bottoms": "para llevar con", "dress": "para rematar con", "shoes": "para ir con", "acc": "para acompañar a", "swim": "para la playa con", "under": "para combinar con", "home": "para acompañar a"}


@motor("upsell_misma_marca", G, "Compositor de «completa el look»", "Para las 20 piezas más fuertes elige 3 complementos de la MISMA marca (familia complementaria, mismo género, color afín, nota de foto alta) para un bloque «completa el look»; distinto de los packs con descuento.",
       "catálogo", "diario", ventas=True)
def upsell_misma_marca():
    from nucleo import COMPLEMENTO
    cat = [p for p in _vendibles() if _foto_ok(p)[0]]
    por = collections.defaultdict(list)
    for p in sorted(cat, key=puntos, reverse=True):
        por[(genero(p["cat"]), familia(p["cat"]))].append(p)
    neutros = {"black", "white", "grey", "navy", "beige", "brown", ""}
    props = []
    for p in sorted(cat, key=puntos, reverse=True)[:20]:
        g, f = genero(p["cat"]), familia(p["cat"])
        elegidos = []
        for fam in COMPLEMENTO.get(f, ()):
            for q in por.get((g, fam), []):
                c1, c2 = color_en(q["color"]), color_en(p["color"])
                if q["id"] != p["id"] and (c1 in neutros or c1 == c2):
                    elegidos.append(q)
                    break
        if elegidos:
            props.append({"pieza": p["id"], "nombre": p["name_en"], "completa": [{"id": q["id"], "nombre": q["name_en"], "precio": q["price"]} for q in elegidos[:3]], "suma_usd": round(p["price"] + sum(q["price"] for q in elegidos[:3]), 2)})
    propuesta("completa_el_look.json", {"fecha": HOY, "nota": "Solo enlaces entre piezas del mismo negocio; sin descuentos.", "looks": props})
    return r(f"{len(props)} looks «completa el look» con 3 complementos reales cada uno.", [f"Mostrar el bloque en «{props[0]['nombre']}»"] if props else [], {"looks": len(props)},
             tabla(["Pieza", "Completa con"], [(x["nombre"][:40], " + ".join(c["nombre"][:25] for c in x["completa"])) for x in props[:6]]))


@motor("resenas_preparacion", G, "Preparador de reseñas", "Comprueba que la web está lista para recibir reseñas reales (sin inventar valoraciones: no debe existir aggregateRating falso), prepara la petición posventa y el orden de plataformas gratuitas para conseguirlas.",
       "fichas (JSON-LD) + hitos del cliente", "semanal", ventas=True)
def resenas_preparacion():
    fh = fichas_html()
    con_rating = sum(1 for h in fh.values() if "aggregateRating" in h or '"review"' in h)
    con_producto = sum(1 for h in fh.values() if '"@type": "Product"' in h or '"@type":"Product"' in h)
    paso = [("1", "Pedir la reseña el día 30 (hito de cliente), enlace directo a una página de reseñas propia o Google"), ("2", "Google Customer Reviews (gratis, requiere Merchant Center) para estrellas en los listados gratuitos"),
            ("3", "Mostrar solo reseñas reales y fechadas; nunca valoraciones inventadas")]
    acc = ["Eliminar valoraciones que no sean reales"] if con_rating and not leer("data/reviews.json") else ["Activar la petición de reseña del día 30 cuando haya pedidos entregados"]
    return r(f"{con_producto} fichas con datos de producto; {con_rating} llevan valoraciones en los datos estructurados (deben ser reales).", acc, {"fichas_producto": con_producto, "con_valoraciones": con_rating}, tabla(["Paso", "Acción"], paso))


def _txt(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<script.*?</script>|<style.*?</style>", " ", h or ""))).strip()


@motor("home_conversion", G, "Auditor de la portada", "Revisa lo que la portada ofrece al primer vistazo para convertir: título y descripción, datos de empresa, garantías visibles, formulario de correo, enlaces a tienda y categorías, y lo que se pinta con JavaScript (app.js).",
       "index.html + assets/app.js", "diario", ventas=True)
def home_conversion():
    h = todas().get("index.html", "")
    js = leer("assets/app.js", "", texto=True) or ""
    mt = meta_de(h)
    chk = {"título 30-65 letras": 30 <= len(mt["title"]) <= 65, "descripción 70-160": 70 <= len(mt["desc"]) <= 160, "canonical": bool(mt["canon"]), "garantías visibles (envío/seguro/devolución)": bool(re.search(r"trust|garant|shipping|env[ií]o", h, re.I)),
           "formulario de correo": bool(re.search(r"newsletter|sibforms|subscribe|suscrib", h + js, re.I)), "enlaces a /shop/ o /tienda/": bool(re.search(r'href="[^"]*(shop|tienda)/', h + js)),
           "datos estructurados de empresa": "Organization" in h, "carga diferida del script (defer)": bool(re.search(r"<script[^>]+defer", h)), "buscador": bool(re.search(r'type="search"', h + js))}
    ok = sum(chk.values())
    falta = [k for k, v in chk.items() if not v]
    return r(f"Portada: {ok}/{len(chk)} comprobaciones; falta: {', '.join(falta) or 'nada'}.", [f"Portada: arreglar «{x}»" for x in falta[:3]], {"comprobaciones": chk}, tabla(["Comprobación", "Resultado"], [(k, "sí" if v else "NO") for k, v in chk.items()]))


@motor("categorias_conversion", G, "Auditor de las páginas de categoría", "Revisa cada página de categoría de /shop/ y /tienda/ (título, h1, texto introductorio, canonical, datos de lista, enlaces a categorías hermanas) porque son las que atraen búsquedas de compra.",
       "shop/*/index.html + tienda/*/index.html", "diario", ventas=True)
def categorias_conversion():
    filas, malas = [], []
    paginas = {k: v for k, v in todas().items() if re.match(r"(shop|tienda)/[^/]+/index\.html$", k)}
    for rel, h in paginas.items():
        mt, t = meta_de(h), _txt(h)
        fallos = []
        if len(mt["title"]) > 65 or len(mt["title"]) < 25:
            fallos.append("título")
        if mt["h1"] != 1:
            fallos.append("h1")
        if len(t) < 400:
            fallos.append("poco texto")
        if "ItemList" not in h and "CollectionPage" not in h:
            fallos.append("sin datos de lista")
        if len(re.findall(r'href="[^"]*(?:shop|tienda)/[^"]+"', h)) < 3:
            fallos.append("pocos enlaces hermanos")
        filas.append((rel.split("/")[1], len(fallos), ", ".join(fallos)))
        if fallos:
            malas.append(rel)
    filas.sort(key=lambda x: -x[1])
    return r(f"{len(paginas)} páginas de categoría: {len(malas)} con algún fallo; más repetido: {collections.Counter(f for x in filas for f in x[2].split(', ') if f).most_common(1)[0][0] if malas else 'ninguno'}.", [f"Mejorar «{filas[0][0]}»: {filas[0][2]}"] if malas else [],
             {"paginas": len(paginas), "con_fallos": len(malas)}, tabla(["Categoría", "Fallos", "Qué"], filas[:10]))


@motor("fotos_modelo_ficha", G, "Revisor de fotos con modelo", "Mide qué fichas tienen foto con modelo o de estilo de vida detectable (etiquetas de la fábrica) frente a solo producto sobre fondo plano, y lista las piezas fuertes que aún no la tienen; las fotos con modelo venden más que el fondo liso.",
       "catálogo (imágenes de la ficha)", "semanal", ventas=True)
def fotos_modelo_ficha():
    con, sin, sin_det = 0, [], 0
    for p in _vendibles():
        urls = ([p["img"]] + list(p["imgs"] or []))
        if not any("camera_label" in str(u) for u in urls):
            sin_det += 1
            continue
        if any(re.search(r"camera_label=(person|lifestyle|model)", str(u)) for u in urls):
            con += 1
        else:
            sin.append(p)
    sin.sort(key=puntos, reverse=True)
    det = con + len(sin)
    return r(f"{con} de {det} fichas con fotos etiquetadas tienen modelo o estilo de vida ({con / max(1, det) * 100:.0f} %); {sin_det} fichas no traen etiquetas para saberlo.",
             [f"Pedir foto con modelo para «{sin[0]['name_en']}»"] if sin else [], {"con_modelo": con, "sin_modelo": len(sin), "sin_etiqueta": sin_det, "prioridad": [p["id"] for p in sin[:25]]}, tabla(["Pieza sin foto con modelo", "Precio"], [(p["name_en"][:50], p["price"]) for p in sin[:10]]))


@motor("surtido_precio", G, "Analista de escalones de precio", "Cuenta piezas por género, familia y tramo de precio y señala los escalones vacíos entre tramos que sí venden (p. ej. nada entre $30 y $50 en camisetas de mujer): qué crear a continuación para el estudio de diseño.",
       "catálogo", "semanal", ventas=True)
def surtido_precio():
    tramos = [(0, 30), (30, 50), (50, 75), (75, 100), (100, 150), (150, 10_000)]
    nom = lambda t: f"${t[0]}-{t[1]}" if t[1] < 10_000 else f"${t[0]}+"
    cnt = collections.defaultdict(lambda: [0] * len(tramos))
    for p in _vendibles():
        for i, t in enumerate(tramos):
            if t[0] <= p["price"] < t[1]:
                cnt[(genero(p["cat"]) or "home", familia(p["cat"]))][i] += 1
    huecos = []
    for (g, f), v in cnt.items():
        if sum(v) < 12 or f == "otros":
            continue
        for i in range(1, len(v) - 1):
            if v[i] == 0 and v[i - 1] >= 3 and v[i + 1] >= 3:
                huecos.append({"genero": g, "familia": f, "tramo": nom(tramos[i]), "vecinos": [v[i - 1], v[i + 1]]})
            elif v[i] <= 1 and v[i - 1] >= 8 and v[i + 1] >= 8:
                huecos.append({"genero": g, "familia": f, "tramo": nom(tramos[i]), "vecinos": [v[i - 1], v[i + 1]]})
    bajo50 = sum(v[0] + v[1] for v in cnt.values())
    tot = sum(sum(v) for v in cnt.values())
    propuesta("surtido_huecos.json", {"fecha": HOY, "huecos": huecos})
    return r(f"{len(huecos)} escalones de precio vacíos entre tramos con ventas; {bajo50 / max(1, tot) * 100:.0f} % del catálogo cuesta menos de $50.", [f"Crear algo de {h['familia']} ({h['genero']}) en el tramo {h['tramo']}" for h in huecos[:3]], {"huecos": huecos[:40], "bajo_50_pct": round(bajo50 / max(1, tot) * 100)},
             tabla(["Género", "Familia", "Tramo vacío", "Vecinos"], [(h["genero"], h["familia"], h["tramo"], h["vecinos"]) for h in huecos[:10]]))


MATERIAL = r"cotton|fleece|polyester|spandex|elastane|nylon|linen|silk|velvet|leather|wool|cashmere|denim|satin|jersey|knit|mesh|rayon|viscose|ceramic|glass|canvas"
AJUSTE = r"fit|relaxed|slim|oversized|stretch|tailored|loose|cropped|high[- ]waist|compression|regular"


@motor("textos_beneficios", G, "Revisor de textos de venta", "Puntúa cada descripción en inglés por lo que ayuda a decidir (material, ajuste, uso, cuidado, longitud suficiente) y propone el texto corregido para las 3 peores usando la IA gratuita, solo como borrador que revisa una persona.",
       "catálogo (descripciones)", "semanal", ventas=True)
def textos_beneficios():
    filas = []
    for p in _vendibles():
        d = p["desc_en"] or ""
        sc = sum([bool(re.search(MATERIAL, d, re.I)), bool(re.search(AJUSTE, d, re.I)), bool(re.search(r"wash|care|clean", d, re.I)), bool(re.search(r"wear|ideal|perfect|designed|occasion|gym|train|gift", d, re.I)), len(d) >= 140])
        filas.append((sc, p))
    filas.sort(key=lambda x: (x[0], -puntos(x[1])))
    flojas = [x for x in filas if x[0] <= 2]
    borradores = []
    peor3 = [p for _, p in filas[:3]]
    if peor3:
        pr = ("Rewrite each product description in US English, 40-60 words, factual: mention material and fit only if given. No health claims, no superlatives, no discounts.\n" +
              "\n".join(f"{i + 1}. {p['name_en']} | {p['desc_en'][:200]} | material: {p['material']}" for i, p in enumerate(peor3)) + "\nAnswer as a numbered list.")
        out = ia(pr, 500)
        if out:
            for i, p in enumerate(peor3):
                mm = re.search(rf"(?m)^\s*{i + 1}[.)]\s*(.+?)(?=^\s*{i + 2}[.)]|\Z)", out, re.S | re.M)
                if mm and not es_espanol(mm.group(1)) and 150 <= len(mm.group(1).strip()) <= 520 and not re.search(r"\$|\d+\s?%|best|guarantee", mm.group(1), re.I):
                    borradores.append({"id": p["id"], "antes": p["desc_en"][:200], "borrador": mm.group(1).strip()})
    propuesta("textos_beneficios.json", {"fecha": HOY, "nota": "Borradores de IA: revisar antes de aplicar.", "borradores": borradores})
    return r(f"{len(flojas)} de {len(filas)} descripciones puntúan ≤2 de 5 en ayuda para decidir; {len(borradores)} borradores nuevos para revisar.", [f"Reescribir la descripción de «{flojas[0][1]['name_en']}»"] if flojas else [], {"flojas": len(flojas), "borradores": len(borradores)},
             tabla(["Pieza", "Puntos"], [(p["name_en"][:55], s) for s, p in filas[:8]]))


@motor("titulos_formula", ES, "Revisor de títulos para escaparates", "Comprueba que cada título de producto lleva la fórmula que piden los escaparates gratuitos (género + tipo + color + atributo, 30-150 letras) y genera la versión mejorada para el catálogo de Google; distinto del título SEO de la ficha.",
       "catálogo", "semanal", ventas=True)
def titulos_formula():
    m = marca()
    mal, ejemplos, por_falta = 0, [], collections.Counter()
    for p in _vendibles():
        t = p["name_en"].lower()
        gen, cat = categoria_en(p["cat"])
        falta = []
        if gen and gen.split("'")[0] not in t and "unisex" not in t:
            falta.append("género")
        if p["color"] and color_en(p["color"]) and color_en(p["color"]) not in t:
            falta.append("color")
        if not (30 <= len(t) <= 150):
            falta.append("largo")
        if falta:
            mal += 1
            por_falta.update(falta)
            if len(ejemplos) < 25:
                nuevo = " ".join(x for x in (m["nombre_corto"], gen, p["name_en"], "-" + color_en(p["color"]).title() if color_en(p["color"]) else "") if x)
                ejemplos.append({"id": p["id"], "falta": falta, "actual": p["name_en"], "propuesto": nuevo[:150]})
    propuesta("titulos_catalogo.json", {"fecha": HOY, "ejemplos": ejemplos})
    return r(f"{mal} de {len(_vendibles())} títulos no llevan la fórmula completa de escaparate ({dict(por_falta)}).", [f"Mejorar título de «{ejemplos[0]['actual']}» → «{ejemplos[0]['propuesto']}»"] if ejemplos else [], {"incompletos": mal, "por_falta": dict(por_falta)},
             tabla(["Actual", "Propuesto", "Falta"], [(x["actual"][:40], x["propuesto"][:60], ",".join(x["falta"])) for x in ejemplos[:8]]))


@motor("articulos_intencion_compra", G, "Planificador de artículos de compra", "Planifica 3 artículos por semana con intención de compra («los mejores X para Y», «qué ponerse para Z») con esquema, piezas reales de la marca, preguntas frecuentes y enlaces internos; un párrafo de arranque con IA gratuita como borrador.",
       "catálogo + marca (modificadores)", "semanal", ventas=True)
def articulos_intencion_compra():
    m = marca()
    mods = m.get("modificadores") or ["gift"]
    cats = collections.Counter((categoria_en(p["cat"]), familia(p["cat"])) for p in _vendibles()).most_common(8)
    tem = []
    for i, (((gen, cat), fam), n_) in enumerate(cats[:3]):
        uso = mods[i % len(mods)]
        ps = [p for p in sorted(_vendibles(), key=puntos, reverse=True) if categoria_en(p["cat"]) == (gen, cat) and _foto_ok(p)[0]][:5]
        if len(ps) < 3:
            continue
        tem.append({"titulo": f"Best {gen} {cat} for {uso}".replace("  ", " ").strip().title()[:70], "h2": [f"What to look for in {cat}", "Our top picks", "How to size it", "Care and delivery"], "piezas": [{"id": p["id"], "nombre": p["name_en"], "precio": p["price"], "enlace": _utm(p, "blog", "articulo", "intencion")} for p in ps],
                    "faq": [("How long does delivery take?", m["faq_envio"]), ("What if it does not fit?", m["faq_devolucion"])]})
    if tem:
        intro = ia(f"Write a 45-word neutral intro paragraph in US English for a buying guide titled «{tem[0]['titulo']}» for the brand {m['nombre_corto']}: {m['descripcion_ia']}. No superlatives, no prices, no claims.", 160)
        if intro and not es_espanol(intro) and len(intro) < 420:
            tem[0]["intro_borrador"] = intro.strip()
    propuesta("articulos_compra.json", {"fecha": HOY, "articulos": tem})
    return r(f"{len(tem)} artículos de intención de compra planificados con piezas reales.", [f"Redactar «{tem[0]['titulo']}»"] if tem else [], {"articulos": [t["titulo"] for t in tem]}, "\n".join(f"- {t['titulo']}" for t in tem))


@motor("calendario_contenido_30d", G, "Editor del calendario de 30 días", "Compone el calendario editorial de los próximos 30 días (Pinterest, TikTok, Instagram) con una pieza real por día, un tema por semana y las fechas de compra fuertes que se acercan; distinto de los pines de la semana.",
       "catálogo + fechas_clave + marca", "semanal", ventas=True)
def calendario_contenido_30d():
    fechas = (previo("fechas_clave") or {}).get("fechas", [])
    prox = [f for f in fechas if 0 < f[1] <= 45]
    top = [p for p in sorted(_vendibles(), key=puntos, reverse=True) if _foto_ok(p)[0]][:60]
    red = ["Pinterest", "TikTok", "Instagram", "Pinterest", "TikTok", "Instagram", "Pausa / respuestas"]
    temas = ["Novedades", "Cómo combinarlo", "Ideas de regalo", "Detrás de la marca"]
    dias = []
    for i in range(30):
        d = NOW.date() + timedelta(days=i)
        canal = red[d.weekday()]
        p = top[i % len(top)] if top and canal != "Pausa / respuestas" else None
        dias.append({"fecha": d.isoformat(), "canal": canal, "tema": temas[(i // 7) % 4], "pieza": p["id"] if p else None, "nombre": p["name_en"] if p else "", "enlace": _utm(p, canal.lower(), "calendario", "30d") if p else ""})
    propuesta("calendario_30d.json", {"fecha": HOY, "fechas_cercanas": prox, "dias": dias})
    return r(f"Calendario de 30 días listo ({sum(1 for d in dias if d['pieza'])} publicaciones con pieza real); fechas fuertes cercanas: {', '.join(f[0] for f in prox) or 'ninguna'}.", ["Pasar la semana 1 por la revisión de redes antes de programar"], {"publicaciones": sum(1 for d in dias if d["pieza"])},
             tabla(["Día", "Canal", "Tema", "Pieza"], [(d["fecha"], d["canal"], d["tema"], d["nombre"][:35]) for d in dias[:8]]))


@motor("bancos_captions", G, "Redactor de textos de publicación", "Escribe 20 textos de publicación (gancho, beneficio, llamada a la acción, etiquetas de la marca) para fotos con el logo de la marca, solo con piezas cuya foto pasa el filtro de calidad; para Instagram, Facebook y Threads.",
       "catálogo + marca + filtro de calidad de fotos", "semanal", ventas=True)
def bancos_captions():
    m = marca()
    plantillas = ["{n}. {b} Made to order, free tracked shipping. Link in bio. {h}", "Which one would you wear first? {n} is ready when you are. {h}", "Details that make the difference: {b} Meet the {n}. {h}",
                  "Save this for later: {n} from {m}. {h}", "New in: {n}. {b} {h}"]
    out = []
    for i, p in enumerate([x for x in sorted(_vendibles(), key=puntos, reverse=True) if _foto_ok(x)[0]][:20]):
        b = (re.split(r"(?<=[.!?])\s", p["desc_en"] or "")[0] or "")[:110]
        txt = plantillas[i % len(plantillas)].format(n=p["name_en"], b=b, m=m["nombre_corto"], h=" ".join(m.get("hashtags", [])[:5]))
        if not es_espanol(txt) and len(txt) <= 600:
            out.append({"id": p["id"], "texto": txt, "enlace": _utm(p, "instagram", "post", "captions"), "foto": p["img"], "logo": m.get("logo", "")})
    propuesta("textos_publicacion.json", {"fecha": HOY, "regla": "Foto real con el logo de la marca; nada sale sin el aviso de Telegram con «🚫 No publicar»", "textos": out})
    return r(f"{len(out)} textos de publicación listos con foto aprobada y logo.", ["Programar los 3 primeros con el aviso de Telegram"] if out else [], {"textos": len(out)}, "\n".join(f"- {x['texto'][:100]}" for x in out[:5]))


SPAM = r"free!|\$\$|act now|urgent|100% free|winner|click here|buy now!!|guarantee|cash"


@motor("email_asuntos", G, "Redactor de asuntos de correo", "Redacta 20 asuntos con pre-encabezado para el correo diario o semanal, comprobando largo (≤50 letras), sin palabras de spam ni mayúsculas gritando, para que lleguen a la bandeja principal y se abran.",
       "catálogo + marca", "semanal", ventas=True)
def email_asuntos():
    m = marca()
    cat = [p for p in sorted(_vendibles(), key=puntos, reverse=True) if _foto_ok(p)[0]][:20]
    plant = ["New: {n}", "The {n} is back", "{c} worth your time", "A quiet favorite: {n}", "Ready for {u}? Meet the {n}", "{n} — just landed", "Our pick of the week: {n}", "How to wear the {n}"]
    mods = m.get("modificadores") or ["every day"]
    ok, descartados = [], 0
    for i, p in enumerate(cat):
        a = plant[i % len(plant)].format(n=p["name_en"], c=categoria_en(p["cat"])[1].title(), u=mods[i % len(mods)])
        pre = f"{p['name_en']} · from ${p['price']:.0f} · {m['promesa_envio']}"[:90]
        if len(a) <= 50 and not re.search(SPAM, a, re.I) and a != a.upper():
            ok.append({"asunto": a, "preheader": pre, "id": p["id"]})
        else:
            descartados += 1
    propuesta("asuntos_correo.json", {"fecha": HOY, "asuntos": ok})
    return r(f"{len(ok)} asuntos válidos ({descartados} descartados por largo o spam).", [f"Probar A/B: «{ok[0]['asunto']}» frente a «{ok[1]['asunto']}»"] if len(ok) > 1 else [], {"validos": len(ok)}, "\n".join(f"- {x['asunto']}" for x in ok[:8]))


@motor("email_cumplimiento", GU, "Revisor del cumplimiento del correo", "Lee el código del correo diario y la configuración y comprueba lo que exige la ley de correo comercial de EE. UU. (CAN-SPAM): baja visible, dirección postal, remitente real y asunto no engañoso; mala entrega = menos ventas.",
       "scripts/daily_fashion_mailer.py + config", "semanal", ventas=False)
def email_cumplimiento():
    c, m = cfg(), marca()
    src = leer("scripts/daily_fashion_mailer.py", "", texto=True) or ""
    nl = c.get("newsletter") or {}
    chk = {"hay motor de correo diario": bool(src), "enlace de baja en el correo": bool(re.search(r"unsubscribe|baja|unsub", src, re.I)), "dirección postal de la empresa": bool(c.get("company_address")) and ("company_address" in src or c["company_address"][:12] in src),
           "remitente de la marca (no gmail)": bool(nl.get("sender_email")) and "gmail" not in (nl.get("sender_email") or "").lower(), "formulario con consentimiento en Brevo": bool(nl.get("brevo_form_url_en") or nl.get("brevo_form_url_es")),
           "asunto sin spam": not re.search(SPAM, src, re.I)}
    falta = [k for k, v in chk.items() if not v]
    return r(f"Correo: {len(chk) - len(falta)}/{len(chk)} comprobaciones de cumplimiento; falta: {', '.join(falta) or 'nada'}.", [f"Arreglar: {x}" for x in falta[:3]], {"comprobaciones": chk}, tabla(["Comprobación", "Resultado"], [(k, "sí" if v else "NO") for k, v in chk.items()]),
             dueno=[f"Correo: {x}" for x in falta if "formulario" in x or "remitente" in x])


@motor("presencia_plataformas", G, "Controlador de presencia en plataformas", "Lleva la lista de dónde debe estar la marca (Instagram, TikTok, Pinterest, Facebook, Threads, Google, Bing, marketplaces) con estado verificable en los archivos del repositorio: listo, o qué le falta y quién lo hace.",
       "config.social + verificaciones + feeds + marketplaces/", "semanal", ventas=True)
def presencia_plataformas():
    c = cfg()
    soc = c.get("social") or {}
    raiz = os.listdir(ruta("."))
    idx = todas().get("index.html", "")
    filas = []
    for red in ("instagram", "facebook", "tiktok", "pinterest", "threads", "youtube"):
        filas.append((red, "listo" if soc.get(red) else "FALTA el enlace en la web", "dueño crea el perfil y pega el enlace en config.social" if not soc.get(red) else ""))
    filas.append(("Google (listados gratuitos)", "listo" if any(re.match(r"google[0-9a-f]+\.html$", x) for x in raiz) or "google-site-verification" in idx else "FALTA verificar el dominio", "Search Console + Merchant Center"))
    filas.append(("Bing", "listo" if "msvalidate" in idx or os.path.exists(ruta("BingSiteAuth.xml")) else "FALTA verificar el dominio", "Bing Webmaster Tools (se importa desde Google)"))
    filas.append(("Catálogo para escaparates", "listo" if os.path.exists(ruta("feeds/catalogo-en.xml")) else "FALTA el catálogo", "feeds/catalogo-en.xml"))
    for mk in ("amazon", "etsy", "ebay", "walmart", "target", "tiktok_shop"):
        filas.append((f"Marketplace {mk}", "CSV listo" if os.path.exists(ruta(f"marketplaces/{mk}.csv")) else "sin CSV", "subida manual a la plataforma tras el visto bueno"))
    falta = [f for f in filas if "FALTA" in f[1] or f[1] == "sin CSV"]
    return r(f"{len(filas) - len(falta)} de {len(filas)} puntos de presencia verificables listos; faltan: {', '.join(f[0] for f in falta[:5]) or 'ninguno'}.", [f"Presencia: {f[0]} — {f[2]}" for f in falta[:3]], {"filas": filas}, tabla(["Plataforma", "Estado", "Quién/qué"], filas),
             dueno=[f"Crear o enlazar el perfil de {f[0]}" for f in falta if f[0] in ("instagram", "facebook", "tiktok", "pinterest", "youtube")][:3])


@motor("confianza_global", G, "Auditor de la confianza de la web", "Comprueba en las páginas que no son ficha (inicio, contacto, sobre nosotros, políticas) las señales que dan seguridad para pagar: empresa, dirección, correo de marca, teléfono, políticas enlazadas y pago seguro.",
       "index/contact/about/policies", "semanal", ventas=True)
def confianza_global():
    c, m = cfg(), marca()
    paginas = {k: v for k, v in todas().items() if k.split("/")[0] in ("about", "contact", "policies") or k == "index.html"}
    texto = " ".join(_txt(v) for v in paginas.values()) + (leer("assets/app.js", "", texto=True) or "")
    chk = {"nombre de la empresa": (c.get("company") or "###") in texto, "dirección postal": (c.get("company_address") or "###")[:14] in texto, "correo de la marca": m["email"] in texto, "teléfono publicado": bool(re.search(r"\+?1?[\s.(-]*\d{3}[\s.)-]*\d{3}[\s.-]*\d{4}", texto)),
           "política de devoluciones": "policies/returns" in texto or "returns" in " ".join(paginas), "política de envío": "policies/shipping" in texto or "shipping" in " ".join(paginas), "privacidad": "privacy" in " ".join(paginas), "pago seguro (Stripe)": bool(re.search(r"stripe", texto, re.I))}
    falta = [k for k, v in chk.items() if not v]
    return r(f"Confianza: {len(chk) - len(falta)}/{len(chk)} señales; falta: {', '.join(falta) or 'nada'}.", [f"Publicar «{x}»" for x in falta[:3]], {"comprobaciones": chk}, tabla(["Señal", "Resultado"], [(k, "sí" if v else "NO") for k, v in chk.items()]),
             dueno=["Publicar un teléfono de empresa en Contacto (lo piden Google Merchant y muchos clientes)"] if "teléfono publicado" in falta else [])


@motor("correo_autenticacion", G, "Comprobador de entrega del correo", "Consulta el DNS público del dominio y comprueba SPF, DMARC, DKIM de Brevo y MX: sin ellos los correos de la marca acaban en spam y las ventas por correo no llegan.",
       "DNS público (Cloudflare sobre HTTPS)", "semanal", ventas=True)
def correo_autenticacion():
    dom = re.sub(r"^https?://", "", sitio()).split("/")[0]
    spf = doh(dom, "TXT")
    if spf is None:
        return r("Sin acceso al DNS público en esta vuelta.", [], {"sin_red": True})
    dmarc = doh(f"_dmarc.{dom}", "TXT") or []
    mx = doh(dom, "MX") or []
    dk = {s: bool(doh(f"{s}._domainkey.{dom}", t)) for s, t in (("brevo1", "CNAME"), ("brevo2", "CNAME"), ("mail", "TXT"), ("brevo", "TXT"))}
    chk = {"SPF": any("v=spf1" in x for x in spf), "SPF incluye Brevo": any("spf.brevo.com" in x or "sendinblue" in x for x in spf), "DMARC": any("v=DMARC1" in x for x in dmarc), "DKIM de Brevo": any(dk.values()), "MX (recibe correo)": bool(mx), "código de Brevo": any("brevo-code" in x for x in spf)}
    falta = [k for k, v in chk.items() if not v]
    return r(f"Entrega de correo de {dom}: {len(chk) - len(falta)}/{len(chk)}; falta: {', '.join(falta) or 'nada'}.", [f"Añadir {k} en el DNS de Cloudflare" for k in falta[:3]], {"dominio": dom, "comprobaciones": chk}, tabla(["Registro", "Estado"], [(k, "sí" if v else "NO") for k, v in chk.items()]),
             dueno=[f"En Cloudflare, añadir en el DNS de {dom}: {', '.join(falta)}"] if falta else [])


TEMPORADA = {"swimwear": range(4, 9), "swim trunks": range(4, 9), "slides and sandals": range(4, 10), "boots": list(range(9, 13)) + [1, 2, 3], "hats and scarves": list(range(10, 13)) + [1, 2, 3],
             "jackets and sweaters": list(range(9, 13)) + [1, 2, 3], "hoodies and sweatshirts": list(range(9, 13)) + [1, 2, 3, 4], "blazers": list(range(9, 13)) + [1, 2, 3, 4, 5], "shorts": range(4, 10), "skirts": range(3, 10)}


@motor("estacionalidad_catalogo", G, "Vigilante de la temporada", "Cruza el mes actual con la temporada de cada categoría (bañadores en diciembre, abrigos en julio) y comprueba que lo que el equipo empuja esta semana (pines, selección de la semana) está en temporada en EE. UU.",
       "catálogo + mes + propuestas de pines y empuje", "semanal", ventas=True)
def estacionalidad_catalogo():
    mes = NOW.month
    en_t = lambda p: mes in TEMPORADA.get(categoria_en(p["cat"])[1], range(1, 13))
    cat = _vendibles()
    fuera = [p for p in cat if not en_t(p)]
    byid = {p["id"]: p for p in cat}
    empuje = [x.get("id") for x in (previo("empuje_semana") or {}).get("destacar", [])]
    pines = []
    for x in (leer("equipo/propuestas/pinterest_semana.json", {}) or {}).get("pines", []):
        mm = re.search(r"/p/([^/?]+)", x.get("enlace", ""))
        if mm:
            pines.append(mm.group(1))
    mal = [byid[i] for i in set(empuje + pines) if i in byid and not en_t(byid[i])]
    en_temporada = [p for p in sorted(cat, key=puntos, reverse=True) if en_t(p) and _foto_ok(p)[0] and categoria_en(p["cat"])[1] in TEMPORADA][:8]
    return r(f"{len(fuera)} de {len(cat)} piezas fuera de temporada en el mes {mes}; {len(mal)} de las {len(set(empuje + pines))} que se empujan hoy están fuera de temporada.",
             [f"Cambiar «{mal[0]['name_en']}» por una pieza de temporada como «{en_temporada[0]['name_en']}»"] if mal and en_temporada else [], {"fuera_de_temporada": len(fuera), "empujadas_fuera": [p["id"] for p in mal], "de_temporada_sugeridas": [p["id"] for p in en_temporada]},
             tabla(["Pieza de temporada para empujar", "Categoría"], [(p["name_en"][:50], categoria_en(p["cat"])[1]) for p in en_temporada]))


@motor("schema_producto", ES, "Auditor de datos estructurados de producto", "Mide qué campos de Product/Offer llevan las fichas (precio, disponibilidad, envío, política de devolución, color, material, validez del precio) y cuáles faltan para los listados gratuitos y resultados enriquecidos de Google.",
       "JSON-LD de p/*/index.html", "semanal", ventas=True, pesado=True)
def schema_producto():
    campos = {"name": r'"name"', "image": r'"image"', "sku": r'"sku"', "brand": r'"brand"', "price": r'"price"', "availability": r'"availability"', "shippingDetails": r"shippingDetails", "hasMerchantReturnPolicy": r"hasMerchantReturnPolicy",
              "priceValidUntil": r"priceValidUntil", "color": r'"color"', "material": r'"material"', "itemCondition": r"itemCondition", "aggregateRating": r"aggregateRating"}
    cuenta = collections.Counter()
    n_ = 0
    for h in fichas_html().values():
        ld = " ".join(re.findall(r'<script type="application/ld\+json">(.*?)</script>', h, re.S))
        if not ld:
            continue
        n_ += 1
        for k, rx in campos.items():
            if re.search(rx, ld):
                cuenta[k] += 1
    sin = [(k, n_ - cuenta[k]) for k in campos if k != "aggregateRating" and n_ - cuenta[k] > 0]
    sin.sort(key=lambda x: -x[1])
    return r(f"{n_} fichas con Product; campos que más faltan: {', '.join(f'{k} ({v})' for k, v in sin[:3]) or 'ninguno'}.", [f"Añadir «{k}» al generador de fichas ({v} fichas)" for k, v in sin[:2] if k in ("hasMerchantReturnPolicy", "priceValidUntil", "color", "material")], {"fichas": n_, "cobertura": {k: cuenta[k] for k in campos}},
             tabla(["Campo", "Fichas con el campo"], [(k, cuenta[k]) for k in campos]))


@motor("schema_sitio", ES, "Auditor de datos estructurados del sitio", "Comprueba Organization, WebSite con buscador, BreadcrumbList en categorías y FAQPage en la página de preguntas frecuentes: lo que Google usa para el panel de marca y las migas de pan.",
       "index + shop + faq", "semanal", ventas=False)
def schema_sitio():
    t = todas()
    idx = t.get("index.html", "")
    cat = [h for k, h in t.items() if re.match(r"(shop|tienda)/[^/]+/index\.html$", k)]
    faq = t.get("faq/index.html", "")
    chk = {"Organization (portada)": "Organization" in idx, "WebSite (portada)": '"WebSite"' in idx, "buscador del sitio (SearchAction)": "SearchAction" in idx, "logo y correo en Organization": '"logo"' in idx and '"email"' in idx, "redes (sameAs)": "sameAs" in idx,
           "migas (BreadcrumbList) en categorías": bool(cat) and sum("BreadcrumbList" in h for h in cat) / len(cat) > 0.8, "FAQPage en /faq/": "FAQPage" in faq}
    falta = [k for k, v in chk.items() if not v]
    return r(f"Datos del sitio: {len(chk) - len(falta)}/{len(chk)}; falta: {', '.join(falta) or 'nada'}.", [f"Añadir «{x}»" for x in falta[:3]], {"comprobaciones": chk}, tabla(["Comprobación", "Resultado"], [(k, "sí" if v else "NO") for k, v in chk.items()]))


# ================================================================== PÁGINAS NUEVAS EN VIVO (solo archivos propios del equipo)
def _pagina(titulo, desc, ruta_url, h1, cuerpo, jsonld=None, noindex=False):
    m = marca()
    css = m.get("hoja_estilos", "/assets/style.css")
    canon = f"{sitio()}{ruta_url}"
    ld = "".join(f'<script type="application/ld+json">{json.dumps(x, ensure_ascii=False)}</script>' for x in (jsonld or []))
    logo = f'<img src="{esc(m.get("logo", ""))}" alt="{esc(m["nombre"])}" width="48" height="48" style="border-radius:50%;vertical-align:middle;margin-right:10px">' if m.get("logo") else ""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(titulo)}</title><meta name="description" content="{esc(desc)}"><link rel="canonical" href="{esc(canon)}">
{'<meta name="robots" content="noindex">' if noindex else ''}<meta property="og:type" content="website"><meta property="og:title" content="{esc(titulo)}"><meta property="og:description" content="{esc(desc)}"><meta property="og:url" content="{esc(canon)}">{f'<meta property="og:image" content="{esc(m["logo"])}">' if m.get("logo") else ''}
<link rel="stylesheet" href="{css}">{ld}</head>
<body><header style="padding:16px 20px;border-bottom:1px solid rgba(0,0,0,.08)"><a href="/" style="text-decoration:none;color:inherit;letter-spacing:.12em;text-transform:uppercase">{logo}{esc(m['nombre'])}</a>
<nav style="float:right"><a href="/shop/">Shop · Tienda</a> &nbsp; <a href="/new/">New</a> &nbsp; <a href="/faq/">FAQ</a></nav></header>
<main style="width:100%;max-width:1400px;margin:0 auto;padding:32px 20px"><nav aria-label="Breadcrumb" style="font-size:.85rem;opacity:.7"><a href="/">Home</a> › {esc(h1)}</nav><h1>{esc(h1)}</h1>
{cuerpo}
<p style="margin-top:40px;font-size:.85rem;opacity:.75">{esc(m['promesa_envio'])} · <a href="/policies/shipping/">Shipping</a> · <a href="/policies/returns/">Returns</a> · <a href="mailto:{esc(m['email'])}">{esc(m['email'])}</a></p></main></body></html>
"""


def _tarjetas(ps):
    return '<div class="grid" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:20px;margin:24px 0">' + "".join(
        f'<a class="card" href="/p/{p["id"]}/"><div class="img"><img src="{esc(p["img"])}" alt="{esc(p["name_en"])}" loading="lazy" width="400" height="400"></div><div class="info"><h3>{esc(p["name_en"])}</h3><p>${p["price"]:.2f}</p></div></a>' for p in ps) + "</div>"


def _lista_ld(ps, nombre, url):
    return {"@context": "https://schema.org", "@type": "ItemList", "name": nombre, "url": f"{sitio()}{url}", "itemListElement": [{"@type": "ListItem", "position": i + 1, "url": f"{sitio()}/p/{p['id']}/", "name": p["name_en"]} for i, p in enumerate(ps)]}


def _migas(h1, url):
    return {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [{"@type": "ListItem", "position": 1, "name": "Home", "item": sitio() + "/"}, {"@type": "ListItem", "position": 2, "name": h1, "item": f"{sitio()}{url}"}]}


def _titulo_kw(kw):
    return re.sub(r"\b(And|Or|For|In|Of|The|With|To)\b", lambda x: x.group(1).lower(), tit(kw))


def _slug(t):
    return re.sub(r"[^a-z0-9]+", "-", t.lower().replace("'", "")).strip("-")


@motor("landings_publicar", ES, "Publicador de páginas de búsqueda", "Publica en vivo, con filtro de calidad, las páginas de búsqueda que redactó el Redactor (título ≤65, descripción 70-160, inglés, ≥4 productos reales con foto y enlace de compra, sin título repetido) en /find/ y retira las que dejen de cumplirlo.",
       "propuestas/landings_borradores.json + catálogo → find/*/index.html", "diario", ventas=True)
def landings_publicar():
    m = marca()
    borr = (leer("equipo/propuestas/landings_borradores.json", {}) or {}).get("paginas", [])
    estado = leer("equipo/memoria/landings_publicadas.json", {}) or {}
    byid = {p["id"]: p for p in _vendibles()}
    titulos_existentes = {meta_de(h)["title"].lower() for k, h in todas().items() if not k.startswith("find/")}
    nuevas, rechazadas = 0, collections.Counter()
    for b in borr:
        slug = _slug(b["kw"])
        if slug in estado or len(estado) >= 40 or nuevas >= 5:
            continue
        ps = [byid[i] for i in b.get("productos", []) if i in byid]
        t = f"{_titulo_kw(b['kw'])} | {m['nombre_corto']}"
        d = (f"Shop {b['kw']} at {m['nombre']}. {m['promesa_envio']} {len(ps)} pieces from ${min((p['price'] for p in ps), default=0):.2f}.").replace("..", ".")[:160]
        if len(ps) < 4:
            rechazadas["menos de 4 productos"] += 1
        elif len(t) > 65 or not 70 <= len(d) <= 160:
            rechazadas["título o descripción fuera de medida"] += 1
        elif es_espanol(t + d) or m["nombre_corto"].lower() not in t.lower():
            rechazadas["idioma o marca"] += 1
        elif t.lower() in titulos_existentes:
            rechazadas["título repetido"] += 1
        else:
            estado[slug] = {"kw": b["kw"], "title": t, "meta": d, "h1": _titulo_kw(b["kw"]), "faq": b["faq"], "ids": [p["id"] for p in ps], "creada": HOY}
            nuevas += 1
    publicadas, retiradas = 0, 0
    for slug, e in list(estado.items()):
        ps = [byid[i] for i in e["ids"] if i in byid]
        if len(ps) < 4:  # productos retirados: la página se retira sola
            shutil.rmtree(ruta("find", slug), ignore_errors=True)
            del estado[slug]
            retiradas += 1
            continue
        url = f"/find/{slug}/"
        faq_html = "".join(f"<h3>{esc(q)}</h3><p>{esc(a)}</p>" for q, a in e["faq"])
        precios = [p["price"] for p in ps]
        colores = sorted({color_en(p["color"]) for p in ps if color_en(p["color"])})
        ORD = ["XXS", "XS", "S", "M", "L", "XL", "2XL", "3XL", "4XL", "5XL"]
        tallas = sorted({x for p in ps for x in (p["sizes"] or []) if x in ORD}, key=ORD.index)
        intro = (f"Browse {len(ps)} {e['kw']}: prices from ${min(precios):.2f} to ${max(precios):.2f}" + (f", in {', '.join(colores[:4])}" if colores else "") + (f", sizes {tallas[0]} to {tallas[-1]}" if len(tallas) > 1 else "") +
                 f". Every piece is made to order for {m['nombre']} and ships with tracking.")
        cuerpo = f"<p>{esc(intro)}</p>{_tarjetas(ps)}<h2>Frequently asked questions</h2>{faq_html}<p>Related: " + " · ".join(f'<a href="/find/{k}/">{esc(v["h1"])}</a>' for k, v in list(estado.items())[:6] if k != slug) + "</p><p><a class=\"btn btn-solid\" href=\"/shop/\">See the full shop · Ver toda la tienda</a></p>"
        ld = [_lista_ld(ps, e["h1"], url), _migas(e["h1"], url), {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in e["faq"]]}]
        escribir(f"find/{slug}/index.html", _pagina(e["title"], e["meta"], url, e["h1"], cuerpo, ld))
        publicadas += 1
    if estado:
        hub = "<ul>" + "".join(f'<li><a href="/find/{k}/">{esc(e["h1"])}</a> ({len(e["ids"])} pieces)</li>' for k, e in sorted(estado.items())) + "</ul>"
        escribir("find/index.html", _pagina(f"Shop by search | {m['nombre_corto']}"[:65], f"Find what you are looking for at {m['nombre']}: curated searches with real pieces. {m['promesa_envio']}"[:160], "/find/", "Shop by search", hub, [_migas("Shop by search", "/find/")]))
    escribir("equipo/memoria/landings_publicadas.json", estado)
    return r(f"{publicadas} páginas de búsqueda publicadas en vivo en /find/ ({nuevas} nuevas hoy, {retiradas} retiradas); borradores rechazados: {dict(rechazadas) or 'ninguno'}.", [], {"publicadas": publicadas, "nuevas": nuevas, "retiradas": retiradas, "rechazos": dict(rechazadas)},
             tabla(["Página", "Productos"], [(f"/find/{s}/", len(e["ids"])) for s, e in list(estado.items())[:10]]))


@motor("sitemap_equipo", ES, "Generador del mapa de páginas del equipo", "Genera sitemap-equipo.xml con las páginas de búsqueda que publica el equipo en /find/ (más su índice) para que Google y Bing las descubran, y comprueba que robots.txt lo enlaza.",
       "find/ → sitemap-equipo.xml", "diario", ventas=False)
def sitemap_equipo():
    for f_ in (landings_publicar,):  # garantiza que las páginas existen antes de listarlas
        try:
            f_()
        except Exception:
            pass
    urls = []
    for base in ("find",):
        if os.path.isdir(ruta(base)):
            for d, _, fs in os.walk(ruta(base)):
                if "index.html" in fs:
                    rel = os.path.relpath(d, ruta("."))
                    urls.append(f"{sitio()}/{rel}/")
    urls.sort()
    xml = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(f"<url><loc>{u}</loc><lastmod>{HOY}</lastmod></url>" for u in urls) + "\n</urlset>\n"
    escribir("sitemap-equipo.xml", xml)
    robots = leer("robots.txt", "", texto=True) or ""
    enlazado = "sitemap-equipo.xml" in robots
    return r(f"sitemap-equipo.xml con {len(urls)} páginas; robots.txt {'lo enlaza' if enlazado else 'aún no lo enlaza (lo añade el generador de la tienda en su próxima vuelta)'}.", [] if enlazado else ["Esperar a la próxima vuelta horaria del generador para que robots.txt enlace el mapa"], {"urls": len(urls), "enlazado": enlazado})


@motor("llms_full", ES, "Generador de la guía completa para IA", "Genera /llms-full.txt con las categorías, políticas y las 300 piezas mejor puntuadas (nombre, precio, enlace, descripción corta) para que los asistentes de IA puedan recomendar la marca con datos reales.",
       "catálogo + marca → llms-full.txt", "diario", ventas=True)
def llms_full():
    m, c = marca(), cfg()
    cats = collections.Counter(categoria_en(p["cat"])[1] for p in _vendibles())
    L = [f"# {m['nombre']}", "", f"> {m['descripcion_ia']}", "", f"Company: {c.get('company', '')} · Contact: {m['email']} · Shipping: {m['promesa_envio']} · {m['faq_envio']}", f"Returns: {m['faq_devolucion']}", "", "## Categories"]
    L += [f"- {k} ({v} pieces): {sitio()}/shop/" for k, v in cats.most_common(30)]
    L += ["", "## Products"]
    for p in sorted(_vendibles(), key=puntos, reverse=True)[:300]:
        d = re.split(r"(?<=[.!?])\s", (p["desc_en"] or "").strip())[0][:140]
        L.append(f"- [{p['name_en']}]({sitio()}/p/{p['id']}/) — ${p['price']:.2f} — {d}")
    ch = escribir("llms-full.txt", "\n".join(L) + "\n")
    return r(f"llms-full.txt {'actualizado' if ch else 'al día'}: {min(300, len(_vendibles()))} piezas y {len(cats)} categorías.", [], {"piezas": min(300, len(_vendibles()))})




# ================================================================== sustitutos de lo que otro motor de la web ya publica
@motor("pinterest_tableros_seo", G, "Arquitecto de tableros de Pinterest", "Redacta título, descripción con palabras clave y secciones de cada tablero de la marca, calcula cuántas piezas reales caben en cada uno y comprueba la reclamación del dominio; distinto de los pines de la semana.",
       "marca (tableros) + catálogo + portada", "semanal", ventas=True)
def pinterest_tableros_seo():
    from m_ventas import _tablero
    m = marca()
    plan = leer("equipo/entrada_rigel/pinterest_plan.json", {}) or {}
    tableros = plan.get("tableros") or m.get("tableros", [])
    por = collections.defaultdict(list)
    for p in _vendibles():
        gen, cat = categoria_en(p["cat"])
        por[_tablero(gen, cat, tableros)].append((cat, p))
    out = []
    for t in tableros:
        ps = por.get(t, [])
        cats = collections.Counter(c for c, _ in ps).most_common(8)
        kw = ", ".join(c for c, _ in cats[:3]) or t.lower()
        desc = f"{t}: {kw} by {m['nombre_corto']}. {m['promesa_envio']} {' '.join(m.get('hashtags', [])[:3])}"[:500]
        out.append({"tablero": t, "titulo": f"{t} | {m['nombre_corto']}"[:100], "descripcion": desc, "secciones": [c.title() for c, _ in cats[:6]], "piezas_reales": len(ps), "portada": [p["id"] for _, p in sorted(ps, key=lambda x: puntos(x[1]), reverse=True)[:3]]})
    reclamado = "p:domain_verify" in todas().get("index.html", "")
    propuesta("pinterest_tableros.json", {"fecha": HOY, "dominio_reclamado": reclamado, "tableros": out})
    vacios = [o["tablero"] for o in out if o["piezas_reales"] < 6]
    return r(f"{len(out)} tableros redactados con palabras clave; {len(vacios)} con menos de 6 piezas reales; dominio {'reclamado' if reclamado else 'sin reclamar'} en Pinterest.", [f"Reclamar el dominio en Pinterest (gratis) para activar pines enriquecidos"] if not reclamado else ([f"Reforzar el tablero «{vacios[0]}» ({[o['piezas_reales'] for o in out if o['tablero'] == vacios[0]][0]} piezas)"] if vacios else []),
             {"tableros": len(out), "vacios": vacios, "reclamado": reclamado}, tabla(["Tablero", "Piezas reales", "Secciones"], [(o["tablero"], o["piezas_reales"], ", ".join(o["secciones"][:3])) for o in out]),
             dueno=[] if reclamado else ["Reclamar el dominio en Pinterest (Ajustes → Reclamar) y pegar la etiqueta p:domain_verify"])


@motor("kit_prensa", G, "Redactor del kit de prensa", "Prepara el kit de prensa con datos reales (quiénes somos, categorías, rango de precios, envío), tres correos de presentación (editores de guías de regalo, bloggers de estilo, prensa local) y la lista de fotos aprobadas con logo para adjuntar.",
       "marca + config + catálogo + filtro de fotos", "semanal", ventas=True)
def kit_prensa():
    m, c = marca(), cfg()
    cat = _vendibles()
    precios = [p["price"] for p in cat]
    cats = collections.Counter(categoria_en(p["cat"])[1] for p in cat).most_common(5)
    fotos = [p for p in sorted(cat, key=puntos, reverse=True) if _foto_ok(p)[0]][:6]
    sobre = f"{m['nombre']} is operated by {c.get('company', '')} ({c.get('company_address', '')}). {m['descripcion_ia']} Prices from ${min(precios):.0f} to ${max(precios):.0f}; best-represented categories: {', '.join(x for x, _ in cats)}."
    correos = [("editores de guías de regalo", f"Gift guide suggestion: {fotos[0]['name_en']}", f"Hi, I follow your gift guides. {m['nombre']} makes made-to-order pieces with tracked shipping; the {fotos[0]['name_en']} (${fotos[0]['price']:.0f}) fits your «under ${int(fotos[0]['price'] // 25 * 25 + 25)}» section. Happy to send photos or a sample. {_utm(fotos[0], 'press', 'email', 'giftguide')}"),
               ("bloggers de estilo", f"Collab idea with {m['nombre_corto']}", f"Hi, I like your style content. We would love to send you a piece to style your way, no strings attached; if you like it, a mention is welcome with a clear #gifted tag (FTC). {sitio()}"),
               ("prensa local y nicho", f"New brand: {m['nombre']}", f"Short pitch for your readers: {m['descripcion_ia']} Press photos and facts available at your request. Contact: {m['email']}.")]
    propuesta("kit_prensa.md", f"# {m['nombre']} · kit de prensa ({HOY})\n\n## Sobre la marca\n{sobre}\n\n## Fotos aprobadas (con logo)\n" + "\n".join(f"- {p['name_en']}: {absoluta(p['img'])}" for p in fotos) + "\n\n" + "\n\n".join(f"## Correo para {a}\nAsunto: {b}\n{t}" for a, b, t in correos) +
              "\n\nNorma: enviar uno a uno desde el correo de la marca, nunca en masa; el dueño aprueba cada envío.\n")
    return r(f"Kit de prensa listo: texto real de marca, {len(fotos)} fotos aprobadas y {len(correos)} correos de presentación.", ["Enviar el correo para editores de guías de regalo a 5 medios esta semana (a mano)"], {"fotos": len(fotos), "correos": len(correos)}, sobre)


ES_CAT = {"camisas": "camisas", "camiseta": "camisetas", "chandal-sudaderas": "sudaderas y chándales", "bolsos-carteras": "bolsos y carteras", "ropa-interior": "ropa interior", "abrigo-chaqueta-sueter": "abrigos y chaquetas",
          "polos": "polos", "polo": "polos", "sandalias-chanclas-hombre": "sandalias y chanclas", "sandalias-chanclas": "sandalias y chanclas", "camisetas-blusas-tops": "camisetas y blusas", "batas-pijamas": "pijamas y batas",
          "trajes-bano": "trajes de baño", "banador": "bañadores", "vestidos-monos-petos": "vestidos y monos", "conjuntos": "conjuntos", "falda": "faldas", "gorro-bufanda": "gorros y bufandas", "pantalones": "pantalones",
          "pantalones-cortos": "pantalones cortos", "zapatillas-hombre": "zapatillas", "zapatillas": "zapatillas", "americana-blazer": "americanas", "camisetas-deportivas": "camisetas deportivas", "mallas-leggings": "mallas",
          "leggings": "leggings", "chaqueta-sudadera-sueter": "sudaderas y chaquetas", "decor": "decoración del hogar", "botas-botines-hombre": "botas"}


@motor("huecos_palabras_clave_es", G, "Cazador de búsquedas en español", "Cruza categoría × género de tu catálogo con las páginas en español que ya existen y lista las búsquedas de compra en español (mercado hispano de EE. UU.) con ≥4 productos y sin página propia; el cazador de palabras clave solo mira inglés.",
       "catálogo + páginas /tienda/, /regalos/, /es/", "semanal", ventas=True)
def huecos_palabras_clave_es():
    m = marca()
    textos = " ".join(meta_de(h)["title"].lower() + " " + (meta_de(h)["h1"] and "") for k, h in todas().items() if k.split("/")[0] in ("tienda", "regalos", "es", "colecciones"))
    cnt = collections.Counter()
    for p in catalogo():
        g = {"men": "hombre", "women": "mujer"}.get(genero(p["cat"]), "")
        slug = p["cat"].split("/")[-1]
        if slug in ES_CAT:
            cnt[(ES_CAT[slug], g)] += 1
    filas = []
    for (cat, g), n_ in cnt.items():
        if n_ >= 4:
            kw = f"{cat} de {g}" if g else cat
            if cat.split()[0][:6] not in textos or (g and g not in textos):
                if kw.lower() not in textos:
                    filas.append((kw, n_, f"comprar {kw}", f"{kw} {(m.get('modificadores') or ['regalo'])[0]}"))
    filas.sort(key=lambda x: -x[1])
    propuesta("palabras_clave_es.md", f"# {m['nombre']} · búsquedas en español sin página ({HOY})\n\n" + tabla(["Búsqueda", "Productos", "Intención de compra", "Variante"], filas[:30]) + "\n")
    return r(f"{len(filas)} búsquedas en español con ≥4 productos y sin página propia; la mayor: «{filas[0][0]}» ({filas[0][1]})." if filas else "Las búsquedas en español fuertes ya tienen página.", [f"Crear página en español «{a}» ({b} productos)" for a, b, _, _ in filas[:3]],
             {"huecos": [{"kw": a, "productos": b} for a, b, _, _ in filas[:30]]}, tabla(["Búsqueda", "Productos"], [(a, b) for a, b, _, _ in filas[:10]]))
