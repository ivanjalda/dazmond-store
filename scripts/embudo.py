#!/usr/bin/env python3
"""
MOTOR DE EMBUDO Y CONVERSIÓN DAZMOND® — cifras reales, sin datos personales, sin tocar precios.

Cada día (y cada hora si lo llama el médico, sin problema: recalcula hoy y ayer):
  1. Lee las cifras REALES que ya recoge la medición (scripts/medicion.py): visitas, fichas, carritos y clics en
     «comprar» por producto y por día (Firebase, solo clientes reales) + ventas por producto (data/store_analytics.json).
     No añade ningún seguimiento nuevo ni guarda nada de personas.
  2. Calcula el embudo global (visitantes → fichas → clic en comprar → ventas) y por producto/sección.
  3. Detecta, solo si hay datos suficientes (umbrales abajo; con pocos datos lo dice y NO saca conclusiones):
       a) piezas muy vistas sin clic en comprar  → «a revisar» (foto, precio o ficha)
       b) piezas con clics en comprar y sin venta → «revisar pago» (Stripe, talla, envío)
       c) secciones con visitas y sin ventas
  4. Guarda data/embudo.json (histórico de 30 días). mejora_web.py y mejora_diaria.py lo leen como contexto
     («a reforzar» / «a revisar»); si el archivo no existe o no hay datos, ellos funcionan igual que antes.
  5. Avisa por Telegram SOLO si aparece un fallo nuevo en el paso de pago (varias piezas con clics hoy y 0 pagos).
Acciones seguras y reversibles: este motor nunca cambia precios, Stripe ni productos.
"""

import os
import re
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import NOW, load_json, notify, save_json  # noqa: E402

INICIO = "20261205"       # igual que medicion.py: antes no estaba filtrado
DIAS_HIST = 30            # histórico que se guarda
# --- umbrales: por debajo de esto NO se sacan conclusiones ---
MIN_FICHAS_GLOBAL = 100   # fichas vistas en 30 días para fiarse del embudo
MIN_VISTAS = 30           # vistas de una pieza para decir «muy vista sin clic»
MIN_CLICS_PAGO = 5        # clics en comprar de una pieza (30 días) sin ninguna venta
MIN_VISTAS_SECCION = 60   # fichas vistas de una sección para decir «sin ventas»
MIN_VISTAS_REFORZAR = 30  # vistas para entrar en «a reforzar»
MIN_CLICS_REFORZAR = 2
ALERTA_PIEZAS = 2         # piezas con clics hoy y 0 pagos
ALERTA_CLICS_PIEZA = 2
ALERTA_CLICS_TOTAL = 4
ALERTA_HORA_UTC = 18      # no se avisa antes: a primera hora es normal no tener pagos
ALERTA_REPETIR_DIAS = 3
UMBRALES = {"min_fichas_global": MIN_FICHAS_GLOBAL, "min_vistas_pieza": MIN_VISTAS,
            "min_clics_sin_venta": MIN_CLICS_PAGO, "min_vistas_seccion": MIN_VISTAS_SECCION,
            "min_vistas_reforzar": MIN_VISTAS_REFORZAR, "min_clics_reforzar": MIN_CLICS_REFORZAR}


def log(m):
    print(f"[embudo] {m}", flush=True)


def clave(pid):
    """Cómo guarda la web el id de un producto en Firebase (app.js: minúsculas, solo a-z 0-9 _ -, máx. 40)."""
    return (re.sub(r"[^a-z0-9_\-]", "", str(pid or "").lower())[:40]) or "na"


def mapa_claves(productos):
    """clave de Firebase -> id real. Si dos productos comparten clave (ids largos cortados), se marca ambigua (None)."""
    m = {}
    for p in productos:
        k = clave(p.get("id"))
        m[k] = p["id"] if k not in m else None
    return m


# ----------------------------------------------------------------- lectura de cifras reales
def dia_desde_web(cfg, day, medicion):
    """Cifras REALES de la web de un día en forma compacta. None si Firebase no respondió."""
    web = medicion.web_dia(cfg, day)
    if not web:
        return None
    r = web.get("real") or {}
    tot = r.get("tot") or {}
    prod = {}
    for i, sec in enumerate(("item_ficha", "item_carrito", "item_pagar")):
        for k, v in (r.get(sec) or {}).items():
            prod.setdefault(k, [0, 0, 0])[i] += int(v)
    dia = {"fecha": f"{day[:4]}-{day[4:6]}-{day[6:]}", "visitantes": int(tot.get("visitantes", 0)),
           "sesiones": int(tot.get("sesiones", 0)), "paginas": int(tot.get("paginas", 0)),
           "fichas": int(tot.get("fichas", 0)), "carritos": int(tot.get("carritos", 0)),
           "pagar": int(tot.get("pagar_web", 0)), "intentos": int(tot.get("intentos_talla", 0)), "prod": prod}
    try:  # solo personas: se restan las visitas de robot probables (scripts/trafico_bots.py) y su cifra queda aparte en «robots»
        import trafico_bots
        trafico_bots.solo_personas(dia, trafico_bots.separar(web))
    except Exception:
        dia["robots"] = 0
    return dia


