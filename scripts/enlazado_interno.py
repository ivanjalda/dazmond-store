#!/usr/bin/env python3
"""
DAZMOND — Enlazado interno: cada ficha /p/ enlaza a las colecciones donde está la pieza.

Para que Google (y el cliente) lleguen a las páginas de /shop/, /collections/ y /gifts/ desde cada ficha,
el generador feeds_and_pages.py llama a inyectar() al final de cada vuelta: añade bajo la ficha un bloque
discreto «More from this collection · Más de esta colección» con 2-4 enlaces a páginas REALES (se comprueba
que el archivo existe) donde está esa pieza: su sección (/shop/ y /tienda/), una colección de
data/colecciones.json y una guía de regalo de data/guias_regalo.json (si hay temporada activa).
El bloque va FUERA de <main id="app"> (app.js sustituye ese contenido al cargar) y se rehace entero en cada
vuelta (la ficha se escribe de cero, así que no se acumula nada).

Además main() AUDITA (solo lee) y deja data/enlazado_interno.json con histórico de 30 días:
fichas con bloque, enlaces por ficha y fichas sin ningún enlace. Telegram solo si el motor falla.
Uso:  python3 scripts/enlazado_interno.py
"""

import html
import os
import re
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import ROOT, load_json, notify  # noqa: E402
from motores_util import guardar  # noqa: E402

MARCA = "<!--dz-enlazado-->"
FIN = "<!--/dz-enlazado-->"
MAX_ENLACES = 4
_h1 = {}


def log(m):
    print(f"[enlazado] {m}", flush=True)


def _titulo(ruta_rel):
    """Título (h1) de una página ya generada; None si la página no existe o no tiene h1."""
    if ruta_rel not in _h1:
        t = None
        try:
            with open(os.path.join(ROOT, ruta_rel.strip("/"), "index.html"), encoding="utf-8") as f:
                m = re.search(r"<h1[^>]*>(.*?)</h1>", f.read(), re.S)
            t = html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip() if m else None
        except OSError:
            pass
        _h1[ruta_rel] = t or None
    return _h1[ruta_rel]


def _par(url_en, url_es):
    """(url_en, título_en, url_es, título_es) solo si LAS DOS páginas existen y tienen título."""
    te, ts = _titulo(url_en), _titulo(url_es)
    return (url_en, te, url_es, ts) if te and ts else None


def construir_mapa(show, site):
    """pieza (su grupo de colores o su código) → lista de enlaces candidatos [(tipo, orden, par)]."""
    import feeds_and_pages as fe
    clave = {p["id"]: (p.get("cg") or p["id"]) for p in show}
    mapa = {}

    def anotar(k, tipo, orden, par):
        if par:
            mapa.setdefault(k, []).append((tipo, orden, par))

    # 1) secciones: /shop/<slug>/ y /tienda/<slug>/ (las mismas que escribe write_landings)
    for s in fe.landing_sections(load_json("catalog.json", {"menus": []})):
        items = fe.landing_products(s, show)
        if len(items) < fe.LANDING_MIN:
            continue
        par = _par(f"/shop/{s['slug_en']}/", f"/tienda/{s['slug_es']}/")
        # más específica = clave más larga (calzado-mujer/zapatillas-mujer antes que calzado-mujer)
        for k in {clave[p["id"]] for p in show if any(c == s["key"] or c.startswith(s["key"] + "/") for c in p.get("categories", []))}:
            anotar(k, "seccion", -len(s["key"]), par)
    # 2) colecciones por color, estilo y ocasión
    for c in load_json("colecciones.json", {}).get("colecciones", []):
        par = _par(c.get("url_en", ""), c.get("url_es", ""))
        for pid in c.get("ids", []):
            if pid in clave:
                anotar(clave[pid], "coleccion", c.get("piezas", 999), par)
    # 3) guías de regalo de la temporada activa (ids guardados por guias_regalo.py)
    for g in load_json("guias_regalo.json", {}).get("guias", []):
        par = _par(g.get("url_en", ""), g.get("url_es", ""))
        for pid in g.get("ids", []):
            if pid in clave:
                anotar(clave[pid], "guia", g.get("piezas", 999), par)
    return mapa, clave


def elegir(candidatos):
    """2-4 enlaces distintos: primero la sección más específica, una colección y una guía; luego, lo que sobre."""
    vistos, out = set(), []
    por_tipo = {}
    for tipo, orden, par in sorted(candidatos, key=lambda c: (c[1], c[2][0])):
        por_tipo.setdefault(tipo, []).append(par)
    ronda = [("seccion", 0), ("coleccion", 0), ("guia", 0), ("seccion", 1), ("coleccion", 1), ("seccion", 2)]
    for tipo, i in ronda:
        lst = por_tipo.get(tipo, [])
        if i < len(lst) and lst[i][0] not in vistos and len(out) < MAX_ENLACES:
            vistos.add(lst[i][0])
            out.append((tipo, lst[i]))
    return out


