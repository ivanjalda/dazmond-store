# MOTORES — DAZMOND & Co.

Equipo **Equipo de Motores · DAZMOND & Co.**. Total: **12 motores reales** de la fábrica (tope 200). Corren juntos cada noche (`motores/ejecutar.py`, workflow `fabrica-motores.yml`). Trabajan solo dentro de este negocio; no tocan precios ni pagos y no publican nada solos.

| # | Motor | Rol | Qué vigila | Frecuencia | Último estado |
|---|---|---|---|---|---|
| 1 | datos_frescos | Analista de Datos | Datos que llevan demasiado tiempo sin actualizarse | diaria | ok · Los datos con fecha están frescos (<=10 días) |
| 2 | datos_validos | Analista de Datos | Archivos de datos con JSON válido | diaria | ok · Todos los data/*.json son JSON válido |
| 3 | duplicados_producto | Analista de Datos | Productos con identificador repetido | semanal | ok · No hay productos duplicados |
| 4 | enlaces_externos_https | Ingeniería Web | Enlaces que usan http:// en vez de https:// | semanal | ok · Ningún enlace usa http:// inseguro |
| 5 | favicon | Ingeniería Web | Favicon declarado en todas las páginas | mensual | aviso · 11 páginas sin favicon declarado |
| 6 | fichas_completas | Analista de Conversión | Fichas de producto completas (nombre, descripción, imagen) | diaria | aviso · 2823 productos con ficha incompleta |
| 7 | metas_duplicadas | Jefa de SEO | Meta descripciones repetidas en varias páginas | semanal | aviso · 1 meta descripciones repetidas |
| 8 | precios_sanos | Analista de Datos | Precios del catálogo dentro de un rango coherente (solo aviso) | diaria | aviso · 2823 productos con precio dudoso (solo aviso: no se cambia ningún precio ni Stripe) |
| 9 | robots_sitemap | Cumplimiento y Transparencia | robots.txt presente y con el sitemap indicado | semanal | ok · robots.txt presente y con el sitemap indicado |
| 10 | sitemap_cobertura | Jefa de SEO | Páginas públicas que faltan en el sitemap | semanal | aviso · 36 páginas públicas no están en el sitemap |
| 11 | sitemap_huerfanos | Jefa de SEO | URLs del sitemap que ya no tienen página | semanal | ok · El sitemap no tiene URLs huérfanas |
| 12 | titulos_duplicados | Jefa de SEO | Títulos repetidos en varias páginas | semanal | aviso · 7 títulos repetidos |
