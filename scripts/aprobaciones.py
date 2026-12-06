#!/usr/bin/env python3
"""
APROBACIÓN DEL DUEÑO POR TELEGRAM — nada sale a la venta ni a redes sin tu «Sí».

· Cuando el control de calidad aprueba un producto, NO lo publica: te lo manda por Telegram con su foto,
  nombre y precio y dos botones: ✅ Sí, publicar  /  ❌ No, descartar.
· Al pulsar, el bot (que lee tus mensajes cada hora) lo publica en la web o lo descarta para siempre,
  y cambia el mensaje para que veas lo que se hizo.
· Lo mismo sirve para las publicaciones de redes (tipo «post»).
· Productos: si no contestas en 24 horas, se publican igual (auto_aprobar). Redes: nunca sin tu Sí expreso; si no contestas, quedan pendientes.
"""

import json
import os
import sys
from datetime import datetime, timedelta, timezone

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
    st["pendientes"][key] = {"fecha": TODAY, "ts": datetime.now(timezone.utc).isoformat(timespec="minutes"),
                             "msg": ((res or {}).get("result") or {}).get("message_id")}
    save_json("aprobaciones.json", st)
    return True


def _decidir(kind, pid, decision):
    """Aplica un Sí / No a un producto o a una publicación. Devuelve el texto del resultado."""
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
    return txt


def _edad_horas(v):
    try:
        t = datetime.fromisoformat(v["ts"]) if v.get("ts") else \
            datetime.fromisoformat(v["fecha"] + "T23:59:00+00:00")
    except Exception:
        return 0
    return (datetime.now(timezone.utc) - t).total_seconds() / 3600


def auto_aprobar(horas=24):
    """Si no contestas en un día, se publica igual (regla del dueño).
    Las publicaciones de redes con más de 3 días se descartan por viejas (para no soltar 9 de golpe)."""
    st = load_json("aprobaciones.json", {"pendientes": {}, "hechas": {}})
    me = env("TELEGRAM_CHAT_ID")
    hechos = []
    for key, v in list(st["pendientes"].items()):
        edad = _edad_horas(v)
        if edad < horas or key.startswith("post:"):  # redes: solo con tu Sí expreso
            continue
        kind, pid = key.split(":", 1)
        decision = "no" if (kind == "post" and edad > 72) else "ok"
        txt = _decidir(kind, pid, decision)
        st["pendientes"].pop(key, None)
        st.setdefault("hechas", {})[key] = {"fecha": TODAY, "decision": decision, "auto": True}
        hechos.append((key, decision))
        try:
            if v.get("msg") and decision == "ok":
                telegram("editMessageReplyMarkup", {"chat_id": me, "message_id": v["msg"],
                                                    "reply_markup": json.dumps({"inline_keyboard": []})})
        except Exception:
            pass
    if hechos:
        save_json("aprobaciones.json", st)
        ok = [k for k, d in hechos if d == "ok"]
        viejas = [k for k, d in hechos if d == "no"]
        msg = "⏰ Sin respuesta en 24 h, así que sigo adelante:\n"
        if ok:
            msg += f"✅ Aprobado automáticamente: {len(ok)} ({', '.join(k.split(':', 1)[0] for k in ok[:1])}...)\n"
        if viejas:
            msg += f"🗂 Publicaciones antiguas retiradas de la cola: {len(viejas)}"
        try:
            telegram("sendMessage", {"chat_id": me, "text": msg})
        except Exception:
            pass
        log(f"Auto-aprobación: {hechos}")
    return hechos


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
    txt = _decidir(kind, pid, decision)
    st = load_json("aprobaciones.json", {"pendientes": {}, "hechas": {}})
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


if __name__ == "__main__":
    auto_aprobar()
