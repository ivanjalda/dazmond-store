#!/usr/bin/env python3
"""
VIGÍA DE CANALES DAZMOND® — ¿cada canal de venta y de difusión funciona? (solo lectura, cada hora)

Mira, con los datos que ya dejan los demás motores, el estado de cada canal:
  Instagram · Facebook · catálogo de Google · catálogo de Bing · IndexNow · Telegram · enlaces de pago · correo diario.
Por canal guarda: estado (ok / bloqueado / sin_datos), desde cuándo, qué pasa y la solución en una frase sencilla.
Resultado: data/vigia_canales.json.

Telegram (a tu chat): un aviso cuando un canal se bloquea, un recordatorio como máximo cada 24 h mientras siga
bloqueado, y otro cuando se arregla. «Sin datos» nunca avisa (no es un fallo). Todo en un solo mensaje por vuelta.

Seguridad: nunca cambia precios, Stripe, pagos ni claves. Solo lee archivos del repositorio y, si hay clave,
hace una consulta de solo lectura al bot de Telegram (getMe) con tiempo máximo de 8 s.
Uso:  python3 scripts/vigia_canales.py [--sin-red]
"""

import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import NOW, ROOT, env, load_json, notify, save_json  # noqa: E402

RECORDATORIO_H = 24       # recordatorio máximo cada 24 h mientras siga bloqueado
CATALOGO_MIN_BYTES = 100_000
CATALOGO_SIN_CAMBIOS_H = 120   # el catálogo cambia casi cada día: 5 días iguales = no se actualiza
REDES_ANTIGUO_H = 36      # si el último intento de publicar es más viejo, no hay datos frescos
INDEXNOW_ANTIGUO_DIAS = 3
PAGOS_ANTIGUO_H = 48
CORREO_ANTIGUO_DIAS = 2
NOMBRES = {"instagram": "Instagram", "facebook": "Facebook", "catalogo_google": "Catálogo de Google",
           "catalogo_bing": "Catálogo de Bing", "indexnow": "Aviso a buscadores (IndexNow)", "telegram": "Telegram",
           "enlaces_pago": "Enlaces de pago", "correo_diario": "Correo diario"}


def log(m):
    print(f"[vigía canales] {m}", flush=True)


def canal(estado, detalle, solucion="", desde=None):
    """Resultado de un canal. desde = fecha ISO en que empezó este estado (si se sabe)."""
    return {"estado": estado, "detalle": detalle, "solucion": solucion, "desde": desde}


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%MZ")


def parse_iso(s):
    try:
        return datetime.strptime(str(s)[:16], "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return None


def hace_txt(desde, ahora):
    """«desde hace 1 día» en palabras sencillas."""
    d = parse_iso(desde)
    if not d:
        return ""
    h = int((ahora - d).total_seconds() // 3600)
    if h < 1:
        return "desde hace menos de una hora"
    if h < 48:
        return f"desde hace {h} {'hora' if h == 1 else 'horas'}"
    return f"desde hace {h // 24} días"


# ----------------------------------------------------------------- Instagram y Facebook (meta_publisher.json)
def slot_a_fecha(slot):
    """'2026-12-09-13' -> datetime UTC (las 13:00)."""
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})-(\d{1,2})$", str(slot or ""))
    if not m:
        return None
    try:
        return datetime(int(m[1]), int(m[2]), int(m[3]), int(m[4]), tzinfo=timezone.utc)
    except ValueError:
        return None


def clasificar_error_meta(texto):
    """(motivo corto, solución en una frase) a partir del mensaje de error de Meta."""
    t = str(texto or "")
    if re.search(r"cannot access the app|\"code\":\s*190|\bcode\W+190\b|checkpoint", t, re.I):
        return ("Meta pide que inicies sesión (código 190)",
                "Entra en facebook.com con tu cuenta y sigue los pasos que pida; después avísame para comprobarlo.")
    if re.search(r"expired|session has been invalidated|\"code\":\s*(102|463|467)", t, re.I):
        return ("La clave de Meta ha caducado",
                "Hay que generar una clave nueva de la página en Meta y guardarla; dímelo y te guío paso a paso.")
    if re.search(r"permission|does not exist|missing permissions|\"code\":\s*(10|100|200)\b", t, re.I):
        return ("Meta no deja publicar con el permiso actual",
                "Revisa en Meta que la página y la cuenta de Instagram sigan conectadas y con permiso; dímelo y te guío.")
    if re.search(r"logo|firma", t, re.I):
        return ("No hay imagen con el logo para publicar", "Se arregla solo cuando haya fotos con el logo; no tienes que hacer nada.")
    return ("Meta ha rechazado la publicación", "Dímelo y reviso el mensaje de Meta contigo.")


