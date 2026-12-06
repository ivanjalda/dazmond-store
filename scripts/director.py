#!/usr/bin/env python3
"""
DIRECTOR DE DAZMOND® (v1) — el jefe de los motores de DAZMOND, conectado con YARVIS.

Qué hace (solo Python estándar, gratis):
1. Lee el estado real de la tienda y de sus motores (datos de la tienda y últimas ejecuciones de GitHub).
2. Escribe yarvis/estado.json (para YARVIS) y yarvis/motores.json (mapa de motores con su función).
3. Detecta problemas y avisa por Telegram SOLO cuando aparece uno nuevo o se resuelve.
4. Lee yarvis/ordenes.json (órdenes de YARVIS o del dueño) y ejecuta solo las órdenes SEGURAS
   de la lista blanca; el resto queda como «requiere autorización» y se avisa al dueño.

Reglas fijas:
- Solo DAZMOND. No lee ni toca otros negocios.
- No crea, cambia, publica ni borra productos, diseños, precios, pagos ni configuraciones.
- Solo escribe en yarvis/estado.json, yarvis/motores.json, yarvis/resultados.json y data/director/.
- No publica cifras de ventas ni de Stripe (el repositorio es público).
"""

import json
import os
import sys
import urllib.request
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from dz_common import ROOT, load_json, save_json, notify  # noqa: E402
except Exception:  # pruebas fuera de la tienda
    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def load_json(name, default):
        try:
            with open(os.path.join(ROOT, "data", name), encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return default

    def save_json(name, obj):
        p = os.path.join(ROOT, "data", name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=1)

    def notify(text):
        print("[telegram]", text)

NOW = datetime.now(timezone.utc)
VERSION = 2
NEGOCIO = "DAZMOND"
YARVIS_DIR = os.path.join(ROOT, "yarvis")
REPO = os.environ.get("GITHUB_REPOSITORY", "ivanjalda/dazmond-store")
WORKFLOWS = ["tienda-cada-hora.yml", "medico-y-mejora.yml", "motor-diario.yml", "publicar-web.yml"]

# Órdenes que el director puede ejecutar solo (no cambian nada de la tienda).
ORDENES_SEGURAS = {"informe", "auditoria", "mapa_motores"}

# ------------------------------------------------------------------ mapa de motores
# departamento, función, cuándo se ejecuta, qué lee, qué escribe, permisos y estado de diseño.
MOTORES = [
    # id, nombre, departamento, objetivo, programación, paso en el flujo, salidas, permisos
    ("telegram_inbox", "Buzón de Telegram", "Dirección y comunicación", "Recibe diseños, productos y órdenes del dueño por Telegram", "cada hora", "1. Leer lo que me mandaste", "disenos/, data/suppliers/telegram.csv", "escribe diseños nuevos"),
    ("asistente", "Asistente de Telegram", "Dirección y comunicación", "Voz de los motores: entiende al dueño y responde", "cada hora", "", "mensajes", "solo mensajes"),
    ("aprobaciones", "Aprobaciones del dueño", "Dirección y comunicación", "Productos: nada sale a la venta sin Sí (o 24 h sin respuesta). Redes: botón 🚫 No publicar", "cada hora", "", "data/aprobaciones.json", "decide publicaciones"),
    ("reunion", "Reunión semanal de dirección", "Dirección y comunicación", "Análisis semanal con IA y acciones seguras", "semanal", "", "data/reuniones/", "acciones seguras"),
    ("informe_diario", "Informe diario", "Dirección y comunicación", "Resumen diario por Telegram", "diario", "", "Telegram", "solo lectura"),
    ("daily_report", "Informe del motor diario", "Dirección y comunicación", "Resumen del motor diario", "diario", "2. Informe diario por Telegram", "Telegram", "solo lectura"),
    ("design_studio", "Estudio de diseño", "Creatividad y diseño", "Genera diseños propios; ahora solo bocetos", "cada hora (3 al día)", "1d.", "data/bocetos/estudio/", "solo bocetos (pausada la publicación)"),
    ("coleccion_diaria", "Colección diaria", "Creatividad y diseño", "Estampados genéricos diarios", "diario", "1f.", "disenos/", "PAUSADO por orden del dueño"),
    ("design_factory", "Fábrica de diseños", "Fábrica y catálogo", "Convierte diseños en productos de Printify", "cada hora", "2. Convertir diseños", "Printify, data/disenos.json", "crea productos en Printify"),
    ("fabrica_printful", "Fábrica de Printful", "Fábrica y catálogo", "Camisetas y sudaderas con logo en Printful", "diario", "1f.", "Printful", "PAUSADO por orden del dueño"),
    ("autonomous_store_engine", "Motor de la tienda", "Fábrica y catálogo", "Catálogo, precios, campañas, cupones y orden", "cada hora y diario", "3. Motor de la tienda", "data/products.json", "cambia catálogo y precios"),
    ("calidad", "Control de calidad", "Fábrica y catálogo", "Revisa cada producto nuevo antes de venderlo", "cada hora", "3-bis.", "data/calidad.json", "oculta o aprueba"),
    ("ai_vision", "Visión con IA", "Fábrica y catálogo", "Lee fotos: tipo, color, género, tallas", "con calidad", "", "data/products.json", "completa fichas"),
    ("secciones", "Secciones hombre/mujer", "Fábrica y catálogo", "Cada producto en su sección", "con calidad", "", "data/products.json", "mueve secciones"),
    ("curador", "Curador", "Tienda y web", "Orden de la portada y escaparate", "cada hora", "", "data/curador.json", "orden del escaparate"),
    ("vigilante", "Vigilante", "Tienda y web", "Revisa y corrige errores de la web", "cada hora", "3a.", "data/", "arreglos reversibles"),
    ("doctor", "Médico", "Tienda y web", "Mantenimiento: detecta y arregla fallos", "cada hora", "médico", "data/medico.json", "arreglos reversibles"),
    ("mejora_diaria", "Mejora diaria", "Tienda y web", "Una mejora al día", "diario", "médico", "web", "cambios pequeños"),
    ("mejora_web", "Mejora de la web", "Tienda y web", "Mejoras de diseño y textos de la web", "diario", "médico", "web", "cambios pequeños"),
    ("feeds_and_pages", "Escaparates y catálogos", "Canales externos", "Páginas de producto y catálogos para Google, Bing, Pinterest, Meta y TikTok", "cada hora y diario", "3b.", "p/, feeds/, sitemap.xml", "regenera páginas"),
    ("order_router", "Pedidos automáticos", "Pedidos y proveedores", "Envía cada venta pagada al taller correcto", "cada hora", "4. Enviar los pedidos", "Printful, Printify, InterestPrint", "crea pedidos pagados por clientes"),
    ("seguimiento_pedidos", "Seguimiento de pedidos", "Pedidos y proveedores", "Correo al cliente con su envío", "cada hora", "4b.", "Brevo, Telegram", "correos a clientes"),
    ("medicion", "Medición comercial", "Datos y clientes", "Visitas, embudo y Stripe en solo lectura", "cada hora (informe diario)", "4c.", "data/medicion/", "solo lectura"),
    ("daily_fashion_mailer", "Correo diario", "Marketing y redes", "Novedades y bienvenidas con cupón", "diario", "3. Correo diario", "Brevo", "correos a suscriptores"),
    ("social_media_factory", "Fábrica de contenido", "Marketing y redes", "Vídeos e imágenes diarios para redes", "diario", "", "Telegram", "prepara contenido"),
    ("social_studio", "Estudio de imagen para redes", "Marketing y redes", "Convierte fotos de producto en piezas para redes", "con redes", "", "imágenes", "prepara contenido"),
    ("brand_reel", "Vídeo de marca", "Marketing y redes", "Reel vertical de 15 s con FFmpeg", "con redes", "", "vídeo", "prepara contenido"),
    ("publicar_redes", "Publicación automática con veto", "Marketing y redes", "Revisa cada publicación, te la enseña y sale sola a las 2 h si no pulsas 🚫 No publicar", "cada hora", "3c.", "Instagram, Facebook", "publica tras revisión y 2 h sin veto"),
    ("revision_redes", "Motor de revisión de redes", "Marketing y redes", "Foto propia que carga, inglés y español, solo enlaces propios, sin otras marcas, sin repetir en 14 días, largo y precios reales", "con redes", "3c.", "data/cola_redes.json", "solo revisa"),
    ("meta_publisher", "Publicador de Meta", "Marketing y redes", "Publica en Instagram y Facebook", "cada hora", "3c.", "Instagram, Facebook", "publica"),
    ("shopify_import", "Mudanza desde Shopify", "Obsoletos (Shopify cerrado)", "Importaba productos de Shopify", "cada hora", "1b.", "data/products.json", "OBSOLETO: proponer retirar"),
    ("mirror_shopify_images", "Copia de fotos de Shopify", "Obsoletos (Shopify cerrado)", "Copiaba fotos de Shopify a la web", "cada hora", "1c.", "assets/products/", "OBSOLETO: proponer retirar"),
    ("printify_migrate", "Mudanza de Printify", "Obsoletos (Shopify cerrado)", "Copiaba productos de la tienda antigua de Printify", "cada hora", "1e.", "data/products.json", "OBSOLETO: proponer retirar"),
    ("director", "Director de DAZMOND", "Dirección y comunicación", "Coordina los motores, informa a YARVIS y ejecuta órdenes seguras", "diario y bajo demanda", "director", "yarvis/estado.json", "solo lectura de la tienda"),
]

# Arquitectura oficial de DAZMOND: 6 motores especializados + módulos operativos.
# componentes = scripts que ya existen y hacen parte de esa función (no se duplican).
MOTORES_OFICIALES = [
    {"id": "product_intelligence", "nombre": "Product Intelligence Engine",
     "objetivo": "Conocer cada producto: tipo, sección, calidad de fotos, ficha, originalidad y rendimiento",
     "componentes": ["ai_vision", "calidad", "secciones"], "estado": "parcial",
     "falta": "puntuación unificada por producto y rendimiento con datos de medición"},
    {"id": "pricing_margin", "nombre": "Pricing & Margin Engine",
     "objetivo": "Precio y margen neto real por producto: coste, envío, comisión de Stripe, impuestos y descuentos",
     "componentes": ["autonomous_store_engine (parte de precios)"], "estado": "parcial",
     "falta": "margen neto real con comisión de Stripe y envío peor caso; alertas de margen bajo; impuestos"},
    {"id": "trend_hunter", "nombre": "Trend Hunter Engine",
     "objetivo": "Investigar tendencias de moda, colores y estilos para hombre y mujer",
     "componentes": ["reunion (análisis semanal con IA)"], "estado": "nuevo",
     "falta": "investigación periódica de tendencias y entrega de briefs al motor creativo"},
    {"id": "conversion_optimization", "nombre": "Conversion Optimization Engine",
     "objetivo": "Convertir visitas en ventas: embudo, fichas, carrito y pago",
     "componentes": ["medicion", "mejora_web", "mejora_diaria"], "estado": "parcial",
     "falta": "diagnóstico del embudo por producto y pruebas de mejora medidas"},
    {"id": "customer_retention", "nombre": "Customer Retention Engine",
     "objetivo": "Que el cliente vuelva: bienvenida, seguimiento, novedades y recompra",
     "componentes": ["daily_fashion_mailer", "seguimiento_pedidos"], "estado": "parcial",
     "falta": "segmentos, carrito abandonado (si el pago lo permite) y recompra"},
    {"id": "autonomous_merchandising", "nombre": "Autonomous Merchandising Engine",
     "objetivo": "Qué se muestra, dónde y cuándo: portada, colecciones, rotación del catálogo",
     "componentes": ["curador", "autonomous_store_engine (orden y campañas)"], "estado": "parcial",
     "falta": "rotación semanal con reglas aprobadas y registro de motivos"},
]
MODULOS = {
    "creativo": ["design_studio", "coleccion_diaria"],
    "fabrica_productos": ["design_factory", "fabrica_printful"],
    "pedidos_proveedores": ["order_router", "seguimiento_pedidos"],
    "redes_sociales": ["social_media_factory", "social_studio", "brand_reel", "publicar_redes", "revision_redes", "meta_publisher"],
    "canales_externos": ["feeds_and_pages"],
    "mantenimiento": ["doctor", "vigilante"],
    "direccion": ["director", "telegram_inbox", "asistente", "aprobaciones", "reunion", "informe_diario", "daily_report"],
    "obsoletos": ["shopify_import", "mirror_shopify_images", "printify_migrate"],
}
CAMPOS = ["id", "nombre", "departamento", "objetivo", "programacion", "paso", "salidas", "permisos"]


def http_json(url, token=None):
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                               "User-Agent": "dazmond-director"})
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def ultimas_ejecuciones():
    """Última ejecución terminada de cada flujo de la tienda y el resultado de cada paso."""
    token = os.environ.get("GITHUB_TOKEN")
    out = {}
    for wf in WORKFLOWS:
        try:
            runs = http_json(f"https://api.github.com/repos/{REPO}/actions/workflows/{wf}/runs?per_page=5&status=completed",
                             token).get("workflow_runs", [])
            if not runs:
                out[wf] = {"estado": "sin_ejecuciones"}
                continue
            r = runs[0]
            pasos = []
            try:
                jobs = http_json(r["jobs_url"], token).get("jobs", [])
                for j in jobs:
                    for s in j.get("steps", []):
                        if s.get("conclusion") not in (None, "skipped"):
                            pasos.append({"paso": s.get("name", "")[:80], "resultado": s.get("conclusion")})
            except Exception:
                pass
            out[wf] = {"resultado": r.get("conclusion"), "fecha": r.get("updated_at"),
                       "fallos_recientes": sum(1 for x in runs if x.get("conclusion") == "failure"),
                       "pasos": pasos}
        except Exception as e:
            out[wf] = {"estado": "no_leido", "motivo": str(e)[:120]}
    return out


