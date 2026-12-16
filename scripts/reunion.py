#!/usr/bin/env python3
"""
Reunión automática de dirección (una vez por semana, los lunes; o si han pasado 7 días).

Un "comité" de IA (director creativo, marketing, ventas y atención al cliente) se reúne con los
datos reales de la semana, se compara con las marcas de referencia del sector y decide:
  • qué ha funcionado y qué no (ventas, secciones, productos, errores del médico),
  • 5 decisiones concretas para la semana siguiente,
  • nuevas frases/temas para los diseños (la tienda deportiva las usa sola en el estudio de diseño),
  • temas para las redes de la semana,
  • tareas que solo puede hacer el dueño (si hay alguna).
Guarda el acta en data/reuniones/AAAA-MM-DD.json y la siguiente reunión revisa si se cumplió.
Te manda el acta por Telegram en español sencillo. Nunca toca precios ni pagos. Gratis (Gemini).
"""

import json
import os
import re
import sys
import traceback
import urllib.request
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from dz_common import DATA, ROOT, load_json, notify, save_json  # tiendas
except ImportError:
    from common import DATA, ROOT, load_json, notify, save_json  # academia Valmont

NOW = datetime.now(timezone.utc)
TODAY = NOW.strftime("%Y-%m-%d")

BRANDS = {
    "dpf": {"name": "DAZ Premium Fit", "what": "tienda online de ropa deportiva premium y suplementos (wish4), "
            "marca registrada DAZ Premium Fit®, colores negro, blanco, rojo y dorado",
            "refs": "Nike, Adidas, Gymshark, Alo Yoga, Lululemon, Under Armour, Myprotein (suplementos)",
            "client": "cliente"},
    "dazmond": {"name": "DAZMOND & Co.", "what": "tienda online de moda de lujo americana (American Luxury House)",
                "refs": "Ralph Lauren, Gucci, Louis Vuitton, Prada, Fear of God, Zara (rapidez de novedades)",
                "client": "cliente"},
    "valmont": {"name": "Valmont & Co.", "what": "academia online de bolsa e inversión: libros, guías y cursos digitales; "
                "promociona las suscripciones de Nexus Terminal (señales) y Equity Intrinsic (valor intrínseco)",
                "refs": "Udemy, Hotmart, Domestika, Investopedia Academy, Rankia, Trading Academy",
                "client": "alumno"},
}


def log(msg):
    print(f"[reunión] {msg}", flush=True)


def kind():
    if os.path.exists(os.path.join(ROOT, "scripts", "academy.py")):
        return "valmont"
    if os.path.exists(os.path.join(ROOT, "scripts", "dpf_settings.py")):
        return "dpf"
    return "dazmond"