def estado_meta(meta, red, ahora):
    """Instagram / Facebook según los últimos turnos de publicación."""
    log_ = [e for e in (meta.get("log") or []) if isinstance(e, dict)]
    if not log_:
        return canal("sin_datos", "Todavía no consta ningún intento de publicar.")
    ultimo = log_[-1]
    f_ult = slot_a_fecha(ultimo.get("slot"))
    if f_ult and ahora - f_ult > timedelta(hours=REDES_ANTIGUO_H):
        return canal("sin_datos", f"El último intento de publicar fue el {f_ult:%d/%m} y no hay otro más reciente.")
    error = ultimo.get(f"{red}_error")
    ok = ultimo.get(red) or (red == "facebook" and ultimo.get("facebook_video"))
    if error is None and ok:
        return canal("ok", f"Última publicación correcta: turno {ultimo.get('slot')}.", desde=iso(f_ult) if f_ult else None)
    if error is None:
        return canal("sin_datos", "El último turno no intentó publicar aquí.")
    # racha de fallos seguidos (los turnos antiguos primero)
    desde = f_ult
    for e in reversed(log_[:-1]):
        if e.get(f"{red}_error") is None or e.get(red):
            break
        desde = slot_a_fecha(e.get("slot")) or desde
    motivo, sol = clasificar_error_meta(error)
    return canal("bloqueado", motivo + ".", sol, iso(desde) if desde else None)


# ----------------------------------------------------------------- catálogos (Google y Bing leen el mismo archivo)
def huella_catalogo(ruta):
    """(bytes, nº de artículos, huella) leyendo por trozos. None si no existe."""
    if not os.path.isfile(ruta):
        return None
    h, n, resto = hashlib.sha1(), 0, b""
    with open(ruta, "rb") as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            h.update(b)
            buf = resto + b
            n += buf.count(b"<item>")
            resto = buf[-6:]   # por si «<item>» queda partido entre dos trozos (se cuenta una sola vez: el resto es más corto)
    return os.path.getsize(ruta), n, h.hexdigest()[:16]


def estado_catalogo(nombre, previo, ahora, vigia_web, auditoria):
    """Catálogo comprobado en local y, si lo hay, con lo que vio vigia_web desde fuera. Devuelve (canal, nueva_huella)."""
    pruebas, huellas = [], {}
    for lang in ("en", "es"):
        r = huella_catalogo(os.path.join(ROOT, "feeds", f"catalogo-{lang}.xml"))
        huellas[lang] = r
        if r is None:
            pruebas.append(f"falta feeds/catalogo-{lang}.xml")
        elif r[0] < CATALOGO_MIN_BYTES or r[1] == 0:
            pruebas.append(f"el catálogo {lang.upper()} está vacío o casi vacío")
    nueva = {k: (list(v) if v else None) for k, v in huellas.items()}
    ultima = (vigia_web or {}).get("ultima") or {}
    if ultima and ultima.get("catalogo_ok") is False:
        pruebas.append("desde fuera dazmond.com no entrega el catálogo")
    if pruebas:
        return (canal("bloqueado", "; ".join(pruebas).capitalize() + ".",
                      "Dímelo y lo regenero; los catálogos se rehacen solos cada hora.",
                      previo.get("desde") if previo.get("estado") == "bloqueado" else iso(ahora)), nueva)
    huella = "|".join(f"{huellas[l][2]}" for l in ("en", "es"))
    cambio = previo.get("_cambio") if previo.get("_huella") == huella else iso(ahora)
    horas = (ahora - (parse_iso(cambio) or ahora)).total_seconds() / 3600
    items = huellas["en"][1]
    extra = ""
    if auditoria and auditoria.get("totales"):
        t = auditoria["totales"]
        extra = f" La auditoría ({auditoria.get('fecha', '?')}) dejó {t.get('excluidos_del_catalogo', 0)} fuera por errores graves."
    if horas > CATALOGO_SIN_CAMBIOS_H:
        c = canal("bloqueado", f"El catálogo lleva {int(horas // 24)} días sin cambiar.",
                  "Dímelo y reviso por qué no se actualiza el catálogo.", cambio)
    else:
        c = canal("ok", f"Catálogo publicado con {items} artículos por idioma; {nombre} lee el mismo archivo.{extra}", desde=cambio)
    c["_huella"], c["_cambio"] = huella, cambio
    return c, nueva


