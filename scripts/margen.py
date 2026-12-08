#!/usr/bin/env python3
"""
MOTOR DE MARGEN REAL — DAZMOND & Co. (una vez al día, solo lectura de datos propios).

Para cada pieza a la venta calcula el beneficio neto real con el precio que paga hoy el cliente
(el de la campaña si la hay): precio − coste del taller − envío en el peor caso − comisión de Stripe
(2,9 % + 0,30 $) − reserva del 5 % para devoluciones. Separa:
  · en pérdida (beneficio < 0) · margen bajo (< 10 % del precio) · sano.
Guarda data/margen.json (totales, lista de piezas en pérdida o con margen bajo, histórico de 30 días) y
rehace yarvis/propuestas/precios_suelo.csv con el precio mínimo para ganar al menos un 10 %.
NUNCA cambia precios ni Stripe: solo mide y propone. Avisa por Telegram solo si aparece alguna pieza
nueva vendiéndose con pérdida.
"""

import csv
import math
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import ROOT, load_json, notify, save_json  # noqa: E402

NOW = datetime.now(timezone.utc)
TODAY = NOW.strftime("%Y-%m-%d")
STRIPE_PCT, STRIPE_FIJO, DEVOL, OBJETIVO = 0.029, 0.30, 0.05, 0.10


def log(m):
    print(f"[margen] {m}", flush=True)


def precio_actual(p):
    return float((p.get("offer") or {}).get("price_usd") or p.get("price_usd") or 0)


def beneficio(p, precio):
    coste = float(p.get("cost_usd") or 0)
    envio = float(p.get("shipping_worst_usd") or p.get("shipping_usd") or 0)
    return precio - coste - envio - precio * (STRIPE_PCT + DEVOL) - STRIPE_FIJO


def suelo(p):
    """Precio mínimo (terminado en .99) para ganar al menos el 10 % después de todo."""
    coste = float(p.get("cost_usd") or 0)
    envio = float(p.get("shipping_worst_usd") or p.get("shipping_usd") or 0)
    s = (coste + envio + STRIPE_FIJO) / (1 - STRIPE_PCT - DEVOL - OBJETIVO)
    return math.floor(s) + 0.99 if s - math.floor(s) <= 0.99 else math.ceil(s) + 0.99


def main():
    data = load_json("products.json", {"products": []})
    venta = [p for p in data.get("products", []) if p.get("available") and not p.get("hidden")]
    perdida, bajo, sano, sin_datos = [], [], 0, 0
    filas = []
    for p in venta:
        if p.get("cost_usd") in (None, "", 0):
            sin_datos += 1
            continue
        pr = precio_actual(p)
        b = beneficio(p, pr)
        pct = b / pr if pr else 0
        fila = {"id": p["id"], "nombre": p.get("name_es") or p.get("name_en", ""), "precio": round(pr, 2),
                "beneficio": round(b, 2), "margen_pct": round(pct * 100, 1), "suelo": suelo(p),
                "campana": bool(p.get("offer"))}
        filas.append(fila)
        if b < 0:
            perdida.append(fila)
        elif pct < OBJETIVO:
            bajo.append(fila)
        else:
            sano += 1
    st = load_json("margen.json", {"historico": []})
    antes = {f["id"] for f in st.get("en_perdida", [])}
    nuevas = [f for f in perdida if f["id"] not in antes]
    med = sorted(f["margen_pct"] for f in filas)
    resumen = {"fecha": TODAY, "a_la_venta": len(venta), "sin_datos_de_coste": sin_datos, "en_perdida": len(perdida),
               "margen_bajo": len(bajo), "sanas": sano, "margen_mediano_pct": med[len(med) // 2] if med else None}
    corte = (NOW - timedelta(days=30)).strftime("%Y-%m-%d")
    hist = [h for h in st.get("historico", []) if h.get("fecha", "") >= corte and h.get("fecha") != TODAY] + [resumen]
    save_json("margen.json", {"resumen": resumen, "en_perdida": perdida[:300], "margen_bajo": bajo[:300], "historico": hist})
    # mismo formato que la propuesta de precios ya apuntada en autorizaciones (la leen otros motores)
    os.makedirs(os.path.join(ROOT, "yarvis", "propuestas"), exist_ok=True)
    por_id = {p["id"]: p for p in venta}
    with open(os.path.join(ROOT, "yarvis", "propuestas", "precios_suelo.csv"), "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["id", "producto", "proveedor", "precio_actual", "coste", "envio_peor", "suelo", "precio_propuesto",
                    "cambio", "beneficio_neto_propuesto", "nota"])
        for f in filas:
            p = por_id[f["id"]]
            coste = float(p.get("cost_usd") or 0)
            envio = float(p.get("shipping_worst_usd") or p.get("shipping_usd") or 0)
            crudo = (coste + envio + STRIPE_FIJO) / (1 - STRIPE_PCT - DEVOL - OBJETIVO)
            prop = f["suelo"]
            nota = "baja" if prop < f["precio"] - 0.005 else "sube" if prop > f["precio"] + 0.005 else "igual"
            w.writerow([f["id"], f["nombre"], p.get("supplier", ""), f["precio"], round(coste, 2), round(envio, 2),
                        round(crudo, 2), prop, round(prop - f["precio"], 2), round(beneficio(p, prop), 2), nota])
    log(f"{len(filas)} piezas medidas · en pérdida {len(perdida)} · margen bajo {len(bajo)} · sanas {sano} · "
        f"margen mediano {resumen['margen_mediano_pct']} %")
    if nuevas:
        notify(f"💸 Margen DAZMOND: {len(nuevas)} pieza(s) se venden hoy con pérdida (no cambio nada; propuesta de "
               "precio mínimo en yarvis/propuestas/precios_suelo.csv):\n"
               + "\n".join(f"· {f['nombre'][:40]} — {f['precio']} $ (pierde {abs(f['beneficio'])} $)" for f in nuevas[:10]))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        log(f"Error: {e}")
        sys.exit(0)
