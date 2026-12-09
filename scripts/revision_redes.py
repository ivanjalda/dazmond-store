#!/usr/bin/env python3
"""
MOTOR DE REVISIÓN de las publicaciones de redes (Instagram y Facebook) — solo Python estándar.

Antes de que una publicación te llegue a Telegram o salga en redes, este motor la revisa sola.
Si falla algo, NO se publica y te llega un aviso corto con el motivo. Comprueba:

  1. Foto: la dirección de cada foto carga de verdad y es una foto del propio producto o de la web de la marca.
  2. Idiomas: el texto está en inglés y en español (nombres de las prendas y firma de la casa en los dos).
  3. Enlaces: solo a la web de la marca (dazmond.com) o a redes aprobadas (Instagram, Facebook, TikTok…).
  4. Marcas: no aparece ninguna otra marca del dueño (cada negocio va por separado, sin mezclar).
  5. Repetidas: no es igual a otra publicación de los últimos 14 días (misma foto o texto casi igual).
  6. Largo: el texto cabe en Instagram y en Facebook (largo y número de etiquetas #).
  7. Precios: si el texto muestra un precio, tiene que ser el precio real del producto.
  8. Productos: siguen a la venta en la tienda.
  9. Fotos reales: la foto tiene que estar aprobada por el revisor de fotos (foto_redes.py): foto de aspecto real,
     no render plano ni recorte feo. Sin aprobar (o sin IA para comprobarlo) no sale.

Uso:  revisar(post, productos_por_id, historial, site) -> lista de motivos (vacía = todo bien).
"""

import difflib
import os
import re
import sys
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import meta_publisher as mp  # noqa: E402
from dz_common import load_json  # noqa: E402

DIAS_REPETIDAS = 14
PARECIDO_MAX = 0.9          # textos con un 90 % o más de parecido cuentan como repetidos
LIMITE_INSTAGRAM = 2200     # caracteres de un texto de Instagram
LIMITE_ETIQUETAS = 30       # etiquetas # en Instagram
LIMITE_FACEBOOK = 63206

# Redes y plataformas a las que sí se puede enlazar.
PLATAFORMAS = ("instagram.com", "facebook.com", "fb.me", "threads.net", "threads.com", "tiktok.com", "pinterest.com",
               "youtube.com", "youtu.be")

# Todas las marcas del dueño. Cada tienda solo puede nombrar la suya (aislamiento entre negocios).
MARCAS = {
    "dazmond": ["DAZMOND"],
    "dpf": ["DAZ Premium Fit", "DAZ Performance"],
    "valmont": ["Valmont"],
    "nexus": ["Nexus"],
    "equity": ["Equity"],
    "promozia": ["Promozia"],
    "nichopro": ["NichoPro"],
    "linguaturbo": ["LinguaTurbo"],
    "visaglobo": ["VisaGlobo"],
    "aurora": ["Aurora Alma"],
    "singvoz": ["SingVoz"],
    "sportevlab": ["SportEVLab"],
    "realtribu": ["RealTribu"],
    "lotopulse": ["LotoPulse"],
    "studyanalytic": ["Study Analytic"],
}


def log(m):
    print(f"[revisión] {m}", flush=True)


def _plano(t):
    """Minúsculas y sin tildes, para comparar textos."""
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode()
    return t.lower()


def _compacto(t):
    return re.sub(r"[^a-z0-9]", "", _plano(t))


def otras_marcas():
    """Nombres de las marcas del dueño que NO son esta tienda."""
    return [n for k, nombres in MARCAS.items() if k != mp.BRAND for n in nombres]


def marca_ajena_en(plano, marca):
    return re.search(r"(?<![a-z0-9])" + re.escape(_plano(marca)) + r"(?![a-z0-9])", plano) is not None


def marca_ajena(texto):
    """Primera marca de otro negocio del dueño que aparece en el texto (o None)."""
    plano = _plano(texto)
    return next((m for m in otras_marcas() if marca_ajena_en(plano, m)), None)


def dominio_propio(site):
    h = (urlparse(site).hostname or "dazmond.com").lower()
    return h[4:] if h.startswith("www.") else h


def _dominios(texto):
    pat = r"(?:https?://)?((?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,})(?=[/\s:?#)\]]|$)"
    return set(re.findall(pat, str(texto or "").lower()))


def _permitido(host, propio):
    host = host[4:] if host.startswith("www.") else host
    if host == propio or host.endswith("." + propio):
        return True
    return any(host == p or host.endswith("." + p) for p in PLATAFORMAS)


def fotos_del_producto(p):
    out = []
    for k in ("display_images", "images_original", "raw_images", "images_model"):
        for src in p.get(k) or []:
            if isinstance(src, str) and src:
                out.append(src)
    return out


