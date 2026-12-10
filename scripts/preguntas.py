#!/usr/bin/env python3
"""
DAZMOND — Preguntas frecuentes (/faq/ en inglés y /preguntas/ en español) con datos FAQPage para Google.

Las respuestas NO se inventan: se copian de lo que dicen de verdad las políticas ya escritas (policies/shipping,
returns, terms, contact) y de los textos del asistente de la web (assets/chat.js: cómo medirse, pagos, pedidos).
Si falta una fuente para una pregunta en un idioma, esa pregunta se omite (no se rellena con nada). Cuidado de las
prendas: hoy no hay un dato real en la tienda, así que no hay pregunta de cuidado (si algún día se añade, entra aquí).
Se reescriben en cada vuelta de feeds_and_pages.py, así que si cambia una política, cambian las respuestas;
data/preguntas.json guarda cuántas preguntas hay y si el contenido cambió respecto a la medida anterior.
Uso:  python3 scripts/preguntas.py      (reescribe las dos páginas con las políticas ya escritas)
"""

import hashlib
import html
import json
import os
import re
import shutil
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import ROOT, load_json, notify  # noqa: E402
from motores_util import guardar  # noqa: E402
from seo_util import contexto, esc, leer  # noqa: E402


def log(m):
    print(f"[preguntas] {m}", flush=True)


# ---------------------------------------------------------------- fuentes reales
def _texto(h):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h))).strip().replace(" ,", ",").replace(" .", ".").replace(" :", ":").replace(" ;", ";")


def politica(ruta):
    """Párrafos de una política ya escrita: {'en': [...], 'es': [...]} (la primera <h2> es inglés, la segunda español)."""
    pag = leer(ruta)
    out = {"en": [], "es": []}
    if not pag:
        return out
    m = re.search(r'<div class="editorial legal">(.*?)</div>\s*</section>', pag, re.S)
    cuerpo = m.group(1) if m else ""
    trozos = re.split(r"<h2>", cuerpo)[1:]
    if len(trozos) == 3:  # la página de contacto empieza con «About» y después trae contacto en inglés y en español
        trozos = trozos[1:]
    for lang, trozo in zip(("en", "es"), trozos):
        items = re.findall(r"<(?:p|li)>(.*?)</(?:p|li)>", trozo, re.S)
        out[lang] = [t for t in (_texto(i) for i in items) if t]
    return out


def _js(s):
    return s.replace("\\'", "'").replace("\\\\", "\\")


def chat_textos():
    """Textos del asistente (assets/chat.js) por idioma: respuestas a:{envio,pedido,devol,pago} y size:{tip,how[]}."""
    try:
        with open(os.path.join(ROOT, "assets", "chat.js"), encoding="utf-8") as f:
            src = f.read()
    except OSError:
        return {"en": {}, "es": {}}
    ie, ien, fin = src.find("\n    es: {"), src.find("\n    en: {"), src.find("/* ---------- Utilidades")
    bloques = {"es": src[ie:ien] if ie >= 0 and ien > ie else "", "en": src[ien:fin] if ien >= 0 and fin > ien else ""}
    lit = r"'((?:[^'\\]|\\.)*)'"
    out = {}
    for lang, b in bloques.items():
        d = {}
        ma = re.search(r"\ba:\s*\{(.*?)\n\s*\},\s*\n\s*size:", b, re.S)
        if ma:
            for k in ("envio", "pedido", "devol", "pago"):
                m = re.search(r"\b%s:\s*%s" % (k, lit), ma.group(1))
                if m:
                    d[k] = _js(m.group(1))
        ms = re.search(r"\bsize:\s*\{(.*?)\n\s*\},\s*\n\s*mail_subject", b, re.S)
        if ms:
            m = re.search(r"\btip:\s*%s" % lit, ms.group(1))
            if m:
                d["tip"] = _js(m.group(1))
            mh = re.search(r"\bhow:\s*\[(.*?)\]", ms.group(1), re.S)
            if mh:
                d["how"] = [_js(x) for x in re.findall(lit, mh.group(1))]
        out[lang] = d
    return out


def frases(texto):
    return [s for s in re.split(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÑ¿¡«])", texto) if s.strip()]


def buscar(paras, patron):
    """Primer párrafo que empieza como el patrón (la etiqueta en negrita de la política)."""
    for t in paras:
        if re.match(patron, t, re.I):
            return t
    return ""


def frase(paras, patron):
    for t in paras:
        for s in frases(t):
            if re.search(patron, s, re.I):
                return s
    return ""


def desde(texto, patron):
    m = re.search(patron, texto or "")
    return texto[m.start():] if m else ""


