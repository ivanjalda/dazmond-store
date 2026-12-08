#!/usr/bin/env python3
"""
DAZMOND & Co. — Motor diario de fichas para plataformas de venta (solo Python estándar).

Cada día toma el catálogo real a la venta (data/products.json, el mismo filtro que feeds_and_pages.py y su
filtro «excluir_feed» de data/auditoria_externa.json) y deja listas, en marketplaces/, las fichas para subir:
  ebay.csv · etsy.csv · tiktok_shop.csv · meta_catalog.csv · amazon.csv · walmart.csv · target.csv
  excluidas.csv (qué pieza se queda fuera de cada plataforma y por qué) · RESUMEN.md (en español sencillo)
y los totales del día en data/marketplaces.json.
Google Shopping y Pinterest ya leen feeds/catalogo-en.xml: aquí solo se cuentan.

Reglas que no se tocan:
  · Precio = el de la web (price_usd). Nunca se cambia. Para cada plataforma se calcula, en una columna INTERNA,
    el beneficio estimado (precio − comisión oficial − coste − envío en el peor caso); si da pérdida, la pieza
    NO se incluye (queda en excluidas.csv).
  · Sin marcas de otras empresas (lista de auditoria_externa.py) en título, descripción ni detalles.
  · Textos en inglés (EE. UU.). Marca = DAZMOND & Co.
  · Si falta un dato real (peso, medidas, composición, categoría exacta) la celda queda vacía y la columna
    PENDIENTE lo dice; nunca se inventa. Tampoco se inventan UPC/EAN.
  · Las columnas que empiezan por INTERNO y «URL dazmond» son solo para el dueño: se borran antes de subir.

Uso:  python3 scripts/marketplaces.py [--productos RUTA.json] [--salida CARPETA_RAIZ] [--sin-aviso]
  --productos  catálogo a leer (por defecto data/products.json)
  --salida     carpeta raíz donde escribir marketplaces/ y data/marketplaces.json (por defecto la del repo; para pruebas en /tmp)
Una vez al día, desde .github/workflows/motor-diario.yml. Solo avisa por Telegram si hay un error.
"""

import csv
import hashlib
import html
import json
import os
import re
import sys
from collections import Counter, OrderedDict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import ROOT, TODAY, envio_veraz, load_json, notify  # noqa: E402

MARCA = "DAZMOND & Co."
EMPRESA = "Community16 LLC"
PEND = "PENDIENTE"
MIN_FOTOS_GRANDES = 3        # Amazon, Walmart y Target: al menos 3 fotos (criterio del kit de grandes tiendas)
STOCK_NOMINAL = 999          # se fabrica bajo pedido: cantidad nominal (Etsy admite hasta 999)

# ---------------------------------------------------------------- comisiones oficiales (revisar si cambian)
# Fuente de cada una en marketplaces/RESUMEN.md. Todas en dólares de EE. UU.
def comision(plat, price):
    if plat == "ebay":        # ropa: 13,6 % del total + 0,40 $ por pedido (0,30 $ si el pedido es de 10 $ o menos)
        return round(price * 0.136 + (0.30 if price <= 10 else 0.40), 2)
    if plat == "etsy":        # 6,5 % transacción + 3 % y 0,25 $ de cobro + 0,20 $ de publicación
        return round(price * 0.095 + 0.45, 2)
    if plat == "tiktok":      # 6 % de comisión de referencia + 0,30 $ por artículo
        return round(price * 0.06 + 0.30, 2)
    if plat == "amazon":      # ropa: 5 % hasta 15 $, 10 % de 15 a 20 $, 17 % por encima (mínimo 0,30 $)
        pct = 0.05 if price <= 15 else 0.10 if price <= 20 else 0.17
        return max(round(price * pct, 2), 0.30)
    if plat in ("walmart", "target"):   # Walmart ropa: 5/10/15 %; Target Plus (referencia del sector): 15 %
        pct = 0.15 if plat == "target" else (0.05 if price <= 15 else 0.10 if price <= 20 else 0.15)
        return max(round(price * pct, 2), 0.30)
    return 0.0                # Meta (catálogo con enlace a dazmond.com) y Google: la venta se cierra en la web


def benef(plat, p):
    """Beneficio estimado = precio − comisión − coste del proveedor − envío (peor caso). None si falta un dato."""
    if not p["cost"] or p["ship"] is None:
        return None
    return round(p["price"] - comision(plat, p["price"]) - p["cost"] - p["ship"], 2)


# ---------------------------------------------------------------- textos y utilidades
FUERA_TITULO = re.compile(r"\b(silk|golden|gold|luxury|leather|made in (?:the )?usa)\b", re.I)  # promesas que no se pueden probar
TALLA_AMZ = {"XS": "X-Small", "S": "Small", "M": "Medium", "L": "Large", "XL": "X-Large", "2XL": "XX-Large",
             "3XL": "3X-Large", "4XL": "4X-Large", "5XL": "5X-Large", "6XL": "6X-Large"}
ENVIO_TXT = ("Made to order for you: produced after purchase in 2-7 business days, then shipped with free tracking "
             "(usually 5-15 business days).")
DEVOL_TXT = ("Returns: every piece is made to order, so we cannot accept returns for change of mind or wrong size. "
             "Damaged, defective or wrong item: contact us within 30 days of delivery for a free replacement or a full refund.")
PROPIO_RE = re.compile(r"\bdaz(?:mond)?\b|dazmond|[\"“”][^\"“”]{3,40}[\"“”]", re.I)
SIN_DISENO_RE = re.compile(r"^\s*design\b", re.I)  # «Design Long-Sleeve Zip Polo…» = pieza lisa de catálogo del proveedor


def esc(s):
    return html.escape(str(s or ""), quote=False)


def plano(s):
    return re.sub(r"\s+", " ", str(s or "").replace("\n", " ")).strip()


def recortar(texto, limite):
    """Recorta en límite de palabra sin dejar signos colgando."""
    texto = plano(texto)
    if len(texto) <= limite:
        return texto
    corte = texto[:limite].rsplit(" ", 1)[0] if " " in texto[:limite] else texto[:limite]
    return corte.rstrip(" ,;:-·|&")


def limpiar_titulo(t):
    t = FUERA_TITULO.sub("", t)
    t = re.sub(r"\s+,", ",", t)
    t = re.sub(r"(,\s*){2,}", ", ", t)
    return re.sub(r"\s{2,}", " ", t).strip(" ,-·")


_MARCAS = [lambda texto: []]   # se sustituye por auditoria_externa.marcas_ajenas al arrancar


