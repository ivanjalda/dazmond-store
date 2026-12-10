"""
DAZMOND — Utilidades comunes de los motores de calidad web (solo Python estándar).
Guarda el resultado de cada motor en data/<nombre>.json con histórico de 30 días
(una línea por día: si el motor corre varias veces al día, se queda la última).
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import ROOT, TODAY, load_json, save_json  # noqa: E402

DIAS = 30


def guardar(nombre, metricas, detalle=None):
    """Guarda el resultado de hoy. Devuelve la medida anterior (de otro día o de la vuelta anterior) o None."""
    est = load_json(f"{nombre}.json", {})
    hist = [h for h in est.get("historico", []) if isinstance(h, dict)]
    previo = hist[-1] if hist else None
    if previo and previo.get("fecha") == TODAY:  # misma fecha: se compara con el día anterior si existe
        previo = hist[-2] if len(hist) > 1 else previo
    hist = [h for h in hist if h.get("fecha") != TODAY] + [dict(metricas, fecha=TODAY)]
    est = {"fecha": TODAY, "ultimo": metricas, "detalle": detalle or {}, "historico": hist[-DIAS:]}
    save_json(f"{nombre}.json", est)
    return previo


def paginas_html(carpetas=("p", "shop", "tienda", "policies", "contact", "about", "collections", "colecciones", "journal", "new", "novedades", "editors-picks", "seleccion", "faq", "preguntas")):
    """Rutas de todas las páginas generadas (index.html de la portada y de cada carpeta)."""
    out = [os.path.join(ROOT, "index.html")]
    for c in carpetas:
        for base, _dirs, files in os.walk(os.path.join(ROOT, c)):
            if "index.html" in files:
                out.append(os.path.join(base, "index.html"))
    return sorted(p for p in out if os.path.exists(p))


def sitio():
    cfg = load_json("config.json", {})
    return "https://" + (cfg.get("domain") or "dazmond.com").replace("https://", "").strip("/")
