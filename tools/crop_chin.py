#!/usr/bin/env python3
"""AI 着用画像の「顔の上を切り落とす」試し crop_chin（2026-12-09 試し・公開しない・AI は呼ばない＝0円）

何をするか
  全身の着用画像から、目と鼻を必ず切り落とし、口元〜あごの間から下を残す。
  下は ①アウター・トップス＝太もも中ほど ②ズボン・丈の長い物＝足首まで。
  縦横の比はサイトの商品写真と同じ 4:5（1200×1500）。足りない所は背景の色で足す。
  切った後に無料の顔検出（mediapipe）をかけ、目・鼻が残っていたら線を下げて切り直す。
  それでも残るときは「不合格」にする（画像は作るが、不合格と記録する）。

どこに設定があるか
  tools/crop_chin_config.json … モデルごとの「切る線の高さ（画像の上から何％か）」。
    line_pct  … 顔の上を切る線（口元〜あごの間）
    thigh_pct … 太もも中ほど（アウター・トップスの下端）
    ankle_pct … 足首（ズボン・丈の長い物の下端）
    waist_pct … 腰（寄りの下端）
  モデルが設定に無いときは、その画像から顔・体の位置を測って使う（画面に「測定」と出す）。

使い方（リポジトリの一番上のフォルダで）
  python3 tools/crop_chin.py list  data/ai_cost/tryon/20261206             # 着用画像の一覧（ファイル名・モデル・品番）
  python3 tools/crop_chin.py calibrate data/ai_cost/tryon/20261206          # 設定ファイルに入れる値の目安を測る
  python3 tools/crop_chin.py crop data/ai_cost/tryon/20261206 --out /tmp/out --sheet /tmp/out/sheet.jpg
  python3 tools/crop_chin.py crop 画像.jpg --mode close --out /tmp/out       # 寄り（口元〜腰）
  python3 tools/test_crop_chin.py                                            # 模擬テスト（AI も顔検出も使わない）

やらないこと：AI の画像生成・サイトの商品データ（products.json）の変更・元画像の上書き。
顔検出の型（無料・Google の mediapipe）は初回だけ ~/.cache/kobanzame_crop_chin/ に自動で保存する
（環境変数 CROP_CHIN_MODEL_DIR で場所を変えられる）。
"""
import argparse
import datetime
import glob
import json
import os
import re
import sys
import urllib.request

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(ROOT, 'tools', 'crop_chin_config.json')
PRODUCTS = os.path.join(ROOT, 'data', 'products.json')
CANVAS = (1200, 1500)                     # photo_v2.py の CANVAS と同じ（4:5）
FONT_CANDIDATES = ['/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',   # photo_v2.py と同じ
                   '/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf']
MODEL_BASE = 'https://storage.googleapis.com/mediapipe-models/'
MODEL_FILES = {                            # 無料・Google 公開の顔／体の検出モデル
    'face_detector': 'face_detector/blaze_face_short_range/float16/1/blaze_face_short_range.tflite',
    'face_landmarker': 'face_landmarker/face_landmarker/float16/1/face_landmarker.task',
    'pose_landmarker': 'pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task',
}

LINE_STEP = 0.4          # 目・鼻が残ったとき、線を下げる幅（画像の高さの％）
NOSE_MARGIN = 0.3        # 鼻の下から線までの最低の余白（％）
DETECT_MIN_SCORE = 0.4   # 切った後の画像で「顔が見つかった」とみなす点数
LIP_TO_CHIN = 0.5        # 測定のとき：口〜あごの何割の所を線にするか（0.5＝真ん中）


# ---------------------------------------------------------------- 設定・ファイル名

def load_config(path=CONFIG_PATH):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def parse_name(path):
    """ファイル名から（モデル, 品番のリスト）を取る。例 K10562_M06_cheap.jpg → ('M06', ['K10562'])
    コーデ F06_K11308+K11450.jpg → ('F06', ['K11308', 'K11450'])。取れなければ None。"""
    base = os.path.basename(path)
    m = re.search(r'(?:^|_)([MF]\d{2})(?=[_.+]|$)', base)
    skus = re.findall(r'K\d{5}', base)
    return (m.group(1) if m else None), skus


