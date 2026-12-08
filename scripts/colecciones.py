#!/usr/bin/env python3
"""
DAZMOND & Co. — Motor de colecciones por color, estilo y ocasión (solo Python estándar).

Dentro del motor de escaparates (cada hora) genera páginas para búsquedas largas de EE. UU. que antes no tenían página:
    inglés  /collections/<slug>/      español  /colecciones/<slug>/
p. ej. «black hoodies men», «white swimwear women», «gold and black shirts», «loungewear», «vacation outfits».
Solo usa datos reales del catálogo a la venta (mismo filtro que feeds_and_pages.py):
  - color: campo color (o ai_color si el primero no se reconoce), normalizado con color_en;
  - tipo de prenda: categorías del catálogo (y, para afinar, el tipo y el nombre reales de la pieza);
  - género: la sección de la tienda (hombre / mujer);
  - ocasión: solo cuando el tipo de prenda lo justifica de forma clara (bañador → vacaciones, pijama → loungewear…).
Cada colección necesita COL_MIN piezas (un diseño en varios colores cuenta una vez) y muestra como máximo COL_MAX.
No duplica lo que ya existe: si una colección coincide con una sección entera de /shop/ o con otra colección, no se crea.
Las carpetas se regeneran enteras: lo que deja de cumplir el mínimo desaparece solo.
Guarda data/colecciones.json con las colecciones activas y sus piezas.
"""

import json
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import ROOT, TODAY, load_json, save_json  # noqa: E402

COL_MIN = 6      # mínimo de diseños reales para publicar una colección
COL_MAX = 60     # máximo de piezas que muestra cada colección
RELACIONADAS = 12

# ------------------------------------------------------------ colores (familias)
# clave: (patrón sobre el color en inglés, EN, ES masculino plural, ES femenino plural, ES femenino singular)
COLORES = {
    "black": (r"\bblack\b", "Black", "negros", "negras", "negra"),
    "white": (r"\bwhite\b", "White", "blancos", "blancas", "blanca"),
    "navy": (r"\bnavy\b", "Navy", "azul marino", "azul marino", "azul marino"),
    "red": (r"\bred\b", "Red", "rojos", "rojas", "roja"),
    "pink": (r"\bpink\b|\brose\b", "Pink", "rosa", "rosa", "rosa"),
    "green": (r"\bgreen\b", "Green", "verdes", "verdes", "verde"),
    "blue": (r"\bblue\b", "Blue", "azules", "azules", "azul"),
    "gold": (r"\bgold\b", "Gold", "dorados", "doradas", "dorada"),
    "gray": (r"\bgr[ae]y\b", "Gray", "grises", "grises", "gris"),
    "purple": (r"\bpurple\b|\bviolet\b|\blilac\b", "Purple", "morados", "moradas", "morada"),
    "yellow": (r"\byellow\b", "Yellow", "amarillos", "amarillas", "amarilla"),
    "orange": (r"\borange\b", "Orange", "naranjas", "naranjas", "naranja"),
    "brown": (r"\bbrown\b", "Brown", "marrones", "marrones", "marrón"),
    "beige": (r"\bbeige\b|\bcream\b|\bkhaki\b", "Beige", "beige", "beige", "beige"),
}
ORDEN_COLOR = list(COLORES)


def colores(p, fe):
    """Familias de color reales de la pieza (lista sin repetir). Vacía si el color no se reconoce."""
    for campo in ("color", "ai_color"):
        s = fe.color_en(str(p.get(campo) or "")).lower()
        s = re.sub(r"\bsole\b", " ", s)  # «Black sole» = suela, no la prenda
        hallados = sorted(((m.start(), k) for k, v in COLORES.items() for m in [re.search(v[0], s)] if m))
        if hallados:
            return [k for _pos, k in hallados]
    return []


# ------------------------------------------------------------ género y tipos de prenda
def genero(p):
    """men / women según la sección de la tienda; '' si no es de ropa o calzado de hombre/mujer."""
    grupos = [c.split("/")[0] for c in p.get("categories", [])]
    if any(g in ("hombre", "calzado-hombre") for g in grupos):
        return "men"
    if any(g in ("mujer", "calzado-mujer") for g in grupos):
        return "women"
    return ""


