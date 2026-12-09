#!/usr/bin/env python3
"""
MOTOR DE RESCATE DE FOTOS — DAZMOND & Co. (cada hora, justo después de la imagen de lujo).

Las piezas que imagen_lujo.py oculta (archived = "imagen") a veces tienen OTRAS fotos reales del proveedor
que sí llegan al nivel lujo. Este motor las busca:
· Para cada pieza oculta por imagen prueba hasta 3 de sus otras fotos (las que ya se pueden mostrar:
  display_images, fotos buenas de ai_images y originales; las "baratas" y las de modelo sin verificar no).
  Primero las de mejor calidad (buena nota de la IA, producto limpio, luego modelo, al final detalles).
· Usa LA MISMA nota que imagen_lujo (sus funciones puntuar / nota_total / foto_principal y calidad.bajar).
· Si una llega al mínimo: pasa a ser la foto principal (se reordena display_images, NO se borra ninguna),
  la nota queda en data/imagen_lujo.json (así imagen_lujo no la vuelve a ocultar) y la pieza vuelve a la tienda.
· Si ninguna llega: se apunta y no se reintenta en 30 días.
· Tope de tiempo y de llamadas por vuelta; si la IA no responde o hay límite de uso, para sin tocar nada.
· Nunca toca precios, Stripe ni proveedores. Todo queda en data/rescate_fotos.json.
"""

import os
import sys
import time
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import load_json, notify, save_json  # noqa: E402
import imagen_lujo as il  # noqa: E402

NOW = datetime.now(timezone.utc)
TODAY = NOW.strftime("%Y-%m-%d")
MAX_POR_PIEZA = 3


def log(m):
    print(f"[rescate-fotos] {m}", flush=True)


def ajustes(cfg):
    c = cfg.get("rescate_fotos", {})
    return {"activo": c.get("activo", True), "llamadas": int(c.get("llamadas_por_vuelta", 24)),
            "minutos": float(c.get("minutos_por_vuelta", 4)), "dias_reintento": int(c.get("dias_reintento", 30))}


def _url(x):
    return (x.get("src") or x.get("url") or x.get("u")) if isinstance(x, dict) else x


def candidatas(p):
    """Otras fotos que se pueden mostrar, de mejor a peor calidad (máx. MAX_POR_PIEZA)."""
    actual = il.foto_principal(p)
    calidad = {}  # url -> (q, k) según la clasificación de la IA, si existe
    keep = (p.get("ai_images") or {}).get("keep") if isinstance(p.get("ai_images"), dict) else None
    for x in keep or []:
        if isinstance(x, dict) and x.get("u"):
            calidad[x["u"]] = (x.get("q"), x.get("k"))
    pool = [_url(x) for x in (p.get("display_images") or [])[1:]]
    pool += [u for u, (q, k) in calidad.items() if q != "cheap" and (k != "model" or p.get("shop_verified"))]
    pool += [_url(x) for x in (p.get("images_original") or [])]
    vistas, lista = set(), []
    for u in pool:
        if not isinstance(u, str) or not u or u == actual or u in vistas:
            continue
        vistas.add(u)
        q, k = calidad.get(u, (None, None))
        if q == "cheap" or (k == "model" and not p.get("shop_verified")) or k in ("logo", "guide", "blur"):
            continue
        # menor = mejor: buena nota de la IA, producto limpio, luego modelo, detalle al final
        orden = (0 if q == "ok" else 1 if q is None else 2, {"product": 0, "model": 1, "detail": 2}.get(k, 1), len(lista))
        lista.append((orden, u))
    lista.sort()
    return [u for _, u in lista[:MAX_POR_PIEZA]]


def poner_principal(p, url):
    """Reordena display_images con la foto rescatada primero; no borra ninguna."""
    imgs = list(p.get("display_images") or [])
    p["display_images"] = [url] + [x for x in imgs if _url(x) != url]


def volver_a_tienda(p):
    p.pop("archived", None)
    p["hidden"], p["hidden_reason"], p["available"] = False, None, True


def reaplicar(ps, estado=None):
    """Si una actualización del proveedor devolvió el orden antiguo, vuelve a poner la foto rescatada
    primero (sin IA). Lo llama imagen_lujo al empezar para que no la vuelva a puntuar la foto vieja."""
    est = estado if estado is not None else load_json("rescate_fotos.json", {})
    n = 0
    por_id = {p.get("id"): p for p in ps}
    for pid, r in (est.get("rescatadas") or {}).items():
        p = por_id.get(pid)
        if not p or p.get("archived") == il.ARCHIVO:
            continue
        imgs = [_url(x) for x in (p.get("display_images") or [])]
        if r.get("img") in imgs and imgs[0] != r["img"]:
            poner_principal(p, r["img"])
            n += 1
    return n


