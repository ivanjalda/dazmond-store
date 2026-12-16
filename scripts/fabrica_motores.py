# -*- coding: utf-8 -*-
"""FÁBRICA DE MOTORES — crea cada noche motores nuevos y reales para ESTE negocio.

Cómo trabaja:
  1. Lee el backlog de tareas útiles del negocio (en motores/perfil.py).
  2. Crea los próximos motores que falten (un fichero motores/m_<id>.py por motor),
     cada uno con una tarea real: SEO, enlaces rotos, sitemap, datos estructurados,
     frescura de datos, calidad del catálogo o de las predicciones, etc.
  3. Comprueba cada motor en un proceso aparte: tiene que compilar, importar y pasar
     en seco. El que falle se descarta y NO se guarda.
  4. Registra los que sirven en el manifiesto data/motores.json y apunta una línea en
     data/motores_progreso.md (fecha + creados + total).

Reglas: solo este negocio (nada de otras marcas). Nunca toca precios ni Stripe ni pagos.
Nunca imprime secretos. Tope máximo: 200 motores. Por noche crea como mucho FABRICA_MAX
(por defecto 12) para ir despacio y seguro. Solo librería estándar.
"""
import os
import subprocess
import sys
from datetime import datetime, timezone

MOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "motores")
sys.path.insert(0, MOT)
import base  # noqa: E402
from base import Ctx  # noqa: E402
import perfil  # noqa: E402
import util_fab as U  # noqa: E402
import importador  # noqa: E402
import registro  # noqa: E402

ROOT = base.ROOT
HOY = datetime.now(timezone.utc).strftime("%Y-%m-%d")

# Roles del equipo (mismos que usa el resto del ecosistema).
ING = "Ingeniería Web"
SEO = "Jefa de SEO"
CUMP = "Cumplimiento y Transparencia"
DAT = "Analista de Datos"
CONV = "Analista de Conversión"