def es_ropa(p):
    """Ropa propiamente dicha (sin calzado, bolsos, gorros, ropa interior ni decoración)."""
    cats = p.get("categories", [])
    return any(re.match(r"^(hombre|mujer)/", c) and not re.search(r"bolsos|gorro|ropa-interior", c) for c in cats)


def texto(p):
    return f"{p.get('ai_type') or ''} {p.get('name_en') or ''}"


def en_cats(p, patron):
    return any(re.search(patron, c) for c in p.get("categories", []))


# (clave, género, patrón de categorías, patrón del tipo/nombre real o None, EN plural, ES plural, género ES, slug EN, slug ES)
def T(key, gen, cats, txt, en, es, esg, sen, ses):
    return {"key": key, "gen": gen, "cats": cats, "txt": txt, "en": en, "es": es, "esg": esg, "sen": sen, "ses": ses}


TIPOS = [
    T("hoodies", "men", r"^hombre/(chandal-sudaderas|abrigo-chaqueta-sueter)$", r"hoodie|sweatshirt|pullover|quarter-zip|crewneck", "Hoodies & Sweatshirts", "Sudaderas", "f", "hoodies", "sudaderas"),
    T("hoodies", "women", r"^mujer/chaqueta-sudadera-sueter$", r"hoodie|sweatshirt|pullover|quarter-zip|crewneck", "Hoodies & Sweatshirts", "Sudaderas", "f", "hoodies", "sudaderas"),
    T("tshirts", "men", r"^hombre/camiseta$", None, "T-Shirts", "Camisetas", "f", "t-shirts", "camisetas"),
    T("tshirts", "women", r"^mujer/camisetas-blusas-tops$", r"t-?shirt|\btee\b|tank|muscle|crop top", "T-Shirts & Tops", "Camisetas y tops", "f", "t-shirts", "camisetas"),
    T("shirts", "men", r"^hombre/camisas$", None, "Shirts", "Camisas", "f", "shirts", "camisas"),
    T("shirts", "women", r"^mujer/camisas$", None, "Shirts", "Camisas", "f", "shirts", "camisas"),
    T("polos", "men", r"^hombre/polos$", None, "Polo Shirts", "Polos", "m", "polos", "polos"),
    T("polos", "women", r"^mujer/polo$", None, "Polo Shirts", "Polos", "m", "polos", "polos"),
    T("shorts", "men", r"^hombre/pantalones-cortos$", None, "Shorts", "Pantalones cortos", "m", "shorts", "pantalones-cortos"),
    T("shorts", "women", r"^mujer/pantalones-cortos$", None, "Shorts", "Pantalones cortos", "m", "shorts", "pantalones-cortos"),
    T("joggers", "men", r"^hombre/(chandal-sudaderas|pantalones)$", r"jogger|sweatpant|track pant", "Joggers & Sweatpants", "Joggers y pantalones de chándal", "m", "joggers", "joggers"),
    T("joggers", "women", r"^mujer/pantalones$", r"jogger|sweatpant|track pant", "Joggers & Sweatpants", "Joggers y pantalones de chándal", "m", "joggers", "joggers"),
    T("jackets", "men", r"^hombre/abrigo-chaqueta-sueter$", r"jacket|coat|windbreaker|parka|puffer|bomber", "Jackets & Coats", "Chaquetas y abrigos", "m", "jackets", "chaquetas"),
    T("jackets", "women", r"^mujer/chaqueta-sudadera-sueter$", r"jacket|coat|windbreaker|parka|puffer|bomber|cardigan|c[aá]rdigan", "Jackets & Coats", "Chaquetas y abrigos", "m", "jackets", "chaquetas"),
    T("blazers", "men", r"^hombre/americana-blazer$", None, "Blazers", "Americanas y blazers", "f", "blazers", "blazers"),
    T("dresses", "women", r"^mujer/vestidos-monos-petos$", r"dress|vestido", "Dresses", "Vestidos", "m", "dresses", "vestidos"),
    T("jumpsuits", "women", r"^mujer/vestidos-monos-petos$", r"jumpsuit|dungaree|romper|mono\b", "Jumpsuits", "Monos", "m", "jumpsuits", "monos"),
    T("skirts", "women", r"^mujer/falda$", None, "Skirts", "Faldas", "f", "skirts", "faldas"),
    T("swimwear", "women", r"^mujer/trajes-bano$", None, "Swimwear", "Trajes de baño", "m", "swimwear", "trajes-de-bano"),
    T("bikinis", "women", r"^mujer/trajes-bano$", r"bikini", "Bikinis", "Bikinis", "m", "bikinis", "bikinis"),
    T("swim-trunks", "men", r"^hombre/banador$", None, "Swim Trunks", "Bañadores", "m", "swim-trunks", "banadores"),
    T("hats", "men", r"^hombre/gorro-bufanda$", r"beanie|cap\b|hat\b|gorro|gorra", "Hats & Beanies", "Gorros y gorras", "m", "hats", "gorros"),
    T("hats", "women", r"^mujer/gorros-bufandas$", r"beanie|cap\b|hat\b|gorro|gorra", "Hats & Beanies", "Gorros y gorras", "m", "hats", "gorros"),
    T("bags", "men", r"^hombre/bolsos-carteras$", None, "Bags & Wallets", "Bolsos y carteras", "m", "bags", "bolsos"),
    T("bags", "women", r"^mujer/bolsos-carteras$", None, "Bags & Wallets", "Bolsos y carteras", "m", "bags", "bolsos"),
    T("sandals", "men", r"^calzado-hombre/sandalias", None, "Sandals & Slides", "Sandalias y chanclas", "f", "sandals", "sandalias"),
    T("sandals", "women", r"^calzado-mujer/sandalias", None, "Sandals & Slides", "Sandalias y chanclas", "f", "sandals", "sandalias"),
    T("sneakers", "men", r"^calzado-hombre/zapatillas", None, "Sneakers", "Zapatillas", "f", "sneakers", "zapatillas"),
    T("sneakers", "women", r"^calzado-mujer/zapatillas", None, "Sneakers", "Zapatillas", "f", "sneakers", "zapatillas"),
    T("pajamas", "men", r"^hombre/albornoz-pijama$", None, "Robes & Pajamas", "Pijamas y albornoces", "m", "pajamas", "pijamas"),
    T("pajamas", "women", r"^mujer/batas-pijamas$", None, "Robes & Pajamas", "Pijamas y batas", "m", "pajamas", "pijamas"),
]


