# -*- coding: utf-8 -*-
"""DAZMOND & Co. · Fichas de producto completas (nombre, descripción, imagen) (motor fichas_completas, generado por la fábrica el 2026-12-16; solo este negocio)."""
import re
import json
import os
from base import motor, titulo_de, meta_desc
import util_fab as U
import perfil


@motor(id="fichas_completas", rol="Analista de Conversión", desc="Fichas de producto completas (nombre, descripción, imagen)", fuente="data/products.json", freq="diaria")
def fichas_completas(ctx):
    d = ctx.json("data/products.json", None) or ctx.json("data/catalog.json", None)
    prods = (d.get("products") if isinstance(d, dict) else d) or []
    if not prods:
        return U.resultado("ok", "Sin catálogo que revisar todavía")
    malos = []
    for p in prods:
        if not isinstance(p, dict):
            continue
        nombre = p.get("name") or p.get("title") or p.get("id") or "?"
        faltas = []
        if not (p.get("name") or p.get("title")):
            faltas.append("nombre")
        if not (p.get("description") or p.get("desc") or p.get("descripcion")):
            faltas.append("descripción")
        if not (p.get("image") or p.get("imagen") or p.get("images") or p.get("img")):
            faltas.append("imagen")
        if faltas:
            malos.append("%s (falta %s)" % (nombre, ", ".join(faltas)))
    if malos:
        return U.resultado("aviso", "%d productos con ficha incompleta" % len(malos),
                           ["Completar nombre, descripción e imagen de esos productos"], malos, n=len(malos))
    return U.resultado("ok", "Todas las fichas de producto están completas")
