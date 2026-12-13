#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tools/ring_sizes.py（指輪のサイズ表示）のテスト。ネットにはつながない。使い方：python3 -I tools/test_ring_sizes.py
2026-12-13：data/ring_sizes.json の中身（正本の表と同じか）／仕様表の重ね方／号数を選ぶ欄"""
import copy, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ring_sizes as rs

ok = ng = 0
def check(name, got, want):
    global ok, ng
    if got == want:
        ok += 1; print('  OK ' + name)
    else:
        ng += 1; print('  NG %s：got %r want %r' % (name, got, want))

rules = rs.load()
print('[正本の表（Drive 指輪サイズ_K11601-K11611_2026-12-13.txt）と同じか]')
check('K11603 は 10〜23号の選ぶ欄', rules.get('K11603'), {'select': (10, 23)})
want = {'K11606': 10, 'K11602': 16, 'K11604': 13, 'K11601': 16, 'K11611': 12, 'K11605': 17}
check('ワンサイズ6点の号数', {k: rules.get(k, {}).get('fixed') for k in want}, want)
check('7点だけ', sorted(rules), sorted(list(want) + ['K11603']))

print('[仕様表への重ね方]')
P = lambda sku, spec: {'sku': sku, 'spec': spec}
ps = [P('K11606', [['素材', '銀'], ['サイズ', 'フリー']]), P('K11602', [['素材', '銀']]), P('K11603', []), P('K99999', [['サイズ', 'L']])]
n = rs.apply_specs(ps, rules)
check('重ねた数＝指輪の3点だけ', n, 3)
check('既にある「サイズ」は置き換える', ps[0]['spec'], [['素材', '銀'], ['サイズ', '10号（ワンサイズのみ）']])
check('無ければ先頭に足す', ps[1]['spec'], [['サイズ', '16号（ワンサイズのみ）'], ['素材', '銀']])
check('K11603 は選べる旨', ps[2]['spec'], [['サイズ', '10〜23号（お選びいただけます）']])
check('指輪以外は触らない', ps[3]['spec'], [['サイズ', 'L']])
before = copy.deepcopy(ps); rs.apply_specs(ps, rules)
check('2回重ねても同じ（増えない）', ps, before)

print('[号数を選ぶ欄]')
h = rs.select_html(rules, 'K11603', 'ja')
check('10〜23号の14個＋「選んでください」', h.count('<option'), 15)
check('先頭は空の値（未選択）', '<option value="">サイズを選んでください</option>' in h, True)
check('10号と23号があり、9号・24号は無い', ['value="10"' in h, 'value="23"' in h, 'value="9"' in h, 'value="24"' in h], [True, True, False, False])
check('required と data-sku', ['required' in h, 'data-sku="K11603"' in h], [True, True])
check('ワンサイズの品・指輪以外には欄を付けない', [rs.select_html(rules, 'K11606'), rs.select_html(rules, 'K11272')], ['', ''])
check('英語ページは英語の文', 'Choose a size' in rs.select_html(rules, 'K11603', 'en'), True)

print('[壊れた入力でも止まらない]')
import json, tempfile
d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, 'data'))
open(os.path.join(d, 'data/ring_sizes.json'), 'w').write(json.dumps({'K1': {'fixed': 0}, 'K2': {'select': {'min': 20, 'max': 10}}, 'K3': 'x', 'K4': {'fixed': True}, '_a': 1, 'k5': {'fixed': 9}}))
check('不正な行は飛ばす・小文字の品番は大文字にする', rs.load(d), {'K5': {'fixed': 9}})
open(os.path.join(d, 'data/ring_sizes.json'), 'w').write('{broken')
check('JSON が壊れていても空で返す', rs.load(d), {})
check('ファイルが無ければ空', rs.load(tempfile.mkdtemp()), {})

print('%d OK / %d NG' % (ok, ng))
sys.exit(1 if ng else 0)
