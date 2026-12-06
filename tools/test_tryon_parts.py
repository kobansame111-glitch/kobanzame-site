#!/usr/bin/env python3
"""tools/tryon_parts.py の模擬テスト（2026-12-06・実物の画像は使わない・AI は呼ばない・お金は0円）
使い方：python3 tools/test_tryon_parts.py（NG が1つでもあれば終了コード1）
見ること：位置合わせ（拡大縮小＋平行移動を見つけ直せるか）・服のマスク・裾の欠け埋め・
白Tや黒ズボンの残り・重ねる順番"""
import importlib.util
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('tryon_parts', os.path.join(HERE, 'tryon_parts.py'))
tp = importlib.util.module_from_spec(spec); spec.loader.exec_module(tp)

ok = ng = 0


def check(name, cond, detail=''):
    global ok, ng
    if cond:
        ok += 1; print('  OK ' + name)
    else:
        ng += 1; print(f'  NG {name} {detail}')


W, H = 240, 300
WALL = (236, 233, 224)        # 黄みの壁（実物と同じ向き）
SKIN = (222, 184, 160)
TEE = (242, 242, 245)         # 白T（少し青み）
BLACK = (22, 28, 30)
SHOE = (12, 12, 12)


def wall():
    a = np.zeros((H, W, 3), np.float32)
    shade = np.linspace(0, -14, W)[None, :, None]       # 左右で明るさが違う壁
    a[:] = np.array(WALL, np.float32) + shade
    return a


def person(top=None, bottom=None, coat=None, narrow_pants=False, notch=False, slim_coat=False):
    """模擬のモデル：頭・白T・黒ズボン・靴。top/bottom/coat で服を替える"""
    im = tp.to_img(wall())
    d = ImageDraw.Draw(im)
    cx = W // 2
    d.ellipse((cx - 14, 20, cx + 14, 54), fill=SKIN)                     # 頭
    d.rectangle((cx - 4, 52, cx + 4, 60), fill=SKIN)                     # 首
    d.rectangle((cx - 30, 60, cx + 30, 140), fill=TEE)                   # 白T
    if not slim_coat:                                                    # 細い上着の絵では白Tの袖は上着の中に隠れて見えない
        d.rectangle((cx - 42, 62, cx - 30, 90), fill=TEE)                # 袖（左）
        d.rectangle((cx + 30, 62, cx + 42, 90), fill=TEE)                # 袖（右）
    d.rectangle((cx - 40, 90, cx - 32, 150), fill=SKIN)                  # 腕
    d.rectangle((cx + 32, 90, cx + 40, 150), fill=SKIN)
    pw = 18 if narrow_pants else 26
    pants = bottom or BLACK
    d.rectangle((cx - pw, 140, cx - 2, 268), fill=pants)                 # ズボン（左脚）
    d.rectangle((cx + 2, 140, cx + pw, 268), fill=pants)
    d.rectangle((cx - 26, 268, cx - 2, 280), fill=SHOE)                  # 靴
    d.rectangle((cx + 2, 268, cx + 26, 280), fill=SHOE)
    if coat:
        cw = 36 if slim_coat else 44
        d.rectangle((cx - cw, 58, cx + cw, 190), fill=coat)              # 上着（白Tの袖を覆う）
        d.rectangle((cx - 3, 62, cx + 3, 120), fill=TEE)                 # 前の開きから白T
        if notch:
            d.rectangle((cx + 14, 176, cx + 30, 190), fill=BLACK)        # 裾の色が下の黒に近く欠けた所
    return im


def scale_shift(im, s, tx, ty):
    """着せた絵が AI にずらされた状態を作る：着せた座標 = s * 元の座標 + (tx, ty)"""
    return im.transform(im.size, Image.AFFINE, (1 / s, 0, -tx / s, 0, 1 / s, -ty / s),
                        resample=Image.BICUBIC, fillcolor=WALL)


base = person()
BROWN = (150, 100, 50)
DENIM = (90, 120, 160)

# ---- 道具 ----
print('道具')
m = np.zeros((20, 20), bool); m[5:15, 5:15] = True; m[9:11, 9:11] = False
check('穴埋め：中の穴が埋まる', tp.fill_holes(m)[10, 10] and not tp.fill_holes(m)[0, 0])
m2 = np.zeros((30, 30), bool); m2[2:20, 2:20] = True; m2[25, 25] = True
check('小さなゴミを消し、大きな塊は残す', tp.largest_components(m2, keep=1)[10, 10] and not tp.largest_components(m2, keep=1)[25, 25])
check('膨張と収縮', tp.dilate(m2, 1)[20, 10] and not tp.erode(m2, 1)[2, 10])
same = tp.warp(base, 1.0, 0.0, 0.0)
check('動かさない warp は元と同じ', float(np.abs(tp.to_arr(same) - tp.to_arr(base)).mean()) < 0.5)

