# -*- coding: utf-8 -*-
"""DAZMOND & Co. · Atributo lang en <html> de todas las páginas (motor lang_html, generado por la fábrica el 2026-12-16; solo este negocio)."""
import re
import json
import os
from base import motor, titulo_de, meta_desc
import util_fab as U
import perfil


@motor(id="lang_html", rol="Cumplimiento y Transparencia", desc="Atributo lang en <html> de todas las páginas", fuente="HTML del sitio", freq="mensual")
def lang_html(ctx):
    malos = [rel for rel, h in U.publicas(ctx).items() if not re.search(r"(?is)<html[^>]+\blang=", h or "")]
    if malos:
        return U.resultado("aviso", "%d páginas sin atributo lang en <html>" % len(malos),
                           ["Añadir lang='es' o 'en' al <html> de cada página"], malos, n=len(malos))
    return U.resultado("ok", "Atributo lang presente en todas las páginas")
