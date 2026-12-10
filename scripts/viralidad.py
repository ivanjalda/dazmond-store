#!/usr/bin/env python3
"""
VIRALIDAD DAZMOND — qué publicaciones funcionan de verdad y qué hacer con ello (solo Python estándar).

1) MEDIR (solo lectura, solo GET a la API de Meta con el mismo META_PAGE_TOKEN que publicar_redes.py):
   de cada publicación ya hecha (data/cola_redes.json, estado «publicado», con los ids de Instagram y Facebook) lee
   alcance, guardados, compartidos, me gusta, comentarios y clics al perfil (Instagram) y reacciones, comentarios,
   compartidos y alcance (Facebook). Sin token o si Meta falla: lo dice y termina sin error. Nunca inventa cifras:
   con menos de 10 publicaciones con métricas dice «pocos datos» y no saca conclusiones.
2) APRENDER: puntos por publicación (guardados ×5, compartidos ×4, comentarios ×3, clics al perfil ×2, me gusta ×1) y
   media por rasgo: hora del turno, día, tipo (foto, carrusel, reel), sección del producto, tipo de gancho
   (pregunta, beneficio, novedad, estilo) y longitud del texto. Un rasgo solo cuenta con un mínimo de muestras y si
   se separa de la media de forma clara (no por casualidad).
3) APLICAR (APAGADO: data/config.json → viralidad.aplicar = false). Apagado solo escribe la propuesta. Encendido
   (decisión del dueño) mueve como mucho UN turno por semana a la mejor hora (sin pisar el hueco mínimo entre turnos
   ni salir de horas con audiencia según equipo/estado/hora_optima_redes.json) y deja el tipo de gancho ganador para
   que calendario_redes.py lo prefiera a igualdad de peso. Todo lo publicado sigue pasando por la revisión y el
   aviso con el botón «🚫 No publicar»; este motor no publica nada.
Salida: data/viralidad.json (resumen, mejores rasgos, propuesta, histórico de 30 días).
Aviso semanal por Telegram (lunes por defecto) solo si hay conclusión con datos suficientes.
Uso: python scripts/viralidad.py [--forzar-aviso]
"""

import os
import re
import statistics
import sys
import unicodedata
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import NOW, ROOT, TODAY, env, load_json, notify, save_json  # noqa: E402

ARCHIVO = "viralidad.json"
DEFAULTS = {"aplicar": False, "min_publicaciones": 10, "min_muestras_rasgo": 4, "dia_semana": 0,
            "horas_maduracion": 24, "dias_relectura": 7, "max_lecturas": 60}
PESOS = {"guardados": 5, "compartidos": 4, "comentarios": 3, "clics_perfil": 2, "me_gusta": 1}
UMBRAL_DIF = 0.25          # un rasgo destaca si se separa ≥25 % de la media...
UMBRAL_Z = 1.0             # ...y la diferencia supera 1 error típico de la media (no es casualidad)
MIN_COBERTURA = 50         # % de audiencia en horario útil mínimo para mover un turno (hora_optima_redes)
GRAPH = "https://graph.facebook.com/v23.0"
DIAS_ES = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
RASGOS = ("hora", "dia", "tipo", "seccion", "gancho", "longitud")
NOMBRES_RASGO = {"hora": "hora del turno", "dia": "día", "tipo": "tipo", "seccion": "sección",
                 "gancho": "gancho", "longitud": "longitud del texto"}

# Lo que Meta pide para leer cada cosa (para decirle al dueño qué falta si algo falla)
PERMISOS = {"instagram": "instagram_manage_insights", "facebook": "read_insights y pages_read_engagement"}


def log(m):
    print(f"[viralidad] {m}", flush=True)


def _plano(t):
    return unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().lower()


def _dt(s):
    try:
        d = datetime.fromisoformat(s)
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


# ------------------------------------------------------------------ rasgos de cada publicación
def clasificar_gancho(texto):
    """Tipo de gancho con reglas sencillas, mirando solo el encabezado (el pie de firma es igual en todas)."""
    cab = re.split(r"\n\s*\n|DAZMOND\s+—", str(texto or ""))[0]
    t = _plano(cab)
    if "?" in cab or "¿" in cab:
        return "pregunta"
    if re.search(r"\b(new|nuevo|nueva|nuevos|nuevas|just in|latest|arrival|novedad|drop|lanzamiento|collection|coleccion)\b", t):
        return "novedad"
    if re.search(r"\b(gift|gifts|regalo|regalos|under|bajo|free|gratis|save|ahorra|ideal|perfect|perfecto|made to order)\b|\$\d", t):
        return "beneficio"
    return "estilo"


