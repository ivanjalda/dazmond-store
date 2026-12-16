# -*- coding: utf-8 -*-
"""Carga los módulos de motores (motores/m_*.py) y etiqueta cada motor con su módulo."""
import glob
import importlib
import importlib.util
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)

import base  # noqa: E402


def _ficheros():
    return sorted(glob.glob(os.path.join(AQUI, "m_*.py")))


def importar_todos():
    """Importa todos los módulos de motores y devuelve base.MOTORES (con 'modulo')."""
    base.MOTORES.clear()
    for ruta in _ficheros():
        nombre = os.path.splitext(os.path.basename(ruta))[0]
        antes = len(base.MOTORES)
        try:
            if nombre in sys.modules:
                importlib.reload(sys.modules[nombre])
            else:
                importlib.import_module(nombre)
        except Exception as e:  # noqa: BLE001
            print("[motores] no se pudo importar %s: %s" % (nombre, base.limpiar(str(e))[:120]))
            continue
        for m in base.MOTORES[antes:]:
            m["modulo"] = nombre
    return base.MOTORES


def importar_uno(ruta):
    """Importa un solo fichero por su ruta; devuelve los motores que registra."""
    base.MOTORES.clear()
    nombre = os.path.splitext(os.path.basename(ruta))[0]
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[nombre] = mod
    spec.loader.exec_module(mod)
    for m in base.MOTORES:
        m["modulo"] = nombre
    return list(base.MOTORES)
