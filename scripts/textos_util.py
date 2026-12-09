"""
DAZMOND — Utilidades comunes de los motores de textos (titulos_unicos, descripciones, traducciones, destacados_feed).
Solo Python estándar. Los motores de textos:
  · NUNCA tocan precios (se comprueba con una foto de los precios antes y después; si algo cambia, no se guarda);
  · guardan el texto anterior en data/textos_antes.json para poder volver (--revertir);
  · marcan la pieza con locked_copy para que el motor horario no pise el cambio (y respetan owner_lock);
  · solo escriben con datos que existen en la pieza (nada inventado) y pasan por las reglas de auditoria_externa.
"""

import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import TODAY, envio_veraz, load_json, save_json  # noqa: E402
from motores_util import guardar  # noqa: E402

CAMPOS_PRECIO = ("price_usd", "offer", "cost_usd", "shipping_usd", "shipping_worst_usd", "margin_pct", "markup_adjust",
                 "price_history", "stripe_payment_link", "stripe_link_id", "stripe_price_cents", "stripe_product_id",
                 "stripe_offer_link_id", "stripe_offer_cents", "locked_price", "fixed_price")


def log(motor, msg):
    print(f"[{motor}] {msg}", flush=True)


# ----------------------------------------------------------------- productos
def cargar():
    data = load_json("products.json", {"products": []})
    return data, data.get("products", [])


def visibles(products):
    return [p for p in products if not p.get("hidden") and p.get("available") is not False]


def protegido(p):
    """Piezas que no se tocan: decididas por el dueño (owner_lock) o archivadas."""
    return bool(p.get("owner_lock") or p.get("archived"))


def foto_precios(products):
    """Copia de todo lo que sea precio, para comprobar al final que no ha cambiado nada."""
    return {p["id"]: json.dumps({k: p.get(k) for k in CAMPOS_PRECIO}, sort_keys=True, default=str) for p in products}


def precios_intactos(antes, products):
    despues = foto_precios(products)
    return [i for i, v in antes.items() if despues.get(i) != v]


def guardar_productos(data, products, antes, motor):
    """Guarda products.json y rehace los archivos de la web. Si algún precio hubiera cambiado, NO guarda."""
    mal = precios_intactos(antes, products)
    if mal:
        log(motor, f"ALTO: {len(mal)} precios habrían cambiado; no se guarda nada")
        return False
    data["products"] = products
    save_json("products.json", data)
    try:  # la web (index.json e items/) se actualiza ya con los textos nuevos
        from autonomous_store_engine import write_web_files
        write_web_files(products)
    except Exception as e:
        log(motor, f"la web se actualiza en la próxima vuelta del motor ({type(e).__name__})")
    return True


# ------------------------------------------------------- texto anterior (para volver)
def recordar(pid, campo, valor):
    """Guarda el valor ORIGINAL de un campo la primera vez que un motor lo cambia."""
    h = load_json("textos_antes.json", {"productos": {}})
    h.setdefault("productos", {}).setdefault(pid, {}).setdefault(campo, {"valor": valor, "fecha": TODAY})
    save_json("textos_antes.json", h)


class Memoria:
    """Versión sin escribir en disco a cada cambio: se acumula y se guarda una vez al final."""
    def __init__(self):
        self.h = load_json("textos_antes.json", {"productos": {}})
        self.h.setdefault("productos", {})

    def recordar(self, pid, campo, valor):
        self.h["productos"].setdefault(pid, {}).setdefault(campo, {"valor": valor, "fecha": TODAY})

    def guardar(self):
        save_json("textos_antes.json", self.h)


def revertir(cuales, campos=None):
    """Devuelve los textos originales. cuales = id de pieza o 'todo'. Devuelve cuántas piezas volvieron."""
    data, products = cargar()
    mem = load_json("textos_antes.json", {"productos": {}}).get("productos", {})
    antes = foto_precios(products)
    n = 0
    for p in products:
        if cuales != "todo" and p["id"] != cuales:
            continue
        for campo, reg in (mem.get(p["id"]) or {}).items():
            if campos and campo not in campos:
                continue
            p[campo] = reg["valor"]
            n += 1
    if n:
        guardar_productos(data, products, antes, "revertir")
    return n


