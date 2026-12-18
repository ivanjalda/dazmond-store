#!/usr/bin/env python3
"""
DAZMOND — Revisor de enlaces de pago. Cada día. SOLO LEE de Stripe (únicamente peticiones GET).

Para cada producto a la venta comprueba, con la clave que ya está en los secretos:
  1. que el enlace de pago sigue ACTIVO (si no, el cliente no puede comprar);
  2. que su PRECIO (en dólares) es el mismo que muestra la web (el de oferta, si hay campaña);
  3. que PIDE LA TALLA cuando la pieza tiene tallas.
Jamás crea, cambia ni desactiva nada en Stripe: arreglar un problema necesita permiso del dueño.

Cuida los límites de Stripe: pausa entre peticiones, como máximo 300 enlaces por vuelta,
caché por enlace con fecha (lo que estaba bien se vuelve a mirar a los 7 días) y se empieza por
los productos más vistos y los más recientes.
Guarda data/enlaces_pago.json (el repositorio es público: solo ids de producto, estado y diferencias;
nunca ventas ni datos de clientes) y avisa por Telegram solo de problemas NUEVOS.
"""

import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import NOW, TODAY, env, load_json, notify, save_json, stripe  # noqa: E402

ARCHIVO = "enlaces_pago.json"
MAX_POR_VUELTA = 600  # 16/12/2026: más enlaces por vuelta (Merchant Center: nada que no se pueda comprar)
PAUSA = 0.25            # segundos entre peticiones (Stripe aguanta mucho más)
REVISAR_OK_CADA = 3     # días antes de volver a mirar un enlace que estaba bien
MAX_LINEAS_AVISO = 10
PROBLEMAS = ("inactivo", "precio", "sin_talla", "no_existe")
TEXTO = {"inactivo": "enlace desactivado", "precio": "precio distinto al de la web",
         "sin_talla": "no pide la talla", "no_existe": "el enlace ya no existe"}


def log(m):
    print(f"[enlaces de pago] {m}", flush=True)


def leer(path):
    """ÚNICA puerta a Stripe de este script: siempre GET (lectura)."""
    return stripe(path, method="GET")


def cents(x):
    return int(round(float(x) * 100))


def tallas_de(p):
    return [s for s in (p.get("sizes") or []) if re.sub(r"[^A-Za-z0-9]", "", str(s))]


def enlaces_de(p):
    """Enlaces a revisar de un producto: (id_enlace, tipo, precio_esperado_en_centavos)."""
    out = []
    if p.get("stripe_link_id"):
        out.append((p["stripe_link_id"], "normal", cents(p["price_usd"])))
    if p.get("offer") and p.get("stripe_offer_link_id") and p["offer"].get("price_usd"):
        out.append((p["stripe_offer_link_id"], "oferta", cents(p["offer"]["price_usd"])))
    return out


def a_la_venta(p):
    return not p.get("hidden") and p.get("available", True) and (p.get("price_usd") or 0) > 0


def prioridad(p, analitica):
    """Menor = antes: más vistos, más ventas, más recientes."""
    a = (analitica.get("products") or {}).get(p["id"], {})
    return (-(a.get("views") or 0) - 10 * (a.get("sales_30d") or 0),
            "".join(chr(255 - ord(c)) for c in str(p.get("created", ""))[:10]),
            p.get("rank") or 10 ** 6)


def analizar(enlace, esperado, con_talla):
    """Compara un enlace de Stripe con lo que muestra la web. Devuelve (estado, detalle)."""
    if not enlace.get("active"):
        return "inactivo", ""
    lineas = (enlace.get("line_items") or {}).get("data") or []
    if not lineas:
        return "error", "Stripe no devolvió el precio"
    price = lineas[0].get("price") or {}
    real, moneda = price.get("unit_amount"), (price.get("currency") or "").lower()
    if real != esperado or moneda != "usd":
        return "precio", f"web ${esperado / 100:.2f} · Stripe " + (f"{real / 100:.2f} {moneda.upper()}" if real is not None else "sin precio")
    if con_talla and not any(c.get("key") == "talla" for c in enlace.get("custom_fields") or []):
        return "sin_talla", ""
    return "ok", ""


def revisar_enlace(lid, esperado, con_talla):
    try:
        e = leer(f"/payment_links/{lid}?expand[]=line_items")
    except RuntimeError as ex:
        txt = str(ex)
        if "HTTP 404" in txt or "No such payment_link" in txt:
            return "no_existe", ""
        if "HTTP 401" in txt or "HTTP 403" in txt:
            raise
        return "error", txt[:80]
    except Exception as ex:
        return "error", str(ex)[:80]
    return analizar(e, esperado, con_talla)


