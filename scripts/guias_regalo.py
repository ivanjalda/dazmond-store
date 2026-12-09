#!/usr/bin/env python3
"""
DAZMOND & Co. — Motor de guías de regalo y temporadas (solo Python estándar).

Cada día (dentro del motor de escaparates, que sale cada hora) genera páginas de búsqueda para lo que la gente
busca en EE. UU. según el calendario comercial:
    inglés  /gifts/<slug>/      español  /regalos/<slug>/
Solo se activan las temporadas vigentes o próximas (6 semanas antes de la fecha) y se retiran las pasadas:
las carpetas se regeneran enteras, así lo que ya pasó desaparece solo.
Usa SOLO piezas reales a la venta (mismo filtro que feeds_and_pages.py), con su precio real en USD
(el de oferta si hay campaña), ordenadas por rank. No inventa nada: si una guía tiene menos de GUIA_MIN piezas, no se publica.
Honestidad de entrega: confección 2-7 días laborables + entrega 5-15; la página dice con claridad si llega a tiempo.
Guarda data/guias_regalo.json con las guías activas, sus piezas y la fecha.
Para pruebas: variable de entorno GUIAS_FECHA=AAAA-MM-DD simula otro día.
"""

import json
import os
import re
import shutil
import sys
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import ROOT, TODAY, load_json, save_json  # noqa: E402

ANTES_DIAS = 42          # 6 semanas antes se activa la temporada
GUIA_MIN = 5             # mínimo de piezas reales para publicar una guía
GUIA_MAX = 60            # máximo de piezas que muestra cada guía
LUJO_DESDE = 75.0        # «lujo» = piezas de 75 $ o más (precio real; el texto de la página lo dice)
CONFECCION = (2, 7)      # días laborables (igual que feeds_and_pages.py)
ENTREGA = (5, 15)
MIN_LAB = CONFECCION[0] + ENTREGA[0]   # 7: lo más rápido posible
MAX_LAB = CONFECCION[1] + ENTREGA[1]   # 22: lo más lento


# ------------------------------------------------------------ calendario comercial (EE. UU.)
def hoy():
    f = os.environ.get("GUIAS_FECHA") or TODAY
    return datetime.strptime(f, "%Y-%m-%d").date()


def nth_weekday(year, month, weekday, n):
    """n-ésimo día de la semana (0=lunes) del mes."""
    d = date(year, month, 1)
    d += timedelta(days=(weekday - d.weekday()) % 7 + 7 * (n - 1))
    return d


# fecha de cada fiesta en un año; dated=True: fiesta de regalo con fecha límite de entrega
SEASONS = {
    "christmas":   {"en": "Christmas", "es": "Navidad", "es_de": "de Navidad", "dated": True, "fecha": lambda y: date(y, 12, 25),
                    "name_en": "Christmas Day", "name_es": "Navidad"},
    "valentine":   {"en": "Valentine's Day", "es": "San Valentín", "es_de": "de San Valentín", "dated": True, "fecha": lambda y: date(y, 2, 14),
                    "name_en": "Valentine's Day", "name_es": "San Valentín"},
    "mothers-day": {"en": "Mother's Day", "es": "Día de la Madre", "es_de": "del Día de la Madre", "dated": True, "fecha": lambda y: nth_weekday(y, 5, 6, 2),
                    "name_en": "Mother's Day", "name_es": "el Día de la Madre"},
    "fathers-day": {"en": "Father's Day", "es": "Día del Padre", "es_de": "del Día del Padre", "dated": True, "fecha": lambda y: nth_weekday(y, 6, 6, 3),
                    "name_en": "Father's Day", "name_es": "el Día del Padre"},
    "graduation":  {"en": "Graduation", "es": "Graduación", "es_de": "de Graduación", "dated": True, "fecha": lambda y: date(y, 5, 31),
                    "name_en": "graduation season", "name_es": "la temporada de graduaciones"},
    "summer":      {"en": "Summer", "es": "Verano", "es_de": "de verano", "dated": False, "fecha": lambda y: date(y, 6, 21)},
    "black-friday": {"en": "Black Friday", "es": "Black Friday", "es_de": "de Black Friday", "dated": False, "fecha": lambda y: nth_weekday(y, 11, 3, 4) + timedelta(days=1)},
    "back-to-school": {"en": "Back to School", "es": "Regreso a clases", "es_de": "de regreso a clases", "dated": False, "fecha": lambda y: date(y, 8, 15)},
}