# -------------------------------------------------------------- reglas de texto
def reglas():
    import auditoria_externa as A
    return A


def texto_limpio(texto, lang):
    """(ok, motivo): marcas ajenas, promesas falsas, promoción, emojis, idioma mezclado, envío mundial."""
    A = reglas()
    t = texto or ""
    if A.marcas_ajenas(t):
        return False, "marca ajena"
    if A.RE_PROMESAS.search(t):
        return False, "promesa falsa"
    if A.EMOJI.search(t):
        return False, "emojis"
    if re.search(r"[!?]{2,}|https?://|www\.", t):
        return False, "símbolos"
    if envio_veraz(t) != t:
        return False, "envío mundial"
    if lang == "en" and A.idioma_equivocado(t, "en"):
        return False, "español en el texto inglés"
    return True, ""


# ----------------------------------------------------------------- datos reales
MATERIALES = [("cotton", "algod"), ("polyester", "poli[eé]ster"), ("wool", "lana"), ("leather", "cuero|piel"),
              ("silk", "seda"), ("linen", "lino"), ("nylon", "nailon|nylon"), ("spandex|elastane", "elastano|spandex"),
              ("fleece", "forro polar|fleece|pelo"), ("denim", "denim|vaquer"), ("cashmere", "cachemir"),
              ("viscose|rayon", "viscosa|rayón"), ("softshell", "softshell"), ("ceramic", "cer[aá]mic"),
              ("velvet", "terciopelo"), ("satin", "sat[eé]n|raso"), ("suede", "ante"), ("canvas", "lona"),
              ("acrylic", "acr[ií]lic"), ("rubber", "goma|caucho"), ("mesh", "malla"), ("jersey", "jersey"),
              ("knit", "punto"), ("lace", "encaje"), ("twill", "sarga"), ("waterproof", "impermeable"),
              ("breathable", "transpirable"), ("stretch", "el[aá]stic"), ("organic", "org[aá]nic"),
              ("recycled", "reciclad"), ("wrinkle", "arrugas")]
RE_NO_ENVIO = re.compile(r"made to order|worldwide|shipping|hecho bajo|bajo pedido|bajo demanda|a medida|env[ií]o|confecci", re.I)


def lineas_reales(p, lang):
    """Líneas de details_<lang> que NO son de confección/envío: son datos de la pieza (composición, corte, cierre...)."""
    out = []
    for ln in str(p.get(f"details_{lang}") or "").split("\n"):
        ln = ln.strip().lstrip("·•- ").strip()
        if ln and not RE_NO_ENVIO.search(ln):
            out.append(ln)
    return out


def cuidados(p):
    """Frases de cuidado que vengan del proveedor (details_src), si existen."""
    src = str(p.get("details_src") or "")
    fr = re.split(r"(?<=[.!?])\s+|\n+", src)
    return [f.strip() for f in fr if re.search(r"\b(wash|machine|tumble|iron|bleach|dry clean|care|lavar|lavadora|planch)", f, re.I)][:3]


def hechos(p):
    """Todo lo que realmente sabemos de la pieza (y nada más)."""
    h = {"tipo": p.get("ai_type") or "", "color": p.get("color") or "", "material": p.get("material") or "",
         "tallas": p.get("sizes") or [], "genero": p.get("gender") or "", "titulo_proveedor": p.get("source_title") or "",
         "datos_en": lineas_reales(p, "en"), "datos_es": lineas_reales(p, "es"), "cuidados": cuidados(p)}
    if p.get("size_chart"):
        h["tabla_de_tallas"] = True
    src = str(p.get("details_src") or "")
    if src:
        h["texto_proveedor"] = src[:700]
    return {k: v for k, v in h.items() if v not in ("", [], None)}


