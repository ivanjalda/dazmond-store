"""OLA 150 · parte 1 — RETENCIÓN, CORREO, MARKETPLACES y lo que propuso la capa de evolución.
Todo son PROPUESTAS (archivos en equipo/propuestas/): nada toca precios, pagos, Stripe, cupones, correos a clientes ni publica en redes."""
import collections
import csv
import io
import json
import os
import re
import statistics
from datetime import datetime

from nucleo import (HOY, NOW, absoluta, categoria_en, catalogo, cfg, color_en, doh, escribir, familia, fichas_html, gh, http, ia, leer, margen, marca, meta_de, motor,
                    otras_html, paginas_html, propuesta, r, ruta, sitio, tabla, tit, todas)
from m_ventas import _vendibles, puntos, _foto_ok

G, O, GU = "ventas", "observatorio", "guardia"


def _top(n=4, **f):
    fam = f.get("fam")
    out = [p for p in sorted(_vendibles(), key=puntos, reverse=True) if _foto_ok(p)[0] and (not fam or familia(p["cat"]) == fam)]
    return out[:n]


def _utm(p, fuente, medio, camp):
    return f"{sitio()}/p/{p['id']}/?utm_source={fuente}&utm_medium={medio}&utm_campaign={camp}"


def _pie():
    c = cfg()
    return f"Pie obligatorio: {c.get('company', '')}, {c.get('company_address', '')}; baja en un clic; contacto {marca()['email']}."


# ------------------------------------------------------------------ 1. encuesta de salida
@motor("encuesta_baja", G, "Redactor de la encuesta de salida", "Redacta la encuesta de una sola pregunta para quien se da de baja o abandona el carrito, con una respuesta automática por motivo basada en las políticas reales de la web (propuesta de evolución).",
       "políticas de la web (config) + catálogo", "semanal", ventas=True)
def encuesta_baja():
    m = marca()
    cats = collections.Counter(categoria_en(p["cat"])[1] for p in _vendibles()).most_common(3)
    motivos = [("precio", "Too expensive", f"Todo se hace bajo pedido con envío incluido ({m['promesa_envio']}). Mostrar las 3 piezas de entrada de gama del mismo negocio."),
               ("envio", "Delivery takes too long", m["faq_envio"]),
               ("talla", "Not sure about my size", "Enviar la guía de tallas de la categoría que vio y recordar: " + m["faq_devolucion"]),
               ("estilo", "I did not find my style", "Enviar las 3 categorías más grandes: " + ", ".join(c for c, _ in cats)),
               ("correos", "Too many emails", "Ofrecer el resumen semanal en vez del diario (solo propuesta; la decide el dueño)."),
               ("otro", "Something else", "Respuesta abierta leída por una persona.")]
    md = [f"# {m['nombre']} · encuesta de salida de una pregunta ({HOY})", "", "Pregunta (EN): **What would have made you stay?** · (ES): ¿Qué te habría hecho quedarte?", ""]
    md += [f"- `{k}` — «{op}» → respuesta automática propuesta: {resp}" for k, op, resp in motivos]
    md += ["", _pie(), "", "Cómo medirla: un enlace por opción con `?utm_source=email&utm_medium=encuesta&utm_content=<motivo>`; el motivo que más se repite manda en la agenda de la semana.", "", f"— {m['equipo']}"]
    propuesta("encuesta_baja.md", "\n".join(md))
    return r(f"Encuesta de salida lista: {len(motivos)} motivos con respuesta automática basada en las políticas reales.", ["Cargar la encuesta en Brevo (enlace de baja) tras el visto bueno del dueño"], {"motivos": [k for k, _, _ in motivos]}, "\n".join(md[3:9]))


# ------------------------------------------------------------------ 2. hitos del cliente
CUIDADOS = {"tops": "wash cold, inside out, hang dry to keep the print crisp", "outer": "wash cold, zip up, tumble dry low or hang dry", "bottoms": "wash cold with similar colours, do not wring",
            "dress": "hand wash or gentle cycle, hang to dry", "shoes": "wipe clean with a damp cloth, air dry away from heat", "acc": "spot clean and store flat",
            "swim": "rinse in cold water after use, never tumble dry", "under": "gentle cycle in a wash bag", "home": "wipe with a soft damp cloth", "otros": "follow the care label"}


@motor("hitos_cliente", G, "Redactor de hitos del cliente", "Redacta los mensajes posteriores a la compra (día 3 seguimiento, día 12 entrega y cuidado, día 30 reseña y recompra de la misma marca) con consejos de cuidado por tipo de prenda y piezas complementarias reales.",
       "catálogo + políticas + plazos de envío de la web", "semanal", ventas=True)
def hitos_cliente():
    m = marca()
    familias = collections.Counter(familia(p["cat"]) for p in _vendibles())
    piezas = {}
    for f in [x for x, _ in familias.most_common(6) if x != "otros"]:
        piezas[f] = {"cuidado": CUIDADOS.get(f, CUIDADOS["otros"]), "recompra": [{"id": p["id"], "nombre": p["name_en"], "enlace": _utm(p, "email", "hito_30", "recompra")} for p in _top(3, fam=f)]}
    hitos = [{"dia": 3, "asunto": "Your order is in production", "texto": f"Confirmación y qué esperar: {m['faq_envio']}"},
             {"dia": 12, "asunto": "Care tips for your new piece", "texto": "Consejo de cuidado según la familia de prenda (ver `piezas`) y cómo contactar: " + m["email"]},
             {"dia": 30, "asunto": "How is it fitting?", "texto": "Pedir reseña honesta (sin incentivo que obligue a opinar bien) y mostrar 3 piezas complementarias de la misma marca."}]
    propuesta("hitos_cliente.json", {"fecha": HOY, "reglas": ["No enviar sin visto bueno del dueño", "Cada mensaje lleva baja en un clic y la dirección postal", "Solo piezas de este negocio"], "hitos": hitos, "piezas": piezas})
    return r(f"3 hitos postcompra redactados con cuidado y recompra para {len(piezas)} familias de prenda.", ["Activar el hito del día 30 en Brevo como borrador (reseña + recompra)"] if piezas else [], {"familias": len(piezas)},
             tabla(["Día", "Asunto"], [(h["dia"], h["asunto"]) for h in hitos]))


# ------------------------------------------------------------------ 3. reenganche
@motor("secuencia_reenganche", G, "Redactor de reenganche", "Redacta 3 correos para suscriptores que llevan 30 días sin abrir (novedades reales, sin rebajas de precio) y la regla de limpieza a los 60 días para proteger la entrega de los correos.",
       "catálogo (novedades) + config", "semanal", ventas=True)
def secuencia_reenganche():
    m = marca()
    nuevos = sorted([p for p in _vendibles() if _foto_ok(p)[0]], key=lambda p: (p["created"], puntos(p)), reverse=True)[:4]
    pasos = [(30, "It has been a while — here is what is new", "Cuatro novedades reales de los últimos días"), (37, "Still want to hear from us?", "Pregunta directa: un clic para seguir o para bajar la frecuencia"),
             (45, "Last note before we say goodbye", "Aviso honesto de que se le dará de baja el día 60 si no hay interacción")]
    md = [f"# {m['nombre']} · reenganche a 30 días ({HOY})", "", "Novedades a mostrar:"] + [f"- {p['name_en']} (${p['price']:.2f}) — {_utm(p, 'email', 'reenganche', 'dia30')}" for p in nuevos] + [""]
    md += [f"## Día {d}: {a}\n{n_}\n" for d, a, n_ in pasos] + ["Regla de limpieza: sin aperturas ni clics a los 60 días → archivar el contacto (mejora la entrega a la bandeja principal).", "", _pie()]
    propuesta("reenganche.md", "\n".join(md))
    return r(f"3 correos de reenganche listos con {len(nuevos)} novedades reales.", ["Crear la automatización en Brevo como borrador"], {"novedades": [p["id"] for p in nuevos]}, "\n".join(md[:8]))