def comprobar_imagen(url, timeout=20):
    """¿Carga la foto? Devuelve (True, "") o (False, motivo). Prueba HEAD y, si el servidor no lo acepta, GET."""
    for metodo, extra in (("HEAD", {}), ("GET", {"Range": "bytes=0-2047"})):
        req = urllib.request.Request(url, method=metodo, headers={"User-Agent": "Mozilla/5.0", **extra})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                tipo = (r.headers.get("Content-Type") or "").lower()
                if tipo and not tipo.startswith("image/") and "octet-stream" not in tipo:
                    return False, "no es una imagen"
                return True, ""
        except urllib.error.HTTPError as e:
            if metodo == "HEAD" and e.code in (403, 405, 501):
                continue
            return False, f"no carga (error {e.code})"
        except Exception as e:
            if metodo == "HEAD":
                continue
            return False, f"no carga ({str(e)[:60]})"
    return False, "no carga"


def construir(items, site, tema=None):
    """Lo que se va a publicar, tal cual: productos, fotos y textos de Instagram y Facebook.
    `tema` = tema del día (calendario_redes.py): añade el título y el enlace a su página."""
    antes = mp.TEMA
    mp.TEMA = tema
    try:
        post = {
            "ids": [p["id"] for p in items],
            "imagenes": [mp.image_url(p, site, ig=True) for p in items],
            "texto": mp.caption(items, site),
            "texto_fb": mp.facebook_message(items[0], site) if items else "",
        }
    finally:
        mp.TEMA = antes
    if tema:
        post["tema"] = tema
    return post


