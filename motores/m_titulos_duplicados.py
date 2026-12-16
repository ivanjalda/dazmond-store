# -*- coding: utf-8 -*-
"""DAZMOND & Co. · Títulos repetidos en varias páginas (motor titulos_duplicados, generado por la fábrica el 2026-12-16; solo este negocio)."""
import re
import json
import os
from base import motor, titulo_de, meta_desc
import util_fab as U
import perfil


@motor(id="titulos_duplicados", rol="Jefa de SEO", desc="Títulos repetidos en varias páginas", fuente="HTML del sitio", freq="semanal")
def titulos_duplicados(ctx):
    vistos = {}
    for rel, h in U.publicas(ctx).items():
        t = titulo_de(h).strip().lower()
        if t:
            vistos.setdefault(t, []).append(rel)
    dup = {t: v for t, v in vistos.items() if len(v) > 1}
    if dup:
        muestra = ["%s: %s" % (t[:40], ", ".join(v)) for t, v in list(dup.items())]
        return U.resultado("aviso", "%d títulos repetidos" % len(dup), ["Dar a cada página un <title> único"], muestra, n=len(dup))
    return U.resultado("ok", "Cada página tiene un título único")
