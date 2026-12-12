# -*- coding: utf-8 -*-
"""レンタルスペース「ハコ」の1枚ページ /hako/（2026-12-04 新規・仕様書08「ハコの1枚サイト」）

材料：受付デスク「ハコ_インスタベース掲載文_下書きv1_2026-12-01」。中身は全部 data/hako.json。
- ここ（コード）には、料金・設備などの中身を書かない。data/hako.json に無い節は出さない。
- 定員は出さない（2026-12-04 オーナー「定員っていうのはなんだ…よくわかんない」→ 表示を外す。2026-12-07）。
  data/hako.json に capacity が残っていても、ページには出さない。
- 「ご利用について」（booking_notes・今は「1日1組」）と「運営」（operator・株式会社プラグ）を出す（2026-12-07）。
- enabled が true でない間は、ページを作らない（公開はオーナーの OK のあと）。
- 予約は、このページでは受けない。booking_url（https で始まる予約ページ）があれば、そこへのボタンを出す。
  無ければ「ご予約のページは準備中です。」と出す。支払い・個人情報の入力はこのページに無い。
- 検索に出すのは、予約ページができてから（booking_url が入るまでは noindex）。サイトマップには入れない。
"""
import json
import os

PATH = '/hako/'


def _esc(s):
    return str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')


def load(root):
    """data/hako.json を読む。(cfg, エラーの文) を返す。読めない時は「作らない」設定にし、理由を返す（黙って捨てない）。"""
    try:
        with open(os.path.join(root, 'data/hako.json'), encoding='utf-8') as fp:
            cfg = json.load(fp)
        if not isinstance(cfg, dict):
            return {'enabled': False}, 'data/hako.json の一番外が {} ではありません'
        return cfg, ''
    except Exception as e:
        return {'enabled': False}, type(e).__name__ + ': ' + str(e)[:300]


def _texts(v):
    """文字の一覧だけを通す（空・文字でない物は捨てる）。"""
    if isinstance(v, str):
        v = [v]
    if not isinstance(v, list):
        return []
    return [x.strip() for x in v if isinstance(x, str) and x.strip()]


def booking_url(cfg):
    """予約ページの住所。https で始まり、空白や引用符の無い物だけ通す。"""
    u = cfg.get('booking_url')
    if not isinstance(u, str):
        return ''
    u = u.strip()
    if not u.startswith('https://') or any(c in u for c in ' "\'<>\\\n\r\t'):
        return ''
    return u


def _list(title, items):
    return f'<h2>{_esc(title)}</h2><ul class="hk-list">' + ''.join(f'<li>{_esc(x)}</li>' for x in items) + '</ul>' if items else ''


CSS = """<style>
.hk{max-width:760px;margin:0 auto}
.hk h1{font-size:22px;line-height:1.6;letter-spacing:.04em}
.hk .hk-catch{color:var(--usu);font-size:14px;line-height:1.9;margin:8px 0 22px}
.hk h2{font-size:16px;margin:28px 0 10px;letter-spacing:.06em}
.hk p{line-height:1.9;margin:0 0 10px}
.hk-list{line-height:1.9;margin:0;padding-left:1.2em}
.hk-list li{margin:4px 0}
.hk-book{display:block;width:100%;min-height:52px;font-size:16px;text-align:center;line-height:52px;margin:28px 0 8px}
.hk-prep{padding:14px 16px;border:1px dashed var(--line,#ccc);color:var(--usu);font-size:14px;line-height:1.8;margin:28px 0 8px}
</style>"""


def main_html(cfg):
    """ページの本文（純粋関数・テスト対象）。"""
    title = str(cfg.get('title') or '').strip()
    catch = str(cfg.get('catch') or '').strip()
    intro = ''.join(f'<p>{_esc(x)}</p>' for x in _texts(cfg.get('intro')))
    op = cfg.get('operator').strip() if isinstance(cfg.get('operator'), str) else ''
    url = booking_url(cfg)
    book = (f'<a class="btn kin hk-book" href="{_esc(url)}" target="_blank" rel="noopener">予約ページを開く</a>' if url
            else '<p class="hk-prep">ご予約のページは準備中です。</p>')
    return (CSS + '<main class="wrap page hk">'
            + f'<h1>{_esc(title)}</h1>'
            + (f'<p class="hk-catch">{_esc(catch)}</p>' if catch else '')
            + intro
            + _list('料金', _texts(cfg.get('prices')))
            + _list('ご利用について', _texts(cfg.get('booking_notes')))
            + _list('設備', _texts(cfg.get('equipment')))
            + _list('使い方の例', _texts(cfg.get('uses')))
            + _list('アクセス・入り方', _texts(cfg.get('access')))
            + _list('ご利用のルール', _texts(cfg.get('rules')))
            + (f'<h2>運営</h2><p class="hk-op">{_esc(op)}</p>' if op else '')
            + book + '</main>')


def build(write, head, foot, shop_name, cfg):
    """/hako/ を書き出す。作った時だけ True。enabled が true でない・題が無い時は作らない。"""
    if cfg.get('enabled') is not True:
        return False
    title = str(cfg.get('title') or '').strip()
    if not title:
        print('[hako] data/hako.json に title が無いので、/hako/ は作りません')
        return False
    desc = str(cfg.get('catch') or title).strip()
    write(PATH + 'index.html', head('ja', title + '｜' + shop_name, desc, PATH, noindex=(not booking_url(cfg))) + main_html(cfg) + foot('ja'))
    return True
