"""OLA 150 · parte 3 — CALIDAD TÉCNICA, CONFIANZA y SALUD DEL DOMINIO. Solo leen y proponen: nada se aplica solo desde aquí."""
import collections
import os
import re
import socket
import ssl
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse

from nucleo import HOY, NOW, catalogo, doh, fichas_html, http, leer, marca, meta_de, motor, otras_html, r, ruta, sitio, tabla, todas
from m_x1 import _csv  # noqa: F401  (reutiliza el lector de CSV por si hace falta)

ES, GU, O = "escaparate", "guardia", "observatorio"


def _url_esperada(rel):
    d = rel[: -len("index.html")] if rel.endswith("index.html") else rel
    return sitio() + ("/" + d if d else "/")


@motor("canonicales", ES, "Auditor de direcciones canónicas", "Comprueba que cada página tiene una canonical absoluta, https, de su propio dominio y que apunta a sí misma; detecta canonicales compartidas por varias páginas y páginas con noindex que siguen en el mapa del sitio.",
       "todas las páginas propias + sitemap.xml", "diario", ventas=False)
def canonicales():
    mal, comp = [], collections.defaultdict(list)
    dom = urlparse(sitio()).netloc
    for rel, h in todas().items():
        c = meta_de(h)["canon"]
        if not c:
            mal.append((rel, "sin canonical"))
            continue
        pu = urlparse(c)
        if pu.scheme != "https" or pu.netloc != dom:
            mal.append((rel, f"dominio/esquema raro: {c[:50]}"))
        elif rel != "index.html" and c != _url_esperada(rel) and not rel.startswith(("es/",)):
            mal.append((rel, "no apunta a sí misma"))
        comp[c].append(rel)
    dup = {c: v for c, v in comp.items() if len(v) > 1}
    mapa = leer("sitemap.xml", "", texto=True) or ""
    noindex_en_mapa = [rel for rel, h in todas().items() if re.search(r'name="robots" content="[^"]*noindex', h) and _url_esperada(rel) in mapa]
    return r(f"{len(mal)} páginas con canonical dudosa, {len(dup)} canonicales compartidas y {len(noindex_en_mapa)} páginas noindex dentro del mapa del sitio.", [f"Revisar canonical de {mal[0][0]} ({mal[0][1]})"] if mal else [],
             {"dudosas": len(mal), "compartidas": len(dup), "noindex_en_mapa": len(noindex_en_mapa)}, tabla(["Página", "Problema"], mal[:10]))


@motor("contenido_fino", ES, "Detector de contenido escaso", "Localiza fichas con descripción de menos de 30 palabras y páginas de búsqueda con poco texto visible: Google las considera de poco valor y no las muestra.",
       "catálogo (descripciones) + páginas de búsqueda", "semanal", ventas=False)
def contenido_fino():
    cortas = [p for p in catalogo() if len((p["desc_en"] or "").split()) < 30]
    pob = []
    for rel, h in otras_html().items():
        if re.match(r"(shop|tienda|find|colecciones|collections|gifts|regalos)/[^/]+/index\.html$", rel):
            t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<script.*?</script>|<style.*?</style>", " ", h)))
            if len(t.split()) < 120:
                pob.append((rel, len(t.split())))
    pob.sort(key=lambda x: x[1])
    return r(f"{len(cortas)} fichas con descripción <30 palabras y {len(pob)} páginas de búsqueda con <120 palabras visibles.", [f"Ampliar la descripción de «{cortas[0]['name_en']}»"] if cortas else [], {"fichas_cortas": len(cortas), "paginas_pobres": len(pob)},
             tabla(["Página", "Palabras"], pob[:10]))


@motor("profundidad_clics", ES, "Medidor de profundidad de clics", "Recorre los enlaces del HTML desde la portada y mide a cuántos clics está cada página (lo ideal es ≤3); lista las que solo se alcanzan por el mapa del sitio o por JavaScript.",
       "todas las páginas propias", "semanal", ventas=False, pesado=True)