def es_tipo(p, t):
    if t["gen"] != genero(p) or not en_cats(p, t["cats"]):
        return False
    return t["txt"] is None or bool(re.search(t["txt"], texto(p), re.I))


# ------------------------------------------------------------ ocasiones (solo con justificación clara por tipo de prenda)
def _regex(p, pat):
    return bool(re.search(pat, texto(p), re.I))


def occ_vacation(p):
    """Bañadores, sandalias/chanclas y camisas hawaianas o resort: lo que se lleva en la playa y de vacaciones."""
    return (en_cats(p, r"^(mujer/trajes-bano|hombre/banador|calzado-(hombre|mujer)/sandalias)") or
            (en_cats(p, r"/camisas$") and _regex(p, r"hawaiian|resort")))


def occ_resort(p):
    """Camisas hawaianas/resort, kimonos, vestidos maxi o midi y trajes de baño."""
    return (en_cats(p, r"^(mujer/trajes-bano|hombre/banador)") or _regex(p, r"hawaiian|resort|kimono") and es_ropa(p) or
            (en_cats(p, r"^mujer/vestidos-monos-petos$") and _regex(p, r"maxi|midi")))


def occ_lounge(p):
    """Pijamas, batas, albornoces, pantuflas y joggers/pantalones de chándal."""
    return (en_cats(p, r"albornoz-pijama|batas-pijamas|pantuflas") or
            (es_ropa(p) and _regex(p, r"jogger|sweatpant|track pant|lounge")))


