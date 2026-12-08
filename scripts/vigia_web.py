#!/usr/bin/env python3
"""
DAZMOND — Vigía de la web: mira dazmond.com DESDE FUERA, como lo haría un cliente. Cada hora.

No duplica al médico ni al vigilante (ellos miran los archivos y unas pocas direcciones).
Este motor mide de verdad lo que ve el cliente:
  - portada, una página /shop/, una ficha /p/ al azar, sitemap.xml y feeds/catalogo-en.xml
  - código de respuesta, tiempo de respuesta y que el contenido sea el esperado
    («DAZMOND» en el HTML, el catálogo es XML con productos)
  - días que le quedan al certificado SSL (candado de seguridad)
Guarda data/vigia_web.json con 30 días de historial (disponibilidad en % y tiempo medio).

Avisa por Telegram SOLO cuando aporta algo:
  - la web o el catálogo caen 2 vueltas seguidas (un aviso)
  - vuelven a funcionar (un aviso)
  - el certificado caduca en menos de 14 días (como mucho un aviso al día)
Solo lee: únicamente peticiones GET a la propia web. Solo Python estándar.
"""

import os
import random
import re
import socket
import ssl
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import NOW, load_json, notify, save_json  # noqa: E402

HOST = "dazmond.com"
SITE = f"https://{HOST}"
UA = "Mozilla/5.0 (compatible; DAZMOND-vigia/1.0)"
TIMEOUT = 15            # segundos por petición
LENTA_MS = 5000         # más de esto se apunta como «lenta» (no es caída)
DIAS_HISTORIAL = 30
DIAS_SSL_AVISO = 14
VUELTAS_PARA_AVISAR = 2
ARCHIVO = "vigia_web.json"


def log(m):
    print(f"[vigía] {m}", flush=True)


