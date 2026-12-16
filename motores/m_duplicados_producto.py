# -*- coding: utf-8 -*-
"""DAZMOND & Co. · Productos con identificador repetido (motor duplicados_producto, generado por la fábrica el 2026-12-16; solo este negocio)."""
import re
import json
import os
from base import motor, titulo_de, meta_desc
import util_fab as U
import perfil


@motor(id="duplicados_producto", rol="Analista de Datos", desc="Productos con identificador repetido", fuente="data/products.json", freq="semanal")
def duplicados_producto(ctx):
    d = ctx.json("data/products.json", None) or ctx.json("data/catalog.json", None)
    prods = (d.get("products") if isinstance(d, dict) else d) or []
    vistos = {}
    for p in prods:
        if not isinstance(p, dict):
            continue
        clave = str(p.get("id") or p.get("slug") or p.get("handle") or p.get("name") or "").strip().lower()
        if clave:
            vistos[clave] = vistos.get(clave, 0) + 1
    dup = {k: n for k, n in vistos.items() if n > 1}
    if dup:
        return U.resultado("aviso", "%d identificadores de producto repetidos" % len(dup),
                           ["Dar un id/slug único a cada producto"], ["%s x%d" % (k, n) for k, n in dup.items()], n=len(dup))
    return U.resultado("ok", "No hay productos duplicados")
