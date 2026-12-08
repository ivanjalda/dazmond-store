#!/usr/bin/env python3
"""
DAZMOND — Enlaces rotos (cada hora, justo después de crear las páginas).

Recorre las páginas generadas (portada, p/, shop/, tienda/, policies/, contact/, about/) y comprueba que
cada enlace interno, imagen local, hoja de estilos y programa existe en el repositorio.
Lo que no hace ya el médico ni el vigilante (ellos miran fotos externas y la web en vivo).

ARREGLA solo lo seguro: quita del sitemap.xml las direcciones de páginas que no existen.
El resto lo cuenta y lo deja apuntado en data/enlaces_rotos.json (histórico de 30 días).
Telegram: solo si hay más enlaces rotos que en la medida anterior, o si el motor falla.
"""

import os
import re
import sys
import traceback
from html.parser import HTMLParser
from urllib.parse import unquote, urlsplit

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import ROOT, notify  # noqa: E402
from motores_util import guardar, paginas_html, sitio  # noqa: E402

ATRIBUTOS = {"a": "href", "img": "src", "script": "src", "source": "src", "iframe": "src", "link": "href"}
_cache = {}


class Enlaces(HTMLParser):
    def __init__(self):
        super().__init__()
        self.items = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ATRIBUTOS and a.get(ATRIBUTOS[tag]):
            if tag == "link" and "canonical" in (a.get("rel") or ""):
                return
            if tag == "link" and "alternate" in (a.get("rel") or "") and "hreflang" in a:
                return
            self.items.append((tag, a[ATRIBUTOS[tag]].strip()))


def existe(ruta):
    if ruta not in _cache:
        _cache[ruta] = os.path.isfile(ruta) or os.path.isfile(os.path.join(ruta, "index.html"))
    return _cache[ruta]


def destino_local(pagina, url, dominio):
    """Ruta local a la que apunta el enlace, o None si no es interno / no hay nada que comprobar."""
    if not url or url.startswith(("#", "mailto:", "tel:", "javascript:", "data:", "sms:", "blob:")):
        return None
    if url.startswith("//"):
        return None
    sp = urlsplit(url)
    if sp.scheme in ("http", "https"):
        if sp.netloc.lower().removeprefix("www.") != dominio:
            return None
        ruta = sp.path or "/"
    elif sp.scheme:
        return None
    else:
        ruta = sp.path
    ruta = unquote(ruta)
    if not ruta:
        return None
    if ruta.startswith("/"):
        return os.path.join(ROOT, ruta.lstrip("/"))
    return os.path.normpath(os.path.join(os.path.dirname(pagina), ruta))


def revisar():
    dominio = sitio().replace("https://", "")
    rotos, total, paginas = {}, 0, paginas_html()
    for pag in paginas:
        p = Enlaces()
        try:
            p.feed(open(pag, encoding="utf-8").read())
        except Exception:
            continue
        for tag, url in p.items:
            dest = destino_local(pag, url, dominio)
            if dest is None:
                continue
            total += 1
            if not existe(dest):
                clave = os.path.relpath(dest, ROOT)
                r = rotos.setdefault(clave, {"tipo": tag, "paginas": 0, "ejemplo": os.path.relpath(pag, ROOT)})
                r["paginas"] += 1
    return paginas, total, rotos


def arreglar_sitemap(dominio_url):
    """Quita del sitemap las páginas que no existen. Devuelve cuántas quitó."""
    ruta = os.path.join(ROOT, "sitemap.xml")
    if not os.path.exists(ruta):
        return 0, 0
    xml = open(ruta, encoding="utf-8").read()
    bloques = re.findall(r"<url>.*?</url>", xml, re.S)
    fuera = []
    for b in bloques:
        m = re.search(r"<loc>(.*?)</loc>", b)
        if not m:
            continue
        loc = m.group(1).strip()
        if loc.startswith(dominio_url):
            dest = os.path.join(ROOT, unquote(urlsplit(loc).path).lstrip("/"))
            if not existe(dest):
                fuera.append(b)
    if fuera and len(fuera) < len(bloques) * 0.5:  # si faltara más de la mitad, algo grave pasa: no se toca
        for b in fuera:
            xml = xml.replace(b + "\n", "").replace(b, "")
        open(ruta, "w", encoding="utf-8").write(xml)
        return len(fuera), len(bloques)
    return 0, len(bloques)


def main():
    paginas, total, rotos = revisar()
    quitadas, en_sitemap = arreglar_sitemap(sitio())
    n_rotos = sum(r["paginas"] for r in rotos.values())
    metricas = {"paginas_revisadas": len(paginas), "enlaces_locales": total, "enlaces_rotos": n_rotos,
                "destinos_rotos": len(rotos), "sitemap_quitadas": quitadas, "sitemap_total": en_sitemap}
    top = dict(sorted(rotos.items(), key=lambda kv: -kv[1]["paginas"])[:25])
    previo = guardar("enlaces_rotos", metricas, {"destinos_rotos": top})
    print(f"[enlaces] {len(paginas)} páginas · {total} enlaces locales · {n_rotos} rotos ({len(rotos)} destinos) · "
          f"{quitadas} quitadas del sitemap")
    for k, v in list(top.items())[:10]:
        print(f"   roto: {k} ({v['tipo']}, {v['paginas']} pág., p. ej. {v['ejemplo']})")
    if previo is not None and n_rotos > previo.get("enlaces_rotos", 0):
        notify(f"🔗 Enlaces rotos en la web: {n_rotos} (antes {previo.get('enlaces_rotos', 0)}). "
               f"Primero: {next(iter(top), '')}. Quedan apuntados en data/enlaces_rotos.json.")
    elif quitadas:
        print(f"[enlaces] {quitadas} direcciones sin página quitadas del sitemap")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        notify("🔗 El revisor de enlaces tuvo un fallo:\n" + traceback.format_exc()[-500:])
        sys.exit(0)
