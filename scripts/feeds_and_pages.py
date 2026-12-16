#!/usr/bin/env python3
"""
DAZMOND & Co. — Escaparates gratis en todas partes (solo Python estándar).

Genera solo, cada hora:
  1. Una página propia para cada pieza:  /p/<código>/   (con precio, fotos y botón de compra).
     Google, Bing, Pinterest, Meta y TikTok exigen una página así para aceptar cada producto.
  2. Catálogos de productos (los "feeds") que esos sitios leen solos cada día:
       feeds/catalogo-en.xml   (inglés)    feeds/catalogo-es.xml   (español)
     Sirven para: Google Shopping y YouTube, Microsoft Bing, Pinterest, Facebook/Instagram y TikTok.
  3. sitemap.xml y robots.txt para que Google encuentre todas las páginas.
"""

import re, html
import html as html_mod
from urllib.parse import quote
import json
import os
import shutil
import sys
from datetime import timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import NOW, ROOT, TODAY, envio_veraz, load_json  # noqa: E402
from pines_ricos import metas as pines_metas  # noqa: E402  (etiquetas Open Graph de producto para Pinterest y Meta)

# Envío en cada artículo del catálogo (lo que dice la política de envíos de la web): gratis, 2-7 días laborables
# de confección y 5-15 de entrega. Así Google y Bing no usan las tarifas antiguas de la cuenta.
ENVIO_PAISES = ("US", "CA", "ES")  # mercados principales (el resto, con la configuración de envíos de Merchant Center)
ENVIO_CONFECCION = (2, 7)
ENVIO_ENTREGA = (5, 15)

GENDER = {"hombre": "male", "mujer": "female", "calzado-hombre": "male", "calzado-mujer": "female"}
GOOGLE_CAT = {"calzado-hombre": "187", "calzado-mujer": "187", "decor": "696"}  # Calzado · Decoración
# Categoría de Google por sección (número de la taxonomía oficial; Pinterest y Bing usan la misma)
SUB_CAT = [(r"pantalones-cortos|shorts", "207"), (r"falda", "1581"), (r"vestidos|monos", "2271"),
           (r"abrigo|chaqueta-sudadera|americana|blazer", "5598"), (r"pantalones|mallas|leggings|legging", "204"),
           (r"albornoz|pijama|batas", "208"), (r"ropa-interior", "213"), (r"banador|trajes-bano", "211"),
           (r"cinturon", "169"), (r"gorro|bufanda", "173"), (r"bolsos|carteras", "6551"), (r"corbatas", "167"),
           (r"conjuntos", "5322"), (r"camis|top|polo|blusa|bodies|sudadera|chandal|sueter", "212")]


def google_cat(p):
    import re as _re
    c = (p.get("categories") or [""])[0]
    group = c.split("/")[0]
    if group.startswith("calzado"):
        return "187"
    if group == "decor":
        txt = " ".join(str(p.get(k) or "") for k in ("name_en", "source_title")).lower()
        if _re.search(r"protein|whey|creatin|supplement|vitamin|capsul|pre-?workout|bcaa|glutamin|electrolyte", txt):
            return "525"
        return GOOGLE_CAT.get("decor", "696")
    for pat, gid in SUB_CAT:
        if _re.search(pat, c):
            return gid
    return "1604"


def feed_id(pid, size):
    """Id único y corto (máx. 50): si no cabe, se recorta y se añade una huella del id completo."""
    import hashlib as _h
    full = f"{pid}-{size}" if size else pid
    if len(full) <= 50:
        return full
    return f"{pid[:39]}-{_h.sha1(full.encode()).hexdigest()[:10]}"


def esc(s):
    return html.escape(str(s or ""), quote=True)


def absolute(site, url):
    return url if url.startswith("http") else f"{site}/{url.lstrip('/')}"


def names(catalog):
    out = {}
    for m in catalog.get("menus", []):
        for g in m.get("groups", []):
            for it in g.get("items", []):
                out[f"{g['id']}/{it['id']}"] = (f"{m['es']} > {it['es']}", f"{m['en']} > {it['en']}")
        if m.get("direct"):
            out[m["direct"]] = (m["es"], m["en"])
    return out


CURADOR_FUERA = ("duplicado", "solo fotos digitales o collage")


def curador_excluye(p):
    """Lo que el curador saca de DAZMOND (duplicados, solo fotos collage y ropa deportiva que pasa a DAZ Premium Fit).
    El motor de cada hora vuelve a mostrarlo antes de que pase el curador; aquí se aplica el mismo criterio del curador
    para que los catálogos, las páginas y el mapa del sitio no lo incluyan en ese intervalo."""
    if p.get("hidden_reason") in CURADOR_FUERA:
        return True
    if p.get("moved_to") == "dpf" and not p.get("owner_lock"):
        try:
            from curador import DPF, SPORT, base_name
        except Exception:
            return False
        typ = f"{p.get('ai_type') or ''} {base_name(p)}"
        return (not DPF) and bool(SPORT.search(typ)) and not re.search(r"baseball|b[ée]isbol|hockey", typ, re.I)
    return False


def visible(products):
    from dz_common import enlaces_pago_caidos
    caidos = enlaces_pago_caidos()  # enlace de pago desactivado o con otro precio: no se puede comprar, no se enseña
    return [p for p in products if p.get("available") and not p.get("hidden") and not curador_excluye(p)
            and p["id"] not in caidos
            and p.get("price_usd", 0) > 0 and p.get("display_images")
            and not str(p.get("supplier_id", "")).upper().startswith("DEMO-")]


# ------------------------------------------------------------ página de cada pieza
TITULO_MAX = 65  # Google corta los títulos más largos en los resultados de búsqueda


def titulo_seo(*candidatos):
    """Primer título que cabe en TITULO_MAX letras (de más completo a más corto). Si ninguno cabe,
    recorta el último por una palabra entera y añade «…». Solo toca la etiqueta <title>, nunca el nombre del producto."""
    for c in candidatos:
        if len(c) <= TITULO_MAX:
            return c
    ult = candidatos[-1]
    return ult[:TITULO_MAX - 1].rsplit(" ", 1)[0].rstrip(" ,;:·—-|") + "…"


_SEO = {}


def seo_aplicado(pid):
    """Título, descripción y texto alternativo ya verificados por el equipo (data/seo_aplicado.json); {} si no hay."""
    if "d" not in _SEO:
        _SEO["d"] = (load_json("seo_aplicado.json", {}) or {}).get("productos", {})
    return _SEO["d"].get(pid, {})


def pie_empresa(lang="en"):
    """Misma identidad en el pie de TODAS las páginas generadas (Google Merchant Center «Misrepresentation»):
    empresa, dirección, teléfono, correo y enlaces a las políticas. Los datos salen de data/config.json."""
    cfg = load_json("config.json", {})
    co = esc(cfg.get("company") or "Community16 LLC")
    addr = esc(cfg.get("company_address") or "500 4th St NW, Suite 102 #1327, Albuquerque, NM 87102, USA")
    mail = esc(cfg.get("contact_email") or "info@dazmond.com")
    phone = esc(cfg.get("phone") or "+1 (505) 437-5675")
    tel = re.sub(r"[^0-9+]", "", phone)
    L = {"en": ("About us", "Contact", "Shipping", "Returns &amp; refunds", "Privacy", "Terms", "Operated by"),
         "es": ("Quiénes somos", "Contacto", "Envíos", "Devoluciones", "Privacidad", "Condiciones", "Operado por")}[lang if lang == "es" else "en"]
    links = " · ".join(f'<a href="{u}">{t}</a>' for u, t in zip(
        ("/about/", "/contact/", "/policies/shipping/", "/policies/returns/", "/policies/privacy/", "/policies/terms/"), L[:6]))
    return (f'<p class="muted" style="text-align:center;font-size:12px;line-height:1.7;margin-top:14px">{links}<br>'
            f'DAZMOND &amp; Co.&reg; · {L[6]} {co} · {addr}<br>'
            f'<a href="mailto:{mail}">{mail}</a> · <a href="tel:{tel}">{phone}</a></p>')


