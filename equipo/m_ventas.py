"""Puesto VENTAS Y CAPTACIÓN: todo lo que trae clientes y sube pedidos. Solo PROPUESTAS salvo la página 404.
Nada toca precios, pagos, Stripe, cupones, correos a clientes ni publica en redes: eso va por el aviso de Telegram con «🚫 No publicar»."""
import collections
import csv
import io
import json
import re
from urllib.parse import quote

from nucleo import (tit, absoluta, margen, HOY, NOW, categoria_en, catalogo, cfg, color_en, dias_hasta, es_espanol, escribir, http, ia, leer, limpio, marca, meta_de, motor,
                    pagina, paginas_html, propuesta, r, ruta, sitio, tabla)

G = "ventas"


def _rigel(nombre, defecto=None, texto=False):
    return leer(f"equipo/entrada_rigel/{nombre}", defecto, texto=texto)


def _foto_ok(p):
    """Filtro de calidad de redes: solo fotos reales (data/redes_calidad.json) o de modelo; nunca las marcadas como render plano o recorte feo."""
    q = leer("data/redes_calidad.json", {}) or {}
    img = p["img"]
    if q.get(img) is False:
        return False, "descartada por el filtro de calidad"
    if q.get(img) is True:
        return True, "aprobada por el filtro"
    if re.search(r"camera_label=(person|lifestyle|model)", img):
        return True, "foto con modelo"
    return True, "pendiente del filtro (lo pasa la revisión antes de publicar)"


def _vendibles():
    out = []
    for p in catalogo():
        if p["price"] > 0 and p["page"] and p["img"] and p["name_en"] and not es_espanol(p["name_en"]) and p["link"]:
            out.append(p)
    return out


def puntos(p):
    return (p["art"] or 0) * 2 + (p["created"] >= (NOW.strftime("%Y-%m-%d")[:8] + "01") and 1 or 0) - p["rank"] / 400


CLAVES_TABLERO = [("legging", "legging|tights|compression"), ("tights", "legging|tights|compression"), ("hoodie", "hood|jacket|sweat"), ("jacket", "hood|jacket|sweat"), ("sweater", "hood|jacket|sweat"),
                  ("shirt", "shirt|top|tee"), ("top", "shirt|top|tee|bra"), ("sneaker", "sneaker|shoe|footwear"), ("hat", "hat|accessor|essential"), ("bag", "bag|accessor|essential")]


def _tablero(gen, cat, tableros):
    low = [(t, t.lower()) for t in tableros]
    if "decor" in cat or "home" in cat:
        for t, l in low:
            if "decor" in l:
                return t
    mujer = gen.startswith("women")
    def genero_ok(l):
        if mujer:
            return "women" in l or " her" in l or "womenswear" in l
        if gen.startswith("men"):
            return bool(re.search(r"(?<!wo)men", l)) or " him" in l
        return True
    for clave, rx in CLAVES_TABLERO:
        if clave in cat:
            for t, l in low:
                if re.search(rx, l) and genero_ok(l):
                    return t
            for t, l in low:
                if re.search(rx, l):
                    return t
    for t, l in low:
        if genero_ok(l) and (gen.startswith(("men", "women"))):
            return t
    return tableros[0] if tableros else "General"


# ------------------------------------------------------------------ 15. Pinterest
@motor("pines_pinterest", G, "Planificador de Pinterest", "Prepara los pines de la semana (tablero, título, descripción con palabra clave, enlace con UTM) con las reglas de la Dirección y el filtro de calidad de fotos; nada se publica sin el aviso de Telegram.",
       "catálogo + entrada_rigel/pinterest_plan.json + data/redes_calidad.json", ventas=True)
