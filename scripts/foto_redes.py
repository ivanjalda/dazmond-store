#!/usr/bin/env python3
"""
REVISOR DE FOTOS PARA REDES — DAZMOND & Co. (solo Python estándar; Pillow solo para bajar la foto).

Regla del dueño (09/12): en las redes NUNCA renders ni dibujos digitales planos ni recortes con borde feo:
solo fotos de aspecto real (prenda puesta o bodegón fotográfico) y con el logo.

Este motor juzga cada foto con Gemini (scripts/ai_vision.py, gratis) y decide:
  · APROBADA: foto real de aspecto profesional (prenda puesta o bodegón fotográfico), sin halo ni borde de recorte.
  · RECHAZADA: render plano, mockup digital evidente, dibujo/ilustración, recorte con halo o borde feo, collage,
    borrosa o pieza no visible. Siempre con el motivo.
De entre las fotos de una pieza elige la MEJOR que pase. Si ninguna pasa, esa pieza no se publica en redes
(se apunta el motivo y vuelve a mirarse a los 30 días o si cambian sus fotos).
Sin IA (sin clave o sin respuesta): solo salen piezas cuya foto ya estaba aprobada antes. Mejor no publicar que publicar mal.

Caché por dirección de foto en data/foto_redes.json (aprobadas / rechazadas con motivo, piezas, y un histórico de
30 días con lo que hace el motor: fotos miradas, aprobadas, rechazadas, piezas sin foto buena, vueltas sin IA).

Se engancha en meta_publisher.py (el paso donde se elige la foto de cada pieza):
    evaluar_pieza(p, site, presupuesto) -> url de la mejor foto aprobada, o None
    elegida(id_pieza) -> la foto elegida (la usa meta_publisher.image_url para toda la publicación)
    estado_foto(url) -> "ok" | "no" | None   (la usa revision_redes como última barrera)
"""

import base64
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import TODAY, load_json, save_json  # noqa: E402

ARCHIVO = "foto_redes.json"
DIAS = 30                   # histórico y caché de 30 días: pasado ese tiempo se vuelve a mirar
MAX_FOTOS_PIEZA = 4         # como mucho 4 fotos por pieza
TIPOS_REALES = ("foto_prenda_puesta", "bodegon_fotografico")
TIPOS_MALOS = ("render_plano", "mockup_digital", "dibujo", "recorte_borde_feo", "collage", "otra")
MIN_REALISMO = 7.0          # sobre 10
MIN_PROFESIONAL = 6.0       # sobre 10

PROMPT = (
    "You are the art director of an American luxury fashion house judging a product photo before it is posted on "
    "Instagram and Facebook. The brand rule: ONLY real-looking professional PHOTOGRAPHS are allowed: a garment/shoe/"
    "accessory worn by a real person, or a photographic still life (real fabric, real shadows, real depth). "
    "NOT allowed: flat digital renders, obvious digital mockups (flat template shape with a pasted design, perfectly "
    "uniform fabric, no folds, no real shadows), drawings or illustrations, collages, product cut out with a halo, "
    "white fringe or jagged/ugly edge, blurry or tiny photos, or photos where the product is not clearly visible.\n"
    "Classify the image with ONE tipo from: foto_prenda_puesta (worn by a person, photo), bodegon_fotografico "
    "(photographic still life of the product, real look), render_plano (flat digital render), mockup_digital "
    "(obvious digital mockup/template), dibujo (drawing, illustration, vector), recorte_borde_feo (cut-out with "
    "halo/white fringe/ugly edge), collage, otra.\n"
    "Then score 0-10: realismo (how much it looks like a real photograph), profesional (lighting, sharpness, "
    "composition, premium look). Set halo_borde=true if you see a cut-out halo, fringe or jagged edge around the "
    "product. Set producto_visible=true if the whole product and its print are clearly visible. Give motivo: ONE "
    "short sentence in Spanish saying why (what you see). Reply ONLY JSON: "
    '{"tipo":"...","realismo":n,"profesional":n,"halo_borde":true|false,"producto_visible":true|false,"motivo":"..."}'
)

_ST = {}


def log(m):
    print(f"[foto-redes] {m}", flush=True)


# ------------------------------------------------------------------ estado en data/foto_redes.json
def _estado():
    if not _ST:
        st = load_json(ARCHIVO, {})
        for k in ("aprobadas", "rechazadas", "piezas", "dias"):
            st.setdefault(k, {})
        _ST["st"] = st
    return _ST["st"]


def _dia():
    d = _estado()["dias"].setdefault(TODAY, {"miradas": 0, "aprobadas": 0, "rechazadas": 0, "piezas_ok": 0,
                                             "piezas_sin_foto": 0, "pendientes": 0, "sin_ia": 0})
    return d


