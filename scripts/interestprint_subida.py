#!/usr/bin/env python3
"""
SUBIDA DIARIA A INTERESTPRINT — DAZMOND & Co. (solo este repositorio).

Cada día crea en InterestPrint los 30 siguientes productos de designs/interestprint/plan_interestprint.csv
que aún no estén creados, con la API (las mismas 3 llaves y la misma firma que scripts/order_router.py).
  - Solo usa los diseños de designs/interestprint/ de ESTE repositorio (DAZMOND & Co.). Nada de otra marca.
  - Guardias antes de crear: sin repetidos, archivo existente, aislamiento de marca (solo el diamante DAZMOND),
    sin marcas de IA ni marcas de terceros en el texto.
  - Lo creado se apunta en designs/interestprint/subidos.json: nunca se crea dos veces.
  - Si InterestPrint no tiene la llamada para crear productos, se apunta la respuesta exacta en
    subidos.json («api») y no se marca nada como creado (se vuelve a intentar al día siguiente).
  - Nunca imprime las llaves. Nada de pagos ni Stripe.

Uso: python scripts/interestprint_subida.py [--max 30] [--seco]
"""

import csv
import hashlib
import hmac
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
try:
    from dz_common import notify  # noqa: E402
except Exception:  # pragma: no cover
    def notify(text):
        print("[aviso]", text)

BRAND = "DAZMOND & Co."
REPO = "ivanjalda/dazmond-store"
PREFIJO = "dazmond-"           # todos los diseños de esta marca empiezan así
DIR = os.path.join(ROOT, "designs", "interestprint")
PLAN = os.path.join(DIR, "plan_interestprint.csv")
ESTADO = os.path.join(DIR, "subidos.json")
API = "https://app.interestprint.com/api/"
# Llamadas candidatas para crear un producto (la primera que responda sin «no existe» se queda en subidos.json).
CANDIDATAS = [x for x in (os.environ.get("INTERESTPRINT_PRODUCT_ENDPOINT") or "").split(",") if x.strip()] or [
    "product/create", "product/add", "products/create", "goods/create", "design/create"]

MARCA_HOMBRE = re.compile(r"\btiger\b|\btigre\b|immortal warrior", re.I)
MARCA_MUJER = re.compile(r"\bbunny\b|\bconejo\b|tough bitch", re.I)
MARCA_DPF = re.compile(r"\bdpf\b|premium fit|\btiger\b|\btigre\b|immortal warrior|\bbunny\b|\bconejo\b|tough bitch", re.I)
MARCA_DAZMOND = re.compile(r"dazmond", re.I)
# Marcas de IA y de terceros que nunca pueden salir en un producto.
PROHIBIDO = re.compile(r"\b(ai|a\.i\.|chatgpt|openai|gemini|midjourney|dall.?e|stable diffusion|generated|"
                       r"nike|adidas|puma|reebok|under armou?r|gymshark|lululemon|jordan|supreme|gucci|louis vuitton|"
                       r"chanel|prada|versace|balenciaga|dior|hermes|rolex|disney|marvel|nba|nfl|fifa|olympic)\b", re.I)
CALZADO = re.compile(r"sneaker|shoe|slide|boot|sandal|flip.?flop|clog|slipper", re.I)


def env(name):
    return (os.environ.get(name) or "").strip()


def ahora():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def cargar_estado():
    try:
        with open(ESTADO, encoding="utf-8") as f:
            st = json.load(f)
    except Exception:
        st = {}
    st.setdefault("marca", BRAND)
    st.setdefault("creados", {})
    st.setdefault("rechazados", {})
    st.setdefault("api", {})
    return st


