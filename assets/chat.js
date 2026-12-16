/* DAZMOND & Co. — Concierge DAZMOND (asistente virtual de la casa, inglés y español).
   Acompaña al cliente: busca piezas en data/index.json (el mismo que ya carga la tienda), ayuda con la talla
   (lleva al recomendador y a la guía de tallas de la ficha) y responde sobre envíos, devoluciones, pagos y pedidos
   usando SOLO lo que dicen policies/ y los textos de la tienda. Lo que no sabe pasa a una persona (info@dazmond.com).
   Sin servidor, sin cuentas y sin recoger datos: todo ocurre en el navegador. sessionStorage solo recuerda que ya se saludó. */
(function () {
  'use strict';
  if (window.__dzConcierge) return;
  window.__dzConcierge = true;

  var SUPPORT = 'info@dazmond.com';  // el mismo correo que la web, las políticas y Merchant Center
  var GREET_KEY = 'dz_cc_greeted';
  var GREET_MS = 20000;
  /* Carpeta raíz de la tienda: la de este script (assets/chat.js) o DZ_BASE en las fichas */
  var BASE = (function () {
    try {
      var s = document.currentScript && document.currentScript.src;
      if (s) return s.replace(/assets\/chat\.js.*$/, '');
    } catch (e) { /* sigue */ }
    return new URL(window.DZ_BASE || './', location.href).href;
  })();

  /* ---------- Textos ---------- */
  var T = {
    es: {
      btn: 'Concierge', title: 'Concierge DAZMOND', sub: 'Asistente virtual de la casa',
      hello: 'Bienvenido a DAZMOND. Soy su concierge virtual: puedo ayudarle a encontrar una pieza, elegir talla o resolver dudas de envíos y pedidos.',
      ph: 'Escriba su consulta…', send: 'Enviar', close: 'Cerrar', human: 'Hablar con una persona', open: 'Abrir el Concierge DAZMOND',
      bubble: 'Hola, soy el Concierge DAZMOND. ¿Le ayudo con la talla o a encontrar algo?',
      chips: { find: 'Buscar una pieza', size: 'Ayuda con la talla', envio: 'Envíos y plazos', pedido: 'Mi pedido', devol: 'Devoluciones', pago: 'Pagos' },
      findIntro: 'Con mucho gusto. Dígame qué busca con sus palabras: tipo de pieza, color, para quién y presupuesto. Por ejemplo:',
      examples: ['vestido negro', 'sudadera hombre', 'regalo para ella menos de 50'],
      found: 'Le propongo estas piezas:', refine: 'Si quiere afinar, dígame color, para quién o presupuesto.',
      none: 'No encuentro una pieza así. Pruebe con otro tipo de prenda, color o presupuesto, o escriba a nuestro equipo.',
      view: 'Ver pieza', fallback: 'Eso lo resuelve mejor una persona de nuestro equipo. Pulse «Hablar con una persona» y le llegará su mensaje con la página en la que está.',
      thanks: 'A su servicio. Si necesita algo más, aquí estoy.', hi: '¡Hola! ¿En qué puedo ayudarle?',
      a: {
        envio: 'El envío es gratis en todos los pedidos y el precio que ve ya lo incluye. Cada pieza se confecciona bajo pedido en 2 a 7 días laborables y la entrega con seguimiento suele tardar de 5 a 15 días laborables según el destino. Enviamos a EE. UU., Canadá, Reino Unido, la Unión Europea y la mayoría de países; fuera de EE. UU., los aranceles de importación, si los hubiera, los paga el comprador.',
        pedido: 'Cuando su pedido sale del taller le enviamos por correo el número de seguimiento, y tras cada compra recibe el recibo en su correo. Si no lo encuentra, revise la carpeta de spam o escríbanos con su referencia de pago y se lo buscamos.',
        devol: 'Al fabricarse por encargo no aceptamos devoluciones por cambio de opinión o de talla. Si la pieza llega dañada, defectuosa o equivocada, escríbanos en los 30 días siguientes a la entrega con el número de pedido y una foto: le enviamos otra gratis o le devolvemos el dinero, como prefiera, sin tener que devolverla. Los reembolsos llegan al mismo medio de pago en 5 a 10 días laborables. En la UE conserva el derecho de desistimiento de 14 días, salvo en productos personalizados.',
        pago: 'El pago se hace con Stripe, cifrado: tarjeta y los monederos digitales que muestre la página de pago. Puede ver los precios en dólares o en euros, y el envío ya está incluido.'
      },
      size: {
        generic: 'Cada pieza se fabrica bajo pedido y no aceptamos cambios por talla, así que conviene elegirla bien. Abra una pieza y le llevo a su guía de tallas y al buscador de talla. Mientras tanto, así se mide:',
        tip: 'Use una cinta métrica flexible, sobre ropa ligera, sin apretar. Si duda entre dos tallas, elija la mayor para un ajuste cómodo.',
        how: ['Pecho: rodee con la cinta la parte más ancha del pecho, por debajo de las axilas y por la espalda. Manténgala recta y ajustada, sin apretar.',
          'Cintura: mida alrededor de su cintura natural, la parte más estrecha del torso, normalmente justo encima del ombligo. Respire con normalidad.',
          'Cadera: mida alrededor de la parte más ancha de la cadera y los glúteos, con los pies juntos.',
          'Pie: apoye el pie en un folio pegado a una pared, marque el dedo más largo y el talón, y mida la distancia entre las dos marcas. Mida los dos pies y use el mayor.'],
        pdp: 'En esta pieza le acompaño con la talla. Escriba su medida en «Encuentre su talla» y se la marcamos, o consulte la guía con las medidas de cada talla. Recuerde que se confecciona bajo pedido y no admite cambios por talla.',
        pdpNone: 'Para esta pieza todavía no tenemos tabla de medidas. Mídase como se explica y escríbanos su medida: le decimos su talla.',
        opts: 'Las opciones de tamaño de esta pieza aparecen en su ficha, bajo «Talla». Si necesita ayuda para elegir, escríbanos.',
        fit: 'Encuentre mi talla', guide: 'Guía de tallas', ask: 'Escribir mi medida'
      },
      mail_subject: 'Consulta desde dazmond.com', mail_hello: 'Hola, equipo DAZMOND:', mail_q: 'Mi consulta:', mail_page: 'Página', mail_piece: 'Pieza',
      more: 'Más información', faq: 'Ver todas las preguntas', faqUrl: 'preguntas/', pol: { envio: 'policies/shipping/', devol: 'policies/returns/' }
    },
    en: {
      btn: 'Concierge', title: 'DAZMOND Concierge', sub: 'The house’s virtual assistant',
      hello: 'Welcome to DAZMOND. I am your virtual concierge: I can help you find a piece, choose your size or answer questions about shipping and orders.',
      ph: 'Type your question…', send: 'Send', close: 'Close', human: 'Talk to a person', open: 'Open the DAZMOND Concierge',
      bubble: 'Hello, I am the DAZMOND Concierge. May I help with sizing or finding something?',
      chips: { find: 'Find a piece', size: 'Size help', envio: 'Shipping & delivery', pedido: 'My order', devol: 'Returns', pago: 'Payments' },
      findIntro: 'With pleasure. Tell me what you are looking for in your own words: type of piece, colour, who it is for and budget. For example:',
      examples: ['black dress', 'men’s hoodie', 'gift for her under 50'],
      found: 'May I suggest these pieces:', refine: 'To narrow it down, tell me a colour, who it is for or a budget.',
      none: 'I cannot find a piece like that. Try another type of garment, colour or budget, or write to our team.',
      view: 'View piece', fallback: 'A member of our team can answer that best. Tap “Talk to a person” and your message will reach us together with the page you are on.',
      thanks: 'My pleasure. If you need anything else, I am here.', hi: 'Hello! How may I help you?',
      a: {
        envio: 'Shipping is free on every order and already included in the price you see. Each piece is made to order in 2 to 7 business days, and tracked delivery usually takes 5 to 15 business days depending on the destination. We ship to the United States, Canada, the United Kingdom, the European Union and most other countries; outside the US, import duties, if any, are paid by the buyer.',
        pedido: 'When your order leaves our atelier we email you the tracking number, and after each purchase you receive your receipt by email. If you cannot find it, check your spam folder or write to us with your payment reference and we will look it up.',
        devol: 'As pieces are made to order, we cannot accept returns for change of mind or wrong size. If an item arrives damaged, defective or wrong, email us within 30 days of delivery with your order number and a photo: we will send a free replacement or a full refund, whichever you prefer, with no need to send it back. Refunds go to the original payment method within 5 to 10 business days. EU customers keep their 14-day right of withdrawal, except for personalised items.',
        pago: 'Checkout is handled by Stripe and encrypted: card and the digital wallets shown on the payment page. You can see prices in US dollars or euros, and shipping is already included.'
      },
      size: {
        generic: 'Every piece is made to order and size exchanges are not accepted, so it is worth choosing carefully. Open a piece and I will take you to its size guide and size finder. Meanwhile, here is how to measure:',
        tip: 'Use a flexible measuring tape over light clothing, snug but not tight. If you are between two sizes, choose the larger one for a comfortable fit.',
        how: ['Chest: wrap the tape around the fullest part of your chest, under your armpits and across your shoulder blades. Keep it level and snug, not tight.',
          'Waist: measure around your natural waistline, the narrowest part of your torso, usually just above the belly button. Breathe normally.',
          'Hips: measure around the fullest part of your hips and seat, keeping your feet together.',
          'Foot: stand on a sheet of paper against a wall, mark your longest toe and your heel, and measure the distance between the marks. Measure both feet and use the larger.'],
        pdp: 'I will help you with the size on this piece. Enter your measurement in “Find my size” and we will select it for you, or open the guide with the measurements of every size. Remember it is made to order and size exchanges are not accepted.',
        pdpNone: 'We do not have a measurement chart for this piece yet. Measure yourself as explained and send us your measurement: we will tell you your size.',
        opts: 'The size options for this piece are shown on its page, under “Size”. If you need help choosing, write to us.',
        fit: 'Find my size', guide: 'Size guide', ask: 'Send my measurement'
      },
      mail_subject: 'Question from dazmond.com', mail_hello: 'Hello DAZMOND team,', mail_q: 'My question:', mail_page: 'Page', mail_piece: 'Piece',
      more: 'More information', faq: 'View all questions', faqUrl: 'faq/', pol: { envio: 'policies/shipping/', devol: 'policies/returns/' }
    }
  };

  /* ---------- Utilidades ---------- */
  function lang() { return (document.documentElement.lang || 'es').slice(0, 2) === 'en' ? 'en' : 'es'; }
  function h(tag, attrs, text) {
    var e = document.createElement(tag);
    for (var k in attrs || {}) e.setAttribute(k, attrs[k]);
    if (text != null) e.textContent = text;
    return e;
  }
  function norm(s) { return String(s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, ''); }
  function lsGet(k) { try { return JSON.parse(localStorage.getItem(k)); } catch (e) { return null; } }
  function ssGet(k) { try { return sessionStorage.getItem(k); } catch (e) { return null; } }
  function ssSet(k, v) { try { sessionStorage.setItem(k, v); } catch (e) { /* sin almacenamiento */ } }

  /* ---------- Catálogo y divisa (los mismos datos que usa la tienda) ---------- */
  var DATA = null, DATA_P = null;
  function loadData() {
    if (DATA_P) return DATA_P;
    function j(u) { return fetch(BASE + u).then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; }); }
    DATA_P = Promise.all([j('data/index.json'), j('data/config.json')]).then(function (r) {
      DATA = { products: (r[0] && r[0].products) || [], cfg: r[1] || {} };
      DATA.products.sort(function (a, b) { return (a.rank || 999) - (b.rank || 999); });
      DATA.byId = {};
      DATA.products.forEach(function (p) { DATA.byId[p.id] = p; });
      return DATA;
    });
    return DATA_P;
  }
  function currency() {
    var c = lsGet('dz_cur');
    if (c === 'USD' || c === 'EUR') return c;
    var tz = ''; try { tz = Intl.DateTimeFormat().resolvedOptions().timeZone || ''; } catch (e) { /* nada */ }
    return /^Europe\//.test(tz) ? 'EUR' : ((DATA && DATA.cfg.default_currency) || 'USD');
  }
  function fx() { return (DATA && DATA.cfg.fx && DATA.cfg.fx.EUR) || 0.92; }
  function money(usd) {
    var eur = currency() === 'EUR';
    if (!eur) return new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(usd);
    return new Intl.NumberFormat(lang() === 'es' ? 'es-ES' : 'en-IE', { style: 'currency', currency: 'EUR', maximumFractionDigits: 0 }).format(Math.round(usd * fx()));
  }
  function priceNow(p) { return p.offer && p.offer.price_usd ? p.offer.price_usd : p.price_usd; }
  function absUrl(u) { return !u || /^(https?:|data:)/.test(u) ? u : BASE + u; }
  function plink(p) { return p.page ? BASE + 'p/' + p.id + '/' : BASE + '#/p/' + p.id; }

  /* ---------- Dónde está el cliente ---------- */
  function productId() {
    if (window.DZ_PRODUCT) return window.DZ_PRODUCT;
    var m = location.hash.match(/^#\/p\/([^/?#]+)/);
    return m ? decodeURIComponent(m[1]) : null;
  }
  function isCollection() { return /^#\/c\//.test(location.hash) || /\/shop\//.test(location.pathname); }

  /* ---------- Buscador conversacional ---------- */
  var CONCEPTS = [
    { q: /\b(t-?shirts?|tees?|camisetas?|playeras?)\b/, name: /t-?shirt|\btee\b|camiseta|tank|crop top/, cat: /camiseta|camisetas-blusas/ },
    { q: /\b(shorts?|bermudas?|pantalon(?:es)? cortos?)\b/, name: /short|bermuda/, cat: /pantalones-cortos/ },
    { q: /\b(vestid\w*|dress\w*|gowns?)\b/, name: /dress|vestido|gown/, cat: /vestidos/ },
    { q: /\b(sudader\w*|hoodies?|sweatshirts?|sweaters?|sueter\w*|jerseis?|jersey|pullovers?|crewnecks?)\b/, name: /hoodie|sweatshirt|sudadera|sweater|sueter|jersey|pullover|crewneck|fleece/, nx: /blanket|manta/, cat: /sudadera|sueter/ },
    { q: /\b(blusas?|blouses?|tops?)\b/, name: /blouse|blusa|\btop\b|tank/, cat: /camisetas-blusas/ },
    { q: /\b(camisas?|shirts?)\b/, name: /camisa|shirt/, nx: /t-?shirt|sweatshirt|polo/, cat: /\/camisas$/ },
    { q: /\b(polos?)\b/, name: /polo/, cat: /polo/ },
    { q: /\b(pantalon(?:es)?|pants|trousers?|jeans?|leggings?)\b/, name: /pant|pantalon|trouser|jean|legging/, nx: /short/, cat: /\/pantalones$/ },
    { q: /\b(faldas?|skirts?)\b/, name: /skirt|falda/, cat: /falda/ },
    { q: /\b(banadores?|trajes? de bano|swim\w*|bikinis?|trunks?|bathing)\b/, name: /swim|bikini|banador|trunk|bathing|one-piece/, cat: /trajes-bano|banador/ },
    { q: /\b(zapatos?|zapatillas?|sneakers?|shoes?|calzado|footwear|trainers?)\b/, name: /sneaker|shoe|zapatilla|trainer/, cat: /zapatillas/ },
    { q: /\b(sandalias?|sandals?|chanclas?|flip-?flops?)\b/, name: /sandal|flip|chancla|slide/, cat: /sandalias/ },
    { q: /\b(botas?|botines?|boots?)\b/, name: /boot|bota|botin/, cat: /botas/ },
    { q: /\b(pantuflas?|zapatillas de casa|slippers?|zuecos?|clogs?)\b/, name: /slipper|pantufla|clog|zueco/, cat: /pantuflas|zuecos/ },
    { q: /\b(bolsos?|bolsas?|bags?|carteras?|wallets?|totes?|purses?|handbags?)\b/, name: /bag|bolso|wallet|cartera|tote|purse|backpack|mochila/, cat: /bolsos-carteras/ },
    { q: /\b(gorros?|gorras?|sombreros?|hats?|caps?|beanies?)\b/, name: /beanie|hat|cap\b|gorro|gorra|sombrero/, cat: /gorro/ },
    { q: /\b(bufandas?|scarf|scarves|pashminas?)\b/, name: /scarf|bufanda|pashmina/, cat: /bufanda/ },
    { q: /\b(chaquetas?|jackets?|abrigos?|coats?|parkas?|blazers?|americanas?|cazadoras?)\b/, name: /jacket|chaqueta|coat|abrigo|parka|blazer|americana|bomber/, cat: /abrigo|chaqueta|americana|blazer/ },
    { q: /\b(pijamas?|pajamas?|pyjamas?|robes?|batas?|albornoz|bathrobe)\b/, name: /pajama|pijama|robe|bata|albornoz/, cat: /pijama|batas/ },
    { q: /\b(ropa interior|underwear|lenceria|lingerie|boxers?|bras?|panties|briefs?)\b/, name: /underwear|lingerie|boxer|bra\b|panty|brief/, cat: /ropa-interior/ },
    { q: /\b(corbatas?|neckties?|ties?)\b/, name: /necktie|corbata|\btie\b/, cat: /$^/ },
    { q: /\b(conjuntos?|sets?|co-?ords?)\b/, name: /\bset\b|conjunto|co-?ord/, cat: /conjuntos/ },
    { q: /\b(decor\w*|hogar|home|tazas?|mugs?|cojin\w*|pillows?|cushions?|vasos?|glass\w*|mantas?|blankets?|velas?|candles?|lifestyle)\b/, name: /mug|taza|cushion|cojin|pillow|glass|vaso|blanket|manta|candle|vela|decor/, cat: /^decor/ }
  ];
  var COLORS = [
    [/\b(negr[oa]s?|black)\b/, /negr|black/], [/\b(blanc[oa]s?|white)\b/, /blanc|white/], [/\b(azul(?:es)?|blue|navy|marino)\b/, /azul|blue|navy/],
    [/\b(roj[oa]s?|red|burgundy|granate)\b/, /roj|red|burgundy|granate/], [/\b(verde?s?|green)\b/, /verd|green/], [/\b(gris(?:es)?|grey|gray)\b/, /gris|grey|gray/],
    [/\b(beige|crema|cream|stone|nude)\b/, /beige|crema|cream|stone|nude/], [/\b(rosa|rosas|pink)\b/, /rosa|pink/], [/\b(amarill[oa]s?|yellow)\b/, /amarill|yellow/],
    [/\b(morad[oa]s?|purple|violet|violeta|lila|lilac)\b/, /morad|purple|violet|lila/], [/\b(dorad[oa]s?|gold|golden|oro)\b/, /dorad|gold|oro/],
    [/\b(marron(?:es)?|brown|chocolate|camel)\b/, /marron|brown|chocolate|camel/], [/\b(naranja|orange)\b/, /naranja|orange/], [/\b(multicolor\w*|multi)\b/, /multi/]
  ];
  var WOMEN = /\b(ella|mujer(?:es)?|senora|chica|novia|esposa|madre|mama|hermana|abuela|women\w*|woman|her|hers|girls?|ladies|lady|female|wife|mom|mother|girlfriend|sister|grandma)\b/;
  var MEN = /\b(hombres?|caballero|chico|novio|marido|esposo|padre|papa|hermano|abuelo|men|mens|man|his|him|boys?|male|husband|dad|father|boyfriend|brother|guys?|grandpa)\b/;
  var STOP = /\b(de|del|para|con|sin|un|una|unos|unas|el|la|los|las|y|o|en|por|favor|quiero|quisiera|busco|buscar|buscando|necesito|algo|alguna|alguno|me|mi|mis|tu|que|hay|tienen|tiene|ver|muestrame|ensename|enseñame|i|want|wanna|looking|look|need|for|a|an|the|and|or|of|to|in|with|show|find|some|something|any|you|have|do|please|is|are|there|would|like|prefer|pieza|piezas|prenda|prendas|ropa|clothes|clothing|piece|pieces|item|items|regalo|regalos|gift|gifts|present|talla|size|de|mas|menos|bajo|hasta|maximo|max|under|below|over|above|less|more|than|up|about|around|aprox|unos|cerca|dolares?|dollars?|usd|euros?|eur|us|ella|el|buen|bonito|bonita|nice|beautiful|pretty|elegante|elegant|cheap|barato|barata)\b/g;

  function parseQuery(raw) {
    var low = raw.toLowerCase();
    var q = ' ' + norm(raw).replace(/[¿?¡!.,;:()"]/g, ' ') + ' ';
    var spec = { concept: null, colors: [], gender: null, max: null, min: null, gift: false, free: [] };
    /* Género: "él" con tilde solo se distingue antes de quitar acentos */
    if (/(^|[^a-záéíóúñ])él([^a-záéíóúñ]|$)/.test(low)) { spec.gender = 'men'; }
    /* Precio: "menos de 50", "under $50", "hasta 80 euros", "más de 100" */
    var cur = currency(), toUsd = function (n, unit) { var eur = unit ? /eur|€/.test(unit) : cur === 'EUR'; return eur ? n / fx() : n; };
    var m, num = '(\\d+(?:[.,]\\d+)?)', cu = '(?:\\s*(us\\s?\\$|\\$|€|usd|eur|euros?|dolares?|dollars?))?';
    var fnum = function (s) { return parseFloat(s.replace(',', '.')); };
    m = new RegExp('(?:menos de|bajo|hasta|maximo|max|por debajo de|under|below|less than|up to|within|no more than|<=?)\\s*(?:us)?\\s*[$€]?\\s*' + num + cu).exec(q);
    if (m) { spec.max = toUsd(fnum(m[1]), m[2]); q = q.replace(m[0], ' '); }
    m = new RegExp('(?:mas de|encima de|over|above|more than|at least|desde|from|>=?)\\s*(?:us)?\\s*[$€]?\\s*' + num + cu).exec(q);
    if (m) { spec.min = toUsd(fnum(m[1]), m[2]); q = q.replace(m[0], ' '); }
    m = new RegExp('(?:[$€]\\s*' + num + '|' + num + '\\s*(?:us\\s?\\$|\\$|€|usd|eur|euros?|dolares?|dollars?))').exec(q);
    if (m && spec.max == null) { var v = m[1] || m[2]; spec.max = toUsd(fnum(v), /€|eur/.test(m[0]) ? 'eur' : (/\$|usd|dol/.test(m[0]) ? 'usd' : null)); q = q.replace(m[0], ' '); }
    q = q.replace(/\b\d+(?:[.,]\d+)?\b/g, ' ');
    /* Regalo, género, color, tipo de pieza */
    if (/\b(regalos?|gifts?|presents?)\b/.test(q)) spec.gift = true;
    if (!spec.gender) { if (WOMEN.test(q)) spec.gender = 'women'; else if (MEN.test(q)) spec.gender = 'men'; }
    q = q.replace(WOMEN, ' ').replace(MEN, ' ');
    COLORS.forEach(function (c) { if (c[0].test(q)) { spec.colors.push(c[1]); q = q.replace(c[0], ' '); } });
    for (var i = 0; i < CONCEPTS.length; i++) {
      if (CONCEPTS[i].q.test(q)) { spec.concept = CONCEPTS[i]; q = q.replace(CONCEPTS[i].q, ' '); break; }
    }
    spec.free = q.replace(STOP, ' ').split(/[^a-z0-9]+/).filter(function (w) { return w.length >= 3; });
    return spec;
  }
  function specUseful(s) { return !!(s.concept || s.colors.length || s.gender || s.max != null || s.min != null || s.gift); }

  function catGender(p) {
    var c = (p.categories || [''])[0];
    return /^(mujer|calzado-mujer)\//.test(c) ? 'women' : /^(hombre|calzado-hombre)\//.test(c) ? 'men' : null;
  }
  function searchProducts(spec) {
    var list = DATA.products.filter(function (p) { return p.available !== false && priceNow(p) > 0; });
    var isDecor = function (p) { return /^decor/.test((p.categories || [''])[0]); };
    if (spec.gender) list = list.filter(function (p) { var g = catGender(p); return g === spec.gender || (!g && spec.gift && isDecor(p)); });
    if (spec.max != null) list = list.filter(function (p) { return priceNow(p) <= spec.max + 0.001; });
    if (spec.min != null) list = list.filter(function (p) { return priceNow(p) >= spec.min - 0.001; });
    spec.colors.forEach(function (rx) { list = list.filter(function (p) { return rx.test(norm((p.color || '') + ' ' + p.name_en + ' ' + p.name_es)); }); });
    if (spec.concept) {
      var c = spec.concept;
      var byName = list.filter(function (p) { var n = norm(p.name_en + ' ' + p.name_es); return c.name.test(n) && !(c.nx && c.nx.test(n)); });
      list = byName.length ? byName : list.filter(function (p) { return (p.categories || []).some(function (k) { return c.cat.test(k); }); });
    }
    var scored = list.map(function (p) {
      var n = norm(p.name_en + ' ' + p.name_es), hits = 0;
      spec.free.forEach(function (w) { if (n.indexOf(w) >= 0) hits++; });
      return { p: p, s: hits };
    });
    if (spec.free.length && !spec.concept && !spec.gift) scored = scored.filter(function (x) { return x.s > 0; });
    scored.sort(function (a, b) { return b.s - a.s || (a.p.rank || 999) - (b.p.rank || 999); });
    var seen = {}, out = [];
    scored.forEach(function (x) { var k = x.p.cg || x.p.id; if (!seen[k]) { seen[k] = 1; out.push(x.p); } });
    return out;
  }

  /* ---------- Intenciones ---------- */
  var INTENTS = [
    ['human', /\b(persona|humano|agente|asesor|human|person|agent|advisor|contacto|contactar|contact|hablar con|speak|queja|complaint|reclam\w*|telefono|phone|llamar|call)\b/],
    ['pedido', /\b(pedido|mi compra|seguimiento|rastre\w*|tracking|track|order|donde esta|where is|cuando llega|when will|status|estado)\b/],
    ['devol', /\b(devol\w*|reembols\w*|refund\w*|return\w*|cambiar|cambio|exchange|defect\w*|danad\w*|damaged|broken|roto|equivocad\w*|wrong item|desist\w*|cancel\w*)\b/],
    ['pago', /\b(pago|pagos|pagar|pay|payment|payments|tarjeta|card|stripe|paypal|apple pay|google pay|klarna|afterpay|cuotas|installments?|seguro|secure|checkout)\b/],
    ['envio', /\b(envios?|enviar|enviais|ship\w*|deliver\w*|entrega\w*|plazos?|cuanto tarda|how long|arancel\w*|duties|duty|aduana\w*|customs|paises|countries|internacional|international|gastos|free shipping|gratis|free)\b/],
    ['talla', /\b(tallas?|sizes?|sizing|medir\w*|mido|midas|medidas?|measure\w*|measurements?|que talla|which size|guia de tallas|fit|ajuste|queda)\b/],
    ['gracias', /\b(gracias|thanks|thank you|thx|perfecto|perfect|genial|great)\b/],
    ['hola', /^\s*(hola|buenas|buenos dias|buenas tardes|hello|hi|hey|good morning|good evening|good afternoon)\b/]
  ];
  function intentOf(raw) {
    var q = norm(raw);
    for (var i = 0; i < INTENTS.length; i++) if (INTENTS[i][1].test(q)) return INTENTS[i][0];
    return null;
  }

  /* ---------- Interfaz ---------- */
  var css = [
    '#dzc-btn,#dzc,#dzc-bub{--g:var(--gold,#C5A059);--g2:var(--gold2,#D4AF37);--iv:var(--ivory,#F5F1E8);--pe:var(--pearl,#A0A0A0);--ln:var(--line,rgba(197,160,89,.18));--ln2:var(--line2,rgba(197,160,89,.5));font-family:var(--sans,Inter,system-ui,sans-serif);box-sizing:border-box}',
    '#dzc *,#dzc-bub *{box-sizing:border-box}',
    '#dzc-btn{position:fixed;right:max(16px,env(safe-area-inset-right));bottom:max(16px,env(safe-area-inset-bottom));z-index:9998;background:#000;color:var(--g);border:1px solid var(--ln2);border-radius:999px;padding:11px 18px;font-size:11px;font-weight:400;letter-spacing:.26em;text-transform:uppercase;cursor:pointer;box-shadow:0 8px 28px rgba(0,0,0,.55);transition:opacity .3s,transform .3s,background .3s,color .3s}',
    '#dzc-btn:hover,#dzc-btn:focus-visible{background:var(--g);color:#000}',
    '#dzc-btn.away,#dzc-bub.away{opacity:0;visibility:hidden;pointer-events:none;transform:translateY(6px)}',
    '#dzc-bub{position:fixed;right:max(16px,env(safe-area-inset-right));bottom:calc(max(16px,env(safe-area-inset-bottom)) + 52px);z-index:9997;max-width:min(260px,calc(100vw - 32px));background:#0A0A0A;color:var(--iv);border:1px solid var(--ln2);padding:12px 34px 12px 14px;font-size:13px;line-height:1.5;font-weight:300;box-shadow:0 10px 32px rgba(0,0,0,.55);animation:dzcIn .5s ease both}',
    '#dzc-bub button.t{display:block;text-align:left;color:inherit;font:inherit;background:none;border:0;cursor:pointer;padding:0}',
    '#dzc-bub button.x{position:absolute;top:2px;right:2px;width:30px;height:30px;color:var(--pe);font-size:13px;cursor:pointer;background:none;border:0}',
    '#dzc{position:fixed;right:max(16px,env(safe-area-inset-right));bottom:calc(max(16px,env(safe-area-inset-bottom)) + 54px);z-index:9999;width:min(390px,calc(100vw - 32px));height:min(600px,calc(100vh - 110px));height:min(600px,calc(100dvh - 110px));display:flex;flex-direction:column;background:#0A0A0A;color:var(--iv);border:1px solid var(--ln2);box-shadow:0 18px 60px rgba(0,0,0,.7);font-size:14px;line-height:1.55;font-weight:300;animation:dzcIn .35s ease both}',
    '#dzc[hidden]{display:none}',
    '#dzc header{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:14px 16px;border-bottom:1px solid var(--ln);background:#000}',
    '#dzc header .tt{font-family:var(--serif,"Cormorant Garamond",Georgia,serif);font-size:21px;letter-spacing:.1em;color:var(--g);line-height:1.1}',
    '#dzc header small{display:block;font-size:9.5px;letter-spacing:.3em;text-transform:uppercase;color:var(--pe);margin-top:3px}',
    '#dzc header button{width:36px;height:36px;color:var(--g);font-size:16px;cursor:pointer;background:none;border:0;flex-shrink:0}',
    '#dzc .log{flex:1;min-height:0;overflow-y:auto;overflow-x:hidden;padding:16px;display:flex;flex-direction:column;gap:12px;scrollbar-width:thin}',
    '#dzc .m{max-width:92%;padding:11px 14px;overflow-wrap:anywhere}',
    '#dzc .m p+p{margin-top:8px}',
    '#dzc .b{background:#111;border:1px solid var(--ln);align-self:flex-start}',
    '#dzc .u{background:var(--g);color:#000;align-self:flex-end;font-weight:400}',
    '#dzc .m a{color:var(--g);text-decoration:underline;text-underline-offset:3px}',
    '#dzc .m ul{margin:8px 0 0 18px;color:var(--pe);font-size:13px}#dzc .m li+li{margin-top:5px}',
    '#dzc .cards{align-self:stretch;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}',
    '#dzc .card{display:flex;flex-direction:column;min-width:0;background:#111;border:1px solid var(--ln);color:var(--iv);text-decoration:none;transition:border-color .25s}',
    '#dzc .card:hover,#dzc .card:focus-visible{border-color:var(--g)}',
    '#dzc .card .im{aspect-ratio:4/5;background:#000;overflow:hidden;display:flex;align-items:center;justify-content:center}',
    '#dzc .card img{width:100%;height:100%;object-fit:cover}',
    '#dzc .card .nm{font-family:var(--serif,"Cormorant Garamond",Georgia,serif);font-size:16px;line-height:1.2;padding:9px 10px 0;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;min-height:2.6em}',
    '#dzc .card .pr{color:var(--g);font-size:12.5px;letter-spacing:.1em;padding:4px 10px 0}',
    '#dzc .card .go{color:var(--pe);font-size:9.5px;letter-spacing:.26em;text-transform:uppercase;padding:6px 10px 10px}',
    '#dzc .acts{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}',
    '#dzc .chip,#dzc .act{border:1px solid var(--ln2);background:transparent;color:var(--iv);padding:8px 12px;font-size:12px;letter-spacing:.04em;cursor:pointer;font-family:inherit;transition:background .25s,color .25s;text-align:left}',
    '#dzc .act{color:var(--g)}',
    '#dzc .chip:hover,#dzc .act:hover,#dzc .chip:focus-visible,#dzc .act:focus-visible{background:var(--g);color:#000}',
    '#dzc .chips{display:flex;gap:7px;padding:0 16px 12px;overflow-x:auto;flex-wrap:nowrap;scrollbar-width:none}',
    '#dzc .chips::-webkit-scrollbar{display:none}#dzc .chips .chip{white-space:nowrap;flex:0 0 auto}',
    '#dzc form{display:flex;border-top:1px solid var(--ln)}',
    '#dzc input{flex:1;min-width:0;background:#000;border:0;color:var(--iv);padding:14px 16px;font:inherit;font-size:16px;outline:none}',
    '#dzc input::placeholder{color:var(--pe)}#dzc input:focus-visible{box-shadow:inset 0 -2px 0 var(--g)}',
    '#dzc form button{background:var(--g);color:#000;border:0;padding:0 18px;font-size:10.5px;letter-spacing:.26em;text-transform:uppercase;cursor:pointer}',
    '#dzc .human{display:block;text-align:center;padding:11px 10px;border-top:1px solid var(--ln);color:var(--g);font-size:11px;letter-spacing:.14em;text-transform:uppercase;text-decoration:none;background:#000;overflow-wrap:anywhere}',
    '#dzc .human:hover,#dzc .human:focus-visible{background:var(--g);color:#000}',
    '#dzc button:focus-visible,#dzc a:focus-visible,#dzc-btn:focus-visible,#dzc-bub button:focus-visible{outline:2px solid var(--g2);outline-offset:2px}',
    '@keyframes dzcIn{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}',
    '@media(max-width:600px){#dzc{left:8px;right:8px;width:auto;bottom:calc(max(12px,env(safe-area-inset-bottom)) + 50px);height:min(620px,calc(100vh - 90px));height:min(620px,calc(100dvh - 90px))}#dzc-btn{padding:10px 14px;font-size:10px;letter-spacing:.2em}}',
    '@media(prefers-reduced-motion:reduce){#dzc,#dzc-bub{animation:none}#dzc-btn{transition:none}}'
  ].join('');

  function build() {
    var st = h('style'); st.textContent = css; document.head.appendChild(st);
    var btn = h('button', { id: 'dzc-btn', type: 'button', 'aria-controls': 'dzc', 'aria-expanded': 'false' });
    var box = h('section', { id: 'dzc', hidden: '', role: 'dialog', 'aria-label': 'Concierge DAZMOND' });
    document.body.appendChild(btn); document.body.appendChild(box);

    var hist = [];        /* {r:'u', t:texto} | {r:'b', f:function(L) -> nodo} */
    var userQs = [];      /* lo que escribió el cliente, solo para prellenar el correo */
    var pendingSize = false, bubble = null, built = false;
    var log, chips, form, inp, human, titleEl, subEl, closeBtn;

    function L() { return T[lang()]; }

    /* Estructura fija (se crea una vez; los textos se refrescan al cambiar de idioma) */
    function skeleton() {
      var head = h('header');
      var tw = h('div'); titleEl = h('div', { class: 'tt' }); subEl = h('small');
      tw.appendChild(titleEl); tw.appendChild(subEl); head.appendChild(tw);
      closeBtn = h('button', { type: 'button' }, '✕'); closeBtn.onclick = toggle; head.appendChild(closeBtn);
      box.appendChild(head);
      log = h('div', { class: 'log', 'aria-live': 'polite', 'aria-relevant': 'additions', tabindex: '0' }); box.appendChild(log);
      chips = h('div', { class: 'chips' }); box.appendChild(chips);
      form = h('form'); inp = h('input', { type: 'text', maxlength: '300', autocomplete: 'off', enterkeyhint: 'send' });
      var sb = h('button', { type: 'submit' }); form.appendChild(inp); form.appendChild(sb);
      form.onsubmit = function (e) { e.preventDefault(); var q = inp.value.trim(); if (q) { inp.value = ''; ask(q); } };
      box.appendChild(form);
      human = h('a', { class: 'human' }); box.appendChild(human);
      built = true;
    }
    function labels() {
      var l = L();
      btn.textContent = '✦ ' + l.btn; btn.setAttribute('aria-label', l.open);
      titleEl.textContent = l.title; subEl.textContent = l.sub;
      closeBtn.setAttribute('aria-label', l.close);
      inp.setAttribute('placeholder', l.ph); inp.setAttribute('aria-label', l.ph);
      form.lastChild.textContent = l.send;
      box.setAttribute('aria-label', l.title);
      renderChips(); renderHuman();
    }
    function renderChips() {
      var l = L(); chips.innerHTML = '';
      var keys = productId() ? ['size', 'envio', 'devol', 'find'] : ['find', 'size', 'envio', 'pedido', 'devol', 'pago'];
      keys.forEach(function (k) {
        var b = h('button', { type: 'button', class: 'chip' }, l.chips[k]);
        b.onclick = function () { chip(k); };
        chips.appendChild(b);
      });
    }
    function mailHref() {
      var l = L(), p = productId() && DATA && DATA.byId[productId()];
      var pname = p ? (lang() === 'en' ? p.name_en : p.name_es) : '';
      var body = l.mail_hello + '\n\n' + (userQs.length ? l.mail_q + '\n' + userQs.map(function (q) { return '- ' + q; }).join('\n') + '\n\n' : '') +
        (pname ? l.mail_piece + ': ' + pname + (productId() ? ' (' + productId() + ')' : '') + '\n' : '') + l.mail_page + ': ' + location.href;
      return 'mailto:' + SUPPORT + '?subject=' + encodeURIComponent(l.mail_subject + (pname ? ' — ' + pname : '')) + '&body=' + encodeURIComponent(body);
    }
    function renderHuman() { human.textContent = L().human + ' · ' + SUPPORT; human.setAttribute('href', mailHref()); }

    function renderLog() {
      log.innerHTML = '';
      hist.forEach(function (m) {
        if (m.r === 'u') log.appendChild(h('div', { class: 'm u' }, m.t));
        else { var n = m.f(L()); if (n) log.appendChild(n); }
      });
      log.scrollTop = log.scrollHeight;
    }
    function say(fn) {
      hist.push({ r: 'b', f: fn });
      var n = fn(L()); if (n) log.appendChild(n);
      /* los avisos largos se leen desde su inicio; las tarjetas, al final */
      if (n && n.className.indexOf('cards') < 0 && n.offsetHeight > log.clientHeight - 20) log.scrollTop = n.offsetTop - 12; else log.scrollTop = log.scrollHeight;
      renderHuman();
    }
    function msg(textFn, extra) {  /* burbuja de texto del concierge, con extras opcionales */
      return function (l) {
        var d = h('div', { class: 'm b' });
        d.appendChild(h('p', null, typeof textFn === 'function' ? textFn(l) : textFn));
        if (extra) extra(d, l);
        return d;
      };
    }
    function acts(d, items) {
      var w = h('div', { class: 'acts' });
      items.forEach(function (it) {
        if (it.href) { var a = h('a', { class: 'act', href: it.href }, it.t); w.appendChild(a); return; }
        var b = h('button', { type: 'button', class: 'act' }, it.t); b.onclick = it.fn; w.appendChild(b);
      });
      d.appendChild(w);
    }

    /* ----- Respuestas ----- */
    function answerPolicy(key) {
      say(msg(function (l) { return l.a[key]; }, function (d, l) {
        if (l.pol[key]) { var a = h('a', { href: BASE + l.pol[key] }, l.more); var p = h('p'); p.appendChild(a); d.appendChild(p); }
        var q = h('p'); q.appendChild(h('a', { href: BASE + l.faqUrl }, l.faq)); d.appendChild(q);
        if (key === 'pedido') acts(d, [{ t: l.human, href: mailHref() }]);
      }));
    }
    function answerFind() {
      say(msg(function (l) { return l.findIntro; }, function (d, l) {
        acts(d, l.examples.map(function (ex) { return { t: ex, fn: function () { ask(ex); } }; }));
      }));
    }
    function openDetails(id, focusSel) {
      var el = document.getElementById(id); if (!el) return;
      el.open = true;
      if (box && !box.hasAttribute('hidden')) toggle();
      setTimeout(function () {
        el.scrollIntoView({ behavior: 'smooth', block: 'center' });
        var f = focusSel && el.querySelector(focusSel); if (f) { try { f.focus({ preventScroll: true }); } catch (e) { f.focus(); } }
      }, 60);
    }
    function answerSize() {
      var pid = productId(), fit = document.getElementById('fit'), guide = document.getElementById('guideBox');
      if (pid && (fit || guide)) {
        var hasInputs = !!(fit && fit.querySelector('input[data-fit]'));
        say(msg(function (l) { return hasInputs || guide ? l.size.pdp : l.size.pdpNone; }, function (d, l) {
          var items = [];
          if (hasInputs) items.push({ t: l.size.fit, fn: function () { openDetails('fit', 'input[data-fit]'); } });
          if (guide) items.push({ t: l.size.guide, fn: function () { openDetails('guideBox'); } });
          if (fit && !hasInputs) {
            d.firstChild.textContent = l.size.pdpNone;
            items.push({ t: l.size.ask, href: mailHref() });
          }
          if (items.length) acts(d, items);
        }));
      } else if (pid) {
        say(msg(function (l) { return l.size.opts; }, function (d, l) { acts(d, [{ t: l.human, href: mailHref() }]); }));
      } else {
        say(function (l) {
          var d = h('div', { class: 'm b' });
          d.appendChild(h('p', null, l.size.generic));
          var ul = h('ul'); l.size.how.forEach(function (s) { ul.appendChild(h('li', null, s)); }); d.appendChild(ul);
          d.appendChild(h('p', null, l.size.tip));
          return d;
        });
      }
    }
    function cardNode(p, l) {
      var name = lang() === 'en' ? (p.name_en || p.name_es) : (p.name_es || p.name_en);
      var a = h('a', { class: 'card', href: plink(p) });
      var im = h('span', { class: 'im' });
      if (p.img) { var i = h('img', { src: absUrl(p.img), alt: name, loading: 'lazy', decoding: 'async' }); i.onerror = function () { i.remove(); }; im.appendChild(i); }
      a.appendChild(im);
      a.appendChild(h('span', { class: 'nm' }, name));
      a.appendChild(h('span', { class: 'pr' }, money(priceNow(p))));
      a.appendChild(h('span', { class: 'go' }, l.view + ' →'));
      return a;
    }
    function showResults(list) {
      var top = list.slice(0, 4);
      say(msg(function (l) { return l.found; }));
      say(function (l) { var g = h('div', { class: 'cards' }); top.forEach(function (p) { g.appendChild(cardNode(p, l)); }); return g; });
      say(msg(function (l) { return l.refine; }));
    }
    function search(raw) {
      loadData().then(function () {
        var spec = parseQuery(raw);
        var res = (specUseful(spec) || spec.free.length) ? searchProducts(spec) : [];
        if (res.length) showResults(res);
        else if (specUseful(spec) || spec.free.length) {
          say(msg(function (l) { return l.none; }, function (d, l) { acts(d, l.examples.map(function (ex) { return { t: ex, fn: function () { ask(ex); } }; }).concat([{ t: l.human, href: mailHref() }])); }));
        } else fallback();
      });
    }
    function fallback() {
      say(msg(function (l) { return l.fallback; }, function (d, l) { acts(d, [{ t: l.human, href: mailHref() }]); }));
    }

    /* ----- Entrada del cliente ----- */
    function chip(k) {
      var l = L();
      hist.push({ r: 'u', t: l.chips[k] }); log.appendChild(h('div', { class: 'm u' }, l.chips[k]));
      route(k);
    }
    function route(k) {
      if (k === 'find') answerFind();
      else if (k === 'size' || k === 'talla') answerSize();
      else if (k === 'envio' || k === 'pedido' || k === 'devol' || k === 'pago') answerPolicy(k);
      renderChips();
    }
    function ask(q) {
      userQs.push(q);
      hist.push({ r: 'u', t: q }); log.appendChild(h('div', { class: 'm u' }, q));
      var it = intentOf(q);
      if (it === 'human') { say(msg(function (l) { return l.fallback; }, function (d, l) { acts(d, [{ t: l.human, href: mailHref() }]); })); return; }
      if (it === 'gracias') { say(msg(function (l) { return l.thanks; })); return; }
      if (it === 'hola') { say(msg(function (l) { return l.hi; })); return; }
      if (it === 'talla') { answerSize(); return; }
      if (it) { answerPolicy(it); return; }
      search(q);
    }

    /* ----- Abrir y cerrar ----- */
    function toggle() {
      var opening = box.hasAttribute('hidden');
      if (opening) {
        box.removeAttribute('hidden'); hideBubble(true);
        if (!hist.length) say(msg(function (l) { return l.hello; }));
        if (pendingSize) { pendingSize = false; answerSize(); }
        renderChips(); renderHuman(); log.scrollTop = log.scrollHeight;
        setTimeout(function () { try { inp.focus({ preventScroll: true }); } catch (e) { inp.focus(); } }, 30);
        loadData();  /* el catálogo se carga en cuanto se abre, para que la primera búsqueda sea inmediata */
      } else { box.setAttribute('hidden', ''); btn.focus(); }
      btn.setAttribute('aria-expanded', opening ? 'true' : 'false');
      guard();
    }

    /* ----- Saludo discreto: una burbuja tras ~20 s en ficha o colección, una vez por visita ----- */
    function hideBubble(mark) { if (bubble) { bubble.remove(); bubble = null; } if (mark) ssSet(GREET_KEY, '1'); }
    function maybeGreet() {
      if (ssGet(GREET_KEY) || bubble || !box.hasAttribute('hidden') || document.hidden) return;
      if (!(productId() || isCollection())) { setTimeout(maybeGreet, 5000); return; }  /* si aún no está en ficha o colección, reintenta */
      var drawer = document.getElementById('cartDrawer'); if (drawer && !drawer.hasAttribute('hidden')) { setTimeout(maybeGreet, 5000); return; }
      bubble = h('div', { id: 'dzc-bub', role: 'status' });
      var t = h('button', { type: 'button', class: 't' }, L().bubble); t.onclick = function () { hideBubble(true); toggle(); };
      var x = h('button', { type: 'button', class: 'x', 'aria-label': L().close }, '✕'); x.onclick = function () { hideBubble(true); };
      bubble.appendChild(t); bubble.appendChild(x); document.body.appendChild(bubble);
      ssSet(GREET_KEY, '1'); guard();
      setTimeout(function () { hideBubble(false); }, 14000);
    }

    /* ----- Nunca tapar el botón de compra ----- */
    var GUARD = '#buyBtn,#addBtn,[data-pay],.drawer-foot .btn,#sbar.on';
    function hits(el) {
      var r = el.getBoundingClientRect(); if (!r.width || !r.height) return false;
      var els = document.querySelectorAll(GUARD);
      for (var i = 0; i < els.length; i++) {
        var g = els[i].getBoundingClientRect(); if (!g.width || !g.height) continue;
        if (r.left < g.right + 8 && r.right > g.left - 8 && r.top < g.bottom + 8 && r.bottom > g.top - 8) return true;
      }
      return false;
    }
    function guard() {
      var open = !box.hasAttribute('hidden');
      btn.classList.remove('away'); if (bubble) bubble.classList.remove('away');
      if (open) return;
      if (hits(btn)) btn.classList.add('away');
      if (bubble && (hits(bubble) || btn.classList.contains('away'))) bubble.classList.add('away');
    }
    var raf = 0; function soon() { if (!raf) raf = requestAnimationFrame(function () { raf = 0; guard(); }); }
    window.addEventListener('scroll', soon, { passive: true }); window.addEventListener('resize', soon);
    setInterval(guard, 700);

    /* ----- Arranque ----- */
    skeleton(); labels();
    btn.onclick = toggle;
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && !box.hasAttribute('hidden')) toggle(); });
    /* El botón «Escríbenos tu medida» de la ficha abre el concierge con la ayuda de talla */
    document.addEventListener('click', function (e) { if (e.target.closest && e.target.closest('#fitAsk')) pendingSize = true; }, true);
    new MutationObserver(function () { labels(); renderLog(); }).observe(document.documentElement, { attributes: true, attributeFilter: ['lang'] });
    window.addEventListener('hashchange', function () { renderChips(); renderHuman(); soon(); });
    setTimeout(maybeGreet, GREET_MS);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', build); else build();
})();
