"""グレーの床（コンクリート調）で撮った商品の写真だけ、背景を白く抜く（2026-12-12 龍さん
「今載ってるやつ全部。靴とかアクセは背景が店の背景になってるから、背景がグレーのやつだけ全部白く抜いて」）

AI の代金 0円：無料の切り抜きモデル（rembg の isnet）をこの作業場の CPU で動かす。
  1. 切り抜きモデルで「服（手前の物）の透明度 a」を出す。
  2. 写真のふち（外側4%）のうち背景の所が、ほぼ灰色（色み少・明るさ中くらい）なら「グレーの床の写真」。
     お店の中（木・棚・服の山）や、服で写真が埋まっている寄りの写真は、そのまま。
  3. 白く抜く：背景＝白。服のふちは、元の床の色が混ざった分を差し引いてから白に重ねる（灰色のふちが残らない）。
     服の位置・大きさ・切り取りは元の写真のまま。
使い方：
  python3 tools/photo_gray_to_white.py --plan          … 判定だけ（白にする／そのまま）を data/…ではなく作業場に書く
  python3 tools/photo_gray_to_white.py K11395 K11450    … その品番だけ
  python3 tools/photo_gray_to_white.py --all            … 公開中の全商品（SOLD 含む）
直した写真の一覧用（thumb/<名前>.webp）は作り直す。

12/12 の結果：自動の判定を通った48枚を1枚ずつ目で見て、服が欠けた・つやのある革やしま模様に穴が空いた19枚は元に戻した（30枚を白に）。
自動の判定だけで本番に入れない。必ず作業場の side/ の見比べを目で見てから入れる。元の写真は作業場の orig_backup/ に退避（リポジトリには入れない）。
"""
import json, os, shutil, sys
import numpy as np
import cv2
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(ROOT, '..', 'gray_work')
SKIP_NAMES = ('v2_', 'ai_wear')
_S = []


def alpha_of(im):
    from rembg import new_session, remove
    if not _S:
        _S.append(new_session('isnet-general-use'))
    return np.asarray(remove(im, session=_S[0]).split()[-1]).astype(np.float32) / 255


