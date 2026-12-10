#!/usr/bin/env python3
"""
DAZMOND — Búsqueda interna: qué busca la gente en la web y qué no encuentra (diario; solo lectura, anónimo).

El buscador de la web (assets/app.js) anota cada búsqueda sin datos personales: texto normalizado (solo a-z, 0-9 y
espacios; se descartan las que llevan arroba o muchas cifras) y nº de resultados, en el mismo contador anónimo de la
medición (Firebase stats/m2_AAAAMMDD, claves bq__, bq0__, bn__). Este motor las lee con medicion.web_dia y:
  · lista las búsquedas más frecuentes (30 días);
  · lista las que dieron 0 resultados y propone qué hacer:
      - «ya resuelta»: con los sinónimos EN/ES actuales el buscador SÍ encuentra piezas (búsqueda anterior al cambio);
      - «errata probable»: el catálogo tiene una palabra casi igual → añadir sinónimo o corregir (se propone, no se aplica);
      - «hueco de catálogo»: nadie vende eso aquí → idea de colección o diseño para revisar (nunca se crea solo).
Los sinónimos se leen de assets/app.js (una sola fuente de verdad: SINONIMOS).
Resultado: data/busqueda_interna.json.   Uso:  python3 scripts/busqueda_interna.py
"""

import difflib
import os
import re
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import NOW, ROOT, load_json, save_json  # noqa: E402
import lectura_medicion as lm  # noqa: E402

MIN_BUSQUEDAS_HUECO = 2     # una búsqueda suelta no se considera hueco de catálogo
TOP = 20


def log(m):
    print(f"[búsqueda interna] {m}", flush=True)