def profundidad_clics():
    paginas = todas()
    rutas = {("/" + k[: -len("index.html")]) if k != "index.html" else "/": k for k in paginas}
    prof = {"/": 0}
    cola = ["/"]
    while cola:
        u = cola.pop(0)
        h = paginas.get(rutas.get(u, ""), "")
        for href in set(re.findall(r'href="([^"#?]+)', h)):
            if href.startswith(("mailto:", "tel:", "javascript:")):
                continue
            full = urljoin(sitio() + u, href)
            if not full.startswith(sitio()):
                continue
            dest = full[len(sitio()):] or "/"
            if "." not in dest.rsplit("/", 1)[-1] and not dest.endswith("/"):
                dest += "/"
            if dest in rutas and dest not in prof:
                prof[dest] = prof[u] + 1
                cola.append(dest)
    sin = [u for u in rutas if u not in prof]
    prof3 = sum(1 for v in prof.values() if v > 3)
    dist = collections.Counter(prof.values())
    return r(f"{len(prof)} de {len(rutas)} páginas se alcanzan por enlaces HTML; {prof3} a más de 3 clics y {len(sin)} solo por el mapa del sitio o JavaScript.", [f"Enlazar desde categorías las {len(sin)} páginas no alcanzables"] if len(sin) > 20 else [],
             {"alcanzables": len(prof), "total": len(rutas), "mas_de_3": prof3, "sin_ruta": len(sin), "distribucion": dict(dist), "ejemplos": sin[:10]}, tabla(["Clics", "Páginas"], sorted(dist.items())))


@motor("anclas_internas", ES, "Revisor de textos de enlace", "Revisa el texto de los enlaces internos: enlaces vacíos, «click here»/«aquí»/«read more» y enlaces con solo una imagen sin texto alternativo; el texto del enlace es una señal de posicionamiento.",
       "todas las páginas propias", "semanal", ventas=False)
def anclas_internas():
    gen, vacios, tot = collections.Counter(), 0, 0
    for rel, h in todas().items():
        for a, txt in re.findall(r"<a\b([^>]*)>(.*?)</a>", h, re.S):
            if 'href="' not in a or re.search(r'href="(?:https?://(?!%s)|mailto:|#)' % re.escape(sitio().split("//")[1]), a):
                continue
            tot += 1
            t = re.sub(r"<[^>]+>", " ", txt).strip().lower()
            if not t and not re.search(r'aria-label="[^"]+"|alt="[^"]+"|data-i18n', a + txt):
                vacios += 1
            elif t in ("click here", "here", "read more", "more", "aquí", "aqui", "ver más", "link"):
                gen[t] += 1
    return r(f"{tot} enlaces internos revisados: {vacios} sin texto ni etiqueta y {sum(gen.values())} con texto genérico.", [f"Cambiar {sum(gen.values())} enlaces «{gen.most_common(1)[0][0]}» por texto descriptivo"] if gen else [], {"revisados": tot, "vacios": vacios, "genericos": dict(gen)})


@motor("lazy_dimensiones", ES, "Auditor de carga de imágenes", "Revisa que las imágenes tengan ancho y alto (evita saltos de diseño), que la imagen principal NO sea de carga diferida y que las demás sí lo sean; es lo que más pesa en la velocidad que mide Google.",
       "fichas y páginas de búsqueda", "semanal", ventas=False, pesado=True)