def main():
    cfg = load_json("config.json", {})
    a = ajustes(cfg)
    mi = il.ajustes(cfg)
    if not a["activo"] or not mi["activo"]:
        return 0
    import ai_vision
    if not ai_vision.ready():
        log("Sin clave de Gemini: no hago nada.")
        return 0
    from calidad import bajar
    site = (cfg.get("site_url") or "https://dazmond.com").rstrip("/")
    data = load_json("products.json", {"products": []})
    ps = data.get("products", [])
    notas_st = load_json("imagen_lujo.json", {"notas": {}, "dias": {}})
    notas = notas_st.setdefault("notas", {})
    est = load_json("rescate_fotos.json", {})
    resc = est.setdefault("rescatadas", {})
    sin = est.setdefault("sin_arreglo", {})
    caduca = (NOW - timedelta(days=a["dias_reintento"])).strftime("%Y-%m-%d")

    # solo las que imagen_lujo ya puntuó con su foto actual y dejó ocultas (las demás les toca a ellos)
    ocultas = [p for p in ps if p.get("archived") == il.ARCHIVO and not p.get("owner_lock_imagen")
               and (notas.get(p["id"]) or {}).get("img") == il.foto_principal(p)]
    cola = []
    for p in sorted(ocultas, key=lambda x: (x.get("rank") or 10 ** 6)):
        prev = sin.get(p["id"])
        if prev and prev.get("fecha", "") >= caduca and prev.get("img") == il.foto_principal(p):
            continue
        cola.append(p)

    llamadas = hechas = fallos_ia = 0
    nuevas = []
    fin = time.time() + a["minutos"] * 60
    parar = False
    for p in cola:
        if parar or time.time() > fin or llamadas >= a["llamadas"]:
            break
        cands = candidatas(p)
        if not cands:
            sin[p["id"]] = {"fecha": TODAY, "img": il.foto_principal(p), "motivo": "sin otras fotos", "probadas": []}
            continue
        probadas, ganadora = [], None
        for u in cands:
            if llamadas >= a["llamadas"] or time.time() > fin:
                parar = True
                break
            raw = bajar(u, site)
            if not raw:
                probadas.append({"img": u, "nota": None})
                continue
            llamadas += 1
            t0 = time.time()
            r = il.puntuar(raw)
            if time.time() - t0 > 90:
                log("La IA va lenta: sigo en la próxima vuelta.")
                parar = True
                break
            if not r:
                fallos_ia += 1
                if fallos_ia >= 3 or getattr(ai_vision, "DAY_LIMIT_HIT", False):
                    log("La IA no responde: sigo en la próxima vuelta.")
                    parar = True
                    break
                continue
            probadas.append({"img": u, "nota": r["nota"]})
            if r["nota"] >= mi["minimo"]:
                r.update({"img": u, "fecha": TODAY})
                ganadora = (u, r)
                break
        if ganadora:
            u, r = ganadora
            antes = il.foto_principal(p)
            poner_principal(p, u)
            volver_a_tienda(p)
            notas[p["id"]] = r  # la nota de la foto nueva: imagen_lujo ya no la vuelve a ocultar
            resc[p["id"]] = {"fecha": TODAY, "img": u, "nota": r["nota"], "antes": antes}
            sin.pop(p["id"], None)
            nuevas.append(p)
            hechas += 1
        elif not parar and len(probadas) == len(cands) and all(x["nota"] is not None for x in probadas):
            sin[p["id"]] = {"fecha": TODAY, "img": il.foto_principal(p), "probadas": probadas}
        # si se cortó a medias, no se apunta: se retoma en la próxima vuelta

    # limpieza del histórico (30 días) y de lo que ya no existe
    viejo = (NOW - timedelta(days=30)).strftime("%Y-%m-%d")
    ids = {p["id"] for p in ps}
    est["sin_arreglo"] = {k: v for k, v in sin.items() if k in ids and v.get("fecha", "") >= viejo}
    est["rescatadas"] = {k: v for k, v in resc.items() if k in ids}
    dias = est.setdefault("dias", {})
    dia = dias.setdefault(TODAY, {"rescatadas": 0, "llamadas": 0, "avisado": False})
    dia["rescatadas"] += len(nuevas)
    dia["llamadas"] += llamadas
    est["dias"] = {k: v for k, v in dias.items() if k >= viejo}
    pend = [p for p in ps if p.get("archived") == il.ARCHIVO and p["id"] not in est["sin_arreglo"]]
    est["pendientes"] = len(pend)
    est["resumen"] = {"fecha": NOW.strftime("%Y-%m-%d %H:%M"), "rescatadas_total": len(est["rescatadas"]),
                      "sin_arreglo": len(est["sin_arreglo"]), "pendientes": len(pend), "llamadas": llamadas}
    save_json("rescate_fotos.json", est)
    if nuevas:
        save_json("imagen_lujo.json", notas_st)
        save_json("products.json", data)
        try:
            from autonomous_store_engine import write_web_files
            write_web_files(ps)
        except Exception as e:
            log(f"La web se rehace en la próxima vuelta: {e}")
    log(f"{llamadas} fotos puntuadas · {len(nuevas)} rescatadas · {len(est['sin_arreglo'])} sin arreglo · {len(pend)} pendientes")
    if NOW.hour >= 19 and not dia["avisado"] and dia["rescatadas"]:
        dia["avisado"] = True
        save_json("rescate_fotos.json", est)
        notify(f"📸 Rescate de fotos: {dia['rescatadas']} piezas vuelven a la tienda con una foto mejor")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # nunca tumba la vuelta de la tienda
        log(f"Error: {e}")
        sys.exit(0)
