// 天然石ワークショップの画面の試し（2026-12-12）。ブラウザ（Playwright）で /workshop/ と /reserve/ を動かし、予約の仕組み（GAS）の返事は見本に差し替える。
// 使い方：コピーしたサイトで SITE_TODAY=2027-01-08 python3 tools/build_site.py → SITE_ROOT=<そのフォルダ> NODE_PATH=$(npm root -g) node tools/test_workshop_e2e.js
const { chromium } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');
const ROOT = process.env.SITE_ROOT; // 2027-01-08 の日付で組み立てたサイトのフォルダ（SITE_TODAY=2027-01-08 python3 tools/build_site.py のあと）
const srv = http.createServer((q, r) => { let p = decodeURIComponent(q.url.split('?')[0]); if (p.endsWith('/')) p += 'index.html'; const f = path.join(ROOT, p); fs.readFile(f, (e, b) => { if (e) { r.writeHead(404); r.end(); } else { r.writeHead(200, { 'Content-Type': f.endsWith('.html') ? 'text/html; charset=utf-8' : f.endsWith('.css') ? 'text/css' : f.endsWith('.js') ? 'text/javascript' : 'application/octet-stream' }); r.end(b); } }); });
let out = [], ng = 0; const ck = (n, ok, extra) => { if (!ok) ng++; out.push((ok ? 'OK ' : 'NG ') + n + (ok ? '' : ' ' + (extra || ''))); };
(async () => {
  await new Promise((r) => srv.listen(8765, r));
  const b = await chromium.launch();
  const mkCfg = (left) => ({ ok: true, shop: '古着屋 小判鮫', address: '埼玉県川越市元町1-14-5', hours: '火〜日 13:00〜20:00（月曜定休）', cancelPolicy: '前払いの決まり', note: '', contact: 'DM', courses: [{ id: 'stone-beads', name: '天然石ビーズブレスレットワークショップ', desc: '説明', price: 1200, maxPeople: 2, minutes: 30, pay: '店頭', cancelPolicy: '店頭の決まり：料金はかかりません', early: { limit: 50, left, price: 1100 }, slots: [{ date: '2027-01-13', w: '水', time: '13:00', left: 2 }] }] });
  async function page(date, cfg, post) {
    const ctx = await b.newContext(); const pg = await ctx.newPage();
    const errs = []; pg.on('pageerror', (e) => errs.push(String(e)));
    await pg.clock.setFixedTime(new Date(date));
    pg.posts = [];
    await pg.route('**/script.google.com/**', async (rt) => {
      const rq = rt.request();
      if (rq.method() === 'POST') { pg.posts.push(JSON.parse(rq.postData())); return rt.fulfill({ status: 200, contentType: 'application/json', headers: { 'access-control-allow-origin': '*' }, body: JSON.stringify(post(pg.posts.length)) }); }
      return rt.fulfill({ status: 200, contentType: 'application/json', headers: { 'access-control-allow-origin': '*' }, body: JSON.stringify(cfg) });
    });
    pg.errs = errs; return pg;
  }
  // 1) /workshop/ の日付切り替え
  let pg = await page('2026-12-20T03:00:00+09:00', mkCfg(10), () => ({}));
  await pg.goto('http://localhost:8765/workshop/'); await pg.waitForTimeout(300);
  ck('12/20：「1月8日から受付します」が見え、予約ボタンは見えない', await pg.locator('[data-ws-pre]').isVisible() && !(await pg.locator('[data-ws-book]').isVisible()));
  ck('12/20：先着の文は見える', await pg.locator('[data-ws-early]').isVisible());
  pg = await page('2027-01-08T00:00:30+09:00', mkCfg(10), () => ({}));
  await pg.goto('http://localhost:8765/workshop/'); await pg.waitForTimeout(500);
  ck('1/8 0:00（日本時間）：予約ボタンが見え、「1月8日から」は消える', !(await pg.locator('[data-ws-pre]').isVisible()) && await pg.locator('[data-ws-book]').isVisible());
  ck('1/8：先着の残りがあれば「最初の50名さまに限り…」のまま', await pg.locator('[data-ws-early]').isVisible() && !(await pg.locator('[data-ws-early-end]').isVisible()));
  pg = await page('2027-01-20T10:00:00+09:00', mkCfg(0), () => ({}));
  await pg.goto('http://localhost:8765/workshop/'); await pg.waitForTimeout(500);
  ck('先着が0名になったら、「最初の50名さまに限り…」が消えて終了の文に替わる', !(await pg.locator('[data-ws-early]').isVisible()) && await pg.locator('[data-ws-early-end]').isVisible());
  ck('スクリプトの例外なし', pg.errs.length === 0, pg.errs.join('|'));
  // 2) /reserve/ の確認画面
  pg = await page('2027-01-09T10:00:00+09:00', mkCfg(1), (n) => n === 1 ? { ok: false, code: 'changed', total: 2400, detail: '1,200円×2名' } : { ok: true, done: true, total: 2300, id: 'R123', detail: '1,100円×1名＋1,200円×1名', pay: '店頭' });
  await pg.goto('http://localhost:8765/reserve/?c=stone-beads'); await pg.waitForSelector('.rv-grid button');
  ck('コースの札に「最初の50名さまに限り、1,100円…（先着の残り 1名）」', (await pg.locator('.rv-course').innerText()).includes('先着の残り 1名'));
  await pg.click('.rv-grid button'); await pg.click('#rv-times button'); await pg.selectOption('#rv-people', '2');
  ck('2名・先着の残り1名：合計 2,300円と内訳', (await pg.locator('#rv-sum').innerText()).includes('2,300円') && (await pg.locator('#rv-sum').innerText()).includes('当日、店頭'));
  await pg.fill('#rv-name', 'テスト'); await pg.fill('#rv-tel', '1111111111'); await pg.fill('#rv-email', 'a@example.com'); await pg.check('#rv-agree');
  await pg.click('#rv-submit');
  ck('「確認する」を押しても、まだ送信されない', pg.posts.length === 0);
  const conf = await pg.locator('#rv-step5').innerText();
  ck('確認画面：日時・人数・内訳・合計・支払い・キャンセル・事業者', ['2027', '13:00', '2名', '1,100円×1名＋1,200円×1名', '合計 2,300円', '当日、店頭でお支払い', '店頭の決まり', '株式会社プラグ', 'この内容で予約を確定する'].every((t) => conf.includes(t)), conf);
  ck('確認画面では入力欄の画面は隠れる', !(await pg.locator('#rv-step4').isVisible()));
  await pg.click('#rv-final'); await pg.waitForTimeout(300);
  ck('確定ボタンで送信：expect=2300 が付く・人数2', pg.posts.length === 1 && pg.posts[0].expect === 2300 && pg.posts[0].people === 2, JSON.stringify(pg.posts[0]));
  ck('サーバーが「金額が変わった」と返したら、確定せず入力に戻して知らせる', (await pg.locator('#rv-top').innerText()).includes('料金が変わりました') && pg.posts.length === 1 && !(await pg.locator('#rv-step5').isVisible()), await pg.locator('#rv-top').innerText());
  await pg.waitForTimeout(500);
  await pg.click('.rv-grid button'); await pg.click('#rv-times button'); await pg.selectOption('#rv-people', '2');
  await pg.fill('#rv-name', 'テスト'); await pg.fill('#rv-tel', '1111111111'); await pg.fill('#rv-email', 'a@example.com'); await pg.check('#rv-agree'); await pg.click('#rv-submit'); await pg.click('#rv-final'); await pg.waitForTimeout(400);
  const done = await pg.locator('#rv-app').innerText();
  ck('確定の画面：予約番号・内訳・合計', done.includes('R123') && done.includes('合計 2,300円') && done.includes('ご予約を承りました'), done);
  ck('スクリプトの例外なし（予約画面）', pg.errs.length === 0, pg.errs.join('|'));
  // 3) 受付前（notYet）
  const cfgY = mkCfg(50); cfgY.courses[0].notYet = '2027-01-08'; cfgY.courses[0].slots = [];
  pg = await page('2027-01-05T10:00:00+09:00', cfgY, () => ({}));
  await pg.goto('http://localhost:8765/reserve/?c=stone-beads'); await pg.waitForTimeout(500);
  const t = await pg.locator('#rv-app').innerText();
  ck('受付前：「1月8日（金）から受付します」と出て、日付は選べない', t.includes('1月8日（金）から受付します') && (await pg.locator('.rv-grid button').count()) === 0, t.slice(0, 300));
  console.log(out.join('\n')); console.log(ng ? 'NG ' + ng : '全部 OK（' + out.length + '件）');
  await b.close(); srv.close(); process.exit(ng ? 1 : 0);
})().catch((e) => { console.log(out.join('\n')); console.error(e); process.exit(1); });