def pines_pinterest():
    m = marca()
    plan = _rigel("pinterest_plan.json", {})
    tableros = plan.get("tableros") or m.get("tableros", [])
    pines, desc = [], collections.Counter()
    sel = sorted(_vendibles(), key=puntos, reverse=True)
    vistos_cat = collections.Counter()
    for p in sel:
        ok, nota = _foto_ok(p)
        gen, cat = categoria_en(p["cat"])
        if not ok or vistos_cat[(gen, cat)] >= 2:
            desc["foto descartada" if not ok else "categoría ya cubierta"] += 1
            continue
        vistos_cat[(gen, cat)] += 1
        tab = _tablero(gen, cat, tableros)
        kw = f"{gen} {cat}".strip()
        url = f"{sitio()}/p/{p['id']}/?utm_source=pinterest&utm_medium=pin&utm_campaign=semana_{HOY}"
        pines.append({"tablero": tab, "titulo": f"{p['name_en']} | {tit(kw)} | {m['nombre_corto']}"[:100],
                      "descripcion": f"{p['name_en']}: {kw} by {m['nombre_corto']}. {m['promesa_envio']} From ${p['price']:.2f}. {' '.join(m.get('hashtags', [])[:4])}"[:500],
                      "imagen": absoluta(p["img"]), "nota_foto": nota, "logo": m.get("logo", ""), "enlace": url, "formato": "vertical 2:3 (1000x1500) con el logo de la marca"})
        if len(pines) >= 15:
            break
    propuesta("pinterest_semana.json", {"fecha": HOY, "reglas": plan.get("reglas", []), "pines": pines})
    return r(f"{len(pines)} pines listos para la semana en {len({x['tablero'] for x in pines})} tableros; {sum(desc.values())} candidatos descartados por calidad o repetición.",
             [f"Pasar los 3 primeros pines por la revisión de redes y programarlos"] if pines else [], {"pines": len(pines), "descartes": dict(desc)},
             tabla(["Tablero", "Pin"], [(x["tablero"], x["titulo"]) for x in pines[:8]]))


# ------------------------------------------------------------------ 16. TikTok / Reels
@motor("ganchos_tiktok", G, "Guionista de TikTok y Reels", "Escribe ganchos y guiones de 15 s en inglés para los productos que aún no tienen guion (los de la Dirección se respetan) con los formatos que mejor funcionan: POV, 3 formas de llevarlo, regalo, detrás de cámaras.",
       "catálogo + entrada_rigel/tiktok_reels_ganchos.md", ventas=True)
def ganchos_tiktok():
    m = marca()
    previos = (_rigel("tiktok_reels_ganchos.md", "", texto=True) or "").lower()
    formatos = m.get("formatos_video", ["POV: {n} changes the whole look.", "3 ways to wear the {n}.", "The gift they will actually keep: {n}.", "Made to order, never mass-produced: {n}."])
    nuevos, i = [], 0
    for p in sorted(_vendibles(), key=puntos, reverse=True):
        if p["name_en"].lower() in previos or not _foto_ok(p)[0]:
            continue
        gancho = formatos[i % len(formatos)].format(n=p["name_en"])
        i += 1
        nuevos.append({"id": p["id"], "gancho": gancho, "guion": f"0-3 s: «{gancho}» en texto grande sobre primer plano | 3-8 s: detalle de tela y cómo queda puesto | 8-13 s: desde ${p['price']:.2f}, {m['promesa_envio'].lower()} | 13-15 s: «Link in bio» + logo {m['nombre_corto']}",
                       "enlace": f"{sitio()}/p/{p['id']}/?utm_source=tiktok&utm_medium=video&utm_campaign=ganchos_{HOY}", "tags": m.get("hashtags", [])[:6]})
        if len(nuevos) >= 12:
            break
    propuesta("tiktok_ganchos_nuevos.json", {"fecha": HOY, "guiones": nuevos})
    return r(f"{len(nuevos)} guiones nuevos de 15 s (los productos con guion de la Dirección no se repiten).", [f"Grabar los 2 mejores: {nuevos[0]['gancho']}"] if nuevos else [], {"guiones": len(nuevos)},
             "\n".join(f"- {x['gancho']}" for x in nuevos[:6]))