def temporadas_activas(d):
    """[(clave, fecha de la fiesta)] vigentes o a 6 semanas o menos. La fiesta cuenta hasta su propio día."""
    out = []
    for k, s in SEASONS.items():
        for y in (d.year, d.year + 1):
            f = s["fecha"](y)
            if timedelta(0) <= f - d <= timedelta(days=ANTES_DIAS):
                out.append((k, f))
                break
    return out


def dias_laborables(desde, hasta):
    """Días laborables (lunes a viernes) entre hoy (sin contar) y la fecha (incluida)."""
    n, d = 0, desde
    while d < hasta:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n += 1
    return n


def restar_laborables(f, n):
    d = f
    while n > 0:
        d -= timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


# ------------------------------------------------------------ guías: qué piezas entran
HOMBRE, MUJER = ("hombre", "calzado-hombre"), ("mujer", "calzado-mujer")


def precio(p):
    return (p.get("offer") or {}).get("price_usd", p["price_usd"])


def audiencia(p):
    """him / her / home según la sección de la tienda (no se adivina nada más)."""
    cats = [c.split("/")[0] for c in p.get("categories", [])]
    if any(c in HOMBRE for c in cats):
        return "him"
    if any(c in MUJER for c in cats):
        return "her"
    if "decor" in cats:
        return "home"
    return ""


def en_cats(p, patron):
    return any(re.search(patron, c) for c in p.get("categories", []))


def G(key, en, es, aud=None, hasta=None, desde=None, cats=None, oferta=False):
    return {"key": key, "en": en, "es": es, "aud": aud, "hasta": hasta, "desde": desde, "cats": cats, "oferta": oferta}


def _eur(n):
    return f"{n:g}"


def g_precio(aud, hasta):
    w_en, w_es = {"him": ("him", "él"), "her": ("her", "ella")}[aud]
    return G(f"{aud}-{hasta}", f"Gifts for {w_en} under ${hasta}", f"Regalos para {w_es} de menos de {hasta} $", aud=aud, hasta=hasta)


def g_lujo(aud):
    w_en, w_es = {"him": ("men", "hombre"), "her": ("women", "mujer")}[aud]
    return G(f"luxury-{aud}", f"Luxury gifts for {w_en}", f"Regalos de lujo para {w_es}", aud=aud, desde=LUJO_DESDE)


COZY = r"albornoz-pijama|batas-pijamas|pantuflas|gorro-bufanda|gorros-bufandas"
GUIAS_TEMPORADA = {
    "christmas": [g_precio("him", 50), g_precio("her", 50), g_precio("him", 100), g_precio("her", 100), g_lujo("him"), g_lujo("her"),
                  G("home-decor", "Home decor gifts", "Regalos de decoración para el hogar", aud="home"),
                  G("cozy", "Cozy gifts: pajamas, robes, slippers & scarves", "Regalos acogedores: pijamas, batas, pantuflas y bufandas", cats=COZY)],
    "valentine": [g_precio("her", 50), g_precio("her", 100), g_precio("him", 50), g_precio("him", 100), g_lujo("her"),
                  G("lingerie", "Lingerie & bodysuits for her", "Lencería y bodies para ella", cats=r"^mujer/(ropa-interior|bodies)$")],
    "mothers-day": [g_precio("her", 50), g_precio("her", 100), g_lujo("her"),
                    G("home-decor", "Home decor gifts", "Regalos de decoración para el hogar", aud="home"),
                    G("cozy", "Cozy gifts: robes, slippers & scarves", "Regalos acogedores: batas, pantuflas y bufandas", cats=COZY)],
    "fathers-day": [g_precio("him", 50), g_precio("him", 100), g_lujo("him"),
                    G("polos-shirts", "Polos & shirts for him", "Polos y camisas para él", cats=r"^hombre/(polos|camisas)$")],
    "graduation": [g_precio("him", 50), g_precio("her", 50), g_precio("him", 100), g_precio("her", 100)],
    "summer": [G("swimwear-women", "Women's swimwear", "Trajes de baño de mujer", cats=r"^mujer/trajes-bano$"),
               G("swimwear-men", "Men's swim trunks", "Bañadores de hombre", cats=r"^hombre/banador$"),
               G("shorts", "Shorts for summer", "Pantalones cortos para el verano", cats=r"/pantalones-cortos$"),
               G("sandals", "Sandals & slides", "Sandalias y chanclas", cats=r"^calzado-(hombre|mujer)/sandalias")],
    "black-friday": [G("deals", "Black Friday deals", "Ofertas de Black Friday", oferta=True),
                     G("deals-him", "Black Friday deals for him", "Ofertas de Black Friday para él", aud="him", oferta=True),
                     G("deals-her", "Black Friday deals for her", "Ofertas de Black Friday para ella", aud="her", oferta=True),
                     G("deals-under-50", "Black Friday deals under $50", "Ofertas de Black Friday de menos de 50 $", hasta=50, oferta=True)],
    "back-to-school": [G("hoodies", "Hoodies & sweatshirts", "Sudaderas", cats=r"chandal-sudaderas|chaqueta-sudadera-sueter"),
                       G("tees", "T-shirts & tops", "Camisetas y tops", cats=r"/(camiseta|camisetas-blusas-tops)$"),
                       G("sneakers", "Sneakers", "Zapatillas", cats=r"^calzado-(hombre|mujer)/zapatillas"),
                       G("bags", "Bags & wallets", "Bolsos y carteras", cats=r"/bolsos-carteras$")],
}


