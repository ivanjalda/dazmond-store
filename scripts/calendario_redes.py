#!/usr/bin/env python3
"""
TEMAS DEL DÍA PARA REDES — DAZMOND & Co. (solo Python estándar).

Cada publicación de Instagram/Facebook lleva a una página que convierte. Este motor propone para cada turno el
TEMA de la publicación según la temporada y las páginas que de verdad existen en la web:
  · Guías de regalo vigentes (data/guias_regalo.json): p. ej. «Christmas gifts for him under $50» con sus piezas.
  · Colecciones (data/colecciones.json): p. ej. «Resort Wear».
  · Tendencias del día (data/tendencias.json, si están vigentes): suben las colecciones que encajan con ellas.
Cada tema trae título en inglés y español, el enlace a su página (los dos idiomas) y las piezas de esa página,
para que la publicación enseñe piezas de la guía y enlace a ella.

Reglas:
  · Solo páginas reales (las que ya aparecen en los datos de la web) y piezas reales a la venta; nada inventado.
  · Honesto con las entregas: una guía de una fiesta con fecha no se promociona si ya no da tiempo a llegar.
  · Variedad: no repite el mismo tema en los últimos 3 días y reparte entre guías (más peso, por la temporada) y colecciones.
  · Es determinista por turno: el mismo turno siempre da el mismo tema (se guarda en data/calendario_redes.json).

Uso:  tema_para("2026-12-10-17", productos) -> dict del tema o None (publicar_redes.py lo usa si existe).
Histórico de 30 días en data/calendario_redes.json con lo que propone y cuenta (temas, guías, colecciones, sin tema).
"""

import os
import re
import sys
import unicodedata
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import TODAY, load_json, save_json  # noqa: E402

ARCHIVO = "calendario_redes.json"
DIAS = 30
SIN_REPETIR_DIAS = 3        # el mismo tema no vuelve en 3 días
PIEZAS_TEMA = 14            # piezas del tema que se ofrecen a la publicación
PESO_GUIA = 3.0             # las guías de temporada pesan más que las colecciones
PESO_COLECCION = 1.0
PESO_TENDENCIA = 1.5        # empuje a una colección que encaja con una tendencia del día


def log(m):
    print(f"[calendario-redes] {m}", flush=True)


def _plano(t):
    return unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().lower()


def _palabras(t):
    return {w for w in re.findall(r"[a-z]{4,}", _plano(t))}


def _fecha(clave):
    try:
        return datetime.strptime(str(clave)[:10], "%Y-%m-%d").date()
    except ValueError:
        return datetime.strptime(TODAY, "%Y-%m-%d").date()


def _estado():
    st = load_json(ARCHIVO, {})
    st.setdefault("turnos", {})
    st.setdefault("dias", {})
    return st


def _contar(st, dia, campo, n=1):
    d = st["dias"].setdefault(dia, {"temas": 0, "guias": 0, "colecciones": 0, "sin_tema": 0})
    d[campo] = d.get(campo, 0) + n


def _guardar(st):
    for k in sorted(st["turnos"])[:-DIAS * 3]:
        st["turnos"].pop(k)
    for k in sorted(st["dias"])[:-DIAS]:
        st["dias"].pop(k)
    st["actualizado"] = TODAY
    save_json(ARCHIVO, st)


# ------------------------------------------------------------------ candidatos reales
def _a_la_venta(ids, productos):
    out = []
    for i in ids:
        p = productos.get(i)
        if p and p.get("available", True) and not p.get("hidden") and not p.get("draft") and p.get("price_usd", 0) > 0:
            out.append(i)
    return out


def candidatos_guias(fecha, productos):
    """Guías de regalo vigentes con página real, con sus piezas reales a la venta."""
    doc = load_json("guias_regalo.json", {})
    try:
        antig = (fecha - datetime.strptime(str(doc.get("fecha", "")), "%Y-%m-%d").date()).days
    except ValueError:
        return []
    if abs(antig) > 2 or not doc.get("guias"):
        return []   # datos viejos: las páginas pueden haber cambiado
    try:
        import feeds_and_pages as fe
        import guias_regalo as gr
    except Exception as e:
        log(f"no pude leer las definiciones de guías: {str(e)[:80]}")
        return []
    show = fe.visible(list(productos.values()))
    fiestas = {t["clave"]: t for t in doc.get("temporadas", [])}
    out = []
    for g in doc["guias"]:
        skey, key = g.get("temporada"), g.get("clave")
        defin = next((x for x in gr.GUIAS_TEMPORADA.get(skey, []) if x["key"] == key), None)
        if not defin or not g.get("url_en") or not g.get("url_es"):
            continue
        t = fiestas.get(skey) or {}
        if gr.SEASONS.get(skey, {}).get("dated") and int(t.get("dias_laborables", 99)) < gr.MIN_LAB:
            continue   # ya no da tiempo a que llegue: no se promociona como regalo de esa fiesta
        ids = [p["id"] for p in gr.piezas_guia(defin, show)]
        ids = _a_la_venta(ids, productos)[:PIEZAS_TEMA]
        if len(ids) < 3:
            continue
        out.append({"clave": f"guia:{skey}:{key}", "tipo": "guia", "temporada": skey,
                    "titulo_en": gr.titulo_completo("en", skey, defin), "titulo_es": gr.titulo_completo("es", skey, defin),
                    "url_en": g["url_en"], "url_es": g["url_es"], "ids": ids,
                    "peso": PESO_GUIA + (1.0 if int(t.get("dias_laborables", 99)) <= 20 else 0.0)})
    return out