def actualizar_historial(hist, cfg, ahora, medicion):
    """Añade/actualiza los días que faltan (y siempre ayer y hoy). Un día que Firebase no contesta no se toca."""
    por_fecha = {d["fecha"]: d for d in hist}
    hoy = ahora.strftime("%Y%m%d")
    desde = max(INICIO, (ahora - timedelta(days=DIAS_HIST - 1)).strftime("%Y%m%d"))
    dias = []
    d = datetime.strptime(desde, "%Y%m%d").replace(tzinfo=timezone.utc)
    while d.strftime("%Y%m%d") <= hoy:
        dias.append(d.strftime("%Y%m%d"))
        d += timedelta(days=1)
    ayer = (ahora - timedelta(days=1)).strftime("%Y%m%d")
    for day in dias:
        f = f"{day[:4]}-{day[4:6]}-{day[6:]}"
        if f in por_fecha and day not in (hoy, ayer):
            continue
        nuevo = dia_desde_web(cfg, day, medicion)
        if nuevo is not None:
            por_fecha[f] = nuevo
    corte = (ahora - timedelta(days=DIAS_HIST - 1)).strftime("%Y-%m-%d")
    return sorted((v for k, v in por_fecha.items() if k >= corte), key=lambda x: x["fecha"])


# ----------------------------------------------------------------- análisis (puro: se prueba con datos simulados)
def pct(a, b):
    return round(100.0 * a / b, 1) if b else None


def sumar_prod(dias):
    tot = {}
    for d in dias:
        for k, v in (d.get("prod") or {}).items():
            t = tot.setdefault(k, [0, 0, 0])
            for i in range(3):
                t[i] += v[i]
    return tot


def seccion_de(p):
    """Misma regla que mejora_web.cats_of: primera categoría; suplementos de productifi aparte."""
    if str(p.get("id", "")).startswith("productifi-"):
        return "suplementos"
    return (p.get("categories") or [""])[0] or "sin-seccion"


