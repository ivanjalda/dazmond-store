#!/usr/bin/env python3
"""
DAZMOND & Co. — «The DAZMOND Size & Style Guide»: guía gratuita de tallas y estilo (solo Python estándar).

Páginas:  inglés /style-guide/   español /guia-de-estilo/   (se reescriben en cada vuelta de feeds_and_pages.py, cada hora)
Qué lleva (todo sale de datos reales de la tienda; si falta el dato, la sección no se pinta):
  1. Cómo medirte: los mismos textos que ya usa la ficha (assets/app.js, how_*), en inglés y en español.
  2. Qué talla elegir por tipo de prenda: la tabla real (cm y pulgadas, la de guias_tallas.py: size_chart.norm) de una
     pieza a la venta de cada tipo, con su nombre y enlace. Cada ficha sigue teniendo su propia tabla.
  3. Combinaciones: looks con piezas reales a la venta (el campo «look» que calcula el motor), con foto, precio y enlace.
  4. Cuidado de las prendas: hoy la tienda no tiene instrucciones de lavado reales, así que NO se pinta (si algún día
     un producto trae «care_en/care_es», entra aquí).
  Al final, un formulario gratuito de alta (el mismo de Brevo de cada idioma). No promete ningún descuento.
Guarda data/guia_estilo.json (qué secciones salieron y cuántas piezas), para que captacion.py y el equipo lo vean.
Uso:  python3 scripts/guia_estilo.py      (reescribe las dos páginas con data/products.json)
"""

import html
import json
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import ROOT, load_json, save_json  # noqa: E402

MIN_TABLAS = 3        # tipos de prenda con tabla real para pintar esa sección
MAX_LOOKS = 6
MIN_LOOK = 3          # piezas (ancla + acompañantes) para que un look se publique
CLAVES_MEDIDA = ["chest", "waist", "hip", "length", "foot", "shoulder", "sleeve", "inseam"]

# tipo de prenda -> (nombre en inglés, nombre en español, patrón de la categoría principal)
TIPOS = [
    ("men-tees", "Men's T-shirts", "Camisetas de hombre", r"^hombre/camiseta"),
    ("men-hoodies", "Men's hoodies & sweatshirts", "Sudaderas de hombre", r"^hombre/chandal-sudaderas"),
    ("men-shirts", "Men's shirts & polos", "Camisas y polos de hombre", r"^hombre/(camisas|polos)"),
    ("men-jackets", "Men's jackets & coats", "Chaquetas y abrigos de hombre", r"^hombre/abrigo-chaqueta-sueter"),
    ("men-shorts", "Men's shorts & swim trunks", "Pantalones cortos y bañadores de hombre", r"^hombre/(pantalones-cortos|banador)"),
    ("women-tops", "Women's tops & tees", "Camisetas y tops de mujer", r"^mujer/camisetas-blusas-tops"),
    ("women-dresses", "Women's dresses & jumpsuits", "Vestidos y monos de mujer", r"^mujer/vestidos-monos-petos"),
    ("women-pants", "Women's pants", "Pantalones de mujer", r"^mujer/pantalones$"),
    ("women-swim", "Women's swimwear", "Trajes de baño de mujer", r"^mujer/trajes-bano"),
    ("shoes", "Footwear", "Calzado", r"^calzado-"),
]


def log(m):
    print(f"[guía de estilo] {m}", flush=True)


# ------------------------------------------------------------ textos reales de la ficha (app.js)
def textos_medir():
    """how_* de assets/app.js: {'en': {'how_chest': ...}, 'es': {...}}. Vacío si el archivo cambió de forma."""
    try:
        js = open(os.path.join(ROOT, "assets", "app.js"), encoding="utf-8").read()
    except OSError:
        return {"en": {}, "es": {}}
    out = {"en": {}, "es": {}}
    for k in ["how_t", "how_tip"] + ["how_" + c for c in CLAVES_MEDIDA] + ["g_both", "g_body", "g_garment"]:
        hallados = re.findall(r"\b" + k + r": '((?:[^'\\]|\\.)*)'", js)
        if len(hallados) >= 2:  # el primero es el español, el segundo el inglés (orden de T en app.js)
            out["es"][k] = hallados[0].replace("\\'", "'")
            out["en"][k] = hallados[1].replace("\\'", "'")
    return out