def occ_sets(p):
    """Conjuntos (categoría Conjuntos) y piezas cuyo nombre o tipo dice «set»."""
    return en_cats(p, r"^mujer/conjuntos$") or (es_ropa(p) and _regex(p, r"\bset\b"))


OCASIONES = {
    "vacation": {"en": "Vacation Outfits", "es": "Looks de vacaciones", "esg": "m", "sen": "vacation-outfits", "ses": "looks-de-vacaciones", "f": occ_vacation,
                 "note_en": "Swimwear, sandals and slides, and Hawaiian or resort shirts, the pieces made for the beach and time off.",
                 "note_es": "Trajes de baño, sandalias y chanclas, y camisas hawaianas o resort: las piezas pensadas para la playa y las vacaciones."},
    "resort": {"en": "Resort Wear", "es": "Ropa resort", "esg": "fs", "sen": "resort-wear", "ses": "ropa-resort", "f": occ_resort,
               "note_en": "Resort and Hawaiian shirts, kimonos, maxi and midi dresses, and swimwear.",
               "note_es": "Camisas resort y hawaianas, kimonos, vestidos maxi y midi, y trajes de baño."},
    "loungewear": {"en": "Loungewear", "es": "Ropa de estar en casa", "esg": "fs", "sen": "loungewear", "ses": "ropa-de-estar-en-casa", "f": occ_lounge,
                   "note_en": "Pajamas, robes, slippers and joggers or sweatpants, the pieces made for relaxing at home.",
                   "note_es": "Pijamas, batas, albornoces, pantuflas y joggers o pantalones de chándal: las piezas pensadas para descansar en casa."},
    "matching-sets": {"en": "Matching Sets", "es": "Conjuntos a juego", "esg": "m", "sen": "matching-sets", "ses": "conjuntos-a-juego", "f": occ_sets,
                      "note_en": "Sets sold together, from coordinated tops and bottoms to pajama sets.",
                      "note_es": "Conjuntos que se venden juntos, desde tops y prendas de abajo a juego hasta pijamas."},
}

GEN_EN = {"men": ("Men's", "men", "for Men"), "women": ("Women's", "women", "for Women")}
GEN_ES = {"men": ("de hombre", "hombre"), "women": ("de mujer", "mujer")}


# ------------------------------------------------------------ utilidades
def precio(p):
    return (p.get("offer") or {}).get("price_usd", p["price_usd"])


def unicos(items):
    """Ordenadas por rank; un diseño en varios colores sale una sola vez (como landing_products)."""
    items = sorted(items, key=lambda p: (p.get("rank") or 10 ** 6, p["id"]))
    seen, out = set(), []
    for p in items:
        k = p.get("cg") or p["id"]
        if k not in seen:
            seen.add(k)
            out.append(p)
    return out


def y_es(lst):
    return " y ".join(lst)


def dinero(lang, v):
    return f"${v:,.2f}" if lang == "en" else f"{v:,.2f} $"


# ------------------------------------------------------------ títulos
def _cn_es(c, fem_sing=False, fem_pl=False):
    cols = c["col"]
    if fem_sing:
        return y_es([COLORES[k][4] for k in cols])
    return y_es([COLORES[k][3 if fem_pl else 2] for k in cols])