def _dias_desde(fecha):
    from datetime import datetime
    try:
        return (datetime.strptime(TODAY, "%Y-%m-%d") - datetime.strptime(str(fecha)[:10], "%Y-%m-%d")).days
    except ValueError:
        return 9999


def guardar():
    """Limpia lo de más de 30 días y guarda data/foto_redes.json."""
    st = _estado()
    for grupo in ("aprobadas", "rechazadas"):
        for u in [u for u, v in st[grupo].items() if _dias_desde(v.get("fecha")) > DIAS]:
            st[grupo].pop(u)
    for pid in [k for k, v in st["piezas"].items() if _dias_desde(v.get("fecha")) > DIAS]:
        st["piezas"].pop(pid)
    for k in sorted(st["dias"])[:-DIAS]:
        st["dias"].pop(k)
    st["actualizado"] = TODAY
    st["resumen"] = {"aprobadas": len(st["aprobadas"]), "rechazadas": len(st["rechazadas"]),
                     "piezas_con_foto": sum(1 for v in st["piezas"].values() if v.get("estado") == "ok"),
                     "piezas_sin_foto": sum(1 for v in st["piezas"].values() if v.get("estado") == "sin_foto")}
    save_json(ARCHIVO, st)


# ------------------------------------------------------------------ las fotos de una pieza
def _abs(u, site):
    return u if u.startswith("http") else f"{site.rstrip('/')}/{u.lstrip('/')}"


def candidatas(p, site):
    """Fotos publicables de la pieza (JPG/PNG: Instagram no admite WEBP), sin repetir, máximo 4."""
    out = []
    for k in ("display_images", "images_model", "images_original", "raw_images"):
        for src in p.get(k) or []:
            u = src.get("src") or src.get("url") if isinstance(src, dict) else src
            if not isinstance(u, str) or not u:
                continue
            u = _abs(u, site)
            if u.split("?")[0].lower().endswith((".jpg", ".jpeg", ".png")) and u not in out:
                out.append(u)
    return out[:MAX_FOTOS_PIEZA]


# ------------------------------------------------------------------ juicio de una foto
def veredicto(r):
    """Con la respuesta de Gemini devuelve (aprobada, motivo, puntos). Los criterios están en código, no en la IA."""
    tipo = str(r.get("tipo") or "otra")
    real, prof = r.get("realismo"), r.get("profesional")
    motivo = str(r.get("motivo") or "").strip()[:140]
    if not all(isinstance(x, (int, float)) and not isinstance(x, bool) and 0 <= x <= 10 for x in (real, prof)) \
            or not isinstance(r.get("halo_borde"), bool) or not isinstance(r.get("producto_visible"), bool):
        return None, "respuesta de la IA incompleta", 0.0
    puntos = round(float(real) * 0.6 + float(prof) * 0.4, 2)
    if tipo not in TIPOS_REALES:
        return False, motivo or f"no es una foto real ({tipo})", puntos
    if r["halo_borde"]:
        return False, motivo or "recorte con halo o borde feo", puntos
    if not r["producto_visible"]:
        return False, motivo or "la pieza no se ve entera", puntos
    if real < MIN_REALISMO:
        return False, motivo or f"parece digital (realismo {real:g}/10)", puntos
    if prof < MIN_PROFESIONAL:
        return False, motivo or f"aspecto poco profesional ({prof:g}/10)", puntos
    return True, motivo or "foto real de aspecto profesional", puntos


