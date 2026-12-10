// 海外の送料・関税の目安の計算テスト（node tools/test_intl.js）。金額は料金表から手で計算した値
const assert = require('assert'); const fs = require('fs'); const path = require('path');
const K = require('./intl_client.js');
const D = JSON.parse(fs.readFileSync(path.join(__dirname, '../assets/intl.json'), 'utf8'));
let n = 0; const ok = (c, m) => { assert.ok(c, m); n++; }; const eq = (a, b, m) => { assert.strictEqual(a, b, m + ' got ' + a); n++; };
// テスト用の商品（実データに依存しない）
D.items.T1 = [0.8, 6000, 'apparel'];     // Tシャツ 0.8kg
D.items.S1 = [1.2, 9000, 'apparel'];     // スウェット 1.2kg
D.items.J1 = [2.0, 25000, 'apparel'];    // 2万円超 → EMS
D.items.A1 = [0.3, 3000, 'accessory'];
D.items.X1 = [1.0, 5000, 'apparel', 1];  // 輸出できない
const now1 = new Date('2026-12-10T00:00:00+09:00'), now2 = new Date('2027-01-31T14:59:59Z'), now3 = new Date('2027-01-31T15:00:00Z');
eq(K.jstDate(now2), '2027-01-31', '切り替えの前日'); eq(K.jstDate(now3), '2027-02-01', '日本時間の0時で切り替わる');
// 送料：Tシャツ0.8kg → エアパケット（900g以下）
let r = K.calc(D, 'TW', ['T1'], now1); eq(r.via, 'ap', 'T台湾'); eq(r.ship, 1520, 'エアパケット第1地帯');
r = K.calc(D, 'TH', ['T1'], now1); eq(r.ship, 1710, 'タイ第2'); r = K.calc(D, 'DE', ['T1'], now1); eq(r.ship, 2320, 'ドイツ第3'); r = K.calc(D, 'US', ['T1'], now1); eq(r.ship, 2880, '米第4');
// スウェット1.2kg → EMS 1250g の段
r = K.calc(D, 'TW', ['S1'], now1); eq(r.via, 'ems', 'S台湾'); eq(r.ship, 2500, 'EMS第1 1250g'); r = K.calc(D, 'US', ['S1'], now1); eq(r.via, 'ems', '米EMS');
// 2万円超 → EMS（0.8kgでも）
D.items.T2 = [0.8, 21000, 'apparel']; r = K.calc(D, 'TH', ['T2'], now1); eq(r.via, 'ems', '2万円超はEMS'); eq(r.ship, 2650, 'EMS第2 800g');
// 切り替え：2027-02-01 から新料金（EMS 1kg 第2=3800）
D.items.T3 = [1.0, 21000, 'apparel'];
eq(K.calc(D, 'TH', ['T3'], now2).ship, 3150, '前日は現行'); eq(K.calc(D, 'TH', ['T3'], now3).ship, 3800, '当日から新料金');
eq(K.calc(D, 'US', ['T3'], now3).ship, 7400, '新料金 第4 1kg');
// カート：複数点は重さを足す（0.8+1.2=2.0kg → EMS 2000g）
r = K.calc(D, 'DE', ['T1', 'S1'], now1); eq(r.kg.toFixed(1), '2.0', '重さの合計'); eq(r.via, 'ems', '複数はEMS'); eq(r.ship, D.ems.current['3'].find(x => x[0] >= 2000)[1], 'EMS第3 2kg');
// 関税：台湾の少額免税（CIF 2,000台湾ドル×4.9=9,800円以下）
r = K.calc(D, 'TW', ['A1'], now1); ok(r.exempt === true, '台湾 3,000円+送料は免税'); eq(r.duty[1] + r.vat[1], 0, '免税の税額0');
r = K.calc(D, 'TW', ['S1'], now1); ok(!r.exempt, '台湾 9,000+2,500=11,500 は免税枠を超える'); ok(r.duty[0] > 0 && r.vat[0] > 0, '台湾 超えたら税');
// 台湾：S1 は cif=11500、関税10〜20%、VAT5%
eq(Math.round(r.duty[0]), 1150, '台湾 関税下限'); eq(Math.round(r.duty[1]), 2300, '台湾 関税上限'); eq(Math.round(r.vat[0]), Math.round((11500 + 1150) * .05), '台湾 VAT');
// ドイツ：150ユーロ（27,000円）以下は1点3ユーロ×180円=540円 + VAT19%
r = K.calc(D, 'DE', ['A1'], now1); ok(r.flatDuty, 'EU定額'); eq(r.duty[0], 540, '3ユーロ=540円');
r = K.calc(D, 'DE', ['A1'], now1); eq(Math.round(r.vat[0]), Math.round((3000 + r.ship + 540) * .19), 'EU VAT（実際の送料で）');
D.items.B1 = [1.5, 40000, 'apparel']; r = K.calc(D, 'DE', ['B1'], now1); ok(!r.flatDuty, '150ユーロ超は通常の関税'); eq(Math.round(r.duty[0]), Math.round((40000 + r.ship) * .12), 'ドイツ衣類12%');
// アメリカ：DDP・15%・VATなし
r = K.calc(D, 'US', ['S1'], now1); eq(r.model, 'ddp', 'DDP'); eq(Math.round(r.duty[0]), Math.round((9000 + r.ship) * .15), '米15%'); eq(r.vat[1], 0, '米にVATなし');
// トルコ・タイ：幅
r = K.calc(D, 'TR', ['S1'], now1); ok(r.duty[1] > r.duty[0] * 1.9, 'トルコは30〜60%の幅'); r = K.calc(D, 'TH', ['S1'], now1); ok(r.duty[1] > r.duty[0], 'タイは幅');
// 輸出できない品・商品なし・重すぎ
eq(K.calc(D, 'US', ['X1'], now1).why, 'noexp', '輸出不可'); eq(K.calc(D, 'US', [], now1).why, 'noitems', '商品なし'); eq(K.calc(D, 'US', ['ZZ'], now1).why, 'noitems', '知らない品番');
D.items.H1 = [40, 90000, 'apparel']; eq(K.calc(D, 'US', ['H1'], now1).why, 'heavy', '30kg超');
// 表示：estimate の注記が必ず入る・米国は DDP の文・他の国は目安を出さない
for (const L of ['en', 'ja']) {
  for (const c of ['US', 'TH', 'TW', 'DE', 'TR']) { const h = K.render(D, L, c, ['S1'], now1); ok(h.indexOf(L === 'en' ? 'Estimates only' : '目安です（estimate）') >= 0, c + L + ' estimate の注記'); }
  ok(K.render(D, L, 'US', ['S1'], now1).indexOf(L === 'en' ? 'prepaid at checkout (DDP)' : 'お会計で前払い（DDP）') >= 0, 'US DDP ' + L);
  ok(K.render(D, L, 'OTHER', ['S1'], now1).indexOf(L === 'en' ? 'paid by the recipient on arrival (no estimate shown)' : '到着時にお客さま払い（目安は出しません）') >= 0, 'other ' + L);
}
ok(K.render(D, 'ja', 'TH', ['S1'], now1).indexOf('到着時に') >= 0, '受取人払いの説明');
ok(K.render(D, 'en', '', ['S1'], now1).indexOf('Select a country') >= 0, '未選択');
console.log(n + ' OK / 0 NG');
