/* Mejora diaria de la web — aplica lo que decide cada día el motor de mejora (data/web_tuning.json).
   Va aparte del programa principal de la tienda: si algo falla aquí, la tienda sigue igual.
   Hace: mensaje de la barra superior, textos de la portada, secciones destacadas en la portada
   (las que más venden o se miran), bloque grande de la categoría estrella y "Completa tu conjunto"
   en cada ficha. */
(function () {
  'use strict';
  var T = null, P = [], LANG = 'es';
  try {
    var q = new URLSearchParams(location.search).get('lang');
    LANG = q === 'en' || q === 'es' ? q : ((navigator.language || 'es').toLowerCase().indexOf('es') === 0 ? 'es' : 'en');
  } catch (e) {}
  var L = function (o, k) { return o ? (o[k + '_' + LANG] || o[k + '_es'] || o[k + '_en'] || '') : ''; };
  var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return '&#' + c.charCodeAt(0) + ';'; }); };
  var img = function (p) { var a = p.display_images || p.images || (p.img ? [p.img] : []); var u = a[0] || ''; return /^https?:|^\//.test(u) ? u : '/' + u; };
  var cat = function (p) { return /^productifi-/.test(p.id) ? 'suplementos/' + p.id : ((p.categories || [''])[0] || ''); };
  var inCat = function (p, c) { var x = cat(p); return x === c || x.indexOf(c + '/') === 0 || x.indexOf(c + '-') === 0; };
  var link = function (p) { return p.page ? '/p/' + p.id + '/' : '#/p/' + p.id; };
  var name = function (p) { return p['name_' + LANG] || p.name_en || p.name_es || ''; };

  function cards(list) {
    return list.map(function (p) {
      return '<a class="card" href="' + link(p) + '"><div class="img"><img src="' + esc(img(p)) + '" alt="' + esc(name(p)) +
        '" loading="lazy" decoding="async"></div><div class="info"><div class="name">' + esc(name(p)) + '</div></div></a>';
    }).join('');
  }
  function pick(c, n, skip) {
    var seen = {}, out = [];
    for (var i = 0; i < P.length && out.length < n; i++) {
      var p = P[i], k = p.cg || p.fam || p.id;
      if (p.available === false || !img(p) || seen[k] || (skip && skip[p.id]) || !inCat(p, c)) continue;
      seen[k] = 1; out.push(p);
    }
    return out;
  }

  var TOPS = /camiset|top|blusa|sudadera|chaqueta|tirantes|polo|camisa|sueter/i;
  var BOTTOMS = /legging|pantalon|short|falda|jogger/i;
  function complete(p) {
    var c = cat(p), g = c.split('/')[0], want;
    if (/^(suplementos|accesorios|decor)/.test(c) || /^productifi-/.test(p.id)) want = function (x) { return /^productifi-/.test(x.id) || /^(suplementos|accesorios)/.test(cat(x)); };
    else if (TOPS.test(c)) want = function (x) { return cat(x).indexOf(g + '/') === 0 && BOTTOMS.test(cat(x)); };
    else if (BOTTOMS.test(c)) want = function (x) { return cat(x).indexOf(g + '/') === 0 && TOPS.test(cat(x)); };
    else want = function (x) { return cat(x).indexOf(g + '/') === 0 && cat(x) !== c; };
    var seen = {}, out = [];
    for (var i = 0; i < P.length && out.length < 4; i++) {
      var x = P[i], k = x.cg || x.fam || x.id;
      if (x.id === p.id || x.available === false || seen[k] || !img(x) || !want(x)) continue;
      seen[k] = 1; out.push(x);
    }
    return out;
  }

  function apply() {
    if (!T) return;
    var app = document.getElementById('app');
    if (!app) return;
    var h = location.hash || '';
    // barra superior (solo si no hay campaña activa, que manda)
    var top = document.getElementById('topMsg');
    if (false && top && L(T.topbar, 'text')) {  /* la barra muestra siempre envío gratis y reposición (confianza fija, comprobada en las políticas) */
      top.textContent = L(T.topbar, 'text'); top.setAttribute('data-mw', '1');
    }
    if ((h === '' || h === '#' || h === '#/') && app.querySelector('.hero') && !app.querySelector('.mw-done')) {
      var hero = app.querySelector('.hero');
      hero.classList.add('mw-done');
      if (T.hero && !hero.querySelector('.camp')) {
        var lead = hero.querySelector('.lead'), eb = hero.querySelector('.eyebrow'), cta = hero.querySelector('.ctas .btn-solid');
        if (lead && L(T.hero, 'text')) lead.textContent = L(T.hero, 'text');
        if (eb && L(T.hero, 'eyebrow')) eb.textContent = L(T.hero, 'eyebrow');
        if (cta && T.hero.cat) { cta.setAttribute('href', '#/c/' + T.hero.cat); if (L(T.hero, 'cta')) cta.textContent = L(T.hero, 'cta'); }
      }
      var feat = app.querySelector('section.feature');
      if (feat && T.feature && T.feature.cat) {
        var fp = pick(T.feature.cat, 1)[0];
        if (fp) {
          var art = feat.querySelector('.art'); if (art) art.innerHTML = '<img src="' + esc(img(fp)) + '" alt="" loading="lazy">';
          var e1 = feat.querySelector('.eyebrow'), h2 = feat.querySelector('h2'), tx = feat.querySelector('.txt p:not(.eyebrow)'), a = feat.querySelector('.btn');
          if (e1 && L(T.feature, 'eyebrow')) e1.textContent = L(T.feature, 'eyebrow');
          if (h2 && L(T.feature, 'title')) h2.textContent = L(T.feature, 'title');
          if (tx && L(T.feature, 'text')) tx.textContent = L(T.feature, 'text');
          if (a) { a.setAttribute('href', '#/c/' + T.feature.cat); if (L(T.feature, 'cta')) a.textContent = L(T.feature, 'cta'); }
        }
      }
      var after = app.querySelector('section.trust') || hero, used = {};
      (T.spotlight || []).slice(0, 3).forEach(function (s) {
        var list = pick(s.cat, 8, used);
        if (list.length < 3) return;
        list.forEach(function (p) { used[p.id] = 1; });
        var sec = document.createElement('section');
        sec.className = 'section mw-spot';
        sec.innerHTML = '<div class="section-head"><p class="eyebrow">' + esc(L(s, 'eyebrow')) + '</p><h2>' + esc(L(s, 'title')) +
          '</h2><div class="rule"></div></div><div class="grid" style="max-width:1400px;margin:0 auto">' + cards(list) +
          '</div><p style="text-align:center;margin:30px 0 0"><a class="btn" href="#/c/' + esc(s.cat) + '">' + (LANG === 'es' ? 'Ver todo' : 'View all') + '</a></p>';
        after.parentNode.insertBefore(sec, after.nextSibling);
        after = sec;
      });
    }
    var m = h.match(/^#\/p\/([^/?]+)/);
    if (m && T.complete_look !== false && !app.querySelector('.mw-look')) {
      var p = null;
      for (var i = 0; i < P.length; i++) if (P[i].id === decodeURIComponent(m[1])) { p = P[i]; break; }
      if (!p) return;
      var list = complete(p);
      if (!list.length) return;
      var sec = document.createElement('section');
      sec.className = 'section mw-look';
      var supp = /^productifi-/.test(p.id);
      sec.innerHTML = '<div class="section-head"><h2>' + (supp ? (LANG === 'es' ? 'Completa tu rutina' : 'Complete your routine') :
        (LANG === 'es' ? 'Completa tu conjunto' : 'Complete the look')) + '</h2><div class="rule"></div></div><div class="grid" style="max-width:1200px;margin:0 auto">' + cards(list) + '</div>';
      app.appendChild(sec);
    }
  }

  var timer = null;
  function soon() { clearTimeout(timer); timer = setTimeout(apply, 120); }
  Promise.all([
    fetch('/data/web_tuning.json?d=' + new Date().toISOString().slice(0, 10)).then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; }),
    fetch('/data/index.json').then(function (r) { return r.ok ? r.json() : { products: [] }; }).catch(function () { return { products: [] }; })
  ]).then(function (r) {
    T = r[0]; P = ((r[1] || {}).products || []).filter(function (p) { return !/^productifi-/.test(p.id) || /^productifi-(wish4-|advanced-whey-protein-chocolate)/.test(p.id); });
    P.sort(function (a, b) { return (a.rank || 999) - (b.rank || 999); });
    if (!T) return;
    var app = document.getElementById('app');
    if (app && window.MutationObserver) new MutationObserver(soon).observe(app, { childList: true });
    window.addEventListener('hashchange', soon);
    soon();
  });
})();
