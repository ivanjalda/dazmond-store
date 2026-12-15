#!/usr/bin/env python3
"""
DAZMOND — Auditor de promesas (diario, solo Python estándar, gratis).

Revisa TODOS los textos que ve el cliente: index.html, los textos (i18n) de assets/app.js, assets/chat.js,
policies/, contact/, about/ y las páginas generadas (p/, shop/, tienda/, collections/, colecciones/, gifts/,
regalos/, journal/). Busca promesas que la tienda NO cumple según sus propias políticas:
  - envío a todo el mundo / «worldwide»          → se corrige solo en origen (dz_common.envio_veraz)
  - devoluciones gratis, garantía de dinero      → aviso (la política: solo piezas dañadas o equivocadas)
  - Klarna / Affirm / Afterpay / PayPal / cuotas → aviso (se paga con Stripe)
  - garantía de por vida o de años               → aviso
  - entrega exprés / en 24-48 h / al día siguiente → aviso (la política: confección 2-7 + entrega 5-15 días laborables)
  - «best seller», «#1», «el más vendido»         → aviso (solo vale la etiqueta real que pone el motor de la tienda)
  - cifras de clientes, pedidos o seguidores      → aviso (no hay datos verificables en la web)
  - reseñas, estrellas, valoraciones              → aviso (la web no tiene sistema de reseñas)
  - plazos, envío con mínimo o con coste, «desde $X» o descuentos que no cuadran con las políticas y la campaña → aviso
No duplica auditoria_externa.py (que mira los catálogos de Google y las redes). Nunca toca precios ni pagos.

Resultado: data/auditor_promesas.json. Telegram solo si hay promesas graves nuevas o textos corregidos.

Uso:  python3 scripts/auditor_promesas.py [--sin-aviso] [--no-corregir]
"""

import hashlib
import html
import os
import re
import subprocess
import sys
from html.parser import HTMLParser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import ROOT, load_json, notify, save_json, envio_veraz  # noqa: E402
from motores_util import guardar  # noqa: E402

NOMBRE = "auditor_promesas"
CARPETAS = ("policies", "contact", "about", "p", "shop", "tienda", "collections", "colecciones", "gifts", "regalos", "journal", "style-guide", "guia-de-estilo")
FICHAS = ("desc_en", "desc_es", "details_en", "details_es")  # textos de producto donde se corrige el envío mundial
MAX_EJEMPLOS = 3

# Plazos reales (se completan con lo que dice la política de envíos).
PLAZOS_BASE = {(2, 7), (5, 15), (5, 10)}
DIAS_BASE = {30, 14}

