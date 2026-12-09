#!/usr/bin/env python3
"""
PUBLICACIÓN AUTOMÁTICA EN REDES CON REVISIÓN Y BOTÓN DE CANCELAR — capa delante de meta_publisher.py.

Regla del dueño (Instagram y Facebook):
  1. Unas horas antes de cada turno de publicación (horas de config.json → meta_publisher.slots_utc)
     se prepara la publicación (3 productos de la tienda) y pasa la REVISIÓN AUTOMÁTICA (revision_redes.py):
     foto que carga y es de la marca, texto en inglés y español, solo enlaces propios, ninguna otra marca
     del dueño, nada repetido en 14 días, largo correcto y precios reales.
  2. Si la revisión FALLA: no se publica y te llega un aviso corto por Telegram con el motivo.
  3. Si la revisión PASA: te llega la vista previa con un solo botón «🚫 No publicar».
     Si en 2 horas no lo pulsas, se publica sola en su turno. Si lo pulsas, se cancela para siempre.
  4. Cuando sale, te llega una confirmación corta con los enlaces.
Los avisos se agrupan en un solo mensaje por vuelta (como mucho 10 vistas previas por vuelta).
El botón lo lee el bot cada hora (telegram_inbox.py → aprobaciones.callback), antes de este paso.

Estados en data/cola_redes.json: programado → publicando → publicado · cancelado · rechazado · fallido · caducado.
"""

import os
import random
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import meta_publisher as mp  # noqa: E402
import revision_redes as rv  # noqa: E402
from dz_common import env, load_json, notify, save_json, telegram  # noqa: E402

VENTANA_HORAS = 2      # tiempo que tienes para pulsar «🚫 No publicar»
ANTICIPO_HORAS = 3     # cuánto antes de cada turno se prepara y se te enseña la publicación
CADUCA_HORAS = 24      # una publicación lista que no ha podido salir en un día se retira
MAX_ENVIOS = 10        # como mucho 10 vistas previas por vuelta para no llenarte el móvil
MAX_INTENTOS = 3       # si Instagram y Facebook fallan 3 veces, se deja de intentar

_orig_pick = mp.pick
AVISOS = []            # mensajes cortos de esta vuelta: se mandan juntos al final


def log(m):
    print(f"[redes] {m}", flush=True)


def ahora():
    return datetime.now(timezone.utc)


def _ts(dt):
    return dt.isoformat(timespec="minutes")


def _dt(s):
    try:
        return datetime.fromisoformat(s)
    except (TypeError, ValueError):
        return None


def hora_espana(dt):
    """Hora para enseñarte en los mensajes (hora de España)."""
    try:
        from zoneinfo import ZoneInfo
        return dt.astimezone(ZoneInfo("Europe/Madrid")).strftime("%d/%m a las %H:%M")
    except Exception:
        return dt.strftime("%d/%m a las %H:%M (UTC)")


def _config():
    cfg = load_json("config.json", {})
    conf = {**mp.DEFAULTS, **cfg.get("meta_publisher", {})}
    site = (cfg.get("site_url") or "https://dazmond.com").rstrip("/")
    return conf, site


def _cola():
    q = load_json("cola_redes.json", {"posts": {}})
    q.setdefault("posts", {})
    return q


def _nombres(post, productos):
    n = [productos[i].get("name_es") or i for i in post.get("ids", []) if i in productos]
    return ", ".join(n[:3]) or "sin productos"


def turnos(conf, now):
    """Turnos de publicación que tocan pronto: (clave, hora) — la clave es la misma que usa meta_publisher."""
    out = []
    for d in (0, 1):
        dia = (now + timedelta(days=d)).date()
        for h in sorted(conf["slots_utc"]):
            t = datetime(dia.year, dia.month, dia.day, int(h), tzinfo=timezone.utc)
            if now < t <= now + timedelta(hours=ANTICIPO_HORAS):
                out.append((f"{dia:%Y-%m-%d}-{int(h)}", t))
    return out


# ------------------------------------------------------------------ avisos antiguos
def jubilar_antiguas():
    """Las propuestas antiguas que esperaban tu «Sí» se retiran: ahora manda la regla nueva."""
    q = _cola()
    st = load_json("aprobaciones.json", {"pendientes": {}, "hechas": {}})
    n = 0
    for k, v in q["posts"].items():
        if v.get("estado") == "pendiente":
            v["estado"] = "caducado"
            n += 1
    me = env("TELEGRAM_CHAT_ID")
    viejos = 0
    for key, v in list(st.get("pendientes", {}).items()):
        if not key.startswith("post:"):
            continue
        viejos += 1
        st["pendientes"].pop(key)
        st.setdefault("hechas", {})[key] = {"fecha": f"{ahora():%Y-%m-%d}", "decision": "caducado", "auto": True}
        if v.get("msg") and me:
            try:  # quita los botones viejos ✅ / ❌ de ese mensaje
                telegram("editMessageReplyMarkup", {"chat_id": me, "message_id": v["msg"],
                                                    "reply_markup": '{"inline_keyboard": []}'})
            except Exception:
                pass
    if viejos:
        save_json("aprobaciones.json", st)
    if n:
        save_json("cola_redes.json", q)
        AVISOS.append(f"🗂 He retirado {n} propuestas antiguas que esperaban tu «Sí». Desde ahora las publicaciones "
                      f"se revisan solas y salen a las {VENTANA_HORAS} horas salvo que pulses «🚫 No publicar».")
    return n


