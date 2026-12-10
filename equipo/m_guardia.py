"""Puestos OBSERVATORIO (medidas y cobro) y GUARDIA (seguridad, cumplimiento y funcionamiento). Solo lectura salvo sus propios archivos de estado."""
import collections
import glob
import json
import os
import re
from urllib.parse import urlparse

from nucleo import (HOY, NOW, catalogo, cfg, escribir, gh, guardar_memoria, http, leer, limpio, marca, memoria, motor, pagina, paginas_html, r, ruta, sitio, tabla)

O, GU = "observatorio", "guardia"


# ------------------------------------------------------------------ medición de visitas
@motor("telemetria_visitas", O, "Comprobador de la medición de visitas", "Verifica de punta a punta que la web mide visitas: token de Cloudflare Web Analytics (sin cookies), script cargado en portada y fichas, Firebase y datos recientes; avisa si algo está desconectado.",
       "config analytics + assets/app.js + data/store_analytics.json + medicion", ventas=False)
def telemetria_visitas():
    c = cfg()
    tok = (c.get("analytics") or {}).get("cloudflare_token", "")
    app = leer("assets/app.js", "", texto=True)
    fb = c.get("firebase") or {}
    fb_ok = bool(fb.get("apiKey") and fb.get("projectId"))
    carga = "cloudflareinsights" in app and "cloudflare_token" in app
    vistas = sum(v.get("views", 0) for v in (leer("data/store_analytics.json", {}) or {}).get("products", {}).values())
    med = leer("data/medicion/resumen.json", {})
    acc, dueno = [], []
    if not tok:
        acc.append("Sin token de Cloudflare Web Analytics: la web no mide visitas")
        dueno.append("Crear el sitio en Cloudflare Web Analytics y pasar el token (gratis, sin cookies).")
    if not carga:
        acc.append("assets/app.js no carga el contador de Cloudflare")
    if not fb_ok:
        acc.append("Firebase sin configurar: no hay contadores por producto (el panel de visitas por ficha queda en 0)")
    estado = "CONECTADA" if tok and carga else "DESCONECTADA"
    return r(f"Medición de visitas {estado}: Cloudflare {'sí' if tok else 'NO'}, script {'sí' if carga else 'NO'}, Firebase {'sí' if fb_ok else 'no'}; vistas por ficha leídas (30 d): {vistas}; panel propio {'activo' if med else 'no existe'}.",
             acc, {"cloudflare_token": bool(tok), "script": carga, "firebase": fb_ok, "vistas_fichas_30d": vistas, "panel_propio": bool(med)}, dueno=dueno,
             md="La medición de Cloudflare Web Analytics se ve en el panel de Cloudflare (Web Analytics → el sitio). Es gratis, no usa cookies y no identifica a nadie.")


@motor("cobro_publico", O, "Comprobador del cobro", "Comprueba en cada ficha publicada que existe el botón «Comprar» con enlace seguro de Stripe y que coincide con el del catálogo; deja una prueba legible (data/cobro_publico.json) de que la tienda sí cobra.",
       "p/*/index.html + catálogo", ventas=False, pesado=True)
def cobro_publico():
    cat = [p for p in catalogo() if p["page"]]
    con, sin, dist = 0, [], 0
    for p in cat:
        h = pagina(p["id"])
        links = re.findall(r'href="(https://buy\.stripe\.com/[^"]+)"', h)
        if links:
            con += 1
            if p["link"] and p["link"] not in links:
                dist += 1
        else:
            sin.append(p["id"])
    pct = round(100 * con / max(1, len(cat)), 1)
    escribir("data/cobro_publico.json", {"fecha": HOY, "fichas": len(cat), "con_enlace_de_pago_stripe": con, "porcentaje": pct, "enlace_distinto_del_catalogo": dist,
                                         "nota": "Cada ficha lleva el botón Comprar con un enlace buy.stripe.com; el pago ocurre en la página segura de Stripe."})
    return r(f"{con} de {len(cat)} fichas ({pct} %) con botón de pago de Stripe; {dist} con enlace distinto al catálogo; {len(sin)} sin enlace.",
             [f"{len(sin)} fichas sin enlace de pago (el motor de enlaces las completa)"] if sin else [], {"con": con, "sin": len(sin), "pct": pct, "distinto": dist})


@motor("historial_catalogo", O, "Contador del catálogo", "Guarda cada día cuántos productos hay a la venta por categoría y cuántos entraron o salieron: la curva real de crecimiento de la tienda.",
       "catálogo + equipo/memoria", ventas=False)
