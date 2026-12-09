# -*- coding: utf-8 -*-
"""Motor `evolucion`: propone (NUNCA aplica ni borra) qué cambiar en el equipo de motores.

  1) Para el 10 % peor puntuado por `aprendizaje`: un sustituto o una reforma concreta según su punto flojo.
  2) Para los huecos: áreas del negocio con menos de 2 motores (o ideas obligatorias del perfil sin cubrir) → motores nuevos.
Escribe propuestas/evolucion.md (para aprobar) y estado/evolucion.json. El motor viejo sigue funcionando hasta que alguien lo apruebe.
Uso: python aprendizaje/evolucion.py
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comun as C  # noqa: E402

AREAS = {
    "SEO y páginas nuevas": ["seo", "sitemap", "schema", "hreflang", "titulos", "indexnow", "landing", "keyword", "paginas", "hub", "glosario"],
    "Ventas y conversión": ["venta", "cro", "cta", "conversion", "embudo", "pricing", "precio", "premium", "stripe", "checkout", "oferta", "bundle", "carrito"],
    "Captación por email": ["email", "correo", "newsletter", "lead", "bienvenida", "suscriptor", "brevo"],
    "Redes sociales": ["redes", "social", "pinterest", "tiktok", "instagram", "youtube", "linkedin", "publicar", "viralidad", "hilos", "meta"],
    "Marketplaces y afiliados": ["marketplace", "afiliad", "amazon", "partner", "socios", "directorio", "backlink", "alianza"],
    "Comunidad y soporte": ["telegram", "asistente", "soporte", "comunidad", "resena", "reseña", "opiniones", "foro", "reddit"],
    "Datos y producto": ["datos", "catalogo", "precios", "ofertas", "senal", "pronostic", "modelo", "backtest", "escaner", "motor_", "inteligencia"],
    "Calidad y cumplimiento": ["claims", "disclaimer", "legal", "cumplimiento", "secretos", "calidad", "accesibilidad", "privacidad", "responsable"],
    "Fiabilidad y coste": ["uptime", "actions", "mantenimiento", "vigilante", "reparador", "peso", "rendimiento", "json", "rotos", "salud", "director", "coste"],
    "Analítica y competencia": ["analitica", "prediccion", "competencia", "medicion", "informe", "reunion", "tendencia"],
    "Retención y recuperación": ["retencion", "baja", "churn", "reactiv", "recuperacion", "referido", "win"],
    "Mercados e idiomas": ["idioma", "i18n", "hispan", "traduc", "pares", "ingles", "usa", "eeuu", "pais"],
}

IDEAS = {
    "SEO y páginas nuevas": [("paginas_long_tail", "Crear cada semana 3 páginas para búsquedas de cola larga detectadas en las preguntas reales de los visitantes"),
                             ("enlaces_contextuales", "Añadir enlaces internos contextuales desde las páginas con más visitas hacia las que más convierten"),
                             ("refresco_contenido", "Refrescar las páginas con más de 90 días: datos nuevos, fecha visible y preguntas frecuentes nuevas")],
    "Ventas y conversión": [("prueba_titulares", "Probar dos titulares por página clave y quedarse con el que más clics lleva al botón principal"),
                            ("objeciones_faq", "Convertir las dudas más repetidas del asistente en preguntas frecuentes visibles junto al botón de compra"),
                            ("ofertas_de_entrada", "Diseñar una oferta de entrada gratuita que lleve al plan de pago (solo propuesta, sin tocar precios)")],
    "Captación por email": [("secuencia_reenganche", "Secuencia de 3 correos para suscriptores que llevan 30 días sin abrir"),
                            ("segmentos_intereses", "Segmentar la lista por interés (según la página donde se apuntaron) y preparar un envío distinto por segmento"),
                            ("formulario_salida", "Mensaje de salida con un recurso gratuito para quien se va sin apuntarse")],
    "Redes sociales": [("reciclaje_contenido", "Reciclar las 5 mejores publicaciones del mes en otro formato (carrusel a vídeo corto, hilo a Pinterest)"),
                       ("hora_optima", "Ajustar las horas de publicación a lo que midió viralidad en las últimas 4 semanas"),
                       ("colaboraciones_micro", "Lista de 20 cuentas pequeñas del sector para colaboraciones sin coste")],
    "Marketplaces y afiliados": [("programas_afiliados_nuevos", "Buscar cada mes 5 programas de afiliación gratuitos del sector y valorarlos por comisión y reputación"),
                                 ("listados_comparadores", "Fichas para listados y comparadores gratuitos donde ya buscan los clientes")],
    "Comunidad y soporte": [("preguntas_sin_respuesta", "Detectar las preguntas que el asistente no supo contestar y escribir la respuesta para su base de conocimiento"),
                            ("moderacion_comunidad", "Reglas y resumen semanal de moderación para el canal de Telegram")],
    "Datos y producto": [("fuente_alternativa", "Añadir una segunda fuente de datos gratuita para contrastar la principal y avisar de discrepancias"),
                         ("cuadro_de_mando_datos", "Panel único con frescura, cobertura y errores de cada conjunto de datos")],
    "Calidad y cumplimiento": [("revision_claims_ia", "Segunda revisión de cada texto generado por IA contra una lista de frases prohibidas antes de publicarlo"),
                               ("auditoria_enlaces_afiliados", "Comprobar que cada enlace de afiliación lleve su aviso visible")],
    "Fiabilidad y coste": [("presupuesto_minutos", "Medir los minutos de Actions por workflow y proponer qué agrupar o espaciar"),
                           ("pruebas_de_humo", "Prueba de humo semanal de las páginas clave en móvil")],
    "Analítica y competencia": [("benchmark_semanal", "Comparar cada semana 5 indicadores propios con los de 3 competidores públicos"),
                                ("atribucion_simple", "Atribuir las visitas a la publicación o el canal de origen con parámetros UTM")],
    "Retención y recuperación": [("encuesta_baja", "Encuesta de una pregunta para quien cancela o deja de abrir mensajes"),
                                 ("hitos_cliente", "Mensajes de hito (primer mes, tercer mes) con un consejo útil")],
    "Mercados e idiomas": [("paridad_idiomas", "Revisar que cada página tenga su par ES/EN con el mismo contenido útil"),
                           ("localizacion_ejemplos", "Adaptar ejemplos, monedas y fechas a cada mercado")],
}

ARREGLO = {
    "fiab": "Arreglar primero la fiabilidad: revisar el último error, añadir reintentos y degradar con elegancia si falla la fuente.",
    "prod": "Aportar más: hoy repite casi lo mismo cada día. Pasarlo a semanal, o cambiar su salida para que genere acciones o piezas listas.",
    "efic": "Aligerar: reducir la frecuencia, cachear la fuente o fusionarlo con otro motor para ahorrar minutos.",
    "valor": "Orientarlo a ventas o a captación: que su salida sea una pieza que pueda usarse para conseguir clientes.",
}


def area_de(texto):
    t = (texto or "").lower()
    mejores = sorted(((sum(1 for k in kws if k in t), a) for a, kws in AREAS.items()), reverse=True)
    return mejores[0][1] if mejores[0][0] else "Datos y producto"


def inventario():
    """Lista de «cosas que ya existen» para saber qué áreas están cubiertas: motores, workflows, scripts y filas de MOTORES.md."""
    items = []
    ap = C.leer_json(C.dir_estado() + "/aprendizaje.json", {}) or {}
    for u in (ap.get("ranking") or []) + (ap.get("bottom10") or []):
        items.append((u["id"] + " " + (u.get("nombre") or "")).lower())
    items += [i.lower() for i in (ap.get("nuevas") or [])]
    for d in ("scripts", "motores", "estado", "equipo", ".github/workflows"):
        base = C.ruta(*d.split("/"))
        if os.path.isdir(base):
            items += [f.lower() for f in os.listdir(base)]
    items += [l.lower() for l in C.leer("MOTORES.md").splitlines() if l.startswith("|")]
    mj = C.leer_json("yarvis/motores.json", {}) or {}
    for m in (mj.get("motores_oficiales") or []):
        items.append((str(m.get("id", "")) + " " + str(m.get("nombre", "")) + " " + str(m.get("objetivo", ""))).lower())
    return list(dict.fromkeys(items))


def main():
    ap = C.leer_json(C.dir_estado() + "/aprendizaje.json", {}) or {}
    prev = C.leer_json(C.dir_estado() + "/evolucion_historial.json", {}) or {}
    propuestos = prev.get("propuestos", {})
    inv = inventario()
    cuenta = {a: sum(1 for it in inv if any(k in it for k in kws)) for a, kws in AREAS.items()}
    cfg = C.cfg()
    umbral = int(cfg.get("min_motores_por_area", 3))
    sustitutos, huecos = [], []
    for u in ap.get("bottom10") or []:
        area = area_de(u["id"] + " " + (u.get("nombre") or ""))
        pesos = {"fiab": 0.45, "prod": 0.30, "efic": 0.15, "valor": 0.10}
        perdida = {k: pesos[k] * (1 - (u.get(k) if u.get(k) is not None else 1)) for k in pesos}
        debil = max(perdida, key=perdida.get)
        ideas = [x for x in IDEAS.get(area, []) if x[0] not in propuestos]
        extra = [x for x in (cfg.get("ideas_extra") or []) if area_de(x.get("area", "") + x.get("id", "")) == area and x["id"] not in propuestos]
        sustitutos.append({"unidad": u["id"], "tipo": u["tipo"], "score": u["score"], "area": area, "punto_flojo": debil, "reforma": ARREGLO[debil],
                           "sustitutos": [{"id": i, "idea": d} for i, d in ideas[:2]] + [{"id": e["id"], "idea": e["idea"]} for e in extra[:1]],
                           "accion": "PROPUESTA: conservar el actual hasta aprobar; no se apaga ni se borra solo."})
    for area, n in sorted(cuenta.items(), key=lambda kv: kv[1]):
        if n >= umbral or len(huecos) >= 6:
            continue
        for i, d in [x for x in IDEAS.get(area, []) if x[0] not in propuestos][:2]:
            if len(huecos) < 6:
                huecos.append({"area": area, "motores_actuales": n, "id": i, "idea": d})
    for e in cfg.get("obligatorias") or []:  # ideas obligatorias del perfil del negocio (p. ej. juego responsable en apuestas)
        if not re.search(e["palabra"], " ".join(inv), re.I) and e["id"] not in propuestos:
            huecos.append({"area": e.get("area", "Negocio"), "motores_actuales": 0, "id": e["id"], "idea": e["idea"], "obligatoria": True})
    nuevos_hoy = {}
    for h in huecos:
        nuevos_hoy[h["id"]] = h["idea"]
    for s in sustitutos:
        for x in s["sustitutos"]:
            nuevos_hoy[x["id"]] = x["idea"]
    for i, d in nuevos_hoy.items():
        propuestos[i] = {"fecha": C.HOY, "idea": d}
    pendientes = [(i, v) for i, v in propuestos.items() if isinstance(v, dict) and v["fecha"] < C.HOY][-30:]
    L = ["# Evolución del equipo de motores · %s" % C.HOY, "", "> PROPUESTA (no se aplica sola, no se borra ningún motor). %s" % C.firma(), "",
         "Basado en `estado/aprendizaje.json` (puntuación de utilidad en las últimas %d ejecuciones)." % C.VENTANA, "",
         "## Sustituciones y reformas (10 % peor de cada grupo)"]
    if not sustitutos:
        L.append("- Aún no hay motores con %d ejecuciones medidas, o ninguno cae en el 10 %% peor. Se revisará mañana." % C.MIN_EJECUCIONES)
    for s in sustitutos:
        L.append("- **%s** (%s, %s/100, área: %s). %s" % (s["unidad"], s["tipo"], s["score"], s["area"], s["reforma"]))
        for x in s["sustitutos"]:
            L.append("  - Sustituto posible `%s`: %s" % (x["id"], x["idea"]))
    L += ["", "## Motores nuevos propuestos hoy para los huecos"]
    if not huecos:
        L.append("- Todas las áreas tienen al menos %d motores." % umbral)
    for h in huecos:
        L.append("- **%s** (hoy %d): `%s` — %s%s" % (h["area"], h["motores_actuales"], h["id"], h["idea"], " [obligatorio para este negocio]" if h.get("obligatoria") else ""))
    L += ["", "## Propuestas anteriores que siguen pendientes de aprobar"]
    L += ["- `%s` (%s): %s" % (i, v["fecha"], v["idea"]) for i, v in pendientes] or ["- Ninguna."]
    L += ["", C.firma(), ""]
    C.escribir(C.dir_prop() + "/evolucion.md", "\n".join(L))
    resumen = "%d reformas/sustituciones propuestas · %d motores nuevos propuestos para huecos (nada se aplica solo)" % (len(sustitutos), len(huecos))
    C.escribir_json(C.dir_estado() + "/evolucion.json", {"motor": "evolucion", "fecha": C.HOY, "firma": C.firma(), "estado": "ok", "resumen": resumen,
                                              "sustituciones": sustitutos, "huecos": huecos, "cobertura_por_area": cuenta, "solo_propone": True})
    C.escribir_json(C.dir_estado() + "/evolucion_historial.json", {"propuestos": propuestos})
    print("[evolucion]", resumen)


if __name__ == "__main__":
    main()
