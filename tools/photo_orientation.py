# -*- coding: utf-8 -*-
"""商品写真の向きの検品と直し（2026-12-10 龍さん「商品写真を全件検品。今後の出品工程にも向きの検品を組み込む」）。

なぜ作ったか：
  12/6 から、21番 GAS の AI 判定（photo_rotate）で写真を自動で回していた。12/10 の全件検品（1,497枚を目視）で、
  K11567 の17枚のうち、正しかった写真を横倒しにしたり、逆向きに回したりしていたことが分かった。
  → AI の判定は「候補」にとどめ、人（受付デスク）が一覧画像を目で見て、直すと決めた写真だけを回す形にした。
  自動回転は data/photo_rotate_auto_on というファイルを置いたときだけ動く（いまは置いていない＝止めている。tools/photo_rotate.py）。

使い方（どちらも python3 tools/photo_orientation.py ... で動かす）：
  1) 一覧画像を作る（読むだけ。サイトの写真には書き込まない）
       sheet --since 2026-12-09 --out /tmp/orient      … 公開日がその日以降の商品
       sheet --sku K11567 K11616 --out /tmp/orient       … 品番を指定
       sheet --all --out /tmp/orient                     … 公開中の全商品（メルカリの写真は除く）
       sheet --drafts --since 2026-12-03 --out /tmp/orient … 水曜の夜に公開される下書き＋その日以降に公開した商品（毎週の検品はこれ）
     ブラウザと同じく「撮影情報（EXIF）の向き」を反映して並べる。各写真の下に 品番・ファイル名・EXIFの向き・AIの候補 を書く。
     一覧画像は --out の所（サイトの外）に出す。サイトのフォルダには出さない（公開されてしまうため）。
  2) 目で見て直すと決めた写真を回す
       fix --backup <退避先> k11567/01.jpg=180 k11523/03.jpg=90 ...
     角度は「右回り（時計回り）」で 90・180・270。
     - 回す前の写真を --backup の所へ同じ並び（<品番>/<ファイル名>）で写す（元の写真を残す）。退避先が無いときは回さない。
     - 回し方は画素の並べ替え（色・形は変えない）。JPEG で保存し直す（画質90＝tools/photo_rotate.py と同じ・わずかに劣化する）。
       色の設定（ICC）は残し、EXIF は付けない。EXIF に向きの印がある写真は、まず印どおりに起こしてから回す（一覧画像と同じ見え方が基準）。
     - 1枚ずつ進め、失敗した写真は飛ばして名前を出す（回せた分だけ記録する）。
     - v2_*.jpg（背景をそろえた写真）は、服を回してから同じ大きさのキャンバスの真ん中に置き直す（縦長4:5を保つ）。
       服は背景色との違いで切り出し、photo_v2 と同じ大きさの決まりで置き直し、影も同じ作り方で付け直す。
       v2_thumb.jpg は、直した v2_front.jpg を縮めて作り直す。
     - 一覧カード用の小さい写真（thumb/*.webp）は消して、次のサイトづくりで作り直させる。
     - data/photo_orientation_log.json に「いつ・どれを・何度」回したかを書き足す。
     - products.json のその商品に "photo_checked": 日付 を書く（products.json が変わるので、Merge 後にサイトが作り直される）。
       photo_checked がある商品は、自動回転（photo_rotate_auto_on）を入れ直しても回さない。
     - 記録はサイトで公開される。--by に人の名前を書かない（「受付デスク（目視）」など役目で書く）。

決まり（2026-12-10 龍さん）：値札（値段が読める物）・手書きの採寸メモが写った写真は、サイトに出さない。
  一覧画像を見るとき、向きのほかにこれも見る。該当する写真は tools/photo_hidden.py で表示から外す（消さずに外すだけ・戻せる。
  data/photo_hidden.json）。sheet の最後に出る「値札・採寸メモの候補」は機械の目安なので、必ず目で見て決める。

してはいけないこと：Drive の元の写真は触らない。メルカリから読んでいる写真（http で始まる）は回さない（別に写しを置く）。
"""
import argparse
import datetime
import json
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRODUCTS = os.path.join(ROOT, 'data', 'products.json')
LOG = os.path.join(ROOT, 'data', 'photo_orientation_log.json')
OK_DEG = (90, 180, 270)
FIT_H, FIT_W = 0.64, 0.62   # tools/photo_v2.py の FIT_H・FIT_W と同じ値（背景をそろえた写真で服が占める高さ・幅）


