#!/usr/bin/env python3
"""
INFORME DIARIO por Telegram (una vez al día, a partir de las 21:00 hora de España), al bot de CADA marca.

Cuenta en un solo mensaje todo lo que pasó hoy:
  • Artículos nuevos puestos a la venta (con los nombres).
  • Publicaciones en redes (Instagram, Facebook; TikTok cuando esté conectado).
  • Mejoras de la web (portada, secciones, fichas mejoradas, reunión).
  • Errores encontrados y arreglados por el médico y el curador.
  • Dónde estamos a la venta: web, Google, Bing, Pinterest, Meta (nº de artículos en cada catálogo).
  • Secciones con poco stock (para crear más).
"""

import json
import os
import re
import sys
import traceback
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from dz_common import ROOT, load_json, notify, save_json
except ImportError:
    from common import ROOT, load_json, notify, save_json

NOW = datetime.now(timezone.utc)
TODAY = NOW.strftime("%Y-%m-%d")


def brand():
    if os.path.exists(os.path.join(ROOT, "scripts", "academy.py")):
        return "valmont", "Valmont & Co.", "https://valmontco.com"
    if os.path.exists(os.path.join(ROOT, "scripts", "dpf_settings.py")):
        return "dpf", "DAZ Premium Fit", "https://dazpremiumfit.com"
    return "dazmond", "DAZMOND & Co.", "https://dazmond.com"


def count_feed(path):
    try:
        with open(os.path.join(ROOT, path), encoding="utf-8") as f:
            return len(re.findall(r"<item>|<entry>", f.read()))
    except Exception:
        return 0


def main():
    st = load_json("informe.json", {"last": ""})
    madrid_hour = (NOW.hour + 1) % 24
    if st.get("last") == TODAY or (madrid_hour < 21 and os.environ.get("INFORME_YA") != "1"):
        return 0
    k, name, site = brand()
    products = load_json("products.json", {"products": []}).get("products", [])
    vis = [p for p in products if not p.get("hidden") and p.get("available") is not False]
    new = [p for p in vis if str(p.get("created") or p.get("updated") or "")[:10] == TODAY]
    li = lambda xs, n=8: "\n".join("• " + str(x) for x in xs[:n]) or "• —"

    # redes
    meta = load_json("meta_publisher.json", {"log": []})
    posts = [r for r in meta.get("log", []) if str(r.get("date") or r.get("slot") or "")[:10] == TODAY]
    if not posts and meta.get("last_ts") and NOW.timestamp() - meta["last_ts"] < 86400:
        posts = meta.get("log", [])[-2:]
    red = []
    for r in posts:
        ok = [x for x in ("instagram", "facebook", "tiktok") if r.get(x)]
        err = [x.replace("_error", "") for x in r if x.endswith("_error")]
        red.append(f"{', '.join(ok) or 'sin publicar'}" + (f" (falló: {', '.join(err)})" if err else ""))
    if not os.environ.get("META_PAGE_TOKEN"):
        red = ["⏳ Instagram/Facebook esperan la clave de Meta (META_PAGE_TOKEN) para publicar solos"]

    # web y motores
    web = load_json("web_tuning.json", {})
    mej = (load_json("mejora.json", {}).get("history") or [{}])[-1]
    med = [h for h in (load_json("medico.json", {}).get("history") or []) if h.get("t", "")[:10] == TODAY]
    cur = (load_json("curador.json", {}).get("days") or {}).get(TODAY, {})
    reu = load_json("reunion.json", {})
    mejoras = []
    if web.get("date") == TODAY:
        sp = ", ".join(s.get("title_es") or s.get("cat", "") for s in web.get("spotlight", []))
        mejoras.append(f"Portada renovada: destacados → {sp or '—'}. {web.get('why', '')}")
    if mej.get("day") == TODAY:
        mejoras.append(f"Fichas mejoradas con IA: {mej.get('polished', 0)}")
    if cur:
        mejoras.append(f"Curador: {cur.get('secciones', 0)} prendas cambiadas a su sección correcta, "
                       f"{cur.get('duplicados', 0)} duplicados quitados, {cur.get('collages', 0)} fotos collage al fondo, "
                       f"{cur.get('deporte_a_dpf', 0)} prendas deportivas pasadas a DAZ Premium Fit")
    if reu.get("last") == TODAY:
        mejoras.append("Reunión semanal de dirección hecha (acta enviada)")
    fixes = sum(h.get("fixes", 0) for h in med)
    probs = sum(h.get("problems", 0) for h in med)
    mejoras.append(f"Médico: {len(med)} revisiones hoy · {fixes} arreglos solos · {probs} avisos")

    # plataformas
    plats = [f"Web {site}: {len(vis)} artículos a la venta"]
    for label, path in (("Google / Bing / Meta (ES)", "feeds/catalogo-es.xml"), ("Google / Bing / Meta (EN)", "feeds/catalogo-en.xml"),
                        ("Pinterest", "feeds/pinterest.xml"), ("Google Merchant", "feeds/google.xml"), ("Catálogo", "feeds/catalogo.xml")):
        n = count_feed(path)
        if n:
            plats.append(f"{label}: {n} artículos")
    plats.append("Amazon: pendiente de conectar")

    # stock por sección
    secs = {}
    for p in vis:
        for c in p.get("categories") or []:
            secs[c] = secs.get(c, 0) + 1
    poor = [f"{c} ({n})" for c, n in sorted(secs.items(), key=lambda x: x[1]) if n < 6][:10]

    msg = (f"📊 INFORME DEL DÍA · {name} · {TODAY}\n\n"
           f"🆕 Artículos nuevos a la venta: {len(new)}\n{li([p.get('name_es') for p in new])}\n\n"
           f"📱 Redes sociales hoy:\n{li(red)}\n\n"
           f"🛠️ Mejoras de la web:\n{li(mejoras)}\n\n"
           f"🛒 Dónde estamos a la venta:\n{li(plats)}")
    if k != "valmont" and poor:
        msg += f"\n\n📦 Secciones con poco stock (se crearán más):\n{li(poor, 10)}"
    notify(msg[:3900])
    st["last"] = TODAY
    save_json("informe.json", st)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        notify("📊 El informe diario tuvo un fallo:\n" + traceback.format_exc()[-500:])
        sys.exit(0)
