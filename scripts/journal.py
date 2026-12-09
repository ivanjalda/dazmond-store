#!/usr/bin/env python3
"""
DAZMOND & Co. — THE DAZMOND JOURNAL (motor de artículos de estilo, solo Python estándar).

Una vez a la semana (los lunes) escribe un artículo útil para captar búsquedas de EE. UU. como
«how to style a printed shirt», «resort wear guide» o «how to choose your hoodie size»:
    inglés  /journal/<slug>/        español  /journal/es/<slug>/        índices  /journal/  y  /journal/es/

FLUJO
1. Tema: sale de las colecciones reales (data/colecciones.json), con ideas de data/tendencias.json (si existe),
   la temporada (data/guias_regalo.json y el mes) y NUNCA se repite (histórico en data/journal.json).
2. Texto con Gemini (scripts/ai_vision.py): 600-900 palabras en inglés y su versión en español, tono de casa de lujo.
   Gemini solo escribe consejos de estilo generales: las piezas (4-8, reales, con su ficha /p/ y su foto) las pone el código.
3. REVISIÓN EN CÓDIGO (revisar): sin cifras, opiniones de clientes, premios, famosos, marcas de otras empresas ni promesas
   (envíos, devoluciones, descuentos, «worldwide»…); todo pasa por dz_common.envio_veraz. Si falla, se reescribe (3 intentos)
   y, si sigue fallando, no sale nada y te llega un aviso corto.
4. Revisión con veto: queda como BORRADOR, Telegram te lo enseña con el botón «🚫 No publicar» (aprobaciones.avisar_veto,
   tipo «journal») y se publica solo pasadas 24 h si no lo pulsas. Cualquier día publica los borradores vencidos.
5. Las páginas se escriben desde data/journal.json (write_journal), también cada hora desde feeds_and_pages.py,
   y las direcciones van al sitemap.

Pruebas: JOURNAL_AHORA=2026-12-14T06:00:00+00:00 simula otro momento; JOURNAL_FORZAR=1 genera aunque no sea lunes.
"""

import html as html_mod
import json
import os
import re
import shutil
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import ROOT, env, envio_veraz, load_json, notify, save_json, slug  # noqa: E402

ARCHIVO = "journal.json"
HORAS_VETO = 24            # pasado este tiempo sin pulsar «No publicar», se publica
PALABRAS_EN = (600, 900)   # rango del artículo en inglés
PALABRAS_ES = (560, 1050)  # el español ocupa algo más
PIEZAS = (4, 8)            # piezas reales enlazadas
INTENTOS = 3
MIN_PIEZAS_COLECCION = 6
RESERVADOS = {"es", "index"}  # no pueden ser un slug (/journal/es/ es el índice en español)

# ------------------------------------------------------------------ reloj (se puede simular en pruebas)


def ahora():
    v = env("JOURNAL_AHORA")
    if v:
        return datetime.fromisoformat(v)
    return datetime.now(timezone.utc)


def log(m):
    print(f"[journal] {m}", flush=True)


def cargar():
    d = load_json(ARCHIVO, {})
    d.setdefault("articulos", [])
    d.setdefault("rechazados", [])
    return d


def guardar(d):
    d["fecha"] = ahora().strftime("%Y-%m-%d")
    d["rechazados"] = d.get("rechazados", [])[-20:]
    save_json(ARCHIVO, d)


# ------------------------------------------------------------------ 1. elegir tema
# palabras de la colección que encajan con cada mes (invierno: gala, abrigos; verano: resort, vacaciones…)
TEMPORADA_MES = {
    12: "jacket coat hoodie sweatshirt loungewear matching gala dress", 1: "jacket coat hoodie sweatshirt loungewear jogger",
    2: "hoodie sweatshirt loungewear dress jacket", 3: "shirt dress vacation resort", 4: "resort vacation dress shirt sandal",
    5: "resort vacation dress bikini shirt", 6: "resort vacation bikini swim sandal shirt", 7: "resort vacation bikini swim sandal",
    8: "resort vacation shirt tee loungewear", 9: "hoodie jogger shirt jacket", 10: "hoodie sweatshirt jacket coat jogger",
    11: "jacket coat hoodie sweatshirt dress gala",
}