# ---- 位置合わせ ----
print('位置合わせ')
try_same = person(coat=BROWN)
s, tx, ty, info = tp.align(base, try_same)
check('ずれていない絵は動かさない', abs(s - 1) < 0.005 and abs(tx) < 1.5 and abs(ty) < 1.5, (s, tx, ty))
lm = tp.landmarks(tp.to_arr(base))
check('頭のてっぺん・足の下を見つける', abs(lm['top'] - 20) <= 2 and abs(lm['bottom'] - 280) <= 2, lm)
S, TX, TY = 1.05, -4.0, -9.0
moved = scale_shift(person(coat=BROWN), S, TX, TY)
s, tx, ty, info = tp.align(base, moved)
# 見つけた変換は「着せた→元」なので、S・T の逆（1/S・-T/S）に近いはず
check('5%拡大＋移動を見つけ直す（拡大）', abs(s - 1 / S) < 0.012, (s, 1 / S))
check('5%拡大＋移動を見つけ直す（移動）', abs(tx - (-TX / S)) < 3 and abs(ty - (-TY / S)) < 3, (tx, ty, -TX / S, -TY / S))
check('位置合わせで頭と靴の差が小さくなる', info['diff_after'] < info['diff_identity'], info)
sh = tp.describe_shift(s, tx, ty, W, H)
check('ずれの説明（％）が出る', abs(sh['scale_pct'] - 5.0) < 1.5, sh)
big = moved.resize((W * 2, H * 2))
s2, tx2, ty2, _ = tp.align(base, big)
check('大きさが違う絵は元の大きさにそろえてから合わせる', abs(s2 - 1 / S) < 0.012, s2)

# ---- マスク・部品・重ね ----
print('マスクと重ね')
coat_try = person(coat=BROWN)
pants_try = person(bottom=DENIM)
p_coat, al_coat, i_coat = tp.build_part(base, coat_try, 'top')
p_pants, al_pants, i_pants = tp.build_part(base, pants_try, 'bottom')
ac = np.asarray(p_coat)[..., 3]; ap = np.asarray(p_pants)[..., 3]
check('上着の部品：胸は入る', ac[100, 100] > 200)
check('上着の部品：顔は入らない（元の絵の顔を使う）', ac[37, 120] < 10)
check('上着の部品：足元は入らない', ac[274, 110] < 10)
check('ズボンの部品：すねは入る', ap[220, 110] > 200)
check('ズボンの部品：胸・靴は入らない', ap[100, 100] < 10 and ap[276, 110] < 10)
c = tp.to_arr(tp.compose(base, [p_pants, p_coat]))
near = lambda px, col, tol=20: float(np.abs(px - np.array(col)).max()) < tol
check('重ね：胸は上着の色', near(c[100, 100], BROWN))
check('重ね：すねはデニムの色', near(c[220, 110], DENIM))
check('重ね：前の開きは白T（着せた絵のまま）', near(c[90, 120], TEE))
check('重ね：上着の裾の下（太もも）はデニム＝上着の部品が下のズボンを消さない', near(c[200, 110], DENIM))
check('重ね：顔と靴は元の絵', near(c[37, 120], SKIN) and near(c[276, 110], SHOE))
# 細い上着：元の白Tの袖（x=78〜84）が上着の外にはみ出して残らないか
slim = person(coat=BROWN, slim_coat=True)
psl, _, _ = tp.build_part(base, slim, 'top')
csl = tp.to_arr(tp.compose(base, [psl]))
check('前提：元の絵ではそこが白Tの袖', near(tp.to_arr(base)[75, 81], TEE, 8))
check('細い上着：上着の外に白Tの袖が残らない（壁になる）', not near(csl[75, 81], TEE, 8), csl[75, 81])

# 細いズボンに替えたとき、元の黒ズボンのふちが残らない
narrow = person(bottom=DENIM, narrow_pants=True)
pn, _, _ = tp.build_part(base, narrow, 'bottom')
cn = tp.to_arr(tp.compose(base, [pn]))
check('細いズボン：元の黒ズボンのふちが壁に替わる', not near(cn[220, 96], BLACK, 40), cn[220, 96])

# 裾の欠け埋め
notch_try = person(coat=BROWN, notch=True)
pk, _, _ = tp.build_part(base, notch_try, 'top')
ak = np.asarray(pk)[..., 3]
check('裾の欠け（短い）は埋まる', ak[183, 142] > 128, ak[183, 142])
hm = np.zeros((50, 60), bool); hm[0:40, :] = True; hm[30:40, 20:40] = False      # 裾の10画素の欠け
check('hem_fill：短い欠け（10画素）は埋める', tp.hem_fill(hm, np.ones_like(hm), win=41, max_gap=15)[35, 30])
op = np.zeros((50, 60), bool); op[0:40, :] = True; op[6:40, 20:40] = False         # 前の開き（34画素）
check('hem_fill：長い開き（前の開き）は埋めない', not tp.hem_fill(op, np.ones_like(op), win=41, max_gap=15)[30, 30])

print(f'\n結果：OK {ok}／NG {ng}')
sys.exit(1 if ng else 0)