def candidatos_colecciones(productos, tendencias):
    doc = load_json("colecciones.json", {})
    palabras_tend = set()
    for t in tendencias:
        for campo in ([t.get("name_en"), t.get("name_es")] + list(t.get("motifs") or [])):
            palabras_tend |= _palabras(campo)
    out = []
    for c in doc.get("colecciones") or []:
        if not (c.get("url_en") and c.get("url_es") and c.get("titulo_en") and c.get("titulo_es")):
            continue
        ids = _a_la_venta(c.get("ids") or [], productos)[:PIEZAS_TEMA]
        if len(ids) < 3:
            continue
        peso = PESO_COLECCION
        encaja = _palabras(c["titulo_en"]) | _palabras(c["titulo_es"])
        if palabras_tend & encaja:
            peso += PESO_TENDENCIA
        out.append({"clave": f"coleccion:{c['url_en'].strip('/').split('/')[-1]}", "tipo": "coleccion",
                    "temporada": "", "titulo_en": c["titulo_en"], "titulo_es": c["titulo_es"],
                    "url_en": c["url_en"], "url_es": c["url_es"], "ids": ids, "peso": peso})
    return out


# ------------------------------------------------------------------ elección
def _gancho_preferido():
    """Tipo de gancho que viralidad.py ha visto funcionar (solo si el dueño encendió «aplicar»); si no, nada."""
    try:
        return (load_json("viralidad.json", {}).get("aplicado") or {}).get("gancho")
    except Exception:
        return None


def elegir(clave_turno, cands, usados_recientes):
    """El tema con más peso entre los que no se han usado en 3 días; los empates se reparten según el turno."""
    pref = _gancho_preferido()
    if pref:   # empujón pequeño (+0.75) al tema cuyo título tiene el gancho que mejor funciona
        try:
            from viralidad import clasificar_gancho
            cands = [dict(c, peso=c["peso"] + (0.75 if clasificar_gancho(c.get("titulo_en")) == pref else 0)) for c in cands]
        except Exception:
            pass
    libres = [c for c in cands if c["clave"] not in usados_recientes] or cands
    if not libres:
        return None
    semilla = sum(ord(ch) for ch in clave_turno)
    libres = sorted(libres, key=lambda c: (-c["peso"], c["clave"]))
    # entre los de peso parecido (hasta 1 punto menos que el mejor) se alterna para que haya variedad
    top = [c for c in libres if c["peso"] >= libres[0]["peso"] - 1.0]
    return top[semilla % len(top)]


def tema_para(clave_turno, productos=None, tendencias=None):
    """Tema de la publicación de un turno (clave 'AAAA-MM-DD-H'), o None si no hay página real que encaje."""
    st = _estado()
    if clave_turno in st["turnos"]:
        return st["turnos"][clave_turno] or None
    productos = productos if productos is not None else {
        p["id"]: p for p in load_json("products.json", {"products": []}).get("products", [])}
    fecha = _fecha(clave_turno)
    if tendencias is None:
        try:
            import tendencias as tmod
            tendencias = tmod.cargar_vigentes()
        except Exception:
            tendencias = []
    cands = candidatos_guias(fecha, productos) + candidatos_colecciones(productos, tendencias)
    desde = fecha - timedelta(days=SIN_REPETIR_DIAS)
    recientes = {v["clave"] for k, v in st["turnos"].items() if v and _fecha(k) >= desde and k != clave_turno}
    c = elegir(clave_turno, cands, recientes)
    dia = str(clave_turno)[:10]
    if not c:
        st["turnos"][clave_turno] = None
        _contar(st, dia, "sin_tema")
        _guardar(st)
        return None
    tema = {k: c[k] for k in ("clave", "tipo", "temporada", "titulo_en", "titulo_es", "url_en", "url_es", "ids")}
    tema["razon"] = ("guía de temporada con página propia" if c["tipo"] == "guia" else "colección con página propia") \
        + (" · encaja con una tendencia de hoy" if c["peso"] > PESO_COLECCION + 0.01 and c["tipo"] == "coleccion" else "")
    st["turnos"][clave_turno] = tema
    _contar(st, dia, "temas")
    _contar(st, dia, "guias" if c["tipo"] == "guia" else "colecciones")
    _guardar(st)
    return tema


if __name__ == "__main__":
    # Propone los temas de los dos turnos de hoy (17 y 1 UTC) sin publicar nada.
    for h in (17, 1):
        t = tema_para(f"{TODAY}-{h}")
        print(h, (t or {}).get("titulo_en"), "->", (t or {}).get("url_en"), len((t or {}).get("ids", [])), "piezas")