def id_limpio(x):
    """Ids de pieza que contienen el nombre de otra marca (p. ej. «…under-armor…») salen como una huella corta."""
    if _MARCAS[0](str(x).replace("-", " ").replace("_", " ")):
        return "dz-" + hashlib.sha1(str(x).encode()).hexdigest()[:14]
    return str(x)


def sku(pid, talla, limite=50):
    """Id corto y único (≤ límite): si no cabe se recorta y se añade una huella del id completo."""
    pid = id_limpio(pid)
    t = re.sub(r"[^A-Za-z0-9]+", "", str(talla or ""))
    full = f"{pid}-{t}" if t else pid
    if len(full) <= limite:
        return full
    return f"{full[:limite - 9]}-{hashlib.sha1(full.encode()).hexdigest()[:8]}"


def rango_tallas(tallas):
    t = [x for x in tallas if x and x != "One Size"]
    if not t:
        return "One size"
    return t[0] if len(t) == 1 else f"{t[0]} to {t[-1]}"


# ---------------------------------------------------------------- tipo de prenda
# (regex sobre el nombre en inglés) -> amazon feed_product_type, walmart product type, target item type, eBay tipo
TIPOS = [
    (r"hoodie|sweatshirt|crewneck|pullover hood", ("SWEATSHIRT", "Sweatshirts & Hoodies", "Hoodie", "Hoodie")),
    (r"polo", ("SHIRT", "Shirts", "Polo Shirt", "Polo Shirt")),
    (r"t-?shirt|\btee\b|tank|\btop\b|blouse|crop|bodysuit|tunic|camisole|long sleeve", ("SHIRT", "Shirts", "Shirt", "T-Shirt")),
    (r"\bshirt\b", ("SHIRT", "Shirts", "Shirt", "Shirt")),
    (r"dress|jumpsuit|romper|dungaree|shortall|overall|playsuit|bodycon|maxi|gown", ("DRESS", "Dresses", "Dress", "Dress")),
    (r"skirt", ("SKIRT", "Skirts", "Skirt", "Skirt")),
    (r"shorts|trunks|boardshort", ("SHORTS", "Shorts", "Shorts", "Shorts")),
    (r"pants|trouser|legging|jogger|jeans|sweatpant|tights", ("PANTS", "Pants", "Pants", "Pants")),
    (r"jacket|coat|blazer|parka|vest\b|bomber|windbreaker|cardigan", ("COAT", "Coats, Jackets & Vests", "Jacket", "Jacket")),
    (r"sweater|knit", ("SWEATER", "Sweaters", "Sweater", "Sweater")),
    (r"bikini|swim|one piece|one-piece|swimsuit", ("SWIMWEAR", "Swimsuits & Swimwear", "Swimsuit", "Swimwear")),
    (r"boxer|brief|thong|underwear|lingerie|bra\b|panty|panties", ("UNDERWEAR", "Underwear", "Underwear", "Underwear")),
    (r"robe|pajama|pyjama|sleepwear|kimono", ("SLEEPWEAR", "Sleepwear & Robes", "Robe", "Robe")),
]
RE_TIPOS = [(re.compile(r, re.I), v) for r, v in TIPOS]


def tipo_prenda(p):
    txt = f"{p.get('ai_type') or ''} {p.get('name_en') or ''}"
    for rx, v in RE_TIPOS:
        if rx.search(txt):
            return v
    return None


# Categorías de eBay EE. UU. (solo las que se conocen con seguridad; el resto va a excluidas.csv para revisarlo a mano)
def ebay_categoria(p, tipo):
    cat = p["cat"]
    nm = p["name"].lower()
    h = cat.startswith("hombre/")
    m = cat.startswith("mujer/")
    t = tipo[3] if tipo else ""
    if h:
        if t == "T-Shirt":
            return "15687", "Men's T-Shirts"
        if t == "Shirt":
            return "57990", "Men's Casual Shirts"
        if t == "Hoodie":
            return "155183", "Men's Hoodies & Sweatshirts"
        if t == "Jacket":
            return "57988", "Men's Coats & Jackets"
        if t == "Sweater":
            return "11484", "Men's Sweaters"
        if t == "Pants":
            return "57989", "Men's Pants"
        if t == "Shorts":
            return "15689", "Men's Shorts"
        if t == "Underwear":
            return "11507", "Men's Underwear"
    if m:
        if t in ("T-Shirt", "Shirt"):
            return "53159", "Women's Tops"
        if t == "Dress" and not re.search(r"jumpsuit|romper|dungaree|shortall|overall|playsuit", nm):
            return "63861", "Women's Dresses"
        if t == "Skirt":
            return "63864", "Women's Skirts"
        if t == "Pants":
            return "63863", "Women's Pants"
        if t == "Hoodie":
            return "155226", "Women's Hoodies & Sweatshirts"
        if t == "Jacket":
            return "63862", "Women's Coats, Jackets & Vests"
        if t == "Sweater":
            return "11700", "Women's Sweaters"
    return None, ""


# Categoría orientativa de TikTok Shop (texto; el selector de TikTok la confirma al subir la plantilla)
def tiktok_categoria(p, tipo):
    cat = p["cat"]
    base = ("Menswear & Underwear" if cat.startswith("hombre") or cat.endswith("hombre") or "-hombre/" in cat
            else "Womenswear & Underwear" if cat.startswith("mujer") or "-mujer/" in cat
            else "Shoes" if cat.startswith("calzado") else "Home Supplies")
    return f"{base} > {p['cat_en'].split(' > ')[-1]}"


# ---------------------------------------------------------------- catálogo → fichas internas
def cargar(ruta):
    d = load_json(ruta, {"products": []})
    return d.get("products", []) if isinstance(d, dict) else d


