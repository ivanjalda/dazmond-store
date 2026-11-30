#!/usr/bin/env python3
"""
Motor de mantenimiento ("el médico de la tienda"). Se ejecuta cada hora, al final de todo.

Revisa la tienda entera, ARREGLA SOLO lo que se puede arreglar y te avisa por Telegram
solo cuando encuentra algo (como mucho un resumen cada 6 horas si todo está bien).

Revisa:
  1. Que el vigilante haya funcionado. Si falló, lo vuelve a lanzar y te manda el motivo exacto.
  2. La lista de la web (index.json): productos sin foto, sin precio, repetidos o sin ficha → fuera.
  3. Los menús (catalog.json): menús vacíos, secciones sin productos o sin apartados → se rehacen.
  4. Reglas de la marca (DPF: solo suplementos de wish4).
  5. Botones de pago: productos visibles sin enlace de pago.
  6. Catálogos para Google, Pinterest, Bing y Meta: que existan y no estén vacíos.
  7. La web en vivo: que abra la portada, la lista, el programa de la tienda y una muestra de fotos.
Solo usa Python estándar (gratis).
"""

import json
import os
import re
import sys
import traceback
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import DATA, NOW, ROOT, load_json, notify, save_json  # noqa: E402

FIXES, PROBLEMS = [], []
SUPP_OK = {"productifi-advanced-whey-protein-chocolate", "productifi-wish4-2562",
           "productifi-wish4-2563", "productifi-wish4-2564"}


def log(msg):
    print(f"[médico] {msg}", flush=True)


def url_ok(url, timeout=20):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 store-doctor"}, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return 200 <= r.status < 400
    except Exception:
        return False


def store_kind(cfg):
    site = (cfg.get("site_url") or cfg.get("domain") or "").lower()
    return "dpf" if "dazpremiumfit" in site or os.path.exists(os.path.join(ROOT, "scripts", "dpf_settings.py")) else "dazmond"


def check_vigilante():
    """El vigilante va con 'continue-on-error': si falla nadie se entera. Aquí se comprueba y se repite."""
    st = load_json("vigilante.json", {})
    try:
        import vigilante
        vigilante.main()
        log("vigilante revisado y aplicado")
    except SystemExit:
        pass
    except Exception:
        tb = traceback.format_exc()[-700:]
        PROBLEMS.append("El vigilante falla. Motivo técnico:\n" + tb)
    return st


def check_index(kind):
    idx = load_json("index.json", {"products": []})
    items_dir = os.path.join(DATA, "items")
    keep, seen, removed = [], set(), 0
    for x in idx.get("products", []):
        pid = x.get("id")
        why = None
        if not pid or pid in seen:
            why = "repetido"
        elif not x.get("img"):
            why = "sin foto"
        elif not (x.get("price_usd") or 0) > 0:
            why = "sin precio"
        elif os.path.isdir(items_dir) and not os.path.exists(os.path.join(items_dir, f"{pid}.json")):
            why = "sin ficha"
        elif kind == "dpf" and pid.startswith("productifi-") and pid not in SUPP_OK:
            why = "suplemento no autorizado"
        if why:
            removed += 1
            continue
        seen.add(pid)
        keep.append(x)
    if removed:
        idx["products"] = keep
        save_json("index.json", idx)
        FIXES.append(f"quitados de la web {removed} productos rotos (sin foto, sin precio, repetidos o sin ficha)")
    if len(keep) < 10:
        PROBLEMS.append(f"La web solo muestra {len(keep)} productos: revisa el motor de la tienda.")
    return keep


def check_menus(products):
    cat = load_json("catalog.json", {"menus": []})
    count = {}
    for x in products:
        for c in x.get("categories") or []:
            count[c] = count.get(c, 0) + 1
            top = c.split("/")[0]
            count[top] = count.get(top, 0) + 1
            if top.startswith("calzado-"):
                count["calzado"] = count.get("calzado", 0) + 1
    changed, menus = False, []
    for m in cat.get("menus", []):
        if m.get("page") or m.get("direct") or m.get("id") in ("identidad", "decor"):
            menus.append(m)  # 'decor' (accesorios y suplementos) lo monta la propia web con sus apartados
            continue
        groups = []
        for g in m.get("groups") or []:
            items = [i for i in g.get("items") or [] if count.get(f"{g.get('id')}/{i.get('id')}")]
            if len(items) != len(g.get("items") or []):
                changed = True
            if items:
                groups.append(dict(g, items=items))
        if not groups:
            changed = True
            continue
        menus.append(dict(m, groups=groups))
    if changed:
        cat["menus"] = menus
        save_json("catalog.json", cat)
        FIXES.append("menús rehechos: fuera las secciones vacías (así ningún menú se abre sin productos)")