# ------------------------------------------------------------------ 17. secuencias de correo
@motor("secuencias_brevo", G, "Redactor de secuencias de correo", "Actualiza los borradores de Brevo (bienvenida, carrito abandonado, recompra a 45/90/180 días) con los productos más fuertes de hoy y las condiciones reales de la web; no envía nada.",
       "catálogo + config (cupón, envío) + entrada_rigel", "semanal", ventas=True)
def secuencias_brevo():
    m, c = marca(), cfg()
    top = sorted(_vendibles(), key=puntos, reverse=True)[:4]
    cupon = next((x for x in c.get("coupons", []) if x.get("for") == "subscribers"), None)
    cab = f"{m['nombre']} — borrador (NO enviado)"
    bloque = "\n".join(f"  - {p['name_en']} — ${p['price']:.2f} — {sitio()}/p/{p['id']}/?utm_source=email&utm_medium=flow" for p in top)
    pasos = [("bienvenida", 0, f"Welcome to {m['nombre_corto']}", "Gracias por unirte" + (f": tu {cupon['percent_off']} % en el primer pedido (código {cupon['code']})" if cupon else "")),
             ("carrito_1", 1, "You left something behind", "Tu selección sigue esperando; envío con seguimiento y reposición o reembolso si llega dañada."),
             ("carrito_2", 3, f"Still thinking about it? Our top picks", "Las piezas más pedidas de la semana."),
             ("recompra_45", 45, "New arrivals picked for you", "Novedades según lo que miraste."),
             ("recompra_90", 90, "We saved you a spot", "Una razón para volver (sin descuentos de precio si no los autoriza el dueño)."),
             ("recompra_180", 180, "It has been a while", "Una última invitación con lo nuevo.")]
    md = [f"# {cab}\n", "Condiciones reales de la web: " + f"{m['promesa_envio']} {m['faq_devolucion']}\n", "Productos de hoy:\n" + bloque + "\n"]
    for k, dia, asunto, nota in pasos:
        md.append(f"## {k} (día {dia})\n- Asunto (EN): {asunto}\n- Nota (ES): {nota}\n- Pie: dirección postal de {c.get('company', '')}, baja en un clic, contacto {m['email']}\n")
    propuesta("brevo_secuencias.md", "\n".join(md))
    return r(f"{len(pasos)} correos de la secuencia actualizados con {len(top)} productos de hoy; cupón {'detectado' if cupon else 'no configurado'}.",
             ["Cargar la secuencia en Brevo como borrador y activarla con el visto bueno del dueño"], {"correos": len(pasos), "cupon": bool(cupon)}, "\n".join(md[:3]))


# ------------------------------------------------------------------ 18. packs y ventas cruzadas
@motor("paquetes_cruzadas", G, "Armador de packs", "Propone «completa el look» y packs de 2 piezas de la misma ocasión comprobando el margen real con la comisión de Stripe (2,9 % + 0,30 $); si el margen no da, propone regalo de envío rápido en lugar de descuento.",
       "catálogo (precio, coste) + entrada_rigel/paquetes_propuestos.json", ventas=True)