def is_front_wear(path):
    """12/6 型の「全身の正面」着用画像か（後ろ・寄り・元写真・参照は除く）。"""
    base = os.path.basename(path)
    if re.match(r'^K\d{5}_[MF]\d{2}(_cheap|_pro)?\.jpg$', base):
        return True
    return bool(re.match(r'^[MF]\d{2}_K\d{5}(\+K\d{5})+\.jpg$', base))


def find_images(targets, only_front=True):
    files = []
    for t in targets:
        if os.path.isdir(t):
            files += sorted(glob.glob(os.path.join(t, '**', '*.jpg'), recursive=True))
        else:
            files.append(t)
    return [f for f in files if (not only_front or is_front_wear(f))]


def product_info(sku):
    """products.json から（カテゴリ, 着丈cm）を取る。無ければ ('', None)。"""
    try:
        with open(PRODUCTS, encoding='utf-8') as f:
            for p in json.load(f):
                if p.get('sku') == sku:
                    cat = p.get('category') or ''
                    length = None
                    spec = p.get('spec')
                    rows = spec.items() if isinstance(spec, dict) else (spec or [])
                    for row in rows:
                        k, v = (row[0], row[1])
                        if k == 'サイズ':
                            m = re.search(r'着丈\s*([\d.]+)\s*cm', str(v))
                            if m:
                                length = float(m.group(1))
                    return cat, length
    except (OSError, ValueError, TypeError):
        pass
    return '', None


def decide_bottom_kind(skus, cfg, info=product_info):
    """下の切り位置の種類を決める。'ankle'（足首）か 'thigh'（太もも中ほど）と、理由。
    ①設定の sku_kind に品番があればそれ ②カテゴリにズボン系の語 ③着丈が long_garment_cm 以上 → ankle ／ それ以外 → thigh。
    コーデ（品番が2つ以上）は、どれか1つでも ankle なら ankle。"""
    kinds, reasons = [], []
    for sku in skus or []:
        over = (cfg.get('sku_kind') or {}).get(sku)
        if over in ('ankle', 'thigh'):
            kinds.append(over); reasons.append(f'{sku}:設定で{over}'); continue
        cat, length = info(sku)
        if any(w in cat for w in cfg.get('ankle_category_words', [])):
            kinds.append('ankle'); reasons.append(f'{sku}:カテゴリ「{cat}」はズボン系')
        elif length is not None and length >= cfg.get('long_garment_cm', 90):
            kinds.append('ankle'); reasons.append(f'{sku}:着丈{length:g}cmは丈の長い物')
        else:
            kinds.append('thigh'); reasons.append(f'{sku}:' + (f'着丈{length:g}cm' if length else 'カテゴリ「%s」' % cat) + 'はアウター・トップス')
    if not kinds:
        return 'thigh', '品番が分からないので太もも中ほど'
    return ('ankle' if 'ankle' in kinds else 'thigh'), ' / '.join(reasons)


# ---------------------------------------------------------------- 顔・体の検出（mediapipe）

def _model_path(key):
    d = os.environ.get('CROP_CHIN_MODEL_DIR') or os.path.join(os.path.expanduser('~'), '.cache', 'kobanzame_crop_chin')
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, os.path.basename(MODEL_FILES[key]))
    if not os.path.exists(p):
        print(f'  （検出モデルを保存します：{os.path.basename(p)}）', file=sys.stderr)
        urllib.request.urlretrieve(MODEL_BASE + MODEL_FILES[key], p)
    return p


