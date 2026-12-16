"""Núcleo del equipo de motores de la web (solo Python estándar).

Cada web tiene su propio equipo (nombre en equipo/marca.json) y trabaja SOLO dentro de este repositorio:
lee su propio catálogo (data/), sus propias páginas y sus propios archivos. Nunca lee ni escribe datos de otro negocio.
Cada motor devuelve {resumen, acciones, datos, md, dueno}; el ejecutor lo guarda en equipo/estado/ firmado por el equipo.
Reglas fijas: precios, pagos, Stripe, cupones, correos a clientes y publicaciones en redes solo se PROPONEN
(archivos en equipo/propuestas/); lo que cambia la web en vivo pasa antes por los filtros de calidad de este módulo.
"""
import html as _html
import json
import os
import re
import sys
import threading
import time
import urllib.request
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EQ = os.path.join(ROOT, "equipo")
ESTADO = os.path.join(EQ, "estado")
PROPUESTAS = os.path.join(EQ, "propuestas")
NOW = datetime.now(timezone.utc)
HOY = NOW.strftime("%Y-%m-%d")
DIA_SEMANA = NOW.weekday()  # 0 = lunes

REGISTRO = []  # [(meta, función)]


def motor(id, grupo, nombre, hace, fuente, frecuencia="diario", ventas=False, pesado=False):
    """Registra un motor. frecuencia: 'diario' o 'semanal' (se reparte por día de la semana según el id)."""
    def deco(f):
        REGISTRO.append(({"id": id, "grupo": grupo, "nombre": nombre, "hace": hace, "fuente": fuente,
                          "frecuencia": frecuencia, "ventas": ventas, "pesado": pesado}, f))
        return f
    return deco


# ---------------------------------------------------------------- archivos
def ruta(*p):
    return os.path.join(ROOT, *p)


def leer(rel, defecto=None, texto=False):
    try:
        with open(ruta(rel), encoding="utf-8") as f:
            t = f.read()
        return t if texto else json.loads(t)
    except Exception:
        return defecto


