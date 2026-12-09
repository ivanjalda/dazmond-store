#!/usr/bin/env python3
"""
DAZMOND — Descripciones con nota (diario).

Puntúa de 0 a 100 la descripción EN y la ES de cada pieza a la venta:
  · longitud útil (ni escueta ni un tochazo) · ventajas claras · composición y cuidados SI existen en los datos
  · talla / ajuste · sin relleno de marketing · sin frases repetidas ni la misma descripción en otra pieza
  · sin promesas falsas (envío «a todo el mundo»…) ni marcas ajenas.
Las peores (nota baja) se reescriben con Gemini (scripts/ai_vision.py) usando SOLO los datos reales de la pieza
(tipo, color, material, tallas, líneas de la ficha, cuidados del proveedor). Cada texto nuevo pasa por:
  dz_common.envio_veraz y las reglas de auditoria_externa (marcas ajenas, promesas falsas, idioma, emojis),
  una prueba de «nada inventado» (ni materiales ni cifras que no estén en los datos) y la comprobación de que
  mejora de verdad la nota. Si no pasa, no se cambia nada.
Guarda el texto anterior en data/textos_antes.json (volver: --revertir <id|todo>), marca la pieza con locked_copy
(el motor de cada hora no la pisa), respeta owner_lock y NUNCA toca precios.
Límite por vuelta: LIMITE piezas (--limite N). Una vez al día (--forzar para repetir).
Resultado: data/descripciones.json (histórico de 30 días y contadores).
"""

import json
import os
import re
import sys
import traceback
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import textos_util as T  # noqa: E402
from dz_common import TODAY, notify  # noqa: E402

MOTOR = "descripciones"
LIMITE = 25        # piezas reescritas por vuelta
UMBRAL = 60        # por debajo de esta nota se reescribe
MEJORA_MIN = 10    # puntos mínimos de mejora para aceptar el texto nuevo

RELLENO = {
    "en": r"redefine|avant-garde|defies|commanding|contemporary expression|essential garment|for those (?:who )?seek|"
          r"stand out|elevate|unparalleled|effortless(?:ly)?|meticulous|impeccable|touch of sophisticated|conceived to|"
          r"exclusivity|absolute comfort|expressive|distinctive|timeless presence|urban setting|every step",
    "es": r"redefine|vanguardista|desaf[ií]a|imponente|expresi[oó]n contempor[aá]nea|prenda esencial|quienes buscan|"
          r"destacar|eleva|inigualable|sin esfuerzo|meticulos|impecable|toque de|exclusividad|comodidad absoluta|"
          r"expresiv|distintiv|presencia atemporal|entorno urbano|cada paso",
}
VENTAJAS = {
    "en": r"comfort|soft|lightweight|warm|stretch|breathable|relaxed|drape|versatile|durable|easy|movement|everyday|layer|"
          r"pockets?|zip|closure|lined|lining|adjustable|waist|collar|hood|sleeves?|fold|pack",
    "es": r"comod|suave|ligero|abrigad|el[aá]stic|transpirable|holgad|ca[ií]da|vers[aá]til|duradero|movimiento|diario|"
          r"capas|bolsillos?|cierre|forrad|ajustable|cintura|cuello|capucha|mangas?|plegable|cremallera",
}
AJUSTE = {
    "en": r"\bfit\b|relaxed|oversized|slim|regular|true to size|silhouette|\bcut\b|\bsizes?\b|loose|tailored|straight",
    "es": r"ajuste|holgad|entallad|\btallas?\b|corte|silueta|recto|oversize|a medida|regular",
}
GENERICAS = set("the and for with that this made order each piece from your you are our del los las con una por para que este esta cada pieza".split())


def frases(t):
    return [f.strip() for f in re.split(r"(?<=[.!?])\s+", t or "") if f.strip()]