class Detectors:
    """顔検出（BlazeFace）・顔ランドマーク・体のランドマーク。必要になった時に1回だけ読み込む。"""

    def __init__(self):
        self._face = self._lm = self._pose = None

    def _libs(self):
        import mediapipe as mp
        from mediapipe.tasks.python import vision, BaseOptions
        return mp, vision, BaseOptions

    @property
    def face(self):
        if self._face is None:
            mp, vision, B = self._libs()
            self._face = vision.FaceDetector.create_from_options(vision.FaceDetectorOptions(
                base_options=B(model_asset_path=_model_path('face_detector')), min_detection_confidence=0.3))
        return self._face

    @property
    def landmarker(self):
        if self._lm is None:
            mp, vision, B = self._libs()
            self._lm = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
                base_options=B(model_asset_path=_model_path('face_landmarker')), num_faces=1,
                min_face_detection_confidence=0.2, min_face_presence_confidence=0.2))
        return self._lm

    @property
    def pose(self):
        if self._pose is None:
            mp, vision, B = self._libs()
            self._pose = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(
                base_options=B(model_asset_path=_model_path('pose_landmarker')), min_pose_detection_confidence=0.3))
        return self._pose

    def close(self):
        """終わりに閉じる（閉じないと終了時に mediapipe が警告を出す）。"""
        for d in (self._face, self._lm, self._pose):
            if d is not None:
                d.close()
        self._face = self._lm = self._pose = None

    def mp_image(self, im):
        import mediapipe as mp
        return mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(np.array(im.convert('RGB'))))


def _upscaled(im, box, target_h=1100):
    """画像の一部（box）を切り出して、検出しやすいよう拡大する（顔は全身画像だと小さいため）。"""
    crop = im.crop(box)
    s = max(1.0, target_h / crop.height)
    return crop.resize((max(1, round(crop.width * s)), max(1, round(crop.height * s))), Image.LANCZOS), crop


def measure_face(im, det):
    """顔の高さを（画像の上から何％か）で返す。見つからなければ None。
    キー：eye_bottom（目の下）・nose_bottom（鼻の下）・lip（口）・chin（あご）"""
    W, H = im.size
    tries = [(int(W * .2), 0, int(W * .8), int(H * .35)), (0, 0, W, H)]   # まず頭まわり、だめなら全体
    for box in tries:
        up, crop = _upscaled(im, box)
        r = det.landmarker.detect(det.mp_image(up))
        if not r.face_landmarks:
            continue
        L = r.face_landmarks[0]
        pct = lambda idx: max(L[i].y for i in idx) * crop.height / H * 100.0 + box[1] / H * 100.0
        return {'eye_bottom': pct([145, 374]), 'nose_bottom': pct([2, 98, 327, 97, 326]),
                'lip': pct([13, 14]), 'chin': pct([152])}
    return None


def measure_body(im, det):
    """体の関節の高さ（％）。hip（腰）・knee（ひざ）・ankle（足首）・heel（かかと）。見つからなければ None。"""
    r = det.pose.detect(det.mp_image(im))
    if not r.pose_landmarks:
        return None
    L = r.pose_landmarks[0]
    avg = lambda a, b: (L[a].y + L[b].y) / 2 * 100.0
    return {'hip': avg(23, 24), 'knee': avg(25, 26), 'ankle': avg(27, 28), 'heel': avg(29, 30)}


def face_remains(crop_im, det):
    """切った後の画像に、目・鼻が残っていないか。残っていれば理由の文字のリスト、無ければ []。
    顔検出（BlazeFace）と顔ランドマークの両方を、画像の上の方（顔が残るならここ）にかける。"""
    W, H = crop_im.size
    up, _ = _upscaled(crop_im, (int(W * .15), 0, int(W * .85), max(2, int(H * .5))), target_h=1000)
    img = det.mp_image(up)
    found = []
    for d in det.face.detect(img).detections:
        score = d.categories[0].score
        if score < DETECT_MIN_SCORE:
            continue
        names = ['右目', '左目', '鼻']
        inside = [names[i] for i in range(3) if 0.0 <= d.keypoints[i].y <= 1.0 and 0.0 <= d.keypoints[i].x <= 1.0]
        if inside:
            found.append(f'顔検出で{"・".join(inside)}が見つかった（点数{score:.2f}）')
    r = det.landmarker.detect(img)
    if r.face_landmarks:
        L = r.face_landmarks[0]
        inside = [n for n, idx in (('目', (33, 133, 362, 263)), ('鼻', (1,))) if any(0.0 <= L[i].y <= 1.0 for i in idx)]
        if inside:
            found.append(f'顔ランドマークで{"・".join(inside)}が見つかった')
    return found


