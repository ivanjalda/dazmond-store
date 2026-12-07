#!/usr/bin/env python3
"""
COLECCIÓN DIARIA DAZMOND — cada día crea estampados NUEVOS de la casa (sin IA, gratis, nunca se bloquea)
y los reparte por TODAS las familias: ropa (faldas, vestidos, pantalones, bodies, bañadores, pijamas,
camisas, ropa interior), calzado (botas, zapatillas de casa) y accesorios (corbatas, bolsos, cojines).
La fábrica de diseños (design_factory.py) los convierte en productos de Printify y la tienda los publica.

· Una vez al día (lo apunta en data/coleccion_diaria.json).
· Cada estampado es distinto: estilo + paleta + escala + motivo cambian con la fecha.
· Rota las familias para que cada día crezcan secciones distintas, empezando por las más flojas.
"""

import json
import math
import os
import random
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import ROOT, load_json, save_json  # noqa: E402
import tendencias  # noqa: E402

TODAY = datetime.now(timezone.utc).strftime("%Y-%m-%d")
OUT = os.path.join(ROOT, "disenos")

# familias → plantillas (claves de data/plantillas.json)
FAMILIAS = {
    "faldas y vestidos": ["falda-lapiz", "falda-skater", "vestido"],
    "pantalones": ["pantalon-hombre", "pantalon-mujer", "bermuda-hombre"],
    "bodies y baño": ["body-mujer", "banador-mujer", "banador-hombre"],
    "noche e interior": ["pijama", "boxer-hombre"],
    "camisas": ["camisa-hombre"],
    "calzado": ["bota-hombre", "bota-mujer", "pantufla-hombre", "pantufla-mujer"],
    "accesorios": ["corbata", "bolso", "cojin"],
}

PALETAS = [  # (fondo, oro/motivo, acento)
    ((12, 12, 14), (212, 175, 90), (120, 96, 50)),
    ((16, 26, 52), (206, 172, 102), (70, 90, 140)),
    ((88, 16, 32), (228, 198, 142), (140, 40, 60)),
    ((10, 46, 36), (214, 182, 112), (40, 90, 70)),
    ((238, 232, 220), (28, 28, 30), (170, 140, 90)),
    ((36, 36, 40), (196, 196, 202), (90, 90, 100)),
    ((58, 20, 68), (222, 186, 122), (110, 60, 120)),
    ((120, 90, 58), (246, 234, 208), (80, 58, 36)),
    ((246, 240, 230), (122, 22, 40), (200, 170, 120)),
    ((20, 20, 20), (240, 240, 240), (212, 175, 90)),
]

NOMBRES = {
    "monograma": ["Maison Monogram", "Signature Monogram", "Heritage Monogram"],
    "celosia": ["Diamond Lattice", "Gilded Trellis", "Grand Lattice"],
    "deco": ["Gatsby Deco", "Empire Fan", "Riviera Deco"],
    "rayas": ["Regimental Stripe", "Club Stripe", "Maison Stripe"],
    "damero": ["Harlequin Check", "Royal Check", "Opera Check"],
    "medallon": ["Imperial Medallion", "Crest Medallion", "Baroque Medallion"],
}

W = 3600