def preparar(products, site):
    """Devuelve (piezas válidas con sus datos listos, lista de excluidas generales (id, nombre, motivo))."""
    import feeds_and_pages as fp
    from auditoria_externa import marcas_ajenas
    cat_names = fp.names(load_json("catalog.json", {"menus": []}))
    audit = fp.excluidos_auditoria()
    show = fp.visible(products)
    piezas, fuera = [], []
    for p in show:
        pid = p["id"]
        name = plano(p.get("name_en") or p.get("source_title") or "")
        if pid in audit:
            fuera.append((pid, name, "la auditoría externa la deja fuera de los catálogos"))
            continue
        desc = plano(envio_veraz(p.get("desc_en") or ""))
        det = [plano(envio_veraz(x)).lstrip("· ").strip() for x in (p.get("details_en") or "").split("\n") if x.strip()]
        mal = marcas_ajenas(" ".join([name, desc, " ".join(det)]))
        if mal:
            fuera.append((pid, name, "marca de otra empresa: " + ", ".join(mal)))
            continue
        imgs = list(dict.fromkeys(fp.absolute(site, u) for u in p.get("display_images", [])))
        if not imgs or not imgs[0].startswith("https://"):
            fuera.append((pid, name, "la foto principal no es https"))
            continue
        imgs = [imgs[0]] + [u for u in imgs[1:] if u.startswith("https://")]
        color = fp.color_en(p.get("color") or "") if p.get("color") else ""
        gen = p.get("gender") if p.get("gender") in ("men", "women") else "unisex"
        grp = p["categories"][0].split("/")[0]
        if gen == "unisex" and fp.GENDER.get(grp) in ("male", "female"):
            gen = "men" if fp.GENDER[grp] == "male" else "women"
        cost = p.get("cost_usd")
        ship = p.get("shipping_worst_usd") if p.get("shipping_worst_usd") is not None else p.get("shipping_usd")
        tallas = list(dict.fromkeys(p.get("sizes") or [])) or ["One Size"]
        mat = plano(p.get("material") or p.get("ai_material") or "")
        mat = "" if mat.lower() in ("none", "null") else mat
        cuidado = "; ".join(x for x in det if re.search(r"wash|bleach|dry|iron", x, re.I))
        src = p.get("source_title") or ""
        propio = bool(PROPIO_RE.search(src)) and not SIN_DISENO_RE.search(src)
        cat_en = cat_names.get(p["categories"][0], ("", ""))[1]
        piezas.append({
            "id": pid, "raw": p, "name": name, "desc": desc or name, "det": det, "imgs": imgs, "color": color,
            "gen": gen, "cat": p["categories"][0], "cat_en": cat_en, "cost": cost, "ship": ship, "price": float(p["price_usd"]),
            "sizes": tallas, "material": mat, "care": cuidado, "supplier": p.get("supplier") or "", "propio": propio,
            "group": id_limpio(p.get("cg") or pid)[:50], "gcat": fp.google_cat(p), "url": f"{site}/p/{pid}/",
            "es_ropa": not (grp.startswith("calzado") or grp == "decor"), "tipo": tipo_prenda(p),
            "ai_type": plano(p.get("ai_type") or ""), "offer": (p.get("offer") or {}).get("price_usd"),
        })
    return piezas, fuera


GEN_TXT = {"men": "Men's", "women": "Women's", "unisex": "Unisex"}


def titulo(p, limite, con_talla=None):
    """«DAZMOND & Co. Men's Riviera Deco Shirt, White» sin promesas no demostrables y sin pasar del límite."""
    n = p["name"].replace(" · ", ", ")
    n = re.sub(r"^\s*dazmond\s*(?:&\s*co\.?)?\s*", "", n, flags=re.I)
    pref = "" if re.search(r"\b(men'?s|women'?s|unisex|mens|womens)\b", n, re.I) or not p["es_ropa"] and p["cat"] == "decor" else GEN_TXT[p["gen"]] + " "
    t = limpiar_titulo(f"{MARCA} {pref}{n}")
    if con_talla:
        t = f"{t}, {con_talla}"
    return recortar(t, limite)


def desc_html(p, politicas=True):
    partes = [f"<p>{esc(p['desc'])}</p>"]
    if p["det"]:
        partes.append("<ul>" + "".join(f"<li>{esc(x)}</li>" for x in p["det"][:10]) + "</ul>")
    partes.append(f"<p>{esc(ENVIO_TXT)}</p>")
    if politicas:
        partes.append(f"<p>{esc(DEVOL_TXT)}</p>")
    partes.append(f"<p>Original DAZMOND &amp; Co. piece, sold by {esc(EMPRESA)}.</p>" if p["propio"] else f"<p>Sold by {esc(EMPRESA)}.</p>")
    return "".join(partes)


def desc_txt(p, limite=4900):
    t = p["desc"]
    if p["det"]:
        t += " " + " ".join(x.rstrip(".") + "." for x in p["det"][:10])
    t += " " + ENVIO_TXT
    return recortar(t, limite)


def fila(head, d):
    """Ordena un diccionario columna→valor según la cabecera (lo que falta queda vacío)."""
    mal = set(d) - set(head)
    assert not mal, f"columnas desconocidas: {mal}"
    return [d.get(h, "") for h in head]


def pendientes(*campos):
    return "; ".join(c for c, falta in campos if falta)


# ---------------------------------------------------------------- plataformas
def hacer_ebay(piezas, fuera):
    """Carga masiva de eBay (File Exchange / Seller Hub Reports): una fila padre y una fila por talla."""
    head = ["*Action(SiteID=US|Country=US|Currency=USD|Version=1193)", "CustomLabel", "Relationship", "RelationshipDetails",
            "*Category", "*Title", "*ConditionID", "*C:Brand", "*C:Department", "*C:Type", "C:Size", "C:Color",
            "*StartPrice", "*Quantity", "PicURL", "*Description", "*Format", "*Duration", "ShippingProfileName", "ReturnProfileName",
            "PENDIENTE", "INTERNO categoria eBay", "INTERNO politica de envio (texto de referencia)", "INTERNO politica de devoluciones (texto de referencia)",
            "INTERNO coste usd", "INTERNO envio peor usd", "INTERNO comision usd", "INTERNO beneficio usd", "URL dazmond"]
    filas, n = [], 0
    dep = {"men": "Men", "women": "Women", "unisex": "Unisex Adults"}
    for p in piezas:
        if not p["es_ropa"]:
            fuera.append(("ebay", p["id"], p["name"], "calzado y decoración: categoría de eBay sin verificar (revisar a mano)"))
            continue
        cid, cnom = ebay_categoria(p, p["tipo"])
        if not cid:
            fuera.append(("ebay", p["id"], p["name"], "sin categoría de eBay verificada para este tipo de prenda"))
            continue
        b = benef("ebay", p)
        if b is None:
            fuera.append(("ebay", p["id"], p["name"], "faltan coste o envío para calcular el beneficio"))
            continue
        if b <= 0:
            fuera.append(("ebay", p["id"], p["name"], f"pérdida con la comisión de eBay ({b:+.2f} $)"))
            continue
        com = comision("ebay", p["price"])
        tit = titulo(p, 80)
        pend = pendientes(("composición", not p["material"]), ("peso", True), ("EAN/UPC (eBay admite «Does not apply»)", True))
        col = p["color"] or "Multicolor"
        filas.append(fila(head, {
            head[0]: "Add", "CustomLabel": sku(p["id"], ""), "*Category": cid, "*Title": tit, "*ConditionID": 1000, "*C:Brand": MARCA,
            "*C:Department": dep[p["gen"]], "*C:Type": p["tipo"][3], "C:Color": col, "*StartPrice": f"{p['price']:.2f}",
            "PicURL": "|".join(p["imgs"][:12]), "*Description": desc_html(p), "*Format": "FixedPrice", "*Duration": "GTC",
            "ShippingProfileName": "DAZMOND Free Shipping", "ReturnProfileName": "DAZMOND 30-day damaged or wrong item",
            "PENDIENTE": pend, "INTERNO categoria eBay": f"{cid} {cnom}", "INTERNO politica de envio (texto de referencia)": ENVIO_TXT,
            "INTERNO politica de devoluciones (texto de referencia)": DEVOL_TXT, "INTERNO coste usd": p["cost"],
            "INTERNO envio peor usd": p["ship"], "INTERNO comision usd": com, "INTERNO beneficio usd": b, "URL dazmond": p["url"]}))
        for s_ in p["sizes"]:
            filas.append(fila(head, {"CustomLabel": sku(p["id"], s_, 50), "Relationship": "Variation", "RelationshipDetails": f"Size={s_}",
                                     "C:Size": s_, "C:Color": col, "*StartPrice": f"{p['price']:.2f}", "*Quantity": STOCK_NOMINAL}))
        n += 1
    return head, filas, n


