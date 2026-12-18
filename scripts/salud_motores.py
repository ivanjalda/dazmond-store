#!/usr/bin/env python3
"""
DAZMOND — Salud de los motores: el «motor de motores» (solo Python estándar, gratis).

Se ejecuta cada hora, al final del médico. Hace tres cosas:
1. Lista todos los motores de DAZMOND: los scripts que lanzan los workflows (.github/workflows/*.yml),
   con su archivo de estado data/<motor>.json y la frecuencia esperada (hora, día o semana),
   que sale del cron del workflow y del nombre del paso («solo los lunes», «semanal»...).
2. Marca como «parado» al que lleva más de 2 veces su frecuencia sin actualizar su estado,
   y como «con error» al que dejó error en su último resultado.
3. Escribe data/salud_motores.json (total de motores, en marcha, parados, con errores) y avisa por
   Telegram SOLO cuando un motor pasa a parado o vuelve a funcionar.

El total de este archivo es la cifra oficial de motores de DAZMOND.
Solo lee: no cambia nada de la tienda, ni precios, ni pagos.

Uso:  python3 scripts/salud_motores.py [--sin-aviso]
"""

import glob
import hashlib
import os
import re
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import DATA, NOW, ROOT, load_json, notify  # noqa: E402
from motores_util import guardar  # noqa: E402

NOMBRE = "salud_motores"
HORAS = {"hora": 1, "dia": 24, "semana": 168}
FACTOR = 2  # parado = más de 2 veces su frecuencia sin actualizar
DIAS_SEMANA = r"(?:lunes|martes|mi[eé]rcoles|jueves|viernes|s[aá]bados?|domingos?)"

# Archivos de datos que comparten muchos motores: nunca valen como «estado propio» de un motor.
COMUNES = {"products.json", "index.json", "config.json", "catalog.json", "image_map.json", "manual_flags.json",
           "avisos_enviados.json", "supplier_cache.json", "aprobaciones.json", "retirados.json", "textos_antes.json"}

# Motores cuyo archivo de estado no se llama como el script.
ESTADO = {
    "telegram_inbox": "telegram_state.json", "shopify_import": "shopify_import_state.json",
    "design_factory": "disenos.json", "autonomous_store_engine": "campaign.json", "medicion": "panel.json",
    "publicar_redes": "cola_redes.json", "daily_fashion_mailer": "mailer_state.json", "informe_diario": "informe.json",
    "daily_report": "informe.json", "mejora_diaria": "mejora.json", "mejora_web": "web_tuning.json",
    "doctor": "medico.json", "feeds_and_pages": "sitemap_imagenes.json", "printify_migrate": "printify_migration.json",
    "fabrica_printful": "printful_fabrica.json", "retirada": "retirada.json", "enlaces_pago": "enlaces_pago.json",
    "guias_tallas": "guias_tallas_cache.json", "seo_fichas": "seo_fichas.json",
    "director": "../yarvis/estado.json",
    "salud_motores": "salud_motores.json", "peso_datos": "peso_datos.json", "precio_referencia": "precio_referencia.json",
    "auditor_promesas": "auditor_promesas.json",
}
# Motores que no tienen archivo propio fiable: se cuentan, pero no se pueden medir.
SIN_ESTADO = {"copia_datos", "acciones_versiones", "fotos_remotas", "mirror_shopify_images", "order_router",
              "seguimiento_pedidos", "social_media_factory", "pines_ricos", "enlazado_interno", "destacados_feed",
              "tendencias",
              # solo cambian su archivo cuando pasa algo (un mensaje nuevo, una pieza que migrar): quietos no es parados
              "telegram_inbox", "printify_migrate"}
# Frecuencia real cuando el propio motor decide el día (se lanza a diario pero solo trabaja ese día)
FRECUENCIA_FIJA = {"marketplaces": "semana"}

CLAVES_FECHA = ("ts", "t", "fecha", "date", "updated", "actualizado", "last_ok", "last_ts", "last", "run_at", "ultima", "created")
CLAVES_LISTA = ("historico", "history", "historial")


def log(m):
    print(f"[salud_motores] {m}", flush=True)


