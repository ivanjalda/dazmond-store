#!/usr/bin/env python3
"""
FILTRO DE PRODUCTO DE DAZMOND & Co. («gate»): nada se propone por Telegram, ni se publica solo a las 24 h,
si no pasa TODAS estas comprobaciones. Lo que no se puede comprobar NO se propone (antes, si la IA no contestaba
4 veces, se proponía igualmente y a las 24 h salía sola).

  a) FOTO REAL: foto (o montaje fotorrealista), no dibujo plano, de líneas ni render digital. Juez de IA con visión:
     Gemini (GEMINI_API_KEY / _2 / _3) y, si no contesta, Groq y OpenRouter. Sin juez → «sin verificar» → no sale.
  b) DISEÑO: sin caja (rectángulo sólido) detrás de las letras o del dibujo; logo ni diminuto ni gigante; sin marca de
     agua, sin marca de herramientas de IA ni logos de terceros. Solo marcas de Community16, y aquí SOLO la de DAZMOND
     (su emblema es el DIAMANTE).
  c) PRECIO: dentro de la banda de EE. UU. de su categoría y con el margen mínimo. Fuera de banda → se AVISA
     (data/gate_producto.json → fuera_de_banda) y no se propone. Nunca se cambia un precio.
  d) NO REPETIDO: mismo nombre normalizado y color que algo ya a la venta.
  e) AISLAMIENTO DE MARCA: nada de otras marcas del mismo dueño (DPF, tigre, conejo, Valmont…) en una ficha de DAZMOND.

Uso (sin Telegram, sin tocar precios ni Stripe):
  python scripts/gate_producto.py --catalogo --seco   informe (no oculta nada)
  python scripts/gate_producto.py --catalogo          oculta (sin borrar) lo que no pasa en lo que ya está a la vista
Variable: GATE_AI_BUDGET (fotos que mira por vuelta, 40 por defecto).
"""

import base64
import json
import os
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import env, load_json, request, save_json  # noqa: E402

GATE_V = 1                      # al subirlo se vuelve a mirar todo
FILE = "gate_producto.json"
TAG = "gate: "
TODAY = datetime.now(timezone.utc).strftime("%Y-%m-%d")

# ------------------------------------------------------------------ precio: banda por categoría (USD, mercado EE. UU.)
# (clave, regex sobre el nombre/tipo, mínimo, máximo). El primero que encaja gana.
BANDAS = [
    ("maleta", r"maleta|suitcase|luggage|trolley", 90, 260),
    ("botas", r"\bboots?\b|botas?|botines|bootie", 60, 170),
    ("calzado", r"sneaker|shoe|zapatill|mocasin|loafer|slipper|pantufla|sandal", 45, 150),
    ("edredon/manta", r"duvet|edred|blanket|manta|quilt|comforter|bedding", 35, 190),
    ("cojin", r"pillow|cojin|cushion", 16, 60),
    ("taza/vaso", r"mug|taza|vaso|tumbler|cup\b", 10, 35),
    ("corbata/accesorio", r"\btie\b(?!-?dye)|corbata|bow ?tie|pajarita|scarf|bufanda|pocket square|pañuelo", 14, 70),
    ("bolso/mochila", r"backpack|mochila|\bbag\b|bolso|tote|handbag|duffel|clutch", 28, 140),
    ("cinturon", r"belt|cintur", 22, 80),
    ("gorra/gorro", r"\bcap\b|snapback|trucker|beanie|gorra|gorro|\bhat\b|visor", 20, 55),
    ("calcetines", r"sock|calcet", 8, 28),
    ("chaqueta/abrigo", r"jacket|chaqueta|coat|abrigo|windbreaker|cortaviento|blazer|bomber|parka", 55, 180),
    ("sudadera", r"hoodie|sudadera|sweatshirt|crewneck|capucha|sweater|jersey de punto|punto", 40, 110),
    ("pantalon", r"pants?|pantal|jogger|trouser|chino|jeans|vaquero|bermuda", 35, 110),
    ("shorts", r"\bshorts?\b", 22, 65),
    ("falda/vestido", r"skirt|skort|falda|dress|vestido|jumpsuit|romper|mono\b", 32, 130),
    ("camiseta", r"tee\b|t-shirt|camiseta|tank|tirantes", 20, 65),
    ("camisa/polo", r"\bpolo\b|button|camisa|(?<!t-)\bshirt\b|blouse|blusa", 28, 90),
    ("pijama/ropa interior", r"pijama|pajama|boxer|underwear|swim|banador|bañador|body\b|bodysuit", 18, 80),
]
BANDA_DEFECTO = ("otros", 10, 150)

