# -*- coding: utf-8 -*-
"""DAZMOND & Co. · Feeds RSS/Atom con XML válido (motor feed_valido, generado por la fábrica el 2026-12-16; solo este negocio)."""
import re
import json
import os
from base import motor, titulo_de, meta_desc
import util_fab as U
import perfil


@motor(id="feed_valido", rol="Analista de Datos", desc="Feeds RSS/Atom con XML válido", fuente="feeds RSS/XML", freq="semanal")
def feed_valido(ctx):
    import xml.etree.ElementTree as ET
    import glob as _g
    feeds = []
    for f in _g.glob(os.path.join(U.ROOT, "*.xml")) + _g.glob(os.path.join(U.ROOT, "feeds", "*.xml")):
        b = os.path.basename(f).lower()
        if "feed" in b or "rss" in b:
            feeds.append(os.path.relpath(f, U.ROOT).replace(os.sep, "/"))
    if not feeds:
        return U.resultado("ok", "Este sitio no publica feed RSS")
    malos, total = [], 0
    for rel in feeds:
        try:
            raiz = ET.fromstring(ctx.leer(rel, ""))
            total += len([e for e in raiz.iter() if e.tag.rsplit("}", 1)[-1].lower() in ("item", "entry")])
        except Exception as e:  # noqa: BLE001
            malos.append("%s (%s)" % (rel, str(e)[:40]))
    if malos:
        return U.resultado("aviso", "%d feeds con XML inválido" % len(malos), ["Corregir el XML del feed"], malos)
    return U.resultado("ok", "%d feed(s) válidos con %d entradas" % (len(feeds), total))