# ---------------------------------------------------------------- 切り出し・4:5 に整える（検出なし・テストできる）

def _edge_color(arr, rows, left=True):
    k = max(2, int(arr.shape[1] * 0.02))
    strip = arr[rows, :k] if left else arr[rows, -k:]
    return np.median(strip.reshape(-1, 3), axis=0)


def _bg_field(arr):
    """各行の左端・右端の色をつないだ背景の推定（背景は明るさが少しずつ変わるため）。"""
    h, w = arr.shape[:2]
    k = max(2, int(w * 0.02))
    left = np.median(arr[:, :k], axis=1)            # (h,3)
    right = np.median(arr[:, -k:], axis=1)
    t = np.linspace(0, 1, w)[None, :, None]
    return left[:, None, :] * (1 - t) + right[:, None, :] * t


def subject_span(arr, thresh=28):
    """服・体が横にどこからどこまであるか（背景との差で調べる）。(左, 右) の画素位置。"""
    diff = np.abs(arr.astype(np.float32) - _bg_field(arr)).max(axis=2) > thresh
    cols = np.where(diff.sum(axis=0) >= 3)[0]
    if len(cols) == 0:
        return 0, arr.shape[1] - 1
    return int(cols[0]), int(cols[-1])


def _terms(xn, yn):
    """3次の曲面の項（x・y は 0〜1）。"""
    return np.stack([np.ones_like(xn), xn, yn, xn * xn, xn * yn, yn * yn, xn ** 3, xn * xn * yn, xn * yn * yn, yn ** 3], axis=-1)


def fit_background(full):
    """元画像の背景だけ（左右の端 8％・上の 7％＝頭の上）から、背景の明るさの変化をなめらかな面で当てはめる。
    返すもの：f(ys, w) → 行 ys（配列）・幅 w の背景画像（行は元画像の外なら端にそろえる）。"""
    H, W = full.shape[:2]
    ys, xs = np.mgrid[0:H:3, 0:W:3]
    m = (xs < W * 0.08) | (xs > W * 0.92) | (ys < H * 0.07)
    A = _terms(xs[m] / (W - 1.0), ys[m] / (H - 1.0))
    coef = np.stack([np.linalg.lstsq(A, full[ys[m], xs[m], c].astype(np.float64), rcond=None)[0] for c in range(3)], axis=1)

    def f(rows, width):
        yy = np.clip(np.asarray(rows, dtype=np.float64), 0, H - 1)[:, None] / (H - 1.0)
        xx = (np.linspace(0, W - 1, width)[None, :]) / (W - 1.0)
        yy, xx = np.broadcast_arrays(yy, xx)
        return np.clip(_terms(xx, yy) @ coef, 0, 255)
    return f