def product_page(p, site, cat_names):
    name_es, name_en = envio_veraz(p.get("name_es", "")), envio_veraz(p.get("name_en", ""))  # sin «Silk», «Made in USA»… (Merchant Center)
    price = (p.get("offer") or {}).get("price_usd", p["price_usd"])
    imgs = [absolute(site, u) for u in p.get("display_images", [])]
    cat = cat_names.get(p["categories"][0], ("", ""))
    url = f"{site}/p/{p['id']}/"
    ld = {
        "@context": "https://schema.org", "@type": "Product", "name": name_en, "image": imgs[:5],
        "description": envio_veraz(p.get("desc_en", ""))[:500], "sku": p["id"], "brand": {"@type": "Brand", "name": "DAZMOND & Co."},
        "category": cat[1],
        "offers": {"@type": "Offer", "url": url, "priceCurrency": "USD", "price": f"{price:.2f}",
                   "availability": "https://schema.org/InStock", "itemCondition": "https://schema.org/NewCondition",
                   # envío gratis a EE. UU. con los plazos reales (confección + entrega, días laborables)
                   "shippingDetails": {"@type": "OfferShippingDetails",
                                       "shippingRate": {"@type": "MonetaryAmount", "value": "0.00", "currency": "USD"},
                                       "shippingDestination": {"@type": "DefinedRegion", "addressCountry": "US"},
                                       "deliveryTime": {"@type": "ShippingDeliveryTime",
                                                        "handlingTime": {"@type": "QuantitativeValue", "minValue": ENVIO_CONFECCION[0],
                                                                         "maxValue": ENVIO_CONFECCION[1], "unitCode": "DAY"},
                                                        "transitTime": {"@type": "QuantitativeValue", "minValue": ENVIO_ENTREGA[0],
                                                                        "maxValue": ENVIO_ENTREGA[1], "unitCode": "DAY"}}},
                   # política real (policies/returns): en EE. UU. no hay devoluciones por cambio de opinión o talla
                   # (pieza hecha por encargo); dañada, defectuosa o equivocada: reposición o reembolso sin devolverla
                   "hasMerchantReturnPolicy": {"@type": "MerchantReturnPolicy", "applicableCountry": "US",
                                               "returnPolicyCategory": "https://schema.org/MerchantReturnNotPermitted"}},
    }
    if (p.get("offer") or {}).get("ends"):  # el precio rebajado tiene fecha de fin real (la de la campaña)
        ld["offers"]["priceValidUntil"] = str(p["offer"]["ends"])[:10]
    sizes = " · ".join(esc(s) for s in p.get("sizes", []))
    seo = seo_aplicado(p["id"])
    titulo = esc(envio_veraz(seo.get("title") or "") or titulo_seo(f"{name_en} — DAZMOND & Co.", f"{name_en} — DAZMOND", f"{name_en} | DAZMOND", name_en))
    meta_desc = esc(envio_veraz(seo.get("meta") or p.get('desc_en', ''))[:155])
    alt0 = esc(envio_veraz(seo.get("alt") or "") or name_en)
    buy = (p.get("offer") or {}).get("payment_link") or p.get("stripe_payment_link") or ""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{titulo}</title>
<meta name="description" content="{meta_desc}">
<link rel="canonical" href="{url}">
<link rel="alternate" hreflang="en" href="{url}">
<link rel="alternate" hreflang="es" href="{url}?lang=es">
<link rel="alternate" hreflang="x-default" href="{url}">
{pines_metas(p, price, site)}
<meta property="og:title" content="{titulo}">
<meta property="og:description" content="{meta_desc}">
<meta property="og:locale" content="en_US">
<meta property="og:locale:alternate" content="es_US">
<meta property="og:image" content="{esc(imgs[0] if imgs else '')}">
<meta property="og:url" content="{url}">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#000000">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,300;0,400;0,500;1,300;1,400&family=Inter:wght@300;400;500&display=swap" rel="stylesheet">
<link rel="stylesheet" href="../../assets/style.css">
<link rel="icon" href="/favicon.ico" sizes="48x48">
<link rel="icon" type="image/png" sizes="192x192" href="/assets/brand/icon-192.png">
<link rel="apple-touch-icon" href="/assets/brand/apple-touch-icon.png">

<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
<script>window.DZ_BASE = "../../"; window.DZ_PRODUCT = "{esc(p['id'])}";</script>
</head>
<body>
<div class="topbar"><div class="topbar-msg" id="topMsg"></div><div class="topbar-switches"><button class="switch" id="langBtn">ES | EN</button><button class="switch" id="curBtn">USD $</button></div></div>
<header class="header">
  <div class="header-left"><button class="icon-btn" id="searchBtn" aria-label="Search"><svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg></button><button class="icon-btn" id="menuBtn" aria-label="Menu"><svg viewBox="0 0 24 24"><path d="M4 8h16M4 16h16"/></svg></button></div>
  <a href="../../" class="logo">Dazmond <span>&amp;</span> Co.</a>
  <div class="header-right"><a href="../../#/cuenta" class="icon-btn" aria-label="My account"><svg viewBox="0 0 24 24"><circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"/></svg><span class="count" id="favCount"></span></a><button class="icon-btn" id="cartBtn" aria-label="Cart"><svg viewBox="0 0 24 24"><path d="M5 8h14l-1.2 12H6.2z"/><path d="M9 8V6a3 3 0 016 0v2"/></svg><span class="count" id="cartCount"></span></button></div>
</header>
<nav class="mainnav" id="mainNav"></nav><div class="megamenu" id="megaMenu" hidden></div>
<main id="app" tabindex="-1">
  <section class="section"><div class="pdp"><div class="gallery">{''.join(f'<div class="shot"><img src="{esc(u)}" alt="{alt0 if i == 0 else esc(name_en) + " — view " + str(i + 1)}"></div>' for i, u in enumerate(imgs[:6]))}</div>
  <div class="pdp-info"><p class="crumbs">{esc(cat[1])}</p><h1>{esc(name_en)}</h1><div class="pdp-price">${price:,.2f}</div>
  <p class="note">{sizes}</p>{f'<a class="btn btn-solid btn-block" href="{esc(buy)}">Buy now · Comprar</a>' if buy else ''}
  <p class="muted" style="margin-top:20px;white-space:pre-line">{esc(envio_veraz(p.get('desc_en', '')))}</p>
  <p class="muted" style="margin-top:20px" lang="es">{esc(name_es)} — {esc(envio_veraz(p.get('desc_es', '')).split(chr(10))[0])}</p></div></div></section>
