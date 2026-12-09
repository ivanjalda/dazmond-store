#!/usr/bin/env python3
"""
DAZMOND — Traducciones (diario).

Detecta, en TODA la web (no solo en los catálogos de Google), campos mezclados de idioma y los corrige:
  · name_en con español  («… · Negro», palabras españolas)         · name_es con inglés obvio («… · White And Black»)
  · desc_en con español                                             · desc_es con inglés
  · color: un mismo campo se enseña en las dos lenguas («Blanco» en la web inglesa, «White» en la española).
    Se guardan color_en y color_es (con el diccionario de colores de feeds_and_pages.py) y la web/los catálogos
    enseñan cada uno en su idioma. El campo color original no se toca.
Los colores y la parte final de los nombres (« · Color») se corrigen con el diccionario (sin IA). El resto
(palabras sueltas en nombres y descripciones enteras) lo traduce Gemini (scripts/ai_vision.py) y el resultado pasa por
las reglas de auditoria_externa y por la prueba de «nada inventado» (ni cifras ni materiales nuevos).
Un nombre no se cambia si el cambio lo dejaría igual que el de otra pieza. Guarda lo anterior en
data/textos_antes.json (volver: --revertir <id|todo>), respeta owner_lock, marca la pieza con locked_copy y NUNCA toca precios.
Límite por vuelta: LIMITE piezas con IA (--limite N). Una vez al día (--forzar para repetir).
Resultado: data/traducciones.json (histórico de 30 días y contadores).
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

MOTOR = "traducciones"
LIMITE = 40

# inglés → español (colores); el español → inglés sale de feeds_and_pages.COLOR_EN
EN_ES = {"white": "Blanco", "black": "Negro", "purple": "Morado", "red": "Rojo", "yellow": "Amarillo", "pink": "Rosa",
         "gray": "Gris", "grey": "Gris", "green": "Verde", "gold": "Dorado", "blue": "Azul", "brown": "Marrón",
         "silver": "Plateado", "orange": "Naranja", "beige": "Beige", "navy": "Azul marino", "burgundy": "Burdeos",
         "cream": "Crema", "turquoise": "Turquesa", "fuchsia": "Fucsia", "lilac": "Lila", "khaki": "Caqui",
         "maroon": "Granate", "wine": "Vino", "sand": "Arena", "mint": "Menta", "coral": "Coral", "mustard": "Mostaza",
         "olive": "Oliva", "ivory": "Marfil", "multicolor": "Multicolor", "transparent": "Transparente", "clear": "Transparente",
         "stone": "Piedra", "tan": "Canela", "charcoal": "Carbón", "teal": "Verde azulado", "lavender": "Lavanda",
         "salmon": "Salmón", "rose": "Rosa", "peach": "Melocotón", "ivory": "Marfil", "oyster": "Ostra"}
ADJ_ES = {"light": "claro", "dark": "oscuro", "deep": "intenso", "medium": "medio", "royal": "real", "sky": "cielo",
          "baby": "bebé", "forest": "bosque", "military": "militar", "heather": "jaspeado", "hot": "fuerte",
          "pastel": "pastel", "neon": "neón", "vintage": "vintage", "sport": "deportivo", "collegiate": "universitario"}
BASES = {"white", "black", "purple", "red", "yellow", "pink", "gray", "grey", "green", "gold", "blue", "brown", "silver",
         "orange", "beige", "burgundy", "cream", "turquoise", "fuchsia", "lilac", "khaki", "maroon", "wine", "sand", "mint",
         "coral", "mustard", "olive", "ivory", "navy", "stone", "tan", "charcoal", "teal", "lavender", "salmon", "rose", "peach"}


def titulo(t):
    return " ".join(w[:1].upper() + w[1:].lower() if w.lower() not in ("y", "and") else w.lower() for w in t.split())


def color_a_en(c):
    from feeds_and_pages import color_en
    out = color_en(c or "").replace("&", "and")
    return titulo(re.sub(r"\s+", " ", out).strip())


def color_a_es(c):
    """Color (en inglés o español) → español con el diccionario. None si alguna palabra no está en el diccionario."""
    en = color_a_en(c)
    if not en:
        return None
    partes = re.split(r"\s+and\s+", en, flags=re.I)
    res = []
    for parte in partes:
        pal = parte.lower().split()
        if not pal:
            return None
        if pal == ["navy"] or pal == ["navy", "blue"]:
            res.append("Azul marino")
            continue
        base = pal[-1]
        adjs = pal[:-1]
        if base not in EN_ES and base not in BASES and len(pal) == 1 and pal[0] in ADJ_ES:
            return None
        if base not in EN_ES:
            return None
        if any(a not in ADJ_ES for a in adjs):
            return None
        res.append(" ".join([EN_ES[base]] + [ADJ_ES[a] for a in adjs]))
    return titulo(" y ".join(res)).replace(" Y ", " y ")


def partir(nombre):
    if " · " in (nombre or ""):
        a, b = nombre.rsplit(" · ", 1)
        return a.strip(), b.strip()
    return (nombre or "").strip(), ""


def clave(n):
    return re.sub(r"\W+", " ", (n or "").lower()).strip()


def espanol_en(texto):
    A = T.reglas()
    return A.idioma_equivocado(texto, "en")


def ingles_en_es(texto):
    A = T.reglas()
    return [w for w in A.palabras(texto) if w in A.EN_PALABRAS and w not in A.NEUTRAS]


PROMPT = """TRADUCIR. You are the translator of DAZMOND & Co., an American luxury fashion house.
For every item translate the text into the language in "a" ("en" = natural American English, "es" = natural Spanish).
Rules: keep proper nouns, design names and the brand (DAZMOND, DAZ) as they are; keep numbers, sizes and measurements exactly;
sober luxury tone; do NOT add facts, materials, numbers, promises or brands that the text does not have; never write
"worldwide" / "a todo el mundo" (say tracked international shipping); no emojis. Names stay short names (no sentences).
ITEMS: {items}
Reply ONLY JSON: {{"items": [{{"clave": "...", "texto": "..."}}]}}"""


def traducir(items):
    """items = {clave: {"texto": ..., "a": "en"|"es"}} → {clave: texto traducido}."""
    out = T.ia_json(PROMPT.format(items=json.dumps(items, ensure_ascii=False)), 0.2)
    res = {}
    for x in (out or {}).get("items", []) if isinstance(out, dict) else []:
        if isinstance(x, dict) and x.get("clave") in items and str(x.get("texto") or "").strip():
            res[x["clave"]] = str(x["texto"]).strip()
    return res


def traduccion_valida(nuevo, viejo, lang, es_nombre):
    ok, _ = T.texto_limpio(nuevo, lang)
    if not ok or nuevo == viejo:
        return False
    if not (0.4 <= len(nuevo) / max(1, len(viejo)) <= 2.5):
        return False
    if set(re.findall(r"\d+", nuevo)) != set(re.findall(r"\d+", viejo)):
        return False
    if es_nombre and len(nuevo) > 60:
        return False
    if lang == "en" and espanol_en(nuevo):
        return False
    if lang == "es" and len(ingles_en_es(nuevo)) >= (2 if es_nombre else 4):
        return False
    return T.sin_inventos(nuevo, {"original": viejo})


def detectar(p):
    """Campos mezclados de una pieza: lista de (campo, motivo)."""
    f = []
    n_en, n_es = p.get("name_en") or "", p.get("name_es") or ""
    b_en, s_en = partir(n_en)
    b_es, s_es = partir(n_es)
    if espanol_en(b_en):
        f.append(("name_en", "palabras en español"))
    if s_en and espanol_en(s_en):
        f.append(("name_en", "color en español"))
    if len(ingles_en_es(b_es)) >= 2:
        f.append(("name_es", "palabras en inglés"))
    if s_es and ingles_en_es(s_es):
        f.append(("name_es", "color en inglés"))
    if len(espanol_en(p.get("desc_en") or "")) >= 2:
        f.append(("desc_en", "texto en español"))
    if len(ingles_en_es(p.get("desc_es") or "")) >= 3:
        f.append(("desc_es", "texto en inglés"))
    c = p.get("color") or ""
    if c and not p.get("color_en") and espanol_en(c):
        f.append(("color", "color en español que la web inglesa también enseña"))
    return f


def main():
    if T.argumento("--revertir"):
        n = T.revertir(T.valor_argumento("--revertir", defecto="todo"), ("name_en", "name_es", "desc_en", "desc_es"))
        print(f"[{MOTOR}] {n} textos devueltos a su versión anterior")
        return 0
    if T.ya_hoy(MOTOR) and not T.argumento("--forzar"):
        T.log(MOTOR, "hoy ya se hizo")
        return 0
    limite = int(T.valor_argumento("--limite", defecto=LIMITE))
    data, products = T.cargar()
    antes = T.foto_precios(products)
    vis = T.visibles(products)
    detect = {p["id"]: detectar(p) for p in vis}
    por_campo = Counter(c for fs in detect.values() for c, _ in fs)
    nombres_vistos = {l: Counter(clave(q.get(f"name_{l}")) for q in vis) for l in ("en", "es")}
    mem = T.Memoria()
    corr = Counter()
    ejemplos = {"name_en": [], "name_es": [], "desc_en": [], "desc_es": [], "color": []}

    def cambiar(p, campo, nuevo, tipo):
        viejo = p.get(campo) or ""
        if nuevo == viejo:
            return False
        if campo.startswith("name_"):
            lang = campo[-2:]
            k_old, k_new = clave(viejo), clave(nuevo)
            if k_new != k_old and nombres_vistos[lang][k_new] > 0:
                corr["nombre_dejaria_repetido"] += 1   # no se cambia: dejaría el nombre igual que el de otra pieza
                return False
            nombres_vistos[lang][k_old] -= 1
            nombres_vistos[lang][k_new] += 1
        mem.recordar(p["id"], campo, viejo)
        p[campo] = nuevo
        p["locked_copy"] = True    # el motor de cada hora no lo vuelve a pisar
        p["traduccion"] = TODAY
        corr[campo] += 1
        if len(ejemplos[campo]) < 8:
            ejemplos[campo].append({"id": p["id"], "antes": viejo, "despues": nuevo, "via": tipo})
        return True

    # 1) colores y final de los nombres: diccionario, sin IA
    for p in vis:
        if T.protegido(p):
            continue
        c = p.get("color") or ""
        if c:
            ce, ces = color_a_en(c), color_a_es(c)
            cam = False
            if ce and p.get("color_en") != ce:
                p["color_en"], cam = ce, True
            if ces and p.get("color_es") != ces:
                p["color_es"], cam = ces, True
            if cam:
                corr["color"] += 1
                if len(ejemplos["color"]) < 8:
                    ejemplos["color"].append({"id": p["id"], "antes": c, "despues": f"EN {p.get('color_en')} / ES {p.get('color_es', '(sin cambio)')}", "via": "diccionario"})
        for lang in ("en", "es"):
            base, suf = partir(p.get(f"name_{lang}"))
            if suf:
                nuevo_suf = color_a_en(suf) if lang == "en" else color_a_es(suf)
                if nuevo_suf and nuevo_suf != suf and ((lang == "en" and espanol_en(suf)) or (lang == "es" and ingles_en_es(suf))):
                    cambiar(p, f"name_{lang}", f"{base} · {nuevo_suf}", "diccionario")

    # 2) palabras sueltas y descripciones enteras: Gemini (por vuelta, con límite)
    pend = [p for p in vis if not T.protegido(p) and any(c in ("name_en", "name_es", "desc_en", "desc_es") for c, _ in detect[p["id"]])]
    hechas_ia, sin_resp, rechazos = 0, 0, Counter()
    if pend and T.ia_lista():
        for i in range(0, min(len(pend), limite), 8):
            if T.ia_agotada():
                break
            trozo = pend[i:i + 8]
            items = {}
            for p in trozo:
                for campo, _ in detect[p["id"]]:
                    if campo not in ("name_en", "name_es", "desc_en", "desc_es"):
                        continue
                    lang = campo[-2:]
                    txt = p.get(campo) or ""
                    base, suf = partir(txt) if campo.startswith("name_") else (txt, "")
                    items[f"{p['id']}|{campo}"] = {"texto": base, "a": lang}
            res = traducir(items) if items else {}
            if items and not res:
                sin_resp += 1
            for k, nuevo in res.items():
                pid, campo = k.split("|")
                p = next(q for q in trozo if q["id"] == pid)
                lang = campo[-2:]
                viejo = p.get(campo) or ""
                if campo.startswith("name_"):
                    base, suf = partir(viejo)
                    if not traduccion_valida(nuevo, base, lang, True):
                        rechazos[campo] += 1
                        continue
                    final = f"{nuevo} · {suf}" if suf else nuevo
                else:
                    if not traduccion_valida(nuevo, viejo, lang, False):
                        rechazos[campo] += 1
                        continue
                    final = nuevo
                if cambiar(p, campo, final, "ia"):
                    hechas_ia += 1
    if sum(corr.values()):
        mem.guardar()
        if not T.guardar_productos(data, products, antes, MOTOR):
            return 0
    resto = {p["id"]: detectar(p) for p in vis}
    por_campo_despues = Counter(c for fs in resto.values() for c, _ in fs)
    met = {"piezas_revisadas": len(vis), "piezas_con_mezcla_antes": sum(1 for v in detect.values() if v),
           "piezas_con_mezcla_despues": sum(1 for v in resto.values() if v),
           "name_en_con_espanol_antes": por_campo["name_en"], "name_en_con_espanol_despues": por_campo_despues["name_en"],
           "name_es_con_ingles_antes": por_campo["name_es"], "name_es_con_ingles_despues": por_campo_despues["name_es"],
           "desc_en_con_espanol_antes": por_campo["desc_en"], "desc_en_con_espanol_despues": por_campo_despues["desc_en"],
           "desc_es_con_ingles_antes": por_campo["desc_es"], "desc_es_con_ingles_despues": por_campo_despues["desc_es"],
           "colores_sin_idioma_antes": por_campo["color"], "colores_sin_idioma_despues": por_campo_despues["color"],
           "campos_corregidos": sum(corr[c] for c in ("name_en", "name_es", "desc_en", "desc_es", "color")),
           "corregidos_con_ia": hechas_ia, "sin_respuesta_ia": sin_resp, "rechazados": sum(rechazos.values()),
           "no_cambiados_por_repetir_nombre": corr["nombre_dejaria_repetido"]}
    T.registrar(MOTOR, met, {"ejemplos": ejemplos, "rechazados_por_campo": dict(rechazos)}, sumar=("campos_corregidos",))
    T.log(MOTOR, f"piezas con mezcla de idioma {met['piezas_con_mezcla_antes']} → {met['piezas_con_mezcla_despues']} · "
                 f"corregidos {met['campos_corregidos']} campos ({hechas_ia} con IA) · rechazados {dict(rechazos)}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        notify("🌐 Las traducciones tuvieron un fallo:\n" + traceback.format_exc()[-500:])
        sys.exit(0)
