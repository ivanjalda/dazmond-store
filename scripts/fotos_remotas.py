#!/usr/bin/env python3
"""
DAZMOND — Fotos remotas (semanal): comprueba que las fotos de los proveedores siguen respondiendo.

Las piezas a la venta usan fotos alojadas en el servidor del proveedor (Printify, Printful, InterestPrint…).
Si el proveedor las borra, la ficha enseña un hueco. Cada semana este motor mira con HEAD (y, si el servidor
no admite HEAD, con un trocito de la foto) la FOTO PRINCIPAL de las piezas a la venta, poco a poco:
  · máximo 300 por vuelta (config: fotos_remotas.max_por_vuelta); primero las que no se han mirado nunca o
    llevan más tiempo sin mirarse, y siempre primero las ocultas por este motor (para que vuelvan cuanto antes);
  · caché en data/fotos_remotas.json (detalle.cache): una foto que respondió no se vuelve a mirar en 28 días;
  · solo cuenta como rota una respuesta definitiva (404/410), confirmada dos veces seguidas con una pausa;
    un fallo de red, un 5xx o un 429 NO se toma como foto rota;
  · foto principal rota → la pieza se OCULTA SIN BORRAR (archived = "foto rota", hidden, available false,
    hidden_reason con la causa). Cuando la foto vuelve a responder, la pieza vuelve sola a la tienda;
  · si en una vuelta falla más del 25 % de lo mirado, se supone que es un problema de red o del proveedor
    y no se oculta nada (solo se avisa);
  · nunca deja la tienda por debajo del 60 % de las piezas visibles; respeta owner_lock y owner_lock_imagen.
Solo lee fotos (HEAD/GET con Range). No toca precios, pagos ni Stripe.
Semanal: el día se comprueba aquí dentro (el workflow diario lo llama). Uso:
  python3 scripts/fotos_remotas.py             # solo actúa el día de la semana configurado (miércoles por defecto)
  python3 scripts/fotos_remotas.py --forzar    # mira hoy
  python3 scripts/fotos_remotas.py --simulado  # sin red: respuestas falsas (pruebas)
"""

import hashlib
import os
import sys
import time
import traceback
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import NOW, TODAY, load_json, notify, save_json  # noqa: E402
from motores_util import guardar  # noqa: E402

ARCHIVO = "foto rota"
DIA_SEMANA = 2             # miércoles (lunes = 0)
MAX_POR_VUELTA = 300
CADUCA_DIAS = 28           # una foto buena no se vuelve a mirar antes
SUELO = 0.6
FALLO_MASIVO = 0.25
UA = "Mozilla/5.0 (compatible; DAZMOND-fotos/1.0)"
SIMULADO = False


def log(m):
    print(f"[fotos-remotas] {m}", flush=True)


def ajustes(cfg):
    c = cfg.get("fotos_remotas", {}) or {}
    return {"max": int(c.get("max_por_vuelta", MAX_POR_VUELTA)), "dia": int(c.get("dia_semana", DIA_SEMANA)),
            "caduca": int(c.get("caduca_dias", CADUCA_DIAS)), "suelo": float(c.get("suelo", SUELO))}


def es_remota(u):
    return isinstance(u, str) and u.startswith(("http://", "https://"))


def foto_principal(p):
    imgs = p.get("display_images") or []
    return imgs[0] if imgs else ""


def huella(u):
    return hashlib.sha1(u.encode("utf-8")).hexdigest()[:10]


