#!/usr/bin/env python3
"""
DAZMOND — Peso de los datos (diario, solo Python estándar, gratis).

1. Mide el tamaño de data/*.json, del repositorio y de lo que se publica en la web, y de los historiales.
2. Recorta con seguridad los históricos que pasan de su ventana: 30 días (motores diarios y cada hora) u
   8 semanas (motores semanales). Solo toca listas de históricos de los motores de control
   (claves «historico», «history», «historial» con fecha en cada línea). NUNCA toca datos de productos,
   pedidos, pagos, precios, aprobaciones ni la configuración (lista de protegidos más abajo).
   Siempre se conservan al menos las 7 últimas líneas de cada histórico.
3. Avisa por Telegram solo si products.json o el total de datos crecen más de un 25 % en una semana.

Resultado: data/peso_datos.json (medidas de hoy, lo recortado y el histórico de pesos).

Uso:  python3 scripts/peso_datos.py [--seco] [--sin-aviso]
  --seco  mide y dice qué recortaría, sin escribir nada (pruebas)
"""

import glob
import os
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dz_common import DATA, NOW, ROOT, TODAY, load_json, notify, save_json  # noqa: E402
from motores_util import guardar  # noqa: E402

NOMBRE = "peso_datos"
CLAVES_HIST = ("historico", "history", "historial")
CLAVES_FECHA = ("fecha", "date", "t", "dia", "día", "ts")
DIAS_NORMAL, DIAS_SEMANAL = 30, 56  # 30 días u 8 semanas
MINIMO_LINEAS = 7
CRECIMIENTO_MAX = 0.25

# Archivos que no se recortan jamás: productos, pedidos, pagos, precios, aprobaciones, configuración y envíos.
PROTEGIDOS = {
    "products.json", "index.json", "catalog.json", "config.json", "enlaces_pago.json", "aprobaciones.json",
    "store_analytics.json", "mailer_state.json", "campaign.json", "cola_redes.json", "disenos.json", "retirados.json",
    "retirada.json", "historial_precios.json", "precio_referencia.json", "supplier_cache.json", "image_map.json",
    "manual_flags.json", "telegram_state.json", "avisos_enviados.json", "panel_access.json", "cobro_publico.json",
    "plantillas.json", "plantillas_resueltas.json", "shopify_import_state.json", "printify_migration.json",
    "sustituir_proveedor.json", "para_dpf.json", "vigilante.json", "enlaces_rotos.json",
}
# Motores semanales: ventana de 8 semanas.
SEMANALES = {"precios_competencia.json", "reunion.json", "journal.json", "competencia.json"}
# Carpetas que no forman parte de lo que se publica (igual que publicar-web.yml).
NO_PUBLICA = {".git", ".github", "_site", "equipo", "scripts", "__pycache__", "out", "yarvis", "marketplaces"}


def log(m):
    print(f"[peso_datos] {m}", flush=True)


def kb(ruta):
    try:
        return os.path.getsize(ruta) / 1024
    except OSError:
        return 0.0


def tamano_carpeta(base, excluir=()):
    total = 0
    for raiz, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if d not in excluir and not (os.path.basename(raiz) == "data" and d == "suppliers")]
        for f in files:
            if f.endswith(".py"):
                continue
            try:
                total += os.path.getsize(os.path.join(raiz, f))
            except OSError:
                pass
    return total / 1024 / 1024


# ------------------------------------------------------------------ recorte seguro de históricos
def fecha_de(linea):
    if not isinstance(linea, dict):
        return None
    for k in CLAVES_FECHA:
        v = linea.get(k)
        if isinstance(v, str) and len(v) >= 10:
            try:
                return datetime.strptime(v[:10], "%Y-%m-%d")
            except ValueError:
                continue
    return None


def recortar_lista(lista, dias):
    """Devuelve la lista sin las líneas más viejas que la ventana. Si algo no está claro, la deja igual."""
    if not isinstance(lista, list) or len(lista) <= MINIMO_LINEAS:
        return lista
    fechas = [fecha_de(x) for x in lista]
    if sum(1 for f in fechas if f) < 0.8 * len(lista):  # no parece un histórico con fechas: no se toca
        return lista
    limite = NOW.replace(tzinfo=None) - timedelta(days=dias)
    nueva = [x for x, f in zip(lista, fechas) if f is None or f >= limite]
    if len(nueva) < MINIMO_LINEAS:  # conserva siempre las últimas líneas
        nueva = lista[-MINIMO_LINEAS:]
    return nueva


def recorrer(obj, dias, cuenta):
    """Recorta los históricos que encuentre en el árbol (sin entrar en listas que no sean históricos)."""
    if isinstance(obj, dict):
        for k, v in list(obj.items()):
            if k in CLAVES_HIST and isinstance(v, list):
                nueva = recortar_lista(v, dias)
                if len(nueva) != len(v):
                    cuenta.append((k, len(v) - len(nueva)))
                    obj[k] = nueva
            elif isinstance(v, dict):
                recorrer(v, dias, cuenta)
    return obj