def bucket_longitud(texto):
    n = len(str(texto or "").split("\n\n")[0])
    return "corto" if n < 80 else ("medio" if n < 160 else "largo")


def seccion_de(ids, productos):
    """Sección principal (hombre, mujer, calzado, hogar...) de las piezas de la publicación; nada si no hay dato."""
    cuenta = {}
    for i in ids or []:
        for c in (productos.get(i) or {}).get("categories") or []:
            cuenta[c.split("/")[0]] = cuenta.get(c.split("/")[0], 0) + 1
            break   # la primera categoría es la principal de la pieza
    return max(sorted(cuenta), key=lambda k: cuenta[k]) if cuenta else ""


def tipo_de(post, reels):
    if (post.get("claves_reel") or post.get("reel")) or post.get("_slot") in reels:
        return "reel"
    return "carrusel" if len(post.get("ids") or []) > 1 else "foto"


def rasgos_de(clave, post, productos, reels, tipo_api=None):
    """Rasgos de una publicación. La hora es la del TURNO (clave AAAA-MM-DD-H), que es lo que se puede mover."""
    try:
        d = datetime.strptime(clave[:10], "%Y-%m-%d")
        hora = int(clave.rsplit("-", 1)[1])
    except (ValueError, IndexError):
        pub = _dt(post.get("publicado_ts"))
        if not pub:
            return None
        d, hora = pub, pub.hour
    tipo = {"CAROUSEL_ALBUM": "carrusel", "VIDEO": "reel", "REELS": "reel", "IMAGE": "foto"}.get(tipo_api or "")
    if not tipo:
        p = dict(post, _slot=clave)
        tipo = tipo_de(p, reels)
    return {"hora": f"{hora:02d}h UTC", "dia": DIAS_ES[d.weekday()], "tipo": tipo,
            "seccion": seccion_de(post.get("ids"), productos), "gancho": clasificar_gancho(post.get("texto")),
            "longitud": bucket_longitud(post.get("texto"))}


# ------------------------------------------------------------------ lectura de Meta (solo GET)
class SinPermiso(Exception):
    pass


def api_get(path, params):
    """GET a la API de Meta. Se puede sustituir en las pruebas."""
    import meta_publisher as mp
    return mp.api(path, params, "GET")


def _es_permiso(msg):
    m = str(msg).lower()
    return any(x in m for x in ("permission", "(#10)", "(#200)", "(#3)", "oauth", "not authorized", "access token"))


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _insights(path, token, grupos):
    """Pide las métricas por grupos (si Meta rechaza una, prueba las demás). Devuelve {metrica: valor}."""
    out, ultimo = {}, None
    for g in grupos:
        try:
            r = api_get(f"{path}/insights", {"metric": ",".join(g), "access_token": token})
        except RuntimeError as e:
            ultimo = e
            if len(g) > 1:     # un grupo con una métrica no válida: se prueban una a una
                for m in g:
                    try:
                        r = api_get(f"{path}/insights", {"metric": m, "access_token": token})
                    except RuntimeError as e2:
                        ultimo = e2
                        continue
                    for it in r.get("data", []):
                        v = (it.get("values") or [{}])[0].get("value")
                        if _num(v) is not None:
                            out[it.get("name")] = _num(v)
            continue
        for it in r.get("data", []):
            v = (it.get("values") or [{}])[0].get("value") if it.get("values") else (it.get("total_value") or {}).get("value")
            if _num(v) is not None:
                out[it.get("name")] = _num(v)
    if not out and ultimo and _es_permiso(ultimo):
        raise SinPermiso(str(ultimo)[:160])
    return out


def leer_instagram(media_id, token):
    """Alcance, guardados, compartidos, me gusta, comentarios y clics al perfil de una publicación de Instagram."""
    info = api_get(str(media_id), {"fields": "media_type,like_count,comments_count,timestamp", "access_token": token})
    ins = _insights(str(media_id), token, [("reach", "saved", "shares", "likes", "comments", "profile_visits", "follows"),
                                           ("reach", "saved", "shares")])
    m = {"alcance": ins.get("reach"), "guardados": ins.get("saved"), "compartidos": ins.get("shares"),
         "me_gusta": ins.get("likes", _num(info.get("like_count"))),
         "comentarios": ins.get("comments", _num(info.get("comments_count"))),
         "clics_perfil": ins.get("profile_visits")}
    return {k: v for k, v in m.items() if v is not None}, info.get("media_type")


