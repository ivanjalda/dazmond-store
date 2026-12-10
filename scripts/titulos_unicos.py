#!/usr/bin/env python3
"""
DAZMOND — Títulos únicos (diario).

Hoy hay fichas con EXACTAMENTE el mismo nombre que otras (p. ej. 11 «All-Over Print Track Pants»). Google Shopping y
Bing penalizan los títulos repetidos y el cliente no distingue una pieza de otra.

Este motor da a cada pieza repetida un nombre propio EN/ES, corto y de lujo, a partir de DATOS REALES de la pieza
(tipo, color, género, texto del proveedor, datos de la ficha y, si se puede, lo que se ve en su foto). Reglas:
  · no inventa materiales, ni promesas, ni marcas; pasa por las reglas de auditoria_externa y por envio_veraz;
  · el nombre nuevo es único en toda la tienda; si Gemini no da uno válido, usa un nombre de apoyo con datos reales
    (género/diseño) y, como último recurso, un número de serie («No. 2» / «N.º 2»);
  · el diseño en varios colores mantiene el mismo nombre y solo cambia el color del final (« · Black »);
  · guarda el nombre anterior en data/textos_antes.json (volver: --revertir <id|todo>);
  · NUNCA toca precios (si cambiara alguno, no guarda); respeta owner_lock; marca la pieza con locked_copy para que
    el motor de cada hora no la pise.
Límite por vuelta: LIMITE diseños (--limite N). Una vez al día (--forzar para repetir).
Resultado: data/titulos_unicos.json (histórico de 30 días y contadores).
"""

import json
import os
import re
import sys
import traceback
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import textos_util as T  # noqa: E402
from dz_common import TODAY, notify  # noqa: E402

MOTOR = "titulos_unicos"
LIMITE = 30            # diseños (grupos de colores) por vuelta
MAX_NOMBRE = 48
GENERICAS = {"and", "the", "for", "with", "all", "over", "print", "unisex", "mens", "womens", "men", "women", "daz",
             "dazmond", "de", "para", "con", "y", "del", "la", "el", "los", "las", "pantalon", "camiseta"}


def partir(nombre):
    """«Camiseta X · Blanco» → («Camiseta X», «Blanco»)."""
    if " · " in (nombre or ""):
        a, b = nombre.rsplit(" · ", 1)
        return a.strip(), b.strip()
    return (nombre or "").strip(), ""


def clave(n):
    return re.sub(r"\W+", " ", (n or "").lower()).strip()


def grupo(p):
    return p.get("cg") or p["id"]


def color_clave(p):
    """«white», «White» y «Blanco» son el mismo color (diccionario de colores de feeds_and_pages)."""
    try:
        from feeds_and_pages import color_en
        return color_en((p.get("color") or "").strip()).lower()
    except Exception:
        return (p.get("color") or "").strip().lower()


def armar_unidades(vis):
    """Una «unidad» = un diseño con todos sus colores. Dentro de un mismo grupo (cg) pueden convivir varias piezas
    distintas con el mismo color (p. ej. 3 «Cropped Tee · White» con distinta estampación): la k-ésima pieza de cada
    color forma la unidad k. Devuelve {unidad: [piezas]} y {id de pieza: unidad}."""
    por_cg = defaultdict(list)
    for p in vis:
        por_cg[grupo(p)].append(p)
    unidades, de = {}, {}
    for cg, ps in por_cg.items():
        vistos = defaultdict(int)
        for p in sorted(ps, key=lambda q: q["id"]):
            col = color_clave(p)
            k = vistos[col]
            vistos[col] += 1
            u = cg if k == 0 else f"{cg}#{k + 1}"
            unidades.setdefault(u, []).append(p)
            de[p["id"]] = u
    return unidades, de


def familias_repetidas(vis):
    """Unidades cuyo nombre completo EN o ES coincide con el de otra unidad. Devuelve ({unidad: [piezas]}, nombres)."""
    unidades, de = armar_unidades(vis)
    por_nombre = defaultdict(set)
    for p in vis:
        for lang in ("en", "es"):
            n = clave(p.get(f"name_{lang}"))
            if n:
                por_nombre[(lang, n)].add(de[p["id"]])
    malos = {u for us in por_nombre.values() if len(us) > 1 for u in us}
    return {u: unidades[u] for u in sorted(malos)}, por_nombre


