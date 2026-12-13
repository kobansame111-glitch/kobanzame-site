#!/usr/bin/env python3
"""部品方式（レゴ方式）の試し（2026-12-13）：着せる → 部品にする → 重ねる → あごで切る → 見比べ画像

使い方（リポジトリの一番上のフォルダで）
  python3 tools/lego_trial.py picks                       # 選んだ10点と組み合わせを表示（0円）
  python3 tools/lego_trial.py gen [--cap 300]             # 1点ずつ AI で着せる（お金がかかる）。要 GEMINI_API_KEY
  python3 tools/lego_trial.py build --tryon-dir DIR --out OUT [--comments comments.json]
                                                          # 部品づくり → 重ね → あごで切る → 見比べ画像（0円・AI は呼ばない）

お金のルール（龍さん 2026-12-13 09:01：上限300円）
  ・1点ごとに「ここまでの合計＋次の1点の見込み」が上限を超えるなら、その時点で止める。
  ・検品（photo_v2 のその場の検品）で不合格が3点を超えたら止める。作り直しはしない（pro の1回だけ）。
部品は公開リポジトリに push しない（OUT は .gitignore の外＝scratch に置き、commit しない）。
"""
import argparse
import csv
import json
import os
import re
import subprocess
import sys

from PIL import Image, ImageDraw, PngImagePlugin

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

# (モデル, ズボン, 上)。理由は picks の表示と報告に使う
PICKS = [
    # 品番, 種類, モデル, 選んだ理由
    ('K10614', 'bottom', 'F06', 'Lee ジーンズ（レディース）。ウエスト+8・股下+2.5'),
    ('K11308', 'bottom', 'F06', 'スエードパンツ無地。ウエスト-2・股下+6（合うのは F06 だけ）'),
    ('K11201', 'bottom', 'M05', 'ROTHCO オレンジカモ。ウエスト+2・股下-0.5（柄の検査）'),
    ('K11492', 'bottom', 'M05', 'Wrangler デニム。ウエスト+4・股下+4.5'),
    ('K11505', 'bottom', 'M06', 'ウールスラックス無地。ウエスト+4・股下+2.5（合うのは M06 だけ）'),
    ('K11314', 'top', 'F06', 'ZUCCA ジャケット（アウター・無地オリーブ）。身幅差-1'),
    ('K11537', 'top', 'F06', 'GIADA シャツ（トップス・無地）。身幅差+4'),
    ('K11493', 'top', 'M05', 'A.P.C. ミリタリージャケット（アウター）。身幅差0'),
    ('K10846', 'top', 'M05', 'ディズニー T シャツ（トップス・プリントあり）。身幅差+9（柄・文字の検査）'),
    ('K11263', 'top', 'M06', 'レザーベスト（アウター）。身幅差+4'),
]
LAYER = {'bottom': 0, 'top': 1}          # 重ねる順（小さいほど下）
PRO_EST_YEN = 25.0                       # 1点の見込み（生成＋写真の仕分け＋検品）。photo_v2.TRYON_EST_YEN['pro'] と同じ
CSV_PATH = os.path.join(ROOT, 'data', 'ai_cost', 'photo_v2.csv')


def pairs(picks=PICKS):
    out = []
    for mid in ('M05', 'M06', 'F06'):
        bots = [p for p in picks if p[2] == mid and p[1] == 'bottom']
        tops = [p for p in picks if p[2] == mid and p[1] == 'top']
        for b, t in zip(bots, tops):
            out.append((mid, b[0], t[0]))
    return out


def cmd_picks(_a):
    for sku, kind, mid, why in PICKS:
        print(f'{sku}  {kind:6s} {mid}  {why}')
    print('組み合わせ：', ', '.join(f'{m}:{b}+{t}' for m, b, t in pairs()))


# ---------------------------------------------------------------- 生成（お金がかかる）
def csv_rows():
    try:
        return list(csv.DictReader(open(CSV_PATH, encoding='utf-8')))
    except OSError:
        return []


def yen_sum(rows, sku):
    return sum(float(r.get('概算円') or 0) for r in rows if r.get('品番') == sku)


