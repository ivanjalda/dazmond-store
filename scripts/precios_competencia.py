#!/usr/bin/env python3
"""
Motor semanal de PRECIOS DE LA COMPETENCIA (solo DAZMOND) - punto 34 del plan.

Cada lunes (el día se comprueba aquí dentro; el workflow lo llama a diario) lee de nuevo el precio PÚBLICO
de una lista de fichas de competidores (data/config.json -> precios_competencia.urls) usando su dato
estructurado JSON-LD (Product/Offer: price y priceCurrency). Solo librería estándar.

Reglas:
  - respeta robots.txt; 1 página por dominio y vuelta (rota: lee primero la ficha más antigua de cada dominio);
  - tiempo de espera corto (10 s); si una ficha falla se conserva su último precio conocido;
  - guarda data/precios_competencia.json (precio por ficha y categoría, histórico de 12 semanas);
  - avisa por Telegram (notify) SOLO si la mediana de una categoría se mueve más de un 10 %;
  - NUNCA cambia precios: solo deja la propuesta al día en yarvis/propuestas/ (.md y .csv).

Uso:
  python scripts/precios_competencia.py                  # solo actúa los lunes
  python scripts/precios_competencia.py --forzar         # lee la web hoy aunque no sea lunes
  python scripts/precios_competencia.py --solo-propuesta # sin red: recalcula la propuesta con lo guardado
"""

import csv
import json
import math
import os
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from html.parser import HTMLParser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import NOW, ROOT, TODAY, load_json, notify, save_json  # noqa: E402

UA = "Mozilla/5.0 (compatible; DAZMOND-precios/1.0; +https://dazmond.com)"
TIMEOUT = 10
MAX_BYTES = 2_500_000
SEMANAS = 12
DATOS = "precios_competencia.json"
PROPUESTAS = os.path.join(ROOT, "yarvis", "propuestas")
FICHERO_SUELO = os.path.join(PROPUESTAS, "precios_suelo.csv")
MIN_FICHAS = 3  # menos fichas con precio que esto: no se propone nada para esa categoría


def log(m):
    print(f"[precios-competencia] {m}")


# ----------------------------------------------------------------- JSON-LD
class _Bloques(HTMLParser):
    """Recoge el texto de cada <script type="application/ld+json">."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.bloques = []
        self._dentro = False
        self._buf = []

    def handle_starttag(self, tag, attrs):
        if tag == "script" and "ld+json" in (dict(attrs).get("type") or "").lower():
            self._dentro, self._buf = True, []

    def handle_endtag(self, tag):
        if tag == "script" and self._dentro:
            self._dentro = False
            self.bloques.append("".join(self._buf))

    def handle_data(self, data):
        if self._dentro:
            self._buf.append(data)


def a_numero(v):
    """'1,195.00' -> 1195.0; devuelve None si no es un precio válido."""
    try:
        n = float(str(v).replace("$", "").replace(",", "").strip())
    except (TypeError, ValueError):
        return None
    return n if 0 < n < 20000 else None


def _tipo_es(obj, *nombres):
    t = obj.get("@type")
    t = t if isinstance(t, list) else [t]
    return any(x in nombres for x in t)


def _ofertas(obj, out):
    """Reúne (precio, moneda) de 'offers' y, en fichas con variantes, de 'hasVariant'."""
    if isinstance(obj, list):
        for x in obj:
            _ofertas(x, out)
        return
    if not isinstance(obj, dict):
        return
    if _tipo_es(obj, "Offer", "AggregateOffer"):
        p = a_numero(obj.get("price"))
        if p is None:
            p = a_numero(obj.get("lowPrice"))
        # precio de lista: si la oferta es una rebaja con precio tachado (priceSpecification), cuenta el tachado
        espec = obj.get("priceSpecification")
        for e in (espec if isinstance(espec, list) else [espec]):
            if isinstance(e, dict) and "strikethrough" in str(e.get("priceType", "")).lower():
                lista = a_numero(e.get("price"))
                if lista:
                    p = max(p or 0, lista)
        if p is not None:
            out.append((p, str(obj.get("priceCurrency") or "").upper()))
    for clave in ("offers", "hasVariant"):
        if clave in obj:
            _ofertas(obj[clave], out)


def _productos(obj, out):
    """Busca fichas Product/ProductGroup en cualquier parte (incluido @graph)."""
    if isinstance(obj, list):
        for x in obj:
            _productos(x, out)
    elif isinstance(obj, dict):
        if _tipo_es(obj, "Product", "ProductGroup"):
            out.append(obj)
        if "@graph" in obj:
            _productos(obj["@graph"], out)


def extraer_precio(html):
    """(precio, moneda) con el precio de lista más bajo de la ficha en USD, o None si no hay JSON-LD válido."""
    p = _Bloques()
    try:
        p.feed(html)
        p.close()
    except Exception:
        pass
    ofertas = []
    for texto in p.bloques:
        try:
            dato = json.loads(texto)
        except ValueError:
            continue
        prods = []
        _productos(dato, prods)
        for pr in prods:
            _ofertas(pr, ofertas)
    if not ofertas:
        return None
    usd = [o for o in ofertas if o[1] == "USD"]
    if not usd:
        return None  # nunca se mezclan monedas
    return min(o[0] for o in usd), "USD"


# ----------------------------------------------------------------- red (con robots.txt)
_robots = {}


def abrir(url, timeout=TIMEOUT):
    """Lee una dirección y devuelve su texto. Aparte para poder simularla en las pruebas."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,*/*",
                                               "Accept-Language": "en-US,en;q=0.9"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read(MAX_BYTES)
        cs = r.headers.get_content_charset() or "utf-8"
    return raw.decode(cs, "ignore")


