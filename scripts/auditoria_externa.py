#!/usr/bin/env python3
"""
DAZMOND & Co. — Auditoría automática de lo que se publica FUERA de la web (solo Python estándar).

Revisa cada día/hora, antes de que lo lean Google, Bing, Pinterest, Meta y TikTok:
  1. Los dos catálogos (feeds/catalogo-en.xml y catalogo-es.xml): las reglas de Google Merchant que de verdad
     tumban artículos o cuentas (título, idioma, promesas falsas, imagen, enlace, precio, disponibilidad, marca,
     atributos de ropa, envío, ids, marcas ajenas). Bing y Pinterest leen esos mismos catálogos.
  2. Las publicaciones de redes que están en la cola (data/cola_redes.json) y los textos de out/social/.

Resultado: data/auditoria_externa.json
  - totales y errores por tipo (con ejemplos e ids), separados en «graves» y «avisos»;
  - excluir_feed: ids de producto con algún error GRAVE. feeds_and_pages.py los deja fuera de los catálogos
    externos (nunca de la web) hasta que se arreglen; cuando el fallo desaparece, vuelven solos.
Solo si aparecen errores NUEVOS se manda un aviso corto a Telegram.

Uso:  python3 scripts/auditoria_externa.py [--sin-red] [--no-reescribir]
  --sin-red        no comprueba por internet que las fotos de la cola carguen (pruebas)
  --no-reescribir  no vuelve a escribir los catálogos con el filtro puesto (pruebas)
"""

import os
import re
import sys
import unicodedata
from collections import defaultdict
from xml.etree import ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import ROOT, TODAY, envio_veraz, load_json, notify, save_json  # noqa: E402

G = "{http://base.google.com/ns/1.0}"
MARCA = "DAZMOND & Co."
MAX_EXCLUIDOS_PCT = 25   # si la auditoría quisiera quitar más de este % del catálogo, es un fallo del generador: no se quita, se avisa
EJEMPLOS = 5

# ------------------------------------------------------------------ reglas
# Marcas de otras empresas (con límite de palabra: «Championship» no es «Champion»).
MARCAS_AJENAS = [
    "Adidas", "Nike", "Under Armour", "Champion", "Gucci", "Puma", "Reebok", "Louis Vuitton", "Chanel", "Prada",
    "Versace", "Balenciaga", "Burberry", "Hermes", "Dior", "Fendi", "Levi's", "Levis", "Ralph Lauren", "Tommy Hilfiger",
    "Calvin Klein", "The North Face", "North Face", "Lacoste", "Vans", "Converse", "New Balance", "Yeezy",
    "Stussy", "Patagonia", "Carhartt", "Hugo Boss", "Armani", "Fila", "Umbro", "Starbucks", "Coca-Cola", "Pepsi",
    "Star Wars", "Hello Kitty", "Mickey Mouse", "Disney", "Marvel", "Nintendo", "Pokemon", "Harley-Davidson",
    "Harley Davidson", "Supreme NYC", "Jordan Brand", "Air Jordan", "Lululemon", "Gymshark", "Zara", "H&M", "Uniqlo",
    "Moncler", "Givenchy", "Yves Saint Laurent", "Saint Laurent", "Michael Kors", "Coach", "Fendi", "Rolex", "Ferrari",
    "Lamborghini", "Porsche", "Harry Potter", "Batman", "Superman", "Spider-Man", "Snoopy", "Barbie", "Hot Wheels",
]

PROMO_TITULO = [r"free shipping", r"env[ií]o gratis", r"env[ií]o gratuito", r"\bsale\b", r"\brebajas?\b", r"\bofertas?\b",
                r"\bbest\b", r"\bmejor(?:es)?\b", r"\bcheap\b", r"\bbarato\b", r"\bdiscount\b", r"\bdescuento\b",
                r"\d+\s?% ?off", r"\d+\s?% ?dto", r"buy now", r"compra ya", r"compra ahora", r"#\s?1\b", 
                r"limited time", r"tiempo limitado", r"\bgratis\b", r"\bfree\b", r"\bclearance\b", r"\bliquidaci[oó]n\b",
                r"\bnuevo!|\bnew!"]

