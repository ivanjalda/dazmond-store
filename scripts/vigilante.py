#!/usr/bin/env python3
"""
DAZMOND — Vigilante: revisa la tienda cada hora y CORRIGE solo lo que puede arreglar con seguridad.

Se ejecuta después del motor de la tienda y antes de crear las páginas y los catálogos,
así lo que corrige ya sale bien en la web, en Google, Pinterest y Meta.

Corrige solo:
  - Productos sin precio o con precio absurdo        → se ocultan.
  - Productos sin ninguna foto                       → se ocultan.
  - Fotos rotas (comprueba una tanda cada hora)      → se quitan; si no queda ninguna, se oculta.
  - Nombres vacíos o con restos raros                 → se rehacen con el nombre del proveedor.
  - Productos repetidos (mismo proveedor y artículo)  → se oculta la copia.
Avisa por Telegram (sin tocar nada) de:
  - La web caída, el catálogo de Google vacío o pocos productos visibles.
Recuerda lo que ocultó en data/vigilante.json y lo vuelve a aplicar en cada vuelta.
"""

import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import ROOT, load_json, notify, save_json  # noqa: E402

CHECK_IMAGES_PER_RUN = 80
MIN_PRICE, MAX_PRICE = 5, 5000


MOTIVO_ENLACE = "enlace de pago desactivado"

def log(m):
    print(f"[vigilante] {m}", flush=True)


def url_ok(u, site):
    if not u:
        return False
    if not u.startswith("http"):
        return os.path.exists(os.path.join(ROOT, u.lstrip("/").split("?")[0]))
    try:
        req = urllib.request.Request(u, method="HEAD", headers={"User-Agent": "DAZMOND-vigilante/1.0"})
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status < 400
    except urllib.error.HTTPError as e:
        if e.code in (403, 405):  # algunos servidores no aceptan HEAD: probamos un trocito
            try:
                req = urllib.request.Request(u, headers={"User-Agent": "DAZMOND-vigilante/1.0", "Range": "bytes=0-512"})
                with urllib.request.urlopen(req, timeout=15) as r:
                    return r.status < 400
            except Exception:
                return False
        return False
    except Exception:
        return None  # fallo de red: no decidimos nada


