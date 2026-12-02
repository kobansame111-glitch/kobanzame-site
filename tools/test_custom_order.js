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
  const open = async (opt = {}) => {
    const p = await b.newPage({ viewport: { width: 390, height: 780 } });
    const posts = [];
    await p.route('**/assets/custom/**', (r) => r.fulfill({ status: 200, contentType: 'image/png', body: PNG }));
    await p.route('https://example.invalid/**', (r) => {
      if (r.request().method() === 'POST') { posts.push(JSON.parse(r.request().postData() || '{}')); if (opt.hold) return; /* 返事を返さない＝送信中 */ if (opt.failPost) return r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ ok: false, code: 'full' }) }); return r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ ok: true, url: 'https://example.invalid/pay' }) }); }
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
  {
    // Codex P1：注文を送って返事を待つ間は、柄・サイズを変えても注文ボタンを再び押せるようにしない（2回目の POST を出さない）
    const { p, posts } = await open({ hold: true });
    await pick(p, 'front', 1); await p.waitForTimeout(40);
    await p.evaluate(() => document.getElementById('cp-order').click());
    await p.waitForTimeout(80);
    check('送信中：注文ボタンは無効・文字は「準備中…」', [await orderDisabled(p), await p.evaluate(() => document.getElementById('cp-order').textContent)], [true, '準備中…']);
    // Codex P1：送信中は、サイズ・柄の選択ボタンもすべて無効にする（送った内容と画面がずれない）
    check('送信中：サイズの選択ボタンも無効', await p.evaluate(() => Array.prototype.every.call(document.querySelectorAll('#cp-sizes button'), (b) => b.disabled)), true);
    check('送信中：柄の選択ボタンも無効', await p.evaluate(() => Array.prototype.every.call(document.querySelectorAll('[id^="cp-designs-"] button'), (b) => b.disabled)), true);
    await pick(p, 'back', 2); await p.waitForTimeout(40);
    check('送信中に柄を押しても選択は変わらない（後ろの見本は出ない）', await slotHas(p, 'back'), false);
    check('送信中に柄を変えても、注文ボタンは再び押せない', await orderDisabled(p), true);
    await p.evaluate(() => { document.getElementById('cp-order').disabled = false; document.getElementById('cp-order').click(); });   // 無理に押された時も、入口で止める
    await p.waitForTimeout(120);
    check('送信中は POST が1回だけ（重ねて送らない）', posts.length, 1);
    await p.close();
  }
  {
    // 失敗の返事が来たら、選択ボタンも注文ボタンも元に戻る（もう一度選び直して注文できる）
    const { p } = await open({ failPost: true });
    await pick(p, 'front', 1); await p.waitForTimeout(40);
    await p.evaluate(() => document.getElementById('cp-order').click());
    await p.waitForTimeout(150);
    check('失敗後：サイズの選択ボタンが再び有効', await p.evaluate(() => Array.prototype.some.call(document.querySelectorAll('#cp-sizes button'), (b) => !b.disabled)), true);
    check('失敗後：柄の選択ボタンが再び有効', await p.evaluate(() => Array.prototype.some.call(document.querySelectorAll('[id^="cp-designs-"] button'), (b) => !b.disabled)), true);
    check('失敗後：場所が選ばれていれば注文ボタンも再び押せる', await orderDisabled(p), false);
    await p.close();
  }
  {
    // 失敗の返事が来たら、注文ボタンが元に戻る（もう一度押せる）
    const { p } = await open();
    await p.route('https://example.invalid/**', (r) => r.request().method() === 'POST' ? r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ ok: false, code: 'error' }) }) : r.fulfill({ status: 200, body: '' }));
    await pick(p, 'front', 1); await p.waitForTimeout(40);
    await p.evaluate(() => document.getElementById('cp-order').click());
    await p.waitForTimeout(150);
    check('失敗の返事：注文ボタンが元に戻り（有効・元の文字）、もう一度押せる', [await orderDisabled(p), await p.evaluate(() => document.getElementById('cp-order').textContent)], [false, 'お支払いへ進む']);
    await p.close();
  }
  {
    // Codex P2：サイズを変えたら、合計欄の「サイズ ◯」も更新する（送る内容と一致）
    const { p, posts } = await open();
    await pick(p, 'front', 1); await p.waitForTimeout(40);
    await p.evaluate(() => { var s = document.querySelectorAll('#cp-sizes button'); s[s.length - 1].click(); }); await p.waitForTimeout(40);
    const sizeAfter = await p.evaluate(() => document.getElementById('cp-sumlines').innerHTML.split('<br>')[0]);
    const lastSize = await p.evaluate(() => { var s = document.querySelectorAll('#cp-sizes button'); return s[s.length - 1].textContent; });
    check('サイズを変えたら、合計欄の「サイズ」表示も変わる', sizeAfter, 'サイズ ' + lastSize);
    await p.evaluate(() => document.getElementById('cp-order').click()); await p.waitForTimeout(120);
    check('合計欄に出ているサイズと、注文で送るサイズが同じ', (posts[0] || {}).size, lastSize);
    await p.close();
  }
  {
    // Codex：設定の変更で作り直す（build-site.yml の paths）／公開ファイルに個人名を書かない
    const fs = require('fs');
    const wf = fs.readFileSync(path.join(root, '.github/workflows/build-site.yml'), 'utf8');
    check('build-site.yml の paths に data/custom.json と tools/custom_page.py が入っている', [/-\s*'data\/custom\.json'/.test(wf), /-\s*'tools\/custom_page\.py'/.test(wf)], [true, true]);
    // 公開リポジトリのテストに、検査したい名前そのものは書かない。検査語は非公開の環境変数 KZ_FORBIDDEN_WORDS（カンマ区切り）から読む。
    // 未設定の時は、名前を使わない形の検査（「Project「…」」の書き方・「…さんの言葉」の書き方）だけを行い、語の検査は見送る旨を表示する。
    const files = ['tools/custom_page.py', 'data/custom.json', 'tools/test_custom_order.js'];
    const pubs = files.map((f) => [f, fs.readFileSync(path.join(root, f), 'utf8')]);
    const words = String(process.env.KZ_FORBIDDEN_WORDS || '').split(',').map((x) => x.trim()).filter(Boolean);
    const generic = [/Project「/, /さんの言葉/];
    check('公開ファイルに、非公開の Project 名の書き方・個人の指示の書き方がない（名前を使わない形の検査）', pubs.filter(([f, t]) => f !== 'tools/test_custom_order.js' && generic.some((re) => re.test(t))).map(([f]) => f), []);
    if (words.length) {
      check('公開ファイル（設定・生成モジュール・このテスト）に、非公開の環境変数で渡した語が1つもない', pubs.filter(([f, t]) => words.some((w) => t.includes(w))).map(([f]) => f), []);
    } else {
      console.log('  -- 語の検査は見送り（KZ_FORBIDDEN_WORDS が未設定。非公開の環境で設定して実行すると、語の検査も行う）');
    }
  }
  await b.close();
  console.log(ng ? '\nNG ' + ng + '件／' + (ok + ng) : '\nカスタムプリント注文ページ：全部 OK（' + ok + '件）');
  process.exit(ng ? 1 : 0);
})();
