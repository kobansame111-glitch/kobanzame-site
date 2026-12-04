#!/usr/bin/env node
/* 来た道（LAND_JS）と、購入ボタン・カートが受付へ送る land のテスト（2026-12-04）
 * 使い方：node tools/test_cart_land.js [build_site.py の場所]（NG が1つでもあれば終了コード1）
 * tools/build_site.py の LAND_JS と CART_JS_BODY を取り出して、実ブラウザ（Playwright・Chromium）で動かす。
 * 本物のサイト・受付にはつながない（ページも受付も、このテストの中で作った偽物を返す。お金はかからない）。
 *   ① 最初のページで1回だけ覚える：流入元はドメインだけ・最初のページはパス＋utm_* だけ（gclid などは捨てる）・2ページ目では上書きしない
 *   ② Google／Instagram／直接／UTM あり／サイト内 の5つ
 *   ③ 購入ボタン（1点）とカートの「まとめて購入する」が、受付への依頼に land を入れる
 *   ④ localStorage・Cookie に来た道を書かない／sessionStorage が使えない端末でも購入の依頼は出る（land は null）
 *   ⑤ head() が全部のページに LAND_JS を入れている（ソースの形）
 */
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');

const src = fs.readFileSync(process.argv[2] || path.join(__dirname, 'build_site.py'), 'utf8');
let ok = 0, ng = 0;
const check = (name, got, want) => {
  if (JSON.stringify(got) === JSON.stringify(want)) { ok++; console.log('  OK ' + name); }
  else { ng++; console.log('  NG ' + name + '：got ' + JSON.stringify(got) + ' want ' + JSON.stringify(want)); }
};

const landM = src.match(/LAND_JS = r"""([\s\S]*?)"""/);
const bodyM = src.match(/CART_JS_BODY = r'''([\s\S]*?)'''/);
if (!landM || !bodyM) { console.log('NG LAND_JS か CART_JS_BODY が見つからない'); process.exit(1); }
const LAND = landM[1], BODY = bodyM[1];

console.log('[ソースの形]');
check('head() が全部のページに LAND_JS を入れる（計測タグの前）', /\{LAND_JS\}\{beacon\}\{track\}/.test(src), true);
check('LAND_JS は localStorage・Cookie を使わない', [/localStorage/.test(LAND), /document\.cookie/.test(LAND)], [false, false]);
check('購入ボタン（1点）とカートの両方が land を送る', (BODY.match(/land:land\(\)/g) || []).length, 2);

const SITE = 'https://kobanzame-kawagoe.com';
const T = { prep: '準備中…', waitmsg: '準備しています', fail1: 'f1', sold1: 's1', busy: 'b', fail: 'f', add: 'add', in: 'in', added: 'added', max: 'max', remove: 'rm', gone: 'g', gone2: 'g2', preview: 'pv' };
const cartJs = (lang) => '<script>(function(){var EP="https://example.invalid/exec",V=true,L="' + lang + '",T=' + JSON.stringify(T) + ',K="kzcart1",MAX=10,CU="/cart/";' + BODY;
const page = (lang, body) => '<!doctype html><html lang="' + lang + '"><head><meta charset=utf-8>' + LAND + '</head><body>' + body + cartJs(lang) + '</body></html>';
const PRODUCT = (lang) => page(lang, '<a class="btn buyc" data-sku="K11541" href="#">buy</a><p class="buymsg" hidden></p><a id="next" href="/journal/k2/">next</a>');
const CART = (lang) => page(lang, '<div id="cartpage"><p id="cartempty"></p><div id="cartbox"><ul id="cartlist"></ul><b id="carttotal"></b><button id="cartgo">go</button></div><p id="cartmsg" hidden></p></div>');

