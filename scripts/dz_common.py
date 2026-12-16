"""
DAZMOND & Co. — Herramientas comunes para todos los scripts (solo Python estándar).

IMPORTANTE: el repositorio es público y los registros de GitHub Actions también.
Por eso los scripts NUNCA escriben en pantalla nombres, correos ni direcciones de clientes.
"""

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
NOW = datetime.now(timezone.utc)
TODAY = NOW.strftime("%Y-%m-%d")
UA = "DAZMOND-store/1.0"


def env(name):
    return (os.environ.get(name) or "").strip()


def load_json(name, default):
    path = name if os.path.isabs(name) else os.path.join(DATA, name)
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(name, obj):
    path = name if os.path.isabs(name) else os.path.join(DATA, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")


def slug(text):
    text = (text or "").lower()
    for a, b in (("á", "a"), ("é", "e"), ("í", "i"), ("ó", "o"), ("ú", "u"), ("ñ", "n"), ("ü", "u")):
        text = text.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def request(url, method="GET", headers=None, form=None, body=None, timeout=60, retries=2):
    """Llamada web sencilla. form = datos tipo formulario (Stripe); body = JSON."""
    data = None
    hdrs = {"User-Agent": UA}
    hdrs.update(headers or {})
    if form is not None:
        data = urllib.parse.urlencode(form, doseq=True).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/x-www-form-urlencoded")
    elif body is not None:
        data = json.dumps(body).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, data=data, method=method, headers=hdrs)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read().decode("utf-8")
                return json.loads(raw) if raw.strip() else {}
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "ignore")[:400]
            if e.code in (429, 500, 502, 503) and attempt < retries:
                time.sleep(3 * (attempt + 1))
                continue
            raise RuntimeError(f"HTTP {e.code}: {detail}")
        except urllib.error.URLError:
            if attempt < retries:
                time.sleep(3)
                continue
            raise


# ------------------------------------------------------------------ Stripe
def stripe(path, form=None, method=None):
    key = env("STRIPE_SECRET_KEY")
    return request(f"https://api.stripe.com/v1{path}", method or ("POST" if form is not None else "GET"),
                   {"Authorization": f"Bearer {key}"}, form=form)


# ----------------------------------------------------------------- Printify
def printify(path, body=None, method=None):
    token = env("PRINTIFY_TOKEN")
    return request(f"https://api.printify.com/v1{path}", method or ("POST" if body is not None else "GET"),
                   {"Authorization": f"Bearer {token}"}, body=body, timeout=120)


_SHOP = None


def printify_shop_id():
    """Número de tu tienda de Printify. Si no está en los secretos, lo busca solo con la clave:
    la tienda cuyo nombre contiene "DAZ" (o la única que haya)."""
    global _SHOP
    moved = load_json("printify_migration.json", {}).get("active_shop")
    if moved:  # tienda nueva sin Shopify, ya con todos los productos copiados
        return str(moved)
    if env("PRINTIFY_SHOP_ID"):
        return env("PRINTIFY_SHOP_ID")
    if _SHOP or not env("PRINTIFY_TOKEN"):
        return _SHOP
    try:
        shops = printify("/shops.json") or []
        pref = (load_json("config.json", {}).get("printify_shop_name") or "daz").lower()
        pick = next((s for s in shops if pref in str(s.get("title", "")).lower()), shops[0] if len(shops) == 1 else None)
        if pick:
            _SHOP = str(pick["id"])
            print(f"[printify] Tienda encontrada: {pick.get('title')} ({_SHOP})")
        else:
            print("[printify] Tienes varias tiendas y ninguna se llama DAZ…: pon PRINTIFY_SHOP_ID.")
    except Exception as e:
        print(f"[printify] No pude buscar tu tienda: {str(e)[:120]}")
    return _SHOP


# ----------------------------------------------------------------- Printful
def printful(path, body=None, method=None):
    token = env("PRINTFUL_TOKEN")
    headers = {"Authorization": f"Bearer {token}"}
    if env("PRINTFUL_STORE_ID"):
        headers["X-PF-Store-Id"] = env("PRINTFUL_STORE_ID")
    return request(f"https://api.printful.com{path}", method or ("POST" if body is not None else "GET"),
                   headers, body=body, timeout=120)


