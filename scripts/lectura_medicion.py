"""
DAZMOND — Lectura común de la medición por días (solo Python estándar).
Los motores trafico_bots, busqueda_interna y velocidad_real leen de Firebase (stats/m2_AAAAMMDD, vía medicion.web_dia)
solo contadores anónimos. Aquí está la parte que repiten: recorrer los días y guardar un histórico compacto de 30 días
para no volver a pedir a Firebase los días que ya se leyeron (siempre se relee ayer y hoy).
"""

from datetime import datetime, timedelta, timezone

INICIO = "20261205"      # igual que medicion.py
DIAS = 30
MAX_VACIOS = 5           # si Firebase no contesta 5 días seguidos, se deja de insistir esta vuelta


def fecha_iso(day):
    return f"{day[:4]}-{day[4:6]}-{day[6:]}"


def dias_a_leer(ahora):
    desde = max(INICIO, (ahora - timedelta(days=DIAS - 1)).strftime("%Y%m%d"))
    d = datetime.strptime(desde, "%Y%m%d").replace(tzinfo=timezone.utc)
    out = []
    while d.strftime("%Y%m%d") <= ahora.strftime("%Y%m%d"):
        out.append(d.strftime("%Y%m%d"))
        d += timedelta(days=1)
    return out


def actualizar(historial, cfg, ahora, medicion, reducir):
    """historial = lista de {'fecha': ..., ...}. reducir(web_dia) -> dict compacto del día (o None si no hay datos).
    Devuelve el historial al día, ordenado y recortado a 30 días."""
    por_fecha = {h["fecha"]: h for h in historial if isinstance(h, dict) and h.get("fecha")}
    hoy = ahora.strftime("%Y%m%d")
    ayer = (ahora - timedelta(days=1)).strftime("%Y%m%d")
    vacios = 0
    for day in dias_a_leer(ahora):
        f = fecha_iso(day)
        if f in por_fecha and day not in (hoy, ayer):
            continue
        if vacios >= MAX_VACIOS:
            break
        web = medicion.web_dia(cfg, day)
        if not web:
            vacios += 1
            continue
        vacios = 0
        compacto = reducir(web)
        if compacto is not None:
            por_fecha[f] = dict(compacto, fecha=f)
    corte = (ahora - timedelta(days=DIAS - 1)).strftime("%Y-%m-%d")
    return sorted((v for k, v in por_fecha.items() if k >= corte), key=lambda x: x["fecha"])


def sumar_dicts(dias, campo):
    """Suma el diccionario {clave: n} de un campo a lo largo de varios días."""
    tot = {}
    for d in dias:
        for k, v in (d.get(campo) or {}).items():
            tot[k] = tot.get(k, 0) + int(v)
    return tot


def ultimos(historial, n, ahora):
    corte = (ahora - timedelta(days=n - 1)).strftime("%Y-%m-%d")
    return [h for h in historial if h["fecha"] >= corte]
