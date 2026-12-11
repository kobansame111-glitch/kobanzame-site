# -*- coding: utf-8 -*-
"""歳末セールの一覧ページ /sale/（2026-12-11 新規）。build_site.py から呼ぶ。この中には、メールアドレス・ID・個人名・仕入れ値（原価）を書かない。

- 対象：歳末セールの品番ごとの率の表（build_site.py の YE_SKU_RATES）に載っていて、いま売れていない公開中の品。
- 並び：率の大きい順（30%→15%）、同じ率の中は公開日の新しい順。
- 値段：割引後の値段は「サイトで計算しない」のではなく、カートの受付（gas/site-automation/63c_cart_v1.gs の qc_discount_）の答えを
  build_site.py の YE_PRICE_TABLE（{品番: [その時のサイトの値段(税抜), 割引後の税込額]}）に写して使う。
  カートは「税込×(1−率) を100円単位に切り上げ → 原価の下限（76番）より下がらない」で決めるので、原価の無いサイト側では
  同じ答えを出せない。表の「その時のサイトの値段」と今の値段が違う品は、割引後の額を保証できないので一覧に出さない（ビルドのログに残す）。
- 割引がつかない品（下限で割引後が元の値段以上になる品）は一覧に出さない。
- 期間：12/12 0:00〜12/31 23:59（日本時間）。始まる前は割引後の値段を隠し「12/12から」と出す。終わったらトップへ移す（ページ内の日付判定＋ビルドが期間を過ぎたら案内だけのページに差し替え）。
- 売れた品は、売れたら商品データ（products.json）が sold になり自動再生成で消える。再生成までのあいだは、開いたページが products.json を見て消す。
"""
import datetime
import json
import math
import re

_JST = datetime.timezone(datetime.timedelta(hours=9))


def jst_ms(s):
    """'2026-12-12 00:00'（日本時間）→ epoch ミリ秒"""
    return int(datetime.datetime.strptime(s, '%Y-%m-%d %H:%M').replace(tzinfo=_JST).timestamp() * 1000)