def nrm(s):
    s = unicodedata.normalize("NFD", str(s or "").lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def sinonimos_de_app():
    """Grupos de sinónimos EN/ES que usa el buscador (se leen de assets/app.js: const SINONIMOS = [[...], ...])."""
    try:
        with open(os.path.join(ROOT, "assets", "app.js"), encoding="utf-8") as f:
            js = f.read()
        bloque = js[js.index("const SINONIMOS = ["):js.index("].map(g => g.map(nrm))")]
        return [[nrm(x) for x in re.findall(r"'([^']+)'", g)] for g in re.findall(r"\[([^\[\]]*)\]", bloque[len("const SINONIMOS = ["):])]
    except (OSError, ValueError):
        return []


def mapa_sinonimos(grupos):
    m = {}
    for g in grupos:
        for w in g:
            m[w] = m.get(w, []) + [o for o in g if o != w]
    return m


def tiene_palabra(txt, w):
    return re.search(r"(^|[^a-z0-9])" + re.escape(w) + r"(s|es)?($|[^a-z0-9])", txt) is not None


def alternativas(w, sinon):
    bases = []
    for b in (w, re.sub(r"s$", "", w), re.sub(r"es$", "", w)):
        if len(b) > 1 and b not in bases:
            bases.append(b)
    alt = []
    for b in bases:
        alt += sinon.get(b, [])
    return bases[1:] + alt


def texto_pieza(p):
    return nrm(" ".join([str(p.get("name_es") or ""), str(p.get("name_en") or ""), str(p.get("source_title") or ""),
                         " ".join(p.get("categories") or [])]))


def resultados(q, textos, sinon):
    """Misma regla que renderSearch en app.js: todas las palabras, por trozo de texto o por sinónimo (palabra completa)."""
    q = re.sub(r"\bt[\s-]+shirts?\b", "t-shirt", nrm(q.replace("_", " ")).strip())
    palabras = q.split()
    return sum(1 for t in textos if all(w in t or any(tiene_palabra(t, o) for o in alternativas(w, sinon)) for w in palabras))


def vocabulario(textos):
    v = set()
    for t in textos:
        v.update(w for w in re.findall(r"[a-z0-9]{4,}", t))
    return v


def proponer(term, n, textos, sinon, vocab):
    """Una propuesta por búsqueda sin resultados (texto para el dueño, sencillo)."""
    if resultados(term, textos, sinon) > 0:
        return {"tipo": "ya_resuelta", "propuesta": "Con los sinónimos actuales el buscador ya la encuentra; no hay que hacer nada."}
    for w in term.replace("_", " ").split():
        if len(w) >= 4 and w not in vocab:
            cerca = difflib.get_close_matches(w, vocab, n=1, cutoff=0.82)
            if cerca:
                return {"tipo": "errata_probable", "sugerencia": cerca[0],
                        "propuesta": f"Quizá buscaban «{cerca[0]}»: conviene añadir esa palabra como sinónimo (se propone, no se aplica solo)."}
    if n >= MIN_BUSQUEDAS_HUECO:
        return {"tipo": "hueco_de_catalogo",
                "propuesta": f"{n} personas buscan «{term.replace('_', ' ')}» y no hay nada: idea para una colección o un diseño nuevo (revísalo antes)."}
    return {"tipo": "poco_dato", "propuesta": "Solo una búsqueda: se vigila; aún no es un hueco."}


def reducir(web):
    """Búsquedas del día: {total, por_resultados, terminos, cero}. None si la web no midió búsquedas ese día."""
    tot = ((web or {}).get("real") or {}).get("tot") or {}
    terminos = {k[4:]: int(v) for k, v in tot.items() if k.startswith("bq__")}
    cero = {k[5:]: int(v) for k, v in tot.items() if k.startswith("bq0__")}
    porres = {k[4:]: int(v) for k, v in tot.items() if k.startswith("bn__")}
    total = int(tot.get("busquedas", 0))
    if not (total or terminos):
        return None
    return {"total": total, "por_resultados": porres, "terminos": terminos, "cero": cero}


def analizar(hist, productos, grupos):
    textos = [texto_pieza(p) for p in productos if p.get("available") is not False and not p.get("hidden")]
    sinon = mapa_sinonimos(grupos)
    vocab = vocabulario(textos)
    terminos = lm.sumar_dicts(hist, "terminos")
    cero = lm.sumar_dicts(hist, "cero")
    por_res = lm.sumar_dicts(hist, "por_resultados")
    total = sum(h["total"] for h in hist)
    top = [{"busqueda": k.replace("_", " "), "veces": v, "sin_resultados": cero.get(k, 0)}
           for k, v in sorted(terminos.items(), key=lambda x: -x[1])[:TOP]]
    sin_res = []
    for k, v in sorted(cero.items(), key=lambda x: -x[1])[:TOP]:
        sin_res.append({"busqueda": k.replace("_", " "), "veces": v, **proponer(k, v, textos, sinon, vocab)})
    n0 = por_res.get("0", 0)
    return {"busquedas_30d": total, "dias_con_datos": len(hist), "con_cero_resultados": n0,
            "pct_cero_resultados": round(100.0 * n0 / total, 1) if total else None, "por_resultados": por_res,
            "mas_buscadas": top, "sin_resultados": sin_res, "sinonimos_activos": len(grupos),
            "piezas_en_catalogo": len(textos)}


def main(ahora=None, medicion=None):
    ahora = ahora or NOW
    if medicion is None:
        import medicion  # noqa: F811
    cfg = load_json("config.json", {})
    previo = load_json("busqueda_interna.json", {})
    hist = lm.actualizar(previo.get("historial") or [], cfg, ahora, medicion, reducir)
    productos = (load_json("index.json", None) or load_json("products.json", {"products": []})).get("products", [])
    res = analizar(hist, productos, sinonimos_de_app())
    if not hist:
        res["mensaje"] = "Todavía no hay búsquedas medidas (el registro empieza al publicarse la nueva web)."
    res.update({"actualizado": ahora.strftime("%Y-%m-%d %H:%M UTC"),
                "nota": "Anónimo: solo texto normalizado y nº de resultados; sin IP, sin cuenta, sin correos. Las propuestas no se aplican solas.",
                "historial": hist})
    save_json("busqueda_interna.json", res)
    log(f"{res['busquedas_30d']} búsquedas, {res['con_cero_resultados']} sin resultados, {len(res['sin_resultados'])} por revisar")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main() or 0)
    except Exception as e:
        log(f"fallo (no afecta a la tienda): {type(e).__name__}: {str(e)[:150]}")
        sys.exit(0)
