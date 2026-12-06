#!/usr/bin/env python3
"""部品方式（レゴ方式）の着用画像づくり（2026-12-06・AI は呼ばない・お金は0円）

考え方：
  1. 固定モデルの「元の絵」（白T・黒ズボン・黒靴）と、商品を1着だけ着せた「着せた絵」を比べる。
  2. 着せた絵は AI が少し拡大・移動して描いていることがあるので、頭と靴（服で変わらない所）で
     「拡大縮小＋平行移動」だけの位置合わせをする（align）。
  3. 位置合わせした着せた絵と元の絵の差分から、服の領域のマスクを作る（garment_mask）。
     色の差 → ノイズ除去 → 穴埋め → ふちを少しぼかす。
  4. 元の絵 → ズボンの部品 → 上（トップス／アウター）の部品 の順に重ねる（compose）。

使い方（実物で3コーデを作る）：
  python3 tools/tryon_parts.py            # data/ai_cost/tryon/20261206/parts/ と coord/ に書き出す
  python3 tools/tryon_parts.py --report   # 上に加えて /tmp/parts_report.jpg・/tmp/parts_zoom.jpg を作る

中身は Pillow と numpy だけ（OpenCV・rembg・AI は使わない）。
"""
import argparse
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_DIR = os.path.join(ROOT, 'data', 'ai_cost', 'models')
TRYON_DIR = os.path.join(ROOT, 'data', 'ai_cost', 'tryon', '20261206')
MODEL_BASE = {'M05': '20261206/M05_1', 'M06': '20261206/M06_1', 'F05': '20261206/F05_2', 'F06': '20261206/F06_2'}  # photo_v2.py の MODEL_PICK と同じ
FONT = '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'

# 試すコーデ：(モデル, ズボンの品番, 上の品番)
COORDS = [('M05', 'K10614', 'K11309'), ('F06', 'K11308', 'K11494'), ('F06', 'K11308', 'K11450')]
KIND = {'K10614': 'bottom', 'K11308': 'bottom', 'K11309': 'top', 'K11494': 'top', 'K11450': 'top',
        'K10562': 'top', 'K11449': 'top'}


# ---------------------------------------------------------------- 基本の道具
def to_arr(im):
    return np.asarray(im.convert('RGB')).astype(np.float32)


def to_img(a):
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def background_model(a, margin=40):
    """背景の色を1行ずつ左右のふちから取り、横方向は左右を直線でつなぐ（壁のむらに合わせる）"""
    h, w, _ = a.shape
    left = np.median(a[:, :margin], axis=1)        # (h,3)
    right = np.median(a[:, w - margin:], axis=1)
    t = np.linspace(0, 1, w)[None, :, None]
    return left[:, None, :] * (1 - t) + right[:, None, :] * t


def person_mask(a, thr=22.0):
    """背景と違う所＝人。白Tは壁と近いので、色み（彩度の差）も足して見る"""
    bg = background_model(a)
    d = np.sqrt(((a - bg) ** 2).sum(axis=2))
    chroma = lambda x: x.max(axis=2) - x.min(axis=2)
    dc = np.abs(chroma(a) - chroma(bg))
    m = (d > thr) | (dc > 10)
    return open_close(m, 2)


def _shift_or(m, r):
    """正方形 (2r+1) の膨張（numpy だけ）"""
    out = m.copy()
    h, w = m.shape
    p = np.pad(m, r)
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            out |= p[r + dy:r + dy + h, r + dx:r + dx + w]
    return out


def dilate(m, r):
    if r <= 0:
        return m.copy()
    # 大きい r は r=1 を繰り返すより、分けて行う（速さのため）
    out = m
    while r > 0:
        k = min(r, 3)
        out = _shift_or(out, k)
        r -= k
    return out


def erode(m, r):
    return ~dilate(~m, r)


def open_close(m, r):
    """ノイズ除去（小さな点を消す）→ 小さな穴をふさぐ"""
    m = dilate(erode(m, r), r)
    return erode(dilate(m, r), r)


def fill_holes(m):
    """外につながっていない穴（False の島）を埋める。外のふちからの塗りつぶしを numpy で行う"""
    h, w = m.shape
    outside = np.zeros_like(m)
    outside[0, :] = ~m[0, :]; outside[-1, :] = ~m[-1, :]
    outside[:, 0] |= ~m[:, 0]; outside[:, -1] |= ~m[:, -1]
    free = ~m
    while True:
        grown = dilate(outside, 1) & free
        # 行・列の方向に一気に伸ばして回数を減らす
        if (grown == outside).all():
            break
        outside = grown
    return m | (free & ~outside)


