# -*- coding: utf-8 -*-
"""海外の目安の料金表・重さの区分のテスト（python3 tools/test_intl.py）"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import intl_estimate as I
n = 0
def eq(a, b, m):
    global n
    assert a == b, '%s: %r != %r' % (m, a, b); n += 1
ship, duty = I.load()
eq(I.validate(ship, duty), True, '料金表の点検')
eq(I.weight_of('メンズ／トップス／Tシャツ')[:2], (0.8, 'apparel'), 'Tシャツ0.8kg')
eq(I.weight_of('メンズ／トップス／スウェット')[:2], (1.2, 'apparel'), 'スウェット1.2kg')
eq(I.weight_of('アクセサリー／ネックレス')[:2], (0.3, 'accessory'), 'ネックレス')
eq(I.weight_of('メンズ／靴／ブーツ')[1], 'shoes', 'ブーツは靴')
eq(I.weight_of('メンズ／アウター／レザージャケット')[0], 2.0, 'レザー＞ジャケットの順')
eq(I.weight_of('メンズ／パンツ／デニム')[0], 1.5, 'デニム')
eq(I.weight_of('知らない種類')[2], True, '当たらない種類は既定値')
# 掲載中の全商品に重さが付く（既定値を使うのは 'その他' 系のみ）
ps = [p for p in json.load(open(os.path.join(I.ROOT, 'data/products.json'), encoding='utf-8')) if p.get('status') == 'available']
dflt = [p['sku'] for p in ps if I.weight_of(p.get('category'))[2]]
assert set(dflt) <= {'WATCHTEST', 'K11484'}, dflt; n += 1
# 切り替え日の表：現行・新の両方があり、新のほうが高い（1kg）
for z in '1234':
    cur = dict(map(tuple, ship['services']['ems']['tables']['current'][z]))[1000]
    new = dict(map(tuple, ship['services']['ems']['tables']['new'][z]))[1000]
    assert new > cur, z; n += 1
eq(ship['switch_date'], '2027-02-01', '切り替え日')
eq({z: dict(map(tuple, ship['services']['ems']['tables']['new'][z]))[1000] for z in '1234'}, {'1': 2850, '2': 3800, '3': 5100, '4': 7400}, '新料金1kg')
# 点検が壊れた表を止める
bad = json.loads(json.dumps(ship)); bad['services']['ems']['tables']['current']['1'][0][1] = 99999
try:
    I.validate(bad, duty); raise SystemExit('点検をすり抜けた')
except ValueError:
    n += 1
bad = json.loads(json.dumps(duty)); bad['countries']['US']['sources'] = []
try:
    I.validate(ship, bad); raise SystemExit('出どころ無しをすり抜けた')
except ValueError:
    n += 1
print('%d OK / 0 NG' % n)
