#!/usr/bin/env python3
"""
DAZMOND — Destacados del catálogo de Google (g:product_highlight y g:product_detail).

Estos dos campos mejoran la ficha en Google Shopping (puntos clave y tabla de datos junto a la foto). Se añaden a los
catálogos feeds/catalogo-en.xml y catalogo-es.xml desde feeds_and_pages.py (que importa partes_destacados) y SOLO con
datos reales de la pieza:
  · confección por encargo y envío con seguimiento (lo que ya dicen la política y los plazos del catálogo),
  · color (color_en / color_es), tallas disponibles, composición (material) y cuidados del proveedor si existen,
  · líneas reales de la ficha (corte, cierre, composición...) en el idioma de cada catálogo.
Nada de materiales o promesas inventados: cada frase pasa por las reglas de auditoria_externa y por dz_common.envio_veraz.

Uso:  python3 scripts/destacados_feed.py     (mide la cobertura, reescribe los catálogos y comprueba con la
                                              auditoría que siguen válidos; resultado en data/destacados_feed.json)
"""

import os
import re
import sys
import traceback
from html import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import textos_util as T  # noqa: E402
from dz_common import envio_veraz, load_json, notify  # noqa: E402

MOTOR = "destacados_feed"
MAX_FRASE = 150      # Google: cada punto clave, hasta 150 letras
MAX_PUNTOS = 6       # entre 2 y 6 puntos clave por artículo
ORDEN_TALLAS = ["XXS", "XS", "S", "M", "L", "XL", "2XL", "3XL", "4XL", "5XL", "6XL"]
TXT = {
    "en": {"made": "Made to order, just for you", "ship": "Tracked shipping included to the US, Canada and Spain",
           "sizes": "Available in sizes {a} to {b}", "sizes_n": "Available sizes: {lista}", "sec_prod": "Product",
           "sec_ship": "Shipping", "color": "Color", "talla": "Sizes", "prod": "Production", "prod_v": "Made to order",
           "mat": "Composition", "care": "Care", "plazo": "Delivery", "sec_mat": "Materials and care",
           "plazo_v": "Made in {a}-{b} business days, delivered with tracking in {c}-{d} business days"},
    "es": {"made": "Confección por encargo, solo para ti", "ship": "Envío con seguimiento incluido a EE. UU., Canadá y España",
           "sizes": "Disponible en tallas {a} a {b}", "sizes_n": "Tallas disponibles: {lista}", "sec_prod": "Producto",
           "sec_ship": "Envío", "color": "Color", "talla": "Tallas", "prod": "Producción", "prod_v": "Confección por encargo",
           "mat": "Composición", "care": "Cuidados", "plazo": "Entrega", "sec_mat": "Materiales y cuidados",
           "plazo_v": "Confección en {a}-{b} días laborables y entrega con seguimiento en {c}-{d} días laborables"},
}


def esc(s):
    return escape(str(s), quote=False)


def tallas_txt(sizes, lang):
    s = [str(x).strip() for x in sizes if str(x).strip()]
    if not s:
        return ""
    if all(x in ORDEN_TALLAS for x in s) and len(s) > 2:
        o = sorted(set(s), key=ORDEN_TALLAS.index)
        return TXT[lang]["sizes"].format(a=o[0], b=o[-1])
    return TXT[lang]["sizes_n"].format(lista=", ".join(dict.fromkeys(s))[:100])


def valida(frase, lang):
    """Solo frases cortas que pasan las reglas de la auditoría (marcas ajenas, promesas, idioma, emojis)."""
    f = re.sub(r"\s+", " ", frase or "").strip(" .·•-")
    if not 4 <= len(f) <= MAX_FRASE or envio_veraz(f) != f:
        return ""
    ok, _ = T.texto_limpio(f, lang)
    return f if ok else ""


def puntos(p, lang):
    """2-6 puntos clave con datos reales de la pieza."""
    t = TXT[lang]
    out = [t["made"]]
    for ln in T.lineas_reales(p, lang)[:3]:
        out.append(ln)
    ta = tallas_txt(p.get("sizes") or [], lang)
    if ta:
        out.append(ta)
    out.append(t["ship"])
    res = []
    for f in out:
        v = valida(f, lang)
        if v and v.lower() not in {x.lower() for x in res}:
            res.append(v)
    return res[:MAX_PUNTOS]


def detalles(p, lang, envio=(2, 7, 5, 15)):
    """Filas (sección, atributo, valor) reales."""
    t = TXT[lang]
    filas = []
    color = (p.get(f"color_{lang}") or p.get("color") or "").strip()
    if color:
        filas.append((t["sec_prod"], t["color"], color))
    ta = [str(x) for x in (p.get("sizes") or []) if str(x).strip()]
    if ta:
        filas.append((t["sec_prod"], t["talla"], ", ".join(dict.fromkeys(ta))))
    filas.append((t["sec_prod"], t["prod"], t["prod_v"]))
    # composición: una línea real de la ficha en el idioma del catálogo (o el campo material en inglés)
    mat = next((ln for ln in T.lineas_reales(p, lang) if "%" in ln or T.materiales_en(ln)), "")
    if not mat and lang == "en":
        mat = (p.get("material") or "").strip()
    if mat:
        filas.append((t["sec_mat"], t["mat"], mat))
    if lang == "en":   # el texto del proveedor está en inglés
        c = T.cuidados(p)
        if c:
            filas.append((t["sec_mat"], t["care"], " ".join(c)[:300]))
    filas.append((t["sec_ship"], t["plazo"], t["plazo_v"].format(a=envio[0], b=envio[1], c=envio[2], d=envio[3])))
    sanas = []
    for s, a, v in filas:
        v = re.sub(r"\s+", " ", v).strip()
        ok, _ = T.texto_limpio(v, lang)
        if v and ok and envio_veraz(v) == v:
            sanas.append((s, a, v[:1000]))
    return sanas