def judge(arr, a):
    """服の全体が床の上に写っている写真だけを選び、白く抜く透明度を返す。
    戻り値：(白にするか, 理由, 透明度)
    12/12 の試しで、寄りの写真・灰色の服では切り抜きモデルが服の一部しか拾わず服が消えたため、次の4つを全部満たす物だけにした：
    ①写真の上下左右のふち（4%）の9割以上が背景（服がはみ出していない＝全体の写真）
    ②ふちの背景がほぼ灰色（店の中の写真は除く）
    ③背景と判定された所に、床と違う色のかたまりが無い（服の見落としが無い）
    ④服が1つのかたまりで、写真の8〜85%"""
    from scipy import ndimage as ndi
    h, w = a.shape
    k = max(8, int(min(h, w) * 0.04))
    sides = [a[:k], a[-k:], a[:, :k], a[:, -k:]]
    worst = min(float((s_ < 0.05).mean()) for s_ in sides)
    if worst < 0.9:
        return False, f'服が写真のふちにかかっている（背景 {worst:.0%}）＝寄り・はみ出し', None
    ring = np.zeros((h, w), bool); ring[:k] = ring[-k:] = True; ring[:, :k] = ring[:, -k:] = True
    ring &= a < 0.05
    px = arr[ring]
    chroma = px.max(1) - px.min(1); lum = px.mean(1)
    gshare = float(((chroma < 30) & (lum > 60) & (lum < 240)).mean())
    if gshare < 0.9:
        return False, f'ふちの灰色の割合 {gshare:.0%}（店の中など）', None
    lab = cv2.cvtColor(arr.astype(np.uint8), cv2.COLOR_RGB2LAB).astype(np.float32)
    fl = lab[ring]
    mu = np.median(fl, 0)
    sd = np.maximum(np.percentile(np.abs(fl - mu), 95, axis=0), [8.0, 3.0, 3.0])
    z = np.abs(lab - mu) / sd
    notfloor = (z[..., 0] > 1.8) | (z[..., 1] > 1.8) | (z[..., 2] > 1.8)
    notfloor = cv2.medianBlur(notfloor.astype(np.uint8) * 255, 11) > 0
    miss = ndi.binary_opening((a < 0.1) & notfloor & ~ndi.binary_dilation(a > 0.1, iterations=6), iterations=2)
    lab_, n = ndi.label(miss)
    big = float(ndi.sum(miss, lab_, range(1, n + 1)).max() / (h * w)) if n else 0.0
    if big > 0.002:
        return False, f'背景の中に床と違う色のかたまり（写真の{big:.1%}）＝服の見落としの恐れ', None
    core = ndi.binary_fill_holes(ndi.binary_closing(a > 0.5, iterations=4))
    lab_, n = ndi.label(core)
    if n == 0:
        return False, '服が見つからない', None
    sizes = ndi.sum(core, lab_, range(1, n + 1))
    if (sizes >= 0.003 * h * w).sum() != 1:
        return False, f'服のかたまりが{int((sizes >= 0.003 * h * w).sum())}つ', None
    core = lab_ == (1 + int(np.argmax(sizes)))
    share = float(core.mean())
    if not 0.08 <= share <= 0.85:
        return False, f'服の大きさが写真の{share:.0%}', None
    # 輪郭で囲まれた所でも、床の色で切り抜きモデルも背景と言っている所（ズボンの股の間・袖と胴のすき間）は背景に戻す
    gap = core & ~(a > 0.5) & ~notfloor & (a < 0.3)
    gap = ndi.binary_opening(gap, iterations=3)
    core = core & ~gap
    inner = ndi.binary_erosion(core, iterations=4)
    sa = np.where(inner, 1.0, np.where(core, np.maximum(a, 0.5), np.minimum(a, 1.0))).astype(np.float32)
    sa = np.where(ndi.binary_dilation(core, iterations=3), sa, 0.0).astype(np.float32)
    return True, f'灰色 {gshare:.0%}・服 {share:.0%}', cv2.GaussianBlur(sa, (0, 0), 0.8)