# ----------------------------------------------------------------- resto de canales
def estado_indexnow(ix, ahora):
    envios = [e for e in (ix.get("envios") or []) if isinstance(e, dict)]
    if not envios:
        return canal("sin_datos", "Todavía no consta ningún envío.")
    ult = envios[-1]
    try:
        f = datetime.strptime(ult.get("fecha", ""), "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        return canal("sin_datos", "La fecha del último envío no se entiende.")
    if ahora - f > timedelta(days=INDEXNOW_ANTIGUO_DIAS):
        return canal("sin_datos", f"El último envío fue el {f:%d/%m}.")
    if not ult.get("ok"):
        desde = f
        for e in reversed(envios[:-1]):
            if e.get("ok"):
                break
            try:
                desde = datetime.strptime(e.get("fecha", ""), "%Y-%m-%d").replace(tzinfo=timezone.utc)
            except ValueError:
                break
        return canal("bloqueado", f"El aviso a los buscadores del {f:%d/%m} no llegó.",
                     "Se reintenta solo cada día; si sigue así, dímelo y reviso la clave de IndexNow.", iso(desde))
    return canal("ok", f"Último aviso correcto el {f:%d/%m} ({ult.get('urls', 0)} páginas).", desde=iso(f))


def estado_telegram(sin_red=False):
    token = env("TELEGRAM_BOT_TOKEN")
    if not token or not env("TELEGRAM_CHAT_ID"):
        return canal("sin_datos", "Aquí no hay clave del bot para comprobarlo.")
    if sin_red:
        return canal("sin_datos", "Comprobación de red desactivada.")
    try:
        with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/getMe", timeout=8) as r:
            ok = json.loads(r.read().decode()).get("ok")
        return canal("ok", "El bot de Telegram responde.") if ok else canal("bloqueado", "Telegram no acepta al bot.", "Dímelo y revisamos la clave del bot.")
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 404):
            return canal("bloqueado", "Telegram rechaza la clave del bot.", "Dímelo y generamos una clave nueva con BotFather paso a paso.")
        return canal("sin_datos", f"Telegram contestó con un error temporal ({e.code}).")
    except Exception:
        return canal("sin_datos", "No pude llegar a Telegram ahora mismo.")


