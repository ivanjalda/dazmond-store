# -*- coding: utf-8 -*-
"""Ejecuta cada noche todos los motores de la fábrica de ESTE negocio en una sola pasada.

Escribe estado/<motor>.json con lo que encontró cada motor, actualiza el manifiesto
data/motores.json y un resumen en MOTORES.md. Solo trabaja dentro de este negocio.
No toca precios ni pagos y nunca imprime secretos (repositorio público).

Uso: python motores/ejecutar.py [--todos] [--solo id1,id2] [--lista]
"""
import os
import sys
import time
import traceback

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import base  # noqa: E402
from base import Ctx, HOY, limpiar, toca_hoy  # noqa: E402
import perfil  # noqa: E402
import importador  # noqa: E402
import registro  # noqa: E402

import json  # noqa: E402

LIMITE_TOTAL = int(base.env("MOTORES_LIMITE_SEG") or 240)
# Carpeta propia de la fábrica, aparte de cualquier otro estado/ que use el negocio.
FESTADO = os.path.join(base.ROOT, "estado", "fabrica")


def correr(ctx, m, res):
    t0 = time.time()
    try:
        r = m["fn"](ctx) or {}
        r.setdefault("estado", "ok")
    except Exception as e:  # noqa: BLE001
        r = {"estado": "error", "resumen": "Fallo del motor: %s" % limpiar(str(e))[:200],
             "detalle": limpiar(traceback.format_exc())[-500:]}
    r["segundos"] = round(time.time() - t0, 2)
    r["rol"] = m["rol"]
    r["motor"] = m["id"]
    r["fecha"] = HOY
    r["firma"] = "— %s, %s" % (perfil.EQUIPO_FIRMA, m["rol"])
    res[m["id"]] = r
    try:
        os.makedirs(FESTADO, exist_ok=True)
        with open(os.path.join(FESTADO, m["id"] + ".json"), "w", encoding="utf-8") as f:
            f.write(limpiar(json.dumps(r, ensure_ascii=False, indent=1)) + "\n")
    except Exception:  # noqa: BLE001
        pass


def escribir_resumen(MOTORES, res):
    filas = ["# MOTORES — %s" % perfil.MARCA, "",
             "Equipo **%s**. Total: **%d motores reales** de la fábrica (tope %d). "
             "Corren juntos cada noche (`motores/ejecutar.py`, workflow `fabrica-motores.yml`). "
             "Trabajan solo dentro de este negocio; no tocan precios ni pagos y no publican nada solos."
             % (perfil.EQUIPO_FIRMA, len(MOTORES), registro.TOPE), "",
             "| # | Motor | Rol | Qué vigila | Frecuencia | Último estado |",
             "|---|---|---|---|---|---|"]
    for i, m in enumerate(sorted(MOTORES, key=lambda x: x["id"]), 1):
        r = res.get(m["id"]) or {}
        est = r.get("estado", "pendiente")
        res_txt = (r.get("resumen") or "").replace("|", "/")[:90]
        filas.append("| %d | %s | %s | %s | %s | %s · %s |" % (
            i, m["id"], m["rol"], m["desc"].replace("|", "/"), m["freq"], est, res_txt))
    with open(os.path.join(AQUI, "MOTORES.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(filas) + "\n")


def main():
    args = sys.argv[1:]
    MOTORES = importador.importar_todos()
    if "--lista" in args:
        for m in MOTORES:
            print(m["id"], "·", m["modulo"], "·", m["freq"])
        print(len(MOTORES), "motores")
        return
    ctx = Ctx(perfil.PERFIL)
    perfil.PERFIL["ROL_DE"].update({m["id"]: m["rol"] for m in MOTORES})
    solo = None
    for a in args:
        if a.startswith("--solo"):
            solo = (args[args.index(a) + 1] if a == "--solo" else a.split("=", 1)[1]).split(",")
    todos = "--todos" in args or base.env("MOTORES_TODOS") in ("si", "true", "1")
    elegidos = []
    for m in MOTORES:
        if solo and m["id"] not in solo:
            continue
        nunca = not ctx.existe("estado/fabrica/%s.json" % m["id"])
        if solo or todos or nunca or toca_hoy(m):
            elegidos.append(m)
    res, t0 = {}, time.time()
    for m in elegidos:
        if time.time() - t0 > LIMITE_TOTAL:
            res[m["id"]] = {"estado": "aviso", "resumen": "No dio tiempo hoy; sale en la próxima pasada.", "rol": m["rol"]}
            continue
        correr(ctx, m, res)
    escribir_resumen(MOTORES, res)
    registro.guardar(MOTORES, perfil.MARCA, extra={"ultima_pasada": HOY})
    ok = sum(1 for x in res.values() if x.get("estado") == "ok")
    av = sum(1 for x in res.values() if x.get("estado") == "aviso")
    er = sum(1 for x in res.values() if x.get("estado") == "error")
    print("[motores] %s: %d/%d ejecutados · ok %d · avisos %d · errores %d · %.0fs" % (
        perfil.MARCA, len(res), len(MOTORES), ok, av, er, time.time() - t0))
    for i, x in sorted(res.items()):
        if x.get("estado") == "error":
            print("  ERROR", i, x.get("resumen"))


if __name__ == "__main__":
    main()
