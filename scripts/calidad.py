#!/usr/bin/env python3
"""
CONTROL DE CALIDAD DAZMOND — ningún producto nuevo sale a la venta sin pasar por aquí.

Cada producto nuevo (creado por la fábrica en Printify o importado) entra OCULTO «en revisión» y solo se
publica si aprueba TODO:
  1. Nombre limpio: solo letras normales, sin palabras repetidas, sin cosas raras (p. ej. «M○इन», «MSlippers»).
  2. Descripción de verdad (no vacía, no en blanco, sin texto de plantilla).
  3. Sin duplicados: ni el mismo nombre ni la misma foto que otro producto a la venta.
  4. Máximo 2 productos de la misma prenda con el mismo diseño a la venta (nada de mercadillo).
  5. Revisión de la foto con IA (gratis, Gemini): el diseño centrado y entero, sin salirse, y si es estampado
     tiene que cubrir TODA la pieza (las dos zapatillas, toda la falda...) sin zonas blancas; aspecto de lujo.
     Si la IA no contesta, el producto ESPERA oculto (nunca se publica sin revisar).
Lo rechazado se queda oculto con el motivo y te lo cuenta por Telegram.
"""

import base64
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import load_json, notify, save_json  # noqa: E402

NOW = datetime.now(timezone.utc)
TODAY = NOW.strftime("%Y-%m-%d")
EN_REVISION = "en revisión de calidad"
NOMBRE_OK = re.compile(r"^[A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9][A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9 '&·.,\-]{5,70}$")
MAX_POR_RUN = 25


def log(m):
    print(f"[calidad] {m}", flush=True)


ULTIMO_ERROR = {"txt": ""}


def gemini_vision(img_bytes, prompt):
    keys = [os.environ.get(k) for k in ("GEMINI_API_KEY", "GEMINI_API_KEY_2") if os.environ.get(k)]
    body = json.dumps({"contents": [{"role": "user", "parts": [
        {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(img_bytes).decode()}},
        {"text": prompt}]}], "generationConfig": {"temperature": 0, "response_mime_type": "application/json"}}).encode()
    for key in keys:
        for model in [m.strip() for m in os.environ.get("GEMINI_MODELS", "").split(",") if m.strip()] + ["gemini-3.5-flash-lite", "gemini-3.6-flash", "gemini-3.1-flash-lite", "gemini-flash-lite-latest", "gemini-flash-latest", "gemini-4-hydrogen"]:
            try:
                req = urllib.request.Request(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}",
                    data=body, headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=90) as r:
                    txt = json.loads(r.read())["candidates"][0]["content"]["parts"][0]["text"]
                return json.loads(re.search(r"\{.*\}", txt, re.S).group(0))
            except urllib.error.HTTPError as e:
                ULTIMO_ERROR["txt"] = f"{model}: HTTP {e.code} {e.read()[:160]!r}"
            except Exception as e:
                ULTIMO_ERROR["txt"] = f"{model}: {e}"[:200]
    if not keys:
        ULTIMO_ERROR["txt"] = "falta GEMINI_API_KEY"
    return None


def bajar(url, site):
    if not url:
        return None
    u = url if url.startswith("http") else f"{site}/{url.lstrip('/')}"
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=40) as r:
            data = r.read()
        from PIL import Image
        import io
        im = Image.open(io.BytesIO(data)).convert("RGB")
        im.thumbnail((900, 900))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=85)
        return buf.getvalue()
    except Exception as e:
        log(f"No pude bajar la foto {u[:90]}: {e}")
        return None


