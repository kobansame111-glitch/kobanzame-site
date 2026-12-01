#!/usr/bin/env node
/* カスタムプリント注文ページ（/custom/・S-1201-01）のテスト（Playwright・Chromium。ネットにもAIにもつながない）
 * 見る所（仕様書 v1.1 §9）：
 *   - 前だけ／後ろだけ／両方 → 合計（税込）が 5,500円／5,500円／7,700円
 *   - 場所を何も選ばないと注文できない（ボタンが押せない）
 *   - 注文で 63c に送るのは「size・場所ごとの柄ID」だけ（金額は送らない＝サーバーが計算し直す）
 *   - 選ぶと見本（SVG に柄）が変わる
 * 使い方：node tools/test_custom_order.js（NG が1つでもあれば終了コード1）
 */
const { execFileSync } = require('child_process');
const path = require('path');
const { chromium } = require('playwright');

const root = path.join(__dirname, '..');
let ok = 0, ng = 0;
const check = (name, got, want) => {
  if (JSON.stringify(got) === JSON.stringify(want)) { ok++; console.log('  OK ' + name); }
  else { ng++; console.log('  NG ' + name + '：got ' + JSON.stringify(got) + ' want ' + JSON.stringify(want)); }
};

// data/custom.json ＋ tools/custom_page.py を使い、enabled=true の /custom/ の HTML を作る（head/foot はダミー）
const PYGEN = [
  'import sys,json',
  'sys.path.insert(0,"tools")',
  'import custom_page',
  'cfg=json.load(open("data/custom.json"))',
  'cfg["enabled"]=True',
  'out={}',
  'def w(p,h): out[p]=h',
  'h=lambda lang,t,d,pth,**k:"<!doctype html><meta charset=utf-8><meta name=viewport content=\\"width=device-width,initial-scale=1\\"><body>"',
  'f=lambda lang:"</body>"',
  'custom_page.build(w,h,f,"https://example.invalid/exec","テスト",cfg)',
  'sys.stdout.write(out["/custom/index.html"])',
].join('\n');
const HTML = execFileSync('python3', ['-c', PYGEN], { cwd: root, encoding: 'utf8', maxBuffer: 8 << 20 });

const PNG = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+M8AAAMBAQDJ/pLvAAAAAElFTkSuQmCC', 'base64');

(async () => {
  const b = await chromium.launch();
  const open = async () => {
    const p = await b.newPage({ viewport: { width: 390, height: 780 } });
    const posts = [];
    await p.route('**/assets/custom/**', (r) => r.fulfill({ status: 200, contentType: 'image/png', body: PNG }));
    await p.route('https://example.invalid/**', (r) => {
      if (r.request().method() === 'POST') { posts.push(JSON.parse(r.request().postData() || '{}')); return r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ ok: true, url: 'https://example.invalid/pay' }) }); }
      return r.fulfill({ status: 200, contentType: 'text/html', body: '<!doctype html><body>pay' });
    });
    await p.setContent(HTML, { waitUntil: 'load' });
    await p.waitForTimeout(80);
    return { p, posts };
  };
  const totalText = (p) => p.evaluate(() => document.getElementById('cp-total').textContent);
  const orderDisabled = (p) => p.evaluate(() => document.getElementById('cp-order').disabled);
  // 場所 placeId の柄ボタン（なし＝index0・柄01＝index1 …）を押す
  const pick = (p, place, idx) => p.evaluate(([pl, i]) => { document.querySelectorAll('#cp-designs-' + pl + ' button')[i].click(); }, [place, idx]);
  const slotHas = (p, place) => p.evaluate((pl) => !!document.querySelector('#cp-slot-' + pl + ' image'), place);

  console.log('[カスタムプリント注文ページ]');
  {
    const { p, posts } = await open();
    check('はじめ：場所未選択は注文できない（ボタン無効）', await orderDisabled(p), true);
    check('はじめ：合計は「場所を1つ以上えらんでください」', (await totalText(p)).indexOf('場所を1つ以上') >= 0, true);

    // 前だけ＝柄01 → 5,500円・注文できる・前の見本に柄が出る
    await pick(p, 'front', 1); await p.waitForTimeout(40);
    check('前だけ：合計 5,500円（税込）', (await totalText(p)).indexOf('5,500円') >= 0, true);
    check('前だけ：注文ボタンが押せる', await orderDisabled(p), false);
    check('前だけ：前の見本に柄が出る', await slotHas(p, 'front'), true);
    check('前だけ：後ろの見本には柄が出ない', await slotHas(p, 'back'), false);

    // 両方＝後ろにも柄02 → 7,700円
    await pick(p, 'back', 2); await p.waitForTimeout(40);
    check('両方：合計 7,700円（税込）', (await totalText(p)).indexOf('7,700円') >= 0, true);
    check('両方：後ろの見本にも柄が出る', await slotHas(p, 'back'), true);

    // 前を「なし」に戻す → 後ろだけ＝5,500円
    await pick(p, 'front', 0); await p.waitForTimeout(40);
    check('後ろだけ：合計 5,500円（税込）', (await totalText(p)).indexOf('5,500円') >= 0, true);
    check('後ろだけ：前の見本の柄は消える', await slotHas(p, 'front'), false);

    // 両方「なし」→ 注文できない
    await pick(p, 'back', 0); await p.waitForTimeout(40);
    check('両方なし：注文できない（ボタン無効）', await orderDisabled(p), true);

    await p.close();
  }
  {
    // 注文の送信：size・場所ごとの柄IDだけ送る（金額は送らない）。前=01・後ろ=なし
    const { p, posts } = await open();
    await pick(p, 'front', 1); await p.waitForTimeout(40);
    await p.evaluate(() => document.getElementById('cp-order').click());
    await p.waitForTimeout(120);
    check('注文：63c に1回 POST する', posts.length, 1);
    const body = posts[0] || {};
    check('注文：action は custom', body.action, 'custom');
    check('注文：size が入る', typeof body.size === 'string' && body.size.length > 0, true);
    check('注文：前=01・後ろ=空', [body.front, body.back], ['01', '']);
    check('注文：金額（amount/total/price）は送らない', ['amount', 'total', 'price'].some((k) => k in body), false);
    await p.close();
  }
  await b.close();
  console.log(ng ? '\nNG ' + ng + '件／' + (ok + ng) : '\nカスタムプリント注文ページ：全部 OK（' + ok + '件）');
  process.exit(ng ? 1 : 0);
})();
