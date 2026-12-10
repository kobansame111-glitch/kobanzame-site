# -*- coding: utf-8 -*-
"""tools/photo_hidden.py のテスト（python3 tools/test_photo_hidden.py）。一時フォルダで動かし、実データは触らない。"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_hidden as ph

ok = bad = 0


def check(name, cond):
    global ok, bad
    if cond:
        ok += 1
    else:
        bad += 1
        print('NG:', name)


def prods():
    return [
        {'sku': 'K1', 'images': ['/assets/products/k1/v2_front.jpg', '/assets/products/k1/02.jpg', '/assets/products/k1/15.jpg', '/assets/products/k1/16.jpg'],
         'thumb': '/assets/products/k1/v2_thumb.jpg'},
        {'sku': 'K2', 'images': ['/assets/products/k2/01.jpg', '/assets/products/k2/02.jpg'], 'thumb': '/assets/products/k2/01.jpg'},
        {'sku': 'K3', 'images': ['/assets/products/k3/09.jpg'], 'thumb': ''},
        {'sku': 'K4', 'images': ['https://assets.mercari-shops-static.com/-/large/plain/abc.jpg', '/assets/products/k4/15.jpg']},
    ]


with tempfile.TemporaryDirectory() as root:
    os.makedirs(os.path.join(root, 'data'))
    # ファイルが無い → 何もしない
    ps = prods()
    check('ファイル無しは0枚', ph.apply_hidden(root, ps) == 0 and ps == prods())
    ph.hide(root, ['k1/15.jpg', 'k1/16.jpg', 'k2/01.jpg', 'k3/09.jpg', 'k4/15.jpg', 'k9/99.jpg'])
    d = json.load(open(os.path.join(root, 'data/photo_hidden.json'), encoding='utf-8'))
    check('品番は大文字で書かれる', set(d) == {'K1', 'K2', 'K3', 'K4', 'K9'})
    ps = prods()
    n = ph.apply_hidden(root, ps)
    check('外した枚数（K1の2枚＋K2の1枚＋K4の1枚）', n == 4)
    check('K1：対象だけ消える', ps[0]['images'] == ['/assets/products/k1/v2_front.jpg', '/assets/products/k1/02.jpg'])
    check('K1：サムネイルは対象でないのでそのまま', ps[0]['thumb'] == '/assets/products/k1/v2_thumb.jpg')
    check('K2：1枚目が対象 → 次の写真が1枚目', ps[1]['images'][0] == '/assets/products/k2/02.jpg')
    check('K2：サムネイルが対象 → 次の写真になる', ps[1]['thumb'] == '/assets/products/k2/02.jpg')
    check('K3：外すと0枚になる品は触らない', ps[2]['images'] == ['/assets/products/k3/09.jpg'])
    check('K4：メルカリの写真は残り、対象の自前写真だけ外れる', ps[3]['images'] == ['https://assets.mercari-shops-static.com/-/large/plain/abc.jpg'])
    check('品番が無い商品（K9）は何も起きない', len(ps) == 4)
    # 戻す
    ph.unhide(root, ['k1/15.jpg'])
    ps = prods()
    ph.apply_hidden(root, ps)
    check('戻した写真は出る', '/assets/products/k1/15.jpg' in ps[0]['images'] and '/assets/products/k1/16.jpg' not in ps[0]['images'])
    # 説明キーは残る・壊れたファイルは何も外さない
    fp = os.path.join(root, 'data/photo_hidden.json')
    d = json.load(open(fp, encoding='utf-8')); d['_説明'] = 'x'; json.dump(d, open(fp, 'w', encoding='utf-8'))
    ph.hide(root, ['k5/01.jpg'])
    check('説明キーが残る', json.load(open(fp, encoding='utf-8')).get('_説明') == 'x')
    check('説明キーは品番として扱わない', '_説明' not in ph.load(root))
    open(fp, 'w').write('{壊れた')
    ps = prods()
    check('壊れたファイルのときは何も外さない', ph.apply_hidden(root, ps) == 0 and ps == prods())
    try:
        ph._split('15.jpg')
        check('品番の無い指定は断る', False)
    except ValueError:
        check('品番の無い指定は断る', True)

# 実データ：外す写真のファイルが実在し、products.json の images に入っている（書き間違いの検出）
real = ph.load()
prods_real = {p['sku'].upper(): p for p in json.load(open(os.path.join(ph.ROOT, 'data/products.json'), encoding='utf-8'))}
for sku, names in real.items():
    for nm in names:
        check(f'{sku}/{nm} の写真ファイルがある', os.path.exists(os.path.join(ph.ROOT, 'assets/products', sku.lower(), nm)))
        check(f'{sku}/{nm} は今の images に入っている', any(u.endswith('/' + nm) for u in prods_real.get(sku, {}).get('images', [])))
check('実データ：外しても1枚目は残る', all(prods_real[s]['images'] for s in real if s in prods_real))

print(f'{ok} OK / {bad} NG')
sys.exit(1 if bad else 0)
