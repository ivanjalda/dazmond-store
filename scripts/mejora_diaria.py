#!/usr/bin/env python3
"""
Motor de mejora diaria. Se ejecuta en cada pasada horaria, pero trabaja UNA vez al día.

Cada día:
  1. Mide la tienda: productos en la web, novedades, ventas de las últimas 24 h y de 30 días (Stripe).
  2. Pule fichas: hasta 25 productos al día con textos flojos (sin descripción, muy corta,
     nombre demasiado largo o sin versión en inglés) se reescriben con IA (Gemini, gratis)
     con tono de marca premium y palabras que la gente busca en Google.
  3. Destaca lo que funciona: los más vendidos suben arriba y llevan la etiqueta «Más vendido»;
     las novedades de la semana llevan «Nuevo».
  4. Te manda por Telegram el informe del día con 3 ideas concretas de crecimiento (IA).
Nunca toca precios ni pagos.
"""

import json
import os
import re
import sys
import traceback
from datetime import timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import NOW, ROOT, TODAY, load_json, notify, save_json  # noqa: E402

PER_DAY = 25


def log(msg):
    print(f"[mejora] {msg}", flush=True)


def brand():
    if os.path.exists(os.path.join(ROOT, "scripts", "dpf_settings.py")):
        return "dpf", "DAZ Premium Fit", ("ropa deportiva premium y suplementos (marca registrada DAZ Premium Fit®), "
                                          "estilo Nike/Adidas, negro, blanco, rojo y dorado")
    return "dazmond", "DAZMOND & Co.", "moda de lujo americana, elegante y exclusiva"


def weak(p):
    d = (p.get("desc_es") or "").strip()
    return (not str(p.get("id", "")).startswith("productifi-") and not p.get("hidden") and p.get("available") is not False and not p.get("locked_copy")
            and not p.get("mejora_txt")
            and (len(d) < 140 or not (p.get("desc_en") or "").strip() or len(p.get("name_es") or "") > 70))


def polish(p, kind, bname, style):
    try:
        import ai_vision
    except Exception:
        return False
    prompt = (f"Eres el redactor de la tienda {bname} ({style}). Reescribe la ficha de este producto para venderlo más "
              f"y salir mejor en Google. Producto: nombre ES «{p.get('name_es')}», nombre EN «{p.get('name_en')}», "
              f"texto actual «{(p.get('desc_es') or p.get('source_title') or '')[:600]}». "
              "Reglas: no inventes materiales, tallas, medidas ni efectos de salud; nombre de máximo 60 caracteres; "
              "descripción de 2-3 frases (220-380 caracteres), con beneficio claro y palabras que se buscan. "
              'Responde SOLO JSON: {"name_es":"","name_en":"","desc_es":"","desc_en":""}')
    out = ai_vision.generate_json({"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                                   "generationConfig": {"responseMimeType": "application/json", "temperature": 0.6}})
    if not out or not all(out.get(k) for k in ("name_es", "name_en", "desc_es", "desc_en")):
        return False
    if re.search(r"(cura|cures|trata|treats|previene|prevents|garantiza)", out["desc_es"] + out["desc_en"], re.I):
        return False  # nada de promesas de salud
    for k in ("name_es", "name_en"):
        p[k] = out[k].strip()[:70]
    for k in ("desc_es", "desc_en"):
        p[k] = out[k].strip()[:600]
    p["mejora_txt"] = TODAY
    p["locked_copy"] = True  # el motor no lo vuelve a pisar con la plantilla
    return True


def sales():
    try:
        from autonomous_store_engine import stripe_sales
        return stripe_sales({}) or {}
    except Exception:
        return {}


def embudo_ctx():
    """Embudo real de data/embudo.json (vacío si no existe o hay pocos datos)."""
    try:
        import embudo
        c = embudo.contexto_ia()
        return f" {c}" if c else ""
    except Exception:
        return ""


def main():
    st = load_json("mejora.json", {"day": "", "history": []})
    if st.get("day") == TODAY:
        log("hoy ya se hizo la mejora diaria")
        return 0
    kind, bname, style = brand()
    data = load_json("products.json", {"products": []})
    products = data.get("products", [])
    vis = [p for p in products if not p.get("hidden") and p.get("available") is not False]

    # 1) medir
    s = sales()
    sold30 = sum(v.get("sales_30d", 0) for v in s.values())
    sold_today = sum(v.get("sales_today", 0) for v in s.values())
    rev30 = sum(v.get("revenue_30d", 0) for v in s.values())
    week_ago = (NOW - timedelta(days=7)).strftime("%Y-%m-%d")
    new_week = [p for p in vis if str(p.get("created", ""))[:10] >= week_ago]

    # 2) pulir fichas
    done = 0
    for p in [p for p in vis if weak(p)][:PER_DAY]:
        if polish(p, kind, bname, style):
            done += 1

    # 3) destacar lo que funciona
    best = sorted([p for p in vis if s.get(p["id"], {}).get("sales_30d")],
                  key=lambda p: -s[p["id"]]["sales_30d"])[:8]
    for p in vis:
        if p.get("badge") in ("bestseller", "new", "Más vendido", "Nuevo"):
            p.pop("badge", None)
    for i, p in enumerate(best):
        p["badge"] = "bestseller"
        p["rank"] = i + 1
    for p in new_week[:12]:
        p.setdefault("badge", "new")
    data["products"] = products
    save_json("products.json", data)
    try:  # la web se actualiza ya con los textos y etiquetas nuevos
        from autonomous_store_engine import write_web_files
        write_web_files(products)
    except Exception as e:
        log(f"no se pudo rehacer la lista de la web: {e}")

    prev = (st.get("history") or [{}])[-1]
    row = {"day": TODAY, "visible": len(vis), "new_week": len(new_week), "sold30": sold30,
           "sold_today": sold_today, "rev30": round(rev30, 2), "polished": done}
    st["history"] = (st.get("history") or [])[-120:] + [row]

    # 4) ideas de crecimiento con IA
    ideas = ""
    try:
        import ai_vision
        cats = {}
        for p in vis:
            c = (p.get("categories") or ["?"])[0].split("/")[0]
            cats[c] = cats.get(c, 0) + 1
        q = (f"Eres el director de crecimiento de la tienda online {bname} ({style}). Datos de hoy: {json.dumps(row)}; "
             f"productos por sección: {json.dumps(cats)}; ayer: {json.dumps(prev)}.{embudo_ctx()} Da 3 ideas concretas y gratuitas "
             "para vender más esta semana (promos, redes, secciones, productos). En español sencillo, sin tecnicismos, "
             "una línea cada una, empezando por un verbo.")
        ideas = ai_vision.generate({"contents": [{"role": "user", "parts": [{"text": q}]}]}) or ""
    except Exception:
        pass

    notify(f"📈 Mejora diaria · {bname}\n"
           f"• Productos en la web: {len(vis)} ({len(new_week)} nuevos esta semana)\n"
           f"• Ventas: {sold_today} hoy · {sold30} en 30 días · {rev30:.2f} $\n"
           f"• Fichas mejoradas hoy con IA: {done}\n"
           f"• Más vendidos destacados arriba: {len(best)}\n"
           + (f"\n💡 Ideas para crecer:\n{ideas.strip()[:900]}" if ideas else ""))
    st["day"] = TODAY
    save_json("mejora.json", st)
    log(f"mejora diaria hecha: {done} fichas mejoradas")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        notify("📈 La mejora diaria tuvo un fallo:\n" + traceback.format_exc()[-600:])
        sys.exit(0)