def lazy_dimensiones():
    sin_dim = lazy_primera = sin_lazy = tot = 0
    paginas = 0
    for rel, h in todas().items():
        imgs = re.findall(r"<img\b[^>]*>", h)
        if not imgs:
            continue
        paginas += 1
        for i, im in enumerate(imgs):
            tot += 1
            if not (re.search(r'\bwidth="\d+', im) and re.search(r'\bheight="\d+', im)):
                sin_dim += 1
            if i == 0 and 'loading="lazy"' in im:
                lazy_primera += 1
            if i > 1 and 'loading="lazy"' not in im:
                sin_lazy += 1
    return r(f"{tot} imágenes en {paginas} páginas: {sin_dim} sin ancho/alto, {lazy_primera} páginas con la imagen principal en carga diferida y {sin_lazy} imágenes secundarias sin lazy.",
             [x for x in (f"Poner width/height a {sin_dim} imágenes (generador)" if sin_dim else "", f"Quitar loading=lazy de la imagen principal en {lazy_primera} páginas" if lazy_primera else "") if x], {"imagenes": tot, "sin_dimensiones": sin_dim, "principal_lazy": lazy_primera, "secundarias_sin_lazy": sin_lazy})


@motor("render_bloqueante", ES, "Auditor de recursos que bloquean la carga", "Cuenta los scripts sin defer/async en la cabecera, las hojas de estilo y las fuentes externas de cada tipo de página; lo que bloquea el pintado retrasa lo que ve el cliente.",
       "portada, categorías y fichas", "semanal", ventas=False)
def render_bloqueante():
    tipos = collections.defaultdict(lambda: collections.Counter())
    n_ = collections.Counter()
    for rel, h in todas().items():
        t = "ficha" if rel.startswith("p/") else ("portada" if rel == "index.html" else "otra")
        n_[t] += 1
        cab = h.split("</head>")[0]
        tipos[t]["scripts sin defer"] += len([s for s in re.findall(r"<script\b[^>]*\bsrc=[^>]*>", cab) if "defer" not in s and "async" not in s])
        tipos[t]["hojas de estilo"] += len(re.findall(r'<link[^>]+rel="stylesheet"', cab))
        tipos[t]["fuentes externas"] += len(re.findall(r'fonts\.googleapis\.com/css', cab))
    filas = [(t, n_[t], round(v["scripts sin defer"] / n_[t], 2), round(v["hojas de estilo"] / n_[t], 1), round(v["fuentes externas"] / n_[t], 1)) for t, v in tipos.items()]
    mal = sum(v["scripts sin defer"] for v in tipos.values())
    return r(f"{mal} scripts bloqueantes en la cabecera; media de hojas de estilo por ficha: {next((f[3] for f in filas if f[0] == 'ficha'), 0)}.", ["Añadir defer a los scripts de la cabecera"] if mal else [], {"filas": filas}, tabla(["Tipo", "Páginas", "Scripts sin defer/pág.", "Hojas CSS/pág.", "Fuentes ext./pág."], filas))


@motor("aria_estructura", GU, "Auditor de estructura accesible", "Revisa idioma de la página, un solo h1, saltos de nivel en los títulos, botones y enlaces sin nombre accesible, campos de formulario sin etiqueta e identificadores repetidos; complementa al revisor de contraste.",
       "todas las páginas propias", "semanal", ventas=False, pesado=True)
def aria_estructura():
    c = collections.Counter()
    for rel, h in todas().items():
        if not re.search(r"<html[^>]+lang=", h):
            c["sin lang"] += 1
        niveles = [int(x) for x in re.findall(r"<h([1-6])[ >]", h)]
        if niveles.count(1) > 1:
            c["varios h1"] += 1
        if any(b - a > 1 for a, b in zip(niveles, niveles[1:])):
            c["salto de títulos"] += 1
        for b in re.findall(r"<button\b([^>]*)>(.*?)</button>", h, re.S):
            if not re.sub(r"<[^>]+>", "", b[1]).strip() and "aria-label" not in b[0] and "title=" not in b[0] and "data-i18n" not in b[0]:
                c["botón sin nombre"] += 1
        for i in re.findall(r"<input\b[^>]*>", h):
            if 'type="hidden"' not in i and 'type="submit"' not in i and "aria-label" not in i and "placeholder" not in i and "id=" not in i:
                c["campo sin etiqueta"] += 1
        ids = re.findall(r'\bid="([^"]+)"', h)
        if len(ids) != len(set(ids)):
            c["ids repetidos"] += 1
    return r(f"Estructura accesible: {dict(c)}." if c else "Sin fallos de estructura accesible detectados.", [f"Corregir «{k}» en {v} páginas" for k, v in c.most_common(2)], {"fallos": dict(c)})