def hacer_etsy(piezas, fuera):
    head = ["TITLE", "DESCRIPTION", "PRICE", "CURRENCY_CODE", "QUANTITY", "TAGS", "MATERIALS"] + [f"IMAGE{i}" for i in range(1, 11)] + [
        "VARIATION 1 TYPE", "VARIATION 1 NAME", "VARIATION 1 VALUES", "VARIATION 2 TYPE", "VARIATION 2 NAME", "VARIATION 2 VALUES", "SKU",
        "WHO_MADE", "PRODUCTION_PARTNER", "PRODUCTION_PARTNER_LOCATION", "WHEN_MADE", "IS_SUPPLY", "PENDIENTE",
        "INTERNO coste usd", "INTERNO envio peor usd", "INTERNO comision usd", "INTERNO beneficio usd", "URL dazmond"]
    filas, n = [], 0
    for p in piezas:
        if not p["propio"]:
            fuera.append(("etsy", p["id"], p["name"], "no es diseño propio de la casa (pieza lisa de catálogo)"))
            continue
        b = benef("etsy", p)
        if b is None:
            fuera.append(("etsy", p["id"], p["name"], "faltan coste o envío para calcular el beneficio"))
            continue
        if b <= 0:
            fuera.append(("etsy", p["id"], p["name"], f"pérdida con la comisión de Etsy ({b:+.2f} $)"))
            continue
        socio = p["supplier"] if p["supplier"] in ("Printful", "Printify", "InterestPrint") else ""
        mats = [m.strip() for m in re.split(r"[,;+]", p["material"]) if m.strip()][:13]
        pend = pendientes(("materiales", not mats), ("socio de producción (nombre)", not socio), ("país del socio de producción", True))
        d = {"TITLE": titulo(p, 140), "DESCRIPTION": desc_txt(p, 4900) + " " + DEVOL_TXT, "PRICE": f"{p['price']:.2f}", "CURRENCY_CODE": "USD",
             "QUANTITY": STOCK_NOMINAL, "TAGS": ",".join(tags_etsy(p)), "MATERIALS": ",".join(mats), "SKU": sku(p["id"], ""),
             "WHO_MADE": "another company or person", "PRODUCTION_PARTNER": socio, "WHEN_MADE": "made to order", "IS_SUPPLY": "false",
             "PENDIENTE": pend, "INTERNO coste usd": p["cost"], "INTERNO envio peor usd": p["ship"],
             "INTERNO comision usd": comision("etsy", p["price"]), "INTERNO beneficio usd": b, "URL dazmond": p["url"]}
        for i, u in enumerate(p["imgs"][:10], 1):
            d[f"IMAGE{i}"] = u
        if not (len(p["sizes"]) == 1 and p["sizes"][0] == "One Size"):
            d.update({"VARIATION 1 TYPE": "Size", "VARIATION 1 NAME": "Size", "VARIATION 1 VALUES": ",".join(p["sizes"])})
        filas.append(fila(head, d))
        n += 1
    return head, filas, n


def tags_etsy(p):
    """Hasta 13 etiquetas de 20 caracteres como máximo, solo letras, números y espacios."""
    gen = {"men": "mens", "women": "womens", "unisex": "unisex"}[p["gen"]]
    t = (p["ai_type"] or (p["tipo"][3] if p["tipo"] else "") or p["cat_en"].split(" > ")[-1]).lower()
    t = re.sub(r"[^a-z0-9 ]", "", t)
    cand = [f"{gen} {t}", t, "dazmond", "dazmond and co", "made to order", f"{(p['color'] or '').lower()} {t}",
            f"graphic {t}", f"{t} gift", "gift for him" if p["gen"] == "men" else "gift for her" if p["gen"] == "women" else "gift idea",
            "designer style", "original design", "free shipping", "print on demand"]
    out = []
    for c in cand:
        c = re.sub(r"[^a-z0-9 ]", "", c).strip()
        if c and len(c) <= 20 and c not in out:
            out.append(c)
    return out[:13]


def hacer_tiktok(piezas, fuera):
    head = ["Category", "Brand", "Product Name", "Product Description", "Parcel Weight (lb)", "Parcel Length (in)", "Parcel Width (in)",
            "Parcel Height (in)", "Main Product Image"] + [f"Product Image {i}" for i in range(2, 10)] + [
        "Property Name 1", "Property Value 1", "Property Name 2", "Property Value 2", "Price (USD)", "Quantity", "Seller SKU", "PENDIENTE",
        "INTERNO coste usd", "INTERNO envio peor usd", "INTERNO comision usd", "INTERNO beneficio usd", "URL dazmond"]
    filas, n = [], 0
    for p in piezas:
        b = benef("tiktok", p)
        if b is None:
            fuera.append(("tiktok", p["id"], p["name"], "faltan coste o envío para calcular el beneficio"))
            continue
        if b <= 0:
            fuera.append(("tiktok", p["id"], p["name"], f"pérdida con la comisión de TikTok Shop ({b:+.2f} $)"))
            continue
        pend = pendientes(("peso del paquete", True), ("largo/ancho/alto del paquete", True), ("composición", not p["material"] and p["es_ropa"]))
        for s_ in p["sizes"]:
            d = {"Category": tiktok_categoria(p, p["tipo"]), "Brand": MARCA, "Product Name": titulo(p, 255), "Product Description": desc_txt(p, 4900),
                 "Main Product Image": p["imgs"][0], "Property Name 1": "Color", "Property Value 1": p["color"] or "Multicolor",
                 "Property Name 2": "Size", "Property Value 2": s_, "Price (USD)": f"{p['price']:.2f}", "Quantity": STOCK_NOMINAL,
                 "Seller SKU": sku(p["id"], s_, 50), "PENDIENTE": pend, "INTERNO coste usd": p["cost"], "INTERNO envio peor usd": p["ship"],
                 "INTERNO comision usd": comision("tiktok", p["price"]), "INTERNO beneficio usd": b, "URL dazmond": p["url"]}
            for i, u in enumerate(p["imgs"][1:9], 2):
                d[f"Product Image {i}"] = u
            filas.append(fila(head, d))
        n += 1
    return head, filas, n