# ------------------------------------------------------------------ 4. segmentos
@motor("segmentos_intereses", G, "Segmentador de intereses", "Propone segmentos de la lista de correo por interés (hombre, mujer, regalos, hogar…) a partir de lo que de verdad vende la web, con la etiqueta de Brevo y 4 piezas por segmento para un envío distinto.",
       "catálogo + categorías", "semanal", ventas=True)
def segmentos_intereses():
    seg = collections.defaultdict(list)
    for p in _vendibles():
        g = {"men": "mens", "women": "womens"}.get(__import__("nucleo").genero(p["cat"]), "home" if familia(p["cat"]) == "home" else "unisex")
        seg[g].append(p)
    out = []
    for k, ps in sorted(seg.items(), key=lambda kv: -len(kv[1])):
        cats = collections.Counter(categoria_en(p["cat"])[1] for p in ps).most_common(3)
        tops = sorted(ps, key=puntos, reverse=True)[:4]
        out.append({"segmento": k, "productos": len(ps), "atributo_brevo": f"INTERES={k}", "categorias": [c for c, _ in cats], "envio_semanal": [p["id"] for p in tops]})
    propuesta("segmentos_correo.json", {"fecha": HOY, "nota": "Etiquetar al suscribirse según la página de origen (?interes=...)", "segmentos": out})
    return r(f"{len(out)} segmentos propuestos con piezas reales; el mayor: {out[0]['segmento']} ({out[0]['productos']} productos).", ["Añadir el campo INTERES al formulario de Brevo"] if out else [], {"segmentos": len(out)},
             tabla(["Segmento", "Productos", "Categorías"], [(s["segmento"], s["productos"], ", ".join(s["categorias"])) for s in out]))


# ------------------------------------------------------------------ 5. mensaje de salida
@motor("formulario_salida", G, "Diseñador del mensaje de salida", "Prepara el código listo para pegar de un mensaje al salir sin comprar (recurso gratuito + formulario real de Brevo) sin tocar precios; lo guarda como propuesta porque cambia la portada.",
       "config.newsletter + cupones + marca", "semanal", ventas=True)
def formulario_salida():
    m, c = marca(), cfg()
    nl = c.get("newsletter") or {}
    url = nl.get("brevo_form_url_en") or nl.get("brevo_form_url_es") or ""
    cupon = next((x for x in c.get("coupons", []) if x.get("for") == "subscribers"), None)
    texto = f"Before you go: get the {m['nombre_corto']} style & size guide free" + (f" and your {cupon['percent_off']}% welcome code" if cupon else "")
    js = ("<script>(function(){var k='exit_"+m["nombre_corto"].lower().replace(" ", "_")+"';if(localStorage.getItem(k))return;var s=false;document.addEventListener('mouseout',function(e){if(s||e.clientY>0)return;s=true;localStorage.setItem(k,'1');"
          "var d=document.createElement('div');d.setAttribute('role','dialog');d.style.cssText='position:fixed;inset:0;background:rgba(0,0,0,.6);display:flex;align-items:center;justify-content:center;z-index:9999';"
          f"d.innerHTML='<div style=\"background:#fff;color:#111;max-width:420px;padding:28px;text-align:center\"><p>{texto}</p><a href=\"{url}\" style=\"display:inline-block;padding:12px 22px;background:#000;color:#fff\">Get it free</a><p><a href=\"#\" id=\"x\">No thanks</a></p></div>';"
          "document.body.appendChild(d);d.querySelector('#x').onclick=function(e){e.preventDefault();d.remove()}})})();</script>")
    propuesta("salida_intencion.html", f"<!-- {m['nombre']} · mensaje de salida (PROPUESTA, no aplicado) · {HOY} -->\n{js}\n")
    return r("Mensaje de salida listo para pegar" + (" con el formulario real de Brevo." if url else ": falta el formulario de Brevo en la configuración."), ["Pegar `equipo/propuestas/salida_intencion.html` en la portada tras el visto bueno"] if url else ["Configurar primero el formulario de Brevo"],
             {"formulario": bool(url), "cupon": bool(cupon)}, texto, dueno=[] if url else ["Crear el formulario de suscripción en Brevo (sin él no se captan correos)"])


# ------------------------------------------------------------------ 6. comisión de afiliados propia
@motor("afiliados_comision", G, "Calculador del programa de afiliados", "Calcula, con el margen real (Stripe incluido), la comisión máxima que la marca puede pagar por categoría sin perder dinero y redacta las condiciones de un programa de afiliados propio con aviso de divulgación.",
       "catálogo (precio, coste, envío)", "semanal", ventas=True)
def afiliados_comision():
    m = marca()
    por = collections.defaultdict(list)
    for p in _vendibles():
        mg = margen(p)
        if mg is not None and p["price"] > 0:
            por[categoria_en(p["cat"])[1]].append(mg / p["price"] * 100)
    filas = []
    for cat, v in por.items():
        if len(v) >= 3:
            mediano = statistics.median(v)
            filas.append((cat, len(v), round(mediano, 1), max(0.0, round(min(15.0, mediano * 0.35), 1))))
    filas.sort(key=lambda x: -x[3])
    viables = [f for f in filas if f[3] >= 5]
    propuesta("afiliados_programa.md", f"# {m['nombre']} · programa de afiliados propio ({HOY})\n\nComisión = 35 % del margen mediano de la categoría (máx. 15 %), solo sobre pedidos pagados y no devueltos.\n\n" +
              tabla(["Categoría", "Productos", "Margen mediano %", "Comisión máx. %"], filas) +
              "\n\nCondiciones: cookie de 30 días · sin autocompra · el afiliado debe indicar «enlace de afiliado» en cada publicación (norma FTC) · pagos manuales tras 30 días · el dueño aprueba cada afiliado.\n")
    return r(f"{len(viables)} de {len(filas)} categorías permiten una comisión ≥5 % sin perder dinero.", [f"Ofrecer afiliación en «{viables[0][0]}» al {viables[0][3]} %"] if viables else ["Subir margen antes de ofrecer afiliación"], {"categorias": [{"cat": a, "n": b, "margen_pct": c, "comision_pct": d} for a, b, c, d in filas]},
             tabla(["Categoría", "Margen %", "Comisión máx. %"], [(a, c, d) for a, _, c, d in filas[:10]]))


# ------------------------------------------------------------------ 7. comparadores y escaparates gratuitos
@motor("listados_comparadores", G, "Revisor de escaparates gratuitos", "Comprueba en vivo que el catálogo está accesible y fresco para cada escaparate gratuito (Google, Bing, Pinterest, Meta, TikTok) y que la web tiene las verificaciones de dominio puestas (propuesta de evolución).",
       "feeds publicados + verificaciones del dominio", "semanal", ventas=True)
def listados_comparadores():
    base = sitio()
    feeds = [x for x in ("feeds/catalogo-en.xml", "feeds/catalogo-es.xml") if os.path.exists(ruta(x))]
    estado = {}
    for f in feeds:
        rr = http(f"{base}/{f}", 12)
        estado[f] = {"http": rr["estado"], "items_vistos": len(re.findall(r"<item>|<entry>", rr["cuerpo"])), "ultima_modificacion": rr["cab"].get("Last-Modified", "")}
    idx = (todas().get("index.html") or "")
    raiz = os.listdir(ruta("."))
    verif = {"Google (Search Console)": any(re.match(r"google[0-9a-f]+\.html$", x) for x in raiz) or "google-site-verification" in idx,
             "Bing": "msvalidate.01" in idx or os.path.exists(ruta("BingSiteAuth.xml")), "Pinterest": "p:domain_verify" in idx or any(x.startswith("pinterest-") for x in raiz),
             "Meta (dominio)": "facebook-domain-verification" in idx, "TikTok": any(x.lower().startswith("tiktok") for x in raiz) or "tiktok-developers-site-verification" in idx}
    faltan = [k for k, v in verif.items() if not v]
    ok_feed = all(v["http"] == 200 for v in estado.values()) if estado else False
    sin_red = bool(estado) and all(v["http"] == 0 for v in estado.values())
    md = tabla(["Escaparate", "Verificación del dominio"], [(k, "sí" if v else "FALTA") for k, v in verif.items()]) + "\n\n" + tabla(["Catálogo", "HTTP", "Artículos vistos"], [(k, v["http"], v["items_vistos"]) for k, v in estado.items()])
    return r(f"Catálogos {'accesibles' if ok_feed else ('sin red en esta vuelta' if sin_red else 'con problemas')}; verificaciones de dominio que faltan: {', '.join(faltan) or 'ninguna'}.",
             [f"Verificar el dominio en {x} (gratis) para activar el escaparate gratuito" for x in faltan[:3]], {"feeds": estado, "verificaciones": verif}, md,
             dueno=[f"Verificar el dominio en {x}" for x in faltan[:3]])