@motor("assets_locales_peso", ES, "Pesador de archivos propios", "Pesa todo lo que la web sirve desde assets/ (imágenes, scripts, hojas, fuentes) y lista los archivos de más de 150 KB y las imágenes que no son webp/avif; velocidad real para el cliente móvil.",
       "assets/", "semanal", ventas=False)
def assets_locales_peso():
    grandes, total, por_tipo = [], 0, collections.Counter()
    for d, _, fs in os.walk(ruta("assets")):
        for f in fs:
            p = os.path.join(d, f)
            tam = os.path.getsize(p)
            total += tam
            ext = f.rsplit(".", 1)[-1].lower()
            por_tipo[ext] += tam
            if tam > 150_000 and ext not in ("mp4", "webm"):
                grandes.append((os.path.relpath(p, ruta(".")), round(tam / 1024), ext))
    grandes.sort(key=lambda x: -x[1])
    return r(f"assets/ pesa {total / 1e6:.1f} MB; {len(grandes)} archivos de más de 150 KB (mayor: {grandes[0][0]} {grandes[0][1]} KB)." if grandes else f"assets/ pesa {total / 1e6:.1f} MB y ningún archivo supera 150 KB.",
             [f"Comprimir {grandes[0][0]} ({grandes[0][1]} KB)"] if grandes else [], {"total_mb": round(total / 1e6, 1), "grandes": grandes[:20], "por_tipo_kb": {k: round(v / 1024) for k, v in por_tipo.most_common(8)}}, tabla(["Archivo", "KB", "Tipo"], grandes[:10]))


@motor("promesas_coherencia", GU, "Auditor de coherencia de promesas", "Extrae todos los plazos en días («5 to 15 business days», «30 days») que aparecen en páginas y textos de la web y los compara con los plazos oficiales de la marca: una promesa distinta en otra página es un problema legal y de confianza.",
       "páginas + assets/app.js + marca", "semanal", ventas=False)
def promesas_coherencia():
    m = marca()
    oficial = {tuple(int(x) for x in mm) for mm in re.findall(r"(\d+)\s*(?:to|-|–)\s*(\d+)", m["faq_envio"])}
    textos = {k: re.sub(r"<[^>]+>", " ", h) for k, h in todas().items() if k.startswith(("policies", "about", "contact", "faq", "index"))}
    textos["assets/app.js"] = leer("assets/app.js", "", texto=True) or ""
    rangos = collections.defaultdict(set)
    for k, t in textos.items():
        for mm in re.finditer(r"(\d{1,2})\s*(?:to|-|–|a)\s*(\d{1,2})\s*(?:business\s*|working\s*|hábiles\s*|laborables\s*)?(?:days|días|dias)", t, re.I):
            if re.search(r"refund|reembols", t[max(0, mm.start() - 90):mm.start()], re.I):
                continue  # los plazos de reembolso son otra promesa distinta a la de entrega
            rangos[(int(mm.group(1)), int(mm.group(2)))].add(k)
    fuera = {k: sorted(v)[:3] for k, v in rangos.items() if oficial and k not in oficial}
    return r(f"{len(rangos)} plazos distintos en la web; {len(fuera)} no coinciden con los oficiales {sorted(oficial)}." if oficial else "La marca no define plazos numéricos.", [f"Unificar el plazo {k[0]}-{k[1]} días en {v[0]}" for k, v in list(fuera.items())[:2]], {"plazos": {f"{a}-{b}": sorted(v)[:4] for (a, b), v in rangos.items()}, "oficial": sorted(oficial)},
             tabla(["Plazo (días)", "Dónde aparece", "¿Oficial?"], [(f"{a}-{b}", ", ".join(sorted(v)[:2]), "sí" if (a, b) in oficial else "NO") for (a, b), v in rangos.items()]))


