# -*- coding: utf-8 -*-
"""DAZMOND & Co. · Enlaces internos rotos en la sección guia-de-estilo (motor enlaces_rotos_guia_de_estilo, generado por la fábrica el 2026-12-17; solo este negocio)."""
import re
import json
import os
from base import motor, titulo_de, meta_desc
import util_fab as U
import perfil


@motor(id="enlaces_rotos_guia_de_estilo", rol="Ingeniería Web", desc="Enlaces internos rotos en la sección guia-de-estilo", fuente="HTML del sitio", freq="diaria")
def enlaces_rotos_guia_de_estilo(ctx):
    SECCION = 'guia-de-estilo'
    pags = U.paginas_de(ctx, SECCION)
    rotos = []
    for rel, h in sorted(pags.items()):
        for href in U.enlaces(h):
            destino = U.rel_local(rel, href)
            if destino and not U.existe_repo(destino):
                rotos.append("%s -> %s" % (rel, href))
    if rotos:
        return U.resultado("aviso", "%d enlaces internos rotos en %s" % (len(rotos), SECCION),
                           ["Corregir o quitar los enlaces que apuntan a páginas que no existen"], rotos, n=len(rotos))
    return U.resultado("ok", "Sin enlaces internos rotos en %s" % SECCION, n=0)
