#!/usr/bin/env python3
"""
DAZMOND — Versiones de las acciones de GitHub (semanal): solo informa, nunca cambia nada.

Lee .github/workflows/*.yml, saca cada «uses: dueño/acción@versión» (actions/checkout, setup-python,
deploy-pages…), pregunta a GitHub cuál es la última versión publicada (API de releases; con GITHUB_TOKEN
si existe, y si no, sin clave) y deja el informe en data/acciones_versiones.json con histórico de 30 días.

NO modifica los workflows: es infraestructura y un salto de versión puede romper la publicación.
Telegram: UN aviso a la semana y solo si alguna acción lleva MÁS DE UNA versión mayor de retraso
(por ejemplo usa v3 y ya existe v5). Un solo salto (v4 → v5) se anota en el informe, sin avisar.
Semanal: el día se comprueba aquí dentro (jueves por defecto). Uso:
  python3 scripts/acciones_versiones.py             # solo actúa el día configurado
  python3 scripts/acciones_versiones.py --forzar    # mira hoy
  python3 scripts/acciones_versiones.py --simulado  # sin red (pruebas)
"""

import glob
import os
import re
import sys
import traceback
import urllib.error
import urllib.request
import json

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import NOW, ROOT, env, load_json, notify  # noqa: E402
from motores_util import guardar  # noqa: E402

DIA_SEMANA = 3  # jueves
USES = re.compile(r"^\s*-?\s*uses:\s*['\"]?([A-Za-z0-9_.-]+/[A-Za-z0-9_.\-/]+)@([^\s'\"#]+)", re.M)
SIMULADO = False


def log(m):
    print(f"[acciones] {m}", flush=True)


def usadas():
    """{ 'actions/checkout': {'versiones': {'v4','v5'}, 'archivos': {...}} } de todos los workflows."""
    out = {}
    for f in sorted(glob.glob(os.path.join(ROOT, ".github", "workflows", "*.yml")) +
                    glob.glob(os.path.join(ROOT, ".github", "workflows", "*.yaml"))):
        with open(f, encoding="utf-8") as fh:
            txt = fh.read()
        for m in USES.finditer(txt):
            nombre, ref = m.group(1), m.group(2)
            if nombre.startswith("./"):
                continue
            repo = "/".join(nombre.split("/")[:2])  # actions/foo/sub → actions/foo
            d = out.setdefault(repo, {"versiones": set(), "archivos": set()})
            d["versiones"].add(ref)
            d["archivos"].add(os.path.basename(f))
    return out


def mayor(ref):
    """Número mayor de una versión («v4», «v4.1.2», «4.0»); None si es una rama o un código (SHA)."""
    m = re.match(r"^v?(\d+)(?:\.\d+)*$", ref or "")
    return int(m.group(1)) if m else None


def _api(ruta):
    hdr = {"User-Agent": "DAZMOND-store/1.0", "Accept": "application/vnd.github+json"}
    if env("GITHUB_TOKEN"):
        hdr["Authorization"] = f"Bearer {env('GITHUB_TOKEN')}"
    with urllib.request.urlopen(urllib.request.Request("https://api.github.com" + ruta, headers=hdr), timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def ultima(repo):
    """Etiqueta de la última versión publicada (release; si no hay, la etiqueta numérica más alta). None si no se sabe."""
    if SIMULADO:
        return {"actions/checkout": "v6.0.1", "actions/setup-python": "v6.1.0"}.get(repo, "v5.0.0")
    try:
        return _api(f"/repos/{repo}/releases/latest").get("tag_name")
    except urllib.error.HTTPError as e:
        if e.code != 404:
            return None
    except Exception:
        return None
    try:  # sin releases: se mira la etiqueta con el número más alto
        tags = [t["name"] for t in _api(f"/repos/{repo}/tags?per_page=100")]
        nums = sorted((mayor(t), t) for t in tags if mayor(t) is not None)
        return nums[-1][1] if nums else None
    except Exception:
        return None


def main(argv=()):
    global SIMULADO
    SIMULADO = "--simulado" in argv
    dia = int((load_json("config.json", {}).get("acciones_versiones", {}) or {}).get("dia_semana", DIA_SEMANA))
    if "--forzar" not in argv and not SIMULADO and NOW.weekday() != dia:
        log("hoy no toca (se mira una vez por semana)")
        return 0
    filas, muy_atrasadas, atrasadas, sin_dato, fijadas = [], [], [], 0, 0
    for repo, d in sorted(usadas().items()):
        tag = ultima(repo)
        lm = mayor(tag)
        peor = None
        for v in sorted(d["versiones"]):
            um = mayor(v)
            if um is None:
                fijadas += 1
            elif lm is not None:
                peor = max(peor or 0, lm - um)
        fila = {"accion": repo, "usa": sorted(d["versiones"]), "ultima": tag, "retraso_mayores": peor,
                "archivos": sorted(d["archivos"])}
        filas.append(fila)
        if tag is None or lm is None:
            sin_dato += 1
        elif peor and peor > 1:
            muy_atrasadas.append(fila)
        elif peor == 1:
            atrasadas.append(fila)
    metricas = {"acciones": len(filas), "al_dia": len(filas) - len(atrasadas) - len(muy_atrasadas) - sin_dato,
                "una_version_atras": len(atrasadas), "mas_de_una_version_atras": len(muy_atrasadas),
                "sin_dato": sin_dato, "fijadas_por_codigo": fijadas}
    guardar("acciones_versiones", metricas, {"acciones": filas,
                                              "nota": "Solo informa: los workflows no se cambian solos."})
    log(f"{len(filas)} acciones · {len(atrasadas)} a una versión mayor · {len(muy_atrasadas)} a más de una · {sin_dato} sin dato")
    if len(filas) and sin_dato == len(filas):
        log("GitHub no ha dado ninguna versión (¿sin red?): no aviso")
    elif muy_atrasadas:
        lista = "\n".join(f"• {f['accion']}: usa {', '.join(f['usa'])} y ya existe {f['ultima']}" for f in muy_atrasadas[:8])
        notify("🔧 Acciones de GitHub con más de una versión mayor de retraso (no las toco: es infraestructura, "
               "se actualizan con cuidado):\n" + lista)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception:
        traceback.print_exc()
        notify("🔧 Versiones de acciones: el motor ha fallado esta vez; no afecta a la tienda. Lo reintento la semana que viene.")
        sys.exit(0)
