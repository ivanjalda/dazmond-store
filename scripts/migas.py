#!/usr/bin/env python3
"""
DAZMOND — Migas de pan (BreadcrumbList) para Google, y migas visibles y discretas en las fichas.

  · Ficha /p/<id>/:  Inicio › Sección (la más específica donde está la pieza) › Pieza. Datos BreadcrumbList en inglés
    y migas visibles bajo la cabecera (en el idioma que elija el cliente: inglés o español).
  · Páginas de /shop/, /collections/, /gifts/ y /faq/ (y sus gemelas en español): Inicio › portada de la sección › página
    (la portada: Inicio › portada). Solo datos para Google; la página no cambia a la vista.
Solo enlaza páginas que existen de verdad. Se llama desde feeds_and_pages.py justo después de escribir las páginas
(se rehace entero cada vuelta, sin acumular) y también se puede lanzar solo; en ese caso audita y deja
data/migas.json con histórico de 30 días (fichas y páginas con migas, JSON-LD mal formado, enlaces a páginas que no existen).
Uso:  python3 scripts/migas.py
"""

import json
import os
import re
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import ROOT, notify  # noqa: E402
from motores_util import guardar  # noqa: E402
from seo_util import PARES, contexto, esc, leer, titulo_h1  # noqa: E402

LD_A, LD_B = "<!--dz-migas-ld-->", "<!--/dz-migas-ld-->"
NAV_A, NAV_B = "<!--dz-migas-nav-->", "<!--/dz-migas-nav-->"
HOME = {"en": "Home", "es": "Inicio"}

ESTILO = ("<style>.dz-migas{padding:12px 20px 0;font-size:12px;letter-spacing:.03em;opacity:.8}"
          ".dz-migas ol{list-style:none;display:flex;flex-wrap:wrap;gap:2px 8px;margin:0;padding:0}"
          ".dz-migas li{overflow-wrap:anywhere;max-width:100%}.dz-migas li:not(:last-child):after{content:'\\203A';margin-left:8px;opacity:.6}"
          ".dz-migas a{text-decoration:none}.dz-migas a:hover{text-decoration:underline}"
          ".pdp-info .crumbs{display:none}html[lang=es] .dz-migas .dz-en{display:none}html:not([lang=es]) .dz-migas .dz-es{display:none}</style>")


def log(m):
    print(f"[migas] {m}", flush=True)


def lista(items):
    """BreadcrumbList de schema.org. items = [(nombre, dirección absoluta)]."""
    return {"@context": "https://schema.org", "@type": "BreadcrumbList",
            "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": n, "item": u} for i, (n, u) in enumerate(items)]}


def script_ld(items):
    return f'{LD_A}<script type="application/ld+json">{json.dumps(lista(items), ensure_ascii=False).replace("</", "<" + chr(92) + "/")}</script>{LD_B}\n'


def limpiar(h):
    h = re.sub(re.escape(LD_A) + ".*?" + re.escape(LD_B) + r"\n?", "", h, flags=re.S)
    return re.sub(re.escape(NAV_A) + ".*?" + re.escape(NAV_B) + r"\n?", "", h, flags=re.S)


def poner_ld(h, items):
    return h.replace("</head>", script_ld(items) + "</head>", 1) if "</head>" in h else h


# ---------------------------------------------------------------- fichas
def seccion_de(mapa, clave_pieza):
    """La sección más específica (par de páginas EN/ES que existen) donde está la pieza, o None."""
    cands = [(orden, par) for tipo, orden, par in mapa.get(clave_pieza, []) if tipo == "seccion"]
    return sorted(cands, key=lambda c: (c[0], c[1][0]))[0][1] if cands else None


def nav_ficha(p, par):
    li = [f'<li><a href="../../"><span class="dz-en">{HOME["en"]}</span><span class="dz-es">{HOME["es"]}</span></a></li>']
    if par:
        ue, te, us, ts = par
        li.append(f'<li><a class="dz-en" href="../..{esc(ue)}">{esc(te)}</a><a class="dz-es" href="../..{esc(us)}">{esc(ts)}</a></li>')
    ne, ns = p.get("name_en") or p.get("name_es") or p["id"], p.get("name_es") or p.get("name_en") or p["id"]
    li.append(f'<li aria-current="page"><span class="dz-en">{esc(ne)}</span><span class="dz-es">{esc(ns)}</span></li>')
    return f'{NAV_A}{ESTILO}<nav class="dz-migas" aria-label="Breadcrumb · Ruta de navegación"><ol>{"".join(li)}</ol></nav>{NAV_B}\n'


