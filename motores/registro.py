# -*- coding: utf-8 -*-
"""Manifiesto de motores de la fábrica: data/motores.json (una sola fuente de verdad).

Lo escriben tanto la fábrica (al crear motores) como el ejecutor (al pasarlos cada noche).
El número que crece hacia 200 es `total`.
"""
import json
import os
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUTA = os.path.join(ROOT, "data", "motores.json")
TOPE = 200


def cargar():
    try:
        with open(RUTA, encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return {"marca": "", "total": 0, "tope": TOPE, "motores": []}


def _desde_registro(MOTORES, marca):
    motores = []
    for m in sorted(MOTORES, key=lambda x: x["id"]):
        motores.append({"id": m["id"], "rol": m["rol"], "desc": m["desc"],
                        "fuente": m["fuente"], "freq": m["freq"], "modulo": m.get("modulo", "")})
    return motores


def guardar(MOTORES, marca, extra=None):
    prev = cargar()
    creados = {m["id"]: m.get("creado") for m in prev.get("motores", [])}
    hoy = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    motores = _desde_registro(MOTORES, marca)
    for m in motores:
        m["creado"] = creados.get(m["id"], hoy)
    datos = {"marca": marca, "generado": datetime.now(timezone.utc).isoformat(),
             "total": len(motores), "tope": TOPE, "motores": motores}
    if extra:
        datos.update(extra)
    os.makedirs(os.path.dirname(RUTA), exist_ok=True)
    with open(RUTA, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=1)
        f.write("\n")
    return datos