def largest_components(m, keep=2, min_frac=0.02):
    """つながった塊のうち大きいものだけ残す（離れた小さなゴミを消す）。単純なラベル付け"""
    h, w = m.shape
    lab = np.zeros((h, w), np.int32)
    sizes = []
    cur = 0
    ys, xs = np.nonzero(m)
    for y0, x0 in zip(ys, xs):
        if lab[y0, x0]:
            continue
        cur += 1
        stack = [(y0, x0)]
        lab[y0, x0] = cur
        n = 0
        while stack:
            y, x = stack.pop()
            n += 1
            for yy, xx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                if 0 <= yy < h and 0 <= xx < w and m[yy, xx] and not lab[yy, xx]:
                    lab[yy, xx] = cur
                    stack.append((yy, xx))
        sizes.append(n)
    if not sizes:
        return m
    order = np.argsort(sizes)[::-1]
    total = max(sizes)
    keep_ids = [i + 1 for i in order[:keep] if sizes[i] >= min_frac * total]
    return np.isin(lab, keep_ids)


# ---------------------------------------------------------------- 位置合わせ
def landmarks(a):
    """人の頭のてっぺん・足の下・頭の左右の中心（x）を返す"""
    m = person_mask(a)
    # 壁のむら（上のふちの影など）を人と見ないように、一番大きい塊（体）だけ残す
    m = largest_components(m, keep=1)
    h, w = m.shape
    rows = np.nonzero(m[:, w // 6:w * 5 // 6].sum(axis=1) > 3)[0]
    top, bottom = int(rows[0]), int(rows[-1])
    head = m[top:top + max(10, (bottom - top) // 14)]
    xs = np.nonzero(head.any(axis=0))[0]
    cx = float(xs.mean()) if len(xs) else w / 2
    return {'top': top, 'bottom': bottom, 'cx': cx, 'height': bottom - top}


def warp(im, s, tx, ty, size=None, fill=None):
    """着せた絵を元の絵の座標へ：元の座標 = s * 着せた座標 + (tx, ty)"""
    size = size or im.size
    coeffs = (1 / s, 0, -tx / s, 0, 1 / s, -ty / s)
    if fill is None:
        fill = tuple(int(v) for v in np.asarray(im.convert('RGB'))[5, 5])
    return im.transform(size, Image.AFFINE, coeffs, resample=Image.BICUBIC, fillcolor=fill)


def _windows(lm, h, w):
    """位置合わせに使う所：頭（顔・髪）と靴。服で変わらない所"""
    hh = lm['height']
    cx = int(lm['cx'])
    hw = int(hh * 0.09)
    head = (max(0, lm['top'] - 8), min(h, lm['top'] + int(hh * 0.11)), max(0, cx - hw), min(w, cx + hw))
    feet = (max(0, lm['bottom'] - int(hh * 0.05)), min(h, lm['bottom'] + 6), max(0, cx - int(hh * 0.16)), min(w, cx + int(hh * 0.16)))
    return [head, feet]


def _score(base_g, warped_g, wins):
    tot = 0.0
    for y0, y1, x0, x1 in wins:
        a = base_g[y0:y1, x0:x1]; b = warped_g[y0:y1, x0:x1]
        tot += float(np.abs(a - b).mean())
    return tot / len(wins)


def align(base_im, try_im):
    """拡大縮小＋平行移動だけの位置合わせ。頭のてっぺん・足・頭の中心で当たりを付け、
    頭と靴の窓の差が一番小さくなる所を細かく探す。戻り値：(s, tx, ty, 情報)"""
    if try_im.size != base_im.size:
        try_im = try_im.resize(base_im.size, Image.LANCZOS)
    b = to_arr(base_im); t = to_arr(try_im)
    lb = landmarks(b); lt = landmarks(t)
    s0 = lb['height'] / max(1, lt['height'])
    tx0 = lb['cx'] - s0 * lt['cx']
    ty0 = lb['top'] - s0 * lt['top']
    h, w = b.shape[:2]
    wins = _windows(lb, h, w)
    bg = b.mean(axis=2)
    gray_try = try_im.convert('L')

    def sc(s, tx, ty):
        return _score(bg, np.asarray(warp(gray_try, s, tx, ty, base_im.size, fill=230)).astype(np.float32), wins)

    # 当たりは2つ：①動かさない（頼み文どおりなら一番近い）②頭・足の印から計算した位置。差の小さい方から探す
    best = min((sc(1.0, 0.0, 0.0), 1.0, 0.0, 0.0), (sc(s0, tx0, ty0), s0, tx0, ty0))
    before = best[0]
    # 粗く → 細かく
    for ds, dt in ((0.02, 6.0), (0.008, 2.0), (0.003, 1.0)):
        improved = True
        while improved:
            improved = False
            _, s, tx, ty = best
            for cand in ((s + ds, tx, ty), (s - ds, tx, ty), (s, tx + dt, ty), (s, tx - dt, ty), (s, tx, ty + dt), (s, tx, ty - dt)):
                # 拡大縮小を変えるときは頭の中心が動かないように移動も直す
                v = sc(*cand)
                if v < best[0] - 1e-4:
                    best = (v, *cand); improved = True
    v, s, tx, ty = best
    info = {'base': lb, 'try': lt, 'start': {'s': round(s0, 4), 'tx': round(tx0, 1), 'ty': round(ty0, 1)},
            'diff_identity': round(_score(bg, np.asarray(gray_try).astype(np.float32), wins), 2),
            'diff_start': round(before, 2), 'diff_after': round(v, 2)}
    return s, tx, ty, info


def describe_shift(s, tx, ty, w, h):
    """位置合わせの量を人が読める形に（画の中心がどれだけ動いたか）"""
    cx, cy = w / 2, h / 2
    return {'scale': round(s, 4), 'scale_pct': round((1 / s - 1) * 100, 1),   # 着せた絵は元より何％大きく描かれていたか
            'center_dx_px': round(s * cx + tx - cx, 1), 'center_dy_px': round(s * cy + ty - cy, 1)}


# ---------------------------------------------------------------- マスクと重ね
def garment_mask(base_a, try_a, kind, lm, thr=34.0, weak=18.0, grow=30, feather=2.0):
    """服の領域（0〜1 の float）。kind='top' はアウター・トップス、'bottom' はズボン。
    lm は元の絵の landmarks（範囲を縦で絞るのに使う）"""
    h, w = base_a.shape[:2]
    d = np.sqrt(((try_a - base_a) ** 2).sum(axis=2))
    fg_try = person_mask(try_a)
    fg_base = person_mask(base_a)
    # ズボンは「着せた絵で服がある所＋元の服が消えた所」（細いズボンに替えたとき黒ズボンが残らないように）。
    # 上は着せた絵の人の範囲だけ（前の開きから見える黒ズボンのふちを拾って開きがふさがるのを防ぐ）
    m = (d > thr) & ((fg_try | fg_base) if kind == 'bottom' else fg_try)
    top, hh = lm['top'], lm['height']
    rows = np.zeros(h, bool)
    if kind == 'top':
        rows[top + int(hh * 0.125):top + int(hh * 0.93)] = True      # あごの下から（顔・髪は使わない）
    else:
        rows[top + int(hh * 0.40):top + int(hh * 0.955)] = True      # 腰から靴の手前まで（靴は元の絵）
    m &= rows[:, None]
    m = open_close(m, 2)
    # 弱い差（紺の影と黒ズボンなど色が近い所）は、強い差の所につながっていれば足す（ヒステリシス）
    # ただし色み（r-g・b-g）が「その服の色み」に近く、元の絵のその場所の色みより服に近い所だけ（黒ズボンへのはみ出し防止）
    weak_m = (d > weak) & fg_try & rows[:, None] & closer_to_garment(try_a, base_a, m)
    for _ in range(grow):
        g = dilate(m, 1) & weak_m | m
        if (g == m).all():
            break
        m = g
    m = largest_components(m, keep=3, min_frac=0.05)
    m = dilate(m, 4)
    m = fill_holes(m)
    m = erode(m, 4)
    if kind == 'top':
        m = hem_fill(m, fg_try)
    # 元の服が消えた所・服のふちの外の壁も部品に入れる（白Tの袖やふちの影が残らないように）。
    # 上の服では白Tのある高さ（肩〜腰）だけ：腰より下でやると、下に重ねたズボンを壁で消してしまう
    extra = np.zeros(h, bool)
    if kind == 'top':
        extra[top + int(hh * 0.125):top + int(hh * 0.40)] = True
    else:
        extra[:] = rows
    m |= (vanished_mask(base_a, try_a) | (dilate(m, 8) & wall_like(try_a))) & extra[:, None]
    m &= rows[:, None]
    alpha = Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(feather))
    return np.asarray(alpha).astype(np.float32) / 255.0


def wall_like(a):
    """壁らしい所（色みが背景と同じで、明るさも近い）"""
    bgm = background_model(a)
    ct = np.sqrt(((chroma2(a) - chroma2(bgm)) ** 2).sum(axis=-1))
    return (ct < 3.5) & (np.abs(a.mean(axis=2) - bgm.mean(axis=2)) < 20)


def vanished_mask(base_a, try_a):
    """元の絵では人（白Tの袖・黒ズボンのふち）なのに、着せた絵では壁になっている所。
    ここも部品に入れないと、上着の肩や脇から白Tがはみ出して残る。
    壁は真ん中ほど明るい（ふちから取った背景より明るい）ので、明るさでなく色み（r-g・b-g）で見る：
    白Tは青み（b>=r）、壁は黄み（b<r）"""
    bgm = background_model(try_a)
    cb = chroma2(bgm)
    ct = np.sqrt(((chroma2(try_a) - cb) ** 2).sum(axis=-1))
    cbase = np.sqrt(((chroma2(base_a) - cb) ** 2).sum(axis=-1))
    lum_t = try_a.mean(axis=2); lum_bg = bgm.mean(axis=2)
    d = np.sqrt(((try_a - base_a) ** 2).sum(axis=2))
    wall_in_try = (ct < 3.5) & (np.abs(lum_t - lum_bg) < 20)
    person_in_base = (cbase > 5.5) | (np.abs(base_a.mean(axis=2) - lum_bg) > 40)
    m = wall_in_try & person_in_base & (d > 8)
    m = open_close(m, 1)
    return dilate(m, 2)


def chroma2(a):
    """明るさを除いた色み（r-g, b-g）"""
    return np.stack([a[..., 0] - a[..., 1], a[..., 2] - a[..., 1]], axis=-1)


def closer_to_garment(try_a, base_a, strong, k=2.5):
    """着せた絵の色みが「服の色み（強い差の所の平均）」に近く、元の絵のその場所の色みより服に近いか"""
    if strong.sum() < 50:
        return np.zeros(strong.shape, bool)
    ct = chroma2(try_a); cb = chroma2(base_a)
    mu = ct[strong].mean(axis=0); sd = ct[strong].std(axis=0) + 3.0
    to_g = np.sqrt((((ct - mu) / sd) ** 2).sum(axis=-1))
    to_b = np.sqrt((((ct - cb) / sd) ** 2).sum(axis=-1))
    return (to_g < k) & (to_g + 0.5 < to_b)


def hem_fill(m, fg, win=41, max_gap=50):
    """上着の裾の「かけ」を埋める。紺と黒ズボンのように色が近い所は差分で取れず、
    裾の線が欠けて下の服が透けるため。列ごとの裾の高さを左右の列の中央値でならし、
    欠けが max_gap 画素までなら（前の開き＝長い欠けは埋めない）人の範囲で埋める"""
    h, w = m.shape
    has = m.any(axis=0)
    bottom = np.where(has, h - 1 - np.argmax(m[::-1], axis=0), -1)
    out = m.copy()
    r = win // 2
    for x in np.nonzero(has)[0]:
        nb = bottom[max(0, x - r):x + r + 1]
        nb = nb[nb >= 0]
        target = int(np.median(nb))
        gap = target - bottom[x]
        if 0 < gap <= max_gap:
            out[bottom[x]:target + 1, x] |= fg[bottom[x]:target + 1, x]
    return out


def make_part(try_aligned_im, alpha):
    """部品＝透明な背景の PNG（RGBA）"""
    rgba = np.dstack([np.asarray(try_aligned_im.convert('RGB')), (alpha * 255).astype(np.uint8)])
    return Image.fromarray(rgba, 'RGBA')


def compose(base_im, parts):
    """元の絵の上に部品を順に重ねる（後ろほど上）"""
    out = base_im.convert('RGBA')
    for p in parts:
        out = Image.alpha_composite(out, p)
    return out.convert('RGB')


def build_part(base_im, try_im, kind):
    """位置合わせ → マスク → 部品。戻り値：(部品, 位置合わせした着せた絵, 情報)"""
    if try_im.size != base_im.size:
        try_im = try_im.resize(base_im.size, Image.LANCZOS)
    s, tx, ty, info = align(base_im, try_im)
    w, h = base_im.size
    fill = tuple(int(v) for v in np.asarray(base_im.convert('RGB'))[5, 5])
    al = warp(try_im, s, tx, ty, base_im.size, fill=fill)
    alpha = garment_mask(to_arr(base_im), to_arr(al), kind, info['base'])
    info['shift'] = describe_shift(s, tx, ty, w, h)
    info['mask_frac'] = round(float(alpha.mean()), 4)
    return make_part(al, alpha), al, info


# ---------------------------------------------------------------- 実物で回す
def _font(size):
    try:
        return ImageFont.truetype(FONT, size)
    except OSError:
        return ImageFont.load_default()


def run(report=False):
    parts_dir = os.path.join(TRYON_DIR, 'parts'); coord_dir = os.path.join(TRYON_DIR, 'coord')
    os.makedirs(parts_dir, exist_ok=True); os.makedirs(coord_dir, exist_ok=True)
    cache, infos = {}, {}

    def part(sku, mid):
        key = f'{sku}_{mid}'
        if key not in cache:
            base = Image.open(os.path.join(MODEL_DIR, MODEL_BASE[mid] + '.jpg')).convert('RGB')
            tr = Image.open(os.path.join(TRYON_DIR, key + '.jpg')).convert('RGB')
            p, al, info = build_part(base, tr, KIND[sku])
            p.save(os.path.join(parts_dir, key + '.png'))
            cache[key] = (p, al, tr); infos[key] = info
            print(key, json.dumps({'shift': info['shift'], 'diff': [info['diff_identity'], info['diff_start'], info['diff_after']],
                                   'mask': info['mask_frac']}, ensure_ascii=False))
        return cache[key]

    # 7枚全部のずれを測る（部品は全部作る）
    for f in sorted(os.listdir(TRYON_DIR)):
        n = f[:-4].split('_')
        if f.endswith('.jpg') and len(n) == 2 and n[1] in MODEL_BASE:
            part(n[0], n[1])

    rows = []
    for mid, bot, top in COORDS:
        base = Image.open(os.path.join(MODEL_DIR, MODEL_BASE[mid] + '.jpg')).convert('RGB')
        pb, _, trb = part(bot, mid); pt, _, trt = part(top, mid)
        c = compose(base, [pb, pt])
        name = f'{mid}_{bot}+{top}.jpg'
        c.save(os.path.join(coord_dir, name), quality=90)
        rows.append((mid, bot, top, base, trb, trt, c))
    with open(os.path.join(TRYON_DIR, 'parts', 'align.json'), 'w') as fh:
        json.dump(infos, fh, ensure_ascii=False, indent=1)
    if report:
        make_report(rows)
    return infos


def make_report(rows, path='/tmp/parts_report.jpg', zoom_path='/tmp/parts_zoom.jpg'):
    W, H = 348, 432
    lab = ['元の絵', 'ズボンを着せた絵', '上を着せた絵', '重ねたコーデ']
    f = _font(20)
    sheet = Image.new('RGB', (W * 4, (H + 34) * len(rows)), 'white')
    d = ImageDraw.Draw(sheet)
    for r, (mid, bot, top, base, trb, trt, c) in enumerate(rows):
        y = r * (H + 34)
        names = [f'{mid} 元の絵', f'{bot} を着せた絵', f'{top} を着せた絵', f'重ねた {bot}+{top}']
        for i, im in enumerate((base, trb, trt, c)):
            sheet.paste(im.resize((W, H), Image.LANCZOS), (i * W, y + 34))
            d.text((i * W + 6, y + 4), names[i], fill='black', font=f)
    sheet.save(path, quality=88)
    # 境目の拡大：腰〜太もも・手首・裾（元の絵の landmarks から位置を決める）
    zs = []
    for mid, bot, top, base, trb, trt, c in rows:
        lm = landmarks(to_arr(base))
        t, hh, cx = lm['top'], lm['height'], int(lm['cx'])
        boxes = {'腰〜太もも': (cx - int(hh * .17), t + int(hh * .40), cx + int(hh * .17), t + int(hh * .62)),
                 '手首': (cx - int(hh * .26), t + int(hh * .40), cx - int(hh * .02), t + int(hh * .58)),
                 '裾（足首）': (cx - int(hh * .17), t + int(hh * .80), cx + int(hh * .17), t + int(hh * 1.0))}
        tiles = []
        for k, b in boxes.items():
            tiles.append((f'{mid} {bot}+{top} {k}', c.crop(b).resize((360, int(360 * (b[3] - b[1]) / (b[2] - b[0]))), Image.LANCZOS)))
        zs.append(tiles)
    th = max(t.size[1] for row in zs for _, t in row) + 30
    z = Image.new('RGB', (360 * 3 + 20, th * len(zs)), 'white')
    dz = ImageDraw.Draw(z); fz = _font(16)
    for r, row in enumerate(zs):
        for i, (name, t) in enumerate(row):
            z.paste(t, (i * 370, r * th + 28)); dz.text((i * 370 + 4, r * th + 4), name, fill='black', font=fz)
    z.save(zoom_path, quality=90)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--report', action='store_true')
    a = ap.parse_args()
    run(report=a.report)