# ------------------------------------------------------------ datos
def precio(p):
    return (p.get("offer") or {}).get("price_usd", p["price_usd"])


def dinero(lang, v):
    return f"${v:,.2f}" if lang == "en" else f"{v:,.2f} $"


def rango(a):
    if not a:
        return "—"
    return f"{a[0]:g}" if a[0] == a[1] else f"{a[0]:g}–{a[1]:g}"


def por_rank(ps):
    return sorted(ps, key=lambda p: (p.get("rank") or 10 ** 6, p["id"]))


def tabla_valida(p):
    """norm del producto si es una tabla completa y con medidas reconocidas; si no, None."""
    n = (p.get("size_chart") or {}).get("norm")
    if not isinstance(n, dict) or len(n.get("sizes") or []) < 3:
        return None
    cols = [c for c in n.get("cols") or [] if c.get("k") in CLAVES_MEDIDA and any(c.get("cm") or [])]
    if not cols:
        return None
    return dict(n, cols=cols)


def cuerpo(n):
    """Cuántas medidas del cuerpo (pecho, cintura, cadera, pie) trae la tabla: más es mejor para elegir talla."""
    return sum(1 for c in n["cols"] if c.get("k") in ("chest", "waist", "hip", "foot")) if n.get("body") else 0


def elegir_tablas(show):
    """Por tipo de prenda, la mejor pieza con tabla real (medidas del cuerpo primero; luego por rank)."""
    out = []
    for key, en, es, rx in TIPOS:
        mine = [p for p in por_rank(show) if p.get("categories") and re.search(rx, p["categories"][0]) and tabla_valida(p)]
        if not mine:
            continue
        mine.sort(key=lambda p: (-cuerpo(tabla_valida(p)), not tabla_valida(p).get("body")))  # estable: conserva el rank dentro de cada grupo
        p = mine[0]
        out.append({"key": key, "en": en, "es": es, "p": p, "norm": tabla_valida(p)})
    return out


def elegir_looks(show):
    """Looks con piezas reales a la venta: ancla + acompañantes del campo «look», todo visible; anclas de secciones distintas."""
    by = {p["id"]: p for p in show}
    looks, usadas = [], set()
    for a in por_rank(show):
        cat = (a.get("categories") or [""])[0]
        if cat in usadas or not a.get("look"):
            continue
        piezas, vistos = [a], {a.get("cg") or a["id"]}
        for i in a["look"]:
            q = by.get(i)
            if q and (q.get("cg") or q["id"]) not in vistos and q.get("display_images"):
                piezas.append(q)
                vistos.add(q.get("cg") or q["id"])
        if len(piezas) >= MIN_LOOK:
            looks.append(piezas[:5])
            usadas.add(cat)
        if len(looks) >= MAX_LOOKS:
            break
    return looks


def con_cuidado(show):
    """Piezas que traen instrucciones de cuidado reales (care_en / care_es). Hoy ninguna."""
    return [p for p in show if p.get("care_en") and p.get("care_es")]


