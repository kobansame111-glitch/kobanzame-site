#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AI 向けの商品一覧（tools/ai_feed.py）と、商品ページの構造化データ（Product／Offer の availability）のテスト。ネットにもAIにもつながない。
使い方：python3 -I tools/test_ai_feed.py   （S-1201 ③・2026-12-02）
  ① 一覧に出る項目は許可リストだけ（原価・仕入れ・値付けの記録・品番のメモ・メルカリ／Square のリンク・お客様の情報は出ない）
  ② SOLD は必ず SOLD と出る（一点ものの二重販売を防ぐ）
  ③ 商品ページの構造化データの availability・price が products.json と合っている（作り直した後のページを読む）
  ④ 「AIが運営」「AIが値段を決める」の文がサイトの文に無い"""
import glob, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import ai_feed

ok = ng = 0
def check(name, got, want):
    global ok, ng
    if got == want:
        ok += 1; print('  OK ' + name)
    else:
        ng += 1; print('  NG %s：got %r want %r' % (name, got, want))

BASE = 'https://example.invalid'
def spec_dict(p):
    return {k: v for k, v in (p.get('spec') or []) if isinstance(k, str)}
def size_of(p):
    s = spec_dict(p).get('サイズ', '').strip()
    return re.split(r'[（(／/]', s)[0].strip()[:100] if s else ''
def price_of(p):   # サイトの税込価格（products.json の prices.site は税抜。税込＝税抜×1.1 を10円単位に切り上げ＝サイトの表示と同じ式）
    base = int((p.get('prices') or {}).get('site'))
    return (-(-base * 11 // 100)) * 10
name_of = lambda p: p.get('product_name') or p.get('title') or ''
images_of = lambda p: p.get('images') or []

products = json.load(open(os.path.join(ROOT, 'data/products.json'), encoding='utf-8'))

# ---------- ① 項目は許可リストだけ ----------
secret_p = {'sku': 'K1', 'slug': 'k1', 'status': 'available', 'published': True, 'release': 'live', 'brand': 'ACME', 'product_name': '名前',
            'prices': {'site': 5500, 'store': 5000, 'mercari': 6000}, 'images': ['/assets/products/k1/01.jpg'],
            'cost': 1234, '原価': 1234, 'supplier': '仕入れ先A', 'price_ai': {'x': 1}, 'draft_meta': {'a': 1}, 'sku_confidence': 0.4,
            'links': {'mercari': 'https://example.invalid/m', 'square': 'https://example.invalid/s'}, 'customer': 'CUSTOMER_PROBE', 'summary_text': '説明'}
e = ai_feed.entry(secret_p, BASE, name_of, price_of, size_of, images_of)
check('一覧の1件に出る項目は許可リストだけ', sorted(e.keys()), sorted(ai_feed.ALLOWED_KEYS))
check('原価・仕入れ・値付けの記録・メルカリ／Square のリンク・お客様の情報は出ない', any(x in json.dumps(e, ensure_ascii=False) for x in ('1234', '仕入れ', 'price_ai', 'draft_meta', 'mercari', 'CUSTOMER_PROBE', 'square', '0.4')), False)
check('価格は税込（税抜5500円→6050円）・写真は完全な URL・ページの URL', [e['price_jpy_tax_incl'], e['images'], e['url']], [6050, [BASE + '/assets/products/k1/01.jpg'], BASE + '/journal/k1/'])

# ---------- ② SOLD は必ず SOLD ----------
sold_p = dict(secret_p, sku='K2', slug='k2', status='sold')
es = ai_feed.entry(sold_p, BASE, name_of, price_of, size_of, images_of)
check('在庫あり：availability=in_stock・「在庫あり（1点）」', [e['availability'], e['status_label']], ['in_stock', '在庫あり（1点）'])
check('SOLD：availability=sold・status_label は必ず「SOLD」', [es['availability'], es['status_label']], ['sold', 'SOLD'])
feed = ai_feed.build(products, BASE, '2026-12-02', name_of, price_of, size_of, images_of)
live_ps = [p for p in products if (p.get('release') in ('live', 'draft') and p.get('published', True) and p.get('release') == 'live' or (p.get('release') not in ('live', 'draft') and p.get('published'))) and not p.get('noindex')]
by_sku = {p['sku']: p for p in products}
check('実データ：公開中の商品だけが入る（下書き・非公開・noindex は入らない）', sorted(i['sku'] for i in feed['items']), sorted(p['sku'] for p in live_ps))
check('実データ：status が sold の品は、全部 sold・SOLD と出る', [i['sku'] for i in feed['items'] if by_sku[i['sku']].get('status') == 'sold' and not (i['availability'] == 'sold' and i['status_label'] == 'SOLD')], [])
check('実データ：在庫ありの品が sold と出ていない', [i['sku'] for i in feed['items'] if by_sku[i['sku']].get('status') != 'sold' and i['availability'] != 'in_stock'], [])
check('実データ：在庫ありが先・SOLD があと', [i['availability'] for i in feed['items']] == sorted([i['availability'] for i in feed['items']], key=lambda a: a == 'sold'), True)
check('実データ：件数の表記が中身と合う', [feed['count'], feed['in_stock_count']], [len(feed['items']), sum(1 for i in feed['items'] if i['availability'] == 'in_stock')])
check('実データ：全件が 許可リストの項目だけ・名前と税込価格がある', all(sorted(i.keys()) == sorted(ai_feed.ALLOWED_KEYS) and i['name'] and i['price_jpy_tax_incl'] > 0 for i in feed['items']), True)
ln = ai_feed.llms_line(es)
check('llms.txt の行：SOLD は「SOLD」と出る・名前・ブランド・サイズ・税込価格・写真・ページが入る', ['SOLD' in ln, es['name'] in ln, 'ブランド: ACME' in ln, '税込 ¥6,050' in ln, es['images'][0] in ln, es['url'] in ln], [True] * 6)
check('JSON は読み戻せる', json.loads(ai_feed.dumps(feed))['count'], feed['count'])

# ---------- ③ 商品ページの構造化データ（Product／Offer）が products.json と合っている ----------
LD_RE = re.compile(r'<script type="application/ld\+json">(.*?)</script>', re.S)
def product_offer(path):
    html = open(path, encoding='utf-8').read()
    for raw in LD_RE.findall(html):
        try:
            d = json.loads(raw)
        except Exception:
            continue
        for node in (d.get('@graph') if isinstance(d, dict) else []) or []:
            if isinstance(node, dict) and node.get('@type') == 'Product':
                return node.get('offers') or {}
    return None
bad, checked, missing_pages = [], 0, []
for p in products:
    r = p.get('release'); rel = r if r in ('live', 'draft') and p.get('published', True) else ('live' if (r not in ('live', 'draft') and p.get('published')) else 'hidden')
    if rel != 'live' or p.get('noindex'):
        continue
    for lang_dir in ('', 'en/'):
        path = os.path.join(ROOT, lang_dir + 'journal', p['slug'], 'index.html')
        if not os.path.exists(path):
            missing_pages.append(lang_dir + p['slug']); continue
        off = product_offer(path)
        checked += 1
        want_av = 'https://schema.org/SoldOut' if p.get('status') == 'sold' else 'https://schema.org/InStock'
        if off is None or off.get('availability') != want_av or str(off.get('price')) != str(price_of(p)):
            bad.append((lang_dir + p['slug'], (off or {}).get('availability'), (off or {}).get('price')))
print('  （構造化データを確かめたページ %d 枚・まだ作られていないページ %d 枚）' % (checked, len(missing_pages)))
check('商品ページの構造化データの availability（SoldOut／InStock）と税込 price が products.json と合っている（食い違いの先頭5件：%s）' % bad[:5], len(bad), 0)
check('確かめたページが1枚以上ある', checked > 0, True)

# ---------- ④ 「AIが運営」「AIが値段を決める」をサイトの文に書かない ----------
NG_PHRASES = ('AIが運営', 'AIが値段を決める', 'AIが値段をつけ', 'AI運営')
hits = []
for f in ['llms.txt', 'index.html', 'en/index.html', 'guide/index.html'] + [os.path.relpath(x, ROOT) for x in glob.glob(os.path.join(ROOT, 'journal', '*', 'index.html'))]:
    path = os.path.join(ROOT, f)
    if os.path.exists(path) and any(w in open(path, encoding='utf-8').read() for w in NG_PHRASES):
        hits.append(f)
check('サイトの文（トップ・案内・llms.txt・商品ページ）に「AIが運営」「AIが値段を決める」が無い', hits, [])
check('AI 向けの一覧の文（note・名前）にも無い', any(w in ai_feed.dumps(feed) for w in NG_PHRASES), False)
print('\nAI 向けの商品一覧：%s' % ('全部 OK（%d件）' % ok if not ng else 'NG %d件／%d' % (ng, ok + ng)))
sys.exit(1 if ng else 0)
