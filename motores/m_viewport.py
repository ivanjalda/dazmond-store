# -*- coding: utf-8 -*-
"""DAZMOND & Co. · Meta viewport para móvil en todas las páginas (motor viewport, generado por la fábrica el 2026-12-16; solo este negocio)."""
import re
import json
import os
from base import motor, titulo_de, meta_desc
import util_fab as U
import perfil


@motor(id="viewport", rol="Ingeniería Web", desc="Meta viewport para móvil en todas las páginas", fuente="HTML del sitio", freq="mensual")
def viewport(ctx):
    malos = [rel for rel, h in U.publicas(ctx).items() if not re.search(r'(?i)name=["\']viewport', h or "")]
    if malos:
        return U.resultado("aviso", "%d páginas sin meta viewport" % len(malos),
                           ["Añadir <meta name=viewport content='width=device-width, initial-scale=1'>"], malos, n=len(malos))
    return U.resultado("ok", "Meta viewport presente en todas las páginas")
