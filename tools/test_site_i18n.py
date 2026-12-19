#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tools/site_i18n.py（タイ語 /th/・繁体字 /zh-tw/ を足す部品）と、訳のデータの点検。ネットにもAIにもつながない。
使い方：python3 -I tools/test_site_i18n.py
見る物：①部品の動き ②画面の文の訳（data/i18n/*.json）：タグ・{札}・数字が英語と同じ／連絡先を書いていない
③商品の訳（data/products_th.json・products_zh_tw.json）：品番が実在・7項目・数字（実寸・年代）が英語と同じ・ブランド名を訳していない・値段を書いていない
④訳の見出し（英語の文）が、tools/build_site.py・tools/site_extras.py の英語の文と1字も違わないこと（違うと訳が当たらず英語のまま出る）"""
import json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import site_i18n as I

ROOT = os.path.dirname(HERE)
ok = ng = 0
def check(name, got, want):
    global ok, ng
    if got == want:
        ok += 1; print('  OK ' + name)
    else:
        ng += 1; print('  NG %s：got %r want %r' % (name, got, want))

# ---- ① 部品 ----
check('住所の頭：日本語・英語・タイ語・繁体字', [I.prefix(x) for x in ('ja', 'en', 'th', 'zh-tw')], ['', '/en', '/th', '/zh-tw'])
check('<html lang>：日本語・英語は今までどおり', [I.html_lang(x) for x in ('ja', 'en', 'th', 'zh-tw')], ['ja', 'en', 'th', 'zh-TW'])
check('og:locale：日本語・英語は今までどおり', [I.og_locale(x) for x in ('ja', 'en', 'th', 'zh-tw')], ['ja_JP', 'en_US', 'th_TH', 'zh_TW'])
check('期間限定の告知は英語の文を使う', [I.base_lang(x) for x in ('ja', 'en', 'th', 'zh-tw')], ['ja', 'en', 'en', 'en'])
check('足した言語にあるページ', [I.extra_path('th', p) for p in ('/', '/journal/', '/journal/k1-a/', '/cart/', '/favorites/', '/tokushoho/', '/404.html')],
      ['/th/', '/th/journal/', '/th/journal/k1-a/', '/th/cart/', '/th/favorites/', '/th/tokushoho/', '/th/404.html'])
check('足した言語に無いページ（英語のページへつなぐ）', [I.extra_path('zh-tw', p) for p in ('/guide/', '/privacy/', '/blog/', '/blog/x/', '/news/', '/workshop/', '/sold/', '/journal/a/b/')], [None] * 8)
check('日本語・英語には足した言語の住所を作らない', [I.extra_path('en', '/'), I.extra_path('ja', '/')], [None, None])
check('足した言語のパス → 日本語のパス', [I.strip_prefix('th', '/th/'), I.strip_prefix('zh-tw', '/zh-tw/journal/x/'), I.strip_prefix('th', '/thanks/'), I.strip_prefix('ja', '/journal/')],
      ['/', '/journal/x/', '/thanks/', '/journal/'])
check('足した言語のページかどうか', [I.is_extra_path(p) for p in ('/th/', '/th/404.html', '/zh-tw/cart/index.html', '/en/', '/thanks/', '/')], [True, True, True, False, False, False])
check('文の中の /en/ の付け替え（ある ページだけ）',
      [I.repath('th', '/en/#list'), I.repath('th', '/en/tokushoho/'), I.repath('zh-tw', '<a href="/en/journal/x/">'), I.repath('th', '/en/legal/'), I.repath('th', '/en/guide/'),
       I.repath('th', 'https://example.com/en/'), I.repath('en', '/en/#list'), I.repath('th', '/en/')],
      ['/th/#list', '/th/tokushoho/', '<a href="/zh-tw/journal/x/">', '/en/legal/', '/en/guide/', 'https://example.com/en/', '/en/#list', '/th/'])

class _T(I.Tr):   # ファイルを読まずに試す
    def __init__(self, ui, keep, ph):
        self.ph, self.ui, self.keep = ph, {'th': ui}, {'th': set(keep)}
        self.missing = {'th': {}}
t = _T({'Cart': 'ตะกร้า', 'Mail us at {email}.': 'อีเมล {email}', 'See <b>{n}</b>': 'ดู <b>{n}</b>'}, ['SOLD OUT'], {'{email}': 'shop@example.com'})
check('訳す・日本語と英語はそのまま', [t.t('th', 'Cart'), t.t('en', 'Cart'), t.t('ja', 'Cart')], ['ตะกร้า', 'Cart', 'Cart'])
check('連絡先は札（{email}）にして引き、出す時に戻す', t.t('th', 'Mail us at shop@example.com.'), 'อีเมล shop@example.com')
check('訳が無い文は英語のまま返して覚える', [t.t('th', 'Unknown text'), list(t.missing['th'])], ['Unknown text', ['Unknown text']])
t.missing['th'].clear()
check('サイトの中の住所だけの文（/en/#list など）は「訳が無い」に数えない（2026-12-07 点検）', [t.t('th', '/en/#list'), t.t('th', '/blog/'), list(t.missing['th'])], ['/en/#list', '/blog/', []])
t.missing['th'].clear()
_sels = [s.strip() for m in re.findall(r'([^{}]+)\{[^{}]*\}', re.sub(r'@media\([^)]*\)\{', '', I.EXTRA_CSS)) for s in m.split(',')]
check('足した言語の CSS は th・zh-TW のページだけに効く（日本語・英語の見た目を変えない・2026-12-07）',
      [s for s in _sels if not s.startswith(('html:lang(th)', 'html:lang(zh-TW)'))], [])
check('英字の無い文・連絡先だけ・英語のままと決めた文は「訳が無い」に数えない',
      [t.t('th', '13:00–20:00'), t.t('th', 'shop@example.com'), t.t('th', 'SOLD OUT'), t.t('th', ''), list(t.missing['th'])], ['13:00–20:00', 'shop@example.com', 'SOLD OUT', '', []])
src = {'nav': [('/en/#list', 'Cart'), ('/en/legal/', 'X1')], 'dl': [('Cart', None)], 'n': 3, 'cats': {'Cart': 'Cart'}}
check('写しを作って訳す（辞書のキーは訳さない・元は変えない）',
      [t.clone('th', src), src['nav'][0]],
      [{'nav': [('/th/#list', 'ตะกร้า'), ('/en/legal/', 'X1')], 'dl': [('ตะกร้า', None)], 'n': 3, 'cats': {'Cart': 'ตะกร้า'}}, ('/en/#list', 'Cart')])
check('タグ・{札} の点検', [I.check_ui_pair('a <b>x</b> {w}', 'ก <b>ข</b> {w}'), I.check_ui_pair('a <b>x</b>', 'ก ข'), I.check_ui_pair('a {w}', 'ก {x}')], ['', 'タグが違う', '{札} が違う'])
check('数字の取り出し', [I.numbers_of('width 44 cm, length 70.5 cm (1970s–80s) ¥10,000'), I.numbers_of(['5 charms', ['a', '38–42 cm']])], [sorted(['44', '70.5', '1970', '80', '10000']), sorted(['5', '38', '42'])])
_en = {'title': 'A 1980s shirt', 'product_name': 'A 1980s shirt', 'summary_points': ['100% cotton'], 'lead': 'L', 'body_html': '<h2>A</h2><p>B 44 cm</p>', 'spec': [['Size', 'width 44 cm']], 'summary_text': 'S'}
_good = {'title': 'เสื้อ 1980', 'product_name': 'เสื้อ 1980', 'summary_points': ['ฝ้าย 100%'], 'lead': 'ก', 'body_html': '<h2>ก</h2><p>ข 44 ซม.</p>', 'spec': [['ขนาด', 'กว้าง 44 ซม.']], 'summary_text': 'ค'}
check('商品の訳：合格', I.check_product('K1', _en, _good), [])
check('商品の訳：実寸の数字が違えば不合格', len(I.check_product('K1', _en, dict(_good, spec=[['ขนาด', 'กว้าง 45 ซม.']]))), 1)
check('商品の訳：値段を書いたら不合格', len(I.check_product('K1', _en, dict(_good, lead='ก ¥'))), 1)
check('商品の訳：項目が足りなければ不合格', len(I.check_product('K1', _en, {k: v for k, v in _good.items() if k != 'lead'})), 1)
check('商品の訳：タグが違えば不合格', [x for x in I.check_product('K1', _en, dict(_good, body_html='<p>ข 44 ซม.</p>')) if 'タグ' in x], ['K1：body_html のタグが英語と違う'])

# ---- ②③ 訳のデータ（実物） ----
products = {p['sku']: p for p in json.load(open(os.path.join(ROOT, 'data/products.json'), encoding='utf-8'))}
EN = json.load(open(os.path.join(ROOT, 'data/products_en.json'), encoding='utf-8'))
LABELS = ('Brand', 'Size', 'Condition', 'Materials', 'Colour', 'Era', 'Made', 'Tag', 'Event')
KANA = re.compile(r'[ぁ-んァ-ヶ]')
src_text = ''
for f in ('build_site.py', 'site_extras.py'):
    src_text += open(os.path.join(HERE, f), encoding='utf-8').read().replace("\\'", "'")
# コードの中で組み立てている文（そのままの形ではコードに無い）
COMPOSED = (
    'Domestic shipping included. Dispatched from our Kawagoe shop within 3 days of payment (closed Mondays). Returns: please email us within 3 days of the item arriving, and send it back by cash-on-delivery (collect) shipping only; returns sent any other way cannot be accepted. The refund is the item price minus our costs, such as the payment processing fee. If the item differs significantly from the description, or we sent the wrong item, we refund in full with no deductions.',
    'Shown on each item page including tax. Online prices may differ from the price tags in the shop. We sell at the price shown on the item page at the time of your order.',
    'Workshops (booking soon) (English)',
    'Workshops (English)',   # 2026-12-12 予約の受付が始まった後のメニューの文字（WS_BOOKING が True のとき）
)
for L in I.EXTRA_LANGS:
    print('\n[%s]' % L)
    path = os.path.join(ROOT, 'data', 'i18n', I.META[L]['ui'])
    check('%s：画面の文の訳のファイルがある' % L, os.path.exists(path), True)
    if not os.path.exists(path):
        continue
    raw_text = open(path, encoding='utf-8').read()
    ui, keep = I.load_ui(ROOT, L)
    check('%s：訳が1件以上ある' % L, len(ui) > 0, True)
    check('%s：連絡先（@）を書いていない（{email} の札を使う）' % L, '@' in raw_text, False)
    check('%s：タグと {札} が英語と同じ' % L, [k for k, v in ui.items() if I.check_ui_pair(k, v)], [])
    check('%s：数字が英語と同じ（時刻・日数・番号を変えていない）' % L, [k for k, v in ui.items() if 'September 30, 2026' not in k and I.numbers_of(k) != I.numbers_of(v)], [])   # 制定日の日付だけは、月を数字で書いてよい（9 月）
    check('%s：日本語のかなが混ざっていない' % L, [k for k, v in ui.items() if KANA.search(v)], [])
    check('%s：商品情報の項目名の訳がそろっている' % L, [k for k in LABELS if k not in ui], [])
    check('%s：訳の見出し（英語の文）がコードの英語の文と同じ' % L,
          [k for k in list(ui) + sorted(keep) if k not in COMPOSED and k not in LABELS and '{email}' not in k and k not in src_text], [])   # 項目名（Tag・Event など）は商品の訳の仕様表で使う言葉で、コードに無い物もある
    xp = I.load_products(ROOT, L)
    check('%s：商品の訳が1点以上ある' % L, len(xp) > 0, True)
    bad = []
    for sku, v in xp.items():
        p = products.get(sku)
        if p is None or sku not in EN:
            bad.append('%s：商品データか英語の訳に無い品番' % sku); continue
        bad += I.check_product(sku, EN[sku], v)
        if bad:
            continue
        for (ek, ev), (tk, tv) in zip(EN[sku]['spec'], v['spec']):
            if ek in ui and tk != ui[ek]:
                bad.append('%s：仕様表の項目名「%s」は、画面の文の訳（%s）と同じにする' % (sku, tk, ui[ek]))
            if ek == 'Brand' and ev == p.get('brand') and tv != ev:
                bad.append('%s：ブランド名を訳している（%s → %s）' % (sku, ev, tv))
        b = str(p.get('brand') or '')
        if b.isascii() and b and b in EN[sku]['product_name'] and b not in v['product_name']:
            bad.append('%s：商品名のブランド名（%s）が訳で消えている' % (sku, b))
        if KANA.search(json.dumps(v, ensure_ascii=False)):
            bad.append('%s：日本語のかなが混ざっている' % sku)
    check('%s：商品の訳の点検（%d点）' % (L, len(xp)), bad, [])

print('\n足した言語（th・zh-tw）：%s' % ('全部 OK（%d件）' % ok if not ng else 'NG %d件／%d' % (ng, ok + ng)))
sys.exit(1 if ng else 0)