def fp_feed_id(pid, talla):
    """Mismo id que el catálogo de Google (feed_id), con el nombre de otras marcas ya limpiado."""
    import feeds_and_pages as fp
    return fp.feed_id(id_limpio(pid), talla)


def hacer_meta(piezas, fuera):
    head = ["id", "title", "description", "availability", "condition", "price", "link", "image_link", "additional_image_link", "brand",
            "google_product_category", "size", "color", "gender", "age_group", "item_group_id", "INTERNO beneficio usd (sin comision: venta en la web)", "PENDIENTE"]
    filas, n = [], 0
    gen = {"men": "male", "women": "female", "unisex": "unisex"}
    for p in piezas:
        b = benef("meta", p)
        for s in p["sizes"]:
            filas.append([fp_feed_id(p["id"], s), titulo(p, 150), desc_txt(p, 4900), "in stock", "new", f"{p['price']:.2f} USD",
                          f"{p['url']}?cur=USD" + (f"&size={s}" if s != "One Size" else ""), p["imgs"][0], ",".join(p["imgs"][1:10]), MARCA,
                          p["gcat"], "" if s == "One Size" else s, p["color"] or "Multicolor", gen[p["gen"]], "adult", p["group"],
                          "" if b is None else b, ""])
        n += 1
    return head, filas, n


# --- Amazon, Walmart y Target (mismo formato que el kit a mano en dazmond-grandes-tiendas)
AMZ_HEAD = ["feed_product_type", "item_sku", "parent_child", "parent_sku", "relationship_type", "variation_theme", "brand_name", "manufacturer",
            "item_name", "product_description", "bullet_point1", "bullet_point2", "bullet_point3", "bullet_point4", "bullet_point5", "color_name",
            "size_name", "apparel_size_system", "apparel_size_class", "apparel_size", "apparel_size_body_type", "apparel_size_height_type",
            "target_gender", "age_range_description", "department_name", "fabric_type", "care_instructions", "standard_price", "currency",
            "quantity", "fulfillment_latency", "condition_type", "external_product_id_type", "external_product_id", "main_image_url",
            "other_image_url1", "other_image_url2", "other_image_url3", "other_image_url4", "other_image_url5", "other_image_url6",
            "item_weight", "item_weight_unit_of_measure", "NOTA_peso", "NOTA_gtin", "URL_dazmond", "INTERNO_id_catalogo", "INTERNO_proveedor",
            "INTERNO_ref_proveedor", "INTERNO_coste_usd", "INTERNO_envio_peor_usd", "INTERNO_comision_usd", "INTERNO_beneficio_usd"]
WMT_HEAD = ["SKU", "Product Name", "Brand Name", "Product ID Type", "Product ID", "NOTA GTIN", "Category", "Product Type", "Selling Price", "Currency",
            "Shipping Weight (lb)", "NOTA peso", "Site Description", "Key Features 1", "Key Features 2", "Key Features 3", "Key Features 4",
            "Key Features 5", "Main Image URL", "Additional Image URL 1", "Additional Image URL 2", "Additional Image URL 3",
            "Additional Image URL 4", "Additional Image URL 5", "Color", "Clothing Size", "Gender", "Age Group", "Variant Group ID",
            "Variant Attribute Names", "Is Primary Variant", "Fabric Content", "Fabric Care Instructions", "Manufacturer", "Manufacturer Part Number",
            "Fulfillment Lag Time", "NOTA plazo", "URL dazmond", "INTERNO id catalogo", "INTERNO proveedor", "INTERNO ref proveedor",
            "INTERNO coste usd", "INTERNO envio peor usd", "INTERNO comision usd", "INTERNO beneficio usd"]
TGT_HEAD = ["Partner SKU", "Variation Group", "Item Type", "Title", "Brand", "Description", "Highlight 1", "Highlight 2", "Highlight 3",
            "Highlight 4", "Highlight 5", "Color", "Size", "Gender", "Age Group", "Material", "Care", "Price (USD)", "Primary Image URL",
            "Alternate Image URL 1", "Alternate Image URL 2", "Alternate Image URL 3", "Alternate Image URL 4", "Alternate Image URL 5",
            "Package Weight (lb)", "NOTA peso", "Barcode (GTIN/UPC)", "NOTA barcode", "Size Chart", "URL dazmond", "INTERNO id catalogo",
            "INTERNO proveedor", "INTERNO ref proveedor", "INTERNO coste usd", "INTERNO envio peor usd", "INTERNO comision usd (15%)",
            "INTERNO beneficio usd"]
NOTA_GTIN_AMZ = "Sin GTIN: pedir exención GTIN de Amazon (marca propia DAZMOND & Co.) o usar Brand Registry"
NOTA_GTIN_WMT = "Sin GTIN: pedir exención GTIN en Seller Center (marca propia, sin códigos del fabricante)"
NOTA_GTIN_TGT = "Target exige códigos GS1: hay que comprarlos antes (no hay exención publicada)"
NOTA_PLAZO_WMT = "Walmart pide enviar en 1 día; 5 días solo con exención aprobada"
NOTA_PESO = "PENDIENTE: sin peso real del proveedor"
GEN_AMZ = {"men": ("Male", "Men"), "women": ("Female", "Women"), "unisex": ("Unisex", "Unisex")}


def elegir_grandes(piezas, fuera):
    """Criterios del kit: ropa, ≥3 fotos, tipo de prenda conocido, beneficio > 0 con la comisión MÁS ALTA de las tres tiendas."""
    ok = []
    for p in piezas:
        mot = None
        if not p["es_ropa"]:
            mot = "no es ropa (calzado y decoración tienen otras reglas en estas tiendas)"
        elif len(p["imgs"]) < MIN_FOTOS_GRANDES:
            mot = f"menos de {MIN_FOTOS_GRANDES} fotos"
        elif not p["tipo"]:
            mot = "tipo de prenda sin clasificar"
        elif p["cost"] in (None, 0) or p["ship"] is None:
            mot = "faltan coste o envío para calcular el beneficio"
        else:
            peor = max(comision(t, p["price"]) for t in ("amazon", "walmart", "target"))
            b = round(p["price"] - peor - p["cost"] - p["ship"], 2)
            if b <= 0:
                mot = f"pérdida con la comisión más alta de las tres tiendas ({b:+.2f} $)"
        if mot:
            for t in ("amazon", "walmart", "target"):
                fuera.append((t, p["id"], p["name"], mot))
        else:
            ok.append(p)
    return ok