def today_jst():
    return (datetime.datetime.utcnow() + datetime.timedelta(hours=9)).strftime('%Y-%m-%d')


def load_products():
    with open(PRODUCTS, encoding='utf-8') as f:
        return json.load(f)


def save_products(products):
    with open(PRODUCTS, encoding='utf-8') as f:
        head = f.read(200)
    indent = 1 if head.startswith('[\n ') and not head.startswith('[\n  ') else 2
    tmp = PRODUCTS + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(products, f, ensure_ascii=False, indent=indent)
        f.write('\n')
    os.replace(tmp, PRODUCTS)        # 途中で止まっても products.json が壊れないように


# ===== 1) 一覧画像 ===============================================================

def pick_products(products, args):
    out = []
    want = {s.upper() for s in (args.sku or [])}
    drafts = getattr(args, 'drafts', False)
    for p in products:
        if want and str(p.get('sku', '')).upper() not in want:
            continue
        if not p.get('published'):
            if drafts and p.get('status') != 'sold':
                out.append(p)          # 水曜の夜に公開される下書き（公開の前に見る）
            continue
        if want or args.all:
            out.append(p)
        elif args.since and str(p.get('published_date') or '') >= args.since:
            out.append(p)
    return out


def local_images(p):
    seen, out = set(), []
    for u in list(p.get('images') or []) + [p.get('thumb') or '']:
        u = str(u).split('?')[0]
        if not u or u.startswith('http') or u in seen:
            continue
        seen.add(u)
        out.append(u.lstrip('/'))
    return out