# Promesas que la tienda no cumple (envío a todo el mundo, financiación, garantías, plazos exprés, devoluciones libres).
PROMESAS = [r"worldwide", r"todo el mundo", r"\bklarna\b", r"\baffirm\b", r"\bafterpay\b", r"\bpaypal\b", r"\bsezzle\b",
            r"pay in (?:3|4|three|four|installments)", r"pago (?:a )?plazos", r"lifetime (?:warranty|guarantee)",
            r"garant[ií]a (?:de|para) (?:por )?vida", r"garant[ií]a vitalicia", r"money[- ]back guarantee",
            r"100 ?% satisf", r"satisfacci[oó]n garantizada", r"free returns", r"devoluciones? gratis",
            r"(?:same|next)[- ]day (?:delivery|shipping)", r"entrega en 24", r"env[ií]o en 24", r"24[- ]?hour (?:delivery|shipping)",
            r"overnight shipping", r"ships? (?:today|within 24)", r"ready to ship", r"listo para (?:enviar|env[ií]o)",
            r"in stock and ready", r"\bfda\b", r"clinically proven", r"cl[ií]nicamente probado"]

ES_PALABRAS = set("""de la el los las para con del una un y camiseta camisa sudadera pantalones pantalon vestido falda
zapatillas gorra gorro taza vaso bolso mochila chaqueta abrigo calcetines hombre mujer negro negra blanco blanca azul rojo
roja verde manta cojin cuadro sandalias botas edicion hecho por encargo envio bañador braguita sueter bufanda
cinturon cartera marron gris morado amarillo naranja rosa dorado plateado""".split())
EN_PALABRAS = set("""the with and for of men's women's shirt hoodie sweatshirt tee mug pillow blanket jacket socks shoes
made order free shipping tracked your you our this that is are will ships delivery""".split())
# Palabras que valen en los dos idiomas o son nombres propios de diseño: no cuentan.
NEUTRAS = {"y", "a", "no", "por", "para"}


def plano(t):
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode()
    return t.lower()


def palabras(t):
    return re.findall(r"[a-zñáéíóúü']+", str(t or "").lower())


def idioma_equivocado(texto, lang, es_tolera=()):
    """Devuelve las palabras del otro idioma si el texto parece mezclado (catálogo EN con español o ES con inglés obvio)."""
    ws = palabras(texto)
    if lang == "en":
        malas = [w for w in ws if plano(w) in {plano(x) for x in ES_PALABRAS} and w not in NEUTRAS and w not in ("y",)]
        # «a», «de», «la»... solas dentro de un nombre propio inglés son raras: pedimos al menos una palabra clara
        return malas[:5]
    malas = [w for w in ws if w in EN_PALABRAS and w not in NEUTRAS and w not in es_tolera]
    return malas[:5]


EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿️←-⇿⌀-⏿①-⓿★☆✓✔]")


def regex_marcas():
    pat = "|".join(re.escape(plano(m)).replace(r"\ ", r"[\s-]?") for m in dict.fromkeys(MARCAS_AJENAS))
    return re.compile(r"(?<![a-z0-9])(?:" + pat + r")(?![a-z0-9])")


RE_MARCAS = regex_marcas()
RE_PROMO = re.compile("|".join(PROMO_TITULO), re.I)
RE_PROMESAS = re.compile("|".join(PROMESAS), re.I)


# Palabras que también son palabras normales («converse with», «coach», «vans»): solo cuentan escritas con mayúscula inicial.
AMBIGUAS = {"converse", "coach", "vans", "fila", "champion", "zara", "dior", "fendi"}