def ref_proveedor(p, s):
    r = p["raw"]
    for k in ("variant_map", "sku_map"):
        m = r.get(k)
        if isinstance(m, dict) and m.get(s):
            return m[s]
    return ""


def feats(p):
    f = ["Made to order for you: produced after purchase in 2-7 business days, then shipped",
         f"Sizes {rango_tallas(p['sizes'])}; please check the size chart before ordering"]
    if p["propio"]:
        f.append("Original DAZMOND & Co. design, sold only by DAZMOND & Co.")
    return f + [""] * (5 - len(f))


def titulos_unicos(ps, limite=200):
    """Dos piezas distintas con el mismo título llevan «Style 1/2/3» para que no parezcan duplicados."""
    t = {p["id"]: titulo(p, limite) for p in ps}
    por = {}
    for p in ps:
        por.setdefault(t[p["id"]], []).append(p)
    for tit, grupo in por.items():
        if len(grupo) > 1:
            for i, p in enumerate(grupo, 1):
                t[p["id"]] = recortar(f"{tit} Style {i}", limite)
    return t


def hacer_grandes(piezas, fuera):
    ok = elegir_grandes(piezas, fuera)
    tit = titulos_unicos(ok)
    A, W, T = [], [], []
    for p in ok:
        pg = p["id"]
        im = p["imgs"][:6]
        a_t, a_d = GEN_AMZ[p["gen"]]
        tp = p["tipo"]
        fe = feats(p)
        fab = p["material"] or "PENDIENTE: confirmar composición con el proveedor"
        ca, cw, ct = (comision(t, p["price"]) for t in ("amazon", "walmart", "target"))
        cos, env = p["cost"], p["ship"]
        pasa = lambda c: round(p["price"] - c - cos - env, 2)
        depto = {"men": "mens", "women": "womens", "unisex": "unisex-adult"}[p["gen"]]
        base_a = {"feed_product_type": tp[0], "variation_theme": "SizeName", "brand_name": MARCA, "manufacturer": EMPRESA, "product_description": p["desc"],
                  "bullet_point1": fe[0], "bullet_point2": fe[1], "bullet_point3": fe[2], "color_name": p["color"], "target_gender": a_t,
                  "age_range_description": "Adult", "department_name": depto, "fabric_type": fab, "care_instructions": p["care"], "currency": "USD",
                  "main_image_url": im[0], "NOTA_gtin": NOTA_GTIN_AMZ, "URL_dazmond": p["url"], "INTERNO_id_catalogo": p["id"], "INTERNO_proveedor": p["supplier"]}
        for i, u in enumerate(im[1:6], 1):
            base_a[f"other_image_url{i}"] = u
        A.append(fila(AMZ_HEAD, dict(base_a, item_sku=sku(pg, "", 40), parent_child="parent", item_name=tit[pg])))
        for s_ in p["sizes"]:
            tn = TALLA_AMZ.get(s_, s_)
            ref = ref_proveedor(p, s_)
            A.append(fila(AMZ_HEAD, dict(base_a, item_sku=sku(pg, s_, 40), parent_child="child", parent_sku=sku(pg, "", 40), relationship_type="Variation",
                                         item_name=f"{tit[pg]}, {tn}", size_name=tn, apparel_size_system="US", apparel_size_class="Alpha", apparel_size=tn,
                                         apparel_size_body_type="Regular", apparel_size_height_type="Regular", standard_price=f"{p['price']:.2f}",
                                         quantity=10, fulfillment_latency=7, condition_type="New", external_product_id_type="GTIN exempt",
                                         NOTA_peso=NOTA_PESO, INTERNO_ref_proveedor=ref, INTERNO_coste_usd=cos, INTERNO_envio_peor_usd=env,
                                         INTERNO_comision_usd=ca, INTERNO_beneficio_usd=pasa(ca))))
            d = {"SKU": sku(pg, s_, 50), "Product Name": f"{tit[pg]}, {s_}", "Brand Name": MARCA, "Product ID Type": "GTIN", "NOTA GTIN": NOTA_GTIN_WMT,
                 "Category": "Clothing", "Product Type": tp[1], "Selling Price": f"{p['price']:.2f}", "Currency": "USD", "NOTA peso": NOTA_PESO,
                 "Site Description": p["desc"], "Key Features 1": fe[0], "Key Features 2": fe[1], "Key Features 3": fe[2], "Main Image URL": im[0],
                 "Color": p["color"], "Clothing Size": s_, "Gender": a_t, "Age Group": "Adult", "Variant Group ID": id_limpio(pg),
                 "Variant Attribute Names": "clothingSize", "Is Primary Variant": "Yes" if s_ == p["sizes"][0] else "No", "Fabric Content": fab,
                 "Fabric Care Instructions": p["care"], "Manufacturer": EMPRESA, "Manufacturer Part Number": sku(pg, s_, 50), "Fulfillment Lag Time": 5,
                 "NOTA plazo": NOTA_PLAZO_WMT, "URL dazmond": p["url"], "INTERNO id catalogo": p["id"], "INTERNO proveedor": p["supplier"],
                 "INTERNO ref proveedor": ref, "INTERNO coste usd": cos, "INTERNO envio peor usd": env, "INTERNO comision usd": cw,
                 "INTERNO beneficio usd": pasa(cw)}
            for i, u in enumerate(im[1:6], 1):
                d[f"Additional Image URL {i}"] = u
            W.append(fila(WMT_HEAD, d))
            d = {"Partner SKU": sku(pg, s_, 50), "Variation Group": id_limpio(pg), "Item Type": tp[2], "Title": f"{tit[pg]}, {s_}", "Brand": MARCA,
                 "Description": p["desc"], "Highlight 1": fe[0], "Highlight 2": fe[1], "Highlight 3": fe[2], "Color": p["color"], "Size": s_, "Gender": a_t,
                 "Age Group": "Adult", "Material": fab, "Care": p["care"], "Price (USD)": f"{p['price']:.2f}", "Primary Image URL": im[0],
                 "NOTA peso": NOTA_PESO, "NOTA barcode": NOTA_GTIN_TGT, "Size Chart": "PENDIENTE: Target exige tabla de tallas en toda prenda",
                 "URL dazmond": p["url"], "INTERNO id catalogo": p["id"], "INTERNO proveedor": p["supplier"], "INTERNO ref proveedor": ref,
                 "INTERNO coste usd": cos, "INTERNO envio peor usd": env, "INTERNO comision usd (15%)": ct, "INTERNO beneficio usd": pasa(ct)}
            for i, u in enumerate(im[1:6], 1):
                d[f"Alternate Image URL {i}"] = u
            T.append(fila(TGT_HEAD, d))
    return (AMZ_HEAD, A), (WMT_HEAD, W), (TGT_HEAD, T), len(ok)