def historial_catalogo():
    mem = memoria("historial_catalogo")
    cat = catalogo()
    porcat = collections.Counter(p["cat"].split("/")[-1] for p in cat)
    ids = sorted(p["id"] for p in cat)
    h = mem.setdefault("dias", {})
    ayer = h.get(sorted(h)[-1], {}) if h else {}
    nuevos = len(set(ids) - set(ayer.get("ids", ids))) if ayer else 0
    salen = len(set(ayer.get("ids", [])) - set(ids)) if ayer else 0
    h[HOY] = {"total": len(cat), "ids": ids}
    for k in sorted(h)[:-30]:
        del h[k]
    # los ids ocupan mucho: solo se guardan los dos últimos días
    for k in sorted(h)[:-2]:
        h[k].pop("ids", None)
    guardar_memoria("historial_catalogo", mem)
    ev = [(k, v["total"]) for k, v in sorted(h.items())]
    return r(f"{len(cat)} productos a la venta ({nuevos} nuevos y {salen} retirados desde la última vuelta); {len(porcat)} categorías.", [], {"total": len(cat), "nuevos": nuevos, "retirados": salen, "por_categoria": dict(porcat)}, tabla(["Día", "Productos"], ev[-10:]))


@motor("sitemap_cobertura", O, "Auditor del mapa del sitio", "Compara sitemap.xml con las páginas reales: fichas que faltan en el mapa, direcciones del mapa que ya no existen, fechas viejas y que robots.txt lo apunte.",
       "sitemap.xml + p/ + robots.txt", ventas=False)
def sitemap_cobertura():
    sm = leer("sitemap.xml", "", texto=True)
    urls = re.findall(r"<loc>(.*?)</loc>", sm)
    base = sitio()
    rutas = {u.replace(base, "").strip("/") for u in urls}
    fichas = {f"p/{p['id']}" for p in catalogo() if p["page"]}
    faltan = fichas - rutas
    muertas = [x for x in rutas if x and not os.path.exists(ruta(x, "index.html")) and not os.path.exists(ruta(x)) and "." not in x.split("/")[-1]]
    rob = "sitemap:" in leer("robots.txt", "", texto=True).lower()
    acc = []
    if faltan:
        acc.append(f"{len(faltan)} fichas no están en el mapa del sitio")
    if muertas:
        acc.append(f"{len(muertas)} direcciones del mapa no existen")
    if not rob:
        acc.append("robots.txt no apunta al mapa")
    return r(f"{len(urls)} direcciones en el mapa; {len(faltan)} fichas sin incluir; {len(muertas)} direcciones muertas; robots.txt {'lo apunta' if rob else 'NO lo apunta'}.", acc,
             {"urls": len(urls), "fichas_faltan": len(faltan), "muertas": len(muertas)})


# ------------------------------------------------------------------ guardia: seguridad y cumplimiento
SECRETOS = [("clave secreta de Stripe", r"\b[sr]k_live_[A-Za-z0-9]{16,}"), ("token de GitHub", r"\bgh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}"),
            ("token de bot de Telegram", r"\b\d{8,10}:AA[A-Za-z0-9_-]{32,}"), ("clave de Brevo", r"xkeysib-[a-f0-9]{40,}"), ("clave privada", r"-----BEGIN (?:RSA |EC )?PRIVATE KEY-----"),
            ("clave de Google AI/Gemini en archivo", r"AIzaSy[A-Za-z0-9_-]{33}(?=.*gemini)"), ("clave de Groq/OpenRouter", r"\b(?:gsk_[A-Za-z0-9]{40,}|sk-or-v1-[a-f0-9]{40,})")]


@motor("secretos_repo", GU, "Detector de secretos", "Busca en todos los archivos del repositorio (público) claves o tokens escritos por error: Stripe, GitHub, Telegram, Brevo, claves privadas; nunca imprime el secreto, solo archivo y tipo.",
       "archivos de texto del repositorio", ventas=False, pesado=True)