def leer_facebook(post_id, ptoken):
    """Reacciones, comentarios, compartidos y alcance de una publicación de la página de Facebook."""
    info = api_get(str(post_id), {"fields": "shares,reactions.summary(true).limit(0),comments.summary(true).limit(0)",
                                  "access_token": ptoken})
    m = {"me_gusta": _num(((info.get("reactions") or {}).get("summary") or {}).get("total_count")),
         "comentarios": _num(((info.get("comments") or {}).get("summary") or {}).get("total_count")),
         "compartidos": _num((info.get("shares") or {}).get("count", 0))}
    try:
        ins = _insights(str(post_id), ptoken, [("post_impressions_unique",), ("post_media_view",), ("post_total_media_view_unique",)])
        m["alcance"] = next((v for v in ins.values()), None)
    except SinPermiso:
        pass   # reacciones y comentarios ya se leyeron; el alcance es un extra
    return {k: v for k, v in m.items() if v is not None}


def puntos(m):
    """Puntos de una publicación: guardados y compartidos pesan más que los me gusta."""
    return float(sum(PESOS[k] * (m.get(k) or 0) for k in PESOS))


def sumar(a, b):
    out = dict(a or {})
    for k, v in (b or {}).items():
        out[k] = out.get(k, 0) + v
    return out


def medir(cola, previo, cfg, token, hoy=None):
    """Lee las métricas de lo publicado (solo GET). Devuelve (publicaciones con métricas, estado de permisos, avisos)."""
    hoy = hoy or NOW
    pubs = dict((previo or {}).get("publicaciones") or {})
    estado = {"instagram": "sin probar", "facebook": "sin probar"}
    lecturas = 0
    madura = timedelta(hours=cfg["horas_maduracion"])
    relee = timedelta(days=cfg["dias_relectura"])
    try:
        import meta_publisher as mp
        conf = {**mp.DEFAULTS, **(load_json("config.json", {}).get("meta_publisher") or {})}
        ptoken = mp.page_token(conf["page_id"], token)
    except Exception as e:
        log(f"No pude preparar la llave de la página: {str(e)[:120]}")
        ptoken = token
    claves = sorted(k for k, v in cola.get("posts", {}).items() if v.get("estado") == "publicado")
    for k in reversed(claves):            # primero lo más reciente
        v = cola["posts"][k]
        pub = _dt(v.get("publicado_ts"))
        if not pub or hoy - pub < madura:
            continue                      # aún no ha tenido tiempo de dar resultados
        ya = pubs.get(k)
        leido = _dt((ya or {}).get("leido"))
        if leido and leido - pub > relee:
            continue                      # ya leída pasada la semana: sus resultados son casi finales
        if lecturas >= cfg["max_lecturas"]:
            break
        m, tipo_api = {}, (ya or {}).get("tipo_api")
        for red, campo in (("instagram", "instagram"), ("facebook", "facebook")):
            if not v.get(campo) or estado[red] == "sin permiso":
                continue
            lecturas += 1
            try:
                if red == "instagram":
                    mi, tipo_api = leer_instagram(v[campo], token)
                else:
                    mi = leer_facebook(v[campo], ptoken)
                estado[red] = "ok"
                m = sumar(m, mi)
            except SinPermiso as e:
                estado[red] = "sin permiso"
                log(f"{red}: Meta no deja leer resultados ({e}).")
            except Exception as e:
                if estado[red] != "ok":
                    estado[red] = "error"
                log(f"{red} {k}: no pude leer ({str(e)[:100]}).")
        if m:
            pubs[k] = {"metricas": m, "puntos": puntos(m), "tipo_api": tipo_api, "leido": hoy.isoformat(timespec="minutes"),
                       "publicado_ts": v.get("publicado_ts")}
    return pubs, estado


