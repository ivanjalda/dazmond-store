# -*- coding: utf-8 -*-
"""Ayudas comunes de los motores de la fábrica (solo Python estándar, sin red).

Todo trabaja sobre los archivos del propio repositorio de ESTE negocio. No se mezcla
con ningún otro negocio, no se tocan precios ni pagos y nunca se imprime ningún secreto.
"""
import glob
import html
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Carpetas que no son páginas públicas del sitio.
_IGNORA = (".git", ".github", "node_modules", "estado", "propuestas", "tests",
           "kit", "motores", "scripts", "__pycache__")


def publicas(ctx):
    """{ruta_relativa: html} de las páginas publicadas del sitio (sin internos del repo)."""
    return ctx.paginas()


def secciones(ctx):
    """Secciones reales del sitio: la raíz más cada carpeta de primer nivel con páginas HTML."""
    secs = {}
    for rel in publicas(ctx):
        top = rel.split("/")[0] if "/" in rel else "(raíz)"
        secs.setdefault(top, []).append(rel)
    return secs


def paginas_de(ctx, seccion):
    """Páginas de una sección (clave devuelta por secciones())."""
    out = {}
    for rel, h in publicas(ctx).items():
        top = rel.split("/")[0] if "/" in rel else "(raíz)"
        if top == seccion:
            out[rel] = h
    return out


def etiquetas(h, nombre):
    """Lista de etiquetas <nombre ...> completas que aparecen en el HTML."""
    return re.findall(r"(?is)<%s\b[^>]*>" % re.escape(nombre), h or "")


def attr(tag, nombre):
    """Valor de un atributo dentro de una etiqueta, o '' si no está."""
    m = re.search(r'(?is)\b%s\s*=\s*"([^"]*)"' % re.escape(nombre), tag or "")
    if not m:
        m = re.search(r"(?is)\b%s\s*=\s*'([^']*)'" % re.escape(nombre), tag or "")
    return html.unescape(m.group(1).strip()) if m else ""


def tiene(h, patron):
    return re.search(patron, h or "", re.I | re.S) is not None


def enlaces(h):
    """Todos los href de la página."""
    return [attr(t, "href") for t in etiquetas(h, "a")]


def es_externo(href):
    href = (href or "").strip()
    return href.startswith("http://") or href.startswith("https://") or href.startswith("//") or href.startswith("mailto:") or href.startswith("tel:")


def rel_local(origen, href):
    """Convierte un href interno en ruta del repo (o None si es externo, ancla o especial)."""
    href = (href or "").strip()
    if not href or href.startswith("#") or es_externo(href) or href.startswith("data:") or href.startswith("javascript:"):
        return None
    href = href.split("#")[0].split("?")[0]
    if not href:
        return None
    base_dir = os.path.dirname(origen)
    if href.startswith("/"):
        destino = href.lstrip("/")
    else:
        destino = os.path.normpath(os.path.join(base_dir, href)).replace(os.sep, "/")
    if destino.endswith("/") or destino == "":
        destino = (destino + "index.html").lstrip("/")
    return destino


def existe_repo(rel):
    rel = (rel or "").lstrip("/")
    if os.path.exists(os.path.join(ROOT, rel)):
        return True
    # Rutas "limpias" sin extensión suelen servir carpeta/index.html.
    return os.path.exists(os.path.join(ROOT, rel, "index.html"))


def datos_json(ctx):
    """Lista de archivos data/*.json del negocio (rutas relativas)."""
    out = []
    for f in sorted(glob.glob(os.path.join(ROOT, "data", "*.json"))):
        out.append("data/" + os.path.basename(f))
    return out


def texto(h):
    h = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", h or "")
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h))).strip()


def resultado(estado, resumen, acciones=None, muestra=None, **extra):
    r = {"estado": estado, "resumen": resumen}
    if acciones:
        r["acciones"] = acciones[:5]
    if muestra:
        r["muestra"] = muestra[:8]
    r.update(extra)
    return r