def paquetes_cruzadas():
    cat = [p for p in _vendibles() if p["cost"]]
    base = collections.defaultdict(list)
    for p in sorted(cat, key=puntos, reverse=True):
        base[categoria_en(p["cat"])[0]].append(p)
    complementos = {"hats and scarves", "bags and wallets", "slides and sandals", "sneakers", "home decor"}
    packs = []
    for gen, ps in base.items():
        cores = [p for p in ps if categoria_en(p["cat"])[1] not in complementos][:6]
        comps = [p for p in ps if categoria_en(p["cat"])[1] in complementos][:6]
        for a, b in zip(cores, comps):
            suma = a["price"] + b["price"]
            margen_usd = margen(a) + margen(b)
            desc_max = max(0.0, (margen_usd - 0.12 * suma) / suma * 100)  # deja al menos un 12 % de margen sobre el precio
            margen_usd = round(margen_usd, 2)
            packs.append({"piezas": [a["id"], b["id"]], "nombres": [a["name_en"], b["name_en"]], "suma": round(suma, 2), "margen_usd": margen_usd,
                          "descuento_maximo_pct": round(min(desc_max, 10), 1), "propuesta": ("pack con " + f"{min(desc_max, 10):.0f} % de descuento" if desc_max >= 3 else "sin descuento: regalo de envío rápido o tarjeta de gracias")})
    previos = (_rigel("paquetes_propuestos.json", {}) or {}).get("packs", [])
    propuesta("packs_propuestos.json", {"fecha": HOY, "nota": "Solo propuesta: los precios y descuentos los decide el dueño.", "packs": packs[:30]})
    viables = sum(1 for k in packs if k["descuento_maximo_pct"] >= 3)
    return r(f"{len(packs)} packs propuestos ({viables} con margen para descuento); la Dirección había propuesto {len(previos)}.",
             [f"Decidir si probar el pack «{packs[0]['nombres'][0]} + {packs[0]['nombres'][1]}»"] if packs else [], {"packs": len(packs), "con_margen": viables},
             tabla(["Pack", "Suma USD", "Margen USD", "Propuesta"], [(" + ".join(k["nombres"]), k["suma"], k["margen_usd"], k["propuesta"]) for k in packs[:8]]))


# ------------------------------------------------------------------ 19. qué empujar esta semana
@motor("empuje_semana", G, "Selector de la semana", "Elige los 12 productos que merecen más empuje esta semana: puntuación de atractivo, novedad, foto real, margen y variedad de categorías; los envía a las redes y al correo como lista (no publica).",
       "catálogo + entrada_rigel/empujar_esta_semana.json + medición propia", ventas=True)
def empuje_semana():
    vistas = ((leer("data/medicion/resumen.json", {}) or {}).get("hoy", {}) or {}).get("productos_mas_vistos", []) or []
    vistos = {n.lower(): v for n, v in vistas}
    sel, cats = [], collections.Counter()
    for p in sorted(_vendibles(), key=lambda p: puntos(p) + vistos.get(p["name_es"].lower(), 0) * 0.3, reverse=True):
        cat = categoria_en(p["cat"])[1]
        if cats[cat] >= 2 or not _foto_ok(p)[0]:
            continue
        sel.append({"id": p["id"], "nombre": p["name_en"], "precio": p["price"], "categoria": cat, "margen_usd": margen(p)})
        cats[cat] += 1
        if len(sel) >= 12:
            break
    propuesta("empuje_semana.json", {"fecha": HOY, "destacar": sel})
    return r(f"{len(sel)} productos para empujar esta semana en {len(cats)} categorías.", [f"Destacar «{sel[0]['nombre']}» en portada, correo y redes"] if sel else [], {"destacar": sel},
             tabla(["Producto", "Precio", "Categoría", "Margen USD"], [(s["nombre"], s["precio"], s["categoria"], s["margen_usd"]) for s in sel]))


# ------------------------------------------------------------------ 20. coherencia de precios (solo propuesta)
@motor("precios_coherencia", G, "Revisor de precios", "Compara cada precio con la mediana de su categoría y con el coste real (Stripe incluido): señala precios atípicos y pérdidas. Solo propone; nunca cambia un precio.",
       "catálogo (precio, coste)", ventas=True)