def recortar_historiales(seco):
    """Recorre data/*.json (menos protegidos) y recorta sus históricos. Devuelve la lista de lo recortado."""
    hecho = []
    for ruta in sorted(glob.glob(os.path.join(DATA, "*.json"))):
        nombre = os.path.basename(ruta)
        if nombre in PROTEGIDOS:
            continue
        try:
            d = load_json(ruta, None)
        except Exception:
            continue
        dias = DIAS_SEMANAL if nombre in SEMANALES else DIAS_NORMAL
        antes = kb(ruta)
        cuenta = []
        if isinstance(d, dict):
            recorrer(d, dias, cuenta)
        elif isinstance(d, list) and ("history" in nombre or "historial" in nombre):
            nueva = recortar_lista(d, dias)
            if len(nueva) != len(d):
                cuenta.append(("lista", len(d) - len(nueva)))
                d = nueva
        if not cuenta:
            continue
        if not seco:
            save_json(ruta, d)
        hecho.append({"archivo": nombre, "lineas_quitadas": sum(n for _k, n in cuenta), "ventana_dias": dias,
                      "kb_antes": round(antes, 1), "kb_despues": round(kb(ruta) if not seco else antes, 1)})
    return hecho


# ------------------------------------------------------------------ medidas
def medir():
    archivos = sorted(glob.glob(os.path.join(DATA, "*.json")))
    pesos = sorted(((os.path.basename(a), kb(a)) for a in archivos), key=lambda x: -x[1])
    historiales = 0.0
    for nombre, peso in pesos:
        d = load_json(os.path.join(DATA, nombre), None)
        if nombre not in PROTEGIDOS and isinstance(d, dict) and any(k in d for k in CLAVES_HIST):
            historiales += peso
    return {
        "products_kb": round(kb(os.path.join(DATA, "products.json")), 1),
        "data_kb": round(sum(p for _n, p in pesos), 1),
        "historiales_kb": round(historiales, 1),
        "publicado_mb": round(tamano_carpeta(ROOT, NO_PUBLICA), 2),
        "repo_mb": round(tamano_carpeta(ROOT, {".git"}), 2),
        "archivos_data": len(pesos),
    }, [{"archivo": n, "kb": round(p, 1)} for n, p in pesos[:10]]


def hace_una_semana(historico):
    """La medida más reciente con 6 días o más de antigüedad (None si aún no hay)."""
    limite = (NOW - timedelta(days=6)).strftime("%Y-%m-%d")
    previas = [h for h in historico if isinstance(h, dict) and str(h.get("fecha", "")) <= limite and h.get("data_kb")]
    return previas[-1] if previas else None


def main():
    seco = "--seco" in sys.argv
    avisar = "--sin-aviso" not in sys.argv
    recortado = recortar_historiales(seco)
    metricas, mayores = medir()
    historico = (load_json(NOMBRE + ".json", {}).get("historico") or [])
    ref = hace_una_semana(historico)

    crecidas = []
    if ref:
        for clave, texto in (("products_kb", "products.json"), ("data_kb", "los datos en total")):
            antes, ahora = float(ref.get(clave) or 0), float(metricas[clave])
            if antes > 0 and (ahora - antes) / antes > CRECIMIENTO_MAX:
                crecidas.append(f"{texto}: de {antes / 1024:.1f} a {ahora / 1024:.1f} MB (+{(ahora - antes) / antes * 100:.0f} % en una semana)")
    metricas["crecimiento_alerta"] = len(crecidas)
    metricas["lineas_recortadas"] = sum(r["lineas_quitadas"] for r in recortado)
    if not seco:
        guardar(NOMBRE, metricas, {"mayores": mayores, "recortado": recortado, "ventanas": {"normal_dias": DIAS_NORMAL, "semanal_dias": DIAS_SEMANAL}})
    log(f"datos {metricas['data_kb'] / 1024:.1f} MB ({metricas['archivos_data']} archivos) · products.json {metricas['products_kb'] / 1024:.1f} MB · "
        f"publicado {metricas['publicado_mb']} MB · historiales {metricas['historiales_kb'] / 1024:.1f} MB · "
        f"recortadas {metricas['lineas_recortadas']} líneas viejas{' (en seco)' if seco else ''}")
    if crecidas:
        msg = "⚖️ Los datos de DAZMOND crecen deprisa: " + "; ".join(crecidas) + ". Lo vigilo; los históricos viejos ya se recortan solos."
        print("[aviso] " + msg)
        if avisar and not seco:
            notify(msg)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        import traceback
        traceback.print_exc()
        sys.exit(0)
