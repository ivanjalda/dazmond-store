#!/usr/bin/env python3
"""
DAZMOND — Velocidad REAL de la web, medida en los móviles y ordenadores de los clientes (diario; solo lectura).

velocidad_web.py mide en laboratorio (PageSpeed, pesos de archivos). Este motor mide lo que viven los clientes:
assets/app.js registra, en el 20 % de las sesiones, LCP (carga del contenido principal), CLS (saltos de la página) e INP
(rapidez al tocar) con PerformanceObserver y los manda como contadores por tramos (p. ej. «LCP hasta 2500 ms») + tipo de
dispositivo + tipo de página (portada / tienda / ficha / otra), en la misma medición anónima (Firebase stats/m2_...,
claves vr__). Sin IP, sin cuenta, sin textos.

El motor resume por dispositivo y página el percentil 75 (como hace Google) y avisa por Telegram si pasa de los umbrales:
LCP > 2,5 s · CLS > 0,1 · INP > 200 ms. Con menos de 30 informes por grupo no se saca conclusión.
El percentil sale de los tramos: se da el límite superior del tramo donde cae («p75 ≤ 2500 ms»).
Resultado: data/velocidad_real.json.   Uso:  python3 scripts/velocidad_real.py
"""

import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import NOW, load_json, notify, save_json  # noqa: E402
import lectura_medicion as lm  # noqa: E402

UMBRALES = {"lcp": 2500, "cls": 100, "inp": 200}          # CLS en milésimas (100 = 0,1)
NOMBRES = {"lcp": "LCP (carga del contenido principal)", "cls": "CLS (saltos de la página)", "inp": "INP (rapidez al tocar)"}
MIN_INFORMES = 30
DISPOSITIVOS = {"movil": "móvil", "ordenador": "ordenador", "tablet": "tablet"}
PAGINAS = ("portada", "tienda", "ficha", "otra")
AVISO_REPETIR_DIAS = 7
SIN_LIMITE = 99999


def log(m):
    print(f"[velocidad real] {m}", flush=True)


def reducir(web):
    """{lcp: {dev: {pag: {tramo: n}}}, cls..., inp..., n: {dev: {pag: n}}}. None si no hay informes ese día."""
    tot = ((web or {}).get("real") or {}).get("tot") or {}
    out = {"lcp": {}, "cls": {}, "inp": {}, "n": {}}
    hay = False
    for k, v in tot.items():
        partes = k.split("__")
        if partes[0] != "vr":
            continue
        try:
            if partes[1] == "n" and len(partes) == 4:
                out["n"].setdefault(partes[2], {})[partes[3]] = out["n"].get(partes[2], {}).get(partes[3], 0) + int(v)
                hay = True
            elif partes[1] in UMBRALES and len(partes) == 5:
                d = out[partes[1]].setdefault(partes[3], {}).setdefault(partes[4], {})
                d[partes[2]] = d.get(partes[2], 0) + int(v)
                hay = True
        except (ValueError, IndexError):
            continue
    return out if hay else None


def sumar(dias, metrica):
    """Suma tramos de varios días: {dev: {pag: {tramo: n}}}."""
    tot = {}
    for d in dias:
        for dev, pags in (d.get(metrica) or {}).items():
            for pag, tramos in pags.items():
                t = tot.setdefault(dev, {}).setdefault(pag, {})
                for tr, n in tramos.items():
                    t[tr] = t.get(tr, 0) + int(n)
    return tot


def sumar_n(dias):
    tot = {}
    for d in dias:
        for dev, pags in (d.get("n") or {}).items():
            for pag, n in pags.items():
                tot.setdefault(dev, {})[pag] = tot.get(dev, {}).get(pag, 0) + int(n)
    return tot


def p75(tramos):
    """Límite superior del tramo donde cae el percentil 75, y nº de muestras. (None, 0) si no hay."""
    pares = sorted(((int(k), int(v)) for k, v in tramos.items()), key=lambda x: x[0])
    n = sum(v for _, v in pares)
    if not n:
        return None, 0
    acum = 0
    for edge, v in pares:
        acum += v
        if acum >= 0.75 * n:
            return edge, n
    return pares[-1][0], n