def horas_desde(iso):
    try:
        t = datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        return round((NOW - t).total_seconds() / 3600, 1)
    except Exception:
        return None


def estado_tienda():
    cfg = load_json("config.json", {})
    pj = load_json("products.json", {"products": []})
    ps = pj.get("products", pj) if isinstance(pj, dict) else pj
    visibles = [p for p in ps if not p.get("hidden") and not p.get("archived")]
    por_prov = {}
    for p in ps:
        k = p.get("supplier") or "?"
        d = por_prov.setdefault(k, {"total": 0, "a_la_venta": 0})
        d["total"] += 1
        if not p.get("hidden") and not p.get("archived"):
            d["a_la_venta"] += 1
    reg = load_json("disenos.json", {"files": {}}).get("files", {})
    bocetos_dir = os.path.join(ROOT, "data", "bocetos", "estudio")
    bocetos = len([f for f in os.listdir(bocetos_dir) if f.endswith(".png")]) if os.path.isdir(bocetos_dir) else 0
    sust = load_json("sustituir_proveedor.json", [])
    if isinstance(sust, dict):
        sust = next((v for v in sust.values() if isinstance(v, list)), [])
    return {
        "productos_total": len(ps),
        "productos_a_la_venta": len(visibles),
        "por_proveedor": por_prov,
        "disenos_repositorio": len(reg),
        "bocetos_estudio": bocetos,
        "sustitucion_pendiente": sum(1 for x in sust if not x.get("hecho")),
        "interruptores": {
            "estudio_publica_productos": (cfg.get("design_studio") or {}).get("publicar_productos", True),
            "coleccion_diaria": (cfg.get("coleccion_diaria") or {}).get("enabled", True),
            "fabrica_printful": (cfg.get("fabrica_printful") or {}).get("enabled", True),
        },
    }