def main():
    cfg = load_json("config.json", {})
    site = (cfg.get("site_url") or "https://dazmond.com").rstrip("/")
    data = load_json("products.json", {"products": []})
    products = data.get("products", [])
    if not products:
        log("No hay productos que revisar.")
        return 0
    st = load_json("vigilante.json", {"hidden": {}, "checked": {}, "cursor": 0})
    fixes = []

    def hide(p, why):
        if not p.get("hidden"):
            p["hidden"] = True
            fixes.append(f"oculto «{p.get('name_es') or p['id']}»: {why}")
        st["hidden"][p["id"]] = why

    # 0) Enlace de pago desactivado en Stripe (lo detecta enlaces_pago.py, solo lectura): la pieza no se
    #    puede comprar, así que se oculta hasta que el enlace vuelva a estar activo; entonces vuelve sola.
    ep = (load_json("enlaces_pago.json", {}) or {}).get("enlaces") or {}
    for p in products:
        oferta = p.get("offer") or {}
        lid = p.get("stripe_offer_link_id") if (oferta.get("payment_link") and p.get("stripe_offer_link_id")) else p.get("stripe_link_id")
        est = (ep.get(lid) or {}).get("estado") if lid else None
        if est == "inactivo":
            hide(p, MOTIVO_ENLACE)
        elif st["hidden"].get(p["id"]) == MOTIVO_ENLACE and est == "ok":
            st["hidden"].pop(p["id"], None)
            p["hidden"] = False
            fixes.append(f"vuelve a la venta «{p.get('name_es') or p['id']}»: su enlace de pago está activo")

    # 1) Vuelve a aplicar lo que ya se ocultó antes (el motor regenera el catálogo cada hora)
    for p in products:
        if p["id"] in st["hidden"]:
            p["hidden"] = True

    seen = {}
    for p in products:
        if p.get("hidden"):
            continue
        price = p.get("price_usd") or 0
        if price < MIN_PRICE or price > MAX_PRICE:
            hide(p, f"precio fuera de rango ({price})")
            continue
        imgs = [i for i in (p.get("display_images") or []) if i]
        if not imgs and not (p.get("images_original") or p.get("raw_images")):
            hide(p, "sin fotos")
            continue
        for lang in ("es", "en"):
            n = (p.get(f"name_{lang}") or "").strip()
            if len(n) < 3 or re.search(r"(undefined|null|nan|\{|\}|TODO)", n, re.I):
                src = (p.get("source_title") or "").strip()
                if src:
                    p[f"name_{lang}"] = src[:80]
                    fixes.append(f"nombre {lang} rehecho: «{src[:40]}»")
        key = (p.get("supplier"), p.get("supplier_id"))
        if key[1]:
            if key in seen:
                hide(p, f"repetido de {seen[key]}")
                continue
            seen[key] = p["id"]

    # 2) Fotos rotas: revisa una tanda cada hora, rotando por todo el catálogo
    visible = [p for p in products if not p.get("hidden")]
    start = st.get("cursor", 0) % max(1, len(visible))
    batch = (visible[start:] + visible[:start])[:CHECK_IMAGES_PER_RUN]
    st["cursor"] = start + len(batch)
    broken = 0
    for p in batch:
        imgs = p.get("display_images") or []
        if not imgs:
            continue
        ok = url_ok(imgs[0], site)
        if ok is False:
            broken += 1
            good = [i for i in imgs[1:] if url_ok(i, site)]
            if good:
                p["display_images"] = good
                fixes.append(f"foto rota sustituida en «{p.get('name_es') or p['id']}»")
            else:
                hide(p, "todas las fotos rotas")
    curador = ("duplicado", "solo fotos digitales o collage", "deporte: pasa a DAZ Premium Fit")
    for p in products:  # lo que oculta el curador no se marca «no disponible»: él lo revisa en cada pasada
        if p.get("hidden") and p.get("hidden_reason") not in curador:
            p["available"] = False
    data["products"] = products
    save_json("products.json", data)
    # Lo que se oculta tiene que desaparecer YA de la web: se rehace la lista que lee la tienda
    try:
        from autonomous_store_engine import write_web_files
        write_web_files(products)
    except Exception as e:
        log(f"no pude rehacer la lista de la web: {str(e)[:80]}")

    # 3) Avisos (no se tocan)
    alerts = []
    try:
        with urllib.request.urlopen(urllib.request.Request(site, headers={"User-Agent": "DAZMOND-vigilante/1.0"}), timeout=20) as r:
            if r.status >= 400:
                alerts.append(f"la web responde con error {r.status}")
    except Exception as e:
        alerts.append(f"la web no responde ({str(e)[:80]})")
    nvis = sum(1 for p in products if not p.get("hidden"))
    if nvis < 50:
        alerts.append(f"solo hay {nvis} productos visibles")

    st["last"] = {"date": datetime.now(timezone.utc).isoformat(timespec="minutes"), "fixes": len(fixes),
                  "checked_images": len(batch), "broken": broken, "visible": nvis}
    save_json("vigilante.json", st)
    log(f"Revisados {len(products)} productos · {len(fixes)} correcciones · {broken} fotos rotas · {nvis} visibles")
    if fixes:
        txt = "🛡️ Vigilante DAZMOND · he corregido solo:\n" + "\n".join("• " + f for f in fixes[:15])
        if len(fixes) > 15:
            txt += f"\n… y {len(fixes) - 15} más."
        notify(txt)
    if alerts:
        notify("⚠️ Vigilante DAZMOND · revisar: " + "; ".join(alerts))
    return 0


if __name__ == "__main__":
    sys.exit(main())
