# -*- coding: utf-8 -*-
"""Motor `aprendizaje`: puntúa cuánto sirve cada motor en sus últimas 30 ejecuciones.

Unidades puntuadas:
  · «motor»    = cada archivo estado/<id>.json que escribe un motor del equipo (historial propio, 30 ejecuciones).
  · «workflow» = cada workflow de GitHub Actions del repo (últimas 30 ejecuciones reales vía API).
Puntuación 0-100 = 45 % fiabilidad + 30 % productividad (¿produce algo nuevo o útil?) + 15 % eficiencia (tiempo/minutos) + 10 % valor (ventas).
Con menos de 5 ejecuciones medidas NO se puntúa («nuevo»): así no se condena a un motor sin datos.
Uso: python aprendizaje/aprendizaje.py
"""
import glob
import json
import math
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comun as C  # noqa: E402

HIST = C.dir_estado() + "/aprendizaje_historial.json"
PROPIOS = {"aprendizaje", "evolucion", "_resumen", "aprendizaje_historial", "evolucion_historial"}


def _parse(t):
    try:
        return datetime.fromisoformat(t.replace("Z", "+00:00"))
    except Exception:  # noqa: BLE001
        return None


def unidades_motor():
    """Actualiza el historial de motores (una entrada por motor y día) y devuelve {id: [entradas]}."""
    hist = (C.leer_json(HIST, {}) or {}).get("motores", {})
    vistos = {}
    for f in sorted(glob.glob(C.ruta(C.dir_estado(), "*.json"))):
        id_ = os.path.basename(f)[:-5]
        if id_ in PROPIOS or id_.startswith("_"):
            continue
        d = C.leer_json("%s/%s.json" % (C.dir_estado(), id_), None)
        if not isinstance(d, dict) or "motor" not in d or not d.get("fecha"):
            continue
        h = hist.setdefault(id_, [])
        previo = h[-1]["h"] if h else None
        hoy_prop = any(os.path.exists(p) and datetime.fromtimestamp(os.path.getmtime(p), timezone.utc).strftime("%Y-%m-%d") == d["fecha"]
                       for p in (C.ruta(C.dir_prop(), id_ + ".md"), C.ruta(C.dir_estado(), id_ + ".md")))
        e = {"f": d["fecha"], "e": d.get("estado") or ("ok" if d.get("ok", True) else "error"), "s": d.get("segundos", d.get("seg", 0)), "a": len(d.get("acciones") or []) + (1 if hoy_prop else 0),
             "h": C.sha(d.get("resumen", "")), "v": 1 if d.get("ventas") else 0, "r": (d.get("resumen") or "")[:140]}
        if h and h[-1]["f"] == e["f"]:
            h[-1] = e
        else:
            h.append(e)
        del h[:-C.VENTANA]
        vistos[id_] = (h, previo)
    C.escribir_json(HIST, {"fecha": C.HOY, "ventana": C.VENTANA, "motores": hist})
    return {k: v for k, v in hist.items() if k in vistos or k in hist}


def puntuar_motor(id_, h):
    n = len(h)
    if n < C.MIN_EJECUCIONES:
        return {"id": id_, "tipo": "motor", "n": n, "nivel": "nuevo", "score": None}
    fiab = sum(1 for e in h if e["e"] in ("ok", "aviso")) / n
    prod_n = 0
    for i, e in enumerate(h):
        nuevo = i == 0 or e["h"] != h[i - 1]["h"]
        if e["a"] > 0 or e["e"] == "aviso" or nuevo:
            prod_n += 1
    prod = prod_n / n
    seg = sum(e.get("s", 0) for e in h) / n
    efic = max(0.0, min(1.0, 1 - (seg - 20) / 100)) if seg > 20 else 1.0
    valor = 1.0 if (h[-1].get("v") and fiab >= 0.8) else (0.5 if fiab >= 0.8 else 0.0)
    return _final(id_, "motor", n, fiab, prod, efic, valor)


def _final(id_, tipo, n, fiab, prod, efic, valor, extra=None):
    if prod is None:
        sc = 100 * (0.60 * fiab + 0.25 * efic + 0.15 * valor)
    else:
        sc = 100 * (0.45 * fiab + 0.30 * prod + 0.15 * efic + 0.10 * valor)
    r = {"id": id_, "tipo": tipo, "n": n, "score": round(sc), "fiab": round(fiab, 2), "prod": None if prod is None else round(prod, 2),
         "efic": round(efic, 2), "valor": valor, "nivel": "alto" if sc >= 75 else ("medio" if sc >= 50 else "bajo")}
    if extra:
        r.update(extra)
    return r