def tendencias_vigentes():
    """Nombres y motivos genéricos de data/tendencias.json (sin marcas); [] si no existe o está viejo."""
    try:
        import tendencias
        return tendencias.cargar_vigentes()
    except Exception:
        return []


def temporada_activa(fecha):
    """Nombre en inglés de la fiesta próxima (data/guias_regalo.json), o ''."""
    try:
        g = load_json("guias_regalo.json", {})
        claves = [t.get("clave") for t in g.get("temporadas", []) if t.get("clave")]
        nombres = {"christmas": "Christmas", "valentine": "Valentine's Day", "mothers-day": "Mother's Day",
                   "fathers-day": "Father's Day", "graduation": "graduation season", "black-friday": "Black Friday"}
        return nombres.get(claves[0], "") if claves else ""
    except Exception:
        return ""


def elegir_tema(d, fecha, show):
    """La colección con más piezas reales, cercana a la temporada y que no se haya tratado antes. Devuelve el tema o None."""
    usados = {a.get("tema") for a in d["articulos"]}
    por_id = {p["id"]: p for p in show}
    mes = TEMPORADA_MES.get(fecha.month, "")
    tends = tendencias_vigentes()
    mejor = None
    for c in load_json("colecciones.json", {}).get("colecciones", []):
        clave = c.get("url_en", "")
        if not clave or clave in usados:
            continue
        piezas = piezas_de(c, por_id)
        if len(piezas) < MIN_PIEZAS_COLECCION:
            continue
        t = c.get("titulo_en", "").lower()
        puntos = min(len(piezas), 30) / 10.0
        puntos += 3 * sum(1 for w in mes.split() if w in t)
        if c.get("genero"):
            puntos += 0.5   # las colecciones por género dan consejos más concretos
        if mejor is None or puntos > mejor[0]:
            mejor = (puntos, c, piezas)
    if not mejor:
        return None
    _, c, piezas = mejor
    pistas = []
    for t in tends[:2]:   # ideas genéricas de la temporada (paleta/motivos), nunca marcas
        pistas.append(f"{t.get('name_en', '')}: motifs {', '.join((t.get('motifs') or [])[:3])}")
    return {"clave": c["url_en"], "titulo_en": c["titulo_en"], "titulo_es": c["titulo_es"], "url_en": c["url_en"],
            "url_es": c["url_es"], "piezas": piezas, "pistas": pistas, "temporada": temporada_activa(fecha)}


def piezas_de(c, por_id):
    """Hasta PIEZAS[1] piezas reales distintas de la colección (un diseño en varios colores cuenta una vez)."""
    vistas, out = set(), []
    for pid in c.get("ids", []):
        p = por_id.get(pid)
        if not p or not p.get("display_images"):
            continue
        g = p.get("cg") or p["id"]
        if g in vistas:
            continue
        vistas.add(g)
        out.append(p["id"])
        if len(out) >= PIEZAS[1]:
            break
    return out


def enlace_guia(c_en):
    """Una guía de regalo vigente (data/guias_regalo.json) para enlazar, o None."""
    for g in load_json("guias_regalo.json", {}).get("guias", []):
        if g.get("url_en") and g.get("url_es"):
            return {"url_en": g["url_en"], "url_es": g["url_es"],
                    "titulo_en": "Gift guide", "titulo_es": "Guía de regalos"}
    return None


# ------------------------------------------------------------------ 2. texto con Gemini
REGLAS = """RULES (strict):
- Voice: a refined American luxury fashion house. Warm, precise, useful. Short paragraphs. No hype.
- Give real styling advice that stands on its own (proportion, color pairing, layering, occasion, how to build an outfit, how to check fit with your own measurements).
- NEVER invent facts: no numbers or digits of any kind, no statistics, no customer opinions or reviews, no awards or press, no famous people or celebrities, no trends 'everyone is wearing'.
- NEVER talk about shipping, delivery times, returns, refunds, prices, discounts, sales, coupons, stock, guarantees, sizes in stock or payment methods.
- NEVER name other brands, designers or labels. Never claim fabrics, materials, craftsmanship, origin or sustainability of DAZMOND pieces.
- DAZMOND & Co. pieces are original designs made to order: you may say that once, nothing more about how they are made.
- No emojis, no markdown, no lists with symbols; plain sentences only."""

