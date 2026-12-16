# -*- coding: utf-8 -*-
"""Comprueba UN fichero de motor recién generado: compila, importa y lo pasa en seco.

Lo usa la fábrica en un proceso aparte. Exit 0 = sirve; exit 1 = descártalo.
Uso: python motores/comprobar.py motores/m_fabXXXX.py
"""
import os
import py_compile
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import base  # noqa: E402
from base import Ctx  # noqa: E402
import perfil  # noqa: E402
import importador  # noqa: E402


def main():
    ruta = sys.argv[1]
    try:
        py_compile.compile(ruta, doraise=True)
    except py_compile.PyCompileError as e:
        print("no compila: %s" % str(e)[:200])
        sys.exit(1)
    try:
        motores = importador.importar_uno(ruta)
    except Exception as e:  # noqa: BLE001
        print("no importa: %s" % base.limpiar(str(e))[:200])
        sys.exit(1)
    if not motores:
        print("no registra ningún motor")
        sys.exit(1)
    ctx = Ctx(perfil.PERFIL)
    for m in motores:
        try:
            r = m["fn"](ctx)
        except Exception as e:  # noqa: BLE001
            print("el motor %s lanza error: %s" % (m["id"], base.limpiar(str(e))[:200]))
            sys.exit(1)
        if not isinstance(r, dict) or "resumen" not in r:
            print("el motor %s no devuelve un informe válido" % m["id"])
            sys.exit(1)
    print("ok %d motor(es)" % len(motores))
    sys.exit(0)


if __name__ == "__main__":
    main()