def permitido(url):
    """True solo si robots.txt deja entrar. Sin robots.txt (404) se permite; si no se puede leer, no se entra."""
    pu = urllib.parse.urlparse(url)
    base = f"{pu.scheme}://{pu.netloc}"
    if base not in _robots:
        rp = urllib.robotparser.RobotFileParser()
        try:
            rp.parse(abrir(base + "/robots.txt", timeout=8).splitlines())
            _robots[base] = rp
        except urllib.error.HTTPError as e:
            _robots[base] = False if e.code in (401, 403) else True
        except Exception:
            _robots[base] = False
    r = _robots[base]
    if isinstance(r, bool):
        return r
    return r.can_fetch(UA, url) and r.can_fetch("*", url)


def leer_ficha(url):
    """Devuelve (estado, precio): estado = ok | robots | sin_jsonld | error."""
    try:
        if not permitido(url):
            return "robots", None
        html = abrir(url)
    except Exception as e:  # red, 403, 404, tiempo agotado...
        log(f"  error de red: {str(e)[:80]}")
        return "error", None
    r = extraer_precio(html)
    if not r:
        return "sin_jsonld", None
    return "ok", r[0]


# ----------------------------------------------------------------- estado guardado
def cargar_config():
    cfg = load_json("config.json", {}).get("precios_competencia") or {}
    cfg.setdefault("urls", [])
    cfg.setdefault("categorias", {})
    return cfg


def sembrar(cfg, datos):
    """Primera vez: toma los precios de la investigación inicial (precio_inicial) como punto de partida."""
    datos.setdefault("urls", {})
    datos.setdefault("categorias", {})
    for f in cfg["urls"]:
        u = datos["urls"].setdefault(f["url"], {})
        u.update({"categoria": f["categoria"], "marca": f.get("marca", ""), "nombre": f.get("nombre", "")})
        if "precio" not in u and f.get("precio_inicial") is not None:
            u.update({"precio": f["precio_inicial"], "moneda": "USD", "fecha": f.get("fecha_inicial", TODAY),
                      "fuente": "investigacion", "estado": "inicial",
                      "historial": [{"fecha": f.get("fecha_inicial", TODAY), "precio": f["precio_inicial"]}]})
    vivas = {f["url"] for f in cfg["urls"]}
    for url in [x for x in datos["urls"] if x not in vivas]:
        del datos["urls"][url]  # ficha quitada de la lista


def elegir(cfg, datos):
    """Una ficha por dominio: la leída hace más tiempo (nunca leída primero)."""
    por_dominio = {}
    for f in cfg["urls"]:
        por_dominio.setdefault(urllib.parse.urlparse(f["url"]).netloc, []).append(f["url"])
    return [min(urls, key=lambda u: datos["urls"].get(u, {}).get("ultima_lectura") or "") for urls in por_dominio.values()]


