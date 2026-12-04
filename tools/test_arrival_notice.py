#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tools/arrival_notice.py（入荷の無い水曜の告知・C-1123-01）のテスト。ネットにもAIにもつながない。
使い方：python3 -I tools/test_arrival_notice.py（判定の JS は node で試す。node が無ければ、その分は「飛ばした」と出して失敗にする）"""
import json, os, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import arrival_notice as an

ok = ng = 0
def check(name, got, want):
    global ok, ng
    if got == want:
        ok += 1; print('  OK ' + name)
    else:
        ng += 1; print('  NG %s：got %r want %r' % (name, got, want))

# ---- Python 側 ----
check('一番新しい公開日', an.latest_date([{'published_date': '2026-11-25'}, {'published_date': '2026-11-18T20:10'}, {}, {'published_date': 'x'}]), '2026-11-25')
check('公開日が1つも無ければ空', an.latest_date([{}, {'published_date': ''}]), '')
h = an.html('ja', '2026-11-25')
check('最初は隠してある', 'id="noarr" role="status" hidden data-latest="2026-11-25"' in h, True)
check('日本語の文', '今週の水曜（"+r.m+"/"+r.d+"）は、新着の入荷がありません。' in h, True)
check('英語の文', 'No new arrivals this Wednesday (' in an.html('en', ''), True)
check('変な latest は入れない', 'data-latest=""' in an.html('ja', '"><script>'), True)
check('読む先は announce.json', 'fetch("/data/announce.json"' in h, True)
check('読めない時は理由をコンソールに残す（握りつぶさない）', ['console.warn(' in h, 'throw new Error("HTTP "+x.status)' in h, '.catch(function(){})' in h], [True, True, False])

# ---- 判定（JS）----
JST = 9 * 3600000
CASES = [
    # 名前, meta, 今（日本時間の文字）, latest, 期待
    ('0点の水曜・当日の昼 → 出す', {'publish_date': '2026-12-02', 'count': 0}, '2026-12-02T12:00', '2026-11-25', {'m': 12, 'd': 2}),
    ('前日（火曜）21:00 ちょうど → 出す', {'publish_date': '2026-12-02', 'count': 0}, '2026-12-01T21:00', '2026-11-25', {'m': 12, 'd': 2}),
    ('前日（火曜）20:59 → 出さない', {'publish_date': '2026-12-02', 'count': 0}, '2026-12-01T20:59', '2026-11-25', None),
    ('次の火曜 20:59 → まだ出す', {'publish_date': '2026-12-02', 'count': 0}, '2026-12-08T20:59', '2026-11-25', {'m': 12, 'd': 2}),
    ('次の火曜 21:00 → 出さない', {'publish_date': '2026-12-02', 'count': 0}, '2026-12-08T21:00', '2026-11-25', None),
    ('新着がある週（count 3）→ 出さない', {'publish_date': '2026-12-02', 'count': 3}, '2026-12-02T12:00', '2026-11-25', None),
    ('count が文字の "0" → 出さない', {'publish_date': '2026-12-02', 'count': '0'}, '2026-12-02T12:00', '2026-11-25', None),
    ('count が無い → 出さない', {'publish_date': '2026-12-02'}, '2026-12-02T12:00', '2026-11-25', None),
    ('水曜以降に公開された品がある → 出さない', {'publish_date': '2026-12-02', 'count': 0}, '2026-12-03T12:00', '2026-12-02', None),
    ('水曜でない日付（木曜・手動の試し）→ 出さない', {'publish_date': '2026-12-03', 'count': 0}, '2026-12-03T12:00', '', None),
    ('日付の形が違う → 出さない', {'publish_date': '12/3', 'count': 0}, '2026-12-02T12:00', '', None),
    ('無い日付（2/30）→ 出さない', {'publish_date': '2026-02-30', 'count': 0}, '2026-03-02T12:00', '', None),
    ('中身が空 → 出さない', None, '2026-12-02T12:00', '', None),
    ('latest が空でも、ほかがそろえば出す', {'publish_date': '2026-12-02', 'count': 0}, '2026-12-02T20:30', '', {'m': 12, 'd': 2}),
]
node = shutil.which('node')
if not node:
    ng += 1; print('  NG node が無いので、判定（JS）のテストを飛ばした')
else:
    src = an.JS_DECIDE + '\nvar C=' + json.dumps([[c[1], c[2], c[3]] for c in CASES]) + ';\n' + \
        'console.log(JSON.stringify(C.map(function(c){return noarrDecide(c[0],Date.parse(c[1]+":00+09:00"),c[2]);})));\n'
    with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False, encoding='utf-8') as fp:
        fp.write(src); path = fp.name
    try:
        got = json.loads(subprocess.run([node, path], capture_output=True, text=True, check=True).stdout)
    finally:
        os.unlink(path)
    for c, g in zip(CASES, got):
        check(c[0], g, c[4])

print('\n%d OK / %d NG' % (ok, ng))
sys.exit(1 if ng else 0)
