# -*- coding: utf-8 -*-
"""Prueba de los motores de la fábrica: compila, importa y pasa en seco cada motor.

Si algún motor falla, esta prueba termina con error y el workflow lo marca en rojo,
de modo que nunca se publica un motor roto. No usa red ni secretos.

Uso: python motores/pruebas.py
"""
import os
import py_compile
import sys
import glob

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import base  # noqa: E402
from base import Ctx  # noqa: E402
import perfil  # noqa: E402
import importador  # noqa: E402


def main():
    fallos = []
    # 1) compila todos los .py de motores/
    for ruta in sorted(glob.glob(os.path.join(AQUI, "*.py"))):
        try:
            py_compile.compile(ruta, doraise=True)
        except py_compile.PyCompileError as e:
            fallos.append("compila %s: %s" % (os.path.basename(ruta), str(e)[:160]))
    # 2) importa todos los motores
    MOTORES = importador.importar_todos()
    ids = [m["id"] for m in MOTORES]
    if len(ids) != len(set(ids)):
        vistos, dup = set(), set()
        for i in ids:
            (dup if i in vistos else vistos).add(i)
        fallos.append("ids repetidos: %s" % ", ".join(sorted(dup)))
    # 3) pasa en seco cada motor sobre los archivos reales del negocio
    ctx = Ctx(perfil.PERFIL)
    for m in MOTORES:
        try:
            r = m["fn"](ctx)
            if not isinstance(r, dict) or "resumen" not in r:
                fallos.append("%s no devolvió un informe válido" % m["id"])
        except Exception as e:  # noqa: BLE001
            fallos.append("%s lanzó error: %s" % (m["id"], base.limpiar(str(e))[:160]))
    if fallos:
        print("PRUEBAS FALLIDAS (%d):" % len(fallos))
        for f in fallos:
            print("  -", f)
        sys.exit(1)
    print("Pruebas OK: %d motores compilan, importan y pasan en seco." % len(MOTORES))


if __name__ == "__main__":
    main()
