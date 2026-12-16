# -*- coding: utf-8 -*-
"""DAZMOND & Co. · Archivos de datos con JSON válido (motor datos_validos, generado por la fábrica el 2026-12-16; solo este negocio)."""
import re
import json
import os
from base import motor, titulo_de, meta_desc
import util_fab as U
import perfil


@motor(id="datos_validos", rol="Analista de Datos", desc="Archivos de datos con JSON válido", fuente="data/*.json", freq="diaria")
def datos_validos(ctx):
    malos = []
    for rel in U.datos_json(ctx):
        txt = ctx.leer(rel, "")
        if not txt.strip():
            continue
        try:
            json.loads(txt)
        except Exception as e:  # noqa: BLE001
            malos.append("%s (%s)" % (rel, str(e)[:40]))
    if malos:
        return U.resultado("aviso", "%d archivos data/*.json con JSON inválido" % len(malos),
                           ["Revisar y corregir el formato de esos archivos"], malos, n=len(malos))
    return U.resultado("ok", "Todos los data/*.json son JSON válido")