def analizar(hist, productos, analytics, ahora):
    """Devuelve el bloque de análisis. hist = lista de días compactos; analytics = store_analytics.json."""
    ventas = (analytics or {}).get("products") or {}
    claves = mapa_claves(productos)
    por_id = {p["id"]: p for p in productos}
    tot30 = sumar_prod(hist)
    tot7 = sumar_prod(hist[-7:])
    hoy_f = ahora.strftime("%Y-%m-%d")
    tot_hoy = sumar_prod([d for d in hist if d["fecha"] == hoy_f])
    con_datos = [d for d in hist if d.get("visitantes") or d.get("paginas")]

    def suma(campo, dias):
        return sum(d.get(campo, 0) for d in dias)

    fichas30, pagar30 = suma("fichas", hist), suma("pagar", hist)
    ventas30 = sum(int(v.get("sales_30d", 0) or 0) for v in ventas.values())
    if not hist or fichas30 == 0:
        conf, msg = "sin_datos", "Todavía no hay visitas reales medidas: no saco conclusiones."
    elif fichas30 < MIN_FICHAS_GLOBAL:
        conf, msg = "pocos_datos", (f"Pocos datos ({fichas30} fichas vistas; hacen falta {MIN_FICHAS_GLOBAL}): "
                                    "muestro las cifras pero no saco conclusiones todavía.")
    else:
        conf, msg = "suficientes", "Datos suficientes para sacar conclusiones."
    suficiente = conf == "suficientes"

    # por producto (solo los que tienen actividad o ventas)
    productos_out, ambiguos = {}, 0
    for k, pid in claves.items():
        if pid is None:
            ambiguos += 1
            continue
        f, c, pg = tot30.get(k, [0, 0, 0])
        v = int((ventas.get(pid) or {}).get("sales_30d", 0) or 0)
        if not (f or c or pg or v):
            continue
        productos_out[pid] = {"nombre": por_id[pid].get("name_es") or pid, "seccion": seccion_de(por_id[pid]),
                              "vistas": f, "carritos": c, "clics_comprar": pg, "ventas_30d": v,
                              "vistas_7d": tot7.get(k, [0, 0, 0])[0], "clics_7d": tot7.get(k, [0, 0, 0])[2],
                              "tasa_clic": pct(pg, f), "tasa_compra": pct(v, pg) if pg else None}

    reforzar, revisar, pago = [], [], []
    if suficiente:
        for pid, d in productos_out.items():
            if d["vistas"] >= MIN_VISTAS and d["clics_comprar"] == 0:
                revisar.append({"id": pid, "nombre": d["nombre"], "vistas": d["vistas"],
                                "motivo": "muy vista y sin clic en comprar: revisar foto, precio o ficha"})
            if d["clics_comprar"] >= MIN_CLICS_PAGO and d["ventas_30d"] == 0:
                pago.append({"id": pid, "nombre": d["nombre"], "clics_comprar": d["clics_comprar"],
                             "motivo": "clics en comprar sin ninguna venta: revisar el pago (Stripe, talla, envío)"})
            if d["vistas"] >= MIN_VISTAS_REFORZAR and d["clics_comprar"] >= MIN_CLICS_REFORZAR:
                reforzar.append({"id": pid, "nombre": d["nombre"], "vistas": d["vistas"],
                                 "tasa_clic": d["tasa_clic"], "ventas_30d": d["ventas_30d"]})
        reforzar = sorted(reforzar, key=lambda x: (-(x["tasa_clic"] or 0), -x["vistas"]))[:5]
        revisar = sorted(revisar, key=lambda x: -x["vistas"])[:8]
        pago = sorted(pago, key=lambda x: -x["clics_comprar"])[:8]

    # secciones
    secs = {}
    for d in productos_out.values():
        s = secs.setdefault(d["seccion"], {"vistas": 0, "clics_comprar": 0, "ventas_30d": 0})
        s["vistas"] += d["vistas"]
        s["clics_comprar"] += d["clics_comprar"]
        s["ventas_30d"] += d["ventas_30d"]
    for s in secs.values():
        s["tasa_clic"] = pct(s["clics_comprar"], s["vistas"])
    sin_ventas = ([{"seccion": k, **v} for k, v in sorted(secs.items(), key=lambda x: -x[1]["vistas"])
                   if v["vistas"] >= MIN_VISTAS_SECCION and v["ventas_30d"] == 0] if suficiente else [])

    glob = {"visitantes": suma("visitantes", hist), "sesiones": suma("sesiones", hist),
            "fichas": fichas30, "carritos": suma("carritos", hist), "clics_comprar": pagar30, "ventas_30d": ventas30,
            "tasa_ficha_a_clic": pct(pagar30, fichas30), "tasa_clic_a_venta": pct(ventas30, pagar30) if pagar30 else None,
            "intentos_sin_talla": suma("intentos", hist), "dias_con_datos": len(con_datos),
            "robots_30d": suma("robots", hist)}   # aparte: visitantes y sesiones de arriba ya son solo personas
    hoy_d = next((d for d in hist if d["fecha"] == hoy_f), {})
    glob_hoy = {k: hoy_d.get(k, 0) for k in ("visitantes", "sesiones", "fichas", "carritos", "pagar", "intentos")}
    return {"confianza": conf, "mensaje": msg, "umbrales": UMBRALES, "global_30d": glob, "global_hoy": glob_hoy,
            "a_reforzar": reforzar, "a_revisar": revisar, "revisar_pago": pago, "secciones_sin_ventas": sin_ventas,
            "secciones": secs, "productos": productos_out, "claves_ambiguas": ambiguos,
            "_hoy": tot_hoy, "_claves": claves}


