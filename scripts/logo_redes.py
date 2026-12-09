#!/usr/bin/env python3
"""
FIRMA DE MARCA para las imágenes de redes — DAZMOND & Co. (Pillow; sin otros paquetes).

Toda imagen de producto que va a Instagram o Facebook lleva el logo de la casa (rombo dorado + «DAZMOND & Co.»)
pequeño y discreto en una esquina, nunca encima de lo importante:
  · Parte de assets/brand/logo-512.jpg (el logo oficial, sobre fondo negro) y saca de él dos versiones con fondo
    transparente: «claro» (dorado y marfil, para fondos oscuros) y «oscuro» (tinta y dorado profundo, para fondos
    claros). Se guardan en assets/brand/ la primera vez y se reutilizan.
  · Mira las cuatro esquinas, elige la más tranquila (la de menos detalle; prefiere abajo a la derecha) y según su
    luminosidad usa la versión clara u oscura para que se lea bien. Si la esquina es muy movida, añade un velo suave.
  · NO deforma ni recorta la foto: el lienzo mantiene exactamente el mismo tamaño y proporción.
  · Guarda la imagen firmada en out/social/firmadas/AAAA-MM-DD/ y cuenta lo que hace en data/logo_redes.json
    (histórico de 30 días).

Uso desde otros scripts:  firmar(imagen_PIL) -> imagen_PIL firmada     ·     firmar_jpg(bytes) -> bytes JPEG
"""

import hashlib
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import ROOT, TODAY, load_json, save_json  # noqa: E402

BRAND = os.path.join(ROOT, "assets", "brand")
FUENTE = os.path.join(BRAND, "logo-512.jpg")
CLARO = os.path.join(BRAND, "logo-dazmond-claro.png")
OSCURO = os.path.join(BRAND, "logo-dazmond-oscuro.png")
SALIDA = os.path.join(ROOT, "out", "social", "firmadas")
ARCHIVO = "logo_redes.json"
DIAS = 30

ANCHO_LOGO = 0.20        # ancho del logo = 20 % del lado corto de la imagen
MARGEN = 0.035           # margen a los bordes = 3,5 % del lado corto
ESQUINAS = ("br", "bl", "tr", "tl")   # preferencia: abajo derecha, abajo izquierda, arriba derecha, arriba izquierda
MOVIDA = 38.0            # desviación de luminosidad a partir de la cual la esquina es «movida» y lleva velo


def log(m):
    print(f"[logo-redes] {m}", flush=True)


# ------------------------------------------------------------------ versiones del logo con fondo transparente
def _suave(x, lo, hi):
    if x <= lo:
        return 0.0
    if x >= hi:
        return 1.0
    t = (x - lo) / (hi - lo)
    return t * t * (3 - 2 * t)


def crear_logos():
    """Saca del logo oficial (fondo negro) las dos versiones transparentes y las guarda en assets/brand/."""
    from PIL import Image, ImageChops
    src = Image.open(FUENTE).convert("RGB")
    r, g, b = src.split()
    mx = ImageChops.lighter(ImageChops.lighter(r, g), b)
    lut = [int(round(255 * _suave(v, 52, 125))) for v in range(256)]
    alfa = mx.point(lut)
    caja = alfa.point(lambda v: 255 if v > 40 else 0).getbbox()
    px, ap = src.load(), alfa.load()
    fondo = 24.0
    claro = Image.new("RGBA", src.size, (0, 0, 0, 0))
    oscuro = Image.new("RGBA", src.size, (0, 0, 0, 0))
    pc, po = claro.load(), oscuro.load()
    for y in range(src.height):
        for x in range(src.width):
            a = ap[x, y]
            if a == 0:
                continue
            f = a / 255.0
            rgb = [max(0, min(255, int((c - fondo * (1 - f)) / f))) for c in px[x, y]]   # quita el negro mezclado
            pc[x, y] = (rgb[0], rgb[1], rgb[2], a)
            mxc, mnc = max(rgb), min(rgb)
            dorado = mxc > 0 and (mxc - mnc) / mxc > 0.22
            if dorado:   # rombo: dorado profundo
                po[x, y] = (int(rgb[0] * 0.62), int(rgb[1] * 0.56), int(rgb[2] * 0.40), a)
            else:        # letras marfil: tinta casi negra
                po[x, y] = (26, 24, 22, a)
    claro, oscuro = claro.crop(caja), oscuro.crop(caja)
    claro.save(CLARO)
    oscuro.save(OSCURO)
    return claro, oscuro


_LOGOS = {}


def logos():
    """(logo claro, logo oscuro) con fondo transparente."""
    if not _LOGOS:
        from PIL import Image
        if os.path.exists(CLARO) and os.path.exists(OSCURO):
            _LOGOS["c"], _LOGOS["o"] = Image.open(CLARO).convert("RGBA"), Image.open(OSCURO).convert("RGBA")
        else:
            _LOGOS["c"], _LOGOS["o"] = crear_logos()
    return _LOGOS["c"], _LOGOS["o"]


