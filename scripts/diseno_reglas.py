#!/usr/bin/env python3
"""
REGLAS DE DISEÑO DE DAZMOND & Co. (solo Python + Pillow, sin red, sin claves).

  1. Sin «caja»: el diseño que se imprime en la prenda es un PNG TRANSPARENTE (solo las letras / el dibujo / el diamante).
     `validar_png()` lo comprueba y `limpiar_png()` lo arregla (quita un fondo liso que rodee al dibujo y recorta márgenes).
     Los estampados que cubren TODA la pieza a propósito (monograma, celosía) se validan con patron=True.
  2. Tamaño: cada tipo de pieza tiene su ancho (`PRESETS`), ni diminuto ni gigante (`ajustar()`).
  3. Sin marcas ajenas: ni marcas de agua, ni herramientas de IA, ni logos de terceros, ni de otras marcas del dueño.
     La identidad de DAZMOND es el DIAMANTE.
"""

import os
import re

# tamaño del dibujo respecto al ANCHO del área de impresión (w) y alto máximo (h). min/max son los límites duros.
PRESETS = {
    "prenda_torso":  {"w": 0.62, "min": 0.30, "max": 0.76, "h": 0.62},   # camiseta, polo, sudadera, chaqueta
    "pecho":         {"w": 0.30, "min": 0.18, "max": 0.40, "h": 0.22},   # emblema pequeño de pecho
    "pierna":        {"w": 0.55, "min": 0.30, "max": 0.70, "h": 0.40},   # pantalón, falda, bermuda
    "gorra":         {"w": 0.45, "min": 0.30, "max": 0.60, "h": 0.55},
    "calzado":       {"w": 0.58, "min": 0.35, "max": 0.72, "h": 0.62},
    "bolsa":         {"w": 0.55, "min": 0.30, "max": 0.70, "h": 0.55},
    "taza":          {"w": 0.40, "min": 0.25, "max": 0.50, "h": 0.80},   # a cada lado de la taza
    "cojin":         {"w": 0.74, "min": 0.40, "max": 0.80, "h": 0.74},
    "accesorio":     {"w": 0.50, "min": 0.25, "max": 0.68, "h": 0.55},
}
_KIND = (
    ("calzado", r"sneaker|shoe|zapatill|boot|bota|mocasin|loafer|pantufla|slipper"),
    ("taza", r"mug|taza|vaso|copa"),
    ("cojin", r"pillow|cojin|cushion"),
    ("gorra", r"\bcap\b|snapback|trucker|beanie|gorra|gorro|hat"),
    ("botella", r"bottle|botella|termo|thermos|tumbler"),
    ("bolsa", r"\bbag\b|bolsa|mochila|backpack|towel|toalla|mat\b|esterilla|alfombr"),
    ("pierna", r"legging|mallas|tights|jogger|short|falda|skirt|skort|biker|pantal|sweatpants|dress|vestido|jumpsuit|mono"),
    ("prenda_torso", r"tee|t-shirt|camiseta|tank|tirantes|hoodie|sudadera|sweat|jacket|chaqueta|cortaviento|windbreaker|"
                     r"long sleeve|manga|compress|rash|bra\b|top\b|crop"),
)
_AI_MARKS = re.compile(r"gemini|chatgpt|openai|dall-?e|midjourney|canva|firefly|stable ?diffusion|copilot|"
                       r"watermark|marca de agua|shutterstock|getty|freepik|adobe", re.I)


def tipo_de(texto):
    """Tipo de prenda (clave de PRESETS) a partir de un nombre, plantilla o título."""
    t = (texto or "").lower()
    for kind, rx in _KIND:
        if re.search(rx, t):
            return kind
    return "accesorio"


def ajustar(ancho, tipo, logo_pequeno=False):
    """Ancho final (fracción del área) dentro de los límites del tipo. Sin ancho → el objetivo del tipo."""
    pr = PRESETS["pecho"] if logo_pequeno else PRESETS.get(tipo, PRESETS["accesorio"])
    w = pr["w"] if not ancho else ancho
    return round(max(pr["min"], min(pr["max"], w)), 4)


def alto_max(tipo, logo_pequeno=False):
    return (PRESETS["pecho"] if logo_pequeno else PRESETS.get(tipo, PRESETS["accesorio"]))["h"]


def sin_marcas_ajenas(nombre):
    """False si el NOMBRE del archivo delata una herramienta de IA o un banco de imágenes."""
    return not _AI_MARKS.search(os.path.basename(nombre or ""))