def check_payments(products, kind):
    if not os.environ.get("STRIPE_SECRET_KEY"):
        return
    full = {p["id"]: p for p in load_json("products.json", {"products": []}).get("products", [])}
    missing = [x["id"] for x in products if not (full.get(x["id"]) or {}).get("stripe_payment_link")
               and not (full.get(x["id"]) or {}).get("manual_payment_link")]
    if len(missing) > max(5, len(products) // 10):
        PROBLEMS.append(f"{len(missing)} productos visibles todavía sin botón de pago (el motor los va creando por tandas).")


def check_feeds():
    fdir = os.path.join(ROOT, "feeds")
    if not os.path.isdir(fdir):
        PROBLEMS.append("No existen los catálogos para Google/Pinterest/Bing/Meta.")
        return
    small = [f for f in os.listdir(fdir) if f.endswith(".xml") and os.path.getsize(os.path.join(fdir, f)) < 2000]
    if small:
        PROBLEMS.append("Catálogos casi vacíos: " + ", ".join(small[:5]))


def check_live(cfg, products):
    site = "https://" + (cfg.get("domain") or cfg.get("site_url") or "").replace("https://", "").replace("http://", "").strip("/")
    if site == "https://":
        return
    bad = [u for u in ("/", "/data/index.json", "/data/catalog.json", "/assets/app.js", "/assets/style.css")
           if not url_ok(site + u)]
    if bad:
        PROBLEMS.append(f"La web en vivo no abre: {', '.join(bad)} ({site})")
    # muestra de fotos, rotando cada hora
    if products:
        start = (NOW.hour * 7) % len(products)
        sample = (products[start:] + products[:start])[:12]
        broken = []
        for x in sample:
            img = x.get("img") or ""
            u = img if img.startswith("http") else f"{site}/{img.lstrip('/')}"
            if img and not url_ok(u):
                broken.append(x["id"])
        if broken:
            PROBLEMS.append(f"Fotos que no cargan en la web: {len(broken)} de 12 revisadas (el vigilante las sustituye o las oculta).")


def html_sano(html):
    """Lo que nunca puede tener la página principal: scripts metidos a mano que pisan el menú,
    estilos fijos en el menú o el menú relleno a mano (lo construye app.js)."""
    fallos = []
    for m in re.finditer(r"<script(?![^>]*\bsrc=)(?![^>]*application/ld\+json)[^>]*>", html, re.I):
        fallos.append("script metido dentro de la página")
        break
    if re.search(r"touchstart", html, re.I):
        fallos.append("doble toque en el menú (touchstart)")
    if re.search(r'id="(mainNav|megaMenu)"[^>]*style=', html) or re.search(r'<body[^>]*style=', html):
        fallos.append("estilos fijos en el menú o en la página")
    if re.search(r'id="mainNav"[^>]*>\s*<(button|a)\b', html):
        fallos.append("menú escrito a mano (lo tiene que montar la tienda)")
    if not re.search(r'id="megaMenu"[^>]*\bhidden\b', html):
        fallos.append("el desplegable sale abierto de inicio")
    if 'src="assets/app.js"' not in html:
        fallos.append("falta el programa de la tienda (app.js)")
    return fallos


def check_html_guard():
    """Guardia de la portada: si alguien (otro motor, una IA o una subida a mano) estropea index.html,
    el médico lo detecta y vuelve a poner la última versión buena al momento."""
    path = os.path.join(ROOT, "index.html")
    guard = os.path.join(ROOT, "data", "guardia", "index.html")
    if not os.path.exists(path):
        return
    html = open(path, encoding="utf-8").read()
    fallos = html_sano(html)
    if not fallos:
        os.makedirs(os.path.dirname(guard), exist_ok=True)
        if not os.path.exists(guard) or open(guard, encoding="utf-8").read() != html:
            open(guard, "w", encoding="utf-8").write(html)
        return
    if os.path.exists(guard) and not html_sano(open(guard, encoding="utf-8").read()):
        open(path, "w", encoding="utf-8").write(open(guard, encoding="utf-8").read())
        FIXES.append("Portada estropeada por un cambio de fuera (" + "; ".join(fallos) +
                     "). He vuelto a poner la última versión buena: el menú del móvil funciona.")
    else:
        PROBLEMS.append("La portada tiene fallos (" + "; ".join(fallos) + ") y no hay copia buena guardada.")


def check_redes():
    """Comprueba que las publicaciones diarias en Instagram/Facebook salen. Si Meta bloquea la cuenta de
    desarrollador («API access blocked»), avisa con el paso exacto (una vez al día) en vez de fallar en silencio."""
    st = load_json("meta_publisher.json", {})
    log_ = st.get("log") or []
    if not log_:
        return
    ult = log_[-3:]
    ok = [x for x in ult if x.get("instagram") or x.get("facebook") or x.get("reel")]
    if ok:
        return
    err = " ".join(str(v) for x in ult for k, v in x.items() if k.endswith("error"))
    if "5258005" in err or "API access blocked" in err:
        PROBLEMS.append("Instagram y Facebook: Meta ha bloqueado por seguridad la cuenta de desarrollador desde la que "
                        "publica la tienda. El token sigue valiendo. Arreglo (2 minutos, solo tú): entra en "
                        "developers.facebook.com con tu Facebook, verifica la cuenta con el código que te llega por SMS "
                        "y las publicaciones vuelven solas en la siguiente hora.")
    elif "expired" in err.lower() or "Session has expired" in err or "190" in err:
        PROBLEMS.append("Instagram y Facebook: la llave de Meta ha caducado. Hay que generar una nueva de página (no caduca).")
    elif err:
        PROBLEMS.append("Instagram y Facebook no publican: " + err[:160])


# Lotes retirados por el dueño (calidad mala): se ocultan de la web y quedan apuntados para borrarlos del proveedor.
RETIRAR = [{"origen": "printify", "desde": "2026-11-29", "hasta": "2026-11-30", "motivo": "retirado por el dueño: diseños incompletos y repetidos"}]


def retirar_lotes():
    reglas = load_json("config.json", {}).get("retirar") or RETIRAR
    data = load_json("products.json", {"products": []})
    ps = data.get("products", [])
    n, ids = 0, []
    for p in ps:
        for r in reglas:
            c = str(p.get("created", ""))[:10]
            if str(p.get("id", "")).startswith(r["origen"]) and r["desde"] <= c <= r.get("hasta", "9999"):
                ids.append(p["id"])
                if not p.get("hidden") or p.get("archived") != "retirado":
                    p["hidden"], p["hidden_reason"], p["owner_lock"] = True, r["motivo"], "2099-12-31"
                    p["archived"], p["available"] = "retirado", False  # el motor de la tienda respeta «archived»
                    n += 1
    if n:
        save_json("products.json", data)
        try:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            from autonomous_store_engine import write_web_files
            write_web_files(ps)
        except Exception as e:
            PROBLEMS.append(f"Retirada hecha, pero la web se rehace en la próxima vuelta ({str(e)[:60]})")
        st = load_json("retirados.json", {"ids": []})
        st["ids"] = sorted(set(st.get("ids", []) + ids))
        save_json("retirados.json", st)
        FIXES.append(f"Retirados de la web {n} productos del lote malo (quedan apuntados para borrarlos también del proveedor).")


def main():
    cfg = load_json("config.json", {})
    kind = store_kind(cfg)
    retirar_lotes()
    check_vigilante()
    check_html_guard()
    products = check_index(kind)
    check_menus(products)
    check_payments(products, kind)
    check_feeds()
    check_live(cfg, products)
    check_redes()

    st = load_json("medico.json", {"last_ok": "", "history": []})
    name = "DAZ Premium Fit" if kind == "dpf" else "DAZMOND"
    st["history"] = (st.get("history") or [])[-200:] + [{"t": NOW.strftime("%Y-%m-%d %H:%M"),
                                                          "fixes": len(FIXES), "problems": len(PROBLEMS)}]
    if FIXES or PROBLEMS:
        msg = f"🩺 Médico de {name}\n"
        if FIXES:
            msg += "\n✅ Arreglado solo:\n" + "\n".join("• " + f for f in FIXES)
        if PROBLEMS:
            msg += "\n\n⚠️ Revisado y en marcha:\n" + "\n".join("• " + p for p in PROBLEMS)
        notify(msg)
    elif NOW.strftime("%Y-%m-%d %H")[:13] != st.get("last_ok", "")[:13] and NOW.hour % 6 == 0:
        notify(f"🩺 Médico de {name}: todo correcto ({len(products)} productos en la web).")
        st["last_ok"] = NOW.strftime("%Y-%m-%d %H")
    save_json("medico.json", st)
    log(f"{len(FIXES)} arreglos · {len(PROBLEMS)} avisos · {len(products)} productos en la web")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        notify("🩺 El médico de la tienda tuvo un fallo:\n" + traceback.format_exc()[-600:])
        sys.exit(0)