def alerta_pago(an, analytics, ahora):
    """Fallo en el paso de pago HOY: varias piezas con clics en comprar y ningún pago. None si no hay."""
    if ahora.hour < ALERTA_HORA_UTC:
        return None
    # las ventas de hoy vienen de store_analytics: si está desactualizado, no avisamos (podría ser falso)
    try:
        act = datetime.strptime(str((analytics or {}).get("updated", ""))[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    if ahora - act > timedelta(hours=26):
        return None
    ventas = (analytics or {}).get("products") or {}
    if sum(int(v.get("sales_today", 0) or 0) for v in ventas.values()) > 0:
        return None
    piezas = []
    for k, (f, c, pg) in (an.get("_hoy") or {}).items():
        pid = (an.get("_claves") or {}).get(k)
        if pid and pg >= ALERTA_CLICS_PIEZA:
            piezas.append((pid, pg))
    total = sum(pg for _, pg in piezas)
    if len(piezas) >= ALERTA_PIEZAS and total >= ALERTA_CLICS_TOTAL:
        nombres = {k: v["nombre"] for k, v in an["productos"].items()}
        return {"piezas": [{"id": p, "nombre": nombres.get(p, p), "clics": n} for p, n in sorted(piezas, key=lambda x: -x[1])[:5]],
                "clics_total": total}
    return None


# ----------------------------------------------------------------- contexto para otros motores
def contexto_ia(max_chars=700):
    """Resumen corto para el prompt de mejora_web / mejora_diaria. Cadena vacía si no hay datos suficientes."""
    try:
        d = load_json("embudo.json", {})
        if d.get("confianza") != "suficientes":
            return ""
        hace = (NOW - datetime.strptime(d.get("fecha", "2000-01-01"), "%Y-%m-%d").replace(tzinfo=timezone.utc)).days
        if hace > 3:
            return ""
        ref = ", ".join(f"{x['nombre'][:40]} ({x['tasa_clic']} % clic)" for x in d.get("a_reforzar") or [])
        rev = ", ".join(f"{x['nombre'][:40]} ({x['vistas']} vistas, 0 clics)" for x in d.get("a_revisar") or [])
        if not ref and not rev:
            return ""
        partes = []
        if ref:
            partes.append(f"A reforzar en portada (mejor tasa de clic en comprar): {ref}.")
        if rev:
            partes.append(f"A revisar (muy vistas sin clic en comprar, no las destaques): {rev}.")
        return ("Embudo REAL de la tienda (30 días, clientes reales). " + " ".join(partes)
                + " Úsalo solo como pista; no toques precios.")[:max_chars]
    except Exception:
        return ""


# ----------------------------------------------------------------- principal
def main(ahora=None, medicion=None, avisar=notify):
    ahora = ahora or NOW
    cfg = load_json("config.json", {})
    productos = load_json("products.json", {"products": []}).get("products", [])
    analytics = load_json("store_analytics.json", {})
    previo = load_json("embudo.json", {})
    if medicion is None:
        import medicion  # noqa: F811
    hist = actualizar_historial(previo.get("historial") or [], cfg, ahora, medicion)
    an = analizar(hist, productos, analytics, ahora)

    alerta = alerta_pago(an, analytics, ahora)
    est = previo.get("alerta_pago") or {}
    hoy = ahora.strftime("%Y-%m-%d")
    est_nuevo = {"ultimo_aviso": est.get("ultimo_aviso", "")}
    if alerta:
        ult = est.get("ultimo_aviso")
        nuevo = not ult or (ahora - datetime.strptime(ult, "%Y-%m-%d").replace(tzinfo=timezone.utc)).days >= ALERTA_REPETIR_DIAS
        if nuevo:
            lista = "\n".join(f"• {p['nombre'][:50]}: {p['clics']} clics" for p in alerta["piezas"])
            avisar("🛒 DAZMOND · Embudo\nHoy hay clientes que pulsan «comprar» en varias piezas y todavía ningún pago:\n"
                   f"{lista}\nPuede ser un día flojo; si mañana se repite, conviene revisar el pago en Stripe, las tallas y el envío.")
            est_nuevo["ultimo_aviso"] = hoy
            log("aviso de pago enviado por Telegram")
    salida = {k: v for k, v in an.items() if not k.startswith("_")}
    salida.update({"actualizado": ahora.strftime("%Y-%m-%d %H:%M UTC"), "fecha": hoy,
                   "alerta_pago": {**est_nuevo, "activa_hoy": bool(alerta), "detalle": alerta},
                   "nota": "Solo cifras de la web de clientes reales y ventas ya registradas; sin datos de personas. "
                           "Nunca se cambian precios ni pagos desde aquí.",
                   "historial": hist})
    save_json("embudo.json", salida)
    g = an["global_30d"]
    log(f"{an['confianza']}: {g['fichas']} fichas, {g['clics_comprar']} clics en comprar, {g['ventas_30d']} ventas (30 días); "
        f"reforzar {len(an['a_reforzar'])}, revisar {len(an['a_revisar'])}, pago {len(an['revisar_pago'])}, "
        f"secciones sin ventas {len(an['secciones_sin_ventas'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main() or 0)