def sin_color(nombre, piezas, lang):
    """El color no va dentro del nombre propio (ya va al final, tras « · »)."""
    cols = {w.lower() for p in piezas for w in re.findall(r"[A-Za-zÁÉÍÓÚáéíóúñ]+", p.get("color") or "")}
    return not any(w.lower() in cols for w in re.findall(r"[A-Za-zÁÉÍÓÚáéíóúñ]+", nombre) if len(w) > 3)


def datos_diseno(piezas):
    p = piezas[0]
    return {"tipo": p.get("ai_type") or "", "titulo_proveedor": p.get("source_title") or "",
            "genero": p.get("gender") or "", "colores": sorted({q.get("color") or "" for q in piezas} - {""}),
            "nombre_actual_en": partir(p.get("name_en"))[0], "nombre_actual_es": partir(p.get("name_es"))[0],
            "descripcion_en": (p.get("desc_en") or "")[:260], "datos": T.lineas_reales(p, "en"),
            "material": p.get("material") or ""}


PROMPT = """You name pieces of DAZMOND & Co., an American luxury fashion house. Several products share EXACTLY the same name
and Google needs a different, own name for each. For every design below write ONE refined name in English and in Spanish.
Rules:
- 2 to 4 words (max {mx} characters), elegant and sober, like Saint Laurent or Hugo Boss. Keep the garment type in the name
  (track pants, dress, mug...). Use ONLY what is in the data or visible in the photo (print motif, pattern, cut, mood of the design).
- Do not mention the color (it is added later), nor sizes, price, brands, supplier, shipping or any promise. No emojis, no exclamation marks.
- Never invent fabrics, materials, origins or features that are not in the data.
- Every name must be different from the others in this list and from these taken names: {tomados}.
- The Spanish name is its natural translation or equivalent (not a copy of the English one when a Spanish word exists).
Designs (JSON): {datos}
Reply ONLY JSON: {{"nombres": [{{"clave": "...", "name_en": "", "name_es": ""}}]}}"""


def pedir_nombres(fam, tomados, usar_fotos=True):
    """fam = {cg: piezas}. Devuelve {cg: (name_en, name_es)} (lo que Gemini dé; se valida después)."""
    datos = {cg: datos_diseno(ps) for cg, ps in fam.items()}
    fotos = []
    if usar_fotos:
        for cg, ps in list(fam.items())[:10]:
            im = (ps[0].get("display_images") or [None])[0]
            f = T.foto_inline(im) if im else None
            if f:
                fotos.append({"text": f"Photo of design {cg}:"})
                fotos.append(f)
    out = T.ia_json(PROMPT.format(mx=MAX_NOMBRE, tomados=sorted(tomados)[:40], datos=json.dumps(datos, ensure_ascii=False)),
                    0.7, fotos)
    res = {}
    for x in (out or {}).get("nombres", []) if isinstance(out, dict) else []:
        if isinstance(x, dict) and x.get("clave") in fam and x.get("name_en") and x.get("name_es"):
            res[x["clave"]] = (str(x["name_en"]).strip(), str(x["name_es"]).strip())
    return res


def valido(en, es, piezas, usados):
    if not (6 <= len(en) <= MAX_NOMBRE and 6 <= len(es) <= MAX_NOMBRE + 6):
        return False
    ok1, _ = T.texto_limpio(en, "en")
    ok2, _ = T.texto_limpio(es, "es")
    if not (ok1 and ok2 and sin_color(en, piezas, "en") and sin_color(es, piezas, "es")):
        return False
    if clave(en) in usados["en"] or clave(es) in usados["es"]:
        return False
    return T.sin_inventos(f"{en} {es}", dict(T.hechos(piezas[0]), nombre=f"{piezas[0].get('name_en')} {piezas[0].get('name_es')}"))