def detectar_problemas(tienda, ejec):
    probs = []
    if tienda["productos_a_la_venta"] == 0:
        probs.append(("critico", "tienda_vacia", "No hay ningún producto a la venta"))
    t = ejec.get("tienda-cada-hora.yml", {})
    h = horas_desde(t.get("fecha", "")) if t.get("fecha") else None
    if h is not None and h > 3:
        probs.append(("alto", "tienda_parada", f"La tienda no termina una ejecución desde hace {h} h"))
    for wf, d in ejec.items():
        if d.get("resultado") == "failure":
            probs.append(("alto", f"fallo_{wf}", f"La última ejecución de {wf} falló"))
        for s in d.get("pasos", []):
            if s["resultado"] == "failure":
                probs.append(("medio", f"paso_{wf}_{s['paso'][:30]}", f"Falló el paso «{s['paso']}» de {wf}"))
    sw = tienda["interruptores"]
    if sw["estudio_publica_productos"] is not False:
        probs.append(("medio", "estudio_publica", "El estudio de diseño vuelve a publicar productos (debería estar en bocetos)"))
    if sw["coleccion_diaria"] is not False:
        probs.append(("medio", "coleccion_activa", "La colección genérica diaria está activa (debería estar pausada)"))
    if sw["fabrica_printful"] is not False:
        probs.append(("medio", "printful_activa", "La fábrica de Printful solo-logo está activa (debería estar pausada)"))
    return [{"gravedad": g, "codigo": c, "texto": x} for g, c, x in probs]