def _preguntar_gemini(datos_jpg):
    import ai_vision
    return ai_vision.generate_json({"contents": [{"role": "user", "parts": [
        {"text": PROMPT},
        {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(datos_jpg).decode()}}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0}}, timeout=45)


def ia_lista():
    try:
        import ai_vision
        return bool(ai_vision.ready())
    except Exception:
        return False


def estado_foto(url):
    """'ok' si está aprobada, 'no' si está rechazada, None si no se ha juzgado (o la IA no pudo)."""
    st = _estado()
    if url in st["aprobadas"]:
        return "ok"
    if url in st["rechazadas"]:
        return "no"
    return None


def _barrera_barata(url):
    """Rechazo gratis con lo que ya sabe el curador (fotos planas o collage)."""
    cur = load_json("curador_cache.json", {})
    if cur.get("plano", {}).get(url) or cur.get("collage", {}).get(url):
        return "el curador ya la marcó como plana o collage"
    return None


def juzgar(url, site, bajar=None, preguntar=None):
    """Juzga una foto (con caché por dirección). Devuelve el registro {ok, tipo, motivo, puntos...} o None si no se pudo.
    `bajar` y `preguntar` se pueden sustituir (pruebas en seco)."""
    st = _estado()
    previo = st["aprobadas"].get(url) or st["rechazadas"].get(url)
    if previo and _dias_desde(previo.get("fecha")) <= DIAS:
        return previo
    d = _dia()
    barata = _barrera_barata(url)
    if barata:
        reg = {"ok": False, "tipo": "plano", "motivo": barata, "puntos": 0, "fecha": TODAY}
        st["rechazadas"][url] = reg
        d["miradas"] += 1
        d["rechazadas"] += 1
        return reg
    if preguntar is None and not ia_lista():
        return None
    if bajar is None:
        from calidad import bajar as _bajar   # misma descarga que imagen_lujo.py
        bajar = _bajar
    datos = bajar(url, site)
    if not datos:
        return None
    try:
        r = (preguntar or _preguntar_gemini)(datos)
    except Exception as e:
        log(f"la IA falló: {str(e)[:100]}")
        return None
    if not isinstance(r, dict):
        return None
    ok, motivo, puntos = veredicto(r)
    if ok is None:
        return None
    reg = {"ok": ok, "tipo": str(r.get("tipo")), "motivo": motivo, "puntos": puntos, "fecha": TODAY}
    d["miradas"] += 1
    if ok:
        st["rechazadas"].pop(url, None)
        st["aprobadas"][url] = reg
        d["aprobadas"] += 1
    else:
        st["aprobadas"].pop(url, None)
        st["rechazadas"][url] = reg
        d["rechazadas"] += 1
    return reg


# ------------------------------------------------------------------ elegir la mejor foto de una pieza
def evaluar_pieza(p, site, presupuesto=None, bajar=None, preguntar=None):
    """Mejor foto aprobada de la pieza, o None (no se publica). `presupuesto` = [n] fotos que aún se pueden juzgar."""
    st = _estado()
    pid = p["id"]
    fotos = candidatas(p, site)
    d = _dia()
    if not fotos:
        st["piezas"][pid] = {"estado": "sin_foto", "motivo": "sin foto JPG/PNG publicable", "fecha": TODAY}
        d["piezas_sin_foto"] += 1
        return None
    previa = st["piezas"].get(pid) or {}
    if previa.get("estado") == "ok" and previa.get("elegida") in fotos and estado_foto(previa["elegida"]) == "ok" \
            and _dias_desde(previa.get("fecha")) <= DIAS:
        return previa["elegida"]
    if previa.get("estado") == "sin_foto" and previa.get("fotos") == fotos and _dias_desde(previa.get("fecha")) <= DIAS \
            and not previa.get("pendiente"):
        return None   # ya se miró y no había foto buena; no se repite el trabajo hasta que cambien las fotos
    registros, pendientes, sin_ia = {}, 0, False
    for u in fotos:
        reg = st["aprobadas"].get(u) or st["rechazadas"].get(u)
        if not reg or _dias_desde(reg.get("fecha")) > DIAS:
            if presupuesto is not None and presupuesto[0] <= 0:
                pendientes += 1
                continue
            if presupuesto is not None:
                presupuesto[0] -= 1
            reg = juzgar(u, site, bajar, preguntar)
            if reg is None:
                pendientes += 1
                sin_ia = True
                continue
        registros[u] = reg
    buenas = [(r.get("puntos", 0), -fotos.index(u), u) for u, r in registros.items() if r.get("ok")]
    if buenas:
        mejor = max(buenas)[2]
        st["piezas"][pid] = {"estado": "ok", "elegida": mejor, "puntos": registros[mejor].get("puntos"),
                             "fotos": fotos, "fecha": TODAY}
        d["piezas_ok"] += 1
        return mejor
    if pendientes:   # no se ha podido mirar todo: no se publica ahora, y se reintenta en la próxima vuelta
        d["pendientes"] += 1
        if sin_ia:
            d["sin_ia"] += 1
        return None
    motivos = "; ".join(f"{(r.get('motivo') or '')[:70]}" for r in registros.values() if r.get("motivo"))[:240]
    st["piezas"][pid] = {"estado": "sin_foto", "motivo": motivos or "ninguna foto pasa", "fotos": fotos,
                         "fecha": TODAY}
    d["piezas_sin_foto"] += 1
    return None


def elegida(pid):
    """Foto aprobada elegida para la pieza (o None). La usa meta_publisher.image_url."""
    v = _estado()["piezas"].get(pid) or {}
    return v.get("elegida") if v.get("estado") == "ok" else None


def resumen_dia():
    return dict(_dia())


if __name__ == "__main__":
    # Informe rápido: qué hay en la caché hoy.
    st = _estado()
    print("hoy:", st["dias"].get(TODAY, {}))
    print("aprobadas:", len(st["aprobadas"]), "· rechazadas:", len(st["rechazadas"]))
