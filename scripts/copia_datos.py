#!/usr/bin/env python3
"""
DAZMOND — Copia de seguridad semanal de los datos críticos (rama «copias» del mismo repositorio).

Cada semana guarda UN archivo comprimido con fecha (copias/copia-AAAA-MM-DD.tar.gz) con
data/products.json, data/config.json y todos los data/*.json de estado, y lo sube a la rama «copias».
Así, si algo estropea el catálogo, se puede volver atrás a una copia buena.

Seguridad (lo importante):
  · NUNCA toca main: trabaja en una carpeta temporal aparte (git worktree) y solo hace push a «copias»;
    antes de cada paso comprueba que la rama de esa carpeta es «copias».
  · Crea la rama «copias» (sin historia común con main) si no existe.
  · Se queda con como mucho 8 copias: borra las más viejas DE ESA RAMA (nada de main ni de data/).
  · No usa --force: el push es normal; si otro lo rechaza, reintenta tras actualizar.
  · No guarda secretos: solo lee data/*.json (los secretos viven en GitHub, no en el repositorio).
  · Si el número de productos baja más de un 30 % respecto a la copia anterior, te avisa (la copia anterior sigue ahí).
Semanal: el día se comprueba aquí dentro (domingo por defecto). Uso:
  python3 scripts/copia_datos.py             # solo actúa el día configurado
  python3 scripts/copia_datos.py --forzar    # copia hoy
  python3 scripts/copia_datos.py --sin-subir # prepara la copia pero no hace push (pruebas)
Cómo volver atrás (también en el LEEME de la rama): git fetch origin copias, git checkout origin/copias -- copias/copia-FECHA.tar.gz,
tar xzf ese archivo, y copiar el archivo que haga falta a data/.
"""

import glob
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import DATA, NOW, ROOT, TODAY, load_json, notify  # noqa: E402
from motores_util import guardar  # noqa: E402

RAMA = "copias"
MAX_COPIAS = 8
DIA_SEMANA = 6  # domingo
EXCLUIR = {"avisos_enviados.json"}  # ruido: no aporta nada a una restauración
CAIDA_AVISO = 0.30
LEEME = """COPIAS DE SEGURIDAD DE DAZMOND (rama «copias»; main no se toca)

Cada domingo se guarda aquí un archivo copias/copia-AAAA-MM-DD.tar.gz con data/products.json, data/config.json
y los demás data/*.json de estado. Se conservan las 8 últimas.

Para volver atrás (hazlo con calma o pídeselo a Claude):
  git fetch origin copias
  git checkout origin/copias -- copias/copia-AAAA-MM-DD.tar.gz
  tar xzf copias/copia-AAAA-MM-DD.tar.gz -C /tmp/restaurar
  (copia a data/ solo el archivo que haga falta, por ejemplo products.json, y súbelo a main)
"""


def log(m):
    print(f"[copia] {m}", flush=True)


def git(args, cwd=None, check=True):
    r = subprocess.run(["git"] + args, cwd=cwd or ROOT, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args[:2])}: {(r.stderr or r.stdout).strip()[:200]}")
    return r


def archivos_criticos():
    """Rutas de los datos que entran en la copia: data/*.json (products.json y config.json incluidos)."""
    out = [f for f in sorted(glob.glob(os.path.join(DATA, "*.json"))) if os.path.basename(f) not in EXCLUIR]
    return out


def crear_tar(destino, archivos):
    """Escribe el .tar.gz. Devuelve (bytes_sin_comprimir, ilegibles, productos). Un JSON roto entra igual, marcado."""
    crudo, ilegibles, productos = 0, [], None
    with tarfile.open(destino, "w:gz", compresslevel=9) as tar:
        for f in archivos:
            nombre = os.path.basename(f)
            crudo += os.path.getsize(f)
            try:
                with open(f, encoding="utf-8") as fh:
                    obj = json.load(fh)
                if nombre == "products.json":
                    productos = len(obj.get("products", [])) if isinstance(obj, dict) else None
            except Exception:
                ilegibles.append(nombre)
            info = tar.gettarinfo(f, arcname=f"data/{nombre}")
            info.mtime, info.uid, info.gid, info.uname, info.gname = 0, 0, 0, "", ""
            with open(f, "rb") as fh:
                tar.addfile(info, fh)
    return crudo, ilegibles, productos


def productos_de(ruta_tar):
    """Número de productos de una copia ya hecha (para comparar con la nueva); None si no se puede leer."""
    try:
        with tarfile.open(ruta_tar) as tar:
            m = tar.extractfile("data/products.json")
            return len(json.load(io.TextIOWrapper(m, encoding="utf-8")).get("products", []))
    except Exception:
        return None


