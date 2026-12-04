#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tools/sold_policy.py（売れた商品の扱い）のテスト。ネットにもAIにもつながない。使い方：python3 -I tools/test_sold_policy.py
S-1201-03（2026-12-02）：売れてから30日は SOLD のまま一覧に残す（1ページの30%まで・在庫ありの後ろ）／過ぎたら /sold/ へ／過去の売れた品を戻す"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sold_policy as sp

ROOT = os.path.dirname(HERE)
ok = ng = 0
def check(name, got, want):
    global ok, ng
    if got == want:
        ok += 1; print('  OK ' + name)
    else:
        ng += 1; print('  NG %s：got %r want %r' % (name, got, want))

TODAY = '2026-12-02'
def P(sku, status='available'):
    return {'sku': sku, 'slug': sku.lower(), 'status': status, 'prices': {'site': 1000}}

# ---- 売れた日の記録 ----
prods = [P('K1', 'sold'), P('K2', 'sold'), P('K3')]
dates, changed = sp.stamp_new_sold(prods, {'K1': '2026-10-01'}, TODAY)
check('初めて sold を見た品に今日の日付・すでにある日付は変えない', [dates, changed], [{'K1': '2026-10-01', 'K2': TODAY}, True])
dates2, changed2 = sp.stamp_new_sold(prods, dates, TODAY)
check('同じ状態なら変わらない（書き込まない）', [dates2 == dates, changed2], [True, False])
dates3, changed3 = sp.stamp_new_sold([P('K1'), P('K2', 'sold')], dates, TODAY)
check('在庫ありに戻った品（売り直し）は記録を消す', [sorted(dates3), changed3], [['K2'], True])

# ---- 30日の境目 ----
ps = [P('A', 'sold'), P('B', 'sold'), P('C', 'sold'), P('D', 'sold')]
d = {'A': '2026-12-02', 'B': '2026-11-02', 'C': '2026-11-01', 'D': '2026-10-01'}
recent, old = sp.partition(ps, d, TODAY)
check('売れて30日以内は残す（ちょうど30日＝11/2 は残す）・31日目から /sold/', [[p['sku'] for p in recent], [p['sku'] for p in old]], [['A', 'B'], ['C', 'D']])
check('どちらも売れた日の新しい順', [p['sku'] for p in sp.partition(list(reversed(ps)), d, TODAY)[1]], ['C', 'D'])
recent2, old2 = sp.partition([P('X', 'sold')], {}, TODAY)
check('売れた日が無い品は「今日売れた」扱い（一覧に残す側に倒す）', [len(recent2), len(old2)], [1, 0])
check('在庫ありは含めない', sp.partition([P('A'), P('B', 'sold')], {'B': TODAY}, TODAY)[0][0]['sku'], 'B')

# ---- 一覧の並びと30%の上限 ----
avail = [P('V%d' % i) for i in range(7)]
sold = [P('S%d' % i, 'sold') for i in range(10)]
lst = sp.listing(avail, sold)
check('在庫ありが先・そのあとに SOLD（在庫あり7点なら SOLD は3点まで＝全体10点の30%）', [[p['sku'] for p in lst[:7]], len(lst) - 7, (len(lst) - 7) / len(lst) <= 0.30], [[p['sku'] for p in avail], 3, True])
big = sp.listing([P('V%d' % i) for i in range(83)], [P('S%d' % i, 'sold') for i in range(60)])
check('在庫あり83点なら SOLD は35点まで（全体118点の30%以内）', [len(big) - 83, (len(big) - 83) / len(big) <= 0.30], [35, True])
check('SOLD の中は新しい順のまま先頭から切る', [p['sku'] for p in lst[7:]], ['S0', 'S1', 'S2'])
check('在庫あり0点なら SOLD も出さない・SOLD 0点でも壊れない', [sp.listing([], sold), len(sp.listing(avail, []))], [[], 7])