# ------------------------------------------------------------------ preparar y revisar
def tema_del_dia(clave, productos, libres, state, conf):
    """Elige las piezas del turno. Si calendario_redes.py propone un tema (guía o colección con página real) y hay
    piezas de esa página que pasan el filtro de fotos, la publicación las enseña y enlaza a esa página.
    Si no hay tema o no alcanzan las piezas, se publica como siempre (sin tema)."""
    n = conf["products_per_post"]
    tema = None
    try:
        import calendario_redes as cal
        tema = cal.tema_para(clave, productos)
    except Exception as e:
        log(f"calendario de temas no disponible: {str(e)[:100]}")
    if tema:
        ids = set(tema["ids"])
        pool = [p for p in libres if p["id"] in ids]
        items = _orig_pick(pool, {"used": list(state.get("used", []))}, n, random.Random(clave)) if len(pool) >= n else []
        if len(items) >= n:
            log(f"{clave}: tema «{tema['titulo_en']}».")
            return tema, items
        log(f"{clave}: el tema «{tema['titulo_en']}» no tiene piezas con foto aprobada; sigo sin tema.")
    return None, _orig_pick(libres, {"used": list(state.get("used", []))}, n, random.Random(clave))


def preparar(productos, now=None, comprobar=None):
    """Prepara las publicaciones de los próximos turnos, las revisa y te manda la vista previa (o el motivo)."""
    now = now or ahora()
    conf, site = _config()
    q = _cola()
    state = load_json("meta_publisher.json", {"done": [], "used": [], "log": []})
    hist = rv.historial(productos, site, now=now)
    recientes = set().union(*[h["imagenes"] for h in hist]) if hist else set()
    reservados = {i for v in q["posts"].values() if v.get("estado") in ("programado", "aprobado", "publicando")
                  for i in v.get("ids", [])}
    enviados = 0
    for clave, hora in turnos(conf, now):
        if clave in q["posts"] or clave in state.get("done", []):
            continue
        if enviados >= MAX_ENVIOS:
            break
        libres = [p for p in productos.values() if p.get("id") not in reservados
                  and mp.image_url(p, site, ig=True) not in recientes  # nada repetido en 14 días
                  and not rv.marca_ajena(f"{p.get('name_en', '')} {p.get('name_es', '')}")]  # ni otras marcas
        tema, items = tema_del_dia(clave, productos, libres, state, conf)
        if not items:
            log(f"No hay productos para el turno {clave}.")
            continue
        post = rv.construir(items, site, tema)
        motivos = rv.revisar(post, productos, hist, site, comprobar)
        if motivos:
            q["posts"][clave] = {**post, "estado": "rechazado", "motivos": motivos, "revisado": _ts(now)}
            AVISOS.append(f"⛔ No publico la del {hora_espana(hora)} ({_nombres(post, productos)}): "
                          + "; ".join(motivos[:3]) + ".")
            log(f"{clave} rechazada: {motivos}")
            save_json("cola_redes.json", q)
            continue
        desde = max(now + timedelta(hours=VENTANA_HORAS), hora)
        texto = ("📣 Publicación revisada para Instagram y Facebook\n\n" + post["texto"][:600] +
                 "\n\n✅ Ha pasado la revisión automática.\n"
                 f"Saldrá sola a partir del {hora_espana(desde)} (hora de España).\n"
                 "Si no quieres que salga, pulsa «🚫 No publicar».")
        msg = None
        try:
            from aprobaciones import avisar_veto
            msg = avisar_veto(clave, post["imagenes"][0], texto)
        except Exception as e:
            log(f"No pude mandarte la vista previa: {e}")
        if not msg:  # sin vista previa no hay forma de cancelar: no se programa
            log(f"{clave}: sin vista previa en Telegram, lo intento en la próxima vuelta.")
            continue
        enviados += 1
        q["posts"][clave] = {**post, "estado": "programado", "revisado": _ts(now),
                             "publicar_desde": _ts(desde), "msg": msg}
        reservados.update(post["ids"])
        recientes.update(u for u in post["imagenes"] if u)
        save_json("cola_redes.json", q)
        log(f"{clave} programada para {_ts(desde)} (mensaje {msg}).")
    return enviados


