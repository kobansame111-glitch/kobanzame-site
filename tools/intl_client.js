/* 海外向けの「送料の目安」「関税・税の目安」（ブラウザ側）。2026-12-10
   元データは /assets/intl.json（data/shipping_rates.json と data/duty_rates.json から build が作る）。
   お会計の金額は変えない（表示だけ）。画面には必ず estimate の注記を出す。 */
(function (root) {
  'use strict';
  var T = {
    en: {
      pick: 'Where should we ship?', sel: 'Select country…', jp: 'Japan (shipping included)', other: 'Other country…',
      est: 'Estimates only. Final shipping and any duties or taxes are confirmed by Japan Post and your country\'s customs.',
      h: 'Shipping & duty estimate to', ship: 'Shipping (estimate)', via_ems: 'EMS express (tracked, insured)', via_ap: 'International Air Packet (tracked)',
      duty: 'Duties & taxes (estimate)', dduty: 'Duties & taxes (estimate, prepaid)', paid_arrival: 'Paid by you to the carrier or customs on delivery',
      ddp: 'Duties are prepaid at checkout (DDP): we add them to your Square invoice, so there is nothing to pay on arrival.',
      none: 'No duty or tax expected at this value (estimate)', flat: 'EU flat duty of €3 per item plus VAT', range: 'to',
      other_ct: 'Duties and taxes are paid by the recipient on arrival (no estimate shown). Email us for a shipping quote.',
      too_heavy: 'This parcel is heavier than our estimate table. Email us for a quote.',
      noexp: 'This piece cannot be shipped outside Japan (export rules for the material).',
      empty: 'Select a country to see shipping and duty estimates.',
      noitems: 'Add an item to see estimates for your cart.', pre_note: 'Online checkout currently collects the Japan price only; we confirm the overseas total by Square invoice before shipping.',
      mail: 'Ask for a shipping quote', total: 'Estimated total', itemsum: 'Items', low_conf: 'Rates change often; this country\'s figures are rough.',
      bar: 'Shipping to', bar_hint: 'Pick your country for shipping and duty estimates.', bar_sel: 'Estimates appear on item pages and in your cart.'
    },
    ja: {
      pick: '発送先の国', sel: '国を選ぶ…', jp: '日本（送料込み）', other: 'ほかの国…',
      est: '目安です（estimate）。確定の送料と関税・税は、日本郵便と各国の税関が決めます。',
      h: '送料と関税・税の目安：', ship: '送料の目安', via_ems: 'EMS（追跡・補償あり）', via_ap: '国際エアパケット（追跡あり）',
      duty: '関税・税の目安', dduty: '関税・税の目安（前払い）', paid_arrival: '到着時に、配達員または税関へお客さまがお支払い',
      ddp: '関税はお会計で前払い（DDP）：Squareの請求書に含めます。到着時のお支払いはありません。',
      none: 'この金額なら関税・税はかからない見込み（目安）', flat: 'EUの定額関税（1点3ユーロ）と付加価値税', range: '〜',
      other_ct: '関税・税は到着時にお客さま払い（目安は出しません）。送料はメールでお見積りします。',
      too_heavy: '目安の表より重い荷物です。メールでお見積りします。',
      noexp: 'この商品は海外へ発送できません（素材の輸出規制）。',
      empty: '国を選ぶと、送料と関税・税の目安が出ます。',
      noitems: 'カートに商品を入れると目安が出ます。', pre_note: '今のオンライン決済は日本向けの金額のみです。海外の合計は、発送前にSquareの請求書でご確認いただきます。',
      mail: '送料の見積りを頼む', total: '目安の合計', itemsum: '商品', low_conf: '税率は変わりやすく、この国の数字は大まかです。',
      bar: '発送先', bar_hint: '国を選ぶと、送料と関税・税の目安が出ます。', bar_sel: '目安は商品ページとカートに出ます。'
    }
  };

  function jstDate(now) { return new Date((now || new Date()).getTime() + 9 * 36e5).toISOString().slice(0, 10); }
  function yen(n, l) { n = Math.round(n); return l === 'ja' ? n.toLocaleString('ja-JP') + '円' : '¥' + n.toLocaleString('en-US'); }

  function pickRate(table, zone, grams) {
    var rows = table && table[zone]; if (!rows) return null;
    for (var i = 0; i < rows.length; i++) if (rows[i][0] >= grams) return rows[i][1];
    return null;
  }

  /* items: [{sku}]（data.items にある物だけ数える）。戻り値：{ok, ...} */
  function calc(D, code, skus, now) {
    var c = D.countries[code];
    if (!c) return { ok: false, why: 'other' };
    var rows = [], i, noexp = false;
    for (i = 0; i < skus.length; i++) {
      var it = D.items[skus[i]]; if (!it) continue;
      if (it[3]) noexp = true;
      rows.push({ sku: skus[i], kg: it[0], price: it[1], grp: it[2] });
    }
    if (!rows.length) return { ok: false, why: 'noitems' };
    if (noexp) return { ok: false, why: 'noexp' };
    var kg = 0, val = 0; rows.forEach(function (r) { kg += r.kg; val += r.price; });
    var grams = Math.round(kg * 1000);
    var tbl = jstDate(now) >= D.switch ? 'new' : 'current';
    var useEms = val > D.ems_over || grams > D.ap_max;
    var shipYen = useEms ? pickRate(D.ems[tbl], c.zone, grams) : pickRate(D.ap[tbl], c.zone, grams);
    if (shipYen == null) return { ok: false, why: 'heavy' };
    var cif = val + shipYen, fx = c.jpu;
    var out = { ok: true, code: code, model: c.model, via: useEms ? 'ems' : 'ap', table: tbl, kg: kg, value: val, ship: shipYen, n: rows.length, conf: c.conf, duty: [0, 0], vat: [0, 0], note: '' };
    if (c.dm && cif <= c.dm.local * fx) { out.exempt = true; return out; }   // 少額免税
    if (c.flat && cif <= c.flat.max_value_local * fx) {   // EU：150ユーロ以下は1点3ユーロの定額
      var f = c.flat.local * fx * rows.length;
      out.duty = [f, f]; out.flatDuty = true;
    } else {
      var lo = 0, hi = 0; rows.forEach(function (r) { var p = c.pct[r.grp]; lo += r.price / val * p[0]; hi += r.price / val * p[1]; });
      out.duty = [cif * lo / 100, cif * hi / 100];
    }
    out.vat = [(cif + out.duty[0]) * c.vat / 100, (cif + out.duty[1]) * c.vat / 100];
    return out;
  }

  /* 画面の文章（HTML の文字列）を作る */
  function render(D, L, code, skus, now) {
    var t = T[L === 'ja' ? 'ja' : 'en'], l = L === 'ja' ? 'ja' : 'en';
    if (!code) return '<p>' + t.empty + '</p>';
    if (code === 'JP') return '<p>' + t.jp + '</p>';
    if (code === 'OTHER') return '<p>' + t.other_ct + '</p>';
    var r = calc(D, code, skus, now), c = D.countries[code], nm = c[l];
    if (!r.ok) return '<p>' + (r.why === 'noexp' ? t.noexp : r.why === 'heavy' ? t.too_heavy : t.noitems) + '</p>';
    var h = '<p class="intl-h"><b>' + t.h + ' ' + nm + '</b></p><ul class="intl-l">';
    h += '<li><span>' + t.ship + '</span><b>' + yen(r.ship, l) + '</b><small>' + (r.via === 'ems' ? t.via_ems : t.via_ap) + ' · ' + r.kg.toFixed(1) + ' kg</small></li>';
    var d0 = r.duty[0] + r.vat[0], d1 = r.duty[1] + r.vat[1];
    var lab = r.model === 'ddp' ? t.dduty : t.duty;
    var rng = r.exempt ? t.none : (Math.round(d0 / 10) === Math.round(d1 / 10) ? yen(Math.round(d0 / 10) * 10, l) : yen(Math.round(d0 / 10) * 10, l) + ' ' + t.range + ' ' + yen(Math.round(d1 / 10) * 10, l));
    h += '<li><span>' + lab + '</span><b>' + rng + '</b><small>' + (r.exempt ? '' : (r.model === 'ddp' ? t.ddp : (r.flatDuty ? t.flat + ' · ' : '') + t.paid_arrival)) + '</small></li></ul>';
    h += '<p class="intl-n">' + t.est + (r.conf === 'low' ? ' ' + t.low_conf : '') + '</p>';
    h += '<p class="intl-n">' + (c['note_' + l] || '') + '</p>';
    h += '<p class="intl-n">' + t.pre_note + '</p>';
    return h;
  }

  var api = { calc: calc, render: render, jstDate: jstDate, T: T };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  root.kzIntl = api;

  /* ---- ここからブラウザだけ ---- */
  if (typeof document === 'undefined' || !document.querySelectorAll) return;
  var KEY = 'kzintl1', D = null;
  function getC() { try { return localStorage.getItem(KEY) || ''; } catch (e) { return ''; } }
  function setC(v) { try { localStorage.setItem(KEY, v); } catch (e) { } }
  function cartSkus() { try { var a = JSON.parse(localStorage.getItem('kzcart1') || '[]'); return Array.isArray(a) ? a.map(function (x) { return x.sku; }) : []; } catch (e) { return []; } }
  function fill(sel, L) {
    var t = T[L === 'ja' ? 'ja' : 'en'], h = '<option value="">' + t.sel + '</option>';
    D.order.forEach(function (k) { h += '<option value="' + k + '">' + D.countries[k][L === 'ja' ? 'ja' : 'en'] + '</option>'; });
    h += '<option value="OTHER">' + t.other + '</option><option value="JP">' + t.jp + '</option>';
    sel.innerHTML = h; sel.value = getC();
  }
  function paint() {
    var code = getC();
    document.querySelectorAll('select.intl-sel').forEach(function (s) { if (s.value !== code) s.value = code; });
    document.querySelectorAll('.intl-out').forEach(function (el) {
      var L = el.getAttribute('data-lang') || 'en', sku = el.getAttribute('data-sku'), skus = sku ? [sku] : cartSkus();
      el.innerHTML = render(D, L, code, skus, null);
    });
    document.querySelectorAll('.intl-bar-hint').forEach(function (el) {
      var L = el.getAttribute('data-lang') || 'en', t = T[L === 'ja' ? 'ja' : 'en'];
      el.textContent = code ? t.bar_sel : t.bar_hint;
    });
  }
  function init() {
    if (!document.querySelector('.intl-sel')) return;
    var x = new XMLHttpRequest(); x.open('GET', '/assets/intl.json'); x.onload = function () {
      try { D = JSON.parse(x.responseText); } catch (e) { return; }
      document.querySelectorAll('select.intl-sel').forEach(function (s) {
        fill(s, s.getAttribute('data-lang') || 'en');
        s.addEventListener('change', function () { setC(s.value); paint(); });
      });
      window.addEventListener('storage', paint); document.addEventListener('kzcart', paint);
      paint();
    }; x.send();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})(typeof window !== 'undefined' ? window : this);