def _pad_rows(arr, n, top, ctx=None):
    """上（top=True）か下に、背景の色で n 行足す。
    ctx=(元画像の配列, 切り出しの上の行, 下の行, 背景の面) があれば、背景の面で描き、切り出しの端の背景との明るさのずれを
    直してつなぐ（つなぎ目が出ない）。無ければ端の行の左右の色をなだらかにつなぐ。"""
    if n <= 0:
        return arr
    w = arr.shape[1]
    if ctx is not None:
        full, y0, y1, model = ctx
        rows = np.arange(y0 - n, y0) if top else np.arange(y1, y1 + n)
        fill = model(rows, w)
        edge = slice(0, 6) if top else slice(-6, None)                    # 切り出しの端の行の、左右の背景とのずれを直す
        near = model(np.arange(y0, y0 + 6) if top else np.arange(y1 - 6, y1), w)
        k = max(2, int(w * 0.04))
        err = np.concatenate([(arr[edge, :k] - near[:, :k]).reshape(-1, 3), (arr[edge, -k:] - near[:, -k:]).reshape(-1, 3)])
        fill = np.clip(fill + np.median(err, axis=0), 0, 255).astype(np.uint8)
        return np.concatenate([fill, arr] if top else [arr, fill], axis=0)
    rows = slice(0, 6) if top else slice(-6, None)
    left, right = _edge_color(arr, rows, True), _edge_color(arr, rows, False)
    t = np.linspace(0, 1, w)[None, :, None]
    fill = np.repeat((left * (1 - t) + right * t).astype(np.uint8), n, axis=0)
    return np.concatenate([fill, arr] if top else [arr, fill], axis=0)


def ctx_for(ctx, left, right):
    """横を詰めたとき、背景の面も同じ列（left〜right）だけを返すようにした ctx を作る。"""
    if ctx is None:
        return None
    full, y0, y1, model = ctx
    W = full.shape[1]

    def sub(rows, width):
        wide = model(rows, W)
        cols = np.linspace(left, right - 1, width).round().astype(int)
        return wide[:, cols]
    return full, y0, y1, sub


def fit_ratio(arr, ratio=(4, 5), side_margin=0.04, ctx=None):
    """arr（高さ×幅×3）を 4:5 に整える。(整えた配列, 何をしたかの説明) を返す。
    幅が余る → 体が収まるなら横を切る（体を真ん中に）。収まらないなら上下に背景の色を足す。
    幅が足りない → 左右に背景の色を足す（端の列をのばす）。ctx は _pad_rows の説明を見る。"""
    h, w = arr.shape[:2]
    rw, rh = ratio
    want_w = h * rw / rh
    if abs(w - want_w) < 1:
        return arr, '比はそのまま'
    if w > want_w:
        x0, x1 = subject_span(arr)
        need = (x1 - x0 + 1) + 2 * side_margin * w
        tw = int(round(want_w))
        if need <= tw:
            left = int(round((x0 + x1) / 2 - tw / 2))
            left = max(0, min(left, w - tw))
            return arr[:, left:left + tw], f'横を切った（{w}→{tw}px・体は収まる）'
        # 体が 4:5 の幅に収まらない：横を「体の幅＋余白」まで詰めてから、上下に背景の色を足して 4:5 にする
        # （全幅のまま足すと、体が小さく背景の帯ばかり大きくなる）
        side = int(round(side_margin * w))
        left = max(0, x0 - side)
        right = min(w, x1 + 1 + side)
        cx = (x0 + x1) / 2
        half = max(cx - left, right - cx)               # 体を真ん中に置く
        left, right = int(max(0, round(cx - half))), int(min(w, round(cx + half)))
        narrow = arr[:, left:right]
        nw = narrow.shape[1]
        want_h = int(round(nw * rh / rw))
        if want_h <= h:                                  # 詰めたら横が足りない（まれ）→ 左右に足す方へ
            return fit_ratio(narrow, ratio, side_margin, ctx)
        extra = want_h - h
        top = extra // 2
        out = _pad_rows(_pad_rows(narrow, top, True, ctx_for(ctx, left, right)), extra - top, False, ctx_for(ctx, left, right))
        return out, f'体が4:5の幅に収まらないので、横を体の幅に詰めて（{w}→{nw}px）上下に背景の色を足した（+{extra}px）'
    extra = int(round(want_w)) - w
    lp = extra // 2
    out = np.pad(arr, ((0, 0), (lp, extra - lp), (0, 0)), mode='edge')
    return out, f'左右に背景の色を足した（+{extra}px）'


