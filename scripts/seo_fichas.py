#!/usr/bin/env python3
"""
DAZMOND — SEO de fichas y páginas de búsqueda (diario).

Revisa las fichas /p/ y las páginas /shop/ y /tienda/:
  título (≤ 65 letras), descripción (70-160), un solo h1, fotos con texto alternativo, canonical correcto,
  hreflang (páginas de búsqueda), datos estructurados Product/Offer (precio y moneda igual que data/index.json),
  y títulos o descripciones repetidos entre páginas.

NO cambia nada por su cuenta: lo sistemático se arregla en el generador (feeds_and_pages.py), que es quien
escribe las páginas. Nunca toca precios ni textos de venta.
Resultado: data/seo_fichas.json (histórico de 30 días). Telegram solo si hay más fallos que antes o si el motor falla.
"""

import json
import os
import re
import sys
import traceback
from collections import defaultdict
from html import unescape
from html.parser import HTMLParser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import ROOT, load_json, notify  # noqa: E402
from motores_util import guardar, sitio  # noqa: E402

TITULO_MAX, DESC_MIN, DESC_MAX = 65, 70, 160


class Pagina(HTMLParser):
    def __init__(self):
        super().__init__()
        self.title, self.desc, self.canon = "", "", ""
        self.h1, self.imgs, self.sin_alt, self.hreflang, self.ld = 0, 0, 0, [], []
        self._en_title, self._en_ld, self._buf = False, False, ""

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "title":
            self._en_title = True
        elif tag == "h1":
            self.h1 += 1
        elif tag == "meta" and a.get("name") == "description":
            self.desc = unescape(a.get("content") or "")
        elif tag == "link" and a.get("rel") == "canonical":
            self.canon = a.get("href") or ""
        elif tag == "link" and a.get("rel") == "alternate" and a.get("hreflang"):
            self.hreflang.append(a["hreflang"])
        elif tag == "img" and (a.get("src") or "").strip():
            self.imgs += 1
            if not (a.get("alt") or "").strip():
                self.sin_alt += 1
        elif tag == "script" and a.get("type") == "application/ld+json":
            self._en_ld, self._buf = True, ""

    def handle_endtag(self, tag):
        if tag == "title":
            self._en_title = False
        elif tag == "script" and self._en_ld:
            self._en_ld = False
            try:
                self.ld.append(json.loads(self._buf))
            except ValueError:
                self.ld.append(None)

    def handle_data(self, d):
        if self._en_title:
            self.title += d
        elif self._en_ld:
            self._buf += d


def leer(ruta):
    p = Pagina()
    p.feed(open(ruta, encoding="utf-8").read())
    p.title = unescape(p.title).strip()
    return p


def revisar_ficha(pid, ruta, site, precios):
    """Lista de fallos de una ficha /p/<id>/."""
    p, f = leer(ruta), []
    if not p.title:
        f.append("sin título")
    elif len(p.title) > TITULO_MAX:
        f.append(f"título largo ({len(p.title)})")
    if not DESC_MIN <= len(p.desc) <= DESC_MAX:
        f.append(f"descripción de {len(p.desc)} letras")
    if p.h1 != 1:
        f.append(f"{p.h1} h1")
    if p.sin_alt:
        f.append(f"{p.sin_alt} fotos sin alt")
    if p.canon != f"{site}/p/{pid}/":
        f.append("canonical incorrecto")
    prods = [x for x in p.ld if isinstance(x, dict) and x.get("@type") == "Product"]
    if not prods:
        f.append("sin datos Product")
    else:
        pr, of = prods[0], prods[0].get("offers") or {}
        for campo in ("name", "image", "description", "sku"):
            if not pr.get(campo):
                f.append(f"Product sin {campo}")
        try:
            precio = float(of.get("price"))
        except (TypeError, ValueError):
            precio = None
        if precio is None or precio <= 0:
            f.append("Offer sin precio válido")
        elif pid in precios and abs(precio - precios[pid]) > 0.005:
            f.append(f"precio de la ficha {precio} ≠ index.json {precios[pid]}")
        if of.get("priceCurrency") != "USD":
            f.append("moneda no es USD")
        if not str(of.get("availability", "")).startswith("https://schema.org/"):
            f.append("Offer sin disponibilidad")
    return p, f


