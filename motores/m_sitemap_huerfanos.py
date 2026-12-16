# -*- coding: utf-8 -*-
"""DAZMOND & Co. · URLs del sitemap que ya no tienen página (motor sitemap_huerfanos, generado por la fábrica el 2026-12-16; solo este negocio)."""
import re
import json
import os
from base import motor, titulo_de, meta_desc
import util_fab as U
import perfil


@motor(id="sitemap_huerfanos", rol="Jefa de SEO", desc="URLs del sitemap que ya no tienen página", fuente="sitemap.xml", freq="semanal")
def sitemap_huerfanos(ctx):
    sm = ctx.leer("sitemap.xml", "")
    site = perfil.SITE.rstrip("/")
    muertos = []
    for u in re.findall(r"<loc>\s*(.*?)\s*</loc>", sm, re.I):
        u = u.strip()
        if not u.startswith(site):
            continue
        rel = u[len(site):].lstrip("/") or "index.html"
        if rel.endswith("/"):
            rel += "index.html"
        if not U.existe_repo(rel):
            muertos.append(u)
    if muertos:
        return U.resultado("aviso", "%d URLs del sitemap no tienen página" % len(muertos),
                           ["Quitar del sitemap las URLs que ya no existen"], muertos, n=len(muertos))
    return U.resultado("ok", "El sitemap no tiene URLs huérfanas")
