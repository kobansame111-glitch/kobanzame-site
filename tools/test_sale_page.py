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
check('上の一言：YEAR END SALE・12/12〜12/31・発送は1/6から', ['YEAR END SALE' in html, '12/12（土）〜12/31（木）' in html, '1月6日（水）から' in html], [True, True, True])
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

# ---- ⑦ サイドメニューの SALE 枠（2026-12-11）----
# 件数：期間中は /sale/ に並べる点数・0 件なら 0・期間が過ぎたら 0（件数が 3 でも枠は出さない）
check('メニュー件数：期間中は点数どおり', sp.menu_count(items, '2026-12-11', '2027-01-01 00:00'), 4)
check('メニュー件数：12/31 はまだ出す', sp.menu_count(items, '2026-12-31', '2027-01-01 00:00'), 4)
check('メニュー件数：1/1 以降は 0', sp.menu_count(items, '2027-01-01', '2027-01-01 00:00'), 0)
check('メニュー件数：セール品が 0 件なら 0', sp.menu_count([], '2026-12-20', '2027-01-01 00:00'), 0)
UNTIL = sp.jst_ms('2027-01-01 00:00')
li = sp.menu_li(4, UNTIL)
check('枠：SALE と件数・/sale/ へのリンク・期限', ['>SALE<small>4</small>' in li, 'href="/sale/"' in li, 'data-sale-until="%d"' % UNTIL in li], [True, True, True])
check('枠：赤を使わない（色は CSS 側・HTML に色の指定なし）', ['red' in li.lower(), '#b3261e' in li.lower(), 'style=' in li], [False, False, False])
check('枠：0 件・負の数なら出さない（空文字）', [sp.menu_li(0, UNTIL), sp.menu_li(-1, UNTIL), sp.menu_li(None, UNTIL)], ['', '', ''])
check('枠の属性は data-until を使わない（お知らせの期限を隠す NEWS_JS に巻き込まれて消えるため）', ['data-until' in li.replace('data-sale-until', ''), 'data-from' in li], [False, False])
# 古いページのメニューの差し替え（出す・件数を直す・消す）。作り直したページと同じ形になる
DR = '<nav class="drawer"><h3>ジャンルで選ぶ</h3><ul><li><a href="/#list" data-cat="">すべての商品<small>93</small></a></li></ul><h3>お店のこと</h3><ul><li><a href="/blog/">ブログ</a></li></ul></nav>'
d1 = sp.put_in_drawer(DR, li)
check('差し替え：「ジャンルで選ぶ」の先頭（すべての商品の上）に入る', d1.index('dsale') < d1.index('すべての商品') and d1.count('dsale-li') == 1, True)
check('差し替え：「お店のこと」の一覧には入らない', d1.index('dsale') < d1.index('お店のこと'), True)
d2 = sp.put_in_drawer(d1, sp.menu_li(3, UNTIL))
check('差し替え：すでに枠があれば件数だけ直る（二重にならない）', [d2.count('dsale-li'), '<small>3</small></a></li><li><a href="/#list"' in d2], [1, True])
check('差し替え：0 件なら枠が消えて、元の形に戻る', sp.put_in_drawer(d2, ''), DR)
# build_site.py 側のつなぎ（ソースの文字列で確かめる）：メニューに枠を入れる・CSS・件数の突き合わせ
check('build_site.py：メニューの先頭に SALE 枠・/sale/ の点数と件数を突き合わせる', ['<ul>{SALE_MENU_LI}<li>' in src, 'SALE_COUNT != SALE_MENU_COUNT' in src and 'assert SALE_COUNT' not in src], [True, True])
m = re.search(r'DRAWER_CSS = """(.*?)"""', src, re.S).group(1)
check('CSS：項目 500・字間 .02em・#111／見出し 700・#555／件数 500・#666', ['li a{font-weight:500;letter-spacing:.02em;color:#111}' in m, 'h3{font-weight:700;letter-spacing:.04em;color:#555}' in m, 'small{font-weight:500;letter-spacing:.02em;color:#666}' in m], [True, True, True])
check('CSS：SALE は黒地・白文字・700で、赤を使わない', ['background:#111;color:#fff;font-weight:700' in m, 'red' in m.lower(), 'b3261e' in m.lower()], [True, False, False])
check('フォントは使う太さだけ（500;700）・メニューを開く時に読む', ['family=Libre+Franklin:wght@500;700&family=Noto+Sans+JP:wght@500;700' in src, "b.addEventListener(ev,fonts" in src], [True, True])

print('\n%d OK / %d NG' % (ok, ng))
sys.exit(1 if ng else 0)
