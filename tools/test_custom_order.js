#!/usr/bin/env node
/* カスタムプリント注文ページ（/custom/・S-1201-01）のテスト（Playwright・Chromium。ネットにもAIにもつながない）
 * 見る所（仕様書 v1.1 §9）：
 *   - 型（GOOD CATCH・ONE POINT・SIGNATURE・DOUBLE）→ 合計（税込）が 8,800円／6,050円／6,600円／8,800円
 *   - ONE POINT だけ左胸の柄をプルダウンでえらべる。自由な組み合わせの入口は無い
 *   - 注文で 63c に送るのは「size・型のID・（ONE POINT なら）柄のID」だけ（場所・金額は送らない＝サーバーが決める）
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
  const presetClick = (p, id) => p.evaluate((x) => document.querySelector('#cp-presets button[data-id="' + x + '"]').click(), id);
  const chooseSel = (p, v) => p.evaluate((x) => { const s = document.getElementById('cp-choose-sel'); s.value = x; s.dispatchEvent(new Event('change')); }, v);
  {
    const { p } = await open();
    // はじめは先頭の型（GOOD CATCH＝左胸に HAND PICKED・背中に大きいサメ）
    check('はじめ：先頭の型 GOOD CATCH がえらばれ、合計 8,800円', [await p.evaluate(() => document.querySelector('#cp-presets button[aria-pressed=true]').dataset.id), (await totalText(p)).indexOf('8,800円') >= 0], ['good-catch', true]);
    check('はじめ：見本に左胸と背中の大きい柄が出る', [await slotHas(p, 'f_tr'), await slotHas(p, 'b_big'), await slotHas(p, 'f_big')], [true, true, false]);
    check('プリントタグ：前の見本の首の奥（内側）に出る（外の背中には出ない）', await p.evaluate(() => { const g = document.getElementById('cp-tag'); return !!g && !!g.closest('svg').getAttribute('aria-label').match(/前/) && document.querySelectorAll('#cp-tag').length === 1; }), true);
    await p.evaluate(() => { var s = document.querySelectorAll('#cp-sizes button'); s[2].click(); }); await p.waitForTimeout(40);
    check('プリントタグ：サイズの欄はえらんだサイズ', await p.evaluate(() => [document.getElementById('cp-tag-size').textContent, document.querySelectorAll('#cp-sizes button')[2].textContent]).then((x) => x[0] === x[1]), true);
    check('プリントタグ：えらんだ柄の一覧にも出る', await p.evaluate(() => Array.from(document.querySelectorAll('#cp-chosen figcaption')).some((f) => f.textContent.indexOf('プリントタグ') >= 0)), true);
    check('はじめ：注文ボタンが押せる・柄のプルダウンは出ない', [await orderDisabled(p), await p.evaluate(() => document.getElementById('cp-choose').hidden)], [false, true]);
    check('自由な組み合わせの入口は無い（型だけ）', await p.evaluate(() => [document.querySelector('#cp-presets button[data-id="free"]'), document.getElementById('cp-free')].every((x) => !x)), true);
    check('型のボタンに税込みの値段が出る', await p.evaluate(() => Array.from(document.querySelectorAll('#cp-presets button .cp-price')).map((x) => x.textContent)), ['8,800円（税込）', '6,050円（税込）', '6,600円（税込）', '8,800円（税込）']);
    await presetClick(p, 'one-point'); await p.waitForTimeout(40);
    check('ONE POINT：6,050円・左胸だけ・はじめの柄は招き猫', [(await totalText(p)).indexOf('6,050円') >= 0, await slotHas(p, 'f_tr'), await slotHas(p, 'b_big'), await p.evaluate(() => document.getElementById('cp-choose-sel').value)], [true, true, false, '04']);
    check('ONE POINT：プルダウンに5つの柄', await p.evaluate(() => Array.from(document.querySelectorAll('#cp-choose-sel option')).map((o) => o.value)), ['04', '01', '02', '05', '03']);
    await chooseSel(p, '02'); await p.waitForTimeout(40);
    check('ONE POINT：柄を変えると見本と合計欄が変わる（値段は同じ）', [await p.evaluate(() => document.querySelector('#cp-slot-f_tr image').getAttribute('href')), (await p.evaluate(() => document.getElementById('cp-sumlines').textContent)).indexOf('HAND PICKED') >= 0, (await totalText(p)).indexOf('6,050円') >= 0], ['/assets/custom/02.png', true, true]);
    await presetClick(p, 'signature'); await p.waitForTimeout(40);
    check('型 SIGNATURE：6,600円・前の真ん中だけ・プルダウンは消える', [(await totalText(p)).indexOf('6,600円') >= 0, await slotHas(p, 'f_big'), await slotHas(p, 'f_tr'), await p.evaluate(() => document.getElementById('cp-choose').hidden)], [true, true, false, true]);
    await presetClick(p, 'double'); await p.waitForTimeout(40);
    check('型 DOUBLE：8,800円・前の真ん中と後ろの左上', [(await totalText(p)).indexOf('8,800円') >= 0, await slotHas(p, 'f_big'), await slotHas(p, 'b_tl')], [true, true, true]);
    await p.close();
  }
  {
    // 注文の送信：サイズ・型のID・（ONE POINT なら）柄のIDだけ送る（場所・金額は送らない）
    const { p, posts } = await open();
    await presetClick(p, 'one-point'); await p.waitForTimeout(40);
    await chooseSel(p, '05'); await p.waitForTimeout(40);
    await p.evaluate(() => document.getElementById('cp-order').click());
    await p.waitForTimeout(120);
    check('注文：63c に1回 POST する', posts.length, 1);
    const body = posts[0] || {};
    check('注文：action は custom・型は one-point・柄は 05', [body.action, body.menu, body.design], ['custom', 'one-point', '05']);
    check('注文：size が入る', typeof body.size === 'string' && body.size.length > 0, true);
    check('注文：場所（f_/b_）と金額（amount/total/price）は送らない', Object.keys(body).filter((k) => /^[fb]_/.test(k) || ['amount', 'total', 'price'].includes(k)), []);
    await p.close();
  }
  {
    const { p, posts } = await open();
    await presetClick(p, 'signature'); await p.waitForTimeout(40);
    await p.evaluate(() => document.getElementById('cp-order').click()); await p.waitForTimeout(120);
    check('注文（決まった型）：型は signature・柄は空', [(posts[0] || {}).menu, (posts[0] || {}).design], ['signature', '']);
    await p.close();
  }
  {
    // Codex P1：注文を送って返事を待つ間は、型・サイズを変えても注文ボタンを再び押せるようにしない（2回目の POST を出さない）
    const { p, posts } = await open({ hold: true });
    await presetClick(p, 'one-point'); await p.waitForTimeout(40);
    await p.evaluate(() => document.getElementById('cp-order').click());
    await p.waitForTimeout(80);
    check('送信中：注文ボタンは無効・文字は「準備中…」', [await orderDisabled(p), await p.evaluate(() => document.getElementById('cp-order').textContent)], [true, '準備中…']);
    check('送信中：サイズの選択ボタンも無効', await p.evaluate(() => Array.prototype.every.call(document.querySelectorAll('#cp-sizes button'), (b) => b.disabled)), true);
    check('送信中：型のボタンと柄のプルダウンも無効', await p.evaluate(() => Array.prototype.every.call(document.querySelectorAll('#cp-presets button, #cp-choose select'), (b) => b.disabled)), true);
    await presetClick(p, 'double'); await p.waitForTimeout(40);
    check('送信中に型を押しても選択は変わらない（後ろの見本は出ない）', await slotHas(p, 'b_tl'), false);
    check('送信中に型を変えても、注文ボタンは再び押せない', await orderDisabled(p), true);
    await p.evaluate(() => { document.getElementById('cp-order').disabled = false; document.getElementById('cp-order').click(); });   // 無理に押された時も、入口で止める
    await p.waitForTimeout(120);
    check('送信中は POST が1回だけ（重ねて送らない）', posts.length, 1);
    await p.close();
  }
  {
    // 失敗の返事が来たら、選択ボタンも注文ボタンも元に戻る（もう一度選び直して注文できる）
    const { p } = await open({ failPost: true });
    await p.evaluate(() => document.getElementById('cp-order').click());
    await p.waitForTimeout(150);
    check('失敗後：サイズの選択ボタンが再び有効', await p.evaluate(() => Array.prototype.some.call(document.querySelectorAll('#cp-sizes button'), (b) => !b.disabled)), true);
    check('失敗後：型のボタンが再び有効', await p.evaluate(() => Array.prototype.some.call(document.querySelectorAll('#cp-presets button'), (b) => !b.disabled)), true);
    check('失敗後：型が選ばれていれば注文ボタンも再び押せる', await orderDisabled(p), false);
    await p.close();
  }
  {
    // 失敗の返事が来たら、注文ボタンが元に戻る（もう一度押せる）
    const { p } = await open();
    await p.route('https://example.invalid/**', (r) => r.request().method() === 'POST' ? r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ ok: false, code: 'error' }) }) : r.fulfill({ status: 200, body: '' }));
    await p.evaluate(() => document.getElementById('cp-order').click());
    await p.waitForTimeout(150);
    check('失敗の返事：注文ボタンが元に戻り（有効・元の文字）、もう一度押せる', [await orderDisabled(p), await p.evaluate(() => document.getElementById('cp-order').textContent)], [false, 'お支払いへ進む']);
    await p.close();
  }
  {
    // Codex P2：サイズを変えたら、合計欄の「サイズ ◯」も更新する（送る内容と一致）
    const { p, posts } = await open();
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