# ------------------------------------------------------------------- Brevo
def brevo(path, body=None, method=None):
    return request(f"https://api.brevo.com/v3{path}", method or ("POST" if body is not None else "GET"),
                   {"api-key": env("BREVO_API_KEY"), "Accept": "application/json"}, body=body)


# ---------------------------------------------------------------- Telegram
def tg_ready():
    return bool(env("TELEGRAM_BOT_TOKEN") and env("TELEGRAM_CHAT_ID"))


def telegram(method, fields=None, files=None):
    """Llama al bot. files = {"campo": ruta}. Devuelve la respuesta de Telegram."""
    token = env("TELEGRAM_BOT_TOKEN")
    url = f"https://api.telegram.org/bot{token}/{method}"
    if not files:
        return request(url, "POST", form=fields or {}, timeout=120)
    boundary = uuid.uuid4().hex
    body = b""
    for k, v in (fields or {}).items():
        body += f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode("utf-8")
    for field, path in files.items():
        with open(path, "rb") as f:
            data = f.read()
        body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field}\"; "
                 f"filename=\"{os.path.basename(path)}\"\r\nContent-Type: application/octet-stream\r\n\r\n").encode()
        body += data + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    req = urllib.request.Request(url, data=body, method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}", "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.loads(r.read().decode())


_AVISOS = os.path.join(DATA, "avisos_enviados.json")


def _ya_avisado(text, horas=24):
    """True si este mismo aviso ya se mandó en las últimas horas (así no llegan repetidos)."""
    import hashlib
    clave = hashlib.sha1((text or "").strip().encode("utf-8")).hexdigest()[:16]
    ahora = time.time()
    try:
        with open(_AVISOS, encoding="utf-8") as f:
            vistos = json.load(f)
    except Exception:
        vistos = {}
    vistos = {k: v for k, v in vistos.items() if ahora - v < 48 * 3600}
    repetido = clave in vistos and ahora - vistos[clave] < horas * 3600
    if not repetido:
        vistos[clave] = ahora
    try:
        with open(_AVISOS, "w", encoding="utf-8") as f:
            json.dump(vistos, f)
    except Exception:
        pass
    return repetido


def notify(text):
    """Mensaje privado para ti en Telegram (puede llevar datos de pedidos: solo lo ves tú).
    Solo sale si aporta algo: no se envían avisos vacíos ni el mismo aviso dos veces en 24 horas."""
    if not tg_ready():
        return
    if re.search(r"convertido en 0 productos|en 0 prendas", text or ""):
        print(f"[telegram] aviso sin contenido, no se envía: {(text or '')[:80]}")
        return
    if _ya_avisado(text):
        print(f"[telegram] aviso repetido en las últimas 24 h, no se envía: {(text or '')[:80]}")
        return
    try:
        for i in range(0, len(text), 3900):
            telegram("sendMessage", {"chat_id": env("TELEGRAM_CHAT_ID"), "text": text[i:i + 3900],
                                     "disable_web_page_preview": "true"})
    except Exception as e:
        print(f"[telegram] no se pudo enviar el aviso: {str(e)[:120]}")


# ----------------------------------------------------------------- precio tachado (precio de referencia)
_BLOQUEADAS = None


def tachado_bloqueado(pid):
    """True si precio_referencia.py ha quitado el precio tachado de esta pieza (no se ha cobrado el tiempo exigido).
    Solo afecta al texto «antes»: el precio que se cobra y los enlaces de Stripe no cambian nunca."""
    global _BLOQUEADAS
    if _BLOQUEADAS is None:
        try:
            _BLOQUEADAS = set((load_json("precio_referencia.json", {}).get("detalle") or {}).get("bloqueadas", {}))
        except Exception:
            _BLOQUEADAS = set()
    return pid in _BLOQUEADAS


