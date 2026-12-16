# MOTORES — DAZMOND & Co.

Equipo **Equipo de Motores · DAZMOND & Co.**. Total: **24 motores reales** de la fábrica (tope 200). Corren juntos cada noche (`motores/ejecutar.py`, workflow `fabrica-motores.yml`). Trabajan solo dentro de este negocio; no tocan precios ni pagos y no publican nada solos.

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
| 13 | enlaces_rotos_raiz | Ingeniería Web | Enlaces internos rotos en la sección (raíz) | diaria | aviso · 5 enlaces internos rotos en (raíz) |
| 14 | favicon | Ingeniería Web | Favicon declarado en todas las páginas | mensual | pendiente ·  |
| 15 | feed_valido | Analista de Datos | Feeds RSS/Atom con XML válido | semanal | ok · Este sitio no publica feed RSS |
| 16 | fichas_completas | Analista de Conversión | Fichas de producto completas (nombre, descripción, imagen) | diaria | aviso · 2823 productos con ficha incompleta |
| 17 | lang_html | Cumplimiento y Transparencia | Atributo lang en <html> de todas las páginas | mensual | aviso · 2 páginas sin atributo lang en <html> |
| 18 | metas_duplicadas | Jefa de SEO | Meta descripciones repetidas en varias páginas | semanal | aviso · 1 meta descripciones repetidas |
| 19 | precios_sanos | Analista de Datos | Precios del catálogo dentro de un rango coherente (solo aviso) | diaria | aviso · 2823 productos con precio dudoso (solo aviso: no se cambia ningún precio ni Stripe) |
| 20 | robots_sitemap | Cumplimiento y Transparencia | robots.txt presente y con el sitemap indicado | semanal | pendiente ·  |
| 21 | sitemap_cobertura | Jefa de SEO | Páginas públicas que faltan en el sitemap | semanal | pendiente ·  |
| 22 | sitemap_huerfanos | Jefa de SEO | URLs del sitemap que ya no tienen página | semanal | ok · El sitemap no tiene URLs huérfanas |
| 23 | titulos_duplicados | Jefa de SEO | Títulos repetidos en varias páginas | semanal | pendiente ·  |
| 24 | viewport | Ingeniería Web | Meta viewport para móvil en todas las páginas | mensual | aviso · 2 páginas sin meta viewport |
