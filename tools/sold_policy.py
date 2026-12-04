# -*- coding: utf-8 -*-
"""売れた商品の扱い（S-1201-03・2026-12-02 新規）。build_site.py から呼ぶ。この中には、メールアドレス・ID・個人名を書かない。
- 売れた日：data/sold_dates.json に {品番: 売れた日（YYYY-MM-DD）} を持つ。products.json には売れた日が無い（在庫見張りが status を sold にするだけ）ので、
  ビルドが「初めて sold を見た日」を記録する（店頭・メルカリで売れた物も同じ。次の自動再生成のコミットに入る）。
- 売れてから30日は、一覧に SOLD のまま残す（1ページの30%まで・在庫ありの後ろに並べる）。
- 30日を過ぎた物は、一覧から /sold/（売れた商品の一覧）に移す。商品ページはそのまま残す（schema の availability は SoldOut）。
"""
import datetime
import json
import os

SOLD_KEEP_DAYS = 30        # 売れてからこの日数は、一覧に SOLD のまま残す
SOLD_MAX_SHARE = 0.30      # 一覧1ページのうち、SOLD に使ってよい割合の上限
DATES_FILE = 'data/sold_dates.json'


def load_dates(root):
    """{品番: 売れた日}。ファイルが無い・壊れている時は {}（壊れている時は、ビルドのログに残して空から始める）"""
    path = os.path.join(root, DATES_FILE)
    try:
        with open(path, encoding='utf-8') as f:
            d = json.load(f)
        return {str(k): str(v)[:10] for k, v in d.items() if not str(k).startswith('_')}
    except FileNotFoundError:
        return {}
    except Exception as e:
        print('[sold] %s を読めませんでした（空から始めます）: %s: %s' % (DATES_FILE, type(e).__name__, str(e)[:200]))
        return {}


def save_dates(root, dates):
    path = os.path.join(root, DATES_FILE)
    body = {'_説明': '売れた商品の「売れた日」（ビルドが、初めて sold を見た日を記録する）。売れてから30日は一覧に SOLD のまま残し、過ぎたら /sold/ に移す。tools/sold_policy.py。'}
    body.update({k: dates[k] for k in sorted(dates)})
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(body, f, ensure_ascii=False, indent=1)
        f.write('\n')


def stamp_new_sold(products, dates, today):
    """初めて sold になった品に今日の日付を付ける。在庫ありに戻った品（売り直し）は記録を消す（次に売れた日から数え直す）。返す：(新しい dates, 変わったか)"""
    new = dict(dates)
    for p in products:
        sku = p.get('sku')
        if not sku:
            continue
        if p.get('status') == 'sold':
            if sku not in new:
                new[sku] = today
        elif sku in new:
            del new[sku]
    return new, new != dates


def _days_since(sold_date, today):
    try:
        return (datetime.date.fromisoformat(today) - datetime.date.fromisoformat(str(sold_date)[:10])).days
    except ValueError:
        return 0   # 日付が読めない品は「今日売れた」扱い（一覧に残す側＝消さない側に倒す）


def partition(products, dates, today, days=SOLD_KEEP_DAYS):
    """sold の品を (30日以内, 30日を過ぎた) に分ける。どちらも売れた日の新しい順（同じ日は products の順）"""
    sold = [p for p in products if p.get('status') == 'sold']
    sold.sort(key=lambda p: str(dates.get(p.get('sku'), today)), reverse=True)
    recent = [p for p in sold if _days_since(dates.get(p.get('sku'), today), today) <= days]
    old = [p for p in sold if _days_since(dates.get(p.get('sku'), today), today) > days]
    return recent, old


def listing(avail, recent_sold, max_share=SOLD_MAX_SHARE):
    """一覧に出す順：在庫ありを全部（今までの並び）→ そのあとに30日以内の SOLD（新しい順）。SOLD は全体の max_share まで。"""
    max_sold = int(max_share / (1.0 - max_share) * len(avail) + 1e-9)
    return list(avail) + list(recent_sold)[:max_sold]


def sold_link(lang, n_old):
    """一覧（トップ・/journal/）の下に出す、/sold/ へのリンク（2026-12-04 Codex P2）。/sold/ は日本語だけなので日本語の一覧にだけ出す。0点なら空"""
    if lang != 'ja' or n_old <= 0:
        return ''
    return ('  <p class="sold-more" style="margin:24px 0 0;text-align:center;font-size:14px">'
            '<a href="/sold/">売れて%d日をすぎた商品の一覧を見る（%d点）</a></p>\n') % (SOLD_KEEP_DAYS, n_old)


def sold_page_ld(items, base, lang_prefix, name_of, price_of):
    """/sold/ の構造化データ（売れた商品の一覧）。各品の Offer の availability は SoldOut"""
    elems = []
    for i, p in enumerate(items):
        url = '%s%s/journal/%s/' % (base, lang_prefix, p['slug'])
        elems.append({'@type': 'ListItem', 'position': i + 1, 'url': url,
                      'item': {'@type': 'Product', 'name': name_of(p), 'sku': p['sku'], 'url': url,
                               'offers': {'@type': 'Offer', 'price': str(price_of(p)), 'priceCurrency': 'JPY',
                                          'availability': 'https://schema.org/SoldOut', 'url': url}}})
    return {'@type': 'CollectionPage', 'name': '売れた商品', 'url': base + '/sold/', 'inLanguage': 'ja',
            'mainEntity': {'@type': 'ItemList', 'itemListElement': elems}}


def build_sold_page(write, head, foot, card_html, items, base, shop_name, org_node, name_of, price_of, keep_days=SOLD_KEEP_DAYS):
    """/sold/（売れた商品の一覧・日本語のみ）を書き出す。売れて30日を過ぎた物。0点なら何も書かず False を返す"""
    if not items:
        return False
    path = '/sold/'
    ld = {'@context': 'https://schema.org', '@graph': [org_node(), sold_page_ld(items, base, '', name_of, price_of)]}
    cards = '\n'.join(card_html(p, 'ja') for p in items)
    title = '売れた商品の一覧｜' + shop_name
    desc = '小判鮫で売れた古着の記録です。一点ものなので、同じ品はもうお買い求めいただけません。いまの在庫は商品一覧をご覧ください。'
    body = ('<main class="wrap">\n'
            '  <div class="crumb"><a href="/">HOME</a><span>／</span><span>SOLD</span></div>\n'
            '  <div class="sec-head jhead"><h1>売れた商品<small>SOLD</small></h1><span class="count">%d点</span></div>\n'
            '  <p class="sold-lead" style="margin:6px 0 18px;line-height:1.9;font-size:14px">売れてから%d日をすぎた商品の記録です。一点ものなので、同じ品はもうお買い求めいただけません。'
            '似た品や新しい入荷は、<a href="/journal/">商品一覧</a>をご覧ください。</p>\n'
            '  <div class="grid" id="grid">\n%s\n  </div>\n'
            '  <div style="height:72px"></div>\n</main>\n') % (len(items), keep_days, cards)
    write(path + 'index.html', head('ja', title, desc, path, extra_ld=ld) + body + foot('ja'))
    return True
