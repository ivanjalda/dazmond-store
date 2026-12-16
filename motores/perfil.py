# -*- coding: utf-8 -*-
"""Perfil de DAZMOND & Co. para la fábrica de motores. SOLO este negocio; nada se comparte con otras marcas."""
MARCA = 'DAZMOND & Co.'
SITE = 'https://dazmond.com'
EMAIL = 'contacto@dazmond.com'
EQUIPO_FIRMA = "Equipo de Motores \u00b7 " + MARCA
REGLAS_IA = 'Formas parte del equipo de DAZMOND & Co., tienda de moda. Tono elegante y honesto. PROHIBIDO prometer resultados o ganancias, inventar datos o tocar precios y pagos.'

# Perfil que reciben los motores (base.Ctx lo usa). ROL_DE lo rellena el ejecutor.
PERFIL = {"SITE": SITE, "EQUIPO_FIRMA": EQUIPO_FIRMA, "ROL_DE": {}, "REGLAS_IA": REGLAS_IA, "MARCA": MARCA, "EMAIL": EMAIL}

# Backlog de tareas reales. La fábrica crea cada noche los próximos que falten (hasta 200).
# Entradas con "por_seccion" se repiten por cada sección real del sitio.
BACKLOG = (
    ['precios_sanos', 'fichas_completas', 'duplicados_producto']
    + ['robots_sitemap', 'datos_validos', 'datos_frescos', 'sitemap_cobertura', 'sitemap_huerfanos', 'titulos_duplicados', 'metas_duplicadas', 'enlaces_externos_https', 'favicon', 'viewport', 'lang_html', 'feed_valido']
    + [{"tarea": k, "por_seccion": True} for k in ['enlaces_rotos', 'img_alt', 'seo_titulos', 'seo_meta', 'h1_unico', 'jsonld', 'open_graph', 'canonical', 'texto_pobre']]
)