def piezas_guia(g, show):
    """Piezas reales a la venta de la guía, ordenadas por rank; un diseño en varios colores sale una vez."""
    mine = []
    for p in show:
        if g["aud"] and audiencia(p) != g["aud"]:
            continue
        if g["cats"] and not en_cats(p, g["cats"]):
            continue
        if g["oferta"] and not p.get("offer"):
            continue
        pr = precio(p)
        if g["hasta"] is not None and pr > g["hasta"]:
            continue
        if g["desde"] is not None and pr < g["desde"]:
            continue
        mine.append(p)
    mine.sort(key=lambda p: (p.get("rank") or 10 ** 6, p["id"]))
    seen, out = set(), []
    for p in mine:
        k = p.get("cg") or p["id"]
        if k not in seen:
            seen.add(k)
            out.append(p)
    return out[:GUIA_MAX]


def tarjeta_regalo(show):
    """Tarjeta de regalo real de la tienda (si no existe, devuelve None y la página no la menciona)."""
    for p in show:
        if re.search(r"gift\s*card|tarjeta\s+(de\s+)?regalo", f"{p.get('name_en', '')} {p.get('name_es', '')}", re.I):
            return p
    return None


# ------------------------------------------------------------ textos
GT = {
    "en": {"season": "Season", "list": "Gift guides", "hub_h": "Gift guides", "all": "Browse the full shop", "other": "More gift guides",
           "from": "Prices from", "to": "to", "luxury": "Here, luxury means pieces priced at ${n:g} or more.",
           "under": "Every piece is ${n:g} or less at today's price.", "deals": "Every piece here is on sale right now at its campaign price.",
           "ship_h": "Delivery and timing", "card": "Need something faster? Our gift card"},
    "es": {"season": "Temporada", "list": "Guías de regalo", "hub_h": "Guías de regalo", "all": "Ver toda la tienda", "other": "Más guías de regalo",
           "from": "Precios desde", "to": "hasta", "luxury": "Aquí, lujo significa piezas de {n:g} $ o más.",
           "under": "Todas las piezas cuestan {n:g} $ o menos al precio de hoy.", "deals": "Todas las piezas están ahora en oferta, a su precio de campaña.",
           "ship_h": "Entrega y plazos", "card": "¿Necesitas algo más rápido? Nuestra tarjeta de regalo"},
}


def fmt(lang, d):
    meses_es = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
    if lang == "en":
        return f"{d.strftime('%B')} {d.day}, {d.year}"
    return f"{d.day} de {meses_es[d.month - 1]} de {d.year}"