def apoyo(piezas, usados, k0=2):
    """Nombre de apoyo con datos reales: género del diseño + tipo; si sigue repetido, número de serie."""
    p = piezas[0]
    be, bs = partir(p.get("name_en"))[0], partir(p.get("name_es"))[0]
    gen = (p.get("gender") or "") or ("women" if re.search(r"mujer|women", p.get("source_title") or "", re.I) else
                                      "men" if re.search(r"hombre|\bmen", p.get("source_title") or "", re.I) else "")
    cands = []
    if gen == "women":
        cands.append((f"Women's {be}", f"{bs} para mujer"))
    elif gen == "men":
        cands.append((f"Men's {be}", f"{bs} para hombre"))
    for en, es in cands:
        if clave(en) not in usados["en"] and clave(es) not in usados["es"]:
            return en, es, "apoyo"
    return None, None, "sin_nombre"   # sin «No. 2»: queda como está y se reintenta con la IA otro día


MENORES_EN = {"a", "an", "and", "as", "at", "by", "for", "in", "of", "on", "or", "the", "to", "with"}


def mayusculas(nombre, lang):
    """Inglés en Title Case (como las casas de lujo); español con mayúscula inicial. Siglas como DAZ se respetan."""
    palabras = (nombre or "").strip().split()
    out = []
    for i, w in enumerate(palabras):
        if w.isupper() and len(w) > 1:          # DAZ, DAZMOND, USA
            out.append(w)
        elif lang == "en":
            out.append(w.lower() if i and w.lower() in MENORES_EN else w[:1].upper() + w[1:].lower())
        else:
            out.append(w[:1].upper() + w[1:] if i == 0 else w)
    return " ".join(out)


def arreglar_mayusculas(products, mem):
    """Una pasada sobre los nombres que ya dio este motor: misma forma de escribir en toda la tienda."""
    n = 0
    for p in products:
        if not p.get("titulo_unico"):
            continue
        for lang in ("en", "es"):
            campo = f"name_{lang}"
            base, suf = partir(p.get(campo) or "")
            nuevo_base = mayusculas(base, lang)
            if re.search(r"\b(No\.|N\.º) \d+$", base):   # los «No. 2» antiguos vuelven a su nombre de antes
                reg = (mem.h["productos"].get(p["id"]) or {}).get(campo)
                if reg and reg.get("valor"):
                    p[campo] = reg["valor"]
                    n += 1
                continue
            nuevo = f"{nuevo_base} · {suf}" if suf else nuevo_base
            if nuevo != p.get(campo):
                p[campo] = nuevo
                n += 1
    return n


def aplicar(piezas, en, es, mem, hermanas=None):
    """Escribe el nombre nuevo conservando el color del final de cada pieza."""
    for p in piezas:
        for lang, base in (("en", en), ("es", es)):
            campo = f"name_{lang}"
            viejo = p.get(campo) or ""
            _, suf = partir(viejo)
            nuevo = f"{base} · {suf}" if suf else base
            if nuevo != viejo:
                mem.recordar(p["id"], campo, viejo)
                p[campo] = nuevo
        p["titulo_unico"] = TODAY
        p["locked_copy"] = True   # el motor de cada hora no lo vuelve a pisar con la plantilla
    for q in hermanas or ():      # el resto del grupo de colores también: así no se le copia el nombre de otra pieza
        q["locked_copy"] = True