</main>
<section class="subscribe" id="subscribe"><p class="eyebrow" data-i18n="sub_eyebrow"></p><h2 data-i18n="sub_title"></h2><p class="muted" data-i18n="sub_text"></p>
<form id="subForm" class="sub-form"><input type="email" name="EMAIL" required autocomplete="email" aria-label="Email" data-i18n-ph="sub_ph"><button type="submit" class="btn" data-i18n="sub_btn"></button></form>
<p class="sub-msg" id="subMsg" role="status"></p><iframe name="subFrame" id="subFrame" hidden title="subscribe"></iframe></section>
<footer class="footer"><div class="footer-logo">Dazmond <span>&amp;</span> Co.</div><nav class="social" id="social"></nav>
<div class="footer-cols"><div><h4 data-i18n="f_house"></h4><a href="../../#/identidad" data-i18n="f_identity"></a><a href="../../#/c/decor" data-i18n="f_decor"></a></div>
<div><h4 data-i18n="f_help"></h4><a href="../../policies/shipping/" data-i18n="l_envios"></a><a href="../../policies/returns/" data-i18n="l_devoluciones"></a><a href="../../contact/">Contact · Contacto</a><a href="../../style-guide/">Size &amp; Style Guide</a><a href="../../guia-de-estilo/">Guía de tallas y estilo</a><a href="../../shop/">Shop by collection</a><a href="../../tienda/">Comprar por colección</a></div>
<div><h4 data-i18n="f_legal"></h4><a href="../../#/legal/aviso" data-i18n="l_aviso"></a><a href="../../policies/privacy/" data-i18n="l_privacidad"></a><a href="../../policies/terms/" data-i18n="l_terminos"></a><a href="../../policies/cookies/" data-i18n="l_cookies"></a></div></div>
<p class="secure" data-i18n="secure"></p><div class="payments"><span title="Visa" aria-label="Visa"><svg viewBox="0 0 50 32" role="img"><rect width="50" height="32" rx="4" fill="#fff"/><text x="25" y="21" text-anchor="middle" font-family="Arial,Helvetica,sans-serif" font-size="14" font-weight="700" font-style="italic" fill="#1A1F71">VISA</text></svg></span><span title="Mastercard" aria-label="Mastercard"><svg viewBox="0 0 50 32" role="img"><rect width="50" height="32" rx="4" fill="#fff"/><circle cx="20" cy="16" r="9" fill="#EB001B"/><circle cx="30" cy="16" r="9" fill="#F79E1B"/><path d="M25 8.5a9 9 0 010 15 9 9 0 010-15z" fill="#FF5F00"/></svg></span><span title="American Express" aria-label="American Express"><svg viewBox="0 0 50 32" role="img"><rect width="50" height="32" rx="4" fill="#2E77BC"/><text x="25" y="20" text-anchor="middle" font-family="Arial,Helvetica,sans-serif" font-size="10" font-weight="700" fill="#fff">AMEX</text></svg></span><span title="Apple Pay" aria-label="Apple Pay"><svg viewBox="0 0 50 32" role="img"><rect width="50" height="32" rx="4" fill="#fff"/><text x="25" y="20" text-anchor="middle" font-family="Arial,Helvetica,sans-serif" font-size="9" font-weight="700" fill="#000">Apple Pay</text></svg></span><span title="Google Pay" aria-label="Google Pay"><svg viewBox="0 0 50 32" role="img"><rect width="50" height="32" rx="4" fill="#fff"/><text x="25" y="20" text-anchor="middle" font-family="Arial,Helvetica,sans-serif" font-size="11" font-weight="700"><tspan fill="#4285F4">G</tspan><tspan fill="#5F6368"> Pay</tspan></text></svg></span><span title="Amazon Pay" aria-label="Amazon Pay"><svg viewBox="0 0 50 32" role="img"><rect width="50" height="32" rx="4" fill="#fff"/><text x="25" y="17" text-anchor="middle" font-family="Arial,Helvetica,sans-serif" font-size="9" font-weight="700" fill="#232F3E">amazon</text><path d="M14 21q11 5 22 0" stroke="#FF9900" stroke-width="1.8" fill="none"/><text x="25" y="29" text-anchor="middle" font-family="Arial,Helvetica,sans-serif" font-size="6" fill="#232F3E">pay</text></svg></span><span title="Stripe" aria-label="Stripe"><svg viewBox="0 0 50 32" role="img"><rect width="50" height="32" rx="4" fill="#635BFF"/><text x="25" y="20" text-anchor="middle" font-family="Arial,Helvetica,sans-serif" font-size="11" font-weight="700" fill="#fff">stripe</text></svg></span></div><p class="copyright" id="copyright"></p>{pie_empresa("en")}</footer>
<div class="overlay" id="searchOverlay" hidden><div class="overlay-inner"><div class="search-row"><input type="search" id="searchInput" aria-label="Search · Buscar" data-i18n-ph="search_ph" autocomplete="off"><button class="icon-btn" data-close="searchOverlay" aria-label="Close · Cerrar">✕</button></div><div class="grid" id="searchResults"></div></div></div>
<aside class="drawer" id="cartDrawer" hidden><div class="drawer-head"><h3 data-i18n="cart"></h3><button class="icon-btn" data-close="cartDrawer" aria-label="Close · Cerrar">✕</button></div><div id="cartItems" class="drawer-body"></div><div class="drawer-foot" id="cartFoot"></div></aside>
<div class="backdrop" id="backdrop" hidden></div>
<div class="lightbox" id="lightbox" hidden><button class="close" id="lbClose" aria-label="Close · Cerrar">✕</button><img id="lbImg" alt=""></div>
<script src="../../assets/app.js" defer></script>
</body>
</html>
"""


# --------------------------------------------------------------- catálogos (feeds)
COLOR_EN = {"blanco": "White", "blanca": "White", "negro": "Black", "negra": "Black", "morado": "Purple", "morada": "Purple",
            "rojo": "Red", "roja": "Red", "amarillo": "Yellow", "amarilla": "Yellow", "rosa": "Pink", "gris": "Gray",
            "verde": "Green", "dorado": "Gold", "dorada": "Gold", "azul": "Blue", "marron": "Brown", "marrón": "Brown",
            "plateado": "Silver", "plateada": "Silver", "naranja": "Orange", "beis": "Beige", "claro": "Light",
            "oscuro": "Dark", "marino": "Navy", "celeste": "Sky Blue", "burdeos": "Burgundy", "crema": "Cream", "y": "&",
            "medio": "Medium", "media": "Medium", "profundo": "Deep", "profunda": "Deep", "intenso": "Deep", "pastel": "Pastel",
            "fucsia": "Fuchsia", "turquesa": "Turquoise", "lila": "Lilac", "caqui": "Khaki", "granate": "Maroon", "vino": "Wine",
            "oro": "Gold", "plata": "Silver", "arena": "Sand", "menta": "Mint", "coral": "Coral", "mostaza": "Mustard",
            "cielo": "Sky", "real": "Royal", "bebe": "Baby", "bebé": "Baby", "oliva": "Olive", "salmon": "Salmon", "salmón": "Salmon",
            "púrpura": "Purple", "purpura": "Purple", "neón": "Neon", "neon": "Neon", "carmesí": "Crimson", "anaranjado": "Orange",
            "fuerte": "Hot", "marfil": "Ivory", "vainilla": "Vanilla"}


def color_en(c):
    """El catálogo en inglés no debe llevar colores en español (Google lo trata como dato de otro idioma)."""
    c = re.sub(r"\(?Dise[ñn]o [ií]ntegramente estampado\)?", "(All-over print)", c)
    out = re.sub(r"[A-Za-zÁÉÍÓÚáéíóúñÑ]+", lambda m: COLOR_EN.get(m.group(0).lower(), m.group(0)), c)
    adj = "Light|Dark|Navy|Deep|Medium|Imperial|Pastel|Royal|Baby|Sky|Neon|Crimson|Hot|Orange"
    return re.sub(rf"\b(Blue|Gray|Green|Red|Pink|Purple|Yellow|Brown|Orange|Gold)((?: (?:{adj}))+)\b",
                  lambda m: f"{m.group(2).strip()} {m.group(1)}", out)  # «Azul medio profundo» → Medium Deep Blue


def feed(lang, products, site, cat_names, rate, excluir=None):
    """Catálogo para Google, Bing, Pinterest, Meta y TikTok. `excluir` = ids de producto que la auditoría
    (auditoria_externa.py) ha marcado como graves: salen del catálogo externo, pero NO de la web."""
    items = []
    seen_ids = set()
    excluir = set(excluir or ())
    for p in products:
        if p["id"] in excluir:
            continue
        name = envio_veraz(p.get(f"name_{lang}", p.get("name_en", "")))  # nombres veraces (sin «Silk», «Made in USA»…)
        if lang == "en" and " · " in name:  # «Camiseta X · Blanco» → el color del nombre inglés va en inglés
            cabeza, cola = name.rsplit(" · ", 1)
            name = f"{cabeza} · {color_en(cola)}"
        color_txt = (p.get("color_en") or color_en(p.get("color") or "")) if lang == "en" else (p.get("color_es") or p.get("color") or "")
        titulo = name if len(name) >= 40 else (name + (f" - {color_txt}" if color_txt and color_txt.lower() not in name.lower() else "") + " | DAZMOND & Co.")
        desc = envio_veraz(p.get(f"desc_{lang}") or p.get("desc_en") or name).replace("\n", " ")
        imgs = list(dict.fromkeys(absolute(site, u) for u in p["display_images"]))  # sin fotos repetidas
        imgs = [imgs[0]] + [u for u in imgs[1:] if u.startswith("https://")]  # Google solo acepta fotos https (la principal la revisa la auditoría)
        cat = cat_names.get(p["categories"][0], ("", ""))[0 if lang == "es" else 1]
        group = p["categories"][0].split("/")[0]
        gender = GENDER.get(group, "unisex")
        if p.get("gender") in ("men", "women"):
            gender = "male" if p["gender"] == "men" else "female"
        o = p.get("offer")
        sizes = list(dict.fromkeys(p.get("sizes") or [""]))
        try:  # puntos clave y tabla de datos para Google Shopping (solo datos reales; ver destacados_feed.py)
            from destacados_feed import partes_destacados
            dest = partes_destacados(p, lang, (*ENVIO_CONFECCION, *ENVIO_ENTREGA))
        except Exception:
            dest = []
        for s in sizes:
            iid = feed_id(p["id"], s)
            if iid in seen_ids:
                continue
            seen_ids.add(iid)
            parts = [
                f"<g:id>{esc(iid)}</g:id>", f"<g:item_group_id>{esc((p.get('cg') or p['id'])[:50])}</g:item_group_id>",
                f"<title>{esc(titulo[:150])}</title>", f"<description>{esc(desc[:4900])}</description>",
                f"<link>{site}/p/{p['id']}/?lang={lang}&amp;cur=USD{('&amp;size=' + quote(s)) if s else ''}</link>", f"<g:image_link>{esc(imgs[0])}</g:image_link>",
                *[f"<g:additional_image_link>{esc(u)}</g:additional_image_link>" for u in imgs[1:10]],
                "<g:availability>in_stock</g:availability>", "<g:condition>new</g:condition>",
                # con tachado válido: precio normal + sale_price; sin él, solo el precio real (el rebajado)
                f"<g:price>{(o['price_usd'] if o and not o.get('ref_price_usd') else p['price_usd']):.2f} USD</g:price>",
                "<g:brand>DAZMOND &amp; Co.</g:brand>", "<g:identifier_exists>no</g:identifier_exists>",
                f"<g:product_type>{esc(cat)}</g:product_type>", "<g:age_group>adult</g:age_group>",
                f"<g:gender>{gender}</g:gender>",
                f"<g:min_handling_time>{ENVIO_CONFECCION[0]}</g:min_handling_time>",
                f"<g:max_handling_time>{ENVIO_CONFECCION[1]}</g:max_handling_time>",
                *[f"<g:shipping><g:country>{c}</g:country><g:service>Free tracked shipping</g:service>"
                  f"<g:price>0.00 USD</g:price><g:min_transit_time>{ENVIO_ENTREGA[0]}</g:min_transit_time>"
                  f"<g:max_transit_time>{ENVIO_ENTREGA[1]}</g:max_transit_time></g:shipping>" for c in ENVIO_PAISES],
            ]
            parts.append(f"<g:google_product_category>{google_cat(p)}</g:google_product_category>")
            if p.get("color"):
                pass
            parts.append(f"<g:color>{esc(color_txt or 'Multicolor')}</g:color>")
            if s:
                parts.append(f"<g:size>{esc(s)}</g:size>")
            parts.extend(dest)
            if o and o.get("ref_price_usd"):
                start = NOW.strftime("%Y-%m-%dT00:00+0000")
                end = f"{o.get('ends') or (NOW + timedelta(days=7)).strftime('%Y-%m-%d')}T23:59+0000"
                parts.append(f"<g:sale_price>{o['price_usd']:.2f} USD</g:sale_price>")
                parts.append(f"<g:sale_price_effective_date>{start}/{end}</g:sale_price_effective_date>")
            items.append("<item>" + "".join(parts) + "</item>")
    title = "DAZMOND & Co."
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:g="http://base.google.com/ns/1.0">'
            f"<channel><title>{esc(title)}</title><link>{site}</link><description>DAZMOND &amp; Co. — {lang}</description>"
            + "\n".join(items) + "</channel></rss>\n")


# ------------------------------------------------- políticas en páginas fijas (Google las exige)
def policy_pages(cfg, site):
    """Páginas reales (fuera de la app) que Google Merchant Center revisa:
    envíos, devoluciones, privacidad, condiciones y contacto. Inglés + español."""
    co = esc(cfg.get("company") or "Community16 LLC")
    addr = esc(cfg.get("company_address") or "500 4th St NW, Suite 102 #1327, Albuquerque, NM 87102, USA")
    mail = esc(cfg.get("contact_email") or "info@dazmond.com")
    m = f'<a href="mailto:{mail}">{mail}</a>'
    phone = esc(cfg.get("phone") or "+1 (505) 437-5675")
    tel = f'<a href="tel:{re.sub(r"[^0-9+]", "", phone)}">{phone}</a>'
    pages = {
        "policies/shipping": ("Shipping Policy · Política de envíos", f"""