def _quita_fondo_liso(im, tol=18):
    """Si las 4 esquinas tienen el mismo color OPACO (fondo liso), lo pasa a transparente (solo lo conectado
    a los bordes, así no se borra un color igual que esté dentro del dibujo). Devuelve (imagen, se_quito)."""
    from PIL import Image, ImageChops, ImageDraw
    w, h = im.size
    px = im.load()
    esq = [px[0, 0], px[w - 1, 0], px[0, h - 1], px[w - 1, h - 1]]
    if any(c[3] < 200 for c in esq):
        return im, False
    base = esq[0]
    if any(max(abs(c[i] - base[i]) for i in range(3)) > tol for c in esq):
        return im, False
    k = max(1, max(w, h) // 800)                       # se trabaja en pequeño (rápido) y se escala la máscara
    sm = im.convert("RGB").resize((max(1, w // k), max(1, h // k)))
    dif = ImageChops.difference(sm, Image.new("RGB", sm.size, base[:3])).convert("L")
    cand = dif.point(lambda v: 255 if v <= tol else 0)
    for pt in ((0, 0), (cand.width - 1, 0), (0, cand.height - 1), (cand.width - 1, cand.height - 1)):
        if cand.getpixel(pt) == 255:
            ImageDraw.floodfill(cand, pt, 128)
    fondo = cand.point(lambda v: 255 if v == 128 else 0).resize((w, h), Image.BILINEAR)
    a = ImageChops.multiply(im.getchannel("A"), fondo.point(lambda v: 0 if v > 127 else 255))
    out = im.copy()
    out.putalpha(a)
    return out, True


class DisenoInvalido(RuntimeError):
    """El diseño no se puede imprimir bien (caja, fondo opaco, tamaño): no se convierte en producto."""


def validar_png(path_o_imagen, tipo="prenda_torso", patron=False):
    """Revisa un diseño. Devuelve (ok, [motivos]). ok=False si:
       - no tiene canal transparente o tiene el fondo opaco (caja);
       - un rectángulo sólido ocupa casi todo el dibujo;
       - el dibujo ocupa demasiado poco o casi todo el lienzo (se imprimiría diminuto o saldría cortado)."""
    from PIL import Image, ImageStat
    motivos = []
    im = path_o_imagen if hasattr(path_o_imagen, "getchannel") else Image.open(path_o_imagen)
    if im.mode != "RGBA":
        return False, ["sin canal transparente (PNG con fondo): saldría una caja detrás del dibujo"]
    a = im.getchannel("A")
    w, h = a.size
    sol = a.point(lambda v: 255 if v > 40 else 0)
    bb = sol.getbbox()
    if not bb:
        return False, ["diseño vacío"]
    esq = [ImageStat.Stat(a.crop(c)).mean[0] for c in ((0, 0, 4, 4), (w - 4, 0, w, 4), (0, h - 4, 4, h), (w - 4, h - 4, w, h))]
    if min(esq) > 200:
        motivos.append("fondo opaco en las esquinas (caja detrás del dibujo)")
    bw, bh = bb[2] - bb[0], bb[3] - bb[1]
    lleno = ImageStat.Stat(sol.crop(bb)).mean[0] / 255.0
    if lleno > 0.93 and bw * bh > 0.30 * w * h:
        motivos.append(f"rectángulo sólido ({lleno:.0%} del dibujo): parece una caja, no letras o logo")
    if not patron:
        if bw * bh / float(w * h) < 0.10:
            motivos.append("el dibujo ocupa menos del 10 % del lienzo (saldría diminuto)")
        if bw >= w - 2 or bh >= h - 2:
            motivos.append("el dibujo toca el borde del lienzo (podría cortarse)")
    else:
        motivos = [m for m in motivos if not m.startswith("rectángulo sólido")]
    return (not motivos), motivos


def limpiar_png(im):
    """Devuelve (imagen RGBA recortada al dibujo con 4 % de margen, cambios[]). Quita fondo liso si lo hay."""
    from PIL import Image
    cambios = []
    im = im.convert("RGBA")
    im, quitado = _quita_fondo_liso(im)
    if quitado:
        cambios.append("fondo liso quitado")
    bb = im.getchannel("A").point(lambda v: 255 if v > 40 else 0).getbbox()
    if bb:
        m = max(8, int(0.04 * max(bb[2] - bb[0], bb[3] - bb[1])))
        rec = im.crop(bb)
        lienzo = Image.new("RGBA", (rec.width + 2 * m, rec.height + 2 * m), (0, 0, 0, 0))
        lienzo.paste(rec, (m, m))
        if lienzo.size != im.size:
            cambios.append("recortado a los bordes del dibujo con margen")
        im = lienzo
    return im, cambios