REQ = {"policies/returns": ["30", "refund|replace", "damaged|defective", "contact|email"], "policies/shipping": ["tracking|tracked", "business days|days", "free|shipping"], "policies/privacy": ["cookies|analytics", "stripe", "rights|delete|access", "contact|email"],
       "policies/terms": ["new mexico|governing law|jurisdiction", "community16|company", "liability|warranty"], "policies/cookies": ["cookies", "analytics|essential"]}


@motor("politicas_checklist", GU, "Revisor de las políticas legales", "Comprueba que cada política (devoluciones, envío, privacidad, términos, cookies) contiene los apartados mínimos que esperan Stripe, Google Merchant y la ley (plazos, reembolso, terceros, derechos, ley aplicable). No da asesoría legal: señala lo que falta.",
       "policies/*/index.html", "semanal", ventas=False)
def politicas_checklist():
    filas, faltas = [], 0
    for k, claves in REQ.items():
        h = todas().get(f"{k}/index.html", "")
        t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h)).lower()
        f = [c for c in claves if not re.search(c, t)]
        faltas += len(f) + (1 if not h else 0)
        filas.append((k, "falta la página" if not h else ("completa" if not f else "falta: " + "; ".join(f))))
    return r(f"{len(filas)} políticas revisadas; apartados que faltan: {faltas}.", [f"Completar {k}: {e}" for k, e in filas if e != "completa"][:3], {"filas": filas}, tabla(["Política", "Estado"], filas),
             dueno=["Revisar con asesoría legal los apartados que faltan en las políticas"] if faltas else [])


@motor("certificado_tls", GU, "Vigilante del certificado de seguridad", "Se conecta al dominio y calcula cuántos días le quedan al certificado HTTPS y quién lo emite; un certificado caducado muestra un aviso rojo y para las ventas.",
       "conexión TLS al dominio", "diario", ventas=False)