# --------------------------------------------------------------------------- #
# Biblioteca de tareas reales. Cada 'cuerpo' es el código del motor (usa ctx). #
# Las de scope=True se repiten por cada sección real del sitio.                #
# --------------------------------------------------------------------------- #
TAREAS = {
 # ---- por sección (SEO y calidad página a página) ----
 "seo_titulos": dict(rol=SEO, scope=True, freq="semanal", fuente="HTML del sitio",
  desc="Títulos <title> mejorables en la sección {sec}", cuerpo=r'''
    pags = U.paginas_de(ctx, SECCION)
    malos = []
    for rel, h in sorted(pags.items()):
        t = titulo_de(h)
        if not t:
            malos.append(rel + " (sin título)")
        elif len(t) < 15:
            malos.append(rel + " (título muy corto)")
        elif len(t) > 65:
            malos.append("%s (título largo, %d)" % (rel, len(t)))
    if malos:
        return U.resultado("aviso", "%d páginas con el título mejorable en %s" % (len(malos), SECCION),
                           ["Dejar un <title> único de 15-65 caracteres con la palabra clave"], malos, n=len(malos))
    return U.resultado("ok", "Títulos correctos en %d páginas de %s" % (len(pags), SECCION), n=0)
'''),
 "seo_meta": dict(rol=SEO, scope=True, freq="semanal", fuente="HTML del sitio",
  desc="Meta descripción en la sección {sec}", cuerpo=r'''
    pags = U.paginas_de(ctx, SECCION)
    malos = [rel for rel, h in sorted(pags.items()) if len(meta_desc(h)) < 50]
    if malos:
        return U.resultado("aviso", "%d páginas sin meta descripción útil en %s" % (len(malos), SECCION),
                           ["Escribir una meta descripción de 70-155 caracteres, única por página"], malos, n=len(malos))
    return U.resultado("ok", "Meta descripción presente en %d páginas de %s" % (len(pags), SECCION), n=0)
'''),
 "img_alt": dict(rol=ING, scope=True, freq="semanal", fuente="HTML del sitio",
  desc="Imágenes con texto alternativo en la sección {sec}", cuerpo=r'''
    pags = U.paginas_de(ctx, SECCION)
    malos = []
    for rel, h in sorted(pags.items()):
        sin = [t for t in U.etiquetas(h, "img") if not U.attr(t, "alt")]
        if sin:
            malos.append("%s (%d sin alt)" % (rel, len(sin)))
    if malos:
        return U.resultado("aviso", "%d páginas con imágenes sin alt en %s" % (len(malos), SECCION),
                           ["Añadir un alt descriptivo a cada <img> (accesibilidad y SEO de imágenes)"], malos, n=len(malos))
    return U.resultado("ok", "Todas las imágenes con alt en %s" % SECCION, n=0)
'''),
 "enlaces_rotos": dict(rol=ING, scope=True, freq="diaria", fuente="HTML del sitio",
  desc="Enlaces internos rotos en la sección {sec}", cuerpo=r'''
    pags = U.paginas_de(ctx, SECCION)
    rotos = []
    for rel, h in sorted(pags.items()):
        for href in U.enlaces(h):
            destino = U.rel_local(rel, href)
            if destino and not U.existe_repo(destino):
                rotos.append("%s -> %s" % (rel, href))
    if rotos:
        return U.resultado("aviso", "%d enlaces internos rotos en %s" % (len(rotos), SECCION),
                           ["Corregir o quitar los enlaces que apuntan a páginas que no existen"], rotos, n=len(rotos))
    return U.resultado("ok", "Sin enlaces internos rotos en %s" % SECCION, n=0)
'''),
 "h1_unico": dict(rol=SEO, scope=True, freq="semanal", fuente="HTML del sitio",
  desc="Un H1 único por página en la sección {sec}", cuerpo=r'''
    pags = U.paginas_de(ctx, SECCION)
    malos = []
    for rel, h in sorted(pags.items()):
        n = len(re.findall(r"(?is)<h1\b", h or ""))
        if n != 1:
            malos.append("%s (%d h1)" % (rel, n))
    if malos:
        return U.resultado("aviso", "%d páginas sin un H1 único en %s" % (len(malos), SECCION),
                           ["Dejar exactamente un <h1> por página con el tema principal"], malos, n=len(malos))
    return U.resultado("ok", "Un H1 por página en %s" % SECCION, n=0)
'''),
 "jsonld": dict(rol=SEO, scope=True, freq="semanal", fuente="HTML del sitio",
  desc="Datos estructurados (schema.org) en la sección {sec}", cuerpo=r'''
    pags = U.paginas_de(ctx, SECCION)
    malos = [rel for rel, h in sorted(pags.items()) if "application/ld+json" not in (h or "")]
    if malos:
        return U.resultado("aviso", "%d páginas sin datos estructurados en %s" % (len(malos), SECCION),
                           ["Añadir JSON-LD (WebPage/Article/Product según el caso) para Google"], malos, n=len(malos))
    return U.resultado("ok", "Datos estructurados presentes en %s" % SECCION, n=0)
'''),
 "open_graph": dict(rol=SEO, scope=True, freq="semanal", fuente="HTML del sitio",
  desc="Open Graph para compartir en redes en la sección {sec}", cuerpo=r'''
    pags = U.paginas_de(ctx, SECCION)
    malos = []
    for rel, h in sorted(pags.items()):
        if not re.search(r'(?i)property=["\']og:title', h or "") or not re.search(r'(?i)property=["\']og:image', h or ""):
            malos.append(rel)
    if malos:
        return U.resultado("aviso", "%d páginas sin Open Graph completo en %s" % (len(malos), SECCION),
                           ["Añadir og:title y og:image para que se vean bien al compartir"], malos, n=len(malos))
    return U.resultado("ok", "Open Graph completo en %s" % SECCION, n=0)
'''),
 "canonical": dict(rol=SEO, scope=True, freq="semanal", fuente="HTML del sitio",
  desc="Enlace canónico en la sección {sec}", cuerpo=r'''
    pags = U.paginas_de(ctx, SECCION)
    malos = [rel for rel, h in sorted(pags.items()) if not re.search(r'(?i)<link[^>]+rel=["\']canonical', h or "")]
    if malos:
        return U.resultado("aviso", "%d páginas sin enlace canónico en %s" % (len(malos), SECCION),
                           ["Añadir <link rel=canonical> con la URL preferida de la página"], malos, n=len(malos))
    return U.resultado("ok", "Canónico presente en %s" % SECCION, n=0)
'''),
 "texto_pobre": dict(rol=CONV, scope=True, freq="semanal", fuente="HTML del sitio",
  desc="Páginas con poco contenido en la sección {sec}", cuerpo=r'''
    pags = U.paginas_de(ctx, SECCION)
    malos = [rel for rel, h in sorted(pags.items()) if len(U.texto(h).split()) < 120]
    if malos:
        return U.resultado("aviso", "%d páginas con poco texto en %s" % (len(malos), SECCION),
                           ["Ampliar el contenido útil (>120 palabras) para posicionar mejor"], malos, n=len(malos))
    return U.resultado("ok", "Contenido suficiente en %s" % SECCION, n=0)
'''),

 # ---- globales (todo el sitio) ----
 "robots_sitemap": dict(rol=CUMP, scope=False, freq="semanal", fuente="robots.txt",
  desc="robots.txt presente y con el sitemap indicado", cuerpo=r'''
    robots = ctx.leer("robots.txt", "")
    if not robots.strip():
        return U.resultado("aviso", "No hay robots.txt", ["Crear robots.txt con la línea 'Sitemap:' hacia tu sitemap.xml"])
    if "sitemap" not in robots.lower():
        return U.resultado("aviso", "robots.txt no indica el sitemap", ["Añadir 'Sitemap: .../sitemap.xml' a robots.txt"])
    return U.resultado("ok", "robots.txt presente y con el sitemap indicado")
'''),
 "sitemap_cobertura": dict(rol=SEO, scope=False, freq="semanal", fuente="sitemap.xml",
  desc="Páginas públicas que faltan en el sitemap", cuerpo=r'''
    sm = ctx.leer("sitemap.xml", "")
    urls = {u.strip().rstrip("/") for u in re.findall(r"<loc>\s*(.*?)\s*</loc>", sm, re.I)}
    if not urls:
        return U.resultado("ok", "Sin sitemap.xml que comparar todavía")
    fuera = [rel for rel in sorted(U.publicas(ctx)) if ctx.url_de(rel).rstrip("/") not in urls]
    if fuera:
        return U.resultado("aviso", "%d páginas públicas no están en el sitemap" % len(fuera),
                           ["Añadir al sitemap.xml las páginas que faltan"], fuera, n=len(fuera))
    return U.resultado("ok", "Todas las páginas públicas están en el sitemap")
'''),
 "sitemap_huerfanos": dict(rol=SEO, scope=False, freq="semanal", fuente="sitemap.xml",
  desc="URLs del sitemap que ya no tienen página", cuerpo=r'''
    sm = ctx.leer("sitemap.xml", "")
    site = perfil.SITE.rstrip("/")
    muertos = []
    for u in re.findall(r"<loc>\s*(.*?)\s*</loc>", sm, re.I):
        u = u.strip()
        if not u.startswith(site):
            continue
        rel = u[len(site):].lstrip("/") or "index.html"
        if rel.endswith("/"):
            rel += "index.html"
        if not U.existe_repo(rel):
            muertos.append(u)
    if muertos:
        return U.resultado("aviso", "%d URLs del sitemap no tienen página" % len(muertos),
                           ["Quitar del sitemap las URLs que ya no existen"], muertos, n=len(muertos))
    return U.resultado("ok", "El sitemap no tiene URLs huérfanas")
'''),
 "titulos_duplicados": dict(rol=SEO, scope=False, freq="semanal", fuente="HTML del sitio",
  desc="Títulos repetidos en varias páginas", cuerpo=r'''
    vistos = {}
    for rel, h in U.publicas(ctx).items():
        t = titulo_de(h).strip().lower()
        if t:
            vistos.setdefault(t, []).append(rel)
    dup = {t: v for t, v in vistos.items() if len(v) > 1}
    if dup:
        muestra = ["%s: %s" % (t[:40], ", ".join(v)) for t, v in list(dup.items())]
        return U.resultado("aviso", "%d títulos repetidos" % len(dup), ["Dar a cada página un <title> único"], muestra, n=len(dup))
    return U.resultado("ok", "Cada página tiene un título único")
'''),
 "metas_duplicadas": dict(rol=SEO, scope=False, freq="semanal", fuente="HTML del sitio",
  desc="Meta descripciones repetidas en varias páginas", cuerpo=r'''
    vistos = {}
    for rel, h in U.publicas(ctx).items():
        m = meta_desc(h).strip().lower()
        if m:
            vistos.setdefault(m, []).append(rel)
    dup = {t: v for t, v in vistos.items() if len(v) > 1}
    if dup:
        muestra = ["%s: %s" % (t[:40], ", ".join(v)) for t, v in list(dup.items())]
        return U.resultado("aviso", "%d meta descripciones repetidas" % len(dup), ["Dar una meta descripción única a cada página"], muestra, n=len(dup))
    return U.resultado("ok", "Cada página tiene su meta descripción")
'''),
 "datos_validos": dict(rol=DAT, scope=False, freq="diaria", fuente="data/*.json",
  desc="Archivos de datos con JSON válido", cuerpo=r'''
    malos = []
    for rel in U.datos_json(ctx):
        txt = ctx.leer(rel, "")
        if not txt.strip():
            continue
        try:
            json.loads(txt)
        except Exception as e:  # noqa: BLE001
            malos.append("%s (%s)" % (rel, str(e)[:40]))
    if malos:
        return U.resultado("aviso", "%d archivos data/*.json con JSON inválido" % len(malos),
                           ["Revisar y corregir el formato de esos archivos"], malos, n=len(malos))
    return U.resultado("ok", "Todos los data/*.json son JSON válido")
'''),
 "datos_frescos": dict(rol=DAT, scope=False, freq="diaria", fuente="data/*.json",
  desc="Datos que llevan demasiado tiempo sin actualizarse", cuerpo=r'''
    import datetime as _dt
    hoy = _dt.datetime.now(_dt.timezone.utc)
    viejos = []
    for rel in U.datos_json(ctx):
        d = ctx.json(rel, None)
        if not isinstance(d, dict):
            continue
        marca = d.get("generado") or d.get("generated") or d.get("actualizado") or d.get("last_run") or d.get("ultima_pasada") or d.get("ajustado")
        if not marca:
            continue
        try:
            f = _dt.datetime.fromisoformat(str(marca).replace("Z", "+00:00").replace(" UTC", "+00:00").replace(" ", "T", 1))
            if f.tzinfo is None:
                f = f.replace(tzinfo=_dt.timezone.utc)
        except Exception:  # noqa: BLE001
            continue
        dias = (hoy - f).days
        if dias > 10:
            viejos.append("%s (%d días)" % (rel, dias))
    if viejos:
        return U.resultado("aviso", "%d archivos de datos llevan más de 10 días parados" % len(viejos),
                           ["Comprobar que el workflow que genera esos datos sigue corriendo"], viejos, n=len(viejos))
    return U.resultado("ok", "Los datos con fecha están frescos (<=10 días)")
'''),
 "enlaces_externos_https": dict(rol=ING, scope=False, freq="semanal", fuente="HTML del sitio",
  desc="Enlaces que usan http:// en vez de https://", cuerpo=r'''
    malos = []
    for rel, h in U.publicas(ctx).items():
        for href in U.enlaces(h):
            if href.strip().startswith("http://"):
                malos.append("%s -> %s" % (rel, href))
    if malos:
        return U.resultado("aviso", "%d enlaces usan http:// inseguro" % len(malos),
                           ["Cambiar esos enlaces a https://"], malos, n=len(malos))
    return U.resultado("ok", "Ningún enlace usa http:// inseguro")
'''),
 "favicon": dict(rol=ING, scope=False, freq="mensual", fuente="HTML del sitio",
  desc="Favicon declarado en todas las páginas", cuerpo=r'''
    malos = [rel for rel, h in U.publicas(ctx).items() if not re.search(r'(?i)<link[^>]+rel=["\'][^"\']*icon', h or "")]
    if malos:
        return U.resultado("aviso", "%d páginas sin favicon declarado" % len(malos),
                           ["Añadir <link rel=icon> en la cabecera"], malos, n=len(malos))
    return U.resultado("ok", "Favicon declarado en todas las páginas")
'''),
 "viewport": dict(rol=ING, scope=False, freq="mensual", fuente="HTML del sitio",
  desc="Meta viewport para móvil en todas las páginas", cuerpo=r'''
    malos = [rel for rel, h in U.publicas(ctx).items() if not re.search(r'(?i)name=["\']viewport', h or "")]
    if malos:
        return U.resultado("aviso", "%d páginas sin meta viewport" % len(malos),
                           ["Añadir <meta name=viewport content='width=device-width, initial-scale=1'>"], malos, n=len(malos))
    return U.resultado("ok", "Meta viewport presente en todas las páginas")
'''),
 "lang_html": dict(rol=CUMP, scope=False, freq="mensual", fuente="HTML del sitio",
  desc="Atributo lang en <html> de todas las páginas", cuerpo=r'''
    malos = [rel for rel, h in U.publicas(ctx).items() if not re.search(r"(?is)<html[^>]+\blang=", h or "")]
    if malos:
        return U.resultado("aviso", "%d páginas sin atributo lang en <html>" % len(malos),
                           ["Añadir lang='es' o 'en' al <html> de cada página"], malos, n=len(malos))
    return U.resultado("ok", "Atributo lang presente en todas las páginas")
'''),
 "feed_valido": dict(rol=DAT, scope=False, freq="semanal", fuente="feeds RSS/XML",
  desc="Feeds RSS/Atom con XML válido", cuerpo=r'''
    import xml.etree.ElementTree as ET
    import glob as _g
    feeds = []
    for f in _g.glob(os.path.join(U.ROOT, "*.xml")) + _g.glob(os.path.join(U.ROOT, "feeds", "*.xml")):
        b = os.path.basename(f).lower()
        if "feed" in b or "rss" in b:
            feeds.append(os.path.relpath(f, U.ROOT).replace(os.sep, "/"))
    if not feeds:
        return U.resultado("ok", "Este sitio no publica feed RSS")
    malos, total = [], 0
    for rel in feeds:
        try:
            raiz = ET.fromstring(ctx.leer(rel, ""))
            total += len([e for e in raiz.iter() if e.tag.rsplit("}", 1)[-1].lower() in ("item", "entry")])
        except Exception as e:  # noqa: BLE001
            malos.append("%s (%s)" % (rel, str(e)[:40]))
    if malos:
        return U.resultado("aviso", "%d feeds con XML inválido" % len(malos), ["Corregir el XML del feed"], malos)
    return U.resultado("ok", "%d feed(s) válidos con %d entradas" % (len(feeds), total))
'''),

 # ---- tiendas (solo lectura; NUNCA tocan precios ni Stripe) ----
 "precios_sanos": dict(rol=DAT, scope=False, freq="diaria", fuente="data/products.json",
  desc="Precios del catálogo dentro de un rango coherente (solo aviso)", cuerpo=r'''
    d = ctx.json("data/products.json", None) or ctx.json("data/catalog.json", None)
    prods = (d.get("products") if isinstance(d, dict) else d) or []
    if not prods:
        return U.resultado("ok", "Sin catálogo que revisar todavía")
    malos = []
    for p in prods:
        if not isinstance(p, dict):
            continue
        nombre = p.get("name") or p.get("title") or p.get("id") or "?"
        precio = p.get("price") or p.get("precio") or p.get("price_eur") or p.get("precio_eur")
        try:
            v = float(precio)
        except Exception:  # noqa: BLE001
            malos.append("%s (sin precio numérico)" % nombre)
            continue
        if v <= 0:
            malos.append("%s (precio %s)" % (nombre, v))
        elif v > 5000:
            malos.append("%s (precio muy alto %s)" % (nombre, v))
    if malos:
        return U.resultado("aviso", "%d productos con precio dudoso (solo aviso: no se cambia ningún precio ni Stripe)" % len(malos),
                           ["Revisar esos precios en el origen del catálogo"], malos, n=len(malos))
    return U.resultado("ok", "Los %d productos tienen precio coherente" % len(prods))
'''),
 "fichas_completas": dict(rol=CONV, scope=False, freq="diaria", fuente="data/products.json",
  desc="Fichas de producto completas (nombre, descripción, imagen)", cuerpo=r'''
    d = ctx.json("data/products.json", None) or ctx.json("data/catalog.json", None)
    prods = (d.get("products") if isinstance(d, dict) else d) or []
    if not prods:
        return U.resultado("ok", "Sin catálogo que revisar todavía")
    malos = []
    for p in prods:
        if not isinstance(p, dict):
            continue
        nombre = p.get("name") or p.get("title") or p.get("id") or "?"
        faltas = []
        if not (p.get("name") or p.get("title")):
            faltas.append("nombre")
        if not (p.get("description") or p.get("desc") or p.get("descripcion")):
            faltas.append("descripción")
        if not (p.get("image") or p.get("imagen") or p.get("images") or p.get("img")):
            faltas.append("imagen")
        if faltas:
            malos.append("%s (falta %s)" % (nombre, ", ".join(faltas)))
    if malos:
        return U.resultado("aviso", "%d productos con ficha incompleta" % len(malos),
                           ["Completar nombre, descripción e imagen de esos productos"], malos, n=len(malos))
    return U.resultado("ok", "Todas las fichas de producto están completas")
'''),
 "duplicados_producto": dict(rol=DAT, scope=False, freq="semanal", fuente="data/products.json",
  desc="Productos con identificador repetido", cuerpo=r'''
    d = ctx.json("data/products.json", None) or ctx.json("data/catalog.json", None)
    prods = (d.get("products") if isinstance(d, dict) else d) or []
    vistos = {}
    for p in prods:
        if not isinstance(p, dict):
            continue
        clave = str(p.get("id") or p.get("slug") or p.get("handle") or p.get("name") or "").strip().lower()
        if clave:
            vistos[clave] = vistos.get(clave, 0) + 1
    dup = {k: n for k, n in vistos.items() if n > 1}
    if dup:
        return U.resultado("aviso", "%d identificadores de producto repetidos" % len(dup),
                           ["Dar un id/slug único a cada producto"], ["%s x%d" % (k, n) for k, n in dup.items()], n=len(dup))
    return U.resultado("ok", "No hay productos duplicados")
'''),

 # ---- deportes ----
 "predicciones_frescas": dict(rol=DAT, scope=False, freq="diaria", fuente="data/motor_futbol.json",
  desc="El motor de predicción está activo y al día", cuerpo=r'''
    d = ctx.json("data/motor_futbol.json", None)
    if not isinstance(d, dict):
        return U.resultado("ok", "Aún no hay datos del motor de predicción")
    if not d.get("activo", True):
        return U.resultado("aviso", "El motor de predicción está marcado como inactivo", ["Revisar por qué no está activo"])
    return U.resultado("ok", "Motor de predicción activo (ajustado: %s)" % (d.get("ajustado") or d.get("actualizado")))
'''),
 "calibracion_motor": dict(rol=DAT, scope=False, freq="semanal", fuente="data/motor_futbol.json",
  desc="Métricas de calibración del motor presentes", cuerpo=r'''
    d = ctx.json("data/motor_futbol.json", None)
    if not isinstance(d, dict):
        return U.resultado("ok", "Aún no hay datos de calibración")
    motor = ((d.get("prueba") or {}).get("total") or {}).get("motor") or {}
    if not motor:
        return U.resultado("aviso", "Faltan métricas de calibración", ["Ejecutar el backtest para medir acierto/brier/logloss"])
    return U.resultado("ok", "Calibración presente (acierto %s, brier %s)" % (motor.get("acierto"), motor.get("brier")))
'''),

 # ---- negocios / inteligencia ----
 "cobertura_completa": dict(rol=DAT, scope=False, freq="diaria", fuente="data/coverage.json",
  desc="Secciones de cobertura de datos pobladas", cuerpo=r'''
    d = ctx.json("data/coverage.json", None)
    if not isinstance(d, dict):
        return U.resultado("ok", "Aún no hay coverage.json")
    vacias = [k for k, v in d.items() if isinstance(v, (list, dict)) and len(v) == 0]
    if vacias:
        return U.resultado("aviso", "%d secciones de cobertura vacías" % len(vacias),
                           ["Revisar las fuentes que alimentan esas secciones"], vacias, n=len(vacias))
    return U.resultado("ok", "coverage.json con todas las secciones pobladas")
'''),

 # ---- rastreador de precios ----
 "ofertas_frescas": dict(rol=DAT, scope=False, freq="diaria", fuente="data/offers.json",
  desc="Las ofertas se refrescan a tiempo", cuerpo=r'''
    import datetime as _dt
    d = ctx.json("data/offers.json", None)
    if not isinstance(d, dict):
        return U.resultado("ok", "Aún no hay offers.json")
    n = d.get("count") or len(d.get("offers") or [])
    marca = d.get("generated") or d.get("generado")
    if marca:
        try:
            f = _dt.datetime.fromisoformat(str(marca).replace("Z", "+00:00"))
            if f.tzinfo is None:
                f = f.replace(tzinfo=_dt.timezone.utc)
            horas = (_dt.datetime.now(_dt.timezone.utc) - f).total_seconds() / 3600
            if horas > 24:
                return U.resultado("aviso", "Las ofertas llevan %.0f h sin refrescarse (%d vivas)" % (horas, n),
                                   ["Comprobar el workflow que refresca las ofertas"], n=n)
        except Exception:  # noqa: BLE001
            pass
    return U.resultado("ok", "%d ofertas vivas y recientes" % n, n=n)
'''),
 "cupones_validos": dict(rol=CUMP, scope=False, freq="diaria", fuente="data/coupons.json",
  desc="Cupones con tienda y enlace", cuerpo=r'''
    d = ctx.json("data/coupons.json", None)
    items = (d.get("items") if isinstance(d, dict) else d) or []
    malos = [i for i, c in enumerate(items) if isinstance(c, dict) and not (c.get("url") and (c.get("store") or c.get("store_id")))]
    if malos:
        return U.resultado("aviso", "%d cupones sin tienda o sin enlace" % len(malos),
                           ["Quitar o completar los cupones incompletos"], ["#%d" % i for i in malos], n=len(malos))
    return U.resultado("ok", "%d cupones con tienda y enlace" % len(items))
'''),
}