# ------------------------------------------------------------------ 8. límites de los marketplaces
LIM = {"amazon": ("item_name", 200), "ebay": ("*Title", 80), "walmart": (None, 200), "etsy": ("title", 140), "tiktok_shop": ("Product Name", 255), "target": (None, 150)}


def _csv(path):
    try:
        t = open(path, encoding="utf-8-sig", errors="replace").read()
    except OSError:
        return [], []
    dial = ";" if t[:2000].count(";") > t[:2000].count(",") else ","
    rd = csv.DictReader(io.StringIO(t), delimiter=dial)
    return rd.fieldnames or [], list(rd)


@motor("marketplace_limites", G, "Revisor de fichas de marketplaces", "Lee los CSV de marketplaces/ y comprueba límites reales de cada plataforma (largo del título, imagen, precio, descripción) antes de subirlos: lo que sobrepasa el límite se rechaza al importar.",
       "marketplaces/*.csv", "diario", ventas=True)
def marketplace_limites():
    base = ruta("marketplaces")
    if not os.path.isdir(base):
        return r("Este negocio aún no genera CSV de marketplaces: nada que revisar.", [], {"plataformas": 0})
    res, acciones = {}, []
    for f in sorted(os.listdir(base)):
        if not f.endswith(".csv") or f in ("excluidas.csv", "meta_catalog.csv"):
            continue
        clave = f[:-4]
        cab, filas = _csv(os.path.join(base, f))
        col_t = next((c for c in cab if c.lower().lstrip("*") in ("title", "item_name", "product name", "productname", "product_name")), LIM.get(clave, (None,))[0])
        lim = LIM.get(clave, (None, 200))[1]
        largos = [x for x in filas if col_t and len(x.get(col_t, "")) > lim]
        col_i = next((c for c in cab if re.search(r"main|pic|primary|image1|image url", c, re.I) and "other" not in c.lower() and "alternate" not in c.lower()), None)
        hijas = lambda x: (x.get("parent_child") == "child") or (x.get("Relationship") == "Variation")
        sin_img = [x for x in filas if col_i and not hijas(x) and not x.get(col_i)]
        res[clave] = {"filas": len(filas), "titulo_sobre_limite": len(largos), "limite": lim, "sin_imagen": len(sin_img)}
        if largos:
            acciones.append(f"{clave}: acortar {len(largos)} títulos a ≤{lim} letras antes de subir")
    tot = sum(v["titulo_sobre_limite"] for v in res.values())
    return r(f"{len(res)} plataformas revisadas; {tot} títulos sobre el límite y {sum(v['sin_imagen'] for v in res.values())} filas sin imagen.", acciones[:4], {"plataformas": res},
             tabla(["Plataforma", "Filas", "Títulos largos", "Sin imagen"], [(k, v["filas"], v["titulo_sobre_limite"], v["sin_imagen"]) for k, v in res.items()]))


# ------------------------------------------------------------------ 9. base de conocimiento del asistente
@motor("base_conocimiento_asistente", G, "Redactor de la base del asistente", "Construye la base de preguntas y respuestas (EN/ES) para el asistente virtual de la web con las políticas, plazos, tallas, pagos y categorías reales: sin inventar nada.",
       "marca + config + categorías del catálogo", "semanal", ventas=False)
def base_conocimiento_asistente():
    m, c = marca(), cfg()
    cats = collections.Counter(categoria_en(p["cat"])[1] for p in catalogo()).most_common(8)
    qa = [("How long does delivery take?", "¿Cuánto tarda la entrega?", m["faq_envio"]), ("Is shipping free?", "¿El envío es gratis?", m["promesa_envio"]),
          ("What if it arrives damaged or wrong?", "¿Y si llega dañado o equivocado?", m["faq_devolucion"]),
          ("Can I return it if I change my mind?", "¿Puedo devolverlo si cambio de opinión?", "Made-to-order pieces are not returnable for change of mind; damaged, defective or wrong items are replaced or refunded within 30 days."),
          ("How do I pick my size?", "¿Cómo elijo mi talla?", "Each product page lists the available sizes; check the size guide before ordering."),
          ("How do I pay?", "¿Cómo pago?", "Secure checkout by Stripe with major cards and wallets."), ("Who do I contact?", "¿Con quién hablo?", f"Write to {m['email']}."),
          ("Where are you based?", "¿Dónde estáis?", f"{c.get('company', '')}, {c.get('company_address', '')}.")]
    qa += [(f"What {cat} do you have?", f"¿Qué {cat} tenéis?", f"{n_} pieces; browse {sitio()}/shop/.") for cat, n_ in cats[:5]]
    propuesta("asistente_conocimiento.json", {"fecha": HOY, "marca": m["nombre"], "preguntas": [{"en": a, "es": b, "respuesta": t} for a, b, t in qa]})
    return r(f"{len(qa)} preguntas con respuesta real listas para el asistente virtual.", [], {"preguntas": len(qa)}, "\n".join(f"- {a}" for a, _, _ in qa[:8]))


# ------------------------------------------------------------------ 10. páginas de cola larga por precio y ocasión
@motor("paginas_long_tail", G, "Cazador de búsquedas por precio y ocasión", "Cruza tramo de precio × ocasión de regalo × categoría (p. ej. «gift for him under $50») para encontrar búsquedas de compra con ≥6 productos y sin página propia; distinto del cazador de categoría×color.",
       "catálogo + títulos de todas las páginas de búsqueda", "semanal", ventas=True)
def paginas_long_tail():
    m = marca()
    titulos = " ".join(meta_de(h)["title"].lower() for k, h in todas().items() if k.split("/")[0] in ("shop", "gifts", "regalos", "collections", "colecciones", "tienda", "es", "find"))
    tramos = [30, 50, 75, 100]
    ocasiones = {"him": "men", "her": "women"}
    filas = []
    for oc, gen in ocasiones.items():
        for t in tramos:
            ps = [p for p in _vendibles() if __import__("nucleo").genero(p["cat"]) == gen and p["price"] <= t]
            if len(ps) < 6:
                continue
            kw = f"gifts for {oc} under ${t}"
            cubierta = f"under {t}" in titulos and (f"for {oc}" in titulos or f"for {gen}" in titulos or f"{gen}'s" in titulos)
            if not cubierta:
                filas.append((kw, len(ps), min(p["price"] for p in ps), [p["id"] for p in sorted(ps, key=puntos, reverse=True)[:8]]))
    cats = collections.Counter((categoria_en(p["cat"]), p["price"] <= 50) for p in _vendibles())
    for (gc, bajo), n_ in cats.most_common(30):
        if bajo and n_ >= 6 and gc[1]:
            kw = f"{gc[0]} {gc[1]} under $50".strip()
            if kw.lower() not in titulos:
                filas.append((kw, n_, 0, []))
    filas.sort(key=lambda x: -x[1])
    propuesta("long_tail.md", f"# {m['nombre']} · búsquedas por precio y ocasión sin página ({HOY})\n\n" + tabla(["Búsqueda", "Productos", "Precio mínimo"], [(a, b, c) for a, b, c, _ in filas[:30]]) + "\n")
    return r(f"{len(filas)} búsquedas por precio y ocasión con productos suficientes y sin página propia." if filas else "Todas las búsquedas por precio y ocasión ya tienen página.", [f"Crear página «{a}» ({b} productos)" for a, b, _, _ in filas[:3]],
             {"huecos": [{"kw": a, "productos": b, "ids": ids} for a, b, _, ids in filas[:30]]}, tabla(["Búsqueda", "Productos"], [(a, b) for a, b, _, _ in filas[:10]]))


