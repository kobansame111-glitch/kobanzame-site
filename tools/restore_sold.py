#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""過去に売れた商品を、git の履歴から data/products.json に戻す（S-1201-03・2026-12-02 新規・1回だけ手で動かす道具。サイトのビルドからは呼ばない）。
また、売れた日（data/sold_dates.json）を、履歴から「初めて sold になったコミットの日」で作る。

使い方：
  python3 tools/restore_sold.py            # 何をするか表示するだけ（何も書かない）
  python3 tools/restore_sold.py --apply    # products.json と sold_dates.json に書く

戻す物：履歴のどこかで status が sold で、今の products.json から消えている品。**写真が残っている物だけ**（assets/products/<品番>/ に画像がある）。
値段は変えない（消える直前の値のまま）。下書き（release: draft）で消えた物は release を live にして、SOLD の商品として出す。
KMS の台帳から戻す分は、台帳の書き出し（CSV）が要るので、この道具では扱わない。
"""
import argparse
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRODUCTS = 'data/products.json'


def git(*args):
    return subprocess.check_output(['git'] + list(args), cwd=ROOT, text=True)


def history():
    """[(commit, 日付)]（古い順）。products.json を変えたコミットだけ"""
    out = git('log', '--format=%H %ad', '--date=short', '--reverse', '--', PRODUCTS)
    return [tuple(l.split()) for l in out.splitlines() if l.strip()]


def scan(revs):
    """履歴を1回なぞって、{品番: 最後に見た商品} と {品番: 初めて sold を見た日} を返す"""
    last, first_sold = {}, {}
    for h, d in revs:
        try:
            data = json.loads(git('show', '%s:%s' % (h, PRODUCTS)))
        except Exception:
            continue
        for p in data:
            s = p.get('sku')
            if not s:
                continue
            last[s] = p
            if p.get('status') == 'sold' and s not in first_sold:
                first_sold[s] = d
    return last, first_sold


def has_photos(sku):
    d = os.path.join(ROOT, 'assets', 'products', sku.lower())
    return os.path.isdir(d) and any(f.lower().endswith(('.jpg', '.jpeg', '.png', '.webp')) for f in os.listdir(d))


def plan(now_products, last, first_sold):
    """戻す商品の一覧（純粋関数に近い・書かない）。返す：(戻す商品, 写真が無くて戻さない品番)"""
    now = {p['sku'] for p in now_products}
    restore, skipped = [], []
    for sku, p in last.items():
        if sku in now or p.get('status') != 'sold':
            continue
        if not has_photos(sku):
            skipped.append(sku)
            continue
        q = json.loads(json.dumps(p))
        q['status'] = 'sold'
        q['published'] = True
        q['release'] = 'live'   # 下書きのまま売れて消えた物も、SOLD の商品として出す
        restore.append(q)
    return restore, skipped


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true')
    a = ap.parse_args(argv)
    with open(os.path.join(ROOT, PRODUCTS), encoding='utf-8') as f:
        now_products = json.load(f)
    revs = history()
    last, first_sold = scan(revs)
    restore, skipped = plan(now_products, last, first_sold)
    print('履歴のコミット %d 件・履歴の品 %d 点・今の商品 %d 点' % (len(revs), len(last), len(now_products)))
    for p in restore:
        print('  戻す：%s  %s  税込%s円  売れた日（初めて sold を見た日）%s' % (p['sku'], p.get('slug'), (p.get('prices') or {}).get('site'), first_sold.get(p['sku'])))
    if skipped:
        print('  写真が無いので戻さない：' + ' '.join(skipped))
    dates = {s: first_sold[s] for s in sorted(first_sold) if s in {p['sku'] for p in now_products} | {p['sku'] for p in restore} and (
        s in {p['sku'] for p in restore} or any(x['sku'] == s and x.get('status') == 'sold' for x in now_products))}
    print('売れた日を記録する品：%d 点' % len(dates))
    if not a.apply:
        print('（--apply を付けると書きます）')
        return 0
    merged = now_products + restore
    with open(os.path.join(ROOT, PRODUCTS), 'w', encoding='utf-8') as f:
        json.dump(merged, f, ensure_ascii=False, indent=1)
        f.write('\n')
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import sold_policy
    cur = sold_policy.load_dates(ROOT)
    cur.update({k: v for k, v in dates.items() if k not in cur})
    sold_policy.save_dates(ROOT, cur)
    print('書きました：%s に %d 点を戻し、%s に %d 点' % (PRODUCTS, len(restore), sold_policy.DATES_FILE, len(cur)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