PLANTILLA = '''# -*- coding: utf-8 -*-
"""%(marca)s · %(desc)s (motor %(id)s, generado por la fábrica el %(fecha)s; solo este negocio)."""
import re
import json
import os
from base import motor, titulo_de, meta_desc
import util_fab as U
import perfil


@motor(id="%(id)s", rol="%(rol)s", desc="%(desc)s", fuente="%(fuente)s", freq="%(freq)s")
def %(id)s(ctx):
%(seccion)s%(cuerpo)s'''


def slug_id(s):
    s = (s or "").lower()
    for a, b in (("á", "a"), ("é", "e"), ("í", "i"), ("ó", "o"), ("ú", "u"), ("ñ", "n"), ("ü", "u"), ("(", ""), (")", "")):
        s = s.replace(a, b)
    import re as _r
    s = _r.sub(r"[^a-z0-9]+", "_", s).strip("_")
    if not s or s[0].isdigit():
        s = "s_" + s
    return s


def planificar():
    """Expande el backlog de perfil.py en la lista completa de motores deseados (en orden)."""
    ctx = Ctx(perfil.PERFIL)
    secs = sorted(U.secciones(ctx).keys())
    deseados = []
    for entrada in perfil.BACKLOG:
        clave = entrada["tarea"] if isinstance(entrada, dict) else entrada
        por_sec = isinstance(entrada, dict) and entrada.get("por_seccion")
        t = TAREAS.get(clave)
        if not t:
            continue
        if por_sec and t.get("scope"):
            for sec in secs:
                sid = "%s_%s" % (clave, slug_id(sec))
                desc = t["desc"].format(sec=sec)
                deseados.append(dict(id=sid, rol=t["rol"], desc=desc, fuente=t["fuente"], freq=t["freq"],
                                     cuerpo=t["cuerpo"], seccion=sec))
        else:
            desc = t["desc"].format(sec="todo el sitio") if "{sec}" in t["desc"] else t["desc"]
            deseados.append(dict(id=clave, rol=t["rol"], desc=desc, fuente=t["fuente"], freq=t["freq"],
                                 cuerpo=t["cuerpo"], seccion=None))
    # sin duplicar ids
    vistos, fin = set(), []
    for m in deseados:
        if m["id"] not in vistos:
            vistos.add(m["id"])
            fin.append(m)
    return fin


