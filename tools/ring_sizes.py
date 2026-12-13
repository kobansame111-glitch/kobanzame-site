# -*- coding: utf-8 -*-
"""指輪の「サイズ」表示（2026-12-13 龍さん）。

決まり（正本＝Drive「指輪サイズ_K11601-K11611_2026-12-13.txt」。中身は data/ring_sizes.json に写した）：
  - fixed（ワンサイズのみ）：選ぶ欄は付けない。商品ページの仕様表に「サイズ：◯号（ワンサイズのみ）」と出す。
  - select（K11603）：商品ページに号数を選ぶ欄（10〜23号）を付ける。選ばないと「購入する」「カートに入れる」は進まない。
    選んだ号数は購入の依頼に入れて GAS 63c 番へ送り、Square の注文（明細の名前と支払いメモ）に残る。
  - 在庫はどれも1点物で1。サイズごとには分けない＝商品は1つのままなので、どの号数で売れても全サイズが SOLD になる。
  - 値段は Square の登録価格のまま（ここでは触らない）。

なぜ別ファイルか：data/products.json は下書きづくり（67番）・公開（61番）・在庫見張り（60番）の GAS が書き直す。
  サイズをそこに書くと上書きされるので、data/ring_sizes.json に置いて、サイトを作るときに重ねる（photo_hidden.py と同じ考え方）。
"""
import html
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILE = 'data/ring_sizes.json'

# 画面の文（th・zh-tw のページは英語を使う）
TEXT = {
    'ja': {'label': 'サイズ（号）', 'ph': 'サイズを選んでください', 'opt': '{n}号',
           'note': 'どのサイズでも在庫は共通の1点です。選んだ号数はご注文に記録されます。',
           'fixed': '{n}号（ワンサイズのみ）', 'select': '{a}〜{b}号（お選びいただけます）'},
    'en': {'label': 'Ring size (Japanese size)', 'ph': 'Choose a size', 'opt': 'Size {n}',
           'note': 'One piece in stock, shared by all sizes. The size you choose is recorded with your order.',
           'fixed': 'Size {n} (one size only)', 'select': 'Size {a}-{b} (you can choose)'},
}


def _int(v):
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def load(root=ROOT):
    """{品番: {'fixed': n} か {'select': (最小, 最大)}}。形が違う行は飛ばす（サイトづくりを止めない）"""
    fp = os.path.join(root, FILE)
    if not os.path.exists(fp):
        return {}
    try:
        with open(fp, encoding='utf-8') as f:
            raw = json.load(f)
    except (OSError, ValueError) as e:
        print(f'  [指輪サイズ] 読めず、表示を飛ばします: {e!r}')
        return {}
    out = {}
    for sku, r in raw.items():
        if sku.startswith('_') or not isinstance(r, dict):
            continue
        if _int(r.get('fixed')) and 1 <= r['fixed'] <= 40:
            out[sku.upper()] = {'fixed': r['fixed']}
        elif isinstance(r.get('select'), dict):
            a, b = _int(r['select'].get('min')), _int(r['select'].get('max'))
            if a and b and 1 <= a <= b <= 40:
                out[sku.upper()] = {'select': (a, b)}
    return out


def spec_value(rule, lang='ja'):
    t = TEXT['ja' if lang == 'ja' else 'en']
    if 'fixed' in rule:
        return t['fixed'].format(n=rule['fixed'])
    a, b = rule['select']
    return t['select'].format(a=a, b=b)


def apply_specs(products, rules):
    """仕様表の「サイズ」を正本の言い方に置き換える（無ければ先頭に足す）。置き換えた商品の数を返す"""
    n = 0
    for p in products:
        rule = rules.get(str(p.get('sku', '')).upper())
        if not rule:
            continue
        spec = [list(x) for x in p.get('spec', [])]
        val = spec_value(rule)
        for x in spec:
            if x[0] == 'サイズ':
                x[1] = val
                break
        else:
            spec.insert(0, ['サイズ', val])
        p['spec'] = spec
        n += 1
    return n


def select_range(rules, sku):
    """選ぶ欄を付ける品なら (最小, 最大)、そうでなければ None"""
    r = rules.get(str(sku).upper())
    return r['select'] if r and 'select' in r else None


def select_html(rules, sku, lang='ja'):
    """号数を選ぶ欄（select）。付けない品は空の文字"""
    rg = select_range(rules, sku)
    if not rg:
        return ''
    t = TEXT['ja' if lang == 'ja' else 'en']
    opts = ''.join(f'<option value="{n}">{html.escape(t["opt"].format(n=n))}</option>' for n in range(rg[0], rg[1] + 1))
    return (f'<div class="sizepick"><label for="ringsize">{html.escape(t["label"])}</label>'
            f'<select id="ringsize" class="ringsize" data-sku="{html.escape(str(sku))}" required>'
            f'<option value="">{html.escape(t["ph"])}</option>{opts}</select>'
            f'<p class="ship">{html.escape(t["note"])}</p></div>')