PROMPT_EN = """You are the editor of THE DAZMOND JOURNAL, the style journal of DAZMOND & Co., an American luxury fashion house.
Write one helpful article in American English for readers who search Google for style advice.

Topic: {tema}. {pistas}{temporada}
Write a search-friendly question-style or guide-style title that naturally covers the topic (for example: 'How to Style ...', 'What to Wear to ...', 'A Guide to ...', 'How to Choose ...').
The article must run {lo}-{hi} words in total (intro + all sections + closing), with 4 or 5 sections, each with a clear heading and 1-3 paragraphs.
The closing invites the reader to explore the DAZMOND & Co. collection named '{coleccion}' (do not describe specific products).
{reglas}
{corregir}
Return ONLY JSON: {{"title": "", "description": "(max 150 characters, plain)", "intro": "", "sections": [{{"heading": "", "paragraphs": [""]}}], "closing": ""}}"""

PROMPT_ES = """Eres el traductor y editor de EL JOURNAL DE DAZMOND, la revista de estilo de DAZMOND & Co., casa de moda de lujo estadounidense.
Traduce este artículo del inglés al español natural de EE. UU. (tono de casa de lujo, claro y cercano), conservando exactamente la misma estructura y la misma cantidad de secciones y párrafos.
No añadas datos, cifras, opiniones, marcas ni promesas que no estén en el original. La colección se llama '{coleccion}' en español.
Devuelve SOLO JSON con la misma forma: {{"title": "", "description": "", "intro": "", "sections": [{{"heading": "", "paragraphs": [""]}}], "closing": ""}}

ARTÍCULO EN INGLÉS:
{articulo}"""


def _llamar(prompt, temperatura=0.6):
    import ai_vision
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": temperatura, "responseMimeType": "application/json"}}
    return ai_vision.generate_json(body, 180)


def _texto_plano(a):
    """Todo el texto visible del artículo en una cadena."""
    partes = [a.get("title", ""), a.get("description", ""), a.get("intro", ""), a.get("closing", "")]
    for s in a.get("sections", []):
        partes.append(s.get("heading", ""))
        partes.extend(s.get("paragraphs", []))
    return "\n".join(str(x) for x in partes)


def _limpiar(a):
    """Forma segura del artículo: solo texto, sin etiquetas, y con envio_veraz aplicado a todo."""
    if not isinstance(a, dict):
        return None
    def t(x):
        x = re.sub(r"<[^>]+>", "", str(x or ""))
        x = re.sub(r"[*_#`]+", "", x)
        return envio_veraz(re.sub(r"[ \t]+", " ", x).strip())
    secs = []
    for s in a.get("sections") or []:
        if not isinstance(s, dict):
            return None
        paras = [t(p) for p in (s.get("paragraphs") or []) if t(p)]
        if t(s.get("heading")) and paras:
            secs.append({"heading": t(s["heading"]), "paragraphs": paras})
    return {"title": t(a.get("title")), "description": t(a.get("description")), "intro": t(a.get("intro")),
            "sections": secs, "closing": t(a.get("closing"))}