def secretos_repo():
    hallazgos, n = [], 0
    for ext in ("json", "py", "js", "yml", "md", "txt", "html"):
        for f in glob.glob(ruta("**", f"*.{ext}"), recursive=True):
            rel = os.path.relpath(f, ruta())
            if rel.startswith((".git/", "assets/products/", "p/", "feeds/")) or os.path.getsize(f) > 2_000_000:
                continue
            try:
                t = open(f, encoding="utf-8", errors="ignore").read()
            except Exception:
                continue
            n += 1
            for nombre, rx in SECRETOS:
                if re.search(rx, t):
                    hallazgos.append((rel, nombre))
    return r(f"{n} archivos revisados: {len(hallazgos)} posibles secretos expuestos." if hallazgos else f"{n} archivos revisados: ningún secreto expuesto.",
             [f"{rel}: {nom} — revocar y mover a un secreto de GitHub" for rel, nom in hallazgos[:5]], {"archivos": n, "hallazgos": hallazgos[:20]},
             dueno=["Revocar y regenerar las claves expuestas (lista en el informe del motor)."] if hallazgos else [])


@motor("contacto_marca", GU, "Guardián del correo de marca", "Verifica que en todas las páginas y textos solo aparece el correo de la propia marca (nunca un correo personal de Gmail/Hotmail) y que la dirección postal legal está en las políticas.",
       "páginas HTML, assets/app.js, config", ventas=False, pesado=True)
def contacto_marca():
    m = marca()
    mal = collections.Counter()
    for rel in paginas_html() + ["assets/app.js", "data/config.json"]:
        t = leer(rel, "", texto=True)
        for em in set(re.findall(r"[\w.+-]+@(?:gmail|hotmail|outlook|yahoo|icloud)\.[a-z.]+", t, re.I)):
            mal[(rel.split("/")[0], em)] += 1
    ok_mail = m["email"] in leer("data/config.json", "", texto=True)
    priv = leer("policies/privacy/index.html", "", texto=True)
    direccion = "Albuquerque" in priv or "NM 87102" in priv
    acc = [f"Correo personal {em} aparece en {k} ({v} páginas)" for (k, em), v in mal.most_common(3)]
    if not ok_mail:
        acc.append(f"El correo de marca {m['email']} no está en data/config.json")
    if not direccion:
        acc.append("La política de privacidad no muestra la dirección postal de la empresa")
    return r(f"Correo de marca {'correcto' if ok_mail else 'NO configurado'}; {sum(mal.values())} apariciones de correos personales; dirección postal {'presente' if direccion else 'ausente'} en privacidad.",
             acc, {"correos_personales": sum(mal.values()), "correo_marca_ok": ok_mail, "direccion": direccion})


HOSTS = {"firebase": ("firebase", "Firebase"), "gstatic.com/firebasejs": ("firebase", "Firebase"), "googletagmanager": ("google analytics", "Google Analytics"),
         "cloudflareinsights": ("cloudflare", "Cloudflare"), "fonts.googleapis": ("google fonts", "Google Fonts"), "sibforms": ("brevo", "Brevo"), "js.stripe": ("stripe", "Stripe"),
         "buy.stripe.com": ("stripe", "Stripe")}


@motor("privacidad_coherencia", GU, "Auditor de privacidad", "Detecta qué servicios de terceros carga realmente la web (Firebase, Cloudflare, Google Fonts, Brevo, Stripe) y comprueba que las políticas de privacidad y cookies los nombran: lo que se dice debe ser lo que se hace.",
       "assets/app.js + páginas + policies/", ventas=False)
def privacidad_coherencia():
    codigo = leer("assets/app.js", "", texto=True) + leer("index.html", "", texto=True) + (pagina(catalogo()[0]["id"]) if catalogo() else "")
    pol = (leer("policies/privacy/index.html", "", texto=True) + leer("policies/cookies/index.html", "", texto=True)).lower()
    usados = {}
    for k, (nom, etiqueta) in HOSTS.items():
        if k in codigo:
            usados[nom] = etiqueta
    c = cfg()
    if not (c.get("analytics") or {}).get("cloudflare_token"):
        usados.pop("cloudflare", None)
    if not (c.get("firebase") or {}).get("apiKey"):
        usados.pop("firebase", None)
    faltan = [et for nom, et in usados.items() if nom not in pol]
    return r(f"{len(usados)} servicios de terceros en uso ({', '.join(sorted(usados.values()))}); {len(faltan)} no aparecen en las políticas.",
             [f"Nombrar {', '.join(faltan)} en la política de privacidad/cookies"] if faltan else [], {"en_uso": sorted(usados.values()), "sin_nombrar": faltan})


@motor("reloj_workflows", GU, "Relojero de los flujos", "Lee los flujos de GitHub Actions: horas de cada ejecución programada, cuántas veces al día corre cada uno, choques en el mismo minuto y flujos sin cola de concurrencia o sin límite de tiempo.",
       ".github/workflows/*.yml", "semanal")