def guardar_estado(st):
    with open(ESTADO, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")


def clave(r):
    return "|".join((r["product_type"].strip(), os.path.basename(r["design_file"].strip()), r["gender"].strip()))


def guardia(r):
    """Devuelve el motivo si la fila NO puede crearse; None si está bien."""
    if r.get("brand", "").strip() != BRAND:
        return f"la fila es de otra marca ({r.get('brand')})"
    f = r["design_file"].strip()
    if not f.startswith("designs/interestprint/") or ".." in f:
        return "diseño fuera de designs/interestprint/"
    if not os.path.basename(f).startswith(PREFIJO):
        return "el diseño no es de esta marca"
    if not os.path.exists(os.path.join(ROOT, f)):
        return "no existe el archivo del diseño"
    texto = " ".join((r["motif"], r["product_type"], r["line"], os.path.basename(f)))
    if PROHIBIDO.search(r["motif"] + " " + r["product_type"]):
        return "texto con marca de IA o de terceros"
    if MARCA_DPF.search(texto):
        return "DAZMOND solo lleva el diamante: nada de tigre, conejo ni DPF"
    if r["line"].strip() != "diamante":
        return "línea distinta de diamante"
    return None


def precio(r):
    """Precio bajo y competitivo: el suelo de la banda del plan, terminado en .99."""
    try:
        lo = float(str(r["price_band_usd"]).split("-")[0])
    except Exception:
        return None
    return round(lo + 0.99, 2)


def textos(r):
    motivo = re.sub(r"^zapatilla\s+", "", r["motif"].strip(), flags=re.I).title()
    color = r["colorway"].strip().title()
    tipo = r["product_type"].strip()
    titulo = f"{BRAND} {motivo} {tipo} - {color}"
    desc = (f"{titulo}. Original {BRAND} design \"{motivo}\" in {color.lower()}, printed on demand and made for you "
            f"when you order. Diamond emblem by DAZMOND & Co. / Diseño original de {BRAND} «{motivo}» en {color.lower()}, impreso por "
            f"encargo. Emblema del diamante de DAZMOND & Co.")
    return titulo, desc


def firma():
    auth = {"AppKey": env("INTERESTPRINT_APPKEY"), "StoreID": env("INTERESTPRINT_STOREID"),
            "Timestamp": str(int(time.time()))}
    base = "&".join(f"{k}={auth[k]}" for k in sorted(auth))
    auth["Sign"] = hmac.new(env("INTERESTPRINT_APPSECRET").encode(), base.encode(), hashlib.md5).hexdigest()
    return auth


def php_query(data, prefix=""):
    """Igual que http_build_query de PHP (InterestPrint lo espera así; copiado de order_router.py)."""
    out = []
    items = data.items() if isinstance(data, dict) else enumerate(data)
    for k, v in items:
        key = f"{prefix}[{k}]" if prefix else str(k)
        if isinstance(v, (dict, list)):
            out.append(php_query(v, key))
        else:
            out.append(urllib.parse.urlencode({key: "" if v is None else v}))
    return "&".join(x for x in out if x)


def limpio(txt):
    """Quita cualquier llave que la respuesta pudiera repetir (nunca se imprimen)."""
    txt = str(txt)
    for n in ("INTERESTPRINT_APPKEY", "INTERESTPRINT_APPSECRET", "INTERESTPRINT_STOREID"):
        v = env(n)
        if v and len(v) >= 4:
            txt = txt.replace(v, "***")
    return txt[:300]


def llamar(ruta, body):
    data = (php_query(body) + "&" + php_query(firma())).encode()
    req = urllib.request.Request(API + ruta, data=data, method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded",
                                          "User-Agent": "store-bot/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:
        return 0, f"error de conexión: {type(e).__name__}"


def interpretar(status, txt):
    """-> ('ok', id) | ('no_existe', motivo) | ('error', motivo)"""
    try:
        res = json.loads(txt)
    except Exception:
        if status in (404, 405) or "<html" in txt.lower() or re.search(r"fatal error|failed opening required", txt, re.I):
            m = re.search(r"Failed opening required '[^']*/([^/']+\.php)'", txt)
            return "no_existe", f"HTTP {status}, no es JSON" + (f" (falta en su servidor: {m.group(1)})" if m else "")
        return "error", f"HTTP {status}: {limpio(txt)}"
    if not isinstance(res, dict):
        return "error", limpio(res)
    msg = str(res.get("msg") or res.get("message") or res.get("error") or "")
    ok = str(res.get("code", res.get("status", ""))) in ("0", "200", "1", "true", "success") or res.get("success")
    if ok:
        d = res.get("data") if isinstance(res.get("data"), dict) else {}
        pid = d.get("product_id") or d.get("id") or d.get("sku") or res.get("product_id") or res.get("id")
        if pid:
            return "ok", str(pid)
        return "error", f"respuesta OK pero sin id de producto: {limpio(res)}"
    if status in (404, 405) or re.search(r"not (found|exist)|no such|unknown (method|action|api)|invalid (method|api|url)|"
                                         r"不存在|方法", msg, re.I):
        return "no_existe", f"HTTP {status}: {limpio(msg or res)}"
    return "error", f"HTTP {status}: {limpio(msg or res)}"


def cuerpo(r, titulo, desc, pvp):
    url = f"https://raw.githubusercontent.com/{REPO}/main/{r['design_file'].strip()}"
    sku = re.sub(r"[^a-z0-9]+", "-", f"{PREFIJO}{r['product_type']}-{os.path.basename(r['design_file'])}".lower())[:60]
    return {"product": {"title": titulo, "description": desc, "price": pvp, "currency": "USD",
                        "product_type": r["product_type"].strip(), "gender": r["gender"].strip(),
                        "color": r["colorway"].strip(), "brand": BRAND, "sku": sku.strip("-"),
                        "print_url": url, "images": [url], "prints": [{"position": "back", "url": url}]}}


def main():
    maximo = 30
    if "--max" in sys.argv:
        maximo = int(sys.argv[sys.argv.index("--max") + 1])
    seco = "--seco" in sys.argv
    if not seco and not (env("INTERESTPRINT_APPKEY") and env("INTERESTPRINT_APPSECRET") and env("INTERESTPRINT_STOREID")):
        print("Faltan las llaves de InterestPrint: no se hace nada.")
        return 0
    st = cargar_estado()
    with open(PLAN, encoding="utf-8") as f:
        filas = list(csv.DictReader(f))
    vistos, cola = set(), []
    for r in filas:
        k = clave(r)
        if k in vistos:
            st["rechazados"][k] = "repetido en el plan"
            continue
        vistos.add(k)
        if k in st["creados"]:
            continue
        motivo = guardia(r)
        if motivo:
            st["rechazados"][k] = motivo
            continue
        st["rechazados"].pop(k, None)
        cola.append(r)
    try:
        cola.sort(key=lambda r: int(r.get("batch_day") or 0))
    except Exception:
        pass
    cola = cola[:maximo]
    print(f"{BRAND}: {len(st['creados'])} ya creados, {len(cola)} en la tanda de hoy, "
          f"{len(st['rechazados'])} parados por las guardias.")
    if seco:
        for r in cola:
            print("  (seco)", textos(r)[0], precio(r))
        guardar_estado(st)
        return 0

    rutas = [st["api"]["ruta"]] if st["api"].get("ruta") else list(CANDIDATAS)
    creados_hoy, fallos = [], []
    for r in cola:
        titulo, desc = textos(r)
        pvp = precio(r)
        if pvp is None:
            st["rechazados"][clave(r)] = "precio del plan ilegible"
            continue
        body = cuerpo(r, titulo, desc, pvp)
        resultado = None
        for ruta in list(rutas):
            estado, info = interpretar(*llamar(ruta, body))
            print(f"  {ruta}: {estado} - {info[:160]}")
            if estado == "no_existe":
                rutas.remove(ruta)
                st["api"].setdefault("probadas", {})[ruta] = {"cuando": ahora(), "respuesta": info}
                continue
            resultado = (ruta, estado, info)
            break
        if not resultado:
            st["api"].update({"estado": "sin_llamada_para_crear_productos", "ultima_prueba": ahora()})
            break
        ruta, estado, info = resultado
        if estado == "ok":
            st["api"].update({"ruta": ruta, "estado": "funciona", "ultima_prueba": ahora()})
            st["creados"][clave(r)] = {"id": info, "titulo": titulo, "precio_usd": pvp, "fecha": ahora()}
            creados_hoy.append(titulo)
        else:
            fallos.append(info)
            st["api"].update({"ruta_probada": ruta, "estado": "error", "ultimo_error": info, "ultima_prueba": ahora()})
            if len(fallos) >= 3:   # la API rechaza el formato: no insistir hoy
                break
        time.sleep(1)
    guardar_estado(st)
    if creados_hoy:
        notify(f"🧵 {BRAND} · InterestPrint: {len(creados_hoy)} productos nuevos creados hoy "
               f"(total {len(st['creados'])}).")
    elif st["api"].get("estado") in ("sin_llamada_para_crear_productos", "error"):
        print("No se creó nada hoy. Detalle en designs/interestprint/subidos.json → api.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
