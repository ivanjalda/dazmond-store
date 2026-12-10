#!/usr/bin/env python3
"""
DAZMOND & Co. — Motor de novedades (solo Python estándar).

Páginas «New Arrivals / Novedades»:  inglés /new/   español /novedades/
Muestra las piezas a la venta dadas de alta más recientemente, según la fecha real de alta (campo created de cada pieza),
ordenadas de la más nueva a la más antigua (a igual fecha, por rank). Máximo NOVEDADES_MAX piezas; un diseño en varios colores sale una sola vez.
Usa SOLO piezas reales a la venta (mismo filtro que feeds_and_pages.py) y su precio real en USD (el de oferta si hay campaña).
Se rehace cada hora dentro de feeds_and_pages.py. Guarda data/novedades.json con contadores.
También aquí vive el diseño de página que comparten selecciones.py y las demás vitrinas (vitrina_pagina).
"""

import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import ROOT, TODAY, load_json, save_json  # noqa: E402

NOVEDADES_MAX = 60
NOVEDADES_MIN = 4       # menos piezas que esto: la página no se publica
MESES_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MESES_ES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]

# carpeta de cada idioma y de su gemelo; cada vitrina enlaza a las demás
VITRINAS = {"new": ("en", "novedades"), "novedades": ("es", "new"),
            "editors-picks": ("en", "seleccion"), "seleccion": ("es", "editors-picks")}
NOMBRES = {"new": ("New Arrivals", "Novedades"), "editors-picks": ("Editor's Picks", "Selección de la casa")}


def precio(p):
    return (p.get("offer") or {}).get("price_usd", p["price_usd"])


def dinero(lang, v):
    return f"${v:,.2f}" if lang == "en" else f"{v:,.2f} $"


def fecha_corta(lang, iso):
    """2026-12-09 -> «Dec 9» / «9 dic». Si la fecha no es válida, devuelve vacío (no se inventa)."""
    try:
        y, m, d = (int(x) for x in iso[:10].split("-"))
        return f"{MESES_EN[m - 1]} {d}" if lang == "en" else f"{d} {MESES_ES[m - 1]}"
    except Exception:
        return ""


def sin_repetir(lista):
    """Un diseño en varios colores sale una sola vez (el primero de la lista)."""
    seen, out = set(), []
    for p in lista:
        k = p.get("cg") or p["id"]
        if k not in seen:
            seen.add(k)
            out.append(p)
    return out


def tarjetas(fe, lang, site, items, extra=None):
    """Tarjetas de producto iguales a las de las demás páginas; extra(p) añade una línea pequeña (p. ej. la fecha de alta)."""
    out = []
    for p in items:
        nm = p.get(f"name_{lang}") or p.get("name_en", "")
        img = fe.absolute(site, p["display_images"][0])
        linea = extra(p) if extra else ""
        linea = f'<div class="muted" style="font-size:11px;letter-spacing:.12em;text-transform:uppercase">{fe.esc(linea)}</div>' if linea else ""
        out.append(f'<a class="card" href="/p/{fe.esc(p["id"])}/"><div class="img"><img src="{fe.esc(img)}" alt="{fe.esc(nm)}" loading="lazy" decoding="async"></div>'
                   f'<div class="info"><div class="name">{fe.esc(nm)}</div>{linea}<div class="price">{dinero(lang, precio(p))}</div></div></a>')
    return "".join(out)


def vitrina_pagina(fe, lang, clave, site, titulo, desc, intro, secciones, nota=""):
    """Página de vitrina: secciones = [(subtítulo o '', [piezas], extra)]. Enlaza a las otras vitrinas y a la tienda."""
    L = fe.LANDING_TXT[lang]
    folder = clave if VITRINAS[clave][0] == lang else VITRINAS[clave][1]
    otra = VITRINAS[folder][1]
    canon, alt = f"{site}/{folder}/", f"{site}/{otra}/"
    partes = []
    todas = []
    for sub, items, extra in secciones:
        todas += items
        h = f'<section class="lp-head" style="padding:10px 20px 0"><p class="eyebrow">{fe.esc(sub)}</p></section>' if sub else ""
        partes.append(f'{h}<section><div class="grid lp-grid">{tarjetas(fe, lang, site, items, extra)}</div></section>')
    enlaces = "".join(f'<a href="/{f}/">{fe.esc(NOMBRES[k][0 if lang == "en" else 1])}</a>'
                      for k, f in (("new", "new" if lang == "en" else "novedades"), ("editors-picks", "editors-picks" if lang == "en" else "seleccion"))
                      if f != folder)
    shop = "/shop/" if lang == "en" else "/tienda/"
    n = len({p["id"] for p in todas})
    body = (f'<section class="lp-head"><p class="eyebrow">DAZMOND &amp; Co.</p><h1>{fe.esc(titulo)}</h1>'
            f'<div class="lp-trust"><span>{L["made"]}</span><span>{L["ship"]}</span><span>{L["usd"]}</span></div>'
            f'<p class="muted lp-text">{intro} {n} {L["pieces"]}.</p>' + (f'<p class="muted lp-text">{nota}</p>' if nota else "") + '</section>'
            + "".join(partes) +
            f'<div class="lp-more"><a class="btn" href="{shop}">{L["all"]}</a></div><div class="lp-links">{enlaces}</div>')
    ld = {"@context": "https://schema.org", "@type": "CollectionPage", "name": titulo, "url": canon, "inLanguage": lang,
          "mainEntity": {"@type": "ItemList", "numberOfItems": n, "itemListElement": [
              {"@type": "ListItem", "position": i + 1, "url": f"{site}/p/{p['id']}/"} for i, p in enumerate(todas[:50])]}}
    return fe.landing_shell(lang, fe.titulo_seo(f"{titulo} | DAZMOND & Co.", f"{titulo} | DAZMOND"), desc, canon, alt, body, ld)


