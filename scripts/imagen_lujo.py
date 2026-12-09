#!/usr/bin/env python3
"""
MOTOR DE IMAGEN DE NIVEL LUJO — DAZMOND & Co. (cada hora, después del curador).

Pone una NOTA DE ATRACTIVO (0-10) a la foto principal de cada producto, como lo haría el director de
imagen de una casa de lujo, con siete criterios:
  composición · nitidez · sin distorsión · encuadre · armonía de color · modelo bien visto · llamativo.
· Lo que queda por debajo del mínimo (config: imagen_lujo.minimo) se OCULTA sin borrar
  (archived = "imagen", con la nota y el motivo). Si la foto principal cambia, se vuelve a puntuar y,
  si aprueba, vuelve sola a la tienda.
· Repasa TODO el catálogo publicado poco a poco (máx. N fotos por vuelta) y vuelve a mirar cada foto
  cada 30 días. Los productos nuevos los puntúa el control de calidad (calidad.py) con esta misma nota
  antes de publicarse: es el mínimo para publicar.
· Seguridad: si la IA no responde, no se toca nada; y nunca deja la tienda por debajo del 60 % de las
  piezas que tenía al empezar (si pasara, para y te avisa para revisar el mínimo).
· Todo queda en data/imagen_lujo.json y un resumen al día por Telegram solo si ha ocultado algo.
Para devolver una pieza a mano: data/manual_flags.json → "restore".
"""

import base64
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import load_json, notify, save_json  # noqa: E402

NOW = datetime.now(timezone.utc)
TODAY = NOW.strftime("%Y-%m-%d")
ARCHIVO = "imagen"
CRITERIOS = ("composicion", "nitidez", "sin_distorsion", "encuadre", "armonia", "modelo", "llamativo")
PESOS = {"composicion": 1.0, "nitidez": 1.2, "sin_distorsion": 1.3, "encuadre": 1.0, "armonia": 0.9,
         "modelo": 1.0, "llamativo": 1.1}

PROMPT = (
    "You are the creative image director of a luxury fashion house. Score this e-commerce product photo as it "
    "would be judged for a luxury online store (references: the product pages of top luxury maisons). "
    "Score each criterion from 0 to 10 (10 = flawless luxury standard, 7 = good professional, 5 = acceptable "
    "but ordinary, 3 = poor, 0 = unusable):\n"
    "- composicion: balanced, clean, product is the clear hero, uncluttered background.\n"
    "- nitidez: sharp, in focus, no blur, no pixelation, no compression artefacts, print readable.\n"
    "- sin_distorsion: no warped or stretched product, no AI artefacts (extra fingers, melted shapes), "
    "print not deformed, proportions natural.\n"
    "- encuadre: whole product visible and not cut off, sensible margins, correct orientation.\n"
    "- armonia: colours of product, print and background work together; lighting even and flattering.\n"
    "- modelo: if a person wears it: natural pose, flattering, face/body not distorted, looks premium. "
    "If there is no person, use null.\n"
    "- llamativo: eye-catching and desirable; would make a shopper stop scrolling.\n"
    "Also list the main defects in Spanish (short phrases). Reply ONLY JSON: "
    '{"composicion":n,"nitidez":n,"sin_distorsion":n,"encuadre":n,"armonia":n,"modelo":n|null,'
    '"llamativo":n,"defectos":["..."]}'
)


def log(m):
    print(f"[imagen-lujo] {m}", flush=True)


def ajustes(cfg):
    c = cfg.get("imagen_lujo", {})
    return {"activo": c.get("activo", True), "minimo": float(c.get("minimo", 6.0)),
            "por_vuelta": int(c.get("por_vuelta", 40)), "dias_repaso": int(c.get("dias_repaso", 30)),
            "suelo": float(c.get("suelo_catalogo", 0.60)), "minutos": float(c.get("minutos_por_vuelta", 6))}


def foto_principal(p):
    v = p.get("display_images") or p.get("images_model") or p.get("ai_images") or []
    if isinstance(v, list) and v:
        x = v[0]
        return x.get("src") or x.get("url") if isinstance(x, dict) else x
    return v if isinstance(v, str) else None