<h2>Shipping Policy</h2>
<p><b>Free shipping on every order.</b> The price you see is the final price of the piece; shipping is included.</p>
<p><b>Production time:</b> every piece is made to order, which takes 2 to 7 business days after payment.</p>
<p><b>Delivery time:</b> tracked international shipping, usually 5 to 15 business days depending on the destination.</p>
<p><b>Tracking:</b> you will receive a tracking number by email as soon as your order ships.</p>
<p><b>Where it ships from:</b> each piece is printed and made to order by our production partners (Printful, Printify and InterestPrint) and ships directly from their facility in the United States, Europe or Asia, so one order with several pieces may arrive in separate packages.</p>
<p><b>Countries:</b> we ship to the United States, Canada, the United Kingdom, most of the European Union and the other countries listed at checkout. Import taxes or duties outside the United States, if any, are paid by the buyer.</p>
<p>Questions: {m} · {tel}</p>
<h2>Política de envíos</h2>
<p><b>Envío gratis en todos los pedidos.</b> El precio que ves es el precio final; el envío está incluido.</p>
<p><b>Confección:</b> cada pieza se fabrica bajo pedido, entre 2 y 7 días laborables después del pago.</p>
<p><b>Entrega:</b> envío internacional con seguimiento, normalmente entre 5 y 15 días laborables según el destino.</p>
<p><b>Seguimiento:</b> recibirás el número de seguimiento por correo cuando salga tu pedido.</p>
<p><b>Desde dónde se envía:</b> cada pieza la imprimen y confeccionan bajo pedido nuestros socios de producción (Printful, Printify e InterestPrint) y sale directamente de su taller en EE. UU., Europa o Asia; un pedido con varias piezas puede llegar en paquetes separados.</p>
<p><b>Países:</b> EE. UU., Canadá, Reino Unido, la mayor parte de la Unión Europea y los demás países que aparecen en la página de pago. Los impuestos o aranceles de importación fuera de EE. UU., si los hubiera, corren a cargo del comprador. Dudas: {m}</p>"""),
        "policies/returns": ("Return &amp; Refund Policy · Devoluciones", f"""
<h2>Return &amp; Refund Policy</h2>
<p>Every piece is made to order just for you, so we cannot accept returns for change of mind or wrong size. Please check the size guide on each product page before ordering.</p>
<p><b>Damaged, defective or wrong item:</b> email {m} within <b>30 days</b> of delivery with your order number and a photo. We will send you a free replacement or a <b>full refund</b>, whichever you prefer. You do not need to send the item back and there is no cost to you.</p>
<p><b>Refunds</b> are issued to the original payment method within 5 to 10 business days after approval.</p>
<p><b>European Union customers:</b> you keep your legal 14-day right of withdrawal from delivery, except for items personalised at your request.</p>
<h2>Devoluciones y reembolsos</h2>
<p>Cada pieza se fabrica bajo pedido, por eso no aceptamos devoluciones por cambio de opinión o de talla. Revisa la guía de tallas antes de comprar.</p>
<p><b>Pieza dañada, defectuosa o equivocada:</b> escríbenos a {m} en los <b>30 días</b> siguientes a la entrega con tu número de pedido y una foto. Te enviamos otra gratis o te devolvemos <b>todo el dinero</b>, como prefieras. No tienes que devolver la pieza ni pagar nada.</p>
<p>Los reembolsos se hacen al mismo medio de pago en 5 a 10 días laborables.</p>
<p>Si resides en la Unión Europea, conservas tu derecho de desistimiento de 14 días desde la entrega, salvo en productos personalizados a petición tuya.</p>"""),
        "policies/privacy": ("Privacy Policy · Privacidad", f"""
<h2>Privacy Policy</h2>
<p>Data controller: {co}, {addr}. Contact: {m} · {tel}.</p>
<ul><li>Payments are processed by Stripe. We never see or store your card details.</li>
<li>Account and favorites: if you sign in, they are stored in Google Firebase (United States).</li>
<li>Newsletter: your email is stored in Brevo only if you subscribe; you can unsubscribe in every email.</li>
<li>Shipping: we share your name and address only with the workshop that makes and ships your order.</li>
<li>We do not sell your personal data.</li></ul>
<p>You can request access, correction or deletion of your data by writing to {m}.</p>
<h2>Privacidad</h2>
<p>Responsable: {co}, {addr}. Los pagos los procesa Stripe; tu cuenta se guarda en Google Firebase (EE. UU.); el boletín en Brevo solo si te suscribes; tu dirección solo se comparte con el taller que fabrica y envía tu pedido. No vendemos tus datos. Para acceder, corregir o borrar tus datos escribe a {m}.</p>"""),
        "policies/cookies": ("Cookie Policy · Cookies", f"""
<h2>Cookie Policy</h2>
<p>DAZMOND &amp; Co. is operated by {co}, {addr}. Contact: {m}.</p>
<ul><li><b>Essential browser storage (always on):</b> we use localStorage and sessionStorage, not advertising cookies, to remember your language (dz_lang), currency (dz_cur), cart (dz_cart), favorites (dz_favs), filters (dz_filters) and your cookie choice (dz_consent). It never leaves your device.</li>
<li><b>Anonymous visit counts:</b> a random visitor code (dz_vid) and a session marker (dz_ses, dz_vday) let us count visits to each piece without names, emails or IP addresses. The totals are stored in Google Firebase.</li>
<li><b>Cloudflare Web Analytics:</b> cookie-free, privacy-friendly page statistics. It does not track you across sites.</li>
<li><b>Google Analytics:</b> not active today. If we ever turn it on, it loads only after you click &laquo;Accept&raquo; in the cookie notice, and you can change your mind at any time.</li>
<li><b>Google sign-in (optional):</b> if you sign in, Google Firebase keeps your session in your browser.</li>
<li><b>Checkout:</b> payment happens on Stripe's own secure page, which uses its own cookies under its own policy. We never see your card.</li>
<li><b>Fonts:</b> Google Fonts loads typefaces, so Google receives your IP address as any web server would.</li>
<li>We do not use advertising or retargeting cookies.</li></ul>
<p>You can delete this data at any time from your browser settings (clear site data). Questions: {m} · {tel}. See also our <a href="../privacy/">Privacy Policy</a>.</p>
<h2>Cookies</h2>
<p>Usamos el almacenamiento imprescindible del navegador (no cookies publicitarias) para recordar tu idioma, divisa, carrito, favoritos, filtros y tu elección sobre cookies; no sale de tu dispositivo. Contamos las visitas a cada pieza de forma anónima con un código aleatorio, sin nombre, correo ni IP; los totales se guardan en Google Firebase. Cloudflare Web Analytics mide sin cookies. Google Analytics hoy no está activo: si lo activamos, solo se carga si pulsas «Aceptar» en el aviso y puedes cambiar de opinión cuando quieras. Si inicias sesión con Google, Firebase guarda tu sesión en tu navegador. El pago se hace en la página segura de Stripe, con sus propias cookies. Google Fonts carga las letras y recibe tu IP como cualquier servidor. Puedes borrar estos datos desde los ajustes de tu navegador. Dudas: {m}.</p>"""),
        "policies/terms": ("Terms of Service · Condiciones", f"""
