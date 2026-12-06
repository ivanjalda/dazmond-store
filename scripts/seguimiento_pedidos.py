#!/usr/bin/env python3
"""
SEGUIMIENTO DE PEDIDOS DAZMOND — después de la venta, todo solo.

Cada hora mira los pedidos pagados de los últimos 30 días que ya se mandaron al taller:
  · Printify y Printful: pregunta al taller cómo va. En cuanto hay número de seguimiento,
    manda al cliente un correo elegante de DAZMOND (español e inglés) con el enlace para seguir
    su paquete, y te avisa por Telegram.
  · Si el taller cancela o tiene un problema con el pedido, te avisa por Telegram al momento.
  · InterestPrint y pedidos hechos a mano no dan seguimiento automático: a los 7 días sin noticias
    te llega un recordatorio (una vez) para que mires el número en el panel del taller.
Nada de datos de clientes se guarda en el repositorio (es público): la marca de «ya avisado»
se guarda en el propio pago de Stripe.
"""

import json
import os
import sys
import urllib.error
import urllib.request
from datetime import timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import NOW, brevo, env, load_json, notify, printify, printify_shop_id, stripe  # noqa: E402

FLAG = "dazmond_enviado"
SEG = "dazmond_seguimiento"
SIN_SEGUIMIENTO_DIAS = 7


def log(m):
    print(f"[seguimiento] {m}", flush=True)


def pf(path, token, store=None):
    h = {"Authorization": f"Bearer {token}", "User-Agent": "dazmond-bot"}
    if store:
        h["X-PF-Store-Id"] = str(store)
    try:
        with urllib.request.urlopen(urllib.request.Request("https://api.printful.com" + path, headers=h),
                                    timeout=60) as r:
            return json.loads(r.read()).get("result") or {}
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Printful {path}: {e.code}")


def estado(destino, cfg):
    """Devuelve (estado, [(transportista, número, url)])."""
    kind, _, oid = destino.partition(":")
    if kind == "printify" and oid and oid != "None":
        o = printify(f"/shops/{printify_shop_id()}/orders/{oid}.json") or {}
        envios = [(s.get("carrier") or "", s.get("number") or "", s.get("url") or "") for s in o.get("shipments") or []]
        return o.get("status") or "", envios
    if kind in ("printful", "printful-api") and oid and oid != "None":
        if kind == "printful":
            o = pf(f"/orders/{oid}", env("PRINTFUL_TOKEN"))
        else:
            store = (cfg.get("fabrica_printful") or {}).get("store_id") or "19171257"
            o = pf(f"/orders/{oid}", env("PRINTFUL_TOKEN_API"), store)
        envios = [(s.get("carrier") or "", s.get("tracking_number") or "", s.get("tracking_url") or "")
                  for s in o.get("shipments") or []]
        return o.get("status") or "", envios
    return "", []


def correo(cfg, email, nombre, producto, envios):
    nl = cfg.get("newsletter") or {}
    remitente = nl.get("sender_email") or "orders@dazmond.com"
    filas = "".join(
        f'<p style="margin:6px 0"><b>{c or "Envío"}</b> · {n} · <a href="{u}" style="color:#b08d57">Seguir mi paquete / Track my parcel</a></p>'
        for c, n, u in envios if n or u)
    html = f"""<div style="background:#0b0b0b;padding:32px 0;font-family:Georgia,serif">
<div style="max-width:560px;margin:0 auto;background:#111;color:#eee;padding:32px;border:1px solid #2a2a2a">
<img src="https://dazmond.com/assets/brand/logo-512.jpg" alt="DAZMOND &amp; Co." style="height:64px;display:block;margin:0 auto 18px">
<h2 style="text-align:center;letter-spacing:4px;color:#d4b27a;font-weight:normal">TU PEDIDO ESTÁ EN CAMINO</h2>
<p>Hola {nombre or ''},</p>
<p>Tu pieza <b>{producto}</b> ya ha salido del taller y viaja hacia ti.</p>
{filas}
<hr style="border:none;border-top:1px solid #2a2a2a;margin:24px 0">
<p style="color:#aaa"><i>Your order is on its way.</i> Your <b>{producto}</b> has left our atelier. Use the link above to track it.</p>
<p style="color:#888;font-size:12px;margin-top:24px">¿Dudas? / Questions? support@dazmond.com · dazmond.com</p>
</div></div>"""
    brevo("/smtp/email", {"sender": {"name": "DAZMOND & Co.", "email": remitente},
                          "to": [{"email": email, "name": nombre or email}],
                          "subject": "Tu pedido DAZMOND está en camino · Your order is on its way",
                          "htmlContent": html})


