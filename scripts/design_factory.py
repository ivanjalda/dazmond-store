#!/usr/bin/env python3
"""
DAZMOND & Co. — Fábrica de productos a partir de tus diseños.

Tú solo pones el diseño:
- lo subes a la carpeta disenos/ o
- lo mandas al bot de Telegram como ARCHIVO con el texto "DISEÑO".

Este script, cada hora:
1. Busca diseños nuevos en disenos/.
2. AJUSTA el diseño a la zona de impresión de cada producto (nunca se sale ni se corta):
   - logo único (emblema, placa, frase…): entero, centrado y con margen;
     en las tazas va a los dos lados para que se vea completo desde cualquier lado.
   - estampado repetido (monograma, celosía): cubre toda la pieza (ahí sí puede continuar por el borde).
3. Lo sube a Printify y crea un producto por cada plantilla de data/plantillas.json.
4. Repara los productos que ya existían (vuelve a colocar el diseño bien ajustado).

Necesita los secretos PRINTIFY_TOKEN y PRINTIFY_SHOP_ID. Sin ellos no hace nada.
"""

import base64
import io
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import NOW, ROOT, TODAY, env, load_json, notify, printify, printify_shop_id, save_json, slug  # noqa: E402,F401
import diseno_reglas as dr  # noqa: E402  (PNG transparente sin caja, tamaño y marcas ajenas)

DESIGNS = os.path.join(ROOT, "disenos")
EXTS = (".png", ".jpg", ".jpeg")
FIT_VERSION = 2  # sube este número si cambia la forma de ajustar y hay que reparar todo otra vez
PATTERN_STYLES = {"monogram", "celosia"}
PATTERN_WORDS = re.compile(r"monogram|lattice|harlequin|grid|celos|patron|pattern", re.I)
GARMENT = re.compile(r"camiseta|sudadera|capucha|polo|hoodie|tee|chaqueta", re.I)
MUG = re.compile(r"taza|mug|vaso|copa", re.I)


def log(msg):
    print(f"[diseños] {msg}", flush=True)


def resolve_template(key, tpl, cache, catalog):
    """Producto base de Printify, taller, variantes y TAMAÑO REAL de la zona de impresión."""
    if key in cache and cache[key].get("areas"):
        return cache[key]
    want = tpl["buscar"].lower()
    matches = [b for b in catalog if want in b.get("title", "").lower()]
    matches.sort(key=lambda b: (b.get("title", "").lower() != want, len(b.get("title", ""))))
    if not matches:  # nombre aproximado: todas las palabras clave, prefiriendo estampado completo (AOP)
        def norm(t):
            return re.sub(r"[^a-z0-9 ]+", " ", t.lower().replace("'s", "s").replace("all over print", "aop"))
        stop = {"aop", "s", "the", "for", "and", "with", "of", "unisex", "mens", "womens", "men", "women"}
        words = [w for w in norm(want).split() if w not in stop]
        aop = "aop" in norm(want).split()
        cand = [b for b in catalog if words and all(w.rstrip("s") in norm(b.get("title", "")) for w in words)]
        cand.sort(key=lambda b: ((aop and "aop" not in norm(b.get("title", "")).split()),
                                 not any(g in norm(b.get("title", "")).split() for g in norm(want).split()
                                         if g in ("mens", "womens", "men", "women", "unisex")),
                                 len(b.get("title", ""))))
        matches = cand
        if matches:
            log(f"'{tpl['buscar']}' no existe tal cual; uso '{matches[0]['title']}'")
    if not matches:
        raise RuntimeError(f"no encuentro '{tpl['buscar']}' en el catálogo de Printify")
    old = cache.get(key) or {}
    bp = next((b for b in matches if b["id"] == old.get("blueprint_id")), matches[0])
    providers = printify(f"/catalog/blueprints/{bp['id']}/print_providers.json")
    if not providers:
        raise RuntimeError(f"'{bp['title']}' no tiene talleres disponibles")
    pref = (tpl.get("taller") or "").lower()
    prov = next((p for p in providers if p["id"] == old.get("provider_id")), None) or \
        next((p for p in providers if pref and pref in p.get("title", "").lower()), providers[0])
    vs = printify(f"/catalog/blueprints/{bp['id']}/print_providers/{prov['id']}/variants.json").get("variants", [])
    color = (tpl.get("color") or "").lower()
    chosen = [v for v in vs if not color or (v.get("options", {}).get("color", "").lower() == color)] or vs
    chosen = chosen[:100]
    positions = []
    for v in chosen:
        for ph in v.get("placeholders", []):
            if ph.get("position") not in positions:
                positions.append(ph.get("position"))
    position = "front" if "front" in positions else (positions[0] if positions else "front")
    ph = next((p for v in chosen for p in v.get("placeholders", []) if p.get("position") == position), {})
    areas = []
    for pos in positions:
        p2 = next((p for v in chosen for p in v.get("placeholders", []) if p.get("position") == pos), {})
        areas.append({"position": pos, "w": int(p2.get("width") or 4000), "h": int(p2.get("height") or 4000)})
    cache[key] = {"blueprint_id": bp["id"], "blueprint": bp["title"], "provider_id": prov["id"],
                  "provider": prov.get("title", ""), "variant_ids": [v["id"] for v in chosen], "position": position,
                  "ph_w": int(ph.get("width") or 4000), "ph_h": int(ph.get("height") or 4000), "areas": areas}
    log(f"Plantilla '{key}' → {bp['title']} · {prov.get('title', '')} · {len(chosen)} variantes · "
        f"zona {cache[key]['ph_w']}x{cache[key]['ph_h']}")
    return cache[key]