# ------------------------------------------------------------------ lectura de los workflows
def frecuencia_cron(cron):
    """hora / dia / semana según el cron del workflow."""
    campos = (cron or "").split()
    if len(campos) < 5:
        return "dia"
    _min, hora, dom, _mes, dow = campos[:5]
    if "*" in hora:
        return "hora"
    if dow != "*":
        return "semana"
    return "dia"


def frecuencia_paso(nombre, base):
    """El nombre del paso puede decir «solo los lunes» o «semanal» (semana) o «diario» (día)."""
    n = (nombre or "").lower()
    if re.search(r"solo (?:los |las |el )?" + DIAS_SEMANA, n) or re.search(r"cada " + DIAS_SEMANA, n) or "semanal" in n:
        return "semana"
    if base == "hora" and re.search(r"\b(diari[oa]s?|una vez al d[ií]a|cada d[ií]a|a partir de las)\b", n):
        return "dia"
    return base


def leer_workflows():
    """Devuelve {script: {"frecuencia", "workflow", "paso"}} con todos los scripts que lanzan los workflows."""
    motores = {}
    for ruta in sorted(glob.glob(os.path.join(ROOT, ".github", "workflows", "*.yml"))):
        texto = open(ruta, encoding="utf-8").read()
        m = re.search(r"cron:\s*[\"']([^\"']+)[\"']", texto)
        base = frecuencia_cron(m.group(1)) if m else "dia"
        paso = ""
        for linea in texto.splitlines():
            n = re.match(r"\s*-\s*name:\s*(.+)", linea)
            if n:
                paso = n.group(1).strip()
            for s in re.findall(r"\bpython3?\s+((?:[\w.-]+/)*[\w.-]+\.py)\b", linea):
                if re.match(r"\s*(?:-\s*)?(?:name|#)", linea):
                    continue
                clave = os.path.splitext(os.path.basename(s))[0]
                carpeta = os.path.dirname(s)
                if carpeta and carpeta != "scripts":  # equipo/ejecutar.py → equipo_ejecutar
                    clave = f"{carpeta.replace('/', '_')}_{clave}"
                if clave.startswith("dz_") or clave == "motores_util":
                    continue
                frec = FRECUENCIA_FIJA.get(clave) or frecuencia_paso(paso, base)
                previo = motores.get(clave)
                # si un motor sale en varios workflows, vale el más frecuente
                if previo and HORAS[previo["frecuencia"]] <= HORAS[frec]:
                    continue
                motores[clave] = {"frecuencia": frec, "workflow": os.path.basename(ruta), "paso": paso[:80], "script": s}
    return motores


def pausados():
    """Motores que el director ya marca como PAUSADO por orden del dueño."""
    ruta = os.path.join(ROOT, "scripts", "director.py")
    try:
        texto = open(ruta, encoding="utf-8").read()
    except OSError:
        return set()
    return set(re.findall(r'^\s*\("([a-z0-9_]+)".*PAUSADO', texto, flags=re.M))


# ------------------------------------------------------------------ estado de cada motor
def archivo_estado(clave, script):
    """Nombre del archivo data/*.json que usa el motor (o None)."""
    if clave in SIN_ESTADO:
        return None
    if clave in ESTADO:
        return ESTADO[clave]
    if os.path.exists(os.path.join(DATA, clave + ".json")):
        return clave + ".json"
    # busca en el código del motor un data/*.json que exista y no sea compartido
    for ruta in (os.path.join(ROOT, script), os.path.join(ROOT, "scripts", clave + ".py")):
        if not os.path.exists(ruta):
            continue
        try:
            codigo = open(ruta, encoding="utf-8").read()
        except OSError:
            continue
        escritos = re.findall(r"(?:save_json|_sj)\(\s*[\"']([\w.-]+\.json)[\"']", codigo)
        escritos += [n + ".json" for n in re.findall(r"\bguardar\(\s*[\"']([\w-]+)[\"']", codigo)]
        for nombre in escritos:
            if nombre not in COMUNES and not nombre.startswith("..") and os.path.exists(os.path.join(DATA, nombre)):
                return nombre
    return None