def aviso_entrega(lang, skey, f, hoy_, tarjeta):
    """Texto honesto sobre si llega a tiempo. Devuelve (estado, html)."""
    s = SEASONS[skey]
    if not s["dated"]:
        if lang == "en":
            return "info", (f"Production takes {CONFECCION[0]} to {CONFECCION[1]} business days and tracked delivery usually takes {ENTREGA[0]} to {ENTREGA[1]} business days, "
                            f"so plan for {MIN_LAB} to {MAX_LAB} business days from order to delivery. Delivery dates are estimates, not guarantees.")
        return "info", (f"La confección tarda de {CONFECCION[0]} a {CONFECCION[1]} días laborables y la entrega con seguimiento suele tardar de {ENTREGA[0]} a {ENTREGA[1]} días laborables, "
                        f"así que cuenta con {MIN_LAB} a {MAX_LAB} días laborables desde el pedido hasta la entrega. Las fechas de entrega son estimaciones, no garantías.")
    n = dias_laborables(hoy_, f)
    limite = restar_laborables(f, MAX_LAB)
    if lang == "en":
        base = (f"Every piece is made to order: production takes {CONFECCION[0]} to {CONFECCION[1]} business days, then tracked delivery takes {ENTREGA[0]} to {ENTREGA[1]} business days "
                f"({MIN_LAB} to {MAX_LAB} in total). {s['name_en'][0].upper() + s['name_en'][1:]} is on {fmt('en', f)}, {n} business days from today.")
        if n >= MAX_LAB:
            est, x = "ok", f" An order placed today should arrive in time even on the slower end of our estimate; to be safe, order by {fmt('en', limite)}. Delivery dates are estimates, not guarantees."
        elif n >= MIN_LAB:
            est, x = "justo", (f" An order placed today could arrive before {s['name_en']} only if production and delivery are on the faster side, so we cannot promise it. "
                               f"If the date matters, consider giving a note or photo of the gift on the day and the piece when it arrives.")
        else:
            est, x = "tarde", f" An order placed today will not arrive before {s['name_en']}; it would make a lovely belated gift."
        if est != "ok" and tarjeta:
            x += f' <a href="/p/{esc(tarjeta["id"])}/">{GT["en"]["card"]}</a> is a last-minute option.'
        return est, base + x
    base = (f"Cada pieza se hace por encargo: la confección tarda de {CONFECCION[0]} a {CONFECCION[1]} días laborables y después la entrega con seguimiento tarda de {ENTREGA[0]} a {ENTREGA[1]} días laborables "
            f"({MIN_LAB} a {MAX_LAB} en total). {s['name_es'][0].upper() + s['name_es'][1:]} es el {fmt('es', f)}, a {n} días laborables de hoy.")
    if n >= MAX_LAB:
        est, x = "ok", f" Un pedido hecho hoy debería llegar a tiempo incluso con el plazo más lento de nuestra estimación; para ir seguro, pídelo antes del {fmt('es', limite)}. Las fechas de entrega son estimaciones, no garantías."
    elif n >= MIN_LAB:
        est, x = "justo", (f" Un pedido hecho hoy solo llegaría a tiempo para {s['name_es']} si la confección y la entrega van por el lado rápido, así que no lo podemos prometer. "
                           f"Si la fecha es importante, puedes regalar una nota o una foto de la pieza ese día y la pieza cuando llegue.")
    else:
        est, x = "tarde", f" Un pedido hecho hoy no llegará antes de {s['name_es']}; sería un bonito regalo con retraso."
    if est != "ok" and tarjeta:
        x += f' <a href="/p/{esc(tarjeta["id"])}/">{GT["es"]["card"]}</a> es una opción de última hora.'
    return est, base + x


def titulo_completo(lang, skey, g):
    """Título con la temporada cuando la guía no la nombra ya."""
    t, s = g[lang], SEASONS[skey][lang]
    if s.lower() in t.lower():
        return t
    if g["key"].startswith(("him-", "her-", "luxury-")) or g["key"] in ("home-decor", "cozy"):
        if lang == "en":
            return f"{s} {t[0].lower() + t[1:]}" if t.startswith(("Gifts", "Luxury", "Home")) else f"{s}: {t}"
        if g["key"].startswith(("him-", "her-", "luxury-")):  # «Regalos de Navidad para él de menos de 50 $»
            de = SEASONS[skey]["es_de"]
            return t.replace("Regalos de lujo ", f"Regalos de lujo {de} ", 1) if g["key"].startswith("luxury-") else t.replace("Regalos ", f"Regalos {de} ", 1)
        return f"{t} para {s}" if not s.startswith("Día") else f"{t} para el {s}"
    return f"{t} — {s}"


def slug_guia(lang, skey, g, fe):
    # fe = librería feeds_and_pages (slugify)
    t = titulo_completo(lang, skey, g).replace("para él", "para hombre").replace("para ella", "para mujer")  # «él» sin tilde chocaría con «el»
    return fe.slugify(t, "and" if lang == "en" else "y")