# ------------------------------------------------------------------ 11. enlaces contextuales hacia lo mejor de cada categoría
@motor("enlaces_contextuales", G, "Tejedor de enlaces hacia lo mejor", "Para las fichas más vistas propone enlazar hacia las piezas de su misma categoría con mejor puntuación de foto y margen (el tráfico fluye hacia lo que más probabilidad tiene de vender).",
       "medición (fichas más vistas) + catálogo", "semanal", ventas=True)
def enlaces_contextuales():
    vistas = ((leer("data/medicion/resumen.json", {}) or {}).get("ultimos_7_dias", {}) or {}).get("productos_mas_vistos") or []
    an = (leer("data/store_analytics.json", {}) or {}).get("products", {})
    cat = _vendibles()
    por_cat = collections.defaultdict(list)
    for p in cat:
        por_cat[p["cat"]].append(p)
    ranking = [(p, (an.get(p["id"]) or {}).get("views", 0)) for p in cat]
    ranking = sorted(ranking, key=lambda x: -x[1])[:15]
    props = []
    for p, v in ranking:
        mejores = [q for q in sorted(por_cat[p["cat"]], key=lambda q: (q["art"] or 0, margen(q) or 0), reverse=True) if q["id"] != p["id"]][:3]
        if mejores:
            props.append({"origen": p["id"], "vistas": v, "destinos": [{"id": q["id"], "ancla": q["name_en"], "margen_usd": margen(q)} for q in mejores]})
    propuesta("enlaces_contextuales.json", {"fecha": HOY, "fuente_vistas": "data/store_analytics.json", "propuestas": props})
    return r(f"{len(props)} fichas muy vistas con 3 enlaces propuestos hacia lo mejor de su categoría.", [f"Enlazar desde «{props[0]['origen'][:40]}» hacia {len(props[0]['destinos'])} piezas fuertes"] if props else [], {"propuestas": len(props)},
             tabla(["Ficha vista", "Vistas", "Enlazar a"], [(x["origen"][:40], x["vistas"], ", ".join(d["ancla"] for d in x["destinos"])[:70]) for x in props[:8]]))


# ------------------------------------------------------------------ 12. refresco de fichas antiguas
@motor("refresco_contenido", G, "Refrescador de fichas antiguas", "Lista las fichas de más de 90 días con poca atracción de foto o sin una sola visita y propone refresco concreto: foto con modelo, título con búsqueda de compra y descripción con material y ajuste (propuesta de evolución).",
       "catálogo (fechas) + store_analytics", "semanal", ventas=True)
def refresco_contenido():
    an = (leer("data/store_analytics.json", {}) or {}).get("products", {})
    limite = (NOW.date().toordinal() - 90)
    viejas = []
    for p in catalogo():
        try:
            d = datetime.strptime(p["created"][:10], "%Y-%m-%d").date().toordinal()
        except ValueError:
            continue
        if d <= limite:
            v = (an.get(p["id"]) or {}).get("views", 0)
            if (p["art"] or 0) < 6 or v == 0:
                viejas.append((p, v))
    viejas.sort(key=lambda x: (x[1], x[0]["art"] or 0))
    props = [{"id": p["id"], "nombre": p["name_en"], "dias": (NOW.date().toordinal() - datetime.strptime(p["created"][:10], "%Y-%m-%d").date().toordinal()), "vistas": v, "foto": p["art"], "refresco": ["foto con modelo", "título con la búsqueda de compra", "descripción con material y ajuste"]} for p, v in viejas[:25]]
    propuesta("refresco_fichas.json", {"fecha": HOY, "fichas": props})
    return r(f"{len(viejas)} fichas de más de 90 días con foto floja o sin visitas; 25 priorizadas para refrescar." if viejas else "No hay fichas antiguas que refrescar hoy.", [f"Refrescar «{props[0]['nombre']}»"] if props else [], {"candidatas": len(viejas)},
             tabla(["Ficha", "Días", "Vistas", "Nota foto"], [(x["nombre"][:45], x["dias"], x["vistas"], x["foto"]) for x in props[:10]]))


# ------------------------------------------------------------------ 13. pruebas de titulares
@motor("prueba_titulares", G, "Organizador de pruebas de titulares", "Prepara pruebas A/B de titular sin tocar la web: dos versiones de título por producto para dos pines o publicaciones que llevan a la misma ficha con `utm_content=A|B`, y el criterio para elegir ganador.",
       "catálogo + marca (modificadores)", "semanal", ventas=True)
def prueba_titulares():
    m = marca()
    mod = (m.get("modificadores") or ["gift"])
    pruebas = []
    for i, p in enumerate(_top(10)):
        gen, cat = categoria_en(p["cat"])
        a = f"{p['name_en']} | {m['nombre_corto']}"[:100]
        b = f"{tit((gen + ' ' + cat).strip())}: {p['name_en']} — {mod[i % len(mod)]}"[:100]
        pruebas.append({"id": p["id"], "A": {"titulo": a, "enlace": _utm(p, "pinterest", "pin", f"ab_{HOY}") + "&utm_content=A"}, "B": {"titulo": b, "enlace": _utm(p, "pinterest", "pin", f"ab_{HOY}") + "&utm_content=B"}})
    propuesta("pruebas_titulares.json", {"fecha": HOY, "criterio": "Ganador = más visitas con `utm_content` tras 7 días y al menos 30 visitas por variante; si no hay 30, se repite la semana siguiente.", "pruebas": pruebas})
    return r(f"{len(pruebas)} pruebas A/B de titular preparadas con enlaces medibles.", ["Publicar 2 pines por prueba (A y B) con el aviso de Telegram"] if pruebas else [], {"pruebas": len(pruebas)}, "\n".join(f"- A: {x['A']['titulo']} | B: {x['B']['titulo']}" for x in pruebas[:4]))


# ------------------------------------------------------------------ 14. objeciones
@motor("objeciones_faq", G, "Redactor de respuestas a objeciones", "Convierte las dudas que frenan una compra online (talla, plazo, calidad, devolución, bajo pedido) en bloques de respuesta por categoría usando solo lo que la web promete de verdad (propuesta de evolución).",
       "marca (políticas) + categorías", "semanal", ventas=True)
def objeciones_faq():
    m = marca()
    por = {}
    for cat, n_ in collections.Counter(categoria_en(p["cat"])[1] for p in catalogo()).most_common(12):
        por[cat] = [("Will it fit?", f"Every {cat} page lists the available sizes; use the size guide before ordering. {m['faq_devolucion']}"), ("When will it arrive?", m["faq_envio"]),
                    ("Is it good quality?", "Each piece is made to order, not mass-produced; if it arrives defective we replace or refund it.")]
    propuesta("objeciones_por_categoria.json", {"fecha": HOY, "categorias": por})
    return r(f"Respuestas a 3 objeciones listas para {len(por)} categorías con las políticas reales.", [], {"categorias": len(por)}, "\n".join(f"- {k}" for k in list(por)[:8]))


# ------------------------------------------------------------------ 15. recursos de entrada
@motor("ofertas_de_entrada", G, "Diseñador de recursos de entrada", "Diseña 2 recursos gratuitos que captan correos sin bajar precios (guía de tallas y ajuste, guía de regalos o de entrenamiento) con el esquema de contenido, las piezas reales a mostrar y el texto de captación.",
       "catálogo + marca", "semanal", ventas=True)