# ------------------------------------------------------------ textos
TX = {
    "en": {
        "h1": "The DAZMOND Size & Style Guide", "eyebrow": "Free guide · DAZMOND & Co.",
        "intro": "How to measure yourself, how to choose your size and which pieces to wear together, all from the real pieces in our shop. Free, no sign-up needed.",
        "s_measure": "1. How to measure yourself", "s_size": "2. Choose your size by type of piece",
        "s_size_p": "Each piece has its own chart, so always check the size guide on the piece you want. These examples show how our charts look, in centimetres and inches.",
        "chart_from": "Chart from", "size": "Size", "made": "Every piece is made to order just for you, so we cannot accept returns for change of mind or wrong size. Measure first and check the chart on the product page before you order.",
        "s_looks": "3. Pieces that go well together", "s_looks_p": "Pairings chosen from the pieces on sale today, with their real prices. Click any piece to see its photos and size chart.",
        "built": "Built around", "s_care": "4. Care", "s_join": "Get early access, free",
        "join_p": "Join the DAZMOND Circle: be the first to see new pieces and private sales. Free; unsubscribe anytime.",
        "email": "Your email", "join": "Join", "thanks": "Thank you! You are on the list.", "shop": "Shop all pieces",
        "other": "Español", "title": "The DAZMOND Size & Style Guide (Free) | DAZMOND & Co.", "t2": "Size & Style Guide | DAZMOND & Co.",
        "desc": "Free guide: how to measure yourself, how to choose your size by type of piece (cm and inches) and pieces that go well together, from DAZMOND & Co.",
    },
    "es": {
        "h1": "La Guía de Tallas y Estilo de DAZMOND", "eyebrow": "Guía gratuita · DAZMOND & Co.",
        "intro": "Cómo medirte, cómo elegir tu talla y qué piezas combinar, todo con las piezas reales de nuestra tienda. Gratis y sin necesidad de registrarte.",
        "s_measure": "1. Cómo medirte", "s_size": "2. Elige tu talla según el tipo de prenda",
        "s_size_p": "Cada pieza tiene su propia tabla, así que mira siempre la guía de tallas de la pieza que quieres. Estos ejemplos muestran cómo son nuestras tablas, en centímetros y pulgadas.",
        "chart_from": "Tabla de", "size": "Talla", "made": "Cada pieza se hace por encargo, por eso no podemos aceptar devoluciones por cambio de opinión o talla equivocada. Mídete primero y revisa la tabla en la ficha antes de pedir.",
        "s_looks": "3. Piezas que combinan bien", "s_looks_p": "Combinaciones elegidas entre las piezas a la venta hoy, con sus precios reales. Pulsa cualquier pieza para ver sus fotos y su tabla de tallas.",
        "built": "Combinación con", "s_care": "4. Cuidado", "s_join": "Acceso anticipado, gratis",
        "join_p": "Únete al Círculo DAZMOND: sé la primera persona en ver las novedades y las ventas privadas. Es gratis y puedes darte de baja cuando quieras.",
        "email": "Tu correo", "join": "Unirme", "thanks": "¡Gracias! Ya estás en la lista.", "shop": "Ver todas las piezas",
        "other": "English", "title": "La Guía de Tallas y Estilo de DAZMOND (gratis) | DAZMOND & Co.", "t2": "Guía de Tallas y Estilo | DAZMOND & Co.",
        "desc": "Guía gratuita: cómo medirte, cómo elegir tu talla según el tipo de prenda (cm y pulgadas) y piezas que combinan bien, de DAZMOND & Co.",
    },
}

CSS = """<style>.sg{width:100%;box-sizing:border-box;padding:8px clamp(16px,4vw,56px) 40px}.sg h2{font-size:clamp(22px,3.4vw,34px);font-weight:300;margin:44px 0 10px}
.sg .sg-p{max-width:900px;color:var(--pearl)}.sg ol{max-width:900px;padding-left:22px;color:var(--ivory)}.sg ol li{margin:10px 0}
.sg h3{font-size:19px;margin:26px 0 6px}.sg .sg-wrap{overflow-x:auto;-webkit-overflow-scrolling:touch}
.sg table{border-collapse:collapse;width:100%;min-width:460px;font-size:13.5px}.sg th,.sg td{border:1px solid var(--line2);padding:9px 12px;text-align:center}
.sg th{color:var(--gold);font-weight:400;letter-spacing:.08em}.sg td:first-child{color:var(--gold)}.sg .sg-note{font-size:12px;color:var(--pearl);margin-top:6px}
.sg .sg-look{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:14px;margin:12px 0 8px}.sg .sg-join{margin:44px 0 0;padding:28px clamp(16px,3vw,40px);border:1px solid var(--line2);text-align:center}
.sg .sg-join form{display:flex;flex-wrap:wrap;gap:10px;justify-content:center;margin-top:14px}.sg .sg-join input[type=email]{flex:1 1 240px;max-width:380px;padding:14px;background:#000;border:1px solid var(--line2);color:var(--ivory)}
.sg .sg-msg{min-height:20px;margin-top:10px;color:var(--gold)}</style>"""


