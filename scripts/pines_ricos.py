#!/usr/bin/env python3
"""
DAZMOND — Pines ricos: etiquetas Open Graph de producto en cada ficha /p/ (para Pinterest y Meta).

Las fichas ya llevaban og:type product y el precio. Este motor añade lo que Pinterest (Rich Pins) y Meta
(Facebook/Instagram) piden para leer la pieza como producto: disponibilidad, marca, estado nuevo, código de
la pieza y la moneda. Usa el precio REAL de la ficha (el de oferta si hay campaña) y nunca inventa nada.

Dos partes:
  1) metas(p, precio, site)  → lo usa el generador feeds_and_pages.py al escribir cada ficha.
  2) main()                  → AUDITA las fichas ya escritas (solo lee) y deja data/pines_ricos.json con
                               histórico de 30 días: fichas completas, etiquetas que faltan y fichas cuyo
                               precio de las etiquetas no coincide con el de la pieza (el de oferta si hay).
Telegram solo si aparece una incoherencia de precio (error real) o si el motor falla.
Uso:  python3 scripts/pines_ricos.py
"""

import html
import os
import re
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import ROOT, load_json, notify  # noqa: E402
from motores_util import guardar  # noqa: E402

MARCA = "DAZMOND & Co."
OBLIGATORIAS = ("og:type", "product:price:amount", "product:price:currency", "product:availability",
                "product:brand", "product:condition", "product:retailer_item_id")


def log(m):
    print(f"[pines] {m}", flush=True)


def _esc(s):
    return html.escape(str(s), quote=True)


def metas(p, precio, site=""):
    """Etiquetas <meta> de producto para la cabecera de la ficha. precio = el que paga el cliente (oferta si hay)."""
    return (f'<meta property="og:type" content="product">\n'
            f'<meta property="og:site_name" content="DAZMOND &amp; Co.">\n'
            f'<meta property="product:price:amount" content="{precio:.2f}">\n'
            f'<meta property="product:price:currency" content="USD">\n'
            f'<meta property="product:availability" content="in stock">\n'
            f'<meta property="product:condition" content="new">\n'
            f'<meta property="product:brand" content="{_esc(MARCA)}">\n'
            f'<meta property="product:retailer_item_id" content="{_esc(p["id"])}">\n'
            f'<meta property="og:price:amount" content="{precio:.2f}">\n'
            f'<meta property="og:price:currency" content="USD">')


def _leer_metas(texto):
    """Pares propiedad → valor de las etiquetas <meta property="..." content="...">."""
    out = {}
    for m in re.finditer(r'<meta\s+property="([^"]+)"\s+content="([^"]*)"', texto):
        out.setdefault(m.group(1), []).append(html.unescape(m.group(2)))
    return out


def _precio_real(p):
    return float((p.get("offer") or {}).get("price_usd", p.get("price_usd") or 0))


def auditar():
    """Revisa todas las fichas escritas. Devuelve (métricas, detalle)."""
    productos = {p["id"]: p for p in load_json("products.json", {"products": []}).get("products", [])}
    carpeta = os.path.join(ROOT, "p")
    fichas = completas = duplicadas = 0
    faltan, incoherentes = {}, []
    if os.path.isdir(carpeta):
        for pid in sorted(os.listdir(carpeta)):
            ruta = os.path.join(carpeta, pid, "index.html")
            if not os.path.isfile(ruta):
                continue
            fichas += 1
            with open(ruta, encoding="utf-8") as f:
                m = _leer_metas(f.read())
            falta = [k for k in OBLIGATORIAS if not m.get(k)]
            for k in falta:
                faltan[k] = faltan.get(k, 0) + 1
            if any(len(m.get(k, [])) > 1 for k in OBLIGATORIAS):
                duplicadas += 1
            if not falta:
                completas += 1
            p = productos.get(pid)
            if p and m.get("product:price:amount"):
                try:
                    if abs(float(m["product:price:amount"][0]) - _precio_real(p)) > 0.005:
                        incoherentes.append(pid)
                except ValueError:
                    incoherentes.append(pid)
    metricas = {"fichas": fichas, "completas": completas, "incompletas": fichas - completas,
                "con_etiqueta_repetida": duplicadas, "precio_incoherente": len(incoherentes),
                "porcentaje_completas": round(100 * completas / fichas, 1) if fichas else 0.0}
    return metricas, {"faltan": faltan, "ejemplos_incoherentes": incoherentes[:10]}


def main():
    metricas, detalle = auditar()
    previo = guardar("pines_ricos", metricas, detalle)
    log(f"{metricas['completas']}/{metricas['fichas']} fichas con todas las etiquetas ({metricas['porcentaje_completas']} %), "
        f"{metricas['precio_incoherente']} con precio distinto")
    if metricas["precio_incoherente"] and metricas["precio_incoherente"] > (previo or {}).get("precio_incoherente", 0):
        notify(f"📌 Pines ricos: {metricas['precio_incoherente']} fichas muestran a Pinterest y Meta un precio distinto "
               f"del de la pieza. Se corrige solo en la próxima vuelta de la tienda; si se repite, lo reviso.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        notify("📌 Pines ricos: el motor ha fallado esta vez; la tienda sigue igual. Lo reintento en la próxima vuelta.")
        sys.exit(0)