def a_fecha(valor):
    """Convierte un valor de fecha del estado en (datetime UTC, solo_fecha). None si no se entiende."""
    if isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float)):
        if valor > 1e11 or valor < 1e8:
            return None
        return datetime.fromtimestamp(valor, timezone.utc), False
    if not isinstance(valor, str):
        return None
    t = valor.strip()
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2})(?::(\d{2}))?(?::(\d{2}))?)?", t)
    if not m:
        return None
    try:
        a, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if m.group(4) is None:
            return datetime(a, mo, d, tzinfo=timezone.utc), True
        return datetime(a, mo, d, int(m.group(4)), int(m.group(5) or 0), int(m.group(6) or 0), tzinfo=timezone.utc), False
    except ValueError:
        return None


def _buscar(obj, profundidad=0):
    """Fechas candidatas de un diccionario (claves conocidas, y un nivel más si son diccionarios)."""
    out = []
    if not isinstance(obj, dict):
        return out
    for k in CLAVES_FECHA:
        if k in obj:
            v = obj[k]
            f = a_fecha(v)
            if f:
                out.append(f)
            elif isinstance(v, dict) and profundidad < 1:
                out += _buscar(v, profundidad + 1)
    for k in CLAVES_LISTA:
        lista = obj.get(k)
        if isinstance(lista, list) and lista and isinstance(lista[-1], dict) and profundidad < 1:
            out += _buscar(lista[-1], profundidad + 1)
    if "ultimo" in obj and isinstance(obj["ultimo"], dict) and profundidad < 1:
        out += _buscar(obj["ultimo"], profundidad + 1)
    return out


def ultima_marca(estado):
    """Fecha más reciente que declara el estado: (datetime, solo_fecha) o None."""
    candidatas = _buscar(estado)
    if not candidatas:
        return None
    return max(candidatas, key=lambda x: x[0] + (timedelta(hours=23) if x[1] else timedelta(0)))


def tiene_error(estado):
    """Error explícito en el último resultado del motor (no cuenta lo que el motor detecta en la tienda)."""
    if not isinstance(estado, dict):
        return ""
    for d in (estado, estado.get("ultimo") if isinstance(estado.get("ultimo"), dict) else {}):
        if d.get("ok") is False:
            return str(d.get("error") or d.get("motivo") or "resultado no correcto")[:120]
        if str(d.get("estado") or d.get("status") or "").lower() in ("error", "fallo", "failed", "falló"):
            return str(d.get("error") or d.get("motivo") or "estado de error")[:120]
        if d.get("error"):
            return str(d["error"])[:120]
    return ""


def huella(nombre):
    try:
        with open(os.path.normpath(os.path.join(DATA, nombre)), "rb") as f:
            return hashlib.sha1(f.read()).hexdigest()[:16]
    except OSError:
        return ""