def make_sheets(products, outdir, cols=6, rows=4, cell=260):
    from PIL import Image, ImageOps, ImageDraw
    os.makedirs(outdir, exist_ok=True)
    done = {}
    led = os.path.join(ROOT, 'data', 'photo_rotated.json')
    if os.path.exists(led):   # 12/6〜12/10 に自動で回し済みの候補は出さない（tools/photo_rotate.py の記録）
        try:
            with open(led, encoding='utf-8') as f:
                done = json.load(f)
        except Exception as e:
            print(f'  注意：{led} が読めません（AI の候補が多めに出ます）… {e!r}')
    recs = []
    for p in products:
        hint = p.get('photo_rotate') if isinstance(p.get('photo_rotate'), dict) else {}
        sku = str(p['sku']).lower()
        for rel in local_images(p):
            name = os.path.basename(rel)
            h = hint.get(name)
            if h is not None and done.get(f'{sku}/{name}') == h:
                h = None
            recs.append({'sku': p['sku'], 'rel': rel, 'hint': h})
    pages = []
    per = cols * rows
    for start in range(0, len(recs), per):
        chunk = recs[start:start + per]
        sheet = Image.new('RGB', (cols * cell, rows * (cell + 30)), 'white')
        d = ImageDraw.Draw(sheet)
        for k, r in enumerate(chunk):
            r['cell'] = f'S{len(pages) + 1:03d}-{k + 1:02d}'
            x, y = (k % cols) * cell, (k // cols) * (cell + 30)
            fp = os.path.join(ROOT, r['rel'])
            try:
                with Image.open(fp) as im:
                    r['exif_o'] = im.getexif().get(274)
                    im = ImageOps.exif_transpose(im).convert('RGB')
                    im.thumbnail((cell - 6, cell - 6))
                    sheet.paste(im, (x + (cell - im.width) // 2, y + (cell - im.height) // 2))
            except Exception as e:
                r['error'] = repr(e)[:200]
                d.text((x + 5, y + 5), 'ERROR', fill='red')
            d.rectangle([x, y + cell, x + cell, y + cell + 30], fill='black')
            d.text((x + 4, y + cell + 2), f"{r['cell']} {r['sku']}", fill='yellow')
            tail = f"{os.path.basename(r['rel'])[:16]} exif={r.get('exif_o')}"
            if r['hint']:
                tail += f" AI候補={r['hint']}"
            d.text((x + 4, y + cell + 15), tail, fill='white')
        fn = os.path.join(outdir, f'S{len(pages) + 1:03d}.jpg')
        sheet.save(fn, quality=82)
        pages.append(fn)
    with open(os.path.join(outdir, 'index.json'), 'w', encoding='utf-8') as f:
        json.dump(recs, f, ensure_ascii=False, indent=1)
    exif_bad = [r for r in recs if r.get('exif_o') not in (None, 1)]
    return pages, recs, exif_bad


# ===== 2) 回す =================================================================

def _save_jpeg(im, fp, icc):
    kw = {'quality': 90, 'optimize': True}
    if icc:
        kw['icc_profile'] = icc
    im.save(fp, 'JPEG', **kw)


def _transpose(im, deg):
    from PIL import Image
    t = {90: Image.Transpose.ROTATE_270, 180: Image.Transpose.ROTATE_180, 270: Image.Transpose.ROTATE_90}[deg]
    return im.transpose(t)   # PIL の ROTATE_n は左回り。右回り90 = 左回り270


def _bg_of(im):
    """キャンバスの四隅の色（背景をそろえた写真の背景色）"""
    w, h = im.size
    px = [im.getpixel((x, y)) for x, y in ((3, 3), (w - 4, 3), (3, h - 4), (w - 4, h - 4))]
    return tuple(sorted(c[i] for c in px)[1] for i in range(3))


def _replace_on_canvas(im, deg):
    """v2_*.jpg 用：背景色から服を切り出して回し、同じ大きさのキャンバスの真ん中に置き直す。
    服の画素は回すだけ。大きさは、回す前に服が占めていた長い方の辺の長さに合わせる（入りきらなければ縮める）。"""
    from PIL import Image, ImageChops, ImageFilter
    rgb = im.convert('RGB')
    bg = _bg_of(rgb)
    diff = ImageChops.difference(rgb, Image.new('RGB', rgb.size, bg)).convert('L')
    mask = diff.point(lambda v: 255 if v > 22 else 0).filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(3))
    box = mask.getbbox()
    if not box:
        raise RuntimeError('服の場所が見つからない')
    obj = rgb.crop(box)
    alpha = mask.crop(box).filter(ImageFilter.GaussianBlur(1.2))
    obj.putalpha(alpha)
    obj = _transpose(obj, deg)
    W, H = rgb.size
    # 大きさは photo_v2 の place() と同じ決まり（服が占める高さ0.64・幅0.62まで）。ほかの商品の写真とそろう
    s = min(H * FIT_H / obj.height, W * FIT_W / obj.width)
    if abs(s - 1) > 0.01:
        obj = obj.resize((max(1, int(obj.width * s)), max(1, int(obj.height * s))), Image.LANCZOS)
    canvas = Image.new('RGBA', (W, H), bg + (255,))
    x, y = (W - obj.width) // 2, (H - obj.height) // 2
    sh = Image.new('RGBA', obj.size, (60, 50, 40, 0))
    sh.putalpha(obj.split()[-1].point(lambda v: int(v * 0.16)))
    canvas.alpha_composite(sh.filter(ImageFilter.GaussianBlur(14)), (x + 10, y + 16))
    canvas.alpha_composite(obj, (x, y))
    return canvas.convert('RGB')


def rotate_one(rel, deg, backup_dir):
    """rel = assets/products/<sku>/<name>。退避 → 回す → thumb を消す。"""
    from PIL import Image
    fp = os.path.join(ROOT, rel)
    sku, name = rel.split('/')[-2], rel.split('/')[-1]
    dst = os.path.join(backup_dir, sku, name)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if not os.path.exists(dst):
        shutil.copy2(fp, dst)
    from PIL import ImageOps
    with Image.open(fp) as im:
        im.load()
        icc = im.info.get('icc_profile')
        up = ImageOps.exif_transpose(im)          # 向きの印があれば、まず印どおりに起こす（一覧画像と同じ見え方）
        if up.mode not in ('RGB', 'L'):
            up = up.convert('RGB')
        if name.startswith('v2_') and name != 'v2_thumb.jpg':
            out = _replace_on_canvas(up, deg)
        else:
            out = _transpose(up, deg)
    _save_jpeg(out, fp, icc)
    th = os.path.join(os.path.dirname(fp), 'thumb', os.path.splitext(name)[0] + '.webp')
    if os.path.exists(th):
        os.remove(th)


def remake_v2_thumb(sku_dir, backup_dir):
    """直した v2_front.jpg から v2_thumb.jpg を作り直す（今の v2_thumb と同じ大きさ）"""
    from PIL import Image
    front = os.path.join(sku_dir, 'v2_front.jpg')
    thumb = os.path.join(sku_dir, 'v2_thumb.jpg')
    if not (os.path.exists(front) and os.path.exists(thumb)):
        return False
    dst = os.path.join(backup_dir, os.path.basename(sku_dir), 'v2_thumb.jpg')
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if not os.path.exists(dst):
        shutil.copy2(thumb, dst)
    with Image.open(thumb) as t:
        size = t.size
        icc = t.info.get('icc_profile')
    with Image.open(front) as f:
        out = f.convert('RGB').resize(size, Image.LANCZOS)
    _save_jpeg(out, thumb, icc)
    th = os.path.join(sku_dir, 'thumb', 'v2_thumb.webp')
    if os.path.exists(th):
        os.remove(th)
    return True


def cmd_fix(args):
    if not args.backup:
        sys.exit('退避先（--backup）がありません。元の写真を残せないので回しません。')
    jobs = []
    for a in args.items:
        key, _, deg = a.partition('=')
        key = key.strip().lower().lstrip('/')
        if key.startswith('assets/products/'):
            key = key[len('assets/products/'):]
        sku, _, name = key.partition('/')
        name = os.path.basename(name)
        try:
            deg = int(deg) % 360
        except ValueError:
            sys.exit(f'角度が数字ではありません：{a}')
        if deg not in OK_DEG or not re.fullmatch(r'k\d+', sku) or not name.lower().endswith(('.jpg', '.jpeg')):
            sys.exit(f'書き方が違います：{a}（例 k11567/01.jpg=180）')
        rel = f'assets/products/{sku}/{name}'
        if not os.path.exists(os.path.join(ROOT, rel)):
            sys.exit(f'写真がありません：{rel}')
        jobs.append((sku, name, rel, deg))
    date = args.date or today_jst()
    log = {}
    if os.path.exists(LOG):
        with open(LOG, encoding='utf-8') as f:
            log = json.load(f)
    touched = set()
    failed = []
    for sku, name, rel, deg in jobs:
        try:
            rotate_one(rel, deg, args.backup)
        except Exception as e:
            failed.append(f'{sku}/{name}')
            print(f'  [向き] 失敗（この写真は回していない）: {sku}/{name} … {e!r}')
            continue
        log.setdefault(f'{sku}/{name}', []).append({'date': date, 'deg': deg, 'by': args.by})
        touched.add(sku)
        print(f'  [向き] {sku}/{name} を右に{deg}度回しました')
        if name == 'v2_front.jpg' and remake_v2_thumb(os.path.join(ROOT, 'assets', 'products', sku), args.backup):
            log.setdefault(f'{sku}/v2_thumb.jpg', []).append({'date': date, 'deg': 0, 'by': args.by,
                                                              'note': '直した v2_front から作り直し'})
            print(f'  [向き] {sku}/v2_thumb.jpg を作り直しました')
    with open(LOG, 'w', encoding='utf-8') as f:
        json.dump(dict(sorted(log.items())), f, ensure_ascii=False, indent=1)
        f.write('\n')
    products = load_products()
    for p in products:
        if str(p.get('sku', '')).lower() in touched:
            p['photo_checked'] = date
    save_products(products)
    print(f'{len(jobs) - len(failed)}枚を回しました（{len(touched)}品番）。元の写真：{args.backup}')
    if failed:
        print(f'回せなかった写真 {len(failed)}枚：' + '、'.join(failed))
        sys.exit(1)


def cmd_sheet(args):
    products = pick_products(load_products(), args)
    pages, recs, exif_bad = make_sheets(products, args.out)
    print(f'{len(products)}品番・{len(recs)}枚 → 一覧画像 {len(pages)}枚（{args.out}）')
    if exif_bad:
        print('EXIF の向きの印が付いた写真（サイトづくりで起こしてから消すべき物）：')
        for r in exif_bad:
            print(f"  {r['sku']} {r['rel']} exif={r['exif_o']}")
    bad = [r for r in recs if r.get('error')]
    if bad:
        print(f'開けなかった写真 {len(bad)}枚（一覧画像に赤い ERROR）：')
        for r in bad:
            print(f"  {r['cell']} {r['sku']} {r['rel']} … {r['error']}")
    hints = [r for r in recs if r.get('hint')]
    if hints:
        print('AI の候補（自動では回していない。目で見て決める）：')
        for r in hints:
            print(f"  {r['cell']} {r['sku']} {os.path.basename(r['rel'])} 右に{r['hint']}度")
    # 2026-12-10 決まり：値札（値段が読める物）・手書きの採寸メモが写った写真はサイトに出さない（歳末セールの二重価格の誤解を防ぐ）。
    #   機械の候補（見落とす・間違えることがある）を出す。一覧画像を目で見て、該当する写真を
    #   python3 tools/photo_hidden.py hide k10471/15.jpg ... で外す（消さずに外すだけ・戻せる）
    try:
        import photo_hidden
        already = photo_hidden.load()
        cands = []
        for r in recs:
            if r.get('error') or os.path.basename(r['rel']).startswith('v2_'):
                continue
            if os.path.basename(r['rel']) in already.get(str(r['sku']).upper(), []):
                continue
            k, w, c = photo_hidden.tag_like(os.path.join(ROOT, r['rel']))
            if c:
                cands.append(r)
        if cands:
            print('値札・採寸メモの候補（機械の目安。目で見て決める。該当すれば photo_hidden.py hide で外す）：')
            for r in cands:
                print(f"  {r['cell']} {r['sku']} {os.path.basename(r['rel'])}")
    except Exception as e:
        print(f'  注意：値札・メモの候補は出せませんでした… {e!r}')


def main():
    ap = argparse.ArgumentParser(description='商品写真の向きの検品と直し')
    sub = ap.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('sheet', help='一覧画像を作る（読むだけ）')
    s.add_argument('--since', help='公開日（published_date）がこの日以降の商品')
    s.add_argument('--sku', nargs='*', help='品番')
    s.add_argument('--all', action='store_true', help='公開中の全商品')
    s.add_argument('--drafts', action='store_true', help='まだ公開していない下書きの商品も入れる（水曜の公開の前に見る）')
    s.add_argument('--out', required=True, help='一覧画像の出し先（サイトのフォルダの外）')
    f = sub.add_parser('fix', help='目で見て決めた写真を回す')
    f.add_argument('items', nargs='+', help='k11567/01.jpg=180 のように（右回りの角度）')
    f.add_argument('--backup', required=True, help='回す前の写真の退避先')
    f.add_argument('--date', help='記録する日（既定は今日・日本時間）')
    f.add_argument('--by', default='受付デスク（目視）', help='誰が見て決めたか')
    args = ap.parse_args()
    if args.cmd == 'sheet':
        out, root = os.path.realpath(args.out), os.path.realpath(ROOT)
        if out == root or out.startswith(root + os.sep):
            sys.exit('一覧画像はサイトのフォルダの外に出してください（公開されてしまうため）')
        if not (args.since or args.sku or args.all or args.drafts):
            sys.exit('--since・--sku・--all・--drafts のどれかを付けてください')
        cmd_sheet(args)
    else:
        cmd_fix(args)


if __name__ == '__main__':
    main()