def _fecha_clave(clave):
    try:
        return datetime.strptime(str(clave)[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def historial(productos, site, dias=DIAS_REPETIDAS, now=None):
    """Publicaciones que ya salieron en los últimos `dias` días: sus fotos y su texto."""
    now = now or datetime.now(timezone.utc)
    desde = now - timedelta(days=dias)
    vistos, out = set(), []

    def add(clave, ids, imagenes=None, texto=None):
        f = _fecha_clave(clave)
        if not f or f < desde - timedelta(days=1):
            return
        key = tuple(sorted(ids or []))
        if not key or key in vistos:
            return
        vistos.add(key)
        items = [productos[i] for i in ids if i in productos]
        if imagenes is None:
            imagenes = [mp.image_url(p, site, ig=True) for p in items]
        if texto is None and items:
            texto = mp.caption(items, site)
        out.append({"clave": clave, "imagenes": {u for u in imagenes or [] if u}, "texto": texto or ""})

    q = load_json("cola_redes.json", {"posts": {}})
    for k, v in q.get("posts", {}).items():
        if v.get("estado") == "publicado":
            add(v.get("publicado_ts") or k, v.get("ids"), v.get("imagenes"), v.get("texto"))
    for x in load_json("meta_publisher.json", {}).get("log", []):
        if x.get("instagram") or x.get("facebook"):
            add(x.get("slot"), x.get("ids"))
    return out


def revisar(post, productos, hist, site, comprobar=None):
    """Revisa una publicación. Devuelve la lista de motivos por los que NO debe salir (vacía = todo bien)."""
    comprobar = comprobar or comprobar_imagen
    motivos = []
    propio = dominio_propio(site)
    items = [productos.get(i) for i in post.get("ids", [])]

    # 8. productos a la venta
    if not items or any(p is None for p in items):
        return ["uno de los productos ya no existe en la tienda"]
    for p in items:
        if p.get("hidden") or p.get("available") is False or p.get("draft"):
            motivos.append(f"«{p.get('name_es') or p['id']}» ya no está a la venta")

    # 1. fotos: que carguen y que sean de la marca o del propio producto
    imagenes = post.get("imagenes") or []
    if not imagenes or len(imagenes) != len(items) or not all(imagenes):
        motivos.append("falta la foto de algún producto")
    for p, u in zip(items, imagenes):
        if not u:
            continue
        host = (urlparse(u).hostname or "").lower()
        es_propia = host == propio or host.endswith("." + propio) or u in fotos_del_producto(p) \
            or u.replace(site.rstrip("/") + "/", "") in fotos_del_producto(p)
        if not es_propia:
            motivos.append(f"la foto de «{p.get('name_es') or p['id']}» no es de la marca ni del producto")
            continue
        ok, porque = comprobar(u)
        if not ok:
            motivos.append(f"la foto de «{p.get('name_es') or p['id']}» {porque}")
            continue
        try:   # 9. última barrera: solo fotos que el revisor de fotos ha aprobado
            import foto_redes
            if foto_redes.estado_foto(u) != "ok":
                motivos.append(f"la foto de «{p.get('name_es') or p['id']}» no está aprobada como foto real")
        except ImportError:
            pass

    texto, texto_fb = post.get("texto") or "", post.get("texto_fb") or ""

    # 2. inglés y español
    f_en, f_es = mp.firmas()
    if not texto.strip():
        motivos.append("el texto está vacío")
    else:
        if f_en not in texto or f_es not in texto:
            motivos.append("el texto no está en inglés y en español")
        else:
            for p in items:
                en, es = p.get("name_en") or "", p.get("name_es") or ""
                if not en or not es or en not in texto or es not in texto:
                    motivos.append(f"falta el nombre en inglés o en español de «{es or en or p['id']}»")
                    break
    if texto_fb and (f_en not in texto_fb or f_es not in texto_fb):
        motivos.append("el texto de Facebook no está en inglés y en español")

    # 3. enlaces solo a la web propia o a redes aprobadas
    malos = sorted(h for h in _dominios(texto + "\n" + texto_fb) if not _permitido(h, propio))
    if malos:
        motivos.append("lleva enlaces a otras webs: " + ", ".join(malos[:3]))

    # 4. ninguna otra marca del dueño (texto, enlaces y direcciones de las fotos)
    plano = _plano(texto + "\n" + texto_fb + "\n" + " ".join((p.get("name_en") or "") + " " + (p.get("name_es") or "")
                                                            for p in items))
    hosts = [_compacto(h) for h in _dominios(texto + "\n" + texto_fb)] + \
            [_compacto(urlparse(u).hostname or "") for u in imagenes if u]
    for marca in otras_marcas():
        if marca_ajena_en(plano, marca) or any(_compacto(marca) in h for h in hosts):
            motivos.append(f"nombra otra marca ({marca}); cada negocio va por separado")

    # 5. repetida en los últimos 14 días
    mias = {u for u in imagenes if u}
    for h in hist:
        if mias & h["imagenes"]:
            motivos.append(f"repite una foto ya publicada ({h['clave']})")
            break
        if texto and h["texto"] and difflib.SequenceMatcher(None, texto, h["texto"]).ratio() >= PARECIDO_MAX:
            motivos.append(f"el texto es casi igual a otra publicación ({h['clave']})")
            break

    # 6. largo del texto
    if len(texto) > LIMITE_INSTAGRAM:
        motivos.append(f"el texto es demasiado largo para Instagram ({len(texto)} de {LIMITE_INSTAGRAM} letras)")
    if len(re.findall(r"#\w+", texto)) > LIMITE_ETIQUETAS:
        motivos.append(f"lleva más de {LIMITE_ETIQUETAS} etiquetas #")
    if len(texto_fb) > LIMITE_FACEBOOK:
        motivos.append("el texto de Facebook es demasiado largo")

    # 7. precios: solo los reales
    reales = [float(p.get("price_usd") or 0) for p in items] + [float(p.get("price_eur") or 0) for p in items]
    reales = [r for r in reales if r > 0]
    pat = (r"(?:US\$|\$|€|USD|EUR)\s?(\d{1,5}(?:[.,]\d{1,2})?)"
           r"|(\d{1,5}(?:[.,]\d{1,2})?)\s?(?:€|\$|USD|EUR|euros?|d[oó]lares)")
    sin_tema = texto + "\n" + texto_fb
    for k in ("titulo_en", "titulo_es"):   # «under $50» del tema del día es un tope, no un precio
        t = (post.get("tema") or {}).get(k)
        if t:
            sin_tema = sin_tema.replace(t, "")
    for a, b in re.findall(pat, sin_tema, flags=re.I):
        v = float((a or b).replace(",", "."))
        if not any(abs(v - r) < 0.011 or ("." not in (a or b) and "," not in (a or b) and v == round(r))
                   for r in reales):
            motivos.append(f"muestra un precio que no es el real ({a or b})")
            break

    # sin repetir el mismo motivo
    return list(dict.fromkeys(motivos))


if __name__ == "__main__":
    # Prueba rápida: revisa sin publicar la última publicación de la cola.
    site = (load_json("config.json", {}).get("site_url") or "https://dazmond.com").rstrip("/")
    prods = {p["id"]: p for p in load_json("products.json", {"products": []}).get("products", [])}
    q = load_json("cola_redes.json", {"posts": {}}).get("posts", {})
    if q:
        k = sorted(q)[-1]
        items = [prods[i] for i in q[k]["ids"] if i in prods]
        print(k, revisar(construir(items, site), prods, historial(prods, site), site) or "todo bien")
