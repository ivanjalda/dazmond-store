# -*- coding: utf-8 -*-
"""DAZMOND & Co. · Datos que llevan demasiado tiempo sin actualizarse (motor datos_frescos, generado por la fábrica el 2026-12-16; solo este negocio)."""
import re
import json
import os
from base import motor, titulo_de, meta_desc
import util_fab as U
import perfil


@motor(id="datos_frescos", rol="Analista de Datos", desc="Datos que llevan demasiado tiempo sin actualizarse", fuente="data/*.json", freq="diaria")
def datos_frescos(ctx):
    import datetime as _dt
    hoy = _dt.datetime.now(_dt.timezone.utc)
    viejos = []
    for rel in U.datos_json(ctx):
        d = ctx.json(rel, None)
        if not isinstance(d, dict):
            continue
        marca = d.get("generado") or d.get("generated") or d.get("actualizado") or d.get("last_run") or d.get("ultima_pasada") or d.get("ajustado")
        if not marca:
            continue
        try:
            f = _dt.datetime.fromisoformat(str(marca).replace("Z", "+00:00").replace(" UTC", "+00:00").replace(" ", "T", 1))
            if f.tzinfo is None:
                f = f.replace(tzinfo=_dt.timezone.utc)
        except Exception:  # noqa: BLE001
            continue
        dias = (hoy - f).days
        if dias > 10:
            viejos.append("%s (%d días)" % (rel, dias))
    if viejos:
        return U.resultado("aviso", "%d archivos de datos llevan más de 10 días parados" % len(viejos),
                           ["Comprobar que el workflow que genera esos datos sigue corriendo"], viejos, n=len(viejos))
    return U.resultado("ok", "Los datos con fecha están frescos (<=10 días)")