def registrar(datos, url, estado, precio):
    u = datos["urls"][url]
    u["ultima_lectura"] = TODAY
    u["estado"] = estado
    if estado != "ok":
        u["fallos"] = u.get("fallos", 0) + 1
        return
    u["fallos"] = 0
    u.update({"precio": precio, "moneda": "USD", "fecha": TODAY, "fuente": "web"})
    hist = u.setdefault("historial", [])
    hist.append({"fecha": TODAY, "precio": precio})
    u["historial"] = hist[-SEMANAS:]


def semana_iso():
    y, w, _ = NOW.isocalendar()
    return f"{y}-W{w:02d}"


def precios_categoria(datos, cat):
    return [u["precio"] for u in datos["urls"].values() if u.get("categoria") == cat and u.get("precio")]


def actualizar_categorias(cfg, datos):
    """Calcula la mediana de cada categoría, la guarda (12 semanas) y devuelve los avisos de cambio > umbral."""
    avisos, umbral, sem = [], float(cfg.get("aviso_cambio_pct", 10)), semana_iso()
    for cat in cfg["categorias"]:
        precios = precios_categoria(datos, cat)
        if len(precios) < MIN_FICHAS:
            continue
        med = round(statistics.median(precios), 2)
        c = datos["categorias"].setdefault(cat, {"historial": []})
        hist = [h for h in c["historial"] if h["semana"] != sem]  # lo de esta semana se reescribe
        previa = hist[-1]["mediana"] if hist else None
        hist.append({"semana": sem, "fecha": TODAY, "mediana": med, "fichas": len(precios)})
        c.update({"mediana": med, "fichas": len(precios), "fecha": TODAY, "historial": hist[-SEMANAS:]})
        if previa:
            cambio = (med - previa) / previa * 100
            if abs(cambio) > umbral:
                nombre = cfg["categorias"][cat].get("nombre", cat)
                avisos.append(f"{nombre}: la mediana de la competencia pasó de {previa:g} a {med:g} USD "
                              f"({'+' if cambio > 0 else ''}{cambio:.0f} %).")
    return avisos


# ----------------------------------------------------------------- propuesta de precios
def r99(v):
    """Redondea a un precio acabado en .99."""
    return max(0.99, math.floor(v + 0.5) - 0.01)


def techo99(v):
    """El precio .99 más pequeño que no queda por debajo de v."""
    return math.ceil(v + 0.01) - 0.01


def cargar_productos():
    ruta = os.environ.get("PRECIOS_PRODUCTS") or os.path.join(ROOT, "data", "products.json")
    if not os.path.exists(ruta):
        return []
    with open(ruta, encoding="utf-8") as f:
        d = json.load(f)
    lista = d.get("products", []) if isinstance(d, dict) else d
    return [p for p in lista if not p.get("draft") and not p.get("hidden") and p.get("available", True)]


def cargar_suelos():
    ruta = os.environ.get("PRECIOS_SUELO") or FICHERO_SUELO
    out = {}
    if os.path.exists(ruta):
        with open(ruta, encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f, delimiter=";"):
                try:
                    out[r["id"]] = float(r["suelo"])
                except (ValueError, KeyError):
                    pass
    return out


def grupo_de(p):
    return (p.get("categories") or [""])[0]


def rangos(cfg, datos):
    """Rango propuesto por categoría = factor_min..factor_max de la mediana de la competencia."""
    fmin, fmax = float(cfg.get("factor_min", 0.45)), float(cfg.get("factor_max", 0.60))
    out = {}
    for cat in cfg["categorias"]:
        precios = precios_categoria(datos, cat)
        if len(precios) < MIN_FICHAS:
            out[cat] = None
            continue
        med = statistics.median(precios)
        out[cat] = {"mediana": round(med, 2), "min": r99(med * fmin), "max": r99(med * fmax), "fichas": len(precios)}
    return out