def flat_white(arr):
    """アクセサリー（細い鎖）用：切り抜かずに、床の明るさのむらを割り算でならして白に飛ばす。
    鎖は細いので、大きくぼかした絵＝床の明るさになる。床だけが白（255）近くになり、鎖・石は元の濃さのまま残る"""
    small = cv2.resize(arr, (arr.shape[1] // 8, arr.shape[0] // 8), interpolation=cv2.INTER_AREA)
    bg = cv2.medianBlur(small.astype(np.uint8), 15).astype(np.float32)
    bg = cv2.GaussianBlur(bg, (0, 0), 3)
    bg = cv2.resize(bg, (arr.shape[1], arr.shape[0]), interpolation=cv2.INTER_LINEAR)
    r = arr / np.maximum(bg, 1)                     # 床＝1.0 前後
    r = np.clip((r - 0.0) / 0.88, 0, 1)             # 床のざらつき（±1割）は白に飛ばす
    return (r ** 1.15 * 255).astype(np.uint8)


def to_white(arr, a):
    # 背景の色（場所ごと）を、背景の所だけからぼかして推定する
    bgw = (a < 0.05).astype(np.float32)
    small = (arr.shape[1] // 4, arr.shape[0] // 4)
    num = cv2.resize(arr * bgw[..., None], small, interpolation=cv2.INTER_AREA)
    den = cv2.resize(bgw, small, interpolation=cv2.INTER_AREA)
    num = cv2.GaussianBlur(num, (0, 0), 12); den = cv2.GaussianBlur(den, (0, 0), 12)
    bg = num / np.maximum(den[..., None], 1e-3)
    bg = cv2.resize(bg, (arr.shape[1], arr.shape[0]), interpolation=cv2.INTER_LINEAR)
    am = a[..., None]
    fg = np.where(am > 0.02, (arr - (1 - am) * bg) / np.maximum(am, 0.02), 255)
    fg = np.where(am >= 0.98, arr, np.clip(fg, 0, 255))   # 服の中は元の画素のまま
    out = am * fg + (1 - am) * 255.0
    return np.clip(out, 0, 255).astype(np.uint8)


def targets(skus=None):
    ps = json.load(open(os.path.join(ROOT, 'data', 'products.json')))
    out = []
    for p in ps:
        if not p.get('published'):
            continue
        if skus and p['sku'].upper() not in skus:
            continue
        for u in (p.get('images') or []):
            u0 = u.split('?')[0]
            name = u0.split('/')[-1]
            if u0.startswith('/assets/') and not name.startswith(SKIP_NAMES):
                out.append((p['sku'], u0.lstrip('/'), p.get('genre')))
    return out


def make_thumb_webp(rel):
    d, fn = os.path.split(rel)
    stem = os.path.splitext(fn)[0]
    wp = os.path.join(ROOT, d, 'thumb', stem + '.webp')
    if os.path.exists(wp):
        im = Image.open(os.path.join(ROOT, rel)).convert('RGB')
        s = 600 / max(im.size)
        if s < 1:
            im = im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.LANCZOS)
        im.save(wp, 'WEBP', quality=80, method=6)


def main():
    args = sys.argv[1:]
    plan = '--plan' in args
    skus = {x.upper() for x in args if not x.startswith('--')} or None
    if not skus and '--all' not in args and not plan:
        print(__doc__); return
    os.makedirs(os.path.join(WORK, 'side'), exist_ok=True)
    log_fp = os.path.join(WORK, 'log.jsonl')
    done = set()
    if os.path.exists(log_fp):
        done = {json.loads(l)['file'] for l in open(log_fp)}
    for sku, rel, genre in targets(skus):
        if rel in done:
            continue
        fp = os.path.join(ROOT, rel)
        if genre in ('acc', 'shoes'):
            open(log_fp, 'a').write(json.dumps({'file': rel, 'sku': sku, 'white': False, 'why': 'アクセ・靴は元のまま'}, ensure_ascii=False) + '\n')
            continue
        im = Image.open(fp).convert('RGB')
        arr = np.asarray(im).astype(np.float32)
        a = alpha_of(im)
        if genre in ('acc', 'shoes'):
            # 12/12：アクセは床の灰色と銀が見分けられず、白く飛ばすと銀・石の色が変わった。靴はお店の中の写真。どちらも元のまま
            ok, why, sa = False, 'アクセ・靴は元のまま', None
        else:
            ok, why, sa = judge(arr, a)
        rec = {'file': rel, 'sku': sku, 'white': ok, 'why': why}
        if ok and not plan:
            out = Image.fromarray(flat_white(arr) if sa is None else to_white(arr, sa))
            bk = os.path.join(WORK, 'orig_backup', rel)
            os.makedirs(os.path.dirname(bk), exist_ok=True)
            if not os.path.exists(bk):
                shutil.copy2(fp, bk)
            out.save(fp, 'JPEG', quality=90, optimize=True)
            make_thumb_webp(rel)
            side = Image.new('RGB', (im.width * 2, im.height), 'white')
            side.paste(im, (0, 0)); side.paste(out, (im.width, 0)); side.thumbnail((600, 600))
            side.save(os.path.join(WORK, 'side', rel.replace('/', '_')), quality=80)
        open(log_fp, 'a').write(json.dumps(rec, ensure_ascii=False) + '\n')
        print(('白 ' if ok else 'そのまま ') + rel + ' ' + why, flush=True)


if __name__ == '__main__':
    main()
