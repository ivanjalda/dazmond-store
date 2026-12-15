#!/usr/bin/env python3
"""
AVISOS Y BOTONES DEL DUEÑO EN TELEGRAM.

PRODUCTOS (tipo «prod»)
· Cuando el control de calidad aprueba un producto, NO lo publica: te lo manda por Telegram con su foto,
  nombre y precio y dos botones: ✅ Sí, publicar  /  ❌ No, descartar.
· Al pulsar, el bot (que lee tus mensajes cada hora) lo publica en la web o lo descarta para siempre,
  y cambia el mensaje para que veas lo que se hizo.
· Si no contestas en 24 horas, se publica igual (auto_aprobar).

PUBLICACIONES DE REDES (tipo «post») — regla nueva
· Primero las revisa solo el motor de revisión (revision_redes.py). Si algo falla, no salen y te llega
  un aviso corto con el motivo.
· Si están bien, te llega la vista previa con un solo botón: 🚫 No publicar.
· Si en 2 horas no lo pulsas, se publican solas en Instagram y Facebook y te llega el enlace.
· Si lo pulsas, se cancelan para siempre y el mensaje cambia a «Cancelada».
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


def _boton_veto(pid, tipo="post"):
    return json.dumps({"inline_keyboard": [[
        {"text": "🚫 No publicar", "callback_data": f"veto:{tipo}:{pid}"[:64]}]]})


def avisar_veto(pid, foto, texto, tipo="post"):
    """Vista previa de una publicación ya revisada (tipo «post» = redes, «journal» = artículo del Journal),
    con el botón 🚫 No publicar. Devuelve el número del mensaje de Telegram (o None si no se pudo enviar)."""
    me = env("TELEGRAM_CHAT_ID")
    res = None
    try:
        if foto:
            res = telegram("sendPhoto", {"chat_id": me, "photo": foto, "caption": texto[:1000],
                                         "reply_markup": _boton_veto(pid, tipo)})
        if not res or not res.get("ok"):
            res = telegram("sendMessage", {"chat_id": me, "text": texto[:3900], "reply_markup": _boton_veto(pid, tipo),
                                           "disable_web_page_preview": "true"})
    except Exception as e:
        log(f"No pude enviar la vista previa de {pid}: {e}")
        return None
    if not res or not res.get("ok"):
        return None
    return (res.get("result") or {}).get("message_id")


def _vetar(pid):
    """Botón 🚫 No publicar: la publicación se cancela para siempre (si aún no ha salido).
    Devuelve (texto para ti, si quedó cancelada)."""
    q = load_json("cola_redes.json", {"posts": {}})
    v = q.get("posts", {}).get(pid)
    if not v:
        return "Esa publicación ya no está en la cola", False
    if v.get("estado") in ("publicando", "publicado"):
        return "Ya estaba publicada: no se puede cancelar", False
    if v.get("estado") != "cancelado":
        v["estado"] = "cancelado"
        v["cancelado_ts"] = datetime.now(timezone.utc).isoformat(timespec="minutes")
        save_json("cola_redes.json", q)
    return "🚫 Cancelada", True


def pedir(kind, pid, foto, texto):
    """Te manda la propuesta de un producto con botones ✅ Sí / ❌ No (kind 'prod').
    Las publicaciones de redes usan avisar_veto()."""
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
    """Aplica un Sí / No a un producto (o a una publicación de redes de un aviso antiguo con ✅ / ❌).
    Devuelve el texto del resultado."""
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


def _pasa_filtro(pid):
    """True si el producto tiene el sello «gate: ok» de la calidad (o lo pasa ahora). Si el filtro lo rechaza, se oculta
    sin borrar y se quita de la lista de espera. Si no se puede verificar, espera (nunca sale sin verificar)."""
    try:
        import gate_producto as gate
        q = load_json("calidad.json", {"revisados": {}, "log": []})
        if (q.get("revisados", {}).get(pid) or {}).get("gate") == "ok":
            return True
        prods = load_json("products.json", {"products": []})
        p = next((x for x in prods.get("products", []) if x.get("id") == pid), None)
        if not p:
            return False
        gst = gate.cargar()
        vivos = [x for x in prods.get("products", []) if not x.get("hidden")]
        v = gate.veredicto(gst, p, vivos, gate.presupuesto_ia())
        gate.guardar(gst)
        if v["estado"] == "ok":
            q.setdefault("revisados", {}).setdefault(pid, {})["gate"] = "ok"
            save_json("calidad.json", q)
            return True
        if v["estado"] == "rechazado":
            p["hidden"], p["hidden_reason"], p["archived"], p["available"] = True, "gate: " + "; ".join(v["motivos"])[:150], "calidad", False
            save_json("products.json", prods)
            st = load_json("aprobaciones.json", {"pendientes": {}, "hechas": {}})
            st["pendientes"].pop(f"prod:{pid}", None)
            st.setdefault("hechas", {})[f"prod:{pid}"] = {"fecha": TODAY, "decision": "filtro-rechazado"}
            save_json("aprobaciones.json", st)
        return False
    except Exception as e:
        log(f"Filtro de producto en la auto-aprobación: {str(e)[:120]}")
        return False


def auto_aprobar(horas=24):
    """Productos: si no contestas en un día, se publican igual (regla del dueño).
    Las publicaciones de redes no pasan por aquí: salen solas tras la revisión automática y 2 horas
    sin que pulses «🚫 No publicar» (ver publicar_redes.py)."""
    st = load_json("aprobaciones.json", {"pendientes": {}, "hechas": {}})
    me = env("TELEGRAM_CHAT_ID")
    hechos = []
    for key, v in list(st["pendientes"].items()):
        edad = _edad_horas(v)
        if edad < horas or key.startswith("post:"):  # redes: tienen su propia regla (publicar_redes.py)
            continue
        kind, pid = key.split(":", 1)
        if kind == "prod" and not _pasa_filtro(pid):
            continue  # solo sale sola si SIGUE pasando el filtro de producto (foto real, sin caja, precio en banda…)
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
    if decision == "veto" and kind == "retiro":  # 🚫 No retirar (retirada.py)
        try:
            from retirada import vetar
            txt, ok = vetar(pid)
        except Exception as e:
            txt, ok = f"No pude aplicarlo: {e}"[:150], False
        try:
            telegram("answerCallbackQuery", {"callback_query_id": cq.get("id"), "text": txt})
            msg = cq.get("message") or {}
            old = msg.get("text") or ""
            telegram("editMessageText", {"chat_id": me, "message_id": msg.get("message_id"),
                                         "text": (f"{txt}\n\n{old}" if ok else f"{old}\n\n{txt}")[:3900],
                                         "reply_markup": json.dumps({"inline_keyboard": []})})
        except Exception as e:
            log(f"No pude confirmar en Telegram: {e}")
        return
    if decision == "veto" and kind == "journal":  # 🚫 No publicar un artículo del Journal (journal.py)
        try:
            from journal import vetar
            txt, ok = vetar(pid)
        except Exception as e:
            txt, ok = f"No pude aplicarlo: {e}"[:150], False
        try:
            telegram("answerCallbackQuery", {"callback_query_id": cq.get("id"), "text": txt})
            msg = cq.get("message") or {}
            method = "editMessageCaption" if msg.get("photo") else "editMessageText"
            field = "caption" if msg.get("photo") else "text"
            old = msg.get("caption") or msg.get("text") or ""
            nuevo = f"🚫 Cancelado: no se publicará.\n\n{old}" if ok else f"{old}\n\n{txt}"
            telegram(method, {"chat_id": me, "message_id": msg.get("message_id"), field: nuevo[:1000],
                              "reply_markup": json.dumps({"inline_keyboard": []})})
        except Exception as e:
            log(f"No pude confirmar en Telegram: {e}")
        return
    if decision == "veto" and kind == "post":
        txt, cancelada = _vetar(pid)
        if cancelada:
            st = load_json("aprobaciones.json", {"pendientes": {}, "hechas": {}})
            st.setdefault("hechas", {})[f"post:{pid}"] = {"fecha": TODAY, "decision": "veto"}
            save_json("aprobaciones.json", st)
        try:
            telegram("answerCallbackQuery", {"callback_query_id": cq.get("id"), "text": txt})
            msg = cq.get("message") or {}
            method = "editMessageCaption" if msg.get("photo") else "editMessageText"
            field = "caption" if msg.get("photo") else "text"
            old = msg.get("caption") or msg.get("text") or ""
            nuevo = f"🚫 Cancelada: no se publicará.\n\n{old}" if cancelada else f"{old}\n\n{txt}"
            telegram(method, {"chat_id": me, "message_id": msg.get("message_id"), field: nuevo[:1000],
                              "reply_markup": json.dumps({"inline_keyboard": []})})
        except Exception as e:
            log(f"No pude confirmar en Telegram: {e}")
        return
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
