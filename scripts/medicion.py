#!/usr/bin/env python3
"""
MEDICIÓN COMERCIAL DAZMOND® (v2) — cifras reales, sin datos personales.

Cada hora:
  1. Lee de Firebase lo que cuenta la web (stats/m2_AAAAMMDD), separando clientes reales, pruebas e internas:
     visitantes únicos del día, visitantes nuevos, sesiones, páginas vistas, fichas, carritos, «pagar»,
     procedencia, dispositivo, idioma y zona horaria (aprox. del país), y productos por paso.
  2. Lee de Stripe (solo lectura) las sesiones de pago de productos DAZMOND (las que llevan dazmond_id):
     abiertas, con pago intentado, completadas y realmente cobradas (sin devolución). Solo modo real (livemode).
  3. Guarda en data/medicion/resumen.json SOLO las cifras de la web (el repositorio es público):
     las cifras de Stripe no se guardan en archivos ni en los registros; solo van a tu Telegram.
  4. Una vez al día (a partir de las 20:00 UTC = 21:00 en España) te manda el informe por Telegram.
Las cifras de antes del arranque de esta medición no se mezclan (no estaban filtradas).
"""

import json
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import ROOT, env, load_json, save_json, stripe, telegram  # noqa: E402

NOW = datetime.now(timezone.utc)
INICIO = "20261205"  # día en que empezó la medición filtrada (v2)
PASOS = ("ficha", "carrito", "pagar")


def log(m):
    print(f"[medición] {m}", flush=True)


def firestore_doc(cfg, doc_id):
    fb = cfg.get("firebase") or {}
    url = (f"https://firestore.googleapis.com/v1/projects/{fb.get('projectId')}/databases/(default)/documents/"
           f"stats/{doc_id}?key={fb.get('apiKey')}")
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            data = json.loads(r.read())
    except Exception:
        return {}
    campos = (((data.get("fields") or {}).get("views") or {}).get("mapValue") or {}).get("fields") or {}
    return {k: int(v.get("integerValue") or v.get("doubleValue") or 0) for k, v in campos.items()}


def web_dia(cfg, day):
    """Cifras de la web de un día, por grupo: real / prueba / interno."""
    raw = firestore_doc(cfg, f"m2_{day}")
    out = {}
    for key, n in raw.items():
        grupo, _, resto = key.partition("__")
        g = out.setdefault(grupo, {"tot": {}, "src": {}, "dev": {}, "lang": {}, "tz": {},
                                   "item_ficha": {}, "item_carrito": {}, "item_pagar": {}, "item_intento": {}})
        partes = resto.split("__", 1)
        if len(partes) == 2 and partes[0] in g:
            g[partes[0]][partes[1]] = g[partes[0]].get(partes[1], 0) + n
        else:
            g["tot"][resto] = g["tot"].get(resto, 0) + n
    return out


def sumar(dias):
    tot = {"tot": {}, "src": {}, "dev": {}, "lang": {}, "tz": {}, "item_ficha": {}, "item_carrito": {}, "item_pagar": {}, "item_intento": {}}
    for d in dias:
        for sec, vals in d.items():
            for k, v in vals.items():
                tot[sec][k] = tot[sec].get(k, 0) + v
    return tot


def stripe_dazmond(desde_ts, productos, propios):
    """Sesiones de pago de DAZMOND (solo lectura). Devuelve contadores; nada se guarda."""
    res = {"abiertas": 0, "intentadas": 0, "completadas": 0, "cobradas": 0, "importe": 0.0, "pruebas_propias": 0,
           "por_producto": {}}
    after = None
    for _ in range(20):
        q = f"/checkout/sessions?limit=100&created[gte]={desde_ts}"
        data = stripe(q + (f"&starting_after={after}" if after else ""))
        lote = data.get("data", [])
        for s in lote:
            pid = (s.get("metadata") or {}).get("dazmond_id")
            if not pid or (productos and pid not in productos) or not s.get("livemode", True):
                continue  # no es de DAZMOND o es de modo prueba de Stripe
            email = ((s.get("customer_details") or {}).get("email") or "").lower()
            if email and email in propios:
                res["pruebas_propias"] += 1
                continue
            res["abiertas"] += 1
            if s.get("payment_intent"):
                res["intentadas"] += 1
            if s.get("status") == "complete":
                res["completadas"] += 1
                pi = s.get("payment_intent")
                pi_id = pi if isinstance(pi, str) else (pi or {}).get("id")
                if s.get("payment_status") == "paid" and pi_id:
                    p = stripe(f"/payment_intents/{pi_id}?expand[]=latest_charge")
                    ch = p.get("latest_charge") or {}
                    if p.get("status") == "succeeded" and not ch.get("refunded"):
                        res["cobradas"] += 1
                        res["importe"] += (s.get("amount_total") or 0) / 100
                        res["por_producto"][pid] = res["por_producto"].get(pid, 0) + 1
        if not data.get("has_more") or not lote:
            break
        after = lote[-1]["id"]
    return res


