# -*- coding: utf-8 -*-
"""Capa de autoaprendizaje de Community16 (solo librería estándar). Un negocio, y solo ese negocio.

Dos motores: `aprendizaje` (puntúa la utilidad de cada motor en sus últimas 30 ejecuciones) y
`evolucion` (propone sustitutos para el 10 % peor y motores nuevos para los huecos). SOLO PROPONE: nunca borra ni apaga nada.
El repositorio puede ser público: no escribe secretos ni datos personales.
"""
import hashlib
import json
import os
import re
import urllib.request
from datetime import datetime, timedelta, timezone

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AHORA = datetime.now(timezone.utc)
HOY = AHORA.strftime("%Y-%m-%d")
VENTANA = 30
MIN_EJECUCIONES = 5
UA = "Community16-aprendizaje/1.0"


def ruta(*a):
    return os.path.join(RAIZ, *a)


def leer(rel, defecto=""):
    try:
        with open(ruta(rel), encoding="utf-8", errors="ignore") as f:
            return f.read()
    except OSError:
        return defecto


def leer_json(rel, defecto=None):
    try:
        return json.loads(leer(rel) or "null") or defecto
    except ValueError:
        return defecto


def escribir(rel, texto):
    p = ruta(rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    antes = leer(rel, None)
    if antes != texto:
        with open(p, "w", encoding="utf-8") as f:
            f.write(texto)


def escribir_json(rel, obj):
    escribir(rel, json.dumps(obj, ensure_ascii=False, indent=1) + "\n")


def repo_slug():
    r = os.environ.get("GITHUB_REPOSITORY", "").strip()
    if r:
        return r
    neg = leer_json("yarvis/negocio.json", {}) or {}
    return "ivanjalda/" + (neg.get("repo") or os.path.basename(RAIZ))


def gh(path):
    tok = (os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or "").strip()
    if not tok:
        return None
    req = urllib.request.Request("https://api.github.com/" + path, headers={
        "Authorization": "Bearer " + tok, "Accept": "application/vnd.github+json", "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode())


def firma():
    neg = leer_json("yarvis/negocio.json", {}) or {}
    cfg = leer_json("aprendizaje/perfil_capa.json", {}) or {}
    return cfg.get("firma") or ("— Capa de aprendizaje · %s" % (neg.get("nombre") or os.path.basename(RAIZ)))


def cfg():
    return leer_json("aprendizaje/perfil_capa.json", {}) or {}


def dir_estado():
    return cfg().get("estado_dir", "estado")


def dir_prop():
    return cfg().get("propuestas_dir", "propuestas")


def flujos():
    """Workflows del repo: {archivo: {nombre, rutas_git_add, cron}}."""
    out = {}
    d = ruta(".github", "workflows")
    if not os.path.isdir(d):
        return out
    for f in sorted(os.listdir(d)):
        if not f.endswith((".yml", ".yaml")):
            continue
        t = leer(".github/workflows/" + f)
        nom = re.search(r"(?m)^name:\s*(.+)$", t)
        rutas = []
        for m in re.finditer(r"git add\s+(?:-[A-Za-z]+\s+)?([^\n|&;]+)", t):
            for p in m.group(1).split():
                p = p.strip("\"'")
                if p and not p.startswith(("-", "$", "|", "&")) and "*" not in p and p not in rutas:
                    rutas.append(p)
        out[f] = {"nombre": (nom.group(1).strip().strip("\"'") if nom else f), "rutas": rutas[:4],
                  "cron": re.findall(r'cron:\s*["\']([^"\']+)["\']', t)}
    return out


def ventas_por_nombre(txt):
    return bool(re.search(r"(?i)venta|sale|premium|stripe|cobr|pago|social|redes|publicar|correo|email|newsletter|suscri|telegram|seo|landing|oferta|cupon|afili|cliente|crecim|growth|marketing", txt or ""))


def sha(t):
    return hashlib.md5((t or "").encode("utf-8", "ignore")).hexdigest()[:10]
