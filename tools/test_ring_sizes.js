#!/usr/bin/env node
/* 指輪のサイズ（号数を選ぶ欄）が、購入ボタン・カートの依頼に入るかのテスト（2026-12-13）
 * 使い方：node tools/test_ring_sizes.js [build_site.py の場所]（NG が1つでもあれば終了コード1）
 * tools/build_site.py の CART_JS_BODY を取り出して、実ブラウザ（Playwright・Chromium）で動かす。本物のサイト・受付にはつながない（偽物を返す・お金はかからない）。
 *   ① 欄が未選択だと、購入ボタンもカートに入れるも進まない（受付に何も送らない）
 *   ② 14号を選ぶと、購入の依頼に sizes:{K11603:14} が入る
 *   ③ 欄が無い品（ワンサイズ）は、依頼に sizes が付かない（今までどおり）
 *   ④ カートに入れると号数を覚え、カート画面に号数が出て、「まとめて購入」の依頼に sizes が入る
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
const bodyM = src.match(/CART_JS_BODY = r'''([\s\S]*?)'''/);
if (!bodyM) { console.log('NG CART_JS_BODY が見つからない'); process.exit(1); }
const BODY = bodyM[1];

const SITE = 'https://kobanzame-kawagoe.com';
const T = { prep: '準備中…', waitmsg: '準備しています', fail1: 'f1', sold1: 's1', busy: 'b', fail: 'f', add: 'add', in: 'in', added: 'added', max: 'max', remove: 'rm', gone: 'g', gone2: 'g2', preview: 'pv', pick: 'PICK', pick2: 'サイズを選んで入れ直してください', sz: '{n}号' };
const cartJs = '<script>(function(){var EP="https://example.invalid/exec",V=true,L="ja",T=' + JSON.stringify(T) + ',K="kzcart1",MAX=10,CU="/cart/";' + BODY;
const sel = '<select id="ringsize" class="ringsize" data-sku="K11603" required><option value="">選んでください</option>' + [10, 11, 12, 13, 14, 15].map((n) => '<option value="' + n + '">' + n + '号</option>').join('') + '</select>';
const toastJs = '<script>window.kzToast=function(m){(window.__t=window.__t||[]).push(m)}</script>';
const page = (body) => '<!doctype html><html lang="ja"><head><meta charset=utf-8></head><body>' + toastJs + body + cartJs + '</body></html>';
const RING = page(sel + '<a class="btn buyc" data-sku="K11603" href="#">buy</a><p class="buymsg" hidden></p><button class="cartadd" data-sku="K11603" data-name="rope ring" data-price="26800" data-url="/journal/k11603/" data-img="/i.jpg" hidden>add</button>');
const ONE = page('<a class="btn buyc" data-sku="K11606" href="#">buy</a><p class="buymsg" hidden></p>');
const CART = page('<div id="cartpage"><p id="cartempty"></p><div id="cartbox"><ul id="cartlist"></ul><b id="carttotal"></b><button id="cartgo">go</button></div><p id="cartmsg" hidden></p></div>');

(async () => {
  const b = await chromium.launch();
  const open = async (html) => {
    const ctx = await b.newContext();
    const p = await ctx.newPage();
    const posts = [];
    await p.route(SITE + '/**', (r) => {
      const u = new URL(r.request().url());
      if (u.pathname === '/data/products.json') return r.fulfill({ contentType: 'application/json', body: JSON.stringify([{ sku: 'K11603', status: 'available', prices: { site: 26800 } }, { sku: 'K11606', status: 'available', prices: { site: 16800 } }]) });
      return r.fulfill({ contentType: 'text/html', body: /\/cart\/$/.test(u.pathname) ? CART : html });
    });
    await p.route('https://example.invalid/**', (r) => {
      let bodyJ = null;
      if (r.request().method() === 'POST') { try { bodyJ = JSON.parse(r.request().postData()); posts.push(bodyJ); } catch (e) { posts.push('bad'); } }
      if (bodyJ && !bodyJ.sizes && (bodyJ.skus || []).includes('K11603')) return r.fulfill({ contentType: 'application/json', body: JSON.stringify({ ok: false, code: 'size', skus: ['K11603'] }) });   // 受付（63c）は号数なしの K11603 を断る
      return r.fulfill({ contentType: 'application/json', body: JSON.stringify({ ok: false, code: 'busy' }) });
    });
    return { p, ctx, posts };
  };
  const wait = async (o, n) => { for (let i = 0; i < 30 && o.posts.length < n; i++) await o.p.waitForTimeout(50); };

  console.log('[① 未選択では進まない]');
  let o = await open(RING);
  await o.p.goto(SITE + '/journal/k11603/');
  await o.p.click('a.buyc');
  await o.p.waitForTimeout(400);
  check('購入ボタン：受付に何も送らない', o.posts.length, 0);
  check('購入ボタン：「サイズを選んで」の案内が出る', (await o.p.evaluate(() => window.__t || [])).includes('PICK'), true);
  await o.p.click('button.cartadd');
  check('カートに入れる：入らない', await o.p.evaluate(() => localStorage.getItem('kzcart1')), null);

  console.log('[② 14号を選ぶと購入の依頼に入る]');
  await o.p.selectOption('#ringsize', '14');
  await o.p.click('a.buyc');
  await wait(o, 1);
  check('依頼：品番・sizes', o.posts[0] && [o.posts[0].skus, o.posts[0].sizes], [['K11603'], { K11603: 14 }]);
  check('sizes の値は数（文字ではない）', typeof (o.posts[0] && o.posts[0].sizes.K11603), 'number');

  console.log('[④ カートに入れる→カート画面→まとめて購入]');
  await o.p.click('button.cartadd');
  check('カートに号数を覚える', await o.p.evaluate(() => JSON.parse(localStorage.getItem('kzcart1')).map((x) => [x.sku, x.size])), [['K11603', 14]]);
  await o.p.goto(SITE + '/cart/');
  await o.p.waitForTimeout(200);
  check('カート画面に号数が出る', (await o.p.textContent('#cartlist')).includes('14号'), true);
  await o.p.click('#cartgo');
  await wait(o, 2);
  check('まとめて購入の依頼に sizes が入る', o.posts[1] && [o.posts[1].skus, o.posts[1].sizes], [['K11603'], { K11603: 14 }]);
  await o.ctx.close();

  console.log('[⑤ 古いカート（号数なしの K11603）で「まとめて購入」→ 受付が断る]');
  o = await open(RING);
  await o.p.goto(SITE + '/journal/k11603/');
  await o.p.evaluate(() => localStorage.setItem('kzcart1', JSON.stringify([{ sku: 'K11603', name: 'rope ring', price: 26800, url: '/journal/k11603/', img: '/i.jpg' }, { sku: 'K11606', name: 'leaf', price: 16800, url: '/j/k11606/', img: '/i.jpg' }])));
  await o.p.goto(SITE + '/cart/');
  await o.p.waitForTimeout(200);
  await o.p.click('#cartgo');
  await wait(o, 1);
  await o.p.waitForTimeout(300);
  check('号数のない K11603 だけカートから外れ、他の品は残る', await o.p.evaluate(() => JSON.parse(localStorage.getItem('kzcart1')).map((x) => x.sku)), ['K11606']);
  check('「サイズを選んで入れ直して」の案内が出る（失敗の文ではない）', (await o.p.textContent('#cartmsg')).includes('サイズ'), true);
  await o.ctx.close();

  console.log('[③ ワンサイズの品は今までどおり]');
  o = await open(ONE);
  await o.p.goto(SITE + '/journal/k11606/');
  await o.p.click('a.buyc');
  await wait(o, 1);
  check('依頼に sizes が付かない', o.posts[0] && ['sizes' in o.posts[0], o.posts[0].skus], [false, ['K11606']]);
  await o.ctx.close();

  await b.close();
  console.log(ok + ' OK / ' + ng + ' NG');
  process.exit(ng ? 1 : 0);
})();