def precios_coherencia():
    por = collections.defaultdict(list)
    for p in catalogo():
        if p["price"] > 0:
            por[p["cat"]].append(p)
    atipicos, perdida = [], []
    for cat, ps in por.items():
        pr = sorted(x["price"] for x in ps)
        med = pr[len(pr) // 2]
        for p in ps:
            if len(ps) >= 5 and (p["price"] > med * 1.8 or p["price"] < med * 0.55):
                atipicos.append((p["name_en"], p["price"], round(med, 2), cat))
            if p["cost"] and margen(p) < 0:
                perdida.append((p["name_en"], p["price"], round(p["cost"] + p["ship"], 2)))
    propuesta("precios_revision.md", "# Revisión de precios (solo propuesta; el dueño decide)\n\n## Atípicos\n" + tabla(["Producto", "Precio", "Mediana categoría", "Categoría"], atipicos[:40]) +
              "\n\n## Venta con pérdida tras Stripe\n" + tabla(["Producto", "Precio", "Coste + envío"], perdida[:40]) + "\n")
    return r(f"{len(atipicos)} precios atípicos frente a su categoría; {len(perdida)} productos que pierden dinero tras la comisión de Stripe.",
             ([f"Revisar {len(perdida)} productos con pérdida (propuesta en equipo/propuestas/precios_revision.md)"] if perdida else []) + ([f"Revisar {len(atipicos)} precios atípicos"] if atipicos else []),
             {"atipicos": len(atipicos), "perdida": len(perdida)}, dueno=["Decidir los precios de los productos con pérdida (el equipo no cambia precios)."] if perdida else [])


# ------------------------------------------------------------------ 21. fechas clave
FECHAS = [("Black Friday / Cyber Monday", 11, 27), ("Navidad", 12, 25), ("Año Nuevo", 1, 1), ("San Valentín", 2, 14), ("Día de la Madre (EE. UU.)", 5, 10),
          ("Día del Padre (EE. UU.)", 6, 21), ("4 de julio", 7, 4), ("Vuelta al cole", 8, 15), ("Halloween", 10, 31), ("Acción de Gracias", 11, 26)]


@motor("fechas_clave", G, "Calendario de ventas", "Calcula cuántos días faltan para cada fecha de compra fuerte en EE. UU. y la fecha límite de pedido para llegar a tiempo (con los plazos reales de confección y entrega de la web).",
       "fecha actual + plazos de envío de la web", ventas=True)
def fechas_clave():
    m = marca()
    plazo = m.get("plazo_max_dias", 22)
    filas, prox = [], []
    for n, mes, dia in FECHAS:
        d = dias_hasta(mes, dia)
        limite = d - plazo
        filas.append((n, d, f"faltan {limite} días" if limite > 0 else "ya no llega: vender como «regalo digital» o «próxima temporada»"))
        if 0 < d <= 60:
            prox.append((n, d, limite))
    filas.sort(key=lambda x: x[1])
    acc = [f"{n}: pedido límite en {l} días; preparar página de regalos y correo" if l > 0 else f"{n}: ya no llega con entrega física; cambiar el mensaje" for n, d, l in prox[:3]]
    return r(f"Próxima fecha fuerte: {filas[0][0]} en {filas[0][1]} días; {len(prox)} fechas en los próximos 60 días.", acc, {"fechas": filas}, tabla(["Fecha", "Días", "Fecha límite de pedido"], filas))


# ------------------------------------------------------------------ 22. respuestas para foros
@motor("respuestas_foros", G, "Redactor de respuestas útiles", "Prepara respuestas honestas y útiles (con aviso de que somos la marca, sin enlaces forzados) a las preguntas típicas de Reddit/Quora de este sector; las publica una persona.",
       "preguntas tipo del sector + catálogo", "semanal", ventas=True)
def respuestas_foros():
    m = marca()
    L = [f"# {m['nombre']} · respuestas útiles para foros (borrador; las publica una persona)\n",
         "Reglas: decir que trabajamos en la marca, aportar valor primero, un solo enlace solo si lo piden, nunca spam.\n"]
    n = 0
    for q, a in m.get("preguntas_foros", []):
        top = sorted(_vendibles(), key=puntos, reverse=True)[0]
        L.append(f"## {q}\n{a}\n\n_Divulgación_: «Trabajo en {m['nombre_corto']}; si quieres un ejemplo concreto, tenemos el {top['name_en']}.»\n")
        n += 1
    propuesta("respuestas_foros.md", "\n".join(L))
    return r(f"{n} respuestas útiles redactadas, todas con divulgación.", ["Publicar 1 respuesta útil por día en el foro con más preguntas"] if n else [], {"respuestas": n}, "\n".join(L[2:6]))


# ------------------------------------------------------------------ 23. creadores y alianzas
@motor("creadores_alianzas", G, "Buscador de alianzas", "Redacta mensajes personalizados de colaboración (canje de producto o afiliación) por segmento de creador y lista directorios/medios donde pedir inclusión, usando la lista de la Dirección.",
       "catálogo + entrada_rigel (micro_creadores, directorios_alianzas)", "semanal", ventas=True)
def creadores_alianzas():
    m = marca()
    dir_ = _rigel("directorios_alianzas.md", "", texto=True)
    prods = sorted(_vendibles(), key=puntos, reverse=True)[:3]
    msgs = []
    for seg in m.get("segmentos_creadores", []):
        msgs.append(f"## {seg}\nHi! I love your content about {seg}. I work at {m['nombre']} and thought our {prods[0]['name_en']} could fit your style. "
                    f"Would you like us to send you a piece to try, with no obligation? If you like it, we can talk about an affiliate link. — {m['nombre_corto']} team, {m['email']}\n")
    propuesta("creadores_mensajes.md", f"# {m['nombre']} · mensajes de colaboración (borrador; se envían a mano)\n\n" + "\n".join(msgs) + "\n\n## Directorios y alianzas de la Dirección\n" + dir_[:2500])
    return r(f"{len(msgs)} mensajes de colaboración por segmento + {dir_.count('http')} enlaces de directorios de la Dirección.", ["Enviar 5 mensajes a micro-creadores esta semana (a mano)"] if msgs else [], {"mensajes": len(msgs)})


# ------------------------------------------------------------------ 24. conversión de fichas
@motor("cro_fichas", G, "Auditor de conversión", "Revisa lo que ve un cliente en cada ficha (botón de comprar visible, precio, tallas, envío, devolución, foto, confianza) y puntúa de 0 a 10; lista las 10 fichas más débiles.",
       "p/*/index.html", ventas=True, pesado=True)
def cro_fichas():
    filas, faltan = [], collections.Counter()
    for p in catalogo():
        h = pagina(p["id"])
        if not h:
            continue
        t = limpio(h).lower()
        chk = {"botón de comprar": "buy now" in t or "comprar" in t and "buy.stripe.com" in h, "precio": bool(re.search(r"\$\d", t)), "tallas": bool(p["sizes"]) or "decor" in p["cat"],
               "foto": "<img" in h, "envío": "shipping" in t or "envío" in t, "datos de producto (JSON-LD)": "application/ld+json" in h, "enlace de pago": "buy.stripe.com" in h}
        pts = round(10 * sum(chk.values()) / len(chk), 1)
        for k, v in chk.items():
            if not v:
                faltan[k] += 1
        filas.append((pts, p["name_en"], ", ".join(k for k, v in chk.items() if not v)))
    filas.sort()
    media = sum(f[0] for f in filas) / max(1, len(filas))
    return r(f"Nota media de conversión {media:.1f}/10 en {len(filas)} fichas; lo que más falta: " + (", ".join(f"{k} ({v})" for k, v in faltan.most_common(3)) or "nada") + ".",
             [f"Arreglar «{k}» en {v} fichas" for k, v in faltan.most_common(2)], {"media": round(media, 2), "faltas": dict(faltan)}, tabla(["Nota", "Ficha más débil", "Falta"], filas[:10]))


# ------------------------------------------------------------------ 25. captación: formulario de suscripción
@motor("captacion_formulario", G, "Vigilante de la captación de correos", "Comprueba que el formulario de suscripción (Brevo) está configurado, que su dirección responde y que aparece en la portada y en las fichas; sin formulario no se captan clientes.",
       "config (newsletter) + páginas + petición al formulario", ventas=True)
def captacion_formulario():
    c = cfg().get("newsletter", {})
    urls = [c.get("brevo_form_url_en"), c.get("brevo_form_url_es")]
    conf = [u for u in urls if u]
    vivos = 0
    for u in conf:
        if http(u, 10)["estado"] == 200:
            vivos += 1
    home = leer("index.html", "", texto=True)
    ficha = pagina(catalogo()[0]["id"]) if catalogo() else ""
    en_home = "subForm" in home or "sibforms" in home or 'type="email"' in home
    en_ficha = "subForm" in ficha or 'type="email"' in ficha
    acc, dueno = [], []
    if not conf:
        acc.append("No hay formulario de Brevo configurado: no se captan correos")
        dueno.append("Crear en Brevo el formulario de suscripción (inglés y español) y pasar su dirección al equipo; ahora no se captan correos.")
    elif vivos < len(conf):
        acc.append(f"{len(conf) - vivos} formulario(s) de Brevo no responden")
    if not en_home:
        acc.append("La portada no muestra el formulario de suscripción")
    return r(f"Formularios configurados: {len(conf)}; responden: {vivos}; en portada: {'sí' if en_home else 'NO'}; en fichas: {'sí' if en_ficha else 'NO'}.", acc, {"configurados": len(conf), "vivos": vivos, "portada": en_home, "ficha": en_ficha}, dueno=dueno)


# ------------------------------------------------------------------ 26. enlaces con UTM
@motor("utm_canales", G, "Etiquetador de enlaces", "Genera la hoja de enlaces con etiquetas UTM (Pinterest, TikTok, Instagram, correo, foros, creadores) para los 20 productos más fuertes: así Cloudflare y las medidas saben de dónde viene cada visita.",
       "catálogo", "semanal", ventas=True)
def utm_canales():
    canales = [("pinterest", "pin"), ("tiktok", "video"), ("instagram", "bio"), ("email", "flow"), ("reddit", "answer"), ("creator", "affiliate")]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["producto", "canal", "medio", "url"])
    n = 0
    for p in sorted(_vendibles(), key=puntos, reverse=True)[:20]:
        for src, med in canales:
            w.writerow([p["name_en"], src, med, f"{sitio()}/p/{quote(p['id'])}/?utm_source={src}&utm_medium={med}&utm_campaign=evergreen"])
            n += 1
    propuesta("utm_enlaces.csv", buf.getvalue())
    return r(f"{n} enlaces con etiquetas para {len(canales)} canales y 20 productos.", [], {"enlaces": n})