# ----------------------------------------------------------------- textos de envío veraces
_VERAZ = [
    (r"\bworldwide shipping\b", "tracked international shipping"),
    (r"\b(ship(?:s|ped)?|deliver(?:s|ed)?|send(?:s)?|sent|available) worldwide(?: with tracking)?\b", r"\1 internationally with tracking"),
    (r"\bshipping worldwide\b", "tracked international shipping"),
    (r"\bworldwide (delivery|shipment)\b", r"tracked international \1"),
    (r"\benv[ií]os a todo el mundo\b", "envíos internacionales con seguimiento"),
    (r"\benv[ií]o a todo el mundo\b", "envío internacional con seguimiento"),
    (r"\benv[ií]os? disponibles? a todo el mundo\b", "envío internacional con seguimiento"),
    (r"\b(env[ií]an?|enviad[oa]s?|se env[ií]a|entregamos|enviamos|disponibles?) a todo el mundo\b",
     r"\1 a nivel internacional con seguimiento"),
    # «exclusividad worldwide», «y disponibilidad mundial»: también son promesas de alcance mundial (auditoría externa)
    (r"\s+and worldwide (?:availability|shipping|delivery)\b", ""),
    (r"\bworldwide (?:availability|reach)\b", ""),
    (r"\b(exclusivity|availability|delivery|reach|clients|customers|buyers|collectors|audience) worldwide\b", r"\1"),
    (r"\benv[ií]os? (?:internacionales? )?(?:a|en|por) (?:todo el mundo|el mundo entero)\b", "envío internacional con seguimiento"),
    (r"\s+(?:en|de) (?:todo el mundo|el mundo entero|nivel mundial)\b", ""),   # «exclusividad en todo el mundo»; «para todo el mundo» (= para todos) se respeta
    (r"\b(clients|customers|collectors|buyers) globally\b", r"\1"),
] + [
    # 16/12/2026 · Google Merchant Center «Misrepresentation»: nada de afirmaciones que la tienda no puede demostrar.
    # Cada pieza se imprime bajo pedido en talleres de Printful, Printify o InterestPrint (EE. UU., Europa y Asia):
    # no es hecha a mano, ni alta costura, ni a medida, ni edición limitada, ni «Made in USA» verificable,
    # y los tejidos «silk velvet» del proveedor son poliéster con tacto de terciopelo, no seda.
    # Las sustituciones son idempotentes (aplicarlas dos veces no cambia nada).
    (r"\s*\((?:made in (?:the )?u\.?s\.?a?\.?|hech[oa]s? en (?:los )?(?:ee\. ?uu\.?|eeuu|estados unidos|usa))\)", ""),
    (r"\s*[-·,]?\s*\bmade in (?:the )?(?:u\.?s\.?a\b\.?|united states)", ""),
    (r"\s*[-·,]?\s*\b(?:hech[oa]s?|fabricad[oa]s?|confeccionad[oa]s?) en (?:los )?(?:ee\. ?uu\.?|eeuu|estados unidos|usa)\b", ""),
    (r"\bhaute couture\b", "designer fashion"),
    (r"\bcouture\b", "designer"),
    (r"\balta costura\b", "diseño de autor"),
    (r"\bmade[- ]to[- ]measure\b", "made-to-order"),
    (r"\ba medida\b(?! que)", "bajo pedido"),
    (r"\b(?:hand[- ]?made|hand[- ]?crafted|hand[- ]?sewn)\b", "made to order"),
    (r"\bartisan(?:al)? craft(?:ed|smanship)?\b", "made-to-order production"),
    (r"\bartisan(?:al|[- ]made)?\b", "designer"),
    (r"\b(?:hech[oa]s? a mano|confecci[oó]n artesanal)\b", "bajo pedido"),
    (r"\bartesanal(?:es)?\b", "de autor"),
    (r"\s+(?:in|of) limited (?:units|quantities|numbers|runs?|editions?)\b", ""),
    (r"\s+and limited (?:units|quantities)\b", ""),
    (r"\s+(?:with|in) limited (?:units|quantities|stock)\b", ""),
    (r"\blimited (?:units|quantities|stock)(?: available)?\b", "made to order"),
    (r"\s+(?:con|en) unidades limitadas\b", ""),
    (r"\bunidades limitadas(?: disponibles)?\b", "hecho bajo pedido"),
    (r"\s+and limited\b(?= (?:character|experience))", ""),
    (r"\s+with limited availability\b", ""),
    (r"\s+(?:con|de) disponibilidad limitada\b", ""),
    (r"\blimited[- ](?:edition|run)s?\b", "made-to-order"),
    (r"\bone[- ]of[- ]a[- ]kind\b", "original"),
    (r"\s*[-·,]?\s*\b(?:last|final) (?:pieces|units)(?: available)?\b", ""),
    (r"\s+(?:en|de) (?:tiradas?|ediciones?|edici[oó]n|unidades) limitadas?\b", ""),
    (r"\bedici(?:[oó]n|ones) limitadas?\b", "diseño original"),
    (r"\btiradas? limitadas?\b", "diseños originales"),
    (r"\birrepetibles\b", "originales"),
    (r"\birrepetible\b", "original"),
    (r"\s*[-·,]?\s*\b[uú]ltimas unidades\b", ""),
    (r"\bsilk[- ]velvet\b", "velvet-touch"),
    (r"\bsilk\b(?![- ]?(?:screen|road))", "silky"),
    (r"\bterciopelo de seda\b", "tejido con tacto de terciopelo"),
    (r"(?<!efecto )\b(?:de )?seda\b", "efecto seda"),
]