def cmd_gen(a):
    if not os.environ.get('GEMINI_API_KEY'):
        sys.exit('GEMINI_API_KEY がありません。生成は行いません。')
    import photo_v2 as P
    od = os.path.join(P.TRYON_DIR, P.now_jst().strftime('%Y%m%d'))
    spent, fails, log = 0.0, 0, []
    for sku, kind, mid, _why in PICKS:
        if spent + PRO_EST_YEN > a.cap:
            print(f'⛔ ここまで {spent:.2f}円＋次の見込み {PRO_EST_YEN:g}円が上限 {a.cap:g}円を超えるので止めます')
            break
        if fails > 3 - 0:   # 不合格が3点を超えたら止める（4点目で止まる）
            print('⛔ 不合格が3点を超えたので止めます'); break
        before = len(csv_rows())
        open(P.TRYON_FILE, 'w', encoding='utf-8').write(f'{sku} {mid} pro\n')
        r = subprocess.run([sys.executable, os.path.join(HERE, 'photo_v2.py')], cwd=ROOT, capture_output=True, text=True)
        print(r.stdout[-1500:]); print(r.stderr[-500:], file=sys.stderr)
        rows = csv_rows()[before:]
        y = sum(float(x.get('概算円') or 0) for x in rows)
        spent += y
        ok = os.path.exists(os.path.join(od, f'{sku}_{mid}.jpg'))
        fails += 0 if ok else 1
        log.append({'sku': sku, 'model': mid, 'yen': round(y, 2), 'rows': [(x.get('処理'), x.get('概算円')) for x in rows], 'passed_auto_check': ok})
        print(f'→ {sku} {mid}：{y:.2f}円（合計 {spent:.2f}円）検品 {"合格" if ok else "不合格または未作成"}')
        if os.path.exists(P.STOP_FILE):
            print('⛔ STOP ファイルができたので止めます'); break
    json.dump({'total_yen': round(spent, 2), 'items': log}, open(os.path.join(od, 'lego_gen_log.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'合計 {spent:.2f}円／不合格 {fails} 点')


# ---------------------------------------------------------------- 部品→重ね→あごで切る→見比べ（0円）
def save_part(part, path, sku, mid, kind):
    info = PngImagePlugin.PngInfo()
    info.add_text('sku', sku); info.add_text('model', mid); info.add_text('kind', kind)
    info.add_text('layer', str(LAYER[kind]))   # 重ねる順：0＝ズボン（下）・1＝アウター／トップス（上）
    part.save(path, pnginfo=info)


def cmd_build(a):
    import crop_chin as C
    import tryon_parts as T
    from photo_v2 import MODEL_PICK
    out = a.out
    for d in ('parts', 'coord', 'crop', 'single'):
        os.makedirs(os.path.join(out, d), exist_ok=True)
    comments = json.load(open(a.comments, encoding='utf-8')) if a.comments else {}
    kind_of = {s: k for s, k, _m, _w in PICKS}
    if a.pairs:  # 試運転用：'M05:K10614+K11309,F06:K11308+K11450'
        prs = [(x.split(':')[0], *x.split(':')[1].split('+')) for x in a.pairs.split(',')]
        for _m, b, t in prs:
            kind_of.setdefault(b, 'bottom'); kind_of.setdefault(t, 'top')
    else:
        prs = pairs()
    parts, infos = {}, {}
    need = {(m, s) for m, b, t in prs for s in (b, t)}
    for mid, sku in sorted(need):
        src = os.path.join(a.tryon_dir, f'{sku}_{mid}.jpg')
        if not os.path.exists(src):
            print(f'・{sku}_{mid}：合格の絵が無いので部品にしない'); continue
        base = Image.open(os.path.join(ROOT, 'data', 'ai_cost', 'models', MODEL_PICK[mid] + '.jpg')).convert('RGB')
        part, aligned, info = T.build_part(base, Image.open(src).convert('RGB'), kind_of[sku])
        save_part(part, os.path.join(out, 'parts', f'{sku}_{mid}_{kind_of[sku]}.png'), sku, mid, kind_of[sku])
        parts[(mid, sku)] = part; infos[f'{sku}_{mid}'] = info
        print(f'部品 {sku}_{mid} ずれ {info["shift"]} 面積 {info["mask_frac"]}')
    json.dump(infos, open(os.path.join(out, 'parts', 'align.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=str)
    det = C.Detectors(); cfg = C.load_config()
    rows = []
    try:
        for mid, b, t in prs:
            if (mid, b) not in parts or (mid, t) not in parts:
                print(f'・{mid} {b}+{t}：部品がそろわないので重ねない'); continue
            base = Image.open(os.path.join(ROOT, 'data', 'ai_cost', 'models', MODEL_PICK[mid] + '.jpg')).convert('RGB')
            order = sorted([(LAYER[kind_of[b]], parts[(mid, b)]), (LAYER[kind_of[t]], parts[(mid, t)])], key=lambda x: x[0])
            comp = T.compose(base, [p for _l, p in order])
            name = f'{mid}_{b}+{t}.jpg'
            cp = os.path.join(out, 'coord', name); comp.save(cp, quality=92)
            crop, rec = C.make_crop(cp, cfg, det)
            crop.save(os.path.join(out, 'crop', name), quality=92)
            singles = []
            for sku in (b, t):
                sp = os.path.join(out, 'single', f'{sku}_{mid}.jpg')
                Image.open(os.path.join(a.tryon_dir, f'{sku}_{mid}.jpg')).convert('RGB').save(sp, quality=92)
                sc, _r = C.make_crop(sp, cfg, det)
                singles.append((f'{sku}（1着だけ着せた絵）', sc))
            rows.append((f'{mid}  {b}（ズボン）＋ {t}（{"アウター" if False else "上"}）', singles, crop, comments.get(f'{mid}_{b}+{t}', '（所見は未記入）'), rec))
            print(f'重ね {name}  あご切り {rec["verdict"]} 線 {rec["line_pct_final"]}％ 下={rec["bottom_kind"]}')
    finally:
        det.close()
    if rows:
        make_compare(rows, os.path.join(out, 'compare.jpg'))
        print('見比べ画像：', os.path.join(out, 'compare.jpg'))


def make_compare(rows, path, cell=(330, 413), text_w=470):
    f_head, f_txt = C_font(20), C_font(17)
    cw, ch = cell
    W = cw * 3 + text_w + 20
    sheet = Image.new('RGB', (W, (ch + 44) * len(rows)), 'white')
    d = ImageDraw.Draw(sheet)
    for r, (title, singles, crop, comment, _rec) in enumerate(rows):
        y = r * (ch + 44)
        d.text((8, y + 8), title, fill='black', font=f_head)
        for i, (lab, im) in enumerate(singles + [('重ねた後（あごで切った）', crop)]):
            sheet.paste(im.resize(cell, Image.LANCZOS), (i * cw, y + 36))
            d.text((i * cw + 6, y + 36 + 2), lab, fill=(200, 0, 0), font=f_txt)
        wrap_text(d, comment, (cw * 3 + 14, y + 40), text_w - 14, f_txt)
    sheet.save(path, quality=90)


def C_font(size):
    from PIL import ImageFont
    for p in ('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc', '/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf'):
        try:
            return ImageFont.truetype(p, size)
        except OSError:
            pass
    return ImageFont.load_default()


def wrap_text(d, text, xy, width, font):
    x, y = xy
    line = ''
    for ch in text:
        if ch == '\n' or d.textlength(line + ch, font=font) > width:
            d.text((x, y), line, fill='black', font=font); y += int(font.size * 1.5); line = '' if ch == '\n' else ch
        else:
            line += ch
    d.text((x, y), line, fill='black', font=font)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('picks').set_defaults(fn=cmd_picks)
    g = sub.add_parser('gen'); g.add_argument('--cap', type=float, default=300.0); g.set_defaults(fn=cmd_gen)
    b = sub.add_parser('build'); b.add_argument('--tryon-dir', required=True); b.add_argument('--out', required=True)
    b.add_argument('--comments'); b.add_argument('--pairs'); b.set_defaults(fn=cmd_build)
    a = ap.parse_args(); a.fn(a)


if __name__ == '__main__':
    main()