# ------------------------------------------------------------------ aprender
def analizar(pubs, cola, productos, reels, cfg):
    """Media de puntos global y por rasgo. Devuelve (n, media, rasgos{rasgo:{valor:{n,media,dif,z}}}, mejores, peores)."""
    filas = []
    for k, p in pubs.items():
        post = cola.get("posts", {}).get(k)
        if not post or not p.get("metricas"):
            continue
        r = rasgos_de(k, post, productos, reels, p.get("tipo_api"))
        if r:
            filas.append((r, p["puntos"]))
    n = len(filas)
    if n < cfg["min_publicaciones"]:
        return n, None, {}, [], []
    pts = [x[1] for x in filas]
    media = statistics.mean(pts)
    sd = statistics.pstdev(pts) or 0.0
    rasgos, mejores, peores = {}, [], []
    for rasgo in RASGOS:
        grupos = {}
        for r, s in filas:
            if r.get(rasgo):
                grupos.setdefault(r[rasgo], []).append(s)
        for valor, xs in grupos.items():
            if len(xs) < cfg["min_muestras_rasgo"]:
                continue
            m = statistics.mean(xs)
            dif = (m - media) / media if media else 0.0
            z = (m - media) / (sd / (len(xs) ** 0.5)) if sd else 0.0
            item = {"n": len(xs), "media": round(m, 1), "dif_pct": round(dif * 100), "z": round(z, 2)}
            rasgos.setdefault(rasgo, {})[valor] = item
            if media and abs(dif) >= UMBRAL_DIF and abs(z) >= UMBRAL_Z:
                (mejores if dif > 0 else peores).append({"rasgo": rasgo, "valor": valor, **item})
    mejores.sort(key=lambda x: -x["z"])
    peores.sort(key=lambda x: x["z"])
    return n, round(media, 1), rasgos, mejores[:6], peores[:4]


# ------------------------------------------------------------------ proponer / aplicar
def cobertura_hora(h):
    """% de audiencia en horario útil a esa hora según el equipo (punto de partida, no resultados reales)."""
    for ruta in (os.path.join(ROOT, "equipo", "estado", "hora_optima_redes.json"),):
        try:
            d = load_json(ruta, {})
            v = (d.get("datos") or {}).get("cobertura", {}).get(str(h))
            return None if v is None else float(v)
        except Exception:
            return None
    return None


def _horas_audiencia():
    """Horas UTC que el equipo ve con más audiencia (de más a menos), como punto de partida para probar."""
    d = load_json(os.path.join(ROOT, "equipo", "estado", "hora_optima_redes.json"), {})
    cob = (d.get("datos") or {}).get("cobertura") or {}
    return [int(h) for h, _ in sorted(cob.items(), key=lambda x: -float(x[1]))]


def hueco_ok(horas, gap):
    hs = sorted(set(horas))
    if len(hs) != len(horas):
        return False
    for i, h in enumerate(hs):
        sig = hs[(i + 1) % len(hs)]
        d = (sig - h) % 24 or 24
        if len(hs) > 1 and d < gap:
            return False
    return True


def proponer(rasgos, mejores, conf_meta):
    """Propuesta concreta: mover el turno más flojo a la mejor hora y preferir el gancho ganador."""
    prop = {"hora": None, "gancho": None, "notas": []}
    horas = rasgos.get("hora") or {}
    slots = list(conf_meta.get("slots_utc") or [])
    gap = float(conf_meta.get("min_gap_hours", 2.5))
    val = lambda s: int(s[:2])  # noqa: E731
    mejor = max((h for h in horas.items() if h[1]["dif_pct"] > 0 and val(h[0]) not in slots),
                key=lambda x: x[1]["z"], default=None)
    actuales = {s: horas.get(f"{s:02d}h UTC") for s in slots}
    flojos = [(s, d) for s, d in actuales.items() if d]
    if flojos:
        peor_s, peor_d = min(flojos, key=lambda x: x[1]["media"])
        destino, origen = (val(mejor[0]), "datos") if mejor and mejor[1]["media"] > peor_d["media"] else (None, "")
        flojo_claro = peor_d["dif_pct"] <= -UMBRAL_DIF * 100 and peor_d["z"] <= -UMBRAL_Z
        if destino is None and flojo_claro:
            # Solo se mide en las horas que ya se usan: no hay datos de otras. Se PRUEBA una de las horas que el
            # equipo (hora_optima_redes) ve con más audiencia, y la semana siguiente los datos dirán si vale.
            for h in _horas_audiencia():
                if h not in slots and hueco_ok([h if s == peor_s else s for s in slots], gap):
                    destino, origen = h, "prueba (audiencia, aún sin resultados propios en esa hora)"
                    break
        if destino is not None:
            nuevos = [destino if s == peor_s else s for s in slots]
            cov = cobertura_hora(destino)
            if not hueco_ok(nuevos, gap):
                prop["notas"].append(f"La hora {destino:02d}h UTC rinde más, pero queda muy pegada a otro turno.")
            elif cov is not None and cov < MIN_COBERTURA:
                prop["notas"].append(f"La hora {destino:02d}h UTC rinde más, pero llega a poca audiencia ({cov:.0f} %).")
            else:
                prop["hora"] = {"quitar": peor_s, "poner": destino, "slots_nuevos": nuevos, "origen": origen,
                                "media_nueva": mejor[1]["media"] if origen == "datos" else None,
                                "media_actual": peor_d["media"], "cobertura_pct": cov}
        elif flojo_claro:
            prop["notas"].append(f"El turno de las {peor_s:02d}h UTC rinde menos, pero no hay otra hora libre con hueco suficiente.")
    g = max(((v, d) for v, d in (rasgos.get("gancho") or {}).items() if d["dif_pct"] > 0
             and any(m["rasgo"] == "gancho" and m["valor"] == v for m in mejores)), key=lambda x: x[1]["z"], default=None)
    if g:
        prop["gancho"] = {"tipo": g[0], "dif_pct": g[1]["dif_pct"], "n": g[1]["n"]}
    return prop