def inyectar_fichas(show, site):
    from enlazado_interno import construir_mapa
    mapa, clave = construir_mapa(show, site)
    n = 0
    for p in show:
        ruta = os.path.join(ROOT, "p", p["id"], "index.html")
        try:
            with open(ruta, encoding="utf-8") as f:
                h = f.read()
        except OSError:
            continue
        h = limpiar(h)
        par = seccion_de(mapa, clave[p["id"]])
        items = [(HOME["en"], f"{site}/")]
        if par:
            items.append((par[1], f"{site}{par[0]}"))
        items.append((p.get("name_en") or p.get("name_es") or p["id"], f"{site}/p/{p['id']}/"))
        h = poner_ld(h, items)
        if '<main id="app"' in h:
            h = h.replace('<main id="app"', nav_ficha(p, par) + '<main id="app"', 1)
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(h)
        n += 1
    return n


# ---------------------------------------------------------------- páginas de búsqueda
def paginas_de(carpeta):
    """[(ruta relativa como /shop/x/, es_portada)] de lo que hay escrito en esa carpeta."""
    base = os.path.join(ROOT, carpeta)
    out = []
    if os.path.isfile(os.path.join(base, "index.html")):
        out.append((f"/{carpeta}/", True))
    if os.path.isdir(base):
        for d in sorted(os.listdir(base)):
            if os.path.isfile(os.path.join(base, d, "index.html")):
                out.append((f"/{carpeta}/{d}/", False))
    return out


def inyectar_paginas(site):
    n = 0
    for pareja in PARES:
        for carpeta in pareja:
            portada = leer(f"/{carpeta}/")
            for ruta, es_portada in paginas_de(carpeta):
                h = leer(ruta)
                lang = (re.search(r'<html lang="(\w+)"', h) or [None, "en"])[1]
                lang = "es" if lang == "es" else "en"
                nombre = titulo_h1(h)
                if not nombre:
                    continue
                items = [(HOME[lang], f"{site}/")]
                if not es_portada and portada and titulo_h1(portada):
                    items.append((titulo_h1(portada), f"{site}/{carpeta}/"))
                items.append((nombre, f"{site}{ruta}"))
                h = poner_ld(limpiar(h), items)
                with open(os.path.join(ROOT, ruta.strip("/"), "index.html"), "w", encoding="utf-8") as f:
                    f.write(h)
                n += 1
    return n


def inyectar(show, site):
    """Devuelve (fichas con migas, páginas con migas)."""
    return inyectar_fichas(show, site), inyectar_paginas(site)


# ---------------------------------------------------------------- auditoría (solo lee)
def auditar(site):
    fichas = paginas = malos = rotos = 0
    carpetas = [("p", None)] + [(c, None) for par in PARES for c in par]
    for carpeta, _ in carpetas:
        base = os.path.join(ROOT, carpeta)
        for dirpath, _d, files in os.walk(base):
            if "index.html" not in files:
                continue
            with open(os.path.join(dirpath, "index.html"), encoding="utf-8") as f:
                h = f.read()
            m = re.search(re.escape(LD_A) + r'<script type="application/ld\+json">(.*?)</script>' + re.escape(LD_B), h, re.S)
            if not m:
                continue
            try:
                d = json.loads(m.group(1))
                assert d["@type"] == "BreadcrumbList" and d["itemListElement"]
                assert [e["position"] for e in d["itemListElement"]] == list(range(1, len(d["itemListElement"]) + 1))
                for e in d["itemListElement"]:
                    rel = e["item"].replace(site, "").strip("/")
                    if rel and not os.path.isfile(os.path.join(ROOT, rel, "index.html")):
                        rotos += 1
            except Exception:
                malos += 1
            if carpeta == "p":
                fichas += 1
            else:
                paginas += 1
    return {"fichas_con_migas": fichas, "paginas_con_migas": paginas, "json_mal_formado": malos, "enlaces_a_paginas_inexistentes": rotos}


def main():
    show, site, _fe = contexto()
    nf, npg = inyectar(show, site)
    m = auditar(site)
    guardar("migas", m)
    log(f"{nf} fichas y {npg} páginas con migas; {m['json_mal_formado']} mal formadas, {m['enlaces_a_paginas_inexistentes']} enlaces a páginas inexistentes")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        notify("🍞 Migas de pan: el motor ha fallado esta vez; las páginas siguen como estaban. Lo reintento en la próxima vuelta.")
        sys.exit(0)