def render(m):
    seccion = ""
    if m["seccion"] is not None:
        seccion = "    SECCION = %r\n" % m["seccion"]
    return PLANTILLA % dict(marca=perfil.MARCA, desc=m["desc"], id=m["id"], rol=m["rol"],
                            fuente=m["fuente"], freq=m["freq"], fecha=HOY, seccion=seccion, cuerpo=m["cuerpo"].lstrip("\n"))


def main():
    try:
        maximo = int((base.env("FABRICA_MAX") or "12").strip())
    except ValueError:
        maximo = 12
    maximo = max(1, min(maximo, 15))  # tope de seguridad por noche
    deseados = planificar()
    existentes = {os.path.splitext(f)[0] for f in os.listdir(MOT) if f.startswith("m_") and f.endswith(".py")}
    existentes = {e[2:] for e in existentes}  # quita el prefijo m_
    ya = len(existentes)
    creados, descartados = [], []
    for m in deseados:
        if len(creados) >= maximo:
            break
        if ya + len(creados) >= registro.TOPE:
            break
        if m["id"] in existentes:
            continue
        ruta = os.path.join(MOT, "m_%s.py" % m["id"])
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(render(m))
        pr = subprocess.run([sys.executable, os.path.join(MOT, "comprobar.py"), ruta],
                            cwd=ROOT, capture_output=True, text=True)
        if pr.returncode == 0:
            creados.append(m["id"])
        else:
            os.remove(ruta)
            descartados.append((m["id"], (pr.stdout + pr.stderr).strip()[:140]))
    # registrar los que sirven
    MOTORES = importador.importar_todos()
    datos = registro.guardar(MOTORES, perfil.MARCA, extra={"ultima_fabricacion": HOY})
    total = datos["total"]
    linea = "- %s: +%d motores nuevos → total %d/%d  (%s)" % (HOY, len(creados), total, registro.TOPE, perfil.MARCA)
    prog = os.path.join(ROOT, "data", "motores_progreso.md")
    cab = "# Progreso de la fábrica de motores — %s\n\n" % perfil.MARCA
    previo = ""
    if os.path.exists(prog):
        previo = open(prog, encoding="utf-8").read()
    if not previo.startswith("#"):
        previo = cab + previo
    with open(prog, "w", encoding="utf-8") as f:
        f.write((previo.rstrip("\n") + "\n" + linea + "\n") if previo.strip() else cab + linea + "\n")
    print("[fabrica] %s: creados %d, descartados %d, total %d/%d" % (perfil.MARCA, len(creados), len(descartados), total, registro.TOPE))
    if creados:
        print("  nuevos:", ", ".join(creados))
    for i, err in descartados:
        print("  descartado %s: %s" % (i, err))


if __name__ == "__main__":
    main()
