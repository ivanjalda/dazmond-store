# -*- coding: utf-8 -*-
"""DAZMOND & Co. · Precios del catálogo dentro de un rango coherente (solo aviso) (motor precios_sanos, generado por la fábrica el 2026-12-16; solo este negocio)."""
import re
import json
import os
from base import motor, titulo_de, meta_desc
import util_fab as U
import perfil


@motor(id="precios_sanos", rol="Analista de Datos", desc="Precios del catálogo dentro de un rango coherente (solo aviso)", fuente="data/products.json", freq="diaria")
def precios_sanos(ctx):
    d = ctx.json("data/products.json", None) or ctx.json("data/catalog.json", None)
    prods = (d.get("products") if isinstance(d, dict) else d) or []
    if not prods:
        return U.resultado("ok", "Sin catálogo que revisar todavía")
    malos = []
    for p in prods:
        if not isinstance(p, dict):
            continue
        nombre = p.get("name") or p.get("title") or p.get("id") or "?"
        precio = p.get("price") or p.get("precio") or p.get("price_eur") or p.get("precio_eur")
        try:
            v = float(precio)
        except Exception:  # noqa: BLE001
            malos.append("%s (sin precio numérico)" % nombre)
            continue
        if v <= 0:
            malos.append("%s (precio %s)" % (nombre, v))
        elif v > 5000:
            malos.append("%s (precio muy alto %s)" % (nombre, v))
    if malos:
        return U.resultado("aviso", "%d productos con precio dudoso (solo aviso: no se cambia ningún precio ni Stripe)" % len(malos),
                           ["Revisar esos precios en el origen del catálogo"], malos, n=len(malos))
    return U.resultado("ok", "Los %d productos tienen precio coherente" % len(prods))