# ------------------------------------------------------------------ 34. página 404 de venta (aplica en vivo)
@motor("pagina_404", G, "Rescatador de visitas perdidas", "Mantiene una página 404 con la marca que, en vez de dejar al cliente en un callejón sin salida, le enseña los productos más fuertes y la tienda (se publica en vivo: es un archivo nuevo y no toca nada existente).",
       "catálogo → 404.html", ventas=True)
def pagina_404():
    m = marca()
    top = sorted(_vendibles(), key=puntos, reverse=True)[:8]
    tarjetas = "".join(f'<a class="card" href="/p/{p["id"]}/"><div class="img"><img src="{p["img"]}" alt="{p["name_en"]}" loading="lazy"></div><div class="info"><h3>{p["name_en"]}</h3><p>${p["price"]:.2f}</p></div></a>' for p in top)
    css = m.get("hoja_estilos", "/assets/style.css")
    html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex">
<title>Page not found · Página no encontrada — {m['nombre']}</title><link rel="stylesheet" href="{css}"></head>
<body><main style="max-width:1100px;margin:0 auto;padding:48px 20px;text-align:center">
<p style="letter-spacing:.2em;text-transform:uppercase">{m['nombre']}</p>
<h1>We could not find that page · No encontramos esa página</h1>
<p>It may have moved. These pieces are loved right now · Puede que se haya movido. Estas piezas gustan mucho ahora:</p>
<div class="grid" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:20px;margin:32px 0">{tarjetas}</div>
<p><a class="btn btn-solid" href="/">Visit the shop · Ir a la tienda</a></p></main></body></html>
"""
    cambio = escribir("404.html", html)
    return r(f"404.html {'actualizada' if cambio else 'al día'} con {len(top)} productos destacados.", [], {"productos": len(top)})
