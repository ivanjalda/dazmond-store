#!/usr/bin/env python3
"""
Motor de MEJORA DE LA WEB (una vez al día). Distinto del médico (que busca y arregla errores).

Cada día un "director de tienda" de IA mira los datos (qué secciones tienen más productos, qué se mira y
se vende, lo que decidió la reunión semanal, lo que hacen las marcas de referencia) y cambia la web:
  • el mensaje de la barra superior,
  • los textos y el botón principal de la portada (a qué sección lleva),
  • 1-3 secciones destacadas en la portada con sus mejores piezas,
  • el bloque grande de la "categoría estrella",
  • el bloque «Completa tu conjunto / tu rutina» en cada ficha (venta cruzada).
Guarda la decisión en data/web_tuning.json (la web la aplica sola con assets/mejora-web.js) y el
historial en data/web_tuning_history.json. Si un día la IA no responde, rota sola a otra sección
para que la portada nunca esté igual. Te cuenta por Telegram qué ha cambiado. Gratis. Nunca toca precios.
"""

import json
import os
import re
import sys
import traceback
import urllib.request
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import ROOT, afirmacion_prohibida, load_json, notify, save_json  # noqa: E402

NOW = datetime.now(timezone.utc)
TODAY = NOW.strftime("%Y-%m-%d")


def log(m):
    print(f"[mejora web] {m}", flush=True)


def brand():
    if os.path.exists(os.path.join(ROOT, "scripts", "dpf_settings.py")):
        return "DAZ Premium Fit", "ropa deportiva premium y suplementos; referentes: Nike, Gymshark, Alo, Lululemon, Myprotein"
    return "DAZMOND & Co.", "moda de lujo americana; referentes: Ralph Lauren, Gucci, Louis Vuitton, Prada, Fear of God"