# ------------------------------------------------------------------ aislamiento de marca (DAZMOND = diamante)
OTRAS_MARCAS = re.compile(r"\bdpf\b|daz premium fit|premium fit|\btiger\b|\btigre\b|\bbunny\b|\bconejo\b|tough bitch|"
                          r"immortal warrior|valmont|yarvis|sports ?edge|linguaturbo|singvoz|promozia|studyanalytic",
                          re.I)

JUEZ = ("You are the quality director of a luxury fashion house (DAZMOND, whose emblem is a DIAMOND). Look ONLY at this product photo and answer ONLY a "
        'JSON object: {"realista":true|false,"plano":true|false,"caja":true|false,"logo":"pequeno"|"correcto"|"enorme",'
        '"marca_ajena":true|false,"completa":true|false}. '
        "realista=true only if it looks like a REAL photograph or a photorealistic product mockup (fabric texture, folds, "
        "shadows, perspective, or worn by a person); false for a flat digital render, vector drawing, line art / outline "
        "sketch, clip-art or technical flat. plano=true if it is a flat vector, outline/line drawing or flat-colour render of "
        "the item. caja=true if the print appears as a solid dark or light RECTANGLE / panel / box behind the lettering or "
        "graphic (a visible rectangular background block) instead of only the letters or graphic directly on the fabric "
        "(an all-over-print item whose fabric is one colour with a graphic on it is NOT a box). logo='pequeno' if the "
        "logo/print is tiny or barely visible (a plain item with no print counts as 'pequeno'), 'enorme' if it is so oversized "
        "it looks wrong (cut off or covering the item awkwardly), otherwise 'correcto'. marca_ajena=true if any watermark, "
        "AI-tool logo or sparkle, stock-photo mark or third-party brand logo (Nike, Adidas, Gucci, Canva, etc.; the house's own diamond emblem and its DAZMOND name are allowed) is visible. "
        "completa=true if the whole product is visible and not cropped.")

_PROV_FALLO = set()             # proveedores de visión que ya fallaron en esta vuelta
_MODELOS_OR = ["google/gemma-3-27b-it:free", "meta-llama/llama-3.2-11b-vision-instruct:free",
               "qwen/qwen2.5-vl-32b-instruct:free"]
_MODELOS_GROQ = ["meta-llama/llama-4-scout-17b-16e-instruct", "meta-llama/llama-4-maverick-17b-128e-instruct"]


def log(m):
    print(f"[gate] {m}", flush=True)


def cfg():
    c = (load_json("config.json", {}) or {}).get("gate") or {}
    return c if isinstance(c, dict) else {}


def norm(s):
    s = re.sub(r"[^a-z0-9 ]", " ", (s or "").lower())
    return re.sub(r"\s+", " ", s).strip()


def es_suplemento(p):
    """DAZMOND no vende suplementos: siempre False (se mantiene para compartir estructura con el filtro de DPF)."""
    return False


def texto_tipo(p):
    return " ".join(str(x) for x in (p.get("source_title"), p.get("name_en"), p.get("ai_type"),
                                     " ".join(p.get("categories") or [])) if x)


