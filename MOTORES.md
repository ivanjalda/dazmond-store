# Motores de DAZMOND & Co. — equipo «Maison» (BELLATRIX → RIGEL)

Actualizado 2026-12-09. **80 motores reales**: 52 que ya tenía la web + 28 nuevos del equipo. De los nuevos, 20 empujan ventas o captación de clientes.

Un motor es una función real con un resultado medible (un archivo de `data/` o `equipo/estado/`). Nada de pruebas vacías.

## Motores nuevos del equipo (equipo/m_*.py → equipo/estado/<id>.md)

| # | Motor | Qué hace | Puesto | Fuente | Frecuencia | Ventas | Estado hoy |
|---|---|---|---|---|---|---|---|
| 53 | `alt_imagenes` | Revisa que cada foto de cada página tenga texto alternativo en el idioma de la página (inglés) y mide cuántas fichas ya llevan el alt reescrito. | Escaparate (SEO y catálogo) | p/*/index.html | diario | — | OK |
| 54 | `descripciones_calidad` | Detecta descripciones cortas, repetidas entre productos, cortadas a mitad de frase, en MAYÚSCULAS o con idioma mezclado. | Escaparate (SEO y catálogo) | catálogo | diario | — | OK |
| 55 | `enlaces_internos` | Mide cuántas páginas enlazan a cada ficha y localiza fichas huérfanas (nadie enlaza a ellas) y páginas de búsqueda sin enlaces desde la portada. | Escaparate (SEO y catálogo) | todas las páginas HTML del repositorio | semanal | sí | OK |
| 56 | `feeds_salud` | Valida los catálogos XML (feeds/catalogo-*.xml): campos obligatorios, precios, enlaces a la web propia, imágenes y que coincidan con el catálogo; detecta artículos sin imagen o con precio 0. | Escaparate (SEO y catálogo) | feeds/catalogo-en.xml, catalogo-es.xml | diario | sí | OK |
| 57 | `huecos_palabras_clave` | Cruza categoría × color × género de TU catálogo con las páginas de búsqueda que ya existen y lista las búsquedas de EE. UU. sin página propia (ordenadas por cuántos productos las respaldan). | Escaparate (SEO y catálogo) | catálogo + títulos de shop/, colecciones/ | semanal | sí | OK |
| 58 | `landings_nuevas` | Escribe el borrador completo (título, h1, texto, FAQ y productos reales) de las 5 páginas de búsqueda con más respaldo de catálogo; quedan listas para publicar tras el visto bueno de calidad. | Escaparate (SEO y catálogo) | equipo/estado/huecos_palabras_clave + catálogo | semanal | sí | OK |
| 59 | `llms_robots` | Genera y mantiene /llms.txt (qué es la web, colecciones, políticas y productos destacados) y comprueba que robots.txt deja pasar a Google, Bing y a los rastreadores de asistentes de IA. | Escaparate (SEO y catálogo) | catálogo + config + robots.txt → llms.txt | diario | sí | OK |
| 60 | `merchant_atributos` | Puntúa cada producto por los atributos que exige Google para listados gratuitos (título, descripción, imagen, precio, marca, color, tallas, material, categoría) y lista lo que falta. | Escaparate (SEO y catálogo) | catálogo | diario | sí | OK |
| 61 | `seo_titulos_aplicar` | Aplica en vivo los títulos, descripciones y textos alternativos que reescribió la Dirección (RIGEL) solo si pasan los filtros de calidad (≤65 letras, 70-160, idioma, marca, precio actual, sin repetidos). | Escaparate (SEO y catálogo) | equipo/entrada_rigel/seo_titulos.json + catálogo → data/seo_aplicado.json | diario | sí | OK |
| 62 | `traduccion_paridad` | Comprueba que cada producto tenga nombre y descripción en inglés y en español, que no sean el mismo texto copiado y que cada idioma esté realmente en su idioma. | Escaparate (SEO y catálogo) | catálogo | diario | — | OK |
| 63 | `contacto_marca` | Verifica que en todas las páginas y textos solo aparece el correo de la propia marca (nunca un correo personal de Gmail/Hotmail) y que la dirección postal legal está en las políticas. | Guardia | páginas HTML, assets/app.js, config | diario | — | OK |
| 64 | `secretos_repo` | Busca en todos los archivos del repositorio (público) claves o tokens escritos por error: Stripe, GitHub, Telegram, Brevo, claves privadas; nunca imprime el secreto, solo archivo y tipo. | Guardia | archivos de texto del repositorio | diario | — | OK |
| 65 | `cobro_publico` | Comprueba en cada ficha publicada que existe el botón «Comprar» con enlace seguro de Stripe y que coincide con el del catálogo; deja una prueba legible (data/cobro_publico.json) de que la tienda sí cobra. | Observatorio | p/*/index.html + catálogo | diario | — | OK |
| 66 | `sitemap_cobertura` | Compara sitemap.xml con las páginas reales: fichas que faltan en el mapa, direcciones del mapa que ya no existen, fechas viejas y que robots.txt lo apunte. | Observatorio | sitemap.xml + p/ + robots.txt | diario | — | OK |
| 67 | `telemetria_visitas` | Verifica de punta a punta que la web mide visitas: token de Cloudflare Web Analytics (sin cookies), script cargado en portada y fichas, Firebase y datos recientes; avisa si algo está desconectado. | Observatorio | config analytics + assets/app.js + data/store_analytics.json + medicion | diario | — | OK |
| 68 | `captacion_formulario` | Comprueba que el formulario de suscripción (Brevo) está configurado, que su dirección responde y que aparece en la portada y en las fichas; sin formulario no se captan clientes. | Salón de Ventas | config (newsletter) + páginas + petición al formulario | diario | sí | OK |
| 69 | `creadores_alianzas` | Redacta mensajes personalizados de colaboración (canje de producto o afiliación) por segmento de creador y lista directorios/medios donde pedir inclusión, usando la lista de la Dirección. | Salón de Ventas | catálogo + entrada_rigel (micro_creadores, directorios_alianzas) | semanal | sí | OK |
| 70 | `cro_fichas` | Revisa lo que ve un cliente en cada ficha (botón de comprar visible, precio, tallas, envío, devolución, foto, confianza) y puntúa de 0 a 10; lista las 10 fichas más débiles. | Salón de Ventas | p/*/index.html | diario | sí | OK |
| 71 | `empuje_semana` | Elige los 12 productos que merecen más empuje esta semana: puntuación de atractivo, novedad, foto real, margen y variedad de categorías; los envía a las redes y al correo como lista (no publica). | Salón de Ventas | catálogo + entrada_rigel/empujar_esta_semana.json + medición propia | diario | sí | OK |
| 72 | `fechas_clave` | Calcula cuántos días faltan para cada fecha de compra fuerte en EE. UU. y la fecha límite de pedido para llegar a tiempo (con los plazos reales de confección y entrega de la web). | Salón de Ventas | fecha actual + plazos de envío de la web | diario | sí | OK |
| 73 | `ganchos_tiktok` | Escribe ganchos y guiones de 15 s en inglés para los productos que aún no tienen guion (los de la Dirección se respetan) con los formatos que mejor funcionan: POV, 3 formas de llevarlo, regalo, detrás de cámaras. | Salón de Ventas | catálogo + entrada_rigel/tiktok_reels_ganchos.md | diario | sí | OK |
| 74 | `pagina_404` | Mantiene una página 404 con la marca que, en vez de dejar al cliente en un callejón sin salida, le enseña los productos más fuertes y la tienda (se publica en vivo: es un archivo nuevo y no toca nada existente). | Salón de Ventas | catálogo → 404.html | diario | sí | OK |
| 75 | `paquetes_cruzadas` | Propone «completa el look» y packs de 2 piezas de la misma ocasión comprobando el margen real con la comisión de Stripe (2,9 % + 0,30 $); si el margen no da, propone regalo de envío rápido en lugar de descuento. | Salón de Ventas | catálogo (precio, coste) + entrada_rigel/paquetes_propuestos.json | diario | sí | OK |
| 76 | `pines_pinterest` | Prepara los pines de la semana (tablero, título, descripción con palabra clave, enlace con UTM) con las reglas de la Dirección y el filtro de calidad de fotos; nada se publica sin el aviso de Telegram. | Salón de Ventas | catálogo + entrada_rigel/pinterest_plan.json + data/redes_calidad.json | diario | sí | OK |
| 77 | `precios_coherencia` | Compara cada precio con la mediana de su categoría y con el coste real (Stripe incluido): señala precios atípicos y pérdidas. Solo propone; nunca cambia un precio. | Salón de Ventas | catálogo (precio, coste) | diario | sí | OK |
| 78 | `respuestas_foros` | Prepara respuestas honestas y útiles (con aviso de que somos la marca, sin enlaces forzados) a las preguntas típicas de Reddit/Quora de este sector; las publica una persona. | Salón de Ventas | preguntas tipo del sector + catálogo | semanal | sí | OK |
| 79 | `secuencias_brevo` | Actualiza los borradores de Brevo (bienvenida, carrito abandonado, recompra a 45/90/180 días) con los productos más fuertes de hoy y las condiciones reales de la web; no envía nada. | Salón de Ventas | catálogo + config (cupón, envío) + entrada_rigel | semanal | sí | OK |
| 80 | `utm_canales` | Genera la hoja de enlaces con etiquetas UTM (Pinterest, TikTok, Instagram, correo, foros, creadores) para los 20 productos más fuertes: así Cloudflare y las medidas saben de dónde viene cada visita. | Salón de Ventas | catálogo | semanal | sí | OK |

## Motores que ya tenía la web (scripts/)

| # | Motor | Qué hace | Estado |
|---|---|---|---|
| 1 | `accesibilidad.py` | DAZMOND — Accesibilidad (diario). Solo REVISA y PROPONE: nunca cambia el diseño por su cuenta.  Mira:   1. Contraste (fórmula WCAG 2.x) de los colores | activo |
| 2 | `ai_vision.py` | DAZMOND & Co. — Lector de fotos con inteligencia artificial (Gemini, capa gratuita).  Mira las fotos de un producto y devuelve:   - qué es cada foto:  | activo |
| 3 | `aprobaciones.py` | AVISOS Y BOTONES DEL DUEÑO EN TELEGRAM.  PRODUCTOS (tipo «prod») · Cuando el control de calidad aprueba un producto, NO lo publica: te lo manda por Te | activo |
| 4 | `asistente.py` | ASISTENTE de la tienda por Telegram. Es la "voz" de todos los motores (médico, curador, mejora diaria, mejora de la web, reunión semanal, informe). Le | activo |
| 5 | `auditoria_externa.py` | DAZMOND & Co. — Auditoría automática de lo que se publica FUERA de la web (solo Python estándar).  Revisa cada día/hora, antes de que lo lean Google,  | activo |
| 6 | `autonomous_store_engine.py` | DAZMOND & Co. — Motor autónomo de la tienda (solo Python estándar, sin instalar nada).  Qué hace cada vez que se ejecuta (GitHub Actions lo lanza cada | activo |
| 7 | `brand_reel.py` | Vídeo de marca vertical (Reels / TikTok / Shorts) hecho solo, con FFmpeg.  Mezcla, en unos 15 segundos:   1. Tres planos de vídeo de stock gratuitos ( | activo |
| 8 | `calidad.py` | CONTROL DE CALIDAD DAZMOND — ningún producto nuevo sale a la venta sin pasar por aquí.  Cada producto nuevo (creado por la fábrica en Printify o impor | activo |
| 9 | `coleccion_diaria.py` | COLECCIÓN DIARIA DAZMOND — cada día crea estampados NUEVOS de la casa (sin IA, gratis, nunca se bloquea) y los reparte por TODAS las familias: ropa (f | activo |
| 10 | `colecciones.py` | DAZMOND & Co. — Motor de colecciones por color, estilo y ocasión (solo Python estándar).  Dentro del motor de escaparates (cada hora) genera páginas p | activo |
| 11 | `competencia.py` | Motor n.º 5: MEJORA DIARIA CON ESTUDIO DE LA COMPETENCIA (solo DAZMOND).  Una vez al día lee 2-3 páginas PÚBLICAS de la competencia real en EE. UU. (r | activo |
| 12 | `curador.py` | CURADOR de la tienda (cada hora, antes del médico). Es el "jefe de sala" que deja cada sección perfecta:   1. Cada prenda en SU sección, según el TIPO | activo |
| 13 | `daily_fashion_mailer.py` | DAZMOND & Co. — Correo diario de novedades (solo Python estándar).  Envía una vez al día, a través de Brevo (plan gratuito), una campaña a cada lista: | activo |
| 14 | `daily_report.py` | DAZMOND & Co. — Informe diario para ti por Telegram (solo Python estándar).  Cada mañana te llega:   - ventas e ingresos de ayer y de los últimos 30 d | activo |
| 15 | `design_factory.py` | DAZMOND & Co. — Fábrica de productos a partir de tus diseños.  Tú solo pones el diseño: - lo subes a la carpeta disenos/ o - lo mandas al bot de Teleg | activo |
| 16 | `design_studio.py` | DAZMOND & Co. — Estudio de diseño automático (gratis: solo Python + Pillow).  Cada día crea diseños ORIGINALES de la casa y los deja en la carpeta dis | activo |
| 17 | `director.py` | DIRECTOR DE DAZMOND® (v1) — el jefe de los motores de DAZMOND, conectado con YARVIS.  Qué hace (solo Python estándar, gratis): 1. Lee el estado real d | activo |
| 18 | `doctor.py` | Motor de mantenimiento ("el médico de la tienda"). Se ejecuta cada hora, al final de todo.  Revisa la tienda entera, ARREGLA SOLO lo que se puede arre | activo |
| 19 | `embudo.py` | MOTOR DE EMBUDO Y CONVERSIÓN DAZMOND® — cifras reales, sin datos personales, sin tocar precios.  Cada día (y cada hora si lo llama el médico, sin prob | activo |
| 20 | `enlaces_pago.py` | DAZMOND — Revisor de enlaces de pago. Cada día. SOLO LEE de Stripe (únicamente peticiones GET).  Para cada producto a la venta comprueba, con la clave | activo |
| 21 | `enlaces_rotos.py` | DAZMOND — Enlaces rotos (cada hora, justo después de crear las páginas).  Recorre las páginas generadas (portada, p/, shop/, tienda/, policies/, conta | activo |
| 22 | `fabrica_printful.py` | FÁBRICA DIARIA EN PRINTFUL — crea sola productos nuevos de DAZMOND en Printful cada día.  · Una vez al día coge un diseño de logo de la carpeta diseno | activo |
| 23 | `feeds_and_pages.py` | DAZMOND & Co. — Escaparates gratis en todas partes (solo Python estándar).  Genera solo, cada hora:   1. Una página propia para cada pieza:  /p/<códig | activo |
| 24 | `guias_regalo.py` | DAZMOND & Co. — Motor de guías de regalo y temporadas (solo Python estándar).  Cada día (dentro del motor de escaparates, que sale cada hora) genera p | activo |
| 25 | `guias_tallas.py` | DAZMOND & Co. — Guías de tallas (centímetros y pulgadas) con datos REALES.  Qué hace (una vez al día, con límite por vuelta y caché):   1. Normaliza l | activo |
| 26 | `imagen_lujo.py` | MOTOR DE IMAGEN DE NIVEL LUJO — DAZMOND & Co. (cada hora, después del curador).  Pone una NOTA DE ATRACTIVO (0-10) a la foto principal de cada product | activo |
| 27 | `indexnow.py` | AVISO DIARIO A BING (y Yandex, Seznam, Naver) con IndexNow — gratis y sin cuenta.  Cada día manda las direcciones nuevas o cambiadas de dazmond.com pa | activo |
| 28 | `informe_diario.py` | INFORME DIARIO por Telegram (una vez al día, a partir de las 21:00 hora de España), al bot de CADA marca.  Cuenta en un solo mensaje todo lo que pasó  | activo |
| 29 | `journal.py` | DAZMOND & Co. — THE DAZMOND JOURNAL (motor de artículos de estilo, solo Python estándar).  Una vez a la semana (los lunes) escribe un artículo útil pa | activo |
| 30 | `margen.py` | MOTOR DE MARGEN REAL — DAZMOND & Co. (una vez al día, solo lectura de datos propios).  Para cada pieza a la venta calcula el beneficio neto real con e | activo |
| 31 | `marketplaces.py` | DAZMOND & Co. — Motor diario de fichas para plataformas de venta (solo Python estándar).  Cada día toma el catálogo real a la venta (data/products.jso | activo |
| 32 | `medicion.py` | MEDICIÓN COMERCIAL DAZMOND® (v2) — cifras reales, sin datos personales.  Cada hora:   1. Lee de Firebase lo que cuenta la web (stats/m2_AAAAMMDD), sep | activo |
| 33 | `mejora_diaria.py` | Motor de mejora diaria. Se ejecuta en cada pasada horaria, pero trabaja UNA vez al día.  Cada día:   1. Mide la tienda: productos en la web, novedades | activo |
| 34 | `mejora_web.py` | Motor de MEJORA DE LA WEB (una vez al día). Distinto del médico (que busca y arregla errores).  Cada día un "director de tienda" de IA mira los datos  | activo |
| 35 | `meta_publisher.py` | DAZMOND — Publicación automática en Instagram (@dazmondco) y en la página de Facebook.  Se ejecuta cada hora junto a la tienda, pero solo publica en l | activo |
| 36 | `order_router.py` | DAZMOND & Co. — Pedidos automáticos (solo Python estándar). Se ejecuta cada hora.    1. Mira en Stripe las compras pagadas de los últimos 3 días.   2. | activo |
| 37 | `precios_competencia.py` | Motor semanal de PRECIOS DE LA COMPETENCIA (solo DAZMOND) - punto 34 del plan.  Cada lunes (el día se comprueba aquí dentro; el workflow lo llama a di | activo |
| 38 | `publicar_redes.py` | PUBLICACIÓN AUTOMÁTICA EN REDES CON REVISIÓN Y BOTÓN DE CANCELAR — capa delante de meta_publisher.py.  Regla del dueño (Instagram y Facebook):   1. Un | activo |
| 39 | `rescate_fotos.py` | MOTOR DE RESCATE DE FOTOS — DAZMOND & Co. (cada hora, justo después de la imagen de lujo).  Las piezas que imagen_lujo.py oculta (archived = "imagen") | activo |
| 40 | `retirada.py` | RETIRADA AUTOMÁTICA CON VETO — DAZMOND & Co. (la llama la limpieza del motor de la tienda cada hora).  Retira (oculta, sin borrar: archived = "sin ven | activo |
| 41 | `reunion.py` | Reunión automática de dirección (una vez por semana, los lunes; o si han pasado 7 días).  Un "comité" de IA (director creativo, marketing, ventas y at | activo |
| 42 | `revision_redes.py` | MOTOR DE REVISIÓN de las publicaciones de redes (Instagram y Facebook) — solo Python estándar.  Antes de que una publicación te llegue a Telegram o sa | activo |
| 43 | `secciones.py` | MOTOR DE SECCIONES DAZMOND — cada producto en su sitio (hombre / mujer).  · Mira la foto de cada calzado y prenda que está a la vez en HOMBRE y MUJER  | activo |
| 44 | `seguimiento_pedidos.py` | SEGUIMIENTO DE PEDIDOS DAZMOND — después de la venta, todo solo.  Cada hora mira los pedidos pagados de los últimos 30 días que ya se mandaron al tall | activo |
| 45 | `seo_fichas.py` | DAZMOND — SEO de fichas y páginas de búsqueda (diario).  Revisa las fichas /p/ y las páginas /shop/ y /tienda/:   título (≤ 65 letras), descripción (7 | activo |
| 46 | `social_media_factory.py` | DAZMOND & Co. — Fábrica diaria de contenido para redes (Python estándar + FFmpeg).  Cada día prepara, en español y en inglés:   - Un vídeo vertical 9: | activo |
| 47 | `social_studio.py` | Estudio de imagen para redes (DAZMOND · DPF · Valmont).  Convierte la foto de un producto en una pieza "de campaña" al estilo de las grandes casas: -  | activo |
| 48 | `telegram_inbox.py` | DAZMOND & Co. — Buzón del bot de Telegram (solo Python estándar).  Desde el móvil, le mandas al bot:    1) PRODUCTOS de POPCUSTOMS, Inkpod o InterestP | activo |
| 49 | `tendencias.py` | DAZMOND & Co. — Motor de tendencias diario.  Una vez al día pregunta a Gemini (con su búsqueda de Google si la clave la admite) qué se ve en la tempor | activo |
| 50 | `velocidad_web.py` | DAZMOND — Velocidad de la web (diario; PageSpeed solo los lunes).  1) Cada día mide EN LOCAL el peso de index.html, assets/app.js, assets/style.css y  | activo |
| 51 | `vigia_web.py` | DAZMOND — Vigía de la web: mira dazmond.com DESDE FUERA, como lo haría un cliente. Cada hora.  No duplica al médico ni al vigilante (ellos miran los a | activo |
| 52 | `vigilante.py` | DAZMOND — Vigilante: revisa la tienda cada hora y CORRIGE solo lo que puede arreglar con seguridad.  Se ejecuta después del motor de la tienda y antes | activo |

Los motores «apagado», «heredado» o «parado» no cuentan para los 80.

— Maison · Dirección del equipo, equipo de BELLATRIX (DAZMOND)