def titulo(lang, c):
    """Título pensado para la búsqueda. c = colección con claves col (lista), tipo, occ, gen."""
    cols, t, occ, gen = c["col"], c["tipo"], c["occ"], c["gen"]
    if lang == "en":
        cn = " and ".join(COLORES[k][1] for k in cols)
        if occ:
            base = f"{cn} {OCASIONES[occ]['en']}".strip()
            return f"{GEN_EN[gen][0]} {base}" if gen else base
        if t:
            return f"{GEN_EN[gen][0]} {cn} {t['en']}".replace("  ", " ")
        return f"{cn} Clothing {GEN_EN[gen][2] if gen else ''}".strip()
    de = f" {GEN_ES[gen][0]}" if gen else ""
    if occ:
        o = OCASIONES[occ]
        cn = _cn_es(c, fem_sing=o["esg"] == "fs") if o["esg"] == "fs" else _cn_es(c)
        return f"{o['es']} {cn}".strip() + de
    if t:
        return f"{t['es']} {_cn_es(c, fem_pl=t['esg'] == 'f')}".strip() + de
    return f"Ropa {_cn_es(c, fem_sing=True)}".strip() + de


def slug(lang, c, fe):
    cols, t, occ, gen = c["col"], c["tipo"], c["occ"], c["gen"]
    if lang == "en":
        cn = " and ".join(COLORES[k][1] for k in cols)
        base = OCASIONES[occ]["sen"] if occ else (t["sen"] if t else "clothing")
        return fe.slugify(f"{cn} {base} {GEN_EN[gen][1] if gen else ''}", "and")
    g = GEN_ES[gen][1] if gen else ""
    if occ:
        o = OCASIONES[occ]
        cn = _cn_es(c, fem_sing=o["esg"] == "fs")
        return fe.slugify(f"{o['ses']} {cn} {g}", "y")
    if t:
        return fe.slugify(f"{t['ses']} {_cn_es(c, fem_pl=t['esg'] == 'f')} {g}", "y")
    return fe.slugify(f"ropa {_cn_es(c, fem_sing=True)} {g}", "y")


# ------------------------------------------------------------ generación de colecciones
def clave_set(items):
    return frozenset(p.get("cg") or p["id"] for p in items)


def generar(show, fe, catalog):
    """Devuelve la lista de colecciones activas (dict con items, atributos y slugs)."""
    cols_de = {p["id"]: colores(p, fe) for p in show}
    secs = fe.landing_sections(catalog)
    secciones = {clave_set(fe.landing_products(s, show)) for s in secs}  # lo que ya existe en /shop/
    vistos, out = set(secciones), []

    def probar(items, gen, col, tipo, occ):
        items = unicos(items)
        if len(items) < COL_MIN:
            return
        k = clave_set(items[:COL_MAX]) if len(items) > COL_MAX else clave_set(items)
        if k in vistos or clave_set(items) in vistos:
            return
        vistos.add(clave_set(items))
        out.append({"col": col, "tipo": tipo, "occ": occ, "gen": gen, "items": items[:COL_MAX], "total": len(items)})

    pares = [(a, b) for i, a in enumerate(ORDEN_COLOR) for b in ORDEN_COLOR[i + 1:]]
    gens = ("men", "women")
    # 1) ocasiones (todas, y por género)
    for occ, o in OCASIONES.items():
        for gen in ("",) + gens:
            probar([p for p in show if o["f"](p) and (not gen or genero(p) == gen)], gen, [], None, occ)
    # 2) tipo de prenda sin color (solo cuenta si afina una sección: si es la sección entera se descarta solo)
    for t in TIPOS:
        probar([p for p in show if es_tipo(p, t)], t["gen"], [], t, None)
    # 3) color × tipo × género
    for t in TIPOS:
        base = [p for p in show if es_tipo(p, t)]
        for k in ORDEN_COLOR:
            probar([p for p in base if k in cols_de[p["id"]]], t["gen"], [k], t, None)
    # 4) dos colores × tipo
    for t in TIPOS:
        base = [p for p in show if es_tipo(p, t)]
        for a, b in pares:
            probar([p for p in base if a in cols_de[p["id"]] and b in cols_de[p["id"]]], t["gen"], [a, b], t, None)
    # 5) color × ocasión
    for occ, o in OCASIONES.items():
        for gen in ("",) + gens:
            base = [p for p in show if o["f"](p) and (not gen or genero(p) == gen)]
            for k in ORDEN_COLOR:
                probar([p for p in base if k in cols_de[p["id"]]], gen, [k], None, occ)
    # 6) color (y pares de colores) × género, solo ropa
    for gen in gens:
        base = [p for p in show if es_ropa(p) and genero(p) == gen]
        for k in ORDEN_COLOR:
            probar([p for p in base if k in cols_de[p["id"]]], gen, [k], None, None)
        for a, b in pares:
            probar([p for p in base if a in cols_de[p["id"]] and b in cols_de[p["id"]]], gen, [a, b], None, None)
    base = [p for p in show if es_ropa(p)]
    for a, b in pares:  # pares de colores sin género («gold and black»)
        probar([p for p in base if a in cols_de[p["id"]] and b in cols_de[p["id"]]], "", [a, b], None, None)
    # títulos y direcciones únicos
    usados = {"en": set(), "es": set()}
    for c in out:
        for lang in ("en", "es"):
            s = slug(lang, c, fe)
            while s in usados[lang]:
                s += "-2"
            usados[lang].add(s)
            c["slug_" + lang] = s
            c["titulo_" + lang] = titulo(lang, c)
    return out