def estado_pagos(ep, ahora):
    if not ep:
        return canal("sin_datos", "Todavía no hay revisión de enlaces de pago.")
    try:
        act = datetime.strptime(str(ep.get("actualizado", ""))[:16], "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
    except ValueError:
        act = None
    res = ep.get("resumen") or {}
    malos = int(res.get("con_problema") or 0) or len(ep.get("problemas") or [])
    if malos:
        return canal("bloqueado", f"{malos} enlaces de pago con problema.",
                     "Arreglar un enlace de pago necesita tu permiso: dime «arregla los enlaces» y te explico cuáles son.",
                     iso(act) if act else None)
    if not act or ahora - act > timedelta(hours=PAGOS_ANTIGUO_H):
        return canal("sin_datos", "La última revisión de enlaces es antigua.")
    return canal("ok", f"{res.get('enlaces_vigentes', '?')} enlaces vigentes; ninguno con problema.", desde=iso(act))


def estado_correo(ms, cfg, ahora):
    nl = cfg.get("newsletter") or {}
    if not (nl.get("brevo_list_id_es") and nl.get("brevo_list_id_en")):
        return canal("bloqueado", "Falta una lista de Brevo (español o inglés).", "Dímelo y creamos la lista en Brevo paso a paso.")
    fechas = []
    for lang in ("es", "en"):
        v = (ms or {}).get(f"last_sent_{lang}")
        try:
            fechas.append(datetime.strptime(v, "%Y-%m-%d").replace(tzinfo=timezone.utc))
        except (ValueError, TypeError):
            pass
    if not fechas:
        return canal("sin_datos", "Todavía no consta ningún envío diario en el registro.")
    ult = max(fechas)
    if ahora - ult > timedelta(days=CORREO_ANTIGUO_DIAS):
        return canal("bloqueado", f"El último correo diario salió el {ult:%d/%m}.",
                     "Dímelo y reviso la cuenta de Brevo (clave, listas y límite diario).", iso(ult))
    return canal("ok", f"Último correo diario: {ult:%d/%m}.", desde=iso(ult))


# ----------------------------------------------------------------- avisos
def decidir_avisos(canales, previo, ahora):
    """Devuelve (mensajes, estado_avisos). Aviso al bloquear, recordatorio cada 24 h y aviso al arreglarse."""
    msgs, avisos = [], {}
    for cid, c in canales.items():
        a = dict((previo.get(cid) or {}).get("aviso") or {})
        nombre = NOMBRES.get(cid, cid)
        if c["estado"] == "bloqueado":
            ult = parse_iso(a.get("ultimo"))
            if not a.get("bloqueo_avisado"):
                msgs.append(f"🚧 {nombre}: bloqueado {hace_txt(c.get('desde'), ahora)}. {c['detalle']}\n   👉 {c['solucion']}".replace(" .", "."))
                a.update({"bloqueo_avisado": True, "ultimo": iso(ahora)})
            elif not ult or ahora - ult >= timedelta(hours=RECORDATORIO_H):
                msgs.append(f"⏰ Recordatorio · {nombre} sigue bloqueado {hace_txt(c.get('desde'), ahora)}.\n   👉 {c['solucion']}")
                a["ultimo"] = iso(ahora)
        elif c["estado"] == "ok":
            if a.get("bloqueo_avisado"):
                msgs.append(f"✅ {nombre}: ya funciona otra vez.")
            a = {}
        avisos[cid] = a   # con «sin_datos» no se toca nada: si estaba bloqueado, se sigue esperando
    return msgs, avisos


def evaluar(ahora, datos, previo, sin_red=False):
    """Calcula el estado de todos los canales. datos = archivos leídos (se pasan para poder simular)."""
    prev_c = (previo.get("canales") or {})
    out = {"instagram": estado_meta(datos["meta"], "instagram", ahora),
           "facebook": estado_meta(datos["meta"], "facebook", ahora)}
    for cid, nombre in (("catalogo_google", "Google"), ("catalogo_bing", "Bing")):
        out[cid], _ = estado_catalogo(nombre, prev_c.get(cid) or {}, ahora, datos["vigia_web"], datos["auditoria"])
    out["indexnow"] = estado_indexnow(datos["indexnow"], ahora)
    out["telegram"] = estado_telegram(sin_red)
    out["enlaces_pago"] = estado_pagos(datos["enlaces_pago"], ahora)
    out["correo_diario"] = estado_correo(datos["mailer"], datos["config"], ahora)
    # «desde» para quien no lo sabe: cuándo vio este vigía el cambio de estado
    for cid, c in out.items():
        p = prev_c.get(cid) or {}
        if not c.get("desde"):
            c["desde"] = p.get("desde") if p.get("estado") == c["estado"] and p.get("desde") else iso(ahora)
        c["nombre"] = NOMBRES[cid]
    return out


def main(ahora=None, datos=None, avisar=notify, guardar=True, sin_red=False):
    ahora = ahora or NOW
    sin_red = sin_red or "--sin-red" in sys.argv
    datos = datos or {"meta": load_json("meta_publisher.json", {}), "vigia_web": load_json("vigia_web.json", {}),
                      "auditoria": load_json("auditoria_externa.json", {}), "indexnow": load_json("indexnow.json", {}),
                      "enlaces_pago": load_json("enlaces_pago.json", {}), "mailer": load_json("mailer_state.json", {}),
                      "config": load_json("config.json", {})}
    previo = load_json("vigia_canales.json", {}) if guardar else {}
    canales = evaluar(ahora, datos, previo, sin_red)
    msgs, avisos = decidir_avisos(canales, previo.get("canales") or {}, ahora)
    if msgs:
        avisar("🛰️ DAZMOND · Canales\n" + "\n\n".join(msgs))
    for cid, c in canales.items():
        c["aviso"] = avisos.get(cid, {})
    cuenta = {e: sum(1 for c in canales.values() if c["estado"] == e) for e in ("ok", "bloqueado", "sin_datos")}
    salida = {"actualizado": ahora.strftime("%Y-%m-%d %H:%M UTC"), "resumen": cuenta, "canales": canales,
              "nota": "Solo lectura: nunca cambia precios, pagos ni claves. «sin_datos» no es un fallo."}
    if guardar:
        save_json("vigia_canales.json", salida)
    log(f"ok {cuenta['ok']} · bloqueados {cuenta['bloqueado']} · sin datos {cuenta['sin_datos']}"
        + (" · bloqueados: " + ", ".join(NOMBRES[k] for k, c in canales.items() if c["estado"] == "bloqueado") if cuenta["bloqueado"] else ""))
    return salida


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # el vigía nunca debe tumbar la hora
        log(f"fallo del vigía (no afecta a la tienda): {type(e).__name__}: {str(e)[:150]}")
    sys.exit(0)
