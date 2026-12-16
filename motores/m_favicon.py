# -*- coding: utf-8 -*-
"""DAZMOND & Co. · Favicon declarado en todas las páginas (motor favicon, generado por la fábrica el 2026-12-16; solo este negocio)."""
import re
import json
import os
from base import motor, titulo_de, meta_desc
import util_fab as U
import perfil


@motor(id="favicon", rol="Ingeniería Web", desc="Favicon declarado en todas las páginas", fuente="HTML del sitio", freq="mensual")
def favicon(ctx):
    malos = [rel for rel, h in U.publicas(ctx).items() if not re.search(r'(?i)<link[^>]+rel=["\'][^"\']*icon', h or "")]
    if malos:
        return U.resultado("aviso", "%d páginas sin favicon declarado" % len(malos),
                           ["Añadir <link rel=icon> en la cabecera"], malos, n=len(malos))
    return U.resultado("ok", "Favicon declarado en todas las páginas")