# (id, grave, patrón, explicación en español sencillo)
REGLAS = [
    ("devolucion_gratis", True,
     r"\bfree returns?\b|\bhassle[- ]free returns?\b|\bno[- ]questions?[- ]asked\b|\bmoney[- ]back guarantee\b|\bsatisfaction guaranteed\b"
     r"|\b\d+[- ]day returns?\b|\breturns? (?:accepted|welcome)\b|\bfree exchanges?\b|\bdevoluci[oó]n(?:es)? gratu?it[ao]s?\b"
     r"|\bdevoluciones? gratis\b|\bdevoluci[oó]n(?:es)? sin (?:preguntas|compromiso|coste|costes|gastos)\b"
     r"|\bgarant[ií]a de devoluci[oó]n\b|\bsatisfacci[oó]n garantizada\b|\bcambios? gratis\b|\bdevoluci[oó]n(?:es)? en \d+ d[ií]as\b",
     "promete devoluciones que la política no admite (solo pieza dañada, defectuosa o equivocada)"),
    ("pago_no_disponible", True,
     r"\bklarna\b|\baffirm\b|\bafterpay\b|\bsezzle\b|\bpaypal\b|\bvenmo\b|\bbizum\b|\bshop pay\b|\bbuy now,? pay later\b"
     r"|\bpay in (?:3|4|three|four|installments)\b|\binterest[- ]free (?:installments|payments)\b|\bcompra ahora,? paga (?:despu[eé]s|luego)\b"
     r"|\bpago a plazos\b|\bpaga en (?:3|4|tres|cuatro) (?:cuotas|plazos|pagos)\b|\bcuotas? sin intereses\b",
     "nombra un medio de pago que la tienda no ofrece (se paga con Stripe)"),
    ("garantia_larga", True,
     r"\blifetime (?:warranty|guarantee)\b|\b(?:\d+|one|two|three|five)[- ]years?[’']? (?:warranty|guarantee)\b"
     r"|\bgarant[ií]a (?:de por vida|vitalicia|permanente|de (?:\d+|un|dos|tres|cinco) a[ñn]os?)\b|\blimited warranty\b",
     "promete una garantía que las políticas no recogen"),
    ("entrega_expres", True,
     r"\b(?:express|expedited|rush|next[- ]day|same[- ]day|overnight|two[- ]day|2[- ]day|instant) (?:delivery|shipping|shipment|service)\b"
     r"|\bentregas? (?:expr[eé]s|express|urgente|inmediata|al d[ií]a siguiente|en (?:24|48|72))\b|\benv[ií]os? (?:expr[eé]s|express|urgente|en (?:24|48|72))\b"
     r"|\bdeliver(?:ed|y)? (?:in|within) (?:24|48|72) ?(?:h|hours?)\b|\b24 ?h(?:ours)? delivery\b|\bllega ma[ñn]ana\b|\barrives? tomorrow\b"
     r"|\bships? (?:today|within 24)\b|\benv[ií]o hoy\b",
     "promete una entrega rápida que no cumple la política (confección 2-7 + entrega 5-15 días laborables)"),
    ("mejor_vendido", True,
     r"\bbest[- ]?sellers?\b|(?<![\w&])#\s?1\b|\bno\.\s?1\b|\bn[ºo°]\.?\s?1\b|\bnumber (?:one|1)\b|\bn[uú]mero (?:uno|1)\b|\bm[aá]s vendid[oa]s?\b"
     r"|\bmost popular\b|\bm[aá]s popular(?:es)?\b|\btop[- ]rated\b|\baward[- ]winning\b|\bpremiad[oa]s?\b|\bmejor valorad[oa]s?\b",
     "presume de ventas o ranking sin dato verificable (solo vale la etiqueta real de la pieza)"),
    ("cifras_clientes", True,
     r"\b(?:\d{1,3}(?:[.,]\d{3})+|\d+)\+?\s*(?:k|mil|million|millones)?\+?\s*(?:happy |satisfied |loyal |felices |satisfechos |fieles )?"
     r"(?:customers|clients|clientes|buyers|compradores|orders|pedidos|members|miembros|fans|followers|seguidores|shoppers)\b"
     r"|\btrusted by\b|\bloved by\b|\bconf[ií]an en nosotros\b|\b(?:thousands|millions|hundreds) of (?:customers|clients|orders|buyers)\b"
     r"|\b(?:miles|millones|cientos) de (?:clientes|compradores|pedidos)\b",
     "da una cifra de clientes o pedidos que no se puede comprobar"),
    ("resenas", True,
     r"\bcustomer reviews?\b|\bverified reviews?\b|\bproduct reviews?\b|\breviews\b|\bwrite a review\b|\b5[- ]star\b|\bfive[- ]star\b|\brese[ñn]as?\b"
     r"|\btestimon(?:ials?|ios?)\b|[★⭐]{2,}|(?<![\w:./#-])[0-5](?:[.,]\d)?\s?(?:/|out of)\s?5\b(?!\s?[%a-z])|\bvaloraciones\b|\bopiniones (?:de clientes|verificadas)\b"
     r"|\baggregateRating\b|\"reviewCount\"",
     "muestra reseñas o estrellas y la web no tiene sistema de reseñas"),
    ("envio_con_minimo_o_coste", True,
     r"\bfree shipping (?:on orders )?(?:over|above|from|for orders over)\s*(?:US)?\$?\s?\d+|\benv[ií]o gratis (?:en pedidos |para pedidos )?"
     r"(?:a partir de|desde|superiores a|por encima de|de m[aá]s de|mayores de)\s*\d+|\bshipping (?:costs?|fees?|from|starts at|starting at)\s*(?:US)?\$\s?\d+"
     r"|\bgastos de env[ií]o (?:de|desde)\s*\d+",
     "habla de un mínimo o un coste de envío, y la política dice envío gratis en todos los pedidos"),
    ("origen_artesania", False,
     r"\bmade in (?:the )?(?:usa|u\.s\.a?\.?|italy|spain|europe|france|portugal|uk)\b|\bhecho en (?:ee\.? ?uu\.?|usa|italia|espa[ñn]a|europa|francia|portugal)\b"
     r"|\bhand[- ]?made\b|\bhecho a mano\b|\bhandcrafted\b|\bartesanal(?:es)?\b",
     "dice dónde o cómo se fabrica y no hay dato que lo respalde (las piezas se hacen bajo pedido con proveedores)"),
    ("garantia_generica", False, r"\bwarranty\b|\bgarant[ií]a\b",
     "habla de garantía; revisar que coincida con las políticas"),
]
REGLAS = [(i, g, re.compile(p, re.I), t) for i, g, p, t in REGLAS]