<h2>Terms of Service</h2>
<p>This store, dazmond.com, and the DAZMOND &amp; Co. brand are operated by {co}, {addr}.</p>
<p>Prices are shown in US dollars and include shipping; the total shown on the product page is the total charged at checkout. Payment is processed securely by Stripe under the merchant name Community16. Each piece is printed and made to order by our production partners once payment is confirmed.</p>
<p>By purchasing you accept these terms and our <a href="../shipping/">Shipping</a> and <a href="../returns/">Return</a> policies. Governing law: State of New Mexico, USA, without prejudice to the rights granted by the law of your country of residence.</p>
<h2>Condiciones</h2>
<p>Esta tienda y la marca DAZMOND &amp; Co. pertenecen a {co}, {addr}. Los precios se muestran en dólares e incluyen el envío. El pago lo procesa Stripe de forma segura. Cada pieza se fabrica tras confirmarse el pago. Ley aplicable: Nuevo México (EE. UU.), sin perjuicio de los derechos que te reconozca la ley de tu país.</p>"""),
        "about": ("About Us · Quiénes somos", f"""
<h2>About DAZMOND &amp; Co.</h2>
<p>DAZMOND &amp; Co.&reg; is an online fashion and lifestyle brand owned and operated by <b>{co}</b>, a limited liability company registered in the State of New Mexico, USA. DAZMOND &amp; Co. is a registered trademark of {co} in the United States (U.S. Reg. No. 8,505,796). The brand was previously sold under the name Dazshopping; dazmond.com is now its only official store.</p>
<h3>How your order is made</h3>
<p>We create the designs and artwork; the pieces themselves are <b>printed and made to order</b> (print-on-demand) by our production partners Printful, Printify and InterestPrint in their facilities in the United States, Europe and Asia. Nothing is made before you order it, and each order ships directly from the partner facility that produces it.</p>
<p><b>Production:</b> 2 to 7 business days after payment. <b>Delivery:</b> tracked shipping, usually 5 to 15 business days depending on the destination. Shipping is free and already included in the price you see; the total shown on the product page is the total you pay at checkout.</p>
<h3>Payment</h3>
<p>Checkout is processed securely by Stripe. The Stripe checkout page, and usually your card statement, show the merchant name <b>Community16</b>, the company behind DAZMOND &amp; Co. We never see or store your card details.</p>
<h3>Contact</h3>
<p><b>Company:</b> {co}<br><b>Business address:</b> {addr} (mailing address; we do not have a walk-in store and items are not returned to this address)<br><b>Email:</b> {m} — we answer within 24 to 48 hours, Monday to Friday<br><b>Phone:</b> {tel} — Monday to Friday, 9:00 to 17:00 (Mountain Time)</p>
<p>Damaged, defective or wrong item: free replacement or full refund within 30 days of delivery. See our <a href="../policies/shipping/">shipping</a> and <a href="../policies/returns/">returns</a> policies and all <a href="../policies/">store policies</a>.</p>
<h2>Quiénes somos</h2>
<p>DAZMOND &amp; Co.&reg; es una marca de moda y estilo de vida que pertenece a <b>{co}</b>, sociedad registrada en Nuevo México (EE. UU.), titular de la marca registrada en EE. UU. (n.º 8.505.796). Antes se vendía con el nombre Dazshopping; hoy su única tienda oficial es dazmond.com.</p>
<p>Nosotros creamos los diseños; las piezas se <b>imprimen y confeccionan bajo pedido</b> en los talleres de nuestros socios de producción Printful, Printify e InterestPrint (EE. UU., Europa y Asia), y cada pedido se envía directamente desde el taller que lo fabrica. Confección: 2 a 7 días laborables. Entrega con seguimiento: normalmente 5 a 15 días laborables. El envío es gratis y ya está incluido: el total que ves en la ficha es el total que pagas.</p>
<p>El pago lo procesa Stripe; en la página de pago (y normalmente en tu extracto) aparece el nombre <b>Community16</b>, la empresa de DAZMOND &amp; Co. Dirección postal: {addr} (no es tienda ni dirección de devoluciones). Correo: {m}. Teléfono: {tel}.</p>"""),
        "policies": ("Store Policies · Políticas de la tienda", f"""
<ul>
<li><a href="shipping/">Shipping Policy · Envíos</a></li>
<li><a href="returns/">Return &amp; Refund Policy · Devoluciones</a></li>
<li><a href="privacy/">Privacy Policy · Privacidad</a></li>
<li><a href="terms/">Terms of Service · Condiciones</a></li>
<li><a href="cookies/">Cookie Policy · Cookies</a></li>
<li><a href="../contact/">Contact · Contacto</a></li>
<li><a href="../about/">About Us · Quiénes somos</a></li>
</ul>
<p>{co} · {addr} · {m} · {tel}</p>"""),
        "contact": ("Contact &amp; About Us · Contacto", f"""
<h2>About DAZMOND &amp; Co.</h2>
<p>DAZMOND &amp; Co. is a fashion and lifestyle brand of {co} (New Mexico, USA). Our designs are printed and made to order by our production partners and shipped with tracking. <a href="../about/">How your order is made</a>.</p>
<h2>Contact us</h2>
<p><b>Email:</b> {m} — we answer within 24 to 48 hours, Monday to Friday.</p>
<p><b>Phone:</b> {tel} — Monday to Friday, 9:00 to 17:00 (Mountain Time).</p>
<p><b>Company:</b> {co}</p>
<p><b>Business address:</b> {addr} (mailing address; no walk-in store)</p>
<p><b>Payments:</b> processed by Stripe under the merchant name Community16.</p>
<p><b>Trademark:</b> DAZMOND &amp; Co.&reg; is a registered trademark of {co} in the United States (U.S. Reg. No. 8,505,796).</p>
<h2>Contacto</h2>
<p>Escríbenos a {m} o llama al {tel}; respondemos en 24 a 48 horas, de lunes a viernes. Empresa: {co}. Dirección: {addr}.</p>"""),
    }
    for path, (title, body) in pages.items():
        up = "../" * (path.count("/") + 1)
        nav = (f'<a href="{up}policies/shipping/">Shipping</a> · <a href="{up}policies/returns/">Returns</a> · '
               f'<a href="{up}policies/privacy/">Privacy</a> · <a href="{up}policies/terms/">Terms</a> · <a href="{up}policies/cookies/">Cookies</a> · <a href="{up}contact/">Contact</a> · <a href="{up}about/">About</a>')
        page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} — DAZMOND &amp; Co.</title>
<link rel="canonical" href="{site}/{path}/">
<meta name="theme-color" content="#000000">
<link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@300;400&family=Inter:wght@300;400;500&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{up}assets/style.css">
<link rel="icon" href="/favicon.ico" sizes="48x48">
<link rel="icon" type="image/png" sizes="192x192" href="/assets/brand/icon-192.png">
<link rel="apple-touch-icon" href="/assets/brand/apple-touch-icon.png">

</head>
<body>
<header class="header" style="justify-content:center"><a href="{up}" class="logo">Dazmond <span>&amp;</span> Co.</a></header>
<main><section class="section"><div class="editorial legal">
<h1 style="font-size:clamp(30px,6vw,50px);font-weight:300;margin-bottom:26px;text-align:center">{title}</h1>
{body}
</div></section></main>
<footer class="footer"><div class="footer-logo">Dazmond <span>&amp;</span> Co.</div>
<p class="muted" style="text-align:center">{nav}</p>
<p class="copyright">© {NOW.year} DAZMOND &amp; Co.&reg; · {co} · {addr} · {mail} · {phone}</p></footer>
</body>
</html>
"""
        d = os.path.join(ROOT, path)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as f:
            f.write(page)
    return [f"{site}/{p}/" for p in pages]


