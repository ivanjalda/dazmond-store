"""
DAZMOND & Co. — Guías de tallas (centímetros y pulgadas) con datos REALES.

Qué hace (una vez al día, con límite por vuelta y caché):
  1. Normaliza las tablas de tallas que ya existen (las que traen los proveedores o las leídas por la IA):
     cada medida en cm Y en pulgadas (si solo trae una, se convierte; si trae las dos, se respetan),
     y deja `size_chart.norm`, que es lo que usa la ficha para dibujar la tabla y recomendar la talla.
  2. Printful: pide a su catálogo público la tabla de tallas del modelo de prenda y la guarda (solo medidas reales).
  3. Fotos de guía sin leer (size_guide sin size_chart): las lee con la IA (ai_vision), con tope por vuelta.
  4. Printify: su API no publica tablas de tallas por modelo, así que no inventa nada (se anota en la caché).

Nunca inventa una medida: si no hay fuente real, la ficha se queda sin tabla y muestra el «cómo medirte»
con la invitación a escribirnos.

Uso:  python scripts/guias_tallas.py            (en Actions, tras el motor)
      python scripts/guias_tallas.py --seco     (no escribe nada, solo cuenta)
"""

import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import DATA, TODAY, env, load_json, printful, save_json  # noqa: E402

CACHE_FILE = "guias_tallas_cache.json"
MAX_PRINTFUL_LOOKUPS = int(env("GUIAS_MAX_PRINTFUL") or 120)  # consultas de producto por vuelta
MAX_PRINTFUL_TABLES = int(env("GUIAS_MAX_TABLAS") or 40)      # tablas del catálogo por vuelta
MAX_VISION = int(env("GUIAS_MAX_VISION") or 10)               # guías leídas con IA por vuelta
RETRY_DAYS = 14                                               # no se vuelve a preguntar antes por lo que ya falló

IN = 2.54


def log(msg):
    print(f"[tallas] {msg}", flush=True)


# ------------------------------------------------------------ medidas y unidades
def r1(x):
    return round(x + 1e-9, 1)


def num(s):
    return float(s.replace(",", "."))


# columna -> clave interna, nombre en inglés y en español
KEYS = [
    ("chest", r"chest|bust|pecho|busto|pit to pit|underarm", "Chest", "Pecho"),
    ("waist", r"waist|cintura", "Waist", "Cintura"),
    ("hip", r"\bhips?\b|cadera", "Hips", "Cadera"),
    ("foot", r"heel to toe|foot|\bpie\b|insole|plantilla", "Foot length", "Largo del pie"),
    ("shoulder", r"shoulder|hombro", "Shoulder", "Hombros"),
    ("sleeve", r"sleeve|manga", "Sleeve", "Manga"),
    ("inseam", r"inseam|inside leg|entrepierna", "Inseam", "Entrepierna"),
    ("length", r"length|largo|\blong\b|longitud", "Length", "Largo"),
]
SIZE_HDR = re.compile(r"^\s*(size|talla|tama[nñ]o)\s*$", re.I)
LABEL_HDR = re.compile(r"\b(us|uk|eu|eur|euro|europe|cn|jp|fr|it|au)\b.*(size|talla)?|size|talla", re.I)
ALIAS = {"XXS": "2XS", "XXL": "2XL", "XXXL": "3XL", "XXXXL": "4XL", "XXXXXL": "5XL", "XXXXXXL": "6XL"}


def key_of(header):
    h = (header or "").lower()
    for k, rx, _en, _es in KEYS:
        if re.search(rx, h):
            return k
    return "other"


def hint_units(text):
    """De la cabecera o la unidad: orden en que vienen las unidades. Ej. «cm / in» -> ['cm','in']."""
    t = (text or "").lower()
    pos = {}
    for u, rx in (("cm", r"\bcm\b|cent[ií]metro"), ("mm", r"\bmm\b"), ("in", r"\binch(es)?\b|\bin\b|pulgada|[\"″”]")):
        m = re.search(rx, t)
        if m:
            pos[u] = m.start()
    return [u for u, _ in sorted(pos.items(), key=lambda kv: kv[1])]