RE_RANGO = re.compile(r"(\d{1,2})\s*(?:-|–|—|to|a|y|and)\s*(\d{1,2})\s*(?:business |working |calendar |laborables |h[aá]biles |naturales )?(?:days?|d[ií]as)\b", re.I)
RE_DENTRO = re.compile(r"(?:within|en los|dentro de|in the next)\s+(\d{1,3})\s*(?:business |working |laborables )?(?:days?|d[ií]as)\b", re.I)
RE_CONTEXTO_ENVIO = re.compile(r"ship|deliver|production|made|arriv|env[ií]|entreg|confecci|fabric|llega|refund|reembols", re.I)
RE_CONTEXTO_DEVOL = re.compile(r"return|refund|replace|damag|defect|devol|reembols|da[ñn]ad|defectu|sustitu", re.I)
RE_DESDE = re.compile(r"\b(?:from|starting at|starts at|desde|a partir de)\s*(?:US)?\$\s?(\d+(?:[.,]\d+)?)", re.I)
RE_DESCUENTO = re.compile(r"\b(?:up to|hasta(?: el)?)\s*(\d{1,2})\s?%\s*(?:off|de descuento|dto)?", re.I)
RE_STRING_JS = re.compile(r"'(?:\\.|[^'\\\n])*'|\"(?:\\.|[^\"\\\n])*\"|`(?:\\.|[^`\\])*`")
RE_BLOQUES_NO_TEXTO = re.compile(r"(<script\b.*?</script>|<style\b.*?</style>)", re.S | re.I)


def log(m):
    print(f"[auditor_promesas] {m}", flush=True)


