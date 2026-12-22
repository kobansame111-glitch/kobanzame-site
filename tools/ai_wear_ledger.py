# -*- coding: utf-8 -*-
"""着用画像（AI で作った着画・ファイル名が ai_wear_ で始まる物）の掲載台帳（2026-12-14 新規）。build_site.py から呼ぶ。
この中には、メールアドレス・ID・個人名を書かない。

目的：着画が「商品ページを開いた後 → 購入ボタン」に効いたかを、2027-01-07 ごろに数字で見られるようにする。
そのために「いつから着画が載っているか」を品番ごとに残す（2枚目以降の写真が見られた数は、サイト計測の click photo2 が持つ）。

- 台帳：data/ai_wear_ledger.json。1行＝1品番×1ファイル（sku・file・first_published＝初めてサイトに載った日 YYYY-MM-DD）。
- ビルドのたびに、公開中の商品ページに載っている ai_wear_ の画像を数え、台帳に無い組み合わせだけを、その日の日付で足す。
- 足すだけ：すでにある行は書き換えない。ページから消えた物も行は消さない。
- 台帳が壊れていて読めない時は、何も書かない（空から作り直すと、今までの「初めて載った日」を全部失うため）。ビルドのログに残す。
"""
import json
import os

LEDGER_FILE = 'data/ai_wear_ledger.json'
PREFIX = 'ai_wear_'
NOTE = ('着用画像（ai_wear_）の掲載台帳。1行＝1品番×1ファイル。first_published＝初めてサイトに載った日。'
        'ビルドが、台帳に無い組み合わせだけをその日の日付で足す（既存の行は書き換えない・消さない）。tools/ai_wear_ledger.py。')


def wear_pairs(live_products):
    """公開中の商品ページに載っている着用画像の (品番, ファイル名) を、並べ順を決めて重複なしで返す（純粋関数・テスト対象）"""
    seen = set()
    out = []
    for p in live_products:
        sku = p.get('sku')
        if not sku:
            continue
        for url in p.get('images') or []:
            f = os.path.basename(str(url).split('?')[0])
            if f.startswith(PREFIX) and (sku, f) not in seen:
                seen.add((sku, f))
                out.append((sku, f))
    return sorted(out)


def merge(rows, pairs, today):
    """台帳 rows に無い組み合わせだけを today の日付で足す。返す：(新しい rows, 足した行のリスト)。既存の行は同じ物をそのまま返す"""
    have = {(r.get('sku'), r.get('file')) for r in rows}
    added = []
    for sku, f in pairs:
        if (sku, f) not in have:
            row = {'sku': sku, 'file': f, 'first_published': today}
            added.append(row)
            have.add((sku, f))
    return list(rows) + added, added


def load(root):
    """返す：(rows, 読めたか)。ファイルが無い時は ([], True)。壊れている時は ([], False)＝呼んだ側は書かない"""
    path = os.path.join(root, LEDGER_FILE)
    try:
        with open(path, encoding='utf-8') as f:
            d = json.load(f)
        rows = d.get('rows') if isinstance(d, dict) else d
        if not isinstance(rows, list) or not all(isinstance(r, dict) and r.get('sku') and r.get('file') and r.get('first_published') for r in rows):
            raise ValueError('rows の形が違います')
        return rows, True
    except FileNotFoundError:
        return [], True
    except Exception as e:
        print('[ai_wear] %s を読めませんでした（台帳は書き換えません）: %s: %s' % (LEDGER_FILE, type(e).__name__, str(e)[:200]))
        return [], False


def save(root, rows):
    path = os.path.join(root, LEDGER_FILE)
    lines = ',\n'.join('  ' + json.dumps(r, ensure_ascii=False) for r in rows)   # 1行＝1組（差分が読みやすい）
    with open(path, 'w', encoding='utf-8') as f:
        f.write('{\n "_説明": %s,\n "rows": [\n%s\n ]\n}\n' % (json.dumps(NOTE, ensure_ascii=False), lines))


def update(root, live_products, today):
    """ビルドから呼ぶ。台帳に新しい組み合わせがあれば足して書く。返す：足した行のリスト"""
    rows, ok = load(root)
    if not ok:
        return []
    new_rows, added = merge(rows, wear_pairs(live_products), today)
    if added:
        save(root, new_rows)
        print('[ai_wear] 台帳に %d 行を足しました: %s' % (len(added), ', '.join('%s/%s' % (r['sku'], r['file']) for r in added)))
    return added
