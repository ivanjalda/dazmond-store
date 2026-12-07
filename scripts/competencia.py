#!/usr/bin/env python3
"""
Motor n.º 5: MEJORA DIARIA CON ESTUDIO DE LA COMPETENCIA (solo DAZMOND).

Una vez al día lee 2-3 páginas PÚBLICAS de la competencia real en EE. UU. (rotan, lista en
data/config.json -> competencia.urls), saca señales medibles con la librería estándar (título, oferta
del primer bloque, barra superior, llamadas a la acción, confianza, guía de tallas, menú, datos
estructurados, precio, idiomas), las compara con las de DAZMOND y pide a Gemini 3 mejoras concretas,
medibles y gratis. Guarda data/competencia.json (histórico de 30 días); mejora_web.py y reunion.py
lo leen como contexto. Reglas: solo HTML público, respeta robots.txt, 1 página por dominio y día,
nunca copia textos/logos/diseños, nunca promete lo que no hacemos, nada de precios.
"""

import json
import os
import re
import sys
import traceback
import urllib.parse
import urllib.request
import urllib.robotparser
from html.parser import HTMLParser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import NOW, ROOT, TODAY, envio_veraz, load_json, notify, save_json  # noqa: E402

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
POR_DIA = 3
MAX_BYTES = 1_500_000
CTA_RE = re.compile(r"\b(shop|buy|add to (bag|cart)|discover|explore|new arrivals|view all|sign up|subscribe|customi[sz]e|"
                    r"get started|order now|compra|comprar|descubre)\b", re.I)
TRUST = {
    "devoluciones": re.compile(r"free returns|easy returns|returns? (&|and) exchanges?|30[- ]day return|devoluci", re.I),
    "envio_gratis": re.compile(r"free (standard |express )?(shipping|delivery)|env[ií]o gratis", re.I),
    "pagos": re.compile(r"apple pay|paypal|klarna|afterpay|affirm|shop pay|visa|mastercard|amex|secure checkout|pago seguro", re.I),
    "opiniones": re.compile(r"reviews?|ratings?|trustpilot|opiniones|★|stars?", re.I),
    "garantia": re.compile(r"warranty|guarantee|garant[ií]a|lifetime", re.I),
}
TALLAS = re.compile(r"size (guide|chart)|fit guide|find your (size|fit)|gu[ií]a de tallas", re.I)
PRECIO = re.compile(r"(US\$|\$)\s?\d{1,3}(?:,\d{3})*(?:\.\d{2})?")


def log(m):
    print(f"[competencia] {m}", flush=True)