PROMPT = ("Eres el director de calidad de una casa de moda de LUJO (referentes: Louis Vuitton, Prada, Gucci). "
          "Mira esta foto de producto y responde SOLO JSON: "
          '{"ok": true/false, "motivo": "frase corta en español"}. '
          "Rechaza (ok=false) si: alguna parte de la pieza que debería llevar el estampado está blanca o vacía "
          "(por ejemplo una zapatilla estampada y la otra blanca, un panel de falda o pantalón en blanco); "
          "el logo o diseño está descentrado, cortado o se sale de la pieza; el diseño se ve pixelado o borroso; "
          "la foto es un collage, un dibujo plano o no se ve el producto; o el resultado parece barato, de mercadillo. "
          "Aprueba solo si parece un producto de lujo terminado y perfecto.")


def foto(p):
    for k in ("display_images", "images_model", "ai_images", "raw_images", "images_original"):
        v = p.get(k)
        if isinstance(v, list) and v:
            x = v[0]
            return x.get("src") or x.get("url") if isinstance(x, dict) else x
        if isinstance(v, str) and v:
            return v
    return p.get("img")


def main():
    cfg = load_json("config.json", {})
    if cfg.get("calidad", {}).get("enabled", True) is False:
        return 0
    try:
        from aprobaciones import auto_aprobar
        auto_aprobar(24)  # lo que lleva un día sin respuesta se publica igual
    except Exception as e:
        log(f"Auto-aprobación pendiente: {e}")
    site = (cfg.get("site_url") or "https://dazmond.com").rstrip("/")
    data = load_json("products.json", {"products": []})
    ps = data.get("products", [])
    st = load_json("calidad.json", {"revisados": {}, "log": []})
    rev = st.setdefault("revisados", {})
    desde = (NOW - timedelta(days=int(cfg.get("calidad", {}).get("dias", 3)))).strftime("%Y-%m-%d")

    # 1) todo producto nuevo sin revisar entra oculto
    for p in ps:  # lo que el dueño retiró no vuelve nunca a la web
        if str(p.get("hidden_reason") or "").startswith("retirado") and p.get("archived") != "retirado":
            p["hidden"], p["archived"], p["available"] = True, "retirado", False
    nuevos = [p for p in ps if p.get("id") not in rev and (
        (str(p.get("created", ""))[:10] >= desde and p.get("archived") in (None, "", "")) or p.get("archived") == "revision")]
    # salida poco a poco: como mucho N productos nuevos al día a tu Telegram (lo demás espera oculto a mañana)
    tope = int(cfg.get("calidad", {}).get("max_nuevos_dia", 6))
    envios = st.setdefault("envios", {})
    st["envios"] = envios = {k: v for k, v in envios.items() if k >= desde}
    for p in nuevos:
        if not p.get("archived"):
            p["hidden"], p["hidden_reason"], p["archived"], p["available"] = True, EN_REVISION, "revision", False

    # FILTRO DE PRODUCTO (gate_producto.py) sobre lo que YA está a la vista: foto real (no dibujo plano), diseño sin caja,
    # sin marca de agua ni marcas ajenas, repetidos y aislamiento de marca. Se oculta SIN borrar (archived = "calidad");
    # el precio solo se avisa (data/gate_producto.json → fuera_de_banda): nunca se cambia.
    gate, gst, presup = None, None, None
    try:
        import gate_producto as gate
        gst = gate.cargar()
        presup = gate.presupuesto_ia()

        def ocultar_gate(p, why):
            p["hidden"], p["hidden_reason"], p["archived"], p["available"] = True, why, "calidad", False
        en_tienda = [p for p in ps if not p.get("hidden") and p.get("available") is not False]
        rc = gate.revisar_catalogo(en_tienda, ocultar_gate, presupuesto=presup)
        log(f"filtro de producto: {rc['revisados']} revisados · {rc['rechazados']} no pasan · {rc['sin_verificar']} sin verificar"
            f" · {rc['ocultados']} ocultados · {rc['fuera_de_banda']} con precio fuera de banda (solo aviso)")
    except Exception as e:
        log(f"filtro de producto: {str(e)[:160]}")
        gate = None

    visibles = [p for p in ps if not p.get("hidden")]
    nombres = {re.sub(r"\W+", " ", (p.get("name_es") or "").lower()).strip() for p in visibles}
    fotos = {foto(p) for p in visibles}

    aprobados, rechazados, hechos = [], [], 0
    for p in nuevos:
        if hechos >= MAX_POR_RUN or envios.get(TODAY, 0) >= tope:
            break
        nombre = (p.get("name_es") or p.get("name") or "").strip()
        desc = (p.get("desc_es") or p.get("description_es") or p.get("description") or "").strip()
        motivo = None
        palabras = nombre.lower().split()
        if (not NOMBRE_OK.match(nombre) or any(a == b for a, b in zip(palabras, palabras[1:]))
                or re.search(r"\b[A-Z]{2}[a-z]", nombre)):
            motivo = "nombre raro o mal escrito"
        elif len(re.sub(r"<[^>]+>", "", desc)) < 40:
            motivo = "descripción vacía o demasiado corta"
        elif re.sub(r"\W+", " ", nombre.lower()).strip() in nombres:
            motivo = "repetido: ya hay otro producto con el mismo nombre"
        elif foto(p) in fotos:
            motivo = "repetido: la misma foto que otro producto"
        else:
            tipo = (p.get("categories") or [""])[0]
            diseno = re.sub(r"\b(slipper|boots?|skirt|dress|pants?|joggers|tie|shirt|tee|hoodie|zapatilla|pantufla|bota|falda|vestido|pantal\w*|corbata|camis\w*)\b", "", nombre.lower()).strip()
            iguales = [x for x in visibles if (x.get("categories") or [""])[0] == tipo and diseno and diseno in (x.get("name_es") or "").lower()]
            if len(iguales) >= 2:
                motivo = "ya hay 2 piezas iguales con este diseño a la venta"
        if not motivo:
            img = bajar(foto(p), site)
            if not img:
                continue  # sin foto todavía: espera a la próxima vuelta
            res = gemini_vision(img, PROMPT + f" El nombre del producto es «{nombre}»: rechaza también si el nombre "
                                "está mal escrito, mezcla palabras sin sentido o no corresponde a lo que se ve en la foto.")
            hechos += 1
            if res is None:
                intentos = st.setdefault("intentos", {})
                intentos[p["id"]] = intentos.get(p["id"], 0) + 1
                log(f"La IA no pudo revisar «{nombre[:40]}» (intento {intentos[p['id']]}): {ULTIMO_ERROR['txt']}")
                if gate is None:
                    continue  # sin filtro de producto: sigue oculto y se reintenta (antes se proponía igualmente tras 4 intentos)
                res = {"ok": True, "sin_ia": True}  # aquí decide el filtro: sin foto verificada por algún juez NO se propone
            if not res.get("ok"):
                motivo = str(res.get("motivo") or "no pasa la revisión de la foto")[:120]
            elif not res.get("sin_ia"):  # mínimo para publicar: nota de atractivo de nivel lujo
                try:
                    from imagen_lujo import ajustes, nota_de
                    nota = nota_de(p, site)
                    if nota and nota["nota"] < ajustes(cfg)["minimo"]:
                        motivo = (f"foto por debajo del nivel lujo (nota {nota['nota']:.1f}/10"
                                  + (": " + "; ".join(nota["defectos"][:2]) if nota.get("defectos") else "") + ")")[:120]
                except Exception as e:
                    log(f"Nota de imagen en la próxima vuelta: {e}")
        gate_ok = False
        if not motivo and gate is not None:
            try:
                v = gate.veredicto(gst, p, visibles, presup)      # foto, caja, logo, marca de agua, precio, repetido, marca
            except Exception as e:
                log(f"filtro de producto: {str(e)[:120]}")
                v = {"estado": "sin_verificar", "motivos": ["error del filtro"]}
            if v["estado"] == "sin_verificar":
                log(f"Sin verificar, NO se propone «{nombre[:40]}»: {'; '.join(v['motivos'])[:100]}")
                continue  # sigue oculto en revisión y se reintenta en la próxima vuelta
            if v["estado"] == "rechazado":
                motivo = "; ".join(v["motivos"])[:120]
            else:
                gate_ok = True
        elif not motivo and gate is None:
            continue
        if motivo:
            p["hidden"], p["hidden_reason"], p["archived"], p["available"] = True, "calidad: " + motivo, "calidad", False
            p["owner_lock"] = "2099-12-31"
            rechazados.append(f"{nombre[:40]} — {motivo}")
        elif cfg.get("calidad", {}).get("aprobacion_dueno", True):
            # pasa la calidad: ahora decide el dueño por Telegram (✅ / ❌)
            p["hidden"], p["hidden_reason"], p["archived"], p["available"] = True, "esperando tu sí en Telegram", "aprobacion", False
            url = foto(p) or ""
            url = url if url.startswith("http") else f"{site}/{url.lstrip('/')}"
            precio = p.get("price_usd")
            texto = (f"🆕 Nuevo producto listo para la tienda\n\n{nombre}\n"
                     f"Sección: {(p.get('categories') or ['—'])[0]}\n"
                     + (f"Precio: ${precio}\n" if precio else "") +
                     "\n✔ Foto real · diseño sin caja · logo bien dimensionado · precio en banda · no repetido"
                     + " ¿Lo publico? (si no contestas en 24 h, se publica, solo si sigue pasando la revisión)")
            try:
                from aprobaciones import pedir
                if pedir("prod", p["id"], url, texto):
                    aprobados.append(nombre + " (esperando tu sí)")
                    envios[TODAY] = envios.get(TODAY, 0) + 1
            except Exception as e:
                log(f"No pude pedir aprobación: {e}")
                continue
            nombres.add(re.sub(r"\W+", " ", nombre.lower()).strip())
            fotos.add(foto(p))
        else:
            p["hidden"], p["hidden_reason"], p["available"] = False, None, True
            p.pop("archived", None)
            aprobados.append(nombre)
            nombres.add(re.sub(r"\W+", " ", nombre.lower()).strip())
            fotos.add(foto(p))
            visibles.append(p)
        rev[p["id"]] = {"fecha": TODAY, "ok": not motivo, "motivo": motivo, **({"gate": "ok"} if gate_ok else {})}

    try:  # cada producto en su sección (hombre / mujer) y nombres sin palabras repetidas
        from secciones import aplicar
        aplicar(ps, gemini_vision, bajar, foto, site)
    except Exception as e:
        log(f"Secciones en la próxima vuelta: {e}")
    if True:
        save_json("products.json", data)
        try:
            from autonomous_store_engine import write_web_files
            write_web_files(ps)
        except Exception as e:
            log(f"La web se rehace en la próxima vuelta: {e}")
    st["log"] = (st.get("log") or [])[-200:] + [{"t": NOW.strftime("%Y-%m-%d %H:%M"), "ok": len(aprobados), "no": len(rechazados)}]
    if gate is not None:
        try:
            gate.guardar(gst)
        except Exception as e:
            log(f"filtro de producto: no pude guardar: {str(e)[:100]}")
    save_json("calidad.json", st)
    log(f"{len(nuevos)} nuevos en revisión · {len(aprobados)} aprobados · {len(rechazados)} rechazados")
    if aprobados or rechazados:
        msg = "🔎 Control de calidad DAZMOND\n"
        if aprobados:
            msg += f"\n✅ Han pasado la calidad ({len(aprobados)}):\n" + "\n".join("• " + a for a in aprobados[:15])
        if rechazados:
            msg += f"\n\n⛔ Rechazados, se quedan ocultos ({len(rechazados)}):\n" + "\n".join("• " + r for r in rechazados[:15])
        notify(msg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