def nota_total(r):
    """Media ponderada de los criterios que tienen valor (sin modelo no cuenta 'modelo')."""
    suma = peso = 0.0
    for k in CRITERIOS:
        v = r.get(k)
        if isinstance(v, (int, float)) and 0 <= v <= 10:
            suma += float(v) * PESOS[k]
            peso += PESOS[k]
    if peso < 5:  # faltan criterios: la respuesta no vale
        return None
    total = suma / peso
    # un fallo grave en nitidez o distorsión no se compensa con lo demás
    peor = min(float(r[k]) for k in ("nitidez", "sin_distorsion") if isinstance(r.get(k), (int, float)))
    if peor < 4:
        total = min(total, peor + 1)
    return round(total, 2)


def puntuar(img_bytes):
    """Devuelve {'nota': x, 'criterios': {...}, 'defectos': [...]} o None si la IA no contesta."""
    import ai_vision
    out = ai_vision.generate_json({"contents": [{"role": "user", "parts": [
        {"text": PROMPT},
        {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(img_bytes).decode()}}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0}}, timeout=45)
    if not isinstance(out, dict):
        return None
    nota = nota_total(out)
    if nota is None:
        return None
    crit = {k: out.get(k) for k in CRITERIOS}
    defs = [str(d)[:80] for d in (out.get("defectos") or []) if d][:4]
    return {"nota": nota, "criterios": crit, "defectos": defs}


def nota_de(p, site, cache=None):
    """Para calidad.py: nota de un producto nuevo (usa la caché si la foto no ha cambiado)."""
    from calidad import bajar
    img = foto_principal(p)
    st = cache if cache is not None else load_json("imagen_lujo.json", {"notas": {}})
    prev = st.get("notas", {}).get(p["id"])
    if prev and prev.get("img") == img:
        return prev
    data = bajar(img, site)
    if not data:
        return None
    r = puntuar(data)
    if r:
        r.update({"img": img, "fecha": TODAY})
        st.setdefault("notas", {})[p["id"]] = r
        if cache is None:
            save_json("imagen_lujo.json", st)
    return r


def motivo_de(r):
    d = "; ".join(r.get("defectos") or []) or "foto poco atractiva"
    return f"imagen: nota {r['nota']:.1f}/10 por debajo del nivel lujo — {d}"[:180]


def main():
    cfg = load_json("config.json", {})
    a = ajustes(cfg)
    if not a["activo"]:
        return 0
    import ai_vision
    if not ai_vision.ready():
        log("Sin clave de Gemini: no hago nada.")
        return 0
    from calidad import bajar
    site = (cfg.get("site_url") or "https://dazmond.com").rstrip("/")
    data = load_json("products.json", {"products": []})
    ps = data.get("products", [])
    st = load_json("imagen_lujo.json", {"notas": {}, "dias": {}})
    notas = st.setdefault("notas", {})
    reord = 0
    try:  # si el proveedor devolvió el orden antiguo, la foto rescatada vuelve a ir primera
        from rescate_fotos import reaplicar
        reord = reaplicar(ps)
    except Exception as e:
        log(f"Rescate de fotos (reorden): {e}")
    visibles = [p for p in ps if p.get("available") and not p.get("hidden")]
    st.setdefault("base_visibles", len(visibles))
    suelo = int(st["base_visibles"] * a["suelo"])
    caduca = (NOW - timedelta(days=a["dias_repaso"])).strftime("%Y-%m-%d")

    # 1) lo que ocultó este motor y ya tiene otra foto: se vuelve a mirar
    ocultos = [p for p in ps if p.get("archived") == ARCHIVO and foto_principal(p) != (notas.get(p["id"]) or {}).get("img")]
    # 2) publicadas sin nota, con foto cambiada o con nota vieja (primero las más visibles)
    pend = [p for p in sorted(visibles, key=lambda x: (x.get("rank") or 10 ** 6))
            if (notas.get(p["id"]) or {}).get("img") != foto_principal(p)
            or (notas.get(p["id"]) or {}).get("fecha", "") < caduca]
    cola = ocultos + pend
    hechos, ocultadas, vueltas, fallos_ia = 0, [], [], 0
    import time
    fin = time.time() + a["minutos"] * 60  # nunca retrasa la vuelta de la tienda: tope de tiempo
    for p in cola:
        if hechos >= a["por_vuelta"] or time.time() > fin:
            break
        img = foto_principal(p)
        raw = bajar(img, site) if img else None
        if not raw:
            continue
        hechos += 1
        t0 = time.time()
        r = puntuar(raw)
        if time.time() - t0 > 90:  # la IA va muy lenta (límite de uso): se sigue en la próxima vuelta
            log("La IA va lenta: sigo en la próxima vuelta.")
            break
        if not r:
            fallos_ia += 1
            if fallos_ia >= 3 or getattr(ai_vision, "DAY_LIMIT_HIT", False):
                log("La IA no responde: sigo en la próxima vuelta.")
                break
            continue
        r.update({"img": img, "fecha": TODAY})
        notas[p["id"]] = r
        if r["nota"] >= a["minimo"]:
            if p.get("archived") == ARCHIVO:  # foto nueva y buena: vuelve a la tienda
                p.pop("archived", None)
                p["hidden"], p["hidden_reason"], p["available"] = False, None, True
                vueltas.append(p)
            continue
        if p.get("archived") == ARCHIVO or p.get("owner_lock_imagen"):
            continue
        if len(visibles) - len(ocultadas) - 1 < suelo:
            st["pausado"] = TODAY
            continue
        p["archived"], p["hidden"], p["available"] = ARCHIVO, True, False
        p["hidden_reason"] = motivo_de(r)
        ocultadas.append(p)

    dia = st.setdefault("dias", {}).setdefault(TODAY, {"revisadas": 0, "ocultas": 0, "vuelven": 0, "avisado": False})
    dia["revisadas"] += hechos
    dia["ocultas"] += len(ocultadas)
    dia["vuelven"] += len(vueltas)
    st["dias"] = {k: v for k, v in st["dias"].items() if k >= (NOW - timedelta(days=30)).strftime("%Y-%m-%d")}
    todas = [n["nota"] for n in notas.values() if isinstance(n.get("nota"), (int, float))]
    st["resumen"] = {"fecha": NOW.strftime("%Y-%m-%d %H:%M"), "puntuadas": len(todas),
                     "media": round(sum(todas) / len(todas), 2) if todas else None,
                     "por_debajo": sum(1 for x in todas if x < a["minimo"]), "minimo": a["minimo"],
                     "ocultas_ahora": sum(1 for p in ps if p.get("archived") == ARCHIVO)}
    save_json("imagen_lujo.json", st)
    if ocultadas or vueltas or reord:
        save_json("products.json", data)
        try:
            from autonomous_store_engine import write_web_files
            write_web_files(ps)
        except Exception as e:
            log(f"La web se rehace en la próxima vuelta: {e}")
    log(f"{hechos} fotos puntuadas · {len(ocultadas)} ocultas · {len(vueltas)} vuelven · "
        f"media {st['resumen']['media']} de {len(todas)}")
    # resumen del día por Telegram: una vez, por la tarde, solo si se ha ocultado algo
    if NOW.hour >= 19 and not dia["avisado"] and (dia["ocultas"] or dia["vuelven"]):
        dia["avisado"] = True
        save_json("imagen_lujo.json", st)
        msg = (f"📸 Imagen de lujo DAZMOND (hoy)\n· Fotos revisadas: {dia['revisadas']}\n"
               f"· Ocultas por no llegar a {a['minimo']:.1f}/10: {dia['ocultas']} (no se borran)\n"
               + (f"· Vuelven con foto mejor: {dia['vuelven']}\n" if dia["vuelven"] else "")
               + f"· Nota media del catálogo: {st['resumen']['media']}")
        notify(msg)
    if st.get("pausado") == TODAY and not st.get("pausa_avisada") == TODAY:
        st["pausa_avisada"] = TODAY
        save_json("imagen_lujo.json", st)
        notify("📸 Imagen de lujo: he parado de ocultar para no dejar la tienda con menos del "
               f"{int(a['suelo'] * 100)} % de las piezas. Conviene revisar el mínimo de nota.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # nunca tumba la vuelta de la tienda
        log(f"Error: {e}")
        sys.exit(0)
