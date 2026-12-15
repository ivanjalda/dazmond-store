#!/usr/bin/env python3
"""
DISEÑOS PARA INTERESTPRINT (preparados, NO se suben solos).

Crea en designs/interestprint/ los PNG transparentes de la marca de ESTE repositorio y el plan
designs/interestprint/plan_interestprint.csv (tipo de producto, diseño, marca, género, banda de precio, tanda).
  - DAZ Premium Fit: HOMBRE = tigre (línea Immortal Warrior) · MUJER = conejo (línea Tough Bitch) · emblema DPF.
  - DAZMOND & Co.:  SOLO el diamante y el nombre DAZMOND (nada de tigre, conejo ni DPF).
Va fuera de disenos/ a propósito: design_factory.py (Printify) NO los lee. Sin IA, sin red, sin coste (Pillow).
Cada PNG pasa diseno_reglas.validar_png (transparente, sin caja, sin tocar el borde, tamaño correcto).

Uso: python scripts/interestprint_disenos.py
"""

import csv
import math
import os
import re
import sys

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import diseno_reglas as dr  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "designs", "interestprint")
FONTS = os.path.join(ROOT, "assets", "fonts")
BRAND = os.path.join(ROOT, "assets", "brand")
DPF = os.path.exists(os.path.join(ROOT, "scripts", "dpf_settings.py"))

COL = {"gold": (212, 175, 55), "red": (208, 2, 27), "white": (245, 245, 245), "black": (18, 18, 18),
       "violet": (142, 68, 230), "pink": (240, 98, 170), "silver": (192, 196, 204), "rosegold": (214, 150, 130),
       "navy": (24, 36, 72)}
TORSO = (3600, 4200)      # espalda de camiseta / sudadera (≈ 12 × 14 in a 300 ppp)
CHEST = (1500, 1500)      # logo de pecho / gorra
SHOE = (4500, 1800)       # panel lateral de zapatilla (AOP)
TILE = (3000, 3000)       # estampado repetible (leggings, slides, bolsas, AOP)


def font(name, size):
    for n in (name, "Montserrat.ttf", "Cardo.ttf"):
        p = os.path.join(FONTS, n)
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def tinta(im, rgb):
    """Recolorea un logo de un color (se conserva la transparencia)."""
    a = im.getchannel("A")
    out = Image.new("RGBA", im.size, rgb + (255,))
    out.putalpha(a)
    return out


def logo(nombre, rgb, alto):
    im = Image.open(os.path.join(BRAND, nombre)).convert("RGBA")
    im = im.crop(im.getchannel("A").getbbox())
    w = int(im.width * alto / im.height)
    return tinta(im.resize((w, alto), Image.LANCZOS), rgb)


