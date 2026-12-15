#!/usr/bin/env python3
"""
GUARDIA DEL CATÁLOGO — último filtro antes de que un producto salga en la web (index.json).

Por qué existe: varios motores (tienda cada hora, médico, curador, calidad, filtro de producto…) reescriben
data/index.json y el motor de la tienda recalcula «hidden» en cada vuelta. Lo que uno ocultaba, el siguiente lo
volvía a sacar (ej.: «Zapatillas Immortal Warrior Iron Never Lies 3», modelo de MUJER, salía en Hombre).
Esta guardia se aplica SIEMPRE dentro de write_web_files() (el único sitio que escribe la web) y otra vez al
publicar (publicar-web.yml), así que da igual qué motor escriba el último.

Reglas (deterministas, sin IA, sin coste):
  1. Lista del dueño (data/ocultar_dpf.json / data/ocultar.json): nunca sale.
  2. Calzado por género:
       - modelo de proveedor de hombre/mujer (data/calzado_genero.json) manda;
       - DPF: tigre / Immortal Warrior = SOLO hombre; conejo / Tough Bitch = SOLO mujer;
       - si el logo choca con el modelo (tigre en zapatilla de mujer…) → fuera;
       - las secciones se corrigen solas: hombre → calzado-hombre/…, mujer → calzado-mujer/… (unisex: las dos).
  3. Aislamiento de marca: en DAZMOND nunca tigre/conejo/DPF; en DPF nunca DAZMOND.
  4. Repetidos: mismo modelo + mismo diseño (sin color ni número de edición) = UN producto (sus colores van
     dentro, con el mismo «cg»). En ropa: mismo modelo + diseño + color en otro producto → fuera.

Uso:
  python scripts/catalogo_guardia.py --comprobar [ruta/index.json]   -> sale con error si hay repetidos o género mal
  python scripts/catalogo_guardia.py --reparar  [ruta/index.json]    -> aplica las reglas al archivo y lo guarda
"""

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
DPF = os.path.exists(os.path.join(ROOT, "scripts", "dpf_settings.py"))

MARCA_HOMBRE = re.compile(r"\btiger\b|\btigre\b|immortal warrior", re.I)
MARCA_MUJER = re.compile(r"\bbunny\b|\bconejo\b|tough bitch", re.I)
MARCA_DPF = re.compile(r"\bdpf\b|premium fit|\btiger\b|\btigre\b|immortal warrior|\bbunny\b|\bconejo\b|tough bitch", re.I)
MARCA_DAZMOND = re.compile(r"dazmond", re.I)
CALZADO_TXT = re.compile(r"sneaker|\bshoes?\b|zapatill|zapato|footwear|trainers?\b|\bboots?\b|\bbotas?\b|botines|"
                         r"\bsandals?\b|sandalias?|chancl|flip.?flop|slides?\b|clogs?\b|zuecos?|loafer|mocas[ií]n|slippers?|pantuflas?",
                         re.I)
TXT_MUJER = re.compile(r"\bwomen'?s?\b|\bwoman\b|\bladies\b|\blady\b|\bmujer\b|\bgirls?\b", re.I)
TXT_HOMBRE = re.compile(r"(?<!wo)\bmen'?s?\b|\bhombre\b", re.I)
GENERO_BP_DPF = {"1219": "women", "2793": "women", "2768": "men"}