def crop_region(im, top_pct, bottom_pct):
    """上から top_pct〜bottom_pct ％の横長の帯を切り出す（全幅）。"""
    W, H = im.size
    y0 = int(round(H * top_pct / 100.0))
    y1 = min(H, int(round(H * bottom_pct / 100.0)))
    if y1 - y0 < 8:
        raise ValueError(f'切る範囲が小さすぎます（{top_pct:.1f}〜{bottom_pct:.1f}％）')
    return np.array(im.convert('RGB'))[y0:y1], y0, y1


# ---------------------------------------------------------------- 1枚を切る

def model_settings(model, cfg, im, det):
    """モデルの線の設定を返す。設定に無ければ画像から測る。(設定の辞書, 'config'|'測定', 顔の測定)"""
    face = measure_face(im, det)          # 毎回測る：設定とのずれを検出するため（設定が主・測定は確認用）
    s = (cfg.get('models') or {}).get(model)
    if s:
        return dict(s), 'config', face
    body = measure_body(im, det)
    if not face or not body:
        raise RuntimeError(f'モデル {model} は設定に無く、画像からも顔・体が測れませんでした')
    s = {'line_pct': round(face['lip'] + LIP_TO_CHIN * (face['chin'] - face['lip']), 2),
         'thigh_pct': round(body['hip'] + 0.5 * (body['knee'] - body['hip']), 2),
         'ankle_pct': round(body['heel'] - 0.5, 2),
         'waist_pct': round(body['hip'] + 1.0, 2)}
    return s, '測定', face


def make_crop(path, cfg, det, mode='main', kind=None, model=None):
    """1枚を切る。mode 'main'＝あごの下〜太もも／足首、'close'＝あごの下〜腰（寄り）。
    返すもの：(PIL 画像 1200×1500, 記録の辞書)"""
    im = Image.open(path).convert('RGB')
    full = np.array(im)
    bg_model = fit_background(full)
    name_model, skus = parse_name(path)
    model = model or name_model
    if not model:
        raise RuntimeError('ファイル名からモデル（M01〜・F01〜）が分かりません。--model で指定してください')
    s, src, face = model_settings(model, cfg, im, det)
    if mode == 'close':
        bottom_kind, why = 'waist', '寄り（口元〜腰）'
    else:
        bottom_kind, why = (kind, '指定') if kind else decide_bottom_kind(skus, cfg)
    bottom = s[{'thigh': 'thigh_pct', 'ankle': 'ankle_pct', 'waist': 'waist_pct'}[bottom_kind]]
    line0 = s['line_pct']
    line = line0
    step = cfg.get('line_step_pct', LINE_STEP)
    chin = face['chin'] if face else line0 + 3.0     # これより下には下げない（あごが無くなる）
    attempts, verdict, reason = [], '不合格', ''
    final_arr = None
    while True:
        notes = []
        if face and face['nose_bottom'] + NOSE_MARGIN > line:        # ①元画像で測った鼻の下より線が上
            notes.append(f'元画像の鼻の下（{face["nose_bottom"]:.1f}％）より線が上')
        region, y0, y1 = crop_region(im, line, bottom)
        fitted, fit_note = fit_ratio(region, ctx=(full, y0, y1, bg_model))
        out = Image.fromarray(fitted).resize(CANVAS, Image.LANCZOS)
        left = face_remains(out, det)                                # ②切った後の画像に顔検出
        notes += left
        attempts.append({'line_pct': round(line, 2), 'problems': notes})
        if not notes:
            verdict, reason, final_arr = '合格', '', out
            break
        if line + step > chin + 0.05:                                # あごより下には下げない
            verdict, reason, final_arr = '不合格', '線をあごまで下げても残る：' + ' / '.join(notes), out
            break
        line += step
    rec = {'file': os.path.basename(path), 'model': model, 'skus': skus, 'mode': mode, 'bottom_kind': bottom_kind,
           'bottom_reason': why, 'settings_from': src, 'line_pct_config': line0, 'line_pct_final': round(line, 2),
           'bottom_pct': bottom, 'retries': len(attempts) - 1, 'verdict': verdict, 'reason': reason,
           'fit': fit_note, 'face_in_original': {k: round(v, 2) for k, v in face.items()} if face else None,
           'attempts': attempts}
    return final_arr, rec