def ofertas_de_entrada():
    m = marca()
    t = m.get("tipo", "")
    recursos = [{"nombre": "Size & Fit Guide", "gancho": f"Order your {m['nombre_corto']} size right the first time", "contenido": ["Tabla en pulgadas por categoría", "Cómo medirse en 3 pasos", "Qué tallas piden más clientes"], "piezas": [p["id"] for p in _top(4)]},
                {"nombre": "Training Wardrobe Checklist" if t == "deporte" else "Style & Gift Guide", "gancho": "The 7 pieces that cover every week" if t == "deporte" else ("Quiet-luxury picks for every occasion" if t == "lujo" else "Picks for every occasion"), "contenido": ["7 piezas clave", "Cómo combinarlas", "Cuidado de las prendas"], "piezas": [p["id"] for p in _top(4)]}]
    propuesta("recursos_entrada.json", {"fecha": HOY, "regla": "Recurso gratuito, sin cambiar precios ni cupones", "recursos": recursos})
    return r(f"{len(recursos)} recursos gratuitos de captación diseñados con piezas reales.", ["Maquetar el primer recurso en un PDF con el logo de la marca"], {"recursos": [x["nombre"] for x in recursos]}, "\n".join(f"- {x['nombre']}: {x['gancho']}" for x in recursos))


# ------------------------------------------------------------------ 16. simulador de cupón
@motor("cupon_simulador", G, "Simulador del cupón de bienvenida", "Aplica el cupón real de la web (config.coupons) a cada producto con coste y comprueba las reglas de la propia web (margen mínimo y beneficio mínimo tras descuento): lista las categorías donde el cupón haría perder dinero. Solo informa.",
       "config.coupons + config.offers + catálogo (coste)", "diario", ventas=True)
def cupon_simulador():
    c = cfg()
    reglas = c.get("offers") or {}
    min_pct, min_usd = float(reglas.get("min_margin_after_discount_pct", 15)), float(reglas.get("min_profit_after_discount_usd", 4))
    sal = []
    for cp in c.get("coupons", []):
        pct = float(cp.get("percent_off") or 0)
        mal = collections.Counter()
        tot = collections.Counter()
        pierde = 0
        for p in catalogo():
            if p["cost"] and p["price"] > 0:
                nuevo = p["price"] * (1 - pct / 100)
                mg = margen(p, nuevo)
                cat = categoria_en(p["cat"])[1]
                tot[cat] += 1
                if mg < 0:
                    pierde += 1
                if mg < min_usd or mg / nuevo * 100 < min_pct:
                    mal[cat] += 1
        peor = sorted(((k, v, tot[k]) for k, v in mal.items()), key=lambda x: -x[1])
        sal.append({"codigo": cp.get("code"), "pct": pct, "pierden_dinero": pierde, "productos_fuera_de_regla": sum(mal.values()), "con_coste": sum(tot.values()), "peores": peor[:8]})
    if not sal:
        return r("No hay cupones en la configuración.", [], {})
    s = sal[0]
    return r(f"Cupón {s['codigo']} ({s['pct']:.0f} %): {s['productos_fuera_de_regla']} de {s['con_coste']} productos quedan bajo las reglas de margen de la propia web y {s['pierden_dinero']} perderían dinero.",
             [f"Excluir del cupón {k} ({v} de {t} piezas bajo el mínimo)" for k, v, t in s["peores"][:2]] if s["productos_fuera_de_regla"] else [], {"cupones": sal},
             tabla(["Categoría", "Piezas fuera de regla", "Con coste"], s["peores"]))


# ------------------------------------------------------------------ 17. claims
RIESGO = [(r"\bguarantee[sd]?\b", "garantía absoluta"), (r"\b(?:best|#1|number one|world'?s)\b", "superlativo sin prueba"), (r"\b100\s?%", "porcentaje absoluto"), (r"\blifetime\b", "de por vida"),
          (r"only\s+\d+\s+left|limited stock|selling fast|almost gone", "escasez que debe ser real"), (r"free returns?", "devolución gratis (la política dice otra cosa)"),
          (r"\b(?:cure[sd]?|treats?|heals?|burns? fat|lose \d+ ?(?:lb|kg|pounds)|clinically|FDA[- ]approved|miracle)\b", "afirmación de salud"), (r"\bmade in (?:the )?(?:usa|u\.s\.a?)\b", "origen: verificar proveedor")]


@motor("revision_claims", GU, "Revisor de promesas del texto", "Rastrea todas las páginas en busca de promesas que podrían ser falsas o ilegales (garantías absolutas, superlativos, escasez inventada, afirmaciones de salud, «free returns» frente a la política real, origen) y lista dónde están.",
       "todas las páginas propias", "diario", ventas=False)
def revision_claims():
    hallazgos = collections.defaultdict(list)
    for rel, h in todas().items():
        t = re.sub(r"(?is)<script.*?</script>|<style.*?</style>", " ", h)
        t = re.sub(r"<[^>]+>", " ", t)
        for rx, motivo in RIESGO:
            mm = re.search(rx, t, re.I)
            if mm:
                hallazgos[motivo].append((rel, t[max(0, mm.start() - 30):mm.end() + 30].replace("\n", " ").strip()))
    tot = sum(len(v) for v in hallazgos.values())
    filas = [(mot, len(v), v[0][0], v[0][1][:70]) for mot, v in sorted(hallazgos.items(), key=lambda kv: -len(kv[1]))]
    return r(f"{tot} páginas con alguna promesa a verificar en {len(hallazgos)} tipos." if tot else "Ninguna promesa de riesgo en las páginas.", [f"Revisar «{mot}» en {n_} páginas (ej. {ej})" for mot, n_, ej, _ in filas[:3]], {"por_tipo": {k: len(v) for k, v in hallazgos.items()}}, tabla(["Tipo", "Páginas", "Ejemplo", "Texto"], filas[:10]))


# ------------------------------------------------------------------ 18. enlaces externos
@motor("enlaces_externos_auditoria", GU, "Auditor de enlaces externos", "Mide los enlaces que salen de la web: dominios, enlaces sin https, con target=_blank sin rel=noopener y posibles enlaces de afiliado sin rel=sponsored (propuesta de evolución: aviso visible de afiliación).",
       "todas las páginas propias", "semanal", ventas=False)
def enlaces_externos_auditoria():
    dom = collections.Counter()
    sin_rel, http_inseguros, afil = 0, 0, 0
    propio = re.sub(r"^https?://", "", sitio()).split("/")[0]
    for rel, h in todas().items():
        for a in re.findall(r"<a\b[^>]*>", h):
            mm = re.search(r'href="(https?://[^"]+)"', a)
            if not mm:
                continue
            u = mm.group(1)
            host = re.sub(r"^https?://", "", u).split("/")[0]
            if propio in host or "buy.stripe.com" in host:
                continue
            dom[host] += 1
            if u.startswith("http://"):
                http_inseguros += 1
            if 'target="_blank"' in a and "noopener" not in a:
                sin_rel += 1
            if re.search(r"amzn\.to|shareasale|awin|impact\.com|[?&](?:tag|aff|ref)=", u) and "sponsored" not in a:
                afil += 1
    return r(f"{sum(dom.values())} enlaces salientes a {len(dom)} dominios; {sin_rel} con _blank sin noopener, {http_inseguros} sin https y {afil} posibles afiliados sin rel=sponsored.",
             [x for x in (f"Añadir rel=noopener a {sin_rel} enlaces" if sin_rel else "", f"Pasar a https {http_inseguros} enlaces" if http_inseguros else "", f"Marcar {afil} enlaces de afiliado con rel=sponsored y aviso visible" if afil else "") if x],
             {"dominios": dict(dom.most_common(15)), "sin_noopener": sin_rel, "http": http_inseguros, "afiliados_sin_marca": afil}, tabla(["Dominio", "Enlaces"], dom.most_common(10)))


# ------------------------------------------------------------------ 19. presupuesto de minutos
@motor("presupuesto_minutos", GU, "Contador de minutos de Actions", "Suma los minutos reales de cada flujo en los últimos 7 días con la API de GitHub y marca los que más gastan: el repositorio es público (minutos gratis), pero el tiempo largo indica trabajo repetido (propuesta de evolución).",
       "API de GitHub (ejecuciones)", "diario", ventas=False)
