#!/usr/bin/env python3
"""
DAZMOND & Co. — Aviso honesto de plazos de fiestas (solo Python estándar).

En temporada de fiesta con fecha (Navidad, San Valentín, Día de la Madre, del Padre, graduaciones) calcula, con la misma
lógica de fechas y días laborables que guias_regalo.py (confección 2-7 + entrega 5-15 días laborables), qué decirle al cliente:
    ok     -> «Order by Dec 3 for Christmas delivery»  (fecha límite con margen: el plazo más lento)
    justo  -> hoy aún puede llegar, pero solo si todo va rápido: no se promete
    tarde  -> «Orders placed now will arrive after Christmas»
Fuera de temporada (o pasada la fiesta) no sale nada: data/plazos.json queda con activo=false.
Guarda data/plazos.json con los textos en inglés y español; assets/app.js pinta una franja discreta bajo la barra superior.
Para pruebas: variable de entorno GUIAS_FECHA=AAAA-MM-DD simula otro día.
"""

import os
import sys
from datetime import timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import save_json  # noqa: E402
from guias_regalo import (MAX_LAB, MIN_LAB, SEASONS, dias_laborables, hoy, restar_laborables,  # noqa: E402
                          temporadas_activas)
from novedades import fecha_corta  # noqa: E402


def festividad(d):
    """La fiesta con fecha más cercana que sigue vigente (o None)."""
    cand = [(f, k) for k, f in temporadas_activas(d) if SEASONS[k]["dated"]]
    return min(cand) if cand else None


def textos(skey, f, n, limite):
    """(estado, inglés, español) honestos según los días laborables que quedan hasta la fiesta."""
    s = SEASONS[skey]
    if n >= MAX_LAB:
        return ("ok", f"Order by {fecha_corta('en', limite.isoformat())} for {s['en']} delivery",
                f"Pide antes del {fecha_corta('es', limite.isoformat())} para recibirlo en {s['es']}")
    if n >= MIN_LAB:
        return ("justo", f"{s['en']} delivery is no longer guaranteed: it works only if production and shipping go fast",
                f"La entrega para {s['es']} ya no está garantizada: solo llega a tiempo si la confección y el envío van rápido")
    return ("tarde", f"Orders placed now will arrive after {s['name_en']}",
            f"Los pedidos hechos ahora llegarán después de {s['name_es']}")


def calcular(d):
    """Diccionario que lee app.js. activo=False cuando no toca avisar."""
    base = {"fecha": d.isoformat(), "valido_hasta": (d + timedelta(days=1)).isoformat(), "activo": False,
            "confeccion_dias": [2, 7], "entrega_dias": [5, 15], "plazo_total_laborables": [MIN_LAB, MAX_LAB]}
    fest = festividad(d)
    if not fest:
        return base
    f, skey = fest
    n = dias_laborables(d, f)
    limite = restar_laborables(f, MAX_LAB)
    estado, en, es = textos(skey, f, n, limite)
    base.update({"activo": True, "temporada": skey, "fiesta": f.isoformat(), "dias_laborables": n, "estado": estado,
                 "fecha_limite": limite.isoformat() if estado == "ok" else "", "en": en, "es": es})
    return base


def write_plazos():
    d = hoy()
    datos = calcular(d)
    save_json("plazos.json", datos)
    return datos


def main():
    datos = write_plazos()
    print(f"[plazos] {datos.get('estado', 'fuera de temporada')} ({datos['fecha']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
