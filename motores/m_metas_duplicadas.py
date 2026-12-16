# -*- coding: utf-8 -*-
"""DAZMOND & Co. · Meta descripciones repetidas en varias páginas (motor metas_duplicadas, generado por la fábrica el 2026-12-16; solo este negocio)."""
import re
import json
import os
from base import motor, titulo_de, meta_desc
import util_fab as U
import perfil


@motor(id="metas_duplicadas", rol="Jefa de SEO", desc="Meta descripciones repetidas en varias páginas", fuente="HTML del sitio", freq="semanal")
def metas_duplicadas(ctx):
    vistos = {}
    for rel, h in U.publicas(ctx).items():
        m = meta_desc(h).strip().lower()
        if m:
            vistos.setdefault(m, []).append(rel)
    dup = {t: v for t, v in vistos.items() if len(v) > 1}
    if dup:
        muestra = ["%s: %s" % (t[:40], ", ".join(v)) for t, v in list(dup.items())]
        return U.resultado("aviso", "%d meta descripciones repetidas" % len(dup), ["Dar una meta descripción única a cada página"], muestra, n=len(dup))
    return U.resultado("ok", "Cada página tiene su meta descripción")
