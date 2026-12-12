"""背景をそろえた写真（v2_front／v2_back／v2_thumb／v2_mannequin）の背景を、オフホワイト（灰色っぽく見える）から白に替える
（2026-12-12 龍さん「グレーちょっと汚いという評価なので白に。お金をかけずに、今ある容量を最大限使って」）

やり方（AI の代金 0円・この作業場の CPU だけ）：
  1. 写真のふち（外側2%）の色の中央値＝今の背景色 B を測る。明るい無地でなければ触らない（透過していない写真＝元の写真はそのまま）。
  2. 無料の切り抜きモデル（rembg の isnet・手元で動く）で「服の透明度 a」を出す。
  3. 「背景の色 B と、そこから影の色に向かう線の上にある色」で、しかも服でない（a が小さい）所＝背景。
  4. 背景には B→白 の差を足す。服のふちは (1-a) の割合だけ足す。服の画素は1つも変えない。
     影は「白の上の影」として残る（形も濃さも元のまま）。
使い方：
  python3 tools/photo_white_bg.py                 … products.json で使っている v2_ 写真を全部
  python3 tools/photo_white_bg.py --dry K11395    … 書き換えずに、見比べ画像だけ作る
直した写真の一覧小さい版（thumb/v2_*.webp）は消す → 作り直す（写真だけの変更ではサイトづくりが動かないので、12/12 は手で作り直して同じPRに入れた）。
"""
import json, os, sys
import numpy as np
from PIL import Image
from scipy import ndimage as ndi

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHADOW = np.array([60.0, 50.0, 40.0])   # photo_v2.place() の影の色
WHITE = 255.0
NAMES = ('v2_front.jpg', 'v2_back.jpg', 'v2_thumb.jpg', 'v2_mannequin.jpg')
_SESSION = []


def garment_alpha(im):
    from rembg import new_session, remove
    if not _SESSION:
        _SESSION.append(new_session('isnet-general-use'))
    return np.asarray(remove(im, session=_SESSION[0]).split()[-1]).astype(np.float32) / 255


def border_color(arr):
    h, w = arr.shape[:2]
    k = max(4, int(min(h, w) * 0.02))
    ring = np.concatenate([arr[:k].reshape(-1, 3), arr[-k:].reshape(-1, 3), arr[:, :k].reshape(-1, 3), arr[:, -k:].reshape(-1, 3)])
    return np.median(ring, axis=0), float(np.mean(np.abs(ring - np.median(ring, axis=0))))


def whiten(im):
    """戻り値：(白にした画像, 記録)。無地の背景でなければ (None, 理由)"""
    arr = np.asarray(im.convert('RGB')).astype(np.float32)
    B, spread = border_color(arr)
    if B.min() < 200 or B.max() - B.min() > 15 or spread > 6:
        return None, f'無地の明るい背景ではない（ふちの色 {B.astype(int).tolist()}・ばらつき {spread:.1f}）'
    if B.min() >= 252:
        return None, 'もう白'
    a = garment_alpha(im)
    # 背景の色 B → 影の色 の線に、どれだけ近いか（JPEG のざらつき分は許す）
    d = SHADOW - B
    s = np.clip(((arr - B) @ d) / (d @ d), 0, 0.35)
    resid = np.linalg.norm(arr - (B + s[..., None] * d), axis=-1)
    cand = (resid < 9) & (a < 0.5)
    lab, n = ndi.label(cand)
    sizes = ndi.sum(cand, lab, range(1, n + 1)) if n else []
    keep = np.zeros(n + 1, bool)
    keep[1:] = np.asarray(sizes) >= 300          # 小さな点（服の中のたまたま近い色）は背景にしない
    bg = keep[lab]
    bg = ndi.binary_opening(bg, iterations=1) | (bg & ~ndi.binary_erosion(bg))  # 細いノイズを除く
    band = ndi.binary_dilation(bg, iterations=5) & ~bg
    w = np.where(bg, 1.0, np.where(band, 1.0 - a, 0.0)).astype(np.float32)
    out = np.clip(arr + w[..., None] * (WHITE - B), 0, 255).astype(np.uint8)
    return Image.fromarray(out), {'bg_before': B.astype(int).tolist(), 'bg_share': round(float(bg.mean()), 3)}


def targets(skus=None):
    ps = json.load(open(os.path.join(ROOT, 'data', 'products.json')))
    seen = []
    for p in ps:
        if skus and p.get('sku', '').upper() not in skus:
            continue
        for u in (p.get('images') or []) + [p.get('thumb') or '']:
            name = u.split('?')[0].split('/')[-1]
            if name in NAMES:
                path = os.path.join(ROOT, u.split('?')[0].lstrip('/'))
                if os.path.exists(path) and path not in seen:
                    seen.append(path)
    return seen


def main():
    args = sys.argv[1:]
    dry = '--dry' in args
    skus = {a.upper() for a in args if not a.startswith('--')} or None
    out_dir = os.path.join(ROOT, '..', 'white_bg_check')
    os.makedirs(out_dir, exist_ok=True)
    report = []
    for path in targets(skus):
        im = Image.open(path)
        res, info = whiten(im)
        rel = os.path.relpath(path, ROOT)
        if res is None:
            print(f'そのまま：{rel}（{info}）', flush=True)
            report.append({'file': rel, 'skip': info})
            continue
        side = Image.new('RGB', (im.width * 2, im.height), 'white')
        side.paste(im.convert('RGB'), (0, 0)); side.paste(res, (im.width, 0))
        side.thumbnail((800, 800))
        side.save(os.path.join(out_dir, rel.replace('/', '_')), quality=80)
        if not dry:
            res.save(path, 'JPEG', quality=90, optimize=True)
            stem = os.path.splitext(os.path.basename(path))[0]
            wp = os.path.join(os.path.dirname(path), 'thumb', stem + '.webp')
            if os.path.exists(wp):
                os.remove(wp)
        print(f'白にした：{rel} {info}', flush=True)
        report.append({'file': rel, **info})
    json.dump(report, open(os.path.join(out_dir, 'report.json'), 'w'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