def escribir(rel, contenido):
    p = ruta(rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    if not isinstance(contenido, str):
        contenido = json.dumps(contenido, ensure_ascii=False, indent=1)
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            if f.read() == contenido:
                return False
    with open(p, "w", encoding="utf-8") as f:
        f.write(contenido)
    return True


def marca():
    return leer("equipo/marca.json", {})


def propuesta(nombre, contenido):
    return escribir(f"equipo/propuestas/{nombre}", contenido)


def memoria(nombre):
    return leer(f"equipo/memoria/{nombre}.json", {})


def guardar_memoria(nombre, d):
    return escribir(f"equipo/memoria/{nombre}.json", d)


def firma(grupo=None):
    m = marca()
    g = (m.get("grupos") or {}).get(grupo, {}) if grupo else {}
    return f"— {m.get('equipo', 'Equipo')}" + (f" · {g.get('puesto', grupo)}" if grupo else "") + f", equipo de {m.get('jefe', '')} ({m.get('nombre_corto', '')})"


# ---------------------------------------------------------------- catálogo
_CAT = {}


def _nota(x):
    """Nota de atractivo de la foto (0-10): número directo, o {'nota': n} como en DAZ Premium Fit."""
    if isinstance(x, dict):
        x = x.get("nota")
    try:
        return float(x or 0)
    except (TypeError, ValueError):
        return 0.0


def catalogo():
    """Lista de productos VISIBLES (los que tienen página) con los campos que usan los motores."""
    if "v" in _CAT:
        return _CAT["v"]
    idx = (leer("data/index.json", {}) or {}).get("products", [])
    full = {p.get("id"): p for p in (leer("data/products.json", {}) or {}).get("products", [])}
    try:  # textos veraces (sin «Silk», «Made in USA», «Limited», «couture»…): las mismas reglas que la web
        import sys as _sys
        _sys.path.insert(0, ruta("scripts"))
        from dz_common import envio_veraz as _veraz
    except Exception:
        _veraz = lambda t: t  # noqa: E731
    out = []
    for i in idx:
        if not i.get("available", True) or not i.get("page", True):
            continue
        f = full.get(i["id"], {})
        if f.get("hidden"):
            continue
        cat = (i.get("categories") or f.get("categories") or [""])[0]
        out.append({
            "id": i["id"], "name_en": _veraz(i.get("name_en") or f.get("name_en") or ""), "name_es": _veraz(i.get("name_es") or f.get("name_es") or ""),
            "price": float((f.get("offer") or {}).get("price_usd") or i.get("price_usd") or f.get("price_usd") or 0),
            "cat": cat, "color": i.get("color") or f.get("color") or "", "img": i.get("img") or "",
            "imgs": f.get("display_images") or [], "desc_en": _veraz(f.get("desc_en") or ""), "desc_es": _veraz(f.get("desc_es") or ""),
            "sizes": f.get("sizes") or [], "cost": f.get("cost_usd"), "ship": float(f.get("shipping_worst_usd") or f.get("shipping_usd") or 0), "created": i.get("created") or f.get("created") or "",
            "rank": i.get("rank") or 0, "art": _nota(i.get("art_score") if i.get("art_score") is not None else f.get("atractivo")), "fam": i.get("fam") or "",
            "badge": i.get("badge") or "", "material": f.get("material") or "", "supplier": f.get("supplier") or "",
            "size_chart": bool(f.get("size_chart") or f.get("size_guide")),
            "link": (f.get("offer") or {}).get("payment_link") or f.get("stripe_payment_link") or "",
            "page": os.path.exists(ruta("p", i["id"], "index.html")),
        })
    _CAT["v"] = out
    return out


def pagina(pid):
    return leer(f"p/{pid}/index.html", "", texto=True)


def sitio():
    c = leer("data/config.json", {})
    return (c.get("site_url") or "https://" + (c.get("domain") or "")).rstrip("/")


def cfg():
    return leer("data/config.json", {})


def paginas_html():
    """Rutas relativas de todas las páginas .html propias (sin assets ni data)."""
    out = []
    for base in ("p", "shop", "tienda", "es", "policies", "contact", "about", "colecciones", "collections", "regalos", "gifts", "journal", "find", "faq", "preguntas", "new", "editors-picks"):
        for d, _, fs in os.walk(ruta(base)):
            if "index.html" in fs:
                out.append(os.path.relpath(os.path.join(d, "index.html"), ROOT))
    if os.path.exists(ruta("index.html")):
        out.append("index.html")
    return sorted(out)


# ---------------------------------------------------------------- texto
ES_PALABRAS = set("""de del para con sin hombre mujer hombres mujeres camisa camisas camiseta camisetas sudadera sudaderas pantalon pantalones
chandal chandales sandalias chanclas zapatillas zapatos gorro gorros bufanda bufandas bolso bolsos vestido vestidos mono monos ropa deportiva
deportivo compresion envio gratis compra ahora desde negro negra blanco blanca azul rojo roja verde gris oro plata el la los las una un y o en por
cartera carteras bañador bañadores calcetines chaqueta chaquetas abrigo abrigos jersey sueter cinturon cinturones regalo regalos tigre conejita
sujetador sujetadores mallas pantalon corto cortos falda faldas""".split())


def es_espanol(t):
    """True si el texto lleva palabras claramente españolas (para no mezclar idiomas en una página en inglés)."""
    pal = re.findall(r"[a-záéíóúñü]+", (t or "").lower())
    if not pal:
        return False
    n = sum(1 for p in pal if p in ES_PALABRAS)
    return n >= 1 and n / len(pal) >= 0.12 or bool(re.search(r"[¿¡ñ]", t or ""))


def limpio(t):
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", t or "")))).strip()


def meta_de(h):
    g = lambda rx: (re.search(rx, h or "", re.I | re.S) or [None, ""])[1]
    return {"title": _html.unescape(g(r"<title>(.*?)</title>")).strip(),
            "desc": _html.unescape(g(r'<meta name="description" content="(.*?)"')).strip(),
            "h1": len(re.findall(r"<h1[ >]", h or "")),
            "canon": g(r'<link rel="canonical" href="(.*?)"'),
            "imgs": re.findall(r"<img\b[^>]*>", h or ""),
            "ld": re.findall(r'<script type="application/ld\+json">(.*?)</script>', h or "", re.S)}


# ---------------------------------------------------------------- red
def http(url, timeout=12, metodo="GET", cabeceras=None, datos=None):
    req = urllib.request.Request(url, method=metodo, data=datos, headers={"User-Agent": "Mozilla/5.0 (compatible; equipo-web/1.0)", **(cabeceras or {})})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            cuerpo = r.read(400000) if metodo in ("GET", "POST") else b""
            return {"estado": r.status, "cuerpo": cuerpo.decode("utf-8", "replace"), "ms": int((time.time() - t0) * 1000), "cab": dict(r.headers)}
    except urllib.error.HTTPError as e:
        return {"estado": e.code, "cuerpo": "", "ms": int((time.time() - t0) * 1000), "cab": {}}
    except Exception as e:
        return {"estado": 0, "cuerpo": "", "ms": int((time.time() - t0) * 1000), "cab": {}, "error": str(e)[:100]}


def gh(path, timeout=20):
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
    h = {"Accept": "application/vnd.github+json"}
    if tok:
        h["Authorization"] = f"Bearer {tok}"
    r = http("https://api.github.com/" + path, timeout, cabeceras=h)
    try:
        return json.loads(r["cuerpo"]) if r["estado"] == 200 else None
    except Exception:
        return None


# ---------------------------------------------------------------- IA gratuita con respaldo (opcional, nunca obligatoria)
_IA = {"n": 0, "max": 6}
# Modelos de Gemini en orden (Google retira modelos para cuentas nuevas: 404). GEMINI_MODELS (separados por comas) los cambia.
MODELOS_GEMINI = ["gemini-3.5-flash-lite", "gemini-3.6-flash", "gemini-3.1-flash-lite", "gemini-flash-lite-latest", "gemini-flash-latest"]


def modelos_gemini():
    pref = [m.strip() for m in os.environ.get("GEMINI_MODELS", "").split(",") if m.strip()]
    return list(dict.fromkeys(pref + MODELOS_GEMINI))


def ia(prompt, max_tokens=700):
    """Cadena gratuita: Gemini (3 claves) → Groq (openai/gpt-oss-120b) → OpenRouter. Devuelve texto o None. Máx. 6 llamadas por vuelta."""
    if _IA["n"] >= _IA["max"]:
        return None
    _IA["n"] += 1
    claves = [os.environ.get(k) for k in ("GEMINI_API_KEY", "GEMINI_API_KEY_2", "GEMINI_API_KEY_3") if os.environ.get(k)]
    for modelo in modelos_gemini():
        for key in claves:
            r = http(f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent?key={key}", 25, "POST",
                     {"Content-Type": "application/json"}, json.dumps({"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"maxOutputTokens": max_tokens}}).encode())
            if r["estado"] in (400, 404):
                break  # modelo retirado o no disponible para esta cuenta: el siguiente modelo
            try:
                return json.loads(r["cuerpo"])["candidates"][0]["content"]["parts"][0]["text"].strip()
            except Exception:
                continue
    for url, key, modelo in (("https://api.groq.com/openai/v1/chat/completions", os.environ.get("GROQ_API_KEY"), "openai/gpt-oss-120b"),
                             ("https://openrouter.ai/api/v1/chat/completions", os.environ.get("OPENROUTER_API_KEY"), "meta-llama/llama-3.3-70b-instruct:free")):
        if not key:
            continue
        r = http(url, 30, "POST", {"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
                 json.dumps({"model": modelo, "messages": [{"role": "user", "content": prompt}], "max_tokens": max_tokens}).encode())
        try:
            return json.loads(r["cuerpo"])["choices"][0]["message"]["content"].strip()
        except Exception:
            continue
    return None


# ---------------------------------------------------------------- utilidades de salida
def tabla(cab, filas):
    out = ["| " + " | ".join(cab) + " |", "|" + "|".join("---" for _ in cab) + "|"]
    out += ["| " + " | ".join(str(c).replace("|", "/") for c in f) + " |" for f in filas]
    return "\n".join(out)


def r(resumen, acciones=None, datos=None, md="", dueno=None):
    return {"resumen": resumen, "acciones": acciones or [], "datos": datos or {}, "md": md, "dueno": dueno or []}


def top(items, clave, n=10, rev=True):
    return sorted(items, key=clave, reverse=rev)[:n]


def dias_hasta(mes, dia):
    h = NOW.date()
    f = h.replace(month=mes, day=dia)
    if f < h:
        f = f.replace(year=h.year + 1)
    return (f - h).days


# ---------------------------------------------------------------- vocabulario (categorías y colores en inglés, para búsquedas de EE. UU.)
CAT_EN = {
    "camisas": "shirts", "camiseta": "t-shirts", "chandal-sudaderas": "hoodies and sweatshirts", "bolsos-carteras": "bags and wallets",
    "ropa-interior": "underwear", "abrigo-chaqueta-sueter": "jackets and sweaters", "polos": "polo shirts", "polo": "polo shirts",
    "sandalias-chanclas-hombre": "slides and sandals", "sandalias-chanclas": "slides and sandals", "camisetas-blusas-tops": "tops and blouses",
    "batas-pijamas": "robes and pajamas", "albornoz-pijama": "robes and pajamas", "chaqueta-sudadera-sueter": "jackets and sweaters",
    "trajes-bano": "swimwear", "banador": "swim trunks", "vestidos-monos-petos": "dresses and jumpsuits", "conjuntos": "matching sets",
    "falda": "skirts", "gorro-bufanda": "hats and scarves", "gorros-bufandas": "hats and scarves", "pantalones": "pants",
    "pantalones-cortos": "shorts", "botas-botines-hombre": "boots", "botas-botines": "boots", "zapatillas-hombre": "sneakers",
    "zapatillas": "sneakers", "americana-blazer": "blazers", "decor": "home decor", "camisetas-deportivas": "workout tops",
    "mallas-leggings": "compression tights", "leggings": "leggings"}
GENERO_EN = {"hombre": "men's", "mujer": "women's", "calzado-hombre": "men's", "calzado-mujer": "women's", "decor": ""}
COLOR_EN = {"white": "white", "blanco": "white", "black": "black", "negro": "black", "navy": "navy", "red": "red", "rojo": "red",
            "pink": "pink", "rosa": "pink", "blue": "blue", "azul": "blue", "green": "green", "verde": "green", "grey": "grey", "gray": "grey",
            "gris": "grey", "heather grey": "grey", "gold": "gold", "oro": "gold", "purple": "purple", "morado": "purple", "maroon": "maroon",
            "yellow": "yellow", "amarillo": "yellow", "beige": "beige", "brown": "brown", "marron": "brown", "orange": "orange", "naranja": "orange"}


def categoria_en(cat):
    g, _, c = (cat or "").partition("/")
    if not c:
        g, c = "", g
    return (GENERO_EN.get(g, ""), CAT_EN.get(c, c.replace("-", " ")))


def color_en(c):
    c = (c or "").strip().lower()
    for k, v in COLOR_EN.items():
        if c == k or c.startswith(k + " "):
            return v
    return ""


def margen(p, precio=None):
    """Beneficio real en USD de una pieza: precio − coste − envío (peor caso) − comisión de Stripe (2,9 % + 0,30). None si no hay coste."""
    if not p.get("cost"):
        return None
    pr = p["price"] if precio is None else precio
    return round(pr - p["cost"] - p.get("ship", 0) - pr * 0.029 - 0.30, 2)


def tit(t):
    """Mayúscula inicial en cada palabra sin romper los apóstrofos (men's → Men's)."""
    return " ".join(w[:1].upper() + w[1:] for w in (t or "").split(" "))


def absoluta(u):
    return u if u.startswith("http") else sitio() + "/" + u.lstrip("/")


# ---------------------------------------------------------------- ayudas de la ola 150 (caché compartida entre motores y DNS)
_LOCK = threading.Lock()
_HTML = {}


def todas():
    """{ruta relativa: html} de todas las páginas propias, leídas UNA sola vez por vuelta (la comparten todos los motores)."""
    with _LOCK:
        if "t" not in _HTML:
            d = {}
            for rel in paginas_html():
                try:
                    with open(ruta(rel), encoding="utf-8", errors="replace") as f:
                        d[rel] = f.read()
                except OSError:
                    pass
            _HTML["t"] = d
        return _HTML["t"]


def fichas_html():
    return {k: v for k, v in todas().items() if k.startswith("p/")}


def otras_html():
    return {k: v for k, v in todas().items() if not k.startswith("p/")}


def doh(nombre, tipo="TXT", timeout=8):
    """Consulta DNS pública (Cloudflare DNS sobre HTTPS, gratis). Devuelve lista de respuestas, [] si no hay, None si no hubo red."""
    r_ = http(f"https://cloudflare-dns.com/dns-query?name={nombre}&type={tipo}", timeout, cabeceras={"Accept": "application/dns-json"})
    if r_["estado"] != 200:
        return None
    try:
        return [a.get("data", "") for a in json.loads(r_["cuerpo"]).get("Answer", []) or []]
    except Exception:
        return None


FAMILIA = [("home", ("home decor",)), ("shoes", ("sneakers", "boots", "slides", "sandals", "pantuflas", "zuecos")), ("acc", ("bags", "hats", "scarves")),
           ("dress", ("dresses", "matching sets")), ("swim", ("swim",)), ("under", ("underwear", "robes")),
           ("bottoms", ("pants", "shorts", "skirts", "leggings", "tights")), ("outer", ("hoodies", "jackets", "sweaters", "blazers")),
           ("tops", ("shirts", "t-shirts", "tops", "polo"))]
COMPLEMENTO = {"tops": ("bottoms", "outer", "acc"), "outer": ("tops", "bottoms", "acc"), "bottoms": ("tops", "outer", "shoes"), "dress": ("acc", "shoes", "outer"),
               "shoes": ("bottoms", "tops", "acc"), "acc": ("tops", "outer", "bottoms"), "swim": ("acc", "shoes", "tops"), "under": ("tops", "bottoms"), "home": ("home", "acc")}


def familia(cat):
    """Familia de prenda (tops, outer, bottoms, dress, shoes, acc, swim, under, home) a partir de la categoría del catálogo."""
    nombre = categoria_en(cat)[1].lower()
    for f, claves in FAMILIA:
        if any(k in nombre for k in claves):
            return f
    return "otros"


def genero(cat):
    g = categoria_en(cat)[0]
    return "women" if g.startswith("women") else ("men" if g.startswith("men") else "")


def previo(motor_id, defecto=None):
    """Último resultado guardado de otro motor (para no recalcular)."""
    return (leer(f"equipo/estado/{motor_id}.json", {}) or {}).get("datos", defecto if defecto is not None else {})
