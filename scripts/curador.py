#!/usr/bin/env python3
"""
CURADOR de la tienda (cada hora, antes del médico). Es el "jefe de sala" que deja cada sección perfecta:

 1. Cada prenda en SU sección, según el TIPO real de prenda (lo que vio la IA en la foto), nunca por
    palabras sueltas del nombre o del color (antes una sudadera color "Navy Blazer" acababa en Blazers
    y una "Gorra de malla" en Mallas).
 2. Hombre / mujer bien separados: faldas, vestidos, palazzos, bikinis, tops… solo en mujer.
 3. Ropa deportiva (leggings, mallas, sujetadores deportivos, camisetas de baloncesto, calcetines…)
    sale de DAZMOND y se pasa a DAZ Premium Fit (data/para_dpf.json).
 4. Duplicados fuera: misma foto o mismo diseño repetido en la misma sección → se queda el mejor.
 5. Fotos "collage" (cuadrícula 2×2 de detalles, que queda horrible) → al fondo; si el producto solo
    tiene collages, se oculta.
 6. Nombres corregidos (p. ej. "Jersey/Camiseta de béisbol" → "Camisa de béisbol").
 7. Orden de cada sección por CALIDAD (modelo real, ventas, foto, variedad), no por antigüedad.
Todo lo que hace queda en data/curador.json y sale en el informe diario de Telegram.
"""

import json
import os
import re
import sys
import traceback
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import ROOT, load_json, notify, save_json  # noqa: E402

NOW = datetime.now(timezone.utc)
TODAY = NOW.strftime("%Y-%m-%d")
DPF = os.path.exists(os.path.join(ROOT, "scripts", "dpf_settings.py"))


def log(m):
    print(f"[curador] {m}", flush=True)


# ---------- 1. tipo de prenda → sección ----------
SPORT = re.compile(r"legging|capri|compres|sports? bra|sujetador deport|basketball|baloncesto|"
                   r"\bjersey\b(?!.*(baseball|b[ée]isbol|hockey))|yoga|\bgym\b|athletic short|bike short|biker|"
                   r"rash ?guard|\bsocks?\b|calcet|mallas|deportiv|running|fitness", re.I)
WOMEN_ONLY = re.compile(r"dress|vestido|skirt|falda|palazzo|wide[- ]leg|blouse|blusa|bikini|swimsuit|one[- ]piece|plunge|criss ?cross|handbag|crossbody|clutch|purse|shoulder bag|bolso de mano|bandolera|"
                        r"ba[ñn]ador de mujer|\bbra\b|thong|tanga|nightgown|camis[oó]n|bodysuit|\bbody\b|crop|"
                        r"jumpsuit|romper|\bmono\b|leggings", re.I)
MEN_ONLY = re.compile(r"swim trunks|boxer|briefs|necktie|corbata|\btie\b", re.I)

