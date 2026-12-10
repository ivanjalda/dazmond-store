#!/usr/bin/env python3
"""
DAZMOND — Canales RSS para Pinterest: un canal por sección y por colección con más de 6 piezas.

Pinterest permite conectar un canal RSS a un tablero desde la cuenta de empresa: cada pieza nueva del canal se
convierte en un pin con su foto, título y enlace a la ficha. Este motor SOLO deja los canales preparados:
  · feeds/rss/<slug>.xml  (RSS 2.0 con foto, título, precio real y enlace a la ficha /p/; máximo 50 piezas por canal;
    solo piezas a la venta; un diseño en varios colores sale una sola vez),
  · rss/LEEME.md          (para el dueño, en español sencillo: la lista de canales y cómo conectarlos).
Conectarlos a Pinterest necesita la cuenta del dueño: este motor NO lo hace ni publica nada.
Las fechas de las piezas son las de alta en la tienda (no cambian en cada vuelta), así los archivos solo cambian
cuando cambia el catálogo. Se llama desde feeds_and_pages.py y deja data/rss_pinterest.json (30 días).
Uso:  python3 scripts/rss_pinterest.py
"""

import os
import re
import shutil
import sys
import traceback
from datetime import datetime, timezone
from email.utils import format_datetime
from xml.sax.saxutils import escape, quoteattr

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import ROOT, TODAY, load_json, notify  # noqa: E402
from motores_util import guardar  # noqa: E402
from seo_util import contexto, foto_absoluta  # noqa: E402

MINIMO = 7        # «más de 6 piezas»
MAXIMO = 50       # piezas por canal
MARCA = "DAZMOND & Co."


def log(m):
    print(f"[rss] {m}", flush=True)


def fecha(p):
    """Fecha de alta de la pieza (estable); si no hay, la fecha fija del 1 de enero de 2026 para no cambiar el archivo cada día."""
    try:
        d = datetime.strptime(str(p.get("created") or "")[:10], "%Y-%m-%d")
    except ValueError:
        d = datetime(2026, 1, 1)
    return d.replace(tzinfo=timezone.utc)


def precio(p):
    return (p.get("offer") or {}).get("price_usd", p["price_usd"])


def unicos(items):
    visto, out = set(), []
    for p in items:
        k = p.get("cg") or p["id"]
        if k not in visto:
            visto.add(k)
            out.append(p)
    return out


def canal_xml(titulo, enlace, descripcion, items, site, url_canal):
    items = [p for p in items if foto_absoluta(site, p)][:MAXIMO]
    fechas = [fecha(p) for p in items] or [datetime(2026, 1, 1, tzinfo=timezone.utc)]
    xs = []
    for p in items:
        foto, nombre, pr = foto_absoluta(site, p), p.get("name_en") or p.get("name_es") or p["id"], precio(p)
        url = f"{site}/p/{p['id']}/"
        desc = f'<p><img src={quoteattr(foto)} alt={quoteattr(nombre)}/></p><p>{escape(nombre)} — ${pr:,.2f} USD. Made to order, free tracked shipping.</p>'
        xs.append(
            f"<item><title>{escape(nombre)}</title><link>{escape(url)}</link><guid isPermaLink=\"true\">{escape(url)}</guid>"
            f"<pubDate>{format_datetime(fecha(p))}</pubDate><category>{escape(titulo)}</category>"
            f"<description><![CDATA[{desc.replace(']]>', ']]&gt;')}]]></description>"
            f"<enclosure url={quoteattr(foto)} length=\"0\" type=\"image/jpeg\"/>"
            f"<media:content url={quoteattr(foto)} medium=\"image\"/>"
            f"<media:title>{escape(nombre)}</media:title><media:price>{pr:.2f}</media:price></item>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom" xmlns:media="http://search.yahoo.com/mrss/">\n<channel>'
            f"<title>{escape(titulo)} — {escape(MARCA)}</title><link>{escape(enlace)}</link>"
            f"<description>{escape(descripcion)}</description><language>en-us</language>"
            f'<atom:link href={quoteattr(url_canal)} rel="self" type="application/rss+xml"/>'
            f"<lastBuildDate>{format_datetime(max(fechas))}</lastBuildDate>\n" + "\n".join(xs) + "\n</channel>\n</rss>\n"), len(items)


