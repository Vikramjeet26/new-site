(function(){
  var lang = (document.documentElement.lang || 'en').indexOf('ru') === 0 ? 'ru' : 'en';
  function getRoot(){
    var s = document.currentScript && document.currentScript.src;
    if (s) return s.replace(/js\/departures\.js.*$/, '');
    var p = (location.pathname || '/').replace(/^\/+|\/+$/g, '');
    if (!p) return '';
    return '../'.repeat(p.split('/').length);
  }
  var root = getRoot();
  var rubRate = Number(document.documentElement.dataset.rubRate || 83);
  var fmtUsd = function(n){ return '$' + Math.round(n).toLocaleString('en-US'); };
  var fmtRub = function(n, rate){ var r = Math.round((n * (rate || rubRate)) / 100) * 100; return '~' + r.toLocaleString('ru-RU').replace(/,/g,'\u00a0') + '\u00a0₽'; };
  var statusLabel = {
    en: { open:'Open', few_seats:'Few seats', confirmed:'Confirmed', sold_out:'Sold out', completed:'Completed' },
    ru: { open:'Открыто', few_seats:'Мало мест', confirmed:'Гарантирован', sold_out:'Мест нет', completed:'Завершён' }
  };

  function cardHTML(d, imgPrefix){
    var title = lang === 'ru' ? d.title_ru : d.title_en;
    var dates = lang === 'ru' ? d.dates_ru : d.dates_en;
    var summary = lang === 'ru' ? d.summary_ru : d.summary_en;
    var tag = lang === 'ru' ? d.highlight_tag_ru : d.highlight_tag_en;
    var stCls = d.is_addon ? 'addon' : d.status;
    var stTxt = d.is_addon ? (lang==='ru'?'Адд-он':'Add-On') : (statusLabel[lang][d.status] || d.status);
    var optBadge = d.optional && !d.is_addon ? '<span class="dep-badge opt">' + (lang==='ru'?'Опция':'Optional') + '</span>' : '';
    var href = (lang === 'ru' ? root + 'ru/departures/' : root + 'departures/') + d.slug + '/';
    var priceInner = lang === 'ru'
      ? '<span data-usd="' + Math.round(d.price_twin_usd) + '" data-fmt="dual">' + fmtRub(d.price_twin_usd, d.approx_rub_rate) + ' (' + fmtUsd(d.price_twin_usd) + ')</span>'
      : '<span data-usd="' + Math.round(d.price_twin_usd) + '">' + fmtUsd(d.price_twin_usd) + '</span>';
    var seatsTxt = d.status === 'completed' ? (lang==='ru'?'Завершён':'Past date') : (lang==='ru' ? (d.seats_left + ' из ' + d.seats_total + ' мест') : (d.seats_left + '/' + d.seats_total + ' left'));
    var langHint = lang === 'ru' ? ' · RU мини-группа' : ' · RU group (EN on req.)';
    var altTxt = (lang === 'ru' ? d.image_alt_ru : d.image_alt_en) || title;
    return '<a class="dep-card" href="' + href + '" data-month="' + d.month + '" data-region="' + d.region + '" data-status="' + d.status + '" data-addon="' + (d.is_addon?1:0) + '" data-tour-format="group_departure" data-departure-id="' + d.departure_id + '" data-tour-code="' + d.tour_code + '" data-price-usd="' + d.price_twin_usd + '">' +
      '<div class="dth"><img src="' + imgPrefix + d.image + '" alt="' + altTxt.replace(/"/g,'&quot;') + '" loading="lazy" onerror="ph(this)"><span class="dep-badge ' + stCls + '">' + stTxt + '</span>' + optBadge + '</div>' +
      '<div class="dbd"><span class="dep-dates">' + dates + ' · ' + d.days + (lang==='ru'?' дн.':' days') + '</span>' +
      '<h3>' + title + '</h3><p>' + summary + '</p>' +
      '<span class="dep-tag">' + tag + '</span>' +
      '<div class="dep-foot"><div class="dep-price"><b>' + priceInner + (lang==='ru'?' / чел.':' / pp') + '</b><small>3★ B&amp;B · ' + seatsTxt + langHint + '</small></div>' +
      '<span class="more">' + (lang==='ru'?'Подробнее →':'View →') + '</span></div></div></a>';
  }

  fetch(root + 'data/departures.json').then(function(r){ return r.json(); }).then(function(list){
    // 1. Hydrate Home Upcoming Strip (#upcoming-deps)
    var homeBox = document.getElementById('upcoming-deps');
    if (homeBox) {
      var openMain = list.filter(function(d){ return !d.is_addon && d.status !== 'completed'; }).slice(0, 4);
      homeBox.innerHTML = openMain.map(function(d){ return cardHTML(d, root); }).join('');
    }
    // 2. Hydrate /departures/ filterable calendar (#dep-catalog)
    var cat = document.getElementById('dep-catalog');
    if (cat) {
      cat.innerHTML = list.map(function(d){ return cardHTML(d, root); }).join('');
      var fm = document.getElementById('f-month'), fr = document.getElementById('f-region'), fs = document.getElementById('f-status');
      function applyFilters(){
        var mv = fm ? fm.value : '', rv = fr ? fr.value : '', sv = fs ? fs.value : '';
        var shown = 0;
        [].forEach.call(cat.querySelectorAll('.dep-card'), function(c){
          var ok = (!mv || c.dataset.month === mv) && (!rv || c.dataset.region === rv) && (!sv || c.dataset.status === sv);
          c.style.display = ok ? '' : 'none';
          if (ok) shown++;
        });
        window.dataLayer = window.dataLayer || [];
        window.dataLayer.push({ event:'filter_departures', filter_month:mv||'all', filter_region:rv||'all', filter_status:sv||'all', results_count:shown, site_lang:lang });
      }
      if (fm) fm.onchange = applyFilters;
      if (fr) fr.onchange = applyFilters;
      if (fs) fs.onchange = applyFilters;
    }
    if (typeof window.ipgApplyCurrency === 'function') window.ipgApplyCurrency();
    // 3. Hydrate /plan/ booking format dropdown (#dep_select)
    var ds = document.getElementById('dep_select');
    if (ds) {
      var curVal = ds.value;
      var opts = ['<option value="">' + (lang==='ru'?'Выберите дату выезда':'Select a departure date') + '</option>'];
      list.filter(function(d){ return d.status !== 'completed'; }).forEach(function(d){
        var lbl = (lang==='ru' ? d.dates_ru + ' — ' + d.title_ru : d.dates_en + ' — ' + d.title_en) + ' ($' + d.price_twin_usd + '/pp)';
        opts.push('<option value="' + d.departure_id + '">' + lbl + '</option>');
      });
      ds.innerHTML = opts.join('');
      var qp = new URLSearchParams(location.search);
      var qTrip = qp.get('trip');
      var qFmt = qp.get('format');
      if (qFmt === 'group' || qTrip) {
        var rGrp = document.getElementById('fmt_group');
        if (rGrp) { rGrp.checked = true; rGrp.dispatchEvent(new Event('change')); }
      }
      if (qTrip) ds.value = qTrip;
      else if (curVal) ds.value = curVal;
    }
  }).catch(function(){ /* static fallback HTML remains intact */ });
})();