# ---------------------------------------------------------------- preguntas
# Cada pregunta: grupo, texto en inglés y español y una función que arma la respuesta (lista de párrafos) con lo real.
def preguntas(lang, S, C, R, T, K):
    """S/R/T/K = párrafos de envíos/devoluciones/condiciones/contacto en ese idioma; C = textos del asistente."""
    en = lang == "en"
    q = []

    def add(grupo, q_en, q_es, partes, enlace=None):
        partes = [p for p in partes if p]
        if partes:
            q.append({"grupo": grupo, "q": q_en if en else q_es, "a": partes, "enlace": enlace})

    ship = ("policies/shipping/", "Read the full shipping policy" if en else "Ver la política de envíos completa")
    ret = ("policies/returns/", "Read the full return policy" if en else "Ver la política de devoluciones completa")
    add("ship", "How much is shipping?", "¿Cuánto cuesta el envío?",
        [buscar(S, r"Free shipping|Envío gratis")], ship)
    add("ship", "How long does it take to receive my order?", "¿Cuánto tarda en llegar mi pedido?",
        [buscar(S, r"Production time|Confección"), buscar(S, r"Delivery time|Entrega")], ship)
    add("ship", "Which countries do you ship to?", "¿A qué países enviáis?",
        [desde(C.get("envio", ""), r"We ship to|Enviamos a") or buscar(S, r"Countries")], ship)
    add("ship", "What does made to order mean?", "¿Qué significa que se fabrica por encargo?",
        [frase(T, r"made to order|se fabrica tras"), buscar(S, r"Production time|Confección")], ship)
    add("order", "How can I track my order?", "¿Cómo sigo mi pedido?",
        [buscar(S, r"Tracking|Seguimiento")], ship)
    # lo único que dicen las políticas de las tallas: cada ficha lleva su guía (frase impersonal, igual en los dos idiomas)
    tallas_guia = ("Every piece has its own size guide on its product page." if en and frase(R, r"size guide")
                   else "Cada pieza tiene su guía de tallas en su página." if not en and frase(R, r"guía de tallas") else "")
    add("size", "How do I choose my size?", "¿Cómo elijo mi talla?",
        [tallas_guia] + ([C["tip"]] if C.get("tip") else []) + list(C.get("how", [])),
        ("shop/", "Browse the collection and open a piece for its size guide" if en else "Ver la tienda y abrir una pieza para su guía de tallas"))
    add("size", "Can I exchange an item if the size does not fit?", "¿Puedo cambiar una pieza si la talla no me queda bien?",
        [R[0] if R else ""], ret)
    add("returns", "What if my order arrives damaged, defective or wrong?", "¿Y si mi pedido llega dañado, defectuoso o equivocado?",
        [buscar(R, r"Damaged|Pieza dañada")], ret)
    add("returns", "When will I receive my refund?", "¿Cuándo recibo mi reembolso?",
        [buscar(R, r"Refunds|Los reembolsos")], ret)
    add("returns", "Do customers in the European Union have extra rights?", "¿Tienen derechos adicionales los clientes de la Unión Europea?",
        [buscar(R, r"European Union|Si resides en la Unión Europea")], ret)
    add("pay", "How can I pay, and is it secure?", "¿Cómo puedo pagar y es seguro?",
        [C.get("pago", "") or frase(T, r"Payment is processed|El pago lo procesa")], None)
    contacto = buscar(K, r"Email:|Escríbenos")
    tel = buscar(K, r"Phone:")
    add("order", "How can I contact DAZMOND & Co.?", "¿Cómo contacto con DAZMOND & Co.?",
        [contacto, tel], ("contact/", "Contact page" if en else "Página de contacto"))
    return q


GRUPOS = {
    "en": [("ship", "Shipping & delivery"), ("size", "Sizes & fit"), ("returns", "Returns & refunds"), ("pay", "Payments"), ("order", "Orders & contact")],
    "es": [("ship", "Envíos y plazos"), ("size", "Tallas y ajuste"), ("returns", "Cambios y devoluciones"), ("pay", "Pagos"), ("order", "Pedidos y contacto")],
}
TXT = {
    "en": {"h1": "Frequently Asked Questions", "title": "Frequently Asked Questions | DAZMOND & Co.",
           "desc": "Answers about shipping and delivery times, sizes, returns and refunds, payments and orders at DAZMOND & Co. Made to order, free tracked shipping.",
           "intro": "Everything about shipping, sizes, returns and payments, taken straight from our store policies."},
    "es": {"h1": "Preguntas frecuentes", "title": "Preguntas frecuentes | DAZMOND & Co.",
           "desc": "Respuestas sobre envíos y plazos, tallas, cambios y devoluciones, pagos y pedidos en DAZMOND & Co. Hecho por encargo, envío gratis con seguimiento.",
           "intro": "Todo sobre envíos, tallas, devoluciones y pagos, tomado tal cual de las políticas de la tienda."},
}