def gemini(prompt):
    keys = [os.environ.get(k) for k in ("GEMINI_API_KEY", "GEMINI_API_KEY_2") if os.environ.get(k)]
    body = json.dumps({"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                       "generationConfig": {"responseMimeType": "application/json", "temperature": 0.7}}).encode()
    for key in keys:
        for model in [m.strip() for m in os.environ.get("GEMINI_MODELS", "").split(",") if m.strip()] + ["gemini-3.5-flash-lite", "gemini-3.6-flash", "gemini-3.1-flash-lite", "gemini-flash-lite-latest", "gemini-flash-latest", "gemini-4-hydrogen"]:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
            try:
                req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=120) as r:
                    txt = json.loads(r.read())["candidates"][0]["content"]["parts"][0]["text"]
                m = re.search(r"\{.*\}", txt, re.S)
                return json.loads(m.group(0) if m else txt)
            except Exception as e:
                log(f"{model}: {str(e)[:120]}")
    return None


def competencia_ctx(k):
    """Estudio real de la competencia (solo DAZMOND). Vacío si no hay archivo o falla."""
    if k != "dazmond":
        return ""
    try:
        import competencia
        c = competencia.contexto_ia()
        return f"\n{c}" if c else ""
    except Exception:
        return ""


def facts(k):
    f = {}
    if k == "valmont":
        prods = load_json("products.json", {"products": []}).get("products", [])
        f["productos"] = len(prods)
        f["con_pago"] = sum(1 for p in prods if p.get("stripe_payment_link"))
        f["catalogo"] = [p.get("title") or p.get("name_es") for p in prods][:25]
    else:
        prods = load_json("products.json", {"products": []}).get("products", [])
        vis = [p for p in prods if not p.get("hidden") and p.get("available") is not False]
        secs = {}
        for p in vis:
            c = (p.get("categories") or ["?"])[0]
            secs[c] = secs.get(c, 0) + 1
        f["productos_visibles"] = len(vis)
        f["secciones"] = dict(sorted(secs.items(), key=lambda x: -x[1])[:30])
        f["mas_vendidos"] = [p.get("name_es") for p in vis if p.get("badge") in ("bestseller", "hot")][:8]
        f["mejora_diaria"] = (load_json("mejora.json", {}).get("history") or [])[-7:]
        f["medico"] = (load_json("medico.json", {}).get("history") or [])[-24:]
    try:
        f["ventas_stripe"] = sales_week()
    except Exception as e:
        f["ventas_stripe"] = f"sin datos ({str(e)[:60]})"
    return f


def sales_week():
    key = os.environ.get("STRIPE_SECRET_KEY")
    if not key:
        return "sin clave"
    since = int((NOW - timedelta(days=7)).timestamp())
    req = urllib.request.Request(f"https://api.stripe.com/v1/checkout/sessions?limit=100&status=complete&created[gte]={since}",
                                 headers={"Authorization": f"Bearer {key}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = json.loads(r.read()).get("data", [])
    mine = [s for s in data if s.get("payment_status") == "paid"]
    return {"pedidos_7_dias": len(mine), "importe_7_dias": round(sum((s.get("amount_total") or 0) for s in mine) / 100, 2)}


def apply(k, acta):
    """Acciones seguras que se aplican solas (nunca precios ni pagos)."""
    done = []
    cfg = load_json("config.json", {})
    sl = acta.get("frases_disenos") or {}
    if k == "dpf" and (sl.get("hombre") or sl.get("mujer")):
        ds = cfg.setdefault("design_studio", {})
        clean = lambda xs: [re.sub(r"[^A-Za-z0-9 &'!.-]", "", x).upper()[:26] for x in xs if x][:6]
        ds["slogans_semana"] = {"men": clean(sl.get("hombre") or []), "women": clean(sl.get("mujer") or []), "from": TODAY}
        done.append("frases nuevas para los diseños de la semana")
    if acta.get("temas_redes"):
        cfg["temas_redes_semana"] = {"from": TODAY, "temas": acta["temas_redes"][:7]}
        done.append("temas de redes de la semana")
    if done:
        save_json("config.json", cfg)
    return done


def main():
    k = kind()
    b = BRANDS[k]
    os.makedirs(os.path.join(DATA, "reuniones"), exist_ok=True)
    st = load_json("reunion.json", {"last": ""})
    force = os.environ.get("REUNION_YA") == "1"
    if not force and st.get("last") and st["last"] > (NOW - timedelta(days=7)).strftime("%Y-%m-%d") and NOW.weekday() != 0:
        log("esta semana ya hubo reunión")
        return 0
    if not force and st.get("last") == TODAY:
        return 0
    prev = load_json(f"reuniones/{st['last']}.json", {}) if st.get("last") else {}
    data = facts(k)
    prompt = f"""Sois el comité de dirección de {b['name']}, {b['what']}.
Asistentes: director creativo, director de marketing, director de ventas y responsable de atención al {b['client']}.
Objetivo del dueño: crecer sin parar, vender mucho más y ser un referente del sector. Todo debe ser GRATIS.
Marcas de referencia con las que os comparáis: {b['refs']}.
Datos reales de esta semana: {json.dumps(data, ensure_ascii=False)[:6000]}{competencia_ctx(k)}
Órdenes del dueño por Telegram (prioridad máxima, incluidlas en las decisiones): {json.dumps((load_json("ordenes_dueno.json", {}).get("ordenes") or [])[-10:], ensure_ascii=False)[:1500]}
Acta de la reunión anterior (revisad si se cumplió): {json.dumps(prev.get('decisiones', []), ensure_ascii=False)[:2000]}
Reglas: nada de gastar dinero; no cambiéis precios; no prometáis efectos de salud; español sencillo sin tecnicismos.
Responde SOLO con JSON:
{{"resumen":"2 frases de cómo fue la semana",
 "que_hacen_los_referentes":["3 cosas concretas que hacen las marcas de referencia y nosotros podemos copiar gratis"],
 "decisiones":["5 decisiones concretas y medibles para esta semana (diseño, estructura de la web, ventas, redes, servicio al {b['client']})"],
 "frases_disenos":{{"hombre":["4 frases cortas en inglés para camisetas/sudaderas, estilo marca premium"],"mujer":["4 frases"]}},
 "temas_redes":["7 temas de publicación, uno por día, con promo o producto"],
 "servicio_cliente":["2 mejoras para atender mejor al {b['client']}"],
 "tareas_dueno":["solo si es imprescindible: máximo 2 tareas que solo puede hacer el dueño"]}}"""
    acta = gemini(prompt)
    if not acta:
        notify(f"🗓️ Reunión semanal de {b['name']}: hoy la IA no respondió; se repite en la próxima pasada.")
        return 0
    acta["fecha"], acta["datos"] = TODAY, data
    save_json(f"reuniones/{TODAY}.json", acta)
    done = apply(k, acta)
    st["last"] = TODAY
    save_json("reunion.json", st)
    li = lambda xs: "\n".join("• " + str(x) for x in (xs or [])[:7])
    msg = (f"🗓️ REUNIÓN SEMANAL · {b['name']}\n\n{acta.get('resumen', '')}\n\n"
           f"👀 Lo que hacen los referentes:\n{li(acta.get('que_hacen_los_referentes'))}\n\n"
           f"✅ Decisiones de la semana:\n{li(acta.get('decisiones'))}\n\n"
           f"🤝 Servicio al {b['client']}:\n{li(acta.get('servicio_cliente'))}\n\n"
           f"📱 Redes de la semana:\n{li(acta.get('temas_redes'))}")
    if done:
        msg += "\n\n⚙️ Aplicado solo: " + ", ".join(done)
    if acta.get("tareas_dueno"):
        msg += f"\n\n🙋 Para ti:\n{li(acta.get('tareas_dueno'))}"
    notify(msg)
    log("reunión hecha y acta guardada")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        notify("🗓️ La reunión semanal tuvo un fallo:\n" + traceback.format_exc()[-500:])
        sys.exit(0)