def parse_name(filename):
    stem = os.path.splitext(filename)[0]
    name, _, tpls = stem.partition("__")
    title = " ".join(w.capitalize() for w in re.split(r"[-_ ]+", name) if w)
    keys = [k for k in re.split(r"[-,]+", tpls) if k] if tpls else []
    return title or "Dazmond", keys


def split_template_keys(raw, known):
    """'camiseta-sudadera-capucha' → ['camiseta', 'sudadera-capucha'] (elige siempre la plantilla más larga)."""
    parts, out, i = raw, [], 0
    while i < len(parts):
        for j in range(len(parts), i, -1):
            cand = "-".join(parts[i:j])
            if cand in known:
                out.append(cand)
                i = j
                break
        else:
            i += 1
    return out


# ---------------- ajuste del diseño a la zona de impresión ----------------
def is_pattern(fname, styles):
    return styles.get(fname) in PATTERN_STYLES or bool(PATTERN_WORDS.search(fname))


def fit_design(path, key, r, pattern):
    """Devuelve PNG (bytes) con el diseño colocado EXACTAMENTE en la zona de impresión de ese producto."""
    from PIL import Image
    if not dr.sin_marcas_ajenas(path):
        raise dr.DisenoInvalido(f"el nombre del archivo delata una herramienta de IA o un banco de imágenes: {os.path.basename(path)}")
    src = Image.open(path).convert("RGBA")
    if not pattern:                       # los patrones cubren toda la pieza a propósito; el resto: solo el dibujo, sin caja
        src, _c = dr.limpiar_png(src)
    ok, motivos = dr.validar_png(src, patron=bool(pattern))
    if not ok:
        raise dr.DisenoInvalido("diseño no válido para imprimir: " + "; ".join(motivos))
    pw, ph = r.get("ph_w") or 4000, r.get("ph_h") or 4000
    k = min(1.0, 4500 / max(pw, ph))  # tamaño de trabajo (calidad de impresión sin pasarse de peso)
    W, H = max(1, int(pw * k)), max(1, int(ph * k))
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))

    def contain(img, bw, bh):
        s = min(bw / img.width, bh / img.height)
        return img.resize((max(1, int(img.width * s)), max(1, int(img.height * s))), Image.LANCZOS)

    if pattern or re.search(r"corbata|bota|pantufla", key):
        # estampado (y corbatas, que siempre van estampadas de punta a punta): cubre toda la pieza (el patrón puede seguir por el borde, es su naturaleza)
        s = max(W / src.width, H / src.height)
        big = src.resize((int(src.width * s) + 1, int(src.height * s) + 1), Image.LANCZOS)
        x, y = (big.width - W) // 2, (big.height - H) // 2
        return _png(big.crop((x, y, x + W, y + H)))
    if GARMENT.search(key):
        # prenda: el lienzo completo (respeta si el logo va al pecho o centrado) cabe entero en la zona
        art = contain(src, W, H)
        canvas.alpha_composite(art, ((W - art.width) // 2, 0))
        return _png(canvas)
    bbox = src.getchannel("A").getbbox()
    art = src.crop(bbox) if bbox else src
    if MUG.search(key) and W > H * 1.4:
        # taza: el logo entero en cada cara, centrado y con margen
        one = contain(art, W * 0.40, H * 0.80)
        for cx in (W * 0.25, W * 0.75):
            canvas.alpha_composite(one, (int(cx - one.width / 2), int((H - one.height) / 2)))
        return _png(canvas)
    # cojín, bolso, lámina…: logo entero, centrado, con aire alrededor
    one = contain(art, W * 0.74, H * 0.74)
    canvas.alpha_composite(one, ((W - one.width) // 2, (H - one.height) // 2))
    return _png(canvas)


def _png(img):
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def upload_fitted(f, key, r, pattern):
    try:
        data = fit_design(os.path.join(DESIGNS, f), key, r, pattern)
    except dr.DisenoInvalido:
        raise                              # con caja, fondo opaco o marca ajena: NO se convierte en producto
    except Exception as e:  # sin Pillow o imagen rara: se sube el original como antes
        log(f"No pude ajustar {f} para {key}: {e}")
        with open(os.path.join(DESIGNS, f), "rb") as fh:
            data = fh.read()
    name = f"{os.path.splitext(f)[0]}__fit-{slug(key)}.png"
    up = printify("/uploads/images.json", {"file_name": name, "contents": base64.b64encode(data).decode()})
    return up["id"]


def print_areas(r, imgs):
    """imgs: {posición: id de imagen}. Estampados: todas las zonas pintadas (sin partes blancas). Logos: solo la principal."""
    if not isinstance(imgs, dict):
        imgs = {r["position"]: imgs}
    return [{"variant_ids": r["variant_ids"], "placeholders": [
        {"position": pos, "images": [{"id": iid, "x": 0.5, "y": 0.5, "scale": 1, "angle": 0}]} for pos, iid in imgs.items()]}]


# Prendas y calzado estampados de punta a punta: solo admiten estampados (un logo suelto dejaría zonas en blanco)
TODO_ESTAMPADO = re.compile(r"falda|vestido|pantalon|bermuda|banador|body|boxer|pijama|camisa-hombre|corbata|bota|pantufla", re.I)


def upload_all(f, key, r, pattern):
    """Sube el diseño ajustado a CADA zona que haga falta. Devuelve {posición: id}."""
    full = pattern or TODO_ESTAMPADO.search(key)
    areas = r.get("areas") or [{"position": r["position"], "w": r.get("ph_w"), "h": r.get("ph_h")}]
    if not full:
        areas = [a for a in areas if a["position"] == r["position"]] or areas[:1]
    out = {}
    for a in areas:
        rr = dict(r, ph_w=a["w"], ph_h=a["h"])
        out[a["position"]] = upload_fitted(f, key + "-" + a["position"], rr, bool(full))
    return out


def gender_pair(key):
    return re.sub(r"-(hombre|mujer)$", "", key)


def recent_count(registry, key, days=7):
    """Cuántos diseños distintos se han hecho para esta prenda en los últimos días (máximo 2 para no parecer un mercadillo)."""
    from datetime import datetime, timedelta
    lim = (datetime.strptime(TODAY, "%Y-%m-%d") - timedelta(days=days)).strftime("%Y-%m-%d")
    return sum(1 for e in registry.get("files", {}).values() if (e.get("fechas") or {}).get(key, "") >= lim)


def shop_products(shop):
    """Título → id de los productos que hay ahora en la tienda de Printify."""
    out, page = {}, 1
    while page < 40:
        res = printify(f"/shops/{shop}/products.json?limit=50&page={page}") or {}
        for p in res.get("data", []):
            out.setdefault(p.get("title", "").strip().lower(), p.get("id"))
        if page >= int(res.get("last_page") or 1):
            break
        page += 1
    return out


def borrar_retirados(shop):
    """Borra de Printify los productos que el dueño mandó retirar (data/retirados.json). Lo hace una sola vez."""
    st = load_json("retirados.json", {"ids": []})
    hechos = set(st.get("borrados", []))
    pids = []
    for i in st.get("ids", []):
        m = re.match(r"printify-([0-9a-f]{24})", i)
        if m and m.group(1) not in hechos and m.group(1) not in pids:
            pids.append(m.group(1))
    if not pids:
        return
    n = 0
    for pid in pids[:80]:
        try:
            printify(f"/shops/{shop}/products/{pid}.json", method="DELETE")
            n += 1
        except Exception as e:
            if "404" not in str(e) and "not found" not in str(e).lower():
                log(f"No pude borrar {pid}: {str(e)[:120]}")
                continue
        hechos.add(pid)
        time.sleep(0.5)
    st["borrados"] = sorted(hechos)
    save_json("retirados.json", st)
    log(f"Borrados de Printify: {n}")
    if n:
        notify(f"🗑 Borrados de Printify {n} productos del lote retirado (quedan {max(0, len(pids) - 80)}).")


def main():
    if not env("PRINTIFY_TOKEN") or not printify_shop_id():
        log("Sin PRINTIFY_TOKEN: no se crean productos todavía.")
        return 0
    cfg = load_json("config.json", {})
    try:
        borrar_retirados(printify_shop_id())
    except Exception as e:
        log(f"Borrado de retirados pendiente: {e}")
    if not cfg.get("design_factory", {}).get("enabled", True):
        return 0
    limit = cfg.get("design_factory", {}).get("max_new_products_per_run", 12)
    repair_limit = cfg.get("design_factory", {}).get("max_repairs_per_run", 0)
    tpls = load_json("plantillas.json", {})
    known = tpls.get("plantillas", {})
    registry = load_json("disenos.json", {"files": {}})
    cache = load_json("plantillas_resueltas.json", {})
    styles = {x.get("file"): x.get("style") for x in load_json("design_studio.json", {}).get("made", [])}
    shop = printify_shop_id()
    files = sorted(f for f in os.listdir(DESIGNS) if f.lower().endswith(EXTS)) if os.path.isdir(DESIGNS) else []

    def waiting(f):
        e = registry["files"].get(f, {})
        if e.get("status") == "hecho" and e.get("products"):
            return False
        return not (e.get("status") == "error" and e.get("date") == TODAY)  # un error se reintenta al día siguiente

    pending = [f for f in files if waiting(f)]
    to_repair = [f for f in files if registry["files"].get(f, {}).get("status") == "hecho" and registry["files"][f].get("products")
                 and registry["files"][f].get("fit") != FIT_VERSION]
    if not pending and not to_repair:
        log("No hay diseños nuevos ni productos que reparar.")
        return 0
    catalog = printify("/catalog/blueprints.json")
    created_total = 0
    for f in pending:
        if created_total >= limit:
            break
        entry = registry["files"].setdefault(f, {"status": "pendiente", "products": {}})
        title, raw_keys = parse_name(f)
        keys = split_template_keys(raw_keys, known) if raw_keys else tpls.get("por_defecto", [])
        keys = [k for k in keys if k in known]
        pattern = is_pattern(f, styles)
        # reglas de lujo: estampados de punta a punta solo en prendas de estampado; un mismo diseño no se repite
        # en la versión hombre y mujer de la misma prenda; como mucho 2 diseños nuevos por prenda a la semana
        keep, seen = [], set()
        for k in keys:
            if TODO_ESTAMPADO.search(k) and not pattern:
                continue
            g = gender_pair(k)
            if g in seen:
                continue
            seen.add(g)
            keep.append(k)
        skipped = [k for k in keys if k not in keep]
        keys = keep
        entry.setdefault("omitidas", {}).update({k: "regla de calidad" for k in skipped})
        try:
            for key in keys:
                if key in entry["products"] or created_total >= limit:
                    continue
                if recent_count(registry, key) >= 2:
                    entry["omitidas"][key] = "ya hay 2 diseños nuevos de esta prenda esta semana"
                    continue
                t = known[key]
                r = resolve_template(key, t, cache, catalog)
                img_id = upload_all(f, key, r, pattern)
                body = {
                    "title": f"{title} {t.get('nombre_en', key.title())}",
                    "description": f"DAZMOND & Co. — {title}. Made to order.",
                    "tags": ["dazmond", t.get("tipo", key), t.get("para", "unisex"), slug(title)],
                    "blueprint_id": r["blueprint_id"],
                    "print_provider_id": r["provider_id"],
                    "variants": [{"id": v, "price": 4999, "is_enabled": True} for v in r["variant_ids"]],
                    "print_areas": print_areas(r, img_id),
                }
                prod = printify(f"/shops/{shop}/products.json", body)
                entry["products"][key] = prod.get("id")
                entry.setdefault("fechas", {})[key] = TODAY
                created_total += 1
                log(f"Producto creado: {body['title']}")
                time.sleep(1.5)
            missing = [k for k in keys if k not in entry["products"] and k not in entry.get("omitidas", {})]
            # sin plantillas válidas todavía (p. ej. se subió el diseño antes que la plantilla): se reintenta luego
            entry["status"] = "hecho" if (not missing and (keys or skipped)) else "pendiente"
            entry["date"] = TODAY
            if entry["status"] == "hecho":
                entry["fit"] = FIT_VERSION
                if entry["products"]:
                    notify(f"✦ Nuevo diseño en la tienda: «{title}» ya está en {len(entry['products'])} prendas: {', '.join(entry['products'])}.")
        except Exception as e:
            entry["status"] = "error"
            entry["date"] = TODAY
            entry["error"] = str(e)[:300]
            log(f"Error con {f}: {str(e)[:200]}")
            notify(f"⚠️ No pude crear los productos del diseño «{title}»: {str(e)[:300]}")
        save_json("disenos.json", registry)

    # Reparación de lo ya publicado: el diseño se vuelve a colocar ajustado a la zona de impresión
    repaired, by_title = 0, None
    for f in to_repair:
        if repaired >= repair_limit:
            break
        entry = registry["files"][f]
        title, _ = parse_name(f)
        pattern = is_pattern(f, styles)
        done = entry.setdefault("fit_done", {})
        try:
            for key in list(entry.get("products", {})):
                if done.get(key) == FIT_VERSION or key not in known or repaired >= repair_limit:
                    continue
                t = known[key]
                r = resolve_template(key, t, cache, catalog)
                if by_title is None:
                    by_title = shop_products(shop)
                pid = by_title.get(f"{title} {t.get('nombre_en', key.title())}".strip().lower()) or entry["products"][key]
                img_id = upload_all(f, key, r, pattern)
                printify(f"/shops/{shop}/products/{pid}.json", {"print_areas": print_areas(r, img_id)}, method="PUT")
                done[key] = FIT_VERSION
                repaired += 1
                log(f"Reparado: {title} · {key}")
                time.sleep(1.5)
            if all(done.get(k) == FIT_VERSION for k in entry.get("products", {}) if k in known):
                entry["fit"] = FIT_VERSION
        except Exception as e:
            log(f"No pude reparar {f}: {str(e)[:200]}")
        save_json("disenos.json", registry)
    if repaired:
        notify(f"✦ Diseño reparado en {repaired} productos: ahora el logo queda entero y centrado en cada pieza "
               f"(tazas, cojines, bolsos, láminas y prendas). Las fotos nuevas salen en la próxima actualización.")
    save_json("disenos.json", registry)
    save_json("plantillas_resueltas.json", cache)
    return 0


if __name__ == "__main__":
    sys.exit(main())
