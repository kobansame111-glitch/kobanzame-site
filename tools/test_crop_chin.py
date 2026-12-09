#!/usr/bin/env python3
"""tools/crop_chin.py の模擬テスト（2026-12-09・顔検出も AI も使わない・お金は0円）
使い方：python3 tools/test_crop_chin.py（NG が1つでもあれば終了コード1）
見ること：ファイル名の読み取り・下の切り位置の決め方・4:5 に整える（横を切る／左右に足す／上下に足す）・
         目・鼻が残ったとき線を下げて切り直す／あごまで下げても残れば不合格（顔検出は作り物に差し替える）"""
import importlib.util
import os
import sys
import tempfile

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('crop_chin', os.path.join(HERE, 'crop_chin.py'))
cc = importlib.util.module_from_spec(spec); spec.loader.exec_module(cc)

ok = ng = 0


def check(name, cond, detail=''):
    global ok, ng
    if cond:
        ok += 1; print('  OK ' + name)
    else:
        ng += 1; print(f'  NG {name} {detail}')


def scene(w=928, h=1152, body=(400, 530)):
    """背景（薄いグレージュ）に、真ん中に濃い色の体（横 body[0]〜body[1] の幅）を置いた画像。"""
    a = np.full((h, w, 3), (226, 222, 214), np.uint8)
    cx = w // 2
    a[:, cx - body[0] // 2: cx + body[0] // 2] = (40, 60, 120)
    return a


print('ファイル名・品番')
check('通常', cc.parse_name('K10562_M06_cheap.jpg') == ('M06', ['K10562']))
check('コーデ', cc.parse_name('F06_K11308+K11450.jpg') == ('F06', ['K11308', 'K11450']))
check('正面だけ対象', cc.is_front_wear('K1.jpg') is False and cc.is_front_wear('K10562_M02.jpg') and not cc.is_front_wear('K10562_M02_back.jpg')
      and not cc.is_front_wear('K10562_M02_bust.jpg') and not cc.is_front_wear('K10562_src.jpg') and cc.is_front_wear('F06_K11308+K11494.jpg'))

print('下の切り位置（太もも／足首）')
cfg = {'long_garment_cm': 90, 'ankle_category_words': ['パンツ', 'デニム'], 'sku_kind': {'K3': 'ankle'}}
info = {'K1': ('メンズ／パンツ／デニム', None), 'K2': ('レディース／ジャケット・アウター／ロングコート', 110.0),
        'K4': ('メンズ／ジャケット・アウター／ロングコート', 70.0), 'K3': ('アウター', 50.0), 'K5': ('トップス', None)}
f = lambda skus: cc.decide_bottom_kind(skus, cfg, info=lambda s: info[s])[0]
check('ズボン→足首', f(['K1']) == 'ankle')
check('着丈110cm→足首', f(['K2']) == 'ankle')
check('カテゴリがロングコートでも着丈70cm→太もも', f(['K4']) == 'thigh')
check('設定の上書き→足首', f(['K3']) == 'ankle')
check('着丈不明のトップス→太もも', f(['K5']) == 'thigh')
check('コーデは1つでも足首なら足首', f(['K4', 'K1']) == 'ankle')

print('4:5 に整える')
def ratio_ok(a):
    return abs(a.shape[1] / a.shape[0] - 0.8) < 0.005
a = scene(928, 800, (300, 400)); out, msg = cc.fit_ratio(a)       # 幅が余り、体が収まる → 横を切る
check('幅が余る・体が収まる→横を切る 4:5', ratio_ok(out) and out.shape[0] == 800 and '横を切った' in msg, (out.shape, msg))
cols = np.where((np.abs(out.astype(int) - (226, 222, 214)).max(axis=2) > 28).any(axis=0))[0]
check('体が真ん中に残る', abs((cols[0] + cols[-1]) / 2 - out.shape[1] / 2) < 3 and cols[-1] - cols[0] + 1 == 300)
a = scene(928, 400, (360, 450)); out, msg = cc.fit_ratio(a)       # 体が収まらない → 横を体幅に詰めて上下に足す
check('体が収まらない→詰めて上下に足す 4:5', ratio_ok(out) and out.shape[0] > 400 and '上下' in msg, (out.shape, msg))
check('足した所は背景の色に近い', np.abs(out[:10].astype(int) - (226, 222, 214)).max() < 6 and np.abs(out[-10:].astype(int) - (226, 222, 214)).max() < 6)
a = scene(500, 800, (200, 300)); out, msg = cc.fit_ratio(a)       # 幅が足りない → 左右に足す
check('幅が足りない→左右に足す 4:5', ratio_ok(out) and out.shape[0] == 800 and '左右' in msg, (out.shape, msg))
a = scene(640, 800, (200, 300)); out, msg = cc.fit_ratio(a)
check('もう 4:5 ならそのまま', out.shape == a.shape)
full = scene(928, 1152, (400, 500)); full[:130] = (226, 222, 214)   # 頭の上は背景だけ（本物の画像と同じ）
model = cc.fit_background(full)
bg = model(np.arange(-50, 10), 100)
check('背景の面が元の背景色に合う', np.abs(bg - (226, 222, 214)).max() < 3, bg.mean(axis=(0, 1)))

print('目・鼻が残ったら線を下げる／不合格')
tmp = tempfile.mkdtemp()
img = os.path.join(tmp, 'K1_M06.jpg'); Image.fromarray(scene()).save(img)
cc.measure_face = lambda im, det: {'eye_bottom': 13.0, 'nose_bottom': 15.0, 'lip': 16.0, 'chin': 19.0}
cc.measure_body = lambda im, det: None
cfg2 = {'line_step_pct': 0.4, 'long_garment_cm': 90, 'ankle_category_words': [], 'sku_kind': {},
        'models': {'M06': {'line_pct': 14.0, 'thigh_pct': 60.0, 'ankle_pct': 90.0, 'waist_pct': 52.0}}}
cc.face_remains = lambda crop, det: []
out, rec = cc.make_crop(img, cfg2, None)
check('鼻より上の線→鼻の下まで下がって合格', rec['verdict'] == '合格' and rec['line_pct_final'] >= 15.3 and rec['retries'] >= 1, rec['line_pct_final'])
check('出力は 1200×1500', out.size == (1200, 1500))
calls = []
def fake_remains(crop, det):
    calls.append(1); return ['作り物の顔'] if len(calls) < 3 else []
cc.face_remains = fake_remains
cfg2['models']['M06']['line_pct'] = 16.0
out, rec = cc.make_crop(img, cfg2, None)
check('顔が2回見つかる→2回下げて3回目で合格', rec['verdict'] == '合格' and rec['retries'] == 2 and abs(rec['line_pct_final'] - 16.8) < 1e-6, rec['attempts'])
cc.face_remains = lambda crop, det: ['作り物の顔']
out, rec = cc.make_crop(img, cfg2, None)
check('あごまで下げても残る→不合格', rec['verdict'] == '不合格' and rec['line_pct_final'] <= 19.05, (rec['verdict'], rec['line_pct_final']))

print(f'\n{ok} OK / {ng} NG')
sys.exit(1 if ng else 0)