def _load(name, default):
    try:
        with open(os.path.join(DATA, name), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _norm(s):
    s = str(s or "").lower()
    for a, b in (("á", "a"), ("é", "e"), ("í", "i"), ("ó", "o"), ("ú", "u"), ("ñ", "n")):
        s = s.replace(a, b)
    return re.sub(r"[^a-z0-9 ]+", " ", s)


def genero_bp():
    g = dict(GENERO_BP_DPF) if DPF else {}
    g.update({str(k): v for k, v in (_load("calzado_genero.json", {}) or {}).items()})
    return g


def ocultos_dueno():
    out = {}
    for name in ("ocultar_dpf.json", "ocultar.json"):
        for x in (_load(name, {}) or {}).get("productos", []):
            if isinstance(x, dict) and x.get("id"):
                out[x["id"]] = x.get("motivo", "quitado por el dueño")
    return out


def bp_of(p):
    return str(p.get("blueprint_id") or (p.get("supplier_meta") or {}).get("blueprint_id") or "")


def parece_calzado(p, gbp=None):
    """Por el modelo del proveedor o por el nombre (no por la sección, que puede estar mal)."""
    if gbp is not None and bp_of(p) in gbp:
        return True
    return bool(CALZADO_TXT.search(" ".join(str(p.get(k) or "") for k in ("name_en", "name_es"))))


def es_calzado(p, gbp=None):
    if any(str(c).startswith("calzado-") for c in (p.get("categories") or [])):
        return True
    return parece_calzado(p, gbp)


def texto(p):
    return " ".join(str(p.get(k) or "") for k in ("name_en", "name_es", "source_title", "fam", "cg", "id"))


def marca_genero(p):
    """Solo DPF: tigre = men, conejo = women, ninguno/los dos = None."""
    if not DPF:
        return None
    t = " ".join(str(p.get(k) or "") for k in ("name_en", "name_es", "source_title", "fam"))
    h, m = bool(MARCA_HOMBRE.search(t)), bool(MARCA_MUJER.search(t))
    return "men" if h and not m else "women" if m and not h else None


def genero_texto(p):
    t = " ".join(str(p.get(k) or "") for k in ("source_title", "name_en", "name_es"))
    m, h = bool(TXT_MUJER.search(t)), bool(TXT_HOMBRE.search(t))
    return "women" if m and not h else "men" if h and not m else None


def genero_calzado(p, gbp):
    """('men'|'women'|'unisex', motivo_si_choca)."""
    g_bp = gbp.get(bp_of(p))
    g_bp = g_bp if g_bp in ("men", "women") else None
    g_m = marca_genero(p)
    if g_bp and g_m and g_bp != g_m:
        return None, (f"logo de {'hombre (tigre)' if g_m == 'men' else 'mujer (conejo)'} en un modelo de "
                      f"{'mujer' if g_bp == 'women' else 'hombre'}")
    g = g_m or g_bp or genero_texto(p)
    if not g:  # sin pistas: se respeta la sección que ya tiene
        cats = " ".join(str(c) for c in (p.get("categories") or []))
        h, m = "calzado-hombre" in cats, "calzado-mujer" in cats
        g = "men" if h and not m else "women" if m and not h else None
    return (g or "unisex"), ""


def _sub(c):
    return str(c).split("/", 1)[1] if "/" in str(c) else ""


def cats_calzado(cats, g):
    """Deja el calzado SOLO en la sección de su género (hombre: «x-hombre», mujer: «x»)."""
    resto = [c for c in cats if not str(c).startswith("calzado-")]
    subs = []
    for c in cats:
        if str(c).startswith("calzado-"):
            s = re.sub(r"-hombre$", "", _sub(c)) or "zapatillas"
            if s not in subs:
                subs.append(s)
    subs = subs or ["zapatillas"]
    out = []
    for s in subs:
        if g in ("men", "unisex"):
            out.append(f"calzado-hombre/{s}-hombre")
        if g in ("women", "unisex"):
            out.append(f"calzado-mujer/{s}")
    return out + resto


def diseno(p):
    """Diseño sin color, sin número de edición y sin palabras de modelo (para ver repetidos)."""
    t = p.get("name_en") or p.get("source_title") or p.get("name_es") or ""
    t = re.split(r"\s+·\s+", t)[0]
    t = re.sub(r"\b(dpf|daz|premium|fit|emblem|edition|the|training|trainers?|sneakers?|shoes?|zapatillas?|de|"
               r"entrenamiento|entreno|men|mens|women|womens|hombre|mujer|high|low|top)\b", " ", _norm(t))
    t = re.sub(r"\b\d+\b", " ", t)
    return re.sub(r" +", " ", t).strip()


def color(p):
    c = p.get("color_en") or p.get("color") or ""
    if not c:
        partes = re.split(r"\s+·\s+", p.get("name_en") or p.get("name_es") or "")
        c = partes[1] if len(partes) > 1 else ""
    return _norm(c).strip()


def _modelo(p, calz):
    bp = bp_of(p)
    if bp:
        return bp
    cats = p.get("categories") or []
    base = re.sub(r"-hombre$", "", _sub(cats[0])) if cats else ""
    return ("calzado:" if calz else "tipo:") + base


def aplicar(plist, informe=None):
    """Devuelve la lista limpia (copias de los productos que cambian de sección). `informe`: dict de motivos."""
    informe = informe if informe is not None else {}
    gbp = genero_bp()
    dueno = ocultos_dueno()

    def fuera(p, why):
        informe.setdefault(why.split(":")[0], []).append(p.get("id"))

    vivos = []
    for p in plist:
        if p.get("id") in dueno:
            fuera(p, "lista del dueño")
            continue
        t = texto(p)
        if DPF and (MARCA_DAZMOND.search(t) or str(p.get("id", "")).startswith("dz-") or p.get("origen") == "dazmond"):
            fuera(p, "marca DAZMOND en DPF")
            continue
        cats = p.get("categories") or []
        if any(str(c).startswith("calzado-") for c in cats) and not parece_calzado(p, gbp):
            resto = [c for c in cats if not str(c).startswith("calzado-")]   # no es calzado (ej. jabón «de sándalo»)
            if not resto:
                fuera(p, "en calzado sin ser calzado")
                continue
            p = dict(p, categories=resto)
            informe.setdefault("sacado de calzado (no es calzado)", []).append(p.get("id"))
        if not DPF and MARCA_DPF.search(" ".join(str(p.get(k) or "") for k in ("name_en", "name_es", "fam"))):
            fuera(p, "marca DPF en DAZMOND")
            continue
        if es_calzado(p, gbp):
            g, choque = genero_calzado(p, gbp)
            if choque:
                fuera(p, "calzado: " + choque)
                continue
            nuevas = cats_calzado(p.get("categories") or [], g)
            if set(nuevas) != set(p.get("categories") or []):
                p = dict(p)
                p["categories"] = nuevas
                informe.setdefault("sección de calzado corregida", []).append(p.get("id"))
            p = p if p.get("_calz") else dict(p, _calz=g)
        vivos.append(p)

    # repetidos -------------------------------------------------------------
    def orden(p):  # el mejor primero: disponible, mejor puesto, más nuevo
        return (p.get("available") is False, p.get("rank") if isinstance(p.get("rank"), (int, float)) else 9e9,
                "" if not p.get("created") else "~" + str(p.get("created")))
    grupos_cg = {}
    for p in vivos:
        grupos_cg.setdefault(p.get("cg") or p["id"], []).append(p)
    elegido_calz, elegido_color, salen = {}, {}, set()
    for cg, items in sorted(grupos_cg.items(), key=lambda kv: (-len(kv[1]), orden(min(kv[1], key=orden)))):
        calz = any(x.get("_calz") for x in items)
        d = diseno(items[0])
        if not d:
            continue
        if calz:
            k = (_modelo(items[0], True), d)
            if k in elegido_calz and elegido_calz[k] != cg:
                salen.update(x["id"] for x in items)
                informe.setdefault("calzado repetido", []).extend(x["id"] for x in items)
                continue
            elegido_calz[k] = cg
        vistos = set()
        for x in sorted(items, key=orden):
            dx = diseno(x)
            if not dx:
                continue
            kc = (_modelo(x, calz), dx, color(x))
            if kc in vistos or (kc in elegido_color and elegido_color[kc] != cg):
                salen.add(x["id"])
                informe.setdefault("repetido (mismo modelo, diseño y color)", []).append(x["id"])
                continue
            vistos.add(kc)
            elegido_color[kc] = cg
    out = []
    for p in vivos:
        if p["id"] in salen:
            continue
        p = {k: v for k, v in p.items() if k != "_calz"} if "_calz" in p else p
        out.append(p)
    return out


def problemas(plist):
    """Lo que la comprobación de CI considera error (sobre index.json)."""
    gbp = genero_bp()
    dueno = ocultos_dueno()
    errs = []
    calz_vistos, color_vistos = {}, {}
    for p in plist:
        nm = (p.get("name_es") or p.get("id"))[:60]
        if p.get("id") in dueno:
            errs.append(f"en la lista del dueño y a la vista: {nm}")
        if not DPF and MARCA_DPF.search(" ".join(str(p.get(k) or "") for k in ("name_en", "name_es", "fam"))):
            errs.append(f"marca DPF en DAZMOND: {nm}")
        if DPF and (MARCA_DAZMOND.search(texto(p)) or str(p.get("id", "")).startswith("dz-")):
            errs.append(f"marca DAZMOND en DPF: {nm}")
        calz = es_calzado(p, gbp)
        if calz and not parece_calzado(p, gbp):
            errs.append(f"en la sección de calzado sin ser calzado: {nm}")
            calz = False
        if calz:
            cats = p.get("categories") or []
            en_h = any(str(c).startswith("calzado-hombre") for c in cats)
            en_m = any(str(c).startswith("calzado-mujer") for c in cats)
            g, choque = genero_calzado(p, gbp)
            if choque:
                errs.append(f"calzado {choque}: {nm}")
            elif g == "men" and en_m:
                errs.append(f"calzado de hombre en la sección de mujer: {nm}")
            elif g == "women" and en_h:
                errs.append(f"calzado de mujer en la sección de hombre: {nm}")
            elif not (en_h or en_m):
                errs.append(f"calzado sin sección Hombre/Mujer: {nm}")
        d = diseno(p)
        if not d:
            continue
        cg = p.get("cg") or p["id"]
        if calz:
            k = (_modelo(p, True), d)
            if calz_vistos.setdefault(k, cg) != cg:
                errs.append(f"calzado repetido (mismo modelo y diseño en dos productos): {nm}")
        kc = (_modelo(p, calz), d, color(p))
        prev = color_vistos.get(kc)
        if prev is not None:
            errs.append(f"repetido (mismo modelo, diseño y color): {nm}")
        else:
            color_vistos[kc] = cg
    return errs


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    path = args[0] if args else os.path.join(DATA, "index.json")
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    prods = data.get("products", [])
    if "--reparar" in sys.argv:
        inf = {}
        limpio = aplicar(prods, inf)
        data["products"] = limpio
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        print(f"[guardia] {len(prods)} → {len(limpio)} productos · " +
              " · ".join(f"{k}: {len(v)}" for k, v in inf.items()))
    errs = problemas(data.get("products", []))
    if errs:
        print(f"[guardia] {len(errs)} problemas en el catálogo publicado:")
        for e in errs[:80]:
            print("  ✗ " + e)
        return 1 if "--comprobar" in sys.argv or "--reparar" in sys.argv else 0
    print(f"[guardia] OK: {len(data.get('products', []))} productos · sin repetidos · calzado en su sección")
    return 0


if __name__ == "__main__":
    sys.exit(main())