def aplicar(prop, previo, cfg_total, hoy):
    """Solo con aplicar=true: un cambio de hora por semana y el gancho preferido (lo lee calendario_redes.py)."""
    ap = {"gancho": (previo.get("aplicado") or {}).get("gancho"), "hora": None, "ultimo_cambio_hora": (previo.get("aplicado") or {}).get("ultimo_cambio_hora")}
    if prop.get("gancho"):
        ap["gancho"] = prop["gancho"]["tipo"]
    h = prop.get("hora")
    ult = _dt(ap["ultimo_cambio_hora"])
    if h and (not ult or hoy - ult >= timedelta(days=7)):
        cfg_total.setdefault("meta_publisher", {})["slots_utc"] = h["slots_nuevos"]
        save_json("config.json", cfg_total)
        ap["hora"] = h
        ap["ultimo_cambio_hora"] = hoy.isoformat(timespec="minutes")
        log(f"Turno de las {h['quitar']:02d}h UTC movido a las {h['poner']:02d}h UTC.")
    return ap


# ------------------------------------------------------------------ resumen y aviso
def frase(x):
    return f"{NOMBRES_RASGO[x['rasgo']]} «{x['valor']}» (+{x['dif_pct']} %, {x['n']} publicaciones)" if x["dif_pct"] > 0 \
        else f"{NOMBRES_RASGO[x['rasgo']]} «{x['valor']}» ({x['dif_pct']} %, {x['n']} publicaciones)"


def texto_aviso(res):
    lin = ["📈 Qué funciona en tus redes (últimos resultados reales)", ""]
    lin += ["Funciona mejor: " + "; ".join(frase(x) for x in res["mejores"][:3]) + "."]
    if res["peores"]:
        lin += ["Rinde menos: " + "; ".join(frase(x) for x in res["peores"][:2]) + "."]
    p = res["propuesta"]
    if p.get("hora"):
        prueba = " (una prueba: aún no hay resultados propios en esa hora)" if p["hora"].get("origen", "").startswith("prueba") else ""
        lin += [f"Propuesta: pasar el turno de las {p['hora']['quitar']:02d}h UTC a las {p['hora']['poner']:02d}h UTC{prueba}."]
    if p.get("gancho"):
        lin += [f"Propuesta: más textos de tipo «{p['gancho']['tipo']}»."]
    lin += ["", ("Ya aplicado, y cada publicación sigue con su botón «🚫 No publicar»." if res["aplicar"]
                 else "Por ahora solo es una propuesta: no he cambiado nada. Si quieres que se aplique, dímelo.")]
    return "\n".join(lin)


