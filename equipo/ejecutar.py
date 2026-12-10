#!/usr/bin/env python3
"""Ejecutor del equipo de motores: corre TODOS los motores del equipo en una sola vuelta diaria (en paralelo),
guarda equipo/estado/<motor>.json|md, escribe INFORME_AL_DIRECTOR.md y MOTORES.md.
Uso: python equipo/ejecutar.py [id_motor ...]   (sin argumentos: todos los que tocan hoy)"""
import ast
import concurrent.futures as cf
import glob
import hashlib
import importlib
import json
import os
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nucleo as n  # noqa: E402

for mod in ("m_escaparate", "m_ventas", "m_guardia", "m_x1", "m_x2", "m_x3"):
    importlib.import_module(mod)

PLAZO = 240  # segundos para toda la vuelta (presupuesto del repo: < 20 min al día; los motores pesados rotan por día de la semana)
HILOS = 12


def toca_hoy(meta, forzar):
    if forzar or meta["frecuencia"] == "diario":
        return True
    est = n.leer(f"equipo/estado/{meta['id']}.json", {})
    ultimo = est.get("fecha")
    if not ultimo or not est.get("ok", True):
        return True  # nunca corrió o falló la última vez: se reintenta hoy
    return int(hashlib.md5(meta["id"].encode()).hexdigest(), 16) % 7 == n.DIA_SEMANA


def correr(meta, f):
    t0 = time.time()
    try:
        res = f() or n.r("sin resultado")
        ok = True
    except Exception as e:  # un motor que falla no frena a los demás
        res = n.r(f"ERROR: {type(e).__name__}: {str(e)[:160]}", acciones=[f"Revisar el motor {meta['id']}: {type(e).__name__}"], md="```\n" + traceback.format_exc()[-900:] + "\n```")
        ok = False
    res["ok"], res["seg"] = ok, round(time.time() - t0, 1)
    return meta, res


def guardar(meta, res):
    m = n.marca()
    cuerpo = f"# {meta['nombre']}\n\n**{res['resumen']}**\n\n"
    if res["acciones"]:
        cuerpo += "## Acciones\n" + "\n".join(f"- {a}" for a in res["acciones"][:25]) + "\n\n"
    if res.get("md"):
        cuerpo += res["md"].strip() + "\n\n"
    cuerpo += n.firma(meta["grupo"]) + "\n"
    n.escribir(f"equipo/estado/{meta['id']}.md", cuerpo)
    datos = json.dumps(res["datos"], ensure_ascii=False)
    if len(datos) > 60000:
        res["datos"] = {"recortado": True}
    n.escribir(f"equipo/estado/{meta['id']}.json", {
        "motor": meta["id"], "grupo": meta["grupo"], "nombre": meta["nombre"], "fecha": n.HOY, "ok": res["ok"], "seg": res["seg"],
        "ventas": meta["ventas"], "resumen": res["resumen"], "acciones": res["acciones"][:25], "necesita_dueno": res["dueno"],
        "datos": res["datos"], "firma": n.firma(meta["grupo"])})


def existentes():
    """Motores que ya tenía la web (scripts/*.py reales), con su estado según equipo/marca.json."""
    m = n.marca()
    ex = m.get("existentes") or {}
    out = []
    for f in sorted(glob.glob(n.ruta("scripts", "*.py"))):
        b = os.path.basename(f)
        if b in (m.get("no_cuentan") or {}):
            continue
        try:
            doc = (ast.get_docstring(ast.parse(open(f, encoding="utf-8").read())) or "").strip().replace("\n", " ")
        except Exception:
            doc = ""
        out.append((b, ex.get(b, "activo"), doc[:150]))
    return out


def motores_md(resultados):
    m = n.marca()
    ex = existentes()
    nuevos = [(meta, res) for meta, res in resultados]
    activos_ex = [e for e in ex if e[1] == "activo"]
    total = len(activos_ex) + len(nuevos)
    L = [f"# Motores de {m['nombre']} — equipo «{m['equipo']}» (BELLATRIX/BETELGEUSE → {m['direccion']})".replace("BELLATRIX/BETELGEUSE", m["jefe"]), "",
         f"Actualizado {n.HOY}. **{total} motores reales**: {len(activos_ex)} que ya tenía la web + {len(nuevos)} nuevos del equipo. "
         f"De los nuevos, {sum(1 for x, _ in nuevos if x['ventas'])} empujan ventas o captación de clientes.", "",
         "Un motor es una función real con un resultado medible (un archivo de `data/` o `equipo/estado/`). Nada de pruebas vacías.", "",
         "## Motores nuevos del equipo (equipo/m_*.py → equipo/estado/<id>.md)", "",
         "| # | Motor | Qué hace | Puesto | Fuente | Frecuencia | Ventas | Estado hoy |", "|---|---|---|---|---|---|---|---|"]
    for i, (meta, res) in enumerate(sorted(nuevos, key=lambda x: (x[0]["grupo"], x[0]["id"])), len(activos_ex) + 1):
        puesto = (m.get("grupos") or {}).get(meta["grupo"], {}).get("puesto", meta["grupo"])
        L.append(f"| {i} | `{meta['id']}` | {meta['hace']} | {puesto} | {meta['fuente']} | {meta['frecuencia']} | {'sí' if meta['ventas'] else '—'} | {'OK' if res.get('ok', True) else 'ERROR'} |")
    L += ["", "## Motores que ya tenía la web (scripts/)", "", "| # | Motor | Qué hace | Estado |", "|---|---|---|---|"]
    for i, (b, est, doc) in enumerate(ex, 1):
        L.append(f"| {i} | `{b}` | {doc} | {est} |")
    L += ["", f"Los motores «apagado», «heredado» o «parado» no cuentan para los {total}.", "", n.firma("direccion")]
    return "\n".join(L) + "\n", total


