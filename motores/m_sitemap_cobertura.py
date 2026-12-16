# -*- coding: utf-8 -*-
"""DAZMOND & Co. · Páginas públicas que faltan en el sitemap (motor sitemap_cobertura, generado por la fábrica el 2026-12-16; solo este negocio)."""
import re
import json
import os
from base import motor, titulo_de, meta_desc
import util_fab as U
import perfil


@motor(id="sitemap_cobertura", rol="Jefa de SEO", desc="Páginas públicas que faltan en el sitemap", fuente="sitemap.xml", freq="semanal")
def sitemap_cobertura(ctx):
    sm = ctx.leer("sitemap.xml", "")
    urls = {u.strip().rstrip("/") for u in re.findall(r"<loc>\s*(.*?)\s*</loc>", sm, re.I)}
    if not urls:
        return U.resultado("ok", "Sin sitemap.xml que comparar todavía")
    fuera = [rel for rel in sorted(U.publicas(ctx)) if ctx.url_de(rel).rstrip("/") not in urls]
    if fuera:
        return U.resultado("aviso", "%d páginas públicas no están en el sitemap" % len(fuera),
                           ["Añadir al sitemap.xml las páginas que faltan"], fuera, n=len(fuera))
    return U.resultado("ok", "Todas las páginas públicas están en el sitemap")