# ------------------------------------------------------------ páginas
def dinero(lang, v):
    return f"${v:,.2f}" if lang == "en" else f"{v:,.2f} $"


def pagina_guia(fe, lang, skey, f, g, items, site, todas, hoy_, tarjeta):
    T, L = GT[lang], fe.LANDING_TXT[lang]
    name = titulo_completo(lang, skey, g)
    folder, other_folder = ("gifts", "regalos") if lang == "en" else ("regalos", "gifts")
    canon = f"{site}/{folder}/{g['slug_' + lang]}/"
    alt = f"{site}/{other_folder}/{g['slug_' + ('es' if lang == 'en' else 'en')]}/"
    precios = [precio(p) for p in items]
    lo, hi = min(precios), max(precios)
    if lang == "en":
        title = fe.titulo_seo(f"{name} — Made to Order | DAZMOND & Co.", f"{name} | DAZMOND & Co.", f"{name} | DAZMOND")
        desc = f"{name} from DAZMOND & Co.: {len(items)} original designs made to order, priced in USD from ${lo:,.2f}. Free tracked shipping to the US."
    else:
        title = fe.titulo_seo(f"{name} — Por encargo | DAZMOND & Co.", f"{name} | DAZMOND & Co.", f"{name} | DAZMOND")
        desc = f"{name} de DAZMOND & Co.: {len(items)} diseños originales por encargo, precios en USD desde {lo:,.2f} $. Envío gratis con seguimiento a EE. UU."
    notas = []
    if g["desde"] is not None:
        notas.append(T["luxury"].format(n=g["desde"]))
    if g["hasta"] is not None:
        notas.append(T["under"].format(n=g["hasta"]))
    if g["oferta"]:
        notas.append(T["deals"])
    rango = f"{T['from']} {dinero(lang, lo)} {T['to']} {dinero(lang, hi)}." if hi > lo else f"{dinero(lang, lo)}."
    est, aviso = aviso_entrega(lang, skey, f, hoy_, tarjeta)
    cards = []
    for p in items:
        nm = p.get(f"name_{lang}") or p.get("name_en", "")
        img = fe.absolute(site, p["display_images"][0])
        cards.append(f'<a class="card" href="/p/{fe.esc(p["id"])}/"><div class="img"><img src="{fe.esc(img)}" alt="{fe.esc(nm)}" loading="lazy" decoding="async"></div>'
                     f'<div class="info"><div class="name">{fe.esc(nm)}</div><div class="price">{dinero(lang, precio(p))}</div></div></a>')
    olinks = "".join(f'<a href="/{folder}/{o["slug_" + lang]}/">{fe.esc(titulo_completo(lang, o["season"], o))}</a>'
                     for o in todas if not (o["season"] == skey and o["key"] == g["key"]))
    shop = "/shop/" if lang == "en" else "/tienda/"
    body = (f'<section class="lp-head"><p class="eyebrow">DAZMOND &amp; Co. · {fe.esc(SEASONS[skey][lang])}</p><h1>{fe.esc(name)}</h1>'
            f'<div class="lp-trust"><span>{L["made"]}</span><span>{L["ship"]}</span><span>{L["usd"]}</span></div>'
            f'<p class="muted lp-text">{L["intro"]} {len(items)} {L["pieces"]}. {rango}</p>'
            f'<p class="muted lp-text">{" ".join(notas)}</p>'
            f'<p class="muted lp-text"><strong>{T["ship_h"]}.</strong> {aviso}</p></section>'
            f'<section><div class="grid lp-grid">{"".join(cards)}</div></section>'
            f'<div class="lp-more"><a class="btn" href="{shop}">{T["all"]}</a></div>'
            f'<section class="lp-head" style="padding-top:10px"><p class="eyebrow">{T["other"]}</p></section><div class="lp-links">{olinks}</div>')
    ld = {"@context": "https://schema.org", "@type": "CollectionPage", "name": name, "url": canon, "inLanguage": lang,
          "mainEntity": {"@type": "ItemList", "numberOfItems": len(items), "itemListElement": [
              {"@type": "ListItem", "position": i + 1, "url": f"{site}/p/{p['id']}/"} for i, p in enumerate(items[:50])]}}
    return fe.landing_shell(lang, title, desc, canon, alt, body, ld)


