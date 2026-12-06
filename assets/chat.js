/* DAZMOND & Co. — Atención al cliente (inglés y español).
   Responde con lo que dicen las políticas de la tienda (envíos, devoluciones, tallas, pagos y pedidos).
   Lo que no sabe resolver se pasa a una persona: correo a support@dazmond.com con la conversación.
   No guarda datos de nadie: todo se queda en el navegador del cliente. */
(function () {
  'use strict';
  var SUPPORT = 'support@dazmond.com';
  var T = {
    es: {
      btn: 'Ayuda', title: 'Atención al cliente', hello: 'Hola, ¿en qué podemos ayudarte?',
      ph: 'Escribe tu pregunta…', send: 'Enviar', human: 'Hablar con una persona',
      opts: [['envio', 'Envíos y plazos'], ['pedido', 'Mi pedido'], ['tallas', 'Tallas'], ['devol', 'Devoluciones'], ['pago', 'Pagos']],
      a: {
        envio: 'El envío es gratis en todos los pedidos y el precio que ves ya lo incluye. Cada pieza se fabrica bajo pedido en 2 a 7 días laborables y la entrega con seguimiento suele tardar de 5 a 15 días laborables según el destino. Fuera de EE. UU., los aranceles de importación, si los hubiera, los paga el comprador.',
        pedido: 'Cuando tu pedido sale del taller te enviamos por correo el número de seguimiento. Si no lo encuentras, revisa la carpeta de spam o escríbenos con tu referencia de pago y te lo buscamos.',
        tallas: 'Cada ficha de producto tiene su guía de tallas: revísala antes de comprar, porque las piezas se hacen por encargo y no se aceptan cambios por talla. Si dudas entre dos tallas, escríbenos con tus medidas y te ayudamos.',
        devol: 'Al fabricarse por encargo no aceptamos devoluciones por cambio de opinión o de talla. Si la pieza llega dañada, defectuosa o equivocada, escríbenos en los 30 días siguientes a la entrega con el número de pedido y una foto: te enviamos otra gratis o te devolvemos el dinero, como prefieras, sin tener que devolverla. En la UE conservas el derecho de desistimiento de 14 días, salvo en productos personalizados.',
        pago: 'El pago se hace con Stripe, cifrado: tarjeta y los monederos digitales que muestre la página de pago. Puedes ver los precios en dólares o en euros.',
        nada: 'No tengo esa respuesta. Te paso con una persona del equipo: pulsa «Hablar con una persona» y nos llegará tu mensaje.'
      },
      mail_subject: 'Consulta desde dazmond.com', more: 'Más información', pol: { envio: 'policies/shipping/', devol: 'policies/returns/' }
    },
    en: {
      btn: 'Help', title: 'Customer care', hello: 'Hello, how can we help you?',
      ph: 'Type your question…', send: 'Send', human: 'Talk to a person',
      opts: [['envio', 'Shipping & delivery'], ['pedido', 'My order'], ['tallas', 'Sizes'], ['devol', 'Returns'], ['pago', 'Payments']],
      a: {
        envio: 'Shipping is free on every order and already included in the price you see. Each piece is made to order in 2 to 7 business days, and tracked delivery usually takes 5 to 15 business days depending on the destination. Outside the US, import duties, if any, are paid by the buyer.',
        pedido: 'When your order leaves our atelier we email you the tracking number. If you cannot find it, check your spam folder or write to us with your payment reference and we will look it up.',
        tallas: 'Every product page has its own size guide: please check it before ordering, as pieces are made to order and size exchanges are not accepted. If you are between two sizes, send us your measurements and we will help.',
        devol: 'As pieces are made to order, we cannot accept returns for change of mind or wrong size. If an item arrives damaged, defective or wrong, email us within 30 days of delivery with your order number and a photo: we will send a free replacement or a full refund, whichever you prefer, with no need to send it back. EU customers keep their 14-day right of withdrawal, except for personalised items.',
        pago: 'Checkout is handled by Stripe and encrypted: card and the digital wallets shown on the payment page. You can see prices in US dollars or euros.',
        nada: 'I do not have that answer. Let me pass you to a person: tap “Talk to a person” and your message will reach our team.'
      },
      mail_subject: 'Question from dazmond.com', more: 'More information', pol: { envio: 'policies/shipping/', devol: 'policies/returns/' }
    }
  };
  var KEYS = [
    ['pedido', /pedido|seguimiento|tracking|track|order|d[oó]nde est|where is|lleg|arriv|status|estado/i],
    ['devol', /devol|reembolso|refund|return|cambi|exchange|defect|da[ñn]ad|broken|wrong|equivocad|desist/i],
    ['tallas', /talla|size|medida|measure|fit|grande|peque|big|small|xs|xl/i],
    ['envio', /env[ií]o|ship|deliver|entrega|plazo|cu[aá]nto tarda|how long|d[ií]as|days|arancel|dut|aduana|customs|pa[ií]s|country/i],
    ['pago', /pago|pay|tarjeta|card|stripe|paypal|klarna|afterpay|plazos|installment|euro|d[oó]lar|currency|divisa|precio|price/i]
  ];
  var hist = [];
  function lang() { return (document.documentElement.lang || 'es').slice(0, 2) === 'en' ? 'en' : 'es'; }
  function el(tag, attrs, text) {
    var e = document.createElement(tag);
    for (var k in attrs || {}) e.setAttribute(k, attrs[k]);
    if (text) e.textContent = text;
    return e;
  }
  var css = '#dzc-btn{position:fixed;right:max(16px,env(safe-area-inset-right));bottom:max(16px,env(safe-area-inset-bottom));z-index:9998;background:#000;color:#fff;border:1px solid #b08d57;border-radius:999px;padding:12px 18px;font:500 14px Inter,system-ui,sans-serif;letter-spacing:.06em;cursor:pointer;box-shadow:0 6px 24px rgba(0,0,0,.25)}' +
    '#dzc{position:fixed;right:max(16px,env(safe-area-inset-right));bottom:76px;z-index:9999;width:min(380px,calc(100vw - 32px));max-height:min(560px,calc(100vh - 110px));display:flex;flex-direction:column;background:#fff;color:#111;border:1px solid #e5e5e5;box-shadow:0 12px 40px rgba(0,0,0,.2);font:14px/1.5 Inter,system-ui,sans-serif}' +
    '#dzc[hidden]{display:none}#dzc header{display:flex;justify-content:space-between;align-items:center;padding:14px 16px;background:#000;color:#fff;font-family:"Cormorant Garamond",Georgia,serif;font-size:18px;letter-spacing:.08em}' +
    '#dzc header button{background:none;border:0;color:#fff;font-size:18px;cursor:pointer}#dzc .log{flex:1;overflow:auto;padding:14px 16px;display:flex;flex-direction:column;gap:10px}' +
    '#dzc .m{max-width:88%;padding:10px 12px;border-radius:2px}#dzc .b{background:#f4f1ea;align-self:flex-start}#dzc .u{background:#111;color:#fff;align-self:flex-end}' +
    '#dzc .m a{color:#8a6a35}#dzc .opts{display:flex;flex-wrap:wrap;gap:6px;padding:0 16px 10px}#dzc .opts button{border:1px solid #d9d2c3;background:#fff;padding:6px 10px;font-size:13px;cursor:pointer}' +
    '#dzc form{display:flex;border-top:1px solid #eee}#dzc input{flex:1;border:0;padding:12px 14px;font:inherit;min-width:0}#dzc form button{border:0;background:#000;color:#fff;padding:0 16px;cursor:pointer}' +
    '#dzc .human{display:block;text-align:center;padding:10px;border-top:1px solid #eee;color:#8a6a35;font-weight:500;text-decoration:none}';
  function build() {
    var st = el('style'); st.textContent = css; document.head.appendChild(st);
    var btn = el('button', { id: 'dzc-btn', type: 'button', 'aria-controls': 'dzc', 'aria-expanded': 'false' });
    var box = el('section', { id: 'dzc', hidden: '', role: 'dialog', 'aria-label': 'Chat' });
    document.body.appendChild(btn); document.body.appendChild(box);
    function render() {
      var L = T[lang()];
      btn.textContent = '✦ ' + L.btn;
      box.innerHTML = '';
      var head = el('header'); head.appendChild(el('span', null, L.title));
      var x = el('button', { type: 'button', 'aria-label': 'Cerrar / Close' }, '✕');
      x.onclick = toggle; head.appendChild(x); box.appendChild(head);
      var log = el('div', { class: 'log', 'aria-live': 'polite' }); box.appendChild(log);
      if (!hist.length) hist.push(['b', L.hello]);
      hist.forEach(function (h) { var m = el('div', { class: 'm ' + h[0] }); m.innerHTML = h[1]; log.appendChild(m); });
      var opts = el('div', { class: 'opts' });
      L.opts.forEach(function (o) {
        var b = el('button', { type: 'button' }, o[1]);
        b.onclick = function () { ask(o[1], o[0]); };
        opts.appendChild(b);
      });
      box.appendChild(opts);
      var f = el('form'); var inp = el('input', { type: 'text', placeholder: L.ph, 'aria-label': L.ph, maxlength: '400' });
      f.appendChild(inp); f.appendChild(el('button', { type: 'submit' }, L.send));
      f.onsubmit = function (e) { e.preventDefault(); var q = inp.value.trim(); if (q) ask(q); };
      box.appendChild(f);
      var body = hist.filter(function (h) { return h[0] === 'u'; }).map(function (h) { return '- ' + h[2]; }).join('\n');
      var human = el('a', { class: 'human', href: 'mailto:' + SUPPORT + '?subject=' + encodeURIComponent(L.mail_subject) + '&body=' + encodeURIComponent(body ? body + '\n\n' : '') }, L.human + ' · ' + SUPPORT);
      box.appendChild(human);
      log.scrollTop = log.scrollHeight;
    }
    function escH(s) { return s.replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
    function ask(q, key) {
      var L = T[lang()];
      if (!key) { for (var i = 0; i < KEYS.length; i++) if (KEYS[i][1].test(q)) { key = KEYS[i][0]; break; } }
      hist.push(['u', escH(q), q]);
      var ans = key ? L.a[key] : L.a.nada;
      if (key && L.pol[key]) ans += ' <a href="' + L.pol[key] + '">' + L.more + '</a>';
      hist.push(['b', ans]);
      render();
      var inp = box.querySelector('input'); if (inp) inp.focus();
    }
    function toggle() {
      var open = box.hasAttribute('hidden');
      if (open) { box.removeAttribute('hidden'); render(); } else box.setAttribute('hidden', '');
      btn.setAttribute('aria-expanded', open ? 'true' : 'false');
    }
    btn.onclick = toggle;
    render();
    new MutationObserver(function () { render(); }).observe(document.documentElement, { attributes: true, attributeFilter: ['lang'] });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', build); else build();
})();