# ------------------------------------------------------------------ 3. revisión en código
# cifras, opiniones, premios, famosos, envíos/devoluciones/descuentos, existencias, garantías
RE_PROHIBIDO = re.compile(
    r"\d|%|\$|€|"
    r"\b(customers?|clients?|reviews?|reviewers?|testimonials?|rated|ratings?|awards?|award-winning|winning|featured in|"
    r"as seen|celebrit\w*|influencers?|worn by|loved by|favou?rite of|best-?sell\w*|trusted by|top-?selling|"
    r"red carpet|oscars?|grammys?|met gala|kardashian|beyonc\w*|taylor swift|zendaya|beckham|"
    r"shipping|ships?|shipped|delivery|delivered|returns?|refunds?|exchanges?|warrant\w*|guarantee\w*|"
    r"discounts?|coupons?|promo\w*|sales?|deals?|in stock|sold out|restock\w*|limited edition|free|"
    r"handmade|hand-made|handcrafted|hand-stitched|sustainabl\w*|eco-friendly|organic|made in|imported|italian|"
    r"clientes?|rese[ñn]as?|opiniones|premiad\w*|galardon\w*|famos\w*|celebridades?|env[ií]os?|entregas?|devoluciones?|"
    r"reembolsos?|garant[ií]as?|descuentos?|cupon\w*|ofertas?|rebajas?|gratis|gratuit\w*|agotad\w*|artesanal\w*|"
    r"hecho a mano|sostenible\w*|ecol[oó]gic\w*)\b", re.I)
# material/artesanía dicho de nuestras piezas («our linen shirts…», «we use silk»)
RE_MATERIAL = re.compile(r"\b(cotton|silk|linen|wool|cashmere|leather|polyester|velvet|denim|satin|algod[oó]n|seda|lino|lana|cuero|piel|terciopelo)\b", re.I)
RE_NOSOTROS = re.compile(r"\b(our|we|dazmond|nuestr\w+|nosotros)\b", re.I)
RE_MARKDOWN = re.compile(r"(^|\n)\s*([-*•]|\d+\.)\s|[#*`]")


def contar_palabras(a):
    return len(re.findall(r"[\wÀ-ÿ']+", _texto_plano(a)))


def revisar(a, lang, piezas_nombres=()):
    """Lista de problemas del artículo (vacía = limpio). Se aplica a inglés y a español."""
    import auditoria_externa as au
    fallos = []
    if not a or not a.get("title") or not a.get("intro") or not a.get("closing"):
        return ["faltan título, introducción o cierre"]
    if not 4 <= len(a.get("sections", [])) <= 6:
        fallos.append(f"secciones: {len(a.get('sections', []))} (deben ser 4-6)")
    lo, hi = PALABRAS_EN if lang == "en" else PALABRAS_ES
    n = contar_palabras(a)
    if not lo <= n <= hi:
        fallos.append(f"palabras: {n} (deben ser {lo}-{hi})")
    if len(a.get("description", "")) < 40 or len(a["description"]) > 160:
        fallos.append("descripción fuera de 40-160 letras")
    txt = _texto_plano(a)
    m = RE_PROHIBIDO.search(txt)
    if m:
        fallos.append(f"texto prohibido: «{m.group(0)}»")
    m = au.RE_PROMESAS.search(txt)
    if m:
        fallos.append(f"promesa que no cumplimos: «{m.group(0)}»")
    marcas = au.marcas_ajenas(txt)
    if marcas:
        fallos.append(f"marcas de otras empresas: {', '.join(marcas)}")
    if envio_veraz(txt) != txt:
        fallos.append("texto de envío no veraz")
    if au.EMOJI.search(txt):
        fallos.append("emojis")
    if RE_MARKDOWN.search(txt):
        fallos.append("formato raro (listas o símbolos)")
    for frase in re.split(r"(?<=[.!?])\s+", txt):
        if RE_NOSOTROS.search(frase) and RE_MATERIAL.search(frase):
            fallos.append(f"material de nuestras piezas: «{frase[:60]}»")
            break
    mal = au.idioma_equivocado(txt, lang)
    if lang == "en" and len(mal) >= 3:
        fallos.append(f"español mezclado: {', '.join(mal)}")
    if lang == "es" and len(mal) >= 4:
        fallos.append(f"inglés mezclado: {', '.join(mal)}")
    return fallos


