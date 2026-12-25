#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tools/sale_page.py（歳末セールの一覧 /sale/）のテスト。ネットにもAIにもつながない。使い方：python3 -I tools/test_sale_page.py
見る所：①税込・割引の計算がカート（63c）と同じ ②表（YE_PRICE_TABLE）が全品番を覆い、割引後が元の値段以下 ③並び（率の大きい順・同じ率は新しい順）
④売れた品・値段が表と違う品・割引がつかない品は出さない ⑤期間が過ぎたらトップへ移すだけのページ ⑥ページの中身（取り消し線・印・リンク・日付の判定）"""
import os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sale_page as sp

ok = ng = 0
def check(name, got, want):
    global ok, ng
    if got == want:
        ok += 1; print('  OK ' + name)
    else:
        ng += 1; print('  NG %s：got %r want %r' % (name, got, want))

# ---- ① 計算 ----
check('税込：税抜×1.1を10円単位に切り上げ', [sp.tax_price(5000), sp.tax_price(7100), sp.tax_price(14080)], [5500, 7810, 15490])
check('割引：30%・100円単位で切り上げ（原価なし）', sp.cart_discount(5280, 0, 0.30), 3700)
check('割引：15%', sp.cart_discount(9440, 0, 0.15), 8100)
check('割引：率0なら元の値段', sp.cart_discount(5280, 0, 0), 5280)
check('割引：原価が高いと下限（原価×2.0）で止まる', sp.cart_discount(7810, 3000, 0.30), 6600)
check('割引：下限が元の値段以上なら割引なし', sp.cart_discount(4840, 3278, 0.15), 4840)
check('割引：原価が小さければ下限は効かない', sp.cart_discount(7810, 720, 0.30), 5500)
check('割引率（実際）：5280→3700 は30%、8580→6100 は29%', [sp.pct_off(5280, 3700), sp.pct_off(8580, 6100)], [30, 29])

# ---- ② 表 ----
src = open(os.path.join(HERE, 'build_site.py'), encoding='utf-8').read()
ns = {}
exec('YE_SKU_RATES = ' + re.search(r'YE_SKU_RATES = (.*?)\ndef ye_rate', src, re.S).group(1), ns)
exec(re.search(r'YE_PRICE_TABLE = \{.*?\n\}\n', src, re.S).group(0), ns)
RATES, TABLE = ns['YE_SKU_RATES'], ns['YE_PRICE_TABLE']
check('率の表の品番がすべて価格表にある', sorted(set(RATES) - set(TABLE)), [])
check('価格表に、率の表に無い品番は無い', sorted(set(TABLE) - set(RATES)), [])
bad = [k for k, (base, price) in TABLE.items() if not (0 < price <= sp.tax_price(base))]
check('割引後は 0 より大きく、元の値段（税込）以下', bad, [])
check('割引後は10円単位', [k for k, (b, pr) in TABLE.items() if pr % 10], [])
too_deep = [k for k, (b, pr) in TABLE.items() if pr < sp.cart_discount(sp.tax_price(b), 0, RATES[k] / 100.0)]
check('割引後は、原価なしの計算より安くならない（下限で止まる品は高くなるだけ）', too_deep, [])

# ---- ③④ 並びと除外 ----
def P(sku, date, base=5000, status='available'):
    return {'sku': sku, 'slug': sku.lower(), 'published_date': date, 'status': status, 'prices': {'site': base}}
is_sold = lambda p: p.get('status') == 'sold'
site_price = lambda p: sp.tax_price(p['prices']['site'])
rates = {'A': 30, 'B': 15, 'C': 30, 'D': 15, 'E': 30, 'F': 30, 'G': 30}
table = {'A': [5000, 3900], 'B': [5000, 4700], 'C': [5000, 3900], 'D': [5000, 4700], 'E': [5000, 3900], 'F': [5000, 5500], 'G': [5000, 3900]}
logs = []
prods = [P('B', '2026-12-09'), P('A', '2026-12-01'), P('C', '2026-12-08'), P('D', '2026-12-10'),
         P('E', '2026-12-05', status='sold'),            # 売れた
         P('F', '2026-12-04'),                           # 割引がつかない（割引後＝元の値段）
         P('G', '2026-12-03', base=6000),                # 値段が表と違う
         P('Z', '2026-12-02')]                           # 率の表に無い
items = sp.collect(prods, rates, table, is_sold, site_price, log=logs.append)
check('並び：30%（新しい順 C→A）→ 15%（新しい順 D→B）', [it['p']['sku'] for it in items], ['C', 'A', 'D', 'B'])
check('売れた・割引なし・値段が表と違う・率の表に無い品は出さない', sorted({'A', 'B', 'C', 'D'} ^ {it['p']['sku'] for it in items}), [])
check('値段が表と違う品はログに残す', any('G' in l for l in logs), True)
it = items[0]
check('元の値段・割引後・印', [it['full'], it['price'], it['pct']], [5500, 3900, 29])

# ---- ⑥ ページ ----
written = {}
def write(path, text): written[path] = text
esc = lambda s: str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')
head = lambda lang, title, desc, path, **kw: '<head>' + path + '</head>'
foot = lambda lang: '<footer></footer>'
org = lambda: {'@type': 'Organization'}
args = dict(thumb=lambda p: ('/assets/%s.webp' % p['sku'], 400, 500), name_of=lambda p: 'N-' + p['sku'], brand_of=lambda p: 'B-' + p['sku'],
            esc=esc, shop_name='S', org_node=org, base='https://x.example')
n = sp.build(write, head, foot, items, today='2026-12-12', start='2026-12-12 00:00', end='2027-01-01 00:00', ship_line='オンラインのご注文は、1月6日（水）から順に発送します。', **args)
html = written['/sale/index.html']
check('点数', n, 4)
check('カードは4枚・商品ページへのリンク', [html.count('class="card sl-card"'), '/journal/c/' in html], [4, True])
check('取り消し線の元の値段・割引後・印', ['<span class="sl-was">5,500円</span>' in html, '<span class="sl-now">3,900円</span>' in html, '29%OFF' in html], [True, True, True])
check('上の一言：YEAR END SALE・12/12〜1/11・発送は1/6から', ['YEAR END SALE' in html, '12/12（土）〜1/11（月・祝）' in html, '1月6日（水）から' in html], [True, True, True])
check('日付の判定（始まる前は隠す・終わったらトップへ）', ['sl-pre' in html, 'location.replace("/")' in html, str(sp.jst_ms('2027-01-01 00:00')) in html], [True, True, True])
check('売れた品を消す処理（products.json を見る）', '/data/products.json' in html, True)
check('日本時間の12/12 0:00 と 1/1 0:00', [sp.jst_ms('2026-12-12 00:00'), sp.jst_ms('2027-01-01 00:00')], [1797001200000, 1798729200000])
written.clear()
n2 = sp.build(write, head, foot, items, today='2027-01-01', start='2026-12-12 00:00', end='2027-01-01 00:00', ship_line='', **args)
html2 = written['/sale/index.html']
check('1/1 以降：セール品は並べず、トップへ移すだけのページ', [n2, 'content="0;url=/"' in html2, 'noindex' in html2, 'sl-card' in html2], [0, True, True, False])
written.clear()
sp.build(write, head, foot, items, today='2026-12-31', start='2026-12-12 00:00', end='2027-01-01 00:00', ship_line='', **args)
check('12/31 はまだセール中（ページを作る）', 'sl-card' in written['/sale/index.html'], True)
# 2026-12-22 初売りまで延長（終わり＝2027-01-12 0:00）：1/11 は期間中・1/12 はトップへ移すだけ
written.clear()
sp.build(write, head, foot, items, today='2027-01-11', start='2026-12-12 00:00', end='2027-01-12 00:00', ship_line='', **args)
check('延長後：1/11 はまだセール中', 'sl-card' in written['/sale/index.html'], True)
written.clear()
sp.build(write, head, foot, items, today='2027-01-12', start='2026-12-12 00:00', end='2027-01-12 00:00', ship_line='', **args)
check('延長後：1/12 はトップへ移すだけ', 'content="0;url=/"' in written['/sale/index.html'], True)

# ---- ⑦ 2026-12-12 割引率ごとの棚（30%OFF・15%OFF）と、色・ラベル・サイドメニュー ----
_bs = open(os.path.join(HERE, 'build_site.py'), encoding='utf-8').read()
_sp = open(os.path.join(HERE, 'sale_page.py'), encoding='utf-8').read()
check('棚：割引率ごとの見出しと飛ぶボタン', all(k in _sp for k in ['class="sl-sec" id="off%d"', 'class="sl-jump" href="#off%d"', 'class="sl-h2"']), True)
check('棚：売れて空になった棚とボタンは隠す', 'ss[k].hidden=!m' in _sp and 'jb.hidden=!m' in _sp, True)
check('帯は赤', "'.bfband{background:#b3261e;" in _bs, True)
check('一覧の写真に赤いラベル（率のある品だけ）', 'def ye_badge' in _bs and 'data-t="SALE {{r}}%OFF"' in _bs and "ye_badge(lang, p.get(\"sku\", \"\"))" in _bs, True)
check('サイドメニューに SALE（日本語だけ・期間中だけ）', 'def drawer_sale' in _bs and "{drawer_sale(lang)}" in _bs and "base_lang(lang) != 'ja'" in _bs, True)

check('1点限りの札は出さない（2026-12-12 龍さん・今後も）', 'tag = \'\'   # 2026-12-12' in _bs and '<span class="tag">{t["one"]}</span>' not in _bs, True)
check('SALE のラベルは写真の左上・NEW は右上', "'.card .ph .bfbadge{position:absolute;left:6px;top:6px;" in _bs and '.newtag{position:absolute;right:6px;top:6px;' in _bs, True)

# 2026-12-12 割引がつかない品（原価の下限で止まる）には SALE のラベル・札を出さない
_g = {'YE_SKU_RATES': RATES, 'YE_PRICE_TABLE': TABLE}; exec(re.search(r'def ye_rate\(sku\):.*?\ndef _ye_tax\(base\):\n.*?\n', _bs, re.S).group(0), _g)
_nodisc = sorted(k for k, (b, pr) in TABLE.items() if pr >= sp.tax_price(b))
check('割引がつかない品は表示の率が0（ラベルを出さない）', [(_k, _g['ye_rate'](_k)) for _k in _nodisc], [(_k, 0) for _k in _nodisc])
check('割引がつく品はそのままの率', _g['ye_rate']('K10015'), 30)

# 2026-12-23 K11175・K11176 は店頭の30%に合わせる（カート #443）。K11021・K11165 は15%のまま
check('K11175・K11176 は30%', [RATES['K11175'], RATES['K11176']], [30, 30])
check('K11021・K11165 は15%のまま', [RATES['K11021'], RATES['K11165']], [15, 15])
check('K11175・K11176 の割引後（税込）', [TABLE['K11175'], TABLE['K11176']], [[22800, 17600], [17800, 13800]])
check('K11175・K11176 の表示の率も30', [_g['ye_rate']('K11175'), _g['ye_rate']('K11176')], [30, 30])

# 2026-12-23 年末年始の発送案内：SHIPWIN（12/26 0:00〜1/6 0:00・日本時間）に一本化。境界の回帰テスト
_sw = re.search(r"SHIPWIN = \{'from': '([^']+)', 'to': '([^']+)'", _bs)
_in = lambda t: sp.jst_ms(_sw.group(1)) <= sp.jst_ms(t) < sp.jst_ms(_sw.group(2))
check('SHIPWIN の期間は 12/26 0:00〜1/6 0:00', [_sw.group(1), _sw.group(2)], ['2026-12-26 00:00', '2027-01-06 00:00'])
check('年末の案内は12/24から事前表示、実発送切替は12/26のまま', "YE_SHIP_WIN = {'from': '2026-12-24 00:00', 'to': SHIPWIN['to']}" in _bs, True)
# 事前告知との併記は発送文に「12/25までの注文」を付け、実発送切替は SHIPWIN。
_ship_env = {}
exec(re.search(r'_SHIP_PHRASES = \[.*?\n\]', _bs, re.S).group(0), _ship_env)
exec(re.search(r'def wrap_ship\(html\):.*?\n    return html\n', _bs, re.S).group(0), _ship_env)
_examples = [
    '決済後3日以内に発送／売り切れ時は全額返金',
    'Ships within 3 days · full refund if sold',
    'จัดส่งภายใน 3 วัน · คืนเงินเต็มจำนวนหากสินค้าขายไปแล้ว',
    '3 天內出貨 · 若已售出則全額退款',
    'จัดส่งภายใน 3 วันหลังชำระเงิน (หยุดวันจันทร์)',
    '付款後 3 天內出貨（週一公休）',
    'จัดส่งจากร้านที่คาวาโกเอะภายใน 3 วันหลังชำระเงิน (หยุดวันจันทร์)',
    '付款後 3 天內由川越店鋪出貨（週一公休）',
]
check('日英タイ繁中の通常発送文だけ .shipwhen にする（返金文は残す）',
      [x.count('class="shipwhen"') for x in map(_ship_env['wrap_ship'], _examples)], [1] * len(_examples))
check('事前期間だけ通常文に対象日を付け、終了時は元の表示に戻るJS',
      all(x in _bs for x in ['t>=c.pf&&t<c.sf?1:0', 'c.pre+x.text', 'x.e.innerHTML=x.html', 'setInterval(ship,30000)']), True)
check('境界：12/25 23:59・12/26 0:00・1/1・1/5 23:59・1/6 0:00・1/11 12:00 が期間内か',
      [_in(t) for t in ('2026-12-25 23:59', '2026-12-26 00:00', '2027-01-01 12:00', '2027-01-05 23:59', '2027-01-06 00:00', '2027-01-11 12:00')],
      [False, True, True, True, False, False])
check('/sale/ の発送の一文は .shipwhen（期間内だけ SHIPWIN の文に差し替わる）', 'class=\"shipwhen\">オンラインのご注文は、決済確認後3日以内（定休日を除く）に発送します。' in _bs, True)
check('お知らせ B5 は「12/26〜1/5のご注文」と期間を明記（1/6以降に誤読させない）', ['12月26日〜1月5日のオンラインのご注文は、1月6日から順に発送します。' in _bs, '12月26日以降のオンラインのご注文' in _bs], [True, False])

print('\n%d OK / %d NG' % (ok, ng))
sys.exit(1 if ng else 0)