# Palabras que nunca pueden ir en textos generales de la web (barra superior, portada, banners de la IA):
# si aparecen, el texto se descarta entero (no se intenta arreglar).
_AFIRMACION_PROHIBIDA = re.compile(
    r"made in (?:the )?usa|hech[oa]s? en (?:ee|usa|estados)|hand[- ]?made|hand[- ]?crafted|artisan|artesan|a mano\b"
    r"|couture|alta costura|made[- ]to[- ]measure|\ba medida\b(?! que)|tailor|sastrer|limited|limitad|irrepetible"
    r"|one[- ]of[- ]a[- ]kind|last pieces|[uú]ltimas unidades|\bsilk|\bseda\b|cashmere|cachemir|\bwool\b|\blana\b"
    r"|genuine leather|cuero aut|piel aut|\bcotton\b|algod[oó]n|worldwide|todo el mundo|best[- ]?sell|m[aá]s vendid"
    r"|\b#?1\b|n[º°o]\.? ?1|\breviews?\b|rese[ñn]as|stars?\b|estrellas|guarantee|garant[ií]a|% ?off|descuento",
    re.I)


def enlaces_pago_caidos():
    """Ids de producto cuyo enlace de pago de Stripe está desactivado, ya no existe o cobra otro precio
    (lo comprueba cada día scripts/enlaces_pago.py, solo leyendo). Esas piezas NO se pueden comprar tal cual:
    salen de la web y de los catálogos (Google: «producto que no se puede pedir» = tergiversación)."""
    try:
        e = load_json("enlaces_pago.json", {}).get("enlaces", {})
    except Exception:
        return set()
    return {v.get("producto") for v in e.values() if v.get("estado") in ("inactivo", "no_existe", "precio")}


def afirmacion_prohibida(texto):
    """True si un texto general (banner, portada) contiene una afirmación que la tienda no puede demostrar."""
    return bool(texto and _AFIRMACION_PROHIBIDA.search(str(texto)))


def envio_veraz(texto):
    """Quita «a todo el mundo / worldwide» de los textos de envío: la tienda envía a unos 40 países, no a todos
    (lo que dice la política: envío internacional con seguimiento). Google lo considera información engañosa."""
    if not texto:
        return texto
    import re as _re

    def _sub(pat, rep, t):
        def f(m):
            out = m.expand(rep)
            return out[:1].upper() + out[1:] if m.group(0)[:1].isupper() else out
        return _re.sub(pat, f, t, flags=_re.I)
    for pat, rep in _VERAZ:
        texto = _sub(pat, rep, texto)
    return texto