def check_feed(xml, lang):
    """Revisión del catálogo que leen Google, Pinterest, Bing y Meta: avisa por Telegram si algo
    haría que lo rechacen (ids repetidos, sin categoría, sin foto, precio vacío o fotos repetidas)."""
    import re as _re
    items = _re.findall(r"<item>(.*?)</item>", xml, _re.S)
    ids = _re.findall(r"<g:id>(.*?)</g:id>", xml)
    problems = []
    dup = len(ids) - len(set(ids))
    if dup:
        problems.append(f"{dup} ids repetidos")
    nocat = sum(1 for it in items if "<g:google_product_category>" not in it)
    if nocat:
        problems.append(f"{nocat} sin categoría de Google")
    noimg = sum(1 for it in items if not _re.search(r"<g:image_link>https?://", it))
    if noimg:
        problems.append(f"{noimg} sin foto")
    noprice = sum(1 for it in items if not _re.search(r"<g:price>\d", it))
    if noprice:
        problems.append(f"{noprice} sin precio")
    def _fotos(it):  # solo las direcciones de las fotos (no las etiquetas de cierre)
        return _re.findall(r"<g:(?:additional_)?image_link>(.+?)</g:(?:additional_)?image_link>", it)
    dimg = sum(1 for it in items if len(set(_fotos(it))) < len(_fotos(it)))
    if dimg:
        problems.append(f"{dimg} productos con la misma foto repetida")
    print(f"[escaparates] catálogo {lang}: {len(items)} artículos · " + ("; ".join(problems) if problems else "sin problemas"))
    if problems:
        try:
            from dz_common import notify
            notify(f"⚠️ Catálogo de productos para Google y Pinterest ({'inglés' if lang == 'en' else 'español'}): " + "; ".join(problems) + ". Google puede rechazar esos productos hasta que se corrijan.")
        except Exception:
            pass


# ------------------------------------------------------------ páginas de búsqueda por sección (EN /shop/, ES /tienda/)
LANDING_MIN = 5


def slugify(s, y="and"):
    import unicodedata
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower().replace("&", f" {y} ").replace("'", "")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def landing_sections(catalog):
    """Una entrada por sección del menú, con título pensado para lo que se busca en EE. UU."""
    out = []
    for m in catalog.get("menus", []):
        if m.get("direct"):
            out.append({"key": m["direct"], "en": m["en"], "es": m["es"],
                        "item_en": m["en"], "item_es": m["es"], "hash": f"#/c/{m['direct']}"})
            continue
        for g in m.get("groups", []):
            gen = "hombre" if g["id"].endswith("hombre") else "mujer" if g["id"].endswith("mujer") else ""
            for it in g.get("items", []):
                en, es = it["en"], it["es"]
                if gen == "hombre" and not en.startswith("Men's"):
                    en = f"Men's {en}"
                if gen == "mujer" and not en.startswith("Women's"):
                    en = f"Women's {en}"
                if gen and not re.search(r"hombre|mujer", es, re.I):
                    es = f"{es} de {gen}"
                out.append({"key": f"{g['id']}/{it['id']}", "en": en, "es": es, "item_en": it["en"], "item_es": it["es"],
                            "hash": f"#/c/{g['id']}/{it['id']}"})
    for s in out:
        s["es"] = s["es"].replace(" & ", " y ")
        s["slug_en"], s["slug_es"] = slugify(s["en"]), slugify(s["es"], "y")
    return out


def landing_products(sec, show):
    key = sec["key"]
    mine = [p for p in show if any(c == key or c.startswith(key + "/") for c in p.get("categories", []))]
    mine.sort(key=lambda p: (p.get("rank") or 10 ** 6, p["id"]))
    seen, out = set(), []
    for p in mine:  # un diseño en varios colores sale una sola vez, como en la tienda
        k = p.get("cg") or p["id"]
        if k not in seen:
            seen.add(k)
            out.append(p)
    return out


LANDING_TXT = {
    "en": {"made": "Made to order for you", "ship": "Free tracked shipping · No minimum", "usd": "Prices in US dollars",
           "intro": "Original DAZMOND & Co. designs, printed and made to order once you buy, so every piece is new and made for you.",
           "info": "Production takes 2 to 7 business days; tracked delivery usually takes 5 to 15 business days. Free shipping on every order.",
           "all": "See the full collection", "other": "Other collections", "pieces": "designs", "lang": "Español",
           "ship_l": "Shipping", "ret_l": "Returns", "contact": "Contact", "hub": "Shop by collection", "from": "from"},
    "es": {"made": "Hecho por encargo para ti", "ship": "Envío gratis con seguimiento · Sin mínimos", "usd": "Precios en dólares (USD)",
           "intro": "Diseños originales de DAZMOND & Co., impresos y confeccionados por encargo cuando compras: cada pieza es nueva y hecha para ti.",
           "info": "La confección tarda de 2 a 7 días laborables y la entrega con seguimiento suele tardar de 5 a 15 días laborables. Envío gratis en todos los pedidos.",
           "all": "Ver toda la colección", "other": "Otras colecciones", "pieces": "diseños", "lang": "English",
           "ship_l": "Envíos", "ret_l": "Devoluciones", "contact": "Contacto", "hub": "Comprar por colección", "from": "desde"},
}


def landing_shell(lang, title, desc, canon, alt, body, ld):
    other = "es" if lang == "en" else "en"
    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc[:158])}">
