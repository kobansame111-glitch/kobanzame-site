# -*- coding: utf-8 -*-
"""商品写真の向きを正しくする（2026-12-06 龍さん「ドライブにあげた商品の写真の向きを正位置に直すやつ入れたい」）。

どう動くか：
- 写真受付（21番 GAS）が AI で「この写真を何度回すと正しい向きになるか」（右回り 0/90/180/270）を見て、
  Drive の写真の説明欄に「rot=90」のように書く。
- 下書きづくり（67番 GAS）が products.json の商品に "photo_rotate": {"03.jpg": 90} を書く。
- このファイルは、サイトを作るとき（build_site.py の最初）に、assets/products/<品番>/ の写真を
  その角度だけ右回りに回して上書きし、撮影情報（EXIF）も消す。回した記録は data/photo_rotated.json に残し、
  2回目からは回さない（同じ写真を何度も回さない）。
- 一覧カード用の小さい写真（thumb/*.webp）は消して、次の組み立てで作り直させる。
- EXIF に「向き」の印がある写真は、まずその印どおりに起こしてから回す（スマホの縦横の印を反映）。

2026-12-10 から：自動では回さない（data/photo_rotate_auto_on を置いたときだけ回す）。AI の判定は「候補」として残し、
  向きの検品と直しは tools/photo_orientation.py（一覧画像を目で見て、直すと決めた写真だけ回す）で行う。

してはいけないこと：Drive の元の写真は触らない（ここで回すのはサイトのリポジトリの写真だけ）。
失敗しても、サイトづくりは止めない（その写真は回さずに次へ）。
"""
import json
import os

LEDGER = 'data/photo_rotated.json'
OK_DEG = (90, 180, 270)


def _load_ledger(root):
    fp = os.path.join(root, LEDGER)
    if not os.path.exists(fp):
        return {}
    try:
        with open(fp, encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _save_ledger(root, d):
    fp = os.path.join(root, LEDGER)
    with open(fp, 'w', encoding='utf-8') as f:
        json.dump(dict(sorted(d.items())), f, ensure_ascii=False, indent=1)
        f.write('\n')


def rotate_file(fp, deg):
    """fp の写真を右回りに deg 度回して上書きする。EXIF は残さない。"""
    from PIL import Image, ImageOps
    with Image.open(fp) as im:
        im.load()
        up = ImageOps.exif_transpose(im)          # スマホの向きの印があれば、まずその向きに起こす
        out = up.rotate(-deg, expand=True)        # PIL の rotate は左回りなので、右回り deg は -deg
        if out.mode not in ('RGB', 'L'):
            out = out.convert('RGB')
        out.save(fp, 'JPEG', quality=90, optimize=True)   # exif を渡さない＝撮影情報は消える


AUTO_SWITCH = 'data/photo_rotate_auto_on'


def apply_rotations(root, products, log=print):
    """products の "photo_rotate" を見て、まだ回していない写真を回す。回した枚数を返す。
    2026-12-10 龍さん OK：自動では回さない（AI の判定が K11567 で正しい写真を横倒しにしたため）。
    photo_rotate は「候補」として残し、受付デスクが tools/photo_orientation.py の一覧画像を目で見て直す。
    もう一度自動で回すには data/photo_rotate_auto_on というファイルを置く。"""
    if not os.path.exists(os.path.join(root, AUTO_SWITCH)):
        n = sum(1 for p in products if isinstance(p.get('photo_rotate'), dict) and p.get('photo_rotate'))
        if n:
            log(f'  [向き] 自動回転は止めています（AI の候補がある商品 {n}点。目視の検品で直す：tools/photo_orientation.py）')
        return 0
    ledger = _load_ledger(root)
    done = 0
    for p in products:
        rot = p.get('photo_rotate')
        if not isinstance(rot, dict) or not rot:
            continue
        sku = str(p.get('sku') or '').lower()
        if not sku or p.get('photo_checked'):     # 目視の検品で直した商品は自動では回さない（tools/photo_orientation.py）
            continue
        for name, deg in rot.items():
            try:
                deg = int(deg) % 360
            except Exception:
                continue
            name = os.path.basename(str(name))           # 「../」などで別の場所を指さない
            key = f'{sku}/{name}'
            if deg not in OK_DEG or ledger.get(key) == deg:
                continue
            fp = os.path.join(root, 'assets', 'products', sku, name)
            if not os.path.exists(fp):
                continue
            try:
                rotate_file(fp, deg)
                stem = os.path.splitext(name)[0]
                th = os.path.join(root, 'assets', 'products', sku, 'thumb', stem + '.webp')
                if os.path.exists(th):
                    os.remove(th)                        # 一覧カードの小さい写真は作り直させる
                ledger[key] = deg
                done += 1
                log(f'  [向き] {key} を右に{deg}度回しました')
            except Exception as e:
                log(f'  [向き] 失敗（回さずに次へ）: {key} … {e}')
    if done:
        _save_ledger(root, ledger)
    return done
