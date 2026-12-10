#!/usr/bin/env python3
"""
DAZMOND — Imágenes para compartir (og:image 1200×630) de cada sección, colección y guía de regalos.

Cuando alguien comparte un enlace de /shop/, /collections/ o /gifts/ en Pinterest, Facebook, WhatsApp o iMessage, sale
una imagen elegante: collage de 3 fotos REALES de las piezas de esa página + el logo DAZMOND & Co. + el título (en
inglés y, debajo, en español). Se hace con Pillow (ya instalado) y se guarda en compartir/<tipo>-<slug>.jpg.
  · Solo se rehace una imagen si cambia su título o sus 3 fotos (firma en data/imagenes_compartir.json).
  · Máximo MAX_NUEVAS imágenes por vuelta (las demás, al día siguiente), para no tardar ni descargar de más.
  · Las fotos se descargan de los mismos servidores que ya usa la tienda. Si no se pueden descargar 3 fotos reales,
    esa página se queda sin imagen nueva (no se inventa ni se rellena con nada).
  · Se retiran las imágenes de páginas que ya no existen.
inyectar(show, site) (rápido, sin red) añade la etiqueta og:image a las páginas ya escritas con las imágenes que existen;
lo llama feeds_and_pages.py en cada vuelta. Lanzado solo, el motor hace las dos cosas.
Uso:  python3 scripts/imagenes_compartir.py            (genera las que faltan y enlaza)
      python3 scripts/imagenes_compartir.py --simulado (pruebas sin red: fotos de relleno generadas, NO usar en producción)
"""

import hashlib
import io
import os
import re
import sys
import traceback
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import ROOT, load_json, notify  # noqa: E402
from motores_util import guardar  # noqa: E402
from seo_util import contexto, esc, foto_absoluta, leer, titulo_h1  # noqa: E402

CARPETA = "compartir"
ANCHO, ALTO = 1200, 630
MAX_NUEVAS = 60
VERSION = "1"              # súbela si cambias el diseño para que se rehagan todas
FONDO, ORO, MARFIL = (12, 11, 10), (197, 160, 89), (245, 241, 232)
MARCA_A, MARCA_B = "<!--dz-og-->", "<!--/dz-og-->"
FUENTES = {"normal": (os.path.join(ROOT, "assets", "fonts", "Cardo.ttf"), "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"),
           "cursiva": ("/usr/share/fonts/truetype/liberation/LiberationSerif-Italic.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Italic.ttf"),
           "negrita": ("/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf")}
_fotos = {}


def log(m):
    print(f"[compartir] {m}", flush=True)


# ---------------------------------------------------------------- qué páginas
def paginas(show, site, fe):
    """Páginas que llevan imagen: [{clave, url_en, url_es, ids|None, sec|None}] (solo las que existen escritas)."""
    out = []
    for s in fe.landing_sections(load_json("catalog.json", {"menus": []})):
        ue, us = f"/shop/{s['slug_en']}/", f"/tienda/{s['slug_es']}/"
        if leer(ue) and leer(us):
            out.append({"clave": f"shop-{s['slug_en']}", "url_en": ue, "url_es": us, "sec": s})
    for c in load_json("colecciones.json", {}).get("colecciones", []):
        if c.get("url_en") and leer(c["url_en"]) and leer(c.get("url_es", "")):
            out.append({"clave": "collection-" + c["url_en"].strip("/").split("/")[-1], "url_en": c["url_en"], "url_es": c["url_es"], "ids": c.get("ids", [])})
    for g in load_json("guias_regalo.json", {}).get("guias", []):
        if g.get("url_en") and leer(g["url_en"]) and leer(g.get("url_es", "")):
            out.append({"clave": "gift-" + g["url_en"].strip("/").split("/")[-1], "url_en": g["url_en"], "url_es": g["url_es"], "ids": g.get("ids", [])})
    return out


def piezas_de(pag, show, fe):
    if pag.get("sec"):
        return fe.landing_products(pag["sec"], show)
    por_id = {p["id"]: p for p in show}
    vistos, out = set(), []
    for i in pag.get("ids", []):
        p = por_id.get(i)
        if p and (p.get("cg") or p["id"]) not in vistos:
            vistos.add(p.get("cg") or p["id"])
            out.append(p)
    return out