def revisar_landing(ruta, canon_esperada):
    p, f = leer(ruta), []
    if not p.title or len(p.title) > TITULO_MAX:
        f.append(f"título de {len(p.title)} letras")
    if not DESC_MIN <= len(p.desc) <= DESC_MAX:
        f.append(f"descripción de {len(p.desc)} letras")
    if p.h1 != 1:
        f.append(f"{p.h1} h1")
    if p.sin_alt:
        f.append(f"{p.sin_alt} fotos sin alt")
    if p.canon != canon_esperada:
        f.append("canonical incorrecto")
    if not {"en", "es"} <= set(p.hreflang):
        f.append("hreflang incompleto")
    if any(x is None for x in p.ld):
        f.append("datos estructurados rotos")
    return p, f


def main():
    site = sitio()
    # precio que ve el cliente: el de oferta si hay campaña activa, si no el normal (igual que la ficha)
    precios = {x["id"]: float((x.get("offer") or {}).get("price_usd", x.get("price_usd")) or 0)
               for x in load_json("index.json", {"products": []}).get("products", [])}
    por_tipo, ejemplos = defaultdict(int), {}
    titulos, descs = defaultdict(list), defaultdict(list)
    n_pag, n_con_fallo = 0, 0

    def anota(ruta_rel, fallos):
        nonlocal n_con_fallo
        if fallos:
            n_con_fallo += 1
        for x in fallos:
            clave = re.sub(r"[\d.]+", "N", x)
            por_tipo[clave] += 1
            ejemplos.setdefault(clave, f"{ruta_rel}: {x}")

    d = os.path.join(ROOT, "p")
    for pid in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        ruta = os.path.join(d, pid, "index.html")
        if not os.path.isfile(ruta):
            continue
        n_pag += 1
        p, fallos = revisar_ficha(pid, ruta, site, precios)
        titulos[p.title].append(f"p/{pid}/")
        descs[p.desc].append(f"p/{pid}/")
        anota(f"p/{pid}/", fallos)
    n_fichas = n_pag

    for carpeta in ("shop", "tienda"):
        base = os.path.join(ROOT, carpeta)
        for raiz, _ds, fs in os.walk(base):
            if "index.html" not in fs:
                continue
            rel = os.path.relpath(raiz, ROOT).replace(os.sep, "/")
            canon = f"{site}/{rel}/" if rel != "." else f"{site}/"
            n_pag += 1
            p, fallos = revisar_landing(os.path.join(raiz, "index.html"), canon)
            titulos[p.title].append(rel + "/")
            descs[p.desc].append(rel + "/")
            anota(rel + "/", fallos)

    dup_t = {t: v for t, v in titulos.items() if t and len(v) > 1}
    dup_d = {t: v for t, v in descs.items() if t and len(v) > 1}
    paginas_dup_t = sum(len(v) for v in dup_t.values())
    paginas_dup_d = sum(len(v) for v in dup_d.values())
    if dup_t:
        por_tipo["títulos repetidos (páginas)"] = paginas_dup_t
        ejemplos["títulos repetidos (páginas)"] = next(iter(dup_t)) + " → " + ", ".join(next(iter(dup_t.values()))[:3])
    if dup_d:
        por_tipo["descripciones repetidas (páginas)"] = paginas_dup_d
        ejemplos["descripciones repetidas (páginas)"] = next(iter(dup_d))[:60] + " → " + ", ".join(next(iter(dup_d.values()))[:3])

    total_fallos = sum(por_tipo.values())
    metricas = {"paginas_revisadas": n_pag, "fichas": n_fichas, "paginas_con_fallo": n_con_fallo,
                "fallos_totales": total_fallos, "titulos_repetidos": paginas_dup_t, "descripciones_repetidas": paginas_dup_d}
    previo = guardar("seo_fichas", metricas, {"por_tipo": dict(por_tipo), "ejemplos": ejemplos})
    print(f"[seo] {n_pag} páginas ({n_fichas} fichas) · {n_con_fallo} con algún fallo · {total_fallos} fallos en total")
    for k, v in sorted(por_tipo.items(), key=lambda kv: -kv[1]):
        print(f"   {v:5}  {k}   p. ej. {ejemplos[k][:110]}")
    if previo is not None and total_fallos > previo.get("fallos_totales", 0) * 1.1 + 5:
        peor = max(por_tipo, key=por_tipo.get)
        notify(f"🔎 SEO de fichas: {total_fallos} fallos (antes {previo.get('fallos_totales', 0)}). "
               f"El más común: «{peor}» ({por_tipo[peor]}). Detalle en data/seo_fichas.json.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        notify("🔎 El revisor de SEO tuvo un fallo:\n" + traceback.format_exc()[-500:])
        sys.exit(0)