def main(productos=None, cache_path=ARCHIVO, pausa=PAUSA):
    if not env("STRIPE_SECRET_KEY"):
        log("Sin clave de Stripe: nada que revisar.")
        return 0
    productos = productos if productos is not None else load_json("products.json", {"products": []}).get("products", [])
    analitica = load_json("store_analytics.json", {})
    st = load_json(cache_path, {"enlaces": {}})
    cache = st.get("enlaces", {})

    pendientes, vigentes = [], set()
    # también las piezas que el vigilante ocultó por su enlace: así se sabe cuándo vuelven a poder venderse
    por_enlace = {k for k, v in (load_json("vigilante.json", {}).get("hidden") or {}).items() if v == "enlace de pago desactivado"}
    for p in sorted([p for p in productos if a_la_venta(p) or p["id"] in por_enlace], key=lambda p: prioridad(p, analitica)):
        for lid, tipo, esperado in enlaces_de(p):
            vigentes.add(lid)
            c = cache.get(lid) or {}
            reciente = c.get("estado") == "ok" and c.get("revisado") and \
                (NOW.date() - NOW.fromisoformat(c["revisado"] + "T00:00:00+00:00").date()).days < REVISAR_OK_CADA
            if not reciente:
                pendientes.append((lid, p, tipo, esperado))
    # los enlaces con problema se vuelven a mirar siempre (para saber si ya se arreglaron), primero
    pendientes.sort(key=lambda x: 0 if (cache.get(x[0]) or {}).get("estado") in PROBLEMAS else 1)
    lote = pendientes[:MAX_POR_VUELTA]

    nuevos, hechos, errores = [], 0, 0
    for lid, p, tipo, esperado in lote:
        try:
            estado, detalle = revisar_enlace(lid, esperado, bool(tallas_de(p)))
        except RuntimeError as ex:
            log(f"Stripe rechaza la clave ({str(ex)[:60]}): paro la revisión.")
            break
        hechos += 1
        errores += estado == "error"
        previo = cache.get(lid) or {}
        ya_avisado = previo.get("estado") == estado and previo.get("avisado")
        cache[lid] = {"producto": p["id"], "tipo": tipo, "estado": estado, "revisado": TODAY}
        if detalle:
            cache[lid]["detalle"] = detalle
        if estado in PROBLEMAS:
            cache[lid]["avisado"] = True
            if not ya_avisado:
                nuevos.append((p, tipo, estado, detalle))
        time.sleep(pausa)

    cache = {k: v for k, v in cache.items() if k in vigentes}  # fuera lo que ya no está a la venta
    problemas = [{"producto": v["producto"], "tipo": v["tipo"], "estado": v["estado"],
                  **({"detalle": v["detalle"]} if v.get("detalle") else {})}
                 for v in cache.values() if v["estado"] in PROBLEMAS]
    st = {"actualizado": NOW.strftime("%Y-%m-%d %H:%M"), "enlaces": cache,
          "resumen": {"enlaces_vigentes": len(vigentes), "revisados_hoy": hechos, "pendientes": max(0, len(pendientes) - hechos),
                      "con_problema": len(problemas), "errores_de_lectura": errores,
                      "nota": "Solo lectura. Arreglar un enlace de pago requiere permiso del dueño."},
          "problemas": problemas}
    save_json(cache_path, st)
    log(f"{hechos} enlaces revisados · {len(problemas)} con problema ({len(nuevos)} nuevos) · {st['resumen']['pendientes']} pendientes")
    if nuevos:
        notify(mensaje(nuevos, len(problemas)))
    return 0


def mensaje(nuevos, total):
    lineas = [f"💳 Enlaces de pago · {len(nuevos)} problema(s) nuevo(s) (en total {total}):"]
    for p, tipo, estado, detalle in nuevos[:MAX_LINEAS_AVISO]:
        extra = f" ({detalle})" if detalle else ""
        lineas.append(f"• {p.get('name_es') or p['id']} [{'oferta' if tipo == 'oferta' else 'normal'}]: {TEXTO[estado]}{extra}")
    if len(nuevos) > MAX_LINEAS_AVISO:
        lineas.append(f"… y {len(nuevos) - MAX_LINEAS_AVISO} más (están en data/enlaces_pago.json).")
    lineas.append("Solo he mirado: no he tocado nada en Stripe. Arreglarlo necesita tu permiso.")
    return "\n".join(lineas)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        log(f"fallo inesperado: {str(e)[:200]}")
        sys.exit(0)
