#!/usr/bin/env python3
"""
DAZMOND — Captación de suscriptores (diario; solo lectura, sin datos personales).

Mide si el aviso de alta de la web (assets/app.js: aviso_visto / aviso_alta / aviso_cerrado) está trayendo suscriptores:
  · visitas de personas = sesiones medidas menos robots probables (trafico_bots.solo_personas si existe);
  · altas desde el aviso sobre esas visitas, y por origen del aviso (tiempo, scroll, salida): vistos, altas, cerrados;
  · suscriptores reales de las listas de Brevo DAZMOND ES (7) y EN (8): GET /contacts/lists/{id} con BREVO_API_KEY
    (sin clave lo dice y sigue con la medición de la web).
Resultado: data/captacion.json (histórico de 30 días). Telegram: un aviso cuando entra el primer suscriptor y después uno
por semana (solo si hay suscriptores). Nunca guarda ni envía correos de personas.
Uso:  python3 scripts/captacion.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import NOW, brevo, env, load_json, notify, save_json  # noqa: E402
import lectura_medicion as lm  # noqa: E402

ORIGENES = ("tiempo", "scroll", "salida")
SEMANA = 7


def log(m):
    print(f"[captación] {m}", flush=True)


def pct(a, b):
    return round(100.0 * a / b, 2) if b else None


# ----------------------------------------------------------------- medición de la web
def reducir(web):
    """web = salida de medicion.web_dia(cfg, día). Cifras compactas del día (puro: se prueba con datos simulados)."""
    real = (web or {}).get("real") or {}
    tot = real.get("tot") or {}
    dia = {"sesiones": int(tot.get("sesiones", 0)), "visitantes": int(tot.get("visitantes", 0)), "paginas": int(tot.get("paginas", 0))}
    try:  # solo personas: resta los robots probables (misma regla que el embudo)
        import trafico_bots
        trafico_bots.solo_personas(dia, trafico_bots.separar(web))
    except Exception:
        dia["robots"] = 0
    for ev in ("visto", "alta", "cerrado"):
        dia["aviso_" + ev] = int(tot.get("aviso_" + ev, 0))
        dia["origen_" + ev] = {o: int(tot.get(f"aviso_{ev}__{o}", 0)) for o in ORIGENES if tot.get(f"aviso_{ev}__{o}")}
    if not (dia["sesiones"] or dia["aviso_visto"]):
        return None
    return dia


def resumen(hist):
    ses = sum(h["sesiones"] for h in hist)
    vis = sum(h["aviso_visto"] for h in hist)
    alt = sum(h["aviso_alta"] for h in hist)
    cer = sum(h["aviso_cerrado"] for h in hist)
    por = {}
    for o in ORIGENES:
        v = sum((h.get("origen_visto") or {}).get(o, 0) for h in hist)
        a = sum((h.get("origen_alta") or {}).get(o, 0) for h in hist)
        c = sum((h.get("origen_cerrado") or {}).get(o, 0) for h in hist)
        por[o] = {"vistos": v, "altas": a, "cerrados": c, "pct_alta_sobre_vistos": pct(a, v)}
    return {"visitas_personas": ses, "aviso_visto": vis, "aviso_alta": alt, "aviso_cerrado": cer,
            "pct_altas_sobre_visitas": pct(alt, ses), "pct_alta_sobre_vistos": pct(alt, vis), "por_origen": por}


# ----------------------------------------------------------------- listas de Brevo
def suscriptores(cfg, api=None):
    """{'es': {'lista': 7, 'total': n}, 'en': {...}, 'total': n} o {'sin_clave': True}. Nunca lee contactos, solo el recuento."""
    api = api or brevo
    if api is brevo and not env("BREVO_API_KEY"):
        return {"sin_clave": True}
    nl = cfg.get("newsletter") or {}
    out, total, fallos = {}, 0, 0
    for lang in ("es", "en"):
        lid = nl.get("brevo_list_id_" + lang)
        if not lid:
            continue
        try:
            r = api(f"/contacts/lists/{lid}")
            n = int(r.get("uniqueSubscribers", r.get("totalSubscribers", 0)) or 0)
            out[lang] = {"lista": lid, "total": n}
            total += n
        except Exception as e:
            fallos += 1
            out[lang] = {"lista": lid, "error": str(e)[:80]}
    out["total"] = total
    if fallos and fallos == len(out) - 1:
        out["sin_respuesta"] = True
    return out


# ----------------------------------------------------------------- aviso por Telegram
def toca_avisar(previo, subs, ahora):
    """True si entra el primer suscriptor, o si pasó una semana desde el último aviso y hay suscriptores."""
    if subs.get("sin_clave") or subs.get("sin_respuesta"):
        return False
    total = subs.get("total", 0)
    if total <= 0:
        return False
    ult = previo.get("ultimo_aviso")
    if not ult:
        return True
    from datetime import datetime
    try:
        dias = (ahora - datetime.strptime(ult, "%Y-%m-%d").replace(tzinfo=ahora.tzinfo)).days
    except ValueError:
        return True
    return dias >= SEMANA


def mensaje(subs, r7, primero):
    es, en = (subs.get("es") or {}).get("total", 0), (subs.get("en") or {}).get("total", 0)
    cab = "Ya entró el primer suscriptor de DAZMOND." if primero else "Resumen semanal de suscriptores de DAZMOND."
    t = (f"{cab}\nListas de correo: {subs['total']} en total ({es} en español, {en} en inglés).\n"
         f"Últimos 7 días: {r7['aviso_alta']} altas desde el aviso de la web, {r7['aviso_visto']} avisos vistos, "
         f"{r7['visitas_personas']} visitas de personas.")
    if r7["pct_altas_sobre_visitas"] is not None:
        t += f" Tasa de altas: {r7['pct_altas_sobre_visitas']} %."
    return t


# ----------------------------------------------------------------- programa
def main(ahora=None, medicion=None, api=None, enviar=None):
    ahora = ahora or NOW
    if medicion is None:
        import medicion  # noqa: F811
    cfg = load_json("config.json", {})
    previo = load_json("captacion.json", {})
    hist = lm.actualizar(previo.get("historial") or [], cfg, ahora, medicion, reducir)
    hist = [h for h in hist if "aviso_visto" in h]  # días medidos con el formato nuevo
    subs = suscriptores(cfg, api)
    r7, r30 = resumen(lm.ultimos(hist, 7, ahora)), resumen(hist)
    salida = {"actualizado": ahora.strftime("%Y-%m-%d %H:%M UTC"), "suscriptores_brevo": subs,
              "ultimos_7_dias": r7, "ultimos_30_dias": r30,
              "ultimo_aviso": previo.get("ultimo_aviso"), "primer_suscriptor_avisado": bool(previo.get("primer_suscriptor_avisado")),
              "nota": "Visitas de personas = sesiones menos robots probables (estimación). Las altas del aviso se cuentan al pulsar «enviar» "
                      "(Brevo confirma el correo aparte): por eso el recuento de las listas de Brevo es la cifra que manda.",
              "historial": hist}
    if subs.get("sin_clave"):
        log("sin BREVO_API_KEY: no se puede contar los suscriptores de las listas 7 y 8 (se mide solo la web)")
    else:
        log(f"listas de Brevo: {subs.get('total')} suscriptores ({subs.get('es')}, {subs.get('en')})")
    log(f"7 días: {r7['visitas_personas']} visitas de personas, aviso visto {r7['aviso_visto']}, altas {r7['aviso_alta']} ({r7['pct_altas_sobre_visitas']} %)")
    if toca_avisar(previo, subs, ahora):
        primero = not previo.get("primer_suscriptor_avisado")
        (enviar or notify)(mensaje(subs, r7, primero))
        salida["ultimo_aviso"] = ahora.strftime("%Y-%m-%d")
        salida["primer_suscriptor_avisado"] = True
    save_json("captacion.json", salida)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main() or 0)
    except Exception as e:
        log(f"fallo (no afecta a la tienda): {type(e).__name__}: {str(e)[:150]}")
        sys.exit(0)