def fuente(size):
    from PIL import ImageFont
    for f in [os.path.join(ROOT, "assets", "fonts", x) for x in ("Cardo.ttf", "Montserrat.ttf", "Anton-Regular.ttf")] + \
             ["/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]:
        if os.path.exists(f):
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def rombo(d, cx, cy, r, fill=None, outline=None, width=6):
    pts = [(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)]
    d.polygon(pts, fill=fill, outline=outline)
    if outline and width > 1:
        d.line(pts + [pts[0]], fill=outline, width=width)


def estilo_monograma(d, rng, bg, fg, ac):
    s = rng.choice([420, 480, 540])
    f = fuente(int(s * 0.42))
    for row in range(-1, W // s + 2):
        for col in range(-1, W // s + 2):
            cx = col * s + (s // 2 if row % 2 else 0)
            cy = row * s
            if (row + col) % 2 == 0:
                d.text((cx, cy), "D", font=f, fill=fg, anchor="mm")
            else:
                rombo(d, cx, cy, int(s * 0.12), fill=ac)
                rombo(d, cx, cy, int(s * 0.06), fill=fg)


def estilo_celosia(d, rng, bg, fg, ac):
    s = rng.choice([300, 360, 420])
    w = rng.choice([8, 12, 16])
    for k in range(-W, 2 * W, s):
        d.line([(k, 0), (k + W, W)], fill=fg, width=w)
        d.line([(k, W), (k + W, 0)], fill=fg, width=w)
    for row in range(0, W // s + 2):
        for col in range(0, W // s + 2):
            rombo(d, col * s, row * s, int(s * 0.09), fill=ac, outline=fg, width=4)


def estilo_deco(d, rng, bg, fg, ac):
    s = rng.choice([480, 600])
    for row in range(-1, W // (s // 2) + 2):
        for col in range(-1, W // s + 2):
            cx = col * s + (s // 2 if row % 2 else 0)
            cy = row * (s // 2)
            for i, r in enumerate(range(int(s * 0.5), 0, -int(s * 0.08))):
                d.pieslice([cx - r, cy - r, cx + r, cy + r], 180, 360, fill=(fg if i % 2 == 0 else bg))
            d.line([(cx, cy), (cx, cy - int(s * 0.5))], fill=ac, width=6)


def estilo_rayas(d, rng, bg, fg, ac):
    s = rng.choice([260, 320, 380])
    f = fuente(int(s * 0.22))
    for i, k in enumerate(range(-2 * W, 2 * W, s)):
        d.polygon([(k, W), (k + s * 0.45, W), (k + s * 0.45 + W, 0), (k + W, 0)], fill=fg if i % 2 == 0 else ac)
    for row in range(0, W // s + 1):
        d.text((W // 2 + (row % 3 - 1) * s * 2, row * s + s // 2), "DAZMOND", font=f, fill=bg, anchor="mm")


def estilo_damero(d, rng, bg, fg, ac):
    s = rng.choice([300, 360, 450])
    f = fuente(int(s * 0.5))
    for row in range(0, W // s + 2):
        for col in range(0, W // s + 2):
            cx, cy = col * s, row * s
            if (row + col) % 2 == 0:
                rombo(d, cx, cy, s // 2, fill=fg)
                d.text((cx, cy), "D", font=f, fill=bg, anchor="mm")
            else:
                rombo(d, cx, cy, s // 2, fill=ac)


def estilo_medallon(d, rng, bg, fg, ac):
    s = rng.choice([700, 820, 900])
    f = fuente(int(s * 0.15))
    for row in range(-1, W // s + 2):
        for col in range(-1, W // s + 2):
            cx = col * s + (s // 2 if row % 2 else 0)
            cy = row * s
            for r, wd in ((int(s * 0.40), 10), (int(s * 0.33), 4)):
                d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=fg, width=wd)
            for a in range(0, 360, 30):
                x = cx + math.cos(math.radians(a)) * s * 0.40
                y = cy + math.sin(math.radians(a)) * s * 0.40
                rombo(d, x, y, int(s * 0.03), fill=ac)
            d.text((cx, cy), "D&Co", font=f, fill=fg, anchor="mm")


ESTILOS = {"monograma": estilo_monograma, "celosia": estilo_celosia, "deco": estilo_deco,
           "rayas": estilo_rayas, "damero": estilo_damero, "medallon": estilo_medallon}


def crear_estampado(rng, estilo, paleta=None):
    """paleta = (fondo, motivo, acento) de la tendencia del día; sin ella, una de la casa como siempre."""
    from PIL import Image, ImageDraw
    bg, fg, ac = paleta or rng.choice(PALETAS)
    im = Image.new("RGB", (W, W), bg)
    ESTILOS[estilo](ImageDraw.Draw(im), rng, bg, fg, ac)
    return im


def tendencias_del_dia():
    """Tendencias genéricas del día (data/tendencias.json), o [] si no hay o están viejas."""
    try:
        return tendencias.cargar_vigentes()
    except Exception:
        return []


def familias_por_debilidad(products, known):
    """Primero las familias con menos productos a la venta."""
    vis = [p for p in products if not p.get("hidden") and p.get("available") is not False]
    def cuenta(fam):
        pal = {"faldas y vestidos": ("falda", "vestid"), "pantalones": ("pantal", "short", "bermuda"),
               "bodies y baño": ("bod", "bañador", "banador", "bikini"), "noche e interior": ("pijam", "interior", "boxer"),
               "camisas": ("camisa",), "calzado": ("bota", "pantufl", "calzado"), "accesorios": ("corbat", "bolso", "cojin")}[fam]
        return sum(1 for p in vis if any(any(w in c for w in pal) for c in (p.get("categories") or [])))
    fams = [f for f, ks in FAMILIAS.items() if any(k in known for k in ks)]
    return sorted(fams, key=cuenta)


def main():
    try:  # cada día, productos nuevos también en Printful
        import fabrica_printful
        fabrica_printful.main()
    except Exception as e:
        print(f"[colección] Printful en la próxima vuelta: {e}")
    cfg = load_json("config.json", {}).get("coleccion_diaria", {})
    if cfg.get("enabled", True) is False:
        print("[colección] desactivada")
        return 0
    st = load_json("coleccion_diaria.json", {"days": {}})
    if TODAY in st.get("days", {}):
        print(f"[colección] la de hoy ya está hecha: {st['days'][TODAY]}")
        return 0
    known = load_json("plantillas.json", {}).get("plantillas", {})
    products = load_json("products.json", {"products": []}).get("products", [])
    n = int(cfg.get("estampados_por_dia", 4))
    rng = random.Random(f"dazmond-{TODAY}")
    fams = familias_por_debilidad(products, known)
    os.makedirs(OUT, exist_ok=True)
    hechos = []
    estilos = list(ESTILOS)
    rng.shuffle(estilos)
    tend = tendencias_del_dia()  # [] si no hay archivo o tiene más de 3 días: todo sigue igual que siempre
    if tend:
        pedidas = [f for f in tendencias.familias_sugeridas(tend) if f in fams]
        fams = pedidas + [f for f in fams if f not in pedidas]  # primero las familias que piden las tendencias
        print(f"[colección] tendencias del día: {', '.join(t['name_en'] for t in tend[:3])}")
    for i in range(n):
        fam = fams[i % len(fams)]
        keys = [k for k in FAMILIAS[fam] if k in known]
        if not keys:
            continue
        estilo = estilos[i % len(estilos)]
        paleta, tnd = None, None
        if tend:
            tnd = tend[i % len(tend)]
            paleta = tendencias.paleta_estampado(tnd, rng)
            estilo = tendencias.estilo_de(tnd, 0, ESTILOS) or estilo  # motivo genérico de la tendencia
        nombre = rng.choice(NOMBRES[estilo])
        slug = f"{nombre.lower().replace(' ', '-')}-{TODAY.replace('-', '')}{i}-pattern"
        crear_estampado(rng, estilo, paleta).save(os.path.join(OUT, f"{slug}__{'-'.join(keys)}.png"), optimize=True)
        hechos.append({"diseno": nombre, "familia": fam, "productos": keys})
        if tnd:
            hechos[-1]["tendencia"] = tnd["name_en"]
        print(f"[colección] {nombre} → {fam}: {', '.join(keys)}")
    st.setdefault("days", {})[TODAY] = hechos
    st["days"] = dict(list(st["days"].items())[-60:])
    save_json("coleccion_diaria.json", st)
    return 0


if __name__ == "__main__":
    sys.exit(main())