# ----------------------------------------------------------------- lectura de una página
class Extractor(HTMLParser):
    """Recorre el HTML una sola vez y junta las señales útiles."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.desc = ""
        self.lang = ""
        self.alts = set()
        self.jsonld = []
        self.stack = []          # etiquetas abiertas
        self.skip = 0            # dentro de script/style
        self.cur_script = None
        self.buf_script = []
        self.text = []           # (contexto, texto)
        self.links = 0
        self.nav_links = 0
        self.in_nav = 0
        self.btns = []
        self.top = []
        self.in_top = 0
        self.top_depth = 0
        self.h1 = []
        self.in_h1 = 0
        self.in_title = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = ((a.get("class") or "") + " " + (a.get("id") or "")).lower()
        if tag not in ("br", "img", "meta", "link", "input", "hr"):
            self.stack.append(tag)
        if tag == "html":
            self.lang = (a.get("lang") or "")[:10]
        elif tag == "title":
            self.in_title = True
        elif tag == "meta":
            n = (a.get("name") or a.get("property") or "").lower()
            if n in ("description", "og:description") and not self.desc:
                self.desc = (a.get("content") or "")[:300]
        elif tag == "link" and (a.get("rel") or "").lower() == "alternate" and a.get("hreflang"):
            self.alts.add(a["hreflang"].lower()[:8])
        elif tag in ("script", "style", "noscript"):
            self.skip += 1
            if tag == "script" and "ld+json" in (a.get("type") or "").lower():
                self.cur_script = True
                self.buf_script = []
        elif tag == "nav" or "main-nav" in cls or "navigation" in cls:
            self.in_nav += 1
        elif tag == "a":
            self.links += 1
            if self.in_nav:
                self.nav_links += 1
        elif tag == "h1":
            self.in_h1 += 1
        if any(k in cls for k in ("announcement", "topbar", "top-bar", "promo-bar", "utility-bar")) and not self.in_top:
            self.in_top = 1
            self.top_depth = len(self.stack)

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript") and self.skip:
            self.skip -= 1
            if tag == "script" and self.cur_script:
                self.jsonld.append("".join(self.buf_script))
                self.cur_script = None
        elif tag == "title":
            self.in_title = False
        elif tag == "nav" and self.in_nav:
            self.in_nav -= 1
        elif tag == "h1" and self.in_h1:
            self.in_h1 -= 1
        if tag in self.stack:
            while self.stack and self.stack.pop() != tag:
                pass
        if self.in_top and len(self.stack) < self.top_depth:
            self.in_top = 0

    def handle_data(self, data):
        if self.cur_script:
            self.buf_script.append(data)
            return
        if self.skip:
            return
        t = re.sub(r"\s+", " ", data).strip()
        if not t:
            return
        if self.in_title:
            self.title += t
            return
        if self.in_top and len(self.top) < 6:
            self.top.append(t[:120])
        if self.in_h1 and len(self.h1) < 3:
            self.h1.append(t[:120])
        if "a" in self.stack or "button" in self.stack:
            if CTA_RE.search(t) and len(t) <= 40 and len(self.btns) < 40:
                self.btns.append(t)
        self.text.append(t)


def tipos_jsonld(bloques):
    """Tipos de datos estructurados presentes (Product, Offer, Organization...)."""
    tipos = set()

    def walk(o):
        if isinstance(o, dict):
            t = o.get("@type")
            for x in (t if isinstance(t, list) else [t]):
                if x:
                    tipos.add(str(x))
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    for b in bloques:
        try:
            walk(json.loads(b))
        except ValueError:
            continue
    return sorted(tipos)[:12]


def extraer(html, url):
    """De un HTML saca las señales medibles. Nunca guarda textos largos (solo fragmentos cortos)."""
    p = Extractor()
    try:
        p.feed(html[:MAX_BYTES])
    except Exception as e:  # HTML roto: nos quedamos con lo leído
        log(f"HTML raro en {url}: {str(e)[:60]}")
    cuerpo = " ".join(p.text)
    primero = " ".join(p.h1 + [t for t in p.text if len(t) > 25][:3])[:240]
    precios = PRECIO.findall(cuerpo)
    ej = PRECIO.search(cuerpo)
    tipos = tipos_jsonld(p.jsonld)
    return {
        "url": url,
        "dominio": urllib.parse.urlparse(url).netloc.replace("www.", ""),
        "titulo": p.title[:120],
        "descripcion": p.desc[:200],
        "oferta_primer_bloque": primero,
        "barra_superior": p.top[:4],
        "llamadas_accion": sorted(set(b.lower() for b in p.btns))[:8],
        "confianza": {k: bool(r.search(cuerpo)) for k, r in TRUST.items()},
        "guia_tallas": bool(TALLAS.search(cuerpo)),
        "enlaces_menu": p.nav_links,
        "enlaces_totales": p.links,
        "datos_estructurados": tipos,
        "ficha_con_product_offer": ("Product" in tipos and "Offer" in tipos),
        "precio_visible": bool(ej),
        "formato_precio": ej.group(0)[:1] + "N.NN" if ej and "." in ej.group(0) else ("$N" if ej else ""),
        "idiomas": sorted(set([p.lang.lower()] if p.lang else []) | p.alts)[:8],
    }


# ----------------------------------------------------------------- red (con robots.txt)
def permitido(url):
    """True solo si robots.txt deja entrar. Si robots.txt no se puede leer (red), no se lee la página."""
    pu = urllib.parse.urlparse(url)
    rp = urllib.robotparser.RobotFileParser()
    try:
        req = urllib.request.Request(f"{pu.scheme}://{pu.netloc}/robots.txt", headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=8) as r:
            rp.parse(r.read(300_000).decode("utf-8", "ignore").splitlines())
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            return False
        return True  # sin robots.txt (404): permitido
    except Exception:
        return False
    return rp.can_fetch(UA, url) and rp.can_fetch("*", url)


def descargar(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html", "Accept-Language": "en-US,en;q=0.9"})
    with urllib.request.urlopen(req, timeout=10) as r:
        if "html" not in (r.headers.get("Content-Type") or ""):
            raise ValueError("no es HTML")
        raw = r.read(MAX_BYTES)
        cs = r.headers.get_content_charset() or "utf-8"
    return raw.decode(cs, "ignore")


def elegir(urls, hoy=None):
    """Rota 2-3 URL por día, como máximo una por dominio."""
    hoy = hoy or NOW
    n = len(urls)
    if not n:
        return []
    ini = (hoy.toordinal() * POR_DIA) % n
    out, doms = [], set()
    for i in range(n):
        u = urls[(ini + i) % n]
        d = urllib.parse.urlparse(u["url"] if isinstance(u, dict) else u).netloc.replace("www.", "")
        if d not in doms:
            doms.add(d)
            out.append(u)
        if len(out) >= POR_DIA:
            break
    return out


# ----------------------------------------------------------------- señales de DAZMOND
def nuestras_senales():
    """Lo que DAZMOND hace hoy: portada, textos de assets/app.js y una ficha /p/ si existe."""
    s = {"portada": {}, "ficha": {}, "politicas": {}}
    try:
        with open(os.path.join(ROOT, "index.html"), encoding="utf-8") as f:
            s["portada"] = extraer(f.read(), "dazmond.com")
    except Exception as e:
        log(f"no pude leer index.html: {str(e)[:60]}")
    try:
        with open(os.path.join(ROOT, "assets", "app.js"), encoding="utf-8") as f:
            js = f.read()
        s["textos_web"] = {
            "guia_tallas_y_calculadora": "fit_t" in js and "d_guide" in js,
            "texto_envio_devoluciones": "d_ship_t" in js,
            "idiomas": ["es", "en"] if re.search(r"\ben\s*:\s*\{", js) and re.search(r"\bes\s*:\s*\{", js) else [],
        }
    except Exception:
        pass
    pdir = os.path.join(ROOT, "p")
    if os.path.isdir(pdir):
        for d in sorted(os.listdir(pdir))[:1]:
            fp = os.path.join(pdir, d, "index.html")
            if os.path.exists(fp):
                with open(fp, encoding="utf-8") as f:
                    s["ficha"] = extraer(f.read(), f"dazmond.com/p/{d}/")
    s["verdad"] = ("Envío gratis incluido en el precio; confección bajo pedido 2-7 días laborables; entrega internacional con "
                   "seguimiento 5-15 días; NO hay devoluciones por cambio de opinión ni de talla; si llega dañada o equivocada, "
                   "reposición o reembolso en 30 días; envío a EE. UU., Canadá, Reino Unido, UE y otros países (no a todo el mundo).")
    return s


def resumen_senales(x):
    """Versión corta de una ficha de señales, para el prompt."""
    keep = ("dominio", "titulo", "oferta_primer_bloque", "barra_superior", "llamadas_accion", "confianza",
            "guia_tallas", "enlaces_menu", "datos_estructurados", "precio_visible", "idiomas")
    return {k: x.get(k) for k in keep if k in x}


# ----------------------------------------------------------------- IA
def pedir_mejoras(ours, comps):
    try:
        import ai_vision
    except Exception:
        return None
    if not ai_vision.ready():
        return None
    prompt = f"""Eres el analista de la tienda DAZMOND & Co. (moda de lujo americana por encargo, clientes de EE. UU., web en inglés y español).
