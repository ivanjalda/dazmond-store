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
      cualquier petición en lenguaje normal → la IA la convierte en ACCIONES y las hace ella misma:
          · ocultar / volver a mostrar productos
          · mover productos a otra sección (solo secciones que existen)
          · cambiar el nombre de un producto
          · crear diseños nuevos (frase + color + línea) que la fábrica convierte en productos
          · apuntar la petición como ORDEN DEL DUEÑO para mejora de la web, reunión y curador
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
        for model in [m.strip() for m in os.environ.get("GEMINI_MODELS", "").split(",") if m.strip()] + ["gemini-3.5-flash-lite", "gemini-3.6-flash", "gemini-3.1-flash-lite", "gemini-flash-lite-latest", "gemini-flash-latest", "gemini-4-hydrogen"]:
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
    """Busca por nombre; si no, por todas las palabras; si no, por sección (los nombres son inventados)."""
    n = nombre.lower().strip()
    if not n:
        return []
    found = [p for p in products if n in (p.get("name_es") or "").lower()]
    if not found:
        words = [w for w in re.findall(r"[a-záéíóúñü0-9]+", n) if len(w) > 2]
        found = [p for p in products if words and all(w in (p.get("name_es") or "").lower() for w in words)]
    return found[:10]


# Qué plantillas de la fábrica sirven para cada tipo de sección (para «más productos de …»)
SECCION_PLANTILLAS = [
    (r"corbat|gorro|bufanda", ["corbata"]),
    (r"bota", ["bota-hombre", "bota-mujer"]),
    (r"pantufl|casa", ["pantufla-hombre", "pantufla-mujer"]),
    (r"falda", ["falda-lapiz", "falda-skater"]),
    (r"vestid", ["vestido"]),
    (r"body|bodies", ["body-mujer"]),
    (r"short|bermuda", ["bermuda-hombre"]),
    (r"bañador|banador|baño|bano", ["banador-hombre", "banador-mujer"]),
    (r"interior|boxer", ["boxer-hombre"]),
    (r"pijam", ["pijama"]),
    (r"conjunto", ["pijama", "pantalon-hombre", "camisa-hombre"]),
    (r"pantal|jogger", ["pantalon-hombre", "pantalon-mujer"]),
    (r"camisa", ["camisa-hombre"]),
    (r"polo", ["polo"]),
    (r"sudadera", ["sudadera-capucha", "sudadera"]),
    (r"camiset", ["camiseta", "camiseta-premium"]),
    (r"bolso|bolsa", ["bolso"]),
    (r"cojin|cojín|taza|lamina|lámina|hogar|decor", ["cojin", "taza", "lamina"]),
]


def plantillas_de_seccion(seccion):
    known = load_json("plantillas.json", {}).get("plantillas", {})
    s = (seccion or "").lower()
    for rx, keys in SECCION_PLANTILLAS:
        if re.search(rx, s):
            keys = [k for k in keys if k in known]
            if "mujer" in s:
                keys = [k for k in keys if not k.endswith("-hombre")] or keys
            elif "hombre" in s:
                keys = [k for k in keys if not k.endswith("-mujer")] or keys
            if keys:
                return keys
    return []


