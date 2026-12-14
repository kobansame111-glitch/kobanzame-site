#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tools/ai_wear_ledger.py（着用画像の掲載台帳）のテスト。ネットにもAIにもつながない。使い方：python3 -I tools/test_ai_wear_ledger.py
2026-12-14：台帳に新しい組み合わせだけ足す／同じ物は2回足さない／既存の日付を変えない／消さない／壊れた台帳には書かない／実データの15品番"""
import json, os, shutil, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ai_wear_ledger as L

ROOT = os.path.dirname(HERE)
ok = ng = 0
def check(name, got, want):
    global ok, ng
    if got == want:
        ok += 1; print('  OK ' + name)
    else:
        ng += 1; print('  NG %s：got %r want %r' % (name, got, want))

def P(sku, *imgs):
    return {'sku': sku, 'images': ['/assets/products/%s/%s' % (sku.lower(), i) for i in imgs]}

print('[数える]')
live = [P('K1', '01.jpg', 'ai_wear_M01.jpg', '02.jpg'), P('K2', '01.jpg'), P('K3', 'ai_wear_F02.jpg', 'ai_wear_F03.jpg', 'ai_wear_F02.jpg')]
check('ai_wear_ の画像だけを数える（実物の写真・着画なしの品は入らない）・同じ物は1回', L.wear_pairs(live), [('K1', 'ai_wear_M01.jpg'), ('K3', 'ai_wear_F02.jpg'), ('K3', 'ai_wear_F03.jpg')])
check('v2_ など ai_wear_ で始まらない名前・URL の途中の ai_wear_ は数えない', L.wear_pairs([P('K4', 'v2_ai_wear_M01.jpg', 'x_ai_wear_M01.jpg')]), [])
check('画像の無い品・品番の無い品でも落ちない', L.wear_pairs([{'sku': 'K5'}, {'images': ['/a/ai_wear_M01.jpg']}]), [])

print('[足す]')
TODAY = '2026-12-20'
rows = [{'sku': 'K1', 'file': 'ai_wear_M01.jpg', 'first_published': '2026-11-28'}]
new, added = L.merge(rows, L.wear_pairs(live), TODAY)
check('新しい組み合わせだけ、その日の日付で足す', added, [{'sku': 'K3', 'file': 'ai_wear_F02.jpg', 'first_published': TODAY}, {'sku': 'K3', 'file': 'ai_wear_F03.jpg', 'first_published': TODAY}])
check('既存の行の日付を変えない（K1 は 11/28 のまま）', new[0], {'sku': 'K1', 'file': 'ai_wear_M01.jpg', 'first_published': '2026-11-28'})
new2, added2 = L.merge(new, L.wear_pairs(live), '2026-12-21')
check('同じ物は2回足さない（もう一度回しても変わらない）', [new2 == new, added2], [True, []])
new3, added3 = L.merge(new, L.wear_pairs([P('K2', '01.jpg')]), '2026-12-22')
check('ページから消えた物の行は消さない', [new3 == new, added3], [True, []])
new4, added4 = L.merge(new, L.wear_pairs([P('K1', 'ai_wear_M02.jpg')]), '2026-12-23')
check('同じ品番で別のファイルが増えたら、その1行だけ足す', [len(new4), added4], [4, [{'sku': 'K1', 'file': 'ai_wear_M02.jpg', 'first_published': '2026-12-23'}]])

print('[ファイル]')
tmp = tempfile.mkdtemp()
try:
    os.makedirs(os.path.join(tmp, 'data'))
    check('台帳が無い時は空から始める', L.load(tmp), ([], True))
    a1 = L.update(tmp, live, TODAY)
    check('update：初回は3行を足して書く', [len(a1), len(L.load(tmp)[0])], [3, 3])
    body1 = open(os.path.join(tmp, L.LEDGER_FILE), encoding='utf-8').read()
    a2 = L.update(tmp, live, '2027-01-01')
    body2 = open(os.path.join(tmp, L.LEDGER_FILE), encoding='utf-8').read()
    check('update：2回目は何も足さず、ファイルも1文字も変わらない', [a2, body1 == body2], [[], True])
    a3 = L.update(tmp, live + [P('K9', 'ai_wear_M09.jpg')], '2027-01-02')
    rows3 = L.load(tmp)[0]
    check('update：増えた1行だけが足され、前の3行の日付はそのまま', [len(a3), [r['first_published'] for r in rows3]], [1, [TODAY, TODAY, TODAY, '2027-01-02']])
    with open(os.path.join(tmp, L.LEDGER_FILE), 'w', encoding='utf-8') as f:
        f.write('{ これは壊れた台帳')
    broken = open(os.path.join(tmp, L.LEDGER_FILE), encoding='utf-8').read()
    a4 = L.update(tmp, live, '2027-02-01')
    check('台帳が壊れている時は、読めたと言わず・何も書かない（今までの日付を失わない）', [L.load(tmp)[1], a4, open(os.path.join(tmp, L.LEDGER_FILE), encoding='utf-8').read() == broken], [False, [], True])
finally:
    shutil.rmtree(tmp)

print('[実データ（今のサイト）]')
prods = json.load(open(os.path.join(ROOT, 'data/products.json'), encoding='utf-8'))
def release(p):   # build_site.py の release() と同じ決め（公開中だけ数える）
    r = p.get('release')
    if r in ('live', 'draft'):
        return r if p.get('published', True) else 'hidden'
    return 'live' if p.get('published') else 'hidden'
now_live = [p for p in prods if release(p) == 'live']
pairs = L.wear_pairs(now_live)
rows_real, okr = L.load(ROOT)
check('台帳ファイルが読める', okr, True)
check('今の公開中の着画は、台帳に全部ある（足りない行が無い）', [x for x in pairs if (x[0], x[1]) not in {(r['sku'], r['file']) for r in rows_real}], [])
check('台帳の日付はどれも YYYY-MM-DD', all(len(r['first_published']) == 10 and r['first_published'][4] == '-' for r in rows_real), True)
check('今の台帳に、同じ品番×ファイルの重複が無い', len({(r['sku'], r['file']) for r in rows_real}), len(rows_real))
print('  （公開中の着画 %d 点・%d 品番／台帳 %d 行）' % (len(pairs), len({x[0] for x in pairs}), len(rows_real)))

print('\n着用画像の台帳：%s' % ('全部 OK（%d件）' % ok if not ng else 'NG %d件／%d' % (ng, ok + ng)))
sys.exit(1 if ng else 0)
