#!/usr/bin/env python3
"""
DAZMOND — Precio de referencia (el «antes» tachado de las campañas), solo Python estándar, gratis.

Las campañas muestran un precio tachado (offer.ref_price_usd) junto al precio rebajado. Para que sea legal y veraz:
  - EE. UU. (FTC, precios de referencia): el precio «antes» tiene que haberse cobrado de verdad, durante un
    tiempo razonable (aquí, los días mínimos de config offers.min_days_listed, 14 por defecto).
  - UE (Directiva Ómnibus): el precio anterior es el MÁS BAJO de los 30 días anteriores a la rebaja.

Cada día:
  1. Apunta el precio de cada pieza (el normal y el que de verdad se cobra) en data/historial_precios.json.
     La primera vez se siembra con el price_history que ya guarda el motor de la tienda (precios reales).
  2. Para cada pieza en campaña comprueba que su tachado cumple las dos reglas.
  3. Si no las cumple, QUITA el tachado (web, catálogos, correo y redes) y deja solo el precio rebajado, que es el real.
     Lo recuerda en data/precio_referencia.json («bloqueadas»): el motor de la tienda lo respeta cada hora.
     Cuando se cumple el tiempo exigido, el tachado vuelve solo.
Nunca cambia el precio que se cobra, ni los enlaces de pago, ni nada en Stripe.

Uso:  python3 scripts/precio_referencia.py [--sin-aviso]
"""

import os
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import NOW, TODAY, load_json, notify, save_json  # noqa: E402
from motores_util import guardar  # noqa: E402

NOMBRE = "precio_referencia"
HIST = "historial_precios.json"
VENTANA = 30          # días anteriores a la rebaja que se miran (Ómnibus)
GUARDAR_DIAS = 90     # cuánto histórico se conserva
TOL = 0.005


def log(m):
    print(f"[precio_referencia] {m}", flush=True)


def dia(txt):
    return datetime.strptime(txt, "%Y-%m-%d").date()


def mas_dias(txt, n):
    return (dia(txt) + timedelta(days=n)).strftime("%Y-%m-%d")


# ------------------------------------------------------------------ historial (por tramos de días)
def expandir(tramos):
    """{fecha: (normal, cobrado)} a partir de los tramos [desde, hasta, normal, cobrado]."""
    out = {}
    for desde, hasta, normal, cobrado in tramos:
        d = dia(desde)
        fin = dia(hasta)
        while d <= fin:
            out[d.strftime("%Y-%m-%d")] = (normal, cobrado)
            d += timedelta(days=1)
    return out


def apuntar(tramos, hoy, normal, cobrado):
    """Añade hoy al historial de una pieza (ampliando el último tramo si el precio no cambió)."""
    if tramos:
        u = tramos[-1]
        if u[1] >= hoy and (abs(u[2] - normal) < TOL and abs(u[3] - cobrado) < TOL):
            return
        if u[1] >= hoy:  # hoy ya estaba apuntado con otros valores: se corrige
            if u[0] >= hoy:
                tramos.pop()
            else:
                u[1] = mas_dias(hoy, -1)
        elif u[1] == mas_dias(hoy, -1) and abs(u[2] - normal) < TOL and abs(u[3] - cobrado) < TOL:
            u[1] = hoy
            return
    tramos.append([hoy, hoy, round(float(normal), 2), round(float(cobrado), 2)])


def sembrar(p):
    """Tramos iniciales con el price_history real que ya guardaba el motor (precio normal; sin ofertas apuntadas)."""
    ph = p.get("price_history") or {}
    tramos = []
    for f in sorted(ph):
        if f >= TODAY:
            continue
        v = round(float(ph[f]), 2)
        if tramos and tramos[-1][1] == mas_dias(f, -1) and abs(tramos[-1][2] - v) < TOL:
            tramos[-1][1] = f
        else:
            tramos.append([f, f, v, v])
    return tramos


def recortar(tramos, hoy):
    limite = mas_dias(hoy, -GUARDAR_DIAS)
    out = [t for t in tramos if t[1] >= limite]
    if out and out[0][0] < limite:
        out[0][0] = limite
    return out


# ------------------------------------------------------------------ la comprobación
def comprobar(tramos, hoy, ref, min_dias):
    """Devuelve (ok, motivo, referencia_valida). ref es el tachado que se muestra (None si ya estaba quitado)."""
    dias = expandir(tramos)
    # inicio de la rebaja actual: racha de días seguidos en que se cobró menos que el precio normal
    inicio, d = hoy, hoy
    while d in dias and dias[d][1] < dias[d][0] - TOL:
        inicio = d
        d = mas_dias(d, -1)
    previos = [dias[f][1] for f in (mas_dias(inicio, -k) for k in range(1, VENTANA + 1)) if f in dias]
    if not previos:
        return False, "sin historial de precios anterior a la rebaja", None
    minimo = min(previos)
    cobrado_a_ref = sum(1 for v in previos if abs(v - minimo) < TOL)
    if cobrado_a_ref < min_dias:
        return False, f"solo {cobrado_a_ref} días cobrado a ${minimo:.2f} (se exigen {min_dias})", None
    if ref is not None and ref > minimo + TOL:
        return False, f"el tachado ${ref:.2f} supera el precio más bajo de los {VENTANA} días anteriores (${minimo:.2f})", minimo
    if ref is not None and ref < minimo - TOL:
        return False, f"el tachado ${ref:.2f} no es un precio que se haya cobrado (el más bajo fue ${minimo:.2f})", minimo
    return True, "", minimo


