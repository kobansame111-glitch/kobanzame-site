#!/usr/bin/env node
/* 購入ボタンの待ちの表示と温めのテスト（S-1130-05）
 * 使い方：node tools/test_cart_wait_warm.js [build_site.py の場所]（NG が1つでもあれば終了コード1）
 * tools/build_site.py の CART_T（準備中…・長い案内）と CART_JS_BODY（購入ボタンの JS）を取り出して、
 * スマホ幅（375px）の実ブラウザ（Playwright・Chromium）で動かす。AI にもネットにもつながない（お金はかからない）。
 *   ① 固定バーの購入ボタンは、押した後「準備中…」だけ（1行・高さが変わらない）。長い案内は黒い案内の1か所だけで、画面の中に出る
 *   ② 温め（?r=warm）：見えている間は90秒ごと・見えなくなったら止め・戻ったらすぐ1回・同じタブで重ねない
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

// ---- ソースから取り出す ----
const bodyM = src.match(/CART_JS_BODY = r'''([\s\S]*?)'''/);
if (!bodyM) { console.log('NG CART_JS_BODY が見つからない'); process.exit(1); }
const BODY = bodyM[1];
const cartT = src.slice(src.indexOf('CART_T = {'), src.indexOf('CART_JS_BODY'));   // 商品ページの 'prep'（準備中（まもなく…））と取り違えない
const first = (k) => { const m = cartT.match(new RegExp("'" + k + "': '([^']*)'")); return m ? m[1] : ''; };   // CART_T は ja が先
const tj = () => { const t = {}; ['prep', 'waitmsg', 'fail1', 'sold1', 'busy', 'fail'].forEach((k) => { t[k] = first(k); }); return t; };
const T = tj();

// ---- 文の確認（ソースの形）----
console.log('[ソースの形]');
check('購入ボタンの待ちの文字は短い（準備中…）・長い案内は waitmsg に', [T.prep, T.prep.length <= 8, /準備しています/.test(T.waitmsg), /10〜20秒/.test(T.waitmsg), /まだお支払いは完了していません/.test(T.waitmsg)], ['準備中…', true, true, true, true]);
check('英語ページも同じ作り（prep が短い・waitmsg に長い案内）', (() => { const ps = [...cartT.matchAll(/'prep': '([^']*)'/g)].map((m) => m[1]); const ws = [...cartT.matchAll(/'waitmsg': '([^']*)'/g)].map((m) => m[1]); return [ps.length === 2 && ps[1].length <= 12, ws.length === 2 && /not been charged/.test(ws[1])]; })(), [true, true]);
check('購入ボタンの JS が長い文（T.wait）をボタンに入れていない（T.prep を使う）', [/T\.wait\b/.test(BODY), /x\.textContent=T\.prep/.test(BODY)], [false, true]);

// ---- 実ブラウザ ----
const buildPage = () => {
  const head = 'var EP="https://example.invalid/exec",V=true,L="ja",T=' + JSON.stringify(T) + ',K="kzcart1",MAX=10,CU="/cart/";';
  const js = '(function(){' + head + BODY.replace(/<\/script>\s*$/, '');
  const css = '*{box-sizing:border-box;margin:0;padding:0}body{font:16px/1.6 sans-serif;padding-bottom:90px}.btn{display:inline-block;padding:12px 16px;border:1px solid #333;text-align:center;text-decoration:none;color:#000;background:#d4af37}'
    + '.bar{position:fixed;left:0;right:0;bottom:0;z-index:30;background:#fff;border-top:1px solid #d4af37;padding:10px 16px;display:flex;align-items:center;gap:12px}.bar b{font-size:19px;white-space:nowrap}.bar .btn{min-height:48px;flex:1}'
    + '.buyc[aria-busy=true]{opacity:.65;cursor:wait;pointer-events:none;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.buymsg[hidden]{display:none}';
  return '<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><style>' + css + '</style><body>'
    + '<div style="height:1200px"><a class="btn buyc" data-sku="K1" href="#">購入手続きへ</a><p class="buymsg" hidden></p></div>'
    + '<div class="bar"><b>¥16,800</b><a class="btn buyc" data-sku="K1" href="#">購入手続きへ</a></div>'
    + '<script>' + js + '</script>';
};

(async () => {
  const b = await chromium.launch();
  const open = async (opt = {}) => {
    const p = await b.newPage({ viewport: { width: 375, height: 700 } });
    const n = { warm: 0, warms: 0, post: 0 };   // warm＝定期温め（?r=warm）／warms＝品番つき温め（&sku=）を別に数える
    const logs = [];
    p.on('console', (m) => { try { logs.push(m.text()); } catch (e) {} });
    await p.route('https://example.invalid/**', (r) => {
      if (r.request().method() === 'POST') { n.post++; /* 返事を返さない＝待ちの途中のまま */ return; }
      const isSku = /[?&]sku=/.test(r.request().url());
      if (isSku) n.warms++; else n.warm++;
      if (opt.failWarm && isSku) return r.abort();   /* 品番つき温めだけ通信失敗させる（Codex #190） */
      if (opt.hold) return;   /* 返事を返さない＝前の GET の返事を待っている最中 */
      r.fulfill({ status: 200, body: '{}' });
    });
    await p.route('http://t.test/', (r) => r.fulfill({ status: 200, contentType: 'text/html', body: buildPage() }));
    await p.clock.install();
    if (opt.prevAgoMs !== undefined) await p.addInitScript((ago) => { try { sessionStorage.setItem('kzwarm', String(Date.now() - ago)); } catch (e) {} }, opt.prevAgoMs);   // 直前に温めた記録があるタブ
    await p.goto('http://t.test/');
    await p.waitForTimeout(150);
    return { p, n, logs };
  };

  console.log('[① 固定バーの購入ボタン]');
  {
    const { p } = await open();
    const idle = await p.evaluate(() => Math.round(document.querySelector('.bar .buyc').getBoundingClientRect().height));
    await p.click('.bar .buyc');
    await p.waitForTimeout(100);
    const i = await p.evaluate(() => {
      const a = document.querySelector('.bar .buyc'), r = document.createRange(); r.selectNodeContents(a);
      const wn = document.querySelector('[role=status]'), w = wn.getBoundingClientRect(), bar = document.querySelector('.bar').getBoundingClientRect();
      return { text: a.textContent, lines: r.getClientRects().length, h: Math.round(a.getBoundingClientRect().height), wn: wn.textContent, wnHidden: wn.hidden, inView: w.top >= 0 && w.bottom <= innerHeight, aboveBar: Math.round(w.bottom) <= Math.round(bar.top), msgHidden: document.querySelector('.buymsg').hidden, top: document.querySelectorAll('.buyc')[0].textContent };
    });
    check('押した後の固定バーのボタンは「準備中…」だけ', i.text, '準備中…');
    check('1行で、押す前と高さが変わらない（折り返さない）', [i.lines, i.h === idle], [1, true]);
    check('長い案内（準備しています／10〜20秒ほど／まだお支払いは完了していません）は黒い案内にある', i.wn, T.waitmsg);
    check('黒い案内は画面の中に見え、固定バーのすぐ上にある', [i.wnHidden, i.inView, i.aboveBar], [false, true, true]);
    check('長い案内は1か所だけ（上のボタンの近くの文には出さない・上のボタンも「準備中…」だけ）', [i.msgHidden, i.top], [true, '準備中…']);
    await p.close();
  }
  {
    const { p } = await open();
    await p.evaluate(() => window.scrollTo(0, 0));
    await p.click('.buyc >> nth=0');
    await p.waitForTimeout(100);
    const t = await p.evaluate(() => { const wn = document.querySelector('[role=status]'), r = wn.getBoundingClientRect(); return { hidden: wn.hidden, inView: r.top >= 0 && r.bottom <= innerHeight }; });
    check('上のボタンから押しても、黒い案内が画面の中に出る', [t.hidden, t.inView], [false, true]);
    await p.close();
  }

  console.log('[② 温め（?r=warm）]');
  {
    const { p, n } = await open();
    const vis = (v) => p.evaluate((v) => { Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => v }); document.dispatchEvent(new Event('visibilitychange')); }, v);
    const tick = async (ms) => { await p.clock.runFor(ms); await p.waitForTimeout(80); };
    check('ページを開いた時に1回', n.warm, 1);
    await tick(90000);
    check('90秒たったら2回目', n.warm, 2);
    await tick(90000);
    check('見えている間は90秒ごとにくり返す（3回目）', n.warm, 3);
    await vis('hidden');
    await tick(300000);
    check('見えなくなったら止まる（5分たっても増えない）', n.warm, 3);
    await vis('visible'); await p.waitForTimeout(80);
    check('戻ったらすぐ1回', n.warm, 4);
    await vis('hidden'); await vis('visible'); await p.waitForTimeout(80);
    check('すぐ見え隠れしても重ねない（sessionStorage の90秒の間隔）', n.warm, 4);
    await tick(90000);
    check('戻った後も90秒ごとにくり返す', n.warm, 5);
    for (let k = 0; k < 5; k++) { await vis('hidden'); await vis('visible'); }
    await tick(90000);
    check('見え隠れを5回くり返しても、90秒に1回だけ（時計は1本）', n.warm, 6);
    await p.close();
  }

  console.log('[S-1130-06 温めの直し]');
  {
    // ① 押す直前（mousedown・touchstart）の温め：イベントが引数に入って NaN にならない。前回の温めから91秒たった状態で touchstart → GET が1回
    const { p, n } = await open();
    await p.evaluate(() => { Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'hidden' }); document.dispatchEvent(new Event('visibilitychange')); });   // 定期の時計を止めて、押す直前の温めだけを見る
    await p.clock.runFor(91000); await p.waitForTimeout(80);
    check('（前提）見えない間は定期の温めが動かない・開いた時の1回のまま', n.warm, 1);
    await p.dispatchEvent('.bar .buyc', 'touchstart');
    await p.waitForTimeout(100);
    check('前回の温めから91秒たった状態で touchstart → GET が1回', n.warms, 2);
    await p.dispatchEvent('.bar .buyc', 'touchstart'); await p.dispatchEvent('.bar .buyc', 'mousedown');
    await p.waitForTimeout(100);
    check('すぐ続けて touchstart・mousedown しても重ならない（90秒の間隔・返事待ちの間は送らない）', n.warms, 2);
    await p.clock.runFor(91000); await p.waitForTimeout(80);
    await p.dispatchEvent('.bar .buyc', 'mousedown');
    await p.waitForTimeout(100);
    check('さらに91秒たって mousedown → GET が1回（mousedown も同じ）', n.warms, 3);
    await p.close();
  }
  for (const ago of [0, 1000, 30000, 80000]) {
    // ② 直前に温めた記録があるタブでも、定期の温めの間が100秒を超えない（固定の90秒の時計の起点とずれて約180秒空かない）
    const { p, n } = await open({ prevAgoMs: ago });
    const times = [0]; let last = n.warm, t = 0;   // 前回の温め（記録）の時刻を 0 として、GET が出た時刻を集める
    t = ago;   // ページを開いた時刻は、前回の温めから ago ミリ秒後
    for (let k = 0; k < 60; k++) { await p.clock.runFor(5000); t += 5000; await p.waitForTimeout(20); if (n.warm > last) { times.push(t); last = n.warm; } }
    const gaps = times.slice(1).map((x, i) => x - times[i]);
    check('前回の温めの記録が ' + ago / 1000 + ' 秒前のタブ：300秒の間、温めの間が100秒を超えない（GET ' + (times.length - 1) + '回）', [times.length - 1 >= 3, Math.max(...gaps) <= 100000], [true, true]);
    await p.close();
  }
  {
    // ③ 前の GET の返事を待っている間は、重ねて送らない（30秒で打ち切って、次の時刻に出す）
    const { p, n } = await open({ hold: true });
    check('（前提）開いた時の GET は返事が来ない', n.warm, 1);
    await p.clock.runFor(10000); await p.waitForTimeout(50);
    await p.dispatchEvent('.bar .buyc', 'touchstart'); await p.dispatchEvent('.bar .buyc', 'mousedown');
    await p.waitForTimeout(80);
    check('返事を待っている最中（10秒後）に touchstart・mousedown しても重ねて送らない', n.warm, 1);
    await p.clock.runFor(75000); await p.waitForTimeout(80);   // 85秒まで進める（返事待ちは30秒で打ち切り済み・まだ90秒たっていない）
    check('打ち切り後も、前回の温めから90秒たつまでは送らない', n.warm, 1);
    await p.clock.runFor(10000); await p.waitForTimeout(80);
    check('打ち切り後、前回の温めから90秒たったら次の1回', n.warm, 2);
    await p.close();
  }
  console.log('[S-1130-07 品番つき温めの失敗ログ（Codex #190）]');
  {
    const { p, logs } = await open({ failWarm: true });   // 品番つき温め（?r=warm&sku=）の通信を失敗させる
    await p.waitForTimeout(150);   // 開いた時の warms(K1) が失敗する
    check('品番つき温めが失敗したら console に理由を残す（握りつぶさない）', logs.some((t) => /\[warm\]/.test(t) && /K1/.test(t)), true);
    const before = logs.length;
    await p.click('.bar .buyc');   // 温めが失敗していても購入は進む
    await p.waitForTimeout(100);
    const txt = await p.evaluate(() => document.querySelector('.bar .buyc').textContent);
    check('温めが失敗しても購入ボタンは押せる（準備中…になる）', txt, '準備中…');
    await p.close();
  }
  await b.close();
  console.log(ng ? 'NG ' + ng + '件／' + (ok + ng) : '購入ボタンの待ちと温め：全部 OK（' + ok + '件）');
  process.exit(ng ? 1 : 0);
})();
