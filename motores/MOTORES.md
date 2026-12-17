# MOTORES — DAZMOND & Co.

Equipo **Equipo de Motores · DAZMOND & Co.**. Total: **36 motores reales** de la fábrica (tope 200). Corren juntos cada noche (`motores/ejecutar.py`, workflow `fabrica-motores.yml`). Trabajan solo dentro de este negocio; no tocan precios ni pagos y no publican nada solos.

| # | Motor | Rol | Qué vigila | Frecuencia | Último estado |
|---|---|---|---|---|---|
| 1 | datos_frescos | Analista de Datos | Datos que llevan demasiado tiempo sin actualizarse | diaria | ok · Los datos con fecha están frescos (<=10 días) |
| 2 | datos_validos | Analista de Datos | Archivos de datos con JSON válido | diaria | ok · Todos los data/*.json son JSON válido |
| 3 | duplicados_producto | Analista de Datos | Productos con identificador repetido | semanal | pendiente ·  |
| 4 | enlaces_externos_https | Ingeniería Web | Enlaces que usan http:// en vez de https:// | semanal | pendiente ·  |
| 5 | enlaces_rotos_about | Ingeniería Web | Enlaces internos rotos en la sección about | diaria | ok · Sin enlaces internos rotos en about |
| 6 | enlaces_rotos_colecciones | Ingeniería Web | Enlaces internos rotos en la sección colecciones | diaria | ok · Sin enlaces internos rotos en colecciones |
| 7 | enlaces_rotos_collections | Ingeniería Web | Enlaces internos rotos en la sección collections | diaria | ok · Sin enlaces internos rotos en collections |
| 8 | enlaces_rotos_contact | Ingeniería Web | Enlaces internos rotos en la sección contact | diaria | ok · Sin enlaces internos rotos en contact |
| 9 | enlaces_rotos_data | Ingeniería Web | Enlaces internos rotos en la sección data | diaria | aviso · 18 enlaces internos rotos en data |
| 10 | enlaces_rotos_editors_picks | Ingeniería Web | Enlaces internos rotos en la sección editors-picks | diaria | ok · Sin enlaces internos rotos en editors-picks |
| 11 | enlaces_rotos_equipo | Ingeniería Web | Enlaces internos rotos en la sección equipo | diaria | ok · Sin enlaces internos rotos en equipo |
| 12 | enlaces_rotos_faq | Ingeniería Web | Enlaces internos rotos en la sección faq | diaria | ok · Sin enlaces internos rotos en faq |
| 13 | enlaces_rotos_find | Ingeniería Web | Enlaces internos rotos en la sección find | diaria | ok · Sin enlaces internos rotos en find |
| 14 | enlaces_rotos_gifts | Ingeniería Web | Enlaces internos rotos en la sección gifts | diaria | ok · Sin enlaces internos rotos en gifts |
| 15 | enlaces_rotos_guia_de_estilo | Ingeniería Web | Enlaces internos rotos en la sección guia-de-estilo | diaria | ok · Sin enlaces internos rotos en guia-de-estilo |
| 16 | enlaces_rotos_journal | Ingeniería Web | Enlaces internos rotos en la sección journal | diaria | ok · Sin enlaces internos rotos en journal |
| 17 | enlaces_rotos_new | Ingeniería Web | Enlaces internos rotos en la sección new | diaria | ok · Sin enlaces internos rotos en new |
| 18 | enlaces_rotos_novedades | Ingeniería Web | Enlaces internos rotos en la sección novedades | diaria | ok · Sin enlaces internos rotos en novedades |
| 19 | enlaces_rotos_p | Ingeniería Web | Enlaces internos rotos en la sección p | diaria | ok · Sin enlaces internos rotos en p |
| 20 | enlaces_rotos_panel | Ingeniería Web | Enlaces internos rotos en la sección panel | diaria | ok · Sin enlaces internos rotos en panel |
| 21 | enlaces_rotos_policies | Ingeniería Web | Enlaces internos rotos en la sección policies | diaria | ok · Sin enlaces internos rotos en policies |
| 22 | enlaces_rotos_preguntas | Ingeniería Web | Enlaces internos rotos en la sección preguntas | diaria | ok · Sin enlaces internos rotos en preguntas |
| 23 | enlaces_rotos_raiz | Ingeniería Web | Enlaces internos rotos en la sección (raíz) | diaria | aviso · 4 enlaces internos rotos en (raíz) |
| 24 | enlaces_rotos_regalos | Ingeniería Web | Enlaces internos rotos en la sección regalos | diaria | ok · Sin enlaces internos rotos en regalos |
| 25 | enlaces_rotos_seleccion | Ingeniería Web | Enlaces internos rotos en la sección seleccion | diaria | ok · Sin enlaces internos rotos en seleccion |
| 26 | favicon | Ingeniería Web | Favicon declarado en todas las páginas | mensual | pendiente ·  |
| 27 | feed_valido | Analista de Datos | Feeds RSS/Atom con XML válido | semanal | pendiente ·  |
| 28 | fichas_completas | Analista de Conversión | Fichas de producto completas (nombre, descripción, imagen) | diaria | aviso · 2843 productos con ficha incompleta |
| 29 | lang_html | Cumplimiento y Transparencia | Atributo lang en <html> de todas las páginas | mensual | pendiente ·  |
| 30 | metas_duplicadas | Jefa de SEO | Meta descripciones repetidas en varias páginas | semanal | pendiente ·  |
| 31 | precios_sanos | Analista de Datos | Precios del catálogo dentro de un rango coherente (solo aviso) | diaria | aviso · 2843 productos con precio dudoso (solo aviso: no se cambia ningún precio ni Stripe) |
| 32 | robots_sitemap | Cumplimiento y Transparencia | robots.txt presente y con el sitemap indicado | semanal | ok · robots.txt presente y con el sitemap indicado |
| 33 | sitemap_cobertura | Jefa de SEO | Páginas públicas que faltan en el sitemap | semanal | aviso · 53 páginas públicas no están en el sitemap |
| 34 | sitemap_huerfanos | Jefa de SEO | URLs del sitemap que ya no tienen página | semanal | pendiente ·  |
| 35 | titulos_duplicados | Jefa de SEO | Títulos repetidos en varias páginas | semanal | pendiente ·  |
| 36 | viewport | Ingeniería Web | Meta viewport para móvil en todas las páginas | mensual | pendiente ·  |