def marcas_ajenas(texto):
    """Marcas de otras empresas en un texto. «Championship» no cuenta; las palabras corrientes (converse, coach...) solo si van en mayúscula."""
    out = set()
    for m in RE_MARCAS.finditer(plano(texto)):
        w = m.group(0)
        if w in AMBIGUAS:
            orig = str(texto)[m.start():m.end()] if len(plano(texto)) == len(str(texto)) else w
            if not orig[:1].isupper():
                continue
        out.add(w)
    return sorted(out)


def mayusculas_abusivas(titulo):
    t = re.sub(r"DAZMOND\s*&\s*Co\.?", "", titulo, flags=re.I)
    letras = [c for c in t if c.isalpha()]
    if len(letras) < 12:
        return False
    return sum(1 for c in letras if c.isupper()) / len(letras) > 0.75


# ------------------------------------------------------------------ lectura de catálogos
def leer_items(xml_texto):
    """Cada <item> del catálogo como diccionario sencillo."""
    root = ET.fromstring(xml_texto)
    items = []
    for it in root.iter("item"):
        d = {"shipping": [], "highlights": [], "details": []}
        extra = []
        for ch in it:
            tag = ch.tag.replace(G, "")
            if tag == "shipping":
                d["shipping"].append({c.tag.replace(G, ""): (c.text or "") for c in ch})
            elif tag == "product_highlight":
                d["highlights"].append((ch.text or "").strip())
            elif tag == "product_detail":
                d["details"].append({c.tag.replace(G, ""): (c.text or "").strip() for c in ch})
            elif tag == "additional_image_link":
                extra.append(ch.text or "")
            else:
                d[tag] = (ch.text or "").strip()
        d["extra_imgs"] = extra
        m = re.search(r"/p/([^/?]+)/", d.get("link", ""))
        d["pid"] = m.group(1) if m else ""
        items.append(d)
    return items


# ------------------------------------------------------------------ auditoría del catálogo
class Informe:
    def __init__(self):
        self.tipos = defaultdict(lambda: {"gravedad": "grave", "n": 0, "ids": [], "ejemplos": [], "_pids": set()})

    def anota(self, tipo, gravedad, pid, iid, detalle, lang):
        t = self.tipos[tipo]
        t["gravedad"] = gravedad
        t["n"] += 1
        t["_pids"].add(pid)
        if len(t["ejemplos"]) < EJEMPLOS:
            t["ejemplos"].append({"id": iid, "catalogo": lang, "detalle": str(detalle)[:160]})
        if pid and pid not in t["ids"] and len(t["ids"]) < 50:
            t["ids"].append(pid)

    def graves(self):
        return sorted({p for t in self.tipos.values() if t["gravedad"] == "grave" for p in t["_pids"] if p})

    def resumen(self):
        out = {}
        for k, t in sorted(self.tipos.items()):
            out[k] = {"gravedad": t["gravedad"], "articulos": t["n"], "productos": len(t["_pids"]),
                      "ids": t["ids"], "ejemplos": t["ejemplos"]}
        return out