def proponer(cfg, datos, productos, suelos):
    """Una fila por producto a la venta. No toca ningún precio: solo calcula la propuesta."""
    rg = rangos(cfg, datos)
    cat_de = {g: c for c, v in cfg["categorias"].items() for g in v.get("grupos", [])}
    por_cat = {}
    for p in productos:
        por_cat.setdefault(cat_de.get(grupo_de(p), ""), []).append(p)
    filas = []
    for p in productos:
        cat = cat_de.get(grupo_de(p), "")
        precio, suelo = p.get("price_usd"), suelos.get(p["id"])
        fila = {"id": p["id"], "nombre": p.get("name_es") or p.get("name_en") or p.get("source_title", ""),
                "categoria": cfg["categorias"][cat]["nombre"] if cat else "(no estudiada)", "grupo_tienda": grupo_de(p),
                "precio_actual": precio, "suelo": suelo, "rango_min": "", "rango_max": "", "precio_propuesto": "",
                "cambio_pct": "", "nota": ""}
        r = rg.get(cat) if cat else None
        if not cat:
            fila["nota"] = "categoría no estudiada todavía"
        elif not r:
            fila["nota"] = "faltan fichas de competencia: sin propuesta"
        elif suelo is None:
            fila.update({"rango_min": r["min"], "rango_max": r["max"]})
            fila["nota"] = "faltan coste o envío: no se propone precio"
        else:
            fila.update({"rango_min": r["min"], "rango_max": r["max"]})
            sueltos = sorted(suelos[x["id"]] for x in por_cat[cat] if x["id"] in suelos)
            # posición de la pieza entre las de su categoría según su suelo (más coste = más arriba en el rango)
            pos = sum(1 for s in sueltos if s < suelo) / (len(sueltos) - 1) if len(sueltos) > 1 else 0.5
            nuevo = r99(r["min"] + (r["max"] - r["min"]) * pos)
            minimo = techo99(suelo)
            if nuevo < minimo:
                nuevo = minimo
                fila["nota"] = "el suelo con beneficio es mayor que el rango: se queda en el suelo"
            fila["precio_propuesto"] = round(nuevo, 2)
            if precio:
                fila["cambio_pct"] = round((nuevo - precio) / precio * 100, 1)
        filas.append(fila)
    return filas, rg


def mediana(vals):
    vals = [v for v in vals if isinstance(v, (int, float))]
    return round(statistics.median(vals), 2) if vals else None


