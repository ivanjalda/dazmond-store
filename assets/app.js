/* DAZMOND & Co. — Tienda (JavaScript sin dependencias) */
(function () {
  'use strict';

  /* ---------- Guardado local seguro ---------- */
  const store = {
    get(k, d) { try { const v = localStorage.getItem(k); return v ? JSON.parse(v) : d; } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* sin almacenamiento */ } }
  };

  /* ---------- Textos ES / EN ---------- */
  const T = {
    es: {
      topbar: 'Envío gratis con seguimiento · Reposición gratis si llega dañada · Pago seguro', top_trust: 'Envío gratis con seguimiento · Reposición gratis si llega dañada',
      colors: 'colores', color: 'Color',
      hero_eyebrow: 'Casa de moda americana · Registrada en EE. UU.',
      tr1_t: 'Envío gratis', tr1_d: 'En todos los pedidos, con seguimiento',
      tr2_t: 'Hecho para ti', tr2_d: 'Cada pieza se confecciona bajo pedido',
      tr3_t: 'Pago seguro', tr3_d: 'Tarjeta y monederos digitales con Stripe',
      tr4_t: 'Marca registrada ®', tr4_d: 'DAZMOND & Co. · Registro EE. UU. nº 8.505.796',
      hero_title: 'DAZMOND & Co.',
      hero_text: 'Diseños originales de DAZMOND, impresos y confeccionados bajo pedido para ti, con envío gratis y seguimiento.',
      hero_cta: 'Descubrir la colección',
      private_eyebrow: 'Colección Privada', private_title: 'Dos universos, una firma',
      men: 'Hombre', women: 'Mujer', explore: 'Explorar',
      couture_eyebrow: 'Hecho bajo pedido', couture_title: 'El lujo que se crea para ti',
      p1_t: 'Confección Bajo Demanda', p1_d: 'Cada pieza se produce solo cuando la pides. Sin excedentes, sin prisas, con mimo en cada detalle.',
      p2_t: 'Diseños Propios', p2_d: 'Estampados y diseños creados por la casa DAZMOND, impresos bajo pedido por nuestros talleres asociados.',
      p3_t: 'Experiencia VIP', p3_d: 'Atención personal, envío internacional con seguimiento y pago protegido de principio a fin.',
      shoes_eyebrow: 'Calzado', shoes_title: 'Calzado de diseño bajo pedido',
      shoes_text: 'Botas, zapatos elegantes y zapatillas producidos bajo pedido para hombre y mujer. Diseño de autor, acabados cuidados y una pisada que se reconoce.',
      shoes_cta: 'Ver calzado', featured: 'Las piezas más deseadas',
      tb1_t: 'Envío gratuito', tb1_d: 'Sin mínimos, en todos los pedidos',
      tb2_t: 'Pago seguro y cifrado', tb2_d: 'Procesado por Stripe',
      tb3_t: 'Hecho por encargo', tb3_d: 'Diseño de autor confeccionado bajo pedido',
      tb4_t: 'Atención personalizada', tb4_d: 'Escríbenos antes y después de comprar',
      sub_prem_t: 'Círculo Privé · Próximamente', sub_prem_d: 'Membresía de pago con ventajas exclusivas. Únete gratis hoy y te avisaremos.',
      sub_eyebrow: 'Círculo DAZMOND', sub_title: 'Acceso anticipado a lanzamientos exclusivos',
      sub_text: 'Recibe las novedades de la casa antes que nadie.', sub_ph: 'Tu correo electrónico', sub_btn: 'Unirme',
      sub_ok: 'Gracias. Ya formas parte del Círculo DAZMOND.', sub_soon: 'La suscripción estará disponible muy pronto.',
      f_house: 'La Maison', f_identity: 'La Identidad', f_campaigns: 'Campañas y Publicidad', f_decor: 'Decor & Lifestyle',
      f_help: 'Ayuda', f_account: 'Mi cuenta', f_legal: 'Legal',
      l_aviso: 'Aviso legal', l_privacidad: 'Privacidad', l_terminos: 'Términos y condiciones', l_cookies: 'Cookies',
      l_envios: 'Envíos', l_devoluciones: 'Devoluciones',
      search_ph: 'Buscar en DAZMOND & Co.', cart: 'Tu selección', cart_empty: 'Tu selección está vacía.',
      total: 'Total', checkout: 'Pagar de forma segura', pay_item: 'Pagar esta pieza',
      multi_note: 'Cada pieza se paga en su propia página segura de Stripe.',
      fx_note: 'El cobro se realiza en USD. El importe en EUR es orientativo.',
      add: 'Añadir a mi selección', buy: 'Comprar ahora', added: 'Añadido a tu selección',
      size: 'Talla', choose_size: 'Elige tu talla', as_ship: 'Envío con seguimiento gratis · lista en 2–7 días y entrega en 5–15 días laborables', as_pay: 'Pago seguro con Stripe · tarjeta y carteras digitales', as_care: '¿Llega dañada o defectuosa? Reposición gratis o reembolso completo', as_more: 'Ver envíos y devoluciones', sb_free: 'Envío con seguimiento gratis', size_conf: 'En el pago seguro vuelves a marcar la misma talla.', soon: 'Disponible muy pronto',
      look: 'Completa el Look', all: 'Ver todo', availability: 'Disponibilidad', any: 'Todas',
      instock: 'Disponible', price: 'Precio', min: 'Mín.', max: 'Máx.', sort: 'Ordenar por',
      s_featured: 'Destacados', s_low: 'Precio: menor a mayor', s_high: 'Precio: mayor a menor', s_new: 'Novedades',
      empty: 'Muy pronto llegarán nuevas piezas a esta sección.', results: 'piezas',
      tr1: '✦ Confección bajo demanda', tr2: '✦ Envío internacional con seguimiento', tr3: '✦ Pago 100 % seguro con Stripe',
      account: 'Mi Cuenta', favs: 'Mis Favoritos', no_favs: 'Aún no has guardado favoritos. Pulsa ♡ en cualquier pieza.',
      or_mail: 'o con tu correo', optin: 'Quiero recibir novedades y ofertas exclusivas por correo (puedes darte de baja cuando quieras).', email: 'Correo electrónico', pass: 'Contraseña (mínimo 6)', enter: 'Entrar', create: 'Crear cuenta',
      forgot: 'He olvidado mi contraseña', reset_ok: 'Te hemos enviado un correo para crear una contraseña nueva.', need_mail: 'Escribe tu correo primero.',
      e_wrong: 'Correo o contraseña incorrectos.', e_used: 'Ese correo ya tiene cuenta: pulsa Entrar.', e_weak: 'La contraseña debe tener al menos 6 caracteres.', e_mail: 'Ese correo no es válido.',
      login: 'Iniciar sesión con Google', logout: 'Cerrar sesión', guest: 'Puedes comprar sin registrarte. Si inicias sesión, tus favoritos te acompañan en todos tus dispositivos.',
      local_favs: 'Tus favoritos se guardan en este dispositivo.', hello: 'Bienvenido/a',
      orders_note: 'Tras cada compra recibirás el recibo y el seguimiento en tu correo.',
      thanks_t: 'Gracias por tu compra', thanks_d: 'Hemos recibido tu pedido. En breve recibirás la confirmación por correo electrónico.',
      back: 'Volver a la tienda',
      b_top1: 'Nº 1 en Ventas', b_bestseller: 'Más vendido', b_lowstock: 'Pocas unidades disponibles', b_hot: 'Alta demanda', b_new: 'Novedad',
      secure: 'Pago 100 % seguro', more: 'Ver más piezas', sub_gift: 'Únete y recibe un {n} % de regalo en tu primera compra.', cookie_t: 'Usamos analítica para entender qué piezas gustan más y mejorar la tienda. ¿Nos lo permites?', accept: 'Aceptar', reject: 'Rechazar', until: 'Hasta el', gifts: 'Selección de regalos', offers_t: 'La selección de la campaña', view_all: 'Ver toda la selección', men_cta: 'Descubrir Hombre', women_cta: 'Descubrir Mujer',
      d_make: 'Detalles de confección', d_guide: 'Guía de tallas y cómo medirte',
      g_unit: 'Unidades', g_size: 'Talla', g_both: 'Medidas en centímetros y pulgadas. En piezas hechas bajo pedido es normal una pequeña variación.',
      g_body: 'Medidas del cuerpo: compáralas con las tuyas.', g_garment: 'Medidas de la prenda. Si prefieres un ajuste holgado, elige la talla mayor.',
      how_t: 'Cómo medirte', how_tip: 'Usa una cinta métrica flexible, sobre ropa ligera, sin apretar. Si dudas entre dos tallas, elige la mayor para un ajuste cómodo.',
      how_chest: 'Pecho: rodea con la cinta la parte más ancha del pecho, por debajo de las axilas y por la espalda. Mantenla recta y ajustada, sin apretar.',
      how_waist: 'Cintura: mide alrededor de tu cintura natural, la parte más estrecha del torso, normalmente justo encima del ombligo. Respira con normalidad.',
      how_hip: 'Cadera: mide alrededor de la parte más ancha de la cadera y los glúteos, con los pies juntos.',
      how_length: 'Largo: extiende en plano una prenda parecida que ya tengas y mide desde el punto más alto del hombro (o desde la cintura, en pantalones y faldas) hasta el bajo.',
      how_foot: 'Pie: apoya el pie en un folio pegado a una pared, marca el dedo más largo y el talón, y mide la distancia entre las dos marcas. Mide los dos pies y usa el mayor.',
      how_shoulder: 'Hombros: mide de la punta de un hombro a la del otro por la parte alta de la espalda.',
      how_sleeve: 'Manga: con el brazo ligeramente doblado, mide desde la punta del hombro hasta la muñeca.',
      how_inseam: 'Entrepierna: mide desde la parte alta del interior del muslo hasta el tobillo.',
      fit_t: 'Encuentra mi talla', fit_help: 'Escribe tu medida y te marcamos la talla.', fit_calc: 'Calcular mi talla',
      fit_res: 'Tu talla recomendada', fit_marked: 'Ya está marcada arriba.', fit_nobtn: 'Elígela entre las tallas disponibles.',
      fit_between: 'Estás entre las tallas {a} y {b}. Mira la guía de tallas: la {a} es más ajustada y la {b} más holgada.',
      fit_diff: 'Tus medidas apuntan a tallas distintas ({l}). Mira la guía de tallas para decidir.',
      fit_below: 'Tu medida es menor que la talla más pequeña de la guía. Escríbenos y te ayudamos.',
      fit_above: 'Tu medida es mayor que la talla más grande de la guía. Escríbenos y te ayudamos.',
      fit_bad: 'Revisa el número que has escrito.', fit_see: 'Ver la guía de tallas',
      fit_none_t: '¿Dudas con la talla?', fit_none: 'Todavía no tenemos la tabla de medidas de esta pieza. Mídete como se explica en «Cómo medirte» y escríbenos tu medida: te decimos la talla.',
      fit_ask: 'Escríbenos tu medida', fit_mail: 'Ayuda con la talla', d_ship: 'Envío y devoluciones', d_ship_t: 'Confección en 2–7 días laborables y envío internacional con seguimiento en 5–15 días laborables. Devolución o reposición gratuita si la pieza llega defectuosa.', d_material: 'Material', d_color: 'Color', d_made: 'Confeccionada bajo demanda, solo para ti.', zoom: 'Toca la imagen para ampliarla', camp_off: 'Ahora no hay ninguna campaña activa.'
    },
    en: {
      topbar: 'Free tracked shipping · Free replacement if it arrives damaged · Secure checkout', top_trust: 'Free tracked shipping · Free replacement if damaged',
      colors: 'colours', color: 'Colour',
      hero_eyebrow: 'American fashion house · Registered in the USA',
      tr1_t: 'Free shipping', tr1_d: 'On every order, with tracking',
      tr2_t: 'Made for you', tr2_d: 'Every piece is made to order',
      tr3_t: 'Secure checkout', tr3_d: 'Card and digital wallets via Stripe',
      tr4_t: 'Registered trademark ®', tr4_d: 'DAZMOND & Co. · U.S. Reg. No. 8,505,796',
      hero_title: 'DAZMOND & Co.',
      hero_text: 'Original DAZMOND designs, printed and made to order for you, with free tracked shipping.',
      hero_cta: 'Discover the collection',
      private_eyebrow: 'Private Collection', private_title: 'Two worlds, one signature',
      men: 'Men', women: 'Women', explore: 'Explore',
      couture_eyebrow: 'Made to Order', couture_title: 'Luxury created for you',
      p1_t: 'Made to Order', p1_d: 'Every piece is produced only when you order it. No overstock, no rush, care in every detail.',
      p2_t: 'Original Designs', p2_d: 'Prints and designs created by the DAZMOND house, printed to order by our production partners.',
      p3_t: 'VIP Experience', p3_d: 'Personal attention, international tracked shipping and protected payment from start to finish.',
      shoes_eyebrow: 'Footwear', shoes_title: 'The Art of Made-to-Order Footwear',
      shoes_text: 'Boots, dress shoes and sneakers produced to order for men and women. Signature design, refined finishes and a step that stands out.',
      shoes_cta: 'Shop footwear', featured: 'The most coveted pieces',
      tb1_t: 'Free shipping', tb1_d: 'No minimum, on every order',
      tb2_t: 'Secure, encrypted checkout', tb2_d: 'Processed by Stripe',
      tb3_t: 'Made to order', tb3_d: 'Designer pieces made when you order them',
      tb4_t: 'Personal service', tb4_d: 'Write to us before and after you buy',
      sub_prem_t: 'Privé Circle · Coming soon', sub_prem_d: 'Paid membership with exclusive benefits. Join free today and we will let you know.',
      sub_eyebrow: 'The DAZMOND Circle', sub_title: 'Early access to exclusive releases',
      sub_text: 'Be the first to hear about new arrivals from the house.', sub_ph: 'Your email address', sub_btn: 'Join',
      sub_ok: 'Thank you. You are now part of the DAZMOND Circle.', sub_soon: 'Subscriptions will open very soon.',
      f_house: 'The Maison', f_identity: 'Our Identity', f_campaigns: 'Campaigns & Advertising', f_decor: 'Decor & Lifestyle',
      f_help: 'Help', f_account: 'My account', f_legal: 'Legal',
      l_aviso: 'Legal notice', l_privacidad: 'Privacy', l_terminos: 'Terms & conditions', l_cookies: 'Cookies',
      l_envios: 'Shipping', l_devoluciones: 'Returns',
      search_ph: 'Search DAZMOND & Co.', cart: 'Your selection', cart_empty: 'Your selection is empty.',
      total: 'Total', checkout: 'Secure checkout', pay_item: 'Pay for this piece',
      multi_note: 'Each piece is paid on its own secure Stripe page.',
      fx_note: 'You are charged in USD. EUR amounts are approximate.',
      add: 'Add to my selection', buy: 'Buy now', added: 'Added to your selection',
      size: 'Size', choose_size: 'Choose your size', as_ship: 'Free tracked shipping · made in 2–7 days, delivered in 5–15 business days', as_pay: 'Secure checkout by Stripe · cards and digital wallets', as_care: 'Damaged or defective? Free replacement or full refund', as_more: 'See shipping and returns', sb_free: 'Free tracked shipping', size_conf: 'Select the same size again at secure checkout.', soon: 'Available very soon',
      look: 'Complete the Look', all: 'View all', availability: 'Availability', any: 'All',
      instock: 'In stock', price: 'Price', min: 'Min', max: 'Max', sort: 'Sort by',
      s_featured: 'Featured', s_low: 'Price: low to high', s_high: 'Price: high to low', s_new: 'Newest',
      empty: 'New pieces are arriving in this section very soon.', results: 'pieces',
      tr1: '✦ Made to order', tr2: '✦ International tracked shipping', tr3: '✦ 100% secure checkout by Stripe',
      account: 'My Account', favs: 'My Favorites', no_favs: 'No favorites yet. Tap ♡ on any piece.',
      or_mail: 'or with your email', optin: 'Send me news and exclusive offers by email (unsubscribe anytime).', email: 'Email', pass: 'Password (6+ characters)', enter: 'Sign in', create: 'Create account',
      forgot: 'I forgot my password', reset_ok: 'We have sent you an email to set a new password.', need_mail: 'Type your email first.',
      e_wrong: 'Wrong email or password.', e_used: 'That email already has an account: press Sign in.', e_weak: 'The password needs at least 6 characters.', e_mail: 'That email is not valid.',
      login: 'Sign in with Google', logout: 'Sign out', guest: 'You can shop without an account. Sign in to keep your favorites on all your devices.',
      local_favs: 'Your favorites are saved on this device.', hello: 'Welcome',
      orders_note: 'After each purchase you will receive your receipt and tracking by email.',
      thanks_t: 'Thank you for your order', thanks_d: 'We have received your order. You will receive an email confirmation shortly.',
      back: 'Back to the store',
      b_top1: 'No. 1 Best Seller', b_bestseller: 'Best Seller', b_lowstock: 'Low stock', b_hot: 'In high demand', b_new: 'New',
      secure: '100% secure payment', more: 'Show more pieces', sub_gift: 'Join and get {n}% off your first order.', cookie_t: 'We use analytics to understand which pieces you love and improve the store. May we?', accept: 'Accept', reject: 'Decline', until: 'Until', gifts: 'The gift selection', offers_t: 'The campaign selection', view_all: 'View the full selection', men_cta: 'Discover Men', women_cta: 'Discover Women',
      d_make: 'Tailoring details', d_guide: 'Size guide & how to measure',
      g_unit: 'Units', g_size: 'Size', g_both: 'Measurements in centimetres and inches. A small variation is normal in made-to-order pieces.',
      g_body: 'Body measurements: compare them with your own.', g_garment: 'Garment measurements. If you prefer a relaxed fit, choose the larger size.',
      how_t: 'How to measure', how_tip: 'Use a flexible measuring tape over light clothing, snug but not tight. If you are between two sizes, choose the larger one for a comfortable fit.',
      how_chest: 'Chest: wrap the tape around the fullest part of your chest, under your armpits and across your shoulder blades. Keep it level and snug, not tight.',
      how_waist: 'Waist: measure around your natural waistline, the narrowest part of your torso, usually just above the belly button. Breathe normally.',
      how_hip: 'Hips: measure around the fullest part of your hips and seat, keeping your feet together.',
      how_length: 'Length: lay a similar piece you already own flat and measure from the highest point of the shoulder (or the waistband, for pants and skirts) down to the hem.',
      how_foot: 'Foot: stand on a sheet of paper against a wall, mark your longest toe and your heel, and measure the distance between the marks. Measure both feet and use the larger.',
      how_shoulder: 'Shoulders: measure from the tip of one shoulder to the other across the upper back.',
      how_sleeve: 'Sleeve: with your arm slightly bent, measure from the tip of the shoulder to the wrist.',
      how_inseam: 'Inseam: measure from the top of your inner thigh down to the ankle.',
      fit_t: 'Find my size', fit_help: 'Enter your measurement and we will select your size.', fit_calc: 'Find my size',
      fit_res: 'Your recommended size', fit_marked: 'It is already selected above.', fit_nobtn: 'Pick it from the available sizes.',
      fit_between: 'You are between sizes {a} and {b}. Check the size guide: {a} is closer-fitting and {b} is roomier.',
      fit_diff: 'Your measurements point to different sizes ({l}). Check the size guide to decide.',
      fit_below: 'Your measurement is below our smallest size in the guide. Write to us and we will help.',
      fit_above: 'Your measurement is above our largest size in the guide. Write to us and we will help.',
      fit_bad: 'Please check the number you entered.', fit_see: 'See the size guide',
      fit_none_t: 'Unsure about your size?', fit_none: 'We do not have a measurement chart for this piece yet. Measure yourself as shown in "How to measure" and send us your measurement: we will tell you your size.',
      fit_ask: 'Send us your measurement', fit_mail: 'Size help', d_ship: 'Shipping & returns', d_ship_t: 'Made in 2–7 business days and shipped internationally with tracking in 5–15 business days. Free replacement or refund if your piece arrives defective.', d_material: 'Material', d_color: 'Colour', d_made: 'Made to order, just for you.', zoom: 'Tap the image to zoom in', camp_off: 'There is no active campaign right now.'
    }
  };

  /* ---------- Estado ---------- */
  const S = {
    lang: store.get('dz_lang', null),
    cur: store.get('dz_cur', null),
    cfg: {}, catalog: { menus: [] }, products: [], byId: {}, camp: { active: false },
    favs: store.get('dz_favs', []), cart: store.get('dz_cart', []),
    user: null, db: null
  };
  const $ = (s, el) => (el || document).querySelector(s);
  const $$ = (s, el) => Array.from((el || document).querySelectorAll(s));
  const t = k => (T[S.lang] && T[S.lang][k]) || T.es[k] || k;
  /* color en el idioma de la persona (color_en / color_es los rellena scripts/traducciones.py; si no existen, el color de siempre) */
  const colorTxt = q => (q && (q['color_' + S.lang] || q.color)) || '';
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const L = o => (o && (o[S.lang] || o.es)) || '';
  const app = $('#app');
  const BASE = window.DZ_BASE || '';
  const abs = u => (!u || /^(https?:|data:)/.test(u)) ? u : BASE + u;

  /* ---------- Precios y divisa ---------- */
  function rate() { return S.cur === 'EUR' ? (S.cfg.fx && S.cfg.fx.EUR) || 0.92 : 1; }
  function money(usd) {
    const v = usd * rate();
    return new Intl.NumberFormat(S.cur === 'USD' ? 'en-US' : (S.lang === 'es' ? 'es-ES' : 'en-IE'),
      S.cur === 'USD'  /* en dólares, el precio exacto que cobra Stripe y que ve Google ($63.99) */
        ? { style: 'currency', currency: 'USD', minimumFractionDigits: 2, maximumFractionDigits: 2 }
        : { style: 'currency', currency: S.cur, maximumFractionDigits: 0 }).format(S.cur === 'USD' ? v : Math.round(v));
  }

  const imgs = p => (p.display_images || p.images || (p.img ? [p.img] : [])).map(abs);
  const plink = p => p.page ? `${BASE}p/${p.id}/` : `${BASE ? BASE : ''}#/p/${p.id}`;
  const priceNow = p => (p.offer ? p.offer.price_usd : p.price_usd);
  function priceHTML(p) {
    if (!p.price_usd) return t('soon');
    if (p.offer && p.offer.ref_price_usd) return `${money(p.offer.price_usd)}<s>${money(p.offer.ref_price_usd)}</s><span class="pct">−${p.offer.pct}%</span>`;
    if (p.offer) return money(p.offer.price_usd); // sin precio de referencia válido: solo el precio real, sin tachado
    return money(p.price_usd);
  }
  function fdate(iso) {
    try { return new Date(iso + 'T12:00:00').toLocaleDateString(S.lang === 'es' ? 'es-ES' : 'en-US', { day: 'numeric', month: 'long' }); } catch (e) { return iso; }
  }

  /* ---------- Carga de datos ---------- */
  async function getJSON(url, d) {
    try { const r = await fetch(url, { cache: 'no-cache' }); return r.ok ? await r.json() : d; } catch (e) { return d; }
  }

  async function init() {
    const [cfg, catalog, prod, camp] = await Promise.all([
      getJSON(BASE + 'data/config.json', {}), getJSON(BASE + 'data/catalog.json', { menus: [] }), getJSON(BASE + 'data/index.json', null).then(x => x || getJSON(BASE + 'data/products.json', { products: [] })),
      getJSON(BASE + 'data/campaign.json', { active: false })
    ]);
    S.cfg = cfg; S.catalog = catalog; S.camp = camp || { active: false };
    S.products = (prod.products || []).slice().sort((a, b) => (a.rank || 999) - (b.rank || 999));
    S.byCg = {};
    S.products.forEach(p => { S.byId[p.id] = p; const k = p.cg || p.id; (S.byCg[k] = S.byCg[k] || []).push(p); });
    try {  // enlaces de Google Shopping: ?lang=en&cur=USD (solo para esa visita, no se guarda)
      const q = new URLSearchParams(location.search);
      if (['es', 'en'].includes(q.get('lang'))) S.lang = q.get('lang');
      if (['USD', 'EUR'].includes(q.get('cur'))) S.cur = q.get('cur');
    } catch (e) {}
    if (!S.lang) S.lang = (navigator.language || 'es').toLowerCase().startsWith('es') ? 'es' : (cfg.default_lang || 'en');
    if (!S.cur) {  /* euros solo para quien está en Europa; en EE. UU. (también en español, p. ej. Miami) siempre dólares */
      let tz = ''; try { tz = Intl.DateTimeFormat().resolvedOptions().timeZone || ''; } catch (e) {}
      S.cur = /^Europe\//.test(tz) ? 'EUR' : (cfg.default_currency || 'USD');
    }
    S.plazo = await getJSON(BASE + 'data/plazos.json', null);
    bindUI(); applyStatic(); renderPlazo(); renderNav(); route(); updateCounts(); initFirebase(); initAnalytics(); MED.start(); MED.page(); initAviso();
    /* Las fichas generadas no traen chat.js: se carga aquí el Concierge si todavía no está */
    if (!window.__dzConcierge) loadScript(BASE + 'assets/chat.js').catch(() => {});
  }

  /* ---------- Textos fijos y botones ---------- */
  function applyStatic() {
    document.documentElement.lang = S.lang;
    $$('[data-i18n]').forEach(el => { el.textContent = t(el.dataset.i18n); });
    $$('[data-i18n-ph]').forEach(el => { el.placeholder = t(el.dataset.i18nPh); });
    $('#langBtn').innerHTML = S.lang === 'es' ? '<b>ES</b> | EN' : 'ES | <b>EN</b>';
    $('#curBtn').textContent = S.cur === 'EUR' ? 'EUR €' : 'USD $';
    const cc = (S.cfg.coupons || []).find(x => x.for === 'subscribers' && x.created);
    if (cc) $('[data-i18n="sub_text"]').textContent = t('sub_gift').replace('{n}', cc.percent_off || 10);
    const c = S.camp.active && S.camp[S.lang];
    const campHTML = c ? `<a href="#/campana">${esc(c.eyebrow)} · ${esc(c.title)}</a>` : '';
    $('#topMsg').innerHTML = c ? `${campHTML} · ${esc(t('top_trust'))}` : esc(t('topbar'));
    clearInterval(S.topTimer);  /* en el móvil no cabe todo: campaña y confianza se turnan */
    if (c && window.innerWidth < 700) {
      let k = 0; $('#topMsg').innerHTML = campHTML;
      S.topTimer = setInterval(() => { k = 1 - k; $('#topMsg').innerHTML = k ? esc(t('top_trust')) : campHTML; }, 4500);
    }
    const so = S.cfg.social || {};
    $('#social').innerHTML = [['Instagram', so.instagram, '@dazmondco'], ['TikTok', so.tiktok, '@dazmond.com'], ['Threads', so.threads, '@dazmondco']]
      .filter(x => x[1]).map(x => `<a href="${esc(x[1])}" target="_blank" rel="noopener me">${x[0]}<small>${x[2]}</small></a>`).join('');
    const y = new Date().getFullYear();
    $('#copyright').textContent = `© ${y} DAZMOND & Co. · ${S.cfg.company || ''} · ${S.lang === 'es' ? 'Todos los derechos reservados' : 'All rights reserved'}.`;
  }

  /* ---------- Aviso honesto de plazos de fiestas (data/plazos.json lo calcula plazos_fiestas.py; fuera de temporada no sale nada) ---------- */
  function renderPlazo() {
    const z = S.plazo, tb = document.querySelector('.topbar');
    let el = $('#plazoBar');
    const hoy = new Date().toISOString().slice(0, 10);
    const txt = z && z.activo && z.valido_hasta >= hoy ? (z[S.lang] || z.en) : '';
    if (!txt || !tb) { if (el) el.remove(); return; }
    if (!el) { el = document.createElement('div'); el.id = 'plazoBar'; el.className = 'plazo-bar'; el.setAttribute('role', 'note'); tb.insertAdjacentElement('afterend', el); }
    el.dataset.estado = z.estado || '';
    el.textContent = txt;
  }

  function bindUI() {
    $('#langBtn').onclick = () => { S.lang = S.lang === 'es' ? 'en' : 'es'; store.set('dz_lang', S.lang); refresh(); renderPlazo(); };
    $('#curBtn').onclick = () => { S.cur = S.cur === 'USD' ? 'EUR' : 'USD'; store.set('dz_cur', S.cur); refresh(); };
    $('#menuBtn').onclick = () => { $('#mainNav').classList.toggle('open'); closeMega(); };
    $('#searchBtn').onclick = () => openLayer('searchOverlay', () => $('#searchInput').focus());
    $('#cartBtn').onclick = () => { renderCart(); openLayer('cartDrawer'); };
    $('#backdrop').onclick = closeLayers;
    $$('[data-close]').forEach(b => { b.onclick = closeLayers; });
    $('#lbClose').onclick = () => { $('#lightbox').hidden = true; document.body.style.overflow = ''; };
    $('#lbImg').onclick = () => $('#lbClose').click();
    $('#searchInput').oninput = e => renderSearch(e.target.value);
    document.addEventListener('keydown', e => { if (e.key === 'Escape') { closeLayers(); closeMega(); } });
    window.addEventListener('hashchange', () => { closeMega(); route(); MED.page(); });
    $('#subForm').onsubmit = subscribe;
    document.addEventListener('click', e => {
      const a = e.target.closest('a[href^="#/"]');
      if (a && BASE) { e.preventDefault(); location.href = BASE + a.getAttribute('href'); return; }
      const fav = e.target.closest('[data-fav]');
      if (fav) { e.preventDefault(); toggleFav(fav.dataset.fav); return; }
      if (!e.target.closest('#megaMenu') && !e.target.closest('#mainNav')) closeMega();
    });
  }

  function refresh() { applyStatic(); renderNav(); route(); if (!$('#cartDrawer').hidden) renderCart(); }
  function openLayer(id, cb) { $('#' + id).hidden = false; if (id === 'cartDrawer') $('#backdrop').hidden = false; document.body.style.overflow = 'hidden'; if (cb) cb(); }
  function closeLayers() { ['searchOverlay', 'cartDrawer', 'backdrop'].forEach(id => { $('#' + id).hidden = true; }); document.body.style.overflow = ''; }
  function toast(msg) { const d = document.createElement('div'); d.className = 'toast'; d.textContent = msg; document.body.appendChild(d); setTimeout(() => d.remove(), 2200); }

  /* ---------- Menú principal ---------- */
  function renderNav() {
    $('#mainNav').innerHTML = S.catalog.menus.map(m => {
      if (m.page) return `<a href="#/${m.page}">${esc(L(m))}</a>`;
      if (m.direct) return `<a href="#/c/${m.direct}">${esc(L(m))}</a>`;
      return `<button data-menu="${m.id}">${esc(L(m))}</button>`;
    }).join('');
    $$('#mainNav [data-menu]').forEach(b => { b.onclick = () => openMega(b.dataset.menu); });
  }
  function openMega(id) {
    const mm = $('#megaMenu'), m = S.catalog.menus.find(x => x.id === id);
    if (!mm.hidden && mm.dataset.id === id) { closeMega(); return; }
    mm.dataset.id = id;
    mm.innerHTML = `<div class="cols${m.groups.length === 2 ? ' two' : ''}">${m.groups.map(g => `<div><h4>${esc(L(g))}</h4>
      <a class="all" href="#/c/${g.id}">${t('all')} →</a>
      ${g.items.map(i => `<a href="#/c/${g.id}/${i.id}">${esc(L(i))}</a>`).join('')}</div>`).join('')}</div>`;
    mm.hidden = false;
  }
  function closeMega() { $('#megaMenu').hidden = true; }

  /* ---------- Rutas ---------- */
  function route() {
    const raw = location.hash.replace(/^#\/?/, '');
    const [path, anchor] = raw.split('#');
    const parts = path.split('/').filter(Boolean);
    window.scrollTo(0, 0);
    try { if (S.sbarObs) S.sbarObs.disconnect(); const sb = document.getElementById('sbar'); if (sb) sb.remove(); document.body.classList.remove('has-sbar'); } catch (e) {}
    if (!parts.length && window.DZ_PRODUCT) productView(window.DZ_PRODUCT);
    else if (!parts.length) homeView();
    else if (parts[0] === 'c') listView(parts[1], parts[2]);
    else if (parts[0] === 'p') productView(parts[1]);
    else if (parts[0] === 'identidad') identityView();
    else if (parts[0] === 'cuenta') accountView();
    else if (parts[0] === 'legal') legalView(parts[1]);
    else if (parts[0] === 'gracias') thanksView();
    else if (parts[0] === 'campana') campaignView();
    else if (parts[0] === 'panel') panelView();
    else homeView();
    $$('#mainNav a, #mainNav button').forEach(el => el.classList.toggle('active',
      (el.getAttribute('href') || '').includes('/' + (parts[1] || parts[0])) || el.dataset.menu === (parts[1] || '').replace(/^calzado-.*/, 'calzado')));
    if (anchor) setTimeout(() => { const a = document.getElementById(anchor); if (a) a.scrollIntoView(); }, 50);
    app.focus({ preventScroll: true });
  }

  /* ---------- Tarjeta de producto ---------- */
  function card(p) {
    const fav = S.favs.includes(p.id);
    const im = imgs(p)[0];
    const img = im ? `<img src="${esc(im)}" alt="${esc(p['name_' + S.lang])}" loading="lazy" decoding="async">` : '<span class="ph">D</span>';
    return `<a class="card${p.available === false ? ' soldout' : ''}" href="${plink(p)}">
      ${p.badge ? `<span class="badge">${t('b_' + p.badge)}</span>` : ''}
      <button class="fav" data-fav="${p.id}" aria-label="${t('favs')}">${fav ? '♥' : '♡'}</button>
      <div class="img">${img}</div>
      <div class="info"><div class="name">${esc(p['name_' + S.lang] || p.name_en)}</div>
      <div class="price">${priceHTML(p)}</div>
      ${siblings(p).length > 1 ? `<div class="ncolors">${siblings(p).length} ${t('colors')}</div>` : ''}</div></a>`;
  }
  /* Un mismo diseño en varios colores sale UNA sola vez en las listas; los colores se eligen en la ficha */
  const siblings = p => (S.byCg && S.byCg[p.cg || p.id]) || [p];
  function collapse(list) {
    const seen = new Set();
    return list.filter(p => { const k = p.cg || p.id; if (seen.has(k)) return false; seen.add(k); return true; });
  }
  const grid = list => list.length ? list.map(card).join('') : `<p class="empty">${t('empty')}</p>`;
  const picks = ids => (ids || []).map(id => S.byId[id]).filter(Boolean);
  const grp = p => ((p.categories || [''])[0].split('/')[0] || '').replace(/^calzado-.*/, 'calzado');
  /* Selección variada: como mucho 1 pieza por diseño y 2 por sección, alternando Mujer, Hombre, Calzado y Decor */
  function varied(list, n) {
    const fams = new Set(), subs = {}, buckets = {};
    list.forEach(p => { (buckets[grp(p)] = buckets[grp(p)] || []).push(p); });
    const order = ['mujer', 'hombre', 'calzado', 'decor'].filter(k => buckets[k]);
    const out = [];
    let guard = 0;
    while (out.length < n && guard++ < 500) {
      let added = false;
      for (const k of order) {
        const b = buckets[k];
        while (b && b.length) {
          const p = b.shift();
          const fam = p.fam || p.id, sub = (p.categories || [''])[0];
          if (fams.has(fam) || (subs[sub] || 0) >= 2) continue;
          fams.add(fam); subs[sub] = (subs[sub] || 0) + 1; out.push(p); added = true; break;
        }
        if (out.length >= n) break;
      }
      if (!added) break;
    }
    return out;
  }
  const only = (p, g) => (p.categories || []).every(c => c.startsWith(g + '/') || c.startsWith('calzado-' + g));

  /* ---------- Portada ---------- */
  function homeView() {
    document.title = 'DAZMOND & Co. — American Luxury House';
    const c = S.camp.active && S.camp[S.lang];
    /* en la portada mandan las piezas con mejor imagen (lo decide el director de arte de la IA)
       y el escaparate rota cada día para que quien vuelve vea piezas nuevas */
    const day = Math.floor(Date.now() / 864e5);
    const top = S.products.filter(p => p.available !== false)
      .map((p, i) => [p, i, ((i * 7919 + day * 104729) % 997)])
      .sort((a, b) => ((b[0].art_score || 5) - (a[0].art_score || 5)) || a[2] - b[2]).map(x => x[0]);
    let hero = S.cfg.hero_image ? `<img src="${esc(abs(S.cfg.hero_image))}" alt="">` : '';
    if (!hero) {  /* escaparate: las 5 mejores piezas (sin repetir diseño) detrás del nombre de la casa */
      const seen = new Set(), win = [];
      for (const p of top) { const k = p.cg || p.fam || p.id; if (seen.has(k) || !imgs(p)[0]) continue; seen.add(k); win.push(p); if (win.length === 5) break; }
      hero = `<div class="hero-mosaic">${win.map(p => `<img src="${esc(imgs(p)[0])}" alt="" loading="eager">`).join('')}</div>`;
    }
    const sel = varied(picks(S.camp.gifts && S.camp.gifts.length ? S.camp.gifts : S.camp.offers), 4);
    const used = new Set(sel.map(p => p.cg || p.id));  /* nada se repite en la portada */
    const free = p => !used.has(p.cg || p.id) && imgs(p)[0];
    const men = top.find(p => only(p, 'hombre') && free(p));
    if (men) used.add(men.cg || men.id);
    const women = top.find(p => only(p, 'mujer') && free(p) && (!men || p.fam !== men.fam));
    if (women) used.add(women.cg || women.id);
    const shoe = top.find(p => (p.categories || []).some(x => x.startsWith('calzado-')) && free(p));
    if (shoe) used.add(shoe.cg || shoe.id);
    app.innerHTML = `
    <section class="hero">
      <div class="hero-bg">${hero}</div>
      ${c ? `<p class="eyebrow">${esc(c.eyebrow)}</p><p class="camp">${esc(c.title)}</p>` : `<p class="eyebrow">${t('hero_eyebrow')}</p>`}
      <h1>Dazmond <i>&amp;</i> Co.</h1>
      <p class="lead">${c ? esc(c.text) : t('hero_text')}</p>
      <div class="ctas">${c ? `<a class="btn" href="#/campana">${esc(c.cta)}</a>` : ''}<a class="btn${c ? '' : ' btn-solid'}" href="#/c/mujer">${t('hero_cta')}</a></div>
    </section>
    <section class="trust">
      <div><b>${t('tr1_t')}</b><span>${t('tr1_d')}</span></div>
      <div><b>${t('tr2_t')}</b><span>${t('tr2_d')}</span></div>
      <div><b>${t('tr3_t')}</b><span>${t('tr3_d')}</span></div>
      <div><b>${t('tr4_t')}</b><span>${t('tr4_d')}</span></div>
    </section>
    <section>
      <div class="section-head" style="padding:80px 16px 0"><p class="eyebrow">${t('private_eyebrow')}</p><h2>${t('private_title')}</h2><div class="rule"></div></div>
      <div class="duo" style="margin-top:50px">
        <a href="#/c/hombre" data-mono="H">${men ? `<img src="${esc(imgs(men)[0])}" alt="" loading="lazy">` : ''}<div class="in"><h3>${t('men')}</h3><span class="link-u">${t('men_cta')}</span></div></a>
        <a href="#/c/mujer" data-mono="M">${women ? `<img src="${esc(imgs(women)[0])}" alt="" loading="lazy">` : ''}<div class="in"><h3>${t('women')}</h3><span class="link-u">${t('women_cta')}</span></div></a>
      </div>
    </section>
    ${c && sel.length ? `<section class="campaign">
      <p class="eyebrow">${esc(c.eyebrow)}</p><h2>${t(S.camp.gifts && S.camp.gifts.length ? 'gifts' : 'offers_t')}</h2>
      <p>${esc(c.text)}</p>${S.camp.ends ? `<p class="ends">${t('until')} ${fdate(S.camp.ends)}</p>` : ''}
      <div class="grid" style="max-width:1200px;margin:0 auto 34px;text-align:left">${sel.map(card).join('')}</div>
      <a class="btn" href="#/campana">${t('view_all')}</a></section>` : ''}
    <section class="section">
      <div class="section-head"><p class="eyebrow">${t('couture_eyebrow')}</p><h2>${t('couture_title')}</h2><div class="rule"></div></div>
      <div class="pillars">
        <div class="pillar"><div class="num">I.</div><h3>${t('p1_t')}</h3><p>${t('p1_d')}</p></div>
        <div class="pillar"><div class="num">II.</div><h3>${t('p2_t')}</h3><p>${t('p2_d')}</p></div>
        <div class="pillar"><div class="num">III.</div><h3>${t('p3_t')}</h3><p>${t('p3_d')}</p></div>
      </div>
    </section>
    <section class="feature">
      <div class="art">${shoe ? `<img src="${esc(imgs(shoe)[0])}" alt="" loading="lazy">` : '&amp;'}</div>
      <div class="txt"><p class="eyebrow">${t('shoes_eyebrow')}</p><h2>${t('shoes_title')}</h2><p>${t('shoes_text')}</p>
      <div><a class="btn" href="#/c/calzado">${t('shoes_cta')}</a></div></div>
    </section>
    <section class="section">
      <div class="section-head"><h2>${t('featured')}</h2><div class="rule"></div></div>
      <div class="runway">${grid(varied(top.filter(p => !used.has(p.cg || p.id)), 10))}</div>
    </section>`;
  }

  /* ---------- Campaña ---------- */
  function campaignView() {
    const c = S.camp.active && S.camp[S.lang];
    if (!c) { app.innerHTML = `<section class="section"><p class="empty">${t('camp_off')}</p></section>`; return; }
    document.title = c.title + ' — DAZMOND & Co.';
    app.innerHTML = `<section class="campaign" style="border-top:0"><p class="eyebrow">${esc(c.eyebrow)}</p><h2>${esc(c.title)}</h2><p>${esc(c.text)}</p>
      ${S.camp.ends ? `<p class="ends">${t('until')} ${fdate(S.camp.ends)}</p>` : ''}</section>
      <section class="section" style="padding-top:2px"><div class="runway">${grid(collapse(picks(S.camp.selection)))}</div></section>`;
  }

  /* ---------- Listados con filtros ---------- */
  function inGroup(p, group, sub) {
    return (p.categories || []).some(c => {
      if (sub) return c === group + '/' + sub;
      if (group === 'calzado') return c.startsWith('calzado-');
      return c === group || c.startsWith(group + '/');
    });
  }
  function findNames(group, sub) {
    for (const m of S.catalog.menus) {
      if (m.id === group || m.direct === group) return { title: L(m), menu: m, g: m.groups[0] };
      for (const g of m.groups) if (g.id === group) {
        const it = sub && g.items.find(i => i.id === sub);
        return { title: it ? L(it) : (m.groups.length > 1 ? L(m) + ' · ' + L(g) : L(g)), menu: m, g, crumb: L(m) };
      }
    }
    return { title: '' };
  }

  function listView(group, sub) {
    const info = findNames(group, sub);
    document.title = info.title + ' — DAZMOND & Co.';
    const subs = group === 'calzado' ? info.menu.groups.map(g => ({ id: g.id, href: '#/c/' + g.id, name: L(g) }))
      : (info.g ? info.g.items.map(i => ({ id: i.id, href: `#/c/${info.g.id}/${i.id}`, name: L(i) })) : []);
    const f = store.get('dz_filters', { avail: 'all', min: '', max: '', sort: 'featured' });
    app.innerHTML = `<section>
      <div class="list-head"><p class="crumbs">${esc(info.crumb || 'DAZMOND & Co.')}</p><h1>${esc(info.title)}</h1></div>
      ${subs.length ? `<div class="subcats"><a href="#/c/${group === 'calzado' || !sub ? group : info.g.id}" class="${!sub ? 'active' : ''}">${t('all')}</a>${subs.map(s => `<a href="${s.href}" class="${s.id === sub ? 'active' : ''}">${esc(s.name)}</a>`).join('')}</div>` : ''}
      <form class="filters" id="filters">
        <label>${t('availability')}<select name="avail"><option value="all">${t('any')}</option><option value="in">${t('instock')}</option></select></label>
        <label>${t('price')} ${t('min')} (${S.cur})<input name="min" type="number" min="0" inputmode="numeric"></label>
        <label>${t('price')} ${t('max')} (${S.cur})<input name="max" type="number" min="0" inputmode="numeric"></label>
        <label>${t('sort')}<select name="sort"><option value="featured">${t('s_featured')}</option><option value="low">${t('s_low')}</option><option value="high">${t('s_high')}</option><option value="new">${t('s_new')}</option></select></label>
      </form>
      <p class="res-count" id="resCount"></p>
      <div class="runway" id="listGrid"></div>
      <div style="text-align:center;padding:40px 16px"><button class="btn" id="moreBtn" hidden>${t('more')}</button></div></section>`;
    const form = $('#filters');
    Object.keys(f).forEach(k => { if (form[k]) form[k].value = f[k]; });
    const draw = () => {
      const v = { avail: form.avail.value, min: form.min.value, max: form.max.value, sort: form.sort.value };
      store.set('dz_filters', v);
      let list = S.products.filter(p => inGroup(p, group, sub));
      if (v.avail === 'in') list = list.filter(p => p.available !== false);
      if (v.min) list = list.filter(p => priceNow(p) * rate() >= +v.min);
      if (v.max) list = list.filter(p => priceNow(p) * rate() <= +v.max);
      if (v.sort === 'low') list.sort((a, b) => priceNow(a) - priceNow(b));
      if (v.sort === 'high') list.sort((a, b) => priceNow(b) - priceNow(a));
      if (v.sort === 'new') list.sort((a, b) => (b.created || '').localeCompare(a.created || ''));
      list = collapse(list);
      let shown = 48;  // se muestran de 48 en 48 para que el móvil vaya rápido
      /* Calzado («Todo»): dos apartados claros, Hombre y Mujer (cada zapatilla solo en el suyo; unisex en los dos) */
      const split = group === 'calzado' && !sub && info.menu && (info.menu.groups || []).length > 1;
      const paint = () => {
        const lg = $('#listGrid');
        if (split) {
          lg.className = 'shoe-split';
          lg.innerHTML = info.menu.groups.map(g => {
            const l = list.filter(p => inGroup(p, g.id));
            return l.length ? `<h2 class="shoe-split-h" id="sec-${esc(g.id)}" style="margin:28px 0 14px;text-align:center;letter-spacing:.08em;text-transform:uppercase">${esc(L(g))}</h2><div class="runway">${grid(l)}</div>` : '';
          }).join('') || grid([]);
          const more = $('#moreBtn');
          if (more) more.hidden = true;
          return;
        }
        lg.innerHTML = grid(list.slice(0, shown));
        const more = $('#moreBtn');
        if (more) more.hidden = list.length <= shown;
      };
      paint();
      $('#moreBtn').onclick = () => { shown += 48; paint(); };
      $('#resCount').textContent = list.length ? `${list.length} ${t('results')}` : '';
    };
    form.oninput = draw; form.onsubmit = e => e.preventDefault();
    draw();
  }

  /* ---------- Ficha completa (se descarga al abrirla, así la web carga rápido) ---------- */
  async function full(id) {
    const p = S.byId[id];
    if (!p || p._full) return p;
    const item = await getJSON(BASE + 'data/items/' + encodeURIComponent(id) + '.json', null);
    if (item) Object.assign(p, item);
    p._full = true;
    return p;
  }

  /* ---------- Guía de tallas: cm y pulgadas, cómo medirte y recomendador ---------- */
  const SIZE_ALIAS = { XXS: '2XS', XXL: '2XL', XXXL: '3XL', XXXXL: '4XL', XXXXXL: '5XL', XXXXXXL: '6XL' };
  const sizeTok = x => { const s = String(x == null ? '' : x).replace(/\s+/g, '').toUpperCase(); return SIZE_ALIAS[s] || s; };
  function sizeTokens(label) {  /* XL, 2XL, US7, EU40... para casar una fila de la guía con un botón de talla */
    const set = new Set([sizeTok(label)]);
    String(label || '').replace(/(US|UK|EUR?|CN)\s*([0-9]+(?:\.[0-9])?)/gi, (m, a, n) => { set.add((/^EU/i.test(a) ? 'EU' : a.toUpperCase()) + n); return m; });
    return set;
  }
  const UNIT_KEY = 'dz_unit';
  function defaultUnit() {
    const sv = store.get(UNIT_KEY, null);
    if (sv === 'cm' || sv === 'in') return sv;
    const nav = (navigator.language || '').toLowerCase();
    return (/-(us|lr|mm)$/.test(nav) || (S.lang === 'en' && !/-(gb|au|ie|nz|za|in|ca)$/.test(nav) && nav.indexOf('-') < 0)) ? 'in' : 'cm';
  }
  const fmtN = n => { const r = Math.round(n * 10) / 10; return (r % 1 ? r.toFixed(1) : String(r)); };
  const fmtR = a => !a ? '—' : (a[0] === a[1] ? fmtN(a[0]) : fmtN(a[0]) + '–' + fmtN(a[1]));
  const normOK = sc => !!(sc && sc.norm && sc.norm.cols && sc.norm.cols.length && sc.norm.sizes && sc.norm.sizes.length);
  const colName = c => (S.lang === 'es' ? c.es : c.en) || c.en || c.es || '';
  const REC_KEYS = ['chest', 'waist', 'hip', 'foot'];

  function guideTableNorm(norm, unit) {  /* la medida principal en la unidad elegida y la otra debajo, siempre las dos */
    const o = unit === 'cm' ? 'in' : 'cm';
    return `<table><thead><tr><th>${t('g_size')}</th>${norm.cols.map(c => `<th>${esc(colName(c))}</th>`).join('')}</tr></thead><tbody>${norm.sizes.map((s, i) =>
      `<tr><td>${esc(s)}</td>${norm.cols.map(c => `<td><b>${fmtR(c[unit][i])}</b> ${unit}<small>${fmtR(c[o][i])} ${o}</small></td>`).join('')}</tr>`).join('')}</tbody></table>`;
  }
  function howKeys(p, sc) {  /* qué medidas explicar: las de la tabla; si no hay tabla, las de la prenda */
    if (normOK(sc)) { const ks = sc.norm.cols.map(c => c.k).filter(k => k !== 'other'); if (ks.length) return Array.from(new Set(ks)); }
    const cat = ((p.categories || [''])[0] || '').toLowerCase();
    if (/^calzado/.test(cat)) return ['foot'];
    if (/pantalon|falda|banador|bañador|short/.test(cat)) return ['waist', 'hip', 'inseam'];
    if (/vestido|mono|conjunto/.test(cat)) return ['chest', 'waist', 'hip', 'length'];
    return ['chest', 'waist', 'hip', 'length', 'shoulder', 'sleeve'];
  }
  const isApparel = p => (p.sizes || []).some(s => !/one ?size|talla [uú]nica|^unica$|oz\b|[″"]|×|\d\s*x\s*\d|\bml\b/i.test(s));

  function guideBlock(p) {
    const sc = p.size_chart, has = sc && sc.rows && sc.rows.length, nrm = normOK(sc);
    const imgs = (has ? [] : (p.size_guide || [])).map(u => `<img src="${esc(abs(u))}" alt="${t('d_guide')}" loading="lazy" class="guide-img">`).join('');
    let table = '';
    if (nrm) {
      const note = (S.lang === 'es' ? sc.notes_es : sc.notes_en);
      table = `<div class="unit-row"><span class="eyebrow">${t('g_unit')}</span>${unitSeg()}</div><div class="size-table" id="sizeTable">${guideTableNorm(sc.norm, defaultUnit())}</div>
        <p class="note">${t('g_both')} ${sc.norm.body ? t('g_body') : t('g_garment')}</p>${note && !/^(Body|Garment|Medidas)/.test(note) ? `<p class="note">${esc(note)}</p>` : ''}`;
    } else if (has) {  /* tabla que no se pudo ordenar en columnas: se enseña tal cual */
      table = `<div class="size-table"><table><thead><tr>${((S.lang === 'es' && sc.headers_es) || sc.headers || []).map(h => `<th>${esc(h)}</th>`).join('')}</tr></thead>
        <tbody>${sc.rows.map(r => `<tr>${r.map(c => `<td>${esc(c)}</td>`).join('')}</tr>`).join('')}</tbody></table>${sc.unit ? `<p class="note">${esc(sc.unit)}</p>` : ''}</div>`;
    }
    const how = isApparel(p) ? `<div class="how"><p class="eyebrow">${t('how_t')}</p><ol>${howKeys(p, sc).map(k => `<li>${t('how_' + k)}</li>`).join('')}</ol><p class="note">${t('how_tip')}</p></div>` : '';
    if (!table && !imgs && !how) return '';
    return `<details id="guideBox"><summary>${t('d_guide')}</summary><div class="body" style="white-space:normal">${table}${imgs}${how}</div></details>`;
  }
  function unitSeg() {
    const u = defaultUnit();
    return `<span class="seg" role="group" aria-label="${t('g_unit')}"><button type="button" data-unit="cm" class="${u === 'cm' ? 'sel' : ''}">cm</button><button type="button" data-unit="in" class="${u === 'in' ? 'sel' : ''}">in</button></span>`;
  }
  /* El recomendador solo existe si hay medidas reales del cuerpo o de la prenda en la tabla */
  function fitBlock(p) {
    if (!isApparel(p)) return '';
    const sc = p.size_chart, cols = normOK(sc) ? sc.norm.cols.filter(c => REC_KEYS.includes(c.k)) : [];
    if (!cols.length) {
      return `<details class="fit" id="fit"><summary>${t('fit_none_t')}</summary><div class="fit-body"><p>${t('fit_none')}</p>
        <a class="btn btn-block" id="fitAsk" href="mailto:${esc(S.cfg.contact_email || 'info@dazmond.com')}?subject=${encodeURIComponent(t('fit_mail') + ': ' + (p['name_' + S.lang] || p.name_en) + ' (' + p.id + ')')}">${t('fit_ask')}</a></div></details>`;
    }
    const u = defaultUnit();
    return `<details class="fit" id="fit"><summary>${t('fit_t')}</summary><div class="fit-body"><p class="note" style="margin-top:0">${t('fit_help')}</p>
      <div class="unit-row">${unitSeg()}</div>
      <div class="fit-fields">${cols.map(c => `<label><span>${esc(colName(c))}</span><span class="inp"><input type="text" inputmode="decimal" autocomplete="off" data-fit="${c.k}" aria-label="${esc(colName(c))}"><em class="u">${u}</em></span></label>`).join('')}</div>
      <p class="fit-out" id="fitOut" aria-live="polite"></p></div></details>`;
  }

  /* Busca la talla de una columna para un valor v (en la unidad `unit`). Devuelve {ok:i} | {between:[i,j]} | {below} | {above} */
  function pickSize(col, unit, v) {
    const arr = col[unit], ent = [];
    arr.forEach((a, i) => { if (a) ent.push({ i, lo: a[0], hi: a[1] }); });
    if (!ent.length) return null;
    ent.sort((a, b) => a.lo - b.lo);
    const minTol = unit === 'cm' ? 0.15 : 0.06;  /* solo redondeo: lo demás lo marca la distancia entre tallas */
    const hits = ent.filter((e, k) => {
      if (e.hi > e.lo) return v >= e.lo && v <= e.hi;  /* intervalo del proveedor: dentro o fuera */
      const gaps = [k > 0 ? e.lo - ent[k - 1].hi : Infinity, k < ent.length - 1 ? ent[k + 1].lo - e.hi : Infinity].filter(isFinite);
      const tol = Math.max(minTol, (gaps.length ? Math.min.apply(null, gaps) : 2) * 0.25);  /* hasta un cuarto de la distancia a la talla vecina */
      return Math.abs(v - e.lo) <= tol;
    });
    if (hits.length === 1) return { ok: hits[0].i };
    if (hits.length > 1) return { between: [hits[0].i, hits[hits.length - 1].i] };
    if (v < ent[0].lo) return { below: true };
    if (v > ent[ent.length - 1].hi) return { above: true };
    const lower = ent.filter(e => e.hi < v).pop(), upper = ent.find(e => e.lo > v);
    return { between: [lower.i, upper.i] };
  }

  function bindGuide(p, pickBtn) {
    const sc = p.size_chart, nrm = normOK(sc);
    const fields = $$('#fit [data-fit]');
    let unit = defaultUnit();
    const out = $('#fitOut');
    const hint = idxs => { $$('#sizes button').forEach(b => b.classList.remove('hint')); idxs.forEach(i => { const b = btnFor(i); if (b) b.classList.add('hint'); }); };
    const btnFor = i => { const want = new Set(); [sc.norm.sizes[i]].concat((sc.norm.alias || [])[i] || []).forEach(x => sizeTokens(x).forEach(y => want.add(y)));
      return $$('#sizes button').find(b => Array.from(sizeTokens(b.dataset.size)).some(x => want.has(x))); };
    const say = (html, cls) => { out.className = 'fit-out ' + (cls || ''); out.innerHTML = html; };
    const calc = () => {
      hint([]);
      const vals = fields.map(f => ({ k: f.dataset.fit, raw: f.value.trim().replace(',', '.') })).filter(x => x.raw !== '');
      if (!vals.length) { say(''); return; }
      const res = [];
      for (const x of vals) {
        const v = parseFloat(x.raw);
        if (!isFinite(v) || v < 5 || v > 250) { say(t('fit_bad'), 'bad'); return; }
        const r = pickSize(sc.norm.cols.find(c => c.k === x.k), unit, v);
        if (r) res.push(r);
      }
      if (res.some(r => r.below)) { say(t('fit_below') + ' ' + askLink(), 'warn'); return; }
      if (res.some(r => r.above)) { say(t('fit_above') + ' ' + askLink(), 'warn'); return; }
      const label = i => sc.norm.sizes[i];
      const oks = Array.from(new Set(res.filter(r => r.ok !== undefined).map(r => r.ok)));
      const bet = res.filter(r => r.between);
      if (oks.length === 1 && !bet.length) {
        const b = btnFor(oks[0]);
        if (b) { b.click(); say(`<span class="fit-size">${esc(label(oks[0]))}</span> ${t('fit_res')} · ${t('fit_marked')}`, 'good'); }
        else say(`<span class="fit-size">${esc(label(oks[0]))}</span> ${t('fit_res')} · ${t('fit_nobtn')}`, 'good');
        return;
      }
      const idx = Array.from(new Set(oks.concat.apply(oks, bet.map(r => r.between)))).sort((a, b) => a - b);
      hint(idx);
      if (bet.length === 1 && !oks.length) say(t('fit_between').replace(/\{a\}/g, `<b>${esc(label(bet[0].between[0]))}</b>`).replace(/\{b\}/g, `<b>${esc(label(bet[0].between[1]))}</b>`) + ' ' + seeGuide(), 'warn');
      else say(t('fit_diff').replace('{l}', idx.map(i => esc(label(i))).join(' / ')) + ' ' + seeGuide(), 'warn');
    };
    const askLink = () => `<a href="mailto:${esc(S.cfg.contact_email || 'info@dazmond.com')}?subject=${encodeURIComponent(t('fit_mail') + ': ' + (p['name_' + S.lang] || p.name_en) + ' (' + p.id + ')')}">${t('fit_ask')}</a>`;
    const seeGuide = () => `<a href="#guideBox" data-openguide>${t('fit_see')}</a>`;
    if (nrm && fields.length) {
      fields.forEach(f => { f.addEventListener('input', calc); });
      out.addEventListener('click', e => { if (e.target.closest('[data-openguide]')) { e.preventDefault(); const g = $('#guideBox'); if (g) { g.open = true; g.scrollIntoView({ behavior: 'smooth', block: 'start' }); } } });
    }
    const ask = $('#fitAsk');
    if (ask) ask.onclick = e => { const btn = document.getElementById('dzc-btn'), box = document.getElementById('dzc'); if (btn && box) { e.preventDefault(); if (box.hasAttribute('hidden')) btn.click(); } };
    $$('.seg button').forEach(b => b.onclick = () => {
      const to = b.dataset.unit;
      if (to === unit) return;
      fields.forEach(f => { const v = parseFloat(f.value.replace(',', '.')); if (isFinite(v) && f.value.trim() !== '') f.value = fmtN(to === 'in' ? v / 2.54 : v * 2.54); });
      unit = to; store.set(UNIT_KEY, unit);
      $$('.seg button').forEach(x => x.classList.toggle('sel', x.dataset.unit === unit));
      $$('#fit .u').forEach(x => { x.textContent = unit; });
      const tb = $('#sizeTable'); if (tb && nrm) tb.innerHTML = guideTableNorm(sc.norm, unit);
      if (nrm && fields.length) calc();
    });
  }

  /* ---------- Ficha de producto ---------- */
  async function productView(id) {
    if (!S.byId[id]) { homeView(); return; }
    if (!S.byId[id]._full) {
      app.innerHTML = '<section class="section"><p class="empty">…</p></section>';
      await full(id);
      if (!location.hash.includes(id) && window.DZ_PRODUCT !== id) return;  // el cliente ya se fue a otra página
    }
    const p = S.byId[id];
    const name = p['name_' + S.lang] || p.name_en;
    document.title = name + ' — DAZMOND & Co.';
    let size = null;
    const list = imgs(p).length ? imgs(p) : [null];
    const shots = list.map((u, i) => `<div class="shot">${u ? `<img src="${esc(u)}" alt="${esc(name)}" decoding="async"${i ? ' loading="lazy"' : ' fetchpriority="high"'}>` : '<span class="ph" style="font-size:140px">D</span>'}</div>`).join('');
    const look = collapse(picks(p.look).filter(q => (q.cg || q.id) !== (p.cg || p.id)));
    const canBuy = p.available !== false && p.price_usd > 0;
    const c = p.offer && S.camp.active && S.camp[S.lang];
    const info = (S.catalog.menus.find(m => m.groups.some(g => g.id === (p.categories || [''])[0].split('/')[0])) || {});
    const aiDet = p['details_' + S.lang];
    const details = aiDet ? aiDet : [p.material ? `${t('d_material')}: ${p.material}` : '', colorTxt(p) ? `${t('d_color')}: ${colorTxt(p)}` : '', t('d_made')].filter(Boolean).join('\n');
    const guide = guideBlock(p);
    app.innerHTML = `<section>
      <div class="pdp">
        <div><div class="gallery" id="gallery">${shots}</div>
          ${list.length > 1 ? `<div class="dots">${list.map((_, i) => `<span class="${i ? '' : 'on'}"></span>`).join('')}</div>` : ''}</div>
        <div class="pdp-info">
          <p class="crumbs">${esc(L(info) || 'DAZMOND & Co.')}</p>
          ${p.badge ? `<p class="camp-tag">${t('b_' + p.badge)}</p>` : ''}
          <h1>${esc(name)}</h1>
          ${c ? `<p class="camp-tag" style="margin-top:14px">${esc(c.title)}${p.offer.ends ? ' · ' + t('until') + ' ' + fdate(p.offer.ends) : ''}</p>` : ''}
          <div class="pdp-price">${priceHTML(p)}</div>
          ${S.cur === 'EUR' ? `<p class="note">${t('fx_note')}</p>` : ''}
          ${siblings(p).length > 1 ? `<p class="eyebrow" style="margin-top:26px">${t('color')}${colorTxt(p) ? ' · ' + esc(colorTxt(p)) : ''}</p>
            <div class="swatches">${siblings(p).map(q => `<a href="${plink(q)}" class="${q.id === p.id ? 'sel' : ''}" title="${esc(colorTxt(q))}" aria-label="${esc(colorTxt(q) || q.name_en)}">${q.img ? `<img src="${esc(abs(q.img))}" alt="" loading="lazy">` : '<span>' + esc((colorTxt(q) || '·').slice(0, 2)) + '</span>'}</a>`).join('')}</div>` : ''}
          ${p.sizes && p.sizes.length ? `<p class="eyebrow" style="margin-top:26px">${t('size')}</p>
            <div class="options" id="sizes">${p.sizes.map(s => `<button type="button" data-size="${esc(s)}">${esc(s)}</button>`).join('')}</div><p class="note">${t('size_conf')}</p>
            ${fitBlock(p)}` : '<div style="height:22px"></div>'}
          <div class="actions">
            ${canBuy ? `<button class="btn btn-solid btn-block" id="buyBtn">${t('buy')}</button>
            <button class="btn btn-block" id="addBtn">${t('add')}</button>` : `<p class="muted">${t('soon')}</p>`}
            <button class="btn btn-block" data-fav="${p.id}" style="border-color:var(--line2)">${S.favs.includes(p.id) ? '♥' : '♡'} ${t('favs')}</button>
          </div>
          ${canBuy ? `<ul class="assure"><li>${t('as_ship')}</li><li>${t('as_pay')}</li><li>${t('as_care')} · <a href="${BASE}policies/returns/">${t('as_more')}</a></li></ul>` : ''}
          <p class="note" style="margin-top:14px;text-align:center">${t('zoom')}</p>
          <div class="acc">
            <details open><summary>${S.lang === 'es' ? 'Descripción' : 'Description'}</summary><div class="body">${esc(p['desc_' + S.lang] || p.desc_en || '')}</div></details>
            ${guide}
            <details><summary>${t('d_make')}</summary><div class="body">${esc(details)}</div></details>
            <details><summary>${t('d_ship')}</summary><div class="body">${t('d_ship_t')}</div></details>
          </div>
          <div class="trust" style="margin-top:22px;display:grid;gap:6px;font-size:11.5px;color:var(--pearl)"><span>${t('tr1')}</span><span>${t('tr2')}</span><span>${t('tr3')}</span></div>
        </div>
      </div>
      ${look.length ? `<div class="look section" style="padding-top:0"><div class="section-head"><p class="eyebrow">DAZMOND &amp; Co.</p><h2>${t('look')}</h2><div class="rule"></div></div><div class="grid">${look.map(card).join('')}</div></div>` : ''}
    </section>`;
    bindZoom();
    track('views', p.id); MED.step('ficha', p.id);
    $$('#sizes button').forEach(b => { b.onclick = () => { size = b.dataset.size; $$('#sizes button').forEach(x => x.classList.toggle('sel', x === b)); $$('#sizes button').forEach(x => x.classList.remove('hint')); }; });
    bindGuide(p);
    try {  /* visita desde Google Shopping con la talla del anuncio (?size=M): queda ya marcada */
      const qs = new URLSearchParams(location.search).get('size');
      const b = qs && $$('#sizes button').find(x => x.dataset.size === qs);
      if (b && window.DZ_PRODUCT === p.id) b.click();
    } catch (e) {}
    const needSize = () => p.sizes && p.sizes.length && !size;
    /* Una sola talla (p. ej. «One Size»): ya viene elegida, el cliente no tiene que hacer nada */
    if (p.sizes && p.sizes.length === 1 && !size) { const b1 = $('#sizes button'); if (b1) b1.click(); }
    /* Pulsó comprar sin talla: se cuenta como intento (medición anónima), se lleva a las tallas y se marcan */
    const askSize = () => {
      MED.step('intento', p.id); toast(t('choose_size'));
      const el = $('#sizes');
      if (el) { try { el.scrollIntoView({ behavior: 'smooth', block: 'center' }); } catch (e) { el.scrollIntoView(); } $$('#sizes button').forEach(x => x.classList.add('hint')); }
    };
    const doBuy = () => { if (needSize()) { askSize(); return; } pay(p); };
    if ($('#addBtn')) $('#addBtn').onclick = () => { if (needSize()) { askSize(); return; } addToCart(p.id, size); };
    if ($('#buyBtn')) $('#buyBtn').onclick = doBuy;
    /* Móvil: barra fija abajo con el precio y «Comprar» cuando el botón grande no se ve en pantalla */
    if (canBuy && $('#buyBtn')) {
      const bar = document.createElement('div');
      bar.className = 'sbar'; bar.id = 'sbar';
      bar.innerHTML = `<div class="sbar-p"><b>${priceHTML(p)}</b><small>${t('sb_free')}</small></div><button type="button" class="btn btn-solid" id="sbarBuy">${t('buy')}</button>`;
      document.body.appendChild(bar);
      $('#sbarBuy').onclick = doBuy;
      if ('IntersectionObserver' in window) {
        S.sbarObs = new IntersectionObserver(es => {
          const vis = es[0].isIntersecting;
          bar.classList.toggle('on', !vis); document.body.classList.toggle('has-sbar', !vis);
        });
        S.sbarObs.observe($('#buyBtn'));
      } else { bar.classList.add('on'); document.body.classList.add('has-sbar'); }
    }
  }

  /* Zoom de alta definición: lupa al pasar el ratón y visor a pantalla completa al tocar */
  function bindZoom() {
    const g = $('#gallery');
    if (!g) return;
    const fine = window.matchMedia('(hover:hover) and (pointer:fine)').matches;
    $$('.shot', g).forEach(shot => {
      const img = $('img', shot);
      if (!img) return;
      if (fine) {
        shot.addEventListener('mousemove', e => {
          const r = shot.getBoundingClientRect();
          img.style.transformOrigin = `${((e.clientX - r.left) / r.width) * 100}% ${((e.clientY - r.top) / r.height) * 100}%`;
          shot.classList.add('zooming');
        });
        shot.addEventListener('mouseleave', () => shot.classList.remove('zooming'));
      }
      shot.addEventListener('click', () => { $('#lbImg').src = img.src; $('#lightbox').hidden = false; document.body.style.overflow = 'hidden'; });
    });
    const dots = $$('.dots span');
    if (dots.length) g.addEventListener('scroll', () => {
      const i = Math.round(g.scrollLeft / g.clientWidth);
      dots.forEach((d, k) => d.classList.toggle('on', k === i));
    }, { passive: true });
  }

  async function pay(p) {
    track('clicks', p.id); MED.step('pagar', p.id);
    await full(p.id);
    const link = (p.offer && p.offer.payment_link) || p.stripe_payment_link;
    if (!link) { toast(t('soon')); return; }
    const url = new URL(link);
    url.searchParams.set('locale', S.lang);
    if (S.user && S.user.email) url.searchParams.set('prefilled_email', S.user.email);
    location.href = url.toString();
  }

  /* ---------- Carrito ---------- */
  function addToCart(id, size) {
    track('clicks', id); MED.step('carrito', id);
    const line = S.cart.find(l => l.id === id && l.size === size);
    if (line) line.qty += 1; else S.cart.push({ id, size, qty: 1 });
    store.set('dz_cart', S.cart); updateCounts(); toast(t('added'));
  }
  function renderCart() {
    const lines = S.cart.filter(l => S.byId[l.id]);
    if (!lines.length) { $('#cartItems').innerHTML = `<p class="empty">${t('cart_empty')}</p>`; $('#cartFoot').innerHTML = ''; return; }
    let total = 0;
    $('#cartItems').innerHTML = lines.map((l, i) => {
      const p = S.byId[l.id]; total += priceNow(p) * l.qty;
      const im = imgs(p)[0];
      return `<div class="line-item">
        <div class="thumb">${im ? `<img src="${esc(im)}" alt="">` : '<span class="ph" style="font-size:30px">D</span>'}</div>
        <div><div class="nm">${esc(p['name_' + S.lang])}</div><small>${l.size ? t('size') + ': ' + esc(l.size) : ''}</small><small class="price" style="color:var(--gold)">${priceHTML(p)}</small>
          <div class="line-row"><div class="qty"><button data-q="${i}" data-d="-1">−</button><span>${l.qty}</span><button data-q="${i}" data-d="1">+</button></div>
          ${lines.length > 1 ? `<button class="pay-mini" data-pay="${p.id}">${t('pay_item')}</button>` : ''}</div></div></div>`;
    }).join('');
    $('#cartFoot').innerHTML = `<div class="total"><span>${t('total')}</span><span>${money(total)}</span></div>
      ${S.cur === 'EUR' ? `<p class="note">${t('fx_note')}</p>` : ''}
      ${lines.length === 1 ? `<button class="btn btn-solid btn-block" data-pay="${lines[0].id}">${t('checkout')}</button>` : `<p class="note">${t('multi_note')}</p>`}`;
    $$('[data-q]').forEach(b => { b.onclick = () => {
      const l = lines[+b.dataset.q]; l.qty += +b.dataset.d;
      if (l.qty <= 0) S.cart = S.cart.filter(x => x !== l);
      store.set('dz_cart', S.cart); updateCounts(); renderCart();
    }; });
    $$('[data-pay]').forEach(b => { b.onclick = () => pay(S.byId[b.dataset.pay]); });
  }
  function updateCounts() {
    const n = S.cart.reduce((a, l) => a + (S.byId[l.id] ? l.qty : 0), 0);
    $('#cartCount').textContent = n || '';
    $('#favCount').textContent = S.favs.length || '';
  }

  /* ---------- Favoritos ---------- */
  function toggleFav(id) {
    S.favs = S.favs.includes(id) ? S.favs.filter(x => x !== id) : S.favs.concat(id);
    store.set('dz_favs', S.favs); updateCounts(); syncFavs();
    $$(`[data-fav="${id}"]`).forEach(b => { b.innerHTML = b.classList.contains('fav') ? (S.favs.includes(id) ? '♥' : '♡') : `${S.favs.includes(id) ? '♥' : '♡'} ${t('favs')}`; });
    if (location.hash.startsWith('#/cuenta')) accountView();
  }

  /* ---------- Buscador ---------- */
  /* Sinónimos EN/ES seguros: quien escribe una palabra del grupo encuentra también las demás (palabra completa, sin tildes). */
  const nrm = x => String(x || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
  const SINONIMOS = [
    ['tee', 't-shirt', 'camiseta', 'playera'], ['hoodie', 'sudadera'], ['sweatshirt', 'sudadera'], ['crewneck', 'sudadera'],
    ['jacket', 'chaqueta', 'cazadora'], ['coat', 'abrigo'], ['sweater', 'jersey', 'suéter'], ['cardigan', 'rebeca'],
    ['pants', 'trousers', 'pantalon', 'pantalones'], ['jeans', 'vaqueros'], ['leggings', 'mallas'], ['shorts', 'bermudas'],
    ['dress', 'vestido'], ['skirt', 'falda'], ['blazer', 'americana'], ['tracksuit', 'chandal'],
    ['pajamas', 'pajama', 'pijama'], ['underwear', 'calzoncillos', 'bragas'], ['swimsuit', 'bikini', 'banador'], ['socks', 'calcetines'],
    ['shoes', 'zapatos', 'calzado'], ['sneakers', 'zapatillas', 'tenis'], ['boots', 'botas'], ['hat', 'sombrero'], ['cap', 'gorra'],
    ['beanie', 'gorro'], ['scarf', 'bufanda'], ['gloves', 'guantes'], ['belt', 'cinturon'], ['bag', 'bolso', 'bolsa'],
    ['wallet', 'cartera', 'billetera'], ['mug', 'taza'], ['pillow', 'cojin'], ['blanket', 'manta'], ['gift', 'regalo']
  ].map(g => g.map(nrm));
  const SINON = {};
  SINONIMOS.forEach(g => g.forEach(w => { SINON[w] = (SINON[w] || []).concat(g.filter(o => o !== w)); }));
  const hasWord = (txt, w) => new RegExp('(^|[^a-z0-9])' + w.replace(/[^a-z0-9]/g, '\\$&') + '(s|es)?($|[^a-z0-9])').test(txt);
  function alternativas(w) {  /* la palabra en singular y sus sinónimos (tees → tee, camisetas → camiseta, pantalones → pantalon) */
    const bases = [w, w.replace(/s$/, ''), w.replace(/es$/, '')].filter((b, i, a) => b.length > 1 && a.indexOf(b) === i);
    let alt = []; bases.forEach(b => { alt = alt.concat(SINON[b] || []); });
    return bases.slice(1).concat(alt);
  }
  function renderSearch(q) {
    q = nrm(q.trim()).replace(/\bt[\s-]+shirts?\b/g, 't-shirt');
    if (q.length < 2) { clearTimeout(S.qT); $('#searchResults').innerHTML = ''; return; }
    const words = q.split(/\s+/);
    const res = S.products.filter(p => {
      const txt = nrm([p.name_es, p.name_en, p.source_title, (p.categories || []).join(' ')].join(' '));
      return words.every(w => txt.includes(w) || alternativas(w).some(o => hasWord(txt, o)));
    });
    const vistos = collapse(res);
    $('#searchResults').innerHTML = grid(vistos.slice(0, 24));
    $$('#searchResults a').forEach(a => a.addEventListener('click', closeLayers));
    clearTimeout(S.qT); S.qT = setTimeout(() => MED.search(q, vistos.length), 1200);  /* se mide al dejar de escribir */
  }

  /* ---------- Panel del dueño (#/panel): todo lo que pasa dentro de la tienda ---------- */
  async function sha256(txt) {
    const buf = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(txt));
    return Array.from(new Uint8Array(buf)).map(b => b.toString(16).padStart(2, '0')).join('');
  }
  async function panelData() { return getJSON(BASE + 'data/panel.json', null); }
  async function isOwner(P) {
    if (!S.user || !S.user.email || !P || !P.owner) return false;
    return (await sha256(S.user.email.trim().toLowerCase())) === P.owner;
  }
  /* Entrada por #/panel: con tu cuenta de dueño (si ya entraste) o con tu clave */
  async function panelView() {
    document.title = 'Panel del dueño — DAZMOND & Co.';
    app.innerHTML = '<section class="section"><p class="empty">…</p></section>';
    const P = await panelData();
    if (!P) { app.innerHTML = '<section class="section opanel"><h1>Panel del dueño</h1><p class="muted">El panel aparecerá cuando la tienda termine su próxima hora de trabajo.</p></section>'; return; }
    let ok = await isOwner(P);
    try { ok = ok || (P.key && sessionStorage.getItem('dz_panel') === P.key); } catch (e) { /* nada */ }
    if (ok) { app.innerHTML = `<section class="section">${panelHTML(P)}</section>`; bindPanel(P); return; }
    if (!P.key) { app.innerHTML = '<section class="section opanel"><h1>Panel del dueño</h1><p class="muted">Entra en Mi cuenta con tu correo de dueño, o crea una clave escribiendo a tu bot de Telegram <b>PANEL</b> y tu clave.</p></section>'; return; }
    app.innerHTML = `<section class="section opanel"><h1>Panel del dueño</h1><form id="pf" class="panel-login">
      <input type="password" name="k" placeholder="Tu clave" autocomplete="current-password"><button class="btn btn-solid">Entrar</button></form><p class="muted" id="pmsg"></p></section>`;
    $('#pf').onsubmit = async e => {
      e.preventDefault();
      const h = await sha256(e.target.k.value.trim());
      if (h === P.key) { try { sessionStorage.setItem('dz_panel', h); } catch (er) { /* sin almacenamiento */ } panelView(); }
      else $('#pmsg').textContent = 'Clave incorrecta.';
    };
  }
  function panelHTML(P) {
    const T0 = P.totals || {};
    const num = (n, lbl) => `<div class="kpi"><b>${(n || 0).toLocaleString('es-ES')}</b><span>${lbl}</span></div>`;
    const row = x => `<tr><td>${x.img ? `<img src="${esc(abs(x.img))}" alt="" loading="lazy">` : ''}</td><td>${S.byId[x.id] ? `<a href="${plink(S.byId[x.id])}">${esc(x.n)}</a>` : esc(x.n)}<br><small>${esc(x.id)}</small></td><td>${esc(x.s)}</td><td>${esc(x.why || x.c || '')}${x.v != null ? ' · ' + x.v : ''}</td></tr>`;
    const reasons = Object.keys((P.hidden || []).reduce((o, x) => { o[x.why.split(':')[0]] = 1; return o; }, {}));
    return `<div class="opanel">
      <p class="eyebrow">Solo para ti</p><h1>Panel del dueño</h1>
      <p class="muted">Última vez que trabajó la tienda: <b>${esc(P.updated)}</b>. Se actualiza sola cada hora.</p>
      <div class="kpis">${num(T0.a_la_vista, 'productos a la vista')}${num(T0.disenos_a_la_vista, 'diseños distintos (con sus colores)')}${num(T0.ocultos, 'ocultos')}${num(T0.catalogo, 'en el catálogo')}
        ${num(T0.ia_revisados, 'revisados por la IA')}${num(T0.ia_pendientes, 'esperando a la IA')}${num(T0.con_boton_de_pago, 'con botón de pago')}${num(T0.sin_boton_de_pago, 'aún sin botón de pago')}
        ${num(T0.seccion_dudosa, 'con sección dudosa')}${num(T0.fotos_de_campana, 'fotos de campaña creadas por la IA')}${num(T0.ventas_30_dias, 'ventas (30 días)')}${num(T0.visitas_30_dias, 'visitas a productos (30 días)')}</div>
      <h2>Por qué hay productos ocultos</h2>
      <table class="ptable"><tbody>${Object.entries(P.reasons || {}).map(([k, v]) => `<tr><td>${esc(k)}</td><td><b>${v}</b></td></tr>`).join('')}</tbody></table>
      <h2>Proveedores</h2>
      <table class="ptable"><thead><tr><th>Proveedor</th><th>A la vista</th><th>Ocultos</th></tr></thead><tbody>${Object.entries(P.suppliers || {}).map(([k, v]) => `<tr><td>${esc(k)}</td><td>${v.visibles}</td><td>${v.ocultos}</td></tr>`).join('')}</tbody></table>
      <h2>Lo que ha corregido el vigilante</h2>
      ${(P.guard || []).slice().reverse().map(d => `<details><summary>${esc(d.date)} · ${d.n} correcciones</summary><ul class="plist">${d.fixes.map(f => `<li>${esc(f)}</li>`).join('')}</ul></details>`).join('') || '<p class="muted">Sin correcciones.</p>'}
      ${P.top_sales && P.top_sales.length ? `<h2>Lo más vendido (30 días)</h2><table class="ptable"><tbody>${P.top_sales.map(row).join('')}</tbody></table>` : ''}
      ${P.top_views && P.top_views.length ? `<h2>Lo más visto (30 días)</h2><table class="ptable"><tbody>${P.top_views.map(row).join('')}</tbody></table>` : ''}
      ${P.review && P.review.length ? `<h2>Sección dudosa (la IA los revisará)</h2><table class="ptable"><tbody>${P.review.map(row).join('')}</tbody></table>` : ''}
      <h2>Productos ocultos (${(P.hidden || []).length})</h2>
      <p class="muted">Para volver a poner uno en la web, escribe a tu bot: VOLVER y su código.</p>
      <label class="muted">Ver: <select id="hf"><option value="">Todos</option>${reasons.map(r => `<option>${esc(r)}</option>`).join('')}</select></label>
      <table class="ptable"><tbody id="hrows"></tbody></table>
      <h2>Lo que hizo la tienda en su última hora</h2>
      <pre class="plog">${esc((P.log || []).join('\n'))}</pre>
      <p style="margin-top:30px"><button class="btn" id="pout">Salir del panel</button></p></div>`;
  }
  function bindPanel(P) {
    const paintH = () => { const f = $('#hf').value; $('#hrows').innerHTML = (P.hidden || []).filter(x => !f || x.why.startsWith(f)).slice(0, 400).map(x => `<tr><td>${x.img ? `<img src="${esc(abs(x.img))}" alt="" loading="lazy">` : ''}</td><td>${esc(x.n)}<br><small>${esc(x.id)}</small></td><td>${esc(x.s)}</td><td>${esc(x.why)}</td></tr>`).join(''); };
    $('#hf').onchange = paintH; paintH();
    $('#pout').onclick = () => { try { sessionStorage.removeItem('dz_panel'); } catch (e) { /* nada */ } if (window.firebase && S.user) firebase.auth().signOut(); location.hash = '#/'; };
  }

  /* ---------- Identidad y campañas ---------- */
  function identityView() {
    document.title = (S.lang === 'es' ? 'La Identidad' : 'Our Identity') + ' — DAZMOND & Co.';
    const es = S.lang === 'es';
    const lb = (S.cfg.lookbook || []).map(x => `<div>${x.image ? `<img src="${esc(abs(x.image))}" alt="" loading="lazy">` : ''}<span>${esc(es ? x.title_es : x.title_en)}</span></div>`).join('');
    app.innerHTML = `<section class="section"><div class="editorial">
      <p class="eyebrow">${es ? 'La Maison' : 'The Maison'}</p>
      <h1 style="font-size:clamp(34px,7vw,64px);font-weight:300;margin-bottom:30px">${es ? 'La Identidad de Dazmond&amp;Co.' : 'The Dazmond&amp;Co. Identity'}</h1>
      ${es ? `
      <p>DAZMOND &amp; Co. es una casa de moda americana, con marca registrada en los Estados Unidos, nacida de una idea sencilla: el lujo de verdad no consiste en pagar más, sino en llevar algo que nadie más lleva.</p>
      <p class="quote">«El lujo de verdad es llevar lo que nadie más lleva.»</p>
      <h2>Por qué somos diferentes</h2>
      <p>Nosotros creamos los diseños y cada pieza se imprime y confecciona solo cuando alguien la pide, en los talleres de nuestros socios de producción (Printful, Printify e InterestPrint), que la envían directamente con seguimiento. Así evitamos los excedentes y mantenemos precios accesibles.</p>
      <p>Nuestro estilo: líneas limpias, negro absoluto y detalles en oro. Envío internacional con seguimiento y pago protegido con Stripe.</p>
      <h2>Cómo estamos cambiando la industria</h2>
      <p>Frente a la moda que fabrica millones de copias, nosotros apostamos por el diseño propio, el consumo consciente y una relación directa contigo, sin intermediarios.</p>`
      : `
      <p>DAZMOND &amp; Co. is an American fashion house with a trademark registered in the United States, born from a simple idea: true luxury is not about paying more, but about wearing something no one else wears.</p>
      <p class="quote">“True luxury is wearing what no one else wears.”</p>
      <h2>Why we are different</h2>
      <p>We create the designs, and each piece is printed and made only when someone orders it, by our production partners (Printful, Printify and InterestPrint), who ship it directly with tracking. That means no overstock and accessible prices.</p>
      <p>Our style: clean lines, absolute black and touches of gold. International tracked shipping and protected payment through Stripe.</p>
      <h2>How we are changing the industry</h2>
      <p>Where fashion makes millions of copies, we choose original design, conscious consumption and a direct relationship with you, with no middlemen.</p>`}
      <h2 id="campanas">${es ? 'Campañas y Publicidad' : 'Campaigns & Advertising'}</h2>
      <p>${es ? 'Lookbooks y campañas de la casa.' : 'House lookbooks and campaigns.'}</p>
    </div><div class="lookbook">${lb}</div></section>`;
  }

  /* ---------- Mi cuenta ---------- */
  function accountView() {
    document.title = t('account') + ' — DAZMOND & Co.';
    const favs = S.favs.map(id => S.byId[id]).filter(Boolean);
    const fb = S.cfg.firebase && S.cfg.firebase.apiKey;
    app.innerHTML = `<section class="section">
      <h1 style="font-size:clamp(32px,7vw,56px);font-weight:300;margin-bottom:26px;text-align:center">${t('account')}</h1>
      <div class="panel">
        ${S.user ? `<p>${t('hello')}, ${esc(S.user.displayName || S.user.email)}</p><p class="note" style="margin:8px 0 14px">${t('orders_note')}</p><button class="btn" id="logoutBtn">${t('logout')}</button>`
        : `<p class="muted" style="margin-bottom:14px">${t('guest')}</p>${fb ? `<button class="btn btn-solid" id="loginBtn">${t('login')}</button>
          <form id="mailForm" class="mail-login"><p class="note">${t('or_mail')}</p>
            <input type="email" name="em" placeholder="${t('email')}" autocomplete="email" required>
            <input type="password" name="pw" placeholder="${t('pass')}" autocomplete="current-password" minlength="6">
            <label class="optin"><input type="checkbox" name="news"> ${t('optin')}</label>
            <div class="row"><button class="btn btn-solid" data-act="in">${t('enter')}</button><button class="btn" data-act="new">${t('create')}</button></div>
            <button type="button" class="link-u forgot" id="forgotBtn">${t('forgot')}</button></form>` : `<p class="note">${t('local_favs')}</p>`}`}
      </div>
      <h2 style="margin:30px 0 16px">${t('favs')}</h2>
      <div class="grid">${favs.length ? favs.map(card).join('') : `<p class="empty">${t('no_favs')}</p>`}</div></section>`;
    if ($('#loginBtn')) $('#loginBtn').onclick = login;
    if ($('#mailForm')) {
      const fm = $('#mailForm');
      let act = 'in';
      $$('button[data-act]', fm).forEach(b => { b.onclick = () => { act = b.dataset.act; }; });
      fm.onsubmit = e => {
        e.preventDefault();
        if (!window.firebase) return;
        const em = fm.em.value.trim(), pw = fm.pw.value;
        const a = firebase.auth();
        if (act === 'new' && fm.news.checked) brevoSubscribe(em);
        (act === 'new' ? a.createUserWithEmailAndPassword(em, pw) : a.signInWithEmailAndPassword(em, pw)).catch(authError);
      };
      $('#forgotBtn').onclick = () => {
        const em = fm.em.value.trim();
        if (!em) { toast(t('need_mail')); return; }
        if (window.firebase) firebase.auth().sendPasswordResetEmail(em).then(() => toast(t('reset_ok'))).catch(authError);
      };
    }
    if ($('#logoutBtn')) $('#logoutBtn').onclick = () => window.firebase && firebase.auth().signOut();    if (S.user) panelData().then(async P => {
      if (!(await isOwner(P)) || !location.hash.startsWith('#/cuenta')) return;
      const box = document.createElement('div'); box.className = 'owner-box'; box.innerHTML = panelHTML(P);
      app.querySelector('section').appendChild(box); bindPanel(P);
    });
  }

  /* ---------- Gracias ---------- */
  function thanksView() {
    S.cart = []; store.set('dz_cart', S.cart); updateCounts();
    app.innerHTML = `<section class="section" style="text-align:center;min-height:50vh">
      <h1 style="font-size:clamp(32px,7vw,56px);font-weight:300;margin-bottom:26px;text-align:center">${t('thanks_t')}</h1><p class="muted" style="margin-bottom:26px">${t('thanks_d')}</p>
      <a class="btn btn-solid" href="#/">${t('back')}</a></section>`;
  }

  /* ---------- Páginas legales ---------- */
  function legalView(key) {
    const c = S.cfg, es = S.lang === 'es';
    const id = `${esc(c.company || 'Community16 LLC')}, ${esc(c.company_address || '')}`;
    const mail = esc(c.contact_email || 'info@dazmond.com');
    const P = {
      aviso: es ? `<p>Este sitio web, dazmond.com, y la marca DAZMOND &amp; Co. pertenecen a ${id}.</p><p>Contacto: ${mail}.</p><p>Todos los contenidos (textos, diseños, logotipos e imágenes) están protegidos por la normativa de propiedad intelectual e industrial. No se permite su reproducción sin autorización.</p>`
        : `<p>This website, dazmond.com, and the DAZMOND &amp; Co. brand belong to ${id}.</p><p>Contact: ${mail}.</p><p>All content (texts, designs, logos and images) is protected by intellectual and industrial property law. Reproduction without permission is not allowed.</p>`,
      privacidad: es ? `<p>Responsable: ${id}.</p><ul><li>Pagos: los procesa Stripe. Nunca vemos ni guardamos los datos de tu tarjeta.</li><li>Cuenta y favoritos: si inicias sesión, se guardan en Google Firebase.</li><li>Boletín: tu correo se guarda en Brevo solo si te suscribes; puedes darte de baja en cada correo.</li><li>Envíos: compartimos tu dirección solo con el taller que fabrica y envía tu pedido.</li></ul><p>Puedes pedir el acceso, la corrección o el borrado de tus datos escribiendo a ${mail}.</p>`
        : `<p>Controller: ${id}.</p><ul><li>Payments are processed by Stripe. We never see or store your card details.</li><li>Account and favorites: if you sign in, they are stored in Google Firebase.</li><li>Newsletter: your email is stored in Brevo only if you subscribe; you can unsubscribe in every email.</li><li>Shipping: we share your address only with the workshop that makes and ships your order.</li></ul><p>You can request access, correction or deletion of your data by writing to ${mail}.</p>`,
      terminos: es ? `<p>Los precios se muestran en USD; el importe en EUR es orientativo y el cobro se realiza en USD a través de Stripe.</p><p>Cada pieza se fabrica bajo pedido tras confirmarse el pago. Al comprar aceptas estas condiciones y las políticas de envío y devoluciones.</p><p>Ley aplicable: Estado de Nuevo México (EE. UU.), sin perjuicio de los derechos que te reconozca la ley de tu país de residencia.</p>`
        : `<p>Prices are shown in USD; EUR amounts are approximate and you are charged in USD through Stripe.</p><p>Each piece is made to order once payment is confirmed. By purchasing you accept these terms and the shipping and returns policies.</p><p>Governing law: State of New Mexico (USA), without prejudice to the rights granted by the law of your country of residence.</p>`,
      cookies: es ? `<p>Usamos el almacenamiento imprescindible de tu navegador para recordar tu idioma, tu divisa, tus favoritos y tu selección.</p><p>Contamos las visitas a cada pieza de forma anónima (sin datos personales) para mostrar primero lo que más gusta. Si activamos Google Analytics, solo se carga si pulsas «Aceptar» en el aviso. No usamos cookies publicitarias.</p>`
        : `<p>We use essential browser storage to remember your language, currency, favorites and selection.</p><p>We count visits to each piece anonymously (no personal data) to show the most loved pieces first. If Google Analytics is enabled, it only loads if you click "Accept". We do not use advertising cookies.</p>`,
      envios: es ? `<p>Confección: entre 2 y 7 días laborables, porque cada pieza se produce para ti.</p><p>Envío internacional con seguimiento: normalmente entre 5 y 15 días laborables según el destino.</p><p>Los impuestos o aranceles de importación de tu país, si los hubiera, corren a cargo del comprador.</p>`
        : `<p>Production: 2 to 7 business days, because each piece is made for you.</p><p>International tracked shipping: usually 5 to 15 business days depending on destination.</p><p>Any import taxes or duties in your country are paid by the buyer.</p>`,
      devoluciones: es ? `<p>Si tu pieza llega defectuosa, dañada o no es la que pediste, escríbenos a ${mail} en los 30 días siguientes con una foto y te la reponemos o te devolvemos el dinero.</p><p>Si resides en la Unión Europea, conservas tu derecho de desistimiento de 14 días desde la entrega, salvo en productos personalizados a petición tuya.</p>`
        : `<p>If your piece arrives defective, damaged or is not what you ordered, email us at ${mail} within 30 days with a photo and we will replace it or refund you.</p><p>If you live in the European Union, you keep your 14-day right of withdrawal from delivery, except for items personalised at your request.</p>`
    };
    if (!P[key]) { homeView(); return; }
    app.innerHTML = `<section class="section"><div class="editorial legal"><h1 style="font-size:clamp(32px,7vw,56px);font-weight:300;margin-bottom:26px;text-align:center">${t('l_' + key)}</h1>${P[key]}</div></section>`;
  }

  /* ---------- Suscripción (Brevo) ---------- */
  /* Alta en la lista de correo de Brevo (solo con permiso del cliente) */
  function brevoSubscribe(email) {
    const url = (S.cfg.newsletter || {})['brevo_form_url_' + S.lang];
    if (!url || !email) return false;
    const f = document.createElement('form');
    f.action = url; f.method = 'POST'; f.target = 'subFrame'; f.hidden = true;
    f.innerHTML = '<input name="EMAIL"><input name="email_address_check" value=""><input name="locale" value="' + S.lang + '">';
    f.EMAIL.value = email;
    document.body.appendChild(f); f.submit(); setTimeout(() => f.remove(), 3000);
    return true;
  }
  function subscribe(e) {
    e.preventDefault();
    const form = e.target, url = (S.cfg.newsletter || {})['brevo_form_url_' + S.lang];
    if (!url) { $('#subMsg').textContent = t('sub_soon'); return; }
    form.action = url; form.method = 'POST'; form.target = 'subFrame';
    form.submit(); form.reset();
    $('#subMsg').textContent = t('sub_ok');
  }

  /* ---------- Aviso de alta discreto (guía gratis + acceso anticipado) ----------
     Una vez cada 14 días, tras 45 s, al 60 % de scroll o con intención de salida (solo escritorio). Nunca con la bolsa, la búsqueda
     o el visor abiertos, ni tras comprar. Sin promesas de descuento. Usa el mismo alta de Brevo (brevoSubscribe). Mide: aviso_visto / aviso_alta / aviso_cerrado. */
  const AVISO = {
    es: { eb: 'Círculo DAZMOND', h: 'Tu guía de tallas y estilo, gratis', p: 'Apúntate y te damos acceso anticipado a novedades y ventas privadas. Puedes darte de baja cuando quieras.', ph: 'Tu correo', b: 'Quiero acceso', x: 'Cerrar',
      ok: 'Gracias, ya estás en la lista.', g: 'Abrir la guía de tallas y estilo', gl: 'Ver la guía gratis', url: '/guia-de-estilo/' },
    en: { eb: 'The DAZMOND Circle', h: 'Your free size & style guide', p: 'Join and get early access to new pieces and private sales. Unsubscribe anytime.', ph: 'Your email', b: 'Get access', x: 'Close',
      ok: 'Thank you, you are on the list.', g: 'Open the size & style guide', gl: 'See the free guide', url: '/style-guide/' }
  };
  function initAviso() {
    try {
      if (MED.bot || window.__dzAviso) return;
      window.__dzAviso = 1;
      const DIAS = 14 * 864e5, last = store.get('dz_aviso', 0);
      if (store.get('dz_aviso_alta', 0) || (last && Date.now() - last < DIAS)) return;
      let hecho = false;
      const bloqueado = () => !$('#cartDrawer').hidden || !$('#searchOverlay').hidden || document.visibilityState === 'hidden' || !!$('.consent')
        || /^#\/?(gracias|panel)/.test(location.hash) || !(S.cfg.newsletter || {})['brevo_form_url_' + S.lang];
      function mostrar(origen) {
        if (hecho || bloqueado()) return false;
        hecho = true; store.set('dz_aviso', Date.now());
        const A = () => AVISO[S.lang] || AVISO.en, prev = document.activeElement;
        if (!$('#dzAvisoCss')) {
          const st = document.createElement('style'); st.id = 'dzAvisoCss';
          st.textContent = '.dz-aviso{position:fixed;left:16px;bottom:16px;z-index:80;width:min(390px,calc(100vw - 32px));box-sizing:border-box;background:#0A0A0A;color:var(--ivory);border:1px solid var(--gold);padding:20px 20px 18px;box-shadow:0 14px 44px rgba(0,0,0,.65);animation:fade .35s}'
            + '.dz-aviso:focus{outline:none}.dz-aviso h3{font-size:22px;margin:0 28px 6px 0;font-weight:300}.dz-aviso p{margin:0 0 12px;font-size:13.5px;color:var(--pearl);line-height:1.5}.dz-aviso form{display:flex;gap:8px}'
            + '.dz-aviso input{flex:1;min-width:0;padding:12px;background:#000;border:1px solid var(--line2);color:var(--ivory);font:inherit;font-size:16px}.dz-aviso .btn{padding:12px 16px;flex:0 0 auto}'
            + '.dz-aviso-x{position:absolute;top:4px;right:4px;width:40px;height:40px;font-size:24px;line-height:1;color:var(--gold)}.dz-aviso a.link-u{display:inline-block;margin-top:2px}'
            + '@media(max-width:759px){.dz-aviso{left:12px;right:12px;width:auto;bottom:calc(76px + env(safe-area-inset-bottom));padding:16px}body.has-sbar .dz-aviso{bottom:calc(142px + env(safe-area-inset-bottom))}.dz-aviso h3{font-size:19px}.dz-aviso p{font-size:13px;margin-bottom:10px}}'
            + '@media(prefers-reduced-motion:reduce){.dz-aviso{animation:none}}';
          document.head.appendChild(st);
        }
        const d = document.createElement('div');
        d.className = 'dz-aviso'; d.setAttribute('role', 'dialog'); d.setAttribute('aria-modal', 'false'); d.setAttribute('aria-labelledby', 'dzAvisoH'); d.tabIndex = -1;
        const pinta = ok => {
          const a = A();
          d.innerHTML = `<button type="button" class="dz-aviso-x" aria-label="${a.x}">&times;</button><p class="eyebrow" style="margin-bottom:6px">${a.eb}</p><h3 id="dzAvisoH">${a.h}</h3>`
            + (ok ? `<p role="status">${a.ok}</p><a class="btn btn-solid" href="${a.url}">${a.g}</a>`
              : `<p>${a.p}</p><form novalidate><input type="email" name="EMAIL" required autocomplete="email" inputmode="email" placeholder="${a.ph}" aria-label="${a.ph}"><button type="submit" class="btn btn-solid">${a.b}</button></form><a class="link-u" href="${a.url}">${a.gl}</a>`);
          d.querySelector('.dz-aviso-x').onclick = () => cerrar(true);
          const f = d.querySelector('form');
          if (f) f.onsubmit = e => {
            e.preventDefault();
            const em = f.EMAIL.value.trim();
            if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(em)) { f.EMAIL.setCustomValidity(' '); f.EMAIL.reportValidity(); f.EMAIL.setCustomValidity(''); f.EMAIL.focus(); return; }
            if (!brevoSubscribe(em)) return;
            store.set('dz_aviso_alta', 1); ok1 = true;
            MED.evt(['aviso_alta', 'aviso_alta__' + origen]);
            pinta(true); d.focus();
          };
        };
        let ok1 = false;
        function cerrar(medir) {
          if (medir && !ok1) MED.evt(['aviso_cerrado', 'aviso_cerrado__' + origen]);
          document.removeEventListener('keydown', esc1); d.remove();
          try { if (prev && prev.focus) prev.focus({ preventScroll: true }); } catch (e) { /* sin foco previo */ }
        }
        const esc1 = e => { if (e.key === 'Escape') cerrar(true); };
        document.addEventListener('keydown', esc1);
        pinta(false); document.body.appendChild(d);
        try { d.focus({ preventScroll: true }); } catch (e) { /* sin foco */ }
        MED.evt(['aviso_visto', 'aviso_visto__' + origen]);
        return true;
      }
      const prueba = o => { if (!hecho && !mostrar(o)) return false; quitar(); return true; };
      const onScroll = () => {
        const h = document.documentElement.scrollHeight - innerHeight;
        if (h > 400 && scrollY / h >= 0.6) prueba('scroll');
      };
      const onOut = e => { if (e.clientY <= 0 && !e.relatedTarget) prueba('salida'); };
      let timer = null, reintento = null;
      function quitar() { removeEventListener('scroll', onScroll); document.removeEventListener('mouseout', onOut); clearTimeout(timer); clearInterval(reintento); }
      addEventListener('scroll', onScroll, { passive: true });
      if (matchMedia('(hover:hover) and (pointer:fine)').matches) document.addEventListener('mouseout', onOut);
      timer = setTimeout(() => {  /* a los 45 s; si algo lo tapa (bolsa abierta, aviso de cookies), reintenta cada 10 s hasta 3 min */
        if (prueba('tiempo')) return;
        let n = 0; reintento = setInterval(() => { if (prueba('tiempo') || ++n > 17) quitar(); }, 10000);
      }, 45000);
    } catch (e) { /* el aviso nunca debe romper la tienda */ }
  }

  /* ---------- Firebase (opcional, plan gratuito) ---------- */
  function loadScript(src) { return new Promise((ok, ko) => { const s = document.createElement('script'); s.src = src; s.onload = ok; s.onerror = ko; document.head.appendChild(s); }); }
  async function initFirebase() {
    const c = S.cfg.firebase;
    if (!c || !c.apiKey) return;
    try {
      const v = 'https://www.gstatic.com/firebasejs/10.12.2/';
      await loadScript(v + 'firebase-app-compat.js');
      await Promise.all([loadScript(v + 'firebase-auth-compat.js'), loadScript(v + 'firebase-firestore-compat.js')]);
      firebase.initializeApp(c);
      S.db = firebase.firestore();
      trackQueue.splice(0).forEach(x => track(x[0], x[1]));
      firebase.auth().onAuthStateChanged(async u => {
        S.user = u;
        if (u) {
          const doc = await S.db.collection('users').doc(u.uid).get();
          const remote = (doc.exists && doc.data().favs) || [];
          S.favs = Array.from(new Set(remote.concat(S.favs)));
          store.set('dz_favs', S.favs); syncFavs(); updateCounts();
        }
        if (location.hash.startsWith('#/cuenta')) accountView();
      });
    } catch (err) { console.log('Firebase no disponible', err); }
  }
  function authError(e) {
    const c = (e && e.code) || '';
    toast(/wrong-password|user-not-found|invalid-credential|invalid-login/.test(c) ? t('e_wrong') : /email-already/.test(c) ? t('e_used')
      : /weak-password/.test(c) ? t('e_weak') : /invalid-email/.test(c) ? t('e_mail') : (e.message || c));
  }
  function login() { if (window.firebase) firebase.auth().signInWithPopup(new firebase.auth.GoogleAuthProvider()).catch(e => toast(e.message)); }
  function syncFavs() {
    if (S.user && S.db) S.db.collection('users').doc(S.user.uid).set({ favs: S.favs, updated: Date.now() }, { merge: true }).catch(() => {});
  }

  /* ---------- Visitas por pieza (Firebase, sin datos personales) ---------- */
  const trackQueue = [];
  function track(kind, id) {
    if (!S.db) { trackQueue.push([kind, id]); return; }
    try {
      const day = new Date().toISOString().slice(0, 10).replace(/-/g, '');
      S.db.collection('stats').doc(day).set({ [kind]: { [id]: firebase.firestore.FieldValue.increment(1) } }, { merge: true }).catch(() => {});
    } catch (e) { /* sin conexión */ }
  }

  /* ---------- Medición comercial v2 (anónima: sin nombres, correos ni direcciones) ----------
     Cuenta por separado: real (clientes), prueba (?prueba=1, solo esa pestaña) e interno (?interno=1, este navegador).
     Robots y navegadores automáticos no se cuentan. Visitante = navegador anónimo; sesión = 30 min sin actividad.
     Cada ficha / carrito / pagar / intento (pulsó comprar sin elegir talla) se cuenta una vez por sesión y producto. Se guarda en Firebase (stats/m2_AAAAMMDD). */
  const MED = (() => {
    const M = { bucket: 'real', bot: false, ready: false };
    try {
      const qs = new URLSearchParams(location.search);
      if (qs.get('interno') === '1') store.set('dz_interno', 1);
      if (qs.get('interno') === '0') store.set('dz_interno', 0);
      if (qs.get('prueba') === '1') sessionStorage.setItem('dz_prueba', '1');
      if (qs.get('prueba') === '0') sessionStorage.removeItem('dz_prueba');
      const ua = navigator.userAgent || '';
      M.motivo = navigator.webdriver || /headless|phantom|selenium|puppeteer|playwright/i.test(ua) ? 'navegador_automatizado'
        : (/bot|crawl|spider|slurp|lighthouse|pagespeed|preview|facebookexternalhit|embedly|python|curl|wget|httpclient|monitor|uptime|scrap/i.test(ua) ? 'agente_conocido' : '');
      M.bot = !!M.motivo;
      M.bucket = sessionStorage.getItem('dz_prueba') === '1' ? 'prueba' : (store.get('dz_interno', 0) ? 'interno' : 'real');
    } catch (e) { M.bot = true; M.motivo = 'navegador_automatizado'; }
    const day = () => new Date().toISOString().slice(0, 10).replace(/-/g, '');
    const clean = s => String(s || '').toLowerCase().replace(/[^a-z0-9_\-]/g, '').slice(0, 40) || 'na';
    const q = k => '`' + String(k).replace(/[`\\]/g, '') + '`';
    let queue = [];
    function send(keys, cubo) {  /* cubo = 'robot' solo para contar robots aparte (sin datos personales); por defecto el de la visita */
      if (!keys.length || (M.bot && cubo !== 'robot')) return;
      const c = (S.cfg && S.cfg.firebase) || {};
      if (!c.apiKey || !c.projectId) return;
      const doc = `projects/${c.projectId}/databases/(default)/documents/stats/m2_${day()}`;
      const body = { writes: [{ update: { name: doc, fields: {} }, updateMask: { fieldPaths: [] },
        updateTransforms: keys.map(k => ({ fieldPath: 'views.' + q((cubo || M.bucket) + '__' + k), increment: { integerValue: '1' } })) }] };
      try {
        fetch(`https://firestore.googleapis.com/v1/projects/${c.projectId}/databases/(default)/documents:commit?key=${c.apiKey}`,
          { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), keepalive: true }).catch(() => {});
      } catch (e) { /* sin conexión */ }
    }
    function emit(keys) { if (M.ready) send(keys); else queue = queue.concat(keys); }
    function fuente() {
      try {
        const qs = new URLSearchParams(location.search);
        const u = qs.get('utm_source') || qs.get('ref');
        if (u) return 'utm_' + clean(u);
        if (!document.referrer) return 'directo';
        const h = new URL(document.referrer).hostname.replace(/^(www|m|l|lm|web|mobile)\./, '');
        if (h === location.hostname || h.endsWith('.' + location.hostname)) return 'interna';
        const map = [[/google\./, 'google'], [/bing\.|duckduckgo|yahoo\.|ecosia|yandex|baidu|brave/, 'otros_buscadores'],
          [/instagram/, 'instagram'], [/facebook|fb\.com|fb\.me/, 'facebook'], [/pinterest|pin\.it/, 'pinterest'],
          [/tiktok/, 'tiktok'], [/threads\./, 'threads'], [/(^|\.)t\.co$|twitter|(^|\.)x\.com$/, 'x'],
          [/youtube|youtu\.be/, 'youtube'], [/stripe\.com/, 'stripe'], [/mail|outlook|brevo|sendibt/, 'correo']];
        for (const [re, n] of map) if (re.test(h)) return n;
        return 'otras_webs';
      } catch (e) { return 'directo'; }
    }
    function dispositivo() {
      const ua = navigator.userAgent || '';
      if (/iPad|Tablet|PlayBook|Silk|(Android(?!.*Mobile))/i.test(ua)) return 'tablet';
      return /Mobi|iPhone|Android/i.test(ua) ? 'movil' : 'ordenador';
    }
    function zona() {
      let tz = 'na'; try { tz = Intl.DateTimeFormat().resolvedOptions().timeZone || 'na'; } catch (e) { /* */ }
      return String(tz).replace(/[`\\]/g, '').slice(0, 40);
    }
    /* Visita de 0 segundos: la página se cierra o se oculta en menos de 1,5 s sin ningún gesto (clic, toque, tecla, desplazamiento).
       Una persona lo hace de vez en cuando; una ráfaga desde la misma zona horaria es un robot (scripts/trafico_bots.py lo separa). */
    function vigilarSalida() {
      const t0 = Date.now(); let tocado = false, enviado = false;
      const toca = () => { tocado = true; };
      ['pointerdown', 'keydown', 'touchstart', 'wheel', 'scroll', 'mousemove'].forEach(ev => addEventListener(ev, toca, { passive: true, once: true }));
      const salida = () => {
        if (tocado || enviado || M.bucket !== 'real' || Date.now() - t0 > 1500) return;
        enviado = true; emit(['rb0', 'rb0tz__' + zona()]);
      };
      addEventListener('pagehide', salida);
      document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') salida(); });
    }
    /* Velocidad real de los clientes (Core Web Vitals): LCP, CLS e INP en el 20 % de las sesiones.
       Solo se guardan contadores por tramos (p. ej. LCP hasta 2500 ms) + dispositivo + tipo de página: nada personal. */
    const TRAMOS = { lcp: [1000, 1500, 2000, 2500, 3000, 4000, 6000, 10000], cls: [10, 50, 100, 150, 250, 500], inp: [100, 150, 200, 300, 500] };
    function tramo(m, v) { const t = TRAMOS[m].find(x => v <= x); return t === undefined ? 99999 : t; }
    function tipoPagina() {
      const h = location.hash.replace(/^#\/?/, '').split('/')[0], p = location.pathname;
      if (window.DZ_PRODUCT || h === 'p' || /^\/p\//.test(p)) return 'ficha';
      if (h === 'c' || /^\/(shop|tienda|collections|colecciones)\//.test(p)) return 'tienda';
      if (!h && /^\/(index\.html)?$/.test(p)) return 'portada';
      return 'otra';
    }
    function medirVelocidad() {
      try {
        if (M.bucket !== 'real' || !window.PerformanceObserver) return;
        const s0 = store.get('dz_ses', null);
        if (!s0) return;
        if (s0.vm === undefined) { s0.vm = Math.random() < 0.2; store.set('dz_ses', s0); }
        if (!s0.vm) return;
        const v = { lcp: null, cls: 0, inp: null }, pag = tipoPagina(); let ventana = 0, ult = 0, prim = 0, enviado = false;
        const obs = (tipo, fn, extra) => { try { new PerformanceObserver(l => l.getEntries().forEach(fn)).observe(Object.assign({ type: tipo, buffered: true }, extra || {})); } catch (e) { /* el navegador no lo mide */ } };
        obs('largest-contentful-paint', e => { v.lcp = e.startTime; });
        obs('layout-shift', e => {  // CLS = la ventana de 5 s (máx. 1 s entre saltos) con más desplazamiento
          if (e.hadRecentInput) return;
          if (ventana && e.startTime - ult < 1000 && e.startTime - prim < 5000) ventana += e.value; else { ventana = e.value; prim = e.startTime; }
          ult = e.startTime; v.cls = Math.max(v.cls, ventana);
        });
        obs('event', e => { if (e.interactionId && (v.inp === null || e.duration > v.inp)) v.inp = e.duration; }, { durationThreshold: 40 });
        const enviar = forzar => {
          if (enviado || (forzar !== true && document.visibilityState !== 'hidden')) return;
          enviado = true;
          const dev = dispositivo(), k = [];
          if (v.lcp !== null) k.push('vr__lcp__' + tramo('lcp', v.lcp) + '__' + dev + '__' + pag);
          k.push('vr__cls__' + tramo('cls', Math.round(v.cls * 1000)) + '__' + dev + '__' + pag);
          if (v.inp !== null) k.push('vr__inp__' + tramo('inp', v.inp) + '__' + dev + '__' + pag);
          k.push('vr__n__' + dev + '__' + pag);
          send(k);
        };
        document.addEventListener('visibilitychange', () => enviar()); addEventListener('pagehide', () => enviar(true));
      } catch (e) { /* sin medición de velocidad */ }
    }
    // sesión (30 minutos sin actividad) y visitante del día
    const now = Date.now();
    let ses = store.get('dz_ses', null);
    const nueva = !ses || (now - (ses.t || 0)) > 30 * 60 * 1000;
    if (nueva) ses = { id: Math.random().toString(36).slice(2), t: now, seen: {} };
    ses.t = now; store.set('dz_ses', ses);
    if (!M.bot) {
      const k = [];
      if (!store.get('dz_vid', null)) { store.set('dz_vid', Math.random().toString(36).slice(2)); k.push('visitantes_nuevos'); }
      if (store.get('dz_vday', '') !== day()) { store.set('dz_vday', day()); k.push('visitantes'); }
      if (nueva) {
        k.push('sesiones', 'src__' + fuente(), 'dev__' + dispositivo(),
          'lang__' + clean((navigator.language || 'na').slice(0, 2)), 'tz__' + zona());
      }
      emit(k);
      vigilarSalida(); medirVelocidad();
    }
    // API pública del módulo
    M.start = () => {
      M.ready = true; const k = queue; queue = []; send(k);
      /* Robots: se cuentan aparte (cubo «robot»: solo cuántos y por qué motivo), nunca con los clientes. Sin datos personales. */
      if (M.bot && M.bucket === 'real') send(['cargas', 'motivo__' + M.motivo], 'robot');
    };
    M.page = () => { if (!M.bot) emit(['paginas']); };
    M.evt = keys => { if (!M.bot) emit(keys); };  /* eventos sueltos (p. ej. el aviso de alta); mismo cubo y mismas reglas anónimas */
    /* Búsquedas internas (anónimas): texto normalizado (solo a-z, 0-9 y espacios, máx. 40 letras y 5 palabras) y nº de resultados.
       Se descartan las que parecen datos personales (arroba, 6 o más cifras). Una vez por sesión y texto; máx. 8 por sesión. */
    M.search = (txt, n) => {
      if (M.bot || M.bucket !== 'real') return;
      const t = String(txt || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
      if (t.includes('@') || /\d{6,}/.test(t.replace(/[\s.\-]/g, ''))) return;
      const w = t.replace(/[^a-z0-9 ]+/g, ' ').trim().replace(/\s+/g, ' ').slice(0, 40).trim();
      if (w.length < 2 || w.split(' ').length > 5) return;
      const s = store.get('dz_ses', null) || ses; s.seen = s.seen || {};
      if (s.seen['q:' + w] || Object.keys(s.seen).filter(x => x.startsWith('q:')).length >= 8) return;
      s.seen['q:' + w] = 1; store.set('dz_ses', s);
      const tr = n === 0 ? '0' : n <= 5 ? '1_5' : n <= 23 ? '6_23' : '24mas', id = w.replace(/ /g, '_');
      emit(['busquedas', 'bn__' + tr, 'bq__' + id].concat(n === 0 ? ['bq0__' + id] : []));
    };
    M.step = (paso, id) => {  // paso: ficha | carrito | pagar
      if (M.bot || !id) return;
      const s = store.get('dz_ses', null) || ses;
      s.seen = s.seen || {};
      const k = [];
      if (!s.seen[paso]) { s.seen[paso] = 1; k.push('ses_' + paso); }
      const total = { ficha: 'fichas', carrito: 'carritos', pagar: 'pagar_web', intento: 'intentos_talla' }[paso] || paso;
      if (!s.seen[paso + ':' + id]) { s.seen[paso + ':' + id] = 1; k.push(total, 'item_' + paso + '__' + id); }
      s.t = Date.now(); store.set('dz_ses', s);
      emit(k);
    };
    return M;
  })();

  /* ---------- Analítica de la web ---------- */
  function initAnalytics() {
    const a = S.cfg.analytics || {};
    if (a.cloudflare_token && MED.bucket === 'real' && !MED.bot) {  // sin cookies: no necesita aviso
      const s = document.createElement('script');
      s.defer = true; s.src = 'https://static.cloudflareinsights.com/beacon.min.js';
      s.setAttribute('data-cf-beacon', JSON.stringify({ token: a.cloudflare_token, spa: true }));
      document.head.appendChild(s);
    }
    if (a.ga4_id) {
      const choice = store.get('dz_consent', null);
      if (choice === 'yes') loadGA(a.ga4_id);
      else if (choice === null) consentBanner(a.ga4_id);
    }
  }
  function loadGA(id) {
    const s = document.createElement('script');
    s.async = true; s.src = 'https://www.googletagmanager.com/gtag/js?id=' + encodeURIComponent(id);
    document.head.appendChild(s);
    window.dataLayer = window.dataLayer || [];
    window.gtag = function () { window.dataLayer.push(arguments); };
    gtag('js', new Date()); gtag('config', id, { anonymize_ip: true });
  }
  function consentBanner(id) {
    const d = document.createElement('div');
    d.className = 'consent';
    d.innerHTML = `<p>${t('cookie_t')}</p><div><button class="btn" data-c="no">${t('reject')}</button><button class="btn btn-solid" data-c="yes">${t('accept')}</button></div>`;
    document.body.appendChild(d);
    $$('[data-c]', d).forEach(b => { b.onclick = () => { store.set('dz_consent', b.dataset.c); if (b.dataset.c === 'yes') loadGA(id); d.remove(); }; });
  }

  init();
})();

(function () { try { var s = document.createElement("script"); s.src = "/assets/mejora-web.js"; s.defer = true; document.head.appendChild(s); } catch (e) {} })();