# ---------------------------------------------------------------- escritura
def escribir_csv(ruta, head, filas, sep=","):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=sep, lineterminator="\n")
        w.writerow(head)
        w.writerows(filas)


def contar_catalogo_google(show, site, cat_names, excluir):
    """Artículos del catálogo de Google y Pinterest (feeds/catalogo-en.xml). Si el archivo no está, se cuenta generándolo en memoria."""
    ruta = os.path.join(ROOT, "feeds", "catalogo-en.xml")
    if os.path.exists(ruta):
        with open(ruta, encoding="utf-8") as f:
            return f.read().count("<item>")
    import feeds_and_pages as fp
    return fp.feed("en", show, site, cat_names, 0.92, excluir=excluir).count("<item>")


# ---------------------------------------------------------------- validación
OBLIG = {
    "ebay": ["*Category", "*Title", "*StartPrice", "PicURL", "*C:Brand"],
    "etsy": ["TITLE", "DESCRIPTION", "PRICE", "TAGS", "IMAGE1", "WHO_MADE", "WHEN_MADE", "IS_SUPPLY"],
    "tiktok": ["Category", "Brand", "Product Name", "Product Description", "Main Product Image", "Price (USD)", "Seller SKU"],
    "meta": ["id", "title", "description", "availability", "condition", "price", "link", "image_link", "brand", "google_product_category", "item_group_id"],
    "amazon": ["item_sku", "item_name", "brand_name"], "walmart": ["SKU", "Product Name", "Brand Name", "Selling Price"],
    "target": ["Partner SKU", "Title", "Brand", "Price (USD)"],
}
LIMITES = {"ebay": {"*Title": 80}, "etsy": {"TITLE": 140}, "tiktok": {"Product Name": 255}, "meta": {"title": 150, "description": 5000},
           "amazon": {"item_name": 200, "item_sku": 40}, "walmart": {"Product Name": 200, "SKU": 50}, "target": {"Title": 150}}
COLS_URL = ("PicURL", "IMAGE", "Image", "image", "link", "URL")


def validar(plat, head, filas, marcas_ajenas):
    """Devuelve la lista de problemas: longitudes, columnas obligatorias, fotos https, marcas ajenas, precios y etiquetas de Etsy."""
    pr = []
    ix = {h: i for i, h in enumerate(head)}
    for i, f in enumerate(filas):
        if len(f) != len(head):
            pr.append(f"{plat} fila {i + 2}: {len(f)} celdas y {len(head)} columnas")
            continue
        es_variacion = plat == "ebay" and f[ix["Relationship"]] == "Variation"
        for c in OBLIG[plat]:
            if es_variacion:
                continue
            if str(f[ix[c]]).strip() == "":
                pr.append(f"{plat} fila {i + 2}: falta {c}")
        for c, lim in LIMITES[plat].items():
            if len(str(f[ix[c]])) > lim:
                pr.append(f"{plat} fila {i + 2}: {c} de {len(str(f[ix[c]]))} caracteres (máx. {lim})")
        for h, v in zip(head, f):
            if h.startswith("INTERNO") or h == "URL dazmond" or h == "URL_dazmond":
                continue
            if re.search(r"image|PicURL|^link$", h, re.I) and v:
                for u in str(v).replace(",", "|").split("|"):
                    if u.strip() and not u.strip().startswith("https://"):
                        pr.append(f"{plat} fila {i + 2}: URL no https en {h}")
        txt = " ".join(str(v) for h, v in zip(head, f) if not h.startswith("INTERNO") and h not in ("PENDIENTE",) and not re.search(r"^NOTA|URL|image|^link$", h, re.I))
        mal = marcas_ajenas(txt)
        if mal:
            pr.append(f"{plat} fila {i + 2}: marca ajena {mal}")
        if plat == "etsy":
            tags = [t for t in str(f[ix["TAGS"]]).split(",") if t]
            if len(tags) > 13 or any(len(t) > 20 for t in tags):
                pr.append(f"etsy fila {i + 2}: etiquetas fuera de límite")
            if f[ix["WHO_MADE"]] != "another company or person" or f[ix["WHEN_MADE"]] != "made to order" or f[ix["IS_SUPPLY"]] != "false":
                pr.append(f"etsy fila {i + 2}: campos de origen incorrectos")
    return pr


# ---------------------------------------------------------------- resumen
def resumen_md(tot, fuera, comp):
    L = [f"# Plataformas de venta de DAZMOND & Co. — {tot['fecha']}", "",
         "Fichas listas para subir. Cada día se rehacen solas con lo que hay hoy a la venta en dazmond.com. "
         "Los precios son siempre los de la web.", "",
         f"- Piezas a la venta hoy: **{tot['piezas_a_la_venta']}**",
         f"- Fuera de todas las plataformas: **{tot['fuera_de_todas']}** (marca de otra empresa, foto no válida o auditoría)", "",
         "## Cuántas piezas lleva cada plataforma", "",
         "| Plataforma | Piezas | Filas en el archivo | Archivo |", "|---|---|---|---|"]
    nombres = OrderedDict([("ebay", "eBay"), ("etsy", "Etsy"), ("tiktok", "TikTok Shop"), ("meta", "Meta Shops (Facebook e Instagram)"),
                           ("amazon", "Amazon"), ("walmart", "Walmart"), ("target", "Target Plus")])
    arch = {"ebay": "ebay.csv", "etsy": "etsy.csv", "tiktok": "tiktok_shop.csv", "meta": "meta_catalog.csv", "amazon": "amazon.csv",
            "walmart": "walmart.csv", "target": "target.csv"}
    for k, nom in nombres.items():
        d = tot["plataformas"][k]
        L.append(f"| {nom} | {d['piezas']} | {d['filas']} | marketplaces/{arch[k]} |")
    L += [f"| Google Shopping | {tot['google_articulos']} artículos | (ya sale en feeds/) | feeds/catalogo-en.xml |",
          f"| Pinterest | {tot['pinterest_articulos']} artículos | (lee el mismo catálogo) | feeds/catalogo-en.xml |", "",
          "Meta también acepta el catálogo de Google que ya existe; el archivo de Meta es por si se sube a mano.", "",
          "## Cuántas se quedan fuera y por qué", ""]
    for k, nom in nombres.items():
        mot = comp.get(k, Counter())
        if not mot:
            continue
        L.append(f"**{nom}**: {sum(mot.values())} fuera")
        for m, c in mot.most_common(6):
            L.append(f"- {c} · {m}")
        L.append("")
    L += ["La lista completa, pieza por pieza, está en `marketplaces/excluidas.csv`. Las piezas que dan pérdida con la comisión de una plataforma NO se suben a esa plataforma.", "",
          "## Cosas que conviene saber", "",
          "- Las columnas que empiezan por INTERNO, «URL dazmond» y PENDIENTE son solo para el dueño: se borran antes de subir el archivo.",
          "- Peso, medidas del paquete, composición de la tela y códigos de barras (UPC/EAN) no se inventan: si no hay dato real, la celda queda vacía y la columna PENDIENTE lo dice.",
          "- Comisiones usadas para el beneficio estimado: eBay 13,6 % + 0,40 $ por pedido; Etsy 6,5 % + 3 % y 0,25 $ de cobro + 0,20 $ de publicación; "
          "TikTok Shop 6 % + 0,30 $ por artículo; Amazon ropa 5 % hasta 15 $, 10 % de 15 a 20 $ y 17 % por encima; Walmart ropa 15 % por encima de 20 $; Target Plus 15 % (referencia). "
          "Si una plataforma cambia su tarifa, se ajusta en la función `comision()` de scripts/marketplaces.py.",
          "- Las categorías de eBay y de TikTok Shop son las más probables; la primera vez conviene comprobarlas con el selector de cada plataforma.",
          "- Solo Etsy lleva piezas con diseño propio de la casa. Todas las plataformas usan la marca DAZMOND & Co.",
          "- Subir las fichas y abrir cada cuenta necesita tu permiso: este motor no sube nada por su cuenta.", ""]
    return "\n".join(L)