# ------------------------------------------------------------ páginas
CT = {
    "en": {"hub_h": "Shop by color, style and occasion", "all": "Browse the full shop", "other": "Related collections", "more_in": "More in",
           "from": "Prices from", "to": "to", "col_h": "By color", "occ_h": "By occasion", "sty_h": "By style"},
    "es": {"hub_h": "Comprar por color, estilo y ocasión", "all": "Ver toda la tienda", "other": "Colecciones relacionadas", "more_in": "Más en",
           "from": "Precios desde", "to": "hasta", "col_h": "Por color", "occ_h": "Por ocasión", "sty_h": "Por estilo"},
}


def relacionadas(c, todas):
    """Otras colecciones que comparten color, tipo, ocasión o género, de más a menos parecidas."""
    def puntos(o):
        s = 0
        s += 2 * len(set(c["col"]) & set(o["col"]))
        s += 2 if c["tipo"] and o["tipo"] and c["tipo"]["key"] == o["tipo"]["key"] else 0
        s += 2 if c["occ"] and c["occ"] == o["occ"] else 0
        s += 1 if c["gen"] and c["gen"] == o["gen"] else 0
        return s
    cand = [(puntos(o), o["total"], o) for o in todas if o is not c]
    cand = [x for x in cand if x[0] >= 2]
    cand.sort(key=lambda x: (-x[0], -x[1], x[2]["slug_en"]))
    return [x[2] for x in cand[:RELACIONADAS]]


def descripcion(lang, c, n, lo):
    nm = c["titulo_" + lang]
    if lang == "en":
        return f"{nm} by DAZMOND & Co.: {n} original designs, made to order. Free tracked shipping to the US, prices in USD from ${lo:,.2f}."
    return f"{nm} de DAZMOND & Co.: {n} diseños originales hechos por encargo. Envío gratis con seguimiento a EE. UU., precios en USD desde {lo:,.2f} $."


def nota(lang, c):
    """Texto honesto sobre qué piezas entran y por qué (solo datos reales)."""
    partes = []
    if c["occ"]:
        partes.append(OCASIONES[c["occ"]]["note_" + lang])
    if c["col"]:
        if lang == "en":
            partes.append("Colors come from each piece's listed color; a design available in several colors appears once.")
        else:
            partes.append("Los colores salen del color indicado en cada pieza; un diseño disponible en varios colores aparece una sola vez.")
    return " ".join(partes)