def procesar_ordenes(estado):
    path = os.path.join(YARVIS_DIR, "ordenes.json")
    try:
        with open(path, encoding="utf-8") as f:
            ordenes = json.load(f).get("ordenes", [])
    except Exception:
        ordenes = []
    hechas = load_json("director/ordenes_hechas.json", {"ids": []})
    resultados = []
    for o in ordenes:
        oid = str(o.get("id") or "")
        if not oid or oid in hechas["ids"]:
            continue
        accion = o.get("accion")
        if accion in ORDENES_SEGURAS:
            if accion == "informe":
                notify(texto_informe(estado))
            res = {"id": oid, "accion": accion, "estado": "hecha", "fecha": NOW.isoformat(timespec="seconds")}
        else:
            notify(f"🧭 Director DAZMOND: YARVIS pide «{accion}». Necesita tu autorización; no se ha hecho nada.")
            res = {"id": oid, "accion": accion, "estado": "requiere_autorizacion",
                   "fecha": NOW.isoformat(timespec="seconds")}
        resultados.append(res)
        hechas["ids"].append(oid)
    hechas["ids"] = hechas["ids"][-500:]
    save_json("director/ordenes_hechas.json", hechas)
    return resultados


def texto_informe(e):
    t = e["tienda"]
    lineas = [f"🧭 Director DAZMOND · {NOW:%d/%m %H:%M} UTC",
              f"Productos a la venta: {t['productos_a_la_venta']} de {t['productos_total']}",
              f"Diseños en el repositorio: {t['disenos_repositorio']} · bocetos del estudio: {t['bocetos_estudio']}",
              f"Sustituciones pendientes (pausadas): {t['sustitucion_pendiente']}"]
    if e["problemas"]:
        lineas.append("Problemas:")
        lineas += [f"• [{p['gravedad']}] {p['texto']}" for p in e["problemas"][:8]]
    else:
        lineas.append("Sin problemas detectados ✅")
    return "\n".join(lineas)