# ---------------------------------------------------------------- 見比べ画像

def _font(size):
    for p in FONT_CANDIDATES:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def make_sheet(items, out_path, per_row=3, cell=(300, 375)):
    """items＝[(元画像のパス, 切った画像, 記録)]。左＝切る前（切る線を赤・下端を青で重ねる）／右＝切った後。"""
    cw, ch = cell
    pair_w, cap_h, gap = cw * 2 + 12, 74, 18
    rows = (len(items) + per_row - 1) // per_row
    W = per_row * (pair_w + gap) + gap
    Hh = rows * (ch + cap_h + gap) + gap + 40
    sheet = Image.new('RGB', (W, Hh), (255, 255, 255))
    d = ImageDraw.Draw(sheet)
    f, fs = _font(15), _font(13)
    d.text((gap, 10), '左＝切る前（赤い線＝顔の上を切る線／青い線＝下の切る線）　右＝切った後（4:5）', fill=(60, 60, 60), font=f)
    for i, (src, out, rec) in enumerate(items):
        x = gap + (i % per_row) * (pair_w + gap)
        y = 40 + (i // per_row) * (ch + cap_h + gap)
        before = Image.open(src).convert('RGB').resize((cw, int(cw * Image.open(src).height / Image.open(src).width)))
        before = before.resize((cw, ch)) if abs(before.height - ch) < 4 else before
        bd = ImageDraw.Draw(before)
        for pct, col in ((rec['line_pct_final'], (230, 30, 30)), (rec['bottom_pct'], (30, 90, 230))):
            yy = int(before.height * pct / 100.0)
            bd.line([(0, yy), (cw, yy)], fill=col, width=2)
        sheet.paste(before, (x, y))
        sheet.paste(out.resize((cw, ch), Image.LANCZOS), (x + cw + 12, y))
        ok = rec['verdict'] == '合格'
        d.rectangle([x, y + ch + 3, x + pair_w, y + ch + 3 + cap_h - 8], fill=(232, 245, 233) if ok else (253, 232, 232))
        kind = {'thigh': '太もも中ほど', 'ankle': '足首', 'waist': '腰（寄り）'}[rec['bottom_kind']]
        d.text((x + 4, y + ch + 6), f'{rec["file"]}　モデル{rec["model"]}', fill=(0, 0, 0), font=f)
        d.text((x + 4, y + ch + 25), f'線{rec["line_pct_final"]}％（設定{rec["line_pct_config"]}％・やり直し{rec["retries"]}回）→{kind}', fill=(40, 40, 40), font=fs)
        d.text((x + 4, y + ch + 42), ('合格' if ok else '不合格：' + rec['reason'][:34]), fill=(0, 110, 0) if ok else (190, 0, 0), font=f)
    sheet.save(out_path, quality=88)


# ---------------------------------------------------------------- コマンド

def cmd_list(args):
    files = find_images(args.targets, only_front=not args.all)
    print(f'{len(files)} 枚')
    for p in files:
        model, skus = parse_name(p)
        print(f'{os.path.relpath(p)}\tモデル {model}\t品番 {"+".join(skus)}')


def cmd_calibrate(args):
    det = Detectors()
    try:
        _calibrate(args, det)
    finally:
        det.close()


def _calibrate(args, det):
    files = find_images(args.targets, only_front=True)
    per = {}
    for p in files:
        model, _ = parse_name(p)
        im = Image.open(p).convert('RGB')
        face, body = measure_face(im, det), measure_body(im, det)
        if face and body and model:
            per.setdefault(model, []).append((face, body))
    out = {}
    for model, rows in sorted(per.items()):
        m = lambda grp, k: float(np.mean([r[grp][k] for r in rows]))
        face = {k: m(0, k) for k in ('eye_bottom', 'nose_bottom', 'lip', 'chin')}
        body = {k: m(1, k) for k in ('hip', 'knee', 'ankle', 'heel')}
        out[model] = {'line_pct': round(face['lip'] + LIP_TO_CHIN * (face['chin'] - face['lip']), 1),
                      'thigh_pct': round(body['hip'] + 0.5 * (body['knee'] - body['hip']), 1),
                      'ankle_pct': round(body['heel'] - 0.5, 1),
                      'waist_pct': round(body['hip'] + 1.0, 1),
                      '_測った枚数': len(rows),
                      '_顔（％）': {k: round(v, 1) for k, v in face.items()},
                      '_体（％）': {k: round(v, 1) for k, v in body.items()}}
    print(json.dumps(out, ensure_ascii=False, indent=1))


def cmd_crop(args):
    cfg = load_config(args.config)
    det = Detectors()
    try:
        _crop(args, cfg, det)
    finally:
        det.close()


def _crop(args, cfg, det):
    files = find_images(args.targets, only_front=not args.all)
    if not files:
        sys.exit('対象の画像がありません（全身の正面の着用画像だけが対象です。別の画像は --all）')
    os.makedirs(args.out, exist_ok=True)
    items, recs = [], []
    for p in files:
        out, rec = make_crop(p, cfg, det, mode=args.mode, kind=args.kind, model=args.model)
        suffix = '_close' if args.mode == 'close' else '_crop'
        dst = os.path.join(args.out, os.path.splitext(os.path.basename(p))[0] + suffix + '.jpg')
        out.save(dst, quality=92)
        rec['output'] = dst
        recs.append(rec); items.append((p, out, rec))
        mark = '○' if rec['verdict'] == '合格' else '×'
        print(f'{mark} {rec["file"]}  モデル{rec["model"]}  線{rec["line_pct_config"]}→{rec["line_pct_final"]}％  下={rec["bottom_kind"]}  {rec["verdict"]} {rec["reason"]}')
    with open(os.path.join(args.out, 'report.json'), 'w', encoding='utf-8') as f:
        json.dump({'made_at': datetime.datetime.now().isoformat(timespec='seconds'), 'results': recs}, f, ensure_ascii=False, indent=1)
    if args.sheet:
        make_sheet(items, args.sheet)
        print('見比べ画像：', args.sheet)
    ng = [r for r in recs if r['verdict'] != '合格']
    print(f'合格 {len(recs) - len(ng)} 枚／不合格 {len(ng)} 枚')


def main(argv=None):
    ap = argparse.ArgumentParser(description='AI 着用画像の顔の上を切り落とす（試し・0円）')
    sub = ap.add_subparsers(dest='cmd', required=True)
    a = sub.add_parser('list', help='着用画像の一覧'); a.add_argument('targets', nargs='+'); a.add_argument('--all', action='store_true')
    a.set_defaults(fn=cmd_list)
    a = sub.add_parser('calibrate', help='設定に入れる値の目安を測る'); a.add_argument('targets', nargs='+')
    a.set_defaults(fn=cmd_calibrate)
    a = sub.add_parser('crop', help='切る')
    a.add_argument('targets', nargs='+'); a.add_argument('--out', required=True)
    a.add_argument('--mode', choices=['main', 'close'], default='main', help='main＝あごの下〜太もも／足首　close＝寄り（〜腰）')
    a.add_argument('--kind', choices=['thigh', 'ankle'], help='下の切り位置を決め打ちする（ふだんは商品から自動）')
    a.add_argument('--model', help='ファイル名にモデルが無いとき')
    a.add_argument('--sheet', help='見比べ画像の出力先（.jpg）')
    a.add_argument('--config', default=CONFIG_PATH); a.add_argument('--all', action='store_true')
    a.set_defaults(fn=cmd_crop)
    args = ap.parse_args(argv)
    args.fn(args)


if __name__ == '__main__':
    main()