def tax_price(base):
    """税抜→税込（×1.1 を10円単位に切り上げ。build_site.py の site_price・63番の qp_price_ と同じ）"""
    return (-(-int(base) * 11 // 100)) * 10


def cart_discount(full, cost, rate):
    """カート（63c の qc_discount_）の写し。テストと、表の作り直しの確認だけに使う（サイトの表示には使わない：原価をサイトに置かないため）。
    full＝税込の今の値段、cost＝原価（空・0 なら下限なし）、rate＝0〜1。100円単位で切り上げ、原価があれば下限②（原価×2.0）・③（赤字にならない額）で止める。"""
    full = int(full or 0)
    if not (rate > 0) or not (full > 0):
        return full
    disc = math.ceil(full * (1 - rate) / 100) * 100
    c = int(cost or 0)
    if c > 0:
        c10 = lambda v: -(-v // 10) * 10
        f2 = c10(c * 2)
        need = (870 + 0 + c) * 1000                       # 下限③：送料870＋梱包0＋原価、決済手数料3.6%
        t = -(-need // ((1000 - 36) * 10)) * 10
        b = max(1, math.floor(t / 1.1) - 20)
        while tax_price(b) < t:
            b += 1
        disc = max(disc, tax_price(max(f2, b)))
    return min(full, disc)


def pct_off(full, price):
    """実際の割引率（%・四捨五入した整数）"""
    return int((full - price) * 100 / full + 0.5)


def collect(products, rates, table, is_sold, site_price, log=print):
    """一覧に出す品を並べて返す。[{p, rate, full, price, pct}]。
    products＝公開中（live）の品。rates＝{品番: 率(%)}。table＝{品番: [基準の値段(税抜), 割引後の税込額]}。"""
    items = []
    skipped = []
    for p in products:
        sku = p.get('sku')
        rate = rates.get(sku or '', 0)
        if not rate or is_sold(p):
            continue
        try:
            base = int(p['prices']['site'])
        except (KeyError, TypeError, ValueError):
            continue
        ent = table.get(sku)
        if not ent or int(ent[0]) != base:
            skipped.append(sku)       # 割引後の額を保証できない（値段が変わった・表に無い）
            continue
        full = site_price(p)
        price = int(ent[1])
        if not (0 < price < full):
            continue                  # 割引がつかない品（下限で止まる）
        items.append({'p': p, 'rate': rate, 'full': full, 'price': price, 'pct': pct_off(full, price)})
    if skipped:
        log('[sale] 割引後の額を保証できないため /sale/ に出さなかった品（値段が表と違う・表に無い）: ' + ' '.join(sorted(skipped)))
    # 公開日の新しい順（同じ日は元の並び）→ そのあと率の大きい順（安定ソートなので率の中では新しい順が残る）
    items.sort(key=lambda it: str(it['p'].get('published_date', '')), reverse=True)
    items.sort(key=lambda it: -it['rate'])
    return items


def menu_count(items, today, end):
    """サイドメニュー（ハンバーガーで開く一覧）の SALE 枠に出す件数。
    ＝ /sale/ に並べる点数（collect の答え）。期間が過ぎたら 0（end＝'2027-01-01 00:00' の日付部分以降なら 0。build() が /sale/ をトップへ移すのと同じ判定）。
    0 のときはメニューに枠を出さない。ビルドのたびに数え直す（売れた品は products.json が sold になり、自動再生成で減る）。"""
    return len(items) if today < end[:10] else 0


def menu_li(count, until_ms):
    """SALE 枠の <li>。黒地・白文字・太さ700（赤は使わない）。count が 0 以下なら空文字（＝枠を出さない）。
    表記は日本語・英語とも SALE。押すと /sale/（日本語だけのページ。英語ページからもここへ飛ぶ）。
    data-sale-until：この時刻（日本時間 12/31 の終わり）を過ぎたら、再生成を待たずにページ側の JS が枠を隠す。
    ※ data-until という名前は使わない：お知らせの期限を隠す既存のスクリプト（NEWS_JS）が、data-until を持つ要素を全部「日付の文字列」として比べて隠すため、数字（ミリ秒）を入れると常に隠れてしまう（2026-12-11 実機で発覚）。"""
    if not count or int(count) <= 0:
        return ''
    return ('<li class="dsale-li"><a class="dsale" href="/sale/" data-sale-until="%d">SALE<small>%d</small></a></li>'
            % (int(until_ms), int(count)))


_OLD_LI = re.compile(r'<li class="dsale-li">.*?</li>', re.S)


def put_in_drawer(drawer_html, li):
    """作り直されない古いページのメニュー（<nav class="drawer">…）の SALE 枠を、いまの状態に合わせる。
    いまある枠を消し、li が空でなければ「ジャンルで選ぶ」の一覧（最初の <ul>）の先頭に入れる。作り直したページと同じ形になる。"""
    out = _OLD_LI.sub('', drawer_html)
    if li:
        out = out.replace('<ul>', '<ul>' + li, 1)
    return out


def _yen(n):
    return '{:,}円'.format(int(n))


def card(it, thumb, name_of, brand_of, esc):
    """1枚のカード。写真・ブランド・品名・元の値段（取り消し線）・割引後の値段・「◯%OFF」"""
    p = it['p']
    url, w, h = thumb(p)
    dim = ' width="%s" height="%s"' % (w, h) if w else ''
    return ('<a class="card sl-card" href="/journal/%s/" data-sku="%s" data-rate="%d">'
            '<div class="ph"><img src="%s" alt="%s" loading="lazy"%s></div>'
            '<div class="brand">%s</div><div class="nm">%s</div>'
            '<div class="pr sl-pr"><span class="sl-reg">%s</span>'
            '<span class="sl-was">%s</span><span class="sl-now">%s</span><span class="sl-off">%d%%OFF</span>'
            '<small>税込・送料込み</small></div></a>') % (
        esc(p['slug']), esc(p.get('sku', '')), it['rate'], esc(url), esc(name_of(p)), dim,
        esc(brand_of(p)), esc(name_of(p)), _yen(it['full']), _yen(it['full']), _yen(it['price']), it['pct'])


STYLE = ('<style>'
         '.sl-lead{margin:6px 0 4px;line-height:1.9;font-size:14px}'
         '.sl-ship{margin:0 0 6px;font-size:13px;line-height:1.8;font-weight:600}'
         '.sl-note{margin:14px 0 0;font-size:12px;line-height:1.8;color:#6b5847}'
         '.sl-hd{font-family:var(--roman,"Libre Caslon Text",serif);letter-spacing:.12em;font-weight:700}'
         '.sl-pre-note{display:none;margin:0 0 14px;padding:10px 12px;border:1px solid var(--kin,#d4af37);border-radius:8px;font-size:13px;font-weight:600;line-height:1.7}'
         '.sl-was{text-decoration:line-through;color:#8a7f70;font-size:.85em;margin-right:6px}'
         '.sl-now{color:#b3261e;font-weight:700}'
         '.sl-off{display:inline-block;background:#b3261e;color:#fff;border-radius:3px;padding:1px 6px;font-size:11px;margin-left:6px;font-weight:700;vertical-align:middle}'
         '.sl-reg{display:none}'
         # 始まる前（JS が body に sl-pre を付ける）：割引後の値段・印・取り消し線は隠し、今の値段だけを普通に出す
         'body.sl-pre .sl-pre-note{display:block}'
         'body.sl-pre .sl-was,body.sl-pre .sl-now,body.sl-pre .sl-off{display:none}'
         'body.sl-pre .sl-reg{display:inline}'
         '</style>')


def script(start_ms, end_ms):
    """期間の判定（見る人の時計ではなく決まった時刻）と、売れた品を消す処理。終わったらトップへ移す。"""
    return ('<script>(function(){var S=%d,E=%d,n=Date.now();'
            'if(n>=E){location.replace("/");return;}'
            'if(n<S){document.body.classList.add("sl-pre");}'
            # 終わりの時刻をまたいで開いたままでも、30秒ごとに見直してトップへ移す
            'setInterval(function(){if(Date.now()>=E)location.replace("/");},30000);'
            # 売れた品を消す（再生成より前に売れた分）。読めなければ何もしない（消し損ねるだけ）
            'fetch("/data/products.json",{cache:"no-store"}).then(function(r){return r.json()}).then(function(ps){'
            'var sold={};ps.forEach(function(p){if(p&&p.sku&&p.status==="sold")sold[p.sku]=1;});'
            'var cs=document.querySelectorAll(".sl-card"),left=0;'
            'for(var i=0;i<cs.length;i++){if(sold[cs[i].getAttribute("data-sku")]){cs[i].remove();}else{left++;}}'
            'var c=document.getElementById("sl-count");if(c)c.textContent=left+"点";'
            'var e=document.getElementById("sl-empty");if(e&&!left)e.hidden=false;'
            '}).catch(function(){});})();</script>') % (start_ms, end_ms)


def build(write, head, foot, items, thumb, name_of, brand_of, esc, shop_name, org_node, base, today,
          start, end, ship_line):
    """/sale/ を書き出す。today が end（日付）以降なら、トップへ移すだけのページに差し替える。返す：セール品の点数（期間外は 0）"""
    path = '/sale/'
    end_date = end[:10]
    if today >= end_date:
        write(path + 'index.html',
              '<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="robots" content="noindex">'
              '<meta http-equiv="refresh" content="0;url=/"><link rel="canonical" href="%s/">'
              '<title>YEAR END SALE は終了しました｜%s</title></head><body>'
              '<p>YEAR END SALE は終了しました。<a href="/">トップへ</a></p>'
              '<script>location.replace("/");</script></body></html>\n' % (base, esc(shop_name)))
        return 0
    elems = []
    for i, it in enumerate(items):
        p = it['p']
        url = '%s/journal/%s/' % (base, p['slug'])
        elems.append({'@type': 'ListItem', 'position': i + 1, 'url': url,
                      'item': {'@type': 'Product', 'name': name_of(p), 'sku': p['sku'], 'url': url,
                               'offers': {'@type': 'Offer', 'price': str(it['price']), 'priceCurrency': 'JPY',
                                          'availability': 'https://schema.org/InStock', 'url': url}}})
    ld = {'@context': 'https://schema.org', '@graph': [org_node(), {
        '@type': 'CollectionPage', 'name': 'YEAR END SALE', 'url': base + path, 'inLanguage': 'ja',
        'mainEntity': {'@type': 'ItemList', 'itemListElement': elems}}]}
    cards = '\n'.join(card(it, thumb, name_of, brand_of, esc) for it in items)
    title = 'YEAR END SALE｜セール品の一覧｜' + shop_name
    desc = '小判鮫のオンラインストア YEAR END SALE。12/12〜12/31、対象の一点ものが最大30%OFF。割引率の大きい順に並べています。'
    body = (STYLE + '<main class="wrap">\n'
            '  <div class="crumb"><a href="/">HOME</a><span>／</span><span>SALE</span></div>\n'
            '  <div class="sec-head jhead"><h1><span class="sl-hd">YEAR END SALE</span><small>セール品の一覧</small></h1><span class="count" id="sl-count">%d点</span></div>\n'
            '  <p class="sl-lead"><b>12/12（土）〜12/31（木）</b>　対象の一点ものが最大30%%OFF（割引率の大きい順）。</p>\n'
            '  <p class="sl-ship">%s</p>\n'
            '  <p class="sl-pre-note">12/12（土）0:00 からセール価格になります。いまは通常の値段で表示しています。</p>\n'
            '  <div class="grid" id="grid">\n%s\n  </div>\n'
            '  <p id="sl-empty" class="sl-lead" hidden>セール品はすべて売れました。新しい入荷は<a href="/journal/">商品一覧</a>をご覧ください。</p>\n'
            '  <p class="sl-note">表示の値段は税込・送料込みです。割引後の金額は、お支払い画面（Square）の金額と同じです。100円単位の切り上げやお店の下限があるため、割引率は品ごとに少し異なります。'
            'すべて一点ものです。売れた品は自動で消えます。</p>\n'
            '  <div style="height:72px"></div>\n</main>\n') % (len(items), ship_line, cards)
    write(path + 'index.html', head('ja', title, desc, path, extra_ld=ld) + body + script(jst_ms(start), jst_ms(end)) + foot('ja'))
    return len(items)
