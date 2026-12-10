"""
DAZMOND — Utilidades comunes de los motores de SEO de contenido (preguntas, migas, RSS para Pinterest, imágenes para compartir).
Solo Python estándar. Cada motor se engancha en feeds_and_pages.py (justo después de escribir las páginas) y también se
puede lanzar solo con `python3 scripts/<motor>.py` (usa las páginas ya escritas).
"""

import html
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import ROOT, load_json  # noqa: E402

# Carpetas de páginas de cada idioma: (inglés, español)
PARES = (("shop", "tienda"), ("collections", "colecciones"), ("gifts", "regalos"), ("faq", "preguntas"))


def esc(s):
    return html.escape(str(s), quote=True)


def contexto():
    """(piezas a la venta, dirección de la web, módulo feeds_and_pages) tal como los ve el generador."""
    import feeds_and_pages as fe
    cfg = load_json("config.json", {})
    site = "https://" + (cfg.get("domain") or "dazmond.com").replace("https://", "").strip("/")
    products = load_json("products.json", {"products": []}).get("products", [])
    return fe.visible(products), site, fe


def leer(ruta_rel):
    """Texto de la página (ruta como /shop/x/ o p/<id>) o None si no existe."""
    ruta = os.path.join(ROOT, ruta_rel.strip("/"), "index.html")
    try:
        with open(ruta, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def titulo_h1(texto):
    m = re.search(r"<h1[^>]*>(.*?)</h1>", texto or "", re.S)
    return html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip() if m else ""


def foto_absoluta(site, p):
    """Primera foto de la pieza con dirección completa (las de proveedor ya vienen completas)."""
    for u in p.get("display_images") or []:
        if u:
            return u if u.startswith("http") else f"{site}/{u.lstrip('/')}"
    return ""
