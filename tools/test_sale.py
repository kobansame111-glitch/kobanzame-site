# -*- coding: utf-8 -*-
"""tools/sale.py のテスト（python3 tools/test_sale.py）。GAS 80番 と同じ計算になる値を固定する"""
import os, sys, json, tempfile
sys.path.insert(0, os.path.dirname(__file__))
import sale

def eq(a, b, m):
    assert a == b, '%s: %r != %r' % (m, a, b)

# 金額（税込・10円未満切り捨て）。GAS の scripts/ys_test.js にも同じ表がある
for full, r, want in [(25080, 30, 17550), (25080, 15, 21310), (4950, 30, 3460), (19580, 15, 16640), (1000, 30, 700), (990, 30, 690), (12880, 30, 9010), (100, 30, 70)]:
    eq(sale.sale_price(full, r), want, 'price %s %s' % (full, r))
eq(sale.sale_price(25080, 0), 25080, 'rate 0'); eq(sale.sale_price(25080, 20), 25080, 'rate 20 は割引なし'); eq(sale.sale_price(0, 30), 0, 'full 0')
# 率より下回らない（お客様に不利にならない）
for full in range(100, 60000, 110):
    for r in (30, 15):
        assert sale.sale_price(full, r) <= full * (100 - r) / 100.0 + 1e-9, (full, r)
eq(sale.feed_date_range({'from': '2026-12-12 00:00', 'to': '2027-01-01 00:00'}), '2026-12-12T00:00+09:00/2026-12-31T23:59+09:00', 'feed date')
ship = {'closed_from': '2026-12-28', 'resume': '2027-01-04'}
eq(sale.ship_notice(ship, 'ja', '2026-12-10'), '12/28（月）〜1/3（日）は年末休業のため、発送は1/4（月）からになります。', 'ship ja')
eq(sale.ship_notice(ship, 'en', '2026-12-10'), 'Closed for the year-end holidays from Dec 28 to Jan 3. Orders will be dispatched from Jan 4.', 'ship en')
eq(sale.ship_notice(ship, 'ja', '2027-01-04'), '', '再開日以降は出さない')
# 読み込み
with tempfile.TemporaryDirectory() as d:
    os.makedirs(d + '/data')
    eq(sale.load(d)['rates'], {}, 'ファイル無し')
    json.dump({'rates': {'K11580': 30, 'K11616': 15, 'K11617': 20, 'X1': 30, 'K11618': '30', 'K11619': True, 'K11620': None}, 'period': {'from': 'x', 'to': 'y'}}, open(d + '/data/sale.json', 'w'))
    c = sale.load(d)
    eq(c['rates'], {'K11580': 30, 'K11616': 15}, '30・15だけ通す')
    eq(c['period'], sale.DEFAULT['period'], '壊れた期間は初期値')
    open(d + '/data/sale.json', 'w').write('{broken')
    eq(sale.load(d)['rates'], {}, '壊れたJSON')
print('OK test_sale')