# ---------------------------------------------------------------- principal
def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--productos", default=None)
    ap.add_argument("--salida", default=ROOT)
    ap.add_argument("--sin-aviso", action="store_true")
    ap.add_argument("--siempre", action="store_true")
    a = ap.parse_args(argv)
    # Las fichas pesan varios MB: se rehacen una vez por semana (lunes) para no engordar el repositorio,
    # y cada día solo si todavía no existen.
    import datetime as _dt
    hecho = os.path.exists(os.path.join(a.salida, "marketplaces", "RESUMEN.md"))
    if hecho and not a.siempre and not a.productos and _dt.datetime.now(_dt.timezone.utc).weekday() != 0:
        print("[marketplaces] las fichas se rehacen los lunes; hoy no toca")
        return 0
    try:
        return ejecutar(a)
    except Exception as e:  # el motor nunca debe romper el motor diario; avisa una vez y sigue
        print(f"[marketplaces] ERROR: {type(e).__name__}: {str(e)[:200]}")
        if not a.sin_aviso:
            try:
                notify("⚠️ Las fichas para eBay, Etsy, TikTok y las grandes tiendas no se han podido actualizar hoy. Se reintenta mañana.")
            except Exception:
                pass
        return 1


def ejecutar(a):
    import feeds_and_pages as fp
    from auditoria_externa import marcas_ajenas
    _MARCAS[0] = marcas_ajenas
    cfg = load_json("config.json", {})
    site = "https://" + (cfg.get("domain") or "dazmond.com").replace("https://", "").strip("/")
    ruta = a.productos or os.path.join(ROOT, "data", "products.json")
    products = cargar(ruta)
    if not products:
        raise RuntimeError("catálogo vacío")
    piezas, fuera_gen = preparar(products, site)
    fuera = [("todas",) + f for f in fuera_gen]
    out = os.path.join(a.salida, "marketplaces")
    os.makedirs(out, exist_ok=True)

    plat = OrderedDict()
    h, f, n = hacer_ebay(piezas, fuera); plat["ebay"] = (h, f, n, "ebay.csv", ",")
    h, f, n = hacer_etsy(piezas, fuera); plat["etsy"] = (h, f, n, "etsy.csv", ",")
    h, f, n = hacer_tiktok(piezas, fuera); plat["tiktok"] = (h, f, n, "tiktok_shop.csv", ",")
    h, f, n = hacer_meta(piezas, fuera); plat["meta"] = (h, f, n, "meta_catalog.csv", ",")
    (ha, fa), (hw, fw), (ht, ft), ng = hacer_grandes(piezas, fuera)
    plat["amazon"] = (ha, fa, ng, "amazon.csv", ";")
    plat["walmart"] = (hw, fw, ng, "walmart.csv", ";")
    plat["target"] = (ht, ft, ng, "target.csv", ";")

    problemas = []
    for k, (h, f, n, fn, sep) in plat.items():
        problemas += validar(k, h, f, marcas_ajenas)
        escribir_csv(os.path.join(out, fn), h, f, sep)
    escribir_csv(os.path.join(out, "excluidas.csv"), ["plataforma", "id", "nombre", "motivo"], sorted(fuera, key=lambda x: (x[0], x[1])))

    comp = {}
    for pl, _id, _n, mot in fuera:
        if pl == "todas":
            continue
        comp.setdefault(pl, Counter())[re.sub(r"\(\s*[+-]?\d+\.\d+ \$\)", "", mot).strip()] += 1
    cat_names = fp.names(load_json("catalog.json", {"menus": []}))
    show = fp.visible(products)
    nart = contar_catalogo_google(show, site, cat_names, fp.excluidos_auditoria())
    perdidas = {k: sum(c for m, c in comp.get(k, {}).items() if m.startswith("pérdida")) for k in plat}
    tot = {"fecha": TODAY, "piezas_a_la_venta": len(show), "fuera_de_todas": len(fuera_gen), "google_articulos": nart, "pinterest_articulos": nart,
           "plataformas": {k: {"piezas": n, "filas": len(f), "excluidas": sum(comp.get(k, {}).values()), "con_perdida": perdidas[k]}
                           for k, (h, f, n, fn, sep) in plat.items()},
           "problemas_de_validacion": len(problemas)}
    os.makedirs(os.path.join(a.salida, "data"), exist_ok=True)
    with open(os.path.join(a.salida, "data", "marketplaces.json"), "w", encoding="utf-8") as fh:
        json.dump(tot, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    with open(os.path.join(out, "RESUMEN.md"), "w", encoding="utf-8") as fh:
        fh.write(resumen_md(tot, fuera, comp))
    print("[marketplaces] " + " · ".join(f"{k} {d['piezas']}" for k, d in tot["plataformas"].items())
          + f" · google/pinterest {nart} · problemas {len(problemas)}")
    for p in problemas[:15]:
        print("  - " + p)
    if problemas and not a.sin_aviso:
        notify(f"⚠️ Fichas de plataformas de venta: {len(problemas)} problemas al revisarlas (longitudes, fotos o marcas). Revisa marketplaces/RESUMEN.md.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