# (patrón del tipo, sección hombre, sección mujer)
RULES = [
    (r"pajama|pijama|bathrobe|albornoz|robe|kimono|nightgown|camis[oó]n|bata|sleep|lounge set", "hombre/albornoz-pijama", "mujer/batas-pijamas"),
    (r"\bset\b|conjunto|top & skirt|co-?ord", "hombre/conjuntos", "mujer/conjuntos"),
    (r"blazer|suit jacket|jackets & blazers|americana", "hombre/americana-blazer", "mujer/chaqueta-sudadera-sueter"),
    (r"hoodie|sweatshirt|quarter[- ]zip|crewneck|sudadera", "hombre/chandal-sudaderas", "mujer/chaqueta-sudadera-sueter"),
    (r"track ?suit|ch[aá]ndal|sweatpants|track pants|jogger", "hombre/chandal-sudaderas", "mujer/pantalones"),
    (r"sweater|cardigan|c[aá]rdigan|su[eé]ter|jersey de punto|knit", "hombre/abrigo-chaqueta-sueter", "mujer/chaqueta-sudadera-sueter"),
    (r"jacket|coat|windbreaker|bomber|parka|puffer|cazadora|chaqueta|abrigo|cortavientos|\bvest\b|chaleco", "hombre/abrigo-chaqueta-sueter", "mujer/chaqueta-sudadera-sueter"),
    (r"polo", "hombre/polos", "mujer/polo"),
    (r"t-?shirt|\btee\b|tank|camiseta|\btop\b|blouse|blusa", "hombre/camiseta", "mujer/camisetas-blusas-tops"),
    (r"baseball|b[ée]isbol|hockey|hawaiian|button|long sleeve shirt|\bshirt\b|camisa", "hombre/camisas", "mujer/camisas"),
    (r"dress|vestido|jumpsuit|romper|\bmono\b", None, "mujer/vestidos-monos-petos"),
    (r"skirt|falda", None, "mujer/falda"),
    (r"bodysuit|\bbody\b", None, "mujer/bodies"),
    (r"swim trunks", "hombre/banador", None),
    (r"bikini|swimsuit|ba[ñn]ador|swim", "hombre/banador", "mujer/trajes-bano"),
    (r"shorts|bermuda", "hombre/pantalones-cortos", "mujer/pantalones-cortos"),
    (r"pants|trousers|chino|palazzo|wide[- ]leg|pantal[oó]n", "hombre/pantalones", "mujer/pantalones"),
    (r"underwear|briefs|boxer|thong|tanga|braguita|lingerie|\bbra\b", "hombre/ropa-interior", "mujer/ropa-interior"),
    (r"belt|cintur[oó]n", "hombre/cinturon", None),
    # mochilas, billeteras y tarjeteros: accesorio de HOMBRE; bolsos de mano, bandoleras y clutch: solo MUJER
    (r"wallet|billetera|cartera|tarjetero|card ?holder|backpack|mochila|passport|pasaporte|briefcase|malet[ií]n", "hombre/bolsos-carteras", None),
    (r"\bbag\b|bolso|handbag|crossbody|bandolera|tote|clutch|purse", None, "mujer/bolsos-carteras"),
    (r"necktie|corbata|pajarita|bow ?tie", "hombre/gorro-bufanda", None),  # corbatas: complemento de HOMBRE
    (r"beanie|\bcap\b|gorra|\bhat\b|bucket|visor|scarf|bufanda|gorro", "hombre/gorro-bufanda", "mujer/gorros-bufandas"),
]
RULES = [(re.compile(a, re.I), h, m) for a, h, m in RULES]


def base_name(p):
    return re.split(r"\s+·\s+", p.get("name_es") or "")[0]


def source_text(p):
    """Lo que dice el PROVEEDOR del producto (categoría de origen, título y tipo original)."""
    return " | ".join(str(p.get(k) or "") for k in ("shop_category", "source_title", "product_type", "ai_cats"))


def gender_of(p, kind):
    g = str(p.get("ai_gender") or p.get("gender") or "unisex").lower()
    src = source_text(p)
    if re.search(r"mujer|women|woman|womens|ladies|chicas|girls|femenin", src, re.I) and not re.search(r"unisex|hombre|\bmen\b|mens", src, re.I):
        return "women"
    if re.search(r"hombre|\bmen\b|mens\b|caballero|chicos|boys|masculin", src, re.I) and not re.search(r"unisex|mujer|women", src, re.I):
        return "men"
    if WOMEN_ONLY.search(kind) or re.search(r"\bmujer|women|woman|lady|femenin", base_name(p), re.I):
        return "women"
    if MEN_ONLY.search(kind) or re.search(r"\bhombre\b|\bmen\b|masculin", base_name(p), re.I):
        return "men"
    return "women" if g.startswith(("wom", "fem", "muj")) else "men" if g.startswith(("men", "male", "hom")) else "unisex"


def target_cats(p):
    cats = p.get("categories") or []
    if re.search(r"\btaza|\bmug\b|coj[ií]n|cushion|journal|cuaderno|libreta|p[oó]ster|poster|\bvela\b|candle|blanket|manta|toalla|towel",
                 f"{base_name(p)} {p.get('ai_type') or ''}", re.I):
        return ["decor"]  # objetos de casa: siempre en Decor & Lifestyle
    nm = f"{base_name(p)} | {p.get('ai_type') or ''}"
    if not any(c.startswith("calzado") for c in cats) and re.search(r"\bboots?\b|\bbotas?\b|slipper|pantufla", nm, re.I):
        g = gender_of(p, nm)  # calzado que llegó fuera de Calzado (botas y pantuflas de Printify)
        w, m = ("pantuflas", "pantuflas-hombre") if re.search(r"slipper|pantufla", nm, re.I) else ("botas-botines", "botas-botines-hombre")
        return [f"calzado-mujer/{w}"] if g == "women" else [f"calzado-hombre/{m}"] if g == "men" else [f"calzado-mujer/{w}", f"calzado-hombre/{m}"]
    if any(c.startswith(("calzado", "decor")) for c in cats):
        return None  # calzado y decoración se quedan donde están
    kind = f"{p.get('ai_type') or ''} | {base_name(p)}"
    typ = str(p.get("ai_type") or "")
    for i, (rx, h, m) in enumerate(RULES):
        # pijamas, conjuntos y prendas de un solo género se reconocen también por el nombre ("Conjunto de top y falda" → Conjuntos; "Mochila" → Hombre)
        if rx.search(typ) or ((i < 2 or h is None or m is None) and rx.search(base_name(p))) or (not typ and (rx.search(base_name(p)) or rx.search(source_text(p)))):
            g = gender_of(p, kind)
            out = []
            if g in ("men", "unisex") and h:
                out.append(h)
            if g in ("women", "unisex") and m:
                out.append(m)
            return out or [x for x in (h, m) if x][:1]
    return None


