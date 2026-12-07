#!/usr/bin/env python3
"""
AVISO DIARIO A BING (y Yandex, Seznam, Naver) con IndexNow — gratis y sin cuenta.

Cada día manda las direcciones nuevas o cambiadas de dazmond.com para que Bing las rastree enseguida:
la primera vez, todo el mapa del sitio; después, lo nuevo, la portada y las páginas de búsqueda (/shop/, /tienda/).
La clave pública está en /1772e8d68b7f4d2eab318716b1c5303b.txt (así lo pide IndexNow). Estado en data/indexnow.json.
"""

import hashlib
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import ROOT, load_json, save_json  # noqa: E402

KEY = "1772e8d68b7f4d2eab318716b1c5303b"
HOST = "dazmond.com"
TODAY = datetime.now(timezone.utc).strftime("%Y-%m-%d")
LOTE = 9000


def log(m):
    print(f"[indexnow] {m}", flush=True)


def urls_del_mapa():
    try:
        with open(os.path.join(ROOT, "sitemap.xml"), encoding="utf-8") as f:
            return re.findall(r"<loc>([^<]+)</loc>", f.read())
    except OSError:
        return []


def huella(url):
    """Huella del archivo de la página: si cambia, la página ha cambiado."""
    ruta = re.sub(r"^https?://[^/]+/?", "", url)
    f = os.path.join(ROOT, ruta, "index.html") if not ruta.endswith(".html") else os.path.join(ROOT, ruta)
    if not ruta:
        f = os.path.join(ROOT, "index.html")
    try:
        with open(f, "rb") as fh:
            return hashlib.md5(fh.read()).hexdigest()[:12]
    except OSError:
        return "?"


def enviar(urls):
    body = json.dumps({"host": HOST, "key": KEY, "keyLocation": f"https://{HOST}/{KEY}.txt", "urlList": urls}).encode()
    req = urllib.request.Request("https://api.indexnow.org/indexnow", data=body,
                                 headers={"Content-Type": "application/json; charset=utf-8"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.status


def main():
    st = load_json("indexnow.json", {"huellas": {}, "envios": []})
    if any(e.get("fecha") == TODAY and e.get("ok") for e in st.get("envios", [])):
        log("Hoy ya se avisó a Bing.")
        return 0
    todas = [u for u in urls_del_mapa() if HOST in u]
    hs = st.setdefault("huellas", {})
    nuevas = {u: huella(u) for u in todas}
    cambiadas = [u for u in todas if hs.get(u) != nuevas[u] or re.search(r"/(shop|tienda)/|dazmond\.com/?$", u)]
    if not cambiadas:
        log("Nada nuevo que avisar.")
        return 0
    ok = True
    for i in range(0, len(cambiadas), LOTE):
        trozo = cambiadas[i:i + LOTE]
        try:
            code = enviar(trozo)
            log(f"{len(trozo)} direcciones enviadas (respuesta {code})")
        except Exception as e:
            ok = False
            log(f"Bing no respondió: {e}")
            break
    if ok:
        for u in cambiadas:
            hs[u] = nuevas[u]
        st["huellas"] = {u: hs[u] for u in todas if u in hs}  # fuera lo que ya no existe
    st["envios"] = (st.get("envios") or [])[-30:] + [{"fecha": TODAY, "urls": len(cambiadas), "ok": ok}]
    save_json("indexnow.json", st)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        log(f"Error: {e}")
        sys.exit(0)