def pagina_hub(fe, lang, todas, site):
    T, L = GT[lang], fe.LANDING_TXT[lang]
    folder = "gifts" if lang == "en" else "regalos"
    canon, alt = (f"{site}/gifts/", f"{site}/regalos/") if lang == "en" else (f"{site}/regalos/", f"{site}/gifts/")
    links = "".join(f'<a href="/{folder}/{o["slug_" + lang]}/">{fe.esc(titulo_completo(lang, o["season"], o))} · {o["piezas"]}</a>' for o in todas)
    if lang == "en":
        title = fe.titulo_seo("Gift Guides for Every Season | DAZMOND & Co.", "Gift Guides | DAZMOND & Co.")
        desc = "Gift guides from DAZMOND & Co.: original designs made to order, free tracked shipping to the US, prices in USD."
    else:
        title = fe.titulo_seo("Guías de regalo para cada temporada | DAZMOND & Co.", "Guías de regalo | DAZMOND & Co.")
        desc = "Guías de regalo de DAZMOND & Co.: diseños originales por encargo, envío gratis con seguimiento a EE. UU., precios en USD."
    body = (f'<section class="lp-head"><p class="eyebrow">DAZMOND &amp; Co.</p><h1>{T["hub_h"]}</h1>'
            f'<div class="lp-trust"><span>{L["made"]}</span><span>{L["ship"]}</span><span>{L["usd"]}</span></div></section>'
            f'<div class="lp-links">{links}</div><div class="lp-more"><a class="btn" href="{"/shop/" if lang == "en" else "/tienda/"}">{T["all"]}</a></div>')
    ld = {"@context": "https://schema.org", "@type": "CollectionPage", "name": T["hub_h"], "url": canon, "inLanguage": lang}
    return fe.landing_shell(lang, title, desc, canon, alt, body, ld)


def write_guias(show, site):
    """Escribe /gifts/ y /regalos/ con las guías de las temporadas activas y data/guias_regalo.json. Devuelve las URL para el mapa del sitio."""
    import feeds_and_pages as fe
    hoy_ = hoy()
    activas = temporadas_activas(hoy_)
    tarjeta = tarjeta_regalo(show)
    todas = []
    for skey, f in activas:
        for g in GUIAS_TEMPORADA.get(skey, []):
            items = piezas_guia(g, show)
            if len(items) < GUIA_MIN:
                continue
            o = dict(g, season=skey, fecha=f, items=items, piezas=len(items))
            o["slug_en"], o["slug_es"] = slug_guia("en", skey, g, fe), slug_guia("es", skey, g, fe)
            todas.append(o)
    urls = []
    for folder in ("gifts", "regalos"):
        shutil.rmtree(os.path.join(ROOT, folder), ignore_errors=True)  # lo que pasó se retira solo
    fechas = {k: f for k, f in activas}
    if todas:
        for lang, folder in (("en", "gifts"), ("es", "regalos")):
            root = os.path.join(ROOT, folder)
            os.makedirs(root, exist_ok=True)
            with open(os.path.join(root, "index.html"), "w", encoding="utf-8") as fh:
                fh.write(pagina_hub(fe, lang, todas, site))
            urls.append(f"{site}/{folder}/")
            for o in todas:
                d = os.path.join(root, o["slug_" + lang])
                os.makedirs(d, exist_ok=True)
                with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as fh:
                    fh.write(pagina_guia(fe, lang, o["season"], o["fecha"], o, o["items"], site, todas, hoy_, tarjeta))
                urls.append(f"{site}/{folder}/{o['slug_' + lang]}/")
    save_json("guias_regalo.json", {
        "fecha": hoy_.isoformat(),
        "temporadas": [{"clave": k, "fiesta": f.isoformat(), "dias_laborables": dias_laborables(hoy_, f)} for k, f in activas],
        "guias": [{"temporada": o["season"], "clave": o["key"], "url_en": f"/gifts/{o['slug_en']}/", "url_es": f"/regalos/{o['slug_es']}/",
                   "piezas": o["piezas"],
                   "ids": [p["id"] for p in o["items"]]} for o in todas],
        "tarjeta_regalo": bool(tarjeta)})
    return urls


def main():
    import feeds_and_pages as fe
    cfg = load_json("config.json", {})
    site = "https://" + (cfg.get("domain") or "dazmond.com").replace("https://", "").strip("/")
    show = fe.visible(load_json("products.json", {"products": []}).get("products", []))
    urls = write_guias(show, site)
    print(f"[guias_regalo] {len(urls)} páginas de guías de regalo ({hoy().isoformat()})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