def main():
    if T.argumento("--revertir"):
        n = T.revertir(T.valor_argumento("--revertir", defecto="todo"), ("name_en", "name_es"))
        print(f"[{MOTOR}] {n} nombres devueltos a su versión anterior")
        return 0
    if T.ya_hoy(MOTOR) and not T.argumento("--forzar"):
        T.log(MOTOR, "hoy ya se hizo")
        return 0
    limite = int(T.valor_argumento("--limite", defecto=LIMITE))
    data, products = T.cargar()
    antes = T.foto_precios(products)
    mem0 = T.Memoria()
    if arreglar_mayusculas(products, mem0):
        T.guardar_productos(data, products, antes, MOTOR)
        data, products = T.cargar()
        antes = T.foto_precios(products)
    vis = T.visibles(products)
    fam_todas, por_nombre = familias_repetidas(vis)
    piezas_rep = sum(len(v) for v in fam_todas.values())
    nombres_antes = sum(1 for v in por_nombre.values() if len(v) > 1)
    # solo se tocan diseños sin protección
    pend = {cg: ps for cg, ps in fam_todas.items() if not any(T.protegido(q) for q in ps)}
    lote = dict(list(pend.items())[:limite])
    usados = {"en": {k[1] for k in por_nombre if k[0] == "en"}, "es": {k[1] for k in por_nombre if k[0] == "es"}}
    # los nombres de las piezas del lote dejan de estar «ocupados» por ellas mismas
    for cg, ps in lote.items():
        for q in ps:
            for lang in ("en", "es"):
                usados[lang].discard(clave(q.get(f"name_{lang}")))
    # y los que se queden sin cambiar siguen ocupados
    for cg, ps in fam_todas.items():
        if cg not in lote:
            for q in ps:
                for lang in ("en", "es"):
                    usados[lang].add(clave(q.get(f"name_{lang}")))

    mem = T.Memoria()
    hechas, por_ia, por_apoyo, por_numero, ejemplos = 0, 0, 0, 0, []
    if lote and T.ia_lista():
        grupos = defaultdict(list)       # lo repetido entre sí va junto a Gemini (nombres distintos entre ellos)
        for cg, ps in lote.items():
            grupos[(clave(partir(ps[0].get("name_en"))[0]), clave(partir(ps[0].get("name_es"))[0]))].append(cg)
        ofrecidos = {}
        for cgs in grupos.values():
            for i in range(0, len(cgs), 10):
                trozo = {cg: lote[cg] for cg in cgs[i:i + 10]}
                if T.ia_agotada():
                    break
                ofrecidos.update(pedir_nombres(trozo, usados["en"]))
    else:
        ofrecidos = {}
    for cg, ps in lote.items():
        viejo_en, viejo_es = ps[0].get("name_en"), ps[0].get("name_es")
        cand = ofrecidos.get(cg)
        if cand and valido(cand[0], cand[1], ps, usados):
            en, es, via = cand[0], cand[1], "ia"
        else:
            en, es, via = apoyo(ps, usados)
        if not en:
            continue
        en, es = mayusculas(en, "en"), mayusculas(es, "es")
        usados["en"].add(clave(en))
        usados["es"].add(clave(es))
        aplicar(ps, en, es, mem, [q for q in vis if grupo(q) == grupo(ps[0])])
        hechas += len(ps)
        por_ia += via == "ia"
        por_apoyo += via == "apoyo"
        por_numero += via == "numero"
        if len(ejemplos) < 12:
            ejemplos.append({"id": ps[0]["id"], "antes_en": viejo_en, "despues_en": ps[0]["name_en"],
                             "antes_es": viejo_es, "despues_es": ps[0]["name_es"], "via": via})
    if hechas:
        mem.guardar()
        if not T.guardar_productos(data, products, antes, MOTOR):
            return 0
    vis2 = T.visibles(products)
    resta, _ = familias_repetidas(vis2)
    dup_piezas_despues = sum(len(v) for v in resta.values())
    met = {"piezas_repetidas_antes": piezas_rep, "piezas_repetidas_despues": dup_piezas_despues, "disenos_renombrados": len(lote),
           "piezas_renombradas": hechas, "nombres_por_ia": por_ia, "nombres_de_apoyo": por_apoyo, "nombres_con_numero": por_numero,
           "pendientes": max(0, len(pend) - len(lote)), "nombres_repetidos_antes": nombres_antes}
    T.registrar(MOTOR, met, {"ejemplos": ejemplos}, sumar=("piezas_renombradas",))
    T.log(MOTOR, f"{piezas_rep} piezas con nombre repetido → {dup_piezas_despues} · {len(lote)} diseños renombrados "
                 f"({hechas} piezas; {por_ia} con IA, {por_apoyo} con datos de apoyo, {por_numero} con número) · pendientes: {met['pendientes']}")
    for e in ejemplos[:5]:
        T.log(MOTOR, f"   {e['antes_en']}  →  {e['despues_en']}   |   {e['antes_es']}  →  {e['despues_es']}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        notify("🏷️ Los títulos únicos tuvieron un fallo:\n" + traceback.format_exc()[-500:])
        sys.exit(0)