def _t(s):
    return html.escape(str(s or ""), quote=True)


def pagina(fe, lang, site, tablas, looks, T_med, cfg, care=()):
    T, M = TX[lang], T_med.get(lang, {})
    es = lang == "es"
    folder, otra = ("guia-de-estilo", "style-guide") if es else ("style-guide", "guia-de-estilo")
    canon, alt = f"{site}/{folder}/", f"{site}/{otra}/"
    titulo = fe.titulo_seo(T["title"], T["t2"])
    partes = [f'<section class="lp-head"><p class="eyebrow">{_t(T["eyebrow"])}</p><h1>{_t(T["h1"])}</h1>'
              f'<div class="lp-trust"><span>{fe.LANDING_TXT[lang]["made"]}</span><span>{fe.LANDING_TXT[lang]["ship"]}</span><span>{fe.LANDING_TXT[lang]["usd"]}</span></div>'
              f'<p class="muted lp-text">{_t(T["intro"])}</p></section><div class="sg">']
    # 1. cómo medirte
    pasos = [M["how_" + k] for k in CLAVES_MEDIDA if M.get("how_" + k)]
    if pasos:
        partes.append(f'<h2 id="measure">{_t(T["s_measure"])}</h2><ol>' + "".join(f"<li>{_t(s)}</li>" for s in pasos) + "</ol>")
        if M.get("how_tip"):
            partes.append(f'<p class="sg-p">{_t(M["how_tip"])}</p>')
    # 2. talla por tipo de prenda
    if len(tablas) >= MIN_TABLAS:
        partes.append(f'<h2 id="size">{_t(T["s_size"])}</h2><p class="sg-p">{_t(T["s_size_p"])}</p>')
        for g in tablas:
            n, p = g["norm"], g["p"]
            nm = p.get(f"name_{lang}") or p.get("name_en", "")
            cab = "".join(f'<th>{_t(c.get(lang) or c.get("en"))}</th>' for c in n["cols"])
            filas = "".join(
                f"<tr><td>{_t(s)}</td>" + "".join(
                    f'<td>{rango(c["cm"][i])} cm<br><small>{rango(c["in"][i])} in</small></td>' for c in n["cols"]) + "</tr>"
                for i, s in enumerate(n["sizes"]))
            nota = M.get("g_body") if cuerpo(n) else M.get("g_garment")
            partes.append(f'<h3>{_t(g[lang])}</h3><div class="sg-wrap"><table><thead><tr><th>{_t(T["size"])}</th>{cab}</tr></thead><tbody>{filas}</tbody></table></div>'
                          f'<p class="sg-note">{_t(T["chart_from"])} <a href="/p/{_t(p["id"])}/">{_t(nm)}</a>. {_t(nota or "")} {_t(M.get("g_both", ""))}</p>')
        partes.append(f'<p class="sg-p">{_t(T["made"])}</p>')
    # 3. combinaciones
    if looks:
        partes.append(f'<h2 id="looks">{_t(T["s_looks"])}</h2><p class="sg-p">{_t(T["s_looks_p"])}</p>')
        for piezas in looks:
            a = piezas[0]
            tarjetas = []
            for q in piezas:
                nm = q.get(f"name_{lang}") or q.get("name_en", "")
                img = fe.absolute(site, q["display_images"][0])
                tarjetas.append(f'<a class="card" href="/p/{_t(q["id"])}/"><div class="img"><img src="{_t(img)}" alt="{_t(nm)}" loading="lazy" decoding="async"></div>'
                                f'<div class="info"><div class="name">{_t(nm)}</div><div class="price">{dinero(lang, precio(q))}</div></div></a>')
            partes.append(f'<h3>{_t(T["built"])} {_t(a.get(f"name_{lang}") or a.get("name_en", ""))}</h3><div class="sg-look">{"".join(tarjetas)}</div>')
    # 4. cuidado: solo con datos reales
    if care:  # solo si algún producto trae instrucciones reales (hoy ninguno)
        partes.append(f'<h2 id="care">{_t(T["s_care"])}</h2><ul>' + "".join(
            f'<li><a href="/p/{_t(p["id"])}/">{_t(p.get("name_" + lang) or p.get("name_en", ""))}</a>: {_t(p.get("care_" + lang))}</li>' for p in care[:12]) + "</ul>")
    # alta gratuita (mismo formulario de Brevo de cada idioma)
    url = (cfg.get("newsletter") or {}).get("brevo_form_url_" + lang) or ""
    if url:
        partes.append(
            f'<div class="sg-join" id="join"><h2 style="margin-top:0">{_t(T["s_join"])}</h2><p class="sg-p" style="margin:0 auto">{_t(T["join_p"])}</p>'
            f'<form id="sgForm" action="{_t(url)}" method="POST" target="sgFrame"><input type="email" name="EMAIL" required autocomplete="email" aria-label="{_t(T["email"])}" placeholder="{_t(T["email"])}">'
            f'<input type="text" name="email_address_check" value="" hidden tabindex="-1" autocomplete="off"><input type="hidden" name="locale" value="{lang}">'
            f'<button type="submit" class="btn btn-solid">{_t(T["join"])}</button></form><p class="sg-msg" id="sgMsg" role="status"></p>'
            f'<iframe name="sgFrame" hidden title="subscribe"></iframe></div>'
            f'<script>document.getElementById("sgForm").addEventListener("submit",function(){{var f=this;setTimeout(function(){{f.reset();document.getElementById("sgMsg").textContent={json.dumps(T["thanks"], ensure_ascii=False)}}},400)}})</script>')
    partes.append(f'</div><div class="lp-more"><a class="btn" href="{"/tienda/" if es else "/shop/"}">{_t(T["shop"])}</a></div>')
    ld = {"@context": "https://schema.org", "@type": "WebPage", "name": T["h1"], "url": canon, "inLanguage": lang, "description": T["desc"],
          "isPartOf": {"@type": "WebSite", "name": "DAZMOND & Co.", "url": site + "/"}}
    return fe.landing_shell(lang, titulo, T["desc"], canon, alt, CSS + "".join(partes), ld)


