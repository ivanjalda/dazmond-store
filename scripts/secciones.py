#!/usr/bin/env python3
"""
MOTOR DE SECCIONES DAZMOND — cada producto en su sitio (hombre / mujer).

· Mira la foto de cada calzado y prenda que está a la vez en HOMBRE y MUJER (o que solo está en una)
  y decide con IA (Gemini, gratis) si es de estilo masculino, femenino o de verdad unisex.
· Lo masculino sale de las secciones de mujer; lo femenino sale de las de hombre. Lo unisex de verdad
  (chanclas, pantuflas, zuecos...) se queda en las dos.
· Guarda cada decisión en data/secciones_ia.json: cada producto se mira una sola vez y la decisión
  se vuelve a aplicar en cada vuelta (aunque otro motor rehaga las secciones).
· De paso arregla nombres con palabras repetidas («Zapatos Zapatos Acuáticos» → «Zapatos Acuáticos»).
Se llama desde calidad.py en cada vuelta de la tienda.
"""

import re

from dz_common import load_json, save_json

MAX_IA_POR_VUELTA = 40
GRUPOS = (("calzado-hombre", "calzado-mujer"), ("hombre", "mujer"))

PROMPT = ("Eres el jefe de producto de una tienda de moda de lujo. Mira esta foto y di para quién es la pieza "
          "por su estilo, forma y colores (como lo colocaría Zara o Gucci en su web). Responde SOLO JSON: "
          '{"para": "hombre" | "mujer" | "unisex"}. Usa "unisex" solo si de verdad encaja igual en los dos '
          "(por ejemplo chanclas lisas, pantuflas, zuecos o una camiseta básica de logo).")


def log(m):
    print(f"[secciones] {m}", flush=True)


def _sin_repetidas(nombre):
    if not nombre:
        return nombre
    return re.sub(r"\b(\w+)(\s+\1\b)+", r"\1", nombre, flags=re.I)


def _equivalente(cat, de, a, existentes):
    """calzado-mujer/zapatillas → calzado-hombre/zapatillas-hombre (la que exista)."""
    sub = cat.split("/", 1)[1] if "/" in cat else ""
    base = re.sub(r"-(hombre|mujer)$", "", sub)
    for cand in (f"{a}/{base}-{a.split('-')[-1]}", f"{a}/{base}", f"{a}/{sub}"):
        if cand in existentes:
            return cand
    return next((c for c in existentes if c.startswith(a + "/") and base and base.split("-")[0] in c), None)


def aplicar(ps, gemini_vision=None, bajar=None, foto=None, site="https://dazmond.com"):
    st = load_json("secciones_ia.json", {"decisiones": {}})
    dec = st.setdefault("decisiones", {})
    existentes = {c for p in ps for c in (p.get("categories") or [])}
    nuevos_ia, cambios, nombres = 0, 0, 0

    retirados = 0
    for p in ps:
        # proveedores sin pedido automático (POPCUSTOMS / Inkpod, SKU tipo «ABCD1234-1»): fuera de la venta
        sm = p.get("sku_map") or {}
        if (p.get("supplier") == "Shopify" and sm and re.match(r"^[A-Z0-9]{8}-\d+$", str(next(iter(sm.values()))))
                and p.get("archived") not in ("manual", "descartado", "retirado")):
            p["hidden"], p["available"], p["archived"] = True, False, "manual"
            p["hidden_reason"] = "proveedor sin pedido automático (se sustituye)"
            retirados += 1
        for k in ("name_es", "name_en"):
            limpio = _sin_repetidas(p.get(k))
            if limpio and limpio != p.get(k):
                p[k] = limpio
                nombres += 1
        if p.get("hidden"):
            continue
        cats = list(p.get("categories") or [])
        for hom, muj in GRUPOS:
            en_h = [c for c in cats if c == hom or c.startswith(hom + "/")]
            en_m = [c for c in cats if c == muj or c.startswith(muj + "/")]
            if not en_h and not en_m:
                continue
            pid = p.get("id")
            d = dec.get(pid)
            if d is None:
                if gemini_vision is None or nuevos_ia >= MAX_IA_POR_VUELTA:
                    continue
                img = bajar(foto(p), site) if (bajar and foto) else None
                if not img:
                    continue
                res = gemini_vision(img, PROMPT + f" Nombre del producto: «{p.get('name_es') or p.get('name_en')}».")
                nuevos_ia += 1
                if not res or res.get("para") not in ("hombre", "mujer", "unisex"):
                    continue
                d = dec[pid] = res["para"]
            quitar, poner, nuevo_genero = [], [], None
            if d == "hombre" and en_m:
                quitar, nuevo_genero = en_m, "men"
                if not en_h:
                    poner = [e for e in {_equivalente(c, muj, hom, existentes) for c in en_m} if e]
            elif d == "mujer" and en_h:
                quitar, nuevo_genero = en_h, "women"
                if not en_m:
                    poner = [e for e in {_equivalente(c, hom, muj, existentes) for c in en_h} if e]
            nuevas = [c for c in cats if c not in quitar] + [c for c in poner if c not in cats]
            if quitar and any(c.startswith(hom) or c.startswith(muj) for c in nuevas):
                cats = nuevas
                p["gender"] = nuevo_genero
                cambios += 1
            break
        if cats:
            p["categories"] = cats

    save_json("secciones_ia.json", st)
    log(f"{nuevos_ia} fotos revisadas hoy · {cambios} productos recolocados · {nombres} nombres limpiados "
        f"· {len(dec)} decisiones guardadas · {retirados} retirados por proveedor sin pedido automático")
    return cambios + nombres