def puntuar(txt, lang, h, repetida=False):
    """Nota 0-100 y razones de los puntos perdidos."""
    from dz_common import envio_veraz
    t = envio_veraz(txt or "")      # se puntúa lo que ve el cliente (la web ya corrige «a todo el mundo»)
    razones, nota = [], 0
    n = len(t.strip())
    if n >= 180 and n <= 520:
        nota += 25
    elif n >= 80:
        nota += int(25 * min(n, 180) / 180) if n < 180 else 15
        razones.append("muy corta" if n < 180 else "muy larga")
    else:
        razones.append("sin cuerpo")
    v = len(set(re.findall(VENTAJAS[lang], t, re.I)))
    nota += 15 if v >= 2 else 7 if v == 1 else 0
    if v < 2:
        razones.append("pocas ventajas claras")
    datos = " ".join(h.get("datos_en", []) + h.get("datos_es", []) + h.get("cuidados", [])) + " " + str(h.get("material", ""))
    pal = {w for w in re.findall(r"[a-záéíóúñ]{5,}", datos.lower()) if w not in GENERICAS}
    if not datos.strip():
        nota += 15                       # no hay datos de composición/cuidados: nada que exigir
    elif any(w in t.lower() for w in pal) or T.materiales_en(t) & T.materiales_en(datos):
        nota += 15
    else:
        razones.append("no usa la composición/cuidados que sí existen")
    if re.search(AJUSTE[lang], t, re.I):
        nota += 15
    else:
        razones.append("sin ajuste/talla")
    r = len(re.findall(RELLENO[lang], t, re.I))
    nota += max(0, 15 - 5 * r)
    if r:
        razones.append(f"{r} frases de relleno")
    fs = [re.sub(r"\W+", " ", f.lower()) for f in frases(t)]
    rep = len(fs) - len(set(fs))
    ini = [" ".join(f.split()[:3]) for f in fs if len(f.split()) >= 4]
    rep += len(ini) - len(set(ini))
    nota += 0 if (rep or repetida) else 15
    if rep:
        razones.append("frases repetidas")
    if repetida:
        razones.append("igual que otra pieza")
    ok, motivo = T.texto_limpio(t, lang)
    if not ok:
        nota -= 30
        razones.append(motivo)
    return max(0, min(100, nota)), razones


PROMPT = """You are the copywriter of DAZMOND & Co., an American luxury fashion house (made-to-order pieces, tracked international shipping).
REWRITE_DESC: rewrite the product description in English and in Spanish using ONLY the facts below.
Rules:
- 3 or 4 short, sober sentences (about 45-80 words in English). Style of Saint Laurent or Hugo Boss: no hype, no emojis, no exclamation marks.
- Sentence 1: what the piece is. Then clear advantages that follow from the facts (cut, closure, fit, size range, color).
- Mention composition or care ONLY if it appears in the facts. Mention the fit or the size range if the facts allow it.
- You may say it is made to order and shipped internationally with tracking. NEVER say worldwide / a todo el mundo, free, best, sale, guarantee.
- NEVER invent fabrics, materials, measurements, numbers, origins, certifications or health effects. Never mention other brands or the supplier.
- Avoid filler such as: redefines, avant-garde, commanding presence, stand out, effortless, meticulous, timeless, exclusivity.
- Do not repeat sentences. Spanish must read natural (not a literal copy).
Current English text (to improve, do not copy its filler): {actual}
FACTS: {hechos}
Reply ONLY JSON: {{"desc_en": "", "desc_es": ""}}"""


def evaluar(vis, todas_en, todas_es):
    """Nota de cada pieza (la peor de EN y ES) y sus razones."""
    cuenta_en, cuenta_es = Counter(todas_en), Counter(todas_es)
    notas = {}
    for p in vis:
        h = T.hechos(p)
        ne, re_ = puntuar(p.get("desc_en"), "en", h, cuenta_en[p.get("desc_en") or ""] > 1)
        ns, rs = puntuar(p.get("desc_es"), "es", h, cuenta_es[p.get("desc_es") or ""] > 1)
        notas[p["id"]] = (min(ne, ns), ne, ns, sorted(set(re_ + rs)))
    return notas


def reescribir(p, h):
    """Pide el texto nuevo a Gemini. (desc_en, desc_es) o None."""
    out = T.ia_json(PROMPT.format(actual=(p.get("desc_en") or "")[:500], hechos=json.dumps(h, ensure_ascii=False)), 0.4)
    if not isinstance(out, dict):
        return None
    en, es = str(out.get("desc_en") or "").strip(), str(out.get("desc_es") or "").strip()
    return (en, es) if en and es else None


def aceptar(en, es, h, nota_vieja, usados):
    """(ok, motivo). Reglas de la auditoría, nada inventado y mejora real de la nota."""
    from dz_common import envio_veraz
    for txt, lang in ((en, "en"), (es, "es")):
        if not 150 <= len(txt) <= 560:
            return False, "longitud"
        ok, motivo = T.texto_limpio(envio_veraz(txt), lang)
        if not ok or envio_veraz(txt) != txt:
            return False, motivo or "envío mundial"
        if not T.sin_inventos(txt, h):
            return False, "datos inventados"
        if txt in usados:
            return False, "repetida"
    A = T.reglas()
    if len([w for w in A.palabras(es) if w in A.EN_PALABRAS and w not in A.NEUTRAS]) >= 3:
        return False, "inglés en el texto español"
    ne, _ = puntuar(en, "en", h)
    ns, _ = puntuar(es, "es", h)
    if min(ne, ns) < max(nota_vieja + MEJORA_MIN, 70):
        return False, "no mejora lo bastante"
    return True, ""