def pagina(fe, lang, c, site, todas, secs_ok):
    L, T_ = fe.LANDING_TXT[lang], CT[lang]
    folder, other = ("collections", "colecciones") if lang == "en" else ("colecciones", "collections")
    olang = "es" if lang == "en" else "en"
    canon = f"{site}/{folder}/{c['slug_' + lang]}/"
    alt = f"{site}/{other}/{c['slug_' + olang]}/"
    name = c["titulo_" + lang]
    items = c["items"]
    precios = [precio(p) for p in items]
    lo, hi = min(precios), max(precios)
    if lang == "en":
        title = fe.titulo_seo(f"{name} — Made to Order | DAZMOND & Co.", f"{name} | DAZMOND & Co.", f"{name} | DAZMOND")
    else:
        title = fe.titulo_seo(f"{name} — Por encargo | DAZMOND & Co.", f"{name} | DAZMOND & Co.", f"{name} | DAZMOND")
    desc = descripcion(lang, c, len(items), lo)
    rango = f"{T_['from']} {dinero(lang, lo)} {T_['to']} {dinero(lang, hi)}." if hi > lo else f"{dinero(lang, lo)}."
    cards = []
    for p in items:
        nm = p.get(f"name_{lang}") or p.get("name_en", "")
        img = fe.absolute(site, p["display_images"][0])
        cards.append(f'<a class="card" href="/p/{fe.esc(p["id"])}/"><div class="img"><img src="{fe.esc(img)}" alt="{fe.esc(nm)}" loading="lazy" decoding="async"></div>'
                     f'<div class="info"><div class="name">{fe.esc(nm)}</div><div class="price">{dinero(lang, precio(p))}</div></div></a>')
    rel = relacionadas(c, todas)
    rlinks = "".join(f'<a href="/{folder}/{o["slug_" + lang]}/">{fe.esc(o["titulo_" + lang])}</a>' for o in rel)
    # enlace a la sección de la tienda cuando todas las piezas son de una sola
    cats = {(p.get("categories") or [""])[0] for p in items}
    sec = next((s for s in secs_ok if len(cats) == 1 and s["key"] in cats), None)
    shop = "/shop/" if lang == "en" else "/tienda/"
    extra = f'<a href="{shop}{sec["slug_" + lang]}/">{T_["more_in"]} {fe.esc(sec[lang])}</a>' if sec else ""
    nt = nota(lang, c)
    body = (f'<section class="lp-head"><p class="eyebrow">DAZMOND &amp; Co.</p><h1>{fe.esc(name)}</h1>'
            f'<div class="lp-trust"><span>{L["made"]}</span><span>{L["ship"]}</span><span>{L["usd"]}</span></div>'
            f'<p class="muted lp-text">{L["intro"]} {len(items)} {L["pieces"]}. {rango}</p>'
            + (f'<p class="muted lp-text">{fe.esc(nt)}</p>' if nt else "") +
            f'<p class="muted lp-text">{L["info"]}</p></section>'
            f'<section><div class="grid lp-grid">{"".join(cards)}</div></section>'
            f'<div class="lp-more"><a class="btn" href="{shop}">{T_["all"]}</a></div>'
            f'<section class="lp-head" style="padding-top:10px"><p class="eyebrow">{T_["other"]}</p></section>'
            f'<div class="lp-links">{extra}{rlinks}</div>')
    ld = {"@context": "https://schema.org", "@type": "CollectionPage", "name": name, "url": canon, "inLanguage": lang,
          "mainEntity": {"@type": "ItemList", "numberOfItems": len(items), "itemListElement": [
              {"@type": "ListItem", "position": i + 1, "url": f"{site}/p/{p['id']}/"} for i, p in enumerate(items[:50])]}}
    return fe.landing_shell(lang, title, desc, canon, alt, body, ld)