def canales(show, site, fe):
    """[(slug, título, enlace, piezas)] de secciones y colecciones con al menos MINIMO piezas distintas."""
    out = []
    for s in fe.landing_sections(load_json("catalog.json", {"menus": []})):
        items = fe.landing_products(s, show)
        if len(items) >= MINIMO and os.path.isfile(os.path.join(ROOT, "shop", s["slug_en"], "index.html")):
            out.append((f"shop-{s['slug_en']}", s["en"], f"{site}/shop/{s['slug_en']}/", items))
    por_id = {p["id"]: p for p in show}
    for c in load_json("colecciones.json", {}).get("colecciones", []):
        items = unicos([por_id[i] for i in c.get("ids", []) if i in por_id])
        slug = (c.get("url_en") or "").strip("/").split("/")[-1]
        if slug and len(items) >= MINIMO and os.path.isfile(os.path.join(ROOT, "collections", slug, "index.html")):
            out.append((f"collection-{slug}", c.get("titulo_en") or slug, f"{site}{c['url_en']}", items))
    return out


def leeme(lista, site):
    filas = "\n".join(f"- {t} ({n} piezas): {site}/feeds/rss/{slug}.xml" for slug, t, n in lista)
    return f"""# Canales RSS para Pinterest (DAZMOND)

Aquí tienes {len(lista)} canales listos. Cada uno reúne las piezas de una sección o colección con su foto, título, precio y enlace a la ficha.
Se actualizan solos cada vez que la tienda se actualiza.

## Qué falta (solo tú puedes hacerlo, con tu cuenta de empresa de Pinterest)
1. Entra en Pinterest con la cuenta de empresa de DAZMOND.
2. Abre los ajustes de la cuenta y busca la opción de crear pines desde un canal RSS (el nombre del menú puede cambiar; si no la ves, busca «RSS» en los ajustes o en la ayuda de Pinterest).
3. Pega la dirección de un canal de la lista de abajo y elige el tablero donde quieres que salgan los pines.
4. Repite con los canales que te interesen. No hace falta conectarlos todos.

Antes de empezar, la web dazmond.com debe estar reclamada en Pinterest (ajustes, «Reclamar»).

## Nada se publica solo desde aquí
Este paquete solo prepara los canales. Hasta que tú los conectes en Pinterest, no sale ningún pin.

## Lista de canales
{filas}
"""


def escribir(show=None, site=None):
    """Escribe los canales y rss/LEEME.md. Devuelve cuántos canales hay."""
    fe = None
    if site is None:
        show, site, fe = contexto()
    else:
        import feeds_and_pages as fe
    lista = canales(show, site, fe)
    carpeta = os.path.join(ROOT, "feeds", "rss")
    shutil.rmtree(carpeta, ignore_errors=True)
    os.makedirs(carpeta, exist_ok=True)
    hechos, total = [], 0
    for slug, titulo, enlace, items in lista:
        xml, n = canal_xml(titulo, enlace, f"{titulo} by {MARCA}: original designs made to order, free tracked shipping to the US.",
                           items, site, f"{site}/feeds/rss/{slug}.xml")
        if n < MINIMO:  # sin fotos suficientes no se publica el canal
            continue
        with open(os.path.join(carpeta, f"{slug}.xml"), "w", encoding="utf-8") as f:
            f.write(xml)
        hechos.append((slug, titulo, n))
        total += n
    os.makedirs(os.path.join(ROOT, "rss"), exist_ok=True)
    with open(os.path.join(ROOT, "rss", "LEEME.md"), "w", encoding="utf-8") as f:
        f.write(leeme(hechos, site))
    guardar("rss_pinterest", {"canales": len(hechos), "piezas_en_canales": total,
                               "secciones": sum(1 for s, _, _ in hechos if s.startswith("shop-")),
                               "colecciones": sum(1 for s, _, _ in hechos if s.startswith("collection-"))},
            {"canales": [s for s, _, _ in hechos]})
    return len(hechos)


def main():
    log(f"{escribir()} canales escritos en feeds/rss/")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        notify("📌 Canales RSS de Pinterest: el motor ha fallado esta vez; los canales siguen como estaban. Lo reintento en la próxima vuelta.")
        sys.exit(0)