def partes_destacados(p, lang, envio=(2, 7, 5, 15)):
    """Etiquetas XML listas para pegar en el artículo del catálogo. Si algo falla devuelve [] (el catálogo sigue igual)."""
    try:
        ps = puntos(p, lang)
        if len(ps) < 2:
            return []
        out = [f"<g:product_highlight>{esc(f)}</g:product_highlight>" for f in ps]
        for s, a, v in detalles(p, lang, envio):
            out.append(f"<g:product_detail><g:section_name>{esc(s)}</g:section_name><g:attribute_name>{esc(a)}</g:attribute_name>"
                       f"<g:attribute_value>{esc(v)}</g:attribute_value></g:product_detail>")
        return out
    except Exception:
        return []


def main():
    import feeds_and_pages as fp
    import auditoria_externa as A
    cfg = load_json("config.json", {})
    site = "https://" + (cfg.get("domain") or "dazmond.com").replace("https://", "").strip("/")
    data, products = T.cargar()
    antes = T.foto_precios(products)
    show = fp.visible(products)
    cat_names = fp.names(load_json("catalog.json", {"menus": []}))
    rate = cfg.get("fx", {}).get("EUR", 0.92)
    met, ejemplos = {"piezas": len(show)}, []
    graves_total = 0
    for lang in ("en", "es"):
        n_con = sum(1 for p in show if partes_destacados(p, lang))
        pts = [len(puntos(p, lang)) for p in show]
        met[f"piezas_con_destacados_{lang}"] = n_con
        met[f"puntos_medios_{lang}"] = round(sum(pts) / max(1, len(pts)), 2)
        met[f"con_composicion_{lang}"] = sum(1 for p in show if any(a == TXT[lang]["mat"] for _, a, _ in detalles(p, lang)))
    # catálogo completo con los campos nuevos + auditoría (la misma de cada hora)
    productos = {p["id"]: p for p in products}
    idx_precio = {x["id"]: float(x.get("price_usd") or 0) for x in load_json("index.json", {"products": []}).get("products", [])}
    for p in show:
        idx_precio.setdefault(p["id"], float(p.get("price_usd") or 0))
    rep = A.Informe()
    for lang in ("en", "es"):
        xml = fp.feed(lang, show, site, cat_names, rate, excluir=frozenset())
        items = A.leer_items(xml)
        met[f"articulos_{lang}"] = len(items)
        met[f"articulos_con_highlight_{lang}"] = sum(1 for it in items if it.get("highlights"))
        met[f"highlights_fuera_de_rango_{lang}"] = sum(1 for it in items if it.get("highlights") and not 2 <= len(it["highlights"]) <= MAX_PUNTOS)
        A.auditar_catalogo(lang, items, productos, idx_precio, None, rep, site)
        if not ejemplos and items:
            it = next((i for i in items if i.get("highlights")), None)
            if it:
                ejemplos.append({"id": it["pid"], "idioma": lang, "highlights": it["highlights"], "detalles": it.get("details", [])})
    graves = rep.graves()
    resumen = rep.resumen()
    tipos_destacados = {k: v for k, v in resumen.items() if k.startswith("destacado")}
    met["productos_con_error_grave"] = len(graves)
    met["errores_de_destacados"] = sum(v["articulos"] for v in tipos_destacados.values())
    met["catalogo_valido"] = not tipos_destacados
    if T.precios_intactos(antes, products):
        met["ALERTA_precios"] = True
    T.registrar(MOTOR, met, {"ejemplos": ejemplos, "errores_de_destacados": tipos_destacados,
                             "errores_graves_por_tipo": {k: v["productos"] for k, v in resumen.items() if v["gravedad"] == "grave"}})
    T.log(MOTOR, f"{met['piezas']} piezas · destacados EN {met['piezas_con_destacados_en']} / ES {met['piezas_con_destacados_es']} · "
                 f"puntos medios {met['puntos_medios_en']}/{met['puntos_medios_es']} · errores de destacados: {met['errores_de_destacados']} · "
                 f"productos con error grave en el catálogo: {len(graves)}")
    if tipos_destacados:
        notify("🌟 Los destacados del catálogo de Google tienen fallos: " + ", ".join(f"{k} ({v['articulos']})" for k, v in tipos_destacados.items()))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        notify("🌟 Los destacados del catálogo tuvieron un fallo:\n" + traceback.format_exc()[-500:])
        sys.exit(0)
