#!/usr/bin/env python3
"""
DAZMOND & Co. — Motor de selección de la casa (solo Python estándar).

Páginas «Editor's Picks / Selección de la casa»:  inglés /editors-picks/   español /seleccion/
Son las piezas a la venta con mejor nota de foto (data/imagen_lujo.json, nota >= NOTA_MIN), variadas por sección:
máximo POR_SECCION por sección y SELECCION_MAX en total. Es una selección por CALIDAD de imagen: nunca se llama
«más vendidos» ni se dice que sean las más vendidas (todavía no hay ventas suficientes).
Si algún día hay ventas reales en data/store_analytics.json (sales_30d > 0 de piezas a la venta), se añade una sección
«Most loved / Las más queridas» SOLO con esas piezas y ese dato real; si no hay ventas, esa sección no existe.
Usa SOLO piezas reales a la venta (mismo filtro que feeds_and_pages.py) y su precio real en USD. Se rehace cada hora
dentro de feeds_and_pages.py. Guarda data/selecciones.json con contadores.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import TODAY, load_json, save_json  # noqa: E402
from novedades import (VITRINAS, escribir_vitrina, precio, retirar, sin_repetir, vitrina_pagina)  # noqa: E402

NOTA_MIN = 7.5
POR_SECCION = 6
SELECCION_MAX = 48
AMADAS_MAX = 12
SELECCION_MIN = 4       # menos piezas que esto: la página no se publica


def seccion(p):
    """Sección de la tienda = primera categoría de la pieza (hombre/polos, decor/…); sin categoría, la pieza no entra."""
    cats = p.get("categories") or []
    return cats[0] if cats else ""


def piezas_seleccion(show, notas):
    """Mejores notas de foto, máx. POR_SECCION por sección y SELECCION_MAX en total, ordenadas por nota (a igual nota, rank)."""
    cand = [p for p in show if (notas.get(p["id"]) or {}).get("nota", 0) >= NOTA_MIN and seccion(p)]
    cand.sort(key=lambda p: (-notas[p["id"]]["nota"], p.get("rank") or 10 ** 6, p["id"]))
    cuenta, out = {}, []
    for p in sin_repetir(cand):
        s = seccion(p)
        if cuenta.get(s, 0) >= POR_SECCION:
            continue
        cuenta[s] = cuenta.get(s, 0) + 1
        out.append(p)
        if len(out) >= SELECCION_MAX:
            break
    return out


def piezas_queridas(show, analitica):
    """Piezas a la venta con ventas reales en los últimos 30 días (data/store_analytics.json), de más a menos ventas."""
    ventas = (analitica or {}).get("products", {})
    con = [(p, int((ventas.get(p["id"]) or {}).get("sales_30d") or 0)) for p in show]
    con = [(p, v) for p, v in con if v > 0]
    con.sort(key=lambda x: (-x[1], x[0].get("rank") or 10 ** 6, x[0]["id"]))
    return sin_repetir([p for p, _ in con])[:AMADAS_MAX], dict((p["id"], v) for p, v in con)


def write_selecciones(show, site):
    """Escribe /editors-picks/ y /seleccion/ y data/selecciones.json. Devuelve las URL para el mapa del sitio."""
    import feeds_and_pages as fe
    notas = (load_json("imagen_lujo.json", {}) or {}).get("notas", {})
    items = piezas_seleccion(show, notas)
    queridas, ventas = piezas_queridas(show, load_json("store_analytics.json", {}))
    retirar("editors-picks")
    urls = []
    if len(items) >= SELECCION_MIN:
        lo = min(precio(p) for p in items)
        pag = {}
        for lang in ("en", "es"):
            if lang == "en":
                titulo = "Editor's Picks"
                intro = (f"Our house selection: the designs whose photography we rate highest, a few from every section. "
                         f"It is a pick by image quality.")
                desc = f"Editor's Picks at DAZMOND & Co.: {len(items)} original designs chosen for image quality, from every section. Free tracked shipping to the US, from ${lo:,.2f}."
                amadas = "Most loved"
                nota = "Most loved shows only pieces that customers have actually bought in the last 30 days." if queridas else ""
            else:
                titulo = "Selección de la casa"
                intro = (f"Nuestra selección de la casa: los diseños cuya fotografía mejor valoramos, unos pocos de cada sección. "
                         f"Es una selección por calidad de imagen.")
                desc = f"Selección de la casa de DAZMOND & Co.: {len(items)} diseños originales elegidos por la calidad de su imagen, de cada sección. Envío gratis con seguimiento a EE. UU., desde {lo:,.2f} $."
                amadas = "Las más queridas"
                nota = "Las más queridas muestra solo piezas que clientes han comprado de verdad en los últimos 30 días." if queridas else ""
            secs = []
            if queridas:
                secs.append((amadas, queridas, None))
                ids_q = {p["id"] for p in queridas}
                resto = [p for p in items if p["id"] not in ids_q]
            else:
                resto = items
            secs.append(("", resto, None))
            pag[lang] = vitrina_pagina(fe, lang, "editors-picks" if lang == "en" else "seleccion", site, titulo, desc, intro, secs, nota)
        urls = escribir_vitrina(fe, "editors-picks", site, pag)
    por_sec = {}
    for p in items:
        por_sec[seccion(p)] = por_sec.get(seccion(p), 0) + 1
    save_json("selecciones.json", {
        "fecha": TODAY, "publicada": bool(urls), "nota_minima": NOTA_MIN, "piezas": len(items) if urls else 0,
        "maximo": SELECCION_MAX, "por_seccion_max": POR_SECCION, "secciones": len(por_sec) if urls else 0,
        "por_seccion": por_sec if urls else {}, "mejor_nota": max((notas[p["id"]]["nota"] for p in items), default=0),
        "url_en": "/editors-picks/" if urls else "", "url_es": "/seleccion/" if urls else "",
        "mas_queridas": {"piezas": len(queridas), "ventas_30d": ventas if queridas else {}},
        "ids": [p["id"] for p in items] if urls else []})
    return urls


def main():
    import feeds_and_pages as fe
    cfg = load_json("config.json", {})
    site = "https://" + (cfg.get("domain") or "dazmond.com").replace("https://", "").strip("/")
    show = fe.visible(load_json("products.json", {"products": []}).get("products", []))
    urls = write_selecciones(show, site)
    print(f"[selecciones] {len(urls)} páginas de selección ({TODAY})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