def presupuesto_minutos():
    slug = f"ivanjalda/{marca().get('repo')}"
    desde = datetime.utcfromtimestamp(NOW.timestamp() - 7 * 86400).strftime("%Y-%m-%d")
    wf = gh(f"repos/{slug}/actions/workflows?per_page=30")
    if not wf:
        return r("Sin acceso a la API de GitHub en esta vuelta (se reintenta mañana).", [], {"sin_red": True})
    filas = []
    for w in (wf.get("workflows") or [])[:20]:
        if w.get("state") != "active":
            continue
        n7 = (gh(f"repos/{slug}/actions/workflows/{w['id']}/runs?per_page=1&created=%3E%3D{desde}") or {}).get("total_count", 0)
        ult = (gh(f"repos/{slug}/actions/workflows/{w['id']}/runs?per_page=10&status=completed") or {}).get("workflow_runs", [])
        durs = []
        for x in ult:
            try:
                durs.append((datetime.fromisoformat(x["updated_at"].replace("Z", "+00:00")) - datetime.fromisoformat((x.get("run_started_at") or x["created_at"]).replace("Z", "+00:00"))).total_seconds() / 60)
            except Exception:
                pass
        med = statistics.median(durs) if durs else 0
        filas.append((w["name"][:48], n7, round(med, 1), round(n7 * med)))
    filas.sort(key=lambda x: -x[3])
    total = sum(f[3] for f in filas)
    return r(f"≈{total} minutos de Actions en 7 días (≈{total / 7:.0f} min/día) en {len(filas)} flujos activos; el mayor: {filas[0][0]} (≈{filas[0][3]} min)." if filas else "Sin flujos activos.",
             [f"Revisar {filas[0][0]}: ≈{filas[0][3]} min en 7 días ({filas[0][1]} ejecuciones de {filas[0][2]} min)"] if filas and filas[0][3] > 120 else [], {"total_min_7d": total, "flujos": filas},
             tabla(["Flujo", "Ejecuciones 7 d", "Mediana min", "Minutos ≈"], filas[:10]))


# ------------------------------------------------------------------ 20. móvil
@motor("movil_estatico", GU, "Revisor de la versión móvil", "Revisa en el código lo que rompe una página en el móvil: viewport, zoom bloqueado, anchos fijos grandes, letra diminuta en línea, tablas sin contenedor y número de reglas @media del CSS.",
       "todas las páginas + assets/style.css", "semanal", ventas=False)
def movil_estatico():
    sin_vp, zoom, ancho, letra, tablas = [], 0, 0, 0, 0
    for rel, h in todas().items():
        if 'name="viewport"' not in h:
            sin_vp.append(rel)
        if re.search(r"user-scalable\s*=\s*no|maximum-scale\s*=\s*1(?:\.0)?\b", h):
            zoom += 1
        if re.search(r"(?<![-\w])width:\s*(?:[5-9]\d\d|\d{4,})px", h):
            ancho += 1
        if re.search(r"font-size:\s*(?:[0-9]|1[01])px", h):
            letra += 1
        if "<table" in h and "overflow" not in h:
            tablas += 1
    css = leer(os.path.join("assets", "style.css"), "", texto=True) or ""
    mq = len(re.findall(r"@media[^{]*max-width", css))
    return r(f"{len(sin_vp)} páginas sin viewport, {zoom} con zoom bloqueado, {ancho} con anchos fijos >500 px, {letra} con letra <12 px; el CSS trae {mq} reglas móviles.",
             [x for x in (f"Añadir viewport a {len(sin_vp)} páginas" if sin_vp else "", f"Quitar el bloqueo de zoom en {zoom} páginas" if zoom else "") if x], {"sin_viewport": len(sin_vp), "zoom": zoom, "ancho_fijo": ancho, "letra_pequena": letra, "reglas_media": mq})


# ------------------------------------------------------------------ 21. benchmark
@motor("benchmark_semanal", G, "Comparador semanal con la competencia", "Compara el precio mediano propio por categoría con los precios públicos de referencia que la web ya sigue (data/precios_competencia.json) y marca las categorías por encima o por debajo; solo propone.",
       "data/precios_competencia.json + catálogo", "semanal", ventas=True)
def benchmark_semanal():
    pc = leer("data/precios_competencia.json", {}) or {}
    if not pc.get("urls"):
        return r("La web aún no sigue precios de competidores (data/precios_competencia.json vacío o ausente).", [], {})
    comp = collections.defaultdict(list)
    for u, d in pc["urls"].items():
        if d.get("precio"):
            comp[d.get("categoria") or "?"].append((d.get("marca"), float(d["precio"])))
    MAPA = {"camisetas": r"/camiseta$|camisetas", "sudaderas": r"sudadera", "gorros": r"gorro", "vestidos": r"vestido", "camisas": r"/camisas$", "banadores": r"bano|banador",
            "leggings": r"legging|mallas", "pantalones": r"pantalones$", "zapatillas": r"zapatilla"}
    filas = []
    for cat, v in comp.items():
        med_c = statistics.median(x[1] for x in v)
        rx = MAPA.get(cat, re.escape(cat[:6]))
        propios = [p["price"] for p in catalogo() if re.search(rx, p["cat"]) and p["price"] > 0]
        if len(propios) >= 3:
            med_p = statistics.median(propios)
            filas.append((cat, round(med_p, 2), round(med_c, 2), round(med_p / med_c * 100 - 100, 1), ", ".join(sorted({x[0] for x in v if x[0]}))[:40]))
    return r(f"{len(filas)} categorías comparadas con referencias públicas; diferencia mediana {statistics.median([f[3] for f in filas]):+.0f} %." if filas else "No se pudo emparejar ninguna categoría propia con la competencia.",
             [f"Revisar posicionamiento de «{f[0]}» ({f[3]:+.0f} % frente a la referencia)" for f in filas if abs(f[3]) >= 40][:3], {"filas": filas}, tabla(["Categoría", "Mediana propia", "Mediana referencia", "Dif. %", "Marcas"], filas))


# ------------------------------------------------------------------ 22. atribución simple
@motor("atribucion_simple", G, "Atribuidor de visitas por canal", "Reparte las visitas de los últimos 7 días por canal de origen (medición propia sin cookies) y calcula qué parte llega etiquetada con UTM, para saber de dónde viene cada visita y dónde falta etiquetar.",
       "data/medicion/resumen.json + utm_canales", "diario", ventas=True)
def atribucion_simple():
    m7 = (leer("data/medicion/resumen.json", {}) or {}).get("ultimos_7_dias") or {}
    proc = m7.get("procedencia") or {}
    if not proc:
        return r("Esta web aún no guarda procedencia de visitas (no hay data/medicion).", ["Conectar la medición propia por canal"], {})
    tot = sum(proc.values())
    utm = sum(v for k, v in proc.items() if k.startswith("utm_"))
    top = sorted(proc.items(), key=lambda kv: -kv[1])
    return r(f"{tot} visitas en 7 días; canal principal: {top[0][0]} ({top[0][1] / tot * 100:.0f} %); {utm / tot * 100:.0f} % llega con UTM propia.",
             [f"Etiquetar con UTM los enlaces de «{top[0][0]}»"] if top[0][0] in ("facebook", "directo") and utm / tot < 0.3 else [], {"procedencia": proc, "con_utm": utm, "total": tot},
             tabla(["Canal", "Visitas", "%"], [(k, v, round(v / tot * 100)) for k, v in top[:10]]))


# ------------------------------------------------------------------ 23. localización EE. UU.
@motor("localizacion_ejemplos", O, "Revisor de localización para EE. UU.", "Busca en las páginas lo que delata que no están pensadas para el cliente de EE. UU.: euros, ortografía británica, centímetros sin pulgadas, fechas día/mes, teléfonos sin prefijo +1 (propuesta de evolución).",
       "todas las páginas propias", "semanal", ventas=False)