ETIQUETA = {"seccion": ("Shop", "Tienda"), "coleccion": ("Collection", "Colección"), "guia": ("Gift guide", "Guía de regalos")}


def bloque(enlaces):
    """HTML del bloque (los enlaces son relativos como el resto de la ficha: ../../shop/…)."""
    esc = lambda s: html.escape(s, quote=True)  # noqa: E731
    li = "".join(
        f'<li><span class="dz-et">{ETIQUETA[t][0]}</span> <a href="../..{ue}">{esc(te)}</a>'
        f' <span lang="es" class="dz-es">· <a href="../..{us}" hreflang="es">{esc(ts)}</a></span></li>'
        for t, (ue, te, us, ts) in enlaces)
    estilo = ("<style>.dz-mas{padding-top:0;padding-bottom:32px}.dz-mas h2{font-size:15px;font-weight:500;letter-spacing:.04em;margin:0 0 10px}"
              ".dz-mas ul{list-style:none;margin:0;padding:0;display:flex;flex-wrap:wrap;gap:8px 22px}"
              ".dz-mas li{font-size:13px;overflow-wrap:anywhere;max-width:100%}.dz-mas .dz-et{opacity:.55;margin-right:4px}"
              ".dz-mas a{text-decoration:underline;text-underline-offset:3px}</style>")
    return (f'{MARCA}{estilo}<section class="section dz-mas" aria-label="More from this collection · Más de esta colección">'
            f'<h2>More from this collection <span lang="es">· Más de esta colección</span></h2><ul>{li}</ul></section>{FIN}\n')


def inyectar(show, site):
    """Añade el bloque a cada ficha ya escrita. Devuelve (con_bloque, total, enlaces_totales)."""
    mapa, clave = construir_mapa(show, site)
    con = total = enlaces_tot = 0
    for p in show:
        ruta = os.path.join(ROOT, "p", p["id"], "index.html")
        try:
            with open(ruta, encoding="utf-8") as f:
                h = f.read()
        except OSError:
            continue
        total += 1
        h = re.sub(re.escape(MARCA) + ".*?" + re.escape(FIN) + r"\n?", "", h, flags=re.S)  # por si la ficha no se rehízo
        enl = elegir(mapa.get(clave[p["id"]], []))
        if enl and '<section class="subscribe"' in h:
            h = h.replace('<section class="subscribe"', bloque(enl) + '<section class="subscribe"', 1)
            con += 1
            enlaces_tot += len(enl)
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(h)
    return con, total, enlaces_tot


def auditar():
    """Cuenta enlaces de los bloques ya escritos y comprueba que cada destino existe."""
    carpeta = os.path.join(ROOT, "p")
    fichas = con = enlaces = rotos = 0
    reparto = {}
    if os.path.isdir(carpeta):
        for pid in sorted(os.listdir(carpeta)):
            ruta = os.path.join(carpeta, pid, "index.html")
            if not os.path.isfile(ruta):
                continue
            fichas += 1
            with open(ruta, encoding="utf-8") as f:
                m = re.search(re.escape(MARCA) + "(.*?)" + re.escape(FIN), f.read(), re.S)
            if not m:
                continue
            con += 1
            hrefs = re.findall(r'<li><span class="dz-et">[^<]*</span> <a href="\.\./\.\.([^"]+)"', m.group(1))
            reparto[len(hrefs)] = reparto.get(len(hrefs), 0) + 1
            enlaces += len(hrefs)
            for h in re.findall(r'href="\.\./\.\.([^"]+)"', m.group(1)):
                if not os.path.isfile(os.path.join(ROOT, h.strip("/"), "index.html")):
                    rotos += 1
    metricas = {"fichas": fichas, "con_bloque": con, "sin_bloque": fichas - con, "enlaces": enlaces,
                "enlaces_rotos": rotos, "media_enlaces": round(enlaces / con, 2) if con else 0.0}
    return metricas, {"fichas_por_numero_de_enlaces": {str(k): v for k, v in sorted(reparto.items())}}


def main():
    metricas, detalle = auditar()
    guardar("enlazado_interno", metricas, detalle)
    log(f"{metricas['con_bloque']}/{metricas['fichas']} fichas con bloque, {metricas['media_enlaces']} enlaces de media, "
        f"{metricas['enlaces_rotos']} rotos")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        notify("🔗 Enlazado interno: el motor ha fallado esta vez; las fichas siguen igual. Lo reintento en la próxima vuelta.")
        sys.exit(0)