def main():
    if not env("STRIPE_SECRET_KEY"):
        return 0
    cfg = load_json("config.json", {})
    products = {p["id"]: p for p in load_json("products.json", {"products": []}).get("products", [])}
    since = int((NOW - timedelta(days=30)).timestamp())
    por_enlace = {p.get("stripe_link_id"): pid for pid, p in products.items() if p.get("stripe_link_id")}
    sesiones, after = [], None
    for _ in range(10):
        q = f"/checkout/sessions?limit=100&status=complete&created[gte]={since}"
        data = stripe(q + (f"&starting_after={after}" if after else ""))
        sesiones += data.get("data", [])
        if not data.get("has_more") or not data.get("data"):
            break
        after = data["data"][-1]["id"]
    avisados = revisados = 0
    for s in sesiones:
        if s.get("payment_status") != "paid" or not s.get("payment_intent"):
            continue
        pi_id = s["payment_intent"] if isinstance(s["payment_intent"], str) else s["payment_intent"]["id"]
        pi = stripe(f"/payment_intents/{pi_id}")
        meta = pi.get("metadata") or {}
        destino = meta.get(FLAG) or ""
        if not destino or meta.get(SEG) in ("enviado", "cancelado", "recordado") or destino in ("error-revisar", "en-curso"):
            continue
        pid = (s.get("metadata") or {}).get("dazmond_id") or por_enlace.get(s.get("payment_link") or "")
        if destino == "manual" or destino.startswith("interestprint:"):
            dias = (NOW.timestamp() - (s.get("created") or NOW.timestamp())) / 86400
            if dias >= SIN_SEGUIMIENTO_DIAS:
                p = products.get(pid) or {}
                taller = "InterestPrint" if destino.startswith("interestprint:") else (p.get("supplier") or "el taller")
                notify(f"📦 Recordatorio: el pedido de {p.get('name_es') or 'DAZMOND'} (referencia {s['id'][-12:]}) "
                       f"lleva {int(dias)} días. {taller} no da seguimiento automático: mira el número de seguimiento "
                       "en su panel y mándaselo al cliente.")
                try:
                    stripe(f"/payment_intents/{pi_id}", {f"metadata[{SEG}]": "recordado"})
                except Exception:
                    pass
            continue
        revisados += 1
        try:
            st, envios = estado(destino, cfg)
        except Exception as e:
            log(f"No pude consultar {destino.split(':')[0]}: {e}")
            continue
        p = products.get(pid) or {}
        producto = p.get("name_es") or p.get("name_en") or "DAZMOND"
        ref = s["id"][-12:]
        if st in ("canceled", "cancelled", "failed") and meta.get(SEG) != "cancelado":
            notify(f"⚠️ El taller ha marcado el pedido como «{st}»: {producto} (referencia {ref}). "
                   "Revísalo; si no se puede hacer, devuelve el dinero desde Stripe.")
            stripe(f"/payment_intents/{pi_id}", {f"metadata[{SEG}]": "cancelado"})
            continue
        if not any(n or u for _, n, u in envios):
            continue
        cd = s.get("customer_details") or {}
        email = cd.get("email")
        try:
            if email and env("BREVO_API_KEY"):
                correo(cfg, email, (cd.get("name") or "").split(" ")[0], producto, envios)
                notify(f"📦 Pedido enviado al cliente: {producto} (referencia {ref}). Le he mandado el correo con el seguimiento.")
            else:
                notify(f"📦 Pedido enviado: {producto} (referencia {ref}). Seguimiento: {envios[0][2] or envios[0][1]}")
            stripe(f"/payment_intents/{pi_id}", {f"metadata[{SEG}]": "enviado"})
            avisados += 1
        except Exception as e:
            log(f"No pude mandar el correo de seguimiento: {str(e)[:200]}")
    log(f"Pedidos revisados: {revisados} · clientes avisados del envío: {avisados}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