def localizacion_ejemplos():
    reglas = {"euros": r"€|\bEUR\b", "ortografía británica": r"\b(colour|favourite|centre|jewellery|grey scale)\b", "solo centímetros": r"\b\d+\s?cm\b", "fecha día/mes": r"\b(?:[0-2]?\d|3[01])/(?:0?[1-9]|1[0-2])/20\d\d\b"}
    cuenta = collections.Counter()
    ejemplos = {}
    for rel, h in otras_html().items():
        if rel.startswith("es/") or "/es" in rel:
            continue
        t = re.sub(r"(?is)<script.*?</script>|<style.*?</style>|<[^>]+>", " ", h)
        for k, rx in reglas.items():
            if re.search(rx, t, re.I):
                if k == "solo centímetros" and re.search(r"\b\d+\s?(?:in|inch|inches|\")\b", t):
                    continue
                cuenta[k] += 1
                ejemplos.setdefault(k, rel)
    return r(f"{sum(cuenta.values())} avisos de localización en páginas en inglés: {dict(cuenta)}." if cuenta else "Las páginas en inglés usan convenciones de EE. UU. (dólares, pulgadas, fechas mes/día).",
             [f"Revisar «{k}» en {ejemplos[k]}" for k in list(cuenta)[:3]], {"avisos": dict(cuenta), "ejemplos": ejemplos})


# ------------------------------------------------------------------ 24. coherencia entre fuentes
@motor("coherencia_fuentes", O, "Contrastador de fuentes de precio", "Contrasta el precio de cada producto entre tres fuentes independientes dentro del negocio (índice del catálogo, ficha publicada y catálogo XML) y avisa de discrepancias que confundirían a Google y al cliente (propuesta de evolución).",
       "data/index.json + p/*/index.html + feeds/catalogo-en.xml", "diario", ventas=True)
def coherencia_fuentes():
    feed = {}
    t = leer("feeds/catalogo-en.xml", "", texto=True) or ""
    for it in re.findall(r"<item>(.*?)</item>", t, re.S):
        i = re.search(r"<g:id>(.*?)</g:id>", it)
        pr = re.search(r"<g:price>\s*([\d.,]+)", it)
        if i and pr:
            try:
                feed[i.group(1).strip()] = float(pr.group(1).replace(",", ""))
            except ValueError:
                pass
    mal = []
    fh = fichas_html()
    for p in catalogo():
        h = fh.get(f"p/{p['id']}/index.html", "")
        mm = re.search(r'<meta property="product:price:amount" content="([\d.]+)"', h)
        a = float(mm.group(1)) if mm else None
        b = feed.get(p["id"])
        for nombre, v in (("ficha", a), ("feed", b)):
            if v is not None and abs(v - p["price"]) > 0.01:
                mal.append((p["id"][:40], p["price"], nombre, v))
    return r(f"{len(mal)} discrepancias de precio entre catálogo, ficha y XML ({len(feed)} artículos en el XML)." if mal else f"Precios coherentes entre catálogo, fichas y XML ({len(feed)} artículos contrastados).",
             [f"Corregir precio de {mal[0][0]}: catálogo {mal[0][1]} vs {mal[0][2]} {mal[0][3]}"] if mal else [], {"discrepancias": len(mal), "xml": len(feed)}, tabla(["Producto", "Catálogo", "Fuente", "Valor"], mal[:10]))


# ------------------------------------------------------------------ 25. cuadro de mando de datos
@motor("cuadro_datos", O, "Cuadro de mando de los datos", "Panel único de frescura y errores de cada archivo de data/: lo que no se actualiza desde hace días, lo que no se puede leer y lo que pesa demasiado (propuesta de evolución).",
       "data/*.json", "diario", ventas=False)
def cuadro_datos():
    filas, rotos, viejos, grandes = [], [], [], []
    base = ruta("data")
    for f in sorted(os.listdir(base)):
        if not f.endswith(".json"):
            continue
        p = os.path.join(base, f)
        tam = os.path.getsize(p)
        try:
            d = json.load(open(p, encoding="utf-8"))
        except Exception:
            rotos.append(f)
            continue
        fecha = ""
        if isinstance(d, dict):
            for k in ("fecha", "actualizado", "updated", "ultima", "date"):
                v = d.get(k)
                if isinstance(v, str) and re.match(r"\d{4}-\d{2}-\d{2}", v):
                    fecha = v[:10]
                    break
        dias = None
        if fecha:
            dias = NOW.date().toordinal() - datetime.strptime(fecha, "%Y-%m-%d").date().toordinal()
            if dias > 7:
                viejos.append((f, dias))
        if tam > 2_000_000:
            grandes.append((f, round(tam / 1e6, 1)))
        filas.append((f, fecha or "—", dias if dias is not None else "—", round(tam / 1024)))
    return r(f"{len(filas)} archivos de datos: {len(rotos)} ilegibles, {len(viejos)} sin actualizar >7 días, {len(grandes)} de más de 2 MB.",
             [x for x in ([f"Reparar {rotos[0]} (JSON ilegible)"] if rotos else []) + ([f"Revisar por qué {viejos[0][0]} no se actualiza ({viejos[0][1]} días)"] if viejos else [])], {"rotos": rotos, "viejos": viejos, "grandes": grandes},
             tabla(["Archivo", "Fecha", "Días", "KB"], [x for x in filas if x[2] not in ("—",) and x[2] > 7][:12] or filas[:10]))


# ------------------------------------------------------------------ 26. hora óptima
UTC_ZONAS = {"America/New_York": -5, "America/Toronto": -5, "America/Chicago": -6, "America/Denver": -7, "America/Phoenix": -7, "America/Los_Angeles": -8, "America/Caracas": -4, "America/Bogota": -5,
             "America/Mexico_City": -6, "Europe/Madrid": 1, "Europe/London": 0, "Europe/Berlin": 1, "Asia/Shanghai": 8, "UTC": 0}


@motor("hora_optima_redes", G, "Planificador de la hora de publicar", "Calcula, con la zona horaria real de los visitantes, a qué horas UTC publicar para llegar entre las 12 y las 21 hora local de la mayoría, y compara con las horas que usa hoy el publicador (propuesta de evolución).",
       "data/medicion (zona horaria) + config.meta_publisher.slots_utc", "semanal", ventas=True)
def hora_optima_redes():
    z = ((leer("data/medicion/resumen.json", {}) or {}).get("ultimos_7_dias") or {}).get("zona_horaria") or {}
    z = {k: v for k, v in z.items() if k in UTC_ZONAS}
    actuales = (cfg().get("meta_publisher") or {}).get("slots_utc") or []
    if not z:
        return r("Sin datos de zona horaria de visitantes: se mantienen las horas actuales.", [], {"actuales": actuales})
    puntos_h = {}
    for h in range(24):
        puntos_h[h] = sum(v for k, v in z.items() if 12 <= (h + UTC_ZONAS[k]) % 24 <= 21)
    tot = sum(z.values())
    mejores = sorted(puntos_h, key=lambda h: -puntos_h[h])[:5]
    cubre_actual = sum(1 for h in actuales if puntos_h.get(h % 24, 0) / tot >= 0.5)
    return r(f"Mejores horas UTC para publicar: {sorted(mejores)}; {cubre_actual} de {len(actuales)} horas actuales llegan a ≥50 % de la audiencia en horario útil.",
             [f"Probar publicar a las {sorted(mejores)[0]}:00 UTC (llega a {puntos_h[sorted(mejores)[0]] / tot * 100:.0f} % de la audiencia)"] if cubre_actual < len(actuales) else [], {"mejores_utc": sorted(mejores), "actuales": actuales, "cobertura": {h: round(puntos_h[h] / tot * 100) for h in sorted(mejores)}},
             tabla(["Hora UTC", "% audiencia en horario útil"], [(h, round(puntos_h[h] / tot * 100)) for h in sorted(puntos_h, key=lambda h: -puntos_h[h])[:8]]))


# ------------------------------------------------------------------ 27. reciclaje
@motor("reciclaje_contenido", G, "Reciclador de publicaciones", "Toma las publicaciones ya publicadas hace más de 14 días y propone reutilizarlas en otro formato (carrusel, pin, vídeo corto) con un ángulo nuevo, descartando las fotos que el filtro de calidad rechazó.",
       "data/cola_redes.json + data/redes_calidad.json + catálogo", "semanal", ventas=True)