def diamante(rgb, ancho, grosor=None):
    """Diamante facetado propio de DAZMOND (dibujado con líneas, sin fondo)."""
    alto = int(ancho * 0.72)
    g = grosor or max(6, ancho // 60)
    im = Image.new("RGBA", (ancho + 2 * g, alto + 2 * g), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    o = g
    tw, top = ancho * 0.56, alto * 0.30
    A = [(o + ancho * 0.22, o), (o + ancho * 0.78, o), (o + ancho, o + top), (o + ancho / 2, o + alto), (o, o + top)]
    c = rgb + (255,)
    d.line(A + [A[0]], fill=c, width=g, joint="curve")
    d.line([(o, o + top), (o + ancho, o + top)], fill=c, width=g)
    xs = [o + ancho * 0.22 + tw * k / 4 for k in range(5)]
    for i in range(4):  # facetas de la corona
        d.line([(xs[i], o), ((xs[i] + xs[i + 1]) / 2, o + top)], fill=c, width=g)
        d.line([(xs[i + 1], o), ((xs[i] + xs[i + 1]) / 2, o + top)], fill=c, width=g)
    for k in range(1, 8, 2):  # facetas del pabellón
        d.line([(o + ancho * k / 8, o + top), (o + ancho / 2, o + alto)], fill=c, width=g)
    return im


def texto(lineas, rgb, ancho_max, fnt="Anton.ttf", tam=520, sep=0.12):
    capas = []
    for t in lineas:
        s = tam
        f = font(fnt, s)
        while f.getbbox(t)[2] - f.getbbox(t)[0] > ancho_max and s > 40:
            s = int(s * 0.94)
            f = font(fnt, s)
        bb = f.getbbox(t)
        im = Image.new("RGBA", (bb[2] - bb[0] + 20, bb[3] - bb[1] + 20), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((10 - bb[0], 10 - bb[1]), t, font=f, fill=rgb + (255,))
        capas.append(im)
    h = sum(c.height for c in capas) + int(tam * sep) * (len(capas) - 1)
    w = max(c.width for c in capas)
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    y = 0
    for c in capas:
        out.alpha_composite(c, ((w - c.width) // 2, y))
        y += c.height + int(tam * sep)
    return out


def apila(lienzo, piezas, hueco=90, ocupa=0.80):
    """Centra las piezas en vertical dentro del lienzo, sin tocar los bordes."""
    W, H = lienzo
    alto = sum(p.height for p in piezas) + hueco * (len(piezas) - 1)
    k = min(1.0, (H * ocupa) / alto, (W * ocupa) / max(p.width for p in piezas))
    piezas = [p.resize((max(1, int(p.width * k)), max(1, int(p.height * k))), Image.LANCZOS) for p in piezas]
    alto = sum(p.height for p in piezas) + int(hueco * k) * (len(piezas) - 1)
    im = Image.new("RGBA", lienzo, (0, 0, 0, 0))
    y = (H - alto) // 2
    for p in piezas:
        im.alpha_composite(p, ((W - p.width) // 2, y))
        y += p.height + int(hueco * k)
    return im


def repetido(motivo, lienzo, paso, giro=False):
    """Estampado repetible (en tresbolillo) de un motivo pequeño, con margen en los bordes."""
    W, H = lienzo
    im = Image.new("RGBA", lienzo, (0, 0, 0, 0))
    m = motivo
    fila = 0
    y = paso // 2
    while y + m.height < H - 40:
        x = paso // 2 + (paso // 2 if fila % 2 else 0)
        while x + m.width < W - 40:
            mm = m.rotate(12 if giro and (fila + x // paso) % 2 else 0, expand=True, resample=Image.BICUBIC)
            im.alpha_composite(mm, (int(x), int(y)))
            x += paso
        y += int(paso * 0.86)
        fila += 1
    return im


def panel_zapatilla(motivo, rgb, palabra, fnt="Anton.ttf"):
    """Lateral de zapatilla: emblema grande en el talón, raya dinámica y el nombre/frase de la línea en el lateral."""
    W, H = SHOE
    im = Image.new("RGBA", SHOE, (0, 0, 0, 0))
    big = motivo.resize((int(motivo.width * (H * 0.64) / motivo.height), int(H * 0.64)), Image.LANCZOS)
    if big.width > W * 0.30:
        big = big.resize((int(W * 0.30), int(big.height * W * 0.30 / big.width)), Image.LANCZOS)
    im.alpha_composite(big, (int(min(W * 0.72, W - big.width - 80)), (H - big.height) // 2))
    d = ImageDraw.Draw(im)
    d.polygon([(W * 0.05, H * 0.74), (W * 0.68, H * 0.60), (W * 0.68, H * 0.65), (W * 0.08, H * 0.80)], fill=rgb + (255,))
    t = texto([palabra], rgb, int(W * 0.56), fnt=fnt, tam=300)
    im.alpha_composite(t, (int(W * 0.08), int(H * 0.50) - t.height - 40))
    return im


def guardar(im, nombre, tipo, filas, **meta):
    ok, motivos = dr.validar_png(im, tipo)
    if not ok:
        print(f"  ✗ {nombre}: {motivos}")
        return
    if not dr.sin_marcas_ajenas(nombre):
        print(f"  ✗ {nombre}: nombre no permitido")
        return
    im.save(os.path.join(OUT, nombre), "PNG", optimize=True)
    filas.append(dict(meta, design_file=nombre, preset=tipo, width=im.width, height=im.height))


# ------------------------------------------------------------------ marca: DAZ Premium Fit
DPF_H = ["IMMORTAL WARRIOR", "IRON NEVER LIES", "STAY HUNGRY", "NO DAYS OFF", "BUILT NOT BORN", "BEAST MODE",
         "DISCIPLINE OVER MOTIVATION", "PR OR DIE"]
DPF_M = ["TOUGH BITCH", "QUEEN OF IRON", "STRONG GIRLS CLUB", "LIFT LIKE A GIRL", "SWEAT SLAY REPEAT",
         "GLUTES AND GLORY", "BUILT DIFFERENT", "UNSTOPPABLE"]


def partir(frase):
    w = frase.split()
    if len(w) <= 2:
        return [frase]
    k = math.ceil(len(w) / 2)
    return [" ".join(w[:k]), " ".join(w[k:])]


def slug(t):
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")


def dpf(filas):
    lineas = [("men", "tigre", "logo-tigre.png", DPF_H, ["gold", "red", "white"], "IMMORTAL WARRIOR · DPF"),
              ("women", "conejo", "logo-conejo.png", DPF_M, ["violet", "pink", "gold"], "TOUGH BITCH · DPF")]
    for genero, linea, archivo, frases, colores, firma in lineas:
        for frase in frases:
            for c in colores:
                rgb = COL[c]
                piezas = [logo(archivo, rgb, 1500), texto(partir(frase), rgb if c != "white" else COL["white"], 3000),
                          texto([firma], COL["white"] if c != "white" else COL["gold"], 1900, fnt="Montserrat.ttf", tam=150)]
                guardar(apila(TORSO, piezas), f"dpf-{linea}-{slug(frase)}-{c}__espalda.png", "prenda_torso", filas,
                        brand="DAZ Premium Fit", line=linea, gender=genero, motif=frase, colorway=c)
        for c in colores + ["black"]:
            guardar(apila(CHEST, [logo(archivo, COL[c], 1100)], ocupa=0.78), f"dpf-{linea}-pecho-{c}.png", "pecho", filas,
                    brand="DAZ Premium Fit", line=linea, gender=genero, motif="logo pecho", colorway=c)
            mot = logo(archivo, COL[c], 1000)
            for frase in frases[:3]:   # 3 frases × 4 colores por línea = línea de calzado completa
                guardar(panel_zapatilla(mot, COL[c], frase),
                        f"dpf-{linea}-zapatilla-{slug(frase)}-{c}__lateral.png", "calzado", filas,
                        brand="DAZ Premium Fit", line=linea, gender=genero, motif="zapatilla " + frase.lower(), colorway=c)
            guardar(repetido(logo(archivo, COL[c], 260), TILE, 520, giro=True), f"dpf-{linea}-estampado-{c}__aop.png",
                    "accesorio", filas, brand="DAZ Premium Fit", line=linea, gender=genero, motif="estampado", colorway=c)
    hexa = Image.open(os.path.join(BRAND, "dpf-chest-light.png")).convert("RGBA")
    hexa = hexa.crop(hexa.getchannel("A").getbbox())
    for c in ("light", "dark"):
        src = os.path.join(BRAND, f"dpf-chest-{c}.png")
        im = Image.open(src).convert("RGBA")
        im = im.crop(im.getchannel("A").getbbox())
        guardar(apila(TORSO, [im], ocupa=0.70), f"dpf-emblema-{c}__espalda.png", "prenda_torso", filas,
                brand="DAZ Premium Fit", line="emblema", gender="unisex", motif="DPF emblem", colorway=c)


# ------------------------------------------------------------------ marca: DAZMOND & Co.
DZ_FRASES = ["DAZMOND", "DIAMOND STANDARD", "BORN TO SHINE", "PRESSURE MAKES DIAMONDS", "RARE BY DESIGN",
             "LUXURY IS A MINDSET", "A CUT ABOVE", "QUIET LUXURY", "BUILT TO SHINE", "SHINE ON"]


def dazmond(filas):
    colores = ["gold", "white", "black", "silver"]
    for frase in DZ_FRASES:
        for c in colores:
            rgb = COL[c]
            piezas = [diamante(rgb, 1700), texto(partir(frase) if frase != "DAZMOND" else ["DAZMOND"], rgb, 3000,
                                               fnt="Cardo.ttf", tam=420),
                      texto(["DAZMOND & Co."], rgb, 1500, fnt="Cardo.ttf", tam=150)]
            if frase == "DAZMOND":
                piezas = piezas[:2]
            guardar(apila(TORSO, piezas, hueco=120), f"dazmond-{slug(frase)}-{c}__espalda.png", "prenda_torso", filas,
                    brand="DAZMOND & Co.", line="diamante", gender="unisex", motif=frase, colorway=c)
    for c in colores:
        rgb = COL[c]
        guardar(apila(CHEST, [diamante(rgb, 1000, 22)], ocupa=0.75), f"dazmond-diamante-pecho-{c}.png", "pecho", filas,
                brand="DAZMOND & Co.", line="diamante", gender="unisex", motif="diamante pecho", colorway=c)
        guardar(repetido(diamante(rgb, 220, 6), TILE, 440), f"dazmond-monograma-diamante-{c}__aop.png", "accesorio", filas,
                brand="DAZMOND & Co.", line="diamante", gender="unisex", motif="monograma", colorway=c)
    for genero, cs in (("men", ["gold", "silver", "black", "white"]), ("women", ["rosegold", "gold", "white", "black"])):
        for c in cs:
            rgb = COL[c]
            for frase in ("DAZMOND", "BORN TO SHINE"):
                guardar(panel_zapatilla(diamante(rgb, 1400, 30), rgb, frase, fnt="Cardo.ttf"),
                        f"dazmond-zapatilla-{'hombre' if genero == 'men' else 'mujer'}-{slug(frase)}-{c}__lateral.png",
                        "calzado", filas, brand="DAZMOND & Co.", line="diamante", gender=genero,
                        motif="zapatilla " + frase.lower(), colorway=c)


# ------------------------------------------------------------------ plan CSV (300+ productos por marca)
# (tipo de producto InterestPrint, género, qué diseños usa, banda de precio USD, margen mínimo %)
PLAN_DPF = [
    ("Men's T-shirt (back print + chest logo)", "men", "espalda", 22, 38), ("Men's Tank Top", "men", "espalda", 20, 36),
    ("Men's Compression Shirt", "men", "espalda", 30, 54), ("Men's Hoodie", "men", "espalda", 44, 68),
    ("Men's Zip Hoodie", "men", "espalda", 48, 72), ("Men's Joggers", "men", "aop", 38, 52),
    ("Men's Training Shorts", "men", "aop", 24, 40), ("Men's Long Sleeve", "men", "espalda", 26, 46),
    ("Men's Low-Top Sneakers", "men", "lateral", 59, 89), ("Men's High-Top Sneakers", "men", "lateral", 65, 95),
    ("Men's Slides", "men", "aop", 28, 40), ("Snapback / Trucker Cap", "men", "pecho", 22, 36),
    ("Gym Duffel Bag", "men", "aop", 34, 58),
    ("Women's Leggings", "women", "aop", 32, 52), ("Women's Sports Bra", "women", "pecho", 24, 42),
    ("Women's Crop Top", "women", "espalda", 24, 40), ("Women's Racerback Tank", "women", "espalda", 22, 38),
    ("Women's Biker Shorts", "women", "aop", 24, 40), ("Women's Hoodie", "women", "espalda", 44, 68),
    ("Women's Low-Top Sneakers", "women", "lateral", 59, 89), ("Women's High-Top Sneakers", "women", "lateral", 65, 95),
    ("Women's Slides", "women", "aop", 28, 40), ("Yoga Mat", "women", "aop", 34, 60), ("Gym Towel", "women", "pecho", 16, 28),
]
PLAN_DZ = [
    ("Men's Premium T-shirt", "men", "espalda", 34, 60), ("Women's Premium T-shirt", "women", "espalda", 34, 60),
    ("Hoodie", "unisex", "espalda", 69, 105), ("Zip Hoodie", "unisex", "espalda", 75, 110),
    ("Crewneck Sweatshirt", "unisex", "espalda", 59, 99), ("Long Sleeve Tee", "unisex", "espalda", 39, 65), ("Bomber Jacket", "unisex", "aop", 89, 160),
    ("Polo Shirt", "unisex", "pecho", 45, 85), ("Silk-feel Scarf", "unisex", "aop", 29, 65),
    ("Tote Bag", "unisex", "aop", 39, 95), ("Backpack", "unisex", "aop", 59, 130), ("Swim Trunks", "men", "aop", 35, 70),
    ("Women's One-piece Swimsuit", "women", "aop", 39, 78), ("Women's Slip Dress", "women", "aop", 49, 120),
    ("Cap", "unisex", "pecho", 25, 52),
    ("Men's Luxury Low-Top Sneakers", "men", "lateral", 79, 145), ("Men's Luxury High-Top Sneakers", "men", "lateral", 89, 150),
    ("Men's Slip-On Loafers", "men", "lateral", 69, 140),
    ("Women's Luxury Low-Top Sneakers", "women", "lateral", 79, 145), ("Women's Luxury High-Top Sneakers", "women", "lateral", 89, 150),
    ("Women's Slip-On Sneakers", "women", "lateral", 59, 120), ("Slides", "unisex", "aop", 32, 60),
]
POR_DIA = 30   # tanda diaria (InterestPrint, a mano o por su API): 30 por marca y día


def plan(filas, tabla, marca):
    rows = []
    for tipo, genero, clase, pmin, pmax in tabla:
        for f in filas:
            if f"__{clase}" not in f["design_file"] and not (clase == "pecho" and "pecho" in f["design_file"]):
                continue
            if genero != "unisex" and f["gender"] not in (genero, "unisex"):
                continue
            if DPF and f["line"] == "emblema" and "Sneakers" in tipo:
                continue
            rows.append({"brand": marca, "line": f["line"], "gender": genero if genero != "unisex" else f["gender"],
                         "product_type": tipo, "design_file": "designs/interestprint/" + f["design_file"],
                         "motif": f["motif"], "colorway": f["colorway"], "price_band_usd": f"{pmin}-{pmax}",
                         "min_margin_pct": 20, "supplier": "InterestPrint", "status": "pending_upload"})
    # variedad: se alternan tipos y líneas para que cada tanda sea equilibrada (no 30 camisetas seguidas)
    rows.sort(key=lambda r: (r["motif"], r["colorway"]))
    by_type = {}
    for r in rows:
        by_type.setdefault(r["product_type"], []).append(r)
    mezcla, i = [], 0
    while any(by_type.values()):
        for t in list(by_type):
            if by_type[t]:
                mezcla.append(by_type[t].pop(0))
        i += 1
    for n, r in enumerate(mezcla):
        r["batch_day"] = n // POR_DIA + 1
    return mezcla


def main():
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):
        if f.endswith(".png"):
            os.remove(os.path.join(OUT, f))
    filas = []
    if DPF:
        dpf(filas)
        rows = plan(filas, PLAN_DPF, "DAZ Premium Fit")
    else:
        dazmond(filas)
        rows = plan(filas, PLAN_DZ, "DAZMOND & Co.")
    cols = ["batch_day", "brand", "line", "gender", "product_type", "design_file", "motif", "colorway",
            "price_band_usd", "min_margin_pct", "supplier", "status"]
    with open(os.path.join(OUT, "plan_interestprint.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    calz = sum(1 for r in rows if "Sneaker" in r["product_type"] or "Loafer" in r["product_type"])
    print(f"[interestprint] {len(filas)} diseños PNG · plan: {len(rows)} productos ({calz} de calzado) · "
          f"{rows[-1]['batch_day'] if rows else 0} días a {POR_DIA}/día")
    return 0


if __name__ == "__main__":
    sys.exit(main())