def auditar_catalogo(lang, items, productos, idx_precio, paginas, rep, site):
    """Aplica todas las reglas a los artículos de un catálogo."""
    ids_vistos = set()
    img_grupos = defaultdict(set)
    img_ejemplo = {}
    for it in items:
        iid, pid = it.get("id", ""), it["pid"]
        p = productos.get(pid)

        def err(tipo, detalle, grave=True):
            rep.anota(f"{tipo}", "grave" if grave else "aviso", pid, iid, detalle, lang)

        # ---- identificación
        if not iid:
            err("id_vacio", "artículo sin g:id")
        elif iid in ids_vistos:
            err("id_repetido", iid)
        ids_vistos.add(iid)
        if len(iid) > 50:
            err("id_largo", f"{len(iid)} caracteres")
        if not p:
            err("producto_inexistente", f"el enlace apunta a {pid or '(sin id)'}, que no está en la tienda")
            continue

        # ---- título
        t = it.get("title", "")
        if not t:
            err("titulo_vacio", "")
        if len(t) > 150:
            err("titulo_largo", f"{len(t)} caracteres")
        if mayusculas_abusivas(t):
            err("titulo_mayusculas", t)
        if RE_PROMO.search(t):
            err("titulo_promocional", t)
        if EMOJI.search(t):
            err("titulo_emojis", t)
        if re.search(r"[!?]{2,}|\bwww\.|https?://", t):
            err("titulo_simbolos", t)
        mal = idioma_equivocado(re.sub(r"\|\s*DAZMOND.*$", "", t), lang)
        if mal:  # catálogo EN con una palabra española = grave; catálogo ES con una sola palabra inglesa suele ser nombre de diseño (aviso)
            grave_idioma = lang == "en" or len(mal) >= 2
            err("titulo_idioma" if grave_idioma else "titulo_idioma_dudoso", f"{lang.upper()}: {', '.join(mal)} en «{t}»", grave=grave_idioma)
        mal_marca = marcas_ajenas(t)
        if mal_marca:
            err("marca_ajena", f"título «{t}»: {', '.join(mal_marca)}")

        # ---- descripción
        d = it.get("description", "")
        if len(d.strip()) < 20:
            err("descripcion_vacia", d[:60])
        else:
            if plano(d).strip(" .") == plano(re.sub(r"\s*\|.*$", "", t)).strip(" ."):
                err("descripcion_igual_al_titulo", d[:80], grave=False)
            if RE_PROMESAS.search(d) or RE_PROMESAS.search(t):
                m = RE_PROMESAS.search(d) or RE_PROMESAS.search(t)
                err("promesa_falsa", f"«{m.group(0)}»")
            if envio_veraz(d) != d:
                err("promesa_falsa", "texto de envío mundial sin corregir")
            if RE_PROMO.search(d) and re.search(r"free shipping|env[ií]o gratis", d, re.I) is None and \
                    re.search(r"\bsale\b|\d+\s?% ?off|buy now", d, re.I):
                err("descripcion_promocional", RE_PROMO.search(d).group(0), grave=False)
            mal = idioma_equivocado(d, lang, es_tolera={"made", "order", "free", "shipping", "tracked", "with"})
            if lang == "en" and len(mal) >= 2:
                err("descripcion_idioma", f"EN: {', '.join(mal)}")
            if lang == "es" and len([w for w in palabras(d) if w in EN_PALABRAS and w not in NEUTRAS]) >= 6:
                err("descripcion_idioma", "ES con mucho inglés: " + ", ".join(idioma_equivocado(d, "es")))
            mal_marca = marcas_ajenas(d)
            if mal_marca:
                err("marca_ajena", f"descripción: {', '.join(mal_marca)}")

        # ---- destacados (g:product_highlight y g:product_detail: solo datos reales, 2-6 frases cortas)
        hl = it.get("highlights") or []
        if hl and not 2 <= len(hl) <= 6:
            err("destacado_cantidad", f"{len(hl)} puntos clave (deben ser 2-6)")
        for h in hl:
            if len(h) > 150 or not h:
                err("destacado_largo", f"{len(h)} caracteres")
            if RE_PROMESAS.search(h) or envio_veraz(h) != h:
                err("destacado_promesa", h[:80])
            if marcas_ajenas(h):
                err("destacado_marca_ajena", h[:80])
            if EMOJI.search(h) or RE_PROMO.search(h):
                err("destacado_promocional", h[:80])
            if idioma_equivocado(h, lang) and lang == "en":
                err("destacado_idioma", h[:80])
        for dt in it.get("details") or []:
            if not (dt.get("section_name") and dt.get("attribute_name") and dt.get("attribute_value")):
                err("destacado_detalle_incompleto", str(dt)[:100])
            elif RE_PROMESAS.search(dt["attribute_value"]) or marcas_ajenas(dt["attribute_value"]):
                err("destacado_detalle_promesa", dt["attribute_value"][:80])

        # ---- imagen
        img = it.get("image_link", "")
        if not img.startswith("https://"):
            err("imagen_no_https", img[:100] or "(vacía)")
        else:
            img_grupos[img].add(it.get("item_group_id") or pid)
            img_ejemplo.setdefault(img, (iid, pid))
        for u in it["extra_imgs"]:
            if not u.startswith("https://"):
                err("imagen_extra_no_https", u[:100], grave=False)

        # ---- enlace y página
        link = it.get("link", "")
        if not link.startswith(f"{site}/p/"):
            err("enlace_fuera_de_web", link[:120])
        elif paginas is not None and pid not in paginas:
            err("pagina_inexistente", f"/p/{pid}/ no existe")

        # ---- precio y disponibilidad
        pr = it.get("price", "")
        esperado = idx_precio.get(pid)
        if not re.fullmatch(r"\d+\.\d{2} USD", pr):
            err("precio_formato", pr)
        elif esperado is not None and abs(float(pr.split()[0]) - esperado) > 0.005:
            err("precio_distinto", f"catálogo {pr}, tienda {esperado:.2f} USD")
        elif float(pr.split()[0]) <= 0:
            err("precio_cero", pr)
        if it.get("availability") != "in_stock":
            err("disponibilidad_rara", it.get("availability"), grave=False)
        elif p.get("hidden") or p.get("available") is False or (p.get("draft") and not p.get("ai_done")):  # mismo criterio del motor
            err("a_la_venta_pero_oculto", "el producto está oculto o no disponible y el catálogo lo da en stock")
        if it.get("condition") != "new":
            err("condicion", it.get("condition"), grave=False)

        # ---- marca
        if it.get("brand") != MARCA:
            err("marca_distinta", it.get("brand"))

        # ---- atributos de ropa
        es_decor = (p.get("categories") or [""])[0].startswith("decor")
        if not es_decor:
            for a in ("gender", "age_group", "color"):
                if not it.get(a):
                    err(f"falta_{a}", "")
            if not it.get("size") and p.get("sizes"):
                err("falta_size", "", grave=False)
        elif not it.get("color"):
            err("falta_color_decoracion", "", grave=False)
        if it.get("gender") not in (None, "", "male", "female", "unisex"):
            err("gender_invalido", it.get("gender"))
        if lang == "en" and it.get("color"):
            mal = idioma_equivocado(it["color"], "en")
            if mal:
                err("color_idioma", f"color «{it['color']}» en el catálogo inglés", grave=False)
        if not it.get("google_product_category"):
            err("falta_categoria", "")

        # ---- envío y plazos
        if not it["shipping"]:
            err("falta_envio", "")
        else:
            for s in it["shipping"]:
                if not s.get("country") or not s.get("price") or not s.get("min_transit_time") or not s.get("max_transit_time"):
                    err("envio_incompleto", str(s)[:100])
                    break
        if not it.get("min_handling_time") or not it.get("max_handling_time"):
            err("falta_plazo_confeccion", "")

    # imagen principal igual en artículos de grupos distintos (Google lo marca como duplicada)
    for img, grupos in img_grupos.items():
        if len(grupos) > 1:
            iid, pid = img_ejemplo[img]
            rep.anota("imagen_repetida_entre_grupos", "aviso", pid, iid, f"{len(grupos)} grupos usan {img[-80:]}", lang)