def pagina_hub(fe, lang, todas, site):
    L, T_ = fe.LANDING_TXT[lang], CT[lang]
    folder = "collections" if lang == "en" else "colecciones"
    canon, alt = (f"{site}/collections/", f"{site}/colecciones/") if lang == "en" else (f"{site}/colecciones/", f"{site}/collections/")

    def enlaces(lst):
        return "".join(f'<a href="/{folder}/{o["slug_" + lang]}/">{fe.esc(o["titulo_" + lang])} · {o["total"]}</a>' for o in lst)

    occ = [o for o in todas if o["occ"] and not o["col"]]
    colr = [o for o in todas if o["col"] and not o["occ"]]
    sty = [o for o in todas if not o["col"] and not o["occ"]]
    bloques = ""
    for h, lst in ((T_["occ_h"], occ), (T_["sty_h"], sty), (T_["col_h"], colr)):
        if lst:
            bloques += f'<section class="lp-head" style="padding:10px 20px"><p class="eyebrow">{h}</p></section><div class="lp-links">{enlaces(lst)}</div>'
    if lang == "en":
        title = fe.titulo_seo("Shop by Color, Style & Occasion | DAZMOND & Co.", "Shop by Color & Occasion | DAZMOND & Co.")
        desc = "Collections by color, style and occasion from DAZMOND & Co.: original designs made to order, free tracked shipping to the US, prices in USD."
    else:
        title = fe.titulo_seo("Comprar por color, estilo y ocasión | DAZMOND & Co.", "Comprar por color y ocasión | DAZMOND & Co.")
        desc = "Colecciones por color, estilo y ocasión de DAZMOND & Co.: diseños originales por encargo, envío gratis con seguimiento a EE. UU., precios en USD."
    body = (f'<section class="lp-head"><p class="eyebrow">DAZMOND &amp; Co.</p><h1>{T_["hub_h"]}</h1>'
            f'<div class="lp-trust"><span>{L["made"]}</span><span>{L["ship"]}</span><span>{L["usd"]}</span></div></section>'
            f'{bloques}<div class="lp-more"><a class="btn" href="{"/shop/" if lang == "en" else "/tienda/"}">{T_["all"]}</a></div>')
    ld = {"@context": "https://schema.org", "@type": "CollectionPage", "name": T_["hub_h"], "url": canon, "inLanguage": lang}
    return fe.landing_shell(lang, title, desc, canon, alt, body, ld)


def write_colecciones(show, site, catalog=None):
    """Escribe /collections/ y /colecciones/ y data/colecciones.json. Devuelve las URL para el mapa del sitio."""
    import feeds_and_pages as fe
    catalog = catalog if catalog is not None else load_json("catalog.json", {"menus": []})
    todas = generar(show, fe, catalog)
    secs = fe.landing_sections(catalog)
    secs_ok = [s for s in secs if len(fe.landing_products(s, show)) >= fe.LANDING_MIN]
    for folder in ("collections", "colecciones"):
        shutil.rmtree(os.path.join(ROOT, folder), ignore_errors=True)  # lo que ya no cumple el mínimo se retira solo
    urls = []
    if todas:
        for lang, folder in (("en", "collections"), ("es", "colecciones")):
            root = os.path.join(ROOT, folder)
            os.makedirs(root, exist_ok=True)
            with open(os.path.join(root, "index.html"), "w", encoding="utf-8") as fh:
                fh.write(pagina_hub(fe, lang, todas, site))
            urls.append(f"{site}/{folder}/")
            for c in todas:
                d = os.path.join(root, c["slug_" + lang])
                os.makedirs(d, exist_ok=True)
                with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as fh:
                    fh.write(pagina(fe, lang, c, site, todas, secs_ok))
                urls.append(f"{site}/{folder}/{c['slug_' + lang]}/")
    save_json("colecciones.json", {
        "fecha": TODAY, "total": len(todas),
        "colecciones": [{"url_en": f"/collections/{c['slug_en']}/", "url_es": f"/colecciones/{c['slug_es']}/",
                         "titulo_en": c["titulo_en"], "titulo_es": c["titulo_es"], "genero": c["gen"],
                         "colores": c["col"], "tipo": c["tipo"]["key"] if c["tipo"] else "", "ocasion": c["occ"],
                         "piezas": len(c["items"]), "diseños_totales": c["total"], "ids": [p["id"] for p in c["items"]]} for c in todas]})
    return urls


def main():
    import feeds_and_pages as fe
    cfg = load_json("config.json", {})
    site = "https://" + (cfg.get("domain") or "dazmond.com").replace("https://", "").strip("/")
    show = fe.visible(load_json("products.json", {"products": []}).get("products", []))
    urls = write_colecciones(show, site)
    print(f"[colecciones] {len(urls)} páginas de colecciones ({TODAY})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
