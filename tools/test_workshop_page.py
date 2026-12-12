# -*- coding: utf-8 -*-
"""天然石ワークショップのページ（/workshop/・/en/workshop/）の試し（2026-12-12）。使い方：python3 tools/test_workshop_page.py
コピーを作って、日付を決めて（SITE_TODAY）2回組み立て、1/8 の前と後で出る物を確かめる。本物のファイルは変えない。
見るもの：天然石が革小物より上／先着の文の言い方（「通常◯円のところ」「期間限定」「残りわずか」を使わない）／1/8 の前後の表示／日付のスクリプト／メニューの文字
"""
import os, re, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
ng = 0; n = 0
def check(name, ok, extra=''):
    global ng, n
    n += 1
    if not ok: ng += 1
    print(('  OK ' if ok else '  NG ') + name + ('' if ok else '  ' + str(extra)[:300]))
def build(day, tmp):
    dst = os.path.join(tmp, day)
    shutil.copytree(ROOT, dst, ignore=shutil.ignore_patterns('.git', 'node_modules'))
    r = subprocess.run([sys.executable, os.path.join(dst, 'tools/build_site.py')], cwd=dst, env=dict(os.environ, SITE_TODAY=day), capture_output=True, text=True)
    return dst, r
def main_of(path):
    h = open(path, encoding='utf-8').read()
    return h, re.search(r'<main.*?</main>', h, re.S).group(0)
with tempfile.TemporaryDirectory() as tmp:
    for day, booking in (('2026-12-20', False), ('2027-01-08', True)):
        print('\n[%s]' % day)
        dst, r = build(day, tmp)
        check('サイトを組み立てられる', r.returncode == 0, r.stderr[-300:])
        for lang, path in (('ja', 'workshop/index.html'), ('en', 'en/workshop/index.html')):
            h, m = main_of(os.path.join(dst, path))
            check('%s：天然石が革小物より上' % lang, m.find('id="stone-beads"') != -1 and m.find('id="stone-beads"') < m.find('id="leather"'))
            check('%s：先着の文が1つ・終了の文は隠れている' % lang, m.count('data-ws-early>') == 1 and 'data-ws-early-end style="display:none"' in m)
            visible = re.sub(r'<script.*?</script>', '', m, flags=re.S)
            for bad in (('通常', '期間限定', '残りわずか', 'ふだん', '！') if lang == 'ja' else ('limited time', 'only a few left', 'regular price', 'usually')):
                check('%s：「%s」を使っていない' % (lang, bad), bad not in visible, bad)
            check('%s：「残り◯名」の人数をこのページに出していない' % lang, not re.search(r'残り\s*\d|\bleft\b', visible.replace('ws-early', '')) )
            pre = re.search(r'<p class="ws-off" role="note" data-ws-pre="2027-01-08"([^>]*)>', m)
            book = re.search(r'<a class="btn kin" href="/reserve/\?c=stone-beads" rel="noopener" data-ws-book="2027-01-08"([^>]*)>', m)
            check('%s：「1月8日から」と予約ボタンの両方がある（日付のスクリプトが切り替える）' % lang, bool(pre and book))
            check('%s：ビルドの日付どおりの最初の表示（%s）' % (lang, '予約ボタン' if booking else '1月8日から受付'),
                  bool(pre and book) and (('display:none' in pre.group(1)) == booking) and (('display:none' in book.group(1)) == (not booking)))
            check('%s：日本時間の日付で切り替えるスクリプトがある' % lang, '324e5' in h and 'data-ws-pre' in h and '?r=reserve' in h)
        nav = re.findall(r'<a class="n" href="/workshop/">([^<]*)</a>', open(os.path.join(dst, 'workshop/index.html'), encoding='utf-8').read())
        check('メニューの文字：%s' % ('ワークショップ' if booking else 'ワークショップ（1月8日から予約）'), nav[:1] == (['ワークショップ'] if booking else ['ワークショップ（1月8日から予約）']), nav)
        rh = open(os.path.join(dst, 'reserve/index.html'), encoding='utf-8').read()
        check('予約画面：確認画面と「この内容で予約を確定する」がある', 'id="rv-step5"' in rh and 'この内容で予約を確定する' in rh)
        check('予約画面：サイトマップに入れない・noindex（今までどおり）', 'noindex' in rh and '/reserve/' not in open(os.path.join(dst, 'sitemap.xml'), encoding='utf-8').read())
print('\nNG %d件／%d' % (ng, n) if ng else '\nワークショップのページ：全部 OK（%d件）' % n)
sys.exit(1 if ng else 0)