def guardar_yarvis(nombre, obj):
    os.makedirs(YARVIS_DIR, exist_ok=True)
    with open(os.path.join(YARVIS_DIR, nombre), "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


def main():
    ejec = ultimas_ejecuciones()
    tienda = estado_tienda()
    problemas = detectar_problemas(tienda, ejec)
    estado = {"negocio": NEGOCIO, "director_version": VERSION, "actualizado": NOW.isoformat(timespec="seconds"),
              "tienda": tienda, "ejecuciones": {k: {kk: vv for kk, vv in v.items() if kk != "pasos"} for k, v in ejec.items()},
              "problemas": problemas}
    # mapa de motores con su último resultado conocido
    pasos = {s["paso"]: s["resultado"] for v in ejec.values() for s in v.get("pasos", [])}
    motores = []
    for m in MOTORES:
        d = dict(zip(CAMPOS, m))
        if d["paso"] and d["paso"] not in ("médico", "director"):
            ult = next((r for nombre, r in pasos.items() if nombre.startswith(d["paso"])), None)
            d["ultimo_resultado"] = ult
        motores.append(d)
    resultados = procesar_ordenes(estado)
    guardar_yarvis("estado.json", estado)
    guardar_yarvis("motores.json", {"negocio": NEGOCIO, "actualizado": estado["actualizado"],
                                    "motores_oficiales": MOTORES_OFICIALES, "modulos": MODULOS, "motores": motores})
    if resultados:
        prev = []
        try:
            with open(os.path.join(YARVIS_DIR, "resultados.json"), encoding="utf-8") as f:
                prev = json.load(f).get("resultados", [])
        except Exception:
            pass
        guardar_yarvis("resultados.json", {"negocio": NEGOCIO, "resultados": (prev + resultados)[-200:]})
    # avisos solo de problemas nuevos o resueltos
    previo = load_json("director/problemas_previos.json", {"codigos": []})
    ahora = {p["codigo"] for p in problemas}
    nuevos = [p for p in problemas if p["codigo"] not in previo["codigos"]]
    resueltos = [c for c in previo["codigos"] if c not in ahora]
    if nuevos or resueltos:
        msg = ["🧭 Director DAZMOND"]
        msg += [f"⚠️ [{p['gravedad']}] {p['texto']}" for p in nuevos]
        msg += [f"✅ Resuelto: {c}" for c in resueltos]
        notify("\n".join(msg))
    save_json("director/problemas_previos.json", {"codigos": sorted(ahora), "fecha": estado["actualizado"]})
    print(f"[director] {len(motores)} motores · {tienda['productos_a_la_venta']} a la venta · "
          f"{len(problemas)} problemas ({len(nuevos)} nuevos) · {len(resultados)} órdenes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
