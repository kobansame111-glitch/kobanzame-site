# -*- coding: utf-8 -*-
"""海外向けの「送料の目安」「関税・税の目安」（2026-12-10 新規）。

- 料金表：data/shipping_rates.json（日本郵便 EMS・国際エアパケット）／関税表：data/duty_rates.json
- ここでは ①料金表の点検 ②商品の種類から重さの区分を決める ③ブラウザに渡す /assets/intl.json を作る、を担当する。
  計算そのものは assets/intl.js（ブラウザ側）。お客さまが国を選んだ時に、その場で出す。
- 『目安』であって見積りではない。画面には必ず estimate の注記を付ける（INTL_T）。
- 外部のAPI・決済には触らない。お会計（Square）の金額は変えない。
"""
import json, os, re, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHIP_PATH = os.path.join(ROOT, 'data/shipping_rates.json')
DUTY_PATH = os.path.join(ROOT, 'data/duty_rates.json')
COUNTRY_ORDER = ['US', 'TH', 'TW', 'DE', 'TR']   # 選ぶ欄に並べる順

# 重さの区分（梱包込みの発送重量 kg）。上から順に最初に当たったものを使う（細かい名前を先に）。
# 2026-12-10 龍さん指定：Tシャツ0.8kg／スウェット1.2kg。ほかは同じ考え方で置いた仮の値（実測で直す）
WEIGHT_RULES = [
    ('ネックレス', 0.3, 'accessory'), ('ブレスレット', 0.3, 'accessory'), ('ウォレットチェーン', 0.4, 'accessory'),
    ('ベルト', 0.5, 'accessory'), ('帽子', 0.5, 'accessory'), ('雑貨', 0.5, 'accessory'), ('小物', 0.5, 'accessory'),
    ('ブーツ', 2.5, 'shoes'), ('ローファー', 1.5, 'shoes'), ('サンダル', 1.0, 'shoes'), ('靴', 1.5, 'shoes'),
    ('Tシャツ', 0.8, 'apparel'), ('スウェット', 1.2, 'apparel'), ('パーカー', 1.2, 'apparel'), ('ニット', 1.0, 'apparel'),
    ('シャツ', 0.8, 'apparel'), ('スカート', 0.8, 'apparel'), ('ワンピース', 1.0, 'apparel'), ('ベスト', 1.0, 'apparel'),
    ('ワークパンツ', 1.2, 'apparel'), ('デニム', 1.5, 'apparel'), ('パンツ', 1.2, 'apparel'),
    ('レザージャケット', 2.0, 'apparel'), ('ミリタリージャケット', 1.8, 'apparel'), ('デニムジャケット', 1.5, 'apparel'),
    ('ロングコート', 2.5, 'apparel'), ('テーラードジャケット', 1.5, 'apparel'), ('ジャケット', 1.5, 'apparel'), ('アウター', 1.8, 'apparel'),
]
DEFAULT_WEIGHT = (1.5, 'apparel')   # 当たらない種類は少し重めに見る（安全側）。build が一覧に出す


def weight_of(category):
    """種類（例：メンズ／トップス／Tシャツ）→ (発送重量kg, 関税の区分, 既定値を使ったか)"""
    c = str(category or '')
    for key, kg, grp in WEIGHT_RULES:
        if key in c:
            return kg, grp, False
    return DEFAULT_WEIGHT[0], DEFAULT_WEIGHT[1], True


def load():
    return json.load(open(SHIP_PATH, encoding='utf-8')), json.load(open(DUTY_PATH, encoding='utf-8'))


def validate(ship=None, duty=None):
    """料金表の点検。おかしければ ValueError（作りかけのまま公開しない）"""
    if ship is None or duty is None:
        ship, duty = load()
    errs = []
    if not re.match(r'^\d{4}-\d{2}-\d{2}$', str(ship.get('switch_date', ''))):
        errs.append('switch_date')
    if not ship.get('checked_on') or not duty.get('checked_on'):
        errs.append('checked_on（調べた日）が無い')
    if not ship.get('sources') or not any(s.get('url', '').startswith('https://') for s in ship['sources']):
        errs.append('shipping sources')
    for code in COUNTRY_ORDER:
        c, d = ship['countries'].get(code), duty['countries'].get(code)
        if not c or not d:
            errs.append(code + ' が料金表か関税表に無い'); continue
        if not d.get('sources'):
            errs.append(code + ' の関税の出どころURLが無い')
        for s in d.get('sources', []):
            if not s.get('url', '').startswith('https://') or not s.get('checked_on'):
                errs.append(code + ' の出どころに url / checked_on が無い')
        for k in ('apparel', 'shoes', 'accessory'):
            lo, hi = d['duty_pct'][k]
            if not (0 <= lo <= hi <= 100):
                errs.append(code + ' 関税率 ' + k)
        for sv in ('ems', 'air_packet'):
            for which in ('current', 'new'):
                tb = ship['services'][sv]['tables'][which].get(c['zone'])
                if not tb:
                    errs.append('%s %s %s の表が無い' % (code, sv, which)); continue
                gs = [g for g, _ in tb]; ys = [y for _, y in tb]
                if gs != sorted(gs) or ys != sorted(ys):
                    errs.append('%s %s %s の表が昇順でない' % (code, sv, which))
    if errs:
        raise ValueError('海外の料金表の点検で見つかった問題：' + ' / '.join(errs))
    return True


def client_json(ship, duty, items):
    """ブラウザに渡す物。items＝[(sku, 税込価格, 種類, 輸出できない品か)]"""
    out_c = {}
    for code in COUNTRY_ORDER:
        s, d = ship['countries'][code], duty['countries'][code]
        out_c[code] = {'ja': d['ja'], 'en': d['en'], 'zone': s['zone'], 'model': d['model'], 'jpu': d['jpy_per_unit'],
                       'pct': d['duty_pct'], 'vat': d['vat_pct'], 'dm': d['de_minimis'], 'flat': d['flat_duty'],
                       'conf': d['confidence'], 'note_ja': d.get('note_ja', ''), 'note_en': d.get('note_en', '')}
    it = {}
    for sku, price, cat, noexp in items:
        kg, grp, _ = weight_of(cat)
        it[sku] = [kg, int(price), grp] + ([1] if noexp else [])
    sv = ship['services']
    return {'checked_ship': ship['checked_on'], 'checked_duty': duty['checked_on'], 'switch': ship['switch_date'],
            'ems_over': ship['rules']['ems_if_value_over_jpy'], 'ap_max': ship['rules']['air_packet_max_g'],
            'ems': sv['ems']['tables'], 'ap': sv['air_packet']['tables'], 'countries': out_c, 'order': COUNTRY_ORDER, 'items': it}


def default_weight_skus(items):
    return [sku for sku, _, cat, _ in items if weight_of(cat)[2]]