<link rel="canonical" href="{canon}">
<link rel="alternate" hreflang="{lang}" href="{canon}">
<link rel="alternate" hreflang="{other}" href="{alt}">
<link rel="alternate" hreflang="x-default" href="{canon if lang == 'en' else alt}">
<meta property="og:type" content="website">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc[:158])}">
<meta property="og:url" content="{canon}">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#000000">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@300;400&family=Inter:wght@300;400;500&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/assets/style.css">
<link rel="icon" href="/favicon.ico" sizes="48x48">
<link rel="icon" type="image/png" sizes="192x192" href="/assets/brand/icon-192.png">
<link rel="apple-touch-icon" href="/assets/brand/apple-touch-icon.png">
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
<style>.lp-head{{text-align:center;padding:48px 20px 28px}}.lp-head h1{{font-size:clamp(30px,6.5vw,58px);font-weight:300}}
.lp-trust{{display:flex;flex-wrap:wrap;justify-content:center;gap:10px 22px;margin:18px 0 6px;font-size:11px;letter-spacing:.2em;text-transform:uppercase;color:var(--gold)}}
.lp-text{{max-width:760px;margin:14px auto 0}}.lp-more{{text-align:center;padding:36px 20px}}.lp-links{{display:flex;flex-wrap:wrap;justify-content:center;gap:10px 18px;padding:10px 20px 40px}}
.lp-links a{{font-size:12px;letter-spacing:.12em;text-transform:uppercase;color:var(--pearl)}}.lp-lang{{position:absolute;right:16px;top:50%;transform:translateY(-50%);font-size:11px;letter-spacing:.2em;color:var(--pearl)}}
.lp-grid{{width:100%}}@media(min-width:760px){{.lp-grid{{grid-template-columns:repeat(4,1fr)}}}}</style>
</head>
<body>
<header class="header" style="justify-content:center;position:relative"><a href="/" class="logo">Dazmond <span>&amp;</span> Co.</a><a class="lp-lang" href="{alt}" hreflang="{other}">{LANDING_TXT[lang]['lang']}</a></header>
<main>{body}</main>
<footer class="footer"><div class="footer-logo">Dazmond <span>&amp;</span> Co.</div>
<div class="lp-links"><a href="/policies/shipping/">{LANDING_TXT[lang]['ship_l']}</a><a href="/policies/returns/">{LANDING_TXT[lang]['ret_l']}</a><a href="/contact/">{LANDING_TXT[lang]['contact']}</a><a href="{'/style-guide/' if lang == 'en' else '/guia-de-estilo/'}">{'Size &amp; Style Guide' if lang == 'en' else 'Guía de tallas y estilo'}</a></div>
<p class="copyright">© Community16 LLC · DAZMOND &amp; Co.</p>{pie_empresa(lang)}</footer>
</body>
</html>
"""


def landing_page(lang, sec, items, site, secs_ok):
    T = LANDING_TXT[lang]
    base_en, base_es = f"{site}/shop/{sec['slug_en']}/", f"{site}/tienda/{sec['slug_es']}/"
    canon, alt = (base_en, base_es) if lang == "en" else (base_es, base_en)
    name = sec[lang]
    low = min((p.get("offer") or {}).get("price_usd", p["price_usd"]) for p in items)
    if lang == "en":
        title = titulo_seo(f"{name} — Original Designs, Made to Order | DAZMOND & Co.", f"{name} — Made to Order | DAZMOND & Co.",
                           f"{name} | DAZMOND & Co.", f"{name} | DAZMOND")
        desc = f"{name} by DAZMOND & Co.: {len(items)} original designs, made to order. Free tracked shipping to the US, prices in USD from ${low:,.2f}."
    else:
        title = titulo_seo(f"{name} — Diseños originales por encargo | DAZMOND & Co.", f"{name} — Por encargo | DAZMOND & Co.",
                           f"{name} | DAZMOND & Co.", f"{name} | DAZMOND")
        desc = f"{name} de DAZMOND & Co.: {len(items)} diseños originales hechos por encargo. Envío gratis con seguimiento a EE. UU., precios en USD desde {low:,.2f} $."
    cards = []
    for p in items:
        nm = envio_veraz(p.get(f"name_{lang}") or p.get("name_en", ""))
        price = (p.get("offer") or {}).get("price_usd", p["price_usd"])
        img = absolute(site, p["display_images"][0])
        pr = f"${price:,.2f}" if lang == "en" else f"{price:,.2f} $"
        cards.append(f'<a class="card" href="/p/{esc(p["id"])}/"><div class="img"><img src="{esc(img)}" alt="{esc(nm)}" loading="lazy" decoding="async"></div>'
                     f'<div class="info"><div class="name">{esc(nm)}</div><div class="price">{pr}</div></div></a>')
    others = [s for s in secs_ok if s["key"] != sec["key"]]
    olinks = "".join(f'<a href="/{"shop" if lang == "en" else "tienda"}/{s["slug_" + lang]}/">{esc(s[lang])}</a>' for s in others)
    body = (f'<section class="lp-head"><p class="eyebrow">DAZMOND &amp; Co.</p><h1>{esc(name)}</h1>'
            f'<div class="lp-trust"><span>{T["made"]}</span><span>{T["ship"]}</span><span>{T["usd"]}</span></div>'
            f'<p class="muted lp-text">{T["intro"]} {len(items)} {T["pieces"]}.</p><p class="muted lp-text">{T["info"]}</p></section>'
            f'<section><div class="grid lp-grid">{"".join(cards)}</div></section>'
            f'<div class="lp-more"><a class="btn" href="/{sec["hash"]}">{T["all"]}</a></div>'
            f'<section class="lp-head" style="padding-top:10px"><p class="eyebrow">{T["other"]}</p></section><div class="lp-links">{olinks}</div>')
    ld = {"@context": "https://schema.org", "@type": "CollectionPage", "name": name, "url": canon, "inLanguage": lang,
          "mainEntity": {"@type": "ItemList", "numberOfItems": len(items), "itemListElement": [
              {"@type": "ListItem", "position": i + 1, "url": f"{site}/p/{p['id']}/"} for i, p in enumerate(items[:50])]}}
    return landing_shell(lang, title, desc, canon, alt, body, ld)


def landing_hub(lang, secs_ok, counts, site):
    T = LANDING_TXT[lang]
    canon, alt = (f"{site}/shop/", f"{site}/tienda/") if lang == "en" else (f"{site}/tienda/", f"{site}/shop/")
    folder = "shop" if lang == "en" else "tienda"
    links = "".join(f'<a href="/{folder}/{s["slug_" + lang]}/">{esc(s[lang])} · {counts[s["key"]]}</a>' for s in secs_ok)
    if lang == "en":
        title, desc = titulo_seo("Shop Original Clothing, Shoes & Decor by Collection | DAZMOND & Co.", "Shop Original Clothing, Shoes & Decor | DAZMOND & Co."), "Browse every DAZMOND & Co. collection: original designs made to order, free tracked shipping to the US, prices in USD."
    else:
        title, desc = titulo_seo("Ropa, calzado y decoración originales por colección | DAZMOND & Co.", "Ropa, calzado y decoración originales | DAZMOND & Co."), "Todas las colecciones de DAZMOND & Co.: diseños originales por encargo, envío gratis con seguimiento a EE. UU., precios en USD."
    body = (f'<section class="lp-head"><p class="eyebrow">DAZMOND &amp; Co.</p><h1>{T["hub"]}</h1>'
            f'<div class="lp-trust"><span>{T["made"]}</span><span>{T["ship"]}</span><span>{T["usd"]}</span></div></section><div class="lp-links">{links}</div>')
    ld = {"@context": "https://schema.org", "@type": "CollectionPage", "name": T["hub"], "url": canon, "inLanguage": lang}
    return landing_shell(lang, title, desc, canon, alt, body, ld)


def write_landings(catalog, show, site):
    """Escribe /shop/ (inglés) y /tienda/ (español) con las secciones que tienen al menos LANDING_MIN diseños en venta.
    Solo usa piezas reales a la venta; se regeneran enteras cada hora."""
    secs = landing_sections(catalog)
    data, counts = {}, {}
    for s in secs:
        items = landing_products(s, show)
        if len(items) >= LANDING_MIN:
            data[s["key"]], counts[s["key"]] = items, len(items)
    secs_ok = [s for s in secs if s["key"] in data]
    urls = []
    for lang, folder in (("en", "shop"), ("es", "tienda")):
        root = os.path.join(ROOT, folder)
        shutil.rmtree(root, ignore_errors=True)
        os.makedirs(root, exist_ok=True)
        with open(os.path.join(root, "index.html"), "w", encoding="utf-8") as f:
            f.write(landing_hub(lang, secs_ok, counts, site))
        urls.append(f"{site}/{folder}/")
        for s in secs_ok:
            d = os.path.join(root, s["slug_" + lang])
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as f:
                f.write(landing_page(lang, s, data[s["key"]], site, secs_ok))
            urls.append(f"{site}/{folder}/{s['slug_' + lang]}/")
    return urls


def excluidos_auditoria():
    """Productos que la auditoría externa (data/auditoria_externa.json → excluir_feed) deja fuera de los catálogos."""
    try:
        return set(load_json("auditoria_externa.json", {}).get("excluir_feed") or [])
    except Exception:
        return set()


def escribir_catalogos(show, site, cat_names, rate, excluir=None, avisar=False):
    """Escribe feeds/catalogo-es.xml y feeds/catalogo-en.xml (sin los productos excluidos por la auditoría)."""
    os.makedirs(os.path.join(ROOT, "feeds"), exist_ok=True)
    excluir = excluidos_auditoria() if excluir is None else set(excluir)
    for lang in ("es", "en"):
        xml = feed(lang, show, site, cat_names, rate, excluir=excluir)
        if avisar:
            check_feed(xml, lang)
        with open(os.path.join(ROOT, "feeds", f"catalogo-{lang}.xml"), "w", encoding="utf-8") as f:
            f.write(xml)
    return len(excluir)


def portada_estatica(site, landings):
    """La portada la pinta app.js; para Google y para quien llega sin JavaScript deja dentro de <main id="app">
    un bloque en inglés con lo que vende la tienda y enlaces a las colecciones reales (app.js lo sustituye al cargar)."""
    path = os.path.join(ROOT, "index.html")
    try:
        html = open(path, encoding="utf-8").read()
    except OSError:
        return
    def titulo(u):
        rel = u.replace(site, "").strip("/")
        try:
            t = re.search(r"<h1>([^<]+)</h1>", open(os.path.join(ROOT, rel, "index.html"), encoding="utf-8").read())
            return html_mod.unescape(t.group(1)) if t else None
        except OSError:
            return None
    grupos = [("New & featured", [u for u in landings if u.rstrip("/").endswith(("/new", "/editors-picks"))]),
              ("Shop by collection", [u for u in landings if "/shop/" in u]),
              ("Gift guides", [u for u in landings if "/gifts/" in u]),
              ("Collections by color & style", [u for u in landings if "/collections/" in u]),
              ("The DAZMOND Journal", [u for u in landings if "/journal/" in u and "/journal/es/" not in u])]
    partes = ['<section class="section" style="max-width:1100px;margin:0 auto;text-align:center">',
              '<p class="eyebrow">DAZMOND &amp; Co.</p><h1>American luxury fashion, made to order for you</h1>',
              '<p class="muted">Original designs for women and men, footwear and decor. Every piece is made to order. '
              'Free tracked shipping in the US, prices in USD and secure checkout. '
              '<a href="/?lang=es" hreflang="es">Ver en español</a></p>',
              '<p><a class="btn" href="/shop/">Start shopping</a> '
              '<a class="btn btn-ghost" href="#subscribe">Join the DAZMOND circle (free)</a></p>']
    for nombre, us in grupos:
        enlaces = [(u, titulo(u)) for u in us if u.rstrip("/").count("/") > 3 or nombre == "New & featured"]
        enlaces = [(u, t) for u, t in enlaces if t][:40]
        if enlaces:
            partes.append(f"<h2>{nombre}</h2><p>" + " · ".join(
                f'<a href="{esc(u.replace(site, ""))}">{esc(t)}</a>' for u, t in enlaces) + "</p>")
    if os.path.isfile(os.path.join(ROOT, "faq", "index.html")) and os.path.isfile(os.path.join(ROOT, "preguntas", "index.html")):
        partes.append('<p><a href="/faq/">Frequently asked questions</a> · <a href="/preguntas/" hreflang="es">Preguntas frecuentes</a></p>')
    if os.path.isfile(os.path.join(ROOT, "style-guide", "index.html")) and os.path.isfile(os.path.join(ROOT, "guia-de-estilo", "index.html")):
        partes.append('<p><a href="/style-guide/">The DAZMOND Size &amp; Style Guide (free)</a> · <a href="/guia-de-estilo/" hreflang="es">Guía de Tallas y Estilo (gratis)</a></p>')
    partes.append("</section>")
    bloque = "".join(partes)
    nuevo = re.sub(r'(<main id="app" tabindex="-1">).*?(</main>)', lambda m: m.group(1) + bloque + m.group(2), html, count=1, flags=re.S)
    nuevo = nuevo.replace('<html lang="es">', '<html lang="en">', 1)
    if nuevo != html:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(nuevo)


def main():
    cfg = load_json("config.json", {})
    site = "https://" + (cfg.get("domain") or "dazmond.com").replace("https://", "").strip("/")
    products = load_json("products.json", {"products": []}).get("products", [])
    cat_names = names(load_json("catalog.json", {"menus": []}))
    show = visible(products)
    ids = {p["id"] for p in show}
    for p in products:
        p["page"] = p["id"] in ids
    # copias con textos veraces para TODAS las páginas y catálogos (sin «Silk», «Made in USA», «Limited»…);
    # products.json no se toca: solo cambia lo que ve el cliente, Google y las redes
    show = [dict(p, **{k: envio_veraz(p[k]) for k in ("name_en", "name_es", "desc_en", "desc_es", "details_en", "details_es")
                       if isinstance(p.get(k), str)}) for p in show]
    from dz_common import save_json
    data = load_json("products.json", {})
    data["products"] = products
    save_json("products.json", data)
    idx = load_json("index.json", {"products": []})
    for x in idx.get("products", []):
        x["page"] = x.get("id") in ids
    save_json("index.json", idx)

    pages_dir = os.path.join(ROOT, "p")
    shutil.rmtree(pages_dir, ignore_errors=True)  # se regeneran todas: así no quedan páginas de piezas retiradas
    os.makedirs(pages_dir, exist_ok=True)
    with open(os.path.join(pages_dir, "index.html"), "w", encoding="utf-8") as f:
        f.write('<!DOCTYPE html><meta charset="utf-8"><meta http-equiv="refresh" content="0; url=../"><title>DAZMOND &amp; Co.</title>')
    for p in show:
        d = os.path.join(pages_dir, p["id"])
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as f:
            f.write(product_page(p, site, cat_names))

    rate = cfg.get("fx", {}).get("EUR", 0.92)
    fuera = escribir_catalogos(show, site, cat_names, rate, avisar=True)
    if fuera:
        print(f"[escaparates] {fuera} productos fuera de los catálogos externos por la auditoría (siguen en la web)")

    pol_urls = policy_pages(cfg, site)  # primero las políticas: las preguntas frecuentes se construyen con lo que dicen
    landings = write_landings(load_json("catalog.json", {"menus": []}), show, site)
    try:  # guías de regalo y temporadas (gifts/ y regalos/); si falla, no se paran las demás páginas
        from guias_regalo import write_guias
        landings = landings + write_guias(show, site)
    except Exception as e:
        print(f"[escaparates] guías de regalo no generadas: {type(e).__name__}")
    try:  # colecciones por color, estilo y ocasión (collections/ y colecciones/); si falla, no se paran las demás páginas
        from colecciones import write_colecciones
        landings = landings + write_colecciones(show, site)
    except Exception as e:
        print(f"[escaparates] colecciones no generadas: {type(e).__name__}")
    try:  # novedades (new/ y novedades/): las piezas más recientes por fecha real de alta; si falla, no se paran las demás páginas
        from novedades import write_novedades
        landings = landings + write_novedades(show, site)
    except Exception as e:
        print(f"[escaparates] novedades no generadas: {type(e).__name__}")
    try:  # selección de la casa (editors-picks/ y seleccion/): mejores fotos, variadas por sección; si falla, no se paran las demás páginas
        from selecciones import write_selecciones
        landings = landings + write_selecciones(show, site)
    except Exception as e:
        print(f"[escaparates] selección de la casa no generada: {type(e).__name__}")
    try:  # aviso honesto de plazos de fiestas (data/plazos.json, lo pinta app.js); fuera de temporada queda desactivado
        from plazos_fiestas import write_plazos
        write_plazos()
    except Exception as e:
        print(f"[escaparates] plazos de fiestas no calculados: {type(e).__name__}")
    try:  # THE DAZMOND JOURNAL (journal/ y journal/es/): solo artículos ya publicados; si falla, no se paran las demás páginas
        from journal import write_journal
        landings = landings + write_journal(show, site)
    except Exception as e:
        print(f"[escaparates] journal no generado: {type(e).__name__}")
    try:  # preguntas frecuentes (faq/ y preguntas/) con datos FAQPage, hechas con las políticas reales; si falla, no se paran las demás páginas
        from preguntas import write_preguntas
        landings = landings + write_preguntas(show, site)
    except Exception as e:
        print(f"[escaparates] preguntas frecuentes no generadas: {type(e).__name__}")
    try:  # guía gratuita de tallas y estilo (style-guide/ y guia-de-estilo/); si falla, no se paran las demás páginas
        from guia_estilo import write_guia_estilo
        landings = landings + write_guia_estilo(show, site)
    except Exception as e:
        print(f"[escaparates] guía de estilo no generada: {type(e).__name__}: {e}")
    try:
        portada_estatica(site, landings)
    except Exception as e:
        print(f"[escaparates] portada estática en la próxima vuelta: {e}")
    try:  # bloque «Más de esta colección» en cada ficha (enlaces a /shop/, /collections/ y /gifts/ ya escritos); si falla, las fichas quedan igual
        from enlazado_interno import inyectar
        con, total, _enl = inyectar(show, site)
        print(f"[escaparates] enlazado interno: {con}/{total} fichas con enlaces a colecciones")
    except Exception as e:
        print(f"[escaparates] enlazado interno no añadido: {type(e).__name__}: {e}")
    try:  # migas de pan (BreadcrumbList) en fichas y páginas de búsqueda, con las migas visibles en las fichas
        from migas import inyectar as migas_inyectar
        m_fichas, m_paginas = migas_inyectar(show, site)
        print(f"[escaparates] migas: {m_fichas} fichas y {m_paginas} páginas con BreadcrumbList")
    except Exception as e:
        print(f"[escaparates] migas no añadidas: {type(e).__name__}: {e}")
    try:  # imagen para compartir (og:image) en secciones, colecciones y guías: usa solo las imágenes ya creadas en compartir/
        from imagenes_compartir import inyectar as og_inyectar
        print(f"[escaparates] og:image: {og_inyectar(show, site)} páginas con imagen para compartir")
    except Exception as e:
        print(f"[escaparates] imágenes para compartir no enlazadas: {type(e).__name__}: {e}")
    try:  # canales RSS de Pinterest por sección y colección (feeds/rss/*.xml y rss/LEEME.md)
        from rss_pinterest import escribir as rss_escribir
        print(f"[escaparates] rss para Pinterest: {rss_escribir(show, site)} canales")
    except Exception as e:
        print(f"[escaparates] rss para Pinterest no generado: {type(e).__name__}: {e}")
    urls = [f"{site}/"] + pol_urls + landings + [f"{site}/p/{p['id']}/" for p in show]
    with open(os.path.join(ROOT, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                + "\n".join(f"<url><loc>{u}</loc><lastmod>{TODAY}</lastmod></url>" for u in urls) + "\n</urlset>\n")
    with open(os.path.join(ROOT, "robots.txt"), "w", encoding="utf-8") as f:
        f.write(f"User-agent: *\nAllow: /\nDisallow: /scripts/\nDisallow: /data/suppliers/\nSitemap: {site}/sitemap.xml\n"
                f"Sitemap: {site}/sitemap-imagenes.xml\n"
                + (f"Sitemap: {site}/sitemap-equipo.xml\n" if os.path.exists(os.path.join(ROOT, "sitemap-equipo.xml")) else ""))
    print(f"[escaparates] {len(landings)} páginas de búsqueda, {len(show)} páginas de producto y 2 catálogos listos ({site}/feeds/catalogo-es.xml)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