def escribir_csv(filas):
    os.makedirs(PROPUESTAS, exist_ok=True)
    cols = ["id", "nombre", "categoria", "grupo_tienda", "precio_actual", "suelo", "rango_min", "rango_max",
            "precio_propuesto", "cambio_pct", "nota"]
    with open(os.path.join(PROPUESTAS, "precios_competencia.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(cols)
        for r in filas:
            w.writerow([("" if r[c] is None else r[c]) for c in cols])


def confianza(datos, cat):
    marcas = {u["marca"] for u in datos["urls"].values() if u.get("categoria") == cat and u.get("precio")}
    return "alta" if len(marcas) >= 3 else "media" if len(marcas) == 2 else "baja"


def escribir_md(cfg, datos, filas, rg):
    fmin, fmax = int(float(cfg.get("factor_min", 0.45)) * 100), int(float(cfg.get("factor_max", 0.60)) * 100)
    L = ["# Precios de la competencia y propuesta de precios (DAZMOND)", "",
         f"Actualizado: {TODAY}. **Es solo una propuesta: no se ha cambiado ningún precio.** "
         "Cada lunes el motor vuelve a leer las fichas de abajo y deja esta propuesta al día.", "",
         "## Resumen por categoría", "",
         "| Categoría | Piezas a la venta | Mediana competencia (USD) | Nuestro precio mediano | Nuestro suelo mediano | Rango propuesto | Confianza |",
         "|---|---|---|---|---|---|---|"]
    for cat, v in cfg["categorias"].items():
        fs = [f for f in filas if f["categoria"] == v["nombre"]]
        r = rg.get(cat)
        rango = f"{r['min']:g} - {r['max']:g}" if r else "sin datos suficientes"
        L.append(f"| {v['nombre']} | {len(fs)} | {r['mediana'] if r else '-'} | {mediana([f['precio_actual'] for f in fs]) or '-'} "
                 f"| {mediana([f['suelo'] for f in fs]) or '-'} | {rango} | {confianza(datos, cat)} |")
    L += ["", "## Por qué ese rango", "",
          f"El rango propuesto es del {fmin} % al {fmax} % de la mediana de la competencia. Motivo: somos una marca nueva "
          "con diseños por encargo, así que conviene ir claramente por debajo de las marcas de lujo accesible ya conocidas, "
          "pero sin parecer de saldo. Es un criterio de negocio (se puede ajustar con `factor_min` y `factor_max` en "
          "`data/config.json`), no un dato medido. Dentro del rango, cada pieza sube o baja según su coste, y nunca queda por "
          "debajo de su suelo con beneficio.", ""]
    for cat, v in cfg["categorias"].items():
        r = rg.get(cat)
        fs = [f for f in filas if f["categoria"] == v["nombre"]]
        L += [f"### {v['nombre']}", ""]
        if r:
            hoy = mediana([f["precio_actual"] for f in fs])
            if hoy is not None and hoy < r["min"]:
                est = "hoy estamos por debajo del rango: hay margen para subir con calidad"
                if hoy * 2 < r["min"]:
                    est += ". El salto es muy grande (más del doble): conviene subir por fases y vigilar las ventas entre paso y paso"
            elif hoy is not None and hoy > r["max"]:
                est = "hoy estamos por encima del rango"
            else:
                est = "hoy estamos dentro del rango"
            L.append(f"Rango propuesto: **{r['min']:g} - {r['max']:g} USD** (mediana de la competencia {r['mediana']:g}); {est}.")
        else:
            L.append("Sin datos suficientes de competencia: no se propone precio.")
        if v.get("nota"):
            L.append(f"\nNota: {v['nota']}")
        L += ["", "| Marca | Ficha | Precio (USD) | Fecha | Estado |", "|---|---|---|---|---|"]
        for url, u in datos["urls"].items():
            if u.get("categoria") == cat:
                L.append(f"| {u['marca']} | [{u['nombre']}]({url}) | {u.get('precio', '-')} | {u.get('fecha', '-')} | {u.get('estado', '-')} |")
        L.append("")
    L += ["## Límites", "",
          "- Los precios son los públicos y de lista que se ven en cada ficha de EE. UU. en la fecha indicada; no incluyen rebajas puntuales ni envío.",
          "- Todas las marcas de la lista son de gama alta o lujo accesible. No se encontró dato fiable de marcas de gama media con diseño por encargo; si aparece, se puede añadir a la lista.",
          "- Estado `inicial` = precio anotado en la investigación; `ok` = releído por el motor; `robots`, `sin_jsonld` o `error` = no se pudo leer y se conserva el último precio.", ""]
    with open(os.path.join(PROPUESTAS, "precios_competencia.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L))


# ----------------------------------------------------------------- principal
def main(argv):
    cfg = cargar_config()
    if cfg.get("activo") is False or not cfg["urls"]:
        log("desactivado o sin fichas: nada que hacer")
        return 0
    forzar, solo_prop = "--forzar" in argv, "--solo-propuesta" in argv
    if not (forzar or solo_prop) and NOW.weekday() != int(cfg.get("dia_semana", 0)):
        log("hoy no es lunes: no se lee la web")
        return 0
    datos = load_json(DATOS, {})
    sembrar(cfg, datos)
    avisos = []
    if not solo_prop:
        for url in elegir(cfg, datos):
            estado, precio = leer_ficha(url)
            registrar(datos, url, estado, precio)
            log(f"{urllib.parse.urlparse(url).netloc}: {estado}" + (f" {precio:g} USD" if precio else ""))
            time.sleep(1)
        avisos = actualizar_categorias(cfg, datos)
    elif not datos.get("categorias"):
        actualizar_categorias(cfg, datos)  # primera siembra sin red
    datos["actualizado"] = TODAY
    save_json(DATOS, datos)
    filas, rg = proponer(cfg, datos, cargar_productos(), cargar_suelos())
    escribir_csv(filas)
    escribir_md(cfg, datos, filas, rg)
    log(f"propuesta al día: {len(filas)} piezas")
    if avisos:
        notify("Precios de la competencia: hay cambios importantes.\n" + "\n".join(avisos) +
               "\nLa propuesta de precios está al día en yarvis/propuestas/. No se ha cambiado ningún precio.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception as e:  # el motor nunca debe romper el motor diario
        log(f"error inesperado: {str(e)[:200]}")
        sys.exit(0)
