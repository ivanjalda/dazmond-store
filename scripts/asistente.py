#!/usr/bin/env python3
"""
ASISTENTE de la tienda por Telegram. Es la "voz" de todos los motores (médico, curador, mejora diaria,
mejora de la web, reunión semanal, informe). Le escribes al bot de la tienda en español normal y:

  • Te contesta con los datos reales: ventas, productos, secciones, qué se arregló, qué se mejoró,
    qué decidió la reunión, qué se publicó, qué falta...
  • Órdenes que cumple solo:
      "oculta <nombre del producto>"        → lo quita de la web
      "muestra <nombre del producto>"       → lo vuelve a poner
      "informe"                              → te manda el informe del día ahora
      cualquier petición de mejora          → se apunta como ORDEN DEL DUEÑO y todos los motores
                                              (mejora de la web, reunión, curador) la tienen en cuenta
Nunca toca precios ni pagos.
"""

import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import ROOT, load_json, save_json  # noqa: E402

TODAY = datetime.now(timezone.utc).strftime("%Y-%m-%d")


def brand():
    if os.path.exists(os.path.join(ROOT, "scripts", "dpf_settings.py")):
        return "DAZ Premium Fit"
    return "DAZMOND & Co."


def gemini(prompt):
    keys = [os.environ.get(k) for k in ("GEMINI_API_KEY", "GEMINI_API_KEY_2") if os.environ.get(k)]
    body = json.dumps({"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                       "generationConfig": {"temperature": 0.4}}).encode()
    for key in keys:
        for model in ("gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.0-flash", "gemini-flash-latest"):
            try:
                req = urllib.request.Request(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}",
                    data=body, headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=90) as r:
                    return json.loads(r.read())["candidates"][0]["content"]["parts"][0]["text"]
            except Exception:
                continue
    return None


def contexto():
    products = load_json("products.json", {"products": []}).get("products", [])
    vis = [p for p in products if not p.get("hidden") and p.get("available") is not False]
    secs = {}
    for p in vis:
        for c in p.get("categories") or []:
            secs[c] = secs.get(c, 0) + 1
    cur = load_json("curador.json", {}).get("days", {})
    reu = load_json("reunion.json", {})
    acta = load_json(f"reuniones/{reu['last']}.json", {}) if reu.get("last") else {}
    return {
        "productos_a_la_venta": len(vis),
        "secciones": secs,
        "nuevos_hoy": [p.get("name_es") for p in vis if str(p.get("created", ""))[:10] == TODAY][:15],
        "medico_ultimas_revisiones": (load_json("medico.json", {}).get("history") or [])[-6:],
        "curador": dict(list(cur.items())[-3:]),
        "mejora_diaria": (load_json("mejora.json", {}).get("history") or [])[-3:],
        "mejora_web_hoy": load_json("web_tuning.json", {}),
        "reunion_semanal": {k: acta.get(k) for k in ("fecha", "resumen", "decisiones", "tareas_dueno")},
        "redes": (load_json("meta_publisher.json", {}).get("log") or [])[-4:],
        "redes_conectadas": bool(os.environ.get("META_PAGE_TOKEN")),
        "ordenes_del_dueno": (load_json("ordenes_dueno.json", {}).get("ordenes") or [])[-10:],
    }


def buscar(products, nombre):
    n = nombre.lower().strip()
    return [p for p in products if n and n in (p.get("name_es") or "").lower()][:10]


def responder(texto):
    t = (texto or "").strip()
    low = t.lower()
    data = load_json("products.json", {"products": []})
    products = data.get("products", [])

    m = re.match(r"^(oculta|quita|esconde|muestra|pon|activa)\s+(.+)$", low)
    if m:
        found = buscar(products, m.group(2))
        if not found:
            return f"No encuentro ningún producto que se llame «{m.group(2)}». Escríbeme una parte del nombre tal como sale en la web."
        hide = m.group(1) in ("oculta", "quita", "esconde")
        for p in found:
            p["hidden"] = hide
            p["hidden_reason"] = "orden del dueño" if hide else None
            p["owner_lock"] = TODAY  # el curador y el médico respetan tu decisión
        save_json("products.json", data)
        try:
            from autonomous_store_engine import write_web_files
            write_web_files(products)
        except Exception:
            pass
        accion = "quitado de" if hide else "vuelto a poner en"
        return f"✓ {len(found)} producto(s) {accion} la web:\n" + "\n".join("• " + p.get("name_es", "") for p in found)

    if low in ("informe", "/informe", "resumen", "como vamos", "cómo vamos"):
        try:
            os.environ["INFORME_YA"] = "1"
            st = load_json("informe.json", {})
            st["last"] = ""
            save_json("informe.json", st)
            import informe_diario
            informe_diario.main()
            return "📊 Te acabo de mandar el informe de hoy."
        except Exception as e:
            return f"No pude preparar el informe ahora: {str(e)[:120]}"

    # cualquier otra cosa: el asistente contesta con los datos reales y apunta las peticiones
    ctx = contexto()
    prompt = (f"Eres el asistente de la tienda online {brand()} y hablas con su dueño por Telegram. "
              "Respondes en español sencillo, cercano y en positivo, sin tecnicismos, como máximo 12 líneas. "
              "Usa SOLO estos datos reales (no inventes cifras):\n" + json.dumps(ctx, ensure_ascii=False)[:9000] +
              f"\n\nMensaje del dueño: «{t}»\n\n"
              "Si el mensaje pide un cambio o una mejora (en diseño, secciones, productos, fotos, redes...), "
              "termina tu respuesta con una línea que empiece exactamente por 'ORDEN:' y resuma la petición en una frase, "
              "para que los motores automáticos la cumplan. Si solo es una pregunta, no pongas esa línea.")
    ans = gemini(prompt)
    if not ans:
        return ("Ahora mismo no puedo pensar la respuesta (la IA no contesta). Puedes escribirme: "
                "«informe», «oculta <producto>» o «muestra <producto>».")
    orden = re.search(r"^ORDEN:\s*(.+)$", ans, re.M)
    if orden:
        st = load_json("ordenes_dueno.json", {"ordenes": []})
        st["ordenes"] = (st.get("ordenes") or [])[-50:] + [{"fecha": TODAY, "orden": orden.group(1).strip(), "texto": t}]
        save_json("ordenes_dueno.json", st)
        ans = re.sub(r"^ORDEN:.*$", "", ans, flags=re.M).strip() + \
            "\n\n📝 Apuntado como orden tuya: los motores lo aplicarán en sus próximas pasadas y te lo contaré en el informe."
    return ans[:3900]
