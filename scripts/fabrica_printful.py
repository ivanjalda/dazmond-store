#!/usr/bin/env python3
"""
FÁBRICA DIARIA EN PRINTFUL — crea sola productos nuevos de DAZMOND en Printful cada día.

· Una vez al día coge un diseño de logo de la carpeta disenos/ (los que no son estampado) que aún no
  se haya usado en Printful y crea con él hasta 2 prendas de calidad (camiseta premium y sudadera),
  en un solo color, con el logo centrado en el pecho.
· No se publica nada directamente: la tienda lee Printful cada hora, el control de calidad revisa la
  foto y te llega a Telegram para el Sí / No (si no contestas en 24 h, se publica).
· Nunca repite el mismo diseño en la misma prenda. Todo gratis: crear productos en Printful no cuesta nada.
· Si algo falla te lo cuenta por Telegram y la tienda sigue funcionando.
"""

import json
import os
import random
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import ROOT, load_json, notify, save_json  # noqa: E402

TODAY = datetime.now(timezone.utc).strftime("%Y-%m-%d")
API = "https://api.printful.com"
RAW = "https://raw.githubusercontent.com/ivanjalda/dazmond-store/main/disenos/"

# prendas base de Printful (se buscan por nombre en su catálogo) y el color elegido
BASES = [
    {"clave": "camiseta", "buscar": ["Bella + Canvas 3001", "Unisex Staple T-Shirt"], "color": "Black",
     "nombre": "Camiseta", "margen": 2.2},
    {"clave": "sudadera-capucha", "buscar": ["Gildan 18500", "Unisex Heavy Blend Hoodie"], "color": "Black",
     "nombre": "Sudadera con capucha", "margen": 2.0},
]


def log(m):
    print(f"[printful-fábrica] {m}", flush=True)


STORE = {"id": ""}  # tienda «Pedido manual / API» de Printful (config.json → fabrica_printful.store_id)


def pf(path, body=None):
    tok = os.environ.get("PRINTFUL_TOKEN_API") or os.environ.get("PRINTFUL_TOKEN")  # llave de la tienda «Pedido manual / API»
    h = {"Authorization": f"Bearer {tok}", "Content-Type": "application/json", "User-Agent": "dazmond-bot"}
    if STORE["id"]:
        h["X-PF-Store-Id"] = str(STORE["id"])
    req = urllib.request.Request(API + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers=h, method="POST" if body is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read()).get("result")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Printful {path}: {e.code} {e.read()[:220]!r}")


def buscar_base(catalogo, base):
    for nombre in base["buscar"]:
        for p in catalogo:
            t = f"{p.get('title', '')} {p.get('model', '')}"
            if nombre.lower() in t.lower():
                return p
    return None


def disenos_logo():
    d = os.path.join(ROOT, "disenos")
    if not os.path.isdir(d):
        return []
    return sorted(f for f in os.listdir(d) if f.endswith(".png") and "-pattern" not in f)


def nombre_bonito(fichero):
    return fichero.split("__")[0].replace("-", " ").title()


def main():
    cfg = load_json("config.json", {}).get("fabrica_printful", {})
    if cfg.get("enabled", True) is False:
        log("apagada")
        return 0
    if not os.environ.get("PRINTFUL_TOKEN_API"):
        log("falta la llave PRINTFUL_TOKEN_API de la tienda «Pedido manual / API»; espero a que esté")
        return 0
    STORE["id"] = str(cfg.get("store_id") or "19171257")
    st = load_json("printful_fabrica.json", {"dias": {}, "hechos": []})
    hoy = st["dias"].get(TODAY) or {}
    if hoy.get("creados") or hoy.get("intentos", 1 if hoy else 0) >= 3:
        log("la de hoy ya está hecha")
        return 0
    por_dia = int(cfg.get("productos_por_dia", 2))
    hechos = set(st.get("hechos", []))
    rng = random.Random(f"pf-{TODAY}")
    disenos = disenos_logo()
    rng.shuffle(disenos)
    try:
        catalogo = pf("/products") or []
    except Exception as e:
        notify(f"⚠️ Fábrica de Printful: no pude leer su catálogo ({e}). Lo reintento mañana.")
        return 0
    creados, errores = [], []
    for base in BASES:
        if len(creados) >= por_dia:
            break
        dis = next((f for f in disenos if f"{base['clave']}:{f}" not in hechos), None)
        if not dis:
            continue
        bp = buscar_base(catalogo, base)
        if not bp:
            errores.append(f"no encuentro {base['buscar'][0]} en Printful")
            continue
        try:
            info = pf(f"/products/{bp['id']}") or {}
            vs = [v for v in info.get("variants", []) if (v.get("color") or "").lower() == base["color"].lower()]
            vs = vs[:12] or info.get("variants", [])[:12]
            if not vs:
                raise RuntimeError("sin tallas disponibles")
            url = RAW + dis
            nombre = f"{base['nombre']} {nombre_bonito(dis)} · DAZMOND"
            body = {"sync_product": {"name": nombre, "thumbnail": url},
                    "sync_variants": [{"variant_id": v["id"],
                                       "retail_price": f"{max(29.0, float(v.get('price') or 15) * base['margen']):.2f}",
                                       "files": [{"type": "front", "url": url}]} for v in vs]}
            res = pf("/store/products", body)
            creados.append(f"{nombre} ({len(vs)} tallas)")
            hechos.add(f"{base['clave']}:{dis}")
            log(f"Creado en Printful: {nombre} → {res.get('id') if isinstance(res, dict) else res}")
        except Exception as e:
            errores.append(f"{base['nombre']}: {str(e)[:160]}")
    st["hechos"] = sorted(hechos)
    st["dias"][TODAY] = {"creados": creados, "errores": errores, "intentos": hoy.get("intentos", 1 if hoy else 0) + 1}
    st["dias"] = dict(list(st["dias"].items())[-60:])
    save_json("printful_fabrica.json", st)
    if creados or (errores and st["dias"][TODAY]["intentos"] >= 3):
        msg = "🧵 Fábrica diaria de Printful\n"
        if creados:
            msg += "\n✅ Creados (pasarán por calidad y te llegarán para tu Sí):\n" + "\n".join("• " + c for c in creados)
        if errores:
            msg += "\n\n⚠️ Avisos:\n" + "\n".join("• " + e for e in errores)
        notify(msg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