def _part(txt):
    """«86-90cm» -> (86.0, 90.0, 'cm'). Sin número -> None."""
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:[-–~]\s*(\d+(?:[.,]\d+)?))?\s*(cm|mm|inches|inch|in|[\"″”])?", txt, re.I)
    if not m:
        return None
    lo = num(m.group(1))
    hi = num(m.group(2)) if m.group(2) else lo
    u = (m.group(3) or "").lower()
    u = {"": "", "cm": "cm", "mm": "mm"}.get(u, "in" if u else "")
    return (min(lo, hi), max(lo, hi), u)


def parse_cell(txt, hints):
    """Celda de tabla -> {'cm':[lo,hi], 'in':[lo,hi]} o None. Respeta las dos unidades si vienen; si no, convierte."""
    txt = str(txt or "").strip()
    if not re.search(r"\d", txt):
        return None
    parts = [_part(p) for p in re.split(r"\s*/\s*", txt) if re.search(r"\d", p)]
    parts = [p for p in parts if p]
    if not parts or len(parts) > 2:
        return None
    units = [p[2] for p in parts]
    if len(parts) == 2:
        if not all(units):
            a, b = (parts[0][0] + parts[0][1]) / 2, (parts[1][0] + parts[1][1]) / 2
            if a and b and abs(a * IN - b) / b < 0.07:
                units = ["in", "cm"]
            elif a and b and abs(b * IN - a) / a < 0.07:
                units = ["cm", "in"]
            elif len(hints) == 2 and set(hints) <= {"cm", "in", "mm"}:
                units = list(hints)
            else:
                return None
        if sorted(units) not in (["cm", "in"], ["in", "mm"]):
            return None
    else:
        if not units[0]:
            if len(hints) == 1:
                units = [hints[0]]
            else:
                return None
    out = {}
    for (lo, hi, _), u in zip(parts, units):
        if u == "mm":
            u, lo, hi = "cm", lo / 10, hi / 10
        out.setdefault(u, [lo, hi])
    if "cm" not in out and "in" in out:
        out["cm"] = [r1(out["in"][0] * IN), r1(out["in"][1] * IN)]
    if "in" not in out and "cm" in out:
        out["in"] = [r1(out["cm"][0] / IN), r1(out["cm"][1] / IN)]
    for u in ("cm", "in"):
        out[u] = [r1(out[u][0]), r1(out[u][1])]
    return out


def size_token(s):
    s = re.sub(r"\s+", "", str(s or "")).upper()
    return ALIAS.get(s, s)


def tokens(label):
    """Códigos para casar una fila de la guía con el botón de talla: XL, 2XL, US7, EU40..."""
    t = {size_token(label)}
    for m in re.finditer(r"(US|UK|EUR?|CN)\s*([0-9]+(?:\.[0-9])?)", str(label or ""), re.I):
        pre = "EU" if m.group(1).upper().startswith("EU") else m.group(1).upper()
        t.add(pre + m.group(2))
    return t


def _looks_size(x):
    return bool(re.fullmatch(r"(?:[2-6]?X{0,3}[SL]|[2-6]XS|M|XXS|XS|S|L|XL|XXL|XXXL|\d{1,2}(?:\.\d)?)", size_token(x)))


def transponer(headers, rows):
    """Si las tallas van en la cabecera (S M L...) y las medidas en filas, se gira la tabla."""
    if len(headers) >= 3 and all(_looks_size(h) for h in headers[1:]) and rows and all(len(r) == len(headers) for r in rows):
        nh = [headers[0]] + [r[0] for r in rows]
        nr = [[headers[i]] + [r[i] for r in rows] for i in range(1, len(headers))]
        return nh, nr
    return headers, rows


def normalizar(chart):
    """size_chart de los proveedores -> norm {sizes, alias, cols[{k,en,es,cm,in}]}. None si no se puede con seguridad."""
    if not isinstance(chart, dict) or not chart.get("rows") or not chart.get("headers"):
        return None
    headers = [str(h) for h in chart["headers"]]
    rows = [[str(c) for c in r] for r in chart["rows"] if isinstance(r, list)]
    hes = [str(h) for h in (chart.get("headers_es") or [])]
    headers, rows = transponer(headers, rows)
    if headers != [str(h) for h in chart["headers"]]:
        hes = []
    if len(rows) < 2 or not all(len(r) == len(headers) for r in rows):
        return None
    unit_txt = str(chart.get("unit") or "")
    label_cols = [i for i, h in enumerate(headers) if i == 0 or SIZE_HDR.match(h)
                  or (re.search(r"\b(us|uk|eu|eur|euro|cn|jp|au)\b", h.lower()) and not re.search(r"mm|inch|cm|length|width", h.lower()))]
    cols, seen = [], set()
    for i, h in enumerate(headers):
        if i in label_cols:
            continue
        k = key_of(h)
        hints = hint_units(h) or hint_units(unit_txt)
        cells = [parse_cell(r[i], hints) for r in rows]
        if sum(c is not None for c in cells) < max(2, len(rows) * 0.6):
            continue
        if k != "other" and k in seen:
            continue
        seen.add(k)
        en, es = next(((e, s) for kk, _r, e, s in KEYS if kk == k), (None, None))
        clean = re.sub(r"\s*\(.*?\)\s*", " ", h)
        clean = re.sub(r"\b(mm|cm|inch(es)?|in)\b", "", clean, flags=re.I).strip()
        clean = clean.title() if clean.isupper() else clean
        cols.append({"k": k, "en": en or clean, "es": es or ((hes[i] if i < len(hes) else "") or clean),
                     "cm": [c["cm"] if c else None for c in cells], "in": [c["in"] if c else None for c in cells]})
    if not cols:
        return None
    sizes = [r[0].strip() for r in rows]
    alias = [[r[i].strip() for i in label_cols[1:] if r[i].strip()] for r in rows]
    return {"v": 1, "body": False, "sizes": sizes, "alias": alias, "cols": cols}


def filas_desde_norm(norm):
    """Texto de cada fila («90 cm / 35.4 in»), para buscadores y para la ficha si el JS antiguo la abre."""
    def f(a):
        if not a:
            return "—"
        if a[0] == a[1]:
            return f"{a[0]:g}"
        return f"{a[0]:g}–{a[1]:g}"
    return [[s] + [f"{f(c['cm'][i])} cm / {f(c['in'][i])} in" if c["cm"][i] else "—" for c in norm["cols"]]
            for i, s in enumerate(norm["sizes"])]


def chart_con_norm(chart, norm, fuente):
    chart = dict(chart)
    chart["norm"] = norm
    chart["source"] = fuente
    return chart


# ------------------------------------------------------------ Printful (catálogo público)
def tabla_printful(result):
    """Respuesta de GET /products/{id}/sizes -> size_chart propio, o None. Solo medidas que da Printful."""
    tables = (result or {}).get("size_tables") or []
    pick = None
    for want in ("measure_yourself", "product_measure"):  # primero medidas del cuerpo; si no, de la prenda
        pick = next((t for t in tables if t.get("type") == want and t.get("measurements")), None)
        if pick:
            break
    if not pick:
        return None
    unit = "cm" if str(pick.get("unit", "")).lower().startswith(("cm", "cent")) else "in"
    body = pick.get("type") == "measure_yourself"
    sizes = []
    for m in pick["measurements"]:
        for v in m.get("values", []):
            if v.get("size") and v["size"] not in sizes:
                sizes.append(v["size"])
    cols, seen = [], set()
    for m in pick["measurements"]:
        label = str(m.get("type_label") or "").strip()
        k = key_of(label) if body else ("length" if key_of(label) == "length" else
                                         "sleeve" if key_of(label) == "sleeve" else "other")
        if k != "other" and k in seen:
            continue
        by = {v.get("size"): v for v in m.get("values", [])}
        ca, ia = [], []
        for s in sizes:
            v = by.get(s)
            vals = []
            if v:
                for key in ("value", "min_value", "max_value"):
                    try:
                        vals.append(float(str(v[key]).replace(",", ".")))
                    except (KeyError, ValueError):
                        pass
            if not vals:
                ca.append(None)
                ia.append(None)
                continue
            lo, hi = min(vals), max(vals)
            a = [r1(lo), r1(hi)]
            b = [r1(lo / IN if unit == "cm" else lo * IN), r1(hi / IN if unit == "cm" else hi * IN)]
            ca.append(a if unit == "cm" else b)
            ia.append(b if unit == "cm" else a)
        if not any(ca):
            continue
        en, es = next(((e, s) for kk, _r, e, s in KEYS if kk == k), (None, None))
        if body and en:
            lab_en, lab_es = en, es
        else:
            lab_en, lab_es = label or "Measure", label or "Medida"
        if not body and k == "other":
            lab_en, lab_es = label + (" (laid flat)" if label else ""), label + (" (en plano)" if label else "")
        seen.add(k)
        cols.append({"k": k, "en": lab_en, "es": lab_es, "cm": ca, "in": ia})
    if not cols:
        return None
    norm = {"v": 1, "body": body, "sizes": sizes, "alias": [[] for _ in sizes], "cols": cols}
    ne = "Body measurements: measure yourself and compare." if body else "Garment measurements of the product."
    ns = "Medidas del cuerpo: mídete y compara." if body else "Medidas de la prenda."
    chart = {"unit": "cm / in", "headers": ["Size"] + [c["en"] for c in cols],
             "headers_es": ["Talla"] + [c["es"] for c in cols], "rows": filas_desde_norm(norm),
             "notes_en": ne, "notes_es": ns, "norm": norm, "source": "printful"}
    return chart


def casar_tallas(chart, sizes):
    """Deja en la tabla solo las filas que existen como talla del producto (si no coincide ninguna, None)."""
    norm = chart["norm"]
    want = [tokens(s) for s in sizes]
    keep = []
    for i, s in enumerate(norm["sizes"]):
        mine = tokens(s) | {x for a in norm["alias"][i] for x in tokens(a)}
        if any(mine & w for w in want):
            keep.append(i)
    if not keep:
        return None
    if len(keep) == len(norm["sizes"]):
        return chart
    n2 = {"v": 1, "body": norm["body"], "sizes": [norm["sizes"][i] for i in keep],
          "alias": [norm["alias"][i] for i in keep],
          "cols": [dict(c, cm=[c["cm"][i] for i in keep], **{"in": [c["in"][i] for i in keep]}) for c in norm["cols"]]}
    out = dict(chart)
    out["norm"] = n2
    out["rows"] = filas_desde_norm(n2)
    return out


# ------------------------------------------------------------ llamadas externas (se sustituyen en las pruebas)
API = {
    "sync_product": lambda sid: printful(f"/store/products/{sid}"),
    "sizes": lambda cid: printful(f"/products/{cid}/sizes"),
    "variant": lambda vid: printful(f"/products/variant/{vid}"),  # catálogo público: vale para cualquier tienda
    "leer_guia": None,  # se rellena con la IA más abajo
}


def leer_guia_ia(urls, ctx):
    """Lee con Gemini las fotos de guía y devuelve un size_chart o None. Solo lo que se ve en la foto."""
    import base64
    import urllib.request
    import ai_vision
    if not ai_vision.ready():
        return None
    parts = [{"text": "These images are a clothing/footwear SIZE CHART or measurement table. Copy it EXACTLY as printed, "
                      "never invent or estimate a value. Keep the units printed (cm, in, mm). "
                      'Return ONLY JSON: {"size_chart": null or {"unit": "", "headers": [], "headers_es": [], '
                      '"rows": [[]], "notes_en": "", "notes_es": ""}}. Use null if there is no table with numbers. '
                      "Context: " + ctx}]
    for u in urls[:3]:
        try:
            src = u if u.startswith("http") else os.path.join(os.path.dirname(DATA), u)
            raw = urllib.request.urlopen(src, timeout=30).read() if u.startswith("http") else open(src, "rb").read()
        except Exception:
            continue
        parts.append({"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(raw).decode()}})
    if len(parts) == 1:
        return None
    out = ai_vision.generate_json({"contents": [{"role": "user", "parts": parts}],
                                   "generationConfig": {"temperature": 0.0, "responseMimeType": "application/json"}}, 150)
    sc = (out or {}).get("size_chart")
    return sc if isinstance(sc, dict) and len(sc.get("rows") or []) >= 2 else None


API["leer_guia"] = leer_guia_ia


# ------------------------------------------------------------ vuelta principal
def es_ropa_o_calzado(p):
    s = [str(x).lower() for x in (p.get("sizes") or [])]
    if not s:
        return False
    return not all(re.search(r"one size|talla [uú]nica|unica|oz\b|[″\"]|\bx\b|×|^\d+ ?ml", x) for x in s)


def procesar(products, cache, seco=False):
    """Rellena size_chart (y su norm) en la lista de productos. Devuelve cuántos cambió."""
    cat = cache.setdefault("catalogo", {})     # id de producto de Printful (sync) -> id del catálogo
    tablas = cache.setdefault("tablas", {})    # id del catálogo -> size_chart | {"sin": fecha}
    vision = cache.setdefault("vision", {})    # id de producto -> fecha del último intento
    stats = {"norm": 0, "printful": 0, "vision": 0, "sin_fuente": 0}
    lookups = tabs = vis = 0

    def reciente(fecha):
        return fecha and (time.mktime(time.strptime(TODAY, "%Y-%m-%d")) - time.mktime(time.strptime(fecha, "%Y-%m-%d"))) < RETRY_DAYS * 86400

    for p in products:
        if p.get("hidden") or p.get("available") is False or not es_ropa_o_calzado(p):
            continue
        sc = p.get("size_chart")
        # 1. tabla existente: se normaliza (cm + pulgadas)
        if isinstance(sc, dict) and sc.get("rows"):
            if not sc.get("norm"):
                n = normalizar(sc)
                if n:
                    p["size_chart"] = chart_con_norm(sc, n, sc.get("source") or "proveedor")
                    stats["norm"] += 1
            continue
        # 2. Printful: tabla del catálogo público
        if p.get("supplier") == "Printful" and p.get("supplier_product_id"):
            sid = str(p["supplier_product_id"])
            # la referencia de cada talla (sku «8079290_20207») lleva al final el número de la variante del
            # catálogo de Printful; con él se sabe el modelo sin la API de tienda (que no vale para tiendas
            # conectadas a otra plataforma)
            vid = next((str(k).rsplit("_", 1)[-1] for k in (p.get("skus") or []) if "_" in str(k)
                        and str(k).rsplit("_", 1)[-1].isdigit()), None)
            if sid not in cat and vid and lookups < MAX_PRINTFUL_LOOKUPS and not reciente(cache.get("fallo_v_" + sid)):
                lookups += 1
                try:
                    v = ((API["variant"](vid) or {}).get("result") or {}).get("variant") or {}
                    if v.get("product_id"):
                        cat[sid] = str(v["product_id"])
                    else:
                        cache["fallo_v_" + sid] = TODAY
                except Exception as e:
                    cache["fallo_v_" + sid] = TODAY
                    log(f"Printful variante {vid}: {str(e)[:100]}")
                time.sleep(0.4 if not seco else 0)
            if sid not in cat and lookups < MAX_PRINTFUL_LOOKUPS and not reciente(cache.get("fallo_" + sid)):
                lookups += 1
                try:
                    det = (API["sync_product"](sid) or {}).get("result", {})
                    vs = det.get("sync_variants") or []
                    cid = ((vs[0].get("product") or {}).get("product_id")) if vs else None
                    if cid:
                        cat[sid] = str(cid)
                    else:
                        cache["fallo_" + sid] = TODAY
                except Exception as e:
                    cache["fallo_" + sid] = TODAY
                    log(f"Printful {sid}: {str(e)[:100]}")
                time.sleep(0.4 if not seco else 0)
            cid = cat.get(sid)
            if cid:
                hit = tablas.get(cid)
                if hit is None and tabs < MAX_PRINTFUL_TABLES:
                    tabs += 1
                    try:
                        hit = tabla_printful((API["sizes"](cid) or {}).get("result", {})) or {"sin": TODAY}
                    except Exception as e:
                        hit = {"sin": TODAY}
                        log(f"Printful catálogo {cid}: {str(e)[:100]}")
                    tablas[cid] = hit
                    time.sleep(0.4 if not seco else 0)
                if isinstance(hit, dict) and hit.get("rows"):
                    ch = casar_tallas(hit, p["sizes"])
                    if ch:
                        p["size_chart"] = ch
                        stats["printful"] += 1
                        continue
                elif isinstance(hit, dict) and hit.get("sin") and not reciente(hit["sin"]):
                    tablas.pop(cid, None)  # ya pasó el tiempo: se vuelve a preguntar
        # 3. foto de guía sin leer: IA (con tope por vuelta)
        if p.get("size_guide") and vis < MAX_VISION and not reciente(vision.get(p["id"])):
            vis += 1
            vision[p["id"]] = TODAY
            try:
                ch = API["leer_guia"](p["size_guide"], f"{p.get('name_en') or ''} sizes {p.get('sizes')}")
            except Exception as e:
                ch = None
                log(f"IA {p['id']}: {str(e)[:100]}")
            if ch:
                n = normalizar(ch)
                p["size_chart"] = chart_con_norm(ch, n, "foto") if n else dict(ch, source="foto")
                stats["vision"] += 1
                continue
        if not p.get("size_chart"):
            stats["sin_fuente"] += 1
    log(f"normalizadas {stats['norm']} · de Printful {stats['printful']} · leídas de foto {stats['vision']} · "
        f"sin fuente real todavía {stats['sin_fuente']} (Printify no publica tablas; no se inventa nada)")
    return stats


def main():
    seco = "--seco" in sys.argv
    cache = load_json(CACHE_FILE, {})
    data = load_json("products.json", {"products": []})
    products = data.get("products", [])
    before = json.dumps([p.get("size_chart") for p in products], sort_keys=True)
    procesar(products, cache, seco)
    if seco:
        return
    if json.dumps([p.get("size_chart") for p in products], sort_keys=True) != before:
        save_json("products.json", data)
        # las fichas completas que ya existen se actualizan ya (el motor las rehace igual en su próxima vuelta)
        items = os.path.join(DATA, "items")
        for p in products:
            f = os.path.join(items, f"{p['id']}.json")
            if p.get("size_chart") and os.path.exists(f):
                it = load_json(f, {})
                if it.get("size_chart") != p["size_chart"]:
                    it["size_chart"] = p["size_chart"]
                    with open(f, "w", encoding="utf-8") as fh:
                        fh.write(json.dumps(it, ensure_ascii=False, indent=1, sort_keys=True))
    cache["updated"] = TODAY
    save_json(CACHE_FILE, cache)


if __name__ == "__main__":
    main()