# ---------------------------------------------------------------- fotos
def bajar(url, simulado=False):
    """Foto como imagen RGB, o None si no se puede descargar. Con simulado=True devuelve una foto de relleno (solo pruebas)."""
    from PIL import Image, ImageDraw
    if url in _fotos:
        return _fotos[url]
    img = None
    try:
        if simulado:
            h = int(hashlib.sha1(url.encode()).hexdigest()[:6], 16)
            img = Image.new("RGB", (800, 800), (235, 235, 232))
            d = ImageDraw.Draw(img)
            d.ellipse((200, 150, 600, 700), fill=((h >> 16) & 255, (h >> 8) & 255, h & 255))
        elif url.startswith("http"):
            req = urllib.request.Request(url, headers={"User-Agent": "DAZMOND-store/1.0"})
            with urllib.request.urlopen(req, timeout=15) as r:
                datos = r.read(8_000_000)
            img = Image.open(io.BytesIO(datos))
            if img.mode in ("RGBA", "LA", "P"):
                img = img.convert("RGBA")
                fondo = Image.new("RGBA", img.size, (255, 255, 255, 255))
                fondo.alpha_composite(img)
                img = fondo
            img = img.convert("RGB")
        else:
            img = Image.open(os.path.join(ROOT, url.lstrip("/"))).convert("RGB")
        img.thumbnail((900, 900))
    except Exception:
        img = None
    _fotos[url] = img
    return img


def cubrir(img, w, h):
    """Recorta y escala la foto para llenar w×h sin deformarla (centrada)."""
    from PIL import Image
    r = max(w / img.width, h / img.height)
    g = img.resize((max(w, round(img.width * r)), max(h, round(img.height * r))), Image.LANCZOS)
    x, y = (g.width - w) // 2, (g.height - h) // 2
    return g.crop((x, y, x + w, y + h))


def fuente(tipo, tam):
    from PIL import ImageFont
    for ruta in FUENTES[tipo]:
        if os.path.isfile(ruta):
            return ImageFont.truetype(ruta, tam)
    return ImageFont.load_default(tam)


def lineas(d, texto, fnt, ancho):
    """Parte el texto en líneas que caben en `ancho` píxeles."""
    out, act = [], ""
    for pal in texto.split():
        prueba = f"{act} {pal}".strip()
        if d.textlength(prueba, font=fnt) <= ancho or not act:
            act = prueba
        else:
            out.append(act)
            act = pal
    return out + ([act] if act else [])


def componer(titulo_en, titulo_es, fotos):
    """Imagen 1200×630: panel de texto a la izquierda y collage de 3 fotos a la derecha."""
    from PIL import Image, ImageDraw
    lienzo = Image.new("RGB", (ANCHO, ALTO), FONDO)
    px, gap = 470, 4
    grande = 380
    lienzo.paste(cubrir(fotos[0], grande, ALTO), (px, 0))
    x2, w2 = px + grande + gap, ANCHO - (px + grande + gap)
    h1 = (ALTO - gap) // 2
    lienzo.paste(cubrir(fotos[1], w2, h1), (x2, 0))
    lienzo.paste(cubrir(fotos[2], w2, ALTO - h1 - gap), (x2, h1 + gap))
    d = ImageDraw.Draw(lienzo)
    ancho_txt = px - 48 - 40
    try:  # logo claro (para fondo oscuro) arriba a la izquierda
        logo = Image.open(os.path.join(ROOT, "assets", "brand", "logo-dazmond-claro.png")).convert("RGBA")
        lw = 230
        logo = logo.resize((lw, round(logo.height * lw / logo.width)), Image.LANCZOS)
        lienzo.paste(logo, (44, 40), logo)
        y0 = 40 + logo.height + 34
    except OSError:
        d.text((48, 52), "DAZMOND & Co.", font=fuente("normal", 34), fill=ORO)
        y0 = 130
    d.line((48, y0, 48 + 70, y0), fill=ORO, width=2)
    y = y0 + 28
    for tam in (58, 52, 46, 42, 38, 34, 30):  # el título más grande que quepa en 4 líneas
        f = fuente("normal", tam)
        ls = lineas(d, titulo_en, f, ancho_txt)
        if len(ls) <= 4 and all(d.textlength(l, font=f) <= ancho_txt for l in ls):
            break
    for l in ls[:4]:
        d.text((48, y), l, font=f, fill=MARFIL)
        y += int(tam * 1.12)
    if titulo_es and titulo_es.strip().lower() != titulo_en.strip().lower():
        fe_ = fuente("cursiva", 25)
        y += 10
        for l in lineas(d, titulo_es, fe_, ancho_txt)[:2]:
            d.text((48, y), l, font=fe_, fill=ORO)
            y += 32
    d.text((48, ALTO - 62), "DAZMOND.COM", font=fuente("normal", 19), fill=ORO)
    d.text((48, ALTO - 36), "Made to order · Hecho por encargo", font=fuente("cursiva", 17), fill=(150, 146, 138))
    return lienzo