def nuevo_estampado(n):
    """Estampado nuevo de la casa (monograma DAZMOND en mosaico) con una paleta distinta cada vez."""
    from PIL import Image, ImageDraw, ImageFont
    import random
    pals = [((14, 14, 16), (212, 175, 90)), ((18, 28, 54), (205, 170, 100)), ((92, 18, 34), (226, 196, 140)),
            ((10, 48, 38), (214, 182, 110)), ((240, 234, 222), (30, 30, 30)), ((40, 40, 44), (190, 190, 196)),
            ((60, 22, 70), (220, 185, 120)), ((122, 92, 60), (245, 232, 205))]
    rnd = random.Random(f"{TODAY}-{n}-{datetime.now(timezone.utc).timestamp()}")
    bg, fg = rnd.choice(pals)
    W = 3600
    im = Image.new("RGB", (W, W), bg)
    d = ImageDraw.Draw(im)
    fp = next((f for f in [os.path.join(ROOT, "assets", "fonts", x) for x in ("Cardo.ttf", "Montserrat.ttf")] +
               ["/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"] if os.path.exists(f)), None)
    f = ImageFont.truetype(fp, 150) if fp else ImageFont.load_default()
    step = rnd.choice([300, 360, 420])
    motif = rnd.choice(["D&Co", "DAZMOND", "D", "◆ D ◆"])
    for row, y in enumerate(range(0, W + step, step)):
        off = step // 2 if row % 2 else 0
        for x in range(-step, W + step, step):
            d.text((x + off, y), motif, font=f, fill=fg, anchor="mm")
            if rnd.random() < 0.5:
                d.regular_polygon((x + off + step // 2, y + step // 2, 14), 4, fill=fg)
    return im


def ampliar_seccion(seccion, cantidad):
    """«Más productos / más stock de X» = más artículos NUEVOS de esa categoría (los nombres de los productos son
    inventados, así que nunca se busca por nombre). Usa los estampados de la casa que todavía NO se han puesto en
    esas plantillas (para no repetir productos) y, si faltan, crea estampados nuevos. La fábrica los publica."""
    import shutil
    keys = plantillas_de_seccion(seccion)
    if not keys:
        return None, []
    ddir = os.path.join(ROOT, "disenos")
    os.makedirs(ddir, exist_ok=True)
    files = [f for f in os.listdir(ddir) if f.endswith(".png")]
    usado = set()
    for f in files:
        base, _, kp = f[:-4].partition("__")
        for k in keys:
            if k in kp:
                usado.add((re.sub(r"-\d{8,12}$", "", base), k))
    pats = sorted({f.split("__")[0] for f in files if re.search(r"pattern|monogram|lattice|deco|estampado", f.lower())})
    n = max(1, min(int(cantidad or 4), 8))
    stamp = datetime.now(timezone.utc).strftime("%m%d%H%M%S")
    hechos = []
    for i, base in enumerate(pats):
        if len(hechos) >= n:
            break
        root = re.sub(r"-\d{8,12}$", "", base)
        faltan = [k for k in keys if (root, k) not in usado]
        if not faltan:
            continue
        src = next(f for f in files if f.startswith(base + "__") or f[:-4] == base)
        shutil.copyfile(os.path.join(ddir, src), os.path.join(ddir, f"{root}-{stamp}{i}__{'-'.join(faltan)}.png"))
        hechos.append(root)
    while len(hechos) < n:
        j = len(hechos)
        name = f"estampado-{stamp}{j}-casa"
        nuevo_estampado(j).save(os.path.join(ddir, f"{name}__{'-'.join(keys)}.png"), optimize=True)
        hechos.append(name)
    return keys, hechos


def responder(texto):
    t = (texto or "").strip()
    low = t.lower()
    data = load_json("products.json", {"products": []})
    products = data.get("products", [])

    pide_mas = re.search(r"\bm[aá]s\b|stock|productos|art[ií]culos|secci[oó]n|cre[ae]|añade|a[nñ]ad", low)
    m = None if pide_mas else re.match(r"^(oculta|quita|esconde|muestra|pon|activa)\s+(.+)$", low)
    found = buscar(products, m.group(2)) if m else []
    if m and found:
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

    # cualquier otra cosa: la IA entiende la petición, HACE lo que se pueda hacer ya y contesta con datos reales
    return director(t, data, products)


def secciones_validas():
    out = []
    for m in load_json("catalog.json", {"menus": []}).get("menus", []):
        for g in m.get("groups") or []:
            for i in g.get("items") or []:
                out.append(f"{g.get('id')}/{i.get('id')}")
        if m.get("id") == "decor":
            out.append("decor")
    return out


def crear_diseno(frase1, frase2, color, linea, plantillas):
    """Diseño de texto grande y con fuerza (Pillow). La fábrica lo convierte en productos en la próxima hora."""
    from PIL import Image, ImageDraw, ImageFont
    cols = {"rojo": (214, 30, 40), "dorado": (212, 175, 90), "morado": (150, 70, 220), "rosa": (255, 70, 160),
            "azul": (40, 120, 255), "verde": (60, 200, 90), "blanco": (245, 245, 245), "naranja": (255, 130, 30)}
    acc = cols.get((color or "").lower(), (214, 30, 40) if "dpf" in brand().lower() or "premium" in brand().lower() else (212, 175, 90))
    W, H = 4200, 3000
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    fonts = [os.path.join(ROOT, "assets", "fonts", f) for f in ("Anton-Regular.ttf", "Montserrat.ttf", "Cardo.ttf")] + \
        ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
    fp = next((f for f in fonts if os.path.exists(f)), None)

    def fnt(sz):
        return ImageFont.truetype(fp, sz) if fp else ImageFont.load_default()

    def line(y, txt, size, fill):
        f = fnt(size)
        while d.textlength(txt, font=f) > W * 0.92 and size > 120:
            size -= 40
            f = fnt(size)
        d.text(((W - d.textlength(txt, font=f)) / 2, y), txt, font=f, fill=fill)
    line(200, (frase1 or "").upper()[:22], 900, (245, 245, 245))
    line(1250, (frase2 or "").upper()[:22], 900, acc + (255,) if len(acc) == 3 else acc)
    line(2450, brand().upper(), 220, (245, 245, 245))
    b = im.getchannel("A").getbbox()
    if b:
        im = im.crop((max(0, b[0] - 60), max(0, b[1] - 60), min(W, b[2] + 60), min(H, b[3] + 60)))
    known = load_json("plantillas.json", {}).get("plantillas", {})
    keys = [k for k in (plantillas or []) if k in known]
    if not keys:
        keys = [k for k in (["camiseta-mujer", "tirantes-mujer", "sudadera-mujer"] if linea == "mujer"
                            else ["camiseta", "sudadera-capucha", "sudadera"]) if k in known] or list(known)[:3]
    slug = re.sub(r"[^a-z0-9]+", "-", f"{frase1} {frase2}".lower()).strip("-")[:40] or "diseno"
    os.makedirs(os.path.join(ROOT, "disenos"), exist_ok=True)
    name = f"{slug}-{datetime.now(timezone.utc).strftime('%H%M')}__{'-'.join(keys)}.png"
    im.save(os.path.join(ROOT, "disenos", name), optimize=True)
    return name, keys


def director(t, data, products):
    ctx = contexto()
    secs = secciones_validas()
    known = list(load_json("plantillas.json", {}).get("plantillas", {}).keys())
    prompt = (f"Eres el director automático de la tienda online {brand()} y hablas con su dueño por Telegram. "
              "Haces el trabajo tú: cuando pide algo, lo conviertes en ACCIONES concretas. "
              "Datos reales de la tienda (no inventes cifras):\n" + json.dumps(ctx, ensure_ascii=False)[:7000] +
              "\nSecciones válidas: " + ", ".join(secs) +
              "\nPlantillas de producto para diseños nuevos: " + ", ".join(known) +
              f"\n\nMensaje del dueño: «{t}»\n\n"
              "Responde SOLO con JSON así: {\"respuesta\": \"texto en español sencillo y positivo, máx 10 líneas, "
              "contando lo que has hecho\", \"acciones\": [ ... ]}. Acciones posibles (usa solo las que hagan falta): "
              "{\"tipo\":\"ocultar\",\"producto\":\"parte del nombre\"}, {\"tipo\":\"mostrar\",\"producto\":\"...\"}, "
              "{\"tipo\":\"mover\",\"producto\":\"...\",\"seccion\":\"una sección válida\"}, "
              "{\"tipo\":\"renombrar\",\"producto\":\"...\",\"nombre\":\"nombre nuevo\"}, "
              "{\"tipo\":\"diseno\",\"frase1\":\"...\",\"frase2\":\"...\",\"color\":\"rojo|dorado|morado|rosa|azul|verde|naranja\","
              "\"linea\":\"hombre|mujer\",\"plantillas\":[\"...\"]} (máximo 3 diseños), "
              "{\"tipo\":\"ampliar\",\"seccion\":\"una sección válida\",\"cantidad\":4} para crear artículos NUEVOS en una sección, "
              "{\"tipo\":\"orden\",\"texto\":\"resumen de lo que hay que mejorar\"} para todo lo que no se pueda hacer con las demás. "
              "MUY IMPORTANTE: los nombres de los productos son inventados por la marca, así que el dueño casi nunca dice el "
              "nombre exacto. Cuando pide «más productos», «más stock», «más artículos» o «añade más» de algo (faldas, botas, "
              "pantalones de hombre, bodies...), significa MÁS PRODUCTOS NUEVOS DE ESA CATEGORÍA: usa «ampliar» con la sección "
              "válida que mejor encaje (una acción por sección) y nunca busques un producto con ese nombre. "
              "Para ocultar, mostrar, mover o renombrar usa solo una o dos palabras clave del tipo de producto o del diseño. "
              "Nunca cambies precios ni pagos. Si solo es una pregunta, acciones vacío.")
    raw = gemini(prompt)
    if not raw and re.search(r"\bm[aá]s\b|stock|art[ií]culos|añade|a[nñ]ad", t.lower()):
        keys, nuevos = ampliar_seccion(t, 4)  # sin IA: entiende la categoría por las palabras del mensaje
        if keys:
            return (f"✓ Hecho: {len(nuevos)} artículos nuevos ({', '.join(keys)}). "
                    "Salen a la venta en la próxima hora.")
    if not raw:
        return ("Ahora mismo la IA no contesta. Puedes escribirme: «informe», «oculta <producto>» o «muestra <producto>». "
                "Lo vuelvo a intentar en la próxima pasada.")
    try:
        plan = json.loads(re.search(r"\{.*\}", raw, re.S).group(0))
    except Exception:
        return raw[:3900]
    hechos, cambios = [], False
    for a in (plan.get("acciones") or [])[:15]:
        tipo = a.get("tipo")
        try:
            if tipo in ("ocultar", "mostrar", "mover", "renombrar"):
                found = buscar(products, a.get("producto", ""))
                if not found:
                    hechos.append(f"• Sin coincidencias para «{a.get('producto')}»: dime una palabra del producto o la sección")
                    continue
                for p in found:
                    if tipo == "ocultar":
                        p["hidden"], p["hidden_reason"] = True, "orden del dueño"
                    elif tipo == "mostrar":
                        p["hidden"], p["hidden_reason"] = False, None
                    elif tipo == "mover" and a.get("seccion") in secs:
                        p["categories"] = [a["seccion"]]
                    elif tipo == "renombrar" and a.get("nombre"):
                        p["name_es"] = a["nombre"][:80]
                    p["owner_lock"] = TODAY  # los motores respetan tu decisión
                cambios = True
                hechos.append(f"• {tipo}: {len(found)} producto(s) «{a.get('producto')}»")
            elif tipo == "diseno":
                name, keys = crear_diseno(a.get("frase1"), a.get("frase2"), a.get("color"), a.get("linea"), a.get("plantillas"))
                hechos.append(f"• Diseño nuevo «{a.get('frase1')} {a.get('frase2')}» → {', '.join(keys)} (sale a la venta en la próxima hora)")
            elif tipo == "ampliar" and a.get("seccion"):
                keys, nuevos = ampliar_seccion(a["seccion"], a.get("cantidad"))
                if keys:
                    hechos.append(f"• {len(nuevos)} artículo(s) nuevo(s) para «{a['seccion']}» ({', '.join(keys)}): salen a la venta en la próxima hora")
                else:
                    st = load_json("ordenes_dueno.json", {"ordenes": []})
                    st["ordenes"] = (st.get("ordenes") or [])[-50:] + [{"fecha": TODAY, "orden": f"Más productos en {a['seccion']}", "texto": t}]
                    save_json("ordenes_dueno.json", st)
                    hechos.append(f"• Apuntado: más productos en «{a['seccion']}» (los motores de importación lo llenan)")
            elif tipo == "orden" and a.get("texto"):
                st = load_json("ordenes_dueno.json", {"ordenes": []})
                st["ordenes"] = (st.get("ordenes") or [])[-50:] + [{"fecha": TODAY, "orden": a["texto"], "texto": t}]
                save_json("ordenes_dueno.json", st)
                hechos.append(f"• Apuntado para los motores: {a['texto']}")
        except Exception as e:
            hechos.append(f"• No pude hacer «{tipo}»: {str(e)[:80]}")
    if cambios:
        save_json("products.json", data)
        try:
            from autonomous_store_engine import write_web_files
            write_web_files(products)
        except Exception:
            pass
    ans = (plan.get("respuesta") or "").strip()
    if hechos:
        ans += "\n\n✓ Hecho:\n" + "\n".join(hechos)
    return ans[:3900] or "Listo."