def generar_articulo(tema, fallos_previos=()):
    """Pide a Gemini el artículo en inglés y su traducción. Devuelve (en, es, problemas)."""
    pistas = ("Trend ideas you may use only as general inspiration (no brand names): " + "; ".join(tema["pistas"]) + ". ") if tema["pistas"] else ""
    temp = f"It is currently {tema['temporada']} season; you may mention the occasion but never gifts deadlines or delivery. " if tema["temporada"] else ""
    corregir = ("Your previous attempt was rejected for: " + "; ".join(fallos_previos)[:400] + ". Fix all of it.") if fallos_previos else ""
    en = _limpiar(_llamar(PROMPT_EN.format(tema=tema["titulo_en"], pistas=pistas, temporada=temp, lo=PALABRAS_EN[0] + 40,
                                           hi=PALABRAS_EN[1] - 60, coleccion=tema["titulo_en"], reglas=REGLAS, corregir=corregir)))
    if not en:
        return None, None, ["Gemini no devolvió un artículo en inglés"]
    pr = revisar(en, "en")
    if pr:
        return en, None, pr
    es = _limpiar(_llamar(PROMPT_ES.format(coleccion=tema["titulo_es"], articulo=json.dumps(en, ensure_ascii=False)), 0.3))
    if not es:
        return en, None, ["Gemini no devolvió la traducción al español"]
    return en, es, revisar(es, "es")


def crear_borrador(d, tema, show):
    """Escribe y revisa el artículo (hasta INTENTOS veces). Devuelve el borrador listo o None."""
    fallos = []
    for i in range(INTENTOS):
        en, es, fallos = generar_articulo(tema, fallos)
        if not fallos:
            break
        log(f"intento {i + 1} rechazado: {fallos[:3]}")
        d["rechazados"].append({"fecha": ahora().isoformat(timespec="minutes"), "tema": tema["clave"], "problemas": fallos[:6]})
    else:
        return None, fallos
    sl = slug(en["title"])[:80].strip("-") or slug(tema["titulo_en"])
    usados = {a["slug_en"] for a in d["articulos"]} | RESERVADOS
    base, n = sl, 2
    while sl in usados:
        sl, n = f"{base}-{n}", n + 1
    t = ahora()
    pid = "j" + t.strftime("%Y%m%d")
    if any(a["id"] == pid for a in d["articulos"]):
        pid += "b"
    extra = [e for e in (enlace_guia(tema["clave"]),) if e]
    art = {"id": pid, "estado": "borrador", "tema": tema["clave"], "slug_en": sl, "slug_es": slug(es["title"])[:80].strip("-") or sl,
           "creado": t.isoformat(timespec="minutes"),
           "publicar_desde": (t + timedelta(hours=HORAS_VETO)).isoformat(timespec="minutes"),
           "piezas": tema["piezas"],
           "enlaces": [{"url_en": tema["url_en"], "url_es": tema["url_es"], "titulo_en": tema["titulo_en"], "titulo_es": tema["titulo_es"]}] + extra[:1],
           "en": en, "es": es}
    if art["slug_es"] in RESERVADOS:
        art["slug_es"] = sl
    return art, []


# ------------------------------------------------------------------ 4. aviso con veto y publicación a las 24 h
def avisar(art, show):
    """Vista previa por Telegram con el botón «🚫 No publicar» (aprobaciones.avisar_veto, tipo journal)."""
    try:
        from dz_common import tg_ready
        if not tg_ready():
            return None
        import aprobaciones
        por_id = {p["id"]: p for p in show}
        foto = next((por_id[i]["display_images"][0] for i in art["piezas"] if i in por_id), None)
        txt = (f"📰 Artículo nuevo de THE DAZMOND JOURNAL (borrador)\n\n{art['en']['title']}\n{art['es']['title']}\n\n"
               f"{art['en']['description']}\n\n{len(art['piezas'])} piezas reales enlazadas. "
               f"Si no pulsas el botón, se publica solo en {HORAS_VETO} horas.")
        return aprobaciones.avisar_veto(art["id"], foto, txt, tipo="journal")
    except Exception as e:
        log(f"No pude avisar por Telegram: {str(e)[:100]}")
        return None


