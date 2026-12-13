#!/usr/bin/env python3
"""部品方式（レゴ方式）の試しで、着せる商品10点を選ぶ（2026-12-13・AI は呼ばない＝0円）

使い方（リポジトリの一番上のフォルダで）： python3 tools/lego_select.py
ルール：販売中（status=available・published）で実寸あり。
  ズボン：ウエスト（実寸の数字は一周の長さ。平置きと書いてあれば×2）がモデルの −4〜+8cm、股下がモデルの −3〜+6cm。
  上（アウター・トップス）：身幅×2 がモデルの胸囲（バスト）の −4〜+20cm。
"""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import photo_v2 as P

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BODY = {k: v for k, v in json.load(open(os.path.join(ROOT, 'tools', 'model_body.json'), encoding='utf-8')).items() if not k.startswith('_')}
PRODUCTS = {p['sku']: p for p in json.load(open(os.path.join(ROOT, 'data', 'products.json'), encoding='utf-8'))}


def waist_full(p):
    """ズボンのウエスト（一周・cm）。「平置き：ウエスト36」のように平置きなら×2。無ければ None"""
    v = P.spec_cm(p, 'ウエスト')
    if v is None:
        return None
    text = ' '.join(f'{k} {x}' for k, x in p['spec'])
    return v * 2 if re.search(r'平置き[：:]\s*ウエスト', text) else v


def pants_fit(sku, mid):
    p = PRODUCTS[sku]; b = BODY[mid]
    w, g = waist_full(p), P.spec_cm(p, '股下')
    if w is None or g is None:
        return None
    dw, dg = w - b['ウエスト'], g - b['股下']
    return dict(waist=w, inseam=g, dw=dw, dg=dg, ok=(-4 <= dw <= 8 and -3 <= dg <= 6))


def top_fit(sku, mid):
    p = PRODUCTS[sku]; b = BODY[mid]
    m = P.spec_cm(p, '身幅')
    if m is None:
        return None
    d = m * 2 - (b.get('胸囲') or b.get('バスト'))
    return dict(chest=m * 2, d=d, ok=-4 <= d <= 20)


if __name__ == '__main__':
    for sku in sys.argv[1:] or []:
        for mid in BODY:
            print(sku, mid, pants_fit(sku, mid) if P.garment_kind(PRODUCTS[sku]) == 'bottom' else top_fit(sku, mid))