def reloj_workflows():
    filas, acc = [], []
    horas = collections.defaultdict(list)
    for f in sorted(glob.glob(ruta(".github", "workflows", "*.yml"))):
        t = open(f, encoding="utf-8").read()
        nombre = os.path.basename(f)
        crons = re.findall(r'cron:\s*"([^"]+)"', t)
        conc = "concurrency:" in t
        tmo = "timeout-minutes" in t
        veces = 0
        for c in crons:
            mi, ho = c.split()[:2]
            veces += 24 if ho == "*" else (len(ho.split(",")) if "," in ho else 1) * (1 if "/" not in mi else 60 // int(mi.split("/")[1]))
            horas[c.split()[0] + " " + c.split()[1]].append(nombre)
        filas.append((nombre, "; ".join(crons) or "manual/llamado", veces, "sí" if conc else "NO", "sí" if tmo else "no"))
        if crons and not conc:
            acc.append(f"{nombre}: programado pero sin cola de concurrencia")
    choques = {k: v for k, v in horas.items() if len(v) > 1}
    for k, v in choques.items():
        acc.append(f"Choque a las {k}: {', '.join(v)}")
    return r(f"{len(filas)} flujos; {sum(f[2] for f in filas)} ejecuciones programadas al día; {len(choques)} choques de hora.", acc[:6], {"flujos": [list(f) for f in filas]},
             tabla(["Flujo", "Programación", "Veces/día", "Cola", "Límite de tiempo"], filas))


@motor("salud_workflows", GU, "Médico de las ejecuciones", "Consulta la API de GitHub y cuenta las ejecuciones de las últimas 24 h por flujo: cuántas fallaron y cuál es el último fallo; es lo primero que se mira si algo se para.",
       "API de GitHub Actions (solo lectura)", ventas=False)
def salud_workflows():
    repo = marca()["repo"]
    d = gh(f"repos/ivanjalda/{repo}/actions/runs?per_page=40")
    if not d:
        return r("No se pudo leer la API de ejecuciones (sin red o sin permiso); se reintenta mañana.", [], {})
    por = collections.defaultdict(lambda: [0, 0, ""])
    for run in d.get("workflow_runs", []):
        if run["status"] != "completed":
            continue
        p = por[run["name"]]
        p[0] += 1
        if run["conclusion"] == "failure":
            p[1] += 1
            p[2] = p[2] or run["created_at"][:16]
    mal = {k: v for k, v in por.items() if v[1]}
    return r(f"{sum(v[0] for v in por.values())} ejecuciones recientes: {sum(v[1] for v in por.values())} fallidas en {len(mal)} flujos.",
             [f"{k}: {v[1]} fallos (último {v[2]})" for k, v in list(mal.items())[:4]], {"flujos": {k: v for k, v in por.items()}},
             tabla(["Flujo", "Ejecuciones", "Fallos", "Último fallo"], [(k, v[0], v[1], v[2] or "—") for k, v in sorted(por.items())]))


@motor("imagenes_vivas", GU, "Comprobador de fotos", "Comprueba en vivo una muestra rotatoria de 40 fotos de producto (todo el catálogo cada pocos días): las que dan error desaparecen de la ficha y de los catálogos.",
       "catálogo + peticiones HTTP", ventas=False, pesado=True)
def imagenes_vivas():
    cat = catalogo()
    ini = (NOW.timetuple().tm_yday * 40) % max(1, len(cat))
    muestra = (cat + cat)[ini:ini + 40]
    from concurrent.futures import ThreadPoolExecutor
    def prueba(p):
        u = p["img"]
        if not u.startswith("http"):
            return p, 200 if os.path.exists(ruta(u.lstrip("/"))) else 404
        x = http(u, 8, "HEAD")
        return p, x["estado"]
    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(prueba, muestra))
    if sum(1 for _, e in res if e == 0) >= 0.9 * len(res):
        return r("Sin salida a Internet en esta vuelta: no se pudo comprobar la muestra de fotos.", [], {"comprobadas": 0})
    malas = [(p["name_en"], e) for p, e in res if e not in (200, 405, 403, 429)]
    return r(f"{len(res)} fotos comprobadas hoy: {len(malas)} con error.", [f"Foto rota en «{n}» (HTTP {e})" for n, e in malas[:4]], {"comprobadas": len(res), "rotas": malas})