def publicar_vencidos(d, show):
    """Publica los borradores con 24 h cumplidas que nadie ha vetado. Devuelve cuántos."""
    n = 0
    for a in d["articulos"]:
        if a["estado"] != "borrador":
            continue
        if ahora() >= datetime.fromisoformat(a["publicar_desde"]):
            a["estado"] = "publicado"
            a["publicado"] = ahora().strftime("%Y-%m-%d")
            n += 1
            notify(f"📰 Publicado en THE DAZMOND JOURNAL: {a['en']['title']}\nhttps://{dominio()}/journal/{a['slug_en']}/")
    return n


def vetar(pid):
    """Botón «🚫 No publicar» (lo llama aprobaciones.callback). Devuelve (texto para ti, si quedó vetado)."""
    d = cargar()
    a = next((x for x in d["articulos"] if x["id"] == pid), None)
    if not a:
        return "Ese artículo ya no está", False
    if a["estado"] == "publicado":
        return "Ya estaba publicado: no se puede cancelar desde aquí", False
    if a["estado"] != "vetado":
        a["estado"] = "vetado"
        a["vetado"] = ahora().isoformat(timespec="minutes")
        guardar(d)
    return "🚫 Cancelado: no se publicará", True


def dominio():
    return (load_json("config.json", {}).get("domain") or "dazmond.com").replace("https://", "").strip("/")


# ------------------------------------------------------------------ 5. páginas
TXT = {
    "en": {"by": "By DAZMOND & Co.", "shop": "Shop the edit", "more": "Explore more", "index": "The DAZMOND Journal",
           "index_d": "Style guides and practical advice from DAZMOND & Co.: how to style, choose and wear original, made-to-order designs.",
           "other": "Español", "read": "Read the guide", "made": "Original designs, made to order · Prices in US dollars",
           "home": "All collections", "m": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]},
    "es": {"by": "Por DAZMOND & Co.", "shop": "Las piezas del artículo", "more": "Sigue explorando", "index": "El Journal de DAZMOND",
           "index_d": "Guías de estilo y consejos prácticos de DAZMOND & Co.: cómo combinar, elegir y llevar diseños originales hechos por encargo.",
           "other": "English", "read": "Leer la guía", "made": "Diseños originales, hechos por encargo · Precios en dólares (USD)",
           "home": "Todas las colecciones", "m": ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]},
}
CSS = ("<style>.jr{max-width:760px;margin:0 auto;padding:8px 20px 24px}.jr h2{font-size:clamp(22px,4.5vw,30px);font-weight:300;margin:34px 0 10px}"
       ".jr p{line-height:1.75;margin:0 0 16px;overflow-wrap:anywhere}.jr .meta{font-size:11px;letter-spacing:.2em;text-transform:uppercase;color:var(--gold)}"
       ".jr-list{max-width:760px;margin:0 auto;padding:0 20px 30px}.jr-list a.item{display:block;padding:20px 0;border-bottom:1px solid rgba(255,255,255,.12)}"
       ".jr-list .t{font-family:'Cormorant Garamond',serif;font-size:clamp(22px,4.6vw,30px);display:block}.jr-list .d{display:block;margin-top:6px;opacity:.75;overflow-wrap:anywhere}"
       ".jr-list .m{font-size:11px;letter-spacing:.2em;text-transform:uppercase;color:var(--gold);display:block;margin-top:8px}</style>")


def fecha_txt(lang, iso):
    try:
        y, m, dd = (int(x) for x in iso.split("-"))
    except Exception:
        return ""
    mes = TXT[lang]["m"][m - 1]
    return f"{mes} {dd}, {y}" if lang == "en" else f"{dd} de {mes} de {y}"


def _rutas(lang, a=None):
    if lang == "en":
        return "/journal/" + (f"{a['slug_en']}/" if a else "")
    return "/journal/es/" + (f"{a['slug_es']}/" if a else "")


def _existe(url):
    return os.path.isfile(os.path.join(ROOT, url.strip("/"), "index.html")) if url else False


