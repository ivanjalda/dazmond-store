#!/usr/bin/env python3
"""
DAZMOND — Tráfico de robots frente a personas (diario; solo lectura, sin datos personales).

La web ya no cuenta como clientes a los navegadores automáticos ni a los agentes conocidos: desde ahora los anota
APARTE (cubo «robot»: solo cuántas cargas y con qué motivo) y marca las visitas de 0 segundos (la página se cierra en
menos de 1,5 s sin ningún gesto). Este motor lee esos contadores con medicion.web_dia y separa:
  · robots declarados (navegador automatizado / agente conocido) — ya van fuera de «clientes reales»;
  · visitas de 0 s en ráfaga desde una misma zona horaria (≥ 5 y ≥ 50 % de las sesiones de esa zona) = robot probable;
  · visitas de 0 s desde zona horaria UTC / sin zona (típico de centros de datos) a partir de 2.
Qué se estima y qué no: la web no ve la IP, así que «centro de datos» se deduce por la zona horaria UTC; la «ciudad»
de la ráfaga es la zona horaria (p. ej. America/New_York). Las cifras son estimaciones y se dicen como tales.

Resultado: data/trafico_bots.json. El embudo (scripts/embudo.py) usa solo(personas) con la función solo_personas().
Uso:  python3 scripts/trafico_bots.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import NOW, load_json, save_json  # noqa: E402
import lectura_medicion as lm  # noqa: E402

MIN_RAFAGA = 5           # visitas de 0 s desde una zona para hablar de ráfaga
RATIO_RAFAGA = 0.5       # y al menos la mitad de las sesiones de esa zona
MIN_CENTRO_DATOS = 2     # en zona UTC/sin zona basta con 2
ZONAS_CENTRO_DATOS = {"UTC", "Etc/UTC", "GMT", "Etc/GMT", "Etc/Universal", "Etc/Zulu", "Universal", "Zulu", "na"}


def log(m):
    print(f"[tráfico bots] {m}", flush=True)


def separar(web):
    """web = salida de medicion.web_dia(cfg, día). Devuelve la separación del día (puro: se prueba con datos simulados)."""
    real = (web or {}).get("real") or {}
    tot = real.get("tot") or {}
    tz = real.get("tz") or {}
    rb0 = int(tot.get("rb0", 0))
    zonas, sospechosos, en_rafaga = {}, 0, []
    for k, v in tot.items():
        if k.startswith("rb0tz__"):
            zonas[k[7:]] = int(v)
    for z, n in sorted(zonas.items(), key=lambda x: -x[1]):
        ses = max(int(tz.get(z, 0)), n)       # sesiones de esa zona (nunca menos que sus visitas de 0 s)
        centro = z in ZONAS_CENTRO_DATOS
        if (n >= MIN_RAFAGA and n >= RATIO_RAFAGA * ses) or (centro and n >= MIN_CENTRO_DATOS):
            sospechosos += n
            en_rafaga.append({"zona": z, "visitas_0s": n, "sesiones_zona": ses,
                              "motivo": "centro de datos probable (zona UTC)" if centro else "ráfaga desde una misma zona"})
    rob = (web or {}).get("robot") or {}
    rtot = rob.get("tot") or {}
    motivos = {k[8:]: int(v) for k, v in rtot.items() if k.startswith("motivo__")}
    declarados = int(rtot.get("cargas", 0))
    return {"sesiones_bruto": int(tot.get("sesiones", 0)), "visitantes_bruto": int(tot.get("visitantes", 0)),
            "paginas_bruto": int(tot.get("paginas", 0)), "visitas_0s": rb0, "sospechosos": sospechosos,
            "zonas_en_rafaga": en_rafaga, "robots_declarados": declarados, "motivos": motivos,
            "robots_total": declarados + sospechosos}


def solo_personas(dia, sep):
    """Cambio mínimo para el embudo: resta de visitantes, sesiones y páginas las visitas de robot probables (estimación:
    cada una cuenta 1 visitante, 1 sesión y 1 página) y deja la cifra de robots aparte en dia['robots']. Devuelve dia."""
    s = int((sep or {}).get("sospechosos", 0))
    for campo in ("visitantes", "sesiones", "paginas"):
        if campo in dia:
            dia[campo] = max(0, int(dia[campo]) - s)
    dia["robots"] = int((sep or {}).get("robots_total", 0))
    return dia


def pct(a, b):
    return round(100.0 * a / b, 1) if b else None


def reducir(web):
    s = separar(web)
    if not (s["sesiones_bruto"] or s["robots_declarados"]):
        return None
    return s


def resumen(hist):
    sesiones = sum(h["sesiones_bruto"] for h in hist)
    sosp = sum(h["sospechosos"] for h in hist)
    decl = sum(h["robots_declarados"] for h in hist)
    motivos = lm.sumar_dicts(hist, "motivos")
    zonas = {}
    for h in hist:
        for z in h.get("zonas_en_rafaga") or []:
            zonas[z["zona"]] = zonas.get(z["zona"], 0) + z["visitas_0s"]
    personas = max(0, sesiones - sosp)
    return {"sesiones_medidas": sesiones, "sesiones_personas": personas, "sesiones_robot_probable": sosp,
            "pct_robot_probable": pct(sosp, sesiones), "robots_declarados_cargas": decl, "motivos_declarados": motivos,
            "zonas_en_rafaga": dict(sorted(zonas.items(), key=lambda x: -x[1])[:10])}


def main(ahora=None, medicion=None):
    ahora = ahora or NOW
    if medicion is None:
        import medicion  # noqa: F811
    cfg = load_json("config.json", {})
    previo = load_json("trafico_bots.json", {})
    hist = lm.actualizar(previo.get("historial") or [], cfg, ahora, medicion, reducir)
    con_robots = [h for h in hist if "robots_declarados" in h]
    salida = {"actualizado": ahora.strftime("%Y-%m-%d %H:%M UTC"),
              "ultimos_7_dias": resumen(lm.ultimos(con_robots, 7, ahora)),
              "ultimos_30_dias": resumen(con_robots),
              "umbrales": {"rafaga_min_visitas_0s": MIN_RAFAGA, "rafaga_ratio_sesiones_zona": RATIO_RAFAGA,
                           "centro_datos_min": MIN_CENTRO_DATOS, "zonas_centro_datos": sorted(ZONAS_CENTRO_DATOS)},
              "nota": "Estimación sin IP ni datos personales: «centro de datos» se deduce de la zona horaria UTC y la «ciudad» es la zona "
                      "horaria. El embudo usa solo personas (sesiones − robots probables). Antes de la primera medición con robots "
                      "(10/12/2026) las cifras no traen esta separación.",
              "historial": hist}
    save_json("trafico_bots.json", salida)
    r = salida["ultimos_7_dias"]
    log(f"7 días: {r['sesiones_medidas']} sesiones, {r['sesiones_robot_probable']} robots probables ({r['pct_robot_probable']} %), "
        f"{r['robots_declarados_cargas']} cargas de robots declarados")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main() or 0)
    except Exception as e:
        log(f"fallo (no afecta a la tienda): {type(e).__name__}: {str(e)[:150]}")
        sys.exit(0)