def write_guia_estilo(show, site):
    """Escribe /style-guide/ y /guia-de-estilo/ y data/guia_estilo.json. Devuelve las URL para el mapa del sitio."""
    import feeds_and_pages as fe
    cfg = load_json("config.json", {})
    med = textos_medir()
    tablas, looks = elegir_tablas(show), elegir_looks(show)
    for f in ("style-guide", "guia-de-estilo"):
        shutil.rmtree(os.path.join(ROOT, f), ignore_errors=True)
    urls = []
    for lang, folder in (("en", "style-guide"), ("es", "guia-de-estilo")):
        os.makedirs(os.path.join(ROOT, folder), exist_ok=True)
        with open(os.path.join(ROOT, folder, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(pagina(fe, lang, site, tablas, looks, med, cfg, con_cuidado(show)))
        urls.append(f"{site}/{folder}/")
    save_json("guia_estilo.json", {
        "secciones": {"como_medirte": bool(med["en"].get("how_chest")), "tablas_por_tipo": [g["key"] for g in tablas] if len(tablas) >= MIN_TABLAS else [],
                      "looks": len(looks), "cuidado": bool(con_cuidado(show))},
        "piezas_en_looks": sorted({q["id"] for l in looks for q in l}), "urls": ["/style-guide/", "/guia-de-estilo/"]})
    log(f"{len(tablas)} tipos con tabla real, {len(looks)} looks, 2 páginas")
    return urls


def main():
    import feeds_and_pages as fe
    cfg = load_json("config.json", {})
    site = "https://" + (cfg.get("domain") or "dazmond.com").replace("https://", "").strip("/")
    show = fe.visible(load_json("products.json", {"products": []}).get("products", []))
    write_guia_estilo(show, site)
    return 0


if __name__ == "__main__":
    sys.exit(main())
