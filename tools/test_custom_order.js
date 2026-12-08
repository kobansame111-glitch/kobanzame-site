#!/usr/bin/env node
/* カスタムプリント注文ページ（/custom/・S-1201-01）のテスト（Playwright・Chromium。ネットにもAIにもつながない）
 * 見る所（仕様書 v1.1 §9）：
 *   - 型（GOOD CATCH・ONE POINT・SIGNATURE・DOUBLE）→ 合計（税込）が 8,800円／6,050円／6,600円／8,800円
 *   - ONE POINT だけ左胸の柄を絵つきボタンでえらべる。自由な組み合わせの入口は無い。サイズは最後・はじめは未選択
 *   - スマホ：見本は上に止める（sticky）・合計とボタンは下に止める（fixed）
 *   - 注文で 63c に送るのは「size・型のID・（ONE POINT なら）柄のID」だけ（場所・金額は送らない＝サーバーが決める）
 *   - 選ぶと見本（SVG に柄）が変わる
 *   - 受付の開始（open_at・2026-12-07）：開始前はカウントダウン・注文ボタンは押せない／0 になったら押せる・紙吹雪／開始後の初回だけ紙吹雪
 *   - 受付の終了（close_at・2026-12-08）：終了時刻を過ぎたら開いたままでも押せなくなる・無理に押しても送らない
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
  'cfg.pop("close_at",None)  # 終了時刻の止めも下の別の節で見る（12/20 を過ぎてもこのテストが通るように）',
  'cfg.pop("open_at",None)  # 開始時刻の止めは下の別の節で見る（ここでは止めない）',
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
  const chooseBtn = (p, id) => p.evaluate((x) => document.querySelector('#cp-choose button[data-id="' + x + '"]').click(), id);
  const sizeClick = (p, i) => p.evaluate((x) => document.querySelectorAll('#cp-sizes button')[x].click(), i);
  {
    const { p } = await open();
    // はじめは先頭の型（GOOD CATCH＝左胸に HAND PICKED・背中に大きいサメ）・サイズはまだ
    check('はじめ：先頭の型 GOOD CATCH がえらばれ、合計 8,800円', [await p.evaluate(() => document.querySelector('#cp-presets button[aria-pressed=true]').dataset.id), (await totalText(p)).indexOf('8,800円') >= 0], ['good-catch', true]);
    check('はじめ：見本に左胸と背中の大きい柄が出る', [await slotHas(p, 'f_tr'), await slotHas(p, 'b_big'), await slotHas(p, 'f_big')], [true, true, false]);
    check('はじめ：サイズは何もえらばれていない・注文ボタンは押せる（押すとサイズを促す・2026-12-08）', [await p.evaluate(() => document.querySelectorAll('#cp-sizes button[aria-pressed=true]').length), await orderDisabled(p), (await p.evaluate(() => document.getElementById('cp-what').textContent)).indexOf('サイズをえらんでください') >= 0], [0, false, true]);
    await p.click('#cp-order'); await p.waitForTimeout(200);
    check('サイズなしで押す：送らずに「サイズをえらんでください」が出る', (await p.evaluate(() => document.getElementById('cp-msg').textContent)).indexOf('サイズをえらんでください') >= 0, true);
    await sizeClick(p, 1); await p.waitForTimeout(40);
    check('サイズをえらぶと注文ボタンが押せる', await orderDisabled(p), false);
    check('はじめ：柄のボタンは出ない（ONE POINT のときだけ）', await p.evaluate(() => document.getElementById('cp-choose-sec').hidden), true);
    check('見本は前と後ろを横に並べ、上に止めておく（sticky）', await p.evaluate(() => [document.querySelectorAll('#cp-preview .cp-garment').length, getComputedStyle(document.querySelector('.cp-stick')).position]), [2, 'sticky']);
    check('合計とお支払いのボタンは画面の下に止めておく（fixed）', await p.evaluate(() => getComputedStyle(document.getElementById('cp-bar')).position), 'fixed');
    check('型のカードに前後の小さい見本が入る', await p.evaluate(() => Array.from(document.querySelectorAll('#cp-presets button')).map((b) => b.querySelectorAll('.cp-mini svg').length)), [2, 2, 2, 2]);
    check('自由な組み合わせの入口・プルダウンは無い', await p.evaluate(() => [document.querySelector('#cp-presets button[data-id="free"]'), document.getElementById('cp-choose-sel'), document.querySelector('#cp-choose select')].every((x) => !x)), true);
    check('型のボタンに税込みの値段が出る', await p.evaluate(() => Array.from(document.querySelectorAll('#cp-presets button .cp-price')).map((x) => x.textContent)), ['8,800円（税込）', '6,050円（税込）', '6,600円（税込）', '8,800円（税込）']);
    check('プリントタグ：前の見本の首の奥（内側）に出る（外の背中には出ない）', await p.evaluate(() => { const g = document.getElementById('cp-tag'); return !!g && !!g.closest('svg').getAttribute('aria-label').match(/前/) && document.querySelectorAll('#cp-tag').length === 1; }), true);
    check('プリントタグ：サイズの欄はえらんだサイズ', await p.evaluate(() => [document.getElementById('cp-tag-size').textContent, document.querySelector('#cp-sizes button[aria-pressed=true]').textContent]).then((x) => x[0] === x[1]), true);
    check('画像の住所に版の印（?v=）が付く（古い画像がブラウザに残らない）', await p.evaluate(() => Array.from(document.querySelectorAll('#cp-preview image')).every((i) => /\?v=[0-9a-f]{8}$/.test(i.getAttribute('href')))), true);
    await presetClick(p, 'one-point'); await p.waitForTimeout(40);
    check('ONE POINT：6,050円・左胸だけ・はじめの柄は招き猫', [(await totalText(p)).indexOf('6,050円') >= 0, await slotHas(p, 'f_tr'), await slotHas(p, 'b_big'), await p.evaluate(() => document.querySelector('#cp-choose button[aria-pressed=true]').dataset.id)], [true, true, false, '04']);
    check('ONE POINT：柄は絵つきのボタン5つ', await p.evaluate(() => Array.from(document.querySelectorAll('#cp-choose button')).map((b) => b.dataset.id + (b.querySelector('img') ? '' : '!'))), ['04', '01', '02', '05', '03']);
    await chooseBtn(p, '02'); await p.waitForTimeout(40);
    check('ONE POINT：柄を変えると見本と下の欄が変わる（値段は同じ）', [await p.evaluate(() => document.querySelector('#cp-slot-f_tr image').getAttribute('href').split('?')[0]), (await p.evaluate(() => document.getElementById('cp-what').textContent)).indexOf('HAND PICKED') >= 0, (await totalText(p)).indexOf('6,050円') >= 0], ['/assets/custom/02.png', true, true]);
    await presetClick(p, 'signature'); await p.waitForTimeout(40);
    check('型 SIGNATURE：6,600円・前の真ん中だけ・柄のボタンは消える', [(await totalText(p)).indexOf('6,600円') >= 0, await slotHas(p, 'f_big'), await slotHas(p, 'f_tr'), await p.evaluate(() => document.getElementById('cp-choose-sec').hidden)], [true, true, false, true]);
    await presetClick(p, 'double'); await p.waitForTimeout(40);
    check('型 DOUBLE：8,800円・前の真ん中と後ろの左上', [(await totalText(p)).indexOf('8,800円') >= 0, await slotHas(p, 'f_big'), await slotHas(p, 'b_tl')], [true, true, true]);
    await p.evaluate(() => document.querySelector('.cp-garment[data-side="back"]').click()); await p.waitForTimeout(40);
    check('見本をタップすると大きく見られる', await p.evaluate(() => [document.getElementById('cp-zoom').hidden, !!document.querySelector('#cp-zoom-svg svg')]), [false, true]);
    await p.close();
  }
  {
    // 注文の送信：サイズ・型のID・（ONE POINT なら）柄のIDだけ送る（場所・金額は送らない）
    const { p, posts } = await open();
    await presetClick(p, 'one-point'); await p.waitForTimeout(40);
    await chooseBtn(p, '05'); await sizeClick(p, 2); await p.waitForTimeout(40);
    await p.evaluate(() => document.getElementById('cp-order').click());
    await p.waitForTimeout(120);
    check('注文：63c に1回 POST する', posts.length, 1);
    const body = posts[0] || {};
    check('注文：action は custom・型は one-point・柄は 05・サイズは L', [body.action, body.menu, body.design, body.size], ['custom', 'one-point', '05', 'L']);
    check('注文：場所（f_/b_）と金額（amount/total/price）は送らない', Object.keys(body).filter((k) => /^[fb]_/.test(k) || ['amount', 'total', 'price'].includes(k)), []);
    await p.close();
  }
  {
    const { p, posts } = await open();
    await presetClick(p, 'signature'); await p.waitForTimeout(40);
    await p.evaluate(() => { const b = document.getElementById('cp-order'); b.disabled = false; b.click(); }); await p.waitForTimeout(80);
    check('サイズをえらばずに無理に押しても送らない（知らせが出る）', [posts.length, (await p.evaluate(() => document.getElementById('cp-msg').textContent)).indexOf('サイズ') >= 0], [0, true]);
    await sizeClick(p, 0); await p.waitForTimeout(40);
    await p.evaluate(() => document.getElementById('cp-order').click()); await p.waitForTimeout(120);
    check('注文（決まった型）：型は signature・柄は空・サイズ S', [(posts[0] || {}).menu, (posts[0] || {}).design, (posts[0] || {}).size], ['signature', '', 'S']);
    await p.close();
  }
  {
    // Codex P1：注文を送って返事を待つ間は、型・サイズ・柄を変えても注文ボタンを再び押せるようにしない（2回目の POST を出さない）
    const { p, posts } = await open({ hold: true });
    await presetClick(p, 'one-point'); await sizeClick(p, 1); await p.waitForTimeout(40);
    await p.evaluate(() => document.getElementById('cp-order').click());
    await p.waitForTimeout(80);
    check('送信中：注文ボタンは無効・文字は「準備中…」', [await orderDisabled(p), await p.evaluate(() => document.getElementById('cp-order').textContent)], [true, '準備中…']);
    check('送信中：サイズ・型・柄のボタンもすべて無効', await p.evaluate(() => Array.prototype.every.call(document.querySelectorAll('#cp-sizes button, #cp-presets button, #cp-choose button'), (b) => b.disabled)), true);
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
    await sizeClick(p, 1); await p.waitForTimeout(40);
    await p.evaluate(() => document.getElementById('cp-order').click());
    await p.waitForTimeout(150);
    check('失敗後：サイズ・型のボタンが再び有効', await p.evaluate(() => Array.prototype.some.call(document.querySelectorAll('#cp-sizes button'), (b) => !b.disabled) && Array.prototype.some.call(document.querySelectorAll('#cp-presets button'), (b) => !b.disabled)), true);
    check('失敗後：注文ボタンも再び押せ、知らせが出る', [await orderDisabled(p), await p.evaluate(() => !document.getElementById('cp-msg').hidden)], [false, true]);
    await p.close();
  }
  {
    // Codex #222 P2：受付を止めている本番の /custom/（enabled=false・下の欄なし）でも、型をえらぶと見本が変わる（スクリプトが止まらない）
    const H2 = execFileSync('python3', ['-c', PYGEN.replace('cfg["enabled"]=True', 'cfg["enabled"]=False')], { cwd: root, encoding: 'utf8', maxBuffer: 8 << 20 });
    const p = await b.newPage({ viewport: { width: 390, height: 780 } });
    const errs = []; p.on('pageerror', (e) => errs.push(String(e)));
    await p.route('**/assets/custom/**', (r) => r.fulfill({ status: 200, contentType: 'image/png', body: PNG }));
    await p.setContent(H2, { waitUntil: 'load' }); await p.waitForTimeout(80);
    await p.evaluate(() => document.querySelector('#cp-presets button[data-id="signature"]').click()); await p.waitForTimeout(40);
    check('受付停止中：下の欄が無くてもエラーなし・型で見本が変わる', [errs.length, await slotHas(p, 'f_big'), await p.evaluate(() => !document.getElementById('cp-bar'))], [0, true, true]);
    await p.close();
  }
  {
    // Codex P2：サイズを変えたら、注文の中身の「サイズ ◯」も更新する（送る内容と一致）
    const { p, posts } = await open();
    await p.evaluate(() => { var s = document.querySelectorAll('#cp-sizes button'); s[s.length - 1].click(); }); await p.waitForTimeout(40);
    const sizeAfter = await p.evaluate(() => document.getElementById('cp-sumlines').innerHTML.split('<br>')[0]);
    const lastSize = await p.evaluate(() => { var s = document.querySelectorAll('#cp-sizes button'); return s[s.length - 1].textContent; });
    check('サイズを変えたら、注文の中身の「サイズ」表示も変わる', sizeAfter, 'サイズ ' + lastSize);
    await p.evaluate(() => document.getElementById('cp-order').click()); await p.waitForTimeout(120);
    check('表示しているサイズと、注文で送るサイズが同じ', (posts[0] || {}).size, lastSize);
    await p.close();
  }
  {
    // 受付の開始（open_at・2026-12-07）。本物に近い住所（https://kobanzame.test/custom/）で開く（localStorage を使えるように）
    const genAt = (iso, extra = '') => execFileSync('python3', ['-c', PYGEN.replace('cfg.pop("open_at",None)', 'cfg["open_at"]=' + JSON.stringify(iso) + ';cfg["confetti"]=True' + extra)], { cwd: root, encoding: 'utf8', maxBuffer: 8 << 20 });
    const iso = (ms) => new Date(ms).toISOString().replace(/\.\d+Z$/, 'Z');
    const openAt = async (ctx, html) => {
      const p = await ctx.newPage();
      const posts = [];
      await p.route('**/assets/custom/**', (r) => r.fulfill({ status: 200, contentType: 'image/png', body: PNG }));
      await p.route('https://kobanzame.test/custom/', (r) => r.fulfill({ status: 200, contentType: 'text/html; charset=utf-8', body: html }));
      await p.route('https://example.invalid/**', (r) => { if (r.request().method() === 'POST') posts.push(1); return r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ ok: true, url: 'https://example.invalid/pay' }) }); });
      await p.goto('https://kobanzame.test/custom/', { waitUntil: 'load' });
      return { p, posts };
    };
    const hasConfetti = (p) => p.evaluate(() => !!document.getElementById('cp-confetti'));
    const ctxOpt = { viewport: { width: 390, height: 780 } };
    {
      // 開始前（あと1日）：ロサンゼルスの時計の端末でも止まる（地域に左右されない）
      const ctx = await b.newContext({ ...ctxOpt, timezoneId: 'America/Los_Angeles' });
      const { p, posts } = await openAt(ctx, genAt(iso(Date.now() + 86400e3)));
      await p.waitForTimeout(300);
      check('開始前：カウントダウンの箱が出て、OPENS IN と時間が入る', await p.evaluate(() => [!document.getElementById('cp-cd').hidden, document.getElementById('cp-cd').textContent.indexOf('OPENS IN') >= 0, /\d+時間\d\d分\d\d秒/.test(document.getElementById('cp-cd-time').textContent)]), [true, true, true]);
      await sizeClick(p, 1); await p.waitForTimeout(40);
      check('開始前：サイズまでえらんでも注文ボタンは押せない・文字は「◯ から注文できます」', [await orderDisabled(p), (await p.evaluate(() => document.getElementById('cp-order').textContent)).replace(/\s/g, '').indexOf('から注文できます') >= 0], [true, true]);
      await presetClick(p, 'signature'); await p.waitForTimeout(40);
      check('開始前：型をえらぶと見本は変わる（見られるまま）', await slotHas(p, 'f_big'), true);
      await p.evaluate(() => { const x = document.getElementById('cp-order'); x.disabled = false; x.click(); }); await p.waitForTimeout(120);
      check('開始前：無理に押しても送らない（知らせが出る）', [posts.length, (await p.evaluate(() => document.getElementById('cp-msg').textContent)).indexOf('から注文できます') >= 0], [0, true]);
      check('開始前：紙吹雪は出ない', await hasConfetti(p), false);
      await ctx.close();
    }
    {
      // カウントダウン中に 0 になる：開き直さなくても押せるようになり、紙吹雪が1回出る
      const ctx = await b.newContext(ctxOpt);
      const { p } = await openAt(ctx, genAt(iso(Math.ceil((Date.now() + 3500) / 1000) * 1000)));
      await sizeClick(p, 1); await p.waitForTimeout(40);
      check('0 になる前：押せない', await orderDisabled(p), true);
      await p.waitForFunction(() => document.getElementById('cp-cd').classList.contains('is-open'), null, { timeout: 8000 });
      check('0 になった瞬間：待合室が NOW OPEN に切り替わる（「注文する ↓」が出る）', await p.evaluate(() => [getComputedStyle(document.querySelector('.cp-cd-now')).display !== 'none', getComputedStyle(document.getElementById('cp-cd-go')).display !== 'none', getComputedStyle(document.getElementById('cp-cd-time')).display]), [true, true, 'none']);
      await p.waitForFunction(() => document.getElementById('cp-cd').hidden, null, { timeout: 4000 });
      await p.waitForTimeout(300);
      check('0 になった瞬間：箱が消え、注文ボタンが押せる・文字はお支払いへ進む・紙吹雪が出る', [await orderDisabled(p), await p.evaluate(() => document.getElementById('cp-order').textContent), await hasConfetti(p)], [false, 'お支払いへ進む', true]);
      await p.waitForTimeout(3000);
      check('紙吹雪は3秒ほどで消える', await hasConfetti(p), false);
      await ctx.close();
    }
    {
      // 開始後に初めて開いた人：1回だけ紙吹雪。2回目は出ない
      const ctx = await b.newContext(ctxOpt);
      const html = genAt(iso(Date.now() - 60e3));
      const r1 = await openAt(ctx, html); await r1.p.waitForTimeout(400);
      check('開始後の初回：箱は出ない・紙吹雪が出る', [await r1.p.evaluate(() => !document.getElementById('cp-cd')), await hasConfetti(r1.p)], [true, true]);
      await sizeClick(r1.p, 1); await r1.p.waitForTimeout(40);
      check('開始後：注文ボタンが押せる', await orderDisabled(r1.p), false);
      await r1.p.close();
      const r2 = await openAt(ctx, html); await r2.p.waitForTimeout(1500);
      check('開始後の2回目：紙吹雪は出ない', await hasConfetti(r2.p), false);
      await ctx.close();
    }
    {
      const ctx = await b.newContext({ ...ctxOpt, reducedMotion: 'reduce' });
      const { p } = await openAt(ctx, genAt(iso(Date.now() - 60e3))); await p.waitForTimeout(1500);
      check('動きを減らす設定の人には紙吹雪を出さない', await hasConfetti(p), false);
      await ctx.close();
    }
    {
      const ctx = await b.newContext(ctxOpt);
      const { p } = await openAt(ctx, genAt(iso(Date.now() - 60e3), ';cfg["confetti"]=False')); await p.waitForTimeout(1500);
      check('confetti が false なら紙吹雪を出さない', await hasConfetti(p), false);
      await ctx.close();
    }
    {
      // 受付の終了（close_at・2026-12-08）：開いたまま終了時刻を過ぎたら、押せなくなり「受付は終了しました」になる。無理に押しても送らない
      const genClose = (closeIso) => genAt(iso(Date.now() - 60e3), ';cfg["confetti"]=False;cfg["close_at"]=' + JSON.stringify(closeIso));
      const ctx = await b.newContext(ctxOpt);
      const { p, posts } = await openAt(ctx, genClose(iso(Math.ceil((Date.now() + 3500) / 1000) * 1000)));
      await sizeClick(p, 1); await p.waitForTimeout(60);
      check('終了前：押せる・「期間限定｜受付は ◯ まで」の1行がある', [await orderDisabled(p), (await p.evaluate(() => document.getElementById('cp-close').textContent)).indexOf('期間限定｜受付は') === 0], [false, true]);
      await p.waitForFunction(() => document.getElementById('cp-order').disabled, null, { timeout: 8000 });
      check('終了の瞬間：開き直さなくても押せなくなる・文字は「受付は終了しました」・1行も「終了しました」に', [await orderDisabled(p), (await p.evaluate(() => document.getElementById('cp-order').textContent)).replace(/\s/g, ''), (await p.evaluate(() => document.getElementById('cp-close').textContent)).indexOf('で終了しました') >= 0], [true, '受付は終了しました', true]);
      await p.evaluate(() => { const x = document.getElementById('cp-order'); x.disabled = false; x.click(); }); await p.waitForTimeout(120);
      check('終了の後：無理に押しても送らない（知らせが出る）', [posts.length, (await p.evaluate(() => document.getElementById('cp-msg').textContent)).indexOf('終了しました') >= 0], [0, true]);
      await ctx.close();
    }
    {
      // 終了の後に開いた人：開始の演出（NOW OPEN・紙吹雪）を出さない（Codex #241 P2）。開始前に作ったページ（待合室あり）でも同じ
      const ctx = await b.newContext(ctxOpt);
      const html = execFileSync('python3', ['-c', PYGEN.replace('cfg.pop("open_at",None)', 'cfg["open_at"]=' + JSON.stringify(iso(Date.now() - 120e3)) + ';cfg["confetti"]=True;cfg["close_at"]=' + JSON.stringify(iso(Date.now() - 60e3))).replace('custom_page.build(w,h,f,"https://example.invalid/exec","テスト",cfg)', 'import datetime;custom_page.build(w,h,f,"https://example.invalid/exec","テスト",cfg,now=datetime.datetime.now(datetime.timezone.utc)-datetime.timedelta(seconds=600))')], { cwd: root, encoding: 'utf8', maxBuffer: 8 << 20 });
      const { p } = await openAt(ctx, html); await p.waitForTimeout(2000);
      check('終了の後に開く（開始前に作ったページ）：紙吹雪なし・NOW OPEN なし・押せない', [await hasConfetti(p), await p.evaluate(() => { const c = document.getElementById('cp-cd'); return !!c && c.classList.contains('is-open'); }), await orderDisabled(p)], [false, false, true]);
      await ctx.close();
    }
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
