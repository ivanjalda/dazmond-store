# -*- coding: utf-8 -*-
"""DAZMOND & Co. · Enlaces que usan http:// en vez de https:// (motor enlaces_externos_https, generado por la fábrica el 2026-12-16; solo este negocio)."""
import re
import json
import os
from base import motor, titulo_de, meta_desc
import util_fab as U
import perfil


@motor(id="enlaces_externos_https", rol="Ingeniería Web", desc="Enlaces que usan http:// en vez de https://", fuente="HTML del sitio", freq="semanal")
def enlaces_externos_https(ctx):
    malos = []
    for rel, h in U.publicas(ctx).items():
        for href in U.enlaces(h):
            if href.strip().startswith("http://"):
                malos.append("%s -> %s" % (rel, href))
    if malos:
        return U.resultado("aviso", "%d enlaces usan http:// inseguro" % len(malos),
                           ["Cambiar esos enlaces a https://"], malos, n=len(malos))
    return U.resultado("ok", "Ningún enlace usa http:// inseguro")
