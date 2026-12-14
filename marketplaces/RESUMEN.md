# Plataformas de venta de DAZMOND & Co. — 2026-12-14

Fichas listas para subir. Cada día se rehacen solas con lo que hay hoy a la venta en dazmond.com. Los precios son siempre los de la web.

- Piezas a la venta hoy: **1084**
- Fuera de todas las plataformas: **8** (marca de otra empresa, foto no válida o auditoría)

## Cuántas piezas lleva cada plataforma

| Plataforma | Piezas | Filas en el archivo | Archivo |
|---|---|---|---|
| eBay | 495 | 3982 | marketplaces/ebay.csv |
| Etsy | 841 | 841 | marketplaces/etsy.csv |
| TikTok Shop | 1044 | 6823 | marketplaces/tiktok_shop.csv |
| Meta Shops (Facebook e Instagram) | 1076 | 7115 | marketplaces/meta_catalog.csv |
| Amazon | 42 | 342 | marketplaces/amazon.csv |
| Walmart | 42 | 300 | marketplaces/walmart.csv |
| Target Plus | 42 | 300 | marketplaces/target.csv |
| Google Shopping | 7115 artículos | (ya sale en feeds/) | feeds/catalogo-en.xml |
| Pinterest | 7115 artículos | (lee el mismo catálogo) | feeds/catalogo-en.xml |

Meta también acepta el catálogo de Google que ya existe; el archivo de Meta es por si se sube a mano.

## Cuántas se quedan fuera y por qué

**eBay**: 581 fuera
- 295 · sin categoría de eBay verificada para este tipo de prenda
- 163 · pérdida con la comisión de eBay
- 122 · calzado y decoración: categoría de eBay sin verificar (revisar a mano)
- 1 · faltan coste o envío para calcular el beneficio

**Etsy**: 235 fuera
- 168 · no es diseño propio de la casa (pieza lisa de catálogo)
- 36 · pérdida con la comisión de Etsy
- 31 · faltan coste o envío para calcular el beneficio

**TikTok Shop**: 32 fuera
- 32 · faltan coste o envío para calcular el beneficio

**Amazon**: 1034 fuera
- 659 · menos de 3 fotos
- 229 · pérdida con la comisión más alta de las tres tiendas
- 122 · no es ropa (calzado y decoración tienen otras reglas en estas tiendas)
- 24 · tipo de prenda sin clasificar

**Walmart**: 1034 fuera
- 659 · menos de 3 fotos
- 229 · pérdida con la comisión más alta de las tres tiendas
- 122 · no es ropa (calzado y decoración tienen otras reglas en estas tiendas)
- 24 · tipo de prenda sin clasificar

**Target Plus**: 1034 fuera
- 659 · menos de 3 fotos
- 229 · pérdida con la comisión más alta de las tres tiendas
- 122 · no es ropa (calzado y decoración tienen otras reglas en estas tiendas)
- 24 · tipo de prenda sin clasificar

La lista completa, pieza por pieza, está en `marketplaces/excluidas.csv`. Las piezas que dan pérdida con la comisión de una plataforma NO se suben a esa plataforma.

## Cosas que conviene saber

- Las columnas que empiezan por INTERNO, «URL dazmond» y PENDIENTE son solo para el dueño: se borran antes de subir el archivo.
- Peso, medidas del paquete, composición de la tela y códigos de barras (UPC/EAN) no se inventan: si no hay dato real, la celda queda vacía y la columna PENDIENTE lo dice.
- Comisiones usadas para el beneficio estimado: eBay 13,6 % + 0,40 $ por pedido; Etsy 6,5 % + 3 % y 0,25 $ de cobro + 0,20 $ de publicación; TikTok Shop 6 % + 0,30 $ por artículo; Amazon ropa 5 % hasta 15 $, 10 % de 15 a 20 $ y 17 % por encima; Walmart ropa 15 % por encima de 20 $; Target Plus 15 % (referencia). Si una plataforma cambia su tarifa, se ajusta en la función `comision()` de scripts/marketplaces.py.
- Las categorías de eBay y de TikTok Shop son las más probables; la primera vez conviene comprobarlas con el selector de cada plataforma.
- Solo Etsy lleva piezas con diseño propio de la casa. Todas las plataformas usan la marca DAZMOND & Co.
- Subir las fichas y abrir cada cuenta necesita tu permiso: este motor no sube nada por su cuenta.
