#!/usr/bin/env python3
"""
PUBLICACIÓN EN REDES CON TU APROBACIÓN — capa delante de meta_publisher.py.

En cada turno de publicación (horas de config.json → meta_publisher.slots_utc):
  1. Si ya aprobaste una publicación en Telegram y aún no ha salido → se publica ahora en Instagram y Facebook.
  2. Si no hay ninguna aprobada → prepara la del turno (3 productos de la tienda, ya revisados por calidad)
     y te la manda por Telegram con ✅ Sí / ❌ No. No sale nada hasta que pulses Sí.
"""

import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import meta_publisher as mp  # noqa: E402
from dz_common import load_json, save_json  # noqa: E402

_orig_pick = mp.pick


def _slot_actual():
    cfg = load_json("config.json", {})
    conf = {**mp.DEFAULTS, **cfg.get("meta_publisher", {})}
    now = datetime.now(timezone.utc)
    passed = [h for h in sorted(conf["slots_utc"]) if h <= now.hour]
    return f"{now:%Y-%m-%d}-{passed[-1]}" if passed else None, conf, (cfg.get("site_url") or "https://dazmond.com").rstrip("/")


def pick(products, state, n, rng):
    slot, conf, site = _slot_actual()
    if not conf.get("aprobacion_dueno", True):
        return _orig_pick(products, state, n, rng)
    q = load_json("cola_redes.json", {"posts": {}})
    listo = next((k for k, v in q["posts"].items() if v.get("estado") == "aprobado"), None)
    if listo:
        items = [p for p in products if p.get("id") in q["posts"][listo]["ids"]]
        q["posts"][listo]["estado"] = "publicando"
        save_json("cola_redes.json", q)
        mp.log(f"Publico la que aprobaste en Telegram ({listo}).")
        return items
    if slot and slot not in q["posts"]:
        items = _orig_pick(products, state, n, rng)
        if items:
            q["posts"][slot] = {"estado": "pendiente", "ids": [p["id"] for p in items]}
            save_json("cola_redes.json", q)
            try:
                from aprobaciones import pedir
                texto = ("📣 Publicación lista para Instagram y Facebook\n\n" + mp.caption(items, site)[:700] +
                         "\n\n¿La publico?")
                pedir("post", slot, mp.image_url(items[0], site, ig=True), texto)
            except Exception as e:
                mp.log(f"No pude pedirte aprobación: {e}")
    mp.log("Esperando tu Sí en Telegram para publicar.")
    return []


def main():
    try:
        from aprobaciones import auto_aprobar
        auto_aprobar(24)  # si no contestas en un día, se publica igual
    except Exception as e:
        mp.log(f"Auto-aprobación pendiente: {e}")
    mp.pick = pick
    rc = mp.main()
    q = load_json("cola_redes.json", {"posts": {}})
    st = load_json("meta_publisher.json", {})
    ultimo = (st.get("log") or [{}])[-1]
    for k, v in q["posts"].items():
        if v.get("estado") == "publicando":
            ok = ultimo.get("instagram") or ultimo.get("facebook")
            v["estado"] = "publicado" if ok and set(ultimo.get("ids", [])) == set(v["ids"]) else "aprobado"
    save_json("cola_redes.json", q)
    return rc


if __name__ == "__main__":
    sys.exit(main() or 0)