# ------------------------------------------------------------------ colocar el logo
def _estadistica(im, caja):
    """(luminosidad media, desviación) de una zona de la imagen."""
    from PIL import ImageStat
    z = im.crop(caja).convert("L")
    s = ImageStat.Stat(z)
    return s.mean[0], s.stddev[0]


def _caja(esq, w, h, lw, lh, m):
    x = w - m - lw if esq[1] == "r" else m
    y = h - m - lh if esq[0] == "b" else m
    return (x, y, x + lw, y + lh)


def elegir_esquina(im, lw, lh, m):
    """Esquina más tranquila (menos detalle). Empata a favor de la de mayor preferencia."""
    w, h = im.size
    mejor = None
    for orden, esq in enumerate(ESQUINAS):
        caja = _caja(esq, w, h, lw, lh, m)
        media, desv = _estadistica(im, caja)
        puntos = desv + orden * 4.0     # preferencia suave por abajo a la derecha
        if mejor is None or puntos < mejor[0]:
            mejor = (puntos, esq, caja, media, desv)
    return mejor[1:]


def firmar(im, info=None):
    """Devuelve la imagen con el logo en una esquina. Mismo tamaño y proporción que la original."""
    from PIL import Image, ImageFilter
    base = im.convert("RGB")
    w, h = base.size
    corto = min(w, h)
    claro, oscuro = logos()
    lw = max(48, int(corto * ANCHO_LOGO))
    lh = max(1, int(round(claro.height * lw / claro.width)))
    m = int(corto * MARGEN)
    esq, caja, media, desv = elegir_esquina(base, lw, lh, m)
    usar = claro if media < 128 else oscuro
    marca = usar.resize((lw, lh), Image.LANCZOS)
    lienzo = base.convert("RGBA")
    velo = desv > MOVIDA or 90 < media < 165   # esquina movida o de tono medio (donde el logo se pierde)
    if velo:   # un velo suave del color contrario aclara el contraste sin tapar la foto
        pad = int(lw * 0.10)
        zona = Image.new("L", (lw + 2 * pad, lh + 2 * pad), 0)
        zona.paste(150, (pad // 2, pad // 2, zona.width - pad // 2, zona.height - pad // 2))
        zona = zona.filter(ImageFilter.GaussianBlur(pad * 0.7))
        tinta = (0, 0, 0) if media < 128 else (255, 255, 255)
        # paste recorta solo lo que se sale del borde, así el velo nunca cambia el tamaño del lienzo
        lienzo.paste(Image.new("RGBA", zona.size, tinta + (255,)), (caja[0] - pad, caja[1] - pad), zona)
    lienzo.alpha_composite(marca, (caja[0], caja[1]))
    if isinstance(info, dict):
        info.update({"esquina": esq, "version": "claro" if usar is claro else "oscuro", "velo": velo,
                     "luminosidad": round(media, 1), "detalle": round(desv, 1)})
    return lienzo.convert("RGB")


def firmar_jpg(datos, calidad=93, info=None):
    """JPEG o PNG en bytes -> JPEG firmado en bytes."""
    from PIL import Image
    im = Image.open(io.BytesIO(datos))
    out = io.BytesIO()
    firmar(im, info).save(out, "JPEG", quality=calidad)
    return out.getvalue()


# ------------------------------------------------------------------ registro y guardado
def _estado():
    st = load_json(ARCHIVO, {})
    st.setdefault("dias", {})
    return st


def contar(info, ok=True, ref=""):
    """Apunta en data/logo_redes.json (histórico de 30 días) lo que se firmó."""
    st = _estado()
    d = st["dias"].setdefault(TODAY, {"firmadas": 0, "fallos": 0, "con_velo": 0, "esquinas": {}, "versiones": {}})
    if ok:
        d["firmadas"] += 1
        d["con_velo"] += 1 if info.get("velo") else 0
        d["esquinas"][info.get("esquina", "?")] = d["esquinas"].get(info.get("esquina", "?"), 0) + 1
        d["versiones"][info.get("version", "?")] = d["versiones"].get(info.get("version", "?"), 0) + 1
    else:
        d["fallos"] += 1
    for k in sorted(st["dias"])[:-DIAS]:
        st["dias"].pop(k)
    st["total_firmadas"] = sum(x.get("firmadas", 0) for x in st["dias"].values())
    st["actualizado"] = TODAY
    save_json(ARCHIVO, st)


def firmar_y_guardar(im, ref=""):
    """Firma la imagen, la guarda en out/social/firmadas/AAAA-MM-DD/ y la cuenta. Devuelve (imagen firmada, ruta)."""
    info = {}
    try:
        firmada = firmar(im, info)
    except Exception as e:
        contar({}, ok=False)
        raise RuntimeError(f"no pude firmar la imagen: {str(e)[:100]}")
    carpeta = os.path.join(SALIDA, TODAY)
    os.makedirs(carpeta, exist_ok=True)
    nombre = hashlib.sha1((str(ref) + str(im.size)).encode()).hexdigest()[:12] + ".jpg"
    ruta = os.path.join(carpeta, nombre)
    firmada.save(ruta, "JPEG", quality=93)
    contar(info)
    return firmada, ruta


if __name__ == "__main__":
    c, o = crear_logos()
    print("logos creados:", c.size, o.size)