# ---------- calzado: cada par en su sección ----------
FOOT = [  # (patrón, sección mujer, sección hombre)
    (r"pantufla|slipper|zapatilla de casa|zapatillas de casa|house ?shoe|\bindoor\b|felpa|gamuza premium", "pantuflas", "pantuflas-hombre"),
    (r"\bbota|\bboot|bot[ií]n|botines|vaquer|cowboy|nieve|snow", "botas-botines", "botas-botines-hombre"),
    (r"zueco|\bclog", "zuecos", "zuecos-hombre"),
    (r"sandalia|sandal|chancla|flip[- ]?flop|slide", "sandalias-chanclas", "sandalias-chanclas-hombre"),
    (r"sneaker|zapatilla|trainer|deportiva|mocas|lona|canvas|plataforma|acu[aá]tic|water shoe|slip[- ]?on|sin cordones|espadrille|alpargata", "zapatillas", "zapatillas-hombre"),
    (r"oxford|derby|brogue|monk|zapato de vestir|zapatos elegantes|dress shoe|\bloafer|\bzapatos? de (piel|cuero)|leather shoe", None, "zapatos-elegantes"),
    (r".", "zapatillas", "zapatillas-hombre"),  # lo que no es claramente elegante va a zapatillas
]
FOOT = [(re.compile(a, re.I), w, m) for a, w, m in FOOT]
FOOT_MENU = {"calzado-mujer": [("pantuflas", "Pantuflas y zapatillas de casa", "Slippers")],
             "calzado-hombre": [("pantuflas-hombre", "Pantuflas de hombre", "Men's Slippers")]}


def foot_cats(p):
    cats = p.get("categories") or []
    if not any(c.startswith("calzado") for c in cats):
        return None
    text = f"{base_name(p)} | {p.get('ai_type') or ''} | {p.get('source_title') or ''}"
    for rx, w, m in FOOT:
        if rx.search(text):
            out = []
            if any(c.startswith("calzado-mujer") for c in cats) and w:
                out.append(f"calzado-mujer/{w}")
            if any(c.startswith("calzado-hombre") for c in cats) and m:
                out.append(f"calzado-hombre/{m}")
            return out or None
    return None


def ensure_foot_menu():
    cat = load_json("catalog.json", None)
    if not cat:
        return
    changed = False
    for menu in cat.get("menus", []):
        for g in menu.get("groups", []) or []:
            for sid, es, en in FOOT_MENU.get(g.get("id"), []):
                if not any(i.get("id") == sid for i in g.get("items", [])):
                    g.setdefault("items", []).append({"id": sid, "es": es, "en": en})
                    changed = True
    if changed:
        save_json("catalog.json", cat)


# ---------- 4/5. huella de la foto y collages ----------
def _img(path):
    try:
        from PIL import Image
        f = path if os.path.isabs(path) else os.path.join(ROOT, path.lstrip("/"))
        if not os.path.exists(f):
            return None
        return Image.open(f).convert("L")
    except Exception:
        return None


def ahash(path, cache):
    if path in cache.get("hash", {}):
        return cache["hash"][path]
    im = _img(path)
    h = None
    if im is not None:
        s = im.resize((16, 16))
        px = list(s.getdata())
        avg = sum(px) / len(px)
        h = "".join("1" if v > avg else "0" for v in px)
    cache.setdefault("hash", {})[path] = h
    return h


