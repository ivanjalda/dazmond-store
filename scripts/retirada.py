#!/usr/bin/env python3
"""
RETIRADA AUTOMÁTICA CON VETO — DAZMOND & Co. (la llama la limpieza del motor de la tienda cada hora).

Retira (oculta, sin borrar: archived = "sin ventas") solo lo que no funciona:
  · lo que lleva publicado ≥ N días (config cleanup.archive_no_sales_days, 90) y nunca se ha vendido, o
  · lo que lleva ≥ M días (cleanup.retirar_antiguo_dias, 180) y no ha vendido nada en los últimos 30 días.
Antes de retirar, te AVISA por Telegram con la lista y un botón «🚫 No retirar». Si no lo pulsas en
48 horas (cleanup.retirada_veto_horas), se retiran solas. Si lo pulsas, esas piezas se quedan y no se
vuelven a proponer hasta pasados 60 días.
Estado en data/retirada.json.
"""

import json
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import env, load_json, save_json, telegram  # noqa: E402

NOW = datetime.now(timezone.utc)
TODAY = NOW.strftime("%Y-%m-%d")
MAX_LOTE = 40


def log(m):
    print(f"[retirada] {m}", flush=True)


def _dias(fecha):
    try:
        return (NOW.date() - datetime.strptime(str(fecha)[:10], "%Y-%m-%d").date()).days
    except Exception:
        return 0


def candidata(p, stats, cfg):
    c = cfg.get("cleanup", {})
    nosale = int(c.get("archive_no_sales_days", 90) or 0)
    antiguo = int(c.get("retirar_antiguo_dias", 180) or 0)
    if not nosale or p.get("archived") or p.get("hidden") or str(p.get("supplier_id", "")).upper().startswith("DEMO-"):
        return None
    edad = _dias(p.get("created", TODAY))
    st = stats.get(p["id"], {})
    if st.get("sales_30d") or st.get("sales_today"):
        return None
    if edad >= nosale and not p.get("ever_sold"):
        return f"{edad} días sin ninguna venta"
    if antiguo and edad >= antiguo:
        return f"{edad} días publicada y sin ventas en el último mes"
    return None


def _boton(lote):
    return json.dumps({"inline_keyboard": [[{"text": "🚫 No retirar", "callback_data": f"veto:retiro:{lote}"[:64]}]]})


def proponer_y_retirar(plist, stats, cfg):
    """Devuelve la lista de productos retirados en esta vuelta."""
    c = cfg.get("cleanup", {})
    horas = int(c.get("retirada_veto_horas", 48))
    st = load_json("retirada.json", {"lotes": {}, "vetados": {}})
    vetados = st.setdefault("vetados", {})
    lotes = st.setdefault("lotes", {})
    por_id = {p["id"]: p for p in plist}
    # 1) lotes avisados hace más de X horas y sin veto: se retiran
    retirados = []
    for lote, v in list(lotes.items()):
        if v.get("estado") != "avisado":
            continue
        try:
            ts = datetime.fromisoformat(v["ts"])
        except Exception:
            continue
        if NOW - ts < timedelta(hours=horas):
            continue
        for pid in v.get("ids", []):
            p = por_id.get(pid)
            if p and not p.get("archived") and pid not in vetados and candidata(p, stats, cfg):
                p["archived"] = "sin ventas"
                p["hidden"], p["available"] = True, False
                retirados.append(p)
        v["estado"] = "retirado"
    # 2) candidatas nuevas: un aviso con botón de veto (como mucho uno al día)
    ya = {pid for v in lotes.values() if v.get("estado") == "avisado" for pid in v.get("ids", [])}
    limite_veto = (NOW - timedelta(days=60)).strftime("%Y-%m-%d")
    vetados = {k: f for k, f in vetados.items() if f >= limite_veto}
    st["vetados"] = vetados
    nuevas = []
    for p in plist:
        if p["id"] in ya or p["id"] in vetados:
            continue
        motivo = candidata(p, stats, cfg)
        if motivo:
            nuevas.append((p, motivo))
    if nuevas and TODAY not in lotes and env("TELEGRAM_CHAT_ID"):
        nuevas = nuevas[:MAX_LOTE]
        texto = (f"🧹 Propuesta de retirada DAZMOND ({len(nuevas)} piezas)\n"
                 f"No se venden y se ocultarán (sin borrar) dentro de {horas} h si no pulsas el botón:\n\n"
                 + "\n".join(f"· {(p.get('name_es') or p['id'])[:45]} — {m}" for p, m in nuevas[:25])
                 + (f"\n… y {len(nuevas) - 25} más" if len(nuevas) > 25 else ""))
        res = None
        try:
            res = telegram("sendMessage", {"chat_id": env("TELEGRAM_CHAT_ID"), "text": texto[:3900],
                                           "reply_markup": _boton(TODAY), "disable_web_page_preview": "true"})
        except Exception as e:
            log(f"No pude avisar: {e}")
        if res and res.get("ok"):
            lotes[TODAY] = {"ts": NOW.isoformat(timespec="minutes"), "estado": "avisado",
                            "ids": [p["id"] for p, _ in nuevas]}
            log(f"Aviso de retirada enviado: {len(nuevas)} piezas")
    # limpieza del histórico
    corte = (NOW - timedelta(days=120)).strftime("%Y-%m-%d")
    st["lotes"] = {k: v for k, v in lotes.items() if k >= corte}
    save_json("retirada.json", st)
    return retirados


def vetar(lote):
    """Botón 🚫 No retirar: las piezas de ese aviso se quedan en la tienda."""
    st = load_json("retirada.json", {"lotes": {}, "vetados": {}})
    v = st.get("lotes", {}).get(lote)
    if not v:
        return "Ese aviso ya no existe", False
    ya_retiradas = v.get("estado") == "retirado"
    v["estado"] = "vetado"
    ids = set(v.get("ids", []))
    for pid in ids:
        st.setdefault("vetados", {})[pid] = TODAY
    save_json("retirada.json", st)
    if ya_retiradas:  # llegaste tarde: vuelven a la tienda
        prods = load_json("products.json", {"products": []})
        for p in prods.get("products", []):
            if p.get("id") in ids and p.get("archived") == "sin ventas":
                p.pop("archived", None)
                p["hidden"], p["available"] = False, True
        save_json("products.json", prods)
        try:
            from autonomous_store_engine import write_web_files
            write_web_files(prods.get("products", []))
        except Exception as e:
            log(f"La web se rehace en la próxima vuelta: {e}")
        return "↩️ Ya se habían retirado: vuelven a la tienda", True
    return "🚫 No se retiran", True