def pagina_articulo(fe, lang, a, site, por_id):
    T = TXT[lang]
    art = a[lang]
    canon, alt = site + _rutas(lang, a), site + _rutas("es" if lang == "en" else "en", a)
    piezas = [por_id[i] for i in a["piezas"] if i in por_id]
    cards = []
    for p in piezas:
        nm = p.get(f"name_{lang}") or p.get("name_en", "")
        price = (p.get("offer") or {}).get("price_usd", p["price_usd"])
        pr = f"${price:,.2f}" if lang == "en" else f"{price:,.2f} $"
        img = fe.absolute(site, p["display_images"][0])
        cards.append(f'<a class="card" href="/p/{fe.esc(p["id"])}/"><div class="img"><img src="{fe.esc(img)}" alt="{fe.esc(nm)}" loading="lazy" decoding="async"></div>'
                     f'<div class="info"><div class="name">{fe.esc(nm)}</div><div class="price">{pr}</div></div></a>')
    secs = "".join(f'<h2>{fe.esc(s["heading"])}</h2>' + "".join(f"<p>{fe.esc(x)}</p>" for x in s["paragraphs"]) for s in art["sections"])
    enl = [e for e in a.get("enlaces", []) if _existe(e.get("url_" + lang))]
    enl_html = "".join(f'<a href="{fe.esc(e["url_" + lang])}">{fe.esc(e["titulo_" + lang])}</a>' for e in enl)
    cierre = f"<p>{fe.esc(art['closing'])}</p>"
    if enl:
        cierre += f'<p><a class="btn" href="{fe.esc(enl[0]["url_" + lang])}">{fe.esc(enl[0]["titulo_" + lang])}</a></p>'
    fecha = a.get("publicado", "")
    body = (CSS + f'<section class="lp-head"><p class="eyebrow">{T["index"]}</p><h1>{fe.esc(art["title"])}</h1>'
            f'<div class="lp-trust"><span>{T["by"]}</span><span>{fe.esc(fecha_txt(lang, fecha))}</span></div></section>'
            f'<article class="jr"><p class="muted"><em>{fe.esc(art["intro"])}</em></p>{secs}{cierre}</article>'
            + (f'<section class="lp-head" style="padding-top:10px"><p class="eyebrow">{T["shop"]}</p></section>'
               f'<section><div class="grid lp-grid">{"".join(cards)}</div></section>' if cards else "")
            + f'<div class="lp-more"><a class="btn" href="{"/shop/" if lang == "en" else "/tienda/"}">{T["home"]}</a></div>'
            f'<section class="lp-head" style="padding-top:10px"><p class="eyebrow">{T["more"]}</p></section>'
            f'<div class="lp-links"><a href="{_rutas(lang)}">{T["index"]}</a>{enl_html}</div>')
    img0 = fe.absolute(site, piezas[0]["display_images"][0]) if piezas else f"{site}/assets/brand/icon-192.png"
    ld = {"@context": "https://schema.org", "@type": "BlogPosting", "headline": art["title"][:110], "description": art["description"],
          "inLanguage": lang, "datePublished": fecha, "dateModified": fecha, "image": [img0], "url": canon,
          "mainEntityOfPage": {"@type": "WebPage", "@id": canon},
          "author": {"@type": "Organization", "name": "DAZMOND & Co.", "url": site + "/"},
          "publisher": {"@type": "Organization", "name": "DAZMOND & Co.", "url": site + "/",
                        "logo": {"@type": "ImageObject", "url": site + "/assets/brand/icon-192.png"}},
          "wordCount": contar_palabras(art)}
    title = fe.titulo_seo(f"{art['title']} | DAZMOND & Co.", art["title"])
    return fe.landing_shell(lang, title, art["description"], canon, alt, body, ld)


