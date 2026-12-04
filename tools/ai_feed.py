# -*- coding: utf-8 -*-
"""AI 向けの商品一覧（S-1201 ③・2026-12-02 新規）。build_site.py から呼ぶ。この中には、メールアドレス・ID・個人名を書かない。
/ai/products.json と llms.txt の「掲載中の商品」に出す中身を作る。

出す項目は**ここに書いた物だけ**（許可リスト方式）：品番（サイトの商品ページに出ている ITEM NO.）・名前・ブランド・サイズ・税込価格・
在庫あり／SOLD・写真のURL・商品ページのURL。原価・仕入れ・値付けの記録・品番の確からしさのメモ・メルカリや Square のリンク・お客様の情報は、
そもそも読まない（products.json の他の項目は1つも持ってこない）。SOLD は必ず SOLD と出す（一点ものなので、SOLD の品は買えない）。
"""
import json

ALLOWED_KEYS = ('sku', 'name', 'brand', 'size', 'price_jpy_tax_incl', 'availability', 'status_label', 'url', 'images')
FEED_NOTE = ('小判鮫（古着屋・埼玉県川越市）の公開中の商品の一覧です。商品はすべて一点ものです。'
             '"availability" が "sold" の品（status_label が SOLD）は売れていて買えません。'
             '価格は税込・送料込み（国内）の日本円です。')


def entry(p, base, name_of, price_of, size_of, images_of, url_of=None):
    """商品1点 → 一覧の1件。ここに書いた項目だけを返す（許可リスト）。
    name_of・price_of・size_of・images_of は build_site.py の関数（disp_name・site_price・size_of・real_images）を渡す"""
    sold = p.get('status') == 'sold'
    url = url_of(p) if url_of else '%s/journal/%s/' % (base, p['slug'])
    return {
        'sku': p['sku'],
        'name': name_of(p),
        'brand': (p.get('brand') or '').strip(),
        'size': size_of(p) or '',
        'price_jpy_tax_incl': int(price_of(p)),
        'availability': 'sold' if sold else 'in_stock',
        'status_label': 'SOLD' if sold else '在庫あり（1点）',
        'url': url,
        'images': [(base + u if isinstance(u, str) and u.startswith('/') else u) for u in images_of(p)],
    }


def _release(p):
    """公開の判定（サイトを作る側の release(p) と同じ）：公開中＝live・下書き＝draft・非公開＝hidden"""
    r = p.get('release')
    if r in ('live', 'draft'):
        return r if p.get('published', True) else 'hidden'
    return 'live' if p.get('published') else 'hidden'


def build(products, base, today, name_of, price_of, size_of, images_of):
    """公開中（release が live）の商品を、公開日の新しい順で。在庫ありを先・SOLD をあとに並べる"""
    live = [p for p in products if _release(p) == 'live' and not p.get('noindex')]   # 検索に出さない品（noindex）は載せない
    live.sort(key=lambda p: str(p.get('published_date', '')), reverse=True)
    live.sort(key=lambda p: p.get('status') == 'sold')   # 安定ソート：在庫あり→SOLD
    items = [entry(p, base, name_of, price_of, size_of, images_of) for p in live]
    return {'generated': today, 'shop': '古着屋 小判鮫（KOBANZAME）', 'site': base + '/', 'currency': 'JPY',
            'note': FEED_NOTE, 'count': len(items),
            'in_stock_count': sum(1 for i in items if i['availability'] == 'in_stock'), 'items': items}


def dumps(feed):
    return json.dumps(feed, ensure_ascii=False, indent=1) + '\n'


def llms_line(e):
    """llms.txt の「掲載中の商品」の1行（名前・ブランド・サイズ・税込価格・在庫あり／SOLD・写真・ページ）"""
    parts = ['ブランド: ' + e['brand'] if e['brand'] else '', 'サイズ: ' + e['size'] if e['size'] else '',
             '税込 ¥{:,}（送料込み）'.format(e['price_jpy_tax_incl']), e['status_label']]
    img = (e['images'] or [''])[0]
    tail = '。写真: ' + img if img else ''
    return '- [%s](%s): %s%s' % (e['name'], e['url'], '／'.join(x for x in parts if x), tail)
