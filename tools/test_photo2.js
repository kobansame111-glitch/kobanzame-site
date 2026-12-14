#!/usr/bin/env node
/* 2枚目以降の写真が見えた印（photo2）のテスト（2026-12-14）
 * 使い方：node tools/test_photo2.js [build_site.py の場所]（NG が1つでもあれば終了コード1）
 * tools/build_site.py の TRACK_JS を取り出して、実ブラウザ（Playwright・Chromium）で動かす。本物のサイト・計測の受け口にはつながない（受け口は、このテストの中の偽物）。お金はかからない。
 *   ① スマホ：開いただけでは送らない／横にめくって2枚目が見えたら photo2 を1回／もっとめくっても・戻っても増えない
 *   ② PC（2列）：開いた時にもう見えている2枚目では送らない／下へスクロールして3枚目以降が見えたら1回
 *   ③ 写真が1枚だけの商品ページ・?nolog=1 の端末では送らない
 *   ④ 拡大表示で2枚目以降へ進んだ時（window.kzPhoto2）も1回だけ・すでに送っていれば増えない
 *   ⑤ 日本語・英語・足した言語（th・zh-tw）のページも、同じ動き（lang の値だけが違う）
 *   ⑥ ソースの形：拡大表示の show() が kzPhoto2 を呼ぶ・受け口（GAS）は触らない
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

const m = src.match(/TRACK_JS = """([\s\S]*?)"""/);
if (!m) { console.log('NG TRACK_JS が見つからない'); process.exit(1); }
// Python の通常の文字列なので、\\ は \ になる（build_site.py が書き出す形に合わせる）
const TRACK = m[1].replace(/\\\\/g, '\\').replace('__URL__', 'https://example.invalid/exec');

const UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36';
const UA_M = 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1';
const CSS = '.gal{display:flex;gap:8px;overflow-x:auto;scroll-snap-type:x mandatory;margin:0;padding:0;scrollbar-width:none}.gal img{flex:0 0 86%;aspect-ratio:4/5;object-fit:cover;background:#ccc;scroll-snap-align:center}.gal.one img{flex-basis:100%}'
  + '@media(min-width:900px){.gal{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));overflow:visible}.gal img{width:100%}.gal.one{grid-template-columns:minmax(0,1fr)}}';
const IMG = 'data:image/svg+xml;utf8,' + encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="400" height="500"><rect width="400" height="500" fill="#999"/></svg>');
const page = (lang, n) => '<!doctype html><html lang="' + lang + '"><head><meta charset=utf-8><style>' + CSS + '</style>' + TRACK + '</head><body>'
  + '<div class="sku">ITEM NO. K11541</div><div class="gal' + (n === 1 ? ' one' : '') + '" id="gal">' + Array.from({ length: n }, (_, i) => '<img src="' + IMG + '" alt="p' + (i + 1) + '">').join('') + '</div><div style="height:3000px"></div></body></html>';

(async () => {
  const b = await chromium.launch();
  const open = async (o) => {
    const ctx = await b.newContext({ userAgent: o.ua || UA, viewport: o.viewport });
    await ctx.addInitScript(() => { Object.defineProperty(navigator, 'webdriver', { get: () => false }); });
    const p = await ctx.newPage();
    const posts = [];
    await p.route('https://example.invalid/**', (r) => { try { const d = r.request().postData(); if (d) posts.push(JSON.parse(d)); } catch (e) { posts.push('bad'); } return r.fulfill({ status: 200, body: '' }); });
    await p.route('https://kobanzame-kawagoe.com/**', (r) => r.fulfill({ contentType: 'text/html', body: page(o.lang || 'ja', o.n || 4) }));
    await p.goto('https://kobanzame-kawagoe.com/journal/k11541/' + (o.q || ''));
    await p.waitForTimeout(400);
    return { p, ctx, posts, p2: () => posts.filter((x) => x && x.btn === 'photo2') };
  };
  const swipe = async (o, i) => { await o.p.evaluate((i) => { const g = document.getElementById('gal'); g.scrollTo({ left: g.children[i].offsetLeft - 8 }); }, i); await o.p.waitForTimeout(500); };

  console.log('[① スマホ]');
  let o = await open({ viewport: { width: 390, height: 800 }, ua: UA_M });
  check('開いただけでは photo2 を送らない（pv は送る）', [o.p2().length, o.posts.some((x) => x.t === 'pv')], [0, true]);
  await swipe(o, 1);
  check('横にめくって2枚目が見えたら photo2 を1回', o.p2().length, 1);
  const e = o.p2()[0];
  check('送る中身：t=click・btn=photo2・品番・パス・lang・端末（個人を見分ける物なし）', [e.t, e.btn, e.sku, e.p, e.lang, e.dev, Object.keys(e).sort()], ['click', 'photo2', 'K11541', '/journal/k11541/', 'ja', 'm', ['btn', 'dev', 'lang', 'p', 'ref', 'sku', 't']]);
  await swipe(o, 2); await swipe(o, 3); await swipe(o, 0); await swipe(o, 1);
  check('もっとめくっても・戻っても、1ページで1回のまま', o.p2().length, 1);
  await o.ctx.close();

  console.log('[② PC（2列）]');
  o = await open({ viewport: { width: 1280, height: 700 } });
  check('開いた時にもう見えている2枚目では送らない', o.p2().length, 0);
  await o.p.evaluate(() => window.scrollTo(0, 700)); await o.p.waitForTimeout(500);
  check('下へスクロールして3枚目以降が見えたら1回', o.p2().length, 1);
  await o.p.evaluate(() => window.scrollTo(0, 0)); await o.p.waitForTimeout(200); await o.p.evaluate(() => window.scrollTo(0, 900)); await o.p.waitForTimeout(400);
  check('何度スクロールしても増えない', o.p2().length, 1);
  await o.ctx.close();

  console.log('[③ 送らない場合]');
  o = await open({ viewport: { width: 390, height: 800 }, n: 1 });
  check('写真が1枚だけのページ：送らない（pv は送る）', [o.p2().length, o.posts.some((x) => x.t === 'pv')], [0, true]);
  await o.ctx.close();
  o = await open({ viewport: { width: 390, height: 800 }, q: '?nolog=1' });
  await swipe(o, 1);
  check('?nolog=1 の端末：何も送らない', o.posts.length, 0);
  await o.ctx.close();

  console.log('[④ 拡大表示から]');
  o = await open({ viewport: { width: 390, height: 800 } });
  await o.p.evaluate(() => window.kzPhoto2());
  await o.p.evaluate(() => window.kzPhoto2()); await o.p.waitForTimeout(200);
  check('window.kzPhoto2 は何度呼んでも1回', o.p2().length, 1);
  await swipe(o, 1);
  check('そのあとめくっても増えない（スクロールと拡大表示で合わせて1回）', o.p2().length, 1);
  await o.ctx.close();

  console.log('[⑤ 言語]');
  for (const lang of ['en', 'th', 'zh-tw']) {
    o = await open({ viewport: { width: 390, height: 800 }, lang });
    await swipe(o, 1);
    check(lang + ' のページ：同じく1回・lang=' + lang, [o.p2().length, o.p2()[0] && o.p2()[0].lang], [1, lang]);
    await o.ctx.close();
  }

  console.log('[⑥ ソースの形]');
  check('拡大表示の show() が kzPhoto2 を呼ぶ（計測が無い時のために存在を確かめてから）', /if\(cur>0&&window\.kzPhoto2\) window\.kzPhoto2\(\);/.test(src), true);
  check('photo2 は TRACK_JS（購入・お気に入りと同じ send）で送る', /window\.kzPhoto2=function\(\)\{if\(p2\)return;p2=1;send\(\{t:'click',btn:'photo2'\}\);\}/.test(src), true);

  await b.close();
  console.log('\n2枚目の写真の印（photo2）：' + (ng ? 'NG ' + ng + '件／' + (ok + ng) : '全部 OK（' + ok + '件）'));
  process.exit(ng ? 1 : 0);
})();