def pct(a, b):
    return f"{(100.0 * a / b):.1f} %" if b else "—"


def nombre_de(productos, k):
    """La web guarda el id en minúsculas y cortado a 40 letras: se busca el producto que encaja."""
    if k in productos:
        return productos[k].get("name_es", k)
    c = [p for pid, p in productos.items() if pid.lower()[:40] == str(k).lower()[:40]]
    return c[0].get("name_es", k) if len(c) == 1 else k


def top(d, n=5):
    return sorted(d.items(), key=lambda x: -x[1])[:n]


def main():
    cfg = load_json("config.json", {})
    productos = {p["id"]: p for p in load_json("products.json", {"products": []}).get("products", [])}
    hoy = NOW.strftime("%Y%m%d")
    dias7 = [(NOW - timedelta(days=i)).strftime("%Y%m%d") for i in range(7)]
    dias7 = [d for d in dias7 if d >= INICIO]
    por_dia = {d: web_dia(cfg, d) for d in dias7}
    real_hoy = (por_dia.get(hoy) or {}).get("real") or sumar([])
    real_7 = sumar([v.get("real", {}) for v in por_dia.values() if v.get("real")])
    otros = {g: sum(sum((v.get(g) or {}).get("tot", {}).get(k, 0) for k in ("paginas",)) for v in por_dia.values())
             for g in ("prueba", "interno")}

    def bloque(t):
        tt = t["tot"]
        return {"visitantes": tt.get("visitantes", 0), "visitantes_nuevos": tt.get("visitantes_nuevos", 0),
                "sesiones": tt.get("sesiones", 0), "paginas": tt.get("paginas", 0), "fichas": tt.get("fichas", 0),
                "carritos": tt.get("carritos", 0), "pagar_web": tt.get("pagar_web", 0),
                "intentos_sin_talla": tt.get("intentos_talla", 0),
                "sesiones_con_ficha": tt.get("ses_ficha", 0), "sesiones_con_carrito": tt.get("ses_carrito", 0),
                "sesiones_con_pagar": tt.get("ses_pagar", 0),
                "procedencia": dict(top(t["src"], 20)), "dispositivo": t["dev"], "idioma": dict(top(t["lang"], 10)),
                "zona_horaria": dict(top(t["tz"], 15)),
                "productos_mas_vistos": [[nombre_de(productos, k), v] for k, v in top(t["item_ficha"], 10)],
                "productos_en_carrito": [[nombre_de(productos, k), v] for k, v in top(t["item_carrito"], 10)],
                "productos_a_pagar": [[nombre_de(productos, k), v] for k, v in top(t["item_pagar"], 10)]}

    resumen = {"actualizado": NOW.strftime("%Y-%m-%d %H:%M UTC"), "desde": INICIO,
               "hoy": bloque(real_hoy), "ultimos_7_dias": bloque(real_7),
               "excluido": {"paginas_de_pruebas": otros["prueba"], "paginas_internas": otros["interno"]},
               "nota": "Solo clientes reales. Robots, pruebas (?prueba=1) e internas (?interno=1) van aparte. "
                       "Las cifras de pagos de Stripe no se publican aquí: llegan solo por Telegram."}
    os.makedirs(os.path.join(ROOT, "data", "medicion"), exist_ok=True)
    save_json("medicion/resumen.json", resumen)
    log(f"Resumen web actualizado ({len(por_dia)} días con medición filtrada).")

    # Informe diario por Telegram (una vez al día, desde las 20:00 UTC)
    st = load_json("medicion/estado.json", {})
    forzar = os.environ.get("MEDICION_INFORME_AHORA") == "1"
    primero = not st.get("primer_informe")  # el primero sale nada más activar la medición
    if not forzar and not primero and (NOW.hour < 20 or st.get("ultimo_informe") == hoy):
        return 0
    propios = {e.lower() for e in [cfg.get("contact_email"), "community16jalda@gmail.com"] + list(
        (cfg.get("medicion") or {}).get("correos_propios", [])) if e}
    try:
        desde_ts = int(datetime.strptime(max(INICIO, hoy), "%Y%m%d")
                       .replace(tzinfo=timezone.utc).timestamp())
        sp_dia = stripe_dazmond(desde_ts, productos, propios) if env("STRIPE_SECRET_KEY") else None
        desde7 = int(datetime.strptime(min(dias7) if dias7 else INICIO, "%Y%m%d").replace(tzinfo=timezone.utc).timestamp())
        sp_7 = stripe_dazmond(desde7, productos, propios) if env("STRIPE_SECRET_KEY") else None
        log("Stripe leído correctamente (las cifras solo van a Telegram).")
    except Exception as e:
        sp_dia = sp_7 = None
        log(f"No pude leer Stripe: {type(e).__name__}")
    h, s = resumen["hoy"], resumen["ultimos_7_dias"]

    def linea_fuentes(b):
        return ", ".join(f"{k} {v}" for k, v in list(b["procedencia"].items())[:6]) or "sin datos todavía"

    def stripe_txt(sp):
        if sp is None:
            return "Stripe: no disponible ahora"
        return (f"Pago abierto {sp['abiertas']} · intentado {sp['intentadas']} · completado {sp['completadas']} · "
                f"cobrado {sp['cobradas']} ({sp['importe']:.2f})")

    ventas7 = sp_7["cobradas"] if sp_7 else 0
    msg = (("🟢 Medición activada. Primer informe (cifras desde hoy):\n\n" if primero else "") +
           f"📊 DAZMOND · Medición del día {NOW:%d/%m}\n"
           f"(solo clientes reales; robots, pruebas e internas excluidos)\n\n"
           f"HOY\n"
           f"👥 Visitantes {h['visitantes']} (nuevos {h['visitantes_nuevos']}) · sesiones {h['sesiones']} · páginas {h['paginas']}\n"
           f"🔎 Fichas vistas {h['fichas']} · 🛒 añadidos al carrito {h['carritos']} · 💳 pulsan pagar {h['pagar_web']}\n"
           f"💰 {stripe_txt(sp_dia)}\n"
           f"🌍 Procedencia: {linea_fuentes(h)}\n"
           f"📱 Dispositivos: {', '.join(f'{k} {v}' for k, v in h['dispositivo'].items()) or 'sin datos'}\n\n"
           f"ÚLTIMOS 7 DÍAS\n"
           f"👥 Visitantes {s['visitantes']} · sesiones {s['sesiones']} · fichas {s['fichas']} · carrito {s['carritos']} · pagar {s['pagar_web']}\n"
           f"💰 {stripe_txt(sp_7)}\n"
           f"📈 Conversión (ventas cobradas / sesiones): {pct(ventas7, s['sesiones'])}\n"
           f"🚪 Embudo por sesiones: ficha {s['sesiones_con_ficha']} → carrito {s['sesiones_con_carrito']} → pagar {s['sesiones_con_pagar']}\n"
           f"⭐ Más vistos: {'; '.join(f'{n[:28]} ({v})' for n, v in s['productos_mas_vistos'][:3]) or 'sin datos'}\n")
    if sp_7 and sp_7["abiertas"] and abs(sp_7["abiertas"] - s["pagar_web"]) > max(3, 0.5 * sp_7["abiertas"]):
        msg += "\n⚠️ Los «pagar» de la web y los pagos abiertos en Stripe no cuadran: lo reviso."
    if (NOW.strftime("%Y%m%d") < "20261212"):
        msg += "\n🧪 Medición en prueba los primeros 7 días."
    try:
        telegram("sendMessage", {"chat_id": env("TELEGRAM_CHAT_ID"), "text": msg[:3900]})
        if primero:
            st["primer_informe"] = NOW.strftime("%Y-%m-%d %H:%M UTC")
        else:
            st["ultimo_informe"] = hoy
        save_json("medicion/estado.json", st)
        log("Informe diario enviado por Telegram.")
    except Exception as e:
        log(f"No pude mandar el informe: {type(e).__name__}")
    return 0


if __name__ == "__main__":
    sys.exit(main() or 0)