# ------------------------------------------------------------------ auditoría de redes
def auditar_redes(productos, site, red=True):
    """Publicaciones pendientes de la cola y textos de out/social/. Devuelve lista de problemas."""
    problemas = []
    try:
        import revision_redes as rv
    except Exception as e:  # sin el motor de revisión solo se hacen las comprobaciones propias
        rv = None
        problemas.append({"cola": "-", "tipo": "sin_motor_revision", "detalle": str(e)[:100], "gravedad": "aviso"})
    cola = load_json("cola_redes.json", {"posts": {}}).get("posts", {})
    pendientes = {k: v for k, v in cola.items() if v.get("estado") in ("programado", "aprobado")}
    hist = rv.historial(productos, site) if rv else []
    revisadas = 0
    for k, v in pendientes.items():
        revisadas += 1
        items = [productos.get(i) for i in v.get("ids", [])]
        txt = (v.get("texto") or "") + "\n" + (v.get("texto_fb") or "")
        if rv:
            comprobar = None if red else (lambda u: (True, ""))
            hist_sin = [h for h in hist if h["clave"] != k]
            for m in rv.revisar({"ids": v.get("ids", []), "imagenes": v.get("imagenes", []), "texto": v.get("texto", ""),
                                 "texto_fb": v.get("texto_fb", "")}, productos, hist_sin, site, comprobar):
                problemas.append({"cola": k, "tipo": "revision_redes", "detalle": m, "gravedad": "grave"})
        if "dazmond.com" not in txt:
            problemas.append({"cola": k, "tipo": "sin_enlace_dazmond", "detalle": "el texto no enlaza a dazmond.com", "gravedad": "grave"})
        mal = marcas_ajenas(txt)
        if mal:
            problemas.append({"cola": k, "tipo": "marca_ajena", "detalle": ", ".join(mal), "gravedad": "grave"})
        m = RE_PROMESAS.search(txt)
        if m:
            problemas.append({"cola": k, "tipo": "promesa_falsa", "detalle": m.group(0), "gravedad": "grave"})
        if EMOJI.search(txt):
            problemas.append({"cola": k, "tipo": "emojis", "detalle": "la publicación lleva emojis (la marca usa tono sobrio)", "gravedad": "aviso"})
        for u, p in zip(v.get("imagenes", []), items):
            if u and not u.startswith("https://"):
                problemas.append({"cola": k, "tipo": "imagen_no_https", "detalle": u[:80], "gravedad": "grave"})
    # textos que prepara la fábrica diaria (se pegan a mano en TikTok, Instagram y Threads)
    sdir = os.path.join(ROOT, "out", "social")
    if os.path.isdir(sdir):
        for dia in sorted(os.listdir(sdir))[-1:]:
            for fn in sorted(os.listdir(os.path.join(sdir, dia))):
                if not fn.endswith(".txt"):
                    continue
                with open(os.path.join(sdir, dia, fn), encoding="utf-8", errors="ignore") as f:
                    t = f.read()
                for tipo, hit in (("marca_ajena", ", ".join(marcas_ajenas(t))),
                                  ("promesa_falsa", (RE_PROMESAS.search(t) or [""])[0] if RE_PROMESAS.search(t) else "")):
                    if hit:
                        problemas.append({"cola": f"out/social/{dia}/{fn}", "tipo": tipo, "detalle": hit, "gravedad": "grave"})
                if "dazmond" not in t.lower():
                    problemas.append({"cola": f"out/social/{dia}/{fn}", "tipo": "sin_marca", "detalle": "no nombra DAZMOND", "gravedad": "aviso"})
    return {"revisadas_en_cola": revisadas, "problemas": problemas}


