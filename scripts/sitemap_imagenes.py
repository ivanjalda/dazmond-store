#!/usr/bin/env python3
"""
DAZMOND — Mapa de imágenes para Google (sitemap-imagenes.xml).

Google Imágenes encuentra mejor las fotos si se las das en un mapa propio: cada ficha /p/ con sus fotos
(extensión image:image del protocolo de Google). Se escribe aparte de sitemap.xml (así no se toca el
mapa principal ni lo que revisa el motor de enlaces rotos) y robots.txt lo enlaza con una segunda línea
«Sitemap:» (la escribe feeds_and_pages.py en cada vuelta).

· Solo piezas a la venta con ficha (las mismas que el catálogo), hasta 6 fotos por ficha (las de la ficha).
· Las fotos locales se incluyen solo si el archivo existe; las remotas (proveedores) se incluyen con su dirección.
· Direcciones escapadas para XML; sin repetidas; máx. 1000 fotos por ficha (límite de Google, nunca se llega).
Resultado: sitemap-imagenes.xml + data/sitemap_imagenes.json (histórico de 30 días).
Telegram solo si el motor falla o si el número de fotos cae más de un 30 % respecto a la medida anterior.
Uso:  python3 scripts/sitemap_imagenes.py
"""

import os
import sys
import traceback
from xml.sax.saxutils import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import ROOT, load_json, notify  # noqa: E402
from motores_util import guardar, sitio  # noqa: E402

ARCHIVO = "sitemap-imagenes.xml"
FOTOS_POR_FICHA = 6


def log(m):
    print(f"[mapa-imagenes] {m}", flush=True)


def absoluta(site, u):
    if u.startswith("//"):
        return "https:" + u
    return u if u.startswith("http") else f"{site}/{u.lstrip('/')}"


def construir(show, site):
    """Devuelve (xml, métricas, detalle)."""
    filas, fotos, locales, remotas, sin_archivo, fichas = [], 0, 0, 0, 0, 0
    for p in show:
        if not os.path.isfile(os.path.join(ROOT, "p", p["id"], "index.html")):
            continue  # sin ficha no hay a qué colgar la foto
        vistas, imgs = set(), []
        for u in (p.get("display_images") or [])[:FOTOS_POR_FICHA]:
            if not u or u in vistas:
                continue
            vistas.add(u)
            if not u.startswith(("http", "//")) and not os.path.isfile(os.path.join(ROOT, u.lstrip("/").split("?")[0])):
                sin_archivo += 1
                continue
            imgs.append(absoluta(site, u))
            remotas += u.startswith(("http", "//"))
            locales += not u.startswith(("http", "//"))
        if not imgs:
            continue
        fichas += 1
        fotos += len(imgs)
        filas.append(f"<url><loc>{site}/p/{escape(p['id'])}/</loc>"
                     + "".join(f"<image:image><image:loc>{escape(u)}</image:loc></image:image>" for u in imgs) + "</url>")
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
           'xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">\n' + "\n".join(filas) + "\n</urlset>\n")
    metricas = {"fichas": fichas, "fotos": fotos, "fotos_locales": locales, "fotos_remotas": remotas,
                "fotos_sin_archivo": sin_archivo, "kb": round(len(xml.encode("utf-8")) / 1024, 1)}
    return xml, metricas, {"fotos_por_ficha_max": FOTOS_POR_FICHA}


def main():
    import feeds_and_pages as fe
    site = sitio()
    show = fe.visible(load_json("products.json", {"products": []}).get("products", []))
    xml, metricas, detalle = construir(show, site)
    with open(os.path.join(ROOT, ARCHIVO), "w", encoding="utf-8") as f:
        f.write(xml)
    previo = guardar("sitemap_imagenes", metricas, detalle)
    log(f"{metricas['fotos']} fotos de {metricas['fichas']} fichas ({metricas['kb']} KB; "
        f"{metricas['fotos_remotas']} remotas, {metricas['fotos_locales']} locales, {metricas['fotos_sin_archivo']} sin archivo)")
    if previo and previo.get("fotos", 0) >= 50 and metricas["fotos"] < previo["fotos"] * 0.7:
        notify(f"🖼️ Mapa de imágenes: ha bajado de {previo['fotos']} a {metricas['fotos']} fotos. "
               "Seguramente es por piezas ocultas; si no, lo reviso.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        notify("🖼️ Mapa de imágenes: el motor ha fallado esta vez; la web sigue igual. Lo reintento en la próxima vuelta.")
        sys.exit(0)