def principal(token=None, hoy=None, forzar_aviso=False, enviar=notify):
    hoy = hoy or NOW
    cfg_total = load_json("config.json", {})
    cfg = {**DEFAULTS, **(cfg_total.get("viralidad") or {})}
    previo = load_json(ARCHIVO, {})
    res = {"fecha": hoy.strftime("%Y-%m-%d"), "aplicar": bool(cfg["aplicar"]), "estado": "", "resumen": "",
           "publicaciones_con_metricas": 0, "media_puntos": None, "mejores": [], "peores": [], "propuesta": {},
           "permisos": {}, "pesos": PESOS, "publicaciones": previo.get("publicaciones", {}),
           "historial": previo.get("historial", {}), "aplicado": previo.get("aplicado") or {},
           "ultimo_aviso": previo.get("ultimo_aviso", "")}
    token = env("META_PAGE_TOKEN") if token is None else token
    if not token:
        res.update(estado="sin_token", resumen="Falta el secreto META_PAGE_TOKEN: hoy no puedo leer resultados.")
        return _cerrar(res, hoy)
    cola = load_json("cola_redes.json", {"posts": {}})
    productos = {p["id"]: p for p in load_json("products.json", {"products": []}).get("products", [])}
    reels = set()
    try:
        for x in load_json("meta_publisher.json", {}).get("log", []):
            if x.get("reel"):
                reels.add(x.get("slot"))
    except Exception:
        pass
    try:
        res["publicaciones"], res["permisos"] = medir(cola, previo, cfg, token, hoy)
    except Exception as e:
        res.update(estado="error_lectura", resumen=f"No pude leer los resultados de Meta hoy ({str(e)[:100]}).")
        return _cerrar(res, hoy)
    if res["permisos"].get("instagram") == "sin permiso" or res["permisos"].get("facebook") == "sin permiso":
        falta = [f"{PERMISOS[r]} ({r})" for r, s in res["permisos"].items() if s == "sin permiso"]
        res["permisos_faltan"] = falta
    n, media, rasgos, mejores, peores = analizar(res["publicaciones"], cola, productos, reels, cfg)
    res.update(publicaciones_con_metricas=n, media_puntos=media, rasgos=rasgos, mejores=mejores, peores=peores)
    if media is None:
        res.update(estado="pocos_datos", resumen=f"Pocos datos: {n} publicaciones con resultados (hacen falta "
                                                  f"{cfg['min_publicaciones']}). No saco conclusiones.")
        if res.get("permisos_faltan"):
            res["resumen"] += " Falta el permiso de Meta: " + ", ".join(res["permisos_faltan"]) + "."
        return _cerrar(res, hoy)
    conf_meta = {**{"slots_utc": [], "min_gap_hours": 2.5}, **(cfg_total.get("meta_publisher") or {})}
    res["propuesta"] = proponer(rasgos, mejores, conf_meta)
    res["aplicado"] = aplicar(res["propuesta"], previo, cfg_total, hoy) if cfg["aplicar"] else \
        {"ultimo_cambio_hora": (previo.get("aplicado") or {}).get("ultimo_cambio_hora")}
    res["estado"] = "con_conclusion" if mejores else "sin_diferencias"
    res["resumen"] = (f"{n} publicaciones con resultados; media {media} puntos. " +
                      ("Mejor: " + "; ".join(frase(x) for x in mejores[:3]) + "." if mejores
                       else "Ningún rasgo se separa de la media de forma clara."))
    aviso = mejores and (forzar_aviso or (hoy.weekday() == int(cfg["dia_semana"]) and res["ultimo_aviso"] != res["fecha"]))
    if aviso:
        enviar(texto_aviso(res))
        res["ultimo_aviso"] = res["fecha"]
    return _cerrar(res, hoy)


def _cerrar(res, hoy):
    h = res["historial"]
    h[res["fecha"]] = {"estado": res["estado"], "con_metricas": res["publicaciones_con_metricas"],
                       "media_puntos": res["media_puntos"], "mejor": (res["mejores"] or [{}])[0].get("valor")}
    for k in sorted(h)[:-30]:
        h.pop(k)
    limite = (hoy - timedelta(days=60)).isoformat()
    res["publicaciones"] = {k: v for k, v in res["publicaciones"].items() if (v.get("publicado_ts") or "9") >= limite}
    save_json(ARCHIVO, res)
    log(res["resumen"])
    return res


def main():
    try:
        principal(forzar_aviso="--forzar-aviso" in sys.argv)
    except Exception as e:   # nunca rompe la vuelta diaria
        log(f"Hoy no ha podido: {str(e)[:150]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
