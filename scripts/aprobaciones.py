#!/usr/bin/env python3
"""
APROBACIÓN DEL DUEÑO POR TELEGRAM — nada sale a la venta ni a redes sin tu «Sí».

· Cuando el control de calidad aprueba un producto, NO lo publica: te lo manda por Telegram con su foto,
  nombre y precio y dos botones: ✅ Sí, publicar  /  ❌ No, descartar.
· Al pulsar, el bot (que lee tus mensajes cada hora) lo publica en la web o lo descarta para siempre,
  y cambia el mensaje para que veas lo que se hizo.
· Lo mismo sirve para las publicaciones de redes (tipo «post»).
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import TODAY, env, load_json, save_json, telegram  # noqa: E402

MAX_ENVIOS = 10  # como mucho 10 avisos por vuelta para no llenarte el móvil


def log(m):
    print(f"[aprobación] {m}", flush=True)


def _botones(kind, pid):
    return json.dumps({"inline_keyboard": [[
        {"text": "✅ Sí, publicar", "callback_data": f"ok:{kind}:{pid}"[:64]},
        {"text": "❌ No, descartar", "callback_data": f"no:{kind}:{pid}"[:64]}]]})


def pedir(kind, pid, foto, texto):
    """Te manda la propuesta con botones. kind: 'prod' (producto) o 'post' (publicación de redes)."""
    st = load_json("aprobaciones.json", {"pendientes": {}, "hechas": {}})
    key = f"{kind}:{pid}"
    if key in st["pendientes"] or key in st["hechas"]:
        return False
    me = env("TELEGRAM_CHAT_ID")
    res = None
    try:
        if foto:
            res = telegram("sendPhoto", {"chat_id": me, "photo": foto, "caption": texto[:1000],
                                         "reply_markup": _botones(kind, pid)})
        if not res or not res.get("ok"):
            res = telegram("sendMessage", {"chat_id": me, "text": texto[:3900], "reply_markup": _botones(kind, pid)})
    except Exception as e:
        log(f"No pude enviar {key}: {e}")
        return False
    st["pendientes"][key] = {"fecha": TODAY, "msg": ((res or {}).get("result") or {}).get("message_id")}
    save_json("aprobaciones.json", st)
    return True


def callback(cq, me):
    """Respuesta a un botón pulsado en Telegram."""
    if str(((cq.get("message") or {}).get("chat") or {}).get("id")) != str(me):
        return
    data = cq.get("data") or ""
    try:
        decision, kind, pid = data.split(":", 2)
    except ValueError:
        return
    st = load_json("aprobaciones.json", {"pendientes": {}, "hechas": {}})
    key = f"{kind}:{pid}"
    txt = "Hecho"
    if kind == "prod":
        prods = load_json("products.json", {"products": []})
        p = next((x for x in prods.get("products", []) if x.get("id") == pid), None)
        if p:
            if decision == "ok":
                p["hidden"], p["hidden_reason"], p["available"] = False, None, True
                p.pop("archived", None)
                txt = "✅ Publicado en la tienda"
            else:
                p["hidden"], p["hidden_reason"], p["available"] = True, "descartado por el dueño", False
                p["archived"] = "descartado"
                txt = "❌ Descartado"
            save_json("products.json", prods)
            try:
                from autonomous_store_engine import write_web_files
                write_web_files(prods.get("products", []))
            except Exception as e:
                log(f"La web se rehace en la próxima vuelta: {e}")
    elif kind == "post":
        q = load_json("cola_redes.json", {"posts": {}})
        if pid in q.get("posts", {}):
            q["posts"][pid]["estado"] = "aprobado" if decision == "ok" else "descartado"
            save_json("cola_redes.json", q)
            txt = "✅ Se publicará en el próximo turno" if decision == "ok" else "❌ Descartada"
    st["pendientes"].pop(key, None)
    st.setdefault("hechas", {})[key] = {"fecha": TODAY, "decision": decision}
    save_json("aprobaciones.json", st)
    try:
        telegram("answerCallbackQuery", {"callback_query_id": cq.get("id"), "text": txt})
        msg = cq.get("message") or {}
        method = "editMessageCaption" if msg.get("photo") else "editMessageText"
        field = "caption" if msg.get("photo") else "text"
        old = msg.get("caption") or msg.get("text") or ""
        telegram(method, {"chat_id": me, "message_id": msg.get("message_id"), field: f"{old}\n\n{txt}"[:1000]})
    except Exception as e:
        log(f"No pude confirmar en Telegram: {e}")
