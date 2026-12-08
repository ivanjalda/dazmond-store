#!/usr/bin/env python3
"""
DAZMOND — Velocidad de la web (diario; PageSpeed solo los lunes).

1) Cada día mide EN LOCAL el peso de index.html, assets/app.js, assets/style.css y assets/chat.js
   y avisa si alguno crece más de un 25 % (frente a ayer o frente al mínimo de los últimos 30 días).
2) Los lunes mide con la API pública y gratuita de PageSpeed Insights (sin clave, móvil) la portada,
   una página /shop/ y una ficha /p/: puntuación, LCP, CLS, TBT (INP si Google lo tiene) y peso total.
   Avisa si la puntuación baja más de 10 puntos frente a la medida anterior.

Resultado: data/velocidad_web.json (histórico de 30 días). Telegram solo si algo empeora o el motor falla.
Uso:  python3 scripts/velocidad_web.py [--forzar-psi] [--simulado]
  --forzar-psi  mide PageSpeed aunque no sea lunes
  --simulado    no llama a Google: usa respuestas falsas (pruebas)
"""

import os
import sys
import traceback
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import NOW, ROOT, load_json, notify, request  # noqa: E402
from motores_util import guardar, sitio  # noqa: E402

ARCHIVOS = ["index.html", "assets/app.js", "assets/style.css", "assets/chat.js"]
CRECE_MAX = 0.25      # más de un 25 % de peso nuevo = aviso
BAJA_MAX = 10         # más de 10 puntos menos en PageSpeed = aviso
API = "https://www.googleapis.com/pagespeedinsights/v5/runPagespeed"


def pesos_locales():
    out = {}
    for a in ARCHIVOS:
        ruta = os.path.join(ROOT, a)
        if os.path.isfile(ruta):
            out[a] = os.path.getsize(ruta)
    return out


def paginas_a_medir(site):
    """Portada, la primera página de /shop/ y la primera ficha /p/ (siempre las mismas, para poder comparar)."""
    urls = {"portada": site + "/"}
    shop = os.path.join(ROOT, "shop")
    subs = sorted(d for d in os.listdir(shop) if os.path.isfile(os.path.join(shop, d, "index.html"))) if os.path.isdir(shop) else []
    if subs:
        urls["shop"] = f"{site}/shop/{subs[0]}/"
    p = os.path.join(ROOT, "p")
    fichas = sorted(d for d in os.listdir(p) if os.path.isfile(os.path.join(p, d, "index.html"))) if os.path.isdir(p) else []
    if fichas:
        urls["ficha"] = f"{site}/p/{fichas[0]}/"
    return urls


def pagespeed(url, simulado=False):
    if simulado:  # respuesta falsa con la misma forma que la de Google
        n = sum(map(ord, url)) % 7
        return {"lighthouseResult": {"categories": {"performance": {"score": 0.80 - n / 100}}, "audits": {
            "largest-contentful-paint": {"numericValue": 2400 + 50 * n}, "cumulative-layout-shift": {"numericValue": 0.02},
            "total-blocking-time": {"numericValue": 120}, "total-byte-weight": {"numericValue": 1_450_000}}},
            "loadingExperience": {"metrics": {"INTERACTION_TO_NEXT_PAINT": {"percentile": 180}}}}
    q = urllib.parse.urlencode({"url": url, "strategy": "mobile", "category": "performance"})
    return request(f"{API}?{q}", timeout=150, retries=2)


def resumen_psi(r):
    lh = r.get("lighthouseResult") or {}
    a = lh.get("audits") or {}
    val = lambda k: (a.get(k) or {}).get("numericValue")
    score = ((lh.get("categories") or {}).get("performance") or {}).get("score")
    inp = (((r.get("loadingExperience") or {}).get("metrics") or {}).get("INTERACTION_TO_NEXT_PAINT") or {}).get("percentile")
    return {"puntos": round(score * 100) if score is not None else None,
            "lcp_s": round(val("largest-contentful-paint") / 1000, 2) if val("largest-contentful-paint") is not None else None,
            "cls": round(val("cumulative-layout-shift"), 3) if val("cumulative-layout-shift") is not None else None,
            "tbt_ms": round(val("total-blocking-time")) if val("total-blocking-time") is not None else None,
            "inp_ms": inp, "peso_kb": round(val("total-byte-weight") / 1024) if val("total-byte-weight") else None}