# ------------------------------------------------------------------ comprobaciones sin IA
def banda_de(p):
    """Banda de su categoría: se mira primero el NOMBRE y el tipo (más fiable) y solo después la sección."""
    nombre = " ".join(str(x) for x in (p.get("name_en"), p.get("source_title"), p.get("ai_type")) if x).lower()
    extra = cfg().get("bandas") or {}
    for t in (nombre, " ".join(p.get("categories") or []).lower()):
        for clave, rx, lo, hi in BANDAS:
            if re.search(rx, t):
                lo, hi = (extra.get(clave) or [lo, hi])[:2]
                return clave, float(lo), float(hi)
    return BANDA_DEFECTO


def precio_check(p):
    """(ok, motivo). Compara con la banda de su categoría y con el margen mínimo de la tienda (config.json)."""
    price = float(p.get("price_usd") or 0)
    if price <= 0:
        return False, "sin precio"
    clave, lo, hi = banda_de(p)
    if price > hi:
        return False, f"precio {price:.2f} $ por encima de la banda de EE. UU. para {clave} ({lo:.0f}–{hi:.0f} $)"
    if price < lo:
        return False, f"precio {price:.2f} $ por debajo de la banda de EE. UU. para {clave} ({lo:.0f}–{hi:.0f} $)"
    minimo = float(((load_json("config.json", {}) or {}).get("pricing") or {}).get("min_margin_pct") or 15)
    m = p.get("margin_pct")
    if isinstance(m, (int, float)) and m < minimo:
        return False, f"margen {m}% por debajo del mínimo de la tienda ({minimo:.0f}%)"
    return True, ""


def firma_diseno(p):
    """Modelo + diseño sin color, sin número de edición y sin prefijo de marca (para detectar repetidos)."""
    t = p.get("name_en") or p.get("source_title") or p.get("name_es") or ""
    partes = re.split(r"\s+·\s+", t)
    color = norm(p.get("color") or (partes[1] if len(partes) > 1 else ""))
    t = partes[0]
    t = re.sub(r"\b(dazmond|daz|co|edition|the|luxury|premium)\b", " ", norm(t))
    t = re.sub(r"\b\d+\b", " ", t)
    bp = p.get("blueprint_id") or (p.get("supplier_meta") or {}).get("blueprint_id") or ""
    return f"{bp}|{re.sub(chr(32) + '+', chr(32), t).strip()}|{color}"


def duplicado_check(p, vivos):
    """(ok, motivo). `vivos`: lista de productos ya a la vista o ya propuestos antes que este."""
    k = firma_diseno(p)
    cg = p.get("cg") or p["id"]
    if k.split("|")[1] == "":
        return True, ""
    for q in vivos:
        if q["id"] == p["id"] or (q.get("cg") or q["id"]) == cg:
            continue                                # mismo producto en otro color: no es repetido
        if firma_diseno(q) == k:
            return False, f"repetido: mismo modelo y diseño que «{(q.get('name_es') or q['id'])[:40]}»"
    return True, ""


def genero_logo_check(p):
    """(ok, motivo). Una ficha de DAZMOND no puede llevar el nombre ni la marca de otro negocio (DPF, tigre, conejo…)."""
    nombre = " ".join(str(x) for x in (p.get("name_en"), p.get("name_es"), p.get("source_title"), p.get("fam")) if x)
    m = OTRAS_MARCAS.search(nombre)
    if m:
        return False, f"marca de otro negocio («{m.group(0)}») en una ficha de DAZMOND"
    return True, ""


# ------------------------------------------------------------------ juez de fotos (Gemini → Groq → OpenRouter)
def _foto_b64(url):
    """Foto en base64 (JPG de 900 px como mucho). Las rutas de la propia web se completan con el dominio."""
    import io
    u = url if url.startswith("http") else "https://dazmond.com/" + url.lstrip("/")
    req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
    raw = urllib.request.urlopen(req, timeout=40).read()
    from PIL import Image
    im = Image.open(io.BytesIO(raw)).convert("RGB")
    im.thumbnail((900, 900))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85)
    return base64.b64encode(buf.getvalue()).decode()