def main():
    if T.argumento("--revertir"):
        n = T.revertir(T.valor_argumento("--revertir", defecto="todo"), ("desc_en", "desc_es"))
        print(f"[{MOTOR}] {n} descripciones devueltas a su versión anterior")
        return 0
    if T.ya_hoy(MOTOR) and not T.argumento("--forzar"):
        T.log(MOTOR, "hoy ya se hizo")
        return 0
    limite = int(T.valor_argumento("--limite", defecto=LIMITE))
    data, products = T.cargar()
    antes = T.foto_precios(products)
    vis = T.visibles(products)
    notas = evaluar(vis, [p.get("desc_en") or "" for p in vis], [p.get("desc_es") or "" for p in vis])
    media_antes = sum(v[0] for v in notas.values()) / max(1, len(notas))
    bajas = sorted((p for p in vis if notas[p["id"]][0] < UMBRAL and not T.protegido(p) and not p.get("desc_mejorada")),
                   key=lambda p: notas[p["id"]][0])
    razones = Counter(r for p in vis for r in notas[p["id"]][3])
    usados = {p.get("desc_en") for p in vis} | {p.get("desc_es") for p in vis}
    mem = T.Memoria()
    hechas, intentos, rechazos, sin_resp, ejemplos = 0, 0, Counter(), 0, []
    if bajas and T.ia_lista():
        for p in bajas:
            if hechas >= limite or T.ia_agotada():
                break
            intentos += 1
            h = T.hechos(p)
            nuevo = reescribir(p, h)
            if not nuevo:
                sin_resp += 1
                continue
            ok, motivo = aceptar(nuevo[0], nuevo[1], h, notas[p["id"]][0], usados)
            if not ok:
                rechazos[motivo] += 1
                continue
            e0, s0 = p.get("desc_en"), p.get("desc_es")
            mem.recordar(p["id"], "desc_en", e0)
            mem.recordar(p["id"], "desc_es", s0)
            p["desc_en"], p["desc_es"] = nuevo
            p["desc_mejorada"] = TODAY
            p["locked_copy"] = True    # el motor de cada hora no lo vuelve a pisar con la plantilla
            usados.update(nuevo)
            hechas += 1
            if len(ejemplos) < 12:
                ejemplos.append({"id": p["id"], "nota_antes": notas[p["id"]][0], "antes_en": e0, "despues_en": nuevo[0],
                                 "antes_es": s0, "despues_es": nuevo[1]})
    if hechas:
        mem.guardar()
        if not T.guardar_productos(data, products, antes, MOTOR):
            return 0
    notas2 = evaluar(vis, [p.get("desc_en") or "" for p in vis], [p.get("desc_es") or "" for p in vis])
    media_despues = sum(v[0] for v in notas2.values()) / max(1, len(notas2))
    for e in ejemplos:
        e["nota_despues"] = notas2[e["id"]][0]
    met = {"piezas_puntuadas": len(vis), "nota_media_antes": round(media_antes, 1), "nota_media_despues": round(media_despues, 1),
           "bajo_umbral_antes": sum(1 for v in notas.values() if v[0] < UMBRAL),
           "bajo_umbral_despues": sum(1 for v in notas2.values() if v[0] < UMBRAL),
           "reescritas": hechas, "intentos": intentos, "sin_respuesta_ia": sin_resp, "rechazadas": sum(rechazos.values())}
    T.registrar(MOTOR, met, {"ejemplos": ejemplos, "motivos_de_rechazo": dict(rechazos),
                             "fallos_mas_comunes": dict(razones.most_common(8))}, sumar=("reescritas",))
    T.log(MOTOR, f"nota media {met['nota_media_antes']} → {met['nota_media_despues']} · bajo {UMBRAL}: {met['bajo_umbral_antes']} → "
                 f"{met['bajo_umbral_despues']} · reescritas {hechas}/{intentos} · rechazadas {dict(rechazos)}")
    for e in ejemplos[:5]:
        T.log(MOTOR, f"   {e['id'][-30:]} ({e['nota_antes']} → {e['nota_despues']})")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        notify("📝 Las descripciones con nota tuvieron un fallo:\n" + traceback.format_exc()[-500:])
        sys.exit(0)