def datos_idioma(lang, chat):
    sh, rt, tm, ct = politica("policies/shipping"), politica("policies/returns"), politica("policies/terms"), politica("contact")
    return preguntas(lang, sh[lang], chat.get(lang, {}), rt[lang], tm[lang], ct[lang])


def cuerpo(lang, qs, up="/"):
    out = [f'<section class="lp-head"><p class="eyebrow">DAZMOND &amp; Co.</p><h1>{esc(TXT[lang]["h1"])}</h1>'
           f'<p class="muted lp-text">{esc(TXT[lang]["intro"])}</p></section>',
           '<style>.dz-faq{max-width:760px;margin:0 auto;padding:0 20px 44px}.dz-faq h2{font-size:13px;font-weight:500;letter-spacing:.18em;'
           'text-transform:uppercase;color:var(--gold);margin:34px 0 6px}.dz-faq h3{font-size:19px;font-weight:400;margin:22px 0 6px;overflow-wrap:anywhere}'
           '.dz-faq p{margin:0 0 8px;line-height:1.6;overflow-wrap:anywhere}.dz-faq .dz-mas{font-size:13px}.dz-faq a{text-decoration:underline;text-underline-offset:3px}</style>',
           '<div class="dz-faq">']
    for gid, gname in GRUPOS[lang]:
        mios = [x for x in qs if x["grupo"] == gid]
        if not mios:
            continue
        out.append(f"<h2>{esc(gname)}</h2>")
        for x in mios:
            out.append(f'<h3>{esc(x["q"])}</h3>' + "".join(f"<p>{esc(p)}</p>" for p in x["a"]))
            if x["enlace"]:
                out.append(f'<p class="dz-mas"><a href="/{x["enlace"][0]}">{esc(x["enlace"][1])}</a></p>')
    out.append("</div>")
    return "".join(out)


def json_ld(lang, qs, canon):
    return {"@context": "https://schema.org", "@type": "FAQPage", "url": canon, "inLanguage": lang,
            "mainEntity": [{"@type": "Question", "name": x["q"],
                            "acceptedAnswer": {"@type": "Answer", "text": " ".join(x["a"])}} for x in qs]}


def write_preguntas(show=None, site=None):
    """Escribe /faq/ y /preguntas/. Devuelve las direcciones para el mapa del sitio ([] si no hay ninguna pregunta)."""
    if site is None:
        show, site, _fe = contexto()
    import feeds_and_pages as fe
    chat = chat_textos()
    por_idioma = {l: datos_idioma(l, chat) for l in ("en", "es")}
    urls = []
    if not all(por_idioma.values()):
        log("sin textos de las políticas: se dejan las preguntas como estaban")
        return urls
    for folder in ("faq", "preguntas"):
        shutil.rmtree(os.path.join(ROOT, folder), ignore_errors=True)
    for lang, folder, otra in (("en", "faq", "preguntas"), ("es", "preguntas", "faq")):
        canon, alt = f"{site}/{folder}/", f"{site}/{otra}/"
        qs = por_idioma[lang]
        pag = fe.landing_shell(lang, TXT[lang]["title"], TXT[lang]["desc"], canon, alt, cuerpo(lang, qs), json_ld(lang, qs, canon))
        os.makedirs(os.path.join(ROOT, folder), exist_ok=True)
        with open(os.path.join(ROOT, folder, "index.html"), "w", encoding="utf-8") as f:
            f.write(pag)
        urls.append(canon)
    guardar_estado(por_idioma)
    return urls


def guardar_estado(por_idioma):
    huella = hashlib.sha256(json.dumps(por_idioma, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
    previo = load_json("preguntas.json", {}).get("detalle", {}).get("huella")
    guardar("preguntas", {"preguntas_en": len(por_idioma["en"]), "preguntas_es": len(por_idioma["es"]),
                          "contenido_cambiado": int(bool(previo) and previo != huella)}, {"huella": huella})


def main():
    urls = write_preguntas()
    log(f"{len(urls)} páginas escritas")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        notify("❓ Preguntas frecuentes: el motor ha fallado esta vez; las páginas siguen como estaban. Lo reintento en la próxima vuelta.")
        sys.exit(0)