def _json_de(txt):
    if not txt:
        return None
    try:
        out = json.loads(txt)
    except ValueError:
        m = re.search(r"\{.*\}", txt, re.S)
        try:
            out = json.loads(m.group(0)) if m else None
        except ValueError:
            out = None
    return out if isinstance(out, dict) else None


def _gemini(b64):
    if "gemini" in _PROV_FALLO:
        return None
    try:
        import ai_vision
        if not ai_vision.ready():
            return None
        out = ai_vision.generate_json({"contents": [{"role": "user", "parts": [
            {"text": JUEZ}, {"inline_data": {"mime_type": "image/jpeg", "data": b64}}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0}})
        if out is None:
            _PROV_FALLO.add("gemini")          # cuota agotada o sin respuesta: no se insiste en esta vuelta
        return out
    except Exception as e:
        log(f"gemini: {str(e)[:100]}")
        _PROV_FALLO.add("gemini")
        return None


def _openai_vision(nombre, url, clave, modelos, b64, extra_headers=None):
    """Groq y OpenRouter hablan el mismo idioma (chat con imagen)."""
    if nombre in _PROV_FALLO or not clave:
        return None
    for modelo in modelos:
        body = {"model": modelo, "temperature": 0, "max_tokens": 200,
                "messages": [{"role": "user", "content": [
                    {"type": "text", "text": JUEZ},
                    {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + b64}}]}]}
        h = {"Authorization": f"Bearer {clave}"}
        h.update(extra_headers or {})
        try:
            res = request(url, "POST", h, body=body, timeout=90, retries=0)
            out = _json_de(((res.get("choices") or [{}])[0].get("message") or {}).get("content"))
            if out:
                return out
        except Exception as e:
            err = str(e)
            if "429" in err or "401" in err or "403" in err:
                _PROV_FALLO.add(nombre)
                return None
            continue                           # modelo retirado o foto rara: se prueba el siguiente
    return None


_FALLOS_SEGUIDOS = [0]
MAX_FALLOS_SEGUIDOS = 3     # interruptor: tras 3 fotos seguidas sin juez, no se insiste en esta vuelta


def juzgar_foto(url, cache, presupuesto):
    """Veredicto de una foto (dict con 'ok', 'motivo', 'juez') o None si nadie pudo mirarla (→ sin verificar)."""
    c = cache.setdefault("fotos", {})
    if isinstance(c.get(url), dict) and c[url].get("v") == GATE_V:
        return c[url]
    if presupuesto[0] <= 0 or _FALLOS_SEGUIDOS[0] >= MAX_FALLOS_SEGUIDOS:
        return None
    try:
        b64 = _foto_b64(url)
    except Exception as e:
        log(f"foto no descargable: {str(e)[:80]}")
        return None
    presupuesto[0] -= 1
    out, juez = _gemini(b64), "gemini"
    if not out:
        out, juez = _openai_vision("groq", "https://api.groq.com/openai/v1/chat/completions", env("GROQ_API_KEY"),
                                   _MODELOS_GROQ, b64), "groq"
    if not out:
        out, juez = _openai_vision("openrouter", "https://openrouter.ai/api/v1/chat/completions",
                                   env("OPENROUTER_API_KEY"), _MODELOS_OR, b64,
                                   {"HTTP-Referer": "https://dazmond.com", "X-Title": "DAZMOND gate"}), "openrouter"
    if not out:
        _FALLOS_SEGUIDOS[0] += 1
        if _FALLOS_SEGUIDOS[0] == MAX_FALLOS_SEGUIDOS:
            log("interruptor del juez: 3 fallos seguidos, el resto de esta vuelta queda sin verificar")
        return None
    _FALLOS_SEGUIDOS[0] = 0
    real, plano, caja = out.get("realista"), out.get("plano"), out.get("caja")
    logo, marca = str(out.get("logo") or "").lower(), out.get("marca_ajena")
    if not all(isinstance(x, bool) for x in (real, plano, caja, marca)) or logo not in ("pequeno", "correcto", "enorme"):
        return None                            # respuesta rara: no se fía → sin verificar
    mot = []
    if not real or plano:
        mot.append("la foto es un dibujo/render plano, no una foto real")
    if caja:
        mot.append("el diseño sale sobre una caja (rectángulo) en vez de solo las letras o el dibujo")
    if logo == "pequeno":
        mot.append("logo o diseño diminuto o prenda lisa")
    if logo == "enorme":
        mot.append("logo o diseño exageradamente grande")
    if marca:
        mot.append("marca de agua o marca de terceros visible")
    r = {"v": GATE_V, "ok": not mot, "motivo": "; ".join(mot), "juez": juez, "fecha": TODAY,
         "raw": {"realista": real, "plano": plano, "caja": caja, "logo": logo, "marca_ajena": marca}}
    c[url] = r
    return r


def fotos_de(p):
    for k in ("display_images", "images"):
        if isinstance(p.get(k), list) and p[k]:
            return [u for u in p[k] if isinstance(u, str) and u]
    return []


def foto_url(u):
    if u.startswith("http"):
        return u
    return "https://dazmond.com/" + u.lstrip("/")


# ------------------------------------------------------------------ veredicto completo
def evaluar(p, vivos, cache, presupuesto, con_foto=True, precio_bloquea=True):
    """Devuelve {'estado': 'ok'|'rechazado'|'sin_verificar', 'motivos': [...], 'foto': url, 'fecha', 'v'}.
    precio_bloquea=False (catálogo ya a la vista): un precio fuera de banda solo se AVISA, nunca oculta ni cambia nada."""
    motivos, sin_ver, avisos = [], [], []
    if es_suplemento(p):
        return {"v": GATE_V, "estado": "ok", "motivos": [], "avisos": ["suplemento: no se juzga como prenda"],
                "foto": None, "fecha": TODAY, "precio_fuera_de_banda": False, "precio_bloquea": precio_bloquea}
    ok, m = precio_check(p)
    precio_mal = not ok
    if precio_mal:
        (motivos if precio_bloquea else avisos).append(m)
    ok, m = duplicado_check(p, vivos)
    if not ok:
        motivos.append(m)
    ok, m = genero_logo_check(p)
    if not ok:
        motivos.append(m)
    foto = None
    if con_foto:
        fotos = fotos_de(p)
        if not fotos:
            sin_ver.append("sin foto")
        else:
            res = None
            for u in fotos[:2]:                 # la principal y, si no pasa, una alternativa
                res = juzgar_foto(foto_url(u), cache, presupuesto)
                foto = u
                if res is None or res["ok"]:
                    break
            if res is None:
                sin_ver.append("la foto no se pudo verificar (sin juez de IA disponible o sin cuota)")
            elif not res["ok"]:
                motivos.append(res["motivo"])
    estado = "rechazado" if motivos else ("sin_verificar" if sin_ver else "ok")
    return {"v": GATE_V, "estado": estado, "motivos": motivos + sin_ver, "avisos": avisos, "foto": foto,
            "fecha": TODAY, "precio_fuera_de_banda": precio_mal, "precio_bloquea": precio_bloquea}


def cargar():
    st = load_json(FILE, {})
    st.setdefault("productos", {})
    st.setdefault("fotos", {})
    st.setdefault("fuera_de_banda", {})
    return st


def guardar(st):
    st["fotos"] = dict(list(st["fotos"].items())[-3000:])
    save_json(FILE, st)


def vigente(st, p):
    v = st["productos"].get(p["id"])
    if not v or v.get("v") != GATE_V:
        return None
    return v


def veredicto(st, p, vivos, presupuesto, con_foto=True, precio_bloquea=True):
    """Veredicto vigente guardado (los datos sin IA se repasan siempre: son gratis y los precios cambian)
    o uno nuevo con el presupuesto de fotos que quede. «sin_verificar» se vuelve a intentar en cada vuelta."""
    v = vigente(st, p)
    f = (fotos_de(p) or [None])[0]
    if v and v["estado"] != "sin_verificar" and v.get("precio_bloquea", True) == precio_bloquea \
            and (v["estado"] == "rechazado" or v.get("foto") in (f, None)):
        fotook = v["estado"] == "ok" or v.get("foto") == f
        if fotook:
            ok1, m1 = precio_check(p)
            ok2, m2 = duplicado_check(p, vivos)
            ok3, m3 = genero_logo_check(p)
            malos = [m for ok, m in ((ok1 or not precio_bloquea, m1), (ok2, m2), (ok3, m3)) if not ok]
            if v["estado"] == "ok" and not malos:
                v["precio_fuera_de_banda"] = not ok1
                return v
            if v["estado"] == "rechazado" and (malos or v.get("foto") == f):
                nv = dict(v)
                fotom = [m for m in v["motivos"] if not (m.startswith("precio") or m.startswith("repetido")
                         or m.startswith("logo de") or m.startswith("calzado de"))]
                nv["motivos"] = malos + fotom
                nv["precio_fuera_de_banda"] = not ok1
                if nv["motivos"]:
                    st["productos"][p["id"]] = nv
                    return nv
    nv = evaluar(p, vivos, st, presupuesto, con_foto, precio_bloquea)
    st["productos"][p["id"]] = nv
    if nv.get("precio_fuera_de_banda"):
        st["fuera_de_banda"][p["id"]] = {"nombre": p.get("name_es"), "precio": p.get("price_usd"),
                                         "margen": p.get("margin_pct"), "motivo": precio_check(p)[1], "fecha": TODAY}
    else:
        st["fuera_de_banda"].pop(p["id"], None)
    return nv


def aprobado(p, st=None):
    """True solo si el producto tiene un veredicto «ok» vigente (lo usa la aprobación a las 24 h y «Sí a todos»)."""
    st = st or cargar()
    v = vigente(st, p) if isinstance(p, dict) else (st["productos"].get(p) or None)
    return bool(v and v.get("v") == GATE_V and v.get("estado") == "ok")


def presupuesto_ia():
    try:
        return [int(os.environ.get("GATE_AI_BUDGET") or cfg().get("fotos_por_vuelta") or 40)]
    except ValueError:
        return [40]


# ------------------------------------------------------------------ uso desde calidad.py / aprobación
def reaplicar_rechazos(products, st, ocultar):
    """El motor de la tienda recalcula «hidden» cada hora: los productos rechazados vuelven a ocultarse aquí."""
    n = 0
    for p in products:
        v = vigente(st, p)
        if v and v["estado"] == "rechazado" and not p.get("hidden") and p.get("available") is not False:
            ocultar(p, TAG + "; ".join(v["motivos"])[:160])
            n += 1
    return n


def revisar_catalogo(products, ocultar, seco=False, presupuesto=None, tope_ocultar=0.35):
    """Repasa lo que YA está a la vista (primero lo que nunca se miró). Oculta sin borrar lo que no pasa.
    Freno: como mucho el 35 % de lo que está a la vista en una vuelta."""
    st = cargar()
    presupuesto = presupuesto or presupuesto_ia()
    vis = [p for p in products if not p.get("hidden") and p.get("available") is not False
           and not str(p.get("id", "")).startswith("productifi")]
    n_vis = len(vis)

    def prio(p):
        v = vigente(st, p)
        return (1 if v else 0, str((v or {}).get("fecha") or ""))

    def calidad(p):
        at = p.get("atractivo") if isinstance(p.get("atractivo"), dict) else {}
        return (float(at.get("nota") or 0), float(p.get("art_score") or 0), 1 if p.get("images_model") else 0,
                float(p.get("score") or 0), str(p.get("created") or ""))
    res = {"revisados": 0, "ok": 0, "rechazados": 0, "sin_verificar": 0, "ocultados": 0, "motivos": {}, "ejemplos": []}
    # 1.ª pasada (sin IA, gratis): repetidos y línea de marca. Entre dos repetidos se queda el mejor.
    vivos, pre = [], {}
    for p in sorted(vis, key=calidad, reverse=True):
        mot = [m for ok, m in (duplicado_check(p, vivos), genero_logo_check(p)) if not ok]
        if mot:
            pre[p["id"]] = mot
        elif not es_suplemento(p):
            vivos.append(p)
    # 2.ª pasada: la foto (lo nunca revisado primero) con el presupuesto de la vuelta
    cand = []
    for p in sorted(vis, key=prio):
        if p["id"] in pre:
            v = {"v": GATE_V, "estado": "rechazado", "motivos": pre[p["id"]], "avisos": [], "foto": (fotos_de(p) or [None])[0],
                 "fecha": TODAY, "precio_fuera_de_banda": not precio_check(p)[0], "precio_bloquea": False}
            st["productos"][p["id"]] = v
            if v["precio_fuera_de_banda"]:
                st["fuera_de_banda"][p["id"]] = {"nombre": p.get("name_es"), "precio": p.get("price_usd"),
                                                 "margen": p.get("margin_pct"), "motivo": precio_check(p)[1], "fecha": TODAY}
        else:
            v = veredicto(st, p, [], presupuesto, precio_bloquea=False)
        res["revisados"] += 1
        res[{"ok": "ok", "rechazado": "rechazados", "sin_verificar": "sin_verificar"}[v["estado"]]] += 1
        if v["estado"] == "rechazado":
            cand.append((p, v))
    limite = max(1, int(n_vis * tope_ocultar))
    for p, v in cand[:limite]:
        for m in v["motivos"]:
            k = re.sub(r"\d+([.,]\d+)?", "N", m)[:50]
            res["motivos"][k] = res["motivos"].get(k, 0) + 1
        if len(res["ejemplos"]) < 15:
            res["ejemplos"].append(f"{(p.get('name_es') or p['id'])[:48]} → {'; '.join(v['motivos'])[:110]}")
        if not seco:
            ocultar(p, TAG + "; ".join(v["motivos"])[:160])
        res["ocultados"] += 1
    res["frenados"] = max(0, len(cand) - limite)
    res["fuera_de_banda"] = len(st["fuera_de_banda"])
    guardar(st)
    return res


# ------------------------------------------------------------------ línea de comandos
def main():
    seco = "--seco" in sys.argv
    catalogo = "--catalogo" in sys.argv
    data = load_json("products.json", {"products": []})
    products = data.get("products", [])
    if not catalogo and not seco:
        print(__doc__)
        return 0
    if not any(env(k) for k in ("GEMINI_API_KEY", "GEMINI_API_KEY_2", "GEMINI_API_KEY_3", "GROQ_API_KEY", "OPENROUTER_API_KEY")):
        log("AVISO: ninguna clave de IA con visión: todo quedará «sin verificar» (nada se propone).")

    def ocultar(p, why):
        # archived = «calidad»: así el motor de la tienda no lo vuelve a mostrar (se oculta SIN borrar; reversible)
        p["hidden"], p["available"], p["hidden_reason"], p["archived"] = True, False, why, "calidad"

    res = revisar_catalogo(products, ocultar, seco=seco)
    log(json.dumps(res, ensure_ascii=False, indent=1))
    st = cargar()
    st["ultimo_informe"] = {"fecha": TODAY, "seco": seco, **{k: v for k, v in res.items()}}
    guardar(st)
    if not seco:
        save_json("products.json", data)
        try:
            from autonomous_store_engine import write_web_files
            write_web_files(products)
        except Exception as e:
            log(f"no pude rehacer la web: {str(e)[:120]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