# ------------------------------------------------------------------ principal
def paginas_generadas():
    d = os.path.join(ROOT, "p")
    if not os.path.isdir(d):
        return None
    return {n for n in os.listdir(d) if os.path.isfile(os.path.join(d, n, "index.html"))}


def main(argv=None):
    argv = argv or sys.argv[1:]
    cfg = load_json("config.json", {})
    site = "https://" + (cfg.get("domain") or "dazmond.com").replace("https://", "").strip("/")
    import feeds_and_pages as fp
    todos = load_json("products.json", {"products": []}).get("products", [])
    productos = {p["id"]: p for p in todos}
    show = fp.visible(todos)
    cat_names = fp.names(load_json("catalog.json", {"menus": []}))
    rate = cfg.get("fx", {}).get("EUR", 0.92)
    # precio de referencia: el de index.json (lo que ve el cliente en la web); si falta, el de products.json
    idx_precio = {x["id"]: float(x.get("price_usd") or 0) for x in load_json("index.json", {"products": []}).get("products", [])}
    for p in show:
        idx_precio.setdefault(p["id"], float(p.get("price_usd") or 0))
        if p.get("price_usd") and abs(float(p["price_usd"]) - idx_precio[p["id"]]) > 0.005:
            idx_precio[p["id"]] = -1.0  # las dos fuentes de la tienda no coinciden: se marca como precio distinto
    paginas = paginas_generadas()

    rep = Informe()
    tot = {}
    for lang in ("en", "es"):
        # Se audita el catálogo COMPLETO (sin filtro), así un artículo excluido vuelve solo cuando se arregla.
        xml = fp.feed(lang, show, site, cat_names, rate, excluir=frozenset())
        items = leer_items(xml)
        tot[lang] = len(items)
        auditar_catalogo(lang, items, productos, idx_precio, paginas, rep, site)

    redes = auditar_redes(productos, site, red="--sin-red" not in argv)
    graves = rep.graves()
    n_prod = len(show)
    limite = max(10, int(n_prod * MAX_EXCLUIDOS_PCT / 100))
    sospechoso = len(graves) > limite
    excluir = [] if sospechoso else graves

    previo = load_json("auditoria_externa.json", {})
    tipos_previos = set((previo.get("errores") or {}).keys())
    resumen = rep.resumen()
    nuevos = sorted(k for k, v in resumen.items() if k not in tipos_previos and v["gravedad"] == "grave")
    redes_previas = {(x["cola"], x["tipo"]) for x in (previo.get("redes") or {}).get("problemas", [])}
    redes_nuevas = [x for x in redes["problemas"] if x["gravedad"] == "grave" and (x["cola"], x["tipo"]) not in redes_previas]

    out = {
        "fecha": TODAY,
        "totales": {"productos_a_la_venta": n_prod, "articulos_catalogo_en": tot["en"], "articulos_catalogo_es": tot["es"],
                    "productos_con_error_grave": len(graves), "excluidos_del_catalogo": len(excluir),
                    "tipos_de_error_grave": sum(1 for v in resumen.values() if v["gravedad"] == "grave"),
                    "tipos_de_aviso": sum(1 for v in resumen.values() if v["gravedad"] == "aviso")},
        "errores": resumen,
        "redes": redes,
        "excluir_feed": excluir,
        "nota": ("Demasiados productos con error grave a la vez (" + str(len(graves)) + "): parece un fallo del generador, "
                 "no se retira nada del catálogo hasta revisarlo.") if sospechoso else "",
    }
    save_json("auditoria_externa.json", out)

    # Los catálogos publicados llevan ya el filtro (si no se pide lo contrario)
    if "--no-reescribir" not in argv and os.path.isdir(os.path.join(ROOT, "feeds")):
        fp.escribir_catalogos(show, site, cat_names, rate, excluir=frozenset(excluir))

    print(f"[auditoría] {tot['en']}+{tot['es']} artículos · {len(graves)} productos con error grave · "
          f"{len(excluir)} fuera del catálogo externo · {len(redes['problemas'])} avisos de redes")
    for k, v in resumen.items():
        print(f"  {v['gravedad']:5} {k}: {v['articulos']} artículos / {v['productos']} productos")

    # Aviso corto solo si hay algo nuevo
    nuevos_txt = []
    if nuevos:
        nuevos_txt.append(f"{len(nuevos)} tipo(s) nuevo(s) de fallo en los catálogos de Google, Bing y Pinterest: " +
                          ", ".join(f"{k} ({resumen[k]['productos']})" for k in nuevos[:5]))
    if redes_nuevas:
        nuevos_txt.append(f"{len(redes_nuevas)} publicación(es) de redes con fallo: " +
                          "; ".join(f"{x['tipo']}" for x in redes_nuevas[:3]))
    if sospechoso:
        nuevos_txt.append("son demasiados a la vez, así que no he retirado nada: reviso el generador")
    if nuevos_txt:
        retirados = f" Dejo fuera del catálogo externo {len(excluir)} producto(s) hasta que se arreglen (la web no cambia)." if excluir else ""
        notify("🔎 Auditoría de catálogos y redes: " + " · ".join(nuevos_txt) + "." + retirados)
    return 0


if __name__ == "__main__":
    sys.exit(main() or 0)
