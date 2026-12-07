# -*- coding: utf-8 -*-
"""カスタムプリント /custom/ の受付開始（open_at・2026-12-07）のテスト（ネットにつながない・python3 tools/test_custom_countdown.py）
見る所：open_at の前に作ったページはカウントダウンの箱と押せない注文ボタン／後に作ったページは箱なし／open_at なしは今までどおり。
ブラウザでの動き（1秒ごとの数字・0 で押せる・紙吹雪）は tools/test_custom_order.js で見る。"""
import json
import os
import re
import sys
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import custom_page  # noqa: E402

ok = ng = 0


def check(name, got, want):
    global ok, ng
    if got == want:
        ok += 1
        print('  OK ' + name)
    else:
        ng += 1
        print('  NG ' + name + '：got ' + repr(got) + ' want ' + repr(want))


def gen(cfg_over, now):
    cfg = json.load(open(os.path.join(ROOT, 'data/custom.json'), encoding='utf-8'))
    cfg['enabled'] = True
    cfg.update(cfg_over)
    for k in [k for k, v in cfg_over.items() if v is None]:
        cfg.pop(k, None)
    out = {}
    custom_page.build(lambda p, h: out.__setitem__(p, h), lambda *a, **k: '<body>', lambda *a: '</body>', 'https://example.invalid/exec', 'テスト', cfg, now=now)
    return out


def cfg_js(html):
    m = re.search(r',CFG=(\{.*?\});\n', html, re.S)
    return json.loads(m.group(1))


def order_btn(html):
    m = re.search(r'<button[^>]*id="cp-order"[^>]*>([^<]*)</button>', html)
    return m.group(0), m.group(1)


print('[カスタムプリント 受付の開始（open_at）]')
OPEN = '2026-12-08T20:00:00+09:00'
before = datetime(2026, 12, 8, 10, 59, 59, tzinfo=timezone.utc)
after = datetime(2026, 12, 8, 11, 0, 0, tzinfo=timezone.utc)

oi = custom_page.open_info({'open_at': OPEN})
check('open_info：UTC の絶対時刻は 2026-12-08T11:00:00Z', oi['utc'], '2026-12-08T11:00:00Z')
check('open_info：ミリ秒', oi['ms'], 1796727600000)
check('open_info：表示は 2026.12.08 TUE 20:00 JST・12/8 20:00', [oi['label'], oi['short']], ['2026.12.08 TUE 20:00 JST', '12/8 20:00'])
check('open_info：時差なしは日本時間として読む', custom_page.open_info({'open_at': '2026-12-08T20:00:00'})['utc'], '2026-12-08T11:00:00Z')
check('open_info：UTC（Z）で書いても同じ', custom_page.open_info({'open_at': '2026-12-08T11:00:00Z'})['ms'], oi['ms'])
check('open_info：無い・読めないときは None（止めない）', [custom_page.open_info({}), custom_page.open_info({'open_at': 'あした'})], [None, None])
check('data/custom.json の open_at は 2026-12-08 20:00 JST・confetti は true',
      [custom_page.open_info(json.load(open(os.path.join(ROOT, 'data/custom.json'), encoding='utf-8')))['utc'],
       json.load(open(os.path.join(ROOT, 'data/custom.json'), encoding='utf-8')).get('confetti')], ['2026-12-08T11:00:00Z', True])

h = gen({'open_at': OPEN, 'confetti': True}, before)['/custom/index.html']
tag, text = order_btn(h)
check('開始前に作る：カウントダウンの箱がある（OPENS IN・OPEN まで あと・日時）',
      ['id="cp-cd"' in h, 'OPENS IN' in h, 'OPEN まで あと' in h, '2026.12.08 TUE 20:00 JST' in h], [True, True, True, True])
check('開始前に作る：注文ボタンは disabled・文字は「12/8 20:00 から注文できます」', ['disabled' in tag, text], [True, '12/8 20:00 から\n注文できます'])
check('開始前に作る：待合室（白抜きのサメ・ONLINE RELEASE・スクロールの合図・NOW OPEN の用意）が本文の前にある',
      ['/assets/custom/01.png' in h[:h.find('<main')], 'ONLINE RELEASE' in h, '型・柄・見本は今から見られます' in h, 'NOW OPEN' in h, h.find('id="cp-cd"') < h.find('<main')], [True, True, True, True, True])
c = cfg_js(h)
check('開始前に作る：画面の設定に openAt（UTC ミリ秒）と confetti', [c['openAt'], c['openShort'], c['confetti']], [oi['ms'], '12/8 20:00', True])
check('開始前に作る：型・サイズ・見本の場所はそのまま（見られる）', ['id="cp-presets"' in h, 'id="cp-sizes"' in h, 'id="cp-preview"' in h], [True, True, True])