Hoy has leído páginas públicas de competidores reales. Compara sus señales con las nuestras y propón EXACTAMENTE 3 mejoras
concretas, medibles y GRATIS que DAZMOND puede aplicar en su web (barra superior, portada, fichas, confianza, guía de tallas, datos
estructurados, menú...). Reglas: no copies textos, logos ni diseños de nadie; no prometas nada que no hagamos; nada de precios
ni descuentos; no gastar dinero. Lo que es VERDAD en DAZMOND: {ours.get('verdad')}
Nuestras señales: {json.dumps({k: (resumen_senales(v) if k in ('portada', 'ficha') and v else v) for k, v in ours.items() if k != 'verdad'}, ensure_ascii=False)[:3500]}
Competidores leídos hoy: {json.dumps([resumen_senales(c) for c in comps], ensure_ascii=False)[:5000]}
Responde SOLO JSON:
{{"comparacion":["3 frases cortas en español sencillo: en qué nos superan o les superamos"],
 "propuestas":[{{"mejora":"qué cambiar, en español sencillo","donde":"portada|barra|ficha|menu|confianza|tallas|datos","medida":"cómo se sabe que funcionó (número)","motivo":"qué señal real lo apoya"}}]}}"""
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.5, "responseMimeType": "application/json"}}
    return ai_vision.generate_json(body, 120)


def limpiar(res):
    """Valida lo que devuelve la IA: máx. 3 propuestas, textos cortos, sin promesas falsas ni precios."""
    out = {"comparacion": [], "propuestas": []}
    if not isinstance(res, dict):
        return out
    c = lambda s, n: re.sub(r"\s+", " ", envio_veraz(str(s or ""))).strip()[:n]
    out["comparacion"] = [c(x, 200) for x in (res.get("comparacion") or [])[:3] if x]
    for p in (res.get("propuestas") or [])[:3]:
        if not isinstance(p, dict) or not p.get("mejora"):
            continue
        txt = c(p["mejora"], 220)
        if re.search(r"[$€]\s?\d|\d\s?%|descuento|discount|price|precio|free returns|devoluci\w+ gratis", txt, re.I):
            continue  # nada de precios, descuentos ni devoluciones que no ofrecemos
        out["propuestas"].append({"mejora": txt, "donde": c(p.get("donde"), 20), "medida": c(p.get("medida"), 120),
                                  "motivo": c(p.get("motivo"), 160)})
    return out


# ----------------------------------------------------------------- contexto para otros motores
def contexto_ia(max_chars=900):
    """Resumen corto (para añadir al prompt de mejora_web y reunion). Cadena vacía si no hay datos."""
    try:
        d = load_json("competencia.json", {})
        if not d.get("propuestas") and not d.get("competidores"):
            return ""
        sen = "; ".join(
            f"{c.get('dominio')}: barra={'/'.join(c.get('barra_superior') or [])[:70] or '-'}, menu={c.get('enlaces_menu')}, "
            f"tallas={'si' if c.get('guia_tallas') else 'no'}, confianza={','.join(k for k, v in (c.get('confianza') or {}).items() if v) or '-'}"
            for c in (d.get("competidores") or [])[:3])
        prop = " | ".join(p.get("mejora", "") for p in (d.get("propuestas") or [])[:3])
        return (f"Estudio REAL de la competencia ({d.get('fecha')}): {sen}. "
                f"Mejoras propuestas (úsalas solo si encajan, sin copiar textos ni prometer lo que no hacemos): {prop}")[:max_chars]
    except Exception:
        return ""


# ----------------------------------------------------------------- principal
def main():
    cfg = load_json("config.json", {}).get("competencia") or {}
    if cfg.get("activo") is False:
        log("desactivado en config")
        return 0
    hist = load_json("competencia.json", {})
    if hist.get("fecha") == TODAY and os.environ.get("COMPETENCIA_YA") != "1":
        log("hoy ya se estudió la competencia")
        return 0
    urls = cfg.get("urls") or []
    leidas, saltadas = [], []
    for u in elegir(urls):
        url = u["url"] if isinstance(u, dict) else u
        try:
            if not permitido(url):
                saltadas.append({"url": url, "motivo": "robots.txt no lo permite o no se pudo comprobar"})
                log(f"saltada (robots): {url}")
                continue
            sig = extraer(descargar(url), url)
            sig["tipo"] = u.get("tipo", "portada") if isinstance(u, dict) else "portada"
            leidas.append(sig)
            log(f"leída: {url}")
        except Exception as e:
            saltadas.append({"url": url, "motivo": str(e)[:80]})
            log(f"no se pudo leer {url}: {str(e)[:80]}")
    if not leidas:
        log("hoy no se pudo leer ninguna página; se conserva lo anterior")
        return 0
    ours = nuestras_senales()
    prop = limpiar(pedir_mejoras(ours, leidas))
    previas = {p["mejora"] for d in (hist.get("historico") or []) for p in d.get("propuestas", [])}
    nuevas = [p for p in prop["propuestas"] if p["mejora"] not in previas]
    dia = {"fecha": TODAY, "competidores": leidas, "saltadas": saltadas,
           "comparacion": prop["comparacion"], "propuestas": prop["propuestas"]}
    historico = ((hist.get("historico") or []) + [{"fecha": TODAY, "propuestas": prop["propuestas"],
                                                   "dominios": [c["dominio"] for c in leidas]}])[-30:]
    save_json("competencia.json", {**dia, "nuestras": {"portada": resumen_senales(ours.get("portada") or {}),
                                                       "textos_web": ours.get("textos_web")}, "historico": historico})
    if nuevas:
        li = "\n".join("• " + p["mejora"] for p in nuevas[:3])
        notify(f"🔎 Competencia · {len(leidas)} webs estudiadas hoy ({', '.join(c['dominio'] for c in leidas)})\n"
               f"Ideas nuevas y gratis para DAZMOND:\n{li}\nLa mejora de la web las tiene en cuenta.")
    log(f"hecho: {len(leidas)} leídas, {len(nuevas)} propuestas nuevas")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        print(traceback.format_exc()[-800:])
        sys.exit(0)