def gemini(prompt):
    keys = [os.environ.get(k) for k in ("GEMINI_API_KEY", "GEMINI_API_KEY_2") if os.environ.get(k)]
    body = json.dumps({"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                       "generationConfig": {"responseMimeType": "application/json", "temperature": 0.8}}).encode()
    for key in keys:
        for model in [m.strip() for m in os.environ.get("GEMINI_MODELS", "").split(",") if m.strip()] + ["gemini-3.5-flash-lite", "gemini-3.6-flash", "gemini-3.1-flash-lite", "gemini-flash-lite-latest", "gemini-flash-latest", "gemini-4-hydrogen"]:
            try:
                req = urllib.request.Request(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}",
                    data=body, headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=120) as r:
                    txt = json.loads(r.read())["candidates"][0]["content"]["parts"][0]["text"]
                m = re.search(r"\{.*\}", txt, re.S)
                return json.loads(m.group(0) if m else txt)
            except Exception as e:
                log(f"{model}: {str(e)[:100]}")
    return None


def competencia_ctx():
    """Resumen del estudio diario de la competencia (vacío si no existe el archivo o falla)."""
    try:
        import competencia
        c = competencia.contexto_ia()
        return f"\n{c}" if c else ""
    except Exception:
        return ""


def embudo_ctx():
    """Embudo real (a reforzar / a revisar) de data/embudo.json; vacío si no existe o hay pocos datos."""
    try:
        import embudo
        c = embudo.contexto_ia()
        return f"\n{c}" if c else ""
    except Exception:
        return ""


def cats_of(products):
    count = {}
    for p in products:
        if p.get("available") is False:
            continue
        c = (p.get("categories") or [""])[0]
        if p.get("id", "").startswith("productifi-"):
            c = "suplementos"
        if not c:
            continue
        count[c] = count.get(c, 0) + 1
        top = c.split("/")[0]
        count[top] = count.get(top, 0) + 1
    return count


def clean_txt(s, n):
    return re.sub(r"\s+", " ", str(s or "")).strip()[:n]


def _sin_afirmaciones(bloque):
    """Merchant Center («Misrepresentation»): un texto de la IA con «edición limitada», «artesanal», «alta costura»,
    «Made in USA», materiales (seda, algodón…), «best seller», descuentos o «worldwide» se descarta entero."""
    return not any(afirmacion_prohibida(v) for k, v in (bloque or {}).items() if k != "cat" and isinstance(v, str))


def validate(t, ok):
    """Solo se aceptan secciones que existen y tienen productos suficientes; textos cortos y veraces."""
    t = {k: (v if not isinstance(v, dict) or _sin_afirmaciones(v) else {}) for k, v in (t or {}).items()}
    t["spotlight"] = [s for s in (t.get("spotlight") or []) if isinstance(s, dict) and _sin_afirmaciones(s)]
    out = {"date": TODAY}
    tb = t.get("topbar") or {}
    if tb.get("text_es") and tb.get("text_en"):
        out["topbar"] = {"text_es": clean_txt(tb["text_es"], 110), "text_en": clean_txt(tb["text_en"], 110)}
    h = t.get("hero") or {}
    if h.get("text_es") and h.get("text_en"):
        out["hero"] = {k: clean_txt(h.get(k), 60 if "eyebrow" in k or "cta" in k else 200)
                       for k in ("eyebrow_es", "eyebrow_en", "text_es", "text_en", "cta_es", "cta_en")}
        if h.get("cat") in ok:
            out["hero"]["cat"] = h["cat"]
    f = t.get("feature") or {}
    if f.get("cat") in ok:
        out["feature"] = {"cat": f["cat"], **{k: clean_txt(f.get(k), 220 if "text" in k else 70)
                                              for k in ("eyebrow_es", "eyebrow_en", "title_es", "title_en",
                                                        "text_es", "text_en", "cta_es", "cta_en")}}
    sp = []
    for s in (t.get("spotlight") or [])[:3]:
        if s.get("cat") in ok and s.get("cat") not in [x["cat"] for x in sp]:
            sp.append({"cat": s["cat"], **{k: clean_txt(s.get(k), 70) for k in ("eyebrow_es", "eyebrow_en", "title_es", "title_en")}})
    out["spotlight"] = sp
    out["complete_look"] = True
    out["why"] = clean_txt(t.get("why"), 400)
    return out


def fallback(ok, hist):
    """Sin IA: rota cada día a la siguiente sección con más productos."""
    big = sorted([c for c in ok if "/" in c], key=lambda c: -ok[c])
    if not big:
        return {"date": TODAY, "spotlight": [], "complete_look": True, "why": "rotación automática"}
    i = len(hist) % len(big)
    pick = big[i:i + 2] or big[:2]
    nice = lambda c: c.split("/")[-1].replace("-", " ").capitalize()
    return {"date": TODAY, "complete_look": True, "why": "rotación automática (la IA no respondió)",
            "spotlight": [{"cat": c, "eyebrow_es": "Selección del día", "eyebrow_en": "Today's edit",
                           "title_es": nice(c), "title_en": nice(c)} for c in pick]}


def main():
    hist = load_json("web_tuning_history.json", {"days": []})
    if (hist.get("days") or [{}])[-1].get("date") == TODAY and os.environ.get("MEJORA_WEB_YA") != "1":
        log("hoy ya se mejoró la web")
        return 0
    name, style = brand()
    products = load_json("index.json", {"products": []}).get("products", [])
    count = cats_of(products)
    ok = {c: n for c, n in count.items() if n >= 4}
    stats = load_json("store_analytics.json", {})
    reunion = {}
    st = load_json("reunion.json", {})
    if st.get("last"):
        reunion = load_json(f"reuniones/{st['last']}.json", {})
    sold = [p.get("name_es") for p in products if p.get("badge") in ("bestseller", "hot")][:10]
    prompt = f"""Eres el director de la tienda online {name} ({style}). Cada día mejoras la web para vender más.
Secciones disponibles (id: nº de productos): {json.dumps(ok, ensure_ascii=False)}
Lo más vendido / caliente: {json.dumps(sold, ensure_ascii=False)}
Analítica (si hay): {json.dumps(stats, ensure_ascii=False)[:1500]}
Decisiones de la última reunión semanal: {json.dumps(reunion.get('decisiones', []), ensure_ascii=False)[:1500]}
Órdenes del dueño (MÁXIMA prioridad, cúmplelas): {json.dumps((load_json("ordenes_dueno.json", {}).get("ordenes") or [])[-8:], ensure_ascii=False)[:1500]}
Cambios de los últimos días (no repitas lo mismo): {json.dumps((hist.get('days') or [])[-5:], ensure_ascii=False)[:2500]}
{competencia_ctx()}{embudo_ctx()}
Elige SOLO ids de la lista de secciones. Textos en tono de marca premium, cortos, sin prometer efectos de salud ni descuentos
que no existan. Responde SOLO JSON:
{{"topbar":{{"text_es":"","text_en":""}},
 "hero":{{"eyebrow_es":"","eyebrow_en":"","text_es":"","text_en":"","cta_es":"","cta_en":"","cat":"id"}},
 "spotlight":[{{"cat":"id","eyebrow_es":"","eyebrow_en":"","title_es":"","title_en":""}}],
 "feature":{{"cat":"id","eyebrow_es":"","eyebrow_en":"","title_es":"","title_en":"","text_es":"","text_en":"","cta_es":"","cta_en":""}},
 "why":"en una frase sencilla en español: por qué estos cambios hoy"}}"""
    raw = gemini(prompt)
    tuning = validate(raw, ok) if raw else fallback(ok, hist.get("days") or [])
    save_json("web_tuning.json", tuning)
    hist["days"] = (hist.get("days") or [])[-90:] + [{"date": TODAY, "spotlight": [s["cat"] for s in tuning.get("spotlight", [])],
                                                       "feature": (tuning.get("feature") or {}).get("cat"),
                                                       "hero": (tuning.get("hero") or {}).get("cat"), "why": tuning.get("why")}]
    save_json("web_tuning_history.json", hist)
    sp = ", ".join(s.get("title_es") or s["cat"] for s in tuning.get("spotlight", [])) or "—"
    notify(f"🛠️ Mejora de la web · {name}\n"
           f"• Portada: secciones destacadas hoy → {sp}\n"
           f"• Bloque estrella: {(tuning.get('feature') or {}).get('title_es') or '—'}\n"
           f"• Barra superior: {(tuning.get('topbar') or {}).get('text_es') or 'igual'}\n"
           f"• «Completa tu conjunto» activo en todas las fichas\n"
           f"Por qué: {tuning.get('why') or '—'}")
    log("web mejorada para hoy")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        notify("🛠️ La mejora de la web tuvo un fallo:\n" + traceback.format_exc()[-500:])
        sys.exit(0)