# ------------------------------------------------------------------ lectura de los textos
class Texto(HTMLParser):
    """Texto visible de una página HTML más los atributos que lee el cliente (alt, title, aria-label...)."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.trozos, self._saltar = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self._saltar += 1
        for k, v in attrs:
            if v and (k in ("alt", "title", "aria-label", "placeholder") or (tag == "meta" and k == "content")):
                self.trozos.append(v)

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript") and self._saltar:
            self._saltar -= 1

    def handle_data(self, data):
        if not self._saltar and data.strip():
            self.trozos.append(data.strip())


def textos_html(contenido):
    p = Texto()
    try:
        p.feed(contenido)
    except Exception:
        pass
    textos = [" ".join(p.trozos)]
    # datos estructurados (JSON-LD): una valoración inventada aquí también es una promesa
    if re.search(r"aggregateRating|\"reviewCount\"|\"ratingValue\"", contenido):
        textos.append("aggregateRating (datos estructurados)")
    return textos


def textos_js(contenido):
    """Frases entre comillas del JavaScript (los textos i18n); los patrones de búsqueda del chat no cuentan."""
    out = []
    for m in RE_STRING_JS.finditer(contenido):
        t = m.group(0)[1:-1]
        t = t.replace("\\'", "'").replace('\\"', '"').replace("\\n", " ")
        if "{" in t and ";" in t:  # CSS dentro del JavaScript: no es texto para el cliente
            continue
        if " " in t and re.search(r"[A-Za-zÁ-ú]{3}", t):
            out.append(re.sub(r"<[^>]+>", " ", t))
    return out


def archivos():
    """Todos los archivos con texto para el cliente: (ruta, tipo)."""
    out = []
    for r in ("index.html",):
        if os.path.exists(os.path.join(ROOT, r)):
            out.append((os.path.join(ROOT, r), "html"))
    for r in ("assets/app.js", "assets/chat.js"):
        if os.path.exists(os.path.join(ROOT, r)):
            out.append((os.path.join(ROOT, r), "js"))
    for c in CARPETAS:
        for base, _d, files in os.walk(os.path.join(ROOT, c)):
            if "index.html" in files:
                out.append((os.path.join(base, "index.html"), "html"))
    return out


def etiquetas_reales():
    """Etiquetas «Best Seller / Nº 1» que pone el motor de la tienda con ventas reales (en app.js: b_top1, b_bestseller)."""
    try:
        js = open(os.path.join(ROOT, "assets", "app.js"), encoding="utf-8").read()
    except OSError:
        return set()
    return {m.lower() for m in re.findall(r"\bb_(?:top1|bestseller)\s*:\s*'([^']+)'", js)}


def pieza_con_etiqueta(ruta, productos):
    """Si la página es de una pieza que de verdad es de las más vendidas, su etiqueta es válida."""
    m = re.search(r"[\\/]p[\\/]([^\\/]+)[\\/]index\.html$", ruta)
    return bool(m and (productos.get(m.group(1)) or {}).get("badge") in ("top1", "bestseller"))


# ------------------------------------------------------------------ correcciones seguras
def corregir_archivo(ruta, tipo):
    """Aplica envio_veraz solo al texto (no al código). Devuelve el número de cambios."""
    try:
        orig = open(ruta, encoding="utf-8").read()
    except OSError:
        return 0
    if tipo == "html":
        partes = RE_BLOQUES_NO_TEXTO.split(orig)
        nuevo = "".join(p if i % 2 else envio_veraz(p) for i, p in enumerate(partes))
    else:
        nuevo = RE_STRING_JS.sub(lambda m: m.group(0)[0] + envio_veraz(m.group(0)[1:-1]) + m.group(0)[-1]
                                 if m.group(0)[1:-1].count(" ") else m.group(0), orig)
    if nuevo == orig:
        return 0
    if tipo == "js":  # el JavaScript tiene que seguir siendo válido, si no se deja como estaba
        tmp = ruta + ".tmp.js"
        try:
            open(tmp, "w", encoding="utf-8").write(nuevo)
            if subprocess.run(["node", "--check", tmp], capture_output=True, timeout=30).returncode != 0:
                return 0
        except (OSError, subprocess.SubprocessError):
            return 0
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(nuevo)
    return sum(1 for a, b in zip(re.split(r"\s+", orig), re.split(r"\s+", nuevo)) if a != b) or 1


def corregir_productos():
    """Quita «a todo el mundo / worldwide» de las fichas de producto (origen de las páginas y catálogos)."""
    cambios = 0
    for nombre in ("products.json", "index.json"):
        d = load_json(nombre, None)
        lista = d.get("products") if isinstance(d, dict) else None
        if not isinstance(lista, list):
            continue
        tocado = False
        for p in lista:
            for campo in FICHAS:
                v = p.get(campo)
                if isinstance(v, str):
                    n = envio_veraz(v)
                    if n != v:
                        p[campo], tocado, cambios = n, True, cambios + 1
                elif isinstance(v, list):
                    n = [envio_veraz(x) if isinstance(x, str) else x for x in v]
                    if n != v:
                        p[campo], tocado, cambios = n, True, cambios + 1
        if tocado:
            save_json(nombre, d)
    return cambios


# ------------------------------------------------------------------ la revisión
def plazos_permitidos():
    """Plazos reales: los de las constantes más lo que diga la política de envíos y de devoluciones."""
    rangos, dias = set(PLAZOS_BASE), set(DIAS_BASE)
    for pol in ("shipping", "returns"):
        try:
            t = " ".join(Texto_de(os.path.join(ROOT, "policies", pol, "index.html")))
        except OSError:
            continue
        rangos |= {(int(a), int(b)) for a, b in RE_RANGO.findall(t)}
        dias |= {int(x) for x in RE_DENTRO.findall(t)}
    return rangos, dias


def Texto_de(ruta):
    return textos_html(open(ruta, encoding="utf-8").read())


def revisar_texto(texto, ruta, ctx, tipo="html"):
    """Lista de (regla, grave, fragmento, explicación) de un texto."""
    hallazgos = []
    for rid, grave, pat, expl in REGLAS:
        for m in pat.finditer(texto):
            frag = m.group(0).strip()
            if rid == "mejor_vendido" and ((tipo == "js" and texto.strip().lower() in ctx["etiquetas"]) or pieza_con_etiqueta(ruta, ctx["productos"])):
                continue
            if rid == "resenas" and frag.lower() in ("reviews",) and re.search(r"\b(?:we|will|to|to review|nuestro equipo)\b", texto[max(0, m.start() - 20):m.start()], re.I):
                continue
            ini = max(0, m.start() - 50)
            hallazgos.append((rid, grave, texto[ini:m.end() + 50].strip(), expl))
    for m in RE_RANGO.finditer(texto):
        par = (int(m.group(1)), int(m.group(2)))
        ctxt = texto[max(0, m.start() - 80):m.end() + 20]
        if par not in ctx["rangos"] and RE_CONTEXTO_ENVIO.search(ctxt):
            hallazgos.append(("plazo_distinto", False, ctxt.strip(), f"plazo {par[0]}-{par[1]} días distinto a los de la política"))
    for m in RE_DENTRO.finditer(texto):
        ctxt = texto[max(0, m.start() - 80):m.end() + 40]
        if int(m.group(1)) not in ctx["dias"] and RE_CONTEXTO_DEVOL.search(ctxt):
            hallazgos.append(("plazo_distinto", False, ctxt.strip(), f"plazo de {m.group(1)} días distinto al de la política (30 o 14)"))
    for m in RE_DESDE.finditer(texto):
        v = float(m.group(1).replace(",", "."))
        if ctx["precio_min"] and abs(v - ctx["precio_min"]) > 1.0:
            hallazgos.append(("precio_desde", False, texto[max(0, m.start() - 30):m.end() + 30].strip(),
                              f"«desde ${v:g}» no coincide con la pieza más barata (${ctx['precio_min']:.2f})"))
    for m in RE_DESCUENTO.finditer(texto):
        if ctx["descuento_max"] and int(m.group(1)) > ctx["descuento_max"]:
            hallazgos.append(("descuento_distinto", True, texto[max(0, m.start() - 30):m.end() + 30].strip(),
                              f"promete hasta {m.group(1)} % y la campaña llega a {ctx['descuento_max']} %"))
    return hallazgos


def contexto():
    pd = load_json("products.json", {})
    prods = pd.get("products", []) if isinstance(pd, dict) else []
    productos = {p["id"]: p for p in prods if p.get("id")}
    precios = [float((p.get("offer") or {}).get("price_usd") or p.get("price_usd") or 0) for p in prods
               if p.get("available") and not p.get("hidden") and p.get("price_usd")]
    cfg = load_json("config.json", {})
    descuentos = [int(c.get("discount_pct") or 0) for c in cfg.get("campaigns", []) if isinstance(c, dict)]
    rangos, dias = plazos_permitidos()
    return {"productos": productos, "etiquetas": etiquetas_reales(), "rangos": rangos, "dias": dias,
            "precio_min": min(precios) if precios else 0, "descuento_max": max(descuentos) if descuentos else 0}


def main():
    avisar = "--sin-aviso" not in sys.argv
    corregidos = {"archivos": 0, "fichas": 0}
    if "--no-corregir" not in sys.argv:
        for ruta, tipo in archivos():
            if corregir_archivo(ruta, tipo):
                corregidos["archivos"] += 1
        corregidos["fichas"] = corregir_productos()
    ctx = contexto()
    por_regla, revisados = {}, 0
    for ruta, tipo in archivos():
        try:
            crudo = open(ruta, encoding="utf-8").read()
        except OSError:
            continue
        revisados += 1
        textos = textos_js(crudo) if tipo == "js" else textos_html(crudo)
        rel = os.path.relpath(ruta, ROOT)
        for t in textos:
            for rid, grave, frag, expl in revisar_texto(html.unescape(t), ruta, ctx, tipo):
                r = por_regla.setdefault(rid, {"grave": grave, "explicacion": expl, "total": 0, "archivos": set(), "ejemplos": [], "claves": set()})
                clave = hashlib.sha1((rid + re.sub(r"\W+", "", frag.lower())).encode()).hexdigest()[:12]
                if clave in r["claves"]:
                    r["archivos"].add(rel)
                    continue
                r["claves"].add(clave)
                r["total"] += 1
                r["archivos"].add(rel)
                if len(r["ejemplos"]) < MAX_EJEMPLOS:
                    r["ejemplos"].append({"archivo": rel, "texto": frag[:160], "clave": clave})

    previo = set((load_json(NOMBRE + ".json", {}).get("detalle") or {}).get("claves_graves", []))
    claves_graves = set()
    nuevas = []
    for rid, r in por_regla.items():
        if r["grave"]:
            claves_graves |= {f"{rid}:{c}" for c in r["claves"]}
            nuevas += [(rid, e) for e in r["ejemplos"] if f"{rid}:{e['clave']}" not in previo]
    resumen = {rid: {"grave": r["grave"], "explicacion": r["explicacion"], "frases_distintas": r["total"],
                     "paginas": len(r["archivos"]), "ejemplos": r["ejemplos"]} for rid, r in sorted(por_regla.items())}
    graves = sum(r["total"] for r in por_regla.values() if r["grave"])
    avisos = sum(r["total"] for r in por_regla.values() if not r["grave"])
    metricas = {"textos_revisados": revisados, "promesas_graves": graves, "avisos": avisos,
                "corregidos_archivos": corregidos["archivos"], "corregidas_fichas": corregidos["fichas"]}
    guardar(NOMBRE, metricas, {"reglas": resumen, "claves_graves": sorted(claves_graves)})
    log(f"{revisados} páginas/textos revisados · {graves} promesas graves · {avisos} avisos · "
        f"corregidos {corregidos['archivos']} archivos y {corregidos['fichas']} fichas")

    partes = []
    if corregidos["archivos"] or corregidos["fichas"]:
        partes.append(f"Corregí solo el «envío a todo el mundo» en {corregidos['archivos']} páginas y {corregidos['fichas']} fichas.")
    if nuevas:
        partes.append("Promesas nuevas que la tienda no cumple:\n" + "\n".join(
            f"• {por_regla[rid]['explicacion']}: «{e['texto'][:90]}» ({e['archivo']})" for rid, e in nuevas[:4]))
    if partes:
        msg = "📝 Auditor de promesas de DAZMOND\n" + "\n".join(partes)
        print("[aviso] " + msg)
        if avisar:
            notify(msg)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        import traceback
        traceback.print_exc()
        sys.exit(0)
