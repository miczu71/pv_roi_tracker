'use strict';
let _barChart = null, _rcemChart = null, _autarkiaChart = null, _prodChart = null, _arbitrageChart = null, _netCostChart = null, _priceSpreadChart = null, _yieldChart = null, _energyBalChart = null, _yearCompChart = null, _prodRankChart = null, _depositChart = null, _costBreakdownChart = null;
let _rceCmpChart = null;
let _fanChart = null, _waterfallChart = null, _sankeyChart = null, _cpiRealChart = null, _degradChart = null;
let _billChart = null, _co2Chart = null, _rateTrendChart = null;
let _batMonthlyChart = null, _batCumChart = null, _batCfgLoaded = false;
let _hpMonthlyChart = null;
let _forecastChart = null;
let _accChart = null;
let _lastRecords = [], _lastInvoices = [], _lastRceMonths = [], _lastRateTrend = null, _lastSummary = null;
let _yoyChart = null, _yoyMethod = 'estimate', _lastYoy = null;
let _depSimChart = null;

/* -- Formatters -- */
function fmt(v, dp, sfx) {
  if (v == null) return '—';
  let s = Number(v).toLocaleString('pl-PL', {minimumFractionDigits: dp, maximumFractionDigits: dp});
  return sfx ? s + ' ' + sfx : s;
}
const pln   = (v, dp=0) => fmt(v, dp, 'zl');
const pct   = (v)       => fmt(v, 2, '%');
const kwh   = (v)       => fmt(v, 1, 'kWh');
const price = (v)       => fmt(v, 4, 'zl/kWh');
const num   = (v, dp=1) => fmt(v, dp);

function feedinPriceCell(r) {
  const hist = r.feedin_corrections;
  if (!hist || hist.length < 2) return price(r.feedin_price);
  const prev = hist[hist.length - 2].price;
  const curr = hist[hist.length - 1].price;
  const dir  = curr < prev ? 'price-down' : 'price-up';
  let tip = 'Historia cen RCEm:\n';
  hist.forEach((h, i) => {
    const marker = i === hist.length - 1 ? ' ◄' : '';
    tip += (h.price * 1000).toFixed(2) + ' zl/MWh  (' + h.recorded_at + ')' + marker + '\n';
  });
  const safeTip = tip.trimEnd().replace(/"/g, '&quot;');
  return '<span class="price-corrected ' + dir + '" data-tip="' + safeTip + '">' + price(r.feedin_price) + '</span>';
}

// Toggle correction tooltip on click (mobile-friendly)
document.addEventListener('click', function(e) {
  const el = e.target.closest('.price-corrected');
  document.querySelectorAll('.price-corrected.tip-open').forEach(x => { if (x !== el) x.classList.remove('tip-open'); });
  if (el) el.classList.toggle('tip-open');
});

/* -- Nawigacja: sekcje + podzakładki (hash routing) -- */
// Jedno źródło prawdy: sekcja -> podzakładki [slug, id panelu (tab-<id>), etykieta HTML].
const ROUTES = {
  pv: { label: 'PV ROI', tabs: [
    ['historia',   'hist',     'Historia miesieczna'],
    ['prognoza',   'pred',     'Prognoza splaty'],
    ['roczne',     'years',    'Podsumowanie roczne'],
    ['wykresy',    'charts',   'Wykresy'],
    ['rce',        'rce',      '&#9889; RCE vs RCEm'],
    ['magazyn',    'battery',  '&#128267; Magazyn +5 kWh'],
    ['prognoza25', 'forecast', '&#128200; Prognoza 25 lat'],
    ['pompa',      'heatpump', '&#128293; Pompa ciepła'],
  ] },
  taryfy: { label: 'Taryfy i energia', tabs: [
    ['symulacja',  'tsim',     '<svg class="tsim-ico" viewBox="0 0 16 16" width="12" height="12" aria-hidden="true"><path d="M2 13V3m0 10h12M5 10l3-3 2 2 4-5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg> Symulacja taryf'],
    ['faktury',    'invoices', '&#128196; Faktury'],
    ['trafnosc',   'accuracy', '&#127919; Trafność prognoz'],
    ['taryfa',     'taryfa',   '&#128209; Taryfa'],
  ] },
  ustawienia: { label: 'Ustawienia', tabs: [] },
};
const _SECTION_NAV = ['pv', 'taryfy'];   // przyciski w nagłówku (ustawienia = ⚙)
const _ALL_PANELS = ['hist','pred','years','charts','rce','battery','forecast','heatpump',
                     'tsim','invoices','taryfa','accuracy','settings'];
let _routeReady = false, _appliedHash = null;

function _parseHash() {
  const raw = (location.hash || '').replace(/^#/, '');
  const qi = raw.indexOf('?');
  const path = qi >= 0 ? raw.slice(0, qi) : raw;
  const query = qi >= 0 ? raw.slice(qi) : '';
  const [secName, slug] = path.split('/');
  const sec = Object.prototype.hasOwnProperty.call(ROUTES, secName) ? secName : 'pv';
  if (sec === 'ustawienia') return { sec, slug: '', panel: 'settings', query };
  const tabs = ROUTES[sec].tabs;
  const t = tabs.find(x => x[0] === slug) || tabs[0];
  return { sec, slug: t[0], panel: t[1], query };
}

function _routeHash(r) {
  return '#' + r.sec + (r.slug ? '/' + r.slug : '');
}

function _renderNav(r) {
  const nav = document.getElementById('secNav');
  nav.innerHTML = _SECTION_NAV.map(k =>
    '<button type="button" class="sec-btn' + (r.sec === k ? ' active' : '') + '"' +
    (r.sec === k ? ' aria-current="page"' : '') +
    ' onclick="showTab(\'' + ROUTES[k].tabs[0][1] + '\')">' + ROUTES[k].label + '</button>'
  ).join('');
  const gear = document.getElementById('secGear');
  gear.classList.toggle('active', r.sec === 'ustawienia');
  if (r.sec === 'ustawienia') gear.setAttribute('aria-current', 'page');
  else gear.removeAttribute('aria-current');
  const bar = document.getElementById('tabsBar');
  const tabs = ROUTES[r.sec].tabs;
  bar.style.display = tabs.length ? '' : 'none';
  bar.innerHTML = tabs.map(t =>
    '<button type="button" role="tab" class="tab-btn' + (t[0] === r.slug ? ' active' : '') + '"' +
    ' aria-selected="' + (t[0] === r.slug) + '"' +
    (t[1] === 'tsim' ? ' id="tab-btn-tsim"' : '') +
    ' onclick="showTab(\'' + t[1] + '\')">' + t[2] + '</button>'
  ).join('');
}

function applyRoute() {
  const r = _parseHash();
  const hash = _routeHash(r) + r.query;
  if (location.hash !== hash) history.replaceState(null, '', hash);
  _appliedHash = hash;
  const name = r.panel;
  _ALL_PANELS.forEach(t => {
    document.getElementById('tab-' + t).style.display = (t === name) ? '' : 'none';
  });
  document.getElementById('pvTop').style.display = (r.sec === 'pv') ? '' : 'none';
  _renderNav(r);
  _toggleTaryfySummary(r.sec === 'taryfy');
  if (r.sec === 'pv') [_barChart, _yoyChart].forEach(c => c && c.resize());
  if (name === 'rce' && _rceCmpChart) _rceCmpChart.resize();
  if (name === 'battery') [_batMonthlyChart, _batCumChart].forEach(c => c && c.resize());
  if (name === 'heatpump' && _hpMonthlyChart) _hpMonthlyChart.resize();
  if (name === 'charts') {
    [_fanChart, _rcemChart, _autarkiaChart, _prodChart, _arbitrageChart, _netCostChart,
     _priceSpreadChart, _yieldChart, _energyBalChart, _yearCompChart, _prodRankChart,
     _cpiRealChart, _degradChart, _waterfallChart, _sankeyChart,
     _billChart, _co2Chart].forEach(c => c && c.resize());
  }
  if (name === 'invoices' && _depositChart) _depositChart.resize();
  if (name === 'invoices' && _costBreakdownChart) _costBreakdownChart.resize();
  if (name === 'invoices' && _rateTrendChart) _rateTrendChart.resize();
  if (name === 'forecast' && _forecastChart) _forecastChart.resize();
  if (name === 'accuracy' && _accChart) _accChart.resize();
  if (name === 'taryfa') loadTaryfaTab();
  if (name === 'tsim') { loadTsimTab(); [_tsimChart, _tsimPriceChart, _tsimZoneCostChart, _tsimDiffChart].forEach(c => c && c.resize()); }
  // Ustawienia: pola tsim* wypełnia loadTsimTab (idempotentne); pola bat*/invLayoutsPanel/
  // rcemBadge wypełnia loadData niezależnie od widoczności; formularz taryfy nie wymaga danych.
  if (name === 'settings') loadTsimTab();
}

// Adapter: zachowuje dotychczasowe wywołania showTab(id) z onclick i kodu.
function showTab(name) {
  let target = null;
  if (name === 'settings') target = { sec: 'ustawienia', slug: '' };
  else {
    for (const [sec, def] of Object.entries(ROUTES)) {
      const t = def.tabs.find(x => x[1] === name);
      if (t) { target = { sec, slug: t[0] }; break; }
    }
  }
  if (!target) return;
  const cur = _parseHash();
  const keepQuery = cur.sec === target.sec && cur.slug === target.slug ? cur.query : '';
  const hash = _routeHash(target) + keepQuery;
  if (location.hash !== hash) location.hash = hash;
  applyRoute();   // synchronicznie (hashchange potem zobaczy ten sam hash i nic nie zrobi)
}

window.addEventListener('hashchange', () => {
  if (_routeReady && location.hash !== _appliedHash) applyRoute();
});

/* -- Summary cards -- */
const _CARD_GROUPS = [['fin', 'Finanse'], ['mies', 'Miesiące'], ['en', 'Energia'], ['bill', 'Rachunki i bateria']];
const _CARDS_MORE_LS = 'pvroi.cardsMore';
let _invOpen = false;

// Kafelki faktury i depozytu: brak danych to „—”, nigdy 0.
function _invoiceCards(dep) {
  const ni = dep && dep.next_invoice;
  const bal = dep ? (dep.balance_estimate ?? dep.balance_model) : null;
  const month = ni && ni.billing_ym
    ? new Date(ni.billing_ym + '-01T12:00:00').toLocaleDateString('pl-PL', { month: 'long' }) : null;
  return [
    { id: 'invTile', top: 1, lbl: 'Faktura' + (month ? ' za ' + month : '') + ' (szacunek)',
      val: pln(ni ? ni.amount_due_proj : null, 2),
      sub: ni ? 'spodziewana ' + _esc(ni.expected_issue || '—') + ' • po odjęciu depozytu ' + pln(ni.used, 2)
              : 'brak danych o następnej fakturze' },
    { top: 2, lbl: 'Depozyt teraz (szacunek)', val: pln(bal, 2),
      sub: [ni ? 'po tej fakturze zostanie ' + pln(ni.after, 2) : '',
            dep ? 'traci ważność za 3 mies.: ' + pln(dep.expiring_3m, 2) : ''].filter(Boolean).join(' • ') },
  ];
}

// Rozpiska prognozy faktury krok po kroku.
const _KWH_NOTES = {
  tempo: 'przeliczone na cały miesiąc z tego tempa',
  shape: 'resztę miesiąca wzięto z tych samych dni sprzed roku, w skali ostatnich 30 dni',
  week: 'resztę miesiąca policzono z tempa ostatnich 7 dni',
};
const _PRICE_NOTES = {
  tariff: 'z cennika na ten miesiąc, z akcyzą i opłatą handlową',
  avg3: 'średnia z 3 ostatnich faktur, z opłatą handlową',
};
const _invRows = new Set();   // rozwinięte wiersze tabeli faktury — przetrwają odświeżenie

function _showRows(buttonId, rows, open) {
  document.getElementById(buttonId).setAttribute('aria-expanded', open);
  rows.forEach(tr => { tr.hidden = !open; });
}

function toggleInvoiceRow(key) {
  const open = !_invRows.has(key);
  if (open) _invRows.add(key); else _invRows.delete(key);
  _showRows('invRow-' + key, document.querySelectorAll('#invCalc tr[data-sub="' + key + '"]'), open);
}

// Tabela: pozycja | prognoza | ta sama faktura rok wcześniej | różnica
function _invoiceDetail(ni) {
  if (!ni) return '<div class="inv-calc-note">Brak danych o następnej fakturze.</div>';
  const ya = ni.year_ago || {};
  const neg = v => v == null ? null : -v;
  const money = v => v == null ? '—' : (v < 0 ? '−' : '') + pln(Math.abs(v), 2);
  const delta = (now, then, fmt, minBase) => {
    if (now == null || then == null) return '—';
    const d = now - then;
    const pct = Math.abs(then) >= minBase ? ' <small>' + (d > 0 ? '+' : d < 0 ? '−' : '') +
      Math.round(Math.abs(d / then) * 100) + '%</small>' : '';
    return (d > 0 ? '+' : d < 0 ? '−' : '') + fmt(Math.abs(d)) + pct;
  };
  const cells = (label, now, then, diff) => '<th scope="row">' + label + '</th><td>' + now + '</td><td>' + then + '</td><td>' + diff + '</td>';
  const line = (label, now, then, fmt, minBase, cls) => '<tr' + (cls ? ' class="' + cls + '"' : '') + '>' +
    cells(label, fmt(now), fmt(then), delta(now, then, fmt, minBase)) + '</tr>';
  const money2 = (label, now, then, cls) => line(label, now, then, money, 20, cls);
  // wiersz z pozycjami pod spodem (strefy, opłaty)
  const group = (key, label, now, then, items, thenItems, idKey, name) => {
    const prev = {};
    (thenItems || []).forEach(i => { prev[i[idKey]] = i.amount; });
    const ids = (items || []).map(i => i[idKey]);
    (thenItems || []).forEach(i => { if (!ids.includes(i[idKey])) ids.push(i[idKey]); });
    const cur = {};
    (items || []).forEach(i => { cur[i[idKey]] = i; });
    const open = _invRows.has(key);
    const head = !ids.length ? label :
      '<button type="button" class="inv-tbl-more" id="invRow-' + key + '" aria-expanded="' + open +
      '" onclick="toggleInvoiceRow(\'' + key + '\')">' + label + '</button>';
    return '<tr>' + cells(head, money(now), money(then), delta(now, then, money, 20)) + '</tr>' +
      ids.map(id => {
        const i = cur[id], then_ = prev[id] == null ? null : prev[id];
        const detail = i && i.rate != null ? '<small>' + kwh(i.kwh) + ' × ' + price(i.rate) + '</small>' : '';
        return '<tr class="sub" data-sub="' + key + '"' + (open ? '' : ' hidden') + '>' +
          cells(_esc(name(id)) + detail, money(i ? i.amount : null), money(then_),
            delta(i ? i.amount : null, then_, money, 20)) + '</tr>';
      }).join('');
  };

  const kwhFmt = v => v == null ? '—' : kwh(v);
  const priceFmt = v => v == null ? '—' : price(v);
  const otherRow = ya.other != null && Math.abs(ya.other) > 1
    ? '<tr>' + cells('Pozostałe na fakturze', '—', money(ya.other), '—') + '</tr>' : '';
  const head = ya.ym
    ? _esc(ya.ym) + ' <small>' + _esc(ya.tariff) + (ya.invoices > 1 ? ', ' + ya.invoices + ' faktury' : '') + '</small>'
    : 'rok wstecz <small>brak faktury</small>';

  // inna taryfa rok wcześniej = inne strefy: zostaje samo porównanie sum
  const zones = (ni.distribution_items || []).map(i => i.zone);
  const thenZones = (ya.distribution_items || []).every(i => zones.includes(i.zone)) ? ya.distribution_items : null;

  const table = '<table class="inv-tbl"><thead><tr><th scope="col">Pozycja</th><th scope="col">Prognoza</th>' +
    '<th scope="col">' + head + '</th><th scope="col">Różnica</th></tr></thead><tbody>' +
    line('Zużycie', ni.kwh, ya.kwh, kwhFmt, 1) +
    line('Cena energii', ni.price_per_kwh, ya.price_per_kwh, priceFmt, 0.01) +
    money2('Energia', ni.energy_cost_proj, ya.energy) +
    group('dist', 'Dystrybucja zmienna', ni.distribution_proj, ya.distribution,
      ni.distribution_items, thenZones, 'zone', tfxZone) +
    group('fixed', 'Opłaty stałe', ni.fixed_proj, ya.fixed, ni.fixed_items, ya.fixed_items, 'name', tfxCompLabel) +
    money2('Depozyt', neg(ni.used), neg(ya.deposit_used)) +
    otherRow +
    money2('Do zapłaty', ni.amount_due_proj, ya.amount_due, 'total') +
    '</tbody></table>';

  const notes = [];
  if (ni.kwh == null) notes.push('Brak zużycia z licznika.');
  else if (ni.days == null) notes.push('Zużycie: cały zamknięty miesiąc z licznika.');
  else notes.push('Zużycie: ' + kwh(ni.kwh_to_date) + ' pobrane ' +
    (ni.basis_ym === ni.billing_ym ? 'dotąd' : 'w ' + _esc(ni.basis_ym)) +
    ' (' + ni.days + ' z ' + ni.days_in_month + ' dni), ' +
    (_KWH_NOTES[(ni.methods || {}).kwh] || _KWH_NOTES.tempo) + '.');
  const priceNote = _PRICE_NOTES[(ni.methods || {}).price];
  notes.push(ni.price_per_kwh == null ? 'Brak ceny energii z ostatniej faktury.'
    : 'Cena energii: ' + (priceNote || 'brutto z faktury ' + _esc(ni.price_invoice || '—') + ', z opłatą handlową') + '.');
  const missing = (ni.method_fallback || []).map(k => k === 'kwh' ? 'zużycia' : 'ceny');
  if (missing.length) notes.push('Brak danych dla metody ' + missing.join(' i ') +
    ' wybranej z oceny prognoz, użyta dotychczasowa.');
  if (ni.kwh != null && !ni.distribution_items) notes.push('Brak stawek albo podziału zużycia na strefy.');
  if (!ni.fixed_items) notes.push('Brak stawek opłat stałych.');
  if (ni.available == null) notes.push('Brak zasilenia depozytu albo salda z ostatniej faktury.');
  else notes.push('Depozyt: dostępne ' + pln(ni.available, 2) + ', po tej fakturze zostanie ' + pln(ni.after, 2) +
    (ni.estimated ? ' (zasilenie jeszcze niezamknięte)' : '') + '.');
  notes.push('Spodziewana data faktury: ' + _esc(ni.expected_issue || '—') + '. Możliwa różnica 1 gr z zaokrągleń.');

  return table + notes.map(t => '<div class="inv-calc-note">' + t + '</div>').join('');
}

function toggleInvoiceCalc() {
  _invOpen = !_invOpen;
  document.getElementById('invTile').setAttribute('aria-expanded', _invOpen);
  document.getElementById('invCalc').hidden = !_invOpen;
}

function _cardHtml(c) {
  const inner = '<div class="lbl">' + c.lbl + '</div><div class="val">' + c.val + '</div>' +
    (c.sub ? '<div class="sub">' + c.sub + '</div>' : '');
  if (c.tab) return '<button type="button" class="card card-btn card-link" onclick="showTab(\'' + c.tab + '\')">' + inner + '</button>';
  if (c.id !== 'invTile') return '<div class="card ' + (c.cls || '') + '">' + inner + '</div>';
  return '<button type="button" id="invTile" class="card card-btn" aria-expanded="' + _invOpen +
    '" aria-controls="invCalc" onclick="toggleInvoiceCalc()">' + inner + '</button>';
}

function _initCardsMore() {
  const more = document.getElementById('cardsMore');
  try { more.open = localStorage.getItem(_CARDS_MORE_LS) === '1'; } catch (e) { /* brak localStorage */ }
  more.addEventListener('toggle', () => {
    try { localStorage.setItem(_CARDS_MORE_LS, more.open ? '1' : '0'); } catch (e) { /* ignoruj */ }
  });
}
_initCardsMore();

function renderCards(s, dep, fs) {
  const roi = s.roi_pct;
  const bat = s.battery_arbitrage_savings || 0;
  const batCls = bat > 0 ? 'c-green' : '';
  const cards = [
    ..._invoiceCards(dep),
    _accuracyCard(fs),
    { top: 6, lbl: 'ROI',               val: pct(roi),                    cls: roi >= 100 ? 'c-green' : 'c-blue' },
    { g: 'fin', lbl: 'Laczny zwrot',      val: pln(s.total_return),         sub: 'subsydium ' + pln(s.subsidy) + ' + oszcz. ' + pln(s.total_savings) },
    { top: 5, lbl: 'Oszczednosci',      val: pln(s.total_savings),        sub: 'autokons. ' + pln(s.self_consumption_savings) + ' / sprzedaz ' + pln(s.feedin_revenue) + (bat !== 0 ? ' / efekt baterii ' + pln(bat) : '') },
    { top: 7, lbl: 'Pozostalo',         val: pln(s.remaining_to_recover), sub: 'inwestycja brutto ' + pln(s.gross_investment) },
    { g: 'mies', lbl: 'Srednia mies.',     val: pln(s.monthly_avg_savings),  sub: 'ost. ' + s.avg_window + ' mies.' },
    { top: 8, lbl: 'Splata', val: s.payback_date || '—', sub: (s.years_to_payback != null ? 'za ' + num(s.years_to_payback, 1) + ' lat' : '') + (s.payback_date_p10 && s.payback_date_p90 ? '  •  P10: ' + s.payback_date_p10.slice(0,7) + '  P90: ' + s.payback_date_p90.slice(0,7) : '') },
    { g: 'en', lbl: 'Produkcja lacznie', val: kwh(s.total_produced_kwh),   sub: 'uzysk ' + num(s.specific_yield, 0) + ' kWh/kWp' },
    bat !== 0 ? { g: 'bill', lbl: 'Efekt baterii', val: pln(bat, 2), sub: 'różnica cen ładowania i rozładowania; ujemny nie oznacza, że bateria przynosi stratę', cls: batCls } : null,
    s.battery_benefit != null ? { top: 9, lbl: 'Korzyść z baterii', val: pln(s.battery_benefit, 2), sub: 'wobec sprzedaży nadwyżki (' + s.battery_benefit_months + ' mies.' + (s.battery_benefit_12m != null ? '; ost. 12 z danymi: ' + pln(s.battery_benefit_12m) : '') + '), poza sumą ROI', cls: s.battery_benefit > 0 ? 'c-green' : '' } : null,
    bat !== 0 && s.total_savings > 0 ? { g: 'bill', lbl: 'Udział baterii', val: pct(bat / s.total_savings * 100), sub: 'bateria w łącznych oszczędnościach', cls: batCls } : null,
    s.best_month  ? { g: 'mies', lbl: 'Najlepszy miesiac',  val: pln(s.best_month.savings),  sub: s.best_month.label,  cls: 'c-green' } : null,
    s.worst_month ? { g: 'mies', lbl: 'Najslabszy miesiac', val: pln(s.worst_month.savings), sub: s.worst_month.label } : null,
    s.solcast_projected_kwh != null ? { g: 'en', lbl: 'Prognoza produkcji', val: kwh(s.solcast_projected_kwh), sub: 'produkcja + Solcast 7 dni' } : null,
    s.projected_month_savings_pln != null ? { g: 'mies', lbl: 'Prognoza oszcz. (mies.)', val: pln(s.projected_month_savings_pln), sub: 'Solcast × sr. zl/kWh (mies.)', cls: 'c-green' } : null,
    // Financial analysis
    s.real_roi_pct != null ? { g: 'fin', lbl: 'ROI realny', val: pct(s.real_roi_pct), sub: 'w zł z daty uruchomienia, po inflacji ' + num(s.cumulative_inflation_pct, 1) + '% (' + (s.inflation_source && s.inflation_source !== 'flat fallback' ? 'GUS' : 'szacunek') + ((s.inflation_source || '').match(/, szacunek od \d{4}-\d{2}/) || [''])[0] + ')', cls: s.real_roi_pct >= 100 ? 'c-green' : 'c-blue' } : null,
    s.cumulative_inflation_pct != null ? { g: 'fin', lbl: 'Inflacja skumulowana', val: pct(s.cumulative_inflation_pct), sub: 'od uruchomienia · ' + (s.inflation_source || 'szacunek') } : null,
    s.npv != null ? { g: 'fin', lbl: 'NPV @ 4%', val: pln(s.npv), sub: 'stopa dyskontowa 4%' +
      ((s.replacements_applied || []).length ? ', z wymianą: ' + _replList(s.replacements_applied) : ', bez kosztów wymiany baterii i falownika') +
      ((s.replacements_ignored || []).length ? ', poza horyzontem: ' + s.replacements_ignored.map(r => r.year).join(', ') : ''), cls: s.npv >= 0 ? 'c-green' : '' } : null,
    s.irr_pct != null ? { g: 'fin', lbl: 'IRR', val: pct(s.irr_pct), sub: 'wewnętrzna stopa zwrotu', cls: 'c-green' } : null,
    s.counterfactual_delta != null ? { g: 'fin', lbl: 'vs Obligacje 10Y', val: pln(s.counterfactual_delta), sub: 'gotówka z PV do dziś vs obligacja 5,5%, bez wartości instalacji', cls: s.counterfactual_delta >= 0 ? 'c-green' : '' } : null,
    { g: 'fin', lbl: 'Zysk netto', val: pln(s.net_profit || 0), cls: (s.net_profit || 0) > 0 ? 'c-green' : '', sub: (s.net_profit || 0) > 0 ? 'ponad inwestycje brutto' : 'przed splata' },
    s.self_sufficiency_avg != null ? { g: 'en', lbl: 'Autarkia', val: pct(s.self_sufficiency_avg), sub: 'udzial autokonsumpcji' } : null,
    s.self_consumption_rate_pct != null ? { g: 'en', lbl: 'Autokonsumpcja', val: fmt(s.self_consumption_rate_pct, 1, '%'), sub: 'udział produkcji zużytej na miejscu' } : null,
    s.co2_avoided_kg != null && s.co2_avoided_kg > 0 ? { g: 'en', lbl: 'CO₂ unikniete', val: s.co2_avoided_kg >= 1000 ? fmt(s.co2_avoided_kg / 1000, 2, 't') : fmt(s.co2_avoided_kg, 0, 'kg'), sub: (() => { const trees = Math.round(s.co2_avoided_kg / 21); const km = Math.round(s.co2_avoided_kg / 0.21); return 'KOBiZE  •  ≈' + trees + ' drzew  •  ≈' + km + ' km autem'; })(), cls: 'c-green' } : null,
    s.yoy_yield_delta_pct != null ? { g: 'en', lbl: 'Produkcja r/r', val: fmt(s.yoy_yield_delta_pct, 1, '%'), sub: 'te same miesiące rok do roku', cls: s.yoy_yield_delta_pct >= 0 ? 'c-green' : '' } : null,
    // v0.27.0: rachunek bez PV vs z PV
    s.bill_comparison && s.bill_comparison.total_saved > 0 ? { g: 'bill', lbl: 'Zaoszcz. na rachunku', val: pln(s.bill_comparison.total_saved), sub: 'łącznie gdyby nie było PV  •  śr. o ' + fmt(s.bill_comparison.avg_savings_pct, 0, '%') + ' taniej', cls: 'c-green' } : null,
    s.bill_comparison && s.bill_comparison.total_with_pv != null ? { g: 'bill', lbl: 'Rachunek z PV', val: pln(s.bill_comparison.total_with_pv), sub: 'suma opłacona Tauronowi za cały okres', cls: '' } : null,
    { g: 'bill', lbl: 'Koszt netto sieci', val: pln(s.net_grid_cost_total), sub: 'zakup − sprzedaz lacznie' },
    (() => {
      const mp = s.month_progress;
      if (!mp || !s.monthly_avg_savings) return null;
      const pace = mp.pace_projected != null ? pln(mp.pace_projected) + ' proj.' : null;
      const sub = mp.days_elapsed + '/' + mp.days_in_month + ' dni'
        + (pace ? '  •  ' + pace : '')
        + (mp.pace_vs_avg_pct != null ? '  •  ' + pct(mp.pace_vs_avg_pct) + ' sr.' : '');
      const cls = mp.pace_vs_avg_pct != null && mp.pace_vs_avg_pct >= 100 ? 'c-green' : '';
      return { top: 4, lbl: 'Postep miesiaca', val: pln(mp.savings_so_far), sub, cls };
    })(),
  ].filter(Boolean);

  const top = cards.filter(c => c.top).sort((x, y) => x.top - y.top);
  // Panel rozpiski w siatce (grid-auto-flow: dense) ląduje pod rzędem kafelka faktury.
  document.getElementById('cards').innerHTML = top.map((c, i) => _cardHtml(c) + (i === 0
    ? '<div id="invCalc" class="inv-calc"' + (_invOpen ? '' : ' hidden') + '>' + _invoiceDetail(dep && dep.next_invoice) + '</div>'
    : '')).join('');

  const rest = cards.filter(c => !top.includes(c));
  document.getElementById('cardsMoreN').textContent = rest.length;
  document.getElementById('cardsMoreBody').innerHTML = _CARD_GROUPS.map(([g, title]) => {
    const list = rest.filter(c => c.g === g);
    return list.length ? '<h3>' + title + '</h3><div class="cards">' + list.map(_cardHtml).join('') + '</div>' : '';
  }).join('');
}


/* -- Trafność prognoz faktury -- */
const _ACC_PARTS = { consumption: 'zużycie', price: 'cena energii', distribution: 'stawki dystrybucji',
  fixed: 'opłaty stałe', deposit: 'depozyt', other: 'reszta niewyjaśniona' };
const _accRows = new Set();   // rozwinięte miesiące — przetrwają odświeżenie

const _ymLabel = ym => new Date(ym + '-01T12:00:00').toLocaleDateString('pl-PL', { month: 'long', year: 'numeric' });
// dodatnia różnica = prognoza za wysoka
const _signed = v => v == null ? '—' : (v > 0 ? '+' : v < 0 ? '−' : '') + pln(Math.abs(v), 2);
const _accPct = v => v == null ? '—' : Math.round(v * 100) + '%';

function _accuracyCard(fs) {
  const m = fs && fs.months.find(x => x.diff != null);
  const card = { top: 3, tab: 'accuracy', lbl: 'Prognoza a faktura', val: '—',
    sub: fs ? 'pierwsza ocena po fakturze' : 'brak danych o ocenie' };
  if (!m) return card;
  card.val = m.accuracy != null ? _accPct(m.accuracy) : _signed(m.diff);
  card.sub = _ymLabel(m.ym) + ': prognoza ' + pln(m.forecast.amount_due, 2) + ' • faktura ' +
    pln(m.actual.amount_due, 2) + ' • różnica ' + _signed(m.diff) + (m.reconstructed ? ' • odtworzona' : '');
  return card;
}

function toggleAccuracyRow(ym) {
  const open = !_accRows.has(ym);
  if (open) _accRows.add(ym); else _accRows.delete(ym);
  _showRows('accRow-' + ym, [document.getElementById('accSub-' + ym)], open);
}

function _accMonthRows(m) {
  const open = _accRows.has(m.ym);
  const tags = [m.reconstructed ? 'odtworzona' : '',
    m.late ? 'prognoza z ' + _esc(m.forecast_date) : '',
    m.corrections ? 'były korekty (nie zmieniają oceny)' : ''].filter(Boolean).join(', ');
  const main = '<tr><th scope="row"><button type="button" class="inv-tbl-more" id="accRow-' + m.ym +
    '" aria-expanded="' + open + '" onclick="toggleAccuracyRow(\'' + m.ym + '\')">' + _esc(_ymLabel(m.ym)) +
    '</button>' + (tags ? '<small>' + tags + '</small>' : '') + '</th>' +
    '<td>' + pln(m.forecast ? m.forecast.amount_due : null, 2) + '</td>' +
    '<td>' + pln(m.actual.amount_due, 2) + '</td>' +
    '<td>' + _signed(m.diff) + (m.main_cause ? '<small>głównie: ' + _ACC_PARTS[m.main_cause] + '</small>' : '') + '</td>' +
    '<td>' + _accPct(m.accuracy) + '</td></tr>';
  const parts = m.parts
    ? Object.keys(_ACC_PARTS).map(k => '<li>' + _ACC_PARTS[k] + ': <b>' + _signed(m.parts[k]) + '</b></li>').join('')
    : '<li>Brak prognozy sprzed wystawienia faktury.</li>';
  const days = m.checkpoints.map(c => '<li>dzień ' + c.day + ': ' + pln(c.forecast.amount_due, 2) +
    ' (' + _signed(c.diff) + ')</li>').join('');
  return main + '<tr class="acc-sub" id="accSub-' + m.ym + '"' + (open ? '' : ' hidden') + '><td colspan="5">' +
    '<div class="acc-detail"><div><h4>Błąd składników</h4><ul>' + parts + '</ul></div>' +
    (days ? '<div><h4>Wcześniejsze prognozy</h4><ul>' + days + '</ul></div>' : '') + '</div></td></tr>';
}

function _accMethodHtml(methods) {
  if (!methods) return '<p class="tf-muted">Ocena metod jest teraz niedostępna.</p>';
  const name = k => methods.names[k] || k;
  const row = (label, slot, unit, digits) => {
    const used = slot.errors[slot.selected], start = slot.errors[unit === 'kWh' ? 'tempo' : 'last_invoice'];
    let why = !slot.months ? 'za mało danych do porównania' :
      'średni błąd ' + (used == null ? '—' : fmt(used, digits, unit)) + ' z ' + slot.months + ' mies.' +
      (used != null && start != null && used < start ? ' (dotychczasowa: ' + fmt(start, digits, unit) + ')' : '');
    if (slot.since && slot.selected === slot.auto) why = 'od ' + _ymLabel(slot.since) + '; ' + why;
    if (methods.mode === 'fixed' && slot.auto !== slot.selected) why += '; automat wybrałby: ' + name(slot.auto);
    return '<li><b>' + label + ':</b> ' + name(slot.selected) + '<small>' + why + '</small></li>';
  };
  const where = h => h.slot === 'price' ? 'cena energii' : methods.bucket_labels[h.bucket].toLowerCase();
  const history = methods.history.map(h => '<li>' + _ymLabel(h.ym) + ', ' + where(h) + ': ' + name(h.to) +
    ' zamiast „' + name(h.from) + '” (błąd ' + fmt(h.error_from, h.slot === 'price' ? 2 : 0, '') + ' → ' +
    fmt(h.error_to, h.slot === 'price' ? 2 : 0, h.slot === 'price' ? 'zł' : 'kWh') + ')</li>').join('');
  const mode = (value, label) => '<button type="button" aria-pressed="' + (methods.mode === value) +
    '" onclick="setForecastMode(\'' + value + '\')">' + label + '</button>';
  return '<div class="tsim-seg" role="group" aria-label="Wybór metody">' +
      mode('auto', 'Automatycznie') + mode('fixed', 'Zawsze po staremu') + '</div>' +
    '<p class="tf-muted tf-gap" id="accModeMsg" aria-live="polite"></p>' +
    '<ul class="acc-list">' +
    Object.keys(methods.kwh).map(b => row('Zużycie, ' + methods.bucket_labels[b].toLowerCase(), methods.kwh[b], 'kWh', 0)).join('') +
    row('Cena energii', methods.price, 'zł', 2) + '</ul>' +
    (history ? '<h4>Zmiany metody (według obecnych danych)</h4><ul class="acc-list">' + history + '</ul>' : '');
}

async function setForecastMode(mode) {
  const msg = document.getElementById('accModeMsg');
  msg.textContent = 'Przeliczam…';
  try {
    await tfxGet('api/forecast_method', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mode }) });
    await loadData();
  } catch (e) {
    msg.textContent = 'Nie udało się zmienić: ' + e.message;
  }
}

function renderAccuracy(fs) {
  const box = document.getElementById('accBody');
  const months = (fs && fs.months) || [];
  document.getElementById('accChartWrap').hidden = !months.some(m => m.forecast);
  if (!months.length) {
    box.innerHTML = '<p class="tf-muted">' + (fs
      ? 'Nie ma jeszcze miesiąca z zapisaną prognozą i fakturą. Pierwsza ocena pojawi się po fakturze.'
      : 'Brak danych o ocenie prognoz.') + '</p>';
    if (_accChart) { _accChart.destroy(); _accChart = null; }
  } else {
    const s = fs.summary;
    const lean = s.mean_diff == null ? '—' : Math.abs(s.mean_diff) < 1 ? 'bez skłonności'
      : s.mean_diff > 0 ? 'zwykle zawyżają' : 'zwykle zaniżają';
    const tile = (lbl, val, sub) => '<div class="card"><div class="lbl">' + lbl + '</div><div class="val">' + val +
      '</div><div class="sub">' + sub + '</div></div>';
    box.innerHTML = '<div class="cards">' +
      tile('Średni błąd', pln(s.mean_abs_error, 2), 'z ' + s.count + ' ocenionych miesięcy') +
      tile('Średnia trafność', _accPct(s.mean_accuracy), 'bez faktur poniżej 20 zł') +
      tile('Kierunek', lean, 'średnio ' + _signed(s.mean_diff)) + '</div>' +
      '<table class="inv-tbl acc-tbl"><thead><tr><th scope="col">Miesiąc</th><th scope="col">Prognoza</th>' +
      '<th scope="col">Faktura</th><th scope="col">Różnica</th><th scope="col">Trafność</th></tr></thead><tbody>' +
      months.map(_accMonthRows).join('') + '</tbody></table>' +
      '<p class="inv-calc-note">Ocenia się prognozę z ostatniego dnia miesiąca. Zużycie jest wtedy prawie znane, ' +
      'więc ta ocena sprawdza głównie ceny, opłaty i depozyt; sposób liczenia zużycia oceniany jest na dniach 5–25. ' +
      'Prognozy „odtworzone” policzono później z danych znanych tamtego dnia.</p>';
  }
  const methods = fs && fs.methods;
  const conclusions = (methods && methods.conclusions) || [];
  document.getElementById('accNotes').innerHTML = conclusions.length
    ? '<ul class="acc-list">' + conclusions.map(c => '<li>' + _esc(c) + '</li>').join('') + '</ul>'
    : '<p class="tf-muted">Za mało danych na wnioski.</p>';
  document.getElementById('accMethod').innerHTML = _accMethodHtml(methods);
  _renderAccuracyChart(months);
}

function _renderAccuracyChart(months) {
  const rows = months.filter(m => m.forecast).slice().reverse();
  if (!rows.length) return;
  if (_accChart) _accChart.destroy();
  _accChart = new Chart(document.getElementById('accChart'), {
    type: 'bar',
    data: {
      labels: rows.map(m => m.ym),
      datasets: [
        { label: 'Prognoza', data: rows.map(m => m.forecast.amount_due), backgroundColor: 'rgba(37,99,235,0.75)' },
        { label: 'Faktura', data: rows.map(m => m.actual.amount_due), backgroundColor: 'rgba(22,163,74,0.75)' },
      ],
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      interaction: { mode: 'index', intersect: false },
      plugins: {
        legend: { position: 'top', labels: { boxWidth: 12, font: { size: 11 } } },
        tooltip: { callbacks: { label: c => c.dataset.label + ': ' + pln(c.raw, 2) } },
      },
      scales: {
        x: { ticks: { font: { size: 9 }, maxRotation: 45 } },
        y: { beginAtZero: true, ticks: { callback: v => v + ' zl', font: { size: 10 } } },
      },
    },
  });
}

/* -- Bar chart (monthly breakdown) -- */
function renderBarChart(records) {
  const nonEmpty = records.filter(r => (r.self_savings || 0) + (r.feedin_revenue || 0) + (r.battery_arbitrage_savings || 0) !== 0);
  const recent   = nonEmpty.slice(-24);
  const labels   = recent.map(r => r.month_label);
  const autokons = recent.map(r => r.self_savings              || 0);
  const sprzedaz = recent.map(r => r.feedin_revenue            || 0);
  const arbitraz = recent.map(r => r.battery_arbitrage_savings || 0);

  const ctx = document.getElementById('barChart').getContext('2d');
  if (_barChart) _barChart.destroy();
  _barChart = new Chart(ctx, {
    type: 'bar',
    data: {
      labels,
      datasets: [
        { label: 'Autokonsumpcja', data: autokons, backgroundColor: 'rgba(37,99,235,0.75)',  borderColor: '#2563eb', borderWidth: 1, stack: 'savings' },
        { label: 'Sprzedaz',       data: sprzedaz, backgroundColor: 'rgba(22,163,74,0.75)',  borderColor: '#16a34a', borderWidth: 1, stack: 'savings' },
        { label: 'Efekt baterii',  data: arbitraz, backgroundColor: 'rgba(234,179,8,0.80)',  borderColor: '#ca8a04', borderWidth: 1, stack: 'savings' },
      ],
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      plugins: {
        legend: { position: 'top', labels: { boxWidth: 12, font: { size: 11 } } },
        tooltip: {
          mode: 'index',
          callbacks: {
            label: c => c.dataset.label + ': ' + Number(c.raw).toLocaleString('pl-PL', {maximumFractionDigits: 0}) + ' zl',
            footer: items => {
              const sum = items.reduce((a, c) => a + (c.raw || 0), 0);
              return 'Lacznie: ' + sum.toLocaleString('pl-PL', {maximumFractionDigits: 0}) + ' zl';
            },
          },
        },
      },
      scales: {
        x: { stacked: true, ticks: { maxTicksLimit: 24, font: { size: 9 }, maxRotation: 45 } },
        y: { stacked: true, ticks: { callback: v => v.toLocaleString('pl-PL', {maximumFractionDigits: 0}) + ' zl', font: { size: 10 } } },
      },
    },
  });
}

/* -- RCEm price history chart -- */
function renderRcemChart(records) {
  const withPrice = records.filter(r => r.feedin_price != null);
  const labels = withPrice.map(r => r.month_label);
  const prices = withPrice.map(r => r.feedin_price);
  const ctx = document.getElementById('rcemChart').getContext('2d');
  if (_rcemChart) _rcemChart.destroy();
  _rcemChart = new Chart(ctx, {
    type: 'line',
    data: {
      labels,
      datasets: [{ label: 'RCEm (zl/kWh)', data: prices, borderColor: '#b45309', backgroundColor: 'rgba(180,83,9,.07)', fill: true, tension: 0.3, pointRadius: 3, pointHoverRadius: 5 }],
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      interaction: { mode: 'index', intersect: false },
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { label: c => 'RCEm: ' + Number(c.raw).toLocaleString('pl-PL', {minimumFractionDigits: 4}) + ' zl/kWh' } }
      },
      scales: {
        x: { ticks: { maxTicksLimit: 30, font: { size: 9 }, maxRotation: 45 } },
        y: { ticks: { callback: v => v.toFixed(4) + ' zl', font: { size: 10 } }, beginAtZero: false },
      },
    },
  });
}

/* -- Autarkia chart -- */
function renderAutarkiaChart(records) {
  const withData = records.filter(r => r.self_sufficiency_pct != null);
  const labels = withData.map(r => r.month_label);
  const values = withData.map(r => r.self_sufficiency_pct);
  const ctx = document.getElementById('autarkiaChart').getContext('2d');
  if (_autarkiaChart) _autarkiaChart.destroy();
  _autarkiaChart = new Chart(ctx, {
    type: 'line',
    data: {
      labels,
      datasets: [{ label: 'Autarkia (%)', data: values, borderColor: '#16a34a', backgroundColor: 'rgba(22,163,74,.07)', fill: true, tension: 0.3, pointRadius: 2, pointHoverRadius: 5 }],
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      interaction: { mode: 'index', intersect: false },
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { label: c => 'Autarkia: ' + Number(c.raw).toLocaleString('pl-PL', {minimumFractionDigits: 1}) + '%' } }
      },
      scales: {
        x: { ticks: { maxTicksLimit: 30, font: { size: 9 }, maxRotation: 45 } },
        y: { min: 0, max: 100, ticks: { callback: v => v + '%', font: { size: 10 } } },
      },
    },
  });
}

/* -- Production + grid purchase per tariff chart --
   Zakup w 3 strefach taryfy (_purchaseCols: [szczyt przedpoł., szczyt popoł., poza szczytem]);
   brak wartości (null) rysowany jako 0. */
function renderProdChart(records) {
  const recent = records.slice(-36);
  const labels  = recent.map(r => r.month_label);
  const sc      = recent.map(r => r.self_consumed_kwh       || 0);
  const exp     = recent.map(r => r.exported_kwh            || 0);
  const buyZ    = recent.map(r => _purchaseCols(r).cols.map(v => v || 0));
  const buyMorn = buyZ.map(c => c[0]);
  const buyEve  = buyZ.map(c => c[1]);
  const buyOff  = buyZ.map(c => c[2]);
  const ctx = document.getElementById('prodChart').getContext('2d');
  if (_prodChart) _prodChart.destroy();
  _prodChart = new Chart(ctx, {
    type: 'bar',
    data: {
      labels,
      datasets: [
        { label: 'Autokonsumpcja',      data: sc,      backgroundColor: 'rgba(37,99,235,0.80)',  borderColor: '#2563eb', borderWidth: 1, stack: 'prod' },
        { label: 'Eksport',             data: exp,     backgroundColor: 'rgba(22,163,74,0.80)',  borderColor: '#16a34a', borderWidth: 1, stack: 'prod' },
        { label: 'Zakup poza szczytem',     data: buyOff,  backgroundColor: 'rgba(139,92,246,0.75)', borderColor: '#7c3aed', borderWidth: 1, stack: 'buy' },
        { label: 'Zakup szczyt przedpoł.',  data: buyMorn, backgroundColor: 'rgba(234,88,12,0.80)',  borderColor: '#c2410c', borderWidth: 1, stack: 'buy' },
        { label: 'Zakup szczyt popoł.',     data: buyEve,  backgroundColor: 'rgba(220,38,38,0.80)',  borderColor: '#b91c1c', borderWidth: 1, stack: 'buy' },
      ],
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      interaction: { mode: 'index', intersect: false },
      plugins: {
        legend: { position: 'top', labels: { boxWidth: 12, font: { size: 11 } } },
        tooltip: { callbacks: { label: c => c.dataset.label + ': ' + Number(c.raw).toLocaleString('pl-PL', {maximumFractionDigits: 0}) + ' kWh' } }
      },
      scales: {
        x: { stacked: true, ticks: { maxTicksLimit: 36, font: { size: 9 }, maxRotation: 45 } },
        y: { stacked: false, ticks: { callback: v => v.toLocaleString('pl-PL', {maximumFractionDigits: 0}) + ' kWh', font: { size: 10 } } },
      },
    },
  });
}

/* -- Battery effect chart -- */
function renderArbitrageChart(records) {
  const recent = records.filter(r => r.battery_arbitrage_savings != null || r.battery_benefit != null).slice(-24);
  const labels = recent.map(r => r.month_label);
  const values = recent.map(r => r.battery_arbitrage_savings || 0);
  const ctx = document.getElementById('arbitrageChart').getContext('2d');
  if (_arbitrageChart) _arbitrageChart.destroy();
  _arbitrageChart = new Chart(ctx, {
    type: 'bar',
    data: {
      labels,
      datasets: [{ label: 'Efekt baterii (zl)', data: values,
        backgroundColor: values.map(v => v >= 0 ? 'rgba(22,163,74,0.75)' : 'rgba(220,38,38,0.75)'),
        borderColor: values.map(v => v >= 0 ? '#16a34a' : '#dc2626'), borderWidth: 1 },
        { label: 'Korzyść wobec sprzedaży (zl)', data: recent.map(r => r.battery_benefit ?? null),
          backgroundColor: 'rgba(37,99,235,0.70)', borderColor: '#2563eb', borderWidth: 1 }],
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      interaction: { mode: 'index', intersect: false },
      plugins: {
        legend: { display: true, labels: { boxWidth: 12, font: { size: 10 } } },
        tooltip: { callbacks: { label: c => c.raw == null ? null : c.dataset.label.replace(' (zl)', '') + ': ' + Number(c.raw).toLocaleString('pl-PL', {minimumFractionDigits: 2}) + ' zl' } }
      },
      scales: {
        x: { ticks: { maxTicksLimit: 24, font: { size: 9 }, maxRotation: 45 } },
        y: { beginAtZero: true, ticks: { callback: v => v.toLocaleString('pl-PL', {maximumFractionDigits: 2}) + ' zl', font: { size: 10 } } },
      },
    },
  });
}

/* -- Net grid cost chart -- */
function renderNetCostChart(records) {
  const recent = records.filter(r => r.net_grid_cost != null).slice(-36);
  const labels = recent.map(r => r.month_label);
  const values = recent.map(r => r.net_grid_cost || 0);
  const colors = values.map(v => v >= 0 ? 'rgba(220,38,38,0.75)' : 'rgba(22,163,74,0.75)');
  const borders = values.map(v => v >= 0 ? '#dc2626' : '#16a34a');
  const ctx = document.getElementById('netCostChart').getContext('2d');
  if (_netCostChart) _netCostChart.destroy();
  _netCostChart = new Chart(ctx, {
    type: 'bar',
    data: {
      labels,
      datasets: [{ label: 'Koszt netto sieci (zl)', data: values, backgroundColor: colors, borderColor: borders, borderWidth: 1 }],
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      interaction: { mode: 'index', intersect: false },
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { label: c => 'Koszt netto: ' + Number(c.raw).toLocaleString('pl-PL', {minimumFractionDigits: 2}) + ' zl' } }
      },
      scales: {
        x: { ticks: { maxTicksLimit: 36, font: { size: 9 }, maxRotation: 45 } },
        y: { ticks: { callback: v => v.toLocaleString('pl-PL', {maximumFractionDigits: 0}) + ' zl', font: { size: 10 } } },
      },
    },
  });
}

/* -- Price spread: buy vs sell -- */
function renderPriceSpreadChart(records) {
  const withBoth = records.filter(r => r.buy_price != null && r.feedin_price != null);
  const labels = withBoth.map(r => r.month_label);
  const buy  = withBoth.map(r => r.buy_price);
  const sell = withBoth.map(r => r.feedin_price);
  const ctx = document.getElementById('priceSpreadChart').getContext('2d');
  if (_priceSpreadChart) _priceSpreadChart.destroy();
  _priceSpreadChart = new Chart(ctx, {
    type: 'line',
    data: {
      labels,
      datasets: [
        { label: 'Zakup (zl/kWh)',   data: buy,  borderColor: '#dc2626', backgroundColor: 'rgba(220,38,38,.06)',  fill: true,  tension: 0.3, pointRadius: 2, pointHoverRadius: 5 },
        { label: 'Sprzedaz (zl/kWh)', data: sell, borderColor: '#b45309', backgroundColor: 'rgba(180,83,9,.06)',  fill: false, tension: 0.3, pointRadius: 2, pointHoverRadius: 5 },
      ],
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      interaction: { mode: 'index', intersect: false },
      plugins: {
        legend: { position: 'top', labels: { boxWidth: 12, font: { size: 11 } } },
        tooltip: { callbacks: { label: c => c.dataset.label + ': ' + Number(c.raw).toLocaleString('pl-PL', {minimumFractionDigits: 4}) + ' zl/kWh' } }
      },
      scales: {
        x: { ticks: { maxTicksLimit: 30, font: { size: 9 }, maxRotation: 45 } },
        y: { beginAtZero: false, ticks: { callback: v => v.toFixed(4) + ' zl', font: { size: 10 } } },
      },
    },
  });
}

/* -- Monthly specific yield (kWh/kWp) -- */
function renderYieldChart(records, systemKwp) {
  const recent = records.filter(r => r.produced_kwh != null).slice(-36);
  const labels = recent.map(r => r.month_label);
  const yields = recent.map(r => systemKwp > 0 ? Math.round(r.produced_kwh / systemKwp * 10) / 10 : 0);
  const ctx = document.getElementById('yieldChart').getContext('2d');
  if (_yieldChart) _yieldChart.destroy();
  _yieldChart = new Chart(ctx, {
    type: 'bar',
    data: {
      labels,
      datasets: [{ label: 'Uzysk (kWh/kWp)', data: yields, backgroundColor: 'rgba(234,179,8,0.75)', borderColor: '#ca8a04', borderWidth: 1 }],
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      interaction: { mode: 'index', intersect: false },
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { label: c => 'Uzysk: ' + Number(c.raw).toLocaleString('pl-PL', {minimumFractionDigits: 1}) + ' kWh/kWp' } }
      },
      scales: {
        x: { ticks: { maxTicksLimit: 36, font: { size: 9 }, maxRotation: 45 } },
        y: { beginAtZero: true, ticks: { callback: v => v + ' kWh/kWp', font: { size: 10 } } },
      },
    },
  });
}

/* -- Energy balance: produced vs consumed -- */
function renderEnergyBalChart(records) {
  const recent = records.filter(r => r.produced_kwh != null && r.consumed_kwh != null).slice(-36);
  const labels   = recent.map(r => r.month_label);
  const produced = recent.map(r => r.produced_kwh  || 0);
  const consumed = recent.map(r => r.consumed_kwh  || 0);
  const colors   = recent.map((r, i) => produced[i] >= consumed[i] ? 'rgba(37,99,235,0.80)' : 'rgba(220,38,38,0.80)');
  const ctx = document.getElementById('energyBalChart').getContext('2d');
  if (_energyBalChart) _energyBalChart.destroy();
  _energyBalChart = new Chart(ctx, {
    type: 'bar',
    data: {
      labels,
      datasets: [
        { label: 'Produkcja (kWh)', data: produced, backgroundColor: colors,                         borderColor: '#2563eb', borderWidth: 1 },
        { label: 'Zuzycie (kWh)',   data: consumed, backgroundColor: 'rgba(100,116,139,0.40)', borderColor: '#475569', borderWidth: 1 },
      ],
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      interaction: { mode: 'index', intersect: false },
      plugins: {
        legend: { position: 'top', labels: { boxWidth: 12, font: { size: 11 } } },
        tooltip: { callbacks: { label: c => c.dataset.label + ': ' + Number(c.raw).toLocaleString('pl-PL', {maximumFractionDigits: 0}) + ' kWh' } }
      },
      scales: {
        x: { ticks: { maxTicksLimit: 36, font: { size: 9 }, maxRotation: 45 } },
        y: { beginAtZero: true, ticks: { callback: v => v.toLocaleString('pl-PL', {maximumFractionDigits: 0}) + ' kWh', font: { size: 10 } } },
      },
    },
  });
}

/* -- Year-over-year production comparison -- */
function renderYearCompChart(records) {
  const PL_M = ['Sty','Lut','Mar','Kwi','Maj','Cze','Lip','Sie','Wrz','Paź','Lis','Gru'];
  const byYear = {};
  for (const r of records) {
    if (r.produced_kwh == null) continue;
    const year = r.month_label.substring(0, 4);
    const abbr = r.month_label.slice(5);
    const mi   = PL_M.indexOf(abbr);
    if (mi < 0) continue;
    if (year === '2023' && mi === 5) continue; // June 2023 — partial month (system started mid-June)
    if (!byYear[year]) byYear[year] = new Array(12).fill(null);
    byYear[year][mi] = Math.round(r.produced_kwh * 10) / 10;
  }
  const years = Object.keys(byYear).sort().slice(-5);
  const palette = ['#2563eb','#16a34a','#b45309','#dc2626','#7c3aed'];
  const datasets = years.map((y, i) => ({
    label: y,
    data: byYear[y],
    borderColor: palette[i % palette.length],
    backgroundColor: 'transparent',
    tension: 0.3,
    pointRadius: 3,
    pointHoverRadius: 6,
    spanGaps: false,
  }));
  const ctx = document.getElementById('yearCompChart').getContext('2d');
  if (_yearCompChart) _yearCompChart.destroy();
  _yearCompChart = new Chart(ctx, {
    type: 'line',
    data: { labels: PL_M, datasets },
    options: {
      responsive: true, maintainAspectRatio: false,
      interaction: { mode: 'index', intersect: false },
      plugins: {
        legend: { position: 'top', labels: { boxWidth: 12, font: { size: 11 } } },
        tooltip: { callbacks: { label: c => c.dataset.label + ': ' + (c.raw != null ? Number(c.raw).toLocaleString('pl-PL', {maximumFractionDigits: 0}) + ' kWh' : '—') } }
      },
      scales: {
        x: { ticks: { font: { size: 10 } } },
        y: { beginAtZero: true, ticks: { callback: v => v.toLocaleString('pl-PL', {maximumFractionDigits: 0}) + ' kWh', font: { size: 10 } } },
      },
    },
  });
}

/* -- Production ranking chart (best to worst months) -- */
const _prodRankPlugin = {
  id: 'prodRankExtras',
  afterDatasetsDraw(chart) {
    const ctx = chart.ctx, area = chart.chartArea;
    const values = chart.data.datasets[0].data;
    const meta = chart.getDatasetMeta(0);
    ctx.save();
    ctx.font = '10px system-ui, sans-serif';
    // wartości kWh na końcach słupków
    ctx.fillStyle = '#475569';
    ctx.textBaseline = 'middle';
    ctx.textAlign = 'left';
    meta.data.forEach((bar, i) => {
      ctx.fillText(Number(values[i]).toLocaleString('pl-PL', {maximumFractionDigits: 0}) + ' kWh',
                   Math.min(bar.x, area.right) + 4, bar.y);
    });
    // linia średniej
    const avg = chart.options._avgValue;
    if (avg != null && chart.scales.x) {
      const x = chart.scales.x.getPixelForValue(avg);
      if (x > area.left && x < area.right) {
        ctx.strokeStyle = 'rgba(220,38,38,0.65)';
        ctx.setLineDash([4, 3]);
        ctx.beginPath(); ctx.moveTo(x, area.top); ctx.lineTo(x, area.bottom); ctx.stroke();
        ctx.setLineDash([]);
        ctx.fillStyle = 'rgba(220,38,38,0.9)';
        ctx.textAlign = 'center';
        ctx.fillText('śr. ' + Math.round(avg).toLocaleString('pl-PL') + ' kWh', x, area.bottom - 10);
      }
    }
    ctx.restore();
  },
};

function renderProdRankChart(records) {
  const ranked = records
    .filter(r => r.produced_kwh != null && !r.is_current)
    .sort((a, b) => b.produced_kwh - a.produced_kwh);
  if (!ranked.length) return;

  const years = [...new Set(ranked.map(r => r.month_label.slice(0, 4)))].sort();
  const YEAR_COLORS = ['rgba(100,116,139,0.80)', 'rgba(37,99,235,0.80)', 'rgba(22,163,74,0.80)',
                       'rgba(234,88,12,0.85)', 'rgba(147,51,234,0.80)', 'rgba(202,138,4,0.85)'];
  const colorOfYear = y => YEAR_COLORS[years.indexOf(y) % YEAR_COLORS.length];
  const MEDALS = ['\u{1F947}', '\u{1F948}', '\u{1F949}'];

  const labels = ranked.map((r, i) => (i < 3 ? MEDALS[i] + ' ' : '') + r.month_label);
  const values = ranked.map(r => Math.round(r.produced_kwh * 10) / 10);
  const colors = ranked.map(r => colorOfYear(r.month_label.slice(0, 4)));
  const avg = values.reduce((s, v) => s + v, 0) / values.length;

  // wysokość dopasowana do liczby miesięcy (22 px na słupek + legenda/osie)
  const wrap = document.getElementById('prodRankWrap');
  if (wrap) wrap.style.height = Math.max(260, ranked.length * 22 + 110) + 'px';

  const ctx = document.getElementById('prodRankChart').getContext('2d');
  if (_prodRankChart) _prodRankChart.destroy();
  _prodRankChart = new Chart(ctx, {
    type: 'bar',
    data: {
      labels,
      datasets: [{ label: 'Produkcja (kWh)', data: values, backgroundColor: colors, borderWidth: 0 }],
    },
    options: {
      indexAxis: 'y',
      responsive: true, maintainAspectRatio: false,
      layout: { padding: { right: 64 } },
      _avgValue: avg,
      plugins: {
        legend: {
          display: true, position: 'top', onClick: () => {},
          labels: {
            boxWidth: 12, font: { size: 10 },
            generateLabels: () => years.map(y => ({
              text: y, fillStyle: colorOfYear(y), strokeStyle: colorOfYear(y), lineWidth: 0,
            })),
          },
        },
        tooltip: { callbacks: {
          label: c => 'Produkcja: ' + Number(c.raw).toLocaleString('pl-PL', {maximumFractionDigits: 0}) + ' kWh',
          afterLabel: c => '#' + (c.dataIndex + 1) + ' z ' + values.length + ' • ' +
            (Number(c.raw) >= avg ? 'powyżej' : 'poniżej') + ' średniej (' + Math.round(avg) + ' kWh)',
        } },
      },
      scales: {
        x: { beginAtZero: true, ticks: { callback: v => v.toLocaleString('pl-PL', {maximumFractionDigits: 0}) + ' kWh', font: { size: 10 } } },
        y: { ticks: { font: { size: 10 }, autoSkip: false } },
      },
    },
    plugins: [_prodRankPlugin],
  });
}

/* -- v0.27.0: Rachunek bez PV vs z PV -- */
function renderBillChart(records) {
  const ctx = document.getElementById('billChart');
  if (!ctx) return;
  if (_billChart) { _billChart.destroy(); _billChart = null; }
  const valid = records.filter(r => r.bill_without_pv != null && r.bill_with_pv != null);
  if (!valid.length) { ctx.getContext('2d'); return; }
  const recent = valid.slice(-30);
  const labels     = recent.map(r => r.month_label);
  const withoutPV  = recent.map(r => r.bill_without_pv);
  const withPV     = recent.map(r => r.bill_with_pv);
  const saved      = recent.map(r => Math.max(0, r.bill_without_pv - r.bill_with_pv));
  _billChart = new Chart(ctx.getContext('2d'), {
    data: {
      labels,
      datasets: [
        { type: 'bar', label: 'Rachunek bez PV', data: withoutPV,
          backgroundColor: 'rgba(239,68,68,0.55)', borderColor: 'rgba(239,68,68,0.9)',
          borderWidth: 1, order: 2 },
        { type: 'bar', label: 'Rachunek z PV', data: withPV,
          backgroundColor: 'rgba(59,130,246,0.55)', borderColor: 'rgba(59,130,246,0.9)',
          borderWidth: 1, order: 2 },
        { type: 'line', label: 'Zaoszcz. (zł)', data: saved,
          borderColor: 'rgba(22,163,74,1)', backgroundColor: 'rgba(22,163,74,0.15)',
          borderWidth: 2, pointRadius: 2, fill: false, tension: 0.3, order: 1 },
      ],
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      interaction: { mode: 'index', intersect: false },
      plugins: {
        legend: { labels: { font: { size: 11 } } },
        tooltip: { callbacks: {
          label: c => c.dataset.label + ': ' + c.raw.toLocaleString('pl-PL', {minimumFractionDigits: 2, maximumFractionDigits: 2}) + ' zł',
        }},
      },
      scales: {
        x: { ticks: { font: { size: 10 }, maxRotation: 45 } },
        y: { ticks: { font: { size: 10 }, callback: v => v.toLocaleString('pl-PL', {maximumFractionDigits: 0}) + ' zł' } },
      },
    },
  });
}


/* -- v0.27.0: Skumulowane uniknięte CO₂ -- */
function renderCo2Chart(records, co2Factor) {
  const ctx = document.getElementById('co2Chart');
  if (!ctx) return;
  if (_co2Chart) { _co2Chart.destroy(); _co2Chart = null; }
  const factor = co2Factor || 0.597;
  const withProd = records.filter(r => (r.produced_kwh || 0) > 0);
  if (!withProd.length) return;
  let cum = 0;
  const labels = [], dataKg = [], dataTrees = [];
  withProd.forEach(r => {
    cum += (r.produced_kwh || 0) * factor;
    labels.push(r.month_label);
    dataKg.push(Math.round(cum));
    dataTrees.push(+(cum / 21).toFixed(1));
  });
  _co2Chart = new Chart(ctx.getContext('2d'), {
    data: {
      labels,
      datasets: [
        { type: 'line', label: 'CO₂ uniknięte (kg, skum.)', data: dataKg,
          borderColor: 'rgba(22,163,74,1)', backgroundColor: 'rgba(22,163,74,0.1)',
          borderWidth: 2, pointRadius: 2, fill: true, tension: 0.3, yAxisID: 'yCo2' },
        { type: 'line', label: 'Ekwiwalent drzew (szt.)', data: dataTrees,
          borderColor: 'rgba(134,239,172,1)', backgroundColor: 'transparent',
          borderWidth: 1.5, pointRadius: 0, borderDash: [4, 3], tension: 0.3, yAxisID: 'yTrees' },
      ],
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      interaction: { mode: 'index', intersect: false },
      plugins: {
        legend: { labels: { font: { size: 11 } } },
        tooltip: { callbacks: {
          label: c => {
            if (c.datasetIndex === 0)
              return 'CO₂: ' + c.raw.toLocaleString('pl-PL') + ' kg (' + (c.raw / 1000).toFixed(2) + ' t)';
            return 'Drzewa: ≈' + c.raw.toLocaleString('pl-PL') + ' szt.';
          },
        }},
      },
      scales: {
        x: { ticks: { font: { size: 10 }, maxRotation: 45 } },
        yCo2: { position: 'left', ticks: { font: { size: 10 }, callback: v => v >= 1000 ? (v/1000).toFixed(1) + ' t' : v + ' kg' } },
        yTrees: { position: 'right', grid: { drawOnChartArea: false },
                  ticks: { font: { size: 10 }, callback: v => Math.round(v) + ' drzew' } },
      },
    },
  });
}


/* -- v0.27.0: Trend stawek jednostkowych z faktur -- */
function renderRateTrendChart(rateTrend) {
  const section = document.getElementById('rateTrendSection');
  const ctx     = document.getElementById('rateTrendChart');
  if (!ctx) return;
  if (_rateTrendChart) { _rateTrendChart.destroy(); _rateTrendChart = null; }

  if (!rateTrend || !rateTrend.rates_per_month || !rateTrend.rates_per_month.length) {
    if (section) section.style.display = 'none';
    return;
  }
  if (section) section.style.display = '';

  const months = rateTrend.rates_per_month;
  const labels = months.map(m => m.ym);

  const FIELDS = [
    { key: 'energy_peak_net',      label: 'Energia szczyt',        color: 'rgba(239,68,68,0.85)' },
    { key: 'energy_offpeak_net',   label: 'Energia poza szczytem', color: 'rgba(251,146,60,0.85)' },
    { key: 'dist_var_peak_net',    label: 'Siec zm. szczyt',       color: 'rgba(59,130,246,0.85)' },
    { key: 'dist_var_offpeak_net', label: 'Siec zm. poza szczytem',color: 'rgba(147,197,253,0.85)' },
    { key: 'jakosciowa_net',       label: 'Jakościowa',            color: 'rgba(134,239,172,0.85)' },
    { key: 'oze_net',              label: 'OZE',                   color: 'rgba(167,243,208,0.85)' },
    { key: 'kogeneracja_net',      label: 'Kogeneracja',           color: 'rgba(209,213,219,0.85)' },
    { key: 'effective_gross_per_kwh', label: 'Efektywna all-in (brutto)', color: 'rgba(109,40,217,1)', borderWidth: 2.5, borderDash: [] },
  ];

  const datasets = [];
  FIELDS.forEach(f => {
    const data = months.map(m => m[f.key] ?? null);
    if (data.every(v => v === null)) return;
    datasets.push({
      label: f.label, data,
      borderColor: f.color, backgroundColor: 'transparent',
      borderWidth: f.borderWidth || 1.5,
      borderDash: f.borderDash !== undefined ? f.borderDash : [4, 3],
      pointRadius: 3, tension: 0.3, spanGaps: true,
    });
  });

  // KPI: efektywna cena + r/r
  const kpiEl = document.getElementById('rateTrendKpi');
  if (kpiEl) {
    const eff = rateTrend.latest_effective_gross_per_kwh;
    const yoy = rateTrend.yoy_effective_gross_pct;
    let html = '';
    if (eff != null)
      html += '<span style="font-size:12px;font-weight:600">Efektywna: ' + eff.toFixed(4) + ' zł/kWh</span>';
    if (yoy != null) {
      const cls = yoy > 0 ? 'color:#ef4444' : 'color:#16a34a';
      html += ' <span style="font-size:11px;' + cls + '">' + (yoy > 0 ? '+' : '') + yoy.toFixed(1) + '% r/r</span>';
    }
    kpiEl.innerHTML = html;
  }

  _rateTrendChart = new Chart(ctx.getContext('2d'), {
    type: 'line',
    data: { labels, datasets },
    options: {
      responsive: true, maintainAspectRatio: false,
      interaction: { mode: 'index', intersect: false },
      plugins: {
        legend: { labels: { font: { size: 10 }, boxWidth: 12 } },
        tooltip: { callbacks: {
          label: c => c.dataset.label + ': ' + (c.raw != null ? c.raw.toFixed(4) + ' zł/kWh' : '—'),
        }},
      },
      scales: {
        x: { ticks: { font: { size: 10 }, maxRotation: 45 } },
        y: { ticks: { font: { size: 10 }, callback: v => v.toFixed(3) + ' zł' } },
      },
    },
  });
}


/* -- History table -- */
const _ZONE_LABELS = { peak: 'szczyt G12W', offpeak: 'poza szczytem G12W',
  morning_peak: 'szczyt przedpoł. G13', evening_peak: 'szczyt popoł. G13', other: 'pozostałe G13' };
const _G13_ZONE_KEYS = ['morning_peak', 'evening_peak', 'other'];

function _zoneBadge(title, label) {
  return ' <span class="badge badge-g11" title="' + title + '">' + label + '</span>';
}

/* Zakup z rekordu w 3 kolumnach [szczyt przedpoł., szczyt popoł., poza szczytem] (kWh | null) + badge
   do pierwszej kolumny. */
function _purchaseCols(r) {
  const z = r.purchased_kwh_zones;
  if (z && _G13_ZONE_KEYS.some(k => z[k] != null)) {
    const v = k => z[k] || 0;
    const mixed = z.peak != null || z.offpeak != null;
    const title = Object.keys(z).map(k => (_ZONE_LABELS[k] || k) + ': ' + kwh(z[k])).join('; ');
    return { cols: [v('peak') + v('morning_peak'), v('evening_peak'), v('offpeak') + v('other')],
             badge: mixed ? _zoneBadge(title, 'G12W+G13') : '' };
  }
  const peak = r.purchased_kwh_peak, offpeak = r.purchased_kwh_offpeak;
  let badge = '';
  if (peak != null) {
    if (r.tariff === 'G11') badge = _zoneBadge('Taryfa G11 (całodobowa) — pełne zużycie ujęte w pierwszej kolumnie; brak strefy poza szczytem', 'G11');
    else if (r.tariff !== 'G13' && r.month_key < '2026-11') badge = _zoneBadge('cały szczyt G12W', 'G12W');
    else badge = _zoneBadge('Brak rozbicia stref — cały szczyt (przedpoł. i popoł.) łącznie', 'szczyt łącznie');
  }
  return { cols: [peak, null, offpeak], badge };
}

function renderHistTable(records, monthClosed, invoices) {
  // Build lookup: YYYY-MM → invoice data
  const invByMonth = {};
  (invoices || []).forEach(inv => { invByMonth[inv.month] = inv; });
  const head = '<thead><tr>' +
    '<th>Miesiąc</th>' +
    '<th title="kWh wyprodukowane">Produkcja</th>' +
    '<th title="kWh sprzedane">Sprzedane</th>' +
    '<th title="kWh autokonsumpcja">Autokons.</th>' +
    '<th title="kWh zakupione w szczycie przedpołudniowym (G12W: cały szczyt; G11: całość)">Szczyt przedpoł.</th>' +
    '<th title="kWh zakupione w szczycie popołudniowym (G13)">Szczyt popoł.</th>' +
    '<th title="kWh zakupione poza szczytem">Poza szczytem</th>' +
    '<th title="PLN/kWh cena zakupu">Cena zakupu</th>' +
    '<th title="PLN/kWh RCEm">RCEm</th>' +
    '<th title="PLN oszczednosci autokonsumpcji">Oszcz. autokons.</th>' +
    '<th title="PLN przychod ze sprzedazy">Przych. sprzedazy</th>' +
    '<th title="PLN efekt baterii: różnica cen ładowania i rozładowania (ujemny nie oznacza straty)">Efekt baterii</th>' +
    '<th title="PLN wobec sprzedaży nadwyżki po RCEm; nie wchodzi do sumy">Korzyść z baterii</th>' +
    '<th title="PLN lacznie w miesiacu">Łącznie mies.</th>' +
    '<th title="PLN kumulatywnie">Kumulatywnie</th>' +
    '<th>ROI</th>' +
    '<th title="udzial autokonsumpcji w zuzyciu">Autarkia</th>' +
    '<th title="koszt zakupu minus przychod sprzedazy">Koszt netto sieci</th>' +
    '<th title="status ceny RCEm">Status RCEm</th>' +
  '</tr></thead>';

  const badgeMap = { ok: 'badge-ok', pending: 'badge-pending', missing: 'badge-missing', confirmed: 'badge-ok', updated: 'badge-updated' };
  const closedBadge = monthClosed
    ? '<span class="badge badge-snap" title="Wartosci zapisane w migawce">migawka</span>'
    : '<span class="badge badge-live" title="Dane z czujnikow na zywo">na zywo</span>';

  const yearTotals = {};
  for (const r of records) {
    const y = r.month_label.substring(0, 4);
    if (!yearTotals[y]) yearTotals[y] = {produced: 0, exported: 0, sc: 0, self_sav: 0, feedin: 0, arbitrage: 0, total: 0, purchase: 0, net_grid: 0, consumed: 0, buy_kwh: [0, 0, 0], buy_count: [0, 0, 0], g11_count: 0};
    const t = yearTotals[y];
    t.produced    += r.produced_kwh          || 0;
    t.exported    += r.exported_kwh          || 0;
    t.sc          += r.self_consumed_kwh     || 0;
    t.self_sav    += r.self_savings          || 0;
    t.feedin      += r.feedin_revenue        || 0;
    t.arbitrage   += r.battery_arbitrage_savings || 0;
    if (r.battery_benefit != null) { t.benefit = (t.benefit || 0) + r.battery_benefit; }
    t.total       += r.month_savings         || 0;
    t.purchase    += r.purchase_cost_pln     || 0;
    t.net_grid    += r.net_grid_cost         || 0;
    t.consumed    += r.consumed_kwh          || 0;
    _purchaseCols(r).cols.forEach((v, i) => {
      if (v != null) { t.buy_kwh[i] += v; t.buy_count[i]++; }
    });
    if (r.tariff === 'G11') t.g11_count++;
  }

  function yearSummaryRow(y) {
    const t = yearTotals[y];
    const suff = t.consumed > 0 ? pct(t.sc / t.consumed * 100) : '—';
    const g11YearBadge = t.g11_count > 0
      ? _zoneBadge('Zawiera ' + t.g11_count + ' mies. taryfy G11 (całodobowa) — suma pierwszej kolumny obejmuje pełne zużycie tych miesięcy', 'G11')
      : '';
    const buyCells = t.buy_kwh.map((v, i) =>
      '<td>' + (t.buy_count[i] > 0 ? kwh(v) + (i === 0 ? g11YearBadge : '') : '—') + '</td>').join('');
    return '<tr class="yr">' +
      '<td>' + y + ' – suma</td>' +
      '<td>' + kwh(t.produced) + '</td>' +
      '<td>' + kwh(t.exported) + '</td>' +
      '<td>' + kwh(t.sc)       + '</td>' +
      buyCells +
      '<td colspan="2">—</td>' +
      '<td>' + pln(t.self_sav,  0) + '</td>' +
      '<td>' + pln(t.feedin,   0) + '</td>' +
      '<td>' + pln(t.arbitrage,0) + '</td>' +
      '<td>' + pln(t.benefit, 0) + '</td>' +
      '<td>' + pln(t.total,    0) + '</td>' +
      '<td colspan="2">—</td>' +
      '<td>' + suff + '</td>' +
      '<td>' + pln(t.net_grid, 0) + '</td>' +
      '<td>—</td>' +
    '</tr>';
  }

  let html = '';
  let lastYear = null;

  for (const r of records) {
    const year = r.month_label.substring(0, 4);
    if (lastYear !== null && year !== lastYear) {
      html += yearSummaryRow(lastYear);
    }
    lastYear = year;

    const cls = r.is_current ? ' class="cur"' : '';
    const st  = r.rcem_status || 'ok';

    // Invoice badge
    const invRec = invByMonth[r.month_key];
    let invBadge = '';
    if (invRec) {
      const warn = invRec.warnings_count > 0 ? ' ⚠' : '';
      const tip = 'Faktura ' + (invRec.invoice_number || invRec.month) +
        (invRec.amount_due != null ? ' • do zapłaty: ' + invRec.amount_due.toFixed(2) + ' zł' : '') +
        (invRec.deposit_used != null ? ' • depozyt: ' + invRec.deposit_used.toFixed(2) + ' zł' : '') +
        (invRec.warnings_count > 0 ? ' • ostrzeżenia: ' + invRec.warnings_count : '');
      const ico = invRec.reconciled ? '📄✓' : '📄…';
      const col = invRec.reconciled ? '#27ae60' : '#e67e22';
      invBadge = ' <span title="' + tip.replace(/"/g, '&quot;') + '" style="font-size:11px;cursor:help;color:' + col + '">' + ico + warn + '</span>';
    }

    // v0.27.0: badge alertu „poniżej oczekiwań" dla ostatniego zamkniętego miesiąca
    let underBadge = '';
    if (_lastSummary && _lastSummary.underperformance_flag === 'uwaga') {
      // underperformance_pct not in summary per-month — just use global last closed ym
      // but we compare month_key to find the flagged month
      const ym = _lastSummary.underperformance_last_closed_ym;
      if (!ym || ym === r.month_key) {
        const dev = _lastSummary.underperformance_pct;
        const tip = 'Produkcja ' + (dev != null ? dev.toFixed(1) + '% ' : '') +
                    'poniżej oczekiwania sezonowego — sprawdź zabrudzenie / uszkodzenie paneli';
        underBadge = ' <span class="badge badge-uwaga" title="' + tip + '" style="cursor:help">⚠ poniżej</span>';
      }
    }
    const monthLabel = r.month_label + invBadge + underBadge;

    const producedCell = r.is_current && r.projected_month_kwh != null
      ? kwh(r.produced_kwh) + '<br><span class="proj-hint">→ ' + kwh(r.projected_month_kwh) + ' proj.</span>'
      : kwh(r.produced_kwh);

    const autarkia = r.self_sufficiency_pct != null ? pct(r.self_sufficiency_pct) : '—';

    const buy = _purchaseCols(r);
    const buyCells = buy.cols.map((v, i) =>
      '<td>' + (v != null ? kwh(v) + (i === 0 ? buy.badge : '') : '—') + '</td>').join('');

    html += '<tr' + cls + '>' +
      '<td>' + monthLabel + '</td>' +
      '<td>' + producedCell + '</td>' +
      '<td>' + kwh(r.exported_kwh) + '</td>' +
      '<td>' + kwh(r.self_consumed_kwh) + '</td>' +
      buyCells +
      '<td>' + price(r.buy_price) + '</td>' +
      '<td>' + feedinPriceCell(r) + '</td>' +
      '<td>' + pln(r.self_savings, 2) + '</td>' +
      '<td>' + pln(r.feedin_revenue, 2) + '</td>' +
      '<td>' + pln(r.battery_arbitrage_savings, 2) + '</td>' +
      '<td>' + pln(r.battery_benefit, 2) + '</td>' +
      '<td>' + pln(r.month_savings, 2) + '</td>' +
      '<td>' + pln(r.cumulative_return) + '</td>' +
      '<td>' + pct(r.roi_pct) + '</td>' +
      '<td>' + autarkia + '</td>' +
      '<td>' + pln(r.net_grid_cost, 2) + '</td>' +
      '<td><span class="badge ' + (badgeMap[st]||'badge-ok') + '">' + st + '</span></td>' +
    '</tr>';
  }
  if (lastYear !== null) html += yearSummaryRow(lastYear);

  document.getElementById('histTbl').innerHTML  = head + '<tbody>' + html + '</tbody>';
  document.getElementById('histFoot').textContent = records.length + ' miesiecy danych';
  renderBalanceDiagnostics(records);
}

/* -- 0.35.3: diagnostyka rozjazdu rodzin produkcji (balance.py) --
   Informacyjna tabela dla miesiecy, dla ktorych zebrano cross_family_produced_kwh
   (rodzina inverter_total_yield). Miesiace rozliczone fakturą są oznaczone —
   dla nich rozjazd nigdy nie jest naprawiany (faktura jest ostateczna), więc
   pokazujemy go, ale bez żadnego badge'a alarmowego. */
function renderBalanceDiagnostics(records) {
  const rows = records.filter(r => r.cross_family_produced_kwh != null);
  const wrap = document.getElementById('balanceDiagWrap');
  if (!rows.length) { wrap.style.display = 'none'; return; }
  wrap.style.display = '';

  const head = '<thead><tr>' +
    '<th>Miesiąc</th>' +
    '<th title="produced_kwh — rodzina Energy Dashboard (sensor.energy_pv)">Produkcja (Dashboard)</th>' +
    '<th title="cross_family_produced_kwh — rodzina inverter_total_yield">Produkcja (Falownik)</th>' +
    '<th>Δ kWh</th>' +
    '<th>Δ %</th>' +
    '<th>Status</th>' +
  '</tr></thead>';

  let html = '';
  for (const r of rows) {
    const produced = r.produced_kwh || 0;
    const cross = r.cross_family_produced_kwh;
    const diffKwh = r.balance_residual_kwh != null ? r.balance_residual_kwh : Math.abs(produced - cross);
    const diffPct = produced > 0 ? Math.abs(produced - cross) / produced * 100 : 0;
    const status = r.balance_reconciled
      ? '<span class="badge badge-ok" title="Miesiąc rozliczony fakturą — rozjazd jest wyłącznie diagnostyką, nigdy nie jest korygowany">faktura ostateczna</span>'
      : '<span class="badge badge-ok" title="Normalny rozjazd między dwoma niezależnymi licznikami produkcji">na żywo</span>';
    html += '<tr>' +
      '<td>' + r.month_label + '</td>' +
      '<td>' + kwh(produced) + '</td>' +
      '<td>' + kwh(cross) + '</td>' +
      '<td>' + kwh(diffKwh) + '</td>' +
      '<td>' + pct(diffPct) + '</td>' +
      '<td>' + status + '</td>' +
    '</tr>';
  }
  document.getElementById('balanceDiagTbl').innerHTML = head + '<tbody>' + html + '</tbody>';
}

/* -- Predictions table -- */
function renderPredTable(predictions, summary, window) {
  if (!predictions.length) {
    document.getElementById('predTbl').innerHTML =
      '<tbody><tr><td colspan="5" style="padding:24px;text-align:center;color:#718096">Brak danych do prognozy.</td></tr></tbody>';
    document.getElementById('predFoot').textContent = '';
  } else {
    const postPb = predictions[0].post_payback === true;
    const head = '<thead><tr>' +
      '<th>Miesiac</th>' +
      '<th>Proj. oszczednosci</th>' +
      (postPb ? '<th>Zysk netto</th>' : '<th>Kumulatywnie</th><th>Pozostalo</th>') +
      '<th>ROI</th>' +
    '</tr></thead>';

    const rows = predictions.map((p, i) => {
      if (postPb) {
        return '<tr>' +
          '<td>' + p.month_label + '</td>' +
          '<td>' + pln(p.projected_savings, 2) + '</td>' +
          '<td>' + pln(p.net_profit) + '</td>' +
          '<td>' + pct(p.roi_pct) + '</td>' +
        '</tr>';
      }
      const isPb = p.remaining <= 0 && (i === 0 || predictions[i-1].remaining > 0);
      const cls  = isPb ? ' class="pb"' : '';
      return '<tr' + cls + '>' +
        '<td>' + p.month_label + (isPb ? ' 🎉' : '') + '</td>' +
        '<td>' + pln(p.projected_savings, 2) + '</td>' +
        '<td>' + pln(p.cumulative_return) + '</td>' +
        '<td>' + pln(Math.max(0, p.remaining)) + '</td>' +
        '<td>' + pct(p.roi_pct) + '</td>' +
      '</tr>';
    }).join('');

    document.getElementById('predTbl').innerHTML  = head + '<tbody>' + rows + '</tbody>';
    document.getElementById('predFoot').textContent = postPb
      ? 'Prognoza zysku po splacie – srednia z ost. ' + window + ' mies.'
      : 'Prognoza oparta na sredniej z ostatnich ' + window + ' pelnych miesiecy';
  }

  /* Seasonal P10/P50/P90 confidence table */
  const sw = document.getElementById('sensiWrap');
  const hasConf = summary && (summary.payback_date_p10 || summary.payback_date_seasonal || summary.payback_date_p90);
  if (!hasConf) { sw.style.display = 'none'; return; }
  sw.style.display = '';
  const sHead = '<caption>Sezonowe przedziały pewności daty spłaty</caption>' +
    '<thead><tr><th>Scenariusz</th><th>Prognozowana data splaty</th></tr></thead>';
  const confRows = [
    ['Optymistyczny (P10)', summary.payback_date_p10],
    ['Bazowy (P50)',        summary.payback_date_seasonal || summary.payback_date],
    ['Pesymistyczny (P90)', summary.payback_date_p90],
  ].map(([label, d], i) => {
    const cls = i === 1 ? ' class="base"' : '';
    return '<tr' + cls + '><td>' + label + '</td><td>' + (d ? d.slice(0,7) : 'już spłacone') + '</td></tr>';
  }).join('');
  document.getElementById('sensiTbl').innerHTML = sHead + '<tbody>' + confRows + '</tbody>';
}

/* -- Year-over-year table -- */
function renderYearsTable(records, systemKwp) {
  const yearMap = {};
  for (const r of records) {
    const y = r.month_label.substring(0, 4);
    if (!yearMap[y]) yearMap[y] = {
      produced: 0, exported: 0, sc: 0, consumed: 0, purchased: 0,
      self_sav: 0, feedin: 0, arbitrage: 0, purchase_cost: 0, net_grid: 0,
      buy_price_sum: 0, buy_price_n: 0, feedin_price_sum: 0, feedin_price_n: 0, months: 0,
      byMonth: {},
    };
    const t = yearMap[y];
    if (r.month_key) {
      const mNum = r.month_key.slice(5, 7);
      t.byMonth[mNum] = {
        produced: r.produced_kwh || 0,
        savings: (r.self_savings || 0) + (r.feedin_revenue || 0) + (r.battery_arbitrage_savings || 0),
      };
    }
    t.produced      += r.produced_kwh      || 0;
    t.exported      += r.exported_kwh      || 0;
    t.sc            += r.self_consumed_kwh || 0;
    t.consumed      += r.consumed_kwh      || 0;
    t.self_sav      += r.self_savings      || 0;
    t.feedin        += r.feedin_revenue    || 0;
    t.arbitrage     += r.battery_arbitrage_savings || 0;
    t.purchase_cost += r.purchase_cost_pln || 0;
    t.net_grid      += r.net_grid_cost     || 0;
    if (r.buy_price    != null) { t.buy_price_sum    += r.buy_price;    t.buy_price_n++;    }
    if (r.feedin_price != null) { t.feedin_price_sum += r.feedin_price; t.feedin_price_n++; }
    t.months += 1;
  }

  const years = Object.keys(yearMap).sort();
  const hasArbitrage = years.some(y => yearMap[y].arbitrage !== 0);

  const fullYears = years.filter(y => yearMap[y].months === 12);
  let bestY = null, worstY = null;
  if (fullYears.length > 1) {
    bestY  = fullYears.reduce((a, b) => yearMap[a].produced > yearMap[b].produced ? a : b);
    worstY = fullYears.reduce((a, b) => yearMap[a].produced < yearMap[b].produced ? a : b);
  }

  // r/r: porównanie z poprzednim rokiem na bazie TYCH SAMYCH miesięcy
  // (rok częściowy porównywany jest z tym samym wycinkiem roku poprzedniego)
  function yoy(y, field) {
    const prev = yearMap[String(Number(y) - 1)];
    if (!prev) return null;
    let cur = 0, base = 0, n = 0;
    for (const m of Object.keys(yearMap[y].byMonth)) {
      if (prev.byMonth[m] == null) continue;
      cur  += yearMap[y].byMonth[m][field];
      base += prev.byMonth[m][field];
      n++;
    }
    return (n > 0 && base > 0) ? (cur / base - 1) * 100 : null;
  }
  function yoyCell(v) {
    if (v == null) return '<td style="color:var(--muted)">—</td>';
    const col = v >= 0 ? '#16a34a' : '#dc2626';
    const arr = v >= 0 ? '▲' : '▼';
    return '<td style="color:' + col + '">' + arr + ' ' + fmt(Math.abs(v), 1, '%') + '</td>';
  }

  const head = '<thead><tr>' +
    '<th>Rok</th>' +
    '<th>Produkcja</th>' +
    '<th>Prod. r/r</th>' +
    '<th>Oszcz. r/r</th>' +
    '<th>Uzysk (kWh/kWp)</th>' +
    '<th>Autokons.</th>' +
    '<th>Sprzedane</th>' +
    '<th>Autarkia %</th>' +
    '<th>Oszcz. autokons.</th>' +
    '<th>Przych. sprzedazy</th>' +
    (hasArbitrage ? '<th>Efekt baterii</th>' : '') +
    '<th>Lacznie oszcz.</th>' +
    '<th>Sr. cena zakupu</th>' +
    '<th>Sr. RCEm</th>' +
    '<th>Zakup energii</th>' +
    '<th>Koszt netto sieci</th>' +
    '<th>Mies.</th>' +
  '</tr></thead>';

  const rows = years.map(y => {
    const t = yearMap[y];
    const kwhKwp   = systemKwp > 0 ? Math.round(t.produced / systemKwp) : '—';
    const suff     = t.consumed > 0 ? pct(t.sc / t.consumed * 100) : '—';
    const avgBuy   = t.buy_price_n    > 0 ? (t.buy_price_sum    / t.buy_price_n).toFixed(4)    + ' zl' : '—';
    const avgRcem  = t.feedin_price_n > 0 ? (t.feedin_price_sum / t.feedin_price_n).toFixed(4) + ' zl' : '—';
    const total    = t.self_sav + t.feedin + t.arbitrage;
    let note = '';
    if (y === bestY)  note = ' ⬆️';
    if (y === worstY) note = ' ⬇️';
    const partial = t.months < 12 ? ' <span style="font-size:10px;color:var(--muted)">(' + t.months + ' mies.)</span>' : '';
    return '<tr>' +
      '<td>' + y + note + partial + '</td>' +
      '<td>' + kwh(t.produced) + '</td>' +
      yoyCell(yoy(y, 'produced')) +
      yoyCell(yoy(y, 'savings')) +
      '<td>' + kwhKwp + '</td>' +
      '<td>' + kwh(t.sc) + '</td>' +
      '<td>' + kwh(t.exported) + '</td>' +
      '<td>' + suff + '</td>' +
      '<td>' + pln(t.self_sav, 0) + '</td>' +
      '<td>' + pln(t.feedin, 0) + '</td>' +
      (hasArbitrage ? '<td>' + (t.arbitrage !== 0 ? pln(t.arbitrage, 0) : '—') + '</td>' : '') +
      '<td><strong>' + pln(total, 0) + '</strong></td>' +
      '<td style="color:var(--muted)">' + avgBuy + '</td>' +
      '<td style="color:var(--muted)">' + avgRcem + '</td>' +
      '<td>' + pln(t.purchase_cost, 0) + '</td>' +
      '<td>' + pln(t.net_grid, 0) + '</td>' +
      '<td style="color:var(--muted)">' + t.months + '</td>' +
    '</tr>';
  }).join('');

  document.getElementById('yearsTbl').innerHTML = head + '<tbody>' + rows + '</tbody>';
  document.getElementById('yearsFoot').textContent =
    years.length + ' lat danych' + (fullYears.length > 1 ? '; strzalki = najlepsza/najgorsza produkcja (pelne lata)' : '');
}

/* -- RCE vs RCEm tab -- */
function renderRceTab(rc) {
  const s = rc.summary || {};
  const months = rc.months || [];
  document.getElementById('rceWarning').style.display = (s.n_months || 0) < 3 ? '' : 'none';

  const recCls = s.recommendation === 'ROZWAŻ RCE' ? 'c-green'
               : s.recommendation === 'ZOSTAŃ PRZY RCEm' ? 'c-blue' : '';
  const cards = [
    { lbl: 'Rekomendacja', val: s.recommendation || '—', sub: s.recommendation_reason || '', cls: recCls },
    { lbl: 'Śr. różnica / mies.', val: pln(s.avg_monthly_diff_pln, 2), sub: 'RCE godzinowa − RCEm', cls: (s.avg_monthly_diff_pln || 0) > 0 ? 'c-green' : '' },
    { lbl: 'Suma różnic', val: pln(s.total_diff_pln, 2), sub: (s.n_months || 0) + ' rozliczonych mies.' },
    { lbl: 'Miesiące na plus', val: (s.months_rce_better || 0) + '/' + (s.n_months || 0), sub: fmt(s.pct_rce_better, 0, '%') + ' czasu RCE lepsza' },
    s.neg_kwh_total != null ? { lbl: 'Eksport w godz. z ceną ujemną', val: kwh(s.neg_kwh_total),
      sub: fmt(s.neg_share_pct_total, 1, '%') + ' eksportu • reguła "ujemna → 0 zł" chroni ' + pln(s.neg_saved_pln_total, 2),
      cls: (s.neg_share_pct_total || 0) > 5 ? '' : 'c-green' } : null,
  ].filter(Boolean);

  // v0.33.0: druga karta doradcy — z uwzględnieniem wyższego limitu zwrotu
  // depozytu (30% RCE vs 20% RCEm). Osobna karta, nie podmienia rekomendacji
  // powyżej opartej wyłącznie na różnicy przychodu.
  const adv = rc.advisor;
  const advCards = adv ? [
    { lbl: 'Rekomendacja z uwzgl. depozytu', val: adv.recommendation || '—', sub: adv.recommendation_reason || '',
      cls: adv.recommendation === 'ROZWAŻ RCE' ? 'c-green' : adv.recommendation === 'ZOSTAŃ PRZY RCEm' ? 'c-blue' : '' },
    { lbl: 'Efekt depozytu (limit 30% vs 20%)', val: pln(adv.deposit_refund_delta_annual_pln, 2), sub: 'rocznie, dodatkowy zwrot przy RCE' },
    { lbl: 'Łącznie / mies. (przychód + depozyt)', val: pln(adv.combined_avg_monthly_pln, 2), sub: 'różnica + 1/12 efektu depozytu',
      cls: (adv.combined_avg_monthly_pln || 0) > 0 ? 'c-green' : '' },
  ] : [];
  document.getElementById('rceAdvisorCards').innerHTML = advCards.length ? advCards.map(c =>
    '<div class="card ' + (c.cls || '') + '">' +
      '<div class="lbl">' + c.lbl + '</div>' +
      '<div class="val">' + c.val + '</div>' +
      (c.sub ? '<div class="sub">' + c.sub + '</div>' : '') +
    '</div>'
  ).join('') : '';
  document.getElementById('rceKpiCards').innerHTML = cards.map(c =>
    '<div class="card ' + (c.cls || '') + '">' +
      '<div class="lbl">' + c.lbl + '</div>' +
      '<div class="val">' + c.val + '</div>' +
      (c.sub ? '<div class="sub">' + c.sub + '</div>' : '') +
    '</div>'
  ).join('');

  // Wykres: przychód RCEm vs RCE godzinowa
  const lbls = months.map(m => m.month_label + (m.rcem_estimated ? ' *' : ''));
  if (_rceCmpChart) _rceCmpChart.destroy();
  _rceCmpChart = new Chart(document.getElementById('rceCmpChart'), {
    type: 'bar',
    data: {
      labels: lbls,
      datasets: [
        { label: 'RCEm (faktyczne)', data: months.map(m => m.revenue_rcem_pln), backgroundColor: '#94a3b8' },
        { label: 'RCE godzinowa (symulacja)', data: months.map(m => m.revenue_rce_pln), backgroundColor: '#2563eb' },
      ],
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      plugins: { legend: { position: 'bottom' } },
      scales: { y: { beginAtZero: true, title: { display: true, text: 'zł' } } },
    },
  });

  // Tabela miesięczna
  const head = '<thead><tr>' +
    '<th>Miesiąc</th><th>Eksport (kWh)</th><th>Pokrycie</th>' +
    '<th>Cena RCEm</th><th>Śr. RCE ważona</th>' +
    '<th>Przychód RCEm</th><th>Przychód RCE</th><th>Różnica</th>' +
    '<th>Godz. ujemne</th>' +
  '</tr></thead>';
  const rows = months.map(m => {
    const diffCol = m.diff_pln == null ? 'var(--muted)' : (m.diff_pln >= 0 ? '#16a34a' : '#dc2626');
    const est = m.rcem_estimated ? ' <span style="font-size:10px;color:var(--muted)">(szac.)</span>' : '';
    const covWarn = m.coverage_pct < 95 ? ' style="color:#dc2626"' : '';
    const negCell = m.neg_kwh == null ? '—'
      : (m.neg_kwh > 0
         ? '<span style="color:#dc2626">' + kwh(m.neg_kwh) + ' (' + fmt(m.neg_share_pct, 1, '%') + ')</span>'
         : '<span style="color:var(--muted)">0</span>');
    return '<tr>' +
      '<td>' + m.month_label + est + '</td>' +
      '<td>' + kwh(m.matched_kwh) + '</td>' +
      '<td' + covWarn + '>' + fmt(m.coverage_pct, 0, '%') + '</td>' +
      '<td>' + price(m.rcem_price_pln_kwh) + '</td>' +
      '<td>' + price(m.rce_weighted_price_pln_kwh) + '</td>' +
      '<td>' + pln(m.revenue_rcem_pln, 2) + '</td>' +
      '<td>' + pln(m.revenue_rce_pln, 2) + '</td>' +
      '<td style="color:' + diffCol + ';font-weight:600">' + pln(m.diff_pln, 2) + '</td>' +
      '<td>' + negCell + '</td>' +
    '</tr>';
  }).join('');
  document.getElementById('rceTbl').innerHTML = head + '<tbody>' + rows + '</tbody>';
  document.getElementById('rceFoot').textContent =
    (s.note || '') + ' * = RCEm jeszcze nieopublikowana (szacunek wg ostatniej znanej).';

  _lastRceMonths = months;
  renderRceHeatmap(months);
}

/* ─────────────────────────────────────────────────────────────
   v0.37.0/0.38.0 — kafel "Rok do roku" (MTD/YTD, wyścig)
   ───────────────────────────────────────────────────────────── */

const _YOY_EFFECT_LABELS = {
  production: 'Produkcja (pogoda)', self_consumption: 'Autokonsumpcja',
  buy_price: 'Cena zakupu', feedin_price: 'Cena RCEm', arbitrage: 'Efekt baterii',
};
const _YOY_EFFECT_ORDER = ['production', 'self_consumption', 'buy_price', 'feedin_price', 'arbitrage'];
const _YOY_METHOD_LABELS = { estimate: 'Szacunek RCE', prior_year: 'RCEm rok temu' };
const _YOY_MONTHS = ['Sty','Lut','Mar','Kwi','Maj','Cze','Lip','Sie','Wrz','Paź','Lis','Gru'];

function yoyEffectsHtml(effects) {
  if (!effects) return '<div class="yoy-effects-empty">Brak pełnych danych do rozbicia przyczyn</div>';
  return '<div class="yoy-effects">' + _YOY_EFFECT_ORDER.map(k => {
    const v = effects[k] || 0;
    const cls = v >= 0 ? 'yoy-pos' : 'yoy-neg';
    const sign = v >= 0 ? '+' : '−';
    return '<div class="yoy-effect-row"><span>' + _YOY_EFFECT_LABELS[k] + '</span>' +
      '<span class="' + cls + '">' + sign + pln(Math.abs(v), 0) + '</span></div>';
  }).join('') + '</div>';
}

/* Δ + strzałka, kolor wg korzystności (lowerBetter=true → spadek jest zielony) */
function yoyDeltaBadge(cur, prev, lowerBetter) {
  if (cur == null || prev == null) return '<span style="color:var(--muted)">—</span>';
  const delta = cur - prev;
  if (Math.abs(delta) < 1e-9) return '<span style="color:var(--muted)">bez zmian</span>';
  const good = lowerBetter ? delta < 0 : delta > 0;
  const arrow = delta > 0 ? '▲' : '▼';
  const pctD = prev !== 0 ? Math.abs(delta / prev * 100) : null;
  return '<span class="' + (good ? 'yoy-pos' : 'yoy-neg') + '">' + arrow +
    (pctD != null ? ' ' + fmt(pctD, 1, '%') : '') + '</span>';
}

function yoyYtdTableHtml(ytd) {
  const rows = [
    ['Oszczędności',       ytd.cur.savings_pln,               ytd.prev.savings_pln,               pln,  false],
    ['Koszt netto sieci',  ytd.cur.net_grid_cost_pln,          ytd.prev.net_grid_cost_pln,          pln,  true],
    ['Produkcja',          ytd.cur.produced_kwh,               ytd.prev.produced_kwh,               kwh,  false],
    ['Zużycie',            ytd.cur.consumed_kwh,               ytd.prev.consumed_kwh,               kwh,  true],
    ['Autokonsumpcja',     ytd.cur.self_consumption_rate_pct,  ytd.prev.self_consumption_rate_pct,  pct,  false],
  ];
  const body = rows.map(([label, cur, prev, f, lowerBetter]) => {
    const delta = (cur != null && prev != null) ? cur - prev : null;
    const good  = delta == null ? null : (lowerBetter ? delta < 0 : delta > 0);
    const cls   = delta == null || Math.abs(delta) < 1e-9 ? '' : (good ? 'yoy-pos' : 'yoy-neg');
    const arrow = delta == null ? '' : (Math.abs(delta) < 1e-9 ? '' : (delta > 0 ? '▲ ' : '▼ '));
    const deltaTxt = delta == null ? '—' : (arrow || 'bez zmian ') + f(Math.abs(delta));
    return '<tr><td>' + label + '</td><td>' + f(cur) + '</td><td style="color:var(--muted)">' + f(prev) +
      '</td><td class="' + cls + '">' + deltaTxt + '</td></tr>';
  }).join('');
  return '<div class="tbl-wrap" style="max-height:none"><table><thead><tr><th>' + ytd.label +
    '</th><th>Ten rok</th><th>Rok temu</th><th>Δ</th></tr></thead><tbody>' + body + '</tbody></table></div>';
}

function yoyPaceHtml(projection) {
  if (!projection) return '';
  const up = projection.gap_savings_pln >= 0;
  return '<div class="yoy-pace">Tempo: rok ~' + pln(projection.savings_pln) +
    ' <span style="color:var(--muted)">(rok temu: ' + pln(projection.prev_full_savings_pln) + ')</span> — ' +
    '<span class="' + (up ? 'yoy-pos' : 'yoy-neg') + '">' + (up ? '▲ ' : '▼ ') +
    pln(Math.abs(projection.gap_savings_pln)) + '</span></div>';
}

function yoyFlagsHtml(flags, method) {
  if (!flags) return '';
  if (method === 'estimate') {
    const cf = flags.correction_factor;
    return '<div class="yoy-flag">Cena RCEm: szacunek' +
      (cf != null ? ' (skorygowany ×' + cf + ' z ' + flags.n_trailing_months + ' mies.)' : ' (surowy — za mało danych do korekty)') +
      ' — orientacyjnie ±15%</div>';
  }
  if (method === 'prior_year') {
    return flags.unavailable
      ? '<div class="yoy-flag yoy-flag-warn">Brak RCEm sprzed roku dla tego miesiąca</div>'
      : '<div class="yoy-flag">Cena RCEm: z tego samego miesiąca rok wcześniej — empirycznie mniej dokładne niż szacunek</div>';
  }
  return '';
}

function yoyMethodToggleHtml(methods, active) {
  return methods.map(m =>
    '<button class="yoy-method-btn' + (m === active ? ' active' : '') + '" onclick="setYoyMethod(\'' + m + '\')">' +
    (_YOY_METHOD_LABELS[m] || m) + '</button>'
  ).join('');
}

function renderYoyTile(yoyData) {
  const wrap = document.getElementById('yoyTile');
  _lastYoy = yoyData;
  if (!yoyData) { wrap.style.display = 'none'; return; }
  wrap.style.display = '';
  if (!yoyData.methods.includes(_yoyMethod)) _yoyMethod = yoyData.method_default;

  document.getElementById('yoyAsOf').textContent = 'stan: ' + yoyData.as_of;
  document.getElementById('yoyMethodToggle').innerHTML = yoyMethodToggleHtml(yoyData.methods, _yoyMethod);

  const mtd = yoyData.mtd[_yoyMethod];
  const ytd = yoyData.ytd[_yoyMethod];
  const projection = yoyData.projection[_yoyMethod];
  const mtdUp = mtd.delta_savings_pln >= 0;

  const mtdHtml =
    '<div class="yoy-col">' +
      '<div class="yoy-col-title">' + mtd.label + '</div>' +
      '<div class="yoy-headline">' + pln(mtd.cur.savings_pln) +
        ' <span class="yoy-vs">vs ' + pln(mtd.prev.savings_pln) + '</span></div>' +
      '<div class="yoy-delta ' + (mtdUp ? 'yoy-pos' : 'yoy-neg') + '">' + (mtdUp ? '▲ ' : '▼ ') +
        pln(Math.abs(mtd.delta_savings_pln)) + ' (' + fmt(Math.abs(mtd.delta_savings_pct), 1, '%') + ')</div>' +
      '<div class="yoy-why-label">Dlaczego:</div>' +
      yoyEffectsHtml(mtd.effects) +
      '<div class="yoy-context">Produkcja ' + kwh(mtd.cur.produced_kwh) + ' ' +
        yoyDeltaBadge(mtd.cur.produced_kwh, mtd.prev.produced_kwh, false) +
        ' &middot; Zużycie ' + kwh(mtd.cur.consumed_kwh) + ' ' +
        yoyDeltaBadge(mtd.cur.consumed_kwh, mtd.prev.consumed_kwh, true) +
        ' &middot; Autokons. ' + fmt(mtd.cur.self_consumption_rate_pct, 1, '%') + '</div>' +
      yoyFlagsHtml(mtd.flags, _yoyMethod) +
    '</div>';

  const ytdHtml =
    '<div class="yoy-col">' +
      '<div class="yoy-col-title">Od początku roku</div>' +
      yoyYtdTableHtml(ytd) +
      yoyPaceHtml(projection) +
      (ytd.flags && ytd.flags.unpaired_months && ytd.flags.unpaired_months.length
        ? '<div class="yoy-flag">Bez pary rok temu: ' + ytd.flags.unpaired_months.join(', ') + '</div>' : '') +
      (ytd.effects
        ? '<details class="yoy-why"><summary>Dlaczego? (rozbicie YTD)</summary>' + yoyEffectsHtml(ytd.effects) + '</details>'
        : '') +
    '</div>';

  document.getElementById('yoyGrid').innerHTML = mtdHtml + ytdHtml;
  redrawYoyRace();
}

function setYoyMethod(method) {
  _yoyMethod = method;
  if (_lastYoy) renderYoyTile(_lastYoy);
}

function redrawYoyRace() {
  if (!_lastYoy) return;
  const sel = document.getElementById('yoyRaceMetric');
  const metric = sel ? sel.value : 'savings_pln';
  const race = _lastYoy.race;
  const isMoney = metric !== 'produced_kwh';
  const fmtY = v => isMoney ? v.toLocaleString('pl-PL', {maximumFractionDigits: 0}) + ' zl'
                            : v.toLocaleString('pl-PL', {maximumFractionDigits: 0}) + ' kWh';

  const curClosed = race.cur_closed[metric] || [];
  const todayEntry = race.cur_today[_yoyMethod];
  const todayPoint = todayEntry ? todayEntry[metric] : null;
  const curData = curClosed.slice();
  while (curData.length < 12) curData.push(null);
  const todayIdx = curClosed.length;
  if (todayPoint != null && todayIdx < 12) curData[todayIdx] = todayPoint;

  const ctx = document.getElementById('yoyRaceChart');
  if (!ctx) return;
  if (_yoyChart) _yoyChart.destroy();
  _yoyChart = new Chart(ctx.getContext('2d'), {
    type: 'line',
    data: {
      labels: _YOY_MONTHS,
      datasets: [
        {
          label: race.cur_year + ' (do dziś)', data: curData, borderColor: '#2563eb',
          backgroundColor: 'rgba(37,99,235,.08)', spanGaps: false, tension: .25,
          pointRadius: c => c.dataIndex === todayIdx ? 5 : 2,
          pointBackgroundColor: '#2563eb',
        },
        {
          label: String(race.prev_year), data: race.prev[metric] || [], borderColor: '#94a3b8',
          borderDash: [5, 4], tension: .25, pointRadius: 2,
        },
      ],
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      plugins: {
        legend: { position: 'top', labels: { boxWidth: 12, font: { size: 11 } } },
        tooltip: { callbacks: { label: c => c.dataset.label + ': ' + fmtY(c.raw) } },
      },
      scales: { y: { ticks: { callback: v => fmtY(v), font: { size: 10 } } } },
    },
  });
}

/* ─────────────────────────────────────────────────────────────
   v0.17.0 — nowe wykresy
   ───────────────────────────────────────────────────────────── */

/* Wachlarz spłaty: historia + prognoza P50 z pasmem P10–P90 */
function renderFanChart(records, predictions, gross, netInvestment) {
  const ctx = document.getElementById('fanChart');
  if (!ctx) return;
  const histLbls = records.map(r => r.month_label);
  const histVals = records.map(r => r.cumulative_return);
  const preds = (predictions || []).filter(p => p.cumulative_return != null);
  const allLbls = [...histLbls, ...preds.map(p => p.month_label)];
  const nullsH = preds.map(() => null);
  const nullsP = histLbls.map(() => null);
  const bridge = histVals.length ? histVals[histVals.length - 1] : null;
  const mk = vals => { const a = [...nullsP]; if (a.length) a[a.length-1] = bridge; return [...a, ...vals]; };

  const datasets = [
    { label: 'Zwrot (historia)', data: [...histVals, ...nullsH], borderColor: '#2563eb', backgroundColor: 'rgba(37,99,235,.06)', fill: true, tension: .3, pointRadius: 0 },
    { label: 'P50 (sezonowa)', data: mk(preds.map(p => p.cumulative_return)), borderColor: '#2563eb', borderDash: [6,4], fill: false, tension: .3, pointRadius: 0 },
    { label: 'Szybciej (P10)', data: mk(preds.map(p => p.cumulative_fast)), borderColor: 'rgba(22,163,74,.45)', backgroundColor: 'rgba(37,99,235,.12)', fill: '+1', tension: .3, pointRadius: 0, borderWidth: 1 },
    { label: 'Wolniej (P90)', data: mk(preds.map(p => p.cumulative_slow)), borderColor: 'rgba(220,38,38,.45)', fill: false, tension: .3, pointRadius: 0, borderWidth: 1 },
    { label: 'Inwestycja brutto', data: allLbls.map(() => gross), borderColor: '#dc2626', borderDash: [4,4], fill: false, pointRadius: 0 },
  ];
  if (netInvestment != null)
    datasets.push({ label: 'Inwestycja netto', data: allLbls.map(() => netInvestment), borderColor: '#16a34a', borderDash: [4,4], fill: false, pointRadius: 0 });

  if (_fanChart) _fanChart.destroy();
  _fanChart = new Chart(ctx, {
    type: 'line',
    data: { labels: allLbls, datasets },
    options: {
      responsive: true, maintainAspectRatio: false,
      interaction: { mode: 'index', intersect: false },
      plugins: {
        legend: { position: 'top', labels: { boxWidth: 12, font: { size: 11 } } },
        tooltip: { callbacks: { label: c => c.raw == null ? null : c.dataset.label + ': ' + Number(c.raw).toLocaleString('pl-PL', {maximumFractionDigits: 0}) + ' zl' } },
      },
      scales: {
        x: { ticks: { maxTicksLimit: 24, font: { size: 10 }, maxRotation: 45 } },
        y: { ticks: { callback: v => (v/1000).toFixed(0) + 'k zl', font: { size: 10 } } },
      },
    },
  });
}

/* Oszczędności nominalne vs realne (deflator CPI z backendu) */
function renderCpiRealChart(records) {
  const ctx = document.getElementById('cpiRealChart');
  if (!ctx) return;
  const withSav = records.filter(r => (r.month_savings || 0) !== 0);
  const labels = withSav.map(r => r.month_label);
  let cumN = 0, cumR = 0;
  const nominal = withSav.map(r => { cumN += r.month_savings || 0; return Math.round(cumN); });
  const real    = withSav.map(r => { cumR += (r.month_savings || 0) / (r.cpi_deflator || 1); return Math.round(cumR); });
  if (_cpiRealChart) _cpiRealChart.destroy();
  _cpiRealChart = new Chart(ctx, {
    type: 'line',
    data: { labels, datasets: [
      { label: 'Nominalne (zł)', data: nominal, borderColor: '#2563eb', fill: false, tension: .3, pointRadius: 0 },
      { label: 'Realne (zł z daty uruchomienia, CPI GUS)', data: real, borderColor: '#b45309', borderDash: [5,3], fill: false, tension: .3, pointRadius: 0 },
    ]},
    options: {
      responsive: true, maintainAspectRatio: false,
      interaction: { mode: 'index', intersect: false },
      plugins: { legend: { position: 'top', labels: { boxWidth: 12, font: { size: 11 } } } },
      scales: {
        x: { ticks: { maxTicksLimit: 24, font: { size: 9 }, maxRotation: 45 } },
        y: { ticks: { callback: v => v.toLocaleString('pl-PL') + ' zl', font: { size: 10 } } },
      },
    },
  });
}

// Koszty wymiany z podsumowania → "RRRR −kwota, RRRR −kwota".
function _replList(list) {
  return list.map(r => r.year + ' −' + pln(r.cost)).join(', ');
}

/* v0.33.0: Prognoza wieloletnia — skumulowany zwrot P10/P50/P90 do końca żywotności */
function renderForecastTab(lf, summary) {
  const ctx = document.getElementById('forecastChart');
  if (!ctx) return;
  const cards = document.getElementById('forecastKpiCards');
  const years = (lf && lf.years) || [];
  if (!years.length) {
    if (cards) cards.innerHTML = '<div class="card"><div class="lbl">Prognoza wieloletnia</div><div class="val">—</div>' +
      '<div class="sub">za mało danych — brak ustalonej daty uruchomienia</div></div>';
    if (_forecastChart) { _forecastChart.destroy(); _forecastChart = null; }
    return;
  }
  const last = years[years.length - 1];
  const repl = (summary && summary.replacements_applied) || [];
  if (cards) {
    const kpis = [
      { lbl: 'Horyzont prognozy', val: (lf.asset_lifetime_years || years.length) + ' lat', sub: years[0].calendar_year + '–' + last.calendar_year },
      { lbl: 'Zwrot skumulowany P50 (koniec horyzontu)', val: pln(last.cumulative_return_p50), sub: 'ROI ' + pct(last.cumulative_roi_pct_p50) + (repl.length ? ' · po kosztach wymiany: ' + _replList(repl) : ''), cls: 'c-green' },
      { lbl: 'Pasmo niepewności (koniec horyzontu)', val: pln(last.cumulative_return_p10) + ' – ' + pln(last.cumulative_return_p90), sub: 'P10 (optymistyczne) – P90 (pesymistyczne)' },
    ];
    cards.innerHTML = kpis.map(c =>
      '<div class="card ' + (c.cls || '') + '">' +
        '<div class="lbl">' + c.lbl + '</div>' +
        '<div class="val">' + c.val + '</div>' +
        (c.sub ? '<div class="sub">' + c.sub + '</div>' : '') +
      '</div>'
    ).join('');
  }

  const labels = years.map(y => String(y.calendar_year));
  const gross = summary && summary.gross_investment;
  const netInvestment = summary && summary.net_investment;
  const datasets = [
    { label: 'P50 (sezonowa)', data: years.map(y => y.cumulative_return_p50), borderColor: '#2563eb', borderDash: [6,4], fill: false, tension: .3, pointRadius: 0 },
    { label: 'P10 (optymistyczne)', data: years.map(y => y.cumulative_return_p10), borderColor: 'rgba(22,163,74,.45)', backgroundColor: 'rgba(37,99,235,.12)', fill: '+1', tension: .3, pointRadius: 0, borderWidth: 1 },
    { label: 'P90 (pesymistyczne)', data: years.map(y => y.cumulative_return_p90), borderColor: 'rgba(220,38,38,.45)', fill: false, tension: .3, pointRadius: 0, borderWidth: 1 },
    { label: 'Inwestycja brutto', data: labels.map(() => gross), borderColor: '#dc2626', borderDash: [4,4], fill: false, pointRadius: 0 },
  ];
  if (netInvestment != null)
    datasets.push({ label: 'Inwestycja netto', data: labels.map(() => netInvestment), borderColor: '#16a34a', borderDash: [4,4], fill: false, pointRadius: 0 });

  if (_forecastChart) _forecastChart.destroy();
  _forecastChart = new Chart(ctx, {
    type: 'line',
    data: { labels, datasets },
    options: {
      responsive: true, maintainAspectRatio: false,
      interaction: { mode: 'index', intersect: false },
      plugins: {
        legend: { position: 'top', labels: { boxWidth: 12, font: { size: 11 } } },
        tooltip: { callbacks: { label: c => c.raw == null ? null : c.dataset.label + ': ' + Number(c.raw).toLocaleString('pl-PL', {maximumFractionDigits: 0}) + ' zl' } },
      },
      scales: {
        x: { ticks: { maxTicksLimit: 20, font: { size: 10 }, maxRotation: 45 } },
        y: { ticks: { callback: v => (v/1000).toFixed(0) + 'k zl', font: { size: 10 } } },
      },
    },
  });
}

/* Degradacja: kroczący uzysk 12-mies. */
function renderDegradChart(deg) {
  const ctx = document.getElementById('degradChart');
  if (!ctx) return;
  const badge = document.getElementById('degradBadge');
  if (!deg || !deg.rolling || deg.rolling.length < 2) {
    if (badge) badge.textContent = '(za mało danych — potrzeba ≥13 mies. produkcji)';
    if (_degradChart) { _degradChart.destroy(); _degradChart = null; }
    return;
  }
  if (badge) {
    const parts = [];
    if (deg.trend_pct_per_year != null) parts.push('trend ' + fmt(deg.trend_pct_per_year, 1, '%/rok'));
    if (deg.yoy_delta_pct != null) parts.push('r/r ' + fmt(deg.yoy_delta_pct, 1, '%'));
    let html = parts.length ? '(' + parts.join(' • ') + ')' : '';
    if (deg.warranty_flag === 'uwaga') {
      const tip = 'Spadek wydajności szybszy niż zakładana gwarancja producenta';
      html += ' <span class="badge badge-uwaga" title="' + tip + '" style="cursor:help">⚠ szybciej niż zakładana gwarancja</span>';
    }
    badge.innerHTML = html;
  }
  if (_degradChart) _degradChart.destroy();
  _degradChart = new Chart(ctx, {
    type: 'line',
    data: {
      labels: deg.rolling.map(p => p.ym),
      datasets: [{ label: 'Uzysk 12-mies. (kWh/kWp)', data: deg.rolling.map(p => p.yield_12m),
                   borderColor: '#7c3aed', backgroundColor: 'rgba(124,58,237,.07)', fill: true, tension: .3, pointRadius: 2 }],
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { ticks: { maxTicksLimit: 18, font: { size: 9 }, maxRotation: 45 } },
        y: { ticks: { callback: v => v + ' kWh/kWp', font: { size: 10 } } },
      },
    },
  });
}

/* Waterfall miesięczny: autokonsumpcja → sprzedaż → efekt baterii → opłaty stałe → netto */
function _populateWaterfallSelect(records) {
  const sel = document.getElementById('waterfallMonth');
  if (!sel) return;
  const candidates = records.filter(r => (r.month_savings || 0) !== 0).map(r => r.month_key);
  const prev = sel.value;
  sel.innerHTML = candidates.slice().reverse().map(k => '<option value="' + k + '">' + k + '</option>').join('');
  if (prev && candidates.includes(prev)) sel.value = prev;
}

function redrawWaterfall() {
  const sel = document.getElementById('waterfallMonth');
  const ctx = document.getElementById('waterfallChart');
  if (!sel || !ctx || !sel.value) return;
  const r = _lastRecords.find(x => x.month_key === sel.value);
  if (!r) return;
  const inv = _lastInvoices.find(i => i.month === sel.value);
  const auto = r.self_savings || 0, sell = r.feedin_revenue || 0, arb = r.battery_arbitrage_savings || 0;
  const fixed = inv && inv.fixed_total_net != null ? -(inv.fixed_total_net * 1.23) : null; // netto → brutto
  const steps = [
    { lbl: 'Autokonsumpcja', v: auto, col: 'rgba(37,99,235,.8)' },
    { lbl: 'Sprzedaż', v: sell, col: 'rgba(22,163,74,.8)' },
  ];
  if (arb !== 0) steps.push({ lbl: 'Efekt baterii', v: arb, col: arb > 0 ? 'rgba(234,179,8,.85)' : 'rgba(220,38,38,.75)' });
  if (fixed != null) steps.push({ lbl: 'Opłaty stałe', v: fixed, col: 'rgba(220,38,38,.75)' });
  let run = 0;
  const bars = steps.map(s => { const seg = [run, run + s.v]; run += s.v; return seg; });
  steps.push({ lbl: 'Netto', v: run, col: 'rgba(100,116,139,.85)' });
  bars.push([0, run]);
  if (_waterfallChart) _waterfallChart.destroy();
  _waterfallChart = new Chart(ctx, {
    type: 'bar',
    data: { labels: steps.map(s => s.lbl),
            datasets: [{ data: bars, backgroundColor: steps.map(s => s.col), borderWidth: 0, borderSkipped: false }] },
    options: {
      responsive: true, maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { label: c => {
          const s = steps[c.dataIndex];
          return s.lbl + ': ' + Number(s.v).toLocaleString('pl-PL', {maximumFractionDigits: 0}) + ' zl';
        } } },
      },
      scales: { y: { ticks: { callback: v => v + ' zl', font: { size: 10 } } } },
    },
  });
}

/* Sankey przepływu energii (rok) */
function _populateSankeySelect(records) {
  const sel = document.getElementById('sankeyYear');
  if (!sel) return;
  const years = [...new Set(records.map(r => r.month_key.slice(0,4)))].sort().reverse();
  const prev = sel.value;
  sel.innerHTML = ['wszystko', ...years].map(y => '<option value="' + y + '">' + y + '</option>').join('');
  if (prev && (years.includes(prev) || prev === 'wszystko')) sel.value = prev;
}

function redrawSankey() {
  const ctx = document.getElementById('sankeyChart');
  const sel = document.getElementById('sankeyYear');
  if (!ctx || !sel) return;
  if (typeof Chart === 'undefined' || !Chart.registry.controllers.get('sankey')) {
    ctx.parentElement.style.display = 'none';   // plugin nie załadowany (offline)
    return;
  }
  const recs = _lastRecords.filter(r => sel.value === 'wszystko' || r.month_key.startsWith(sel.value));
  const sum = f => Math.round(recs.reduce((a, r) => a + (f(r) || 0), 0));
  const self = sum(r => r.self_consumed_kwh), exp = sum(r => r.exported_kwh), buy = sum(r => r.purchased_kwh);
  if (self + exp + buy === 0) return;
  const flows = [
    { from: 'Produkcja PV', to: 'Autokonsumpcja', flow: self },
    { from: 'Produkcja PV', to: 'Eksport do sieci', flow: exp },
    { from: 'Autokonsumpcja', to: 'Zużycie domu', flow: self },
    { from: 'Zakup z sieci', to: 'Zużycie domu', flow: buy },
  ].filter(f => f.flow > 0);
  if (_sankeyChart) _sankeyChart.destroy();
  _sankeyChart = new Chart(ctx, {
    type: 'sankey',
    data: { datasets: [{
      data: flows,
      colorFrom: c => ({'Produkcja PV':'#f59e0b','Autokonsumpcja':'#2563eb','Zakup z sieci':'#94a3b8'}[c.dataset.data[c.dataIndex].from] || '#64748b'),
      colorTo:   c => ({'Autokonsumpcja':'#2563eb','Eksport do sieci':'#16a34a','Zużycie domu':'#0f766e'}[c.dataset.data[c.dataIndex].to] || '#64748b'),
      colorMode: 'gradient',
      labels: {},
      size: 'max',
    }]},
    options: {
      responsive: true, maintainAspectRatio: false,
      plugins: { tooltip: { callbacks: { label: c => {
        const d = c.dataset.data[c.dataIndex];
        return d.from + ' → ' + d.to + ': ' + d.flow.toLocaleString('pl-PL') + ' kWh';
      } } } },
    },
  });
}

/* Heatmapa eksport × cena RCE (CSS grid, bez pluginów) */
function redrawRceHeatmap() { renderRceHeatmap(_lastRceMonths); }

function renderRceHeatmap(months) {
  const wrap = document.getElementById('rceHeatmap');
  if (!wrap) return;
  const rows = (months || []).filter(m => m.hours_profile);
  if (!rows.length) { wrap.innerHTML = '<p style="color:var(--muted);font-size:12px">Brak danych godzinowych (pojawią się po następnym odświeżeniu cache).</p>'; return; }
  const metricEl = document.querySelector('input[name="hmMetric"]:checked');
  const metric = metricEl ? metricEl.value : 'price';

  let maxKwh = 0, maxP = 0;
  rows.forEach(m => m.hours_profile.forEach(h => {
    if (h[0] > maxKwh) maxKwh = h[0];
    if (h[1] != null && h[1] > maxP) maxP = h[1];
  }));
  const cell = 'display:inline-block;width:26px;height:20px;border-radius:2px;margin:1px;font-size:8px;vertical-align:middle';
  let html = '<div style="white-space:nowrap;font-size:10px"><span style="display:inline-block;width:62px"></span>';
  for (let h = 0; h < 24; h++) html += '<span style="' + cell + ';text-align:center;color:var(--muted)">' + h + '</span>';
  html += '</div>';
  rows.forEach(m => {
    html += '<div style="white-space:nowrap"><span style="display:inline-block;width:62px;font-size:10px;font-weight:600">' + m.month_label + '</span>';
    m.hours_profile.forEach((hp, h) => {
      const [kwhV, priceV, negV] = hp;
      let bg = 'var(--bg)', title = m.month_label + ' ' + h + ':00 — ';
      if (kwhV > 0) {
        if (metric === 'price' && priceV != null) {
          if (priceV < 0) {
            bg = 'rgba(220,38,38,.85)';                       // cena ujemna
          } else {
            const t = maxP > 0 ? Math.min(priceV / maxP, 1) : 0;
            bg = 'rgba(37,99,235,' + (0.12 + 0.78 * t).toFixed(2) + ')';
          }
        } else if (metric === 'kwh') {
          const t = maxKwh > 0 ? Math.min(kwhV / maxKwh, 1) : 0;
          bg = 'rgba(234,140,8,' + (0.10 + 0.85 * t).toFixed(2) + ')';
        }
        title += kwhV.toFixed(1) + ' kWh, śr. RCE ' + (priceV != null ? priceV.toFixed(0) + ' zł/MWh' : '—')
               + (negV > 0 ? ', w tym ' + negV.toFixed(1) + ' kWh po cenie ujemnej (liczone 0 zł)' : '');
      } else { title += 'brak eksportu'; }
      html += '<span style="' + cell + ';background:' + bg + '" title="' + title.replace(/"/g,'&quot;') + '"></span>';
    });
    html += '</div>';
  });
  wrap.innerHTML = html;
}

/* Depozyt: KPI przedawnienia + wykres saldo/prognoza */
const _KPI_STYLE = 'min-width:150px;padding:12px 16px;background:var(--card);border-radius:var(--radius);box-shadow:var(--shadow);flex:1 1 150px';
const _kpiLbl = t => '<div style="font-size:11px;color:var(--muted);margin-bottom:4px">' + t + '</div>';
const _kpiVal = (v, col) => '<div style="font-size:18px;font-weight:700' + (col ? ';color:' + col : '') + '">' + v + '</div>';

function renderDepositSection(dep, invoices) {
  const kpiWrap = document.getElementById('depKpiCards');
  const note = document.getElementById('depositNote');
  if (!kpiWrap) return;
  if (!dep) { kpiWrap.innerHTML = ''; renderDepSimCard(null); renderDepositChart(invoices); return; }

  const kpiStyle = _KPI_STYLE, lbl = _kpiLbl, val = _kpiVal;
  const bal = dep.balance_estimate != null ? dep.balance_estimate : dep.balance_model;
  const expCol = dep.expiring_3m > 0 ? '#e67e22' : '#27ae60';
  const balSub = dep.balance_estimate != null
    ? 'po fakturze ' + (dep.invoice_latest_month || '—') + ': ' + pln(dep.anchor_balance || 0, 2) +
      ' + niezaksięgowane: ' + pln(dep.unposted_accrual || 0, 2)
    : (dep.invoice_latest_month
        ? 'model FIFO — faktura ' + dep.invoice_latest_month + ' nie pokazuje salda (zaczepiona na rachunku)'
        : 'model FIFO (brak faktur)');
  const qualityPct = dep.total_months > 0 ? Math.round(100 * (dep.verified_months || 0) / dep.total_months) : null;
  const qualitySub = qualityPct != null
    ? (dep.verified_months || 0) + ' z ' + dep.total_months + ' mies. potwierdzonych na fakturze (' + qualityPct + '%)'
    : null;
  kpiWrap.innerHTML =
    '<div style="' + kpiStyle + '">' + lbl('Stan bieżący (estymat)') + val(pln(bal, 2)) +
      '<div style="font-size:10px;color:var(--muted)">' + balSub +
      (qualitySub ? '<br>' + qualitySub : '') + '</div></div>' +
    '<div style="' + kpiStyle + '">' + lbl('Traci ważność za 1 mies.') + val(pln(dep.expiring_1m, 2), dep.expiring_1m > 0 ? '#e67e22' : null) + '</div>' +
    '<div style="' + kpiStyle + '">' + lbl('Traci ważność za 3 mies.') + val(pln(dep.expiring_3m, 2), expCol) + '</div>' +
    '<div style="' + kpiStyle + '">' + lbl('Prognoza 12 mies.: zwrot / umorzenie') +
      val(pln(dep.projected_refund_12m, 0) + ' / ' + pln(dep.projected_forfeit_12m, 0)) +
      '<div style="font-size:10px;color:var(--muted)">limit zwrotu ' + fmt(dep.refund_cap_pct, 0, '%') + ' zasilenia mies. (12 mies. od przypisania)</div></div>';

  try { renderDepSimCard(dep); } catch (e) {
    console.error('renderDepSimCard', e);
    const sim = document.getElementById('depSimCard');
    if (sim) sim.textContent = 'Nie udało się wyświetlić symulacji depozytu (szczegóły w konsoli).';
  }

  if (note) note.textContent =
    'Stan bieżący = saldo po ostatniej fakturze (previous − rozliczone) + zasilenia z falownika za miesiące, których Tauron jeszcze nie zaksięgował '
    + '(lag ~' + (dep.posting_lag_months || 1) + ' mies.). '
    + 'Po 12 mies. od przypisania niewykorzystane środki przepadają poza zwrotem do ' + fmt(dep.refund_cap_pct, 0, '%') + ' wartości energii z danego miesiąca (art. 4 ust. 11 ustawy o OZE).';

  renderReconSection(dep);

  // Wykres: saldo modelowe + fakturowe + prognoza + przedawnienia
  const ctxEl = document.getElementById('depositChart');
  if (!ctxEl) return;
  const hist = dep.months || [], fc = dep.forecast || [];
  const labels = [...hist.map(m => m.ym), ...fc.map(f => f.ym)];
  const nullsF = fc.map(() => null);
  const histBal = [...hist.map(m => m.balance), ...nullsF];
  const invBal  = [...hist.map(m => m.invoice_balance), ...nullsF];
  const fcBal   = [...hist.map(() => null), ...fc.map(f => f.balance)];
  if (hist.length && fcBal.length > hist.length) fcBal[hist.length - 1] = hist[hist.length - 1].balance;
  const expiry  = [...hist.map(m => (m.expired_refund + m.expired_forfeit) || null),
                   ...fc.map(f => (f.expired_refund + f.expired_forfeit) || null)];
  if (_depositChart) _depositChart.destroy();
  _depositChart = new Chart(ctxEl, {
    data: { labels, datasets: [
      { type: 'line', label: 'Saldo (model FIFO)', data: histBal, borderColor: '#3182ce', backgroundColor: 'rgba(49,130,206,.08)', fill: true, tension: .3, pointRadius: 0 },
      { type: 'line', label: 'Saldo wg faktur', data: invBal, borderColor: '#0f766e', borderDash: [4,3], fill: false, tension: .3, pointRadius: 3, spanGaps: true },
      { type: 'line', label: 'Prognoza', data: fcBal, borderColor: '#3182ce', borderDash: [6,4], fill: false, tension: .3, pointRadius: 0 },
      { type: 'bar', label: 'Przedawnienie (zwrot+umorzenie)', data: expiry, backgroundColor: 'rgba(220,38,38,.6)' },
    ]},
    options: {
      responsive: true, maintainAspectRatio: false,
      interaction: { mode: 'index', intersect: false },
      plugins: { legend: { position: 'top', labels: { boxWidth: 12, font: { size: 11 } } } },
      scales: {
        x: { ticks: { maxTicksLimit: 20, font: { size: 9 }, maxRotation: 45 } },
        y: { ticks: { callback: v => v + ' zł', font: { size: 10 } } },
      },
    },
  });
}

/* Depozyt: karta symulacji w Tauronie — następna faktura, sezon, cień księgi, linia dzienna */
function renderDepSimCard(dep) {
  const wrap = document.getElementById('depSimCard');
  if (!wrap) return;
  if (_depSimChart) { _depSimChart.destroy(); _depSimChart = null; }
  const sim = dep || {};
  const ni = sim.next_invoice || null;
  const se = sim.season || null;
  const shadow = Array.isArray(sim.shadow) ? sim.shadow : [];
  const daily = Array.isArray(sim.daily) ? sim.daily : null;
  const dash = v => (v == null || v === '' ? '—' : _esc(String(v)));
  const dateTxt = v => (v == null || v === '' ? '—' : _esc(String(v).slice(0, 10)));
  const kpiStyle = _KPI_STYLE, lbl = _kpiLbl, val = _kpiVal;
  const sub = t => '<div style="font-size:10px;color:var(--muted)">' + t + '</div>';
  const cell = v => '<td>' + v + '</td>';

  // Następna faktura
  let niHtml;
  if (!ni) {
    niHtml = lbl('Następna faktura') + sub('Brak danych o następnej fakturze.');
  } else {
    niHtml = lbl('Następna faktura') +
      val(pln(ni.amount_due_proj, 2)) +
      '<span class="badge badge-pending">szacunek</span>' +
      sub('do zapłaty za ' + dash(ni.billing_ym) + ', spodziewana data: ' + dateTxt(ni.expected_issue)) +
      '<div style="font-size:11px;margin-top:6px">energia: <b>' + pln(ni.energy_cost_proj, 2) + '</b><br>' +
      'dystrybucja: <b>' + pln(ni.distribution_proj, 2) + '</b><br>' +
      'opłaty stałe: <b>' + pln(ni.fixed_proj, 2) + '</b><br>' +
      'minus depozyt: <b>' + pln(ni.used, 2) + '</b></div>' +
      (ni.estimated ? '<div style="margin-top:6px"><span class="badge badge-pending">zasilenie: szacunek</span></div>' : '') +
      '<div style="font-size:11px;margin-top:6px">dostępne: <b>' + pln(ni.available, 2) + '</b><br>' +
      'zostanie: <b>' + pln(ni.after, 2) + '</b></div>';
  }

  // Sezon
  let seHtml;
  if (!se) {
    seHtml = lbl('Sezon') + sub('Brak danych o sezonie.');
  } else {
    const startTxt = se.start_source === 'fallback'
      ? 'od 1 marca (brak faktury zerującej, start liczony od 1 marca)'
      : 'od faktury ' + dash(se.trough_invoice_number) + ', która wyzerowała depozyt';
    seHtml = lbl('Sezon') + val(dateTxt(se.start)) + sub(startTxt) +
      '<div style="font-size:11px;margin-top:6px">przybyło: <b>' + pln(se.accrued, 2) + '</b><br>' +
      'zeszło: <b>' + pln(se.consumed, 2) + '</b><br>' +
      'stan teraz: <b>' + pln(se.now, 2) + '</b></div>' +
      (se.missing_months && se.missing_months.length
        ? sub('niepełne: bez zasilenia za ' + _esc(se.missing_months.join(', ')) + ' (brak ceny RCEm)') : '');
  }

  // Tabela cienia
  let shadowHtml = '';
  if (!shadow.length) {
    shadowHtml = '<details style="margin-top:8px"><summary>Tabela cienia</summary>' +
      '<div style="font-size:11px;color:var(--muted);padding:6px 0">Brak wierszy cienia.</div></details>';
  } else {
    const rows = shadow.map(r => {
      const dr = r.snapped
        ? 'tak' + (r.drift != null ? ' (dryf ' + pln(r.drift, 2) + ')' : '')
        : '—';
      const skip = r.skipped
        ? '<span style="color:#b45309">pominięto' + (typeof r.skipped === 'string' ? ': ' + _esc(r.skipped) : '') + '</span>'
        : '';
      return '<tr' + (r.skipped ? ' style="opacity:.6"' : '') + '>' +
        '<td class="l">' + dash(r.invoice_number || r.ym) + '</td>' +
        '<td class="l">' + dash(r.billing_period_raw) + '</td>' +
        cell(pln(r.available, 2)) + cell(pln(r.cap, 2)) +
        cell(pln(r.used_shadow, 2)) + cell(pln(r.used_invoice, 2)) +
        cell(pln(r.diff, 2)) +
        '<td class="l">' + dr + '</td>' +
        '<td class="l">' + skip + '</td></tr>';
    }).join('');
    shadowHtml = '<details style="margin-top:8px"><summary>Tabela cienia (' + shadow.length + ' wierszy)</summary>' +
      '<div class="tbl-wrap" style="margin-top:6px"><table>' +
      '<thead><tr>' +
      '<th class="l">Faktura</th><th class="l">Okres</th>' +
      '<th>Dostępne</th><th>Limit (cap)</th>' +
      '<th>Zdjęte: cień</th><th>Zdjęte: faktura</th>' +
      '<th>Różnica</th><th class="l">Wyzerowane do faktury</th>' +
      '<th class="l">Uwagi</th></tr></thead>' +
      '<tbody>' + rows + '</tbody></table></div></details>';
  }

  // Wykres dzienny
  let chartHtml;
  if (daily == null) {
    chartHtml = '<div style="font-size:11px;color:var(--muted);margin-top:8px">Brak danych dziennych do wykresu.</div>';
  } else {
    chartHtml = '<details id="depSimChartDet" style="margin-top:8px"><summary>Wykres dzienny: W Tauronie i wypracowane</summary>' +
      '<div class="chart-wrap" style="height:240px;margin-top:8px"><canvas id="depSimChart"></canvas></div></details>';
  }

  const opened = Array.from(wrap.querySelectorAll('details')).map(d => d.open);
  wrap.innerHTML =
    '<div style="display:flex;gap:12px;flex-wrap:wrap">' +
      '<div style="' + kpiStyle + '">' + niHtml + '</div>' +
      '<div style="' + kpiStyle + '">' + seHtml + '</div>' +
    '</div>' + shadowHtml + chartHtml;
  wrap.querySelectorAll('details').forEach((d, i) => { d.open = !!opened[i]; });

  const ctxEl = document.getElementById('depSimChart');
  if (!ctxEl || daily == null) return;
  const labels = daily.map(x => x.date == null ? '' : String(x.date).slice(0, 10));
  _depSimChart = new Chart(ctxEl, {
    data: { labels, datasets: [
      { type: 'line', label: 'W Tauronie', data: daily.map(x => x.tauron ?? null), borderColor: '#0f766e', backgroundColor: 'rgba(15,118,110,.08)', fill: true, stepped: true, pointRadius: 0 },
      { type: 'line', label: 'Wypracowane', data: daily.map(x => x.earned ?? null), borderColor: '#e67e22', fill: false, tension: .3, pointRadius: 0 },
    ]},
    options: {
      responsive: true, maintainAspectRatio: false,
      interaction: { mode: 'index', intersect: false },
      plugins: { legend: { position: 'top', labels: { boxWidth: 12, font: { size: 11 } } } },
      scales: {
        x: { ticks: { maxTicksLimit: 20, font: { size: 9 }, maxRotation: 45 } },
        y: { ticks: { callback: v => v + ' zł', font: { size: 10 } } },
      },
    },
  });
}

/* Depozyt: rekonsyliacja zasileń — faktury (Tauron) vs falownik (model) */
function renderReconSection(dep) {
  const kpiWrap = document.getElementById('reconKpiCards');
  const tblWrap = document.getElementById('reconTableWrap');
  const note = document.getElementById('reconNote');
  if (!kpiWrap || !tblWrap) return;
  const rec = dep && dep.reconciliation;
  if (!rec || !rec.rows || !rec.rows.length) {
    kpiWrap.innerHTML = ''; tblWrap.innerHTML = '';
    if (note) note.textContent = 'Brak danych do rekonsyliacji — wgraj faktury z saldem depozytu.';
    return;
  }

  const kpiStyle = 'min-width:150px;padding:12px 16px;background:var(--card);border-radius:var(--radius);box-shadow:var(--shadow);flex:1 1 150px';
  const lbl = t => '<div style="font-size:11px;color:var(--muted);margin-bottom:4px">' + t + '</div>';
  const val = (v, col) => '<div style="font-size:18px;font-weight:700' + (col ? ';color:' + col : '') + '">' + v + '</div>';
  const tot = rec.totals || {};
  const diffCol = (tot.diff || 0) > 0 ? '#e67e22' : '#27ae60';
  kpiWrap.innerHTML =
    '<div style="' + kpiStyle + '">' + lbl('Σ z falownika (model)') + val(pln(tot.model, 2)) + '</div>' +
    '<div style="' + kpiStyle + '">' + lbl('Σ z faktur (Tauron)') + val(pln(tot.tauron, 2)) + '</div>' +
    '<div style="' + kpiStyle + '">' + lbl('Różnica skumulowana') +
      val(pln(tot.diff, 2) + (tot.diff_pct != null ? ' (' + (tot.diff_pct > 0 ? '+' : '') + tot.diff_pct.toFixed(1) + '%)' : ''), diffCol) + '</div>' +
    '<div style="' + kpiStyle + '">' + lbl('Lag księgowania Taurona') + val('~' + (dep.posting_lag_months || 1) + ' mies.') + '</div>';

  const fmtD = (v, signed) => v == null ? '—'
    : (signed && v > 0 ? '+' : '') + v.toLocaleString('pl-PL', {minimumFractionDigits: 2, maximumFractionDigits: 2}) + ' zł';
  // Trzy różne powody braku wartości — nie mylić "jeszcze nie ma faktury" z
  // "faktura jest, ale nie pokazuje salda" (patrz docs/BLUEPRINT.md).
  const STATUS_LABEL = {
    unposted: {text: 'jeszcze niezaksięgowane', title: 'Brak jeszcze faktury dla tego miesiąca eksportu.'},
    capped: {text: 'nie do odczytania z faktury',
             title: 'Faktura istnieje, ale Tauron wydrukował w polu depozytu samą kwotę pobraną z rachunku za energię, zaczepioną na jego wartości — nie prawdziwe saldo. Wartości nie da się zrekonstruować.'},
    gap: {text: 'brak faktury w łańcuchu', title: 'W łańcuchu faktur brakuje dokumentu za poprzedni miesiąc — rekonstrukcja przerwana.'},
  };
  let html = '<table><thead><tr>' +
    '<th>Mies. eksportu</th>' +
    '<th title="Zasilenie wyliczone z falownika: eksport × RCEm (×1,23 od 2025-02)">Falownik (model)</th>' +
    '<th title="Zasilenie implikowane z łańcucha faktur, przesunięte o lag księgowania">Faktury (Tauron)</th>' +
    '<th>Różnica</th><th>Różnica %</th>' +
    '</tr></thead><tbody>';
  [...rec.rows].reverse().forEach(r => {
    const pctStyle = (r.diff_pct != null && Math.abs(r.diff_pct) > 10) ? 'color:#e67e22;font-weight:700' : '';
    const st = STATUS_LABEL[r.status];
    const tauronCell = r.tauron_implied != null ? fmtD(r.tauron_implied)
      : st ? '<span style="color:var(--muted)" title="' + st.title.replace(/"/g, '&quot;') + '">' + st.text + '</span>'
      : '—';
    html += '<tr><td>' + r.ym + '</td>' +
      '<td>' + fmtD(r.model_accrued) + '</td>' +
      '<td>' + tauronCell + '</td>' +
      '<td>' + fmtD(r.diff, true) + '</td>' +
      '<td style="' + pctStyle + '">' + (r.diff_pct == null ? '—' : (r.diff_pct > 0 ? '+' : '') + r.diff_pct.toFixed(1) + '%') + '</td></tr>';
  });
  html += '</tbody><tfoot><tr style="font-weight:700;border-top:2px solid var(--border)">' +
    '<td>Σ</td><td>' + fmtD(tot.model) + '</td><td>' + fmtD(tot.tauron) + '</td>' +
    '<td>' + fmtD(tot.diff, true) + '</td>' +
    '<td>' + (tot.diff_pct != null ? (tot.diff_pct > 0 ? '+' : '') + tot.diff_pct.toFixed(1) + '%' : '—') + '</td></tr></tfoot></table>';
  tblWrap.innerHTML = html;

  if (note) note.textContent =
    'Wartość z faktur to zasilenie zrekonstruowane z łańcucha sald (previous − saldo po poprzedniej fakturze), dopasowane do miesiąca eksportu '
    + 'przez przesunięcie o wykryty lag księgowania. Wartości surowe — bez kalibracji; różnica % pokazuje, o ile model z falownika odbiega od rozliczeń Taurona. '
    + 'Od miesięcy, w których Tauron zaczepia pole depozytu na wartości rachunku za energię (patrz kolumna "Faktury (Tauron)"), rekonstrukcja jest niemożliwa '
    + 'i taki miesiąc nie wchodzi do sum Σ powyżej.';
}

/* -- RCEm manual override -- */
async function submitOverride() {
  const month = document.getElementById('ovMonth').value;
  const price = parseFloat(document.getElementById('ovPrice').value);
  const msg   = document.getElementById('ovMsg');
  msg.className = '';
  msg.textContent = 'Zapisywanie…';
  if (!month || isNaN(price) || price <= 0 || price > 2) {
    msg.className = 'err'; msg.textContent = 'Podaj poprawny miesiac i cene (0–2 zl/kWh)'; return;
  }
  try {
    const r = await fetch('api/rcem/override', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({month, price}),
    });
    const d = await r.json();
    if (d.ok) {
      msg.className = 'ok';
      msg.textContent = 'Zapisano ' + month + ' = ' + price.toFixed(4) + ' zl/kWh';
      setTimeout(loadData, 2000);
    } else {
      msg.className = 'err'; msg.textContent = 'Blad: ' + (d.error || 'nieznany');
    }
  } catch(e) {
    msg.className = 'err'; msg.textContent = 'Blad polaczenia';
  }
}

/* -- Main data load -- */
/* -- Magazyn +5 kWh tab -- */
/* Sieć pompy w 3 strefach. Miesiąc bez godzin trzystrefowych: `pre` to cały szczyt G12W, `eve` = null. */
function _hpGridCols(m) {
  const h3 = m.hours_3zone || 0, eve = m.kwh_grid_evening || 0;
  let badge = '';
  if (h3 === 0) badge = _zoneBadge('Taryfa bez podziału na przedpołudnie i popołudnie — cały szczyt w tej kolumnie', 'szczyt łącznie');
  else if (h3 < m.hours) badge = _zoneBadge('Miesiąc mieszany: przedpoł. zawiera też cały szczyt wcześniejszej taryfy', 'mieszany');
  return { pre: m.kwh_grid_peak - eve, eve: h3 === 0 ? null : eve, off: m.kwh_grid_offpeak, badge };
}

function renderHeatpumpTab(hp, enabled) {
  const waiting = document.getElementById('hpWaiting');
  const disabled = document.getElementById('hpDisabled');
  const content = document.getElementById('hpContent');
  if (!hp) {
    waiting.style.display = enabled ? '' : 'none';
    disabled.style.display = enabled ? 'none' : '';
    content.style.display = 'none';
    return;
  }
  waiting.style.display = 'none';
  disabled.style.display = 'none';
  content.style.display = '';

  const cur = hp.current_season_to_date;
  const cards = [];
  if (cur) {
    cards.push({ lbl: 'Sezon w toku — koszt got.', val: pln(cur.cash_pln, 0),
      sub: 'ekon. ' + pln(cur.econ_pln, 0), cls: 'c-blue' });
    cards.push({ lbl: 'Pokrycie PV+bateria', val: cur.pv_battery_coverage_pct != null ? pct(cur.pv_battery_coverage_pct) : '—',
      sub: kwh(cur.kwh_total) + ' łącznie', cls: 'c-green' });
    cards.push({ lbl: 'Grzanie / CWU', val: kwh(cur.kwh_heating), sub: 'CWU ' + kwh(cur.kwh_dhw) });
    if (cur.hdd != null) {
      cards.push({ lbl: 'Stopniodni (HDD)', val: fmt(cur.hdd, 0),
        sub: cur.cash_pln_per_hdd != null ? fmt(cur.cash_pln_per_hdd, 2, 'zl/HDD') : '' });
    }
  }
  if (hp.anomaly_hours_total) {
    const pctAnom = hp.hours_total ? (hp.anomaly_hours_total / hp.hours_total * 100) : 0;
    cards.push({ lbl: 'Godziny-anomalie', val: fmt(hp.anomaly_hours_total, 0),
      sub: fmt(pctAnom, 1) + '% godzin — licznik pompy poza torem licznika domu' });
  }
  document.getElementById('hpKpiCards').innerHTML = cards.map(c =>
    '<div class="card ' + (c.cls || '') + '">' +
      '<div class="lbl">' + c.lbl + '</div>' +
      '<div class="val">' + c.val + '</div>' +
      (c.sub ? '<div class="sub">' + c.sub + '</div>' : '') +
    '</div>'
  ).join('');

  const months = hp.months || [];
  const labels = months.map(m => m.ym);
  const grid = months.map(_hpGridCols);
  if (_hpMonthlyChart) _hpMonthlyChart.destroy();
  _hpMonthlyChart = new Chart(document.getElementById('hpMonthlyChart'), {
    type: 'bar',
    data: { labels, datasets: [
      { label: 'PV', data: months.map(m => m.kwh_pv), backgroundColor: 'rgba(234,179,8,0.85)', stack: 'k' },
      { label: 'Bateria', data: months.map(m => m.kwh_batt), backgroundColor: 'rgba(22,163,74,0.80)', stack: 'k' },
      { label: 'Sieć przedpoł.', data: grid.map(g => g.pre), backgroundColor: 'rgba(220,38,38,0.75)', stack: 'k' },
      { label: 'Sieć popoł.', data: grid.map(g => g.eve), backgroundColor: 'rgba(234,88,12,0.75)', stack: 'k' },
      { label: 'Sieć poza', data: grid.map(g => g.off), backgroundColor: 'rgba(220,38,38,0.35)', stack: 'k' },
      { label: 'Koszt got. (zł)', data: months.map(m => m.cash_pln), type: 'line', yAxisID: 'y1',
        borderColor: '#1f2937', backgroundColor: 'transparent', borderWidth: 2, pointRadius: 2 },
    ]},
    options: { responsive: true, maintainAspectRatio: false, animation: false,
      plugins: { legend: { position: 'top', labels: { boxWidth: 12, font: { size: 11 } } } },
      scales: {
        x: { stacked: true, ticks: { font: { size: 10 } } },
        y: { stacked: true, title: { display: true, text: 'kWh' } },
        y1: { type: 'linear', position: 'right', grid: { drawOnChartArea: false }, title: { display: true, text: 'zł' } },
      } },
  });

  const seasons = hp.seasons || [];
  let htmlTd = '<thead><tr><th>Sezon</th><th>Do dnia</th><th>HDD</th><th>Grzanie kWh</th><th>CWU kWh</th>' +
    '<th>Razem kWh</th><th>Pokrycie PV+bat %</th><th>zł got.</th><th>zł ekon.</th>' +
    '<th>zł got./HDD</th><th>zł ekon./HDD</th></tr></thead><tbody>';
  seasons.forEach(s => {
    const t = s.to_date;
    htmlTd += '<tr' + (s.is_current ? ' class="cur"' : '') + '><td>' + s.label + (s.is_current ? ' (w toku)' : '') + '</td>' +
      '<td>' + s.cutoff_date + '</td>' +
      '<td>' + (t.hdd != null ? fmt(t.hdd, 0) : '—') + '</td>' +
      '<td>' + kwh(t.kwh_heating) + '</td>' +
      '<td>' + kwh(t.kwh_dhw) + '</td>' +
      '<td><b>' + kwh(t.kwh_total) + '</b></td>' +
      '<td>' + (t.pv_battery_coverage_pct != null ? pct(t.pv_battery_coverage_pct) : '—') + '</td>' +
      '<td>' + pln(t.cash_pln, 0) + '</td>' +
      '<td>' + pln(t.econ_pln, 0) + '</td>' +
      '<td>' + (t.cash_pln_per_hdd != null ? fmt(t.cash_pln_per_hdd, 2) : '—') + '</td>' +
      '<td>' + (t.econ_pln_per_hdd != null ? fmt(t.econ_pln_per_hdd, 2) : '—') + '</td></tr>';
  });
  document.getElementById('hpSeasonToDateTbl').innerHTML = htmlTd + '</tbody>';

  const closed = seasons.filter(s => s.full);
  let htmlFull = '<thead><tr><th>Sezon</th><th>HDD</th><th>Grzanie kWh</th><th>CWU kWh</th><th>Inne kWh</th>' +
    '<th>Razem kWh</th><th>Pokrycie PV+bat %</th><th>zł got.</th><th>zł ekon.</th>' +
    '<th>zł got./HDD</th><th>zł ekon./HDD</th></tr></thead><tbody>';
  closed.forEach(s => {
    const f = s.full;
    htmlFull += '<tr><td>' + s.label + '</td>' +
      '<td>' + (f.hdd != null ? fmt(f.hdd, 0) : '—') + '</td>' +
      '<td>' + kwh(f.kwh_heating) + '</td>' +
      '<td>' + kwh(f.kwh_dhw) + '</td>' +
      '<td>' + kwh(f.kwh_other) + '</td>' +
      '<td><b>' + kwh(f.kwh_total) + '</b></td>' +
      '<td>' + (f.pv_battery_coverage_pct != null ? pct(f.pv_battery_coverage_pct) : '—') + '</td>' +
      '<td>' + pln(f.cash_pln, 0) + '</td>' +
      '<td>' + pln(f.econ_pln, 0) + '</td>' +
      '<td>' + (f.cash_pln_per_hdd != null ? fmt(f.cash_pln_per_hdd, 2) : '—') + '</td>' +
      '<td>' + (f.econ_pln_per_hdd != null ? fmt(f.econ_pln_per_hdd, 2) : '—') + '</td></tr>';
  });
  document.getElementById('hpSeasonFullTbl').innerHTML = htmlFull + '</tbody>';

  let htmlM = '<thead><tr><th>Miesiąc</th><th>Grzanie</th><th>CWU</th><th>Inne</th><th>Razem kWh</th>' +
    '<th>PV</th><th>Bateria</th><th>Sieć przedpoł.</th><th>Sieć popoł.</th><th>Sieć poza</th>' +
    '<th>zł got.</th><th>zł ekon.</th><th>Pokrycie %</th><th>HDD</th></tr></thead><tbody>';
  for (let i = months.length - 1; i >= 0; i--) {
    const m = months[i];
    const g = _hpGridCols(m);
    htmlM += '<tr><td>' + m.ym + (m.anomaly_hours ? ' <span class="proj-hint" title="' + m.anomaly_hours + ' godz. z anomalią licznika">&#9888;</span>' : '') + '</td>' +
      '<td>' + kwh(m.kwh_heating) + '</td>' +
      '<td>' + kwh(m.kwh_dhw) + '</td>' +
      '<td>' + kwh(m.kwh_other) + '</td>' +
      '<td><b>' + kwh(m.kwh_total) + '</b></td>' +
      '<td>' + kwh(m.kwh_pv) + '</td>' +
      '<td>' + kwh(m.kwh_batt) + '</td>' +
      '<td>' + kwh(g.pre) + g.badge + '</td>' +
      '<td>' + (g.eve != null ? kwh(g.eve) : '—') + '</td>' +
      '<td>' + kwh(g.off) + '</td>' +
      '<td>' + pln(m.cash_pln, 2) + '</td>' +
      '<td>' + pln(m.econ_pln, 2) + '</td>' +
      '<td>' + (m.pv_battery_coverage_pct != null ? pct(m.pv_battery_coverage_pct) : '—') + '</td>' +
      '<td>' + (m.hdd != null ? fmt(m.hdd, 0) : '—') + '</td></tr>';
  }
  document.getElementById('hpMonthlyTbl').innerHTML = htmlM + '</tbody>';
  document.getElementById('hpFoot').textContent =
    'Koszt gotowkowy: PV/bateria = 0 zl, placi sie tylko za kWh z sieci. Koszt ekonomiczny: PV/bateria wyceniane po RCEm miesiaca (utracona sprzedaz). ' +
    '⚠ = godziny, w ktorych zuzycie pompy przewyzszylo policzone zuzycie domu (inny tor pomiarowy) — nadwyzka doliczona do sieci.';
}

function renderBatteryTab(bs) {
  const waiting = document.getElementById('batWaiting');
  const content = document.getElementById('batContent');
  if (!bs || !bs.summary) {
    waiting.style.display = '';
    content.style.display = 'none';
    return;
  }
  waiting.style.display = 'none';
  content.style.display = '';
  const s = bs.summary, cfg = bs.config || {};
  document.getElementById('batIntroKwh').textContent = fmt(cfg.usable_kwh, 1);
  document.getElementById('batIntroKw').textContent = fmt(cfg.power_kw, 1);

  const lowCycles = s.cycles_per_month != null && s.cycles_per_month < 9;
  const marginOk  = (s.margin_above_throughput || 0) > 0;
  const cards = [
    { lbl: 'Śr. oszczędność/mies.', val: pln(s.monthly_avg_savings, 2),
      sub: 'okno ' + s.avg_window + ' mies. • symulacja ' + s.months_simulated + ' mies.', cls: 'c-blue' },
    { lbl: 'Zwrot (P50)', val: s.payback_date ? s.payback_date.slice(0, 7) : '> 20 lat',
      sub: (s.payback_years != null ? '~' + fmt(s.payback_years, 1) + ' lat' : '')
        + (s.payback_date_p10 ? ' • P10 ' + s.payback_date_p10.slice(0, 7) : '')
        + (s.payback_date_p90 ? ' • P90 ' + s.payback_date_p90.slice(0, 7) : ' • P90 > 20 lat') },
    { lbl: 'NPV @4% (10 lat)', val: pln(s.npv), sub: 'horyzont gwarancji modułu',
      cls: (s.npv || 0) >= 0 ? 'c-green' : '' },
    s.irr_pct != null ? { lbl: 'IRR', val: pct(s.irr_pct),
      sub: 'roczna stopa zwrotu', cls: s.irr_pct >= 0 ? 'c-green' : '' } : null,
    { lbl: 'Cykle/mies.', val: fmt(s.cycles_per_month, 1),
      sub: (lowCycles ? '&#9888; moduł słabo wykorzystany • ' : '') + 'łącznie ' + fmt(s.cycles_total, 0) },
    { lbl: 'Marża − koszt przerobu', val: fmt(s.margin_above_throughput, 2, 'zł/kWh'),
      sub: 'marża ' + fmt(s.margin_per_kwh, 2) + ' − degradacja ' + fmt(s.throughput_cost_kwh, 2),
      cls: marginOk ? 'c-green' : '' },
    { lbl: 'Retro od ' + (s.retro_first_ym || '—'), val: pln(s.retro_total_savings),
      sub: s.retro_paid_back_ym ? 'moduł spłaciłby się w ' + s.retro_paid_back_ym
        : 'do dziś nie spłaciłby ceny ' + fmt(cfg.module_price_pln, 0, 'zł') },
    bs.s2_avg_monthly != null ? { lbl: 'Taryfa dynamiczna (S2)', val: pln(bs.s2_avg_monthly, 2),
      sub: 'śr./mies. przy cenach godzinowych RCE' } : null,
    { lbl: 'Energia przechwycona', val: kwh(s.total_charged_kwh),
      sub: 'oddane do domu ' + kwh(s.total_discharged_kwh) },
  ].filter(Boolean);
  document.getElementById('batKpiCards').innerHTML = cards.map(c =>
    '<div class="card ' + (c.cls || '') + '">' +
      '<div class="lbl">' + c.lbl + '</div>' +
      '<div class="val">' + c.val + '</div>' +
      (c.sub ? '<div class="sub">' + c.sub + '</div>' : '') +
    '</div>'
  ).join('');

  const rows = (bs.s1_months || []).filter(r => !r.is_current);
  const labels = rows.map(r => r.ym);
  const pvShift = rows.map(r => +(r.savings_pln - (r.arb_savings_pln || 0)).toFixed(2));
  const arb = rows.map(r => +(r.arb_savings_pln || 0).toFixed(2));
  const s2ByYm = {};
  (bs.s2_months || []).forEach(r => { if (!r.is_current) s2ByYm[r.ym] = r.savings_pln; });
  const s2line = labels.map(l => s2ByYm[l] != null ? s2ByYm[l] : null);

  if (_batMonthlyChart) _batMonthlyChart.destroy();
  _batMonthlyChart = new Chart(document.getElementById('batMonthlyChart'), {
    type: 'bar',
    data: { labels, datasets: [
      { label: 'Przesunięcie PV (S1)', data: pvShift, backgroundColor: 'rgba(37,99,235,0.75)', stack: 's1' },
      { label: 'Arbitraż G12w', data: arb, backgroundColor: 'rgba(234,179,8,0.80)', stack: 's1' },
      { label: 'Taryfa dynamiczna (S2)', data: s2line, type: 'line', borderColor: '#dc2626',
        backgroundColor: 'transparent', borderWidth: 2, pointRadius: 2, spanGaps: false },
    ]},
    options: { responsive: true, maintainAspectRatio: false,
      plugins: { legend: { position: 'top', labels: { boxWidth: 12, font: { size: 11 } } } },
      scales: { x: { stacked: true, ticks: { font: { size: 10 } } },
                y: { stacked: true, title: { display: true, text: 'zł/mies.' } } } },
  });

  let cum = 0;
  const cumData = rows.map(r => +(cum += r.savings_pln).toFixed(2));
  const priceLine = labels.map(() => cfg.module_price_pln);
  if (_batCumChart) _batCumChart.destroy();
  _batCumChart = new Chart(document.getElementById('batCumChart'), {
    type: 'line',
    data: { labels, datasets: [
      { label: 'Skumulowane oszczędności', data: cumData, borderColor: '#16a34a',
        backgroundColor: 'rgba(22,163,74,0.12)', fill: true, pointRadius: 0, borderWidth: 2 },
      { label: 'Cena modułu (' + fmt(cfg.module_price_pln, 0, 'zł') + ')', data: priceLine,
        borderColor: '#dc2626', borderDash: [6, 4], pointRadius: 0, borderWidth: 1.5, fill: false },
    ]},
    options: { responsive: true, maintainAspectRatio: false,
      plugins: { legend: { position: 'top', labels: { boxWidth: 12, font: { size: 11 } } } },
      scales: { x: { ticks: { font: { size: 10 } } }, y: { title: { display: true, text: 'zł' } } } },
  });

  const s3 = bs.s3 || {};
  document.getElementById('batSellBox').innerHTML =
    '<b>&#128176; Scenariusz S3 — sprzedaż z magazynu przy wysokim RCE (informacyjny):</b> ' +
    (s3.breakeven_sell_price_gross != null
      ? 'cykl „zmagazynuj nadwyżkę → sprzedaj w godzinie max RCE" zaczyna się opłacać od ceny sprzedaży <b>'
        + fmt(s3.breakeven_sell_price_gross, 2, 'zł/kWh') + '</b> (RCEm + koszt przerobu, po sprawności). '
        + 'Średnie dzienne maksimum RCE z analizowanych miesięcy: <b>'
        + (s3.months && s3.months.length
            ? fmt(s3.months.reduce((a, m) => a + m.avg_daily_max_rce_gross, 0) / s3.months.length, 2, 'zł/kWh') : '—')
        + '</b>; miesiące z dodatnią marżą: <b>' + (s3.profitable_months || 0) + '/' + (s3.months_analyzed || 0)
        + '</b>' + (s3.avg_margin_per_kwh != null ? ' (śr. marża ' + fmt(s3.avg_margin_per_kwh, 2, 'zł/kWh') + ')' : '') + '. '
        + 'Przy rozliczeniu RCEm sprzedaż z magazynu nie ma sensu (sprzedajesz po średniej miesięcznej) — scenariusz dotyczy przejścia na RCE godzinową.'
      : 'brak danych godzinowych RCE (cache add-onu obejmuje okres od 2024-07).');

  const allRows = bs.s1_months || [];
  let html = '<thead><tr><th>Miesiąc</th><th>Ładowanie kWh</th><th>Rozład. kWh</th>' +
    '<th>Szczyt przedpoł. kWh</th><th>Szczyt popoł. kWh</th><th>Poza szczytem kWh</th><th>Uniknięty zakup zł</th><th>Utracone RCEm zł</th>' +
    '<th>Arbitraż zł</th><th>Oszczędność zł</th><th>S2 dyn. zł</th><th>Pokrycie h</th></tr></thead><tbody>';
  for (let i = allRows.length - 1; i >= 0; i--) {
    const r = allRows[i];
    html += '<tr' + (r.is_current ? ' class="cur"' : '') + '><td>' + r.ym
      + (r.rcem_estimated ? ' <span class="proj-hint" title="RCEm szacowane (średnia znanych miesięcy)">≈</span>' : '') + '</td>' +
      '<td>' + fmt(r.charged_kwh + (r.arb_charged_kwh || 0), 1) + '</td>' +
      '<td>' + fmt(r.discharged_kwh + (r.arb_discharged_kwh || 0), 1) + '</td>' +
      '<td>' + fmt(r.disch_peak_kwh - (r.disch_evening_kwh || 0), 1) + '</td>' +
      '<td>' + fmt(r.disch_evening_kwh || 0, 1) + '</td>' +
      '<td>' + fmt(r.disch_offpeak_kwh, 1) + '</td>' +
      '<td>' + fmt(r.avoided_buy_pln, 2) + '</td>' +
      '<td>' + fmt(r.foregone_rcem_pln, 2) + '</td>' +
      '<td>' + fmt(r.arb_savings_pln, 2) + '</td>' +
      '<td><b>' + fmt(r.savings_pln, 2) + '</b></td>' +
      '<td>' + (s2ByYm[r.ym] != null ? fmt(s2ByYm[r.ym], 2) : '—') + '</td>' +
      '<td>' + r.hours + '</td></tr>';
  }
  document.getElementById('batTbl').innerHTML = html + '</tbody>';
  document.getElementById('batFoot').textContent =
    'Ceny stref z modułu taryf (katalog + korekty z zakładki Taryfa), RCEm z historii add-onu; „≈" = miesiąc bez opublikowanej RCEm. ' +
    'S2 liczone tylko dla miesięcy z cenami godzinowymi RCE (od 2024-07).';

  if (!_batCfgLoaded) {
    document.getElementById('batPrice').value  = cfg.module_price_pln;
    document.getElementById('batKwh').value    = cfg.usable_kwh;
    document.getElementById('batKw').value     = cfg.power_kw;
    document.getElementById('batEff').value    = cfg.roundtrip_eff;
    document.getElementById('batCycles').value = cfg.lifetime_cycles;
    document.getElementById('batStart').value  = cfg.start_month;
    document.getElementById('batArb').checked  = !!cfg.arbitrage_enabled;
    document.getElementById('batDynDist').value = cfg.dynamic_dist_gross;
    _batCfgLoaded = true;
  }
}

async function saveBatteryConfig() {
  const msg = document.getElementById('batMsg');
  msg.className = ''; msg.textContent = 'Przeliczanie…';
  const payload = {
    module_price_pln:  parseFloat(document.getElementById('batPrice').value),
    usable_kwh:        parseFloat(document.getElementById('batKwh').value),
    power_kw:          parseFloat(document.getElementById('batKw').value),
    roundtrip_eff:     parseFloat(document.getElementById('batEff').value),
    lifetime_cycles:   parseFloat(document.getElementById('batCycles').value),
    start_month:       document.getElementById('batStart').value,
    arbitrage_enabled: document.getElementById('batArb').checked,
    dynamic_dist_gross: parseFloat(document.getElementById('batDynDist').value),
  };
  try {
    const r = await fetch('api/battery_config', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const d = await r.json();
    if (!d.ok) throw new Error(d.error || 'HTTP ' + r.status);
    msg.className = 'ok'; msg.textContent = 'Zapisano i przeliczono ✓';
    _batCfgLoaded = false;
    await loadData();
  } catch (e) {
    msg.className = 'err'; msg.textContent = 'Błąd: ' + e.message;
  }
}

/* -- Przeliczenie historii cenami godzinowymi (autokonsumpcja i efekt baterii) -- */
function _scNoData(d) {
  return (d.no_data || []).length ? '. Bez pełnych danych godzinowych (część kwot bez zmian): ' + d.no_data.join(', ') : '';
}

function _scRepriceTable(d) {
  const rows = d.months.map(m =>
    '<tr><td>' + _esc(m.ym) + '</td>' +
    '<td>' + pln(m.old_pln, 2) + '</td><td>' + pln(m.new_pln, 2) + '</td>' +
    '<td>' + pln(m.old_battery_pln, 2) + '</td><td>' + pln(m.new_battery_pln, 2) + '</td>' +
    '<td>' + pln(m.benefit_pln, 2) + '</td>' +
    '<td>' + _esc(m.old_battery_pricing || '—') + ' → ' + _esc(m.new_battery_pricing || '—') + '</td>' +
    '<td>' + pln(m.delta_pln, 2) + '</td></tr>').join('');
  return '<table><thead><tr><th>Miesiąc</th><th>Autokons. było</th><th>Autokons. będzie</th>' +
    '<th>Bateria było</th><th>Bateria będzie</th><th>Korzyść</th><th>Wycena baterii</th><th>Różnica</th></tr></thead>' +
    '<tbody>' + rows + '</tbody></table>';
}

async function simulateScReprice() {
  const sim = document.getElementById('scRepriceSim');
  const apply = document.getElementById('scRepriceApply');
  const msg = document.getElementById('scRepriceMsg');
  const out = document.getElementById('scRepriceResult');
  sim.disabled = true; apply.disabled = true;
  msg.className = ''; msg.textContent = 'Symuluję…'; out.innerHTML = '';
  try {
    const d = await tfxGet('api/historic/simulate-sc-reprice', { method: 'POST' });
    out.innerHTML = _scRepriceTable(d);
    msg.textContent = 'Łączna różnica: ' + pln(d.total_delta_pln, 2) + ' (nic nie zapisano)' + _scNoData(d);
    apply.disabled = false;
  } catch (e) {
    msg.className = 'err'; msg.textContent = 'Błąd: ' + e.message;
  }
  sim.disabled = false;
}

async function applyScReprice() {
  if (!confirm('Zapisać przeliczoną historię?\nPrzed zapisem powstanie kopia historic.json.')) return;
  const sim = document.getElementById('scRepriceSim');
  const apply = document.getElementById('scRepriceApply');
  const msg = document.getElementById('scRepriceMsg');
  sim.disabled = true; apply.disabled = true;
  msg.className = ''; msg.textContent = 'Zapisuję…';
  try {
    const d = await tfxGet('api/historic/apply-sc-reprice', { method: 'POST' });
    document.getElementById('scRepriceResult').innerHTML = _scRepriceTable(d);
    msg.className = 'ok'; msg.textContent = 'Zapisano, różnica: ' + pln(d.total_delta_pln, 2) +
      ((d.skipped_changed || []).length ? '. Pominięto miesiące zmienione w trakcie: ' + d.skipped_changed.join(', ') + ' (powtórz symulację)' : '') + _scNoData(d);
    await loadData();
  } catch (e) {
    msg.className = 'err'; msg.textContent = 'Błąd: ' + e.message;
    apply.disabled = false;
  }
  sim.disabled = false;
}

async function loadData() {
  try {
    const resp = await fetch('api/data');
    if (resp.status === 202) {
      document.getElementById('updated').textContent = 'Oczekiwanie na pierwsze dane…';
      return;
    }
    if (!resp.ok) throw new Error('HTTP ' + resp.status);
    const d = await resp.json();
    if (d.status !== 'ok') return;

    document.getElementById('loading').style.display = 'none';
    document.getElementById('content').style.display = '';
    if (!_routeReady) { _routeReady = true; applyRoute(); }
    document.getElementById('updated').textContent = 'Aktualizacja: ' + (d.updated_at || '—');

    const badge = document.getElementById('rcemBadge');
    if (badge) {
      const st = d.summary.rcem_scrape_status || 'pending';
      const labels = { ok: 'RCEm OK', pending: 'oczekuje', retrying: 'sprawdzam', error: 'błąd' };
      badge.textContent = labels[st] || st;
      badge.className = 'rcem-badge ' + st;
    }

    const systemKwp = d.summary.specific_yield > 0
      ? d.summary.total_produced_kwh / d.summary.specific_yield
      : 6.72;

    renderCards(d.summary, d.deposit, d.forecast_score);
    renderAccuracy(d.forecast_score);
    renderBarChart(d.records);
    renderRcemChart(d.records);
    renderAutarkiaChart(d.records);
    renderProdChart(d.records);
    renderArbitrageChart(d.records);
    renderNetCostChart(d.records);
    renderPriceSpreadChart(d.records);
    renderYieldChart(d.records, systemKwp);
    renderEnergyBalChart(d.records);
    renderYearCompChart(d.records);
    renderProdRankChart(d.records);
    renderHistTable([...d.records].reverse(), d.summary.month_closed, d.invoices || []);
    renderPredTable(d.predictions, d.summary, d.summary.avg_window);
    renderYearsTable(d.records, systemKwp);
    renderInvoicesTab(d.invoices || [], d.tariff_drift, d.records, d.layouts_summary, d.cost_breakdown, d.rate_trend, d.deposit);
    if (d.rce_comparison) renderRceTab(d.rce_comparison);
    renderBatteryTab(d.battery_sim);
    renderHeatpumpTab(d.heatpump, !!d.heatpump_enabled);
    renderForecastTab(d.lifetime_forecast, d.summary);
    // v0.17.0
    _lastRecords = d.records || [];
    _lastInvoices = d.invoices || [];
    _lastRateTrend = d.rate_trend || null;
    _lastSummary = d.summary;
    renderFanChart(d.records, d.predictions, d.summary.gross_investment, d.summary.net_investment);
    renderYoyTile(d.yoy);
    renderCpiRealChart(d.records);
    renderDegradChart(d.degradation);
    _populateWaterfallSelect(d.records);
    redrawWaterfall();
    _populateSankeySelect(d.records);
    try { redrawSankey(); } catch (e) { console.warn('sankey:', e); }
    renderDepositSection(d.deposit, d.invoices || []);
    // v0.27.0: nowe wykresy
    renderBillChart(d.records);
    renderCo2Chart(d.records, d.summary.co2_factor_kg_kwh || 0.597);
    renderRateTrendChart(d.rate_trend);
    if (d.version) document.getElementById('appVer').textContent = 'v' + d.version;
    _refreshPaymentBar();
  } catch (e) {
    document.getElementById('updated').textContent = 'Blad polaczenia';
    console.error(e);
  }
}

/* -- Invoice upload -- */
async function uploadInvoices() {
  const input = document.getElementById('invoiceFiles');
  const msg   = document.getElementById('invoiceMsg');
  msg.className = ''; msg.textContent = 'Wgrywanie...';
  if (!input.files || input.files.length === 0) {
    msg.className = 'err'; msg.textContent = 'Wybierz przynajmniej jeden plik PDF'; return;
  }
  const fd = new FormData();
  for (const f of input.files) fd.append('files', f);
  try {
    const r = await fetch('api/invoice/upload', {method: 'POST', body: fd});
    const d = await r.json();
    if (d.ok) {
      const ok      = (d.results || []).filter(x => x.ok);
      const stubs   = (d.results || []).filter(x => !x.ok && x.needs_training);
      const hardErr = (d.results || []).filter(x => !x.ok && !x.needs_training);
      let parts = [];
      if (ok.length)      parts.push('Wgrano: ' + ok.map(x => x.month).join(', '));
      if (stubs.length)   parts.push('⚠ Dodano do treningu: ' + stubs.map(x => x.filename).join(', ') + ' — kliknij Trenuj w tabeli poniżej');
      if (hardErr.length) parts.push('Błąd: ' + hardErr.map(x => x.filename + ': ' + x.error).join('; '));
      msg.className = hardErr.length ? 'err' : (stubs.length ? '' : 'ok');
      msg.style.color = stubs.length && !hardErr.length ? '#b7791f' : '';
      msg.textContent = parts.join('; ') || 'Gotowe';
      setTimeout(loadData, 1500);
    } else {
      msg.className = 'err'; msg.textContent = 'Blad: ' + (d.error || 'nieznany');
    }
  } catch(e) {
    msg.className = 'err'; msg.textContent = 'Blad polaczenia';
  }
}

/* -- eBOK auto-import -- */
async function ebokSync() {
  const btn = document.getElementById('ebokSyncBtn');
  const msg = document.getElementById('ebokMsg');
  btn.disabled = true;
  msg.className = ''; msg.textContent = 'Synchronizacja z eBOK...';
  try {
    const r = await fetch('api/ebok/sync', {method: 'POST'});
    const d = await r.json();
    if (d.ok) {
      const imported = d.imported || [];
      let parts = [];
      parts.push(imported.length ? 'Pobrano: ' + imported.join(', ') : 'Brak nowych dokumentów');
      if ((d.needs_training || []).length)
        parts.push('⚠ trening: ' + d.needs_training.join(', '));
      const notFound = d.not_found || [];
      if (notFound.length)
        parts.push('⚠ nie pobrano PDF: ' + notFound.join(', '));
      msg.className = (d.needs_training || []).length || notFound.length ? '' : 'ok';
      msg.textContent = parts.join('; ');
      if (imported.length) setTimeout(loadData, 1500);
    } else if (d.blocked) {
      msg.className = 'err';
      msg.textContent = 'eBOK zablokowane do ' + (d.blocked_until || '?') + ' — spróbuj później';
    } else {
      msg.className = 'err'; msg.textContent = 'Błąd: ' + (d.error || 'nieznany');
    }
  } catch (e) {
    msg.className = 'err'; msg.textContent = 'Błąd połączenia';
  } finally {
    btn.disabled = false;
  }
}

/* -- Okresy taryf (tariff_periods) — edytor w sekcji „eBOK i faktury” -- */
let _tpRows = [], _tpLoaded = false;

function _tpOptions() { return _TSIM_ALL.filter(t => !t.startsWith('dyn')); }

function _tpReadRows() {
  _tpRows = [...document.querySelectorAll('#tariffPeriodsRows .tp-row')].map(r => ({
    tariff: r.querySelector('select').value,
    from: r.querySelector('input').value,
  }));
}

function _tpRender() {
  const box = document.getElementById('tariffPeriodsRows');
  if (!box) return;
  const opts = _tpOptions();
  box.innerHTML = _tpRows.map((row, i) => {
    const o = opts.includes(row.tariff) ? opts : opts.concat([row.tariff]);
    return '<div class="tp-row" style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:6px">' +
      '<select aria-label="Taryfa okresu ' + (i + 1) + '">' +
      o.map(t => '<option value="' + _esc(t) + '"' + (t === row.tariff ? ' selected' : '') + '>' + _esc(t) + '</option>').join('') +
      '</select>' +
      '<input type="date" aria-label="Od" value="' + _esc(row.from || '') + '">' +
      (i === 0 ? '<span class="tf-muted" style="font-size:12px">pusta data = od zawsze</span>' : '') +
      '<button type="button" onclick="tariffPeriodRemove(' + i + ')">Usuń</button></div>';
  }).join('') || '<p class="tf-muted">Brak ręcznych okresów.</p>';
}

async function _tpLoad() {
  try {
    const r = await fetch('api/tariff_periods');
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const d = await r.json();
    if (!d.ok) throw new Error(d.error || 'błąd API');
    _tpRows = (d.periods || []).map(p => ({ tariff: p.tariff, from: p.from || '' }));
    _tpLoaded = true;
    _tpRender();
  } catch (e) {
    const box = document.getElementById('tariffPeriodsRows');
    if (box) box.innerHTML = '<p class="tf-muted">Okresy niedostępne: ' + _esc(e.message) + '</p>';
  }
}

function tariffPeriodAdd() {
  _tpReadRows();
  const opts = _tpOptions(), b = _tfBase();
  _tpRows.push({ tariff: opts.includes(b) ? b : opts[0], from: '' });
  _tpRender();
}

function tariffPeriodRemove(i) {
  _tpReadRows();
  _tpRows.splice(i, 1);
  _tpRender();
}

async function tariffPeriodsSave() {
  const msg = document.getElementById('ebokMsg');
  _tpReadRows();
  const periods = _tpRows.map(row => ({ tariff: row.tariff, from: row.from || null }));
  const bad = periods.findIndex((p, i) => i > 0 && !p.from);
  if (bad >= 0) { msg.className = 'err'; msg.textContent = 'Okres ' + (bad + 1) + ': podaj datę początku'; return; }
  msg.className = ''; msg.textContent = 'Zapisywanie okresów taryf...';
  try {
    const r = await fetch('api/tariff_periods', {method: 'PUT', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({periods})});
    const d = await r.json().catch(() => ({}));
    if (!r.ok || d.ok === false) { msg.className = 'err'; msg.textContent = 'Błąd: ' + (d.error || 'HTTP ' + r.status); return; }
    msg.className = 'ok'; msg.textContent = 'Zapisano okresy taryf';
    loadTsimTab();
  } catch (e) { msg.className = 'err'; msg.textContent = 'Błąd połączenia'; }
}

/* -- Pasek statusu platnosci (docs/ROADMAP_EBOK_PAYMENT_STATUS.md Etap 3) -- */
function _plMoney(v) { return Number(v).toFixed(2).replace('.', ',') + ' zł'; }

function _renderLastPayment(lp, mismatches) {
  const line = document.getElementById('lastPaymentLine');
  if (!line) return;
  if (!lp) { line.style.display = 'none'; return; }
  const dd = lp.date.split('-');
  let text = 'Ostatnia wpłata ' + _plMoney(lp.amount) + ' (' + dd[2] + '.' + dd[1] + ') → ' + lp.signatures.join(', ');
  const cov = Object.values(lp.deposit_covered || {}).reduce((a, b) => a + b, 0);
  if (cov > 0) text += ' · depozyt pokrył ' + _plMoney(cov);
  line.textContent = text;
  (mismatches || []).forEach(m => {
    const row = document.createElement('div');
    row.textContent = '⚠ Rozbieżność wpłat: ' + m.signature + ' rozliczono ' + _plMoney(m.settled) +
      ', na fakturze ' + _plMoney(m.amount_due) + ' ';
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'payment-dismiss';
    btn.textContent = 'Zignoruj';
    btn.addEventListener('click', async () => {
      btn.disabled = true;
      try {
        const r = await fetch('api/ebok/payment-status/dismiss', {
          method: 'POST', headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({signature: m.signature})});
        if (r.ok || r.status === 404) { _refreshPaymentBar(); return; }  // 404 = już nieaktualna
        console.error('Zignoruj rozbieżność: HTTP ' + r.status);
      } catch (e) { console.error('Zignoruj rozbieżność:', e); }
      btn.disabled = false;
    });
    row.appendChild(btn);
    line.appendChild(row);
  });
  line.style.display = '';
}

async function _refreshPaymentBar() {
  const bar = document.getElementById('paymentBar');
  if (!bar) return;
  try {
    const r = await fetch('api/ebok/payment-status');
    const d = await r.json();
    _renderLastPayment(d.last_payment, d.mismatches);
    const a = d.active;
    if (!a) { bar.style.display = 'none'; return; }
    const amount = a.amount_gross_pln != null ? a.amount_gross_pln.toFixed(2).replace('.', ',') + ' zl' : '';
    const dueFmt = a.due_date.split('-').reverse().join('.');
    let when;
    if (a.days_until_due < 0) when = 'termin minal ' + (-a.days_until_due) + ' dni temu';
    else if (a.days_until_due === 0) when = 'termin platnosci dzis';
    else if (a.days_until_due === 1) when = 'termin platnosci jutro';
    else when = 'termin platnosci za ' + a.days_until_due + ' dni';
    bar.className = 'payment-bar ' + a.urgency;
    bar.textContent = 'Faktura ' + a.signature + (amount ? ': ' + amount : '') + ' — ' + when + ' (' + dueFmt + '), nadal niezaplacona.';
    bar.style.display = '';
  } catch (e) { /* cicho — nieblokujące */ }
}

async function _refreshEbokStatus() {
  const btn = document.getElementById('ebokSyncBtn');
  const msg = document.getElementById('ebokMsg');
  if (!btn || !msg) return;
  try {
    const r = await fetch('api/ebok/status');
    const d = await r.json();
    if (!d.configured) {
      btn.style.display = 'none';
      return;
    }
    btn.style.display = '';
    if (msg.textContent) return;  // nie nadpisuj wyniku właśnie zakończonej synchronizacji
    if (d.blocked_until) {
      msg.textContent = 'zablokowane do ' + d.blocked_until;
    } else if (d.last_sync) {
      msg.textContent = 'ostatnia synchronizacja: ' + d.last_sync.replace('T', ' ').slice(0, 16);
    } else {
      msg.textContent = 'jeszcze nie synchronizowano';
    }
  } catch (e) { /* cicho — nieblokujące */ }
}

/* ─────────────────────────────────────────────────────────────
   Faktury tab renderer
   ───────────────────────────────────────────────────────────── */
function renderInvoicesTab(invoices, tariffDrift, records, layoutsSummary, costBreakdown, rateTrend, deposit) {
  _renderInvKpiCards(invoices, tariffDrift, records, rateTrend, deposit);
  _renderDriftBanner(tariffDrift);
  _renderCoverageGrid(invoices, records);
  _renderCostBreakdown(costBreakdown);
  _refreshEbokStatus();
  if (!_tpLoaded) _tpLoad();
  renderRateTrendChart(rateTrend);
  // wykres depozytu rysuje renderDepositSection (fallback: renderDepositChart)
  _renderInvoiceTable(invoices);
  _renderLayoutsPanel(layoutsSummary);
}

/* Cost breakdown: totals table + per-month stacked chart, with netto/brutto toggle */
let _costBreakdownData = null, _costBreakdownMode = 'brutto';

function _setCostBreakdownMode(mode) {
  _costBreakdownMode = mode;
  _renderCostBreakdown(_costBreakdownData);
}

function _renderCostBreakdown(breakdown) {
  _costBreakdownData = breakdown;
  const toggleWrap = document.getElementById('costBreakdownToggle');
  const tableWrap = document.getElementById('costBreakdownTableWrap');
  const note = document.getElementById('costBreakdownNote');
  if (!tableWrap) return;

  if (toggleWrap) {
    const btnClass = mode => 'cost-toggle-btn' + (_costBreakdownMode === mode ? ' active' : '');
    toggleWrap.innerHTML =
      '<button class="' + btnClass('netto') + '" onclick="_setCostBreakdownMode(\'netto\')">Netto</button>' +
      '<button class="' + btnClass('brutto') + '" onclick="_setCostBreakdownMode(\'brutto\')">Brutto</button>';
  }

  if (!breakdown || !breakdown.components || breakdown.components.length === 0) {
    tableWrap.innerHTML = '<p style="color:var(--muted);font-size:13px">Brak danych — wgraj faktury, aby zobaczyć rozbicie kosztów.</p>';
    if (note) note.textContent = '';
    if (_costBreakdownChart) { _costBreakdownChart.destroy(); _costBreakdownChart = null; }
    return;
  }

  const mult = _costBreakdownMode === 'brutto' ? 1.23 : 1.0;
  const grand = breakdown.grand_total_net * mult;

  let rows = '';
  breakdown.components.forEach(c => {
    rows += '<tr><td>' + c.label + '</td>' +
      '<td style="text-align:right">' + pln(c.total_net * mult, 2) + '</td>' +
      '<td style="text-align:right;color:var(--muted)">' + pct(c.share_pct) + '</td></tr>';
  });
  if (_costBreakdownMode === 'netto') {
    // Informational row so netto + VAT reconciles to the brutto total below
    rows += '<tr style="color:var(--muted)"><td>VAT (23%)</td>' +
      '<td style="text-align:right">' + pln(breakdown.grand_total_net * 0.23, 2) + '</td><td></td></tr>';
  }

  tableWrap.innerHTML =
    '<table style="width:100%;border-collapse:collapse;font-size:12px">' +
    '<thead><tr style="border-bottom:2px solid var(--border);font-size:11px">' +
      '<th style="text-align:left">Składnik</th><th style="text-align:right">Kwota</th><th style="text-align:right">% udziału</th>' +
    '</tr></thead><tbody>' + rows + '</tbody>' +
    '<tfoot><tr style="border-top:2px solid var(--border);font-weight:700">' +
      '<td>Razem</td><td style="text-align:right">' + pln(grand, 2) + '</td><td></td>' +
    '</tr></tfoot></table>';

  if (note) {
    note.textContent = breakdown.any_reconstructed
      ? 'Część wartości oszacowana ze stawek × kWh — przelicz z PDF (przycisk „↻ PDF” w tabeli faktur) dla kwot z faktury.'
      : '';
  }

  const ctx = document.getElementById('costBreakdownChart');
  if (!ctx) return;
  if (_costBreakdownChart) _costBreakdownChart.destroy();
  const palette = ['#3182ce','#38a169','#d69e2e','#805ad5','#dd6b20','#319795','#718096','#e53e3e','#0bc5ea','#d53f8c','#a0aec0'];
  const datasets = breakdown.components.map((c, i) => ({
    label: c.label,
    data: breakdown.per_month.series[c.key].map(v => v != null ? v * mult : null),
    backgroundColor: palette[i % palette.length],
  }));
  _costBreakdownChart = new Chart(ctx, {
    type: 'bar',
    data: { labels: breakdown.per_month.labels, datasets },
    options: {
      responsive: true, maintainAspectRatio: false,
      plugins: { legend: { position: 'top', labels: { boxWidth: 10, font: { size: 10 } } } },
      scales: {
        x: { stacked: true, ticks: { font: { size: 9 }, maxRotation: 45 } },
        y: { stacked: true, ticks: { callback: v => v + ' zł', font: { size: 10 } } },
      },
    },
  });
}

/* KPI summary cards: ostatnia faktura, średni koszt, efektywna zł/kWh, depozyt */
function _renderInvKpiCards(invoices, tariffDrift, records, rateTrend, deposit) {
  const wrap = document.getElementById('invKpiCards');
  if (!wrap) return;
  const sorted = [...invoices].filter(i => i.month).sort((a,b) => b.month.localeCompare(a.month));
  const latest = sorted[0] || null;

  const kpiStyle = 'min-width:160px;padding:12px 16px;background:var(--card);border-radius:var(--radius);box-shadow:var(--shadow);flex:1 1 160px';
  const lbl = (t) => '<div style="font-size:11px;color:var(--muted);margin-bottom:4px">' + t + '</div>';
  const val = (v, sml) => '<div style="font-size:18px;font-weight:700">' + v +
    (sml ? '<span style="font-size:12px;font-weight:400;color:var(--muted);margin-left:4px">' + sml + '</span>' : '') +
    '</div>';

  let html = '';
  // Ostatnia faktura
  const lastInv = latest ? (latest.amount_due != null ? latest.amount_due.toFixed(2) + ' zł' : '—') : '—';
  const lastMon = latest ? latest.month : '—';
  html += '<div style="' + kpiStyle + '">' + lbl('Ostatnia faktura (' + lastMon + ')') + val(lastInv) + '</div>';

  // Średni koszt: średnia amount_due z ostatnich 12 faktur
  const amts = sorted.slice(0, 12).map(i => i.amount_due).filter(v => v != null);
  const avg = amts.length ? amts.reduce((a, b) => a + b, 0) / amts.length : null;
  html += '<div style="' + kpiStyle + '">' + lbl('Średni koszt faktury') +
    val(avg != null ? avg.toFixed(2) + ' zł' : '—', amts.length ? 'z ' + amts.length + ' fakt.' : '') + '</div>';

  // Efektywna zł/kWh
  const eff = rateTrend ? rateTrend.latest_effective_gross_per_kwh : null;
  html += '<div style="' + kpiStyle + '">' + lbl('Efektywna cena brutto') +
    val(eff != null ? Number(eff).toFixed(4) + ' zł/kWh' : '—') + '</div>';

  // Depozyt: saldo jak w kaflu karty głównej (_invoiceCards)
  const depBal = deposit ? (deposit.balance_estimate ?? deposit.balance_model) : null;
  const depUsed = latest ? (latest.month_total ? latest.month_total.deposit_used : latest.deposit_used) : null;
  html += '<div style="' + kpiStyle + '">' + lbl('Saldo depozytu') +
    val(depBal != null ? depBal.toFixed(2) + ' zł' : '—') +
    (depUsed != null ? '<div style="font-size:11px;color:var(--muted)">zdjęto w ostatnim miesiącu: ' +
      depUsed.toFixed(2) + ' zł</div>' : '') + '</div>';

  wrap.innerHTML = html;

  // Pokrycie i status dryfu — w zwijanej sekcji pokrycia
  const cov = document.getElementById('invCoverageSummary');
  if (cov) {
    const totalHistoric = (records || []).filter(r => !r.is_current).length;
    const covered = invoices.filter(i => i.reconciled).length;
    const coveragePct = totalHistoric > 0 ? Math.round(covered / totalHistoric * 100) : 0;
    const hasDrift = _hasDrift(tariffDrift);
    const driftTxt = hasDrift ? '⚠ zmiana stawek' : '✓ stawki OK';
    const driftCol = hasDrift ? '#e67e22' : '#27ae60';
    cov.innerHTML = '<div style="' + kpiStyle + '">' + lbl('Pokrycie faktury') +
      val(covered + ' / ' + totalHistoric, coveragePct + '%') + '</div>' +
      '<div style="' + kpiStyle + '">' + lbl('Status taryfy') +
      '<div style="font-size:15px;font-weight:700;color:' + driftCol + '">' + driftTxt + '</div></div>';
  }
}

function _hasDrift(d) {
  return !!d && !!(d.peak || d.offpeak || d.fixed_net || _G13_ZONES.some(z => d[z[0]]));
}

/* Drift banner */
function _renderDriftBanner(tariffDrift) {
  const banner = document.getElementById('tariffDriftBanner');
  if (!banner) return;
  if (_hasDrift(tariffDrift)) {
    let msgs = [];
    _G13_ZONES.forEach(z => { const d = tariffDrift[z[0]];
      if (d) msgs.push(z[2] + ': skonfig. ' + d.configured + ' → faktura ' + d.invoice + ' zł/kWh'); });
    if (tariffDrift.peak)      msgs.push('szczyt: skonfig. ' + tariffDrift.peak.configured + ' → faktura ' + tariffDrift.peak.invoice + ' zł/kWh');
    if (tariffDrift.offpeak)   msgs.push('poza szczytem: skonfig. ' + tariffDrift.offpeak.configured + ' → faktura ' + tariffDrift.offpeak.invoice + ' zł/kWh');
    if (tariffDrift.fixed_net) msgs.push('opłaty stałe (net): oczekiwano ' + tariffDrift.fixed_net.expected + ' → faktura ' + tariffDrift.fixed_net.invoice + ' zł/mc');
    // Informational, not actionable: symulacja taryf już automatycznie
    // korzystają ze stawek z najnowszej faktury — config.yaml jest tu tylko
    // wartością zapasową (fallback), gdy żadna faktura nie jest jeszcze wgrana.
    banner.innerHTML = 'ℹ Stawki z konfiguracji różnią się od najnowszej faktury: ' + msgs.join('; ') +
      '. Symulacja taryf używa już automatycznie stawek z faktury — ' +
      'config.yaml służy tylko jako wartość zapasowa, aktualizacja opcjonalna.';
    banner.style.background = '#e7f3ff';
    banner.style.borderLeft = '4px solid #3182ce';
    banner.style.display = '';
  } else {
    banner.style.display = 'none';
  }
}

/* Coverage grid */
function _renderCoverageGrid(invoices, records) {
  const wrap = document.getElementById('invCoverageGrid');
  if (!wrap) return;

  const PL_MONTHS_SHORT = ['Sty','Lut','Mar','Kwi','Maj','Cze','Lip','Sie','Wrz','Paź','Lis','Gru'];

  // Build set of historic months from records (exclude current/live)
  const historicMonths = new Set((records || []).filter(r => !r.is_current).map(r => r.month_key));
  const invMap = {};
  (invoices || []).forEach(i => { invMap[i.month] = i; });

  // Determine years range
  const allYears = new Set([...(records || []).map(r => r.month_key ? r.month_key.substring(0,4) : null).filter(Boolean)]);
  if (!allYears.size) { wrap.innerHTML = '<p style="color:var(--muted);font-size:13px">Brak danych.</p>'; return; }
  const years = [...allYears].sort();

  const chipBase = 'display:inline-flex;align-items:center;justify-content:center;width:38px;height:28px;border-radius:4px;font-size:10px;font-weight:600;cursor:default;margin:1px;position:relative;';
  let html = '<table style="border-collapse:separate;border-spacing:0;font-size:11px"><tbody>';

  for (const y of years) {
    html += '<tr><td style="padding-right:8px;font-weight:600;font-size:12px;white-space:nowrap">' + y + '</td>';
    for (let m = 1; m <= 12; m++) {
      const mk = y + '-' + String(m).padStart(2,'0');
      const inHistory = historicMonths.has(mk);
      const inv = invMap[mk];
      let bg, color, title;
      if (!inHistory) {
        bg = 'var(--bg)'; color = '#bbb'; title = mk + ': brak danych';
      } else if (!inv) {
        bg = '#e2e8f0'; color = '#555'; title = mk + ': brak faktury';
      } else if (inv.reconciled) {
        bg = '#c6f6d5'; color = '#22543d'; title = mk + ': faktura uzgodniona';
        if (inv.amount_due != null) title += ' • ' + inv.amount_due.toFixed(2) + ' zł';
      } else {
        bg = '#fef3c7'; color = '#92400e'; title = mk + ': faktura wgrana, oczekuje na zamknięcie miesiąca';
      }
      const warn = inv && inv.warnings_count > 0 ? '<span style="position:absolute;top:1px;right:2px;font-size:8px;color:#c0392b">⚠</span>' : '';
      html += '<td><div style="' + chipBase + 'background:' + bg + ';color:' + color + '" title="' + title.replace(/"/g,'&quot;') + '">' +
        PL_MONTHS_SHORT[m-1] + warn + '</div></td>';
    }
    html += '</tr>';
  }
  html += '</tbody></table>';
  wrap.innerHTML = html;
}

/* Deposit trend chart */
function renderDepositChart(invoices) {
  const ctx = document.getElementById('depositChart');
  if (!ctx) return;
  const sorted = [...(invoices||[])].filter(i => i.month).sort((a,b) => a.month.localeCompare(b.month));
  const labels = sorted.map(i => i.month);
  const data   = sorted.map(i => i.deposit_previous != null ? i.deposit_previous : null);
  if (_depositChart) _depositChart.destroy();
  _depositChart = new Chart(ctx, {
    type: 'line',
    data: {
      labels,
      datasets: [{
        label: 'Saldo depozytu (zł)',
        data,
        borderColor: '#3182ce',
        backgroundColor: 'rgba(49,130,206,0.08)',
        tension: 0.3,
        fill: true,
        pointRadius: 4,
        spanGaps: false,
      }]
    },
    options: {
      responsive: true, maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { ticks: { font: { size: 10 } } },
        y: { ticks: { callback: v => v + ' zł' } },
      }
    }
  });
}

/* Invoice table with click-to-expand detail rows */
/* Strefy taryfy faktury: G13 (3 strefy, pola *_gross stref) albo G12W/G11 (szczyt/poza). */
const _G13_ZONES = [['morning', 'przedpoł.', 'przedpołudniowa'], ['evening', 'popoł.', 'popołudniowa'], ['other', 'pozost.', 'pozostałe godziny']];
function _isG13(inv) { return String(inv.tariff || '').startsWith('G13') || _G13_ZONES.some(z => inv[z[0] + '_gross'] != null); }
function _zoneRates(inv) {
  if (_isG13(inv)) return _G13_ZONES.map(z => [z[1], inv[z[0] + '_gross']]);   // brakująca strefa → „—”, nie znika
  return [['szczyt', inv.peak_gross], ['poza', inv.offpeak_gross]].filter(r => r[1] != null);
}
function _zoneRatesCell(inv) {
  const rates = _zoneRates(inv);
  if (rates.length === 0) return '<td style="text-align:right;font-size:11px">—</td>';
  return '<td style="text-align:right;font-size:11px"><table style="width:auto;margin-left:auto;border-collapse:collapse;font-size:11px;line-height:1.45">' +
    rates.map(r => '<tr><td style="color:var(--muted);padding:0 6px 0 0;border:none;font-weight:400;text-align:left">' + r[0] +
      '</td><td style="text-align:right;padding:0;border:none;font-weight:400;font-variant-numeric:tabular-nums">' + (r[1] != null ? r[1].toFixed(4) : '—') + '</td></tr>').join('') +
    '</table></td>';
}
/* Panel szczegółów: wartości per strefa jako „etykieta: wartość” (G13: 3 strefy, inaczej szczyt/poza). */
function _zoneLines(inv, field, fmt) {
  if (_isG13(inv)) return _G13_ZONES.map(z => z[2] + ': ' + fmt(inv[field.replace('{z}', z[0])])).join('<br>');
  return null;
}

function _renderInvoiceTable(invoices) {
  const wrap = document.getElementById('invoiceTableWrap');
  if (!wrap) return;
  if (!invoices || invoices.length === 0) {
    wrap.innerHTML = '<p style="color:var(--muted);font-size:13px">Brak wgranych faktur. Wgraj PDF powyżej, aby uzgodnić dane rozliczeniowe.</p>';
    return;
  }

  const n4 = v => v != null ? v.toFixed(4) : '-';
  const n2 = v => v != null ? v.toFixed(2) : '-';
  const n0 = v => v != null ? v.toFixed(0) : '-';

  const sorted = [...invoices].sort((a,b) => {
    // stubs sort before real months; real months sort newest-first
    if (a.is_stub && !b.is_stub) return -1;
    if (!a.is_stub && b.is_stub) return 1;
    const ka = a.month || a.key || '';
    const kb = b.month || b.key || '';
    return kb.localeCompare(ka);
  });

  // Panel szczegółów faktury — wspólny dla faktury głównej i jej części (FAKTURA 1/2…)
  const _invDetailHtml = function(inv) {
    return '<div style="display:flex;gap:24px;flex-wrap:wrap;font-size:12px">' +
        '<div><b>Sprzedaż energii (net zł/kWh)</b><br>' +
          (_zoneLines(inv, 'energy_{z}_net', n4) ||
        ('Szczyt: ' + n4(inv.energy_peak_net) + '<br>' + 'Poza szczytem: ' + n4(inv.energy_offpeak_net))) +
        '</div>' +
        '<div><b>Dystrybucja zmienna (net zł/kWh)</b><br>' +
          (_zoneLines(inv, 'dist_var_{z}_net', n4) ||
        ('Skł. zmienny szczyt: ' + n4(inv.dist_var_peak_net) + '<br>' + 'Skł. zmienny poza: ' + n4(inv.dist_var_offpeak_net))) + '<br>' +
          'Jakościowa: ' + n4(inv.dist_jakosciowa_net) + '<br>' +
          'OZE: ' + n4(inv.dist_oze_net) + '<br>' +
          'Kogeneracja: ' + n4(inv.dist_kogeneracja_net) +
        '</div>' +
        '<div><b>Opłaty stałe (net zł/mc)</b><br>' +
          'Mocowa: ' + n2(inv.fixed_mocowa_net) + '<br>' +
          'Abonament: ' + n2(inv.fixed_abonament_net) + '<br>' +
          'Skł. stały siec.: ' + n2(inv.fixed_stalysieciowy_net) +
          (inv.fixed_total_net != null ? '<br><b>Suma: ' + inv.fixed_total_net.toFixed(2) + ' zł</b>' : '') +
        '</div>' +
        '<div><b>Depozyt prosumencki (zł)</b><br>' +
          'Bieżący okres: ' + n2(inv.deposit_current) + '<br>' +
          'Z poprzednich: ' + n2(inv.deposit_previous) + '<br>' +
          'Rozliczony: ' + n2(inv.deposit_used) +
        '</div>' +
        '<div><b>' + (_isG13(inv) ? 'Import per strefa (kWh)' : 'Import szczyt/poza (kWh)') + '</b><br>' +
          (_zoneLines(inv, 'imported_kwh_{z}', n0) ||
        ('Szczyt: ' + n0(inv.imported_kwh_peak) + '<br>' + 'Poza: ' + n0(inv.imported_kwh_offpeak))) + '<br>' +
          'Blended gross: ' + n4(inv.blended_gross) + ' zł/kWh<br>' +
          'Śr. cena: ' + n4(inv.avg_price) + ' zł/kWh' +
        '</div>' +
        (_isG13(inv)
          ? '<div><b>Eksport per strefa (kWh)</b><br>' + _zoneLines(inv, 'exported_kwh_{z}', n0) + '</div>'
          : '') +
        (inv.warnings && inv.warnings.length > 0
          ? '<div><b style="color:#c0392b">Ostrzeżenia parsera</b><br>' +
        inv.warnings.map(w => '⚠ ' + w).join('<br>') + '</div>'
          : '') +
      '</div>';
  };

  let rows = '';
  sorted.forEach((inv, idx) => {
    const isStub = inv.is_stub || inv.needs_training;
    let statusCell, monthCell;

    if (isStub) {
      statusCell = '<span style="background:#fed7d7;color:#c0392b;padding:2px 6px;border-radius:3px;font-size:11px;font-weight:600">wymaga treningu</span>';
      const errTip = (inv.parse_error || '').replace(/"/g,'&quot;');
      monthCell = '<span style="color:var(--muted);font-size:11px" title="' + errTip + '">' +
        (inv.filename || inv.key || '?') + '</span>';
    } else {
      const chk = inv.reconciled
        ? '<span style="color:#27ae60;font-weight:700">✓</span>'
        : '<span style="color:#e67e22">…</span>';
      statusCell = chk;
      monthCell = (inv.month || '?') +
        (inv.billing_period_raw ? '<br><span style="font-size:10px;color:var(--muted)">' + inv.billing_period_raw + '</span>' : '');
    }

    const dI  = inv.diff_imported_kwh != null ? (inv.diff_imported_kwh >= 0 ? '+' : '') + inv.diff_imported_kwh.toFixed(0) : '—';
    const dE  = inv.diff_exported_kwh != null ? (inv.diff_exported_kwh >= 0 ? '+' : '') + inv.diff_exported_kwh.toFixed(0) : '—';
    const dIcol = (!isStub && Math.abs(inv.diff_imported_kwh||0) > 5) ? '#c0392b' : 'inherit';
    const dEcol = (!isStub && Math.abs(inv.diff_exported_kwh||0) > 5) ? '#c0392b' : 'inherit';

    let warnCell = '';
    if (!isStub && (inv.warnings_count || 0) > 0) {
      const warnTip = (inv.warnings||[]).join('\n').replace(/"/g,'&quot;');
      warnCell = '<span title="' + warnTip + '" style="cursor:help;color:#c0392b">⚠ ' + inv.warnings_count + '</span>';
    }

    const keyAttr = JSON.stringify(inv.key).replace(/"/g, '&quot;');
    const pdfBtns = inv.has_pdf
      ? '<button onclick="event.stopPropagation();viewInvoicePdf(' + keyAttr + ')" ' +
          'style="font-size:11px;padding:2px 7px;margin-right:3px;background:#718096;color:#fff;border:none;border-radius:3px;cursor:pointer" ' +
          'title="Otwórz oryginalny PDF">PDF</button>' +
        '<button onclick="event.stopPropagation();reparseInvoice(' + keyAttr + ')" ' +
          'style="font-size:11px;padding:2px 7px;margin-right:3px;background:#805ad5;color:#fff;border:none;border-radius:3px;cursor:pointer" ' +
          'title="Przelicz ponownie z zapisanego PDF (np. po poprawce parsera)">↻ PDF</button>'
      : '';
    const actionBtns = pdfBtns +
      '<button onclick="event.stopPropagation();openTrainModal(' + keyAttr + ')" ' +
        'style="font-size:11px;padding:2px 7px;margin-right:3px;background:#3182ce;color:#fff;border:none;border-radius:3px;cursor:pointer" ' +
        'title="Trenuj parser na tym układzie faktury">Trenuj</button>' +
      '<button onclick="event.stopPropagation();removeInvoice(' + keyAttr + ')" ' +
        'style="font-size:11px;padding:2px 7px;background:#e53e3e;color:#fff;border:none;border-radius:3px;cursor:pointer" ' +
        'title="Usuń fakturę i przywróć dane sprzed uzgodnienia">Usuń</button>';

    // Miesiąc z kilkoma fakturami (zmiana taryfy): nagłówek z sumami, potem faktury chronologicznie
    const mt = inv.month_total;
    const _badge = (n, total) => '<span style="background:#d69e2e;color:#fff;padding:1px 5px;border-radius:2px;font-size:10px;font-weight:600">FAKTURA ' + n + '/' + total + '</span> ';
    const _subCell = 'padding-left:22px;border-left:3px solid #d69e2e';
    const partsHtml = ((inv.parts && inv.parts.length > 0)
      ? inv.parts.map(function(part, pi) {
          const partKey = JSON.stringify(part.key).replace(/"/g,'&quot;');
          const warnTip = (part.warnings || []).join('\n').replace(/"/g,'&quot;');
          const pdfBtn = part.has_pdf
            ? '<button onclick="event.stopPropagation();viewInvoicePdf(' + partKey + ')" ' +
              'style="font-size:11px;padding:2px 7px;margin-right:3px;background:#718096;color:#fff;border:none;border-radius:3px;cursor:pointer">PDF</button>'
            : '';
          const delBtn = '<button onclick="event.stopPropagation();removeInvoice(' + partKey + ')" ' +
            'style="font-size:11px;padding:2px 7px;background:#e53e3e;color:#fff;border:none;border-radius:3px;cursor:pointer">Usuń</button>';
          const partDetailId = 'inv-detail-' + idx + '-p' + pi;
          const partBtns = pdfBtn +
            (part.has_pdf ? '<button onclick="event.stopPropagation();reparseInvoice(' + partKey + ')" style="font-size:11px;padding:2px 7px;margin-right:3px;background:#805ad5;color:#fff;border:none;border-radius:3px;cursor:pointer" title="Przelicz ponownie z zapisanego PDF">↻ PDF</button>' : '') +
            '<button onclick="event.stopPropagation();openTrainModal(' + partKey + ')" style="font-size:11px;padding:2px 7px;margin-right:3px;background:#3182ce;color:#fff;border:none;border-radius:3px;cursor:pointer" title="Trenuj parser na tym układzie faktury">Trenuj</button>';
          return '<tr onclick="toggleInvoiceDetail(\'' + idx + '-p' + pi + '\')" style="cursor:pointer;background:#fffef5">' +
            '<td style="' + _subCell + '">' + _badge(pi + 1, mt.invoices) +
              (part.billing_period_raw ? '<br><span style="font-size:10px;color:var(--muted)">' + _esc(String(part.billing_period_raw)) +
              (part.tariff ? ' · ' + _esc(part.tariff) : '') + '</span>' : '') + '</td>' +
            '<td style="color:var(--muted)">' + (part.invoice_number ? _esc(part.invoice_number) : '—') + '</td>' +
            '<td style="text-align:right">' + n0(part.imported_kwh) + '</td>' +
            '<td style="text-align:right">' + n0(part.exported_kwh) + '</td>' +
            '<td style="text-align:right">—</td><td style="text-align:right">—</td>' +
            '<td style="text-align:right">' + (part.amount_due != null ? part.amount_due.toFixed(2) + ' zł' : '—') + '</td>' +
            '<td style="text-align:right">' + (part.deposit_used != null ? part.deposit_used.toFixed(2) + ' zł' : '—') + '</td>' +
            _zoneRatesCell(part) +
            '<td></td>' +
            '<td style="text-align:center">' + ((part.warnings_count || 0) > 0 ? '<span title="' + warnTip + '" style="cursor:help;color:#c0392b">⚠ ' + part.warnings_count + '</span>' : '') + '</td>' +
            '<td style="text-align:right;white-space:nowrap">' + partBtns + delBtn + '</td>' +
          '</tr>' +
          '<tr id="' + partDetailId + '" style="display:none;background:var(--bg)">' +
            '<td colspan="12" style="padding:10px 14px">' + _invDetailHtml(part) + '</td>' +
          '</tr>';
        }).join('')
      : '');
    const monthHeader = mt
      ? '<tr style="background:#fffbea;font-weight:600">' +
          '<td style="border-left:3px solid #d69e2e">' + _esc(inv.month || '') +
            '<br><span style="font-size:10px;font-weight:400;color:var(--muted)">' + mt.invoices + ' faktury</span></td>' +
          '<td></td>' +
          '<td style="text-align:right">' + n0(mt.imported_kwh) + '</td>' +
          '<td style="text-align:right">' + n0(mt.exported_kwh) + '</td>' +
          '<td style="text-align:right;color:' + dIcol + '">' + dI + '</td>' +
          '<td style="text-align:right;color:' + dEcol + '">' + dE + '</td>' +
          '<td style="text-align:right">' + (mt.amount_due != null ? mt.amount_due.toFixed(2) + ' zł' : '—') + '</td>' +
          '<td style="text-align:right">' + (mt.deposit_used != null ? mt.deposit_used.toFixed(2) + ' zł' : '—') + '</td>' +
          '<td></td>' +
          '<td style="text-align:center">' + statusCell + '</td><td></td><td></td>' +
        '</tr>'
      : '';
    const mainBadge = mt ? _badge(mt.invoices, mt.invoices) : '';
    rows += monthHeader + partsHtml + '<tr onclick="toggleInvoiceDetail(' + idx + ')" style="cursor:pointer' + (isStub ? ';background:#fff5f5' : '') + '">' +
      '<td' + (mt ? ' style="' + _subCell + '"' : '') + '>' + mainBadge + (mt ? '<br><span style="font-size:10px;color:var(--muted)">' + _esc(inv.billing_period_raw || '') + (inv.tariff ? ' · ' + _esc(inv.tariff) : '') + '</span>' : monthCell) + '</td>' +
      '<td style="color:var(--muted)">' + (inv.invoice_number || '—') + '</td>' +
      '<td style="text-align:right">' + (isStub ? '—' : n0(inv.imported_kwh)) + '</td>' +
      '<td style="text-align:right">' + (isStub ? '—' : n0(inv.exported_kwh)) + '</td>' +
      '<td style="text-align:right;color:' + dIcol + '">' + (isStub ? '—' : (mt ? '—' : dI)) + '</td>' +
      '<td style="text-align:right;color:' + dEcol + '">' + (isStub ? '—' : (mt ? '—' : dE)) + '</td>' +
      '<td style="text-align:right">' + (inv.amount_due != null ? inv.amount_due.toFixed(2) + ' zł' : '—') + '</td>' +
      '<td style="text-align:right">' + (inv.deposit_used != null ? inv.deposit_used.toFixed(2) + ' zł' : '—') + '</td>' +
      (isStub ? '<td style="text-align:right;font-size:11px">—</td>' : _zoneRatesCell(inv)) +
      '<td style="text-align:center">' + statusCell + '</td>' +
      '<td style="text-align:center">' + warnCell + '</td>' +
      '<td style="text-align:right;white-space:nowrap">' + actionBtns + '</td>' +
    '</tr>' +
    '<tr id="inv-detail-' + idx + '" style="display:none;background:var(--bg)">' +
      '<td colspan="12" style="padding:10px 14px">' +
        (isStub
          ? '<div style="font-size:12px;color:#c0392b"><b>Błąd parsowania:</b> ' + (inv.parse_error||'').replace(/</g,'&lt;') + '</div>' +
            '<div style="font-size:12px;color:var(--muted);margin-top:4px">Kliknij <b>Trenuj</b>, aby ręcznie uzupełnić dane i nauczyć parser tego układu.</div>'
          : _invDetailHtml(inv)) +
      '</td>' +
    '</tr>' +
    // Correction sub-rows (korekty / noty) nested under the billing month
    ((inv.corrections && inv.corrections.length > 0)
      ? inv.corrections.map(function(cor) {
          const isNota = cor.doc_type === 'nota';
          const badgeColor = isNota ? '#718096' : '#4299e1';
          const badgeLabel = isNota ? 'NOTA' : 'KOREKTA';
          const noPaymentFlag = (isNota && cor.requires_payment === false)
            ? ' <span style="background:#e9d8fd;color:#553c9a;padding:1px 5px;border-radius:2px;font-size:10px">NIE WYMAGA PŁATNOŚCI</span>'
            : '';
          const prevDep = cor.prev_deposit_previous;
          const newDep  = cor.deposit_previous;
          const depChange = (prevDep != null && newDep != null && prevDep !== newDep)
            ? ' · depozyt poprz.: <b>' + prevDep.toFixed(2) + ' → ' + newDep.toFixed(2) + ' zł</b>'
            : '';
          const deltaStr = cor.correction_delta_pln != null
            ? ' · delta: <b>' + (cor.correction_delta_pln >= 0 ? '+' : '') + cor.correction_delta_pln.toFixed(2) + ' zł</b>'
            : '';
          const amountStr = (!isNota && cor.amount_due != null)
            ? ' · do zapłaty (po kor.): ' + cor.amount_due.toFixed(2) + ' zł'
            : '';
          const reasonStr = cor.correction_reason
            ? ' · <em style="color:var(--muted)">' + cor.correction_reason.replace(/</g,'&lt;').substring(0,120) + '</em>'
            : '';
          const corKey = JSON.stringify(cor.key).replace(/"/g,'&quot;');
          const pdfBtn = cor.has_pdf
            ? '<button onclick="event.stopPropagation();viewInvoicePdf(' + corKey + ')" ' +
              'style="font-size:10px;padding:1px 5px;background:#718096;color:#fff;border:none;border-radius:2px;cursor:pointer;margin-left:6px">PDF</button>'
            : '';
          const delBtn = '<button onclick="event.stopPropagation();removeInvoice(' + corKey + ')" ' +
            'style="font-size:10px;padding:1px 5px;background:#e53e3e;color:#fff;border:none;border-radius:2px;cursor:pointer;margin-left:3px">Usuń</button>';
          return '<tr style="background:#f0f7ff">' +
            '<td colspan="12" style="padding:3px 8px 3px 28px;border-left:3px solid ' + badgeColor + ';font-size:11px">' +
              '<span style="background:' + badgeColor + ';color:#fff;padding:1px 5px;border-radius:2px;font-size:10px;font-weight:600">' + badgeLabel + '</span> ' +
              (cor.invoice_number || '—') +
              (cor.corrects_number ? ' <span style="color:var(--muted)">→ koryguje nr ' + cor.corrects_number + '</span>' : '') +
              noPaymentFlag +
              depChange + amountStr + deltaStr + reasonStr +
              pdfBtn + delBtn +
            '</td>' +
          '</tr>';
        }).join('')
      : '');
  });

  wrap.innerHTML =
    '<table style="width:100%;border-collapse:collapse;font-size:12px">' +
    '<thead><tr style="border-bottom:2px solid var(--border);font-size:11px">' +
      '<th style="text-align:left">Miesiąc / plik</th>' +
      '<th style="text-align:left">Nr FV</th>' +
      '<th style="text-align:right">Pobr. kWh</th>' +
      '<th style="text-align:right">Odd. kWh</th>' +
      '<th style="text-align:right">Δ pobr.</th>' +
      '<th style="text-align:right">Δ odd.</th>' +
      '<th style="text-align:right">Do zapłaty</th>' +
      '<th style="text-align:right">Depozyt uzyt.</th>' +
      '<th style="text-align:right">Stawki brutto zł/kWh</th>' +
      '<th style="text-align:center">Status</th>' +
      '<th style="text-align:center">⚠</th>' +
      '<th style="text-align:right">Akcje</th>' +
    '</tr></thead><tbody>' + rows + '</tbody></table>';
}

function toggleInvoiceDetail(idx) {
  const row = document.getElementById('inv-detail-' + idx);
  if (row) row.style.display = row.style.display === 'none' ? '' : 'none';
}

/* ── Remove invoice ────────────────────────────────────────────────────────── */
async function removeInvoice(key) {
  if (!confirm('Usunąć fakturę "' + key + '"?\nDane miesiąca zostaną przywrócone do stanu sprzed uzgodnienia.')) return;
  try {
    const r = await fetch('api/invoice/remove', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({key})
    });
    const d = await r.json();
    if (d.ok) {
      setTimeout(loadData, 800);
    } else {
      alert('Błąd usuwania: ' + (d.error || 'nieznany'));
    }
  } catch(e) {
    alert('Błąd połączenia: ' + e.message);
  }
}

/* ── Stored PDF: view / reparse ────────────────────────────────────────────── */
function viewInvoicePdf(key) {
  window.open('api/invoice/pdf?key=' + encodeURIComponent(key), '_blank');
}

async function reparseInvoice(key) {
  try {
    const r = await fetch('api/invoice/reparse', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({key})
    });
    const d = await r.json();
    if (d.ok) {
      setTimeout(loadData, 800);
    } else {
      alert('Błąd przeliczania: ' + (d.error || 'nieznany'));
    }
  } catch(e) {
    alert('Błąd połączenia: ' + e.message);
  }
}

/* ── Train modal ───────────────────────────────────────────────────────────── */
let _trainModal = null;

// Per-field pastel colour palette (cycles if more fields than colours)
const _TX_COLOURS = [
  '#bee3f8','#c6f6d5','#fefcbf','#fed7e2','#e9d8fd','#feebc8',
  '#b2f5ea','#c3dafe','#fbd38d','#d6bcfa','#9ae6b4','#90cdf4',
];

function _txColour(idx) { return _TX_COLOURS[idx % _TX_COLOURS.length]; }

function _ensureTrainModal() {
  if (_trainModal) return _trainModal;
  const overlay = document.createElement('div');
  overlay.id = 'trainOverlay';
  overlay.style.cssText = 'display:none;position:fixed;inset:0;background:rgba(0,0,0,.55);z-index:1000;overflow-y:auto;padding:16px';
  overlay.innerHTML =
    '<div style="background:var(--card);border-radius:8px;width:min(1100px, 96vw);margin:0 auto;padding:20px;position:relative">' +
      '<button onclick="closeTrainModal()" style="position:absolute;top:10px;right:12px;font-size:18px;background:none;border:none;cursor:pointer;color:var(--muted)">✕</button>' +
      '<h3 style="margin:0 0 12px;font-size:14px">Trenuj parser — skoryguj dane i naucz nowy układ</h3>' +
      '<div class="train-grid">' +
        '<div style="display:flex;flex-direction:column;gap:6px">' +
          '<div style="font-size:11px;font-weight:600;color:var(--muted)">Surowy tekst PDF <span style="font-weight:400">(najechaj na pole, aby podświetlić)</span></div>' +
          '<pre id="trainRawText" class="train-pane" style="font-size:10px;white-space:pre-wrap;word-break:break-all;background:var(--bg);padding:10px;border-radius:4px;margin:0;line-height:1.5"></pre>' +
        '</div>' +
        '<div style="display:flex;flex-direction:column;gap:4px">' +
          '<div style="font-size:11px;font-weight:600;color:var(--muted);margin-bottom:2px">Pola faktury <span style="font-weight:400">● znalezione &nbsp; ○ brakuje</span></div>' +
          '<div id="trainFieldsWrap" class="train-pane" style="padding-right:4px"></div>' +
        '</div>' +
      '</div>' +
      '<div style="margin-top:12px;display:flex;gap:10px;align-items:center">' +
        '<button id="trainSaveBtn" onclick="submitTrain()" style="background:#3182ce;color:#fff;border:none;padding:7px 16px;border-radius:4px;cursor:pointer;font-size:13px">Zapisz i naucz parser</button>' +
        '<button onclick="closeTrainModal()" style="background:var(--bg);border:1px solid var(--border);padding:7px 12px;border-radius:4px;cursor:pointer;font-size:13px">Anuluj</button>' +
        '<span id="trainMsg" style="font-size:12px;margin-left:8px"></span>' +
      '</div>' +
    '</div>';
  document.body.appendChild(overlay);
  _trainModal = overlay;
  return overlay;
}

let _trainCurrentKey = '';
let _trainCurrentData = {};

async function openTrainModal(key) {
  const overlay = _ensureTrainModal();
  const rawEl = document.getElementById('trainRawText');
  const fieldsEl = document.getElementById('trainFieldsWrap');
  const msg = document.getElementById('trainMsg');
  rawEl.innerHTML = '<span style="color:var(--muted)">Ładowanie…</span>';
  fieldsEl.innerHTML = '';
  msg.textContent = '';
  _trainCurrentKey = key;
  _trainCurrentData = {};
  overlay.style.display = '';

  try {
    const r = await fetch('api/invoice/train_form?key=' + encodeURIComponent(key));
    const d = await r.json();
    if (!d.ok) { rawEl.textContent = 'Błąd: ' + (d.error||'nieznany'); return; }
    _trainCurrentData = d;
    const f      = d.fields || {};
    const spans  = d.spans  || {};
    const rawTxt = d.raw_text || '';

    // ── Field definitions (field_key, label, input type, span_key_override?)
    const FIELDS = [
      ['year',                  'Rok (np. 2025)',              'number', 'billing_period'],
      ['month',                 'Miesiąc (1-12)',              'number', 'billing_period'],
      ['imported_kwh',          'Pobrano z sieci (kWh)',       'number'],
      ['exported_kwh',          'Wprowadzono do sieci (kWh)',  'number'],
      ['imported_kwh_peak',     'Import szczyt (kWh)',         'number', 'imp_peak'],
      ['imported_kwh_offpeak',  'Import poza szczytem (kWh)', 'number', 'imp_offpeak'],
      ['energy_peak_net',       'Energia szczyt net (zł/kWh)','number'],
      ['energy_offpeak_net',    'Energia poza net (zł/kWh)',  'number'],
      ['amount_due_pln',        'Do zapłaty (zł)',             'number', 'amount_due'],
      ['avg_price_pln_kwh',     'Śr. cena (zł/kWh)',          'number', 'avg_price'],
      ['deposit_current_pln',   'Depozyt bieżący (zł)',       'number', 'deposit_current'],
      ['deposit_previous_pln',  'Depozyt poprzednie (zł)',    'number', 'deposit_previous'],
      ['deposit_used_pln',      'Depozyt rozliczony (zł)',    'number', 'deposit_used'],
      ['fixed_mocowa_net',      'Opł. mocowa net (zł/mc)',    'number', 'fixed_mocowa'],
      ['fixed_abonament_net',   'Abonament net (zł/mc)',      'number', 'fixed_abonament'],
      ['fixed_stalysieciowy_net','Skł. stały siec. net (zł/mc)','number','fixed_stalysieciowy'],
      ['invoice_number',        'Nr faktury',                 'text'],
    ];

    // Assign a colour index to each unique span key
    const spanColourIdx = {};
    let colIdx = 0;
    FIELDS.forEach(([fk, , , sk]) => {
      const spanKey = sk || fk;
      if (!(spanKey in spanColourIdx)) spanColourIdx[spanKey] = colIdx++;
    });

    // ── Build annotated raw-text HTML
    rawEl.innerHTML = _buildAnnotatedText(rawTxt, spans, spanColourIdx);

    // ── Build field form
    let html = '<div style="display:flex;flex-direction:column;gap:6px">';
    FIELDS.forEach(([fk, label, type, spanKeyOverride]) => {
      const spanKey = spanKeyOverride || fk;
      const colour  = _txColour(spanColourIdx[spanKey] || 0);
      const span    = spans[spanKey];
      const hasSpan = !!span;
      const hasVal  = f[fk] != null && f[fk] !== '';
      const val     = hasVal ? f[fk] : '';

      // Status dot + snippet
      let dot, inputStyle, snippet = '';
      if (hasSpan) {
        dot = '<span style="color:#276749;font-size:14px" title="Auto-wykryto">●</span>';
        inputStyle = 'border-left:3px solid ' + colour + ';background:#fff';
        const snip = span.text.replace(/\n/g,' ').trim().substring(0, 45);
        snippet = '<small style="color:#276749;font-size:10px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;display:block" title="' + snip.replace(/"/g,'&quot;') + '">' + _hesc(snip) + '</small>';
      } else if (hasVal) {
        dot = '<span style="color:#c05621;font-size:14px" title="Wartość z zapisu (nie z parsowania)">●</span>';
        inputStyle = 'border-left:3px solid #f6ad55;background:#fff';
      } else {
        dot = '<span style="color:#c53030;font-size:14px" title="Nie znaleziono">○</span>';
        inputStyle = 'background:#fff5f5';
      }

      html += '<label id="tfl_' + fk + '" class="tf-found" ' +
        'style="font-size:12px;display:flex;flex-direction:column;gap:1px;padding:3px 4px;border-radius:3px" ' +
        'onmouseenter="_trainHover(\'' + fk + '\',\'' + spanKey + '\',true)" ' +
        'onmouseleave="_trainHover(\'' + fk + '\',\'' + spanKey + '\',false)">' +
        '<span style="display:flex;align-items:center;gap:4px;color:var(--muted)">' + dot + ' ' + label + '</span>' +
        snippet +
        '<input id="tf_' + fk + '" type="' + type + '" step="any" ' +
          'value="' + String(val).replace(/"/g,'&quot;') + '" ' +
          'style="padding:3px 5px;border:1px solid var(--border);border-radius:3px;font-size:12px;' + inputStyle + '">' +
      '</label>';
    });
    html += '</div>';
    fieldsEl.innerHTML = html;

  } catch(e) {
    rawEl.textContent = 'Błąd połączenia: ' + e.message;
  }
}

/* Build raw-text HTML with coloured span markers */
function _hesc(s) {
  return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
}

function _buildAnnotatedText(text, spans, colourIdx) {
  if (!text) return '<span style="color:var(--muted)">(brak tekstu PDF — wpisz wartości ręcznie)</span>';

  // Build a list of {start, end, spanKey} sorted by start, resolving overlaps
  const intervals = Object.entries(spans)
    .map(([sk, sp]) => ({sk, start: sp.start, end: sp.end}))
    .sort((a,b) => a.start - b.start);

  // Remove overlaps: if interval B starts before A ends, trim A
  const clean = [];
  let lastEnd = 0;
  for (const iv of intervals) {
    if (iv.start < lastEnd) continue; // skip overlapping
    clean.push(iv);
    lastEnd = iv.end;
  }

  // Build HTML
  let html = '';
  let pos = 0;
  for (const iv of clean) {
    if (iv.start > pos) html += _hesc(text.slice(pos, iv.start));
    const bg = _txColour(colourIdx[iv.sk] || 0);
    html += '<span id="ts-' + iv.sk + '" data-field="' + iv.sk + '" class="tx-span" ' +
      'style="background:' + bg + '" ' +
      'onmouseenter="_trainHoverSpan(\'' + iv.sk + '\',true)" ' +
      'onmouseleave="_trainHoverSpan(\'' + iv.sk + '\',false)">' +
      _hesc(text.slice(iv.start, iv.end)) +
      '</span>';
    pos = iv.end;
  }
  if (pos < text.length) html += _hesc(text.slice(pos));
  return html;
}

/* Bidirectional hover — called from form field labels */
function _trainHover(fk, spanKey, on) {
  const lbl = document.getElementById('tfl_' + fk);
  if (lbl) lbl.classList.toggle('tf-active', on);
  const sp = document.getElementById('ts-' + spanKey);
  if (sp) {
    sp.classList.toggle('tx-active', on);
    if (on) sp.scrollIntoView({behavior: 'smooth', block: 'center'});
  }
}

/* Bidirectional hover — called from text spans */
function _trainHoverSpan(spanKey, on) {
  const sp = document.getElementById('ts-' + spanKey);
  if (sp) sp.classList.toggle('tx-active', on);
  // Highlight every form field that shares this span key
  document.querySelectorAll('[id^="tfl_"]').forEach(lbl => {
    // Find the label whose onmouseenter references this spanKey
    const oe = lbl.getAttribute('onmouseenter') || '';
    if (oe.includes("'" + spanKey + "'")) {
      lbl.classList.toggle('tf-active', on);
      if (on) lbl.scrollIntoView({behavior: 'smooth', block: 'nearest'});
    }
  });
}

function closeTrainModal() {
  const overlay = document.getElementById('trainOverlay');
  if (overlay) overlay.style.display = 'none';
}

/* ── Docs modal ─────────────────────────────────────────────────────────── */
const _DOCS_HTML = `
<h2>Co robi dodatek</h2>
<p class="intro-box">PV ROI Tracker śledzi zwrot z inwestycji w instalację fotowoltaiczną na polskim rynku net-billing. Publikuje 42 sensory do Home Assistant przez MQTT Discovery i udostępnia panel ingress z historią ROI, prognozą spłaty, zarządzaniem fakturami Tauron i symulacją rozliczenia RCE.</p>
<table><thead><tr><th>Kiedy</th><th>Co się dzieje</th></tr></thead><tbody>
<tr><td><strong>Pierwszy start</strong></td><td>Pobiera historyczny CSV z Google Sheets, parsuje tabelę przestawną i zapisuje każdy miesiąc od 2023-06 do <code>/data/historic.json</code>. CSV nie jest pobierany ponownie.</td></tr>
<tr><td><strong>Co 30 minut</strong></td><td>Odczytuje bieżące sensory HA, uruchamia obliczenie ROI, publikuje sensory MQTT, odświeża porównanie taryf i symulację RCE.</td></tr>
<tr><td><strong>11.–20. dnia, co 2h (08–22)</strong></td><td>Scrapuje cenę RCEm za poprzedni miesiąc ze strony PSE, uzupełnia <code>historic.json</code>.</td></tr>
<tr><td><strong>1. dzień miesiąca, 06:00 UTC</strong></td><td>Skan korekt RCEm — PSE może zmieniać ceny wstecznie do 12 miesięcy.</td></tr>
<tr><td><strong>Ostatni dzień miesiąca, 23:55 local</strong></td><td>Snapshot bieżącego miesiąca do <code>historic.json</code>; wysyła polskie podsumowanie przez <code>notify.family</code> (jeśli włączone).</td></tr>
<tr><td><strong>16. dnia miesiąca, 12:00 UTC</strong></td><td>Odświeża wskaźnik CPI GUS (ROI skorygowany o inflację).</td></tr>
<tr><td><strong>Codziennie, 02:00 UTC</strong></td><td>Kopia zapasowa plików <code>/data</code> do <code>/share/pv_roi_tracker</code>.</td></tr>
</tbody></table>

<h2>Zakładki panelu</h2>
<h3>📅 Historia miesięczna</h3>
<p>Tabela wszystkich miesięcy: produkcja (kWh), eksport, autokonsumpcja, oszczędności, przychód z odsprzedaży, ROI skumulowany (%). Bieżący miesiąc oznaczony gwiazdką; miesiąc spłaty — zielonym tłem.</p>
<h3>📈 Prognoza spłaty</h3>
<p>Wachlarz spłaty — wykres skumulowanego zwrotu z pasmem niepewności P10–P90. Tabela prognozowanego miesiąca spłaty dla każdego scenariusza. Analiza wrażliwości: jak zmiana parametrów wpływa na termin spłaty.</p>
<h3>📊 Podsumowanie roczne</h3>
<p>Agregacja per rok kalendarzowy z kolumnami rok-do-roku (r/r): produkcja, oszczędności, ROI narastająco.</p>
<h3>📉 Wykresy</h3>
<ul>
<li><strong>Waterfall miesięczny</strong> — składniki oszczędności: autokonsumpcja, odsprzedaż, efekt baterii</li>
<li><strong>Sankey przepływu energii</strong> — bilans produkcja / eksport / autokonsumpcja / zakup z sieci</li>
<li><strong>Oszczędności nominalne vs realne CPI</strong> — wpływ inflacji na realną wartość oszczędności</li>
<li><strong>Trend degradacji kWh/kWp</strong> — specyficzny uzysk miesięczny z linią trendu; badge ostrzega, gdy trend spadkowy jest szybszy niż zakładana gwarancja producenta (<code>panel_degradation_pct_year</code>)</li>
<li><strong>Ranking produkcji miesięcznej</strong> — kolorowane per rok, medale top 3</li>
</ul>
<h3>📈 Taryfy i energia</h3>
<p>Osobna sekcja: Symulacja taryf (G11/G12/G12w/G13/G13s i dynamiczne; mapa stref i cen, cena godzinowa, koszt wg stref, różnica narastająco), Faktury oraz Taryfa (stawki, godziny stref, cennik Tauron). Ustawienia symulacji i ręczne wpisy taryfy są pod ⚙.</p>
<h3>📑 Taryfa</h3>
<p>Ręczne wpisy stawek z datą obowiązywania — wypełniają lukę ogłoszenia taryfy: nowe stawki Tauron wchodzą 1 stycznia, ale faktura potwierdzająca nadchodzi dopiero w lutym. Ręczny override automatycznie ustępuje po wgraniu faktury za dany miesiąc.<br><strong>Priorytet:</strong> baseline (seed) &lt; faktura &lt; override (aktywny tylko gdy data wpisu jest nowsza niż najnowsza faktura).</p>
<h3>⚡ RCE vs RCEm</h3>
<p>Symulacja przychodów z odsprzedaży przy rozliczeniu godzinowym RCE zamiast miesięcznego RCEm: godzinowa energia eksportowana × ceny 15-min RCE z PSE. Ceny ujemne zastępowane przez 0 zł (art. 4b ustawy o OZE). Heatmapa 24h×miesiąc: kiedy eksportujesz vs kiedy ceny są wysokie lub ujemne. Rekomendacja ROZWAŻ RCE / ZOSTAŃ PRZY RCEm / NEUTRALNA po ≥3 rozliczonych miesiącach.</p>
<p><strong>Druga karta — rekomendacja z uwzględnieniem depozytu:</strong> przejście na RCE godzinową podnosi też limit zwrotu depozytu (30% zamiast 20%). Druga karta łączy różnicę przychodu z rocznym efektem tego wyższego limitu (<code>deposit.calculate(refund_cap=0.30)</code> vs <code>0.20</code>) w jedną liczbę PLN/mies. — te same progi ±10 PLN co rekomendacja podstawowa, ale osobno, bo opiera się na dodatkowym założeniu (przyszłe zwroty depozytu).</p>
<h3>📈 Prognoza 25 lat</h3>
<p>Skumulowany zwrot (subsydium + oszczędności) rok po roku do końca zakładanej żywotności instalacji (<code>asset_lifetime_years</code>, domyślnie 25 lat), z pasmem niepewności P10/P50/P90 — ten sam mechanizm co wachlarz spłaty w zakładce Prognoza spłaty. Degradacja paneli (<code>panel_degradation_pct_year</code>) obniża prognozowaną przyszłą produkcję rok po roku. Historia (lata już przeszłe) to rzeczywiste dane, nie prognoza — pasmo niepewności dotyczy wyłącznie przyszłości. Ustawione koszty wymiany baterii i falownika obniżają sumę skumulowaną od podanego roku (tak jak NPV i IRR); data spłaty ich nie zawiera.</p>

<h2>Faktury</h2>
<h3>Upload i trwałe przechowywanie PDF</h3>
<p>Wgraj plik PDF faktury Tauron przez przycisk w zakładce Faktury. Oryginały są trwale przechowywane w <code>/data/pdfs/</code> obok <code>invoices.json</code>. Każdy wiersz faktury ma przyciski:</p>
<ul>
<li><strong>PDF</strong> — podgląd oryginalnego pliku</li>
<li><strong>↻ PDF</strong> — przeliczenie faktury ponownie z zapisanego pliku (przydatne po poprawce parsera, bez ponownego wgrywania)</li>
</ul>
<h3>Typy dokumentów Tauron</h3>
<table><thead><tr><th>Typ</th><th>Rozpoznanie</th><th>Wpływ na ROI</th></tr></thead><tbody>
<tr><td><strong>FAKTURA VAT</strong></td><td>Rozliczeniowa (domyślna)</td><td>Pełny — stawki, kWh, depozyt</td></tr>
<tr><td><strong>FAKTURA VAT KOREKTA</strong></td><td>Nagłówek <code>FAKTURA VAT KOREKTA NR</code></td><td>Korekta depozytu przez <code>deposit.calculate()</code></td></tr>
<tr><td><strong>NOTA OBCIĄŻENIOWA</strong></td><td>Nagłówek <code>NOTA OBCI…</code></td><td>Tylko zapis i podgląd (brak kWh/stawek)</td></tr>
</tbody></table>
<p>Korekty wyświetlane jako zagnieżdżone pod-wiersze z badge KOREKTA/NOTA, delta PLN i powodem. Sensory MQTT pomijają korekty — bazują wyłącznie na fakturach rozliczeniowych.</p>
<h3>Rozbicie kosztów netto/brutto</h3>
<p>Parser wyciąga realne kwoty PLN per składnik: energia, zmienny sieciowy, jakościowa, OZE, kogeneracja, opłata przejściowa/handlowa, akcyza. Zakładka Faktury pokazuje tabelę sum z % udziału i wykres słupkowy skumulowany z przełącznikiem <strong>Netto / Brutto</strong>. Faktury bez realnych kwot (starsze lub brak kolumny wartości) są liczone ze stawki × kWh — UI sygnalizuje to notatką.</p>
<h3>Depozyt prosumencki (12-miesięczne przedawnienie)</h3>
<p>Czysty rejestr FIFO modeluje depozyt prosumencki: miesięczne akumulacje (= przychód z odsprzedaży), zużycie (z faktur lub szacunek falownika), <strong>12-miesięczne przedawnienie</strong> każdej akumulacji i limit zwrotu (<code>deposit_refund_pct</code>: 20% przy RCEm, 30% przy RCE godzinowym).</p>
<p>Bieżące saldo zakotwiczone na <em>saldzie post-invoice</em> z najnowszej faktury + akumulacje z falownika za miesiące jeszcze nierozliczone przez Tauron (lag księgowania auto-wykrywany: 1–3 miesięcy, domyślnie 2).</p>
<p><strong>Symulacja depozytu w Tauronie</strong> pokazuje, ile depozytu zostanie zdjęte na następnej fakturze i ile zostanie po niej: karta „Następna faktura” (miesiąc, spodziewana data, dostępne, prognozowany koszt energii, zdjęcie i saldo po fakturze, plakietka „szacunek” gdy wartość jest szacowana), karta „Sezon” (start od faktury zerującej depozyt albo od 1 marca, przybyło, zeszło, stan teraz), tabela cienia księgi z limitami i różnicami względem faktur oraz wykres dzienny salda w Tauronie i wypracowanych środków.</p>
<h3>Rekonsyliacja faktura vs falownik</h3>
<p>Tabela w zakładce Faktury: implikowane akumulacje Taurona (odtworzone z łańcucha sald faktur), zestawione miesiąc po miesiącu z modelem (eksport × RCEm ×1,23), różnica w PLN i %. Karty KPI: obie sumy, skumulowana różnica i wykryty lag.</p>
<h3>Najnowsza faktura jako źródło prawdy</h3>
<p>Stawki z chronologicznie najnowszej faktury (wybór po miesiącu rozliczeniowym, nie kolejności wgrywania) są publikowane jako 13 sensorów MQTT (<code>sensor.pv_roi_rate_*</code> / <code>sensor.pv_roi_fixed_*</code>) i czytane przez pakiet <code>energy_simulation.yaml</code> w konfiguracji HA. Wgranie starszej faktury po nowszej <strong>nigdy</strong> nie nadpisuje aktualnych stawek.</p>

<h2>Wzór ROI</h2>
<table><thead><tr><th>Składnik</th><th>Formuła</th></tr></thead><tbody>
<tr><td>Status</td><td><code>dofinansowanie + (autokonsumpcja + odsprzedaż + efekt baterii)</code></td></tr>
<tr><td>Korzyść z baterii (poza ROI)</td><td><code>rozładowanie × cena godziny − doładowanie z sieci × cena godziny − (ładowanie z PV − oddane do sieci) × RCEm</code>; przy ładowaniu mieszanym najpierw liczone jest PV (przybliżenie)</td></tr>
<tr><td>ROI %</td><td><code>status / koszt_brutto × 100</code></td></tr>
<tr><td>Pozostało do spłaty</td><td><code>max(0, koszt_brutto − status)</code></td></tr>
<tr><td>Miesięcy do spłaty</td><td><code>pozostało / średnie_miesięczne_oszczędności</code></td></tr>
</tbody></table>

<h2>Sensory MQTT</h2>
<p>Wszystkie 42 sensory widoczne pod urządzeniem <strong>PV ROI Tracker</strong> w HA → Ustawienia → Urządzenia. Stan <code>unknown</code> dopóki nie zostanie wgrana żadna faktura (dotyczy sensorów stawek).</p>
<table><thead><tr><th>Entity ID</th><th>Opis</th><th>Jedn.</th></tr></thead><tbody>
<tr><td><code>pv_roi_tracker_roi_pct</code></td><td>ROI instalacji PV</td><td>%</td></tr>
<tr><td><code>pv_roi_tracker_payback_years</code></td><td>Czas do spłaty</td><td>lata</td></tr>
<tr><td><code>pv_roi_tracker_payback_date</code></td><td>Data spłaty</td><td>ISO</td></tr>
<tr><td><code>pv_roi_tracker_total_savings</code></td><td>Łączne oszczędności</td><td>PLN</td></tr>
<tr><td><code>pv_roi_tracker_self_consumption_savings</code></td><td>Oszczędności autokonsumpcja</td><td>PLN</td></tr>
<tr><td><code>pv_roi_tracker_feedin_revenue</code></td><td>Przychód z odsprzedaży</td><td>PLN</td></tr>
<tr><td><code>pv_roi_tracker_net_investment</code></td><td>Inwestycja netto (koszt − dotacja)</td><td>PLN</td></tr>
<tr><td><code>pv_roi_tracker_monthly_avg_savings</code></td><td>Śr. miesięczne oszczędności</td><td>PLN</td></tr>
<tr><td><code>pv_roi_tracker_total_produced_kwh</code></td><td>Łączna produkcja</td><td>kWh</td></tr>
<tr><td><code>pv_roi_tracker_total_exported_kwh</code></td><td>Łączny eksport</td><td>kWh</td></tr>
<tr><td><code>pv_roi_tracker_specific_yield</code></td><td>Uzysk specyficzny (życie instalacji)</td><td>kWh/kWp</td></tr>
<tr><td><code>pv_roi_tracker_battery_arbitrage_savings</code></td><td>Efekt baterii (może być ujemny)</td><td>PLN</td></tr>
<tr><td><code>pv_roi_tracker_net_profit</code></td><td>Zysk netto (ponad inwestycję)</td><td>PLN</td></tr>
<tr><td><code>pv_roi_tracker_current_month_savings</code></td><td>Oszczędności bieżącego miesiąca</td><td>PLN</td></tr>
<tr><td><code>pv_roi_tracker_rcem_scrape_status</code></td><td>Status pobierania RCEm z PSE</td><td>—</td></tr>
<tr><td><code>pv_roi_tracker_projected_month_kwh</code></td><td>Prognoza produkcji (Solcast)</td><td>kWh</td></tr>
<tr><td><code>pv_roi_tracker_projected_month_savings</code></td><td>Prognoza oszczędności miesiąca</td><td>PLN</td></tr>
<tr><td><code>pv_roi_tracker_real_total_savings</code></td><td>Oszczędności realne w zł z daty uruchomienia (CPI)</td><td>PLN</td></tr>
<tr><td><code>pv_roi_tracker_real_roi_pct</code></td><td>ROI realny: (dotacja + oszczędności realne w zł z daty uruchomienia) / inwestycja</td><td>%</td></tr>
<tr><td><code>pv_roi_tracker_npv</code></td><td>NPV (wartość bieżąca netto)</td><td>PLN</td></tr>
<tr><td><code>pv_roi_tracker_irr_pct</code></td><td>IRR (wewnętrzna stopa zwrotu)</td><td>%</td></tr>
<tr><td><code>pv_roi_tracker_vs_bond_delta</code></td><td>Oszczędności z PV do dziś minus wartość obligacji (wkład po dotacji), bez wartości instalacji</td><td>PLN</td></tr>
<tr><td><code>pv_roi_tracker_cumulative_inflation</code></td><td>Skumulowana inflacja CPI (GUS)</td><td>%</td></tr>
<tr><td><code>pv_roi_tracker_self_consumption_rate</code></td><td>Wskaźnik autokonsumpcji</td><td>%</td></tr>
<tr><td><code>pv_roi_tracker_autarky</code></td><td>Autarkia energetyczna</td><td>%</td></tr>
<tr><td><code>pv_roi_tracker_co2_avoided</code></td><td>Uniknięte emisje CO₂ (KOBiZE)</td><td>kg</td></tr>
<tr><td><code>pv_roi_tracker_yoy_yield_delta</code></td><td>Delta uzysku rok do roku</td><td>%</td></tr>
<tr><td><code>pv_roi_tracker_deposit_balance_est</code></td><td>Szacowane saldo depozytu</td><td>PLN</td></tr>
<tr><td><code>pv_roi_tracker_deposit_expiring_30d</code></td><td>Depozyt wygasający w ciągu 30 dni</td><td>PLN</td></tr>
<tr><td><code>pv_roi_tracker_deposit_next_invoice_use</code></td><td>Depozyt zdejmowany na następnej fakturze (symulacja Tauron)</td><td>PLN</td></tr>
<tr><td><code>pv_roi_tracker_deposit_after_next_invoice</code></td><td>Depozyt po następnej fakturze (symulacja Tauron)</td><td>PLN</td></tr>
<tr><td><code>pv_roi_tracker_pv_next_invoice_amount</code></td><td>Szacowana kwota do zapłaty następnej faktury (brutto)</td><td>PLN</td></tr>
<tr><td><code>pv_roi_tracker_deposit_month_accrual_est</code></td><td>Szacowane zasilenie depozytu w bieżącym miesiącu</td><td>PLN</td></tr>
<tr><td><code>pv_roi_tracker_health</code></td><td>Stan zdrowia dodatku (ok/degraded/error)</td><td>—</td></tr>
<tr><td><code>pv_roi_tracker_rate_energy_peak_net</code></td><td>Stawka energii szczyt netto</td><td>PLN/kWh</td></tr>
<tr><td><code>pv_roi_tracker_rate_energy_offpeak_net</code></td><td>Stawka energii poza szczytem netto</td><td>PLN/kWh</td></tr>
<tr><td><code>pv_roi_tracker_rate_dist_var_peak_net</code></td><td>Zmienny dystrybucyjny szczyt netto</td><td>PLN/kWh</td></tr>
<tr><td><code>pv_roi_tracker_rate_dist_var_offpeak_net</code></td><td>Zmienny dystrybucyjny poza szczytem</td><td>PLN/kWh</td></tr>
<tr><td><code>pv_roi_tracker_rate_jakosciowa_net</code></td><td>Opłata jakościowa netto</td><td>PLN/kWh</td></tr>
<tr><td><code>pv_roi_tracker_rate_oze_net</code></td><td>Opłata OZE netto</td><td>PLN/kWh</td></tr>
<tr><td><code>pv_roi_tracker_rate_kogeneracja_net</code></td><td>Opłata kogeneracyjna netto</td><td>PLN/kWh</td></tr>
<tr><td><code>pv_roi_tracker_fixed_mocowa_net</code></td><td>Opłata mocowa (stała miesięczna)</td><td>PLN</td></tr>
<tr><td><code>pv_roi_tracker_fixed_abonament_net</code></td><td>Abonament (stały miesięczny)</td><td>PLN</td></tr>
<tr><td><code>pv_roi_tracker_fixed_stalysieciowy_net</code></td><td>Stały sieciowy (miesięczny)</td><td>PLN</td></tr>
<tr><td><code>pv_roi_tracker_fixed_total_net</code></td><td>Suma opłat stałych</td><td>PLN</td></tr>
<tr><td><code>pv_roi_tracker_rate_peak_gross</code></td><td>Cena brutto G12w szczyt</td><td>PLN/kWh</td></tr>
<tr><td><code>pv_roi_tracker_rate_offpeak_gross</code></td><td>Cena brutto G12w poza szczytem</td><td>PLN/kWh</td></tr>
</tbody></table>

<h2>Opcje konfiguracji</h2>
<table><thead><tr><th>Opcja</th><th>Domyślnie</th><th>Opis</th></tr></thead><tbody>
<tr><td><code>gross_investment</code></td><td>51 900,00</td><td>Całkowity koszt projektu przed dofinansowaniem (zł)</td></tr>
<tr><td><code>subsidy</code></td><td>28 714,00</td><td>Jednorazowe dofinansowanie rządowe (zł)</td></tr>
<tr><td><code>system_kwp</code></td><td>6,72</td><td>Zainstalowana moc szczytowa (kWp)</td></tr>
<tr><td><code>poll_interval_minutes</code></td><td>30</td><td>Jak często przeliczać i publikować dane (minuty)</td></tr>
<tr><td><code>mqtt_host</code></td><td>core-mosquitto</td><td>Hostname brokera MQTT</td></tr>
<tr><td><code>mqtt_port</code></td><td>1883</td><td>Port TCP brokera MQTT</td></tr>
<tr><td><code>mqtt_user</code> / <code>mqtt_password</code></td><td>(puste)</td><td>Dane logowania MQTT — puste = bez autoryzacji</td></tr>
<tr><td><code>log_level</code></td><td>info</td><td>Poziom logowania: debug / info / warning / error</td></tr>
<tr><td><code>backup_share</code></td><td>/share/pv_roi_tracker</td><td>Cel codziennej kopii zapasowej plików /data</td></tr>
<tr><td><code>discount_rate_real</code></td><td>0,04</td><td>Realna stopa dyskontowa dla NPV (4%)</td></tr>
<tr><td><code>battery_replacement_cost</code></td><td>0</td><td>Koszt wymiany baterii brutto w dzisiejszych złotych (NPV, IRR, prognoza 25 lat); 0 = brak</td></tr>
<tr><td><code>battery_replacement_year</code></td><td>0</td><td>Rok kalendarzowy wymiany baterii; 0 = brak</td></tr>
<tr><td><code>inverter_replacement_cost</code></td><td>0</td><td>Koszt wymiany falownika brutto w dzisiejszych złotych; 0 = brak</td></tr>
<tr><td><code>inverter_replacement_year</code></td><td>0</td><td>Rok kalendarzowy wymiany falownika; 0 = brak</td></tr>
<tr><td><code>inflation_rate_assumption</code></td><td>0,05</td><td>Zakładana inflacja gdy CPI GUS niedostępne (5%)</td></tr>
<tr><td><code>comparison_yield_rate</code></td><td>0,055</td><td>Stopa zwrotu alternatywnej inwestycji — obligacje (5,5%)</td></tr>
<tr><td><code>battery_roundtrip_efficiency</code></td><td>0,92</td><td>Sprawność bateryjna round-trip dla arbitrażu (92%)</td></tr>
<tr><td><code>monthly_notify</code></td><td>true</td><td>Wysyłaj polskie podsumowanie miesięczne przez notify.family</td></tr>
<tr><td><code>co2_factor_kg_kwh</code></td><td>0,597</td><td>Wskaźnik emisji CO₂ sieci elektrycznej (KOBiZE)</td></tr>
<tr><td><code>deposit_refund_pct</code></td><td>0,20</td><td>Limit zwrotu przedawnionego depozytu: 0,20 (RCEm) / 0,30 (RCE)</td></tr>
</tbody></table>

<h2>Pliki danych</h2>
<table><thead><tr><th>Plik</th><th>Opis</th></tr></thead><tbody>
<tr><td><code>/data/historic.json</code></td><td>Zamrożone rekordy miesięczne (+ kopia .bak)</td></tr>
<tr><td><code>/data/rcem_history.json</code></td><td>Ceny RCEm wg klucza YYYY-MM (PLN/kWh brutto), ostatnie 60 miesięcy</td></tr>
<tr><td><code>/data/rcem_corrections.json</code></td><td>Historia korekt cen PSE (do 12 mies. wstecz)</td></tr>
<tr><td><code>/data/rce_hourly.json</code></td><td>Cache godzinowych cen RCE + zamrożone wyniki RCE-vs-RCEm</td></tr>
<tr><td><code>/data/invoices.json</code></td><td>Przetworzone faktury Tauron (metadane, stawki, kwoty)</td></tr>
<tr><td><code>/data/pdfs/</code></td><td>Oryginalne pliki PDF faktur (trwałe przechowywanie)</td></tr>
<tr><td><code>/data/tariff_overrides.json</code></td><td>Ręczne korekty stawek taryfy (zakładka Taryfa) — nakładane na katalog modułu taryf</td></tr>
<tr><td><code>/data/invoice_layouts.json</code></td><td>Wyuczone wzorce parsera faktur</td></tr>
<tr><td><code>/data/cpi_history.json</code></td><td>Łańcuchowy indeks CPI z GUS</td></tr>
</tbody></table>
<p>Wszystkie pliki kopiowane codziennie do <code>/share/pv_roi_tracker</code>.</p>
`;

let _docsModal = null;
function _ensureDocsModal() {
  if (_docsModal) return _docsModal;
  const overlay = document.createElement('div');
  overlay.id = 'docsOverlay';
  overlay.style.cssText = 'display:none;position:fixed;inset:0;background:rgba(0,0,0,.55);z-index:1000;overflow-y:auto;padding:16px';
  overlay.addEventListener('click', function(e) { if (e.target === overlay) closeDocsModal(); });
  const card = document.createElement('div');
  card.style.cssText = 'background:var(--card);border-radius:8px;width:min(900px,96vw);margin:0 auto;padding:24px 28px;position:relative;overflow-x:hidden';
  card.innerHTML =
    '<button onclick="closeDocsModal()" title="Zamknij" style="position:absolute;top:10px;right:12px;font-size:18px;background:none;border:none;cursor:pointer;color:var(--muted)">&#x2715;</button>' +
    '<h2 style="margin:0 0 16px;font-size:16px;color:var(--accent);border:none;padding:0">&#128214; Dokumentacja &mdash; PV ROI Tracker</h2>' +
    '<div class="docs-body">' + _DOCS_HTML + '</div>';
  overlay.appendChild(card);
  document.body.appendChild(overlay);
  _docsModal = overlay;
  return overlay;
}
function openDocsModal()  { _ensureDocsModal().style.display = ''; }
function closeDocsModal() {
  const overlay = document.getElementById('docsOverlay');
  if (overlay) overlay.style.display = 'none';
}
document.addEventListener('keydown', function(e) { if (e.key === 'Escape') closeDocsModal(); });

async function submitTrain() {
  const msg = document.getElementById('trainMsg');
  msg.textContent = 'Zapisywanie…';
  const FIELD_KEYS = ['year','month','imported_kwh','exported_kwh','imported_kwh_peak',
    'imported_kwh_offpeak','energy_peak_net','energy_offpeak_net','amount_due_pln',
    'avg_price_pln_kwh','deposit_current_pln','deposit_previous_pln','deposit_used_pln',
    'fixed_mocowa_net','fixed_abonament_net','fixed_stalysieciowy_net','invoice_number'];

  const fields = {};
  FIELD_KEYS.forEach(fk => {
    const el = document.getElementById('tf_' + fk);
    if (!el) return;
    const v = el.value.trim();
    if (v === '') { fields[fk] = null; return; }
    if (el.type === 'number') {
      const n = parseFloat(v.replace(',', '.'));
      fields[fk] = isNaN(n) ? null : n;
    } else {
      fields[fk] = v;
    }
  });

  const year = fields['year'];
  const month = fields['month'];
  if (!year || !month) { msg.textContent = 'Rok i miesiąc są wymagane.'; return; }

  try {
    const r = await fetch('api/invoice/train', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({
        key: _trainCurrentKey,
        year: parseInt(year),
        month: parseInt(month),
        fields,
        raw_text: _trainCurrentData.raw_text || '',
        filename: _trainCurrentData.filename || '',
      })
    });
    const d = await r.json();
    if (d.ok) {
      const lf = (d.learned_fields || []).length;
      msg.style.color = '#27ae60';
      msg.textContent = 'Zapisano! Nauczono ' + lf + ' wzorców' + (lf ? ': ' + d.learned_fields.join(', ') : '') + '.';
      setTimeout(() => { closeTrainModal(); loadData(); }, 1500);
    } else {
      msg.style.color = '#c0392b';
      msg.textContent = 'Błąd: ' + (d.error || 'nieznany');
    }
  } catch(e) {
    msg.style.color = '#c0392b';
    msg.textContent = 'Błąd połączenia: ' + e.message;
  }
}

/* ── Trained-layouts panel renderer ──────────────────────────────────────── */
function _renderLayoutsPanel(summary) {
  const wrap = document.getElementById('invLayoutsPanel');
  if (!wrap) return;
  if (!summary) { wrap.style.display = 'none'; return; }
  wrap.style.display = '';
  const fc = summary.field_counts || {};
  const fields = Object.keys(fc);
  const exCount = summary.examples || 0;
  if (!fields.length && !exCount) {
    wrap.innerHTML = '<p style="font-size:12px;color:var(--muted)">Brak wytrenowanych układów.</p>';
    return;
  }
  let html = '<div style="font-size:12px">';
  html += '<b>' + exCount + '</b> wytrenowane sesje; wzorce dla pól: ';
  html += fields.map(f => '<span style="background:var(--bg);border:1px solid var(--border);border-radius:3px;padding:1px 6px;margin:0 2px">' + f + ' (' + fc[f] + ')</span>').join('') || '—';
  html += ' <button onclick="clearLayouts()" style="margin-left:12px;font-size:11px;padding:2px 8px;background:#e53e3e;color:#fff;border:none;border-radius:3px;cursor:pointer">Wyczyść wytrenowane układy</button>';
  html += '</div>';
  wrap.innerHTML = html;
}

async function clearLayouts() {
  if (!confirm('Wyczyścić wszystkie wytrenowane wzorce?\nBędziesz musiał(-a) ponownie nauczyć parser nowych układów.')) return;
  try {
    const r = await fetch('api/invoice/layouts/clear', {method:'POST'});
    const d = await r.json();
    if (d.ok) setTimeout(loadData, 500);
    else alert('Błąd: ' + (d.error||'nieznany'));
  } catch(e) { alert('Błąd połączenia'); }
}

/* Invoice debug raw-text view */
async function runInvoiceDebug() {
  const input = document.getElementById('debugPdfFile');
  const out   = document.getElementById('debugOutput');
  if (!input || !input.files || !input.files.length) {
    out.innerHTML = '<p style="color:var(--muted);font-size:13px">Wybierz plik PDF.</p>';
    return;
  }
  out.innerHTML = '<p style="font-size:13px;color:var(--muted)">Parsowanie…</p>';
  const fd = new FormData();
  fd.append('files', input.files[0]);
  try {
    const r = await fetch('api/invoice/debug', {method: 'POST', body: fd});
    const d = await r.json();
    let html = '';
    if (d.warnings && d.warnings.length > 0) {
      html += '<div style="padding:8px 12px;background:#fff3cd;border-left:4px solid #f0ad4e;border-radius:4px;margin-bottom:8px;font-size:12px">' +
        '<b>Ostrzeżenia (' + d.warnings.length + '):</b><br>' +
        d.warnings.map(w => '⚠ ' + w).join('<br>') + '</div>';
    }
    if (!d.ok) {
      html += '<div style="padding:8px 12px;background:#fed7d7;border-left:4px solid #c0392b;border-radius:4px;margin-bottom:8px;font-size:12px">Błąd parsera: ' + (d.error||'nieznany') + '</div>';
    }
    html += '<pre style="font-size:10px;white-space:pre-wrap;word-break:break-all;background:var(--bg);padding:10px;border-radius:4px;max-height:400px;overflow-y:auto">' +
      (d.text || '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;') + '</pre>';
    out.innerHTML = html;
  } catch(e) {
    out.innerHTML = '<p style="color:#c0392b;font-size:13px">Błąd połączenia: ' + e.message + '</p>';
  }
}

/* -- Pre-fill override month to last month -- */
(function() {
  const d = new Date(); d.setMonth(d.getMonth() - 1);
  const m = d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0');
  document.getElementById('ovMonth').value = m;
  document.getElementById('ovMonth').max   = m;
})();

/* ===================================================================== */
/* -- Taryfa tab -------------------------------------------------------- */

const _RATE_FIELD_IDS = [
  'peak_gross','offpeak_gross',
  'energy_peak_net','energy_offpeak_net',
  'dist_var_peak_net','dist_var_offpeak_net',
  'dist_jakosciowa_net','dist_oze_net','dist_kogeneracja_net',
  'fixed_abonament_net','fixed_stalysieciowy_net','fixed_mocowa_net',
];

async function loadTaryfaTab() {
  try {
    const [rCfg, rDer] = await Promise.all([
      fetch('api/tariff_config'),
      fetch('api/tariff_config/derived'),
    ]);
    if (!rCfg.ok) throw new Error('HTTP ' + rCfg.status);
    const d = await rCfg.json();
    const dd = rDer.ok ? await rDer.json() : {changes: [], existing_effective_from: []};
    _renderTaryfaBadge(d);
    if (d.corrupt) {
      const b = document.getElementById('taryfaBadge');
      b.innerHTML += '<div style="color:#dc3545">⚠ Plik korekt uszkodzony (kopia .corrupt) — napraw albo usuń przed zapisem</div>';
    }
    _renderTaryfaTimeline(d.tariffs || [], dd.changes || [], d, true);
  } catch(e) {
    document.getElementById('taryfaBadge').textContent = 'Błąd ładowania: ' + e.message;
  }
  await _loadTfNow();
  // Pozostałe bloki są niezależne — błąd jednego nie blokuje reszty.
  _loadTaryfaCatalog();
  _loadTaryfaWeek();
  loadTariffGuard();
  tfxInit();
}

/* -- Taryfa T6: przejrzystość (podsekcje, stawki, rozbicie, porównania, źródła); prefiks tfx -- */
const TFX_SECTIONS = [['now', 'Teraz'], ['rates', 'Stawki'], ['break', 'Rozbicie'], ['cmp', 'Porównania'], ['src', 'Źródła i aktualizacje']];
const TFX_COMP = [
  ['energy', 'Energia czynna', 'variable'], ['dist', 'Dystrybucja zmienna', 'variable'], ['quality', 'Jakościowa', 'variable'],
  ['oze', 'OZE', 'variable'], ['cogeneration', 'Kogeneracja', 'variable'], ['excise', 'Akcyza', 'variable'],
  ['network', 'Sieciowa', 'fixed'], ['subscription_dist', 'Abonament', 'fixed'], ['capacity', 'Mocowa', 'fixed'],
  ['transitional', 'Przejściowa', 'fixed'], ['sales_fee', 'Handlowa', 'fixed'], ['vat', 'VAT', 'vat'],
];
const TFX_COLORS = ['#2563eb', '#16a34a', '#d97706', '#9333ea', '#0891b2', '#db2777', '#4b5563', '#65a30d', '#ea580c', '#0d9488', '#7c3aed', '#dc2626'];
const TFX_ZONE = { peak: 'szczyt', offpeak: 'poza szczytem', day: 'dzień', night: 'noc', all: 'cała doba', morning_peak: 'szczyt poranny',
  evening_peak: 'szczyt wieczorny', other: 'pozostałe' };
const TFX_LEVEL = { cheap: ['tanio', 'down'], mid: ['średnio', 'flat'], expensive: ['drogo', 'up'], flat: ['stała', 'flat'] };
const TFX_CONF = { document: ['dokument', 'ok'], invoice: ['faktura', 'ok'], manual: ['ręczna', 'edit'],
  assumed: ['założona', 'warn'], unconfirmed: ['niepotwierdzona', 'warn'] };
const TFX_SCOPES = [['hour', 'Godzina'], ['day', 'Doba'], ['month', 'Miesiąc'], ['invoice', 'Faktura']];
const TFX_CSCOPES = [['hour', 'Godzina'], ['day', 'Doba'], ['month', 'Miesiąc'], ['year', 'Rok']];
const TFX_MODES = [['tariff', 'Taryfa ↔ taryfa'], ['period', 'Okres ↔ okres'], ['invoice', 'Dokument ↔ faktura']];
const TFX_LS = 'pvroi.tfx';
let tfxState = { sec: 'now', incl: {}, basis: 'gross', bScope: 'day', cMode: 'tariff', cScope: 'month' };
let tfxInited = false, tfxCharts = {}, tfxSeq = {}, tfxDeb = null, tfxCmpDef = {};
try { Object.assign(tfxState, JSON.parse(localStorage.getItem(TFX_LS) || '{}')); } catch (e) { /* brak localStorage */ }
function tfxSave() { try { localStorage.setItem(TFX_LS, JSON.stringify(tfxState)); } catch (e) { /* ignoruj */ } }

function tfxIco(kind) {
  const p = { ok: '<circle cx="8" cy="8" r="6.5"/><path d="M5 8.3l2 2 4-4.3"/>', warn: '<path d="M8 2l6.5 11.5h-13z"/><path d="M8 6.5v3M8 11.3v.1"/>',
    edit: '<path d="M3 13l.7-3L10.5 3.2l2.3 2.3L6 12.3z"/>', up: '<path d="M8 13V3M3.5 7.5L8 3l4.5 4.5"/>',
    down: '<path d="M8 3v10M3.5 8.5L8 13l4.5-4.5"/>', flat: '<path d="M3 8h10"/>', bad: '<circle cx="8" cy="8" r="6.5"/><path d="M5.5 5.5l5 5M10.5 5.5l-5 5"/>',
    miss: '<circle cx="8" cy="8" r="6.5"/><path d="M5.5 8h5"/>' }[kind] || '';
  return '<svg class="tfx-ico" width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + p + '</svg>';
}
function tfxBadge(map, key) {
  const m = map[key] || [key == null ? '—' : String(key), 'flat'];
  return '<span class="tfx-badge tfx-b-' + _esc(String(key)) + '">' + tfxIco(m[1]) + _esc(m[0]) + '</span>';
}
function tfxZone(z) { return z == null ? '—' : (TFX_ZONE[z] || z); }
function tfxCompLabel(k) { const c = TFX_COMP.find(x => x[0] === k); return c ? c[1] : k; }
function tfxFmt(v, dp) { return v == null ? '—' : Number(v).toLocaleString('pl-PL', { minimumFractionDigits: dp ?? 2, maximumFractionDigits: dp ?? 2 }); }
async function tfxGet(url, opts) {
  const r = await fetch(url, opts);
  let d = null;
  try { d = await r.json(); } catch (e) { /* brak JSON */ }
  if (!r.ok || !d || d.ok === false) throw new Error((d && d.error) || ('HTTP ' + r.status));
  return d;
}
function tfxLoading(el, txt) { el.innerHTML = '<p class="tf-muted">' + _esc(txt || 'Ładowanie…') + '</p>'; }
function tfxError(el, msg, retry) {
  el.innerHTML = '<div class="tfx-err" role="alert">' + tfxIco('bad') + 'Błąd: ' + _esc(msg) +
    ' <button type="button" class="btn" onclick="' + retry + '()">Ponów</button></div>';
}
function tfxNext(key) { tfxSeq[key] = (tfxSeq[key] || 0) + 1; return tfxSeq[key]; }
function tfxChart(key, cv, cfg) {
  if (tfxCharts[key]) { tfxCharts[key].destroy(); delete tfxCharts[key]; }
  if (cv && cfg) tfxCharts[key] = new Chart(cv, cfg);
}
function tfxFill(id, opts, cur) {
  const el = document.getElementById(id);
  if (!el) return;
  const keep = cur !== undefined ? cur : el.value;
  el.innerHTML = opts.map(o => '<option value="' + _esc(o[0]) + '">' + _esc(o[1]) + '</option>').join('');
  if (opts.some(o => o[0] === keep)) el.value = keep;
}
function tfxSeg(id, items, cur, fn) {
  const el = document.getElementById(id);
  if (!el) return;
  el.innerHTML = items.map(i => '<button type="button" aria-pressed="' + (i[0] === cur) + '" onclick="' + fn + '(\'' + i[0] + '\')">' + _esc(i[1]) + '</button>').join('');
}
function tfxTariffs() {
  const z = (_taryfaCatalog && _taryfaCatalog.zones) || {};
  const l = Object.keys(z).filter(t => t !== 'dynamic_distribution_zones');
  return l.length ? l : ['G11', 'G12', 'G12w', 'G13'];
}
async function tfxEnsureCatalog() {
  if (_taryfaCatalog) return _taryfaCatalog;
  const d = await tfxGet('api/tariff_catalog');
  _taryfaCatalog = d;
  return d;
}
function tfxZonesFor(tariff) {
  const s = new Set();
  ((_taryfaCatalog && _taryfaCatalog.periods) || []).forEach(p => {
    const e = p.energy_net || {};
    (tariff ? [tariff] : Object.keys(e)).forEach(t => Object.keys(e[t] || {}).forEach(z => s.add(z)));
  });
  return [...s];
}
function tfxVal(id) { const e = document.getElementById(id); return e ? e.value : ''; }

/* nawigacja podsekcji */
function tfxInit() {
  const nav = document.getElementById('tfxNav');
  if (!nav) return;
  if (!tfxInited) {
    tfxInited = true;
    nav.innerHTML = TFX_SECTIONS.map(s => '<button type="button" role="tab" id="tfxT-' + s[0] + '" aria-controls="tfxP-' + s[0] +
      '" onclick="tfxShow(\'' + s[0] + '\')">' + _esc(s[1]) + '</button>').join('');
    nav.addEventListener('keydown', e => {
      const i = TFX_SECTIONS.findIndex(s => s[0] === tfxState.sec);
      const n = e.key === 'ArrowRight' ? i + 1 : e.key === 'ArrowLeft' ? i - 1 : null;
      if (n == null) return;
      e.preventDefault();
      tfxShow(TFX_SECTIONS[(n + TFX_SECTIONS.length) % TFX_SECTIONS.length][0], true);
    });
    const rf = document.getElementById('tfxRTariff') && ['tfxRTariff', 'tfxRZone', 'tfxRComp', 'tfxRFrom', 'tfxRTo', 'tfxRSource', 'tfxRConf', 'tfxRQ'];
    (rf || []).forEach(id => {
      const el = document.getElementById(id);
      el.addEventListener(id === 'tfxRQ' ? 'input' : 'change', () => {
        clearTimeout(tfxDeb); tfxDeb = setTimeout(tfxLoadRates, 250);
      });
    });
  }
  if (!TFX_SECTIONS.some(s => s[0] === tfxState.sec)) tfxState.sec = 'now';
  tfxShow(tfxState.sec);
}
function tfxShow(sec, focus) {
  tfxState.sec = sec; tfxSave();
  TFX_SECTIONS.forEach(s => {
    const b = document.getElementById('tfxT-' + s[0]), p = document.getElementById('tfxP-' + s[0]);
    const on = s[0] === sec;
    if (b) { b.setAttribute('aria-selected', on); b.tabIndex = on ? 0 : -1; if (on && focus) b.focus(); }
    if (p) p.hidden = !on;
  });
  if (sec === 'now' && _taryfaWeekChart) _taryfaWeekChart.resize();
  tfxLoadSec(sec);
}
function tfxLoadSec(sec) {
  ({ now: tfxLoadNow, rates: tfxLoadRates, break: tfxLoadBreak, cmp: tfxLoadCmp, src: tfxLoadSources })[sec]();
}

/* 1. Teraz */
function tfxLoadNow() {
  tfxLoadNowTile();
  tfxLoadSchedule();
}
async function tfxLoadNowTile() {
  const el = document.getElementById('tfxNowTile');
  const seq = tfxNext('nowTile');
  tfxLoading(el);
  try {
    const d = await tfxGet('api/tariff_now');
    if (seq !== tfxSeq.nowTile) return;
    const nc = d.next_change;
    const nxt = nc ? 'od ' + _esc(String(nc.at).slice(11, 13)) + ':00 strefa: ' + _esc(tfxZone(nc.zone)) : 'brak zmiany w horyzoncie';
    el.innerHTML = '<div class="tfx-grid">' +
      '<div><div class="tfx-k">Strefa</div><div class="tfx-v">' + _esc(tfxZone(d.zone)) + '</div><div class="tf-muted">taryfa ' + _esc(d.tariff) + '</div></div>' +
      '<div><div class="tfx-k">Cena brutto</div><div class="tfx-v">' + tfxFmt(d.gross_per_kwh, 4) + ' zł/kWh</div><div class="tf-muted">netto ' + tfxFmt(d.net_per_kwh, 4) + '</div></div>' +
      '<div><div class="tfx-k">Poziom</div><div class="tfx-v">' + tfxBadge(TFX_LEVEL, d.level) + '</div></div>' +
      '<div><div class="tfx-k">Następna zmiana</div><div class="tfx-v tfx-sm">' + nxt + '</div></div>' +
      '<div><div class="tfx-k">Pewność i źródło</div><div class="tfx-v tfx-sm">' + tfxBadge(TFX_CONF, d.confidence) + '</div><div class="tf-muted">okres cennika od ' + _esc(d.period_from || '—') + '</div></div>' +
      '</div>';
  } catch (e) { if (seq === tfxSeq.nowTile) tfxError(el, e.message, 'tfxLoadNowTile'); }
}
async function tfxLoadSchedule() {
  const note = document.getElementById('tfxScheduleNote'), cv = document.getElementById('tfxScheduleChart');
  const seq = tfxNext('sched');
  note.textContent = 'Ładowanie…';
  try {
    const d = await tfxGet('api/tariff/schedule?hours=48');
    if (seq !== tfxSeq.sched) return;
    const s = d.schedule || [];
    if (!s.length) { tfxChart('sched'); note.textContent = 'Brak danych harmonogramu.'; return; }
    const col = { cheap: '#16a34a', mid: '#d97706', expensive: '#dc2626', flat: '#6b7280' };
    tfxChart('sched', cv, {
      type: 'bar',
      data: { labels: s.map(x => x.hour), datasets: [{ label: 'Cena brutto', data: s.map(x => x.gross),
        backgroundColor: s.map(x => col[x.level] || col.flat), borderColor: s.map((x, i) => i === 0 ? '#111827' : 'transparent'),
        borderWidth: s.map((x, i) => i === 0 ? 3 : 0), categoryPercentage: 1, barPercentage: 1 }] },
      options: { responsive: true, maintainAspectRatio: false, animation: false,
        plugins: { legend: { display: false }, tooltip: { callbacks: {
          title: it => { const k = it[0].label; return k.slice(8, 10) + '.' + k.slice(5, 7) + ' ' + k.slice(11, 13) + ':00'; },
          label: c => { const x = s[c.dataIndex]; return [(x.gross == null ? '—' : x.gross.toFixed(4)) + ' zł/kWh', 'strefa: ' + tfxZone(x.zone), 'poziom: ' + (TFX_LEVEL[x.level] || [x.level])[0]]; } } } },
        scales: { x: { ticks: { autoSkip: false, maxRotation: 0, font: { size: 10 },
          callback: function (v) { const k = this.getLabelForValue(v); return k.slice(11, 13) === '00' || v === 0 ? k.slice(8, 10) + '.' + k.slice(5, 7) + ' ' + k.slice(11, 13) + 'h' : (+k.slice(11, 13) % 6 === 0 ? k.slice(11, 13) + 'h' : ''); } } },
          y: { beginAtZero: true, ticks: { callback: v => v.toFixed(2), font: { size: 10 } } } } },
    });
    document.getElementById('tfxScheduleLegend').innerHTML = ['cheap', 'mid', 'expensive'].map(k =>
      '<span><i style="background:' + col[k] + '"></i>' + tfxBadge(TFX_LEVEL, k) + '</span>').join('') + '<span>Czarny obrys: bieżąca godzina</span>';
    note.textContent = 'Taryfa ' + d.tariff + ', ' + s.length + ' godz. od bieżącej.';
  } catch (e) { if (seq === tfxSeq.sched) { tfxChart('sched'); tfxError(note, e.message, 'tfxLoadSchedule'); } }
}

/* 2. Stawki */
async function tfxLoadRates() {
  const cnt = document.getElementById('tfxRCount'), tbl = document.getElementById('tfxRTable');
  const seq = tfxNext('rates');
  try { await tfxEnsureCatalog(); } catch (e) { /* filtry zostaną puste, zapytanie nadal działa */ }
  if (!tfxLoadRates.filled) {
    tfxLoadRates.filled = true;
    const src = Object.keys(((_taryfaCatalog || {}).meta || {}).sources || {});
    tfxFill('tfxRTariff', [['', 'Wszystkie']].concat(tfxTariffs().map(t => [t, t])));
    tfxFill('tfxRZone', [['', 'Wszystkie']].concat(tfxZonesFor().map(z => [z, tfxZone(z)])));
    tfxFill('tfxRComp', [['', 'Wszystkie']].concat(TFX_COMP.filter(c => c[2] !== 'vat').map(c => [c[0], c[1]])));
    tfxFill('tfxRSource', [['', 'Wszystkie']].concat(src.map(k => [k, k])));
    tfxFill('tfxRConf', [['', 'Wszystkie']].concat(Object.keys(TFX_CONF).map(k => [k, TFX_CONF[k][0]])));
  }
  const q = new URLSearchParams();
  [['tariff', 'tfxRTariff'], ['zone', 'tfxRZone'], ['component', 'tfxRComp'], ['from', 'tfxRFrom'], ['to', 'tfxRTo'],
    ['source', 'tfxRSource'], ['confidence', 'tfxRConf'], ['q', 'tfxRQ']].forEach(p => { const v = tfxVal(p[1]).trim(); if (v) q.set(p[0], v); });
  tfxLoading(tbl);
  try {
    const d = await tfxGet('api/tariff/rates?' + q.toString());
    if (seq !== tfxSeq.rates) return;
    const rows = d.rows || [];
    cnt.textContent = 'Wyniki: ' + (d.count != null ? d.count : rows.length) + (d.truncated ? ' (lista ucięta do 2000 wierszy — zawęź filtry)' : '');
    if (!rows.length) { tbl.innerHTML = '<p class="tf-muted">Brak stawek dla wybranych filtrów.</p>'; return; }
    tbl.innerHTML = '<table class="tfx-tbl"><thead><tr><th class="l">Okres</th><th class="l">Taryfa</th><th class="l">Strefa</th><th class="l">Składnik</th>' +
      '<th class="num">Netto</th><th class="num">Brutto</th><th class="l">Jedn.</th><th class="l">Pewność</th><th class="l">Dokument / faktura</th></tr></thead><tbody>' +
      rows.map(r => {
        const doc = r.source_url ? '<a href="' + _esc(r.source_url) + '" target="_blank" rel="noopener">' + _esc(r.doc_label || r.source_key || 'dokument') + '</a>'
          : _esc(r.doc_label || r.source_key || '');
        const inv = r.invoice_no ? '<div class="tf-muted">faktura ' + _esc(r.invoice_no) + '</div>' : '';
        return '<tr><td class="l">' + _esc(r.period_from || '') + ' … ' + _esc(r.period_to || '') + '</td><td class="l">' + _esc(r.tariff) +
          '</td><td class="l">' + _esc(tfxZone(r.zone)) + '</td><td class="l" title="' + _esc(r.note || '') + '">' + _esc(r.label) + '</td><td class="num">' + tfxFmt(r.net, 4) +
          '</td><td class="num">' + tfxFmt(r.gross, 4) + '</td><td class="l">' + _esc(r.unit || '') + '</td><td class="l">' + tfxBadge(TFX_CONF, r.confidence) +
          '</td><td class="l">' + (doc || '—') + inv + '</td></tr>';
      }).join('') + '</tbody></table>';
  } catch (e) { if (seq === tfxSeq.rates) { cnt.textContent = ''; tfxError(tbl, e.message, 'tfxLoadRates'); } }
}

/* wspólne: wlicz + podstawa */
function tfxRenderIncl() {
  const html = TFX_COMP.map(c => {
    const on = tfxState.incl[c[0]] !== false;
    const dis = c[0] === 'vat' && tfxState.basis !== 'gross';
    return '<label class="tfx-chk"><input type="checkbox" ' + (on ? 'checked ' : '') + (dis ? 'disabled ' : '') + 'onchange="tfxToggleComp(\'' + c[0] + '\', this.checked)"> ' +
      _esc(c[1]) + (c[2] === 'fixed' ? ' <span class="tf-muted">(stały)</span>' : '') + '</label>';
  }).join('');
  ['tfxIncl', 'tfxIncl2'].forEach(id => { const b = document.getElementById(id); if (b) b.innerHTML = html; });
}
function tfxToggleComp(k, on) { tfxState.incl[k] = on; tfxSave(); tfxReloadActive(); }
function tfxSetBasis(b) { tfxState.basis = b; tfxSave(); tfxRenderIncl(); tfxReloadActive(); }
function tfxReloadActive() {
  tfxSeg('tfxBBasis', [['gross', 'Brutto'], ['net', 'Netto']], tfxState.basis, 'tfxSetBasis');
  if (tfxState.sec === 'break') tfxLoadBreak(true); else if (tfxState.sec === 'cmp') tfxLoadCmp(true);
}
function tfxInclParam() {
  const on = TFX_COMP.filter(c => tfxState.incl[c[0]] !== false && !(c[0] === 'vat' && tfxState.basis !== 'gross')).map(c => c[0]);
  return on.length === TFX_COMP.length ? '' : on.join(',');
}
function tfxNoneIncluded() {
  return !TFX_COMP.some(c => c[0] !== 'vat' && tfxState.incl[c[0]] !== false);
}
function tfxAmount(c) { return tfxState.basis === 'gross' ? c.gross : c.net; }
function tfxPad(n) { return String(n).padStart(2, '0'); }
function tfxDefaultAt(scope) {
  const n = new Date(), y = new Date(Date.now() - 86400000);
  const d = x => x.getFullYear() + '-' + tfxPad(x.getMonth() + 1) + '-' + tfxPad(x.getDate());
  if (scope === 'hour') return d(n) + 'T' + tfxPad(n.getHours());
  if (scope === 'day') return d(y);
  if (scope === 'month') return d(n).slice(0, 7);
  if (scope === 'year') return String(n.getFullYear());
  const inv = (typeof _lastInvoices !== 'undefined' ? _lastInvoices : []).filter(i => i.month).map(i => i.month).sort().pop();
  return inv || '';
}
function tfxAtInput(id, scope, cur, onch) {
  const v = cur || tfxDefaultAt(scope);
  const lbl = ' aria-label="Termin"';
  if (scope === 'hour') return '<input type="datetime-local" step="3600" id="' + id + '"' + lbl + ' value="' + _esc(v + ':00') + '" onchange="' + onch + '">';
  if (scope === 'day') return '<input type="date" id="' + id + '"' + lbl + ' value="' + _esc(v) + '" onchange="' + onch + '">';
  if (scope === 'month') return '<input type="month" id="' + id + '"' + lbl + ' value="' + _esc(v) + '" onchange="' + onch + '">';
  if (scope === 'year') return '<input type="number" id="' + id + '"' + lbl + ' min="2020" max="2100" value="' + _esc(v) + '" onchange="' + onch + '">';
  const inv = (typeof _lastInvoices !== 'undefined' ? _lastInvoices : []).filter(i => i.month).map(i => i.month).sort().reverse();
  if (!inv.length) return '<select id="' + id + '"' + lbl + '><option value="">brak faktur</option></select>';
  return '<select id="' + id + '"' + lbl + ' onchange="' + onch + '">' + inv.map(m => '<option value="' + _esc(m) + '"' + (m === v ? ' selected' : '') + '>' + _esc(m) + '</option>').join('') + '</select>';
}
function tfxAtValue(id, scope) {
  const v = tfxVal(id);
  return scope === 'hour' ? v.slice(0, 13) : v;
}

/* 3. Rozbicie */
let tfxBAt = {};
function tfxSetBScope(s) {
  tfxBAt[tfxState.bScope] = tfxAtValue('tfxBAt', tfxState.bScope);
  tfxState.bScope = s; tfxSave(); tfxLoadBreak(true);
}
async function tfxLoadBreak(keep) {
  const st = document.getElementById('tfxBState');
  try { await tfxEnsureCatalog(); } catch (e) { /* lista taryf spadnie na domyślną */ }
  const sc = tfxState.bScope;
  if (!keep || !document.getElementById('tfxBAt')) {
    tfxFill('tfxBTariff', tfxTariffs().map(t => [t, t]), tfxVal('tfxBTariff') || _tfBase());
  }
  const bt = document.getElementById('tfxBTariff');
  if (bt && !bt.dataset.bound) { bt.dataset.bound = '1'; bt.addEventListener('change', () => tfxLoadBreak(true)); }
  tfxSeg('tfxBScope', TFX_SCOPES, sc, 'tfxSetBScope');
  tfxSeg('tfxBBasis', [['gross', 'Brutto'], ['net', 'Netto']], tfxState.basis, 'tfxSetBasis');
  const wrap = document.getElementById('tfxBAtWrap');
  if (!wrap.dataset.scope || wrap.dataset.scope !== sc) {
    wrap.dataset.scope = sc;
    wrap.innerHTML = 'Termin ' + tfxAtInput('tfxBAt', sc, tfxBAt[sc], 'tfxLoadBreak(true)');
  }
  tfxRenderIncl();
  const out = document.getElementById('tfxBTable'), tot = document.getElementById('tfxBTotal');
  const seq = tfxNext('break');
  const at = tfxAtValue('tfxBAt', sc);
  if (!at) { st.textContent = sc === 'invoice' ? 'Brak faktur do wyboru.' : 'Wybierz termin.'; out.innerHTML = ''; tot.innerHTML = ''; tfxChart('break'); return; }
  if (tfxNoneIncluded()) { st.textContent = 'Wybierz co najmniej jeden składnik.'; out.innerHTML = ''; tot.innerHTML = ''; tfxChart('break'); return; }
  const q = new URLSearchParams({ tariff: tfxVal('tfxBTariff'), basis: tfxState.basis });
  q.set({ hour: 'at', day: 'day', month: 'month', invoice: 'invoice' }[sc], at);
  const inc = tfxInclParam(); if (inc) q.set('include', inc);
  tfxLoading(st);
  try {
    const d = await tfxGet('api/tariff/breakdown?' + q.toString());
    if (seq !== tfxSeq.break) return;
    st.textContent = (d.label || '') + (d.note ? ' — ' + d.note : '');
    tfxRenderBreak(d);
  } catch (e) { if (seq === tfxSeq.break) { tfxChart('break'); out.innerHTML = ''; tot.innerHTML = ''; tfxError(st, e.message, 'tfxLoadBreak'); } }
}
function tfxRenderBreak(d) {
  const comps = d.components || [];
  // Składniki mają już brutto z VAT; wiersz `vat` to sam podatek „w tym” — poza paskiem i udziałami (inaczej VAT liczony 2x).
  const inc = comps.filter(c => c.included && c.key !== 'vat');
  const vatOn = comps.some(c => c.key === 'vat' && c.included);
  const bLbl = d.basis === 'gross' ? (vatOn ? 'brutto' : 'brutto bez VAT') : 'netto';
  const tot = d.basis === 'gross' ? d.total_gross : d.total_net;
  const idx = k => Math.max(0, TFX_COMP.findIndex(c => c[0] === k));
  const items = inc.filter(c => tfxAmount(c) != null && tfxAmount(c) !== 0);
  tfxChart('break', document.getElementById('tfxBreakChart'), {
    type: 'bar',
    data: { labels: [d.label || ''], datasets: items.map(c => ({ label: c.label, data: [tfxAmount(c)], backgroundColor: TFX_COLORS[idx(c.key) % TFX_COLORS.length],
      borderColor: (getComputedStyle(document.body).getPropertyValue('--card').trim() || '#ffffff'), borderWidth: 2, borderSkipped: false })) },
    options: { indexAxis: 'y', responsive: true, maintainAspectRatio: false, animation: false,
      plugins: { legend: { display: false }, tooltip: { callbacks: { label: c => c.dataset.label + ': ' + tfxFmt(c.parsed.x, 4) + ' zł' } } },
      scales: { x: { stacked: true, ticks: { font: { size: 10 }, callback: v => tfxFmt(v, 2) } }, y: { stacked: true, display: false } } },
  });
  document.getElementById('tfxBLegend').innerHTML = items.map(c => '<span><i style="background:' + TFX_COLORS[idx(c.key) % TFX_COLORS.length] + '"></i>' + _esc(c.label) + '</span>').join('');
  document.getElementById('tfxBTable').innerHTML = '<table class="tfx-tbl"><thead><tr><th class="l">Składnik</th><th class="num">Stawka netto</th><th class="num">Kwota (' +
    bLbl + ')</th><th class="num">Udział</th></tr></thead><tbody>' + comps.map(c => {
    const a = tfxAmount(c);
    const isVat = c.key === 'vat';
    const share = isVat ? (c.included ? 'w tym' : '—') : (c.included && tot ? tfxFmt(a / tot * 100, 1) + ' %' : '—');
    const rate = c.rate_net == null ? '—' : tfxFmt(c.rate_net, 4) + ' ' + _esc(c.unit || '');
    return '<tr' + (c.included ? '' : ' class="tfx-off"') + '><td class="l">' + _esc(c.label) + (c.included ? '' : ' <span class="tf-muted">(wyłączony)</span>') + '</td><td class="num">' + rate +
      '</td><td class="num">' + (c.included ? tfxFmt(a, 4) : '—') + '</td><td class="num">' + share + '</td></tr>';
  }).join('') + '</tbody></table>';
  document.getElementById('tfxBTotal').innerHTML = '<b>Razem ' + bLbl + ': ' + tfxFmt(tot, 2) + ' zł</b>' +
    ' <span class="tf-muted">· ' + tfxFmt(d.kwh, 2) + ' kWh' + (d.per_kwh_gross != null ? ' · ' + tfxFmt(d.per_kwh_gross, 4) + ' zł/kWh brutto' : '') + '</span>';
}

/* 4. Porównania */
function tfxSetCMode(m) { tfxState.cMode = m; tfxSave(); tfxCmpDef = {}; tfxLoadCmp(); }
function tfxSetCScope(s) {
  tfxCmpDef.at = undefined; tfxState.cScope = s; tfxSave(); tfxLoadCmp();
}
function tfxCmpTariffChanged() {
  tfxFill('tfxCZ', tfxZonesFor(tfxVal('tfxCT')).map(z => [z, tfxZone(z)]), '');
  tfxLoadCmp(true);
}
async function tfxLoadCmp(keep) {
  try { await tfxEnsureCatalog(); } catch (e) { /* domyślna lista taryf */ }
  tfxSeg('tfxCMode', TFX_MODES, tfxState.cMode, 'tfxSetCMode');
  tfxRenderIncl();
  const ctl = document.getElementById('tfxCCtl');
  const m = tfxState.cMode;
  if (!keep || ctl.dataset.mode !== m + (m === 'tariff' ? tfxState.cScope : '')) {
    ctl.dataset.mode = m + (m === 'tariff' ? tfxState.cScope : '');
    const tr = tfxTariffs();
    const selTariff = (id, lbl, def) => '<label>' + lbl + ' <select id="' + id + '" onchange="' + (id === 'tfxCT' ? 'tfxCmpTariffChanged()' : 'tfxLoadCmp(true)') + '">' + tr.map(t => '<option' + (t === def ? ' selected' : '') + '>' + _esc(t) + '</option>').join('') + '</select></label>';
    if (m === 'tariff') {
      const base = _tfBase(), other = tr.find(t => t !== base) || base;
      ctl.innerHTML = selTariff('tfxCA', 'Taryfa A', tfxVal('tfxCA') || base) + selTariff('tfxCB', 'Taryfa B', tfxVal('tfxCB') || other) +
        '<div><div class="tfx-lbl">Zakres</div><div class="tsim-seg" role="group" aria-label="Zakres porównania" id="tfxCScope"></div></div>' +
        '<label>Termin ' + tfxAtInput('tfxCAt', tfxState.cScope, tfxCmpDef.at, 'tfxLoadCmp(true)') + '</label>' +
        '<div><div class="tfx-lbl">Podstawa</div><div class="tsim-seg" role="group" aria-label="Podstawa" id="tfxCBasis"></div></div>';
      tfxSeg('tfxCScope', TFX_CSCOPES, tfxState.cScope, 'tfxSetCScope');
    } else if (m === 'period') {
      const y = new Date().getFullYear();
      ctl.innerHTML = selTariff('tfxCT', 'Taryfa', tfxVal('tfxCT') || _tfBase()) +
        '<label>Strefa <select id="tfxCZ" onchange="tfxLoadCmp(true)"></select></label>' +
        '<label>Składnik <select id="tfxCC" onchange="tfxLoadCmp(true)">' + TFX_COMP.filter(c => c[2] !== 'vat').map(c => '<option value="' + c[0] + '">' + _esc(c[1]) + '</option>').join('') + '</select></label>' +
        '<label>Od <input type="date" id="tfxCF" value="' + (y - 1) + '-01-01" onchange="tfxLoadCmp(true)"></label>' +
        '<label>Do <input type="date" id="tfxCTo" value="' + y + '-12-31" onchange="tfxLoadCmp(true)"></label>' +
        '<div><div class="tfx-lbl">Podstawa</div><div class="tsim-seg" role="group" aria-label="Podstawa" id="tfxCBasis"></div></div>';
      tfxFill('tfxCZ', tfxZonesFor(tfxVal('tfxCT')).map(z => [z, tfxZone(z)]));
    } else {
      ctl.innerHTML = '<label>Miesiąc ' + tfxAtInput('tfxCAt', 'month', tfxCmpDef.at || tfxDefaultAt('invoice') || tfxDefaultAt('month'), 'tfxLoadCmp(true)') + '</label>';
    }
  }
  tfxSeg('tfxCBasis', [['gross', 'Brutto'], ['net', 'Netto']], tfxState.basis, 'tfxSetBasis');
  document.getElementById('tfxCChartWrap').style.display = m === 'invoice' ? 'none' : '';
  document.getElementById('tfxIncl2').parentNode.style.display = m === 'invoice' ? 'none' : '';
  if (m === 'tariff') tfxCmpTariff(); else if (m === 'period') tfxCmpPeriod(); else tfxCmpInvoice();
}
function tfxCmpBase(seqKey) {
  const st = document.getElementById('tfxCState');
  ['tfxCKpi', 'tfxCTable', 'tfxCZones', 'tfxCLegend'].forEach(i => { document.getElementById(i).innerHTML = ''; });
  return { st, seq: tfxNext(seqKey) };
}
async function tfxCmpTariff() {
  const { st, seq } = tfxCmpBase('cmp');
  const sc = tfxState.cScope;
  const at = tfxAtValue('tfxCAt', sc);
  tfxCmpDef.at = at;
  if (!at) { st.textContent = 'Wybierz termin.'; tfxChart('cmp'); return; }
  if (tfxNoneIncluded()) { st.textContent = 'Wybierz co najmniej jeden składnik.'; tfxChart('cmp'); return; }
  const q = new URLSearchParams({ mode: 'tariff', a: tfxVal('tfxCA'), b: tfxVal('tfxCB'), scope: sc, at, basis: tfxState.basis });
  const inc = tfxInclParam(); if (inc) q.set('include', inc);
  tfxLoading(st);
  try {
    const d = await tfxGet('api/tariff/compare?' + q.toString());
    if (seq !== tfxSeq.cmp) return;
    st.textContent = '';
    const A = d.a, B = d.b;
    const keys = TFX_COMP.map(c => c[0]).filter(k => [A, B].some(x => (x.components || []).some(c => c.key === k && c.included)));
    const val = (x, k) => { const c = (x.components || []).find(z => z.key === k); return c && c.included ? tfxAmount(c) : 0; };
    const diff = d.diff;
    const dir = diff == null ? ['flat', 'brak danych'] : diff > 0 ? ['up', 'A drożej niż B'] : diff < 0 ? ['down', 'A taniej niż B'] : ['flat', 'bez różnicy'];
    document.getElementById('tfxCKpi').innerHTML = '<div class="tfx-tile"><div class="tfx-k">Różnica A − B (' + (d.basis === 'gross' ? 'brutto' : 'netto') + ')</div><div class="tfx-v">' + tfxIco(dir[0]) + ' ' + tfxFmt(diff, 2) + ' zł' +
      (d.diff_pct != null ? ' (' + tfxFmt(d.diff_pct, 1) + ' %)' : '') + '</div><div class="tf-muted">' + _esc(dir[1]) + ' · A ' + _esc(A.tariff) + ': ' + tfxFmt(A.total, 2) + ' zł · B ' + _esc(B.tariff) + ': ' + tfxFmt(B.total, 2) + ' zł · zużycie ' + tfxFmt(A.kwh, 2) + ' kWh</div></div>';
    tfxChart('cmp', document.getElementById('tfxCmpChart'), {
      type: 'bar',
      data: { labels: keys.map(tfxCompLabel), datasets: [
        { label: 'A: ' + A.tariff, data: keys.map(k => val(A, k)), backgroundColor: '#2563eb' },
        { label: 'B: ' + B.tariff, data: keys.map(k => val(B, k)), backgroundColor: '#d97706' }] },
      options: { responsive: true, maintainAspectRatio: false, animation: false,
        plugins: { legend: { display: true, position: 'bottom' }, tooltip: { callbacks: { label: c => c.dataset.label + ': ' + tfxFmt(c.parsed.y, 4) + ' zł' } } },
        scales: { x: { ticks: { font: { size: 10 }, maxRotation: 60 } }, y: { ticks: { font: { size: 10 } } } } },
    });
    document.getElementById('tfxCLegend').innerHTML = '<span><i style="background:#2563eb"></i>A: ' + _esc(A.tariff) + '</span><span><i style="background:#d97706"></i>B: ' + _esc(B.tariff) + '</span>';
    document.getElementById('tfxCTable').innerHTML = '<table class="tfx-tbl"><thead><tr><th class="l">Składnik</th><th class="num">A: ' + _esc(A.tariff) + '</th><th class="num">B: ' + _esc(B.tariff) +
      '</th><th class="num">A − B</th></tr></thead><tbody>' + keys.map(k => '<tr><td class="l">' + _esc(tfxCompLabel(k)) + '</td><td class="num">' + tfxFmt(val(A, k), 4) + '</td><td class="num">' + tfxFmt(val(B, k), 4) +
      '</td><td class="num">' + tfxFmt(val(A, k) - val(B, k), 4) + '</td></tr>').join('') + '</tbody></table>';
    const zr = (t, zs) => (zs || []).map(z => '<tr><td class="l">' + _esc(t) + '</td><td class="l">' + _esc(tfxZone(z.zone)) + '</td><td class="l">' + tfxBadge(TFX_LEVEL, z.level) + '</td><td class="num">' + tfxFmt(z.gross, 4) + '</td></tr>').join('');
    document.getElementById('tfxCZones').innerHTML = '<h4 class="tf-h tf-gap">Stawki per strefa (brutto, zł/kWh)</h4><table class="tfx-tbl"><thead><tr><th class="l">Taryfa</th><th class="l">Strefa</th><th class="l">Poziom</th><th class="num">Cena brutto</th></tr></thead><tbody>' +
      zr(A.tariff, (d.zones || {}).a) + zr(B.tariff, (d.zones || {}).b) + '</tbody></table>';
  } catch (e) { if (seq === tfxSeq.cmp) { tfxChart('cmp'); tfxError(st, e.message, 'tfxCmpTariff'); } }
}
async function tfxCmpPeriod() {
  const { st, seq } = tfxCmpBase('cmp');
  const comp = tfxVal('tfxCC');
  const q = new URLSearchParams({ mode: 'period', tariff: tfxVal('tfxCT'), from: tfxVal('tfxCF'), to: tfxVal('tfxCTo') });
  if (tfxVal('tfxCZ')) q.set('zone', tfxVal('tfxCZ'));
  tfxLoading(st);
  try {
    const d = await tfxGet('api/tariff/compare?' + q.toString());
    if (seq !== tfxSeq.cmp) return;
    const ps = d.periods || [];
    if (!ps.length) { tfxChart('cmp'); st.textContent = 'Brak okresów cennika w wybranym zakresie.'; return; }
    st.textContent = 'Taryfa ' + d.tariff + (d.zone ? ', strefa: ' + tfxZone(d.zone) : '') + '.';
    const f = p => { const c = (p.components || {})[comp]; return c ? (tfxState.basis === 'gross' ? c.gross : c.net) : null; };
    tfxChart('cmp', document.getElementById('tfxCmpChart'), {
      type: 'line',
      data: { labels: ps.map(p => p.from), datasets: [{ label: tfxCompLabel(comp) + ' (' + (tfxState.basis === 'gross' ? 'brutto' : 'netto') + ')', data: ps.map(f), stepped: true,
        borderColor: '#2563eb', backgroundColor: 'rgba(37,99,235,.1)', pointRadius: 4, borderWidth: 2, spanGaps: false }] },
      options: { responsive: true, maintainAspectRatio: false, animation: false,
        plugins: { legend: { display: true, position: 'bottom' }, tooltip: { callbacks: { title: it => 'od ' + it[0].label, label: c => c.dataset.label + ': ' + tfxFmt(c.parsed.y, 4) } } },
        scales: { x: { ticks: { font: { size: 10 } } }, y: { ticks: { font: { size: 10 } } } } },
    });
    document.getElementById('tfxCLegend').innerHTML = '<span><i style="background:#2563eb"></i>' + _esc(tfxCompLabel(comp)) + '</span>';
    document.getElementById('tfxCTable').innerHTML = '<table class="tfx-tbl"><thead><tr><th class="l">Od</th><th class="l">Do</th><th class="l">Pewność</th><th class="num">' + _esc(tfxCompLabel(comp)) +
      '</th></tr></thead><tbody>' + ps.map(p => '<tr><td class="l">' + _esc(p.from) + '</td><td class="l">' + _esc(p.to) + '</td><td class="l">' + tfxBadge(TFX_CONF, p.confidence) + '</td><td class="num">' + tfxFmt(f(p), 4) + '</td></tr>').join('') + '</tbody></table>';
  } catch (e) { if (seq === tfxSeq.cmp) { tfxChart('cmp'); tfxError(st, e.message, 'tfxCmpPeriod'); } }
}
async function tfxCmpInvoice() {
  const { st, seq } = tfxCmpBase('cmp');
  tfxChart('cmp');
  const month = tfxVal('tfxCAt');
  tfxCmpDef.at = month;
  if (!month) { st.textContent = 'Wybierz miesiąc.'; return; }
  tfxLoading(st);
  try {
    const d = await tfxGet('api/tariff/compare?mode=invoice&month=' + encodeURIComponent(month));
    if (seq !== tfxSeq.cmp) return;
    const S = { match: ['ok', 'zgodne z fakturą'], diff: ['warn', 'różnice powyżej progu'], no_invoice: ['miss', 'brak faktury za ten miesiąc'] }[d.status] || ['flat', d.status];
    st.innerHTML = '<span class="tfx-badge">' + tfxIco(S[0]) + _esc(S[1]) + '</span> <span class="tf-muted">faktura: ' + _esc(d.invoice_no || '—') + ' · próg ' + _esc(String(d.tolerance_pct)) + ' %</span>';
    const RS = { ok: ['ok', 'zgodne'], diff: ['warn', 'różnica'], missing: ['miss', 'brak na fakturze'] };
    const rows = d.rows || [];
    document.getElementById('tfxCTable').innerHTML = rows.length ? '<table class="tfx-tbl"><thead><tr><th class="l">Składnik</th><th class="l">Strefa</th><th class="num">Dokument</th><th class="num">Faktura</th><th class="num">Różnica</th><th class="l">Status</th></tr></thead><tbody>' +
      rows.map(r => { const s = RS[r.status] || ['flat', r.status]; const bs = ' <span class="tf-muted">' + (r.basis === 'gross' ? 'brutto' : 'netto') + '</span>'; return '<tr><td class="l">' + _esc(r.label) + '</td><td class="l">' + _esc(tfxZone(r.zone)) + '</td><td class="num">' + tfxFmt(r.doc_net, 4) + bs +
        '</td><td class="num">' + tfxFmt(r.invoice_net, 4) + bs + '</td><td class="num">' + (r.diff_pct == null ? '—' : tfxFmt(r.diff_pct, 1) + ' %') + '</td><td class="l"><span class="tfx-badge">' + tfxIco(s[0]) + _esc(s[1]) + '</span></td></tr>'; }).join('') + '</tbody></table>'
      : '<p class="tf-muted">Brak składników do porównania.</p>';
  } catch (e) { if (seq === tfxSeq.cmp) tfxError(st, e.message, 'tfxCmpInvoice'); }
}

/* 5. Źródła i aktualizacje (strażnik, historia, nowy okres są wyżej w tym samym panelu) */
async function tfxLoadSources() {
  const el = document.getElementById('tfxSources');
  tfxLoading(el);
  try {
    const d = await tfxEnsureCatalog();
    const src = ((d.meta || {}).sources) || {};
    const keys = Object.keys(src);
    el.innerHTML = keys.length ? '<table class="tfx-tbl"><thead><tr><th class="l">Klucz</th><th class="l">Dokument</th></tr></thead><tbody>' + keys.map(k => {
      const v = src[k], url = typeof v === 'string' ? v : (v && v.url) || '', lbl = typeof v === 'object' && v && v.label ? v.label : url;
      return '<tr><td class="l">' + _esc(k) + '</td><td class="l">' + (url ? '<a href="' + _esc(url) + '" target="_blank" rel="noopener">' + _esc(lbl) + '</a>' : _esc(lbl)) + '</td></tr>';
    }).join('') + '</tbody></table>' : '<p class="tf-muted">Brak zarejestrowanych dokumentów źródłowych.</p>';
  } catch (e) { tfxError(el, e.message, 'tfxLoadSources'); }
}

/* -- Taryfa: strażnik cenników (baner) i formularz nowego okresu -- */
async function loadTariffGuard() {
  const box = document.getElementById('tariffGuardBanner');
  if (!box) return;
  let d;
  try {
    const r = await fetch('api/tariff_guard');
    d = await r.json();
    if (!d.ok) throw new Error(d.error || ('HTTP ' + r.status));
  } catch (e) {
    box.innerHTML = '<div class="tf-muted tf-gap">Strażnik cenników: błąd ładowania (' + _esc(e.message) + ')</div>';
    _initTariffPeriodForm();
    return;
  }
  const st = d.state || {};
  let html = '';
  if (d.assumed && d.assumed.active) {
    html += '<div style="margin-bottom:10px;padding:10px 14px;border-radius:4px;font-size:13px;background:#fff8e1;border-left:4px solid #f0ad4e">'
      + '&#9888; <strong>Brak okresu cennika na dziś</strong> — używam ostatniego (do '
      + _esc(d.assumed.period_valid_to || '?') + '), stawki mogą być nieaktualne.</div>';
  }
  const docs = st.new_documents || [];
  if (docs.length) {
    html += '<div style="margin-bottom:10px;padding:10px 14px;border-radius:4px;font-size:13px;background:#e8f4fd;border-left:4px solid #2196F3">'
      + '<strong>Nowe dokumenty na stronach cenników:</strong><ul style="margin:6px 0 8px 18px;padding:0">'
      + docs.map(x => '<li>' + _esc((x.page || '').toUpperCase()) + ': <a href="' + _esc(x.url || '')
          + '" target="_blank" rel="noopener">' + _esc(x.url || '') + '</a></li>').join('')
      + '</ul><button type="button" class="btn" onclick="ackTariffGuard()">Odłóż</button></div>';
  }
  const pages = st.pages || {};
  Object.keys(pages).forEach(id => {
    if (pages[id] && pages[id].error) {
      html += '<div class="tf-muted" style="margin-bottom:6px">Strażnik: ' + _esc(id.toUpperCase())
        + ' nie odpowiada (' + _esc(pages[id].error) + ')</div>';
    }
  });
  box.innerHTML = html;
  _initTariffPeriodForm();
}

async function ackTariffGuard() {
  try {
    const r = await fetch('api/tariff_guard/ack', { method: 'POST' });
    const d = await r.json();
    if (!d.ok) { alert('Błąd: ' + (d.error || r.status)); return; }
  } catch (e) { alert('Błąd: ' + e.message); return; }
  loadTariffGuard();
}

const _TP_TARIFFS = ['G11', 'G12', 'G12w', 'G13'];
const _TP_SCALARS = [['quality_net', 'Jakościowa (zł/kWh netto)'], ['oze_net', 'OZE (zł/kWh netto)'],
  ['cogeneration_net', 'Kogeneracja (zł/kWh netto)'], ['excise_net', 'Akcyza (zł/kWh netto)']];
const _TP_FIXED = [['network_1ph', 'Sieciowa 1-faz. (zł/mies. netto)'], ['network_3ph', 'Sieciowa 3-faz. (zł/mies. netto)'],
  ['subscription_dist', 'Abonament (zł/mies. netto)']];
let _tpFormTariff = null;

function _tpNum(id, label, val, extra) {
  return '<label class="tf-muted" style="display:block;margin:4px 0">' + _esc(label)
    + ' <input type="number" step="0.0001" min="0" id="' + _esc(id) + '" value="' + _esc(String(val ?? ''))
    + '" data-orig="' + _esc(String(val ?? '')) + '" style="width:100px" ' + (extra || '') + '></label>';
}

function _initTariffPeriodForm() {
  const box = document.getElementById('tariffPeriodForm');
  if (!box) return;
  if (!box.dataset.ready) {
    box.dataset.ready = '1';
    box.innerHTML = '<label class="tf-muted">Taryfa: <select id="tpTariff" onchange="_loadTariffPeriodForm()">'
      + _TP_TARIFFS.map(t => '<option value="' + t + '">' + t + '</option>').join('')
      + '</select></label><div id="tpFields" class="tf-gap"></div>'
      + '<div id="tpPreview" class="tbl-wrap tf-gap"></div><div id="tpMsg" class="tf-muted tf-gap"></div>';
    document.getElementById('tpTariff').value = 'G12w';
    _loadTariffPeriodForm();
  }
}

async function _loadTariffPeriodForm() {
  const fields = document.getElementById('tpFields');
  const tariff = document.getElementById('tpTariff').value;
  document.getElementById('tpPreview').innerHTML = '';
  document.getElementById('tpMsg').textContent = '';
  fields.innerHTML = '<span class="tf-muted">Ładowanie…</span>';
  try {
    const r = await fetch('api/tariff_period/form?tariff=' + encodeURIComponent(tariff));
    const d = await r.json();
    if (!d.ok) throw new Error(d.error || ('HTTP ' + r.status));
    _tpFormTariff = d.tariff;
    const v = d.values || {};
    let h = '<label class="tf-muted">Od: <input type="month" id="tpFrom" value="' + _esc((d.from_default || '').slice(0, 7))
      + '"></label> <label class="tf-muted">Uwagi: <input type="text" id="tpNote" maxlength="120" style="width:220px"></label>';
    [['energy_net', 'Energia czynna (zł/kWh netto)'], ['dist_var_net', 'Dystrybucja zmienna (zł/kWh netto)']].forEach(([key, title]) => {
      h += '<div class="tf-gap"><strong style="font-size:12px">' + _esc(title) + '</strong>';
      ((d.zones || {})[key] || []).forEach(z => {
        const val = ((v[key] || {})[d.tariff] || {})[z];
        h += _tpNum('tp_' + key + '_' + z, z, val, 'data-key="' + _esc(key) + '" data-zone="' + _esc(z) + '"');
      });
      h += '</div>';
    });
    h += '<div class="tf-gap"><strong style="font-size:12px">Opłaty zmienne</strong>';
    _TP_SCALARS.forEach(([k, l]) => { h += _tpNum('tp_' + k, l, v[k], 'data-scalar="' + k + '"'); });
    h += '</div><div class="tf-gap"><strong style="font-size:12px">Opłaty stałe</strong>';
    _TP_FIXED.forEach(([k, l]) => { h += _tpNum('tp_fixed_' + k, l, (v.fixed_net || {})[k], 'data-fixed="' + k + '"'); });
    h += '</div><div class="tf-gap"><button type="button" class="btn" onclick="previewTariffPeriod()">Podgląd</button> '
      + '<button type="button" class="btn" onclick="saveTariffPeriod()">Zapisz</button></div>';
    fields.innerHTML = h;
  } catch (e) {
    fields.innerHTML = '<span class="tf-muted">Błąd ładowania formularza: ' + _esc(e.message) + '</span>';
  }
}

function _collectTariffPeriod() {
  const fromVal = (document.getElementById('tpFrom') || {}).value || '';
  if (!/^\d{4}-\d{2}$/.test(fromVal)) throw new Error('Podaj miesiąc obowiązywania (Od).');
  const patch = {energy_net: {}, dist_var_net: {}, fixed_net: {}};
  patch.energy_net[_tpFormTariff] = {};
  patch.dist_var_net[_tpFormTariff] = {};
  document.querySelectorAll('#tpFields input[type=number]').forEach(el => {
    if (el.value === '' || el.value === el.dataset.orig) return;
    const n = parseFloat(el.value);
    if (!isFinite(n) || n < 0) throw new Error('Stawka musi być liczbą >= 0.');
    if (el.dataset.key) patch[el.dataset.key][_tpFormTariff][el.dataset.zone] = n;
    else if (el.dataset.scalar) patch[el.dataset.scalar] = n;
    else if (el.dataset.fixed) patch.fixed_net[el.dataset.fixed] = n;
  });
  ['energy_net', 'dist_var_net'].forEach(k => {
    if (!Object.keys(patch[k][_tpFormTariff]).length) delete patch[k][_tpFormTariff];
    if (!Object.keys(patch[k]).length) delete patch[k];
  });
  if (!Object.keys(patch.fixed_net).length) delete patch.fixed_net;
  if (!Object.keys(patch).length) throw new Error('Nic nie zmieniono.');
  return {from: fromVal + '-01', tariff: _tpFormTariff, note: (document.getElementById('tpNote').value || '').trim(), patch};
}

async function previewTariffPeriod() {
  const msg = document.getElementById('tpMsg'), out = document.getElementById('tpPreview');
  msg.style.color = ''; msg.textContent = '';
  try {
    const body = _collectTariffPeriod();
    const r = await fetch('api/tariff_period/preview', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body) });
    const d = await r.json();
    if (!d.ok) throw new Error(d.error || ('HTTP ' + r.status));
    out.innerHTML = '<table><thead><tr><th>Godzina</th><th>Strefa</th><th>Poziom</th><th>zł/kWh brutto</th></tr></thead><tbody>'
      + (d.samples || []).map(s => '<tr><td>' + _esc(s.label) + '</td><td>' + _esc(s.zone) + '</td><td>' + _esc(s.level)
          + '</td><td>' + _esc(Number(s.gross_per_kwh).toFixed(4)) + '</td></tr>').join('')
      + '</tbody></table>';
  } catch (e) {
    out.innerHTML = '';
    msg.style.color = '#dc3545';
    msg.textContent = '⚠ ' + e.message;
  }
}

async function saveTariffPeriod() {
  const msg = document.getElementById('tpMsg');
  msg.style.color = ''; msg.textContent = 'Zapisywanie...';
  try {
    const body = _collectTariffPeriod();
    delete body.tariff;
    const r = await fetch('api/tariff_period', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body) });
    const d = await r.json();
    if (!d.ok) throw new Error(d.error || ('HTTP ' + r.status));
    await loadTaryfaTab();
    const m2 = document.getElementById('tpMsg');
    if (m2) { m2.style.color = '#28a745'; m2.textContent = '✓ Zapisano nowy okres cennika.'; }
  } catch (e) {
    msg.style.color = '#dc3545';
    msg.textContent = '⚠ Błąd: ' + e.message;
  }
}

/* -- Taryfa: stawki G12w, skład ceny, cennik (z /api/tariff_catalog) -- */
let _taryfaCatalog = null, _taryfaWeekChart = null;
let _tfNowTariff = null;  // taryfa bieżąca z /api/tariff_now
// Baza porównań: baseline z symulacji, potem taryfa bieżąca, na końcu G12w.
function _tfBase() {
  return (_tsim && _tsim.data && _tsim.data.baseline_tariff) || _tfNowTariff || 'G12w';
}
async function _loadTfNow() {
  try {
    const r = await fetch('api/tariff_now');
    if (!r.ok) return;
    const d = await r.json();
    if (d && d.tariff) _tfNowTariff = d.tariff;
  } catch (e) { /* cicho — baza spadnie na G12w */ }
}

function _tfZl(v, dp) {
  return v == null ? '—' : Number(v).toLocaleString('pl-PL', {minimumFractionDigits: dp ?? 4, maximumFractionDigits: dp ?? 4});
}

// Data lokalna YYYY-MM-DD (toISOString dałoby UTC i przesunięcie doby w nocy).
function _tfIso(dt) { return dt.toLocaleDateString('sv-SE'); }

function _tfPeriodForToday(periods) {
  const today = _tfIso(new Date());
  return periods.find(p => p.valid_from <= today && today <= p.valid_to) || periods[periods.length - 1] || null;
}

// Stawki brutto zł/kWh dla taryfy/strefy w okresie: energia, dystrybucja zm., opłaty zm. (netto × VAT).
function _tfRates(tariff, period, zone, vat) {
  const e = period.energy_net && period.energy_net[tariff] ? period.energy_net[tariff][zone] : null;
  const d = period.dist_var_net && period.dist_var_net[tariff] ? period.dist_var_net[tariff][zone] : null;
  const f = ['quality_net', 'oze_net', 'cogeneration_net', 'excise_net']
    .map(k => period[k]).reduce((a, v) => (a == null || v == null) ? null : a + Number(v), 0);
  if (e == null || d == null || f == null) return { energy: null, dist: null, fees: null, total: null };
  return { energy: e * vat, dist: d * vat, fees: f * vat, total: (e + d + f) * vat };
}

function _tfHours(h) {
  return (h || []).map(x => String(x[0]).padStart(2, '0') + '–' + String(x[1]).padStart(2, '0')).join(', ');
}

const _TF_G13S_BAND = { offpeak: 'poza szczytem', peak: 'szczyt', night: 'noc' };

// G13s: pełny klucz {season}_{daytype}_{band} → „lato, dzień roboczy — szczyt”; sam pasmo → „szczyt”.
function _tfG13sLabel(zone) {
  const p = String(zone).split('_');
  if (p.length === 1) return _TF_G13S_BAND[p[0]] || zone;
  if (p.length !== 3) return zone;
  return (p[0] === 'summer' ? 'lato' : 'zima') + ', ' + (p[1] === 'dayoff' ? 'dzień wolny' : 'dzień roboczy') +
    ' — ' + (_TF_G13S_BAND[p[2]] || p[2]);
}

function _tfZoneDesc(tariff, zone, z) {
  if (!z) return '';
  if (tariff === 'G11') return 'cała doba';
  if (tariff === 'G13') {
    const w = z.winter, su = z.summer;
    if (!w || !su) return '';
    const rng = a => a ? String(a[0]).padStart(2, '0') + '–' + String(a[1]).padStart(2, '0') : '';
    if (zone === 'morning_peak') return 'szczyt przedpołudniowy ' + rng(su.morning_peak);
    if (zone === 'evening_peak') return 'szczyt popołudniowy: lato ' + rng(su.evening_peak) + ', zima ' + rng(w.evening_peak);
    return 'pozostałe godziny; weekendy i święta';
  }
  if (tariff === 'G13s') {
    // klucz {season}_{daytype}_{band}: godziny pasma w danym sezonie (dzień roboczy/wolny ten sam)
    const p = String(zone).split('_');
    const a = p.length === 3 && z[p[0]] ? z[p[0]][p[2]] : null;
    return a ? _tfHours(a) : '';
  }
  const def = z[zone];
  if (!def || !def.hours) return '';
  return _tfHours(def.hours) + (def.weekends_holidays ? ' (dni robocze; weekendy i święta: cała doba)' : '');
}

async function _loadTaryfaCatalog() {
  const rates = document.getElementById('taryfaRates');
  try {
    const r = await fetch('api/tariff_catalog');
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const d = await r.json();
    if (!d.ok) throw new Error(d.error || 'błąd API');
    _taryfaCatalog = d;
    _renderTaryfaRates();
    _fillTaryfaCennik();
  } catch (e) {
    if (rates) rates.innerHTML = '<p class="tf-muted">Stawki niedostępne: ' + _esc(e.message) + '</p>';
  }
}

function _renderTaryfaRates() {
  const d = _taryfaCatalog;
  const wrap = document.getElementById('taryfaRates');
  const th = document.getElementById('taryfaTitle');
  if (th) th.textContent = 'Twoja taryfa ' + _tfBase();
  if (!d || !wrap) return;
  const vat = Number((d.meta || {}).vat) || 1.23;
  const p = _tfPeriodForToday(d.periods || []);
  if (!p) { wrap.innerHTML = '<p class="tf-muted">Brak okresu cennika.</p>'; return; }
  const zones = [['peak', 'Szczyt'], ['offpeak', 'Poza szczytem']];
  const rows = zones.map(([z, name]) => {
    const r = _tfRates(_tfBase(), p, z, vat);
    return '<tr><td class="l">' + name + '</td><td class="num">' + _tfZl(r.energy) + '</td><td class="num">' + _tfZl(r.dist) +
      '</td><td class="num">' + _tfZl(r.fees) + '</td><td class="num"><b>' + _tfZl(r.total) + '</b></td></tr>';
  }).join('');
  wrap.innerHTML = '<table><thead><tr><th>Strefa</th><th class="num">Energia</th><th class="num">Dystrybucja zm.</th>' +
    '<th class="num">Opłaty zm.</th><th class="num">Razem brutto</th></tr></thead><tbody>' + rows + '</tbody></table>' +
    '<div class="tf-muted tf-gap">Stawki brutto (zł/kWh, VAT ' + Math.round((vat - 1) * 100) + '%) wg okresu ' +
    _esc(p.valid_from) + '…' + _esc(p.valid_to) + (p.confirmed ? '' : ' (niepotwierdzone fakturą)') + '.</div>';

  const g = (d.zones || {})[_tfBase()];
  const hz = document.getElementById('taryfaZoneHours');
  if (hz) hz.innerHTML = g
    ? '<b>Godziny stref:</b> szczyt ' + _tfHours((g.peak || {}).hours) + ' w dni robocze; poza szczytem ' +
      _tfHours((g.offpeak || {}).hours) + ' oraz cała doba w weekendy i święta.'
    : '';

  // Skład ceny: słupek skumulowany (energia / dystrybucja / opłaty) dla każdej strefy
  const comp = document.getElementById('taryfaComposition');
  if (comp) {
    comp.innerHTML = zones.map(([z, name]) => {
      const r = _tfRates(_tfBase(), p, z, vat);
      if (r.total == null) return '';
      const pc = v => (v / r.total * 100).toFixed(1);
      return '<div class="tf-comp"><div class="tf-comp-lbl">' + name + ' — ' + _tfZl(r.total) + ' zł/kWh</div>' +
        '<div class="tf-bar" role="img" aria-label="Skład ceny ' + name + '">' +
        '<span class="tf-seg tf-seg-e" style="width:' + pc(r.energy) + '%" title="Energia ' + _tfZl(r.energy) + '"></span>' +
        '<span class="tf-seg tf-seg-d" style="width:' + pc(r.dist) + '%" title="Dystrybucja zm. ' + _tfZl(r.dist) + '"></span>' +
        '<span class="tf-seg tf-seg-f" style="width:' + pc(r.fees) + '%" title="Opłaty zm. ' + _tfZl(r.fees) + '"></span></div></div>';
    }).join('') + '<div class="tf-legend"><span><i class="tf-seg-e"></i>Energia</span><span><i class="tf-seg-d"></i>Dystrybucja zm.</span><span><i class="tf-seg-f"></i>Opłaty zm.</span></div>';
  }
}

function _fillTaryfaCennik() {
  const d = _taryfaCatalog, sel = document.getElementById('taryfaCennikPeriod');
  if (!d || !sel) return;
  const cur = _tfPeriodForToday(d.periods || []);
  const prev = sel.value;
  sel.innerHTML = (d.periods || []).map(p =>
    '<option value="' + _esc(p.valid_from) + '">' + _esc(p.valid_from) + ' … ' + _esc(p.valid_to) + '</option>').join('');
  sel.value = prev && [...sel.options].some(o => o.value === prev) ? prev : (cur ? cur.valid_from : '');
  _renderTaryfaCennik();
}

function _renderTaryfaCennik() {
  const d = _taryfaCatalog, sel = document.getElementById('taryfaCennikPeriod');
  const tbl = document.getElementById('taryfaCennikTbl'), note = document.getElementById('taryfaCennikNote');
  if (!d || !sel || !tbl) return;
  const p = (d.periods || []).find(x => x.valid_from === sel.value);
  if (!p) { tbl.innerHTML = ''; return; }
  const vat = Number((d.meta || {}).vat) || 1.23;
  const ZN = { all: 'cała doba', peak: 'szczyt', offpeak: 'poza szczytem', day: 'dzień', night: 'noc',
               morning_peak: 'szczyt przedpołudniowy', evening_peak: 'szczyt popołudniowy', other: 'pozostałe' };
  // G13s: 12 kluczy w stałej kolejności (sezon → pasmo → dzień); godziny pasma raz na parę dzień roboczy/wolny
  const G13S_KEYS = [];
  ['summer', 'winter'].forEach(s => ['offpeak', 'peak', 'night'].forEach(b =>
    ['workday', 'dayoff'].forEach(dt => G13S_KEYS.push(s + '_' + dt + '_' + b))));
  let rows = '';
  ['G11', 'G12', 'G12w', 'G13', 'G13s'].forEach(t => {
    const zs = t === 'G13s'
      ? G13S_KEYS.filter(k => k in ((p.energy_net || {}).G13s || {}))
      : Object.keys((p.energy_net || {})[t] || {});
    zs.forEach((z, i) => {
      const r = _tfRates(t, p, z, vat);
      const hours = t === 'G13s'
        ? (z.indexOf('_workday_') >= 0 ? '<td class="l" rowspan="2">' + _esc(_tfZoneDesc(t, z, (d.zones || {})[t])) + '</td>' : '')
        : '<td class="l">' + _esc(_tfZoneDesc(t, z, (d.zones || {})[t])) + '</td>';
      rows += '<tr>' + (i === 0 ? '<td rowspan="' + zs.length + '"><b>' + t + '</b></td>' : '') +
        '<td class="l">' + (t === 'G13s' ? _esc(_tfG13sLabel(z)) : (ZN[z] || _esc(z))) + '</td>' + hours +
        '<td class="num">' + _tfZl(r.energy) + '</td><td class="num">' + _tfZl(r.dist) + '</td><td class="num">' +
        _tfZl(r.fees) + '</td><td class="num"><b>' + _tfZl(r.total) + '</b></td></tr>';
    });
  });
  tbl.innerHTML = '<table><thead><tr><th>Taryfa</th><th class="l">Strefa</th><th class="l">Godziny</th><th class="num">Energia</th>' +
    '<th class="num">Dystr. zm.</th><th class="num">Opłaty zm.</th><th class="num">Razem brutto</th></tr></thead><tbody>' +
    rows + '</tbody></table>';
  if (note) note.textContent = 'Stawki brutto zł/kWh (VAT ' + Math.round((vat - 1) * 100) + '%)' +
    (p.confirmed ? '' : ' — okres niepotwierdzony fakturą') + '. Opłaty stałe pomijamy; źródło: katalog taryf Tauron.';
}

/* -- Pasek podsumowania sekcji „Taryfy i energia” -- */
let _tsumTimer = null;

function _toggleTaryfySummary(show) {
  const el = document.getElementById('taryfySummary');
  if (!el) return;
  el.style.display = show ? '' : 'none';
  if (show) {
    renderTaryfySummary();
    if (!_tsumTimer) _tsumTimer = setInterval(renderTaryfySummary, 5 * 60 * 1000);
  } else if (_tsumTimer) {
    clearInterval(_tsumTimer);
    _tsumTimer = null;
  }
}

async function _tsumJson(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error('HTTP ' + r.status);
  return r.json();
}

// Jedno zdanie rekomendacji z /api/tariff_sim — te same dane co #tsimReco (_tsim z modułu Symulacji).
function _tsumRecoText(sim) {
  const rec = sim && sim.recommendation;
  if (!rec || (!rec.A && !rec.B)) return 'Rekomendacja niedostępna (za mało danych).';
  const r = (rec.A && rec.A.switch) ? rec.A : ((rec.B && rec.B.switch) ? rec.B : null);
  if (r) return 'Warto rozważyć ' + r.best + ': oszczędność ok. ' + _tsimZl(r.saving_pln) + '/rok.';
  return 'Zostań przy ' + _tfBase() + '.';
}

async function renderTaryfySummary() {
  const el = document.getElementById('taryfySummary');
  if (!el || el.style.display === 'none') return;
  const [now, pay, sim] = await Promise.allSettled([
    _tsumJson('api/tariff_now'),
    _tsumJson('api/ebok/payment-status'),
    (_tsim && _tsim.ok) ? Promise.resolve(_tsim) : _tsumJson('api/tariff_sim'),
  ]);
  const tile = (lbl, val, sub, cls) => '<div class="tsum-tile' + (cls ? ' ' + cls : '') + '"><div class="tsum-lbl">' + lbl +
    '</div><div class="tsum-val">' + val + '</div>' + (sub ? '<div class="tsum-sub">' + sub + '</div>' : '') + '</div>';
  const ZN = { peak: 'szczyt', offpeak: 'poza szczytem' };

  // Teraz + cena
  const n = now.status === 'fulfilled' && now.value && now.value.ok ? now.value : null;
  let t1, t2;
  if (n) {
    const nc = n.next_change;
    const until = nc ? 'do ' + _esc(String(nc.at).slice(11, 13)) + ':00 → ' + _esc(ZN[nc.zone] || nc.zone) : '';
    t1 = tile('Teraz', _esc(ZN[n.zone] || n.zone), _esc(n.tariff) + (until ? ' · ' + until : ''));
    t2 = tile('Cena kWh teraz', n.gross_per_kwh != null ? Number(n.gross_per_kwh).toFixed(4) + ' zł' : '—', 'brutto');
  } else {
    t1 = tile('Teraz', '—', 'brak danych'); t2 = tile('Cena kWh teraz', '—', '');
  }

  // Ostatnia faktura + status płatności
  const inv = [..._lastInvoices].filter(i => i.month).sort((a, b) => b.month.localeCompare(a.month))[0] || null;
  let t3;
  if (inv) {
    const a = pay.status === 'fulfilled' && pay.value ? pay.value.active : null;
    const st = pay.status !== 'fulfilled' ? ''
      : a ? 'do zapłaty do ' + String(a.due_date).split('-').reverse().slice(0, 2).join('.')
          : 'opłacona / brak zaległości';
    t3 = tile('Ostatnia faktura', inv.amount_due != null ? Number(inv.amount_due).toFixed(2) + ' zł' : '—',
      _esc(inv.month) + (st ? ' · ' + st : ''), a ? 'tsum-warn' : '');
  } else {
    t3 = tile('Ostatnia faktura', '—', 'brak faktur');
  }

  // Rekomendacja
  const simOk = sim.status === 'fulfilled' && sim.value && sim.value.ok;
  const t4 = tile('Rekomendacja', '', '', 'tsum-reco').replace('<div class="tsum-val"></div>',
    '<div class="tsum-reco-txt">' + _esc(simOk ? _tsumRecoText(sim.value) : '—') + '</div>');
  el.innerHTML = t1 + t2 + t3 + t4;
}

/* Wykresy w zwiniętych <details> mają zerowy rozmiar — po otwarciu przelicz */
document.addEventListener('toggle', e => {
  const t = e.target;
  if (!t || !t.open) return;
  if (t.id === 'invDepositDet' && _depositChart) _depositChart.resize();
  if (t.id === 'depSimChartDet' && _depSimChart) _depSimChart.resize();
}, true);

/* -- Taryfa: wykres ceny brutto z 7 dni (krok schodkowy) -- */
async function _loadTaryfaWeek() {
  const note = document.getElementById('taryfaWeekNote');
  const cv = document.getElementById('taryfaWeekChart');
  if (!cv) return;
  try {
    const iso = _tfIso;
    const to = new Date(), from = new Date(Date.now() - 6 * 86400000);
    const base = _tfBase();
    const r = await fetch('api/tariff_hourly?from=' + iso(from) + '&to=' + iso(to) + '&tariffs=' + base);
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const d = await r.json();
    const rows = d.ok && d.hours && d.hours[base] ? d.hours[base] : null;
    if (!rows || !rows.length) throw new Error(d.error || 'brak danych godzinowych');
    const labels = rows.map(x => x.key);
    const data = rows.map(x => x.gross_per_kwh);
    if (_taryfaWeekChart) _taryfaWeekChart.destroy();
    _taryfaWeekChart = new Chart(cv, {
      type: 'line',
      data: { labels, datasets: [{ label: base + ' brutto', data, stepped: true, borderColor: '#2563eb',
        backgroundColor: 'rgba(37,99,235,.08)', fill: true, pointRadius: 0, borderWidth: 2 }] },
      options: { responsive: true, maintainAspectRatio: false, animation: false,
        plugins: { legend: { display: false },
          tooltip: { callbacks: {
            title: items => { const k = items[0].label; return k.slice(8, 10) + '.' + k.slice(5, 7) + ' ' + k.slice(11) + ':00'; },
            label: c => (c.parsed.y == null ? '—' : c.parsed.y.toFixed(4)) + ' zł/kWh' } } },
        scales: {
          x: { ticks: { autoSkip: false, maxRotation: 0, font: { size: 10 },
            callback: function (v) { const k = this.getLabelForValue(v); return k.endsWith('T00') ? k.slice(8, 10) + '.' + k.slice(5, 7) : ''; } } },
          y: { ticks: { callback: v => v.toFixed(2) + ' zł', font: { size: 10 } } } } },
    });
    if (note) note.textContent = '';
  } catch (e) {
    if (_taryfaWeekChart) { _taryfaWeekChart.destroy(); _taryfaWeekChart = null; }
    if (note) note.textContent = 'Wykres niedostępny: ' + e.message;
  }
}

function _renderTaryfaTimeline(tariffs, derived, status, readonly) {
  const el = document.getElementById('taryfaList');

  // Build lookup maps
  const manualMap = {};
  tariffs.forEach(t => { manualMap[t.effective_from] = t; });
  // derived is newest-first from API; index by effective_from
  const derivedMap = {};
  derived.forEach(c => { derivedMap[c.effective_from] = c; });
  // first derived entry (oldest) has changed=[] → base row
  const firstDerivedKey = derived.length ? derived[derived.length - 1].effective_from : null;

  // Union of all keys, sorted descending (newest first)
  const allKeys = [...new Set([...Object.keys(manualMap), ...Object.keys(derivedMap)])];
  allKeys.sort((a, b) => b.localeCompare(a));

  if (!allKeys.length) {
    el.innerHTML = '<p style="color:#888;font-size:13px">Brak danych — wgraj faktury lub dodaj wpis ręczny.</p>';
    return;
  }

  // Current month YYYY-MM for "future" detection
  const nowYM = new Date().toISOString().slice(0, 7);

  const rows = allKeys.map(key => {
    const manual = manualMap[key];
    const der    = derivedMap[key];
    const hasManual  = !!manual;
    const hasDerived = !!der;

    // Source chips
    const manualChip = '<span style="font-size:10px;background:#cfe2ff;color:#084298;border-radius:3px;padding:1px 6px">&#9998; ręczny</span>';
    let chips = '';
    if (hasManual && hasDerived) {
      chips = manualChip + ' <span style="font-size:10px;background:#e9ecef;color:#495057;border-radius:3px;padding:1px 6px">&#128203; potwierdzony fakturą</span>';
    } else if (hasManual) {
      const futureTag = key > nowYM
        ? ' <span style="font-size:10px;background:#fff3cd;color:#856404;border-radius:3px;padding:1px 5px">przyszły (czeka)</span>'
        : '';
      chips = manualChip + futureTag;
    } else {
      chips = '<span style="font-size:10px;background:#e9ecef;color:#495057;border-radius:3px;padding:1px 6px">&#128203; z faktury</span>';
    }

    // Active status chip
    let activeChip = '';
    if (key === status.current_effective_from) {
      activeChip = status.is_override_active
        ? ' <span style="font-size:10px;background:#fff3cd;color:#856404;border-radius:3px;padding:1px 6px">&#9889; override aktywny</span>'
        : ' <span style="font-size:10px;background:#d1e7dd;color:#0a3622;border-radius:3px;padding:1px 6px">&#9679; baseline aktywny</span>';
    }

    // Delta description
    let deltaHtml = '';
    if (hasDerived) {
      if (der.changed.length === 0) {
        deltaHtml = '<span style="font-size:11px;color:#888">punkt startowy (pierwsza faktura z danymi)</span>';
      } else {
        deltaHtml = der.changed.map(ch =>
          `<span style="font-size:11px;color:#555"><b>${_esc(ch.field)}</b>: ${ch.from}&#8594;<b>${ch.to}</b></span>`
        ).join(' &nbsp; ');
      }
    } else if (hasManual) {
      // Manual-only: show compact rates summary
      const ratesStr = Object.entries(manual.rates || {})
        .filter(([,v]) => v != null)
        .map(([k,v]) => `<span style="font-size:11px;color:#555">${_esc(k)}: <b>${v}</b></span>`)
        .join(' &nbsp; ');
      deltaHtml = ratesStr || '<span style="font-size:11px;color:#aaa">brak stawek</span>';
    }

    // Note (manual only)
    const noteHtml = hasManual && manual.note
      ? `<span style="font-size:11px;color:#666;font-style:italic">${_esc(manual.note)}</span>`
      : '';

    // Action buttons (manual entries only)
    const btns = (hasManual && !readonly)
      ? `<button class="btn" onclick="editTaryfaEntry(${_esc(JSON.stringify(manual))})"
           style="font-size:11px;padding:2px 10px;margin-left:auto">Edytuj</button>
         <button class="btn" onclick="deleteTaryfaEntry('${_esc(key)}')"
           style="font-size:11px;padding:2px 10px;background:#dc3545">Usuń</button>`
      : '';

    const bg   = hasManual ? '#fafafa' : '#f4f6fb';
    const border = hasManual ? '#ddd' : '#dde';

    return `<div style="border:1px solid ${border};border-radius:6px;padding:9px 13px;margin-bottom:7px;background:${bg}">
      <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:4px">
        <span style="font-weight:700;font-size:13px;min-width:56px">${_esc(key)}</span>
        ${chips}${activeChip}
        ${noteHtml}
        ${btns}
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:5px">${deltaHtml}</div>
    </div>`;
  }).join('');
  el.innerHTML = rows;
}

function _renderTaryfaBadge(d) {
  const el = document.getElementById('taryfaBadge');
  if (d.is_override_active) {
    el.style.background = '#fff3cd'; el.style.borderLeftColor = '#f0ad4e';
    el.innerHTML = '&#9889; <strong>Override AKTYWNY</strong> — ' + _esc(d.active_reason);
  } else if (d.current_effective_from) {
    el.style.background = '#e8f4fd'; el.style.borderLeftColor = '#2196F3';
    el.innerHTML = '&#128209; <strong>Baseline</strong> — ' + _esc(d.active_reason);
  } else {
    el.style.background = '#f8f9fa'; el.style.borderLeftColor = '#6c757d';
    el.innerHTML = '&#128204; <strong>Brak wpisów</strong> — ' + _esc(d.active_reason);
  }
}

function _esc(s) {
  if (typeof s !== 'string') return String(s ?? '');
  return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}

function editTaryfaEntry(t) {
  document.getElementById('tfEffectiveFrom').value = t.effective_from || '';
  document.getElementById('tfNote').value = t.note || '';
  _RATE_FIELD_IDS.forEach(k => {
    const el = document.getElementById('tf_' + k);
    if (el) el.value = (t.rates && t.rates[k] != null) ? t.rates[k] : '';
  });
  document.getElementById('taryfaFormTitle').textContent = 'Edytuj wpis: ' + (t.effective_from || '');
  showTab('settings');
  document.getElementById('taryfaForm').scrollIntoView({behavior:'smooth'});
}

function clearTaryfaForm() {
  document.getElementById('tfEffectiveFrom').value = '';
  document.getElementById('tfNote').value = '';
  _RATE_FIELD_IDS.forEach(k => {
    const el = document.getElementById('tf_' + k);
    if (el) el.value = '';
  });
  document.getElementById('taryfaFormTitle').textContent = 'Dodaj / edytuj wpis';
  document.getElementById('taryfaMsg').textContent = '';
}

document.getElementById('taryfaForm').addEventListener('submit', async function(e) {
  e.preventDefault();
  const ef = document.getElementById('tfEffectiveFrom').value.trim();
  if (!ef) { document.getElementById('taryfaMsg').textContent = '⚠ Podaj datę obowiązywania.'; return; }
  const rates = {};
  _RATE_FIELD_IDS.forEach(k => {
    const el = document.getElementById('tf_' + k);
    if (el && el.value !== '') rates[k] = parseFloat(el.value);
  });
  const payload = { effective_from: ef, note: document.getElementById('tfNote').value.trim(), rates };
  const msg = document.getElementById('taryfaMsg');
  msg.textContent = 'Zapisywanie...';
  try {
    const r = await fetch('api/tariff_config', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(payload) });
    const d = await r.json();
    if (!d.ok) { msg.textContent = '⚠ Błąd: ' + (d.error || r.status); return; }
    msg.style.color = '#28a745';
    msg.textContent = '✓ Zapisano. Publikacja MQTT przy najbliższym pollu (≤30 min).';
    clearTaryfaForm();
    await loadTaryfaTab();
  } catch(ex) {
    msg.style.color = '#dc3545';
    msg.textContent = '⚠ Błąd: ' + ex.message;
  }
});

async function deleteTaryfaEntry(ef) {
  if (!confirm('Usunąć wpis ' + ef + '?')) return;
  try {
    const r = await fetch('api/tariff_config/delete', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({effective_from: ef}) });
    const d = await r.json();
    if (!d.ok) { alert('Błąd: ' + (d.error || r.status)); return; }
    await loadTaryfaTab();
  } catch(ex) { alert('Błąd: ' + ex.message); }
}

/* ===================================================================== */

loadData();
setInterval(loadData, 60000);



/* ===================================================================== */
/* -- Symulacja taryf (tsim) -------------------------------------------- */

let _tsim = null;              // ostatnia odpowiedź /api/tariff_sim
let _tsimVariant = 'A';
let _tsimChart = null;
let _tsimPriceChart = null, _tsimZoneCostChart = null, _tsimDiffChart = null;
const _TSIM_COLORS = { G11: '#718096', G12: '#a0aec0', G12w: '#2563eb', G13: '#7c3aed', G13s: '#0891b2',
                       dyn_a: '#16a34a', dyn_b: '#b45309' };
const _TSIM_BRACKETS = { lt500: 'do 500 kWh/rok', '500_1200': '500–1200 kWh/rok',
                         '1200_2800': '1200–2800 kWh/rok', gt2800: 'powyżej 2800 kWh/rok' };

function _tsimZl(v) {
  return Math.round(v).toLocaleString('pl-PL') + ' zł';
}

function _tsimSigned(v) {
  const r = Math.round(v);
  return (r > 0 ? '+' : r < 0 ? '−' : '') + Math.abs(r).toLocaleString('pl-PL') + ' zł';
}

async function loadTsimTab() {
  const waiting = document.getElementById('tsimWaiting');
  try {
    const r = await fetch('api/tariff_sim');
    if (!r.ok) throw new Error('HTTP ' + r.status);
    const d = await r.json();
    if (!d.ok) throw new Error(d.error || 'błąd API');
    _tsim = d;
    if (!d.data) {
      waiting.style.display = '';
      waiting.textContent = 'Symulacja taryf jeszcze się nie policzyła — pierwszy przebieg po starcie add-onu trwa do ok. minuty. Odśwież za chwilę.';
      document.getElementById('tsimContent').style.display = 'none';
      return;
    }
    waiting.style.display = 'none';
    document.getElementById('tsimContent').style.display = '';
    _renderTsim();
    if (_parseHash().panel === 'tsim') { _tsimInitCtl(); _tsimSyncHash(); _tsimLoadHourly(); }
  } catch (e) {
    waiting.style.display = '';
    waiting.textContent = 'Błąd ładowania symulacji taryf: ' + e.message;
  }
}

/* -- Symulacja: pasek sterowania + wykresy godzinowe (E4) --------------- */
const _TSIM_ALL = ['G11', 'G12', 'G12w', 'G13', 'G13s', 'dyn_a', 'dyn_b'];
const _TSIM_PERIODS = [['today', 'Dziś'], ['yesterday', 'Wczoraj'], ['7d', '7 dni'], ['14d', '14 dni'],
                       ['month', 'Ten miesiąc'], ['12m', '12 mies.'], ['tomorrow', 'Jutro'], ['custom', 'Własny']];
let _tsimCtl = { t: [_tfBase()], p: '7d', pair: [], from: '', to: '' };
let _tsimCtlReady = false, _tsimReqId = 0, _tsimDebounce = null;
let _tsimHourly = null, _tsimHourlyErr = '', _tsimHourlyInfo = [], _tsimHourlyTariffs = [];

function _tsimIso(d) {
  return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
}
function _tsimAddDays(d, n) { const x = new Date(d.getFullYear(), d.getMonth(), d.getDate() + n); return x; }
function _tsimValidDate(s) { return /^\d{4}-\d{2}-\d{2}$/.test(s || '') && !isNaN(Date.parse(s)); }

function _tsimRange() {
  const now = new Date(), c = _tsimCtl;
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  let a = today, b = today;
  switch (c.p) {
    case 'yesterday': a = b = _tsimAddDays(today, -1); break;
    case '7d': a = _tsimAddDays(today, -6); break;
    case '14d': a = _tsimAddDays(today, -13); break;
    case 'month': a = new Date(today.getFullYear(), today.getMonth(), 1); break;
    case '12m': a = _tsimAddDays(today, -364); break;
    case 'tomorrow': a = b = _tsimAddDays(today, 1); break;
    case 'custom': return { from: c.from, to: c.to };
  }
  return { from: _tsimIso(a), to: _tsimIso(b) };
}

function _tsimAvailTariffs() {
  const l = ((_tsim && _tsim.data && _tsim.data.tariffs) || []).filter(t => _TSIM_ALL.includes(t));
  return l.length ? l : _TSIM_ALL.slice();
}

function _tsimNormalizeCtl() {
  const c = _tsimCtl, av = _tsimAvailTariffs();
  c.t = c.t.filter(t => av.includes(t));
  if (!c.t.length) c.t = [av.includes(_tfBase()) ? _tfBase() : av[0]];
  if (c.pair.length !== 2 || !c.pair.every(t => c.t.includes(t)) || c.pair[0] === c.pair[1]) {
    c.pair = c.t.length >= 2 ? [c.t[0], c.t[1]] : [];
  }
}

// Odczyt z hasha; nieznane/błędne wartości → domyślne.
function _tsimParseCtl() {
  const av = _tsimAvailTariffs();
  const def = { t: (av.includes('dyn_a') ? [_tfBase(), 'dyn_a'] : [av.includes(_tfBase()) ? _tfBase() : av[0]]), p: '7d', pair: [], from: '', to: '' };
  let q;
  try { q = new URLSearchParams(_parseHash().query); } catch (e) { q = new URLSearchParams(''); }
  const t = (q.get('t') || '').split(',').filter((x, i, a) => av.includes(x) && a.indexOf(x) === i);
  const c = { ...def, t: t.length ? t : def.t };
  const p = q.get('p');
  if (_TSIM_PERIODS.some(x => x[0] === p)) c.p = p;
  const pair = (q.get('pair') || '').split(',');
  if (pair.length === 2) c.pair = pair;
  if (c.p === 'custom') {
    if (_tsimValidDate(q.get('from')) && _tsimValidDate(q.get('to'))) { c.from = q.get('from'); c.to = q.get('to'); }
    else c.p = '7d';
  }
  if (q.get('v') === 'B' && _tsimHasB()) _tsimVariant = 'B';
  if (q.get('v') === 'C' && _tsimHasC()) _tsimVariant = 'C';
  return c;
}

function _tsimSyncHash() {
  if (!_tsimCtlReady || _parseHash().panel !== 'tsim') return;
  const c = _tsimCtl;
  const q = new URLSearchParams();
  q.set('t', c.t.join(','));
  q.set('p', c.p);
  q.set('v', _tsimVariant);
  if (c.pair.length === 2) q.set('pair', c.pair.join(','));
  if (c.p === 'custom') { q.set('from', c.from); q.set('to', c.to); }
  const hash = '#taryfy/symulacja?' + q.toString().replace(/%2C/g, ',');
  if (location.hash !== hash) history.replaceState(null, '', hash);
  _appliedHash = hash;
}

function tsimToggleCtl() {
  const b = document.getElementById('tsimCtlToggle');
  const open = b.getAttribute('aria-expanded') !== 'true';
  b.setAttribute('aria-expanded', String(open));
  document.getElementById('tsimCtlPanel').classList.toggle('open', open);
}

function _tsimInitCtl() {
  if (_tsimCtlReady) return;
  _tsimCtl = _tsimParseCtl();
  if (_tsimCtl.p === 'custom') {
    document.getElementById('tsimFrom').value = _tsimCtl.from;
    document.getElementById('tsimTo').value = _tsimCtl.to;
  }
  _tsimNormalizeCtl();
  _tsimCtlReady = true;
  _renderTsimVariant();
  const box = document.getElementById('tsimTariffs');
  box.innerHTML = _tsimAvailTariffs().map(t =>
    '<label class="tsim-chk" style="--tc:' + (_TSIM_COLORS[t] || '#444') + '"' +
    (t === 'G13s' ? ' title="G13s (oferta „Tanie godziny”, cennik niepotwierdzony)"' : '') +
    '><input type="checkbox" value="' + _esc(t) +
    '" onchange="tsimCtlChanged(\'t\')"><i></i>' + _esc(t) + '</label>').join('');
  document.getElementById('tsimPeriod').innerHTML = _TSIM_PERIODS.map(x =>
    '<button type="button" data-p="' + x[0] + '" aria-pressed="false" onclick="tsimSetPeriod(\'' + x[0] + '\')">' + x[1] + '</button>').join('');
  _tsimApplyCtlUI();
}

function _tsimApplyCtlUI() {
  const c = _tsimCtl;
  document.querySelectorAll('#tsimTariffs input').forEach(i => { i.checked = c.t.includes(i.value); });
  document.querySelectorAll('#tsimPeriod button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.p === c.p)));
  document.getElementById('tsimCustom').style.display = c.p === 'custom' ? '' : 'none';
  const opts = c.t.map(t => '<option value="' + _esc(t) + '">' + _esc(t) + '</option>').join('');
  ['tsimPair1', 'tsimPair2'].forEach((id, i) => {
    const sel = document.getElementById(id);
    sel.innerHTML = opts;
    sel.value = c.pair[i] || '';
    sel.disabled = c.t.length < 2;
  });
  document.getElementById('tsimBtnB').disabled = c.p === 'tomorrow';
  document.getElementById('tsimBtnC').disabled = c.p === 'tomorrow';
}

function tsimSetPeriod(p) {
  _tsimCtl.p = p;
  if (p === 'custom') {
    if (!_tsimValidDate(_tsimCtl.from) || !_tsimValidDate(_tsimCtl.to)) {
      const today = new Date(); _tsimCtl.to = _tsimIso(today); _tsimCtl.from = _tsimIso(_tsimAddDays(today, -6));
    }
    document.getElementById('tsimFrom').value = _tsimCtl.from;
    document.getElementById('tsimTo').value = _tsimCtl.to;
  }
  tsimCtlChanged('p');
}

function tsimCtlChanged(what) {
  const c = _tsimCtl;
  if (what === 't') {
    const chk = Array.from(document.querySelectorAll('#tsimTariffs input')).filter(i => i.checked).map(i => i.value);
    c.t = chk.length ? chk : c.t;           // ostatniej nie da się odznaczyć
    c.pair = [];
  } else if (what === 'pair') {
    c.pair = [document.getElementById('tsimPair1').value, document.getElementById('tsimPair2').value];
  } else if (c.p === 'custom') {
    const f = document.getElementById('tsimFrom').value, t = document.getElementById('tsimTo').value;
    if (_tsimValidDate(f)) c.from = f;
    if (_tsimValidDate(t)) c.to = t;
  }
  _tsimNormalizeCtl();
  _tsimApplyCtlUI();
  _tsimSyncHash();
  clearTimeout(_tsimDebounce);
  _tsimDebounce = setTimeout(_tsimLoadHourly, 150);
}

function _tsimUpdateMsg() {
  const parts = [];
  if (_tsimHourlyErr) parts.push(_tsimHourlyErr);
  else parts.push(..._tsimHourlyInfo);
  if (_tsimVariant === 'B' || _tsimVariant === 'C') parts.push('Wykresy godzinowe liczą wariant A (B i C liczone są miesięcznie, bez godzin).');
  if (_tsimCtl.p === 'tomorrow') parts.push('Warianty B i C są niedostępne dla okresu „Jutro”.');
  document.getElementById('tsimHourlyMsg').textContent = parts.join(' ');
}

function _tsimClearHourlyCharts() {
  if (_tsimPriceChart) { _tsimPriceChart.destroy(); _tsimPriceChart = null; }
  if (_tsimZoneCostChart) { _tsimZoneCostChart.destroy(); _tsimZoneCostChart = null; }
  if (_tsimDiffChart) { _tsimDiffChart.destroy(); _tsimDiffChart = null; }
  document.getElementById('tsimZoneMap').innerHTML = '';
  document.getElementById('tsimZoneLegend').innerHTML = '';
}

async function _tsimLoadHourly() {
  if (!_tsimCtlReady) return;
  const id = ++_tsimReqId;
  const rg = _tsimRange();
  const c = _tsimCtl;
  const order = c.pair.length === 2 ? c.pair.concat(c.t.filter(t => !c.pair.includes(t))) : c.t.slice();
  _tsimHourlyInfo = [];
  try {
    if (!_tsimValidDate(rg.from) || !_tsimValidDate(rg.to)) throw new Error('niepoprawny zakres dat');
    const r = await fetch('api/tariff_hourly?from=' + rg.from + '&to=' + rg.to + '&tariffs=' + encodeURIComponent(order.join(',')));
    let d = null;
    try { d = await r.json(); } catch (e) { /* brak JSON */ }
    if (id !== _tsimReqId) return;           // stara odpowiedź
    if (!r.ok || !d || !d.ok) throw new Error((d && d.error) || ('HTTP ' + r.status));
    _tsimHourly = d; _tsimHourlyTariffs = order; _tsimHourlyErr = '';
  } catch (e) {
    if (id !== _tsimReqId) return;
    _tsimHourly = null; _tsimHourlyErr = 'Błąd wykresów godzinowych: ' + e.message;
    _tsimClearHourlyCharts();
    ['tsimPriceMsg', 'tsimZoneCostMsg', 'tsimDiffMsg'].forEach(m => { document.getElementById(m).textContent = ''; });
    _tsimUpdateMsg();
    return;
  }
  _tsimRenderHourly();
}

function _tsimRenderHourly() {
  const d = _tsimHourly;
  _tsimClearHourlyCharts();
  const tomorrow = _tsimCtl.p === 'tomorrow';
  if (tomorrow && d.tomorrow) {
    if (d.tomorrow.reason) _tsimHourlyInfo.push(d.tomorrow.reason);
    else if (d.tomorrow.rdn_available === false) _tsimHourlyInfo.push('Brak cen RDN na jutro.');
    if (d.tomorrow.eurpln_fallback) _tsimHourlyInfo.push('Kurs EUR/PLN z ostatniego znanego dnia.');
  }
  _tsimUpdateMsg();
  _tsimRenderZoneMap();
  _tsimRenderPrice();
  _tsimRenderZoneCost();
  _tsimRenderDiff();
}

function _tsimSetBox(boxId, msgId, canvasId, show, msg) {
  const box = document.getElementById(boxId), m = document.getElementById(msgId), cv = document.getElementById(canvasId);
  cv.style.display = show ? '' : 'none';
  m.textContent = msg || '';
  m.classList.toggle('empty', !show);
  box.style.display = (!show && !msg) ? 'none' : '';
}

function _tsimNum(v, dg) { return v == null ? '–' : v.toFixed(dg).replace('.', ','); }

// Skala koloru ceny: niska = zielony, wysoka = czerwony (wspólna dla wszystkich taryf).
function _tsimScaleColor(v, lo, hi) {
  if (v == null) return '#cbd5e0';
  const x = hi > lo ? (v - lo) / (hi - lo) : 0.5;
  const hue = 130 - 130 * Math.min(1, Math.max(0, x));
  return 'hsl(' + hue.toFixed(0) + ',65%,52%)';
}
const _TSIM_ZONE_MARK = ['#1a202c', '#ffffff', '#2563eb', '#7c3aed', '#b45309', '#0e7490'];

// Znacznik strefy na mapie: G13s koloruje się wg pasma (offpeak|peak|night), nie wg 12 kluczy.
function _tsimMarkKey(t, zn) {
  return t === 'G13s' ? 'G13s:' + String(zn).split('_').pop() : zn;
}

function _tsimMarkLbl(mk) {
  return mk.indexOf('G13s:') === 0 ? 'G13s · ' + _tfG13sLabel(mk.slice(5)) : mk;
}

function _tsimRenderZoneMap() {
  const host = document.getElementById('tsimZoneMap');
  const legend = document.getElementById('tsimZoneLegend');
  host.innerHTML = ''; legend.innerHTML = '';
  const d = _tsimHourly;
  if (!d) return;
  const mobile = window.matchMedia('(max-width: 640px)').matches;
  const names = _tsimHourlyTariffs.filter(t => d.zone_map[t]);
  const sel = document.getElementById('tsimMapTariff');
  if (sel.options.length !== names.length || names.some((t, i) => sel.options[i].value !== t)) {
    const prev = sel.value;
    sel.innerHTML = names.map(t => '<option value="' + _esc(t) + '">' + _esc(t) + '</option>').join('');
    sel.value = names.includes(prev) ? prev : names[0];
  }
  document.getElementById('tsimMapTariffLbl').style.display = mobile ? '' : 'none';
  const shown = mobile ? names.filter(t => t === sel.value) : names;
  let lo = Infinity, hi = -Infinity;
  names.forEach(t => {
    const z = d.zone_map[t];
    z.days.forEach(day => z.cells[day].forEach(c => {
      if (c && c.gross_per_kwh != null) { lo = Math.min(lo, c.gross_per_kwh); hi = Math.max(hi, c.gross_per_kwh); }
    }));
  });
  const zoneIdx = {};
  const CW = 16, LM = 54, TM = 14;
  shown.forEach(t => {
    const z = d.zone_map[t];
    const block = document.createElement('div');
    block.className = 'tsim-map-block';
    const h = document.createElement('div');
    h.className = 'tsim-map-h';
    h.style.color = _TSIM_COLORS[t] || '#444';
    if (!z.days.length) {
      h.textContent = t + ' – niedostępna w tym zakresie (brak cennika lub cen dla tych dni)';
      h.classList.add('tsim-na');
      block.appendChild(h); host.appendChild(block);
      return;
    }
    h.textContent = t;
    const days = z.days, RH = days.length > 62 ? 3 : (days.length > 31 ? 6 : 14);
    const cv = document.createElement('canvas');
    cv.width = LM + 24 * CW; cv.height = TM + days.length * RH;
    cv.className = 'tsim-map-cv';
    cv.setAttribute('role', 'img');
    cv.setAttribute('aria-label', 'Mapa stref i cen ' + t);
    const g = cv.getContext('2d');
    g.font = '10px system-ui, sans-serif'; g.fillStyle = '#718096'; g.textBaseline = 'middle';
    for (let hr = 0; hr < 24; hr += 3) g.fillText(String(hr), LM + hr * CW + 2, 7);
    days.forEach((day, r) => {
      const y = TM + r * RH;
      if (RH >= 10 || day.slice(8) === '01') {
        g.fillStyle = '#718096'; g.fillText(RH >= 10 ? day.slice(5) : day.slice(2, 7), 2, y + Math.min(RH, 10) / 2);
      }
      z.cells[day].forEach((c, hr) => {
        g.fillStyle = _tsimScaleColor(c ? c.gross_per_kwh : null, lo, hi);
        g.fillRect(LM + hr * CW, y, CW - 1, Math.max(RH - 1, 2));
        if (c && c.zone) {
          const mk = _tsimMarkKey(t, c.zone);
          if (!(mk in zoneIdx)) zoneIdx[mk] = Object.keys(zoneIdx).length;
          g.fillStyle = _TSIM_ZONE_MARK[zoneIdx[mk] % _TSIM_ZONE_MARK.length];
          g.fillRect(LM + hr * CW, y, 3, Math.max(RH - 1, 2));
        }
      });
    });
    cv.addEventListener('mousemove', ev => {
      const rect = cv.getBoundingClientRect(), k = cv.width / rect.width;
      const x = (ev.clientX - rect.left) * k - LM, y = (ev.clientY - rect.top) * k - TM;
      const hr = Math.floor(x / CW), r = Math.floor(y / RH);
      const c = hr >= 0 && hr < 24 && r >= 0 && r < days.length ? z.cells[days[r]][hr] : null;
      cv.title = c ? (t + ' · ' + days[r] + ' ' + String(hr).padStart(2, '0') + ':00 · ' + (c.zone || '–') + ' · ' +
        (c.gross_per_kwh == null ? 'brak ceny' : _tsimNum(c.gross_per_kwh, 4) + ' zł/kWh')) : '';
    });
    block.appendChild(h); block.appendChild(cv); host.appendChild(block);
  });
  if (isFinite(lo)) {
    const zl = Object.keys(zoneIdx).map(zn => '<span class="tsim-zl"><i style="background:' +
      _TSIM_ZONE_MARK[zoneIdx[zn] % _TSIM_ZONE_MARK.length] + '"></i>' + _esc(_tsimMarkLbl(zn)) + '</span>').join('');
    legend.innerHTML = '<span>' + _tsimNum(lo, 2) + ' zł/kWh</span><span class="tsim-scale"></span><span>' +
      _tsimNum(hi, 2) + ' zł/kWh</span><span class="tsim-zl-sep">znacznik strefy:</span>' + zl;
  } else {
    legend.textContent = 'Brak cen w wybranym zakresie.';
  }
}


function _tsimRenderPrice() {
  const d = _tsimHourly;
  const tomorrow = _tsimCtl.p === 'tomorrow';
  if (!d.hours) {
    _tsimSetBox('tsimPriceBox', 'tsimPriceMsg', 'tsimPriceChart', false, 'Wykres godzinowy dla zakresów do 31 dni.');
    return;
  }
  const names = _tsimHourlyTariffs.filter(t => (d.hours[t] || []).length);
  if (!names.length) {
    _tsimSetBox('tsimPriceBox', 'tsimPriceMsg', 'tsimPriceChart', false, 'Brak danych godzinowych dla wybranych taryf.');
    return;
  }
  _tsimSetBox('tsimPriceBox', 'tsimPriceMsg', 'tsimPriceChart', true, '');
  const first = d.hours[names[0]];
  const labels = first.map(r => r.key.slice(5, 10) + ' ' + r.key.slice(11) + ':00');
  const datasets = names.map(t => ({
    type: 'line', label: t, yAxisID: 'y', stepped: true, spanGaps: false, pointRadius: 0, borderWidth: t === _tfBase() ? 2.5 : 1.5,
    borderColor: _TSIM_COLORS[t] || '#444', backgroundColor: _TSIM_COLORS[t] || '#444',
    data: d.hours[t].map(r => r.gross_per_kwh), order: 1,
  }));
  if (!tomorrow) datasets.push({
    type: 'bar', label: 'Pobór (kWh)', yAxisID: 'y2', data: first.map(r => r.kwh),
    backgroundColor: 'rgba(113,128,150,.35)', borderWidth: 0, order: 2,
  });
  _tsimPriceChart = new Chart(document.getElementById('tsimPriceChart'), {
    data: { labels, datasets },
    options: {
      responsive: true, maintainAspectRatio: false, animation: false,
      interaction: { mode: 'index', intersect: false },
      plugins: { legend: { position: 'bottom' } },
      scales: {
        x: { ticks: { maxTicksLimit: 12, autoSkip: true } },
        y: { title: { display: true, text: 'zł/kWh brutto' } },
        y2: { position: 'right', display: !tomorrow, grid: { drawOnChartArea: false }, title: { display: true, text: 'kWh' } },
      },
    },
  });
}

function _tsimRenderZoneCost() {
  const d = _tsimHourly;
  if (_tsimCtl.p === 'tomorrow') {
    _tsimSetBox('tsimZoneCostBox', 'tsimZoneCostMsg', 'tsimZoneCost', false, 'Koszty dla jutra niedostępne (brak poboru).');
    return;
  }
  const names = _tsimHourlyTariffs.filter(t => d.cost_by_zone && d.cost_by_zone[t]);
  if (!names.length) {
    _tsimSetBox('tsimZoneCostBox', 'tsimZoneCostMsg', 'tsimZoneCost', false, 'Brak kosztów dla wybranych taryf w tym zakresie.');
    return;
  }
  const notes = [];
  names.forEach(t => {
    const m = d.cost_by_zone[t].missing_kwh;
    if (m > 0) notes.push(t + ': ' + _tsimNum(m, 1) + ' kWh bez ceny (pominięte).');
  });
  if (names.includes('dyn_a')) notes.push('dyn_a: koszt godzinowy bez miesięcznej podłogi średniej.');
  _tsimSetBox('tsimZoneCostBox', 'tsimZoneCostMsg', 'tsimZoneCost', true, notes.join(' '));
  const zones = [];
  names.forEach(t => Object.keys(d.cost_by_zone[t].zones).forEach(z => { if (!zones.includes(z)) zones.push(z); }));
  const PAL = ['#2563eb', '#16a34a', '#b45309', '#7c3aed', '#0e7490', '#dc2626'];
  const datasets = zones.map((z, i) => ({
    label: z, backgroundColor: PAL[i % PAL.length],
    data: names.map(t => { const e = d.cost_by_zone[t].zones[z]; return e ? e.cost_gross : 0; }),
    _kwh: names.map(t => { const e = d.cost_by_zone[t].zones[z]; return e ? e.kwh : 0; }),
  }));
  datasets.push({ label: 'Opłaty stałe', backgroundColor: '#a0aec0',
    data: names.map(t => d.cost_by_zone[t].fixed_gross), _kwh: names.map(() => null) });
  _tsimZoneCostChart = new Chart(document.getElementById('tsimZoneCost'), {
    type: 'bar',
    data: { labels: names, datasets },
    options: {
      responsive: true, maintainAspectRatio: false, animation: false,
      plugins: {
        legend: { position: 'bottom' },
        tooltip: { callbacks: {
          label: ctx => {
            const k = ctx.dataset._kwh[ctx.dataIndex];
            return ctx.dataset.label + ': ' + _tsimNum(ctx.parsed.y, 2) + ' zł' + (k == null ? '' : ' · ' + _tsimNum(k, 1) + ' kWh');
          },
          footer: items => 'Razem: ' + _tsimNum(d.cost_by_zone[names[items[0].dataIndex]].total_gross, 2) + ' zł',
        } },
      },
      scales: { x: { stacked: true }, y: { stacked: true, beginAtZero: true, title: { display: true, text: 'zł brutto' } } },
    },
  });
}

function _tsimRenderDiff() {
  const d = _tsimHourly, c = _tsimCtl;
  const title = document.getElementById('tsimDiffTitle');
  if (c.p === 'tomorrow') {
    title.textContent = 'Różnica narastająco';
    _tsimSetBox('tsimDiffBox', 'tsimDiffMsg', 'tsimDiffChart', false, 'Różnica kosztów dla jutra niedostępna (brak poboru).');
    return;
  }
  if (c.pair.length !== 2) {
    title.textContent = 'Różnica narastająco';
    _tsimSetBox('tsimDiffBox', 'tsimDiffMsg', 'tsimDiffChart', false, 'Zaznacz co najmniej 2 taryfy.');
    return;
  }
  const cd = d.cumulative_diff;
  const t1 = c.pair[0], t2 = c.pair[1];
  title.textContent = t1 + ' − ' + t2 + ' narastająco (zł brutto, bez opłat stałych)';
  if (!cd || !cd.days.length) {
    _tsimSetBox('tsimDiffBox', 'tsimDiffMsg', 'tsimDiffChart', false, 'Brak danych do porównania tej pary w wybranym zakresie.');
    return;
  }
  _tsimSetBox('tsimDiffBox', 'tsimDiffMsg', 'tsimDiffChart', true,
    cd.skipped_kwh > 0 ? 'Pominięto ' + _tsimNum(cd.skipped_kwh, 1) + ' kWh z godzin bez ceny.' : '');
  _tsimDiffChart = new Chart(document.getElementById('tsimDiffChart'), {
    type: 'line',
    data: { labels: cd.days, datasets: [{ label: t1 + ' − ' + t2, data: cd.diff_gross, borderColor: _TSIM_COLORS[t1] || '#444',
      backgroundColor: 'rgba(37,99,235,.08)', fill: true, pointRadius: cd.days.length > 40 ? 0 : 2, tension: 0.15 }] },
    options: {
      responsive: true, maintainAspectRatio: false, animation: false,
      plugins: { legend: { display: false } },
      scales: { y: { title: { display: true, text: 'zł brutto (>0: ' + t1 + ' droższa)' } }, x: { ticks: { maxTicksLimit: 12 } } },
    },
  });
}

function _tsimHasB() {
  const g = _tsim && _tsim.data && _tsim.data.last12 && _tsim.data.last12.gross_b;
  return !!g;
}

function _tsimHasC() {
  const g = _tsim && _tsim.data && _tsim.data.last12 && _tsim.data.last12.gross_c;
  return !!g;
}

function tsimSetVariant(v) {
  _tsimVariant = v;
  _renderTsimVariant();
  _tsimUpdateMsg();
  _tsimSyncHash();
}

function _renderTsim() {
  const hasB = _tsimHasB(), hasC = _tsimHasC();
  if (!hasB) _tsimVariant = 'A';
  if (_tsimVariant === 'C' && !hasC) _tsimVariant = 'B';
  document.getElementById('tsimVariantSwitch').style.display = hasB ? '' : 'none';
  document.getElementById('tsimBtnC').style.display = hasC ? '' : 'none';
  _renderTsimReco();
  _renderTsimPlan();
  _renderTsimNotes();
  _renderTsimBest();
  _renderTsimVariant();
  _renderTsimBreakMonths();
  renderTsimBreakdown();
  _renderTsimRecon();
  _fillTsimSettings();
}

function _renderTsimReco() {
  const base = _tfBase();
  const el = document.getElementById('tsimReco');
  const rec = _tsim.recommendation || {};
  const names = (_tsim.data.tariffs || []);
  const line = (key, r) => {
    if (!r) return null;
    const txt = r.best === base ? 'zostań przy ' + base
      : (r.switch ? r.best + ' ' + _tsimSigned(-r.saving_pln) + '/rok' : 'zostań przy ' + base + ' (' + r.best + ' tańsza tylko o ' + _tsimZl(r.saving_pln) + '/rok)');
    return '<div class="tsim-reco-line"><b>' + key + ':</b> ' + _esc(txt) +
      ' <span class="tsim-reco-why">' + _esc(r.reason || '') + '</span></div>';
  };
  const lines = [line('A', rec.A), _tsimHasB() ? line('B', rec.B) : null, _tsimHasC() ? line('C', rec.C) : null].filter(Boolean);
  const sw = (rec.A && rec.A.switch) || (rec.B && rec.B.switch) || (rec.C && rec.C.switch);
  let head;
  if (!lines.length) head = 'Brak pełnych 12 miesięcy danych dla ' + base + ' — rekomendacja niedostępna.';
  else if (sw) head = 'Zmiana taryfy może się opłacać.';
  else head = 'Zostań przy obecnej taryfie ' + base + '.';
  el.className = 'tsim-reco' + (sw ? ' tsim-reco-switch' : '');
  el.innerHTML = '<div class="tsim-reco-head">' + _esc(head) + '</div>' + lines.join('') +
    '<div class="tsim-reco-foot">Próg rekomendacji: ' + _tsimZl((_tsim.settings || {}).recommend_threshold_pln || 0) +
    '/rok, okres: ' + _esc(_tsim.data.last12.from) + '…' + _esc(_tsim.data.last12.to) + '. Taryfy: ' + _esc(names.join(', ')) + '.</div>' +
    (_tsim.data.catalog_ends ? '<div class="tsim-reco-foot">Cennik w katalogu kończy się na ' + _esc(_tsim.data.catalog_ends) +
      ' — nowsze miesiące nie są liczone, dopóki nie dodamy stawek.</div>' : '');
}

function _renderTsimVariant() {
  const hasB = _tsimHasB(), hasC = _tsimHasC();
  document.getElementById('tsimBtnA').setAttribute('aria-pressed', String(_tsimVariant === 'A'));
  document.getElementById('tsimBtnB').setAttribute('aria-pressed', String(_tsimVariant === 'B'));
  document.getElementById('tsimBtnB').disabled = _tsimCtl.p === 'tomorrow';
  document.getElementById('tsimBtnC').setAttribute('aria-pressed', String(_tsimVariant === 'C'));
  document.getElementById('tsimBtnC').disabled = _tsimCtl.p === 'tomorrow';
  let note = 'Wariant A: ten sam pobór z sieci wyceniony w każdej taryfie.';
  if (_tsimVariant === 'B' && hasB) note = _tsim.data.variant_b_note || 'Wariant B: z modułem magazynu.';
  else if (_tsimVariant === 'C' && hasC) note = _tsim.data.variant_c_note || 'Wariant C: magazyn z optymalizacją dobową (z pułapem).';
  document.getElementById('tsimVariantNote').textContent = note;
  _renderTsimTable();
  _renderTsimChart();
  renderTsimBreakdown();
}

function _tsimCell(ym, t) {
  const e = ((_tsim.data.months[ym] || {})[t]);
  if (!e || e.available === false || e.gross == null) {
    return { v: null, reason: e && e.reason ? e.reason : 'brak danych', unreliable: false };
  }
  let v = e.gross;
  if (_tsimVariant === 'B') {
    if (!e.b) return { v: null, reason: 'brak wyniku wariantu B', unreliable: false };
    v = e.b.gross;
  }
  if (_tsimVariant === 'C') {
    if (!e.c) return { v: null, reason: 'brak wyniku wariantu C', unreliable: false };
    v = e.c.gross;
  }
  return { v, reason: '', unreliable: e.reliable === false, cov: e.coverage_pct };
}

function _tsimMonthList() {
  const l12 = _tsim.data.last12;
  const out = [];
  let [y, m] = l12.from.split('-').map(Number);
  for (let i = 0; i < 12; i++) {
    out.push(String(y).padStart(4, '0') + '-' + String(m).padStart(2, '0'));
    m++; if (m > 12) { m = 1; y++; }
  }
  return out;
}

function _renderTsimTable() {
  const d = _tsim.data;
  const tariffs = d.tariffs || [];
  const yms = _tsimMonthList().concat([d.current_month.ym]);
  const g12 = {};
  let html = '<thead><tr><th>Miesiąc</th>' + tariffs.map(t => '<th>' + _esc(t) + '</th>').join('') + '</tr></thead><tbody>';
  yms.forEach(ym => {
    const cur = ym === d.current_month.ym;
    const cells = tariffs.map(t => _tsimCell(ym, t));
    const vals = cells.filter(c => c.v != null && !c.unreliable).map(c => c.v);
    const min = vals.length ? Math.min(...vals) : null;
    html += '<tr' + (cur ? ' class="cur"' : '') + '><td>' + _esc(ym) + (cur ? ' <span class="tsim-inprog">w toku</span>' : '') + '</td>';
    cells.forEach(c => {
      if (c.v == null) { html += '<td title="' + _esc(c.reason) + '">—</td>'; return; }
      const txt = Math.round(c.v).toLocaleString('pl-PL');
      const best = min != null && c.v === min && !c.unreliable;
      const title = c.unreliable ? ' title="pokrycie cen ' + (c.cov != null ? Math.round(c.cov) : '?') + '%"' : '';
      html += '<td class="' + (best ? 'tsim-best' : '') + '"' + title + '>' + (c.unreliable ? '~(' + txt + ')' : txt) + '</td>';
    });
    html += '</tr>';
  });
  const l12 = d.last12;
  const sums = _tsimVariant === 'C' ? l12.gross_c : _tsimVariant === 'B' ? l12.gross_b : l12.gross;
  html += '<tr class="tsim-sum"><td>Suma 12 mies.</td>' + tariffs.map(t => {
    const v = sums ? sums[t] : null;
    return v == null ? '<td title="brak pełnych 12 mies.">—</td>' : '<td>' + Math.round(v).toLocaleString('pl-PL') + '</td>';
  }).join('') + '</tr>';
  const base = sums ? sums[_tfBase()] : null;
  html += '<tr class="tsim-sum"><td>vs ' + _tfBase() + '</td>' + tariffs.map(t => {
    const v = sums ? sums[t] : null;
    if (v == null || base == null) return '<td>—</td>';
    const diff = v - base;
    return '<td class="' + (diff < 0 ? 'tsim-cheaper' : diff > 0 ? 'tsim-worse' : '') + '">' + _tsimSigned(diff) + '</td>';
  }).join('') + '</tr></tbody>';
  document.getElementById('tsimTbl').innerHTML = html;
  document.getElementById('tsimTblFoot').textContent =
    'Brutto, zł. Pogrubiona = najtańsza w miesiącu; ~(…) = niepełne pokrycie cen; bieżący miesiąc nie wchodzi do sumy. „vs ' + _tfBase() + '”: plus = drożej, minus = taniej.';
}

function _renderTsimChart() {
  const d = _tsim.data;
  const yms = _tsimMonthList().concat([d.current_month.ym]);
  const datasets = (d.tariffs || []).map(t => ({
    label: t, borderColor: _TSIM_COLORS[t] || '#444', backgroundColor: _TSIM_COLORS[t] || '#444',
    data: yms.map(ym => _tsimCell(ym, t).v), spanGaps: false, tension: 0.2,
    borderWidth: t === _tfBase() ? 3 : 1.5, pointRadius: 2,
  }));
  if (_tsimChart) { _tsimChart.destroy(); _tsimChart = null; }
  _tsimChart = new Chart(document.getElementById('tsimChart'), {
    type: 'line',
    data: { labels: yms, datasets },
    options: {
      responsive: true, maintainAspectRatio: false, animation: false,
      plugins: { legend: { position: 'bottom' } },
      scales: { y: { beginAtZero: true, title: { display: true, text: 'zł brutto' } } },
    },
  });
}

function _renderTsimBreakMonths() {
  const sel = document.getElementById('tsimBreakMonth');
  const prev = sel.value;
  const yms = _tsimMonthList();
  sel.innerHTML = yms.slice().reverse().map(ym => '<option value="' + _esc(ym) + '">' + _esc(ym) + '</option>').join('');
  sel.value = yms.includes(prev) ? prev : yms[yms.length - 1];
}

function renderTsimBreakdown() {
  if (!_tsim || !_tsim.data) return;
  const msg = document.getElementById('tsimBreakMsg');
  const tbl = document.getElementById('tsimBreakTbl');
  if (_tsimVariant === 'B' || _tsimVariant === 'C') {
    tbl.innerHTML = '';
    msg.textContent = 'Rozbicie kosztów jest dostępne tylko dla wariantu A.';
    return;
  }
  msg.textContent = '';
  const ym = document.getElementById('tsimBreakMonth').value;
  const cols = [['energy', 'Energia'], ['dist', 'Dystrybucja'], ['fees', 'Opłaty zm.'],
                ['fixed', 'Stałe'], ['vat', 'VAT'], ['gross', 'Brutto']];
  let html = '<thead><tr><th>Taryfa</th>' + cols.map(c => '<th>' + c[1] + '</th>').join('') + '</tr></thead><tbody>';
  (_tsim.data.tariffs || []).forEach(t => {
    const e = (_tsim.data.months[ym] || {})[t];
    if (!e || e.available === false) {
      html += '<tr><td>' + _esc(t) + '</td><td colspan="6" class="tsim-na">' + _esc((e && e.reason) || 'brak danych') + '</td></tr>';
      return;
    }
    html += '<tr><td>' + _esc(t) + '</td>' + cols.map(c =>
      '<td>' + (e[c[0]] == null ? '—' : e[c[0]].toFixed(2).replace('.', ',')) + '</td>').join('') + '</tr>';
  });
  tbl.innerHTML = html + '</tbody>';
}

function _renderTsimRecon() {
  const d = _tsim.data;
  const s = d.reconciliation_summary || {};
  document.getElementById('tsimReconSummary').textContent = s.months
    ? _tfBase() + ' vs faktury: ' + s.ok_months + ' z ' + s.months + ' mies. w ±3%, maks. rozjazd ' +
      (s.max_abs_diff_pct != null ? s.max_abs_diff_pct.toFixed(1).replace('.', ',') + '%' : '—') + '.' +
      (s.unconfirmed_months ? ' Poza podsumowaniem ' + s.unconfirmed_months + ' mies. z niepotwierdzonym cennikiem.' : '')
    : (s.unconfirmed_months ? 'Wszystkie ' + s.unconfirmed_months + ' mies. z fakturami mają niepotwierdzony cennik.' : 'Brak faktur do porównania.');
  const rec = d.reconciliation || {};
  const fmt = v => v == null ? '—' : v.toFixed(2).replace('.', ',');
  document.getElementById('tsimReconTbl').innerHTML =
    '<thead><tr><th>Miesiąc</th><th>Symulacja netto</th><th>Faktura netto</th><th>Różnica</th><th>kWh sym.</th><th>kWh fakt.</th></tr></thead><tbody>' +
    Object.keys(rec).sort().map(ym => {
      const r = rec[ym];
      const unconf = r.confirmed === false;
      return '<tr><td>' + _esc(ym) + '</td><td>' + fmt(r.sim_net) + '</td><td>' + fmt(r.invoice_net) + '</td><td class="' +
        (r.ok || unconf ? '' : 'tsim-worse') + '">' + (r.diff_pct >= 0 ? '+' : '−') + Math.abs(r.diff_pct).toFixed(1).replace('.', ',') + '%' +
        (unconf ? ' <small>cennik niepotwierdzony</small>' : '') + '</td><td>' +
        fmt(r.kwh_sim) + '</td><td>' + fmt(r.kwh_invoice) + '</td></tr>';
    }).join('') + '</tbody>';
  const ic = d.invoice_check || {};
  const icEl = document.getElementById('tsimInvoiceCheck');
  const badMonths = Object.keys(ic).sort().filter(ym => ic[ym].ok === false);
  if (!badMonths.length) {
    icEl.innerHTML = Object.keys(ic).length ? '<p class="tsim-variant-note">Stawki z faktur zgodne z cennikiem (±2%).</p>' : '';
    return;
  }
  const fmt4 = v => v == null ? '—' : v.toFixed(4).replace('.', ',');
  const icRows = [];
  badMonths.forEach(ym => {
    const m = ic[ym];
    Object.keys(m.fields || {}).forEach(f => {
      const x = m.fields[f];
      if (x.ok !== false) return;
      icRows.push('<tr><td>' + _esc(ym) + '</td><td>' + _esc(m.tariff) + '</td><td>' + _esc(f) + '</td><td>' +
        fmt4(x.invoice) + '</td><td>' + fmt4(x.module) + '</td><td class="tsim-worse">' +
        (x.diff_pct == null ? '—' : (x.diff_pct >= 0 ? '+' : '−') + Math.abs(x.diff_pct).toFixed(1).replace('.', ',') + '%') +
        '</td></tr>');
    });
  });
  icEl.innerHTML = '<p class="tsim-variant-note">Stawki z faktur rozjeżdżają się z cennikiem o więcej niż 2%:</p>' +
    '<div class="tbl-wrap"><table class="tsim-tbl"><thead><tr><th>Miesiąc</th><th>Taryfa</th><th>Pole</th><th>Faktura zł</th>' +
    '<th>Cennik zł</th><th>Różnica</th></tr></thead><tbody>' + icRows.join('') + '</tbody></table></div>';
}

// Okno {start,end} (godziny, end wyłączny) → "22:00–06:00".
function _tsimSpan(w) {
  if (w.start === 0 && w.end === 24) return 'cała doba';
  const f = h => String(h % 24).padStart(2, '0') + ':00';
  return f(w.start) + '–' + f(w.end);
}

let _tsimPlanT = null;

function tsimSetPlanTariff(t) {
  _tsimPlanT = t;
  _renderTsimPlan();
}

// Karta „Jak ustawić ładowanie z sieci” — plany dobowe z payloadu (data.plans) dla wybranej taryfy.
function _renderTsimPlan() {
  const el = document.getElementById('tsimPlan');
  const plans = (_tsim && _tsim.data && _tsim.data.plans) || {};
  const ts = Object.keys(plans);
  if (!ts.length) { el.style.display = 'none'; el.innerHTML = ''; return; }
  if (!_tsimPlanT || !ts.includes(_tsimPlanT)) _tsimPlanT = ts.includes(_tfBase()) ? _tfBase() : ts[0];
  const p = plans[_tsimPlanT] || {};
  const cell = k => {
    const e = p[k];
    if (!e || !e.days_total) return '<td class="tsim-na">brak danych</td>';
    const yr = e.saving_vs_b_pln_year == null ? '—' : Math.round(e.saving_vs_b_pln_year).toLocaleString('pl-PL');
    if (!e.worth_it || !e.charge_window) {
      return '<td><div><b>Nie ładuj z sieci</b></div><div class="tsim-reco-why">zysk ok. ' + _esc(yr) + ' zł/rok — nie warto</div></td>';
    }
    const dz = (e.discharge_zones || []).map(_tsimSpan).join(', ');
    return '<td><div><b>Ładuj z sieci ' + _esc(_tsimSpan(e.charge_window)) + ' do ' + _esc(e.target_soc_pct) + '%</b></div>' +
      '<div>Rozładuj: ' + _esc(dz || '—') + '</div>' +
      '<div class="tsim-reco-why">oszczędność ok. ' + _esc(yr) + ' zł/rok</div></td>';
  };
  const sel = '<label class="tsim-lbl">Taryfa: <select aria-label="Taryfa planu" onchange="tsimSetPlanTariff(this.value)">' +
    ts.map(t => '<option value="' + _esc(t) + '"' + (t === _tsimPlanT ? ' selected' : '') + '>' + _esc(t) + '</option>').join('') +
    '</select></label>';
  const unconf = _tsimPlanT === 'G13s' ? ' <span class="tsim-badge-unconf">cennik niepotwierdzony</span>' : '';
  const tbl = '<div class="tbl-wrap"><table class="tsim-tbl tsim-plan-tbl"><thead><tr><th>Sezon</th><th>Dzień roboczy</th><th>Dzień wolny</th></tr></thead><tbody>' +
    [['summer', 'Lato'], ['winter', 'Zima']].map(x => '<tr><td>' + x[1] + '</td>' + cell(x[0] + '_workday') + cell(x[0] + '_dayoff') + '</tr>').join('') +
    '</tbody></table></div>';
  const l12 = _tsim.data.last12 || {};
  const gb = l12.gross_b ? l12.gross_b[_tsimPlanT] : null;
  const gc = l12.gross_c ? l12.gross_c[_tsimPlanT] : null;
  const yr = (gb != null && gc != null)
    ? '<p class="tsim-variant-note">Pułap (C, pełna wiedza o dobie z góry): ' + _esc(_tsimZl(gb - gc)) +
      '/rok względem B. Sugestie powyżej to prosta reguła do JIT, więc oszczędzają mniej.</p>' : '';
  el.style.display = '';
  el.innerHTML = '<div class="tsim-reco-head">Jak ustawić ładowanie z sieci</div>' + sel + unconf + tbl + yr +
    '<p class="tsim-variant-note">' + _esc(_tsim.data.variant_c_note || '') + '</p>';
}

// Uwagi o cennikach (data.tariff_notes); starszy zapisany wynik bez pola → akapit ukryty.
function _renderTsimNotes() {
  const el = document.getElementById('tsimNotes');
  const notes = (_tsim.data || {}).tariff_notes || [];
  el.style.display = notes.length ? '' : 'none';
  el.innerHTML = notes.map(n =>
    _esc(n.tariff + ' od ' + n.from.slice(5, 7) + '.' + n.from.slice(0, 4) + ': ' + n.note + '.')).join('<br>');
}

// Najlepszy wariant w skali roku: ranking z data.best_year, zdanie z recommendation.best_year.
function _renderTsimBest() {
  const el = document.getElementById('tsimBest');
  const d = _tsim.data || {}, by = d.best_year, rb = (_tsim.recommendation || {}).best_year;
  const head = '<div class="tsim-reco-head">Najlepszy wariant w skali roku</div>';
  if (!by) { el.innerHTML = head + '<p class="tsim-variant-note">Brak pełnych 12 miesięcy danych.</p>'; return; }
  const base = by.baseline || {};
  const rows = (by.rows || []).map((r, i) => {
    const diff = base.gross != null ? r.gross - base.gross : null;
    const cls = diff == null ? '' : diff < 0 ? 'tsim-cheaper' : diff > 0 ? 'tsim-worse' : '';
    const first = i === 0 ? ' class="tsim-best"' : '';
    return '<tr><td' + first + '>' + _esc(r.tariff) + '</td><td' + first + '>' + _esc(r.variant) + '</td><td' + first + '>' +
      (r.gross == null ? '—' : Math.round(r.gross).toLocaleString('pl-PL') + ' zł') + '</td><td class="' + cls + '"' + first + '>' +
      (diff == null ? '—' : _tsimSigned(diff)) + '</td><td' + first + '>' +
      (r.confirmed ? '' : '<span class="tsim-badge-unconf">niepotwierdzony</span>') + '</td></tr>';
  }).join('');
  const tbl = '<div class="tbl-wrap"><table class="tsim-tbl tsim-plan-tbl"><thead><tr><th>Taryfa</th><th>Wariant</th>' +
    '<th>Koszt 12 mies.</th><th>vs baseline</th><th></th></tr></thead><tbody>' + rows + '</tbody></table></div>';
  let rec = '<p class="tsim-variant-note">Brak rekomendacji rocznej.</p>';
  if (rb && rb.best) {
    rec = '<div class="tsim-reco-line"><b>Rekomendacja:</b> ' + _esc(rb.best.tariff + ' ' + rb.best.variant) +
      ' <span class="tsim-reco-why">' + _esc(rb.reason || '') + ' · ' + (rb.tariff_change ? 'zmiana taryfy' : 'bez zmiany taryfy') +
      ' · ' + (rb.above_threshold ? 'powyżej progu' : 'poniżej progu') + '</span></div>';
  }
  const warn = (by.warnings || []).map(w => '<li>' + _esc(w) + '</li>').join('');
  const foot = '<div class="tsim-reco-foot">Punkt odniesienia: ' + _esc(base.tariff || 'G12w') + ', wariant ' +
    _esc(base.variant || 'A') + (base.gross != null ? ' (' + _esc(_tsimZl(base.gross)) + ' za 12 mies.)' : '') + '.</div>';
  el.innerHTML = head + tbl + rec + (warn ? '<ul class="tsim-warn">' + warn + '</ul>' : '') + foot;
}

function _fillTsimSettings() {
  const s = _tsim.settings || {};
  document.getElementById('tsimPhases').value = String(s.phases ?? 3);
  document.getElementById('tsimBracket').value = s.capacity_bracket || 'gt2800';
  document.getElementById('tsimFee').value = s.sales_fee_net ?? 0;
  document.getElementById('tsimFeeG13s').value = s.sales_fee_g13s_net ?? '';
  document.getElementById('tsimThreshold').value = s.recommend_threshold_pln ?? 100;
}

async function saveTsimSettings() {
  const msg = document.getElementById('tsimMsg');
  msg.className = ''; msg.textContent = 'Zapisywanie…';
  const payload = {
    phases: parseInt(document.getElementById('tsimPhases').value, 10),
    capacity_bracket: document.getElementById('tsimBracket').value,
    sales_fee_net: parseFloat(document.getElementById('tsimFee').value),
    sales_fee_g13s_net: document.getElementById('tsimFeeG13s').value.trim() === '' ? null : parseFloat(document.getElementById('tsimFeeG13s').value),
    recommend_threshold_pln: parseFloat(document.getElementById('tsimThreshold').value),
  };
  const before = _tsim && _tsim.data ? _tsim.data.generated_at : null;
  try {
    const r = await fetch('api/tariff_settings', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const d = await r.json();
    if (!d.ok) throw new Error(d.error || 'HTTP ' + r.status);
    msg.textContent = 'Zapisano, przeliczanie…';
    for (let i = 0; i < 24; i++) {
      await new Promise(res => setTimeout(res, 5000));
      const rr = await fetch('api/tariff_sim');
      if (!rr.ok) continue;
      const dd = await rr.json();
      if (dd.data && dd.data.generated_at !== before) {
        _tsim = dd; _renderTsim();
        msg.className = 'ok'; msg.textContent = 'Zapisano i przeliczono';
        return;
      }
    }
    msg.className = 'err'; msg.textContent = 'Zapisano, ale przeliczenie trwa dłużej niż 2 min — odśwież zakładkę za chwilę.';
  } catch (e) {
    msg.className = 'err'; msg.textContent = 'Błąd: ' + e.message;
  }
}