def escribir_vitrina(fe, clave_en, site, paginas):
    """Escribe las dos páginas (en y es) de una vitrina. paginas = {'en': html, 'es': html}. Devuelve las URL."""
    urls = []
    for lang in ("en", "es"):
        folder = clave_en if lang == "en" else VITRINAS[clave_en][1]
        d = os.path.join(ROOT, folder)
        shutil.rmtree(d, ignore_errors=True)  # se rehace entera: lo que ya no vale desaparece solo
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(paginas[lang])
        urls.append(f"{site}/{folder}/")
    return urls


def retirar(clave_en):
    for folder in (clave_en, VITRINAS[clave_en][1]):
        shutil.rmtree(os.path.join(ROOT, folder), ignore_errors=True)


def piezas_novedades(show):
    """Piezas con fecha de alta real, de la más nueva a la más antigua (a igual fecha, por rank), sin repetir diseño."""
    con_fecha = [p for p in show if str(p.get("created") or "")[:4].isdigit() and fecha_corta("en", p["created"])]
    con_fecha.sort(key=lambda p: (p.get("rank") or 10 ** 6, p["id"]))
    con_fecha.sort(key=lambda p: p["created"][:10], reverse=True)
    return sin_repetir(con_fecha)[:NOVEDADES_MAX]


def write_novedades(show, site):
    """Escribe /new/ y /novedades/ y data/novedades.json. Devuelve las URL para el mapa del sitio."""
    import feeds_and_pages as fe
    items = piezas_novedades(show)
    retirar("new")
    urls = []
    if len(items) >= NOVEDADES_MIN:
        lo, hi = min(precio(p) for p in items), max(precio(p) for p in items)
        mas_nueva, mas_vieja = items[0]["created"][:10], items[-1]["created"][:10]
        pag = {}
        for lang in ("en", "es"):
            extra = lambda p, lang=lang: (("Added " if lang == "en" else "Nuevo · ") + fecha_corta(lang, p["created"]))
            if lang == "en":
                titulo, intro = "New Arrivals", "The newest original DAZMOND & Co. designs, newest first, by the date each one joined the shop."
                desc = f"New arrivals at DAZMOND & Co.: the {len(items)} newest original designs, made to order. Free tracked shipping to the US, prices in USD from ${lo:,.2f}."
            else:
                titulo, intro = "Novedades", "Los diseños originales más nuevos de DAZMOND & Co., de más nuevo a más antiguo, según el día en que entró cada uno en la tienda."
                desc = f"Novedades de DAZMOND & Co.: los {len(items)} diseños originales más nuevos, hechos por encargo. Envío gratis con seguimiento a EE. UU., precios en USD desde {lo:,.2f} $."
            pag[lang] = vitrina_pagina(fe, lang, "new" if lang == "en" else "novedades", site, titulo, desc, intro, [("", items, extra)])
        urls = escribir_vitrina(fe, "new", site, pag)
    save_json("novedades.json", {"fecha": TODAY, "publicada": bool(urls), "piezas": len(items) if urls else 0,
                                 "maximo": NOVEDADES_MAX, "mas_nueva": items[0]["created"][:10] if items else "",
                                 "mas_antigua": items[-1]["created"][:10] if items else "",
                                 "url_en": "/new/" if urls else "", "url_es": "/novedades/" if urls else "",
                                 "ids": [p["id"] for p in items] if urls else []})
    return urls


def main():
    import feeds_and_pages as fe
    cfg = load_json("config.json", {})
    site = "https://" + (cfg.get("domain") or "dazmond.com").replace("https://", "").strip("/")
    show = fe.visible(load_json("products.json", {"products": []}).get("products", []))
    urls = write_novedades(show, site)
    print(f"[novedades] {len(urls)} páginas de novedades ({TODAY})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