# ---------------------------------------------------------------- generar y enlazar
def firma(titulo_en, titulo_es, urls):
    return hashlib.sha1("|".join([VERSION, titulo_en, titulo_es] + urls).encode()).hexdigest()[:12]


def generar(show, site, fe, simulado=False):
    pags = paginas(show, site, fe)
    previo = load_json("imagenes_compartir.json", {}).get("detalle", {}).get("firmas", {})
    firmas, nuevas, sin_fotos, intentos = dict(), 0, 0, 0
    os.makedirs(os.path.join(ROOT, CARPETA), exist_ok=True)
    for pag in pags:
        ruta = os.path.join(ROOT, CARPETA, pag["clave"] + ".jpg")
        te, ts = titulo_h1(leer(pag["url_en"])), titulo_h1(leer(pag["url_es"]))
        piezas = piezas_de(pag, show, fe)
        candidatas = [foto_absoluta(site, p) for p in piezas if foto_absoluta(site, p)]
        if not te or len(candidatas) < 3:
            sin_fotos += 1
            continue
        f = firma(te, ts, candidatas[:3])
        if previo.get(pag["clave"]) == f and os.path.isfile(ruta):
            firmas[pag["clave"]] = f
            continue
        if nuevas >= MAX_NUEVAS:
            if os.path.isfile(ruta):  # sigue la imagen vieja hasta la próxima vuelta
                firmas[pag["clave"]] = previo.get(pag["clave"], "")
            continue
        buenas = []
        for u in candidatas[:10]:
            im = bajar(u, simulado)
            if im is not None:
                buenas.append(im)
            if len(buenas) == 3:
                break
        if len(buenas) < 3:
            sin_fotos += 1
            if os.path.isfile(ruta):
                firmas[pag["clave"]] = previo.get(pag["clave"], "")
            continue
        componer(te, ts, buenas).save(ruta, "JPEG", quality=84, optimize=True, progressive=True)
        firmas[pag["clave"]] = f
        nuevas += 1
    vivas = {p["clave"] + ".jpg" for p in pags}
    retiradas = 0
    for nombre in os.listdir(os.path.join(ROOT, CARPETA)):
        if nombre.endswith(".jpg") and nombre not in vivas:
            os.remove(os.path.join(ROOT, CARPETA, nombre))
            retiradas += 1
    return pags, {"paginas": len(pags), "imagenes_nuevas": nuevas, "sin_fotos_suficientes": sin_fotos, "retiradas": retiradas}, firmas


def inyectar(show, site, fe=None):
    """Añade og:image / twitter:image a las páginas (EN y ES) que ya tienen su imagen en compartir/. Devuelve cuántas páginas."""
    if fe is None:
        import feeds_and_pages as fe
    n = 0
    for pag in paginas(show, site, fe):
        if not os.path.isfile(os.path.join(ROOT, CARPETA, pag["clave"] + ".jpg")):
            continue
        url = f"{site}/{CARPETA}/{pag['clave']}.jpg"
        for ruta in (pag["url_en"], pag["url_es"]):
            h = leer(ruta)
            if not h or "</head>" not in h:
                continue
            h = re.sub(re.escape(MARCA_A) + ".*?" + re.escape(MARCA_B) + r"\n?", "", h, flags=re.S)
            h = re.sub(r'<meta property="og:image[^>]*>\n?|<meta name="twitter:image"[^>]*>\n?', "", h)
            alt = esc(titulo_h1(h))
            bloque = (f'{MARCA_A}<meta property="og:image" content="{url}"><meta property="og:image:width" content="{ANCHO}">'
                      f'<meta property="og:image:height" content="{ALTO}"><meta property="og:image:alt" content="{alt}">'
                      f'<meta name="twitter:image" content="{url}">{MARCA_B}\n')
            h = h.replace("</head>", bloque + "</head>", 1)
            with open(os.path.join(ROOT, ruta.strip("/"), "index.html"), "w", encoding="utf-8") as f:
                f.write(h)
            n += 1
    return n


def main():
    simulado = "--simulado" in sys.argv
    show, site, fe = contexto()
    pags, m, firmas = generar(show, site, fe, simulado)
    m["paginas_con_og_image"] = inyectar(show, site, fe)
    guardar("imagenes_compartir", m, {"firmas": firmas})
    log(f"{m['imagenes_nuevas']} imágenes nuevas, {m['sin_fotos_suficientes']} páginas sin 3 fotos, "
        f"{m['retiradas']} retiradas, {m['paginas_con_og_image']} páginas con og:image")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        notify("🖼️ Imágenes para compartir: el motor ha fallado esta vez; las que ya existen siguen en su sitio. Lo reintento en la próxima vuelta.")
        sys.exit(0)