# ------------------------------------------------------------------ una petición
def _una(u, metodo):
    req = urllib.request.Request(u, method=metodo, headers={"User-Agent": UA, "Range": "bytes=0-256"} if metodo == "GET"
                                 else {"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=12) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:
        return 0  # sin respuesta (red, tiempo agotado): no es definitivo


def estado(u):
    """'ok', 'rota' (404/410 confirmado) o 'dudosa' (cualquier otra cosa: no se decide nada)."""
    if SIMULADO:
        return _simulado(u)
    for intento in range(2):
        c = _una(u, "HEAD")
        if c in (403, 405, 501, 400) or c == 0:  # algunos servidores no admiten HEAD: se prueba un trocito
            c2 = _una(u, "GET")
            c = c2 if c2 else c
        if 200 <= c < 400 or c == 206:
            return "ok"
        if c not in (404, 410):
            return "dudosa"
        if intento == 0:
            time.sleep(2)  # se confirma antes de darla por rota
    return "rota"


def _simulado(u):
    return "rota" if "ROTA" in u else "dudosa" if "DUDOSA" in u else "ok"


# --------------------------------------------------------------------- vuelta
def elegir(ps, cache, a):
    """Piezas a mirar: primero las ocultas por este motor, luego las nunca vistas / más antiguas."""
    hoy = datetime.strptime(TODAY, "%Y-%m-%d")
    pend = []
    for p in ps:
        u = foto_principal(p)
        ocultas = p.get("archived") == ARCHIVO
        if not es_remota(u) or p.get("owner_lock") or p.get("owner_lock_imagen"):
            continue
        if not ocultas and (p.get("hidden") or not p.get("available")):
            continue  # solo piezas a la venta (o las que ocultó este motor)
        c = cache.get(p["id"])
        if c and c.get("h") == huella(u) and not ocultas:
            if c.get("ok") and (hoy - datetime.strptime(c["fecha"], "%Y-%m-%d")).days < a["caduca"]:
                continue
        pend.append((0 if ocultas else 1, (c or {}).get("fecha", "0000-00-00"), p["id"], p))
    pend.sort(key=lambda x: x[:3])
    return [x[3] for x in pend[:a["max"]]]


def main(argv=()):
    global SIMULADO
    SIMULADO = "--simulado" in argv
    cfg = load_json("config.json", {})
    a = ajustes(cfg)
    if "--forzar" not in argv and not SIMULADO and NOW.weekday() != a["dia"]:
        log("hoy no toca (se mira una vez por semana)")
        return 0
    data = load_json("products.json", {"products": []})
    ps = data.get("products", [])
    if not ps:
        log("no hay productos")
        return 0
    prev = load_json("fotos_remotas.json", {})
    cache = dict((prev.get("detalle") or {}).get("cache") or {})
    lote = elegir(ps, cache, a)
    visibles0 = sum(1 for p in ps if not p.get("hidden"))
    with ThreadPoolExecutor(max_workers=8) as ex:
        res = list(ex.map(lambda p: estado(foto_principal(p)), lote))

    rotas = [p for p, r in zip(lote, res) if r == "rota"]
    buenas = [p for p, r in zip(lote, res) if r == "ok"]
    dudosas = sum(1 for r in res if r == "dudosa")
    masivo = bool(lote) and len(rotas) / len(lote) > FALLO_MASIVO
    ocultadas, vueltas, parado = [], [], False

    for p, r in zip(lote, res):
        if r == "dudosa":
            continue
        cache[p["id"]] = {"h": huella(foto_principal(p)), "ok": r == "ok", "fecha": TODAY}
    for p in buenas:
        if p.get("archived") == ARCHIVO:  # la foto ha vuelto: la pieza vuelve sola
            p.pop("archived", None)
            p["hidden"], p["hidden_reason"], p["available"] = False, None, True
            vueltas.append(p)
    if not masivo:
        for p in rotas:
            if p.get("archived"):
                continue  # ya oculta por este motor u otro: no se pisa
            if visibles0 - len(ocultadas) - 1 < visibles0 * a["suelo"]:
                parado = True
                break
            p["archived"], p["hidden"], p["available"] = ARCHIVO, True, False
            p["hidden_reason"] = "foto principal del proveedor rota (404)"
            ocultadas.append(p)

    if ocultadas or vueltas:
        save_json("products.json", data)
        try:
            from autonomous_store_engine import write_web_files
            write_web_files(ps)
        except Exception as e:
            log(f"La web se rehace en la próxima vuelta: {str(e)[:80]}")

    remotas = [p for p in ps if es_remota(foto_principal(p)) and not p.get("hidden")]
    en_cache = sum(1 for p in remotas if cache.get(p["id"], {}).get("h") == huella(foto_principal(p)))
    # la caché solo conserva piezas que siguen existiendo
    ids = {p["id"] for p in ps}
    cache = {k: v for k, v in cache.items() if k in ids}
    metricas = {"miradas": len(lote), "ok": len(buenas), "rotas": len(rotas), "dudosas": dudosas,
                "ocultadas": len(ocultadas), "vuelven": len(vueltas), "fallo_masivo": masivo, "pausado_por_suelo": parado,
                "remotas_a_la_venta": len(remotas), "cubiertas_por_la_cache": en_cache,
                "ocultas_ahora": sum(1 for p in ps if p.get("archived") == ARCHIVO)}
    guardar("fotos_remotas", metricas, {"cache": cache,
                                         "rotas_ejemplos": [p["id"] for p in rotas[:20]]})
    log(f"{len(lote)} miradas · {len(buenas)} bien · {len(rotas)} rotas · {dudosas} dudosas · "
        f"{len(ocultadas)} ocultas · {len(vueltas)} vuelven · cubiertas {en_cache}/{len(remotas)}")
    if masivo:
        notify(f"📷 Fotos remotas: {len(rotas)} de {len(lote)} fotos no responden a la vez. Parece un problema pasajero del "
               "proveedor, así que no he ocultado nada; lo reviso la semana que viene.")
    elif ocultadas or vueltas or parado:
        partes = []
        if ocultadas:
            partes.append(f"{len(ocultadas)} piezas ocultas porque su foto principal ya no existe (no se borran)")
        if vueltas:
            partes.append(f"{len(vueltas)} vuelven a la tienda porque su foto responde otra vez")
        if parado:
            partes.append("he parado de ocultar para no dejar la tienda con menos del 60 % de piezas")
        notify("📷 Fotos remotas (semana): " + "; ".join(partes) + ".")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception:
        traceback.print_exc()
        notify("📷 Fotos remotas: el motor ha fallado esta vez; la tienda sigue igual. Lo reintento la semana que viene.")
        sys.exit(0)