def is_collage(path, cache):
    if path in cache.get("collage", {}):
        return cache["collage"][path]
    im = _img(path)
    res = False
    if im is not None:
        s = im.resize((120, 120))
        W = s.load()
        def band(vertical):
            best = 0
            for k in range(54, 66):
                vals = [W[k, i] if vertical else W[i, k] for i in range(4, 116)]
                light = sum(1 for v in vals if v > 228) / len(vals)
                best = max(best, light)
            return best
        # dos líneas blancas que cruzan el centro + mucho blanco/gris en total = cuadrícula de detalles
        whites = sum(1 for v in s.getdata() if v > 200) / (120 * 120)
        res = band(True) > 0.93 and band(False) > 0.93 and whites > 0.45
    cache.setdefault("collage", {})[path] = res
    return res


def model_gender(path, cache, budget):
    """Quién sale en la foto principal: 'hombre', 'mujer' o 'ninguno' (IA con foto, guardado para no repetir)."""
    mg = cache.setdefault("modelo", {})
    if path in mg:
        return mg[path]
    if budget[0] <= 0:
        return None
    try:
        import base64
        import ai_vision
        f = path if os.path.isabs(path) else os.path.join(ROOT, path.lstrip("/"))
        if not os.path.exists(f):
            return None
        small = ai_vision._shrink(f) if hasattr(ai_vision, "_shrink") else f
        with open(small, "rb") as fh:
            data = base64.b64encode(fh.read()).decode()
        budget[0] -= 1
        out = ai_vision.generate_json({"contents": [{"role": "user", "parts": [
            {"text": 'Mira la foto de este producto de ropa. ¿Sale una persona llevándolo? Responde SOLO JSON: '
                     '{"genero":"hombre"|"mujer"|"ninguno"}'},
            {"inline_data": {"mime_type": "image/jpeg", "data": data}}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0}})
        g = str((out or {}).get("genero", "")).lower()
        mg[path] = g if g in ("hombre", "mujer", "ninguno") else None
        return mg[path]
    except Exception as e:
        log(f"foto modelo: {str(e)[:80]}")
        return None


def design_gender(path, cache, budget):
    """Prenda/calzado sin modelo: ¿el diseño es de hombre, de mujer o de los dos? (IA, guardado)."""
    st = cache.setdefault("estilo", {})
    if path in st:
        return st[path]
    if budget[0] <= 0:
        return None
    try:
        import base64
        import ai_vision
        f = path if os.path.isabs(path) else os.path.join(ROOT, path.lstrip("/"))
        if not os.path.exists(f):
            return None
        small = ai_vision._shrink(f) if hasattr(ai_vision, "_shrink") else f
        with open(small, "rb") as fh:
            data = base64.b64encode(fh.read()).decode()
        budget[0] -= 1
        out = ai_vision.generate_json({"contents": [{"role": "user", "parts": [
            {"text": 'Eres comprador de una casa de moda de lujo. Por su forma, colores y estampado, ¿este producto '
                     'se vende en la sección de HOMBRE, de MUJER o en las dos? Rosa, flores, personajes femeninos, '
                     'brillo o tacón = mujer. Calaveras, camuflaje, colores oscuros sobrios = hombre. '
                     'Responde SOLO JSON: {"seccion":"hombre"|"mujer"|"ambos"}'},
            {"inline_data": {"mime_type": "image/jpeg", "data": data}}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0}})
        g = str((out or {}).get("seccion", "")).lower()
        st[path] = g if g in ("hombre", "mujer", "ambos") else None
        return st[path]
    except Exception as e:
        log(f"estilo: {str(e)[:80]}")
        return None


def dist(a, b):
    return sum(x != y for x, y in zip(a, b)) if a and b else 999


def main():
    data = load_json("products.json", {"products": []})
    products = data.get("products", [])
    cache = load_json("curador_cache.json", {})
    st = load_json("curador.json", {"days": {}})
    today = st["days"].setdefault(TODAY, {"secciones": 0, "deporte_a_dpf": 0, "duplicados": 0, "collages": 0,
                                          "nombres": 0, "ejemplos": []})
    sales = {}
    try:
        from autonomous_store_engine import stripe_sales
        sales = stripe_sales({}) or {}
    except Exception:
        pass

    for p in products:  # los duplicados se recalculan en cada pasada (nada se pierde por un error anterior)
        if p.get("hidden_reason") == "duplicado" and not p.get("owner_lock"):
            p["hidden"] = False
            p.pop("hidden_reason", None)
    moved, n_sec, n_dup, n_col, n_name = [], 0, 0, 0, 0
    budget = [int(os.environ.get("CURADOR_FOTOS", "250"))]  # fotos revisadas con IA por pasada (se guardan)
    vis = [p for p in products if not p.get("hidden") and p.get("available") is not False and not p.get("owner_lock")]
    for p in vis:
        typ = f"{p.get('ai_type') or ''} {base_name(p)}"
        # 3. deporte → DAZ Premium Fit (solo en DAZMOND)
        if not DPF and SPORT.search(typ) and not re.search(r"baseball|b[ée]isbol|hockey", typ, re.I):
            p["hidden"], p["moved_to"] = True, "dpf"
            moved.append(p)
            continue
        # 1/2. sección correcta (el calzado también: botas, pantuflas, zuecos, sandalias, zapatillas)
        ft = foot_cats(p)
        if ft:
            # género del calzado: lo que dice el proveedor; si no lo dice, quién sale en la foto
            g = gender_of(p, f"{p.get('ai_type') or ''} | {base_name(p)}")
            mg = None
            if p.get("display_images"):
                # quién sale en la foto manda; si no sale nadie, manda el diseño (rosa y flores = mujer)
                mg = model_gender(p["display_images"][0], cache, budget)
                if mg in ("ninguno", None):
                    dg = design_gender(p["display_images"][0], cache, budget)
                    mg = dg if dg in ("hombre", "mujer") else None
                if mg in ("hombre", "mujer"):
                    g = "unisex"  # la foto/diseño pesa más que el texto del proveedor
            sec = [r for r in FOOT if r[0].search(f"{base_name(p)} | {p.get('ai_type') or ''} | {p.get('source_title') or ''}")][0]
            mujer = [f"calzado-mujer/{sec[1]}"] if sec[1] else []
            hombre = [f"calzado-hombre/{sec[2]}"] if sec[2] else []
            if g == "women" or mg == "mujer":
                ft = mujer or ft
                if mujer:  # quita "para hombre" del nombre si va a mujer
                    p["name_es"] = re.sub(r"\s+(para|de) hombre\b", "", p.get("name_es") or "", flags=re.I)
            elif g == "men" or mg == "hombre" or (sec[1] == "botas-botines" and not re.search(r"tac[oó]n|heel|mujer|women", base_name(p), re.I)):
                ft = hombre or ft  # hombre en la foto, o botas unisex de corte masculino → HOMBRE
        if ft is not None:
            if sorted(ft) != sorted(p.get("categories") or []):
                p["categories"], p["cats_curador"], p["fixed_cats"] = ft, TODAY, True
                n_sec += 1
            nm = p.get("name_es") or ""
            if re.match(r"^Vaqueros\b", nm) and ft and "botas" in ft[0]:
                p["name_es"] = re.sub(r"^Vaqueros", "Botines", nm)
                n_name += 1
            continue_foot = True
        else:
            continue_foot = False
        t = None if continue_foot else target_cats(p)
        if t and len(t) == 2 and p.get("display_images"):
            # prenda unisex: si en la foto sale una mujer, solo en mujer; si sale un hombre, solo en hombre
            mg = model_gender(p["display_images"][0], cache, budget)
            if mg == "mujer":
                t = [c for c in t if c.startswith("mujer/")] or t
            elif mg is not None:
                # sale un hombre o no sale nadie: prenda unisex de corte masculino → solo en HOMBRE
                # (en MUJER solo prendas de mujer o fotos con modelo mujer, como piden las marcas de lujo)
                t = [c for c in t if c.startswith("hombre/")] or t
        if t and sorted(t) != sorted(p.get("categories") or []):
            if len(today["ejemplos"]) < 8:
                today["ejemplos"].append(f"{base_name(p)[:40]}: {', '.join(p.get('categories') or [])} → {', '.join(t)}")
            p["categories"], p["cats_curador"], p["fixed_cats"] = t, TODAY, True
            n_sec += 1
        # 6. nombres (sin palabras repetidas: "Zapatos Zapatos Acuáticos" → "Zapatos Acuáticos")
        nm0 = p.get("name_es") or ""
        ws = nm0.split()
        nm1 = " ".join([ws[0]] + ws[2:]) if len(ws) > 2 and ws[0].lower().rstrip("s") == ws[1].lower().rstrip("s") else nm0
        if nm1 != nm0 and len(nm1) > 4:
            p["name_es"] = nm1
            n_name += 1
        for k, new in (("name_es", "Camisa de béisbol"), ("name_en", "Baseball Shirt")):
            v = p.get(k) or ""
            v2 = re.sub(r"^(camiseta|jersey|camisa) de (b[ée]isbol|hockey)", new, v, flags=re.I) if k == "name_es" else \
                re.sub(r"^(baseball|hockey) (jersey|tee|t-shirt|shirt)", new, v, flags=re.I)
            if v2 != v:
                p[k] = v2
                n_name += 1
        # 5. collages al fondo
        imgs = p.get("display_images") or []
        if imgs and is_collage(imgs[0], cache):
            good = [i for i in imgs if not is_collage(i, cache)]
            if good:
                p["display_images"] = good + [i for i in imgs if i not in good]
            else:
                p["hidden"], p["hidden_reason"] = True, "solo fotos collage"
            n_col += 1

    # 4. duplicados por sección (misma foto principal o mismo nombre base)
    vis = [p for p in products if not p.get("hidden") and p.get("available") is not False]
    def quality(p):
        s = sales.get(p["id"], {})
        first = (p.get("display_images") or [""])[0]
        persona = cache.get("modelo", {}).get(first) in ("hombre", "mujer")
        return (5 * s.get("sales_30d", 0) + (3 if p.get("images_model") else 0) + (4 if persona else 0)
                - (6 if cache.get("collage", {}).get(first) else 0) + len(p.get("display_images") or []) * 0.1
                + float(p.get("art_score") or 0) * 0.5 + (1 if p.get("cg") else 0))
    by_sec = {}
    for p in vis:
        for c in p.get("categories") or []:
            by_sec.setdefault(c, []).append(p)
    hidden_dup = set()
    for c, items in by_sec.items():
        items.sort(key=quality, reverse=True)
        kept = []
        for p in items:
            if p["id"] in hidden_dup:
                continue
            h = ahash((p.get("display_images") or [""])[0], cache) if p.get("display_images") else None
            same = False
            for k in kept:
                same_name = base_name(p).lower() == base_name(k[0]).lower()
                # duplicado = misma foto exacta (huella idéntica) o mismo nombre con foto casi igual
                if (h and dist(h, k[1]) == 0) or (same_name and h and dist(h, k[1]) <= 12):
                    same = True
                    break
            if same:
                hidden_dup.add(p["id"])
            else:
                kept.append((p, h))
    for p in vis:
        if p["id"] in hidden_dup:
            p["hidden"], p["hidden_reason"] = True, "duplicado"
            n_dup += 1

    # 7. orden por calidad dentro de cada sección
    vis = [p for p in products if not p.get("hidden") and p.get("available") is not False]
    for i, p in enumerate(sorted(vis, key=quality, reverse=True)):
        p["rank"] = i + 1

    # deporte para DAZ Premium Fit
    if moved:
        prev = load_json("para_dpf.json", {"products": []})
        ids = {x["id"] for x in prev["products"]}
        keep = ("id", "supplier", "supplier_id", "name_es", "name_en", "desc_es", "desc_en", "price_usd", "display_images",
                "images", "sizes", "size_values", "variant_map", "sku_map", "color", "cg", "ai_type", "ai_gender", "categories")
        for p in moved:
            if p["id"] not in ids:
                prev["products"].append({k: p.get(k) for k in keep if p.get(k) is not None} | {"origen": "dazmond"})
        save_json("para_dpf.json", prev)

    for k, v in (("secciones", n_sec), ("deporte_a_dpf", len(moved)), ("duplicados", n_dup), ("collages", n_col), ("nombres", n_name)):
        today[k] = today.get(k, 0) + v
    st["days"] = dict(list(st["days"].items())[-30:])
    save_json("curador.json", st)
    save_json("curador_cache.json", cache)
    data["products"] = products
    ensure_foot_menu()
    save_json("products.json", data)
    try:
        from autonomous_store_engine import write_web_files
        write_web_files(products)
    except Exception as e:
        log(f"no se pudo rehacer la web: {e}")
    log(f"secciones corregidas {n_sec} · deporte→DPF {len(moved)} · duplicados {n_dup} · collages {n_col} · nombres {n_name}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        notify("🧹 El curador de la tienda tuvo un fallo:\n" + traceback.format_exc()[-500:])
        sys.exit(0)