def materiales_en(texto):
    """Materiales/tejidos que menciona un texto (clave = patrón inglés)."""
    t = (texto or "").lower()
    return {en for en, es in MATERIALES if re.search(en, t) or re.search(es, t)}


def sin_inventos(nuevo, hechos_dict):
    """True si el texto nuevo no añade materiales ni cifras que no estén en los datos."""
    base = json.dumps(hechos_dict, ensure_ascii=False).lower()
    if materiales_en(nuevo) - materiales_en(base):
        return False
    nums_nuevo = set(re.findall(r"\d+", nuevo or ""))
    return nums_nuevo <= set(re.findall(r"\d+", base))


# ------------------------------------------------------------------------- IA
def ia_lista():
    try:
        import ai_vision
        return ai_vision.ready()
    except Exception:
        return False


def foto_inline(url):
    """Foto de la pieza lista para Gemini (base64) o None. Locales (assets/...) o https; máximo 3 MB."""
    import base64
    import urllib.request
    from dz_common import ROOT, UA
    try:
        if str(url).startswith("http"):
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=20) as r:
                raw = r.read(3_000_001)
        else:
            with open(os.path.join(ROOT, str(url).lstrip("/")), "rb") as f:
                raw = f.read(3_000_001)
    except Exception:
        return None
    if not raw or len(raw) > 3_000_000:
        return None
    mime = "image/png" if raw[:4] == b"\x89PNG" else "image/webp" if raw[8:12] == b"WEBP" else "image/jpeg"
    return {"inline_data": {"mime_type": mime, "data": base64.b64encode(raw).decode()}}


def ia_json(prompt, temperatura=0.5, fotos=()):
    """Pide un JSON a Gemini (scripts/ai_vision.py: varias claves y modelos de reserva). dict o None.
    fotos = partes inline_data opcionales (ver foto_inline)."""
    try:
        import ai_vision
    except Exception:
        return None
    partes = [{"text": prompt}] + [f for f in fotos if f]
    return ai_vision.generate_json({"contents": [{"role": "user", "parts": partes}],
                                    "generationConfig": {"responseMimeType": "application/json", "temperature": temperatura}})


def ia_agotada():
    try:
        import ai_vision
        return bool(ai_vision.DAY_LIMIT_HIT)
    except Exception:
        return False


# ------------------------------------------------------------ estado y contadores
def ya_hoy(nombre):
    return load_json(f"{nombre}.json", {}).get("fecha") == TODAY and bool(load_json(f"{nombre}.json", {}).get("completo"))


def registrar(nombre, metricas, detalle=None, sumar=()):
    """Guarda data/<nombre>.json: histórico de 30 días + contadores acumulados (las claves de `sumar` se suman en
    cada vuelta: cada vuelta hace trabajo distinto, así que no se cuenta nada dos veces)."""
    previo = load_json(f"{nombre}.json", {})
    cont = {k: v for k, v in (previo.get("contadores") or {}).items() if not k.startswith("_")}
    for k in sumar:
        cont[f"total_{k}"] = int(cont.get(f"total_{k}", 0)) + int(metricas.get(k, 0))
    cont["vueltas"] = int(cont.get("vueltas", 0)) + 1
    ant = guardar(nombre, metricas, detalle)
    est = load_json(f"{nombre}.json", {})
    est["contadores"] = cont
    est["completo"] = True
    save_json(f"{nombre}.json", est)
    return ant


def argumento(nombre, argv=None):
    argv = sys.argv[1:] if argv is None else argv
    return nombre in argv


def valor_argumento(nombre, argv=None, defecto=None):
    argv = sys.argv[1:] if argv is None else argv
    if nombre in argv and argv.index(nombre) + 1 < len(argv):
        return argv[argv.index(nombre) + 1]
    return defecto
