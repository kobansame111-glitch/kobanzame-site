#!/usr/bin/env python3
"""tools/lint_listing.py — 商品ページの「見栄えの点検」（読むだけ・何も書き換えない）

水曜の公開の前に、下書き（draft）と直近2週間の公開分を点検して、
龍さんが毎週手で見つけていた直しを、機械で先に見つける。
使い方:  python3 tools/lint_listing.py            … 下書き＋直近14日の公開分を点検して一覧を出す
         python3 tools/lint_listing.py K11604     … 品番を指定
         python3 tools/lint_listing.py --json     … 機械が読む形（定期タスクが使う）
終了コード: 直す物があれば 1、無ければ 0。

見る項目（龍さんの指摘 2026-11-04 商品説明の決まり／2026-12-16 リング・カフ・ニット）:
  A 題名がタグの写し（半角「 / 」・「／」2つ以上・RN/STYLE/％/洗濯表示・60字超）  ← GAS 61b と同じ判定
  B リング・カレンシルバー・トルコ製のアクセサリーの題名・要約・本文に年代の言葉（「1980〜90年代頃」「ヴィンテージ」）
  C リングで spec に「サイズ」が無い
  D アクセサリーで素材（spec の「素材」または material）が空
  E 説明の決まり違反：「と思われます／思われる」で濁す・「（未確認）」・AI の飾り語（存在感・表情・映える・主役・目を引く・流通量の少ない・揺るぎ）
  F カレンシルバーの素材が「シルバー950〜980」を含まない
  G 写真の名前が値札・タグの置き場の物（card／price／tag を含む）
  H シルバーのカフは「バングル」と書く（題名・要約・本文に「カフ」「cuff」が残っている）  ← 2026-12-16 龍さん
  （E に追加）着こなし・合わせ方の提案（「着方は」「着こなし」）と店の雰囲気（「古民家の棚」「この空間」）  ← 2026-12-14 商品説明の決まり
写真の中身（値札が写っている・向き）は、ここでは見ない（写真を見る点検は別の係）。
"""
import json, os, re, sys, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ERA = re.compile(r'\d{4}\s*[〜~\-]\s*\d{2,4}年代頃|\d{4}年代頃|\d{4}年代|ヴィンテージ|ビンテージ')
HEDGE = re.compile(r'と思われ|思われる|（未確認）|\(未確認\)')
DECOR = re.compile(r'存在感|表情|映える|映え|主役|目を引|流通量の少ない|揺るぎ')
STYLING = re.compile(r'着方は|着こなし|合わせ方|コーディネート|古民家の|この空間')
CUFF = re.compile(r'カフ(?![ェスィ])|[Cc]uff(?!s)')
TAGWORDS = re.compile(r'RN\s*:?\s*\d|STYLE\s*\d|VENDOR|REG\.?\s*NO|品番\s*\d|COL-?\s*\d|DO NOT|サイズ\s*\d|\d+\s*[%％]|洗濯表示|読み取り不可|ブランドタグ不明|ブランド名タグ', re.I)

def text_of(p):
    parts = [p.get('title', ''), p.get('product_name', ''), p.get('summary_text', ''), p.get('lead', ''), p.get('body_html', '')]
    parts += list(p.get('summary_points') or [])
    return ' '.join(str(x) for x in parts)

def is_acc(p):
    return 'アクセサリー' in str(p.get('category', ''))

def lint(p):
    out = []
    sku = p.get('sku', '?')
    t = str(p.get('title') or p.get('product_name') or '')
    spec = {a: b for a, b in (p.get('spec') or [])}
    body = text_of(p)
    # A
    if ' / ' in t or len(re.findall(r'[／/]', t)) >= 2 or TAGWORDS.search(t) or len(t) > 60:
        out.append(('A', '題名がタグの写しに見える：' + t[:40]))
    if is_acc(p):
        # B
        m = ERA.search(body)
        if m and ('リング' in str(p.get('category', '')) or 'カレンシルバー' in body or 'トルコ' in body or 'Turk' in body):   # 龍さんが「年代は書かない」と言った物（リング・カレンシルバー・トルコ製）だけ。ほかの銀物は言われたら足す
            out.append(('B', 'リング・カレンシルバー・トルコ製に年代の言葉：「' + m.group(0) + '」'))
        # D
        if not (str(p.get('material', '')).strip() or str(spec.get('素材', '')).strip()):
            out.append(('D', '素材が空'))
        # C
        if 'リング' in str(p.get('category', '')) and not str(spec.get('サイズ', '')).strip():
            out.append(('C', 'リングのサイズが無い（Drive の品番フォルダの「サイズ.txt」を見る）'))
    # F
    if 'カレンシルバー' in body or 'カレンシルバー' in t:
        mat = str(p.get('material', '')) + str(spec.get('素材', ''))
        if '950' not in mat or '980' not in mat:
            out.append(('F', 'カレンシルバーの素材に「シルバー950〜980」が無い'))
    # E
    m = HEDGE.search(body)
    if m:
        out.append(('E', '説明の決まり違反（濁し）：「' + m.group(0) + '」'))
    m = DECOR.search(body)
    if m:
        out.append(('E', '説明の決まり違反（飾り語）：「' + m.group(0) + '」'))
    m = STYLING.search(body)
    if m:
        out.append(('E', '説明の決まり違反（着こなしの提案・店の雰囲気）：「' + m.group(0) + '」'))
    # H
    if is_acc(p):
        m = CUFF.search(body + ' ' + t)
        if m:
            out.append(('H', 'シルバーのカフは「バングル」と書く：「' + m.group(0) + '」'))
    # G
    bad = [u for u in (p.get('images') or []) if re.search(r'(^|/)(_?card|price|tag)[^/]*$', u, re.I) or '/_card/' in u]
    if bad:
        out.append(('G', '値札・タグ置き場の写真が写真リストに入っている：' + bad[0]))
    return out

def main(argv):
    as_json = '--json' in argv
    skus = [a for a in argv if re.fullmatch(r'K\d{5}', a)]
    products = json.load(open(os.path.join(ROOT, 'data/products.json'), encoding='utf-8'))
    products = products['products'] if isinstance(products, dict) else products
    since = (datetime.date.today() - datetime.timedelta(days=14)).isoformat()
    targets = []
    for p in products:
        if skus:
            if p.get('sku') in skus: targets.append(p)
        elif p.get('status') != 'sold' and p.get('published') is not False and (p.get('release') == 'draft' or str(p.get('published_date', '')) >= since):
            targets.append(p)
    rows = [{'sku': p['sku'], 'release': p.get('release'), 'issues': [{'code': c, 'text': x} for c, x in lint(p)]} for p in targets]
    bad = [r for r in rows if r['issues']]
    if as_json:
        print(json.dumps({'checked': len(rows), 'bad': bad}, ensure_ascii=False, indent=1))
    else:
        print(f'点検 {len(rows)}点／直す物 {len(bad)}点')
        for r in bad:
            print(f"- {r['sku']}（{r['release']}）")
            for i in r['issues']:
                print(f"    [{i['code']}] {i['text']}")
    return 1 if bad else 0

if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