def subir(tar_local, nombre_tar):
    """Añade la copia a la rama «copias» desde una carpeta temporal y la sube. Devuelve (copias_en_rama, productos_previos)."""
    tmp = tempfile.mkdtemp(prefix="dz-copias-")
    wt = os.path.join(tmp, "wt")
    try:
        existe = git(["fetch", "-q", "origin", f"{RAMA}:refs/remotes/origin/{RAMA}"], check=False).returncode == 0
        git(["worktree", "add", "-q", "--detach", wt, f"origin/{RAMA}" if existe else "HEAD"])
        if existe:
            git(["checkout", "-q", "-B", RAMA], cwd=wt)
        else:
            git(["checkout", "-q", "--orphan", RAMA], cwd=wt)
            git(["rm", "-rq", "--cached", "."], cwd=wt, check=False)
            for x in os.listdir(wt):  # carpeta temporal vacía (el contenido de main solo estaba en este worktree)
                if x != ".git":
                    p = os.path.join(wt, x)
                    shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
        rama = git(["symbolic-ref", "--short", "HEAD"], cwd=wt).stdout.strip()
        if rama != RAMA:  # cinturón de seguridad: jamás se escribe fuera de «copias»
            raise RuntimeError(f"la carpeta temporal está en «{rama}», no en «{RAMA}»: me paro")
        os.makedirs(os.path.join(wt, "copias"), exist_ok=True)
        previas = sorted(glob.glob(os.path.join(wt, "copias", "copia-*.tar.gz")))
        previos = productos_de(previas[-1]) if previas else None
        shutil.copy2(tar_local, os.path.join(wt, "copias", nombre_tar))
        todas = sorted(glob.glob(os.path.join(wt, "copias", "copia-*.tar.gz")))
        for vieja in todas[:-MAX_COPIAS]:  # las más viejas, solo de esta rama
            os.remove(vieja)
        with open(os.path.join(wt, "LEEME.txt"), "w", encoding="utf-8") as f:
            f.write(LEEME)
        git(["add", "-A"], cwd=wt)
        if git(["diff", "--cached", "--quiet"], cwd=wt, check=False).returncode == 0:
            return len(todas), previos
        cfg = ["-c", "user.name=dazmond-bot", "-c", "user.email=dazmond-bot@users.noreply.github.com"]
        git(cfg + ["commit", "-q", "-m", f"Copia de seguridad semanal {TODAY}"], cwd=wt)
        for i in range(3):
            if git(["push", "-q", "origin", f"HEAD:refs/heads/{RAMA}"], cwd=wt, check=False).returncode == 0:
                break
            if i == 2:
                raise RuntimeError("no pude subir la copia a la rama «copias»")
            git(["fetch", "-q", "origin", RAMA], cwd=wt, check=False)
            git(cfg + ["rebase", "-q", f"origin/{RAMA}"], cwd=wt, check=False)
            time.sleep(3 * (i + 1))
        return min(len(todas), MAX_COPIAS), previos
    finally:
        git(["worktree", "remove", "--force", wt], check=False)
        git(["worktree", "prune"], check=False)
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv=()):
    dia = int((load_json("config.json", {}).get("copia_datos", {}) or {}).get("dia_semana", DIA_SEMANA))
    if "--forzar" not in argv and "--sin-subir" not in argv and NOW.weekday() != dia:
        log("hoy no toca (copia una vez por semana)")
        return 0
    nombre = f"copia-{TODAY}.tar.gz"
    tmp = tempfile.mkdtemp(prefix="dz-tar-")
    try:
        tar_local = os.path.join(tmp, nombre)
        crudo, ilegibles, productos = crear_tar(tar_local, archivos_criticos())
        kb = round(os.path.getsize(tar_local) / 1024)
        metricas = {"archivos": len(archivos_criticos()), "kb_sin_comprimir": round(crudo / 1024), "kb_copia": kb,
                    "productos": productos, "json_ilegibles": len(ilegibles), "subida": False, "copias_en_rama": 0}
        detalle = {"nombre": nombre, "ilegibles": ilegibles}
        if "--sin-subir" in argv:
            guardar("copia_datos", metricas, detalle)
            log(f"copia preparada ({kb} KB, {productos} productos); sin subir")
            return 0
        if kb > 60_000:
            raise RuntimeError(f"la copia pesa {kb} KB: demasiado para la rama; no la subo")
        n, previos = subir(tar_local, nombre)
        metricas.update({"subida": True, "copias_en_rama": n})
        guardar("copia_datos", metricas, detalle)
        log(f"copia {nombre} subida a «{RAMA}» ({kb} KB, {productos} productos, {n} copias en la rama)")
        if previos and productos is not None and productos < previos * (1 - CAIDA_AVISO):
            notify(f"💾 Copia de seguridad: el catálogo tiene {productos} piezas y la copia anterior tenía {previos}. "
                   "La copia anterior sigue guardada en la rama «copias», por si hace falta volver atrás.")
        elif previos is None:
            notify(f"💾 Copia de seguridad semanal activada: guardo cada domingo los datos de la tienda en la rama «copias» "
                   f"(las 8 últimas). Primera copia: {productos} piezas.")
        if ilegibles:
            notify("💾 Copia de seguridad: " + str(len(ilegibles)) + " archivos de datos no se podían leer bien "
                   "(entran igual en la copia, marcados). Lo reviso.")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception as e:
        traceback.print_exc()
        notify("💾 Copia de seguridad: esta semana no se ha podido guardar (" + str(e)[:100] + "). La tienda sigue igual; "
               "lo reintento la semana que viene.")
        sys.exit(0)
