"""写真に写っているグレーの床の部分だけを白くする（2026-12-12 龍さん「正面・背面以外も、グレーの部分が写ってるやつは全部白に」）

photo_gray_to_white.py（服を丸ごと切り抜く）は、寄りの写真で服が半分消えた。こちらは服を切り抜かない：
  1. 写真のふちで「灰色」かつ切り抜きモデル（isnet・無料）が背景と言う所＝床の見本
  2. 見本から床の色の幅を測り、「床の色で、背景と言われていて、ふちの床とつながっている所」だけを白にする
  3. 境目は数画素ぼかす。服の画素は触らない
AI代0円。自動の判定だけで本番に入れない。作業場の見比べ（../floor_work/side）を必ず目で見て、だめな物は戻す。
使い方：python3 tools/photo_floor_to_white.py --all ／ 品番を並べる
"""
import json, os, shutil, sys
import numpy as np
import cv2
from PIL import Image
from scipy import ndimage as ndi

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(ROOT, '..', 'floor_work')
_S = []


def alpha_of(im):
    from rembg import new_session, remove
    if not _S:
        _S.append(new_session('isnet-general-use'))
    return np.asarray(remove(im, session=_S[0]).split()[-1]).astype(np.float32) / 255


def floor_white(arr, a):
    h, w = a.shape
    k = max(8, int(min(h, w) * 0.03))
    ring = np.zeros((h, w), bool); ring[:k] = ring[-k:] = True; ring[:, :k] = ring[:, -k:] = True
    ch = arr.max(2) - arr.min(2); lum = arr.mean(2)
    seed = ring & (a < 0.1) & (ch < 30) & (lum > 60) & (lum < 235)
    if seed.sum() < 0.08 * ring.sum():
        return None, f'ふちに床がほとんど無い（{seed.sum() / ring.sum():.0%}）'
    lab = cv2.cvtColor(arr.astype(np.uint8), cv2.COLOR_RGB2LAB).astype(np.float32)
    fl = lab[seed]
    mu = np.median(fl, 0)
    sd = np.maximum(np.percentile(np.abs(fl - mu), 95, axis=0), [10.0, 3.0, 3.0])
    spread = np.percentile(np.abs(fl - mu), 95, axis=0)
    if max(spread[1], spread[2]) >= 9:
        return None, f'床の見本に色のある物が混ざっている（色のばらつき {max(spread[1], spread[2]):.0f}）'
    z = np.abs(lab - mu) / sd
    fg = a > 0.5
    if fg.any():
        sim = float(((z[..., 0] < 1.6) & (z[..., 1] < 1.6) & (z[..., 2] < 1.6))[fg].mean())
        if sim > 0.7:   # 12/12 K11452・K11466：灰色の服が床と見分けられず、服まで白くなった
            return None, f'服の色が床とほぼ同じ（{sim:.0%}）＝灰色の服は触らない'
    floorlike = (z[..., 0] < 1.6) & (z[..., 1] < 1.6) & (z[..., 2] < 1.6) & (a < 0.5)
    floorlike = cv2.medianBlur(floorlike.astype(np.uint8) * 255, 7) > 0
    lab_, n = ndi.label(floorlike | seed)
    keep = np.unique(lab_[seed]); keep = keep[keep > 0]
    region = np.isin(lab_, keep)
    region = ndi.binary_opening(region, iterations=2)
    share = float(region.mean())
    if share < 0.03:
        return None, f'床が写真の{share:.0%}だけ'
    # 背景と言われた所で床の色でない大きなかたまりが残る＝床の模様が強い／見本がずれている
    left = (a < 0.1) & ~region & ~ndi.binary_dilation(a > 0.3, iterations=8)
    left = ndi.binary_opening(left, iterations=3)
    if left.mean() > 0.04:
        return None, f'床なのに白にできない所が写真の{left.mean():.0%}（床の色がばらばら）'
    soft = cv2.GaussianBlur(region.astype(np.float32), (0, 0), 1.5)
    soft = np.minimum(soft, 1 - np.clip(a - 0.3, 0, 0.7) / 0.7)      # 服のふち（a が高い所）は塗らない
    out = arr + soft[..., None] * (255.0 - arr)
    return np.clip(out, 0, 255).astype(np.uint8), f'床 {share:.0%}'


def targets(skus=None):
    out = []
    for p in json.load(open(os.path.join(ROOT, 'data', 'products.json'))):
        if not p.get('published') or (skus and p['sku'].upper() not in skus):
            continue
        for u in p.get('images') or []:
            u0 = u.split('?')[0]; name = u0.split('/')[-1]
            if u0.startswith('/assets/') and not name.startswith(('v2_', 'ai_wear')):
                out.append((p['sku'], u0.lstrip('/')))
    return out


def main():
    args = sys.argv[1:]
    skus = {x.upper() for x in args if not x.startswith('--')} or None
    if not skus and '--all' not in args:
        print(__doc__); return
    os.makedirs(os.path.join(WORK, 'side'), exist_ok=True)
    log_fp = os.path.join(WORK, 'log.jsonl')
    done = {json.loads(l)['file'] for l in open(log_fp)} if os.path.exists(log_fp) else set()
    for sku, rel in targets(skus):
        if rel in done:
            continue
        fp = os.path.join(ROOT, rel)
        im = Image.open(fp).convert('RGB'); arr = np.asarray(im).astype(np.float32)
        res, why = floor_white(arr, alpha_of(im))
        if res is not None:
            bk = os.path.join(WORK, 'orig_backup', rel); os.makedirs(os.path.dirname(bk), exist_ok=True)
            if not os.path.exists(bk):
                shutil.copy2(fp, bk)
            out = Image.fromarray(res); out.save(fp, 'JPEG', quality=90, optimize=True)
            side = Image.new('RGB', (im.width * 2, im.height), 'white'); side.paste(im, (0, 0)); side.paste(out, (im.width, 0))
            side.thumbnail((500, 500)); side.save(os.path.join(WORK, 'side', rel.replace('/', '_')), quality=78)
        open(log_fp, 'a').write(json.dumps({'file': rel, 'sku': sku, 'white': res is not None, 'why': why}, ensure_ascii=False) + '\n')


if __name__ == '__main__':
    main()