(async () => {
  const b = await chromium.launch();
  const open = async (opt = {}) => {
    const ctx = await b.newContext();
    if (opt.noSession) await ctx.addInitScript(() => { Object.defineProperty(window, 'sessionStorage', { get() { throw new Error('blocked'); } }); });
    const p = await ctx.newPage();
    const posts = [];
    await p.route(SITE + '/**', (r) => {
      const u = new URL(r.request().url());
      if (u.pathname === '/data/products.json') return r.fulfill({ contentType: 'application/json', body: JSON.stringify([{ sku: 'K11541', status: 'available', prices: { site: 12800 } }]) });
      const lang = u.pathname.indexOf('/en/') === 0 ? 'en' : 'ja';
      return r.fulfill({ contentType: 'text/html', body: /\/cart\/$/.test(u.pathname) ? CART(lang) : PRODUCT(lang) });
    });
    await p.route('https://example.invalid/**', (r) => {
      if (r.request().method() === 'POST') { try { posts.push(JSON.parse(r.request().postData())); } catch (e) { posts.push('bad'); } }
      return r.fulfill({ contentType: 'application/json', body: JSON.stringify({ ok: false, code: 'busy' }) });
    });
    return { p, ctx, posts };
  };
  const stored = (p) => p.evaluate(() => { try { return JSON.parse(sessionStorage.getItem('kzland1')); } catch (e) { return 'err'; } });
  const buy = async (o) => { await o.p.click('a.buyc'); for (let i = 0; i < 40 && !o.posts.length; i++) await o.p.waitForTimeout(50); return o.posts[o.posts.length - 1]; };

  console.log('[① Google から英語の商品ページ（utm と gclid つき）→ 2ページ目 → 購入]');
  let o = await open();
  await o.p.goto(SITE + '/en/journal/k11541-x/?gclid=SECRET123&utm_source=Google&utm_campaign=xmas#top', { referer: 'https://www.google.com/search?q=private+words' });
  const first = await stored(o.p);
  check('流入元はドメインだけ（検索の言葉・パスは入らない）', first && first.ref, 'www.google.com');
  check('最初のページはパス＋utm_* だけ（gclid・# は入らない）・utm は小文字', first && first.lp, '/en/journal/k11541-x/?utm_source=google&utm_campaign=xmas');
  check('utm を別にも持つ', first && [first.us, first.um, first.uc], ['google', '', 'xmas']);
  check('覚えた中身に検索の言葉・gclid が無い', /private|SECRET/.test(JSON.stringify(first)), false);
  await o.p.click('#next');
  await o.p.waitForURL(SITE + '/journal/k2/');
  check('2ページ目（サイト内）では上書きしない', await stored(o.p), first);
  let sent = await buy(o);
  check('購入ボタン（1点）が land を送る（品番・言語・n も今までどおり）', sent && [sent.skus, sent.lang, /^[a-z0-9]{8}$/.test(sent.n), sent.land], [['K11541'], 'ja', true, first]);
  check('localStorage に来た道を書かない・Cookie も無い', await o.p.evaluate(() => [Object.keys(localStorage).filter((k) => /land/.test(k)).length, document.cookie]), [0, '']);
  await o.ctx.close();

  console.log('[② Instagram・直接・サイト内]');
  o = await open();
  await o.p.goto(SITE + '/journal/k10001-x/', { referer: 'https://l.instagram.com/?u=https%3A%2F%2Fkobanzame-kawagoe.com&e=PRIVATE' });
  check('Instagram：ドメインだけ', await stored(o.p), { ref: 'l.instagram.com', lp: '/journal/k10001-x/', us: '', um: '', uc: '' });
  await o.ctx.close();
  o = await open();
  await o.p.goto(SITE + '/');
  check('直接：流入元は空', await stored(o.p), { ref: '', lp: '/', us: '', um: '', uc: '' });
  await o.ctx.close();
  o = await open();
  await o.p.goto(SITE + '/cart/', { referer: SITE + '/journal/k1/' });
  check('サイト内（このタブの最初のページの referrer が自分のサイト）', (await stored(o.p)).ref, '(site)');
  await o.ctx.close();

  console.log('[③ カートの「まとめて購入する」も land を送る]');
  o = await open();
  await o.p.goto(SITE + '/en/journal/k11541-x/?utm_source=oldpawnnotes&utm_medium=referral&utm_campaign=navajo', { referer: 'https://oldpawnnotes.com/navajo/' });
  await o.p.evaluate(() => localStorage.setItem('kzcart1', JSON.stringify([{ sku: 'K11541', name: 'x', price: 12800, url: '/en/journal/k11541-x/', img: '' }])));
  await o.p.goto(SITE + '/en/cart/');
  await o.p.waitForTimeout(200);
  await o.p.click('#cartgo');
  for (let i = 0; i < 40 && !o.posts.length; i++) await o.p.waitForTimeout(50);
  sent = o.posts[0];
  check('カート：land は最初のページ（記事から来た英語の商品ページ）のまま', sent && [sent.skus, sent.lang, sent.land], [['K11541'], 'en', { ref: 'oldpawnnotes.com', lp: '/en/journal/k11541-x/?utm_source=oldpawnnotes&utm_medium=referral&utm_campaign=navajo', us: 'oldpawnnotes', um: 'referral', uc: 'navajo' }]);
  await o.ctx.close();

  console.log('[④ sessionStorage が使えない端末]');
  o = await open({ noSession: true });
  const errs = [], warns = [];
  o.p.on('pageerror', (e) => errs.push(String(e)));
  o.p.on('console', (m) => { if (m.type() === 'warning') warns.push(m.text()); });
  await o.p.goto(SITE + '/journal/k10001-x/', { referer: 'https://www.google.com/' });
  sent = await buy(o);
  check('購入の依頼は出る・land は null（受付は「来た道：不明」）', sent && [sent.skus, sent.land], [['K11541'], null]);
  check('ページのエラーにならない', errs, []);
  check('覚えられない・読めない理由を console に残す（握りつぶさない）', [warns.some((w) => /\[land\] 来た道を覚えられず/.test(w)), warns.some((w) => /\[land\] 来た道を読めず/.test(w))], [true, true]);
  check('警告に URL・流入元・保存の中身を入れない', warns.filter((w) => /\[land\]/.test(w)).some((w) => /https?:|google|k10001|\/journal/.test(w)), false);
  await o.ctx.close();

  await b.close();
  console.log((ng ? '来た道：NG あり' : '来た道：全部 OK') + '（' + ok + '件）');
  process.exit(ng ? 1 : 0);
})().catch((e) => { console.log('NG 例外 ' + (e && e.stack || e)); process.exit(1); });