# ------------------------------------------------------------ peticiones (solo GET)
def fetch(url, timeout=TIMEOUT):
    """GET a una dirección. Devuelve (código HTTP o 0, milisegundos, texto, error)."""
    t0 = time.time()
    req = urllib.request.Request(url, method="GET", headers={"User-Agent": UA, "Accept-Encoding": "identity"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read(25_000_000)
            return r.status, int((time.time() - t0) * 1000), body.decode("utf-8", "ignore"), ""
    except urllib.error.HTTPError as e:
        return e.code, int((time.time() - t0) * 1000), "", f"HTTP {e.code}"
    except Exception as e:
        return 0, int((time.time() - t0) * 1000), "", str(e)[:80]


def dias_certificado(host=HOST):
    """Días que faltan para que caduque el certificado SSL. None si no se pudo leer."""
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((host, 443), timeout=TIMEOUT) as s:
            with ctx.wrap_socket(s, server_hostname=host) as ss:
                cert = ss.getpeercert()
        fin = datetime.fromtimestamp(ssl.cert_time_to_seconds(cert["notAfter"]), timezone.utc)
        return (fin - datetime.now(timezone.utc)).days
    except Exception as e:
        log(f"no pude leer el certificado: {str(e)[:80]}")
        return None


# ------------------------------------------------------------ comprobaciones de contenido
def es_html_dazmond(texto):
    return len(texto) > 1500 and "dazmond" in texto.lower()


def es_sitemap(texto):
    return "<urlset" in texto and "<loc>" in texto


def contar_productos_feed(texto):
    """Número de <item> (o <entry>) del catálogo; -1 si no es XML válido."""
    try:
        raiz = ET.fromstring(texto.encode("utf-8"))
    except Exception:
        return -1
    return sum(1 for e in raiz.iter() if e.tag.split("}")[-1] in ("item", "entry"))


def elegir_paginas(sitemap_txt, azar=random):
    """Una página /shop/ y una ficha /p/ al azar, sacadas del sitemap en vivo."""
    locs = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", sitemap_txt)
    tienda = [u for u in locs if "/shop/" in u]
    fichas = [u for u in locs if "/p/" in u]
    return (azar.choice(tienda) if tienda else SITE + "/shop/",
            azar.choice(fichas) if fichas else "")


def comprobar(nombre, url, validar):
    """Una comprobación: devuelve un dict pequeño con el resultado (sin datos sensibles)."""
    code, ms, texto, err = fetch(url)
    ok, motivo = False, err
    if code == 200:
        ok, motivo = validar(texto)
    elif not err:
        motivo = f"código {code}"
    return {"n": nombre, "ok": ok, "code": code, "ms": ms, "motivo": "" if ok else (motivo or "sin respuesta"),
            "lenta": ok and ms > LENTA_MS, "_texto": texto if ok else ""}


def v_html(t):
    return (True, "") if es_html_dazmond(t) else (False, "la página no trae el contenido esperado")


def v_sitemap(t):
    return (True, "") if es_sitemap(t) else (False, "el sitemap no es válido")


def v_feed(t):
    n = contar_productos_feed(t)
    return (True, "") if n > 0 else (False, "el catálogo no es XML válido" if n < 0 else "el catálogo está vacío")


# ------------------------------------------------------------ historial
def resumen(hist):
    """Disponibilidad en % y tiempo medio de los últimos 30 días."""
    if not hist:
        return {"vueltas": 0}
    web = [h for h in hist if "web" in h]
    cat = [h for h in hist if "cat" in h]
    tiempos = [h["ms"] for h in hist if h.get("ms")]
    return {"vueltas": len(hist),
            "disponibilidad_web_pct": round(100 * sum(1 for h in web if h["web"]) / len(web), 2) if web else None,
            "disponibilidad_catalogo_pct": round(100 * sum(1 for h in cat if h["cat"]) / len(cat), 2) if cat else None,
            "tiempo_medio_ms": int(sum(tiempos) / len(tiempos)) if tiempos else None}


def podar(hist, ahora):
    limite = (ahora - timedelta(days=DIAS_HISTORIAL)).strftime("%Y-%m-%dT%H:%M")
    return [h for h in hist if h.get("t", "") >= limite]


# ------------------------------------------------------------ principal
def main(ahora=None, azar=random):
    ahora = ahora or datetime.now(timezone.utc)
    st = load_json(ARCHIVO, {"historial": [], "estado": {}})
    est = st.setdefault("estado", {})
    res = []
    portada = comprobar("portada", SITE + "/", v_html)
    res.append(portada)
    mapa = comprobar("sitemap", SITE + "/sitemap.xml", v_sitemap)
    res.append(mapa)
    url_shop, url_ficha = elegir_paginas(mapa["_texto"], azar)
    res.append(comprobar("tienda", url_shop, v_html))
    if url_ficha:
        res.append(comprobar("ficha", url_ficha, v_html))
    feed = comprobar("catalogo", SITE + "/feeds/catalogo-en.xml", v_feed)

    web_ok = all(r["ok"] for r in res)
    cat_ok = feed["ok"]
    todas = res + [feed]
    tiempos = [r["ms"] for r in todas if r["ok"]]
    dias = dias_certificado()
    fallos = [f"{r['n']} ({r['motivo']})" for r in todas if not r["ok"]]

    st["historial"] = podar(st.get("historial", []), ahora) + [{
        "t": ahora.strftime("%Y-%m-%dT%H:%M"), "web": web_ok, "cat": cat_ok,
        "ms": int(sum(tiempos) / len(tiempos)) if tiempos else 0,
        "lentas": sum(1 for r in todas if r["lenta"]), "ssl": dias}]
    st["ultima"] = {"t": ahora.strftime("%Y-%m-%d %H:%M"), "web_ok": web_ok, "catalogo_ok": cat_ok,
                    "ssl_dias": dias, "fallos": fallos,
                    "comprobaciones": [{k: v for k, v in r.items() if not k.startswith("_")} for r in todas]}
    st["resumen_30d"] = resumen(st["historial"])

    avisos = decidir_avisos(est, "web", "La web dazmond.com", web_ok, fallos, [r for r in res])
    avisos += decidir_avisos(est, "cat", "El catálogo de productos (Google, Pinterest, Meta)", cat_ok, fallos, [feed])
    if dias is not None and dias < DIAS_SSL_AVISO and est.get("ssl_avisado") != ahora.strftime("%Y-%m-%d"):
        avisos.append(f"🔒 El certificado de seguridad de dazmond.com caduca en {max(dias, 0)} días. "
                      f"Se renueva solo con GitHub Pages; si no se renueva, revisa el dominio en Cloudflare.")
        est["ssl_avisado"] = ahora.strftime("%Y-%m-%d")
    save_json(ARCHIVO, st)
    r30 = st["resumen_30d"]
    log(f"web {'OK' if web_ok else 'FALLA'} · catálogo {'OK' if cat_ok else 'FALLA'} · "
        f"{r30.get('tiempo_medio_ms')} ms de media · certificado {dias} días · {len(avisos)} avisos")
    for a in avisos:
        notify(a)
    return 0


def decidir_avisos(est, clave, nombre, ok, fallos, comprobaciones):
    """Cuenta vueltas seguidas con fallo: avisa al llegar a 2 y avisa una vez cuando vuelve."""
    seguidos, avisado = est.get(f"{clave}_fallos", 0), est.get(f"{clave}_avisado", False)
    out = []
    if ok:
        if avisado:
            out.append(f"✅ {nombre} vuelve a funcionar con normalidad.")
        seguidos, avisado = 0, False
    else:
        seguidos += 1
        nombres = {r["n"] for r in comprobaciones}
        detalle = "; ".join(f for f in fallos if f.split(" (")[0] in nombres)[:300]
        if seguidos >= VUELTAS_PARA_AVISAR and not avisado:
            out.append(f"🚨 {nombre} no responde bien desde hace {seguidos} comprobaciones seguidas: {detalle}")
            avisado = True
    est[f"{clave}_fallos"], est[f"{clave}_avisado"] = seguidos, avisado
    return out


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        log(f"fallo inesperado: {str(e)[:200]}")
        sys.exit(0)