def reciclaje_contenido():
    cola = (leer("data/cola_redes.json", {}) or {}).get("posts", {})
    byid = {p["id"]: p for p in catalogo()}
    props, vistos = [], set()
    formatos = ["pin vertical 2:3", "carrusel de 3 fotos", "vídeo de 8 s con zoom a la tela", "historia con encuesta"]
    for k in sorted(cola, reverse=True):
        v = cola[k]
        if v.get("estado") != "publicado":
            continue
        try:
            dias = (NOW.date() - datetime.strptime(k[:10], "%Y-%m-%d").date()).days
        except ValueError:
            continue
        if dias < 14:
            continue
        for i in v.get("ids", []):
            p = byid.get(i)
            if p and i not in vistos and _foto_ok(p)[0]:
                vistos.add(i)
                props.append({"id": i, "nombre": p["name_en"], "publicado_hace_dias": dias, "formato_nuevo": formatos[len(props) % 4], "enlace": _utm(p, "pinterest", "reciclaje", f"reutilizar_{HOY}")})
        if len(props) >= 12:
            break
    propuesta("reciclaje_contenido.json", {"fecha": HOY, "propuestas": props})
    return r(f"{len(props)} piezas ya publicadas propuestas para reutilizar en otro formato." if props else "Aún no hay publicaciones con más de 14 días para reciclar.", [f"Reutilizar «{props[0]['nombre']}» como {props[0]['formato_nuevo']}"] if props else [], {"propuestas": len(props)},
             tabla(["Pieza", "Hace días", "Formato nuevo"], [(x["nombre"][:45], x["publicado_hace_dias"], x["formato_nuevo"]) for x in props[:8]]))


# ------------------------------------------------------------------ 28. colaboraciones micro
@motor("colab_busquedas", G, "Buscador de micro-creadores", "Redacta las búsquedas exactas (hashtags, palabras clave) para encontrar 20 micro-creadores afines a la marca, la lista de comprobación para elegirlos y la hoja de seguimiento con enlace UTM propio por creador.",
       "marca (modificadores, segmentos) + catálogo", "semanal", ventas=True)
def colab_busquedas():
    m = marca()
    segs = m.get("segmentos_creadores") or ["style"]
    busquedas = []
    for s in segs:
        for h in m.get("hashtags", [])[:3]:
            busquedas.append({"segmento": s, "instagram": f"{h} + {s}", "tiktok": f"{s} outfit ideas", "pinterest": f"{s} board"})
    crit = ["1.000-30.000 seguidores", "engagement ≥3 % en los últimos 9 publicaciones", "audiencia en EE. UU.", "sin colaboraciones de marcas competidoras directas en los últimos 30 días", "correo de contacto público"]
    filas = [(i, f"collab_{i:02d}", f"{sitio()}/?utm_source=creator&utm_medium=collab&utm_campaign=micro_{i:02d}") for i in range(1, 21)]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["n", "cuenta", "segmento", "contacto", "estado", "codigo_utm", "enlace"])
    for i, cod, url in filas:
        w.writerow([i, "", segs[(i - 1) % len(segs)], "", "por buscar", cod, url])
    propuesta("colaboraciones_micro.csv", buf.getvalue())
    propuesta("colaboraciones_micro.md", f"# {m['nombre']} · búsqueda de 20 micro-creadores ({HOY})\n\n" + tabla(["Segmento", "Instagram", "TikTok", "Pinterest"], [(b["segmento"], b["instagram"], b["tiktok"], b["pinterest"]) for b in busquedas]) + "\n\nCriterios:\n" + "\n".join(f"- {c}" for c in crit) + "\n")
    return r(f"{len(busquedas)} búsquedas y hoja de seguimiento de 20 creadores con enlace UTM propio listos.", ["Buscar 5 creadores esta semana con las búsquedas de equipo/propuestas/colaboraciones_micro.md"], {"busquedas": len(busquedas)})


# ------------------------------------------------------------------ 29. plantillas de soporte
@motor("plantillas_soporte", G, "Redactor de respuestas de soporte", "Deja 10 plantillas de respuesta (retraso, dañado, talla, seguimiento, cambio de dirección, factura…) con las condiciones reales de la web y el correo de marca, para el asistente y la bandeja.",
       "marca (políticas) + config", "semanal", ventas=False)
def plantillas_soporte():
    m = marca()
    P = [("retraso", "Where is my order?", f"Thanks for your patience. {m['faq_envio']} You will receive the tracking link by email as soon as it ships."),
         ("danado", "My item arrived damaged", f"I am sorry. {m['faq_devolucion']} Please send a photo of the item and the label to {m['email']}."),
         ("talla", "It does not fit", "Made-to-order pieces are not returnable for change of mind, but tell us your size and we will advise on the next order."),
         ("seguimiento", "Tracking link", "Your tracking number is in the shipping confirmation email; if it does not update for 5 days, write to us."),
         ("direccion", "Change my address", "If the order has not entered production we can change it; write to us with the order number right away."),
         ("factura", "Receipt or invoice", "The Stripe receipt arrives by email after payment; we can resend it on request."),
         ("cancelar", "Cancel my order", "Orders enter production quickly; contact us immediately and we will tell you if it can still be stopped."),
         ("regalo", "Is it a gift?", "Ship to the recipient's address; we do not include prices in the package."),
         ("calidad", "Quality complaint", "We want to make it right: send photos and your order number and we will replace or refund as per our policy."),
         ("mayorista", "Wholesale / business inquiry", f"Thank you for your interest. Tell us your business and quantities at {m['email']}.")]
    propuesta("plantillas_soporte.md", f"# {m['nombre']} · plantillas de soporte ({HOY})\n\n" + "\n\n".join(f"## {k}\nAsunto: {a}\n{t}\n\n— {m['nombre']} support" for k, a, t in P))
    return r(f"{len(P)} plantillas de soporte con las políticas reales.", [], {"plantillas": [k for k, _, _ in P]})


# ------------------------------------------------------------------ 30. autopsia del flujo flojo
@motor("medico_fiabilidad", GU, "Autopsia del flujo del médico", "Analiza las últimas 15 ejecuciones del flujo medico-y-mejora.yml (el que la capa de evolución marcó como el más flojo): fallos, duración y paso que falla; propone reintentos y límites concretos.",
       "API de GitHub (ejecuciones y pasos)", "diario", ventas=False)
def medico_fiabilidad():
    slug = f"ivanjalda/{marca().get('repo')}"
    d = gh(f"repos/{slug}/actions/workflows/medico-y-mejora.yml/runs?per_page=15")
    if not d:
        return r("Sin acceso a la API de GitHub en esta vuelta.", [], {"sin_red": True})
    runs = d.get("workflow_runs", [])
    cc = collections.Counter(x.get("conclusion") or "en curso" for x in runs)
    durs = []
    for x in runs:
        try:
            durs.append((datetime.fromisoformat(x["updated_at"].replace("Z", "+00:00")) - datetime.fromisoformat((x.get("run_started_at") or x["created_at"]).replace("Z", "+00:00"))).total_seconds() / 60)
        except Exception:
            pass
    pasos = collections.Counter()
    for x in [y for y in runs if y.get("conclusion") == "failure"][:3]:
        j = gh(f"repos/{slug}/actions/runs/{x['id']}/jobs") or {}
        for job in j.get("jobs", []):
            for s in job.get("steps", []):
                if s.get("conclusion") == "failure":
                    pasos[s["name"]] += 1
    med = statistics.median(durs) if durs else 0
    fallos = cc.get("failure", 0)
    acc = []
    if fallos:
        acc.append(f"Añadir reintento al paso «{pasos.most_common(1)[0][0]}»" if pasos else "Revisar el último fallo del flujo médico")
    if med > 30:
        acc.append(f"El flujo tarda {med:.0f} min de mediana: partirlo en pasos más cortos o bajar timeout-minutes")
    if durs and max(durs) > 3 * max(med, 1):
        acc.append("Poner timeout-minutes más ajustado: hay ejecuciones 3 veces más largas que la mediana")
    return r(f"{len(runs)} ejecuciones: {dict(cc)}; mediana {med:.1f} min, máx. {max(durs, default=0):.1f} min; paso que más falla: {pasos.most_common(1)[0][0] if pasos else 'ninguno'}.", acc, {"conclusiones": dict(cc), "mediana_min": round(med, 1), "pasos_fallidos": dict(pasos)})