def medir_pagespeed(site, simulado):
    res, fallos = {}, []
    for nombre, url in paginas_a_medir(site).items():
        try:
            res[nombre] = dict(resumen_psi(pagespeed(url, simulado)), url=url)
        except Exception as e:
            fallos.append(f"{nombre}: {str(e)[:80]}")
    return res, fallos


def main(argv=None):
    argv = argv or sys.argv[1:]
    simulado = "--simulado" in argv
    site = sitio()
    est = load_json("velocidad_web.json", {})
    det_prev = est.get("detalle") or {}
    hist = est.get("historico") or []

    pesos = pesos_locales()
    metricas = {f"peso_{a}": b for a, b in pesos.items()}
    avisos = []
    # ---- pesos locales: frente a ayer y frente al mínimo de los últimos 30 días
    for a, b in pesos.items():
        clave = f"peso_{a}"
        previos = [h[clave] for h in hist if h.get("fecha") != NOW.strftime("%Y-%m-%d") and h.get(clave)]
        if not previos:
            continue
        ayer, minimo = previos[-1], min(previos)
        if b > ayer * (1 + CRECE_MAX):
            avisos.append(f"{a} pesa {b // 1024} KB (ayer {ayer // 1024} KB, +{round((b / ayer - 1) * 100)} %)")
        elif b > minimo * (1 + CRECE_MAX):
            avisos.append(f"{a} ha crecido {round((b / minimo - 1) * 100)} % en 30 días ({minimo // 1024} → {b // 1024} KB)")

    # ---- PageSpeed (lunes, o a la fuerza)
    psi = det_prev.get("psi") or {}
    psi_fecha = det_prev.get("psi_fecha")
    if NOW.weekday() == 0 or "--forzar-psi" in argv or simulado:
        nuevo, fallos = medir_pagespeed(site, simulado)
        for nombre, m in nuevo.items():
            antes = (psi.get(nombre) or {}).get("puntos")
            if m.get("puntos") is not None and antes is not None and antes - m["puntos"] > BAJA_MAX:
                avisos.append(f"PageSpeed móvil de «{nombre}» baja de {antes} a {m['puntos']} puntos")
        if nuevo:
            psi, psi_fecha = {**psi, **nuevo}, NOW.strftime("%Y-%m-%d")
        if fallos and not nuevo:
            avisos.append("no pude medir PageSpeed (" + "; ".join(fallos)[:120] + "); se repite el próximo lunes")
    for nombre, m in psi.items():  # la última medida de Google se arrastra en el histórico para verla cada día
        if m.get("puntos") is not None:
            metricas[f"psi_{nombre}_puntos"] = m["puntos"]
            metricas[f"psi_{nombre}_lcp_s"] = m.get("lcp_s")
    metricas["psi_fecha"] = psi_fecha

    guardar("velocidad_web", metricas, {"pesos_bytes": pesos, "psi": psi, "psi_fecha": psi_fecha, "avisos": avisos})
    print("[velocidad] pesos: " + " · ".join(f"{a} {b / 1024:.1f} KB" for a, b in pesos.items()))
    for nombre, m in psi.items():
        print(f"[velocidad] PageSpeed móvil {nombre}: {m.get('puntos')} puntos · LCP {m.get('lcp_s')} s · CLS {m.get('cls')} · "
              f"TBT {m.get('tbt_ms')} ms · INP {m.get('inp_ms')} · {m.get('peso_kb')} KB ({psi_fecha})")
    print("[velocidad] " + ("; ".join(avisos) if avisos else "sin empeoramientos"))
    if avisos:
        notify("🚀 Velocidad de la web: " + "; ".join(avisos) + ".")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        notify("🚀 El medidor de velocidad tuvo un fallo:\n" + traceback.format_exc()[-500:])
        sys.exit(0)