def evaluar(clave, info, en_pausa, ahora, huellas=None):
    """Estado de un motor: en_marcha / parado / error / pausado, con la edad de su última señal."""
    r = {"id": clave, "frecuencia": info["frecuencia"], "workflow": info["workflow"], "archivo": None,
         "estado": "en_marcha", "ultima_marca": None, "edad_h": None, "medido": False, "motivo": ""}
    if clave in en_pausa:
        r["estado"] = "pausado"
        r["motivo"] = "pausado por orden del dueño"
        return r
    nombre = archivo_estado(clave, info.get("script", ""))
    if not nombre:
        r["motivo"] = "sin archivo de estado propio"
        return r
    r["archivo"] = nombre
    try:
        estado = load_json(os.path.normpath(os.path.join(DATA, nombre)), None)
    except Exception:
        r["estado"], r["motivo"] = "error", "archivo de estado ilegible"
        r["medido"] = True
        return r
    if estado is None:
        r["motivo"] = "aún sin archivo de estado"
        return r
    err = tiene_error(estado)
    marca = ultima_marca(estado)
    if marca:
        fecha, solo_dia = marca
        fin = fecha + timedelta(hours=24) if solo_dia else fecha  # con solo fecha, vale hasta el final de ese día
        edad = max(0.0, (ahora - fin).total_seconds() / 3600)
        frec_h = HORAS[info["frecuencia"]]
        if solo_dia:
            frec_h = max(frec_h, 24)  # el estado solo guarda el día: no se puede medir por horas
        r.update(ultima_marca=fecha.strftime("%Y-%m-%d %H:%M" if not solo_dia else "%Y-%m-%d"),
                 edad_h=round(edad, 1), medido=True)
        if edad > FACTOR * frec_h:
            r["estado"] = "parado"
            r["motivo"] = f"sin novedades desde hace {edad / 24:.0f} días" if edad >= 48 else f"sin novedades desde hace {edad:.0f} h"
    elif huellas is not None:
        # el archivo no guarda fecha: se mide cuándo cambió por última vez su contenido (huella).
        # Un archivo puede quedarse igual sin que el motor falle, así que aquí se espera una semana (el doble si es semanal).
        h, antes = huella(nombre), huellas.get(clave) or {}
        if antes.get("h") != h or not antes.get("cambio"):
            antes = {"h": h, "cambio": ahora.strftime("%Y-%m-%dT%H:%M:%S")}
        huellas[clave] = antes
        cambio = datetime.strptime(antes["cambio"], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
        edad = max(0.0, (ahora - cambio).total_seconds() / 3600)
        r.update(ultima_marca=antes["cambio"][:16].replace("T", " ") + " (cambio del archivo)", edad_h=round(edad, 1), medido=True)
        if edad > FACTOR * max(HORAS[info["frecuencia"]], 84):
            r["estado"] = "parado"
            r["motivo"] = f"su archivo de estado no cambia desde hace {edad / 24:.0f} días"
    else:
        r["motivo"] = "el archivo no guarda fecha"
    if err:
        r["estado"] = "error"
        r["motivo"] = "último resultado con error: " + err
        r["medido"] = True
    return r


# ------------------------------------------------------------------ principal
def main():
    avisar = "--sin-aviso" not in sys.argv
    motores = leer_workflows()
    en_pausa = pausados()
    antes = load_json(NOMBRE + ".json", {}).get("detalle") or {}
    previo = antes.get("motores", {})
    huellas = dict(antes.get("huellas") or {})
    lista = [evaluar(k, v, en_pausa, NOW, huellas) for k, v in sorted(motores.items())]
    huellas = {k: v for k, v in huellas.items() if k in motores}

    total = len(lista)
    parados = [m for m in lista if m["estado"] == "parado"]
    errores = [m for m in lista if m["estado"] == "error"]
    pausa = [m for m in lista if m["estado"] == "pausado"]
    en_marcha = total - len(parados) - len(errores) - len(pausa)
    sin_medir = sum(1 for m in lista if m["estado"] == "en_marcha" and not m["medido"])
    metricas = {"total": total, "en_marcha": en_marcha, "parados": len(parados), "con_errores": len(errores),
                "pausados": len(pausa), "sin_medir": sin_medir}

    # avisos: solo cuando un motor pasa a parado (o con error) o vuelve a funcionar
    malo = {"parado", "error"}
    nuevos = [m for m in lista if m["estado"] in malo and (previo.get(m["id"]) or {}).get("estado") not in malo]
    vuelven = [m for m in lista if m["estado"] not in malo and (previo.get(m["id"]) or {}).get("estado") in malo]
    detalle = {"motores": {m["id"]: {"estado": m["estado"], "motivo": m["motivo"], "frecuencia": m["frecuencia"],
                                     "archivo": m["archivo"], "ultima_marca": m["ultima_marca"], "edad_h": m["edad_h"]}
                           for m in lista},
               "parados": [m["id"] for m in parados], "con_errores": [m["id"] for m in errores],
               "huellas": huellas,
               "nota": "Cifra oficial de motores de DAZMOND = metricas.total"}
    guardar(NOMBRE, metricas, detalle)
    log(f"{total} motores · {en_marcha} en marcha · {len(parados)} parados · {len(errores)} con error · "
        f"{len(pausa)} pausados · {sin_medir} sin poder medir")

    if nuevos or vuelven:
        partes = [f"🔧 Motores de DAZMOND: {en_marcha} en marcha de {total}."]
        if nuevos:
            partes.append("Necesitan atención:\n" + "\n".join(f"• {m['id']}: {m['motivo']}" for m in nuevos[:8]))
        if vuelven:
            partes.append("Vuelven a funcionar: " + ", ".join(m["id"] for m in vuelven[:10]))
        msg = "\n".join(partes)
        print("[aviso] " + msg)
        if avisar:
            notify(msg)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        import traceback
        traceback.print_exc()
        sys.exit(0)