h2 = gen({'open_at': OPEN, 'confetti': True}, after)['/custom/index.html']
tag2, text2 = order_btn(h2)
check('開始後に作る：カウントダウンの箱は無い', 'id="cp-cd"' in h2, False)
check('開始後に作る：ボタンの文字は「お支払いへ進む」', text2, 'お支払いへ進む')
check('開始後に作る：openAt は残す（初回の紙吹雪のため）', cfg_js(h2)['openAt'], oi['ms'])

out3 = gen({'open_at': None}, before)
h3 = out3['/custom/index.html']
check('open_at なし：箱なし・openAt は null・紙吹雪なし・ボタンは「お支払いへ進む」', ['id="cp-cd"' in h3, cfg_js(h3)['openAt'], cfg_js(h3)['confetti'], order_btn(h3)[1]], [False, None, False, 'お支払いへ進む'])

ht = gen({'open_at': OPEN, 'confetti': True}, before).get('/custom/test/index.html', '')
check('テスト用ページ（/custom/test/）は開始時刻で止めない', [bool(ht), 'id="cp-cd"' in ht, cfg_js(ht)['openAt'] if ht else 'x'], [True, False, None])

print('[カスタムプリント 受付の終了（close_at・2026-12-08）]')
CLOSE = '2026-12-20T23:59:59+09:00'
ci = custom_page.close_info({'close_at': CLOSE})
check('close_info：UTC は 2026-12-20T14:59:59Z・表示は 12/20（日）23:59', [ci['utc'], ci['short']], ['2026-12-20T14:59:59Z', '12/20（日）23:59'])
check('close_info：無い・読めないときは None（終わらない）', [custom_page.close_info({}), custom_page.close_info({'close_at': 'そのうち'})], [None, None])
check('data/custom.json の close_at は 2026-12-20 23:59:59 JST',
      custom_page.close_info(json.load(open(os.path.join(ROOT, 'data/custom.json'), encoding='utf-8')))['utc'], '2026-12-20T14:59:59Z')
endb = datetime(2026, 12, 20, 14, 59, 58, tzinfo=timezone.utc)
enda = datetime(2026, 12, 20, 14, 59, 59, tzinfo=timezone.utc)
h4 = gen({'open_at': OPEN, 'close_at': CLOSE}, after)['/custom/index.html']
check('受付中に作る：「期間限定｜受付は 12/20（日）23:59 まで」の1行・ボタンは「お支払いへ進む」',
      ['期間限定｜受付は <b>12/20（日）23:59</b> まで' in h4, order_btn(h4)[1]], [True, 'お支払いへ進む'])
check('受付中に作る：画面の設定に closeAt（UTC ミリ秒）と closeShort', [cfg_js(h4)['closeAt'], cfg_js(h4)['closeShort']], [ci['ms'], '12/20（日）23:59'])
check('終了の1秒前に作る：まだ受付中', order_btn(gen({'open_at': OPEN, 'close_at': CLOSE}, endb)['/custom/index.html'])[1], 'お支払いへ進む')
h5 = gen({'open_at': OPEN, 'close_at': CLOSE}, enda)['/custom/index.html']
tag5, text5 = order_btn(h5)
check('終了の後に作る：ボタンは disabled・「受付は終了しました」・「で終了しました」の1行・待合室なし',
      ['disabled' in tag5, text5, '12/20（日）23:59 で終了しました' in h5, 'id="cp-cd"' in h5], [True, '受付は\n終了しました', True, False])
h6 = gen({'open_at': OPEN, 'close_at': CLOSE}, before)['/custom/index.html']
check('開始前に作る：待合室はそのまま・「まで」の1行もある', ['id="cp-cd"' in h6, '受付は <b>12/20（日）23:59</b> まで' in h6], [True, True])
h7 = gen({'open_at': OPEN, 'close_at': None}, after)['/custom/index.html']
check('close_at なし：「まで」の1行なし・closeAt は null', ['id="cp-close"' in h7, cfg_js(h7)['closeAt']], [False, None])
ht2 = gen({'open_at': OPEN, 'close_at': CLOSE}, enda).get('/custom/test/index.html', '')
check('テスト用ページは終了時刻でも止めない', [order_btn(ht2)[1], 'id="cp-close"' in ht2, cfg_js(ht2)['closeAt']], ['お支払いへ進む', False, None])

print('\nNG ' + str(ng) + '件／' + str(ok + ng) if ng else '\n受付の開始：全部 OK（' + str(ok) + '件）')
sys.exit(1 if ng else 0)