def unidades_flujo():
    out = []
    fl = C.flujos()
    repo = C.repo_slug()
    desde = (C.AHORA - timedelta(days=C.VENTANA)).strftime("%Y-%m-%dT00:00:00Z")
    for f, info in fl.items():
        try:
            r = C.gh("repos/%s/actions/workflows/%s/runs?per_page=%d&status=completed" % (repo, f, C.VENTANA))
        except Exception as e:  # noqa: BLE001
            out.append({"id": f, "tipo": "workflow", "n": 0, "nivel": "sin datos", "score": None, "nota": str(e)[:60]})
            continue
        if r is None:
            return None
        runs = [x for x in r.get("workflow_runs", []) if x.get("conclusion") in ("success", "failure", "timed_out")]
        n = len(runs)
        if n < C.MIN_EJECUCIONES:
            out.append({"id": f, "tipo": "workflow", "n": n, "nivel": "nuevo", "score": None, "nombre": info["nombre"]})
            continue
        fiab = sum(1 for x in runs if x["conclusion"] == "success") / n
        mins = []
        for x in runs:
            a, b = _parse(x.get("run_started_at") or x.get("created_at") or ""), _parse(x.get("updated_at") or "")
            if a and b:
                mins.append(max(0.0, (b - a).total_seconds() / 60))
        media = sum(mins) / len(mins) if mins else 1.0
        efic = 1.0 if media <= 3 else max(0.0, 1 - (media - 3) / 17)
        prod = None
        if info["rutas"]:
            dias = set()
            for p in info["rutas"]:
                try:
                    cs = C.gh("repos/%s/commits?path=%s&since=%s&per_page=100" % (repo, p, desde)) or []
                    dias |= {c["commit"]["author"]["date"][:10] for c in cs if isinstance(c, dict)}
                except Exception:  # noqa: BLE001
                    pass
            dias_run = {(x.get("created_at") or "")[:10] for x in runs}
            prod = min(1.0, len(dias) / max(1, len(dias_run)))
        ven = C.ventas_por_nombre(f + " " + info["nombre"])
        valor = 1.0 if (ven and fiab >= 0.8) else (0.5 if fiab >= 0.8 else 0.0)
        out.append(_final(f, "workflow", n, fiab, prod, efic, valor, {"nombre": info["nombre"], "minutos_medios": round(media, 1)}))
    return out


def main():
    unidades = []
    hist = unidades_motor()
    for id_, h in sorted(hist.items()):
        unidades.append(puntuar_motor(id_, h))
    fl = unidades_flujo()
    fuente_flujos = "API de GitHub Actions" if fl is not None else "sin GITHUB_TOKEN (solo motores)"
    unidades += fl or []
    evaluadas = [u for u in unidades if u.get("score") is not None]
    bottom = []
    for tipo in ("motor", "workflow"):
        grupo = sorted([u for u in evaluadas if u["tipo"] == tipo], key=lambda u: (u["score"], u.get("prod") or 0))
        k = math.ceil(len(grupo) * 0.10)
        bottom += grupo[:k]
    nuevos = [u["id"] for u in unidades if u.get("score") is None]
    media = round(sum(u["score"] for u in evaluadas) / len(evaluadas)) if evaluadas else None
    resumen = ("%d unidades vigiladas (%d motores + %d workflows) · %d puntuadas · %d nuevas sin datos suficientes · puntuación media %s · 10 %% peor: %s" % (
        len(unidades), sum(1 for u in unidades if u["tipo"] == "motor"), sum(1 for u in unidades if u["tipo"] == "workflow"), len(evaluadas), len(nuevos),
        media if media is not None else "—", ", ".join(u["id"] for u in bottom[:6]) or "aún ninguna (hacen falta %d ejecuciones por motor)" % C.MIN_EJECUCIONES))
    datos = {"motor": "aprendizaje", "fecha": C.HOY, "firma": C.firma(), "ventana_ejecuciones": C.VENTANA, "minimo_para_puntuar": C.MIN_EJECUCIONES,
             "fuente_workflows": fuente_flujos, "resumen": resumen, "estado": "ok", "unidades": len(unidades), "evaluadas": len(evaluadas),
             "nuevas": nuevos, "media": media, "bottom10": bottom,
             "ranking": sorted(evaluadas, key=lambda u: u["score"], reverse=True)[:60]}
    C.escribir_json(C.dir_estado() + "/aprendizaje.json", datos)
    print("[aprendizaje]", resumen)
    return datos


if __name__ == "__main__":
    main()
