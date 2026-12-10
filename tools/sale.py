# -*- coding: utf-8 -*-
"""YEAR END SALE の設定（S-1210-01 ②③④⑤）。build_site.py から呼ぶ。この中には ID・鍵・個人名を書かない。

設定の元は data/sale.json（サイト自動化 GAS 80番が、見張りシートのタブ「年末セール_割引率」「年末セール_設定」から書く）。
  {"version":1,"period":{"from":"2026-12-12 00:00","to":"2027-01-01 00:00"},
   "ship":{"closed_from":"2026-12-28","resume":"2027-01-04"},
   "rates":{"K11580":30,"K11616":15}}      ← rates が空 {} なら、割引の札・一覧ページ・フィードの sale_price は何も出ない
割引率は 30 か 15 の整数（％）。それ以外・品番の形が違う物は無視する（壊れたデータの防止）。
割引後の金額（税込）＝ 税込価格 × (100−率)% を「10円未満切り捨て」＝お客様に不利にならない（札の「30%OFF」を下回らない）。
  GAS 80番（決済の金額）と必ず同じ計算：sale_price(full, rate)。ズレたら tools/test_sale.py と gas の scripts/ys_test.js が落ちる。
"""
import json, os, re, datetime

ALLOWED_RATES = (30, 15)
_SKU = re.compile(r'^K\d{5}$')
_JST = datetime.timezone(datetime.timedelta(hours=9))
DEFAULT = {'period': {'from': '2026-12-12 00:00', 'to': '2027-01-01 00:00'},
           'ship': {'closed_from': '2026-12-28', 'resume': '2027-01-04'}, 'rates': {}}
_WD_JA = '月火水木金土日'
_WD_EN = ('Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun')
_DT = re.compile(r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$')
_D = re.compile(r'^\d{4}-\d{2}-\d{2}$')


def sale_price(full, rate):
    """割引後の税込金額（10円未満切り捨て）。rate は 30 か 15。それ以外は割引なし（full のまま）"""
    full = int(full)
    if rate not in ALLOWED_RATES or full <= 0:
        return full
    return (full * (100 - rate) // 100) // 10 * 10


def load(root):
    """data/sale.json を読む。無い・壊れている時は、割引なし（rates 空）の初期値。理由は print に残す（黙らない）"""
    path = os.path.join(root, 'data/sale.json')
    out = {'period': dict(DEFAULT['period']), 'ship': dict(DEFAULT['ship']), 'rates': {}}
    if not os.path.exists(path):
        return out
    try:
        raw = json.load(open(path, encoding='utf-8'))
    except Exception as e:
        print('::warning::data/sale.json が読めません（割引なしで作ります）:', e)
        return out
    if not isinstance(raw, dict):
        print('::warning::data/sale.json の形が違います（割引なしで作ります）')
        return out
    per = raw.get('period')
    if isinstance(per, dict) and _DT.match(str(per.get('from', ''))) and _DT.match(str(per.get('to', ''))):
        out['period'] = {'from': per['from'], 'to': per['to']}
    shp = raw.get('ship')
    if isinstance(shp, dict) and _D.match(str(shp.get('closed_from', ''))) and _D.match(str(shp.get('resume', ''))):
        out['ship'] = {'closed_from': shp['closed_from'], 'resume': shp['resume']}
    rates = raw.get('rates')
    if isinstance(rates, dict):
        for k, v in rates.items():
            if _SKU.match(str(k)) and isinstance(v, int) and not isinstance(v, bool) and v in ALLOWED_RATES:
                out['rates'][k] = v
            elif v not in (None, '', 0):
                print('⚠ sale.json：割引率が30・15以外か品番の形が違うので無視しました', k, v)
    return out


def ms(s):
    """'2026-12-12 00:00'（日本時間）→ epoch ミリ秒"""
    return int(datetime.datetime.strptime(s, '%Y-%m-%d %H:%M').replace(tzinfo=_JST).timestamp() * 1000)


def feed_date_range(period):
    """Meta・Google の sale_price_effective_date：開始 / 終了（終わりは「翌0:00の1分前」＝12/31 23:59）"""
    f = datetime.datetime.strptime(period['from'], '%Y-%m-%d %H:%M')
    t = datetime.datetime.strptime(period['to'], '%Y-%m-%d %H:%M') - datetime.timedelta(minutes=1)
    return f.strftime('%Y-%m-%dT%H:%M') + '+09:00/' + t.strftime('%Y-%m-%dT%H:%M') + '+09:00'


def ship_notice(ship, lang, today):
    """商品ページ・カートに出す年末休業の注意（resume の日を過ぎたら空）。日付は data/sale.json の ship で変えられる"""
    if today >= ship['resume']:
        return ''
    c = datetime.date.fromisoformat(ship['closed_from'])
    r = datetime.date.fromisoformat(ship['resume'])
    last = r - datetime.timedelta(days=1)
    if lang == 'ja':
        return ('%d/%d（%s）〜%d/%d（%s）は年末休業のため、発送は%d/%d（%s）からになります。'
                % (c.month, c.day, _WD_JA[c.weekday()], last.month, last.day, _WD_JA[last.weekday()], r.month, r.day, _WD_JA[r.weekday()]))
    return ('Closed for the year-end holidays from %s %d to %s %d. Orders will be dispatched from %s %d.'
            % (c.strftime('%b'), c.day, last.strftime('%b'), last.day, r.strftime('%b'), r.day))