def informe(resultados, seg):
    m = n.marca()
    ok = [x for x in resultados if x[1].get("ok")]
    mal = [x for x in resultados if not x[1].get("ok")]
    ventas = [x for x in ok if x[0]["ventas"]]
    ex_act = [e for e in existentes() if e[1] == "activo"]
    total = len(ex_act) + len(resultados)
    L = [f"# INFORME AL DIRECTOR — {m['nombre']} ({n.HOY})", "",
         f"Para: **{m['jefe']}** (dirección de la web) → **{m['direccion']}** (Dirección de Ecommerce, Marca y Monetización). De: equipo «{m['equipo']}».", "",
         f"**Motores reales: {total}** ({len(ex_act)} que ya tenía la web + {len(resultados)} del equipo, de los cuales {sum(1 for x, _ in resultados if x['ventas'])} empujan ventas o captación). Ola 150: ver MOTORES.md.", "",
         "## 1. Ventas y captación de clientes (lo primero)", ""]
    for meta, res in sorted(ventas, key=lambda x: x[0]["id"]):
        L.append(f"- **{meta['nombre']}**: {res['resumen']}")
    L += ["", "## 2. Las 5 acciones de hoy para el director", ""]
    acc = []
    for meta, res in sorted(ok, key=lambda x: (not x[0]["ventas"], x[0]["id"])):
        for a in res["acciones"][:2]:
            acc.append(f"{a} _(motor {meta['id']})_")
    for i, a in enumerate(acc[:5], 1):
        L.append(f"{i}. {a}")
    if not acc:
        L.append("Sin acciones pendientes.")
    dueno = [(meta["id"], d) for meta, res in ok for d in res["dueno"]]
    L += ["", "## 3. Lo que necesita al dueño", ""]
    L += [f"- {d} _(motor {i})_" for i, d in dueno[:12]] or ["Nada hoy."]
    L += ["", "## 4. Salud del equipo", "",
          f"- {len(ok)} motores OK, {len(mal)} con error, {len(resultados)} ejecutados hoy en {seg:.0f} s (el resto descansa por rotación semanal).",
          ] + [f"- ERROR en `{x[0]['id']}`: {x[1]['resumen']}" for x in mal] + [
          "", "## 5. Aplicado en la web hoy / propuestas", "",
          "- Aplicado en vivo (pasa antes por los filtros de calidad; solo archivos propios del equipo o ya verificados): títulos y descripciones SEO de las fichas, textos alternativos, llms.txt y llms-full.txt, página 404, páginas /find/ (búsquedas de compra), /faq/, /new-arrivals/, sitemap-equipo.xml y feeds/novedades.xml.",
          "- Solo propuesta (nunca se aplica solo): precios, packs con descuento, cupones, correos a clientes, publicaciones en redes (van por el aviso de Telegram con «🚫 No publicar»).",
          "", n.firma("direccion")]
    return "\n".join(L) + "\n"


def main():
    forzar = [a for a in sys.argv[1:] if not a.startswith("-")]
    activos = set((n.marca().get("motores") or []))
    t0 = time.time()
    trabajo = [(mt, f) for mt, f in n.REGISTRO if mt["id"] in activos and (not forzar or mt["id"] in forzar) and toca_hoy(mt, bool(forzar))]
    print(f"[equipo] {len(trabajo)} motores hoy de {len(activos)} activos")
    resultados = []
    with cf.ThreadPoolExecutor(HILOS) as ex:
        futs = [ex.submit(correr, mt, f) for mt, f in trabajo]
        try:
            for fu in cf.as_completed(futs, timeout=PLAZO):
                mt, res = fu.result()
                guardar(mt, res)
                resultados.append((mt, res))
                print(f"  {'OK ' if res['ok'] else 'ERR'} {mt['id']:<28} {res['seg']:>5}s  {res['resumen'][:90]}")
        except cf.TimeoutError:
            print("[equipo] plazo agotado: los motores lentos siguen mañana")
    # los motores que hoy descansan conservan su último resultado para el informe
    hechos = {mt["id"] for mt, _ in resultados}
    for mt, _f in n.REGISTRO:
        if mt["id"] in activos and mt["id"] not in hechos:
            e = n.leer(f"equipo/estado/{mt['id']}.json")
            if e:
                resultados.append((mt, {"ok": e.get("ok", True), "resumen": e.get("resumen", ""), "acciones": e.get("acciones", []), "dueno": e.get("necesita_dueno", []), "seg": 0}))
    seg = time.time() - t0
    n.escribir("INFORME_AL_DIRECTOR.md", informe(resultados, seg))
    md, total = motores_md(resultados)
    n.escribir("MOTORES.md", md)
    n.escribir("equipo/estado/_resumen.json", {"fecha": n.HOY, "motores_nuevos": len(resultados), "total_reales": total, "segundos": round(seg, 1),
                                              "errores": [mt["id"] for mt, r in resultados if not r.get("ok")]})
    print(f"[equipo] listo en {seg:.0f}s: {len(resultados)} motores nuevos, {total} reales en total")


if __name__ == "__main__":
    main()
