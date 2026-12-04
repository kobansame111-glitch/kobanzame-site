#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tools/hako_page.py（レンタルスペース「ハコ」の1枚ページ）のテスト。ネットにもAIにもつながない。使い方：python3 -I tools/test_hako_page.py"""
import json, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hako_page as hp

ROOT = os.path.dirname(HERE)
ok = ng = 0
def check(name, got, want):
    global ok, ng
    if got == want:
        ok += 1; print('  OK ' + name)
    else:
        ng += 1; print('  NG %s：got %r want %r' % (name, got, want))

def run(cfg):
    out = {}
    made = hp.build(lambda p, t: out.__setitem__(p, t),
                    lambda lang, title, desc, path, noindex=False: '[HEAD %s|%s|noindex=%s]' % (title, path, noindex),
                    lambda lang: '[FOOT]', '店', cfg)
    return made, out

# ---- 置いてある設定（data/hako.json）----
cfg, err = hp.load(ROOT)
check('data/hako.json が読める', err, '')
check('置いてある設定は enabled: false（Merge しただけでは公開されない）', cfg.get('enabled'), False)
check('置いてある設定ではページを作らない', run(cfg), (False, {}))

# ---- enabled にした時 ----
on = dict(cfg, enabled=True)
made, out = run(on)
page = out.get('/hako/index.html', '')
check('enabled: true で /hako/ を1枚だけ作る', [made, sorted(out)], [True, ['/hako/index.html']])
check('予約ページが無い間は noindex', 'noindex=True' in page, True)
check('予約ページが無い間は「準備中」', '<p class="hk-prep">ご予約のページは準備中です。</p>' in page, True)
check('予約ページが無い間はボタンを出さない', 'hk-book"' in page, False)
for key in ('intro', 'prices', 'equipment', 'uses', 'access', 'rules'):
    check('材料の文がそのまま出る：' + key, all(hp._esc(x) in page for x in cfg[key]), True)
check('定員が出る', '<h2>定員</h2><ul class="hk-list"><li>4名</li></ul>' in page, True)
check('「敷地内」と書かない（材料の決まり）', '敷地内' in page, False)

# ---- 予約ページ ----
with_url = dict(on, booking_url='https://example.com/space/1')
made, out = run(with_url)
page = out['/hako/index.html']
check('予約ページがあればボタン', 'href="https://example.com/space/1" target="_blank" rel="noopener">予約ページを開く</a>' in page, True)
check('予約ページがあれば検索に出す', 'noindex=False' in page, True)
for bad in ('http://example.com/', 'javascript:alert(1)', 'https://a.example/"><script>', 'https://a.example/ x', '', None, 5):
    check('通さない予約ページの住所：%r' % (bad,), hp.booking_url({'booking_url': bad}), '')

# ---- 安全側 ----
check('enabled が文字の "true" では作らない', run(dict(cfg, enabled='true')), (False, {}))
check('題が無ければ作らない', run({'enabled': True}), (False, {}))
check('無い節は見出しごと出さない', '<h2>料金</h2>' in hp.main_html({'title': 'x'}), False)
check('文はエスケープする', '&lt;b&gt;' in hp.main_html({'title': 'x', 'rules': ['<b>']}), True)
with tempfile.TemporaryDirectory() as d:
    os.makedirs(os.path.join(d, 'data'))
    check('設定が無い時は作らない設定＋理由', [hp.load(d)[0], bool(hp.load(d)[1])], [{'enabled': False}, True])
    open(os.path.join(d, 'data/hako.json'), 'w').write('[1]')
    check('形が違う時も作らない設定＋理由', [hp.load(d)[0], bool(hp.load(d)[1])], [{'enabled': False}, True])

print('\n%d OK / %d NG' % (ok, ng))
sys.exit(1 if ng else 0)
