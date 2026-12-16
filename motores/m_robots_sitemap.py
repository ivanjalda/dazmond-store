# -*- coding: utf-8 -*-
"""DAZMOND & Co. · robots.txt presente y con el sitemap indicado (motor robots_sitemap, generado por la fábrica el 2026-12-16; solo este negocio)."""
import re
import json
import os
from base import motor, titulo_de, meta_desc
import util_fab as U
import perfil


@motor(id="robots_sitemap", rol="Cumplimiento y Transparencia", desc="robots.txt presente y con el sitemap indicado", fuente="robots.txt", freq="semanal")
def robots_sitemap(ctx):
    robots = ctx.leer("robots.txt", "")
    if not robots.strip():
        return U.resultado("aviso", "No hay robots.txt", ["Crear robots.txt con la línea 'Sitemap:' hacia tu sitemap.xml"])
    if "sitemap" not in robots.lower():
        return U.resultado("aviso", "robots.txt no indica el sitemap", ["Añadir 'Sitemap: .../sitemap.xml' a robots.txt"])
    return U.resultado("ok", "robots.txt presente y con el sitemap indicado")
