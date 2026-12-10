# Embudo de compra: por qué nadie pulsa "Comprar" (10-12-2026)

Resumen sencillo: la tienda funcionaba (los botones y los enlaces de pago abren bien), pero en el móvil el botón de comprar quedaba muy abajo, la talla era obligatoria sin una guía clara y, además, la medición no contaba a quien pulsaba "Comprar" sin talla. Todo esto ya está arreglado. Además, hay pocas visitas reales para sacar conclusiones.

## Cifras de 7 días (solo clientes reales)
- 112 sesiones, 83 fichas vistas, 0 carritos, 0 clics en comprar, 0 pagos.
- Procedencia: Facebook 57, directo 49, Google 5. Dispositivo: ordenador 66, móvil 46.
- Zonas horarias: 18 sesiones de Asia/Shanghai (probables robots o visitas sin intención de compra).
- Con 83 fichas, 0 carritos es raro pero todavía posible por azar. Hacen falta unas 300 fichas para estar seguros.

## Cómo se mide (verificado)
- Cloudflare Web Analytics NO mide clics en botones. Solo cuenta visitas.
- Los clics reales los mide la propia web con Firebase (sin cookies, sin datos personales): `assets/app.js` (módulo MED) escribe ficha, carrito y pagar; `scripts/medicion.py` y `scripts/embudo.py` los leen.
- Fallo que había: si el cliente pulsaba "Comprar" o "Añadir" SIN elegir talla, solo salía un aviso y no se contaba nada. Por eso el 0 no distinguía "nadie quiere" de "nadie consigue".
- Probado en un navegador de pruebas: con talla elegida se registran carrito/pagar; sin talla ahora se registra "intento sin talla".

## Hallazgos por impacto (de más a menos)
1. MÓVIL: botón de comprar muy abajo. En 10 productos probados (camisa, sudadera, vestido, bolso, decoración, chancletas, blusa, camiseta, short, gorro) el botón "Comprar" estaba entre 1010 y 1330 px de altura, con una pantalla de 844 px. Hacía falta bajar casi dos pantallas, pasando antes por foto, título, precio y tallas. ARREGLADO: barra fija abajo con precio, "Envío con seguimiento gratis" y botón Comprar; aparece cuando el botón grande no se ve.
2. TALLA OBLIGATORIA SIN GUÍA. Al pulsar Comprar sin talla solo salía un aviso pequeño que desaparecía en 2 segundos. En piezas de talla única (gorro, bolso) también había que marcar la talla. ARREGLADO: talla única queda elegida sola; si falta talla, la página baja a las tallas y las marca parpadeando.
3. MEDICIÓN CIEGA ante el punto 2. ARREGLADO: nuevo contador anónimo "intentos sin talla" (misma base Firebase gratuita, sin cookies). Aparece en `data/embudo.json` (`intentos_sin_talla`) y en `data/medicion/resumen.json`.
4. FALTABA CONFIANZA JUNTO AL BOTÓN. El envío y la reposición estaban escondidos en un desplegable y al final de la página. ARREGLADO: tres líneas justo debajo de los botones: envío gratis con seguimiento y plazos (2–7 días de confección + 5–15 de entrega), pago seguro con Stripe, reposición o reembolso si llega dañada, con enlace a envíos y devoluciones. Solo se dice lo que ya dicen las políticas.
5. Imágenes: la foto principal ahora carga con prioridad y las demás de forma diferida (menos peso inicial en el móvil). Las fotos propias pesan poco (mediana 75 KB). 633 productos usan fotos alojadas en files.cdn.printful.com y 86 en images-api.printify.com: desde el entorno de pruebas no pude medirlas (red bloqueada). Recomendación: copiarlas a la propia web.
6. Foto en móvil: la foto ocupa menos alto (formato 4:5) para que el precio y las tallas suban un poco.
7. Sin errores de JavaScript en las pruebas; sin desbordes laterales; botón de pago abre el enlace de Stripe correcto en los 10 productos.

## Lo que necesita al dueño (no se ha tocado)
- Aviso de Navidad en todas las páginas: "La entrega para Navidad ya no está garantizada…". Es verdad (plazo total 7–22 días laborables y quedan 11 días laborables), pero frena compras de regalo. Decide si se mantiene, se cambia de redacción o se vende como "regalo de Año Nuevo". No lo he tocado.
- En el pago de Stripe hay que volver a marcar la talla (la web avisa de ello). Se puede evitar con enlaces de pago por talla o con la talla como dato obligatorio en Stripe. Es tema de pagos: no lo toco sin tu permiso.
- Tráfico: 57 visitas de Facebook y 18 de Shanghái. Conviene comprobar qué publicación o anuncio las trae y si es gente real de EE. UU.
- Precios, cupones, enlaces y objetos de Stripe: sin cambios, como se pidió.

## Cuándo volver a mirar
- Dentro de 3–4 días: `data/embudo.json` mostrará `intentos_sin_talla`. Si hay intentos, la talla era la barrera. Si hay clics en comprar y 0 pagos, revisar la página de pago de Stripe.
- Con más de 300 fichas vistas, el motor de embudo ya sacará conclusiones por pieza y por sección.