def quitar_tachado(o):
    o.update(ref_price_usd=None, pct=None, sin_tachado=True)


def main():
    avisar = "--sin-aviso" not in sys.argv
    pd = load_json("products.json", {})
    productos = pd.get("products", []) if isinstance(pd, dict) else pd
    if not productos:
        log("no hay productos: nada que revisar")
        return 0
    cfg = load_json("config.json", {})
    min_dias = int((cfg.get("offers") or {}).get("min_days_listed", 14))

    hist = load_json(HIST, {})
    piezas = hist.get("piezas", {})
    previo = (load_json(NOMBRE + ".json", {}).get("detalle") or {})
    bloq_prev = dict(previo.get("bloqueadas") or {})

    bloqueadas, nuevas, levantadas, ok_n, en_campana = {}, [], [], 0, 0
    for p in productos:
        pid = p.get("id")
        if not pid or not p.get("price_usd"):
            continue
        o = p.get("offer")
        normal = float(p["price_usd"])
        cobrado = float(o["price_usd"]) if o and o.get("price_usd") else normal
        if pid not in piezas:
            piezas[pid] = sembrar(p)
        apuntar(piezas[pid], TODAY, normal, cobrado)
        piezas[pid] = recortar(piezas[pid], TODAY)
        if not o:
            continue
        en_campana += 1
        ok, motivo, valida = comprobar(piezas[pid], TODAY, o.get("ref_price_usd"), min_dias)
        if o.get("ref_price_usd") is None and pid in bloq_prev:
            # ya estaba quitado: vuelve solo si ahora sí se cumple
            if ok:
                levantadas.append(pid)
                ok_n += 1
            else:
                bloqueadas[pid] = {"motivo": motivo, "desde": bloq_prev[pid].get("desde", TODAY)}
            continue
        if ok:
            ok_n += 1
            continue
        quitar_tachado(o)
        bloqueadas[pid] = {"motivo": motivo, "desde": (bloq_prev.get(pid) or {}).get("desde", TODAY)}
        if pid not in bloq_prev:
            nuevas.append(pid)

    # lo que el motor de la tienda debe respetar mientras tanto
    if bloqueadas or levantadas or bloq_prev:
        cambios = {pid for pid in bloqueadas}
        if nuevas:
            save_json("products.json", pd)
            idx = load_json("index.json", None)
            if isinstance(idx, dict) and isinstance(idx.get("products"), list):
                tocado = False
                for q in idx["products"]:
                    if q.get("id") in cambios and q.get("offer") and q["offer"].get("ref_price_usd") is not None:
                        quitar_tachado(q["offer"])
                        tocado = True
                if tocado:
                    save_json("index.json", idx)

    hist = {"actualizado": TODAY, "nota": "Precio diario por pieza en tramos [desde, hasta, precio normal, precio cobrado]; "
                                          "base de la comprobación del precio tachado (FTC y Ómnibus).",
            "piezas": piezas}
    save_json(HIST, hist)
    metricas = {"en_campana": en_campana, "tachado_ok": ok_n, "sin_tachado": len(bloqueadas), "nuevas_sin_tachado": len(nuevas),
                "tachado_recuperado": len(levantadas), "piezas_en_historial": len(piezas)}
    guardar(NOMBRE, metricas, {"bloqueadas": bloqueadas, "minimo_dias_cobrado": min_dias, "ventana_dias": VENTANA})
    log(f"{en_campana} piezas en campaña · {ok_n} con tachado válido · {len(bloqueadas)} sin tachado "
        f"({len(nuevas)} nuevas) · {len(levantadas)} recuperan el tachado")

    if nuevas:
        ejemplo = bloqueadas[nuevas[0]]["motivo"]
        msg = (f"🏷️ Precio tachado: quité el «antes» de {len(nuevas)} piezas en campaña porque aún no se cobró el tiempo "
               f"exigido a ese precio (ej.: {ejemplo}). El precio que paga el cliente no cambia y el tachado vuelve solo cuando se cumpla.")
        print("[aviso] " + msg)
        if avisar:
            notify(msg)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        import traceback
        traceback.print_exc()
        sys.exit(0)