# ------------------------------------------------------------------ publicar
def pick(products, state, n, rng):
    """Sustituye a meta_publisher.pick: solo devuelve una publicación revisada cuyo plazo de 2 h ya pasó sin 🚫."""
    now = ahora()
    conf, site = _config()
    q = _cola()
    productos = {p["id"]: p for p in products}
    listos, cambios = [], False
    for k, v in q["posts"].items():
        if v.get("estado") == "aprobado":  # Sí pulsado en un aviso antiguo
            listos.append((now, k))
        elif v.get("estado") == "programado":
            t = _dt(v.get("publicar_desde"))
            if not t:
                continue
            if now - t > timedelta(hours=CADUCA_HORAS):
                v["estado"] = "caducado"
                cambios = True
                AVISOS.append(f"🗂 La publicación de {_nombres(v, productos)} no pudo salir a tiempo y la he retirado.")
            elif t <= now:
                listos.append((t, k))
    # primero la de este turno; si no, la más antigua
    actual = f"{now:%Y-%m-%d}-" + str(max([h for h in conf["slots_utc"] if h <= now.hour] or [-1]))
    listos.sort(key=lambda x: (x[1] != actual, x[0]))
    elegido = None
    for _, k in listos:
        v = q["posts"][k]
        items = [productos[i] for i in v.get("ids", []) if i in productos]
        post = rv.construir(items, site, v.get("tema")) if len(items) == len(v.get("ids", [])) else {"ids": v.get("ids", [])}
        hist = rv.historial(productos, site, now=now)
        motivos = rv.revisar(post, productos, hist, site)  # se revisa otra vez justo antes de salir
        if motivos:
            v.update({"estado": "rechazado", "motivos": motivos, "revisado": _ts(now)})
            cambios = True
            AVISOS.append(f"⛔ No publico la de {_nombres(v, productos)}: " + "; ".join(motivos[:3]) + ".")
            continue
        v.update({**post, "estado": "publicando", "intentos": int(v.get("intentos", 0)) + 1})
        elegido = items
        mp.TEMA = v.get("tema")   # el texto y el enlace de la publicación llevan el tema del día
        cambios = True
        log(f"Publico {k}: pasó la revisión y nadie la canceló.")
        break
    if cambios:
        save_json("cola_redes.json", q)
    if not elegido:
        log("Nada listo para publicar en este turno.")
        return []
    return elegido


def _enlaces(res):
    """Enlaces públicos de lo que se acaba de publicar."""
    out = []
    token = env("META_PAGE_TOKEN")
    if res.get("instagram"):
        try:
            link = mp.api(str(res["instagram"]), {"fields": "permalink", "access_token": token}, "GET").get("permalink")
        except Exception:
            link = None
        perfil = (load_json("config.json", {}).get("social") or {}).get("instagram")
        out.append("Instagram: " + (link or (perfil if isinstance(perfil, str) else "publicado")))
    if res.get("facebook"):
        out.append(f"Facebook: https://www.facebook.com/{res['facebook']}")
    return out


def cerrar(capturados):
    """Después de meta_publisher: marca lo publicado y prepara la confirmación con enlaces."""
    mp.TEMA = None
    q = _cola()
    st = load_json("meta_publisher.json", {})
    ultimo = (st.get("log") or [{}])[-1]
    productos = {p["id"]: p for p in load_json("products.json", {"products": []}).get("products", [])}
    for k, v in q["posts"].items():
        if v.get("estado") != "publicando":
            continue
        ok = (ultimo.get("instagram") or ultimo.get("facebook")) and set(ultimo.get("ids", [])) == set(v["ids"])
        if ok:
            v.update({"estado": "publicado", "publicado_ts": _ts(ahora()),
                      "instagram": ultimo.get("instagram"), "facebook": ultimo.get("facebook")})
            AVISOS.append(f"✅ Publicada en redes: {_nombres(v, productos)}\n" + "\n".join(_enlaces(ultimo)))
        elif int(v.get("intentos", 0)) >= MAX_INTENTOS:
            v["estado"] = "fallido"
            AVISOS.append(f"⚠️ No he podido publicar {_nombres(v, productos)} tras {MAX_INTENTOS} intentos.")
        else:
            v["estado"] = "programado"  # se reintenta en el próximo turno
    save_json("cola_redes.json", q)
    for t in capturados:  # avisos de fallo de meta_publisher (los de éxito ya van con enlaces)
        if t.startswith("⚠️"):
            AVISOS.append(t)


def enviar_avisos():
    if AVISOS:
        notify("📣 Redes DAZMOND\n\n" + "\n\n".join(AVISOS[:15]))
        AVISOS.clear()


def main():
    if not env("META_PAGE_TOKEN"):
        log("Falta el secreto META_PAGE_TOKEN: hoy no preparo ni publico nada.")
        return 0
    conf, site = _config()
    if not conf.get("enabled", True):
        return 0
    jubilar_antiguas()
    productos = {p["id"]: p for p in load_json("products.json", {"products": []}).get("products", [])}
    try:
        preparar(productos)
    except Exception as e:
        log(f"No pude preparar las próximas publicaciones: {e}")
    capturados = []
    mp.notify = capturados.append  # junto sus avisos con los míos en un solo mensaje
    mp.pick = pick
    try:
        rc = mp.main()
    finally:
        cerrar(capturados)
        enviar_avisos()
    return rc


if __name__ == "__main__":
    sys.exit(main() or 0)