# ---- /sold/ のページ ----
out = {}
def write(path, html): out[path] = html
head = lambda lang, t, d, pth, **k: '<head>' + t + '|' + pth + '|' + json.dumps(k.get('extra_ld'), ensure_ascii=False) + '</head>'
foot = lambda lang: '<foot>'
card = lambda p, lang: '<card %s>' % p['sku']
org = lambda: {'@type': 'Organization', 'name': 'x'}
wrote = sp.build_sold_page(write, head, foot, card, sold[:2], 'https://example.invalid', '小判鮫', org, lambda p: 'N' + p['sku'], lambda p: p['prices']['site'])
html = out.get('/sold/index.html', '')
check('/sold/ を書き出す（カードと件数）', [wrote, '<card S0>' in html, '<card S1>' in html, '2点' in html], [True, True, True, True])
check('/sold/ の構造化データ：各品の availability は SoldOut・InStock は出ない', ['https://schema.org/SoldOut' in html, html.count('https://schema.org/SoldOut'), 'InStock' in html], [True, 2, False])
check('売れた商品が0点なら /sold/ を書かない', [sp.build_sold_page(write, head, foot, card, [], 'https://example.invalid', 'x', org, str, str), len(out)], [False, 1])

# ---- 2026-12-04 Codex P2：一覧から /sold/ へのリンク ----
check('/sold/ へのリンク：日本語の一覧で1点以上ある時だけ出す', ['href="/sold/"' in sp.sold_link('ja', 3), '3点' in sp.sold_link('ja', 3), sp.sold_link('ja', 0), sp.sold_link('en', 3)], [True, True, '', ''])

# ---- 2026-12-04 Codex P1：履歴の読み取り失敗を黙って飛ばさない ----
import restore_sold as rs
def _show(h):
    if h == 'bad':
        raise RuntimeError('git show failed')
    if h == 'broken':
        return '{not json'
    return json.dumps([{'sku': 'K9', 'status': 'sold'}])
_last, _first, _failed = rs.scan([('good', '2026-11-01'), ('bad', '2026-11-02'), ('broken', '2026-11-03')], show=_show)
check('履歴：読めたコミットは使い、読めないコミットは理由つきで返す', [sorted(_last), _first, [h for h, _ in _failed]], [['K9'], {'K9': '2026-11-01'}, ['bad', 'broken']])
_l2, _f2, _bad2 = rs.scan([('obj', '2026-11-01')], show=lambda h: '{"a": 1}')
check('履歴：商品データが配列でないコミットも失敗として返す', [len(_bad2), _l2], [1, {}])

# ---- 実データ（products.json・sold_dates.json）----
products = json.load(open(os.path.join(ROOT, 'data/products.json'), encoding='utf-8'))
dates = sp.load_dates(ROOT)
sold_now = [p for p in products if p.get('status') == 'sold']
check('実データ：売れた品は全部、売れた日が記録されている', [p['sku'] for p in sold_now if p['sku'] not in dates], [])
check('実データ：記録の日付は YYYY-MM-DD の形', all(len(v) == 10 and v[4] == '-' and v[7] == '-' for v in dates.values()), True)
check('実データ：品番は重複しない', [len(products) == len({p['sku'] for p in products})], [True])
restored = [p for p in products if p['sku'] in ('K11388', 'K11466', 'K11467', 'K11529')]
check('戻した4点：SOLD・公開・値段（税抜 prices.site）は消える前のまま', sorted((p['sku'], p['status'], p['prices']['site']) for p in restored), [('K11388', 'sold', 22800), ('K11466', 'sold', 12800), ('K11467', 'sold', 20800), ('K11529', 'sold', 17800)])
check('戻した4点：写真のファイルが実際にある', [os.path.isdir(os.path.join(ROOT, 'assets/products', p['sku'].lower())) for p in restored], [True] * 4)
check('戻した4点：release は live（一覧・商品ページに出る）', {p.get('release') for p in restored}, {'live'})
recent, old = sp.partition([p for p in products if p.get('release') == 'live'], dates, '2026-12-02')
live_sold = [p for p in sold_now if p.get('release') == 'live']   # 公開中（live）の SOLD だけが一覧・/sold/ の対象（下書きのまま売れた品は出さない）
check('実データ（12/2）：公開中の SOLD は、30日以内と30日を過ぎた物にもれなく分かれる', [len(recent) + len(old), len(live_sold)], [len(live_sold), len(live_sold)])
print('  （12/2 時点：一覧に残る SOLD %d点・/sold/ 行き %d点）' % (len(recent), len(old)))
print('\n売れた商品の扱い：%s' % ('全部 OK（%d件）' % ok if not ng else 'NG %d件／%d' % (ng, ok + ng)))
sys.exit(1 if ng else 0)