def valor_txt(metrica, edge):
    if edge is None:
        return None
    if edge >= SIN_LIMITE:
        return "más de " + {"lcp": "10 s", "cls": "0,5", "inp": "500 ms"}[metrica]
    return {"lcp": f"{edge / 1000:.1f} s".replace(".", ","), "cls": f"{edge / 1000:.2f}".replace(".", ","), "inp": f"{edge} ms"}[metrica]


def resumir(dias, previo_avisos=None):
    """Resumen por dispositivo y página con estado: ok / supera / pocos_datos / sin_datos."""
    n_tot = sumar_n(dias)
    por_metrica = {m: sumar(dias, m) for m in UMBRALES}
    out = {}
    for dev in sorted(n_tot):
        for pag in PAGINAS:
            informes = n_tot.get(dev, {}).get(pag, 0)
            if not informes:
                continue
            fila = {"informes": informes, "metricas": {}, "supera": []}
            for m, umbral in UMBRALES.items():
                tramos = por_metrica[m].get(dev, {}).get(pag, {})
                edge, n = p75(tramos)
                if edge is None:
                    continue
                supera = edge > umbral
                fila["metricas"][m] = {"p75_hasta": valor_txt(m, edge), "p75_borde": edge, "muestras": n, "umbral": umbral,
                                       "supera": supera and informes >= MIN_INFORMES}
                if supera and informes >= MIN_INFORMES:
                    fila["supera"].append(m)
            fila["estado"] = ("pocos_datos" if informes < MIN_INFORMES else "supera" if fila["supera"] else "ok")
            out[f"{DISPOSITIVOS.get(dev, dev)}/{pag}"] = fila
    return out


def avisos_nuevos(resumen, previo, ahora):
    """Mensajes de Telegram: solo los grupos que superan el umbral y no se avisaron en los últimos 7 días."""
    msgs, estado = [], dict(previo or {})
    hoy = ahora.strftime("%Y-%m-%d")
    for grupo, f in resumen.items():
        for m in f["supera"]:
            clave = f"{grupo}:{m}"
            ult = estado.get(clave)
            try:
                dias = (ahora.date() - date.fromisoformat(ult)).days if ult else 999
            except ValueError:
                dias = 999
            if dias >= AVISO_REPETIR_DIAS:
                d = f["metricas"][m]
                msgs.append(f"• {grupo}: {NOMBRES[m]} {d['p75_hasta']} (Google pide {valor_txt(m, UMBRALES[m])} o menos)")
                estado[clave] = hoy
    return msgs, estado


def main(ahora=None, medicion=None, avisar=notify):
    ahora = ahora or NOW
    if medicion is None:
        import medicion  # noqa: F811
    cfg = load_json("config.json", {})
    previo = load_json("velocidad_real.json", {})
    hist = lm.actualizar(previo.get("historial") or [], cfg, ahora, medicion, reducir)
    r7 = resumir(lm.ultimos(hist, 7, ahora))
    r30 = resumir(hist)
    msgs, estado = avisos_nuevos(r7, previo.get("avisos"), ahora)
    if msgs:
        avisar("⚡ DAZMOND · Velocidad real de la web (clientes, últimos 7 días)\nPasa de lo que Google considera bueno:\n"
               + "\n".join(msgs) + "\nLo reviso en el próximo ciclo; no tienes que hacer nada.")
    informes = sum(f["informes"] for f in r7.values())
    salida = {"actualizado": ahora.strftime("%Y-%m-%d %H:%M UTC"), "muestreo": "20 % de las sesiones",
              "umbrales_google": {"lcp_s": 2.5, "cls": 0.1, "inp_ms": 200}, "min_informes_por_grupo": MIN_INFORMES,
              "informes_7d": informes, "ultimos_7_dias": r7, "ultimos_30_dias": r30,
              "avisos": estado, "historial": hist,
              "nota": "Mide clientes reales (LCP, CLS, INP), complementa a velocidad_web.py (laboratorio). Percentil 75 estimado por tramos; "
                      "la página se toma al entrar (los cambios dentro de la tienda cuentan para la página de entrada). Anónimo."}
    if not informes:
        salida["mensaje"] = "Todavía no hay informes de velocidad (empiezan al publicarse la nueva web)."
    save_json("velocidad_real.json", salida)
    log(f"{informes} informes en 7 días; grupos que superan: {sum(1 for f in r7.values() if f['estado'] == 'supera')}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main() or 0)
    except Exception as e:
        log(f"fallo (no afecta a la tienda): {type(e).__name__}: {str(e)[:150]}")
        sys.exit(0)