def pagina_indice(fe, lang, pubs, site):
    T = TXT[lang]
    canon, alt = site + _rutas(lang), site + _rutas("es" if lang == "en" else "en")
    items = "".join(f'<a class="item" href="{_rutas(lang, a)}"><span class="t">{fe.esc(a[lang]["title"])}</span>'
                    f'<span class="d">{fe.esc(a[lang]["description"])}</span><span class="m">{fe.esc(fecha_txt(lang, a.get("publicado", "")))}</span></a>'
                    for a in pubs)
    body = (CSS + f'<section class="lp-head"><p class="eyebrow">DAZMOND &amp; Co.</p><h1>{T["index"]}</h1>'
            f'<div class="lp-trust"><span>{T["made"]}</span></div><p class="muted lp-text">{T["index_d"]}</p></section>'
            f'<div class="jr-list">{items}</div>')
    ld = {"@context": "https://schema.org", "@type": "Blog", "name": T["index"], "url": canon, "inLanguage": lang,
          "publisher": {"@type": "Organization", "name": "DAZMOND & Co.", "url": site + "/"},
          "blogPost": [{"@type": "BlogPosting", "headline": a[lang]["title"], "url": site + _rutas(lang, a),
                        "datePublished": a.get("publicado", "")} for a in pubs[:30]]}
    return fe.landing_shell(lang, f"{T['index']} | DAZMOND & Co.", T["index_d"], canon, alt, body, ld)


def write_journal(show, site):
    """Escribe /journal/ y /journal/es/ desde data/journal.json (solo artículos publicados). Devuelve las URL para el sitemap."""
    import feeds_and_pages as fe
    d = cargar()
    pubs = sorted([a for a in d["articulos"] if a["estado"] == "publicado"], key=lambda a: a.get("publicado", ""), reverse=True)
    raiz = os.path.join(ROOT, "journal")
    shutil.rmtree(raiz, ignore_errors=True)   # se regenera entero: un artículo vetado o retirado desaparece solo
    if not pubs:
        return []
    por_id = {p["id"]: p for p in show}
    urls = []
    for lang in ("en", "es"):
        carpeta = os.path.join(ROOT, _rutas(lang).strip("/"))
        os.makedirs(carpeta, exist_ok=True)
        with open(os.path.join(carpeta, "index.html"), "w", encoding="utf-8") as f:
            f.write(pagina_indice(fe, lang, pubs, site))
        urls.append(site + _rutas(lang))
        for a in pubs:
            c = os.path.join(ROOT, _rutas(lang, a).strip("/"))
            os.makedirs(c, exist_ok=True)
            with open(os.path.join(c, "index.html"), "w", encoding="utf-8") as f:
                f.write(pagina_articulo(fe, lang, a, site, por_id))
            urls.append(site + _rutas(lang, a))
    return urls


# ------------------------------------------------------------------ principal
def semana(fecha):
    return fecha.isocalendar()[:2]


def main():
    import feeds_and_pages as fe
    d = cargar()
    t = ahora()
    show = fe.visible(load_json("products.json", {"products": []}).get("products", []))
    site = "https://" + dominio()
    publicados = publicar_vencidos(d, show)   # cualquier día
    nuevo = None
    toca = t.weekday() == 0 or env("JOURNAL_FORZAR") == "1"
    ya = any(semana(datetime.fromisoformat(a["creado"])) == semana(t) for a in d["articulos"])
    if toca and not ya and fe_listo():
        tema = elegir_tema(d, t, show)
        if not tema:
            log("sin tema nuevo disponible (todas las colecciones ya tratadas o sin piezas)")
        else:
            art, fallos = crear_borrador(d, tema, show)
            if art:
                art["msg"] = avisar(art, show)
                d["articulos"].append(art)
                nuevo = art
                log(f"borrador listo: {art['en']['title']}")
            else:
                notify("📰 THE DAZMOND JOURNAL: esta semana no salió artículo, la revisión rechazó los textos. "
                       "Lo intento de nuevo el próximo lunes.")
                log(f"sin artículo: {fallos[:3]}")
    guardar(d)
    urls = write_journal(show, site)
    log(f"{publicados} publicados hoy · {'borrador nuevo' if nuevo else 'sin borrador nuevo'} · {len(urls)} páginas")
    return 0


def fe_listo():
    import ai_vision
    return ai_vision.ready()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # nunca parar el motor diario
        log(f"fallo: {type(e).__name__}: {str(e)[:150]}")
        sys.exit(0)