def certificado_tls():
    dom = urlparse(sitio()).netloc
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((dom, 443), timeout=8) as s, ctx.wrap_socket(s, server_hostname=dom) as t:
            cert = t.getpeercert()
        fin = datetime.strptime(cert["notAfter"], "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
        dias = (fin - NOW).days
        emisor = dict(x[0] for x in cert["issuer"]).get("organizationName", "?")
        return r(f"Certificado de {dom}: {dias} días restantes (emisor {emisor}).", [f"Renovar el certificado de {dom} (quedan {dias} días)"] if dias < 14 else [], {"dias": dias, "emisor": emisor, "vence": fin.strftime("%Y-%m-%d")}, dueno=[f"El certificado de {dom} caduca en {dias} días"] if dias < 7 else [])
    except Exception as e:
        return r(f"Sin conexión TLS en esta vuelta ({type(e).__name__}); se reintenta mañana.", [], {"sin_red": True})


@motor("dominio_salud", GU, "Vigilante del dominio y su DNS", "Consulta el DNS público y comprueba que el dominio apunta a GitHub Pages (4 direcciones A), que www redirige al dominio principal por CNAME y que existe el archivo CNAME en el repositorio.",
       "DNS público + archivo CNAME", "semanal", ventas=False)
def dominio_salud():
    dom = urlparse(sitio()).netloc
    a = doh(dom, "A")
    if a is None:
        return r("Sin acceso al DNS público en esta vuelta.", [], {"sin_red": True})
    pages = {"185.199.108.153", "185.199.109.153", "185.199.110.153", "185.199.111.153"}
    www = doh(f"www.{dom}", "CNAME") or []
    cname_archivo = (leer("CNAME", "", texto=True) or "").strip()
    chk = {"A apunta a GitHub Pages": bool(set(a) & pages), "las 4 direcciones A": pages <= set(a), "www tiene CNAME": bool(www), "archivo CNAME correcto": cname_archivo == dom}
    falta = [k for k, v in chk.items() if not v]
    return r(f"DNS de {dom}: {len(chk) - len(falta)}/{len(chk)}; falta: {', '.join(falta) or 'nada'}.", [f"DNS: {k}" for k in falta[:2]], {"a": a, "www": www, "comprobaciones": chk}, tabla(["Comprobación", "Resultado"], [(k, "sí" if v else "NO") for k, v in chk.items()]), dueno=[f"En Cloudflare corregir el DNS: {', '.join(falta)}"] if falta else [])


@motor("seguridad_cabeceras", GU, "Revisor de cabeceras de seguridad", "Pide la portada en vivo y comprueba HTTPS con HSTS, tipo de contenido y las etiquetas meta de política de referencia; GitHub Pages no permite cabeceras propias, así que lista lo que sí se puede hacer en la propia página.",
       "petición HTTPS a la portada", "semanal", ventas=False)
def seguridad_cabeceras():
    rr = http(sitio() + "/", 10)
    if not rr["estado"]:
        return r("Sin red hacia el dominio en esta vuelta.", [], {"sin_red": True})
    cab = {k.lower(): v for k, v in rr["cab"].items()}
    idx = todas().get("index.html", "")
    chk = {"responde 200 por HTTPS": rr["estado"] == 200, "HSTS (Strict-Transport-Security)": "strict-transport-security" in cab, "tipo de contenido html": "text/html" in cab.get("content-type", ""), "meta referrer": 'name="referrer"' in idx,
           "tiempo de respuesta < 1500 ms": rr["ms"] < 1500}
    falta = [k for k, v in chk.items() if not v]
    return r(f"Cabeceras de {urlparse(sitio()).netloc}: {len(chk) - len(falta)}/{len(chk)}; falta: {', '.join(falta) or 'nada'}.", [f"Añadir «{k}» en la portada" for k in falta if k == "meta referrer"], {"comprobaciones": chk, "ms": rr["ms"]}, tabla(["Comprobación", "Resultado"], [(k, "sí" if v else "NO") for k, v in chk.items()]))


@motor("hreflang_pares", ES, "Auditor de pares de idioma", "Comprueba que cada página con alternativas hreflang (en, es, x-default) las declara con direcciones absolutas, que la versión en inglés coincide con la canonical y que las alternativas locales existen y se enlazan de vuelta.",
       "todas las páginas con hreflang", "semanal", ventas=False, pesado=True)
def hreflang_pares():
    n_, mal = 0, []
    paginas = todas()
    for rel, h in paginas.items():
        alts = re.findall(r'<link rel="alternate" hreflang="([^"]+)" href="([^"]+)"', h)
        if not alts:
            continue
        n_ += 1
        d = dict(alts)
        canon = meta_de(h)["canon"]
        if not {"en", "es", "x-default"} <= set(d):
            mal.append((rel, "faltan idiomas"))
        elif not all(v.startswith("https://") for v in d.values()):
            mal.append((rel, "alternativa no absoluta"))
        elif rel.startswith("p/") and d["en"] != canon:
            mal.append((rel, "en ≠ canonical"))
        else:
            local = urlparse(d["es"]).path.strip("/") + "/index.html"
            if local in paginas and local != rel:
                back = dict(re.findall(r'<link rel="alternate" hreflang="([^"]+)" href="([^"]+)"', paginas[local]))
                if back.get("en", "").rstrip("/") != d["en"].rstrip("/"):
                    mal.append((rel, "la versión es no enlaza de vuelta"))
    return r(f"{n_} páginas con hreflang; {len(mal)} con problemas." if n_ else "Ninguna página declara hreflang.", [f"Corregir hreflang en {mal[0][0]} ({mal[0][1]})"] if mal else [], {"paginas": n_, "problemas": len(mal)}, tabla(["Página", "Problema"], mal[:10]))
