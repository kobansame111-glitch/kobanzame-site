import os
#!/usr/bin/env python3
"""tools/photo_v2.py の模擬テスト（2026-11-09・Gemini にはつながない。お金はかからない）
使い方：python3 tools/test_photo_v2.py（NG が1つでもあれば終了コード1）
見ること：新しい型と料金・Batch（まとめて頼む）の頼み方と受け取り方・見本の頼み・上限の計算・--check の数え方"""
import base64, csv, importlib.util, io, json, os, re, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('photo_v2', os.path.join(HERE, 'photo_v2.py'))
pv = importlib.util.module_from_spec(spec); spec.loader.exec_module(pv)

ok = ng = 0


def check(name, got, want):
    global ok, ng
    if got == want:
        ok += 1; print('  OK ' + name)
    else:
        ng += 1; print(f'  NG {name}：got {got!r} want {want!r}')


# ---- 型と料金 ----
check('新しい型＝Nano Banana 2 Lite', pv.IMAGE_MODEL, 'gemini-3.1-flash-lite-image')
check('古い型は見本・昔の台帳用に残す', pv.OLD_IMAGE_MODEL, 'gemini-2.5-flash-image')
old = round(pv.image_yen_estimate(pv.OLD_IMAGE_MODEL), 2)
new_std = round(pv.image_yen_estimate(pv.IMAGE_MODEL), 2)
new_batch = round(pv.image_yen_estimate(pv.IMAGE_MODEL, batch=True), 2)
check('直す前：古い型・その場で1枚＝約5.83円', old, 5.83)
check('新しい型・その場で1枚＝約5.20円（11/9 見本の実測と同じ）', new_std, 5.2)
check('直した後：新しい型・まとめて1枚＝約2.60円（半額）', new_batch, 2.6)
check('台帳の実測（2026-11-08 K10562：入力614・出力1290）を古い型で計算すると 5.83円', round(pv.Budget.yen(pv.OLD_IMAGE_MODEL, {'promptTokenCount': 614, 'candidatesTokenCount': 1290})[2], 2), 5.83)
u = {'promptTokenCount': 1000, 'candidatesTokenCount': 1120, 'thoughtsTokenCount': 400,
     'candidatesTokensDetails': [{'modality': 'IMAGE', 'tokenCount': 1120}]}
check('内訳あり：画像1,120は画像の料金・考えた400は文字の料金（新しい型・その場）',
      round(pv.Budget.yen(pv.IMAGE_MODEL, u)[2], 4), round((1000 * 0.25 + 1120 * 30 + 400 * 1.5) / 1e6 * 150, 4))
check('内訳なし：今まで通り全部を画像の料金（高い方）', round(pv.Budget.yen(pv.IMAGE_MODEL, {'candidatesTokenCount': 1120, 'thoughtsTokenCount': 400})[2], 4),
      round(1520 * 30 / 1e6 * 150, 4))
check('知らない型は高い方（古い型）で数える', pv.Budget.yen('unknown', {'candidatesTokenCount': 1290})[2], pv.Budget.yen(pv.OLD_IMAGE_MODEL, {'candidatesTokenCount': 1290})[2])

# ---- 純粋関数 ----
check('状態：JOB_STATE_SUCCEEDED', pv.batch_state({'metadata': {'state': 'JOB_STATE_SUCCEEDED'}, 'done': True}), 'SUCCEEDED')
check('状態：BATCH_STATE_RUNNING（置き場所が上）', pv.batch_state({'state': 'BATCH_STATE_RUNNING'}), 'RUNNING')
check('状態：done=false だけ → RUNNING', pv.batch_state({'done': False}), 'RUNNING')
check('状態：期限切れ', pv.batch_state({'metadata': {'state': 'JOB_STATE_EXPIRED'}}), 'EXPIRED')
r1 = [{'metadata': {'key': 'a'}}]
check('返事の一覧：response.inlinedResponses.inlinedResponses', pv.inlined_responses({'response': {'inlinedResponses': {'inlinedResponses': r1}}}), r1)
check('返事の一覧：response.inlinedResponses がそのまま一覧', pv.inlined_responses({'response': {'inlinedResponses': r1}}), r1)
check('返事の一覧：dest.inlinedResponses', pv.inlined_responses({'dest': {'inlinedResponses': r1}}), r1)
check('返事の一覧：無い → 空', pv.inlined_responses({'response': {}}), [])
body = pv.batch_body([('K1-x', {'contents': []})], '20261109-1000')
check('頼む本文の形（公式の REST の例と同じ）', body, {'batch': {'display_name': 'kobanzame-mannequin-20261109-1000', 'input_config': {
    'requests': {'requests': [{'request': {'contents': []}, 'metadata': {'key': 'K1-x'}}]}}}})
check('見本の品番：K＋5桁・重なりなし・3つまで・小文字も', pv.sample_skus('k11450\nK10562 K11450\nK11452\nK11449\nx'), ['K11450', 'K10562', 'K11452'])

# ---- 流れ（作業用のフォルダで・Gemini は偽物） ----
tmp = tempfile.mkdtemp()
pv.ROOT = tmp
pv.COST_DIR = os.path.join(tmp, 'data', 'ai_cost'); os.makedirs(pv.COST_DIR)
pv.COST_CSV = os.path.join(pv.COST_DIR, 'photo_v2.csv')
pv.STOP_FILE = os.path.join(pv.COST_DIR, 'STOP')
pv.SAMPLE_FILE = os.path.join(pv.COST_DIR, 'SAMPLE_REQUEST')
pv.SAMPLE_DIR = os.path.join(pv.COST_DIR, 'samples')
pv.MANNEQUIN_OFF_FILE = os.path.join(pv.COST_DIR, 'MANNEQUIN_OFF')   # 作業用フォルダに向ける（実リポジトリの OFF ファイルを見ない）。下のマネキンの流れのテストは「マネキンON」で動かす
pv.DATA = os.path.join(tmp, 'data', 'products.json')
for _k in ('PHOTO_V2_MANNEQUIN', 'PHOTO_V2_NO_MANNEQUIN'):   # 環境変数のスイッチが付いていてもテストは素の状態で
    os.environ.pop(_k, None)

from PIL import Image  # noqa: E402

png = io.BytesIO(); Image.new('RGB', (40, 60), (200, 10, 10)).save(png, 'PNG')
PNG64 = base64.b64encode(png.getvalue()).decode()
pv.load_image = lambda u: Image.new('RGB', (3000, 4000), (120, 120, 120))
pv.finish_mannequin = lambda raw, b: raw          # 切り抜きの道具（rembg）は使わない
calls = []
STATE = {'state': 'JOB_STATE_RUNNING', 'responses': []}


def fake_http(path, body=None, timeout=180):
    calls.append((path, body))
    if path.endswith(':batchGenerateContent'):
        return {'name': 'batches/abc123', 'metadata': {'state': 'JOB_STATE_PENDING'}}
    if path.endswith(':generateContent'):
        return {'candidates': [{'content': {'parts': [{'inlineData': {'mimeType': 'image/png', 'data': PNG64}}]}}],
                'usageMetadata': pv.TYPICAL_USAGE[path.split('/')[1].split(':')[0]]}
    if path == 'batches/abc123':
        return {'name': path, 'done': STATE['state'] != 'JOB_STATE_RUNNING', 'metadata': {'state': STATE['state']},
                'response': {'inlinedResponses': {'inlinedResponses': STATE['responses']}}}
    raise RuntimeError('知らない呼び出し ' + path)


pv.gemini_http = fake_http


def prod(sku, mq=None, genre='outer'):
    v = {'front_i': 0, 'back_i': -1}
    if mq:
        v['mannequin'] = mq
    return {'sku': sku, 'status': 'available', 'genre': genre, 'images': ['/a.jpg'], 'images_orig': ['/a.jpg'],
            'spec': [['サイズ', '着丈70cm・身幅55cm']], 'photo_v2': v}


ps = [prod('K90001'), prod('K90002', 'retry'), prod('K90003', 'ok')]
ps[1]['photo_v2']['mannequin_url'] = '/assets/products/k90002/v2_mannequin.jpg'
budget = pv.Budget(ps)
check('上限の計算：受け取り待ちが無ければ見込み0円', budget.reserved, 0.0)
pv.mark_queued(ps[0]['photo_v2'], ps[0], pv.body_for(ps[0]), pv.parse_measures(ps[0]))
pv.remake_mannequin(ps[1], budget)
check('作り直し（retry）もその場では作らず queued・前の画像は使わない', (ps[1]['photo_v2']['mannequin'], 'mannequin_url' in ps[1]['photo_v2'], ps[1]['photo_v2']['mannequin_retries']), ('queued', False, 1))
check('--check：受け取り待ち・頼む予定も数える', len(pv.waiting_products(ps)), 2)
n = pv.submit_batch(ps, budget)
check('まとめて1回だけ頼む（2件）', (n, [c[0] for c in calls]), (2, [f'models/{pv.IMAGE_MODEL}:batchGenerateContent']))
reqs = calls[0][1]['batch']['input_config']['requests']['requests']
check('頼む中身：写真＋指示・画像で返す・品番つきの鍵', ([len(r['request']['contents'][0]['parts']) for r in reqs], reqs[0]['request']['generationConfig'],
                                       [r['metadata']['key'].split('-')[0] for r in reqs]), ([2, 2], {'responseModalities': ['IMAGE', 'TEXT']}, ['K90001', 'K90002']))
w, h = Image.open(io.BytesIO(base64.b64decode(reqs[0]['request']['contents'][0]['parts'][0]['inline_data']['data']))).size
check('送る写真は長い辺2048画素まで（20MBの上限に余裕）', max(w, h), 2048)
check('頼んだ品は batch・名前と鍵を残す', [(p['photo_v2']['mannequin'], p['photo_v2'].get('mannequin_batch')) for p in ps[:2]], [('batch', 'batches/abc123')] * 2)
check('OK 済みの品は頼まない', ps[2]['photo_v2']['mannequin'], 'ok')
check('頼んだだけでは台帳に料金は書かない（受け取った時に書く）', os.path.exists(pv.COST_CSV) and len(list(csv.reader(open(pv.COST_CSV)))), 1)

calls.clear()
check('まだ終わっていない → 何も変えない', (pv.collect_batches(ps, budget), ps[0]['photo_v2']['mannequin']), (0, 'batch'))
STATE['state'] = 'JOB_STATE_SUCCEEDED'
key0 = ps[0]['photo_v2']['mannequin_key']
STATE['responses'] = [{'metadata': {'key': key0}, 'response': {
    'candidates': [{'content': {'parts': [{'inlineData': {'mimeType': 'image/png', 'data': PNG64}}]}}],
    'usageMetadata': pv.TYPICAL_USAGE[pv.IMAGE_MODEL]}},
    {'metadata': {'key': ps[1]['photo_v2']['mannequin_key']}, 'error': {'code': 400, 'message': 'blocked'}}]
budget2 = pv.Budget(ps)
check('上限の計算：受け取り待ち2件ぶんを見込みで数える', round(budget2.reserved, 2), round(2 * new_batch, 2))
got = pv.collect_batches(ps, budget2)
v0, v1 = ps[0]['photo_v2'], ps[1]['photo_v2']
check('受け取れた品 → 確認待ち（pending）・画像の置き場所', (got, v0['mannequin'], v0['mannequin_url'], 'mannequin_batch' in v0),
      (2, 'pending', '/assets/products/k90001/v2_mannequin.jpg', False))
check('画像のファイルができた', os.path.exists(os.path.join(tmp, 'assets', 'products', 'k90001', 'v2_mannequin.jpg')), True)
check('エラーの品 → error（マネキンなしのまま）', (v1['mannequin'], 'blocked' in v1.get('mannequin_error', '')), ('error', True))
rows = list(csv.DictReader(open(pv.COST_CSV, encoding='utf-8')))
check('台帳に1行：まとめて・新しい型・半額の円・1枚', [(r['品番'], r['処理'], r['モデル'], r['概算円'], r['作った画像']) for r in rows],
      [('K90001', 'マネキン画像（まとめて）', pv.IMAGE_MODEL, f'{new_batch:.2f}', '1')])

ps3 = [prod('K90004')]
pv.mark_queued(ps3[0]['photo_v2'], ps3[0], pv.body_for(ps3[0]), {})
pv.submit_batch(ps3, pv.Budget(ps3))
STATE['state'] = 'JOB_STATE_EXPIRED'
pv.collect_batches(ps3, pv.Budget(ps3))
check('期限切れ（48時間）→ error・料金なし', (ps3[0]['photo_v2']['mannequin'], len(list(csv.reader(open(pv.COST_CSV))))), ('error', 2))

orig_http = pv.gemini_http
pv.gemini_http = lambda *a, **k: (_ for _ in ()).throw(RuntimeError('Gemini HTTP 503'))
ps4 = [prod('K90005')]
pv.mark_queued(ps4[0]['photo_v2'], ps4[0], pv.body_for(ps4[0]), {})
check('頼むのに失敗 → 0件・error（サイトはマネキンなしのまま）', (pv.submit_batch(ps4, pv.Budget(ps4)), ps4[0]['photo_v2']['mannequin']), (0, 'error'))
pv.gemini_http = orig_http

# ---- 見本 ----
calls.clear()
open(pv.SAMPLE_FILE, 'w').write('K90001\n')
sp = [prod('K90001')]
before_json = json.dumps(sp, sort_keys=True)
pv.make_samples(sp, pv.Budget(sp))
d = os.path.join(pv.SAMPLE_DIR, sorted(os.listdir(pv.SAMPLE_DIR))[0])
check('見本：新旧2枚ずつ（4枚）と README', sorted(os.listdir(d)), ['K90001_new_1.jpg', 'K90001_new_2.jpg', 'K90001_old_1.jpg', 'K90001_old_2.jpg', 'README.txt'])
check('見本：その場で4回（古い型2・新しい型2）', [c[0] for c in calls], [f'models/{pv.OLD_IMAGE_MODEL}:generateContent'] * 2 + [f'models/{pv.IMAGE_MODEL}:generateContent'] * 2)
check('見本：商品データは変えない', json.dumps(sp, sort_keys=True), before_json)
check('見本：頼みのファイルは消す', os.path.exists(pv.SAMPLE_FILE), False)
import contextlib  # noqa: E402
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    pv.dump_b64(os.path.join(d, 'K90001_new_1.jpg'), width=100)
parts = [ln.split(' ', 3) for ln in buf.getvalue().splitlines() if ln.startswith('SAMPLE_B64 ')]
check('ログに書き出した画像を元に戻せる', base64.b64decode(''.join(p[3] for p in parts)), open(os.path.join(d, 'K90001_new_1.jpg'), 'rb').read())
srows = [r for r in csv.DictReader(open(pv.COST_CSV, encoding='utf-8')) if r['処理'].startswith('見本')]
check('見本の料金も台帳に4行（標準の料金）', [(r['モデル'], r['概算円']) for r in srows],
      [(pv.OLD_IMAGE_MODEL, f'{old:.2f}')] * 2 + [(pv.IMAGE_MODEL, f'{new_std:.2f}')] * 2)

# ---- 上限 ----
b5 = pv.Budget([])
b5.spent = pv.MONTH_CAP_YEN - 1
check('月の上限に近いと頼まない（can_spend が False）', b5.can_spend(new_batch), False)

# ---- マネキンOFF スイッチ（2026-11-12 龍さん：成功 約29%で止める・機能は残す）----
check('OFF：既定（ファイルも環境変数も無い）は作る（False）', pv.mannequin_off(), False)
open(pv.MANNEQUIN_OFF_FILE, 'w').write('off')
check('OFF：MANNEQUIN_OFF ファイルがあれば止める（True）', pv.mannequin_off(), True)
offr = prod('K90010', 'retry'); offr['photo_v2']['mannequin_url'] = '/x.jpg'
check('OFF：retry はマネキンの対象にしない', pv.is_mannequin_retry(offr), False)
pv.remake_mannequin(offr, pv.Budget([offr]))
check('OFF：作り直しは何もしない（retry のまま・回数も増えない）',
      (offr['photo_v2']['mannequin'], offr['photo_v2'].get('mannequin_retries', 0)), ('retry', 0))
offq = [prod('K90011', 'queued')]
check('OFF：submit_batch は Batch で頼まない（0件・queued のまま）',
      (pv.submit_batch(offq, pv.Budget(offq)), offq[0]['photo_v2']['mannequin']), (0, 'queued'))
offb = [prod('K90012', 'batch')]; offb[0]['photo_v2']['mannequin_batch'] = 'batches/zzz'
check('OFF：collect_batches も受け取らない（0件・batch のまま）',
      (pv.collect_batches(offb, pv.Budget(offb)), offb[0]['photo_v2']['mannequin']), (0, 'batch'))
check('OFF：衣類の背景を揃える処理（make_v2）は止めない＝関数はそのまま使える', callable(getattr(pv, 'make_v2', None)), True)
os.remove(pv.MANNEQUIN_OFF_FILE)
os.environ['PHOTO_V2_MANNEQUIN'] = '0'
check('OFF：環境変数 PHOTO_V2_MANNEQUIN=0 でも止める', pv.mannequin_off(), True)
os.environ.pop('PHOTO_V2_MANNEQUIN')
os.environ['PHOTO_V2_NO_MANNEQUIN'] = '1'
check('OFF：前からのスイッチ PHOTO_V2_NO_MANNEQUIN=1 でも止める', pv.mannequin_off(), True)
os.environ.pop('PHOTO_V2_NO_MANNEQUIN')
check('OFF：スイッチを戻す（ファイルを消す・環境変数を外す）と ON（作る）に戻る', pv.mannequin_off(), False)

# ---- 固定モデル（2026-11-27） ----
check('固定モデル：all で全員', pv.model_ids('all'), ['M01', 'M02', 'F01', 'F02', 'M03', 'M04', 'F03', 'F04', 'M05', 'M06', 'F05', 'F06'])
check('固定モデル：12/6 の4人は白T・黒ズボン、前の人は灰色のまま', ('white crew-neck' in pv.model_prompt('M05'), 'light-gray' in pv.model_prompt('M01'), sorted(pv.MODEL_BODY) == sorted(pv.MODEL_V2)), (True, True, True))
check('固定モデル：足した4人だけ', pv.model_ids('M03 M04\nF03 F04'), ['M03', 'M04', 'F03', 'F04'])
check('固定モデル：名前を拾う・重なりなし・小文字も', pv.model_ids('m01\nF02 M01\nX99'), ['M01', 'F02'])
check('固定モデル：何も無ければ0人', pv.model_ids('hello'), [])
mp = pv.model_prompt('F01')
check('固定モデルの頼み文：架空の人・ロゴなし・背景の色', all(w in mp for w in ('fictional person', 'No logos', 'off-white')), True)
check('固定モデル：上位の型・1枚の見込みは上限の内（40円）', pv.image_yen_estimate(pv.PRO_IMAGE_MODEL) < pv.MODEL_PER_IMAGE_YEN, True)
check('固定モデル：ふだんの1枚の上限15円は変えない', pv.STOP_PER_IMAGE_YEN, 15.0)

# ---- 着せる試し（2026-11-27） ----
check('着せる試し：品番とモデルの組・重なりなし・小文字も', pv.tryon_requests('k10153 m02\nK10153 M02\nK11459 F01 メモ\nx'), [('K10153', 'M02'), ('K11459', 'F01')])
check('着せる試し：上限で切る', len(pv.tryon_requests('\n'.join(f'K1{i:04d} M01' for i in range(20)))), pv.TRYON_MAX)
tp = {'spec': {'サイズ': '実寸 身幅57cm・着丈73cm・肩幅53cm・袖丈20cm'}}
check('着せる試し：寸法を拾う', (pv.spec_cm(tp, '身幅'), pv.spec_cm(tp, '着丈'), pv.spec_cm(tp, '股下')), (57.0, 73.0, None))
tq = pv.tryon_prompt(tp)
check('着せる試し：頼み文に寸法と「描き直さない」', all(w in tq for w in ('chest width (flat) 57 cm', 'Do not add, remove, redraw')), True)
# 2026-12-06 ラルフローレン型の3枚（全身の正面・後ろ姿・胸から上）
check('着せる試し：向き（書かなければ front・知らない語は無視）', pv.tryon_poses('K10562 M02 front back bust\nK11309 M01\nK11450 F02 bust side'),
      {'K10562': ['front', 'back', 'bust'], 'K11309': ['front'], 'K11450': ['bust']})
check('着せる試し：向きを書いても組は今までどおり', pv.tryon_requests('K10562 M02 front back bust'), [('K10562', 'M02')])
check('着せる試し：背面は v2_back だけ（無ければ作らない）', (pv.back_image({'images': ['/a/v2_front.jpg', '/a/v2_back.jpg']}), pv.back_image({'images': ['/a/01.jpg', '/a/02.jpg']})), ('/a/v2_back.jpg', None))
check('着せる試し：後ろ姿・胸から上の頼み文', ('behind' in pv.tryon_pose_text('back'), 'mid-chest' in pv.tryon_pose_text('bust'), pv.tryon_pose_text('front')), (True, True, ''))

# ---- 部品方式：12/6 の4人に1着だけ着せる（2026-12-06） ----
check('部品方式：12/6 の4人の絵がある', all(os.path.exists(os.path.join(pv.MODEL_DIR, pv.MODEL_PICK[m] + '.jpg')) for m in pv.MODEL_V2), True)
check('部品方式：服の種類', [pv.garment_kind({'category': c}) for c in ('メンズ／アウター／ジャケット', 'トップス／ニット', 'メンズ／トップス／シャツ',
      'レディース／アウター／デニムジャケット', 'メンズ／パンツ／デニム', 'レディース／パンツ／パンツ', 'レディース／スカート／スカート',
      'メンズ／靴／ブーツ', 'アクセサリー／ベルト', 'レディース／ワンピース／ロングワンピース')],
      ['top', 'top', 'top', 'top', 'bottom', 'bottom', None, None, None, None])
check('部品方式：分類に無ければ genre で（無ければ None）', [pv.garment_kind({'genre': g}) for g in ('outer', 'bottoms', 'acc', None)], ['top', 'bottom', None, None])
old_tq = pv.tryon_prompt(tp)
check('部品方式：前の8人の頼み文は1文字も変えない', [pv.tryon_prompt(tp, m) for m in ('M01', 'M02', 'M03', 'M04', 'F01', 'F02', 'F03', 'F04')], [old_tq] * 8)
check('部品方式：前の8人の頼み文（灰色のTを置き換える）', ('replacing the plain gray T-shirt' in old_tq, 'Keep the gray trousers and white sneakers' in old_tq), (True, True))
_top = {'category': 'メンズ／アウター／ジャケット', 'genre': 'outer', 'spec': [['サイズ', '実寸 身幅58cm・着丈58cm・肩幅58cm']]}
_tv = pv.tryon_prompt(_top, 'M06')
check('部品方式：トップスは白Tの上に重ね、アウターは前を開ける（12/7）・黒ズボンと黒い靴は残す',
      all(w in _tv for w in ('OVER the plain white T-shirt', 'OPEN at the front (unbuttoned or unzipped)', 'Keep the plain black trousers and plain black shoes', 'chest width (flat) 58 cm')), True)
check('部品方式：同じ姿勢・立ち位置・カメラ・画角・背景・輪郭を動かさない',
      all(w in _tv for w in ('SAME pose', 'SAME standing position', 'SAME camera position', 'SAME framing', 'SAME background', 'head, hands and feet', 'Change ONLY')), True)
check('部品方式：アウターでないトップスは「前を開ける」を書かない', 'OPEN at the front' in pv.tryon_prompt({'category': 'トップス／ニット', 'genre': 'tops'}, 'F05'), False)
check('12/7：アウターに「前を閉じる」はもう書かない', 'closed at the front' in _tv, False)
_bt = {'category': 'メンズ／パンツ／デニム', 'genre': 'bottoms', 'spec': [['サイズ', '実寸 ウエスト74cm・股上31.5cm・股下78.5cm・わたり幅32.5cm・裾幅19.5cm']]}
_bv = pv.tryon_prompt(_bt, 'M05')
check('部品方式：パンツは黒ズボンと入れ替え・白Tは外に出す・黒い靴は残す・寸法4つ',
      all(w in _bv for w in ('Replace the plain black trousers', 'untucked', 'plain black shoes exactly', 'waist 74 cm around', 'inseam 78.5 cm', 'thigh width (flat) 32.5 cm', 'hem width (flat) 19.5 cm')), True)
check('部品方式：パンツの頼み文に灰色・重ね着の文は無い', ('gray' in _bv, 'OVER the plain white' in _bv, 'chest width' in _bv), (False, False, False))
check('部品方式：後ろ姿・胸から上では「同じ姿勢・画角」を求めない', ('SAME pose' in pv.tryon_prompt(_top, 'M06', 'back'), 'SAME person' in pv.tryon_prompt(_top, 'M06', 'bust')), (False, True))
check('部品方式：ウエストは 60cm 未満なら平置き（×2）', (pv.waist_round_cm(36), pv.waist_round_cm(74), pv.waist_round_cm(None)), (72, 74, None))
check('部品方式：体に近いモデル（身幅×2と胸囲・肩幅）', (pv.nearest_model(_top, ['M05', 'M06']),
      pv.nearest_model({'spec': [['サイズ', '実寸 身幅45cm・着丈84.5cm・肩幅48cm']]}, ['M05', 'M06']), pv.nearest_model({'spec': []}, ['M05', 'M06'])), ('M06', 'M05', None))
check('部品方式：パンツが合うか（ウエスト −4〜+8・股下 −3〜+6）', [pv.pants_fit(_bt, m) for m in ('M05', 'M06', 'F05', 'F06')], [True, False, False, True])
check('部品方式：股下が無いパンツは選ばない（推測しない）', pv.pants_fit({'spec': [['サイズ', '平置き：ウエスト36／股上33／わたり25／総丈78cm']]}, 'M05'), False)
check('部品方式：正面の写真（v2_front → v2_ でない最初 → 1枚目）', (pv.front_image({'images': ['/a/v2_back.jpg', '/a/v2_front.jpg']}),
      pv.front_image({'images': ['/a/v2_back.jpg', '/a/v2_mannequin.jpg', '/a/01.jpg']}), pv.front_image({'images': ['/a/v2_back.jpg']}), pv.front_image({})), ('/a/v2_front.jpg', '/a/01.jpg', '/a/v2_back.jpg', None))
check('部品方式：新しい4人も頼みで読める', pv.tryon_requests('K10562 M06 front\nK10614 F06 front'), [('K10562', 'M06'), ('K10614', 'F06')])

# ---- 着せた写真の検品（2026-11-28） ----
allsame = {'items': {k: 'same' for k in pv.CHECK_ITEMS}, 'problem': ''}
check('検品：全部 same なら載せる', pv.tryon_verdict(allsame), (True, ''))
one = {'items': dict(allsame['items'], text_logo='different'), 'problem': 'ロゴの文字が違う'}
check('検品：1つ different なら載せない', pv.tryon_verdict(one)[0], False)
check('検品：unsure も載せない', pv.tryon_verdict({'items': dict(allsame['items'], sleeve_length='unsure')})[0], False)
check('検品：項目が抜けていたら載せない', pv.tryon_verdict({'items': {'color': 'same'}})[0], False)
check('検品：返事が配列でも読む', pv.tryon_verdict([allsame])[0], True)

# 検品 v2（1枚ずつ書き出して Python で比べる）
A = {'garment_type': 't_shirt', 'sleeve_length': 'short', 'collar_type': 'crew_neck', 'front_closure': 'none',
     'pattern_type': 'graphic_print', 'primary_color': 'black', 'graphic_presence': 'present', 'text_presence': 'present',
     'button_count': 0, 'button_count_status': 'not_applicable', 'pocket_count': 0, 'pocket_status': 'exact', 'sleeve_to_body_ratio': 0.3}
T = {'text_presence': 'present', 'text_transcription': 'HARLEY-DAVIDSON', 'letters_legible': 'yes', 'text_fully_visible': 'yes'}
check('v2：全部同じなら載せる', pv.compare_attrs(A, dict(A), T, dict(T)), (True, []))
check('v2：袖が短→長はダメ', pv.compare_attrs(A, dict(A, sleeve_length='long'), T, T)[0], False)
check('v2：文字が崩れたらダメ', pv.compare_attrs(A, A, T, dict(T, text_transcription='HARLEY-DAVIDSOM'))[0], False)
check('v2：文字の読みが同じでも崩れの印があればダメ', pv.compare_attrs(A, A, T, dict(T, letters_legible='no'))[0], False)
check('v2：文字が隠れていたらダメ', pv.compare_attrs(A, A, T, dict(T, text_fully_visible='no'))[0], False)
check('v2：文字の大小・記号の違いは同じ', pv.compare_attrs(A, A, T, dict(T, text_transcription='harley davidson'))[0], True)
N = {'text_presence': 'absent', 'text_transcription': '', 'letters_legible': 'not_applicable', 'text_fully_visible': 'not_applicable'}
A0 = dict(A, text_presence='absent', pattern_type='solid', graphic_presence='absent')
check('v2：両方とも文字が無いなら同じ', pv.compare_attrs(A0, dict(A0), N, dict(N))[0], True)
check('v2：文字が増えたらダメ', pv.compare_attrs(A0, dict(A0, text_presence='present'), N, T)[0], False)
check('v2：同じ写真の2回の読みが食い違えばダメ', pv.compare_attrs(A0, A0, N, dict(N, text_presence='present'))[0], False)
check('v2：分からない（unclear）はダメ', pv.compare_attrs(A, dict(A, collar_type='unclear'), T, T)[0], False)
check('v2：隠れている（hidden）はダメ', pv.compare_attrs(A, dict(A, sleeve_length='hidden'), T, T)[0], False)
check('v2：項目が抜けていたらダメ', pv.compare_attrs(A, {k: v for k, v in A.items() if k != 'pattern_type'}, T, T)[0], False)
check('v2：ポケットが増えたらダメ', pv.compare_attrs(A, dict(A, pocket_count=1), T, T)[0], False)
check('v2：ポケットが数えられないならダメ', pv.compare_attrs(A, dict(A, pocket_status='hidden'), T, T)[0], False)
S = dict(A0, garment_type='shirt', front_closure='buttons', button_count=6, button_count_status='exact', collar_type='shirt_collar')
check('v2：ボタンの数が同じなら通す', pv.compare_attrs(S, dict(S), N, N)[0], True)
check('v3：ボタンの数は比べない（平置きと着用でぶれる）', pv.compare_attrs(S, dict(S, button_count=5), N, N)[0], True)
check('v3：袖の割合が0.25以上違えばダメ（短い袖→長い袖）', pv.compare_attrs(A, dict(A, sleeve_to_body_ratio=0.9), T, T)[0], False)
check('v3：袖の割合の小さな差は通す', pv.compare_attrs(A, dict(A, sleeve_to_body_ratio=0.4), T, T)[0], True)
check('v3：袖の割合が無ければダメ', pv.compare_attrs(A, {k: v for k, v in A.items() if k != 'sleeve_to_body_ratio'}, T, T)[0], False)
check('v3：シャツと「その他」の上着は同じ組', pv.compare_attrs(dict(A, garment_type='shirt'), dict(A, garment_type='other'), T, T)[0], True)
check('v3：上着とズボンは違う', pv.compare_attrs(A, dict(A, garment_type='pants'), T, T)[0], False)
check('v3：柄の other は比べない', pv.compare_attrs(dict(A, pattern_type='other'), dict(A, pattern_type='solid'), T, T)[0], True)
check('v3：無地と縞は違う', pv.compare_attrs(dict(A, pattern_type='solid'), dict(A, pattern_type='stripe'), T, T)[0], False)
check('v3：多色が出たら色は比べない', pv.compare_attrs(dict(A, primary_color='purple'), dict(A, primary_color='multicolor'), T, T)[0], True)
check('v2：黒と紺は違う', pv.compare_attrs(A, dict(A, primary_color='navy'), T, T)[0], False)
check('v2：紺と青は同じ色とみなす（青どうし）', pv.compare_attrs(dict(A, primary_color='blue'), dict(A, primary_color='navy'), T, T)[0], True)
check('v2：黒と赤は違う', pv.compare_attrs(A, dict(A, primary_color='red'), T, T)[0], False)
check('v2：文字の正規化', pv.norm_text(' Harley-Davidson® 1903 '), 'HARLEYDAVIDSON1903')
check('v2：型の必須項目', sorted(pv.GARMENT_SCHEMA['required']), sorted(list(pv.GARMENT_ENUMS) + ['button_count', 'pocket_count']))
check('v2：返事が空でもダメで止まる', pv.compare_attrs({}, {}, {}, {})[0], False)

# 検品 v4（袖は点の位置から Python で測る・状態を分ける）
def P(**kw):
    base = {'neck_center': (500, 100), 'hem_center': (500, 900), 'left_shoulder': (300, 150), 'right_shoulder': (700, 150),
            'left_cuff': (150, 300), 'right_cuff': (850, 300)}
    base.update(kw)
    return {k: {'x': v[0], 'y': v[1], 'visible': True} for k, v in base.items()}
short = pv.sleeve_from_points(P(), 1000, 1000)
check('v4：袖の短い点は short', short[0], 'short')
long_ = pv.sleeve_from_points(P(left_cuff=(250, 750), right_cuff=(750, 750)), 1000, 1000)
check('v4.1：割合0.46（着用の半袖Tくらい）は short', pv.sleeve_from_points(P(left_cuff=(180, 500), right_cuff=(820, 500)), 1000, 1000)[:2], ('short', 0.46))
check('v4：袖の長い点は long', long_[0], 'long')
check('v4：見えない点があれば決めない', pv.sleeve_from_points(dict(P(), left_cuff={'x': 1, 'y': 1, 'visible': False}), 1000, 1000)[0], None)
check('v4：左右が違いすぎたら決めない', pv.sleeve_from_points(P(left_cuff=(250, 750)), 1000, 1000)[0], None)
check('v4：点が無ければ決めない', pv.sleeve_from_points({}, 1000, 1000)[0], None)
check('v4：画像の縦横を使って測る', pv.sleeve_from_points(P(), 500, 1000)[0], 'short')
B = dict(A, collar_type='turtleneck', pattern_type='knit_texture', primary_color='brown', text_presence='absent', graphic_presence='absent')
check('v4：全部同じ・袖も同じなら合格', pv.compare_v4(B, dict(B), N, N, short, short), ('合格', []))
check('v4：半袖→長袖は袖だけで不一致', pv.compare_v4(B, dict(B), N, N, short, long_)[0], '不一致')
check('v4：袖の理由が書かれる', '袖の長さが違う' in pv.compare_v4(B, dict(B), N, N, short, long_)[1][0], True)
check('v4：モックネックとタートルは同じ組', pv.compare_v4(B, dict(B, collar_type='mock_neck'), N, N, short, short)[0], '合格')
check('v4：丸首と襟付きは不一致', pv.compare_v4(B, dict(B, collar_type='shirt_collar'), N, N, short, short)[0], '不一致')
check('v4：袖が測れないなら判定不能', pv.compare_v4(B, dict(B), N, N, short, (None, None, 'x'))[0], '判定不能')
check('v4：中くらいどうしは判定不能', pv.compare_v4(B, dict(B), N, N, ('mid', 0.5, ''), ('mid', 0.5, ''))[0], '判定不能')
check('v4：ポケット hidden は判定不能（不一致ではない）', pv.compare_v4(B, dict(B, pocket_status='hidden'), N, N, short, short)[0], '判定不能')
check('v4：文字の書き換えは不一致', pv.compare_v4(A, dict(A), T, dict(T, text_transcription="CATCH'EM LOUISIANA"), short, short)[0], '不一致')
check('v4：着用の文字崩れは不一致', pv.compare_v4(A, dict(A), T, dict(T, letters_legible='no'), short, short)[0], '不一致')
check('v4：文字が増えたら不一致', pv.compare_v4(B, dict(B), N, T, short, short)[0], '不一致')
check('v4：文字が定まらないなら判定不能', pv.compare_v4(B, dict(B), N, dict(N, text_presence='unclear'), short, short)[0], '判定不能')
check('v4：違いと分からないが両方なら不一致', pv.compare_v4(B, dict(B, pocket_status='hidden'), N, N, short, long_)[0], '不一致')
check('v4：返事が空なら合格にしない', pv.compare_v4({}, {}, {}, {}, None, None)[0] != '合格', True)
# 文字の読みの食い違いの決め方
calls = []
def again(v):
    def f():
        calls.append(1); return {'text_presence': v}
    return f
check('v4：2回の読みが同じなら読み直さない', (pv.settle_text({'text_presence': 'absent'}, N, again('present'))[0]['text_presence'], len(calls)), ('absent', 0))
check('v4：読み直しが文字の読みと同じなら採る', pv.settle_text({'text_presence': 'present'}, N, again('absent'))[0]['text_presence'], 'absent')
check('v4：読み直しが特徴の方と同じならそれを採る', pv.settle_text({'text_presence': 'absent'}, T, again('absent'))[0]['text_presence'], 'absent')
check('v4：読み直しが分からないなら定まらない', pv.settle_text({'text_presence': 'absent'}, T, again('unclear'))[0]['text_presence'], 'unclear')
check('v4.2：ボタンとスナップは同じ組', pv.compare_v4(dict(B, front_closure='buttons'), dict(B, front_closure='snaps'), N, N, short, short)[0], '合格')
check('v4.2：ボタンとジッパーは違う', pv.compare_v4(dict(B, front_closure='buttons'), dict(B, front_closure='zipper'), N, N, short, short)[0], '不一致')
check('v4.2：ラペルとシャツ襟は同じ組', pv.compare_v4(dict(B, collar_type='lapel'), dict(B, collar_type='shirt_collar'), N, N, short, short)[0], '合格')
check('v4.2：生成りと黄色は同じとみなす', pv.compare_v4(dict(B, primary_color='off_white_cream'), dict(B, primary_color='yellow'), N, N, short, short)[0], '合格')
check('v4.2：灰色と青は違う', pv.compare_v4(dict(B, primary_color='gray'), dict(B, primary_color='blue'), N, N, short, short)[0], '不一致')
check('v4：状態は4つ', pv.V4_STATUS, ('合格', '不一致', '判定不能', 'システム障害'))
# 着用画像をサイトに載せる（合格だけ・載せてよい商品だけ）
prods = [{'sku': 'K10001', 'genre': 'tops', 'status': 'available', 'images': ['/assets/products/k10001/v2_front.jpg', '/assets/products/k10001/v2_back.jpg'], 'photo_v2': {'front': 'ok'}, 'published_date': '2026-11-01'},
         {'sku': 'K10002', 'status': 'sold', 'images': ['/a.jpg'], 'photo_v2': {'front': 'ok'}},
         {'sku': 'K10003', 'status': 'available', 'images': ['/a.jpg'], 'photo_v2': {'front': 'ok'}, 'ai_wear': {'url': '/x.jpg'}},
         {'sku': 'K10004', 'status': 'available', 'images': ['/a.jpg'], 'photo_v2': {'front': 'ok'}, 'published': False}]
det = {'K10001_M01.jpg': {'状態': '合格'}, 'K10002_M01.jpg': {'状態': '合格'}, 'K10003_M01.jpg': {'状態': '合格'},
       'K10004_M01.jpg': {'状態': '合格'}, 'K10005_M01.jpg': {'状態': '合格'}, 'K10001_src.jpg': {}}
check('載せる：合格で在庫ありの物だけ', pv.publish_plan(prods, det, '20261128'), [('K10001', 'M01', 'K10001_M01.jpg')])
check('載せる：不一致は載せない', pv.publish_plan(prods, {'K10001_M01.jpg': {'状態': '不一致'}}, 'x'), [])
check('載せる：判定不能・システム障害も載せない', pv.publish_plan(prods, {'K10001_M01.jpg': {'状態': '判定不能'}, 'K10001_F01.jpg': {'状態': 'システム障害'}}, 'x'), [])
check('載せる：状態が無い（古い検品）は載せない', pv.publish_plan(prods, {'K10001_M01.jpg': {}}, 'x'), [])
check('載せる：背景をそろえる前の商品には入れない', pv.publish_plan([{'sku': 'K10001', 'status': 'available', 'images': ['/a.jpg'], 'published_date': '2099-01-01'}], {'K10001_M01.jpg': {'状態': '合格'}}, 'x'), [])
from PIL import Image as _I
_c = pv.ai_wear_caption(_I.new('RGB', (928, 1152), 'white')) if os.path.exists(pv.FONT) else None
check('載せる：帯を足しても画像は切らない', (_c.size[0], _c.size[1] > 1152) if _c else (928, True), (928, True))
check('検品：選んだモデル12人（12/6 の4人を足した）', sorted(pv.MODEL_PICK), ['F01', 'F02', 'F03', 'F04', 'F05', 'F06', 'M01', 'M02', 'M03', 'M04', 'M05', 'M06'])

# ---- 写真の向きを直す（2026-11-29・v2：4つ並べて選ぶ） ----
check('向き：最初は止めてある（試験で確かめてから入れる）', pv.ORIENT_ON, False)
check('向き：並べ順は写真ごとにずれる', [pv.orient_order(n) for n in range(5)],
      [(0, 90, 180, 270), (90, 180, 270, 0), (180, 270, 0, 90), (270, 0, 90, 180), (0, 90, 180, 270)])
check('向き：並べた絵は2×2', pv.orient_panel(_I.new('RGB', (60, 40)), (0, 90, 180, 270)).size, (640, 680))
_answers = []
def _orient_http(path, body=None, timeout=180):
    return {'candidates': [{'content': {'parts': [{'text': json.dumps({'upright': _answers.pop(0)})}]}}],
            'usageMetadata': {'promptTokenCount': 300, 'candidatesTokenCount': 5}}
_save_http = pv.gemini_http
pv.gemini_http = _orient_http
_b = pv.Budget([])
check('向き：選んだ文字を度数に直す（並べ順どおり）', (_answers.extend(['C']), pv.pick_upright(_I.new('RGB', (6, 4)), (90, 180, 270, 0), 'K1', _b, 'x'))[1], 270)
check('向き：分からないなら None', (_answers.extend(['unclear']), pv.pick_upright(_I.new('RGB', (6, 4)), (0, 90, 180, 270), 'K1', _b, 'x'))[1], None)
_d = os.path.join(pv.ROOT, 'assets', 'products', 'k20001'); os.makedirs(os.path.join(_d, 'thumb'), exist_ok=True)
for _n in ('01', '02', '03'):
    _I.new('RGB', (60, 40), 'white').save(os.path.join(_d, _n + '.jpg'))   # 横長＝横向き
_I.new('RGB', (30, 20), 'white').save(os.path.join(_d, 'thumb.jpg'))
for _n in ('01', '02', 'thumb'):
    open(os.path.join(_d, 'thumb', _n + '.webp'), 'w').close()
_p = {'sku': 'K20001', 'genre': 'tops', 'images': [f'/assets/products/k20001/{n}.jpg' for n in ('01', '02', '03')] + ['https://x/y.jpg']}
_ims = [_I.open(os.path.join(_d, n + '.jpg')).convert('RGB') for n in ('01', '02', '03')] + [_I.new('RGB', (60, 40))]
check('向き：止めてある間は何もしない（AIも呼ばない）', pv.fix_orientation(_p, _ims, _b), {})
pv.ORIENT_ON = True
# 1枚目：並べ順(0,90,180,270)でB=90度 → 2回目の並べ順(180,270,0,90)でC=0度 → 保存
# 2枚目：並べ順(90,180,270,0)でD=0度 → 回さない（1回だけ）
# 3枚目：並べ順(180,270,0,90)でA=180度 → 2回目の並べ順(0,90,180,270)でB=90度（0でない）→ 回さない
_answers[:] = ['B', 'C', 'D', 'A', 'B']
_done = pv.fix_orientation(_p, _ims, _b)
check('向き：2回目で「回さない物」が選ばれた写真だけ保存', _done, {0: 90})
check('向き：答えを全部使い、ネットの写真は聞かない', _answers, [])
check('向き：回した写真は縦になって保存される', _I.open(os.path.join(_d, '01.jpg')).size, (40, 60))
check('向き：そのまま・確認で外れた写真は変えない', [_I.open(os.path.join(_d, n + '.jpg')).size for n in ('02', '03')], [(60, 40)] * 2)
check('向き：1枚目を回したら thumb.jpg も回す', _I.open(os.path.join(_d, 'thumb.jpg')).size, (20, 30))
check('向き：回した写真の小さい版（webp）は消す・ほかは残す', sorted(os.listdir(os.path.join(_d, 'thumb'))), ['02.webp'])
check('向き：渡された写真も入れ替わる', _ims[0].size, (40, 60))
check('向き：服以外（アクセ）は聞かない', pv.fix_orientation({'sku': 'K20001', 'genre': 'accessory', 'images': _p['images']}, _ims, _b), {})
def _bad_http(path, body=None, timeout=180):
    return {'candidates': [{'content': {'parts': [{'text': 'これはJSONではない'}]}}], 'usageMetadata': {}}
pv.gemini_http = _bad_http
check('向き：答えが読めなければ回さない', pv.fix_orientation({'sku': 'K20001', 'genre': 'tops', 'images': _p['images'][1:2]}, _ims[1:2], _b), {})
pv.gemini_http = _save_http
pv.ORIENT_ON = False
check('向き：台帳に「写真の向き」が残る', any('写真の向き' in l for l in open(pv.COST_CSV, encoding='utf-8')), True)

# ---- 安い型との比べ（2026-12-06・cheap） ----
# 12/6 の頼みの写し（data/ai_cost/TRYON_REQUEST は使うと消えるので、テストは中身をここに持つ・12/7）
_req = 'K11309 M05 front cheap\nK10614 M05 front cheap\nK11494 F06 front cheap\nK11450 F06 front cheap\nK10562 M06 front cheap\n'
check('cheap：今日の頼み5行が全部 cheap', sorted(pv.tryon_cheap(_req)),
      sorted([('K11309', 'M05'), ('K10614', 'M05'), ('K11494', 'F06'), ('K11450', 'F06'), ('K10562', 'M06')]))
check('cheap：書かなければ安い型にしない・小文字も・品番とモデルの組で見る',
      pv.tryon_cheap('K10562 M06 front\nk11309 m05 front CHEAP\nK11450 F06 cheapest'), {('K11309', 'M05')})
check('cheap：cheap は向きとしては読まない（front のまま）', pv.tryon_poses('K11309 M05 front cheap\nK10614 M05 cheap'),
      {'K11309': ['front'], 'K10614': ['front']})
check('cheap：組の読み方は今までどおり', pv.tryon_requests('K11309 M05 front cheap'), [('K11309', 'M05')])
check('cheap：安い型＝マネキン・背景そろえと同じ型', pv.TRYON_CHEAP_MODEL, pv.IMAGE_MODEL)
check('cheap：設定は 4:5・画像と文字・大きさの指定なし（1K だけの型）',
      (pv.TRYON_CHEAP_GEN['imageConfig'], pv.TRYON_CHEAP_GEN['responseModalities'], 'imageSize' in pv.TRYON_CHEAP_GEN['imageConfig']),
      ({'aspectRatio': '4:5'}, ['IMAGE', 'TEXT'], False))
check('cheap：ファイル名', (pv.tryon_out_name('K11309', 'M05', 'front', True), pv.tryon_out_name('K11309', 'M05', 'front'),
                         pv.tryon_out_name('K11309', 'M05', 'back')), ('K11309_M05_cheap.jpg', 'K11309_M05.jpg', 'K11309_M05_back.jpg'))
_rx = r'(K\d{5})_([MF]0[1-8])\.jpg$'
check('cheap：掲載の正規表現は _cheap を拾わない', (bool(re.match(_rx, 'K11309_M05_cheap.jpg')), bool(re.match(_rx, 'K11309_M05.jpg'))), (False, True))
check('cheap：掲載の計画に _cheap は入らない',
      pv.publish_plan([{'sku': 'K11309', 'status': 'available', 'images': ['/assets/products/k11309/01.jpg']}],
                      {'K11309_M05_cheap.jpg': {'状態': '合格'}}, '20261206'), [])
check('12/7：掲載（publish_plan）の正規表現は正面だけのまま', "re.match(r'(K\\d{5})_([MF]0[1-8])\\.jpg$', name)" in open(os.path.join(HERE, 'photo_v2.py'), encoding='utf-8').read(), True)

# 模擬：make_tryon を Gemini なしで通す（5枚が _cheap.jpg・README は追記・台帳に cheap）
_t = tempfile.mkdtemp()
pv.TRYON_DIR = os.path.join(_t, 'tryon'); pv.TRYON_FILE = os.path.join(_t, 'TRYON_REQUEST')
pv.MODEL_DIR = os.path.join(_t, 'models'); pv.STOP_FILE = os.path.join(_t, 'STOP')
pv.ROOT = _t
os.makedirs(pv.COST_DIR, exist_ok=True)
pv.load_image = lambda u: Image.new('RGB', (900, 1200), (120, 120, 120))
pv.dump_b64 = lambda path, width=8000: None
_tc = []


def _tryon_http(path, body=None, timeout=180):
    _tc.append((path, body))
    m = path.split('/')[1].split(':')[0]
    return {'candidates': [{'content': {'parts': [{'inlineData': {'mimeType': 'image/png', 'data': PNG64}}]}}],
            'usageMetadata': {'promptTokenCount': 2700, 'candidatesTokenCount': 1590,
                              'candidatesTokensDetails': [{'modality': 'IMAGE', 'tokenCount': 1120}]} if m == pv.IMAGE_MODEL else
                             {'promptTokenCount': 850, 'candidatesTokenCount': 1550}}


pv.gemini_http = _tryon_http
_od = os.path.join(pv.TRYON_DIR, pv.now_jst().strftime('%Y%m%d')); os.makedirs(_od)
open(os.path.join(_od, 'README.txt'), 'w', encoding='utf-8').write('着せる試し（前の回）\nK10562_M06.jpg：21.22円\n')
Image.new('RGB', (10, 10)).save(os.path.join(_od, 'K11309_M05.jpg'))
_before = open(os.path.join(_od, 'K11309_M05.jpg'), 'rb').read()
_tp = [{'sku': s, 'status': 'available', 'genre': g, 'category': c, 'images': ['/assets/products/x/01.jpg'], 'spec': [['サイズ', '着丈70cm・身幅55cm・わたり幅30cm']]}
       for s, g, c in (('K11309', 'tops', 'トップス／シャツ'), ('K10614', 'outer', 'アウター／ジャケット'), ('K11494', 'tops', 'トップス／ニット'),
                       ('K11450', 'tops', 'トップス／スウェット'), ('K10562', 'bottoms', 'パンツ／デニム'))]
open(pv.TRYON_FILE, 'w', encoding='utf-8').write(_req)
_b2 = pv.Budget(); _sp0 = _b2.spent
_n0 = len(list(csv.DictReader(open(pv.COST_CSV, encoding='utf-8'))))
pv.make_tryon(_tp, _b2)
_made = sorted(n for n in os.listdir(_od) if n.endswith('_cheap.jpg'))
check('模擬：5枚が _cheap.jpg の名前でできる', _made,
      sorted(f'{s}_{m}_cheap.jpg' for s, m in (('K11309', 'M05'), ('K10614', 'M05'), ('K11494', 'F06'), ('K11450', 'F06'), ('K10562', 'M06'))))
check('模擬：上の型の絵（K11309_M05.jpg）は上書きしない', open(os.path.join(_od, 'K11309_M05.jpg'), 'rb').read() == _before, True)
check('模擬：画像は安い型だけを5回・4:5 で呼ぶ（検品の文字の型は別に数える・12/7）', [(p.split('/')[1].split(':')[0], b['generationConfig']) for p, b in _tc if 'image' in p],
      [(pv.IMAGE_MODEL, pv.TRYON_CHEAP_GEN)] * 5)
check('模擬：1回に画像2枚（モデル＋商品）と頼み文', [[('inline_data' in x, 'text' in x) for x in b['contents'][0]['parts']] for p, b in _tc if 'image' in p][0],
      [(True, False), (True, False), (False, True)])
_rd = open(os.path.join(_od, 'README.txt'), encoding='utf-8').read()
check('模擬：README は追記（前の回の行が残る）', '前の回' in _rd and 'K10562_M06.jpg：21.22円' in _rd, True)
check('模擬：README に回の見出し行と5枚', (_rd.count('===== 着せる試し'), sum(1 for l in _rd.splitlines() if '_cheap.jpg：' in l)), (1, 5))
_rows = [r for r in csv.DictReader(open(pv.COST_CSV, encoding='utf-8')) if '着せる試し' in r['処理']]
check('模擬：台帳の処理に cheap・型は安い型', [('cheap' in r['処理'], r['モデル']) for r in _rows], [(True, pv.IMAGE_MODEL)] * 5)
_one = [float(r['概算円']) for r in _rows]
_all = [float(r['概算円'] or 0) for r in list(csv.DictReader(open(pv.COST_CSV, encoding='utf-8')))[_n0:]]
check('模擬：1枚 約5.3円（15円・40円の上限の内側）・使ったお金は台帳の行（着せる＋検品＋結果）の合計と同じ',
      (all(5.0 < y < 6.0 for y in _one), abs((_b2.spent - _sp0) - sum(_all)) < 0.05), (True, True))
check('模擬：頼みのファイルは消える', os.path.exists(pv.TRYON_FILE), False)
open(pv.TRYON_FILE, 'w', encoding='utf-8').write('K11309 M05 front back cheap\n')
_tc.clear(); pv.make_tryon(_tp, _b2)
_rd2 = open(os.path.join(_od, 'README.txt'), encoding='utf-8').read()
check('模擬：同じ日の2回目も追記（見出し2つ・前の5枚が残る）', (_rd2.count('===== 着せる試し'), sum(1 for l in _rd2.splitlines() if '_cheap.jpg：' in l)), (2, 6))
check('模擬：cheap は back を作らない', (len([1 for p, b in _tc if 'image' in p]), any(n.endswith('_back.jpg') and 'K11309_M05' in n for n in os.listdir(_od))), (1, False))

# ---- 2026-12-07：検品に太さ・丈・安い型→落ちたら上の型 ----
check('12/7：検品の項目に太さ・丈を足した（前の8つはそのまま）', pv.CHECK_ITEMS,
      ('text_logo', 'print_pattern', 'color', 'sleeve_length', 'neckline_collar', 'buttons_pockets', 'garment_type', 'no_added_details', 'silhouette_width', 'length'))
_pants = {'category': 'メンズ／パンツ／デニム', 'genre': 'bottoms', 'spec': [['サイズ', '実寸 ウエスト74cm・股上31.5cm・股下78.5cm・わたり幅32.5cm・裾幅19.5cm']]}
_k11308 = {'category': 'メンズ／パンツ／パンツ', 'genre': 'bottoms', 'spec': [['サイズ', '実寸 ウエスト64cm・股上35cm・股下82cm']]}
check('12/7：検品に渡す実寸（ズボン：わたり幅・裾幅・股下）', pv.fit_measures(_pants),
      'Real measurements of this garment: thigh width (flat) 32.5 cm, hem width (flat) 19.5 cm, inseam 78.5 cm. Use them to judge silhouette_width and length. ')
check('12/7：検品に渡す実寸（トップス：身幅・着丈）・無ければ空', (pv.fit_measures(_top), pv.fit_measures({}), pv.fit_measures(None)),
      ('Real measurements of this garment: chest width (flat) 58 cm, body length 58 cm. Use them to judge silhouette_width and length. ', '', ''))
_cp = pv.tryon_check_prompt(pv.fit_measures(_pants))
check('12/7：検品の頼み文に10項目・太さ・丈・実寸・ボタンの数と並び',
      (all(f'"{k}"' in _cp for k in pv.CHECK_ITEMS), 'slimmer or wider' in _cp, 'hem position' in _cp, 'thigh width (flat) 32.5 cm' in _cp,
       'EXACT number' in _cp and 'arrangement' in _cp), (True, True, True, True, True))
check('12/7：胸から上は丈・袖を見ない／後ろ姿は全部', (pv.check_items_for('bust'), pv.check_items_for('back')),
      (tuple(k for k in pv.CHECK_ITEMS if k not in ('length', 'sleeve_length')), pv.CHECK_ITEMS))
_all_same = {'items': {k: 'same' for k in pv.CHECK_ITEMS}}
check('12/7：見比べの判定（全部 same→合格・different→不一致・unsure→判定不能・抜け→判定不能）',
      [pv.fit_status(_all_same)[0], pv.fit_status({'items': dict(_all_same['items'], silhouette_width='different')})[0],
       pv.fit_status({'items': dict(_all_same['items'], length='unsure')})[0], pv.fit_status({'items': {'color': 'same'}})[0]],
      ['合格', '不一致', '判定不能', '判定不能'])
check('12/7：太さが違えば載せない（tryon_verdict も）', pv.tryon_verdict({'items': dict(_all_same['items'], silhouette_width='different')})[0], False)
check('12/7：2つの検品を合わせる', [pv.combine_status('合格', '合格'), pv.combine_status('合格', '判定不能'), pv.combine_status('判定不能', '不一致'),
                                 pv.combine_status('合格', 'システム障害'), pv.combine_status()], ['合格', '判定不能', '不一致', 'システム障害', 'システム障害'])
check('12/7：行の作り方（既定 auto・pro・cheap・両方なら pro）',
      pv.tryon_modes('K10001 M05 front\nK10002 M06 pro\nK10003 F05 front cheap\nK10004 F06 cheap pro\nK10005 M01 cheapest'),
      {('K10001', 'M05'): 'auto', ('K10002', 'M06'): 'pro', ('K10003', 'F05'): 'cheap', ('K10004', 'F06'): 'pro', ('K10005', 'M01'): 'auto'})
check('12/7：pro は向きとしては読まない', pv.tryon_poses('K10002 M06 front back pro'), {'K10002': ['front', 'back']})
check('12/7：試しのファイル名', (pv.tryon_try_name('K10001', 'M05', 'cheap'), pv.tryon_try_name('K10001', 'M05', 'pro')), ('K10001_M05_cheap.jpg', 'K10001_M05_pro.jpg'))
check('12/7：ズボンは わたり幅か裾幅 が要る（K11308 は無い）', (pv.bottom_width_ok(_pants), pv.bottom_width_ok(_k11308),
      pv.bottom_width_ok({'spec': [['サイズ', '平置き：ウエスト36／わたり25／総丈78cm']]}), pv.bottom_width_ok({'spec': [['サイズ', '裾幅20cm']]})), (True, False, True, True))
_bv2 = pv.tryon_prompt(_pants, 'M05')
check('12/7：ズボンの頼み文に「細く・太くしない」', 'Do not make the legs slimmer or wider than in image 2; keep the exact silhouette (leg width, taper and length) of image 2' in _bv2, True)
check('12/7：トップスの頼み文には足の文を入れない', 'legs slimmer' in _tv, False)
check('12/7：検品の対象（正面・安い型・上の型・後ろ姿・胸から上）と元の写真', [pv.check_target(n) for n in
      ('K10001_M05.jpg', 'K10001_M05_cheap.jpg', 'K10001_M05_pro.jpg', 'K10001_M05_back.jpg', 'K10001_M05_bust.jpg', 'K10001_src.jpg', 'K10001_src_back.jpg', 'F06_K1+K2.jpg')],
      [('K10001', 'M05', 'front', 'K10001_src.jpg'), ('K10001', 'M05', 'front', 'K10001_src.jpg'), ('K10001', 'M05', 'front', 'K10001_src.jpg'),
       ('K10001', 'M05', 'back', 'K10001_src_back.jpg'), ('K10001', 'M05', 'bust', 'K10001_src.jpg'), None, None, None])
check('12/7：掲載の計画は正面の合格だけ（_cheap・_pro・_back・_bust の合格は載せない）',
      pv.publish_plan([{'sku': 'K10009', 'status': 'available', 'images': ['/assets/products/k10009/01.jpg']}],
                      {'K10009_M05_cheap.jpg': {'状態': '合格'}, 'K10009_M05_pro.jpg': {'状態': '合格'}, 'K10009_M05_back.jpg': {'状態': '合格'},
                       'K10009_F05_bust.jpg': {'状態': '合格'}}, 'x'), [])

# 見比べの検品の AI 代が台帳に残るか（Gemini の代わりに JSON を返す）
_fit_calls = []


def _fit_http(path, body=None, timeout=180):
    _fit_calls.append((path, body))
    return {'candidates': [{'content': {'parts': [{'text': json.dumps({'items': dict({k: 'same' for k in pv.CHECK_ITEMS}, silhouette_width='different'), 'problem': '細い'})}]}}],
            'usageMetadata': {'promptTokenCount': 600, 'candidatesTokenCount': 60, 'thoughtsTokenCount': 300}}


pv.gemini_http = _fit_http
_n1 = len(list(csv.DictReader(open(pv.COST_CSV, encoding='utf-8'))))
_fst = pv.tryon_fit_check(Image.new('RGB', (40, 50)), Image.new('RGB', (40, 50)), 'K10007', pv.Budget(), _pants)
_fr = list(csv.DictReader(open(pv.COST_CSV, encoding='utf-8')))[_n1:]
check('12/7：見比べの検品 → 太さが違えば不一致', _fst[0], '不一致')
check('12/7：見比べの検品の AI 代が台帳に1行（文字の型・0円より多い）', [(r['処理'], r['モデル'], float(r['概算円']) > 0) for r in _fr],
      [('着せた写真の検品（太さ・丈ほか）', pv.TEXT_MODEL, True)])
check('12/7：見比べの検品の頼み文に実寸が入る', 'thigh width (flat) 32.5 cm' in _fit_calls[0][1]['contents'][0]['parts'][2]['text'], True)

# 模擬：安い型→検品→落ちたら上の型（検品は台本どおりの答えを返す・Gemini の画像は _tryon_http）
pv.gemini_http = _tryon_http
_script, _seen = [], []
_real_check_one = pv.tryon_check_one


def _fake_check(src, out, sku, budget, p=None, pose='front'):
    _seen.append((sku, pose))
    budget.record(sku, '検品v2 模擬', pv.TEXT_MODEL, {'usageMetadata': {'promptTokenCount': 1000, 'candidatesTokenCount': 100}})
    return _script.pop(0), '模擬の理由', {'模擬': 1}


pv.tryon_check_one = _fake_check
_fp = [{'sku': s, 'status': 'available', 'genre': 'outer', 'category': 'メンズ／アウター／ジャケット', 'images': ['/assets/products/x/01.jpg'],
        'spec': [['サイズ', '実寸 身幅58cm・着丈58cm・肩幅58cm']]} for s in ('K20101', 'K20102', 'K20103', 'K20104', 'K20105')]
_fp.append(dict(_k11308, sku='K20106', status='available', images=['/assets/products/x/01.jpg']))


def _run(req, script, budget=None):
    _tc.clear(); _seen.clear(); _script[:] = script
    open(pv.TRYON_FILE, 'w', encoding='utf-8').write(req)
    pv.make_tryon(_fp, budget or pv.Budget())
    return [p.split('/')[1].split(':')[0] for p, b in _tc if 'image' in p]


_rp = os.path.join(_od, 'README.txt')
check('模擬12/7：安い型で合格→上の型は呼ばない', _run('K20101 M05 front\n', ['合格']), [pv.IMAGE_MODEL])
check('模擬12/7：合格の絵は <品番>_<モデル>.jpg（_cheap は残らない）',
      (os.path.exists(os.path.join(_od, 'K20101_M05.jpg')), os.path.exists(os.path.join(_od, 'K20101_M05_cheap.jpg'))), (True, False))
_det = json.load(open(os.path.join(_od, 'CHECK_detail.json'), encoding='utf-8'))
check('模擬12/7：CHECK_detail に合格と型（安い型）', (_det['K20101_M05.jpg']['状態'], _det['K20101_M05.jpg']['型']), ('合格', pv.IMAGE_MODEL))
check('模擬12/7：掲載の計画にそのまま乗る', pv.publish_plan([dict(_fp[0], images=['/assets/products/k20101/01.jpg', '/assets/products/k20101/02.jpg'])], _det, 'x', {'K20101': {'/assets/products/k20101/01.jpg': {'kind': 'front_full'}, '/assets/products/k20101/02.jpg': {'kind': 'back_full'}}}), [('K20101', 'M05', 'K20101_M05.jpg')])
_res = [r for r in csv.DictReader(open(pv.COST_CSV, encoding='utf-8')) if r['品番'] == 'K20101' and '着用画像の結果' in r['処理']]
check('模擬12/7：台帳に結果の行（型・合格・0円）', [(r['処理'], r['モデル'], r['概算円'], r['作った画像']) for r in _res],
      [('着用画像の結果 M05 front cheap：合格', pv.IMAGE_MODEL, '0.00', '1')])
check('模擬12/7：README に型と結果', 'K20101_M05.jpg：合格（gemini-3.1-flash-lite-image で作った・cheap 合格）' in open(_rp, encoding='utf-8').read(), True)

check('模擬12/7：安い型が不合格→上の型を1回→合格', _run('K20102 M06\n', ['不一致', '合格']), [pv.IMAGE_MODEL, pv.PRO_IMAGE_MODEL])
_det = json.load(open(os.path.join(_od, 'CHECK_detail.json'), encoding='utf-8'))
check('模擬12/7：合格は上の型の絵・安い型の絵は不合格の記録で残る',
      (os.path.exists(os.path.join(_od, 'K20102_M06.jpg')), _det['K20102_M06.jpg']['型'], _det['K20102_M06_cheap.jpg']['状態'],
       os.path.exists(os.path.join(_od, 'K20102_M06_pro.jpg'))), (True, pv.PRO_IMAGE_MODEL, '不一致', False))
check('模擬12/7：README に「cheap 不一致→pro 合格」', 'cheap 不一致→pro 合格' in open(_rp, encoding='utf-8').read(), True)

check('模擬12/7：検品できない（判定不能）も上の型で作り直す・両方不合格なら作らない', _run('K20103 F05\n', ['判定不能', '不一致']),
      [pv.IMAGE_MODEL, pv.PRO_IMAGE_MODEL])
check('模擬12/7：両方不合格→ <品番>_<モデル>.jpg は無い・README に理由', (os.path.exists(os.path.join(_od, 'K20103_F05.jpg')),
      'K20103_F05.jpg：作らず（安い型も上の型も合格せず：cheap 判定不能→pro 不一致）' in open(_rp, encoding='utf-8').read()), (False, True))
check('模擬12/7：検品は2回だけ（作り直しは1回だけ）', len(_seen), 2)

check('模擬12/7：pro の行は最初から上の型・落ちても作り直さない', _run('K20104 M05 pro\n', ['不一致']), [pv.PRO_IMAGE_MODEL])
check('模擬12/7：cheap の行は安い型だけ・落ちても作り直さない', _run('K20105 M05 cheap\n', ['不一致']), [pv.IMAGE_MODEL])
check('模擬12/7：ズボンにわたり幅・裾幅が無ければ作らない（AI を呼ばない）', (_run('K20106 F06\n', []), _seen,
      'K20106 F06：作らず（ズボンの実寸に わたり幅・裾幅 のどちらも無い' in open(_rp, encoding='utf-8').read()), ([], [], True))

_bc = pv.Budget(); _bc.spent = pv.MONTH_CAP_YEN - 10
check('模擬12/7：月の上限の近くでは作らない（AI を呼ばない）', (_run('K20101 F05\n', ['合格'], _bc), _seen), ([], []))
check('模擬12/7：上限で止まったことを README に', 'K20101_F05_cheap.jpg：お金の上限' in open(_rp, encoding='utf-8').read()
      and 'K20101_F05.jpg：作らず（安い型も上の型も合格せず：cheap 上限で作らず）' in open(_rp, encoding='utf-8').read(), True)
_bc2 = pv.Budget(); _bc2.spent = pv.MONTH_CAP_YEN - pv.TRYON_PER_IMAGE_YEN - 3
check('模擬12/7：安い型の後に上限に届いたら上の型は作らない', _run('K20102 F05\n', ['不一致', '合格'], _bc2), [pv.IMAGE_MODEL])
open(pv.STOP_FILE, 'w').write('x')
check('模擬12/7：STOP があれば作らない', _run('K20103 M06\n', ['合格']), [])
os.remove(pv.STOP_FILE)

# 検品だけの頼み（TRYCHECK）が _cheap・_back・_bust も見る（back は背面の写真と比べる）
_cf = os.path.join(pv.TRYON_DIR, '20991231'); os.makedirs(_cf)
for _n in ('K20201_M05.jpg', 'K20201_M05_cheap.jpg', 'K20201_M05_back.jpg', 'K20201_M05_bust.jpg', 'K20201_src.jpg', 'K20201_src_back.jpg', 'README.txt'):
    if _n.endswith('.jpg'):
        Image.new('RGB', (20, 20), (200, 0, 0) if 'back' in _n else (0, 0, 200)).save(os.path.join(_cf, _n))
_srcs = []


def _fake_check2(src, out, sku, budget, p=None, pose='front'):
    _srcs.append((pose, src.getpixel((0, 0))[0] > 100, (p or {}).get('sku')))
    return '合格', '', {}


pv.tryon_check_one = _fake_check2
pv.TRYCHECK_FILE = os.path.join(_t, 'TRYCHECK_REQUEST'); open(pv.TRYCHECK_FILE, 'w').write('20991231\n')
pv.check_tryon_folder(pv.Budget(), [{'sku': 'K20201'}])
check('12/7：検品だけの頼みは4枚を見る（back は背面の写真と）', sorted(_srcs),
      sorted([('front', False, 'K20201'), ('front', False, 'K20201'), ('back', True, 'K20201'), ('bust', False, 'K20201')]))
check('12/7：載せてよいは正面の合格だけ', [l for l in open(os.path.join(_cf, 'CHECK.txt'), encoding='utf-8').read().splitlines() if '（載せてよい）' in l],
      ['K20201_M05.jpg：合格（載せてよい）'])
pv.tryon_check_one = _real_check_one

# ---- 2026-12-07 13:46 龍さん：袖を広げた写真・細部の写真も参照にして作り、検品にも使う ----
_rp_ = {'sku': 'K30001', 'genre': 'outer', 'category': 'レディース／ジャケット・アウター／ロングコート', 'status': 'available',
        'images': ['/assets/products/k30001/v2_front.jpg', '/assets/products/k30001/v2_back.jpg', '/assets/products/k30001/01.jpg'],
        'images_orig': [f'/assets/products/k30001/{i:02d}.jpg' for i in range(1, 9)],
        'photo_v2': {'front_i': 2, 'back_i': 1}, 'spec': [['サイズ', '実寸 身幅54cm・着丈110cm・肩幅47cm']]}
check('参照：仕分ける写真は元の写真（v2_・ai_wear_ は除く・重なりなし）',
      pv.orig_photos({'images': ['/a/v2_front.jpg', '/a/01.jpg', '/a/ai_wear_M05.jpg', '/a/01.jpg', '/a/02.jpg']}), ['/a/01.jpg', '/a/02.jpg'])
check('参照：v2_front・v2_back の元の写真', pv.origin_photos(_rp_), ('/assets/products/k30001/03.jpg', '/assets/products/k30001/02.jpg'))
_kd = {f'/assets/products/k30001/{i:02d}.jpg': v for i, v in (
    (1, {'kind': 'front_full', 'detail': 'none'}), (2, {'kind': 'back_full', 'detail': 'none'}), (3, {'kind': 'sleeves_spread', 'detail': 'none'}),
    (4, {'kind': 'detail', 'detail': 'collar'}), (5, {'kind': 'detail', 'detail': 'buttons'}), (6, {'kind': 'detail', 'detail': 'tag'}),
    (7, {'kind': 'detail', 'detail': 'pockets'}), (8, {'kind': 'detail', 'detail': 'pockets'}))}
check('参照（ルール v1・コート）：正面の元（03）は入れない・タグは入れない・えり→ボタン→ポケット→背面の順・同じ部品は1枚だけ',
      [(u.rsplit('/', 1)[-1], r) for u, r in pv.pick_refs(_rp_, _kd)], [('04.jpg', 'collar'), ('05.jpg', 'buttons'), ('07.jpg', 'pockets'), ('02.jpg', 'back')])
check('参照v2：細部は写っている部品（parts）の一番先の役割（汚れのあるポケット＝pockets・タグと生地だけ＝入れない）',
      [(u.rsplit('/', 1)[-1], r) for u, r in pv.pick_refs(_rp_, {'/assets/products/k30001/04.jpg': {'kind': 'detail', 'detail': 'damage', 'parts': ['damage', 'pockets']},
                                                                  '/assets/products/k30001/05.jpg': {'kind': 'detail', 'detail': 'tag', 'parts': ['tag', 'fabric']},
                                                                  '/assets/products/k30001/06.jpg': {'kind': 'detail', 'detail': 'buttons', 'parts': ['buttons', 'pockets']}})],
      [('06.jpg', 'buttons'), ('04.jpg', 'pockets')])
check('参照v2：袖を広げた物が無ければ、袖が全部見える全体の写真を袖の参照に',
      [(u.rsplit('/', 1)[-1], r) for u, r in pv.pick_refs(_rp_, {'/assets/products/k30001/01.jpg': {'kind': 'front_full', 'parts': [], 'sleeve_full': True}})],
      [('01.jpg', 'sleeve')])
check('参照v2：正面の元が「全体の正面で袖が全部見える」なら袖を広げた物と同じに扱う',
      pv.front_is_spread(_rp_, {'/assets/products/k30001/03.jpg': {'kind': 'front_full', 'parts': [], 'sleeve_full': True}}), True)
check('参照：正面の元が袖を広げた物か', (pv.front_is_spread(_rp_, _kd), pv.front_is_spread(_rp_, dict(_kd, **{'/assets/products/k30001/03.jpg': {'kind': 'front_full'}}))), (True, False))
_kd2 = dict(_kd, **{'/assets/products/k30001/01.jpg': {'kind': 'sleeves_spread', 'detail': 'none'}})
check('参照（ルール v1・コート）：袖を広げた写真が別にあれば、えりの次に袖', [(u.rsplit('/', 1)[-1], r) for u, r in pv.pick_refs(_rp_, _kd2)],
      [('04.jpg', 'collar'), ('01.jpg', 'sleeve'), ('05.jpg', 'buttons'), ('07.jpg', 'pockets'), ('02.jpg', 'back')])
check('参照：読めなかった写真（error）は使わない・仕分けが空なら参照なし',
      (pv.pick_refs(_rp_, {'/assets/products/k30001/07.jpg': {'kind': 'detail', 'detail': 'pockets', 'error': 'x'}}), pv.pick_refs(_rp_, {})), ([], []))
_gt = pv.ref_gen_text(['sleeve', 'pockets'], 3, False, {'spec': [['サイズ', '袖丈62cm・着丈70cm']]})
check('参照：着せる頼み文に役割（画像3＝袖の本当の長さ・画像4＝ポケットの数と形）と実寸の袖丈',
      ('Images 3 to 4 are extra real photos of the SAME garment' in _gt, 'Image 3 shows the sleeves laid out flat: this is the TRUE sleeve length' in _gt,
       'Image 4 is a close-up of the pockets: copy the exact number' in _gt, 'real sleeve length is 62 cm and the body length is 70 cm' in _gt,
       'wear ONE garment' in _gt), (True, True, True, True, True))
check('参照：正面が袖を広げた物なら「画像2の袖が本当の長さ」・参照が無ければ空',
      ('In image 2 the sleeves are laid out flat' in pv.ref_gen_text(['pockets'], 3, True), pv.ref_gen_text([], 3, False, {})), (True, ''))
_ct = pv.ref_check_text(['sleeve', 'pockets'], 3, {'spec': [['サイズ', '袖丈62cm']]})
check('参照：検品の頼み文（袖丈は袖を広げた写真で・ポケットは細部で・実寸の袖丈）',
      ('Image 3 shows the sleeves of the ORIGINAL garment laid out flat: use it (and the real measurements) to judge sleeve_length' in _ct,
       'Image 4 is a close-up of the ORIGINAL pockets: use it to judge buttons_pockets' in _ct, 'Real sleeve length: 62 cm' in _ct, pv.ref_check_text([])),
      (True, True, True, ''))
check('参照：実寸の袖丈÷着丈（両方ある時だけ）', (pv.spec_sleeve_ratio({'spec': [['サイズ', '袖丈62cm・着丈70cm']]}), pv.spec_sleeve_ratio(_rp_)), (0.89, None))
check('参照：行の後ろの noref・この回の上限', (pv.tryon_noref('K10001 M05 noref\nK10002 F06 front'), pv.tryon_run_cap('K10001 F06\n上限 80\n'),
      pv.tryon_run_cap('cap=50.5'), pv.tryon_run_cap('K10001 F06')), ({('K10001', 'M05')}, 80.0, 50.5, None))
check('参照：noref は向き・作り方としては読まない', (pv.tryon_poses('K10001 M05 front noref'), pv.tryon_modes('K10001 M05 noref')),
      ({'K10001': ['front']}, {('K10001', 'M05'): 'auto'}))

# ---- 2026-12-07 14:13 龍さん：写真の選び方のルール（服の種類ごとの表・えりは必ず・同じ部品は一番大きい物・部品ごとの検品） ----
check('ルール：枠は14枚（モデル1＋正面1＋参照最大12）', (pv.IMAGE_SLOTS, pv.REF_MAX), (14, 12))
check('ルール：どの表も参照の上限以内・えりのある服は えり が入っている・パンツには無い',
      (all(len(v) <= pv.REF_MAX for v in pv.REF_RULES.values()), [k for k, v in pv.REF_RULES.items() if 'collar' in v]),
      (True, ['coat', 'jacket', 'vest', 'top']))
check('ルール：服の種類（コート・ジャケット・ベスト・パンツ・シャツ）',
      [pv.ref_type({'category': c, 'genre': g}) for c, g in (('ジャケット・アウター／ロングコート', 'outer'), ('アウター／レザージャケット', 'outer'),
                                                         ('メンズ／トップス／ベスト', 'tops'), ('メンズ／パンツ／デニム', 'bottoms'),
                                                         ('メンズ／トップス／シャツ', 'tops'), ('トップス／ニット', 'tops'), ('アウター／ブルゾン', 'outer'))],
      ['coat', 'jacket', 'vest', 'pants', 'top', 'top', 'jacket'])
_dr = {'sku': 'K30002', 'category': 'ジャケット・アウター／ロングコート', 'genre': 'outer', 'release': 'draft', 'published': False,
       'images': [f'/assets/products/k30002/{i:02d}.jpg' for i in range(1, 21)], 'spec': [['サイズ', '実寸 身幅63cm・着丈82cm・肩幅48.5cm']]}
_u = lambda i: f'/assets/products/k30002/{i:02d}.jpg'
_kdr = {_u(1): {'kind': 'back_full', 'parts': [], 'sleeve_full': True, 'main': 'none', 'main_size': 0},
        _u(3): {'kind': 'detail', 'parts': ['tag', 'collar'], 'main': 'tag', 'main_size': 60},
        _u(5): {'kind': 'detail', 'parts': ['buttons', 'pockets'], 'main': 'buttons', 'main_size': 40},
        _u(7): {'kind': 'sleeves_spread', 'parts': ['cuff'], 'sleeve_full': True, 'main': 'none', 'main_size': 0},
        _u(8): {'kind': 'detail', 'parts': ['cuff', 'buttons'], 'main': 'cuff', 'main_size': 35},
        _u(13): {'kind': 'front_full', 'parts': ['collar', 'buttons', 'pockets'], 'sleeve_full': True, 'main': 'none', 'main_size': 0},
        _u(14): {'kind': 'detail', 'parts': ['collar', 'hood'], 'main': 'collar', 'main_size': 30},
        _u(16): {'kind': 'detail', 'parts': ['pockets', 'cuff'], 'main': 'pockets', 'main_size': 25},
        _u(17): {'kind': 'detail', 'parts': ['collar', 'buttons'], 'main': 'collar', 'main_size': 55},
        _u(18): {'kind': 'detail', 'parts': ['buttons', 'pockets', 'hem'], 'main': 'pockets', 'main_size': 45},
        _u(19): {'kind': 'front_full', 'parts': ['collar'], 'sleeve_full': False, 'main': 'none', 'main_size': 0},
        _u(20): {'kind': 'detail', 'parts': ['collar', 'hood'], 'main': 'hood', 'main_size': 70}}
check('ルール：下書き（v2_front が無い）の正面は、1枚目（背面）でなく仕分けの「全体の正面で袖が全部見える」物', pv.front_source(_dr, _kdr), _u(13))
_pl, _ms = pv.pick_refs_plan(_dr, _kdr)
check('ルール（コート）：えり（えりが一番大きい中で一番大きい17）→袖（07）→ボタン（05）→ポケット（一番大きい18）→背面（01）→袖口（08）・裾は写真なしで残す',
      ([(u.rsplit('/', 1)[-1], r) for u, r in _pl], _ms),
      ([('17.jpg', 'collar'), ('07.jpg', 'sleeve'), ('05.jpg', 'buttons'), ('18.jpg', 'pockets'), ('01.jpg', 'back'), ('08.jpg', 'cuff')], ['hem']))
check('ルール：えりは「えりが一番大きい写真」を「フードが一番大きい写真」より先に（K11450：05 を 04 より先）',
      pv.pick_refs({'sku': 'K30004', 'category': 'ロングコート', 'images': ['/a/04.jpg', '/a/05.jpg']},
                   {'/a/04.jpg': {'kind': 'detail', 'parts': ['collar', 'hood'], 'main': 'hood', 'main_size': 65},
                    '/a/05.jpg': {'kind': 'detail', 'parts': ['collar', 'buttons'], 'main': 'collar', 'main_size': 40}})[0], ('/a/05.jpg', 'collar'))
check('ルール：タグが一番大きく写っている写真（03）は、えりが写っていても入れない・正面（13）は重ねて入れない',
      (_u(3) in [u for u, _ in _pl], _u(13) in [u for u, _ in _pl]), (False, False))
check('ルール：v2_・ai_wear_ は仕分けにも参照にも入らない', pv.orig_photos({'images': ['/a/v2_front.jpg', '/a/ai_wear_M06.jpg', '/a/01.jpg']}), ['/a/01.jpg'])
_jk = dict(_dr, category='アウター／レザージャケット')
check('ルール（ジャケット）：えり→袖→ボタン→ポケット→袖口→背面', [r for _u2, r in pv.pick_refs(_jk, _kdr)], ['collar', 'sleeve', 'buttons', 'pockets', 'cuff', 'back'])
_pt = dict(_dr, category='メンズ／パンツ／デニム', genre='bottoms')
check('ルール（パンツ）：えり・袖は入れない・1枚の写真は1つの役割だけ（裾の写る18はポケットで使ったので裾は写真なし）',
      pv.pick_refs_plan(_pt, _kdr)[0] and ([r for _u2, r in pv.pick_refs(_pt, _kdr)], pv.pick_refs_plan(_pt, _kdr)[1]), (['buttons', 'pockets', 'back'], ['hem']))
_nocol = {k: v for k, v in _kdr.items() if k not in (_u(14), _u(17), _u(20))}
check('ルール：えりの写真が無ければ「写真なし:collar」を README に残す', 'collar' in pv.pick_refs_plan(_dr, _nocol)[1], True)
check('ルール：参照の要約に写真なしの部品', pv.refs_summary({'images': [('/a/20.jpg', 'collar', None)], 'missing': ['hem']}), ['collar:20.jpg', '写真なし:hem'])
check('ルール：仕分け v2 の行（main が無い）は仕分け直す', pv.KIND_SCHEMA['required'][-2:], ['main', 'main_size'])

# 部品ごとの検品
check('部品ごと：見るのは えり・ボタン・ポケット・袖口・裾（袖と背面は見ない）',
      [r for r, _ in pv.part_check_roles({'images': [('a', 'collar', 1), ('b', 'sleeve', 2), ('c', 'pockets', 3), ('d', 'back', 4), ('e', 'hem', 5)]})],
      ['collar', 'pockets', 'hem'])
_pp = pv.part_check_prompt(['collar', 'pockets'])
check('部品ごと：頼み文（画像2＝えり・画像3＝ポケット・フードは different）',
      ('Image 2 is a real close-up of the ORIGINAL collar' in _pp, 'Image 3 is a real close-up of the ORIGINAL pockets' in _pp, 'hood' in _pp), (True, True, True))
check('部品ごと：判定（全部 same→合格・different→不一致・えりが hidden→判定不能・ポケットが hidden は通す）',
      [pv.part_status({'parts': {'collar': 'same', 'pockets': 'same'}}, ['collar', 'pockets'])[0],
       pv.part_status({'parts': {'collar': 'different', 'pockets': 'same'}, 'problem': 'えりがフード'}, ['collar', 'pockets'])[0],
       pv.part_status({'parts': {'collar': 'hidden', 'pockets': 'same'}}, ['collar', 'pockets'])[0],
       pv.part_status({'parts': {'collar': 'same', 'pockets': 'hidden'}}, ['collar', 'pockets'])[0]],
      ['合格', '不一致', '判定不能', '合格'])
_pc = []


def _pc_http(path, body=None, timeout=180):
    parts = body['contents'][0]['parts']
    _pc.append(sum(1 for x in parts if 'inline_data' in x))
    j = {'parts': {'collar': 'different', 'pockets': 'same'}, 'problem': 'えりがフードになっている'}
    return {'candidates': [{'content': {'parts': [{'text': json.dumps(j)}]}}], 'usageMetadata': {'promptTokenCount': 500, 'candidatesTokenCount': 30}}


_gh_keep = pv.gemini_http
pv.gemini_http = _pc_http
_imx = Image.new('RGB', (40, 50), (128, 128, 128))
_pst = pv.tryon_part_check(_imx, {'images': [('a', 'collar', _imx), ('b', 'sleeve', _imx), ('c', 'pockets', _imx)]}, 'K30002', pv.Budget())
check('部品ごと（模擬）：着用＋えり＋ポケットの3枚を渡し、えりがフードなら不一致', (_pc, _pst[0], 'collar=different' in _pst[1]), ([3], '不一致', True))
_v4_keep = pv.tryon_check_v4
pv.tryon_check_v4 = lambda *a, **k: ('合格', '', {})
_fit_keep = pv.tryon_fit_check
_fitc = []
pv.tryon_fit_check = lambda *a, **k: (_fitc.append(1), ('合格', '', {}))[1]
_one = _real_check_one(_imx, _imx, 'K30002', pv.Budget(), {}, 'front', {'images': [('a', 'collar', _imx)]})
check('部品ごと：v5 は v4 に合格→部品ごとで不一致なら見比べに進まない', (_one[0], _one[2].get('検品'), _fitc), ('不一致', 'v5（参照つき・部品ごと）', []))
pv.tryon_check_v4, pv.tryon_fit_check, pv.gemini_http = _v4_keep, _fit_keep, _gh_keep

# 下書きに入れた着用画像を、公開のとき（背景をそろえる処理）に落とさない
check('着用画像：場所（images にある時だけ）', (pv.ai_wear_url({'ai_wear': {'url': '/a/ai_wear_M06.jpg'}, 'images': ['/a/01.jpg', '/a/ai_wear_M06.jpg']}),
      pv.ai_wear_url({'ai_wear': {'url': '/a/ai_wear_M06.jpg'}, 'images': ['/a/01.jpg']})), ('/a/ai_wear_M06.jpg', None))
check('並び（12/9）：正面が失敗して背面だけできた時も、1枚目は元の正面', pv.new_image_list(['/a/01.jpg', '/a/02.jpg', '/a/03.jpg'], 0, 1, None, '/a/v2_back.jpg'),
      ['/a/01.jpg', '/a/v2_back.jpg', '/a/03.jpg'])
check('並び（12/9）：正面・背面を最初の2枚に固定', pv.new_image_list(['/a/01.jpg', '/a/02.jpg', '/a/03.jpg'], 0, 1, '/a/v2_front.jpg', '/a/v2_back.jpg', '/a/v2_mannequin.jpg'),
      ['/a/v2_front.jpg', '/a/v2_back.jpg', '/a/v2_mannequin.jpg', '/a/03.jpg'])
check('着用画像：並べ直したあと3枚目以降に戻す', pv.keep_ai_wear(['/a/v2_front.jpg', '/a/v2_back.jpg', '/a/ai_wear_M06.jpg', '/a/03.jpg'], '/a/ai_wear_M06.jpg'),
      ['/a/v2_front.jpg', '/a/v2_back.jpg', '/a/ai_wear_M06.jpg', '/a/03.jpg'])
check('マネキン承認：正面と背面を維持', (lambda p: (pv.apply_approvals([p]), p['images']))({'genre': 'tops', 'images': ['v2_front.jpg', 'v2_back.jpg', 'detail'], 'photo_v2': {'mannequin': 'ok', 'mannequin_url': 'mannequin'}}), (1, ['v2_front.jpg', 'v2_back.jpg', 'mannequin', 'detail']))
check('背面不明：元の正面とタグを残しAI追加なし', pv.new_image_list(['front', 'tag'], 0, -1, 'white-front', None, 'mannequin'), ['front', 'tag'])
check('実物が1枚しかない時はAI画像を自動掲載しない', pv.insert_ai_after_real_pair(['front'], 'ai'), ['front'])
check('実物が2枚あればAI画像は3枚目', pv.insert_ai_after_real_pair(['v2_front.jpg', 'v2_back.jpg', 'detail'], 'ai'), ['v2_front.jpg', 'v2_back.jpg', 'ai', 'detail'])
check('マネキン承認：実物が1枚だけなら掲載を見送る', (lambda p: (pv.apply_approvals([p]), p['images']))({'images': ['front'], 'photo_v2': {'mannequin': 'ok', 'mannequin_url': 'mannequin'}}), (0, ['front']))
check('着用画像：無ければそのまま', pv.keep_ai_wear(['/a/1.jpg', '/a/2.jpg'], None), ['/a/1.jpg', '/a/2.jpg'])
_photo_target = {'status': 'available', 'published_date': '2026-11-20', 'images': ['/a/1.jpg']}
check('背景抜き：衣類だけ対象',
      [pv.is_target(dict(_photo_target, genre=g)) for g in ('outer', 'tops', 'bottoms', 'dress', 'acc', 'shoes', 'bag')],
      [True, True, True, True, False, False, False])
check('背景抜きやり直し：アクセサリーは指定が残っていても対象外',
      [pv.is_cutout_redo(dict(_photo_target, genre=g, images_orig=['/a/1.jpg'], photo_v2={'redo_cutout': True}))
       for g in ('tops', 'acc')],
      [True, False])
_pub_p = [dict(_dr, sku='K30002', status='available', published_date='2026-11-20'),
          {'sku': 'K30003', 'status': 'available', 'published': False, 'images': ['/a/1.jpg'], 'published_date': '2026-11-20'}]
check('着用画像：水曜の下書き（release=draft）には入れる・隠れた商品（draft でない非公開）には入れない',
      pv.publish_plan([dict(_pub_p[0], images=[_u(13), _u(1), _u(3)]), _pub_p[1]], {'K30002_M06.jpg': {'状態': '合格'}, 'K30003_M06.jpg': {'状態': '合格'}}, '20261207', {'K30002': _kdr}), [('K30002', 'M06', 'K30002_M06.jpg')])
check('着用画像：実物が1枚しかない下書きには入れない',
      pv.publish_plan([dict(_dr, sku='K30004', release='draft', published=False, images=['/a/1.jpg'])], {'K30004_M06.jpg': {'状態': '合格'}}, '20261207'), [])

# 背面判定なしの回帰ケース（12/22）。既存生成画像・タグ・非衣類を数えない。
check('正面＋タグ：マネキンを追加しない', pv.insert_ai_after_real_pair(['v2_front.jpg','tag.jpg'], 'ai_wear_M01.jpg'), ['v2_front.jpg','tag.jpg'])
check('正面＋過去の生成画像：新規AIを追加しない', pv.insert_ai_after_real_pair(['v2_front.jpg','ai_wear_M02.jpg'], 'ai_wear_M01.jpg'), ['v2_front.jpg','ai_wear_M02.jpg'])
check('正面＋既存AI：背面の番号として認めない', pv.new_image_list(['front.jpg','ai_wear_M02.jpg'], 0, 1, 'v2_front.jpg', None, 'v2_mannequin.jpg'), ['front.jpg','ai_wear_M02.jpg'])
check('同じ画像は表裏として認めない', pv.valid_pair_indices(['same','same'],0,1), False)
check('承認済み非衣類も写真順を維持', (lambda p:(pv.apply_approvals([p]),p['images']))({'genre':'acc','images':['v2_front.jpg','v2_back.jpg'],'photo_v2':{'mannequin':'ok','mannequin_url':'v2_mannequin.jpg'}}), (0,['v2_front.jpg','v2_back.jpg']))
check('確認済み元写真の番号は背景抜き失敗時も使える', pv.verified_real_pair({'images':['front.jpg','v2_back.jpg','tag.jpg'],'images_orig':['front.jpg','back.jpg'],'photo_v2':{'front_i':0,'back_i':1,'back_url':'v2_back.jpg'}}), ('front.jpg','v2_back.jpg'))
check('下書き正面＋タグは合格着用でも掲載しない', pv.publish_plan([dict(_dr,images=[_u(13),_u(3)])], {'K30002_M06.jpg': {'状態':'合格'}}, 'x', {'K30002':_kdr}), [])
check('下書き背面が先でも自動でAIを入れない', pv.publish_plan([dict(_dr,images=[_u(1),_u(13)])], {'K30002_M06.jpg': {'状態':'合格'}}, 'x', {'K30002':_kdr}), [])
check('明示された過去の判定保留は解除しない', pv.verified_real_pair({'images':['v2_front.jpg','v2_back.jpg'],'photo_v2':{'review':'front_back_unconfirmed'}}), None)

check('保留の旧エラーは自動で再処理しない', pv.is_target(dict(_photo_target, genre='tops', photo_v2={'review':'front_back_unconfirmed','error':'old','tries':1})), False)
check('保留中の承認済みマネキンも入れない', (lambda p:(pv.apply_approvals([p]),p['images']))({'genre':'tops','images':['v2_front.jpg','v2_back.jpg'],'photo_v2':{'review':'front_back_unconfirmed','mannequin':'ok','mannequin_url':'v2_mannequin.jpg'}}), (0,['v2_front.jpg','v2_back.jpg']))

# 実際の処理入口：背景処理とAPIを偽にし、保留が先に効くかを見る。
_pair_load, _pair_pick, _pair_make = pv.load_image, pv.pick_full_shots, pv.make_v2
_pair_calls = []
pv.load_image = lambda u: (_pair_calls.append(('load',u)), object())[1]
pv.pick_full_shots = lambda *args: (_pair_calls.append(('pick',len(args[0]))),(0,-1))[1]
pv.make_v2 = lambda *args: (_ for _ in ()).throw(AssertionError('背景加工は呼ばない'))
_pair_tag = dict(_photo_target, sku='K39991', genre='tops', images=['front.jpg','tag.jpg'])
pv.process(_pair_tag, None)
check('処理入口：正面＋タグは加工なし・元順のまま保留', (_pair_tag['images'],_pair_tag['photo_v2']['review'],_pair_calls), (['front.jpg','tag.jpg'],'front_back_unconfirmed',[('load','front.jpg'),('load','tag.jpg'),('pick',2)]))
_pair_calls.clear()
_pair_ai = dict(_photo_target, sku='K39992', genre='tops', images=['front.jpg','ai_wear_M02.jpg'])
pv.process(_pair_ai, None)
check('処理入口：生成画像を背面の候補にしない', (_pair_ai['images'],_pair_ai['photo_v2']['review'],_pair_calls), (['front.jpg','ai_wear_M02.jpg'],'front_back_unconfirmed',[('load','front.jpg')]))
_pair_calls.clear()
_pair_redo = dict(_photo_target, sku='K39993', genre='tops', images=['front.jpg','tag.jpg'],images_orig=['front.jpg','tag.jpg'],photo_v2={'front_i':0,'back_i':-1,'redo_cutout':True})
pv.redo_cutout(_pair_redo,None)
check('背景やり直し入口：背面未確定なら既存写真を変更しない', (_pair_redo['images'],_pair_redo['photo_v2']['review'],_pair_calls), (['front.jpg','tag.jpg'],'front_back_unconfirmed',[]))
pv.load_image, pv.pick_full_shots, pv.make_v2 = _pair_load, _pair_pick, _pair_make

# 2026-12-23 #304 独立レビューの2件＋Codex P1 を実関数で再現（AI・ネットは呼ばない。書き出しは一時フォルダ）
_fx_keep = (pv.load_image, pv.pick_full_shots, pv.make_v2, pv.ROOT, pv.mannequin_off)
_fx_calls = []
_fx_tmp = tempfile.mkdtemp()
pv.ROOT = _fx_tmp
pv.load_image = lambda u: (_fx_calls.append(('load', u)), u)[1]
def _fx_pick(images, sku, budget):
    _fx_calls.append(('pick', tuple(images)))
    return (images.index('front.jpg'), images.index('back.jpg')) if 'front.jpg' in images and 'back.jpg' in images else (0, -1)
pv.pick_full_shots = _fx_pick
pv.make_v2 = lambda img, *a, **k: (_fx_calls.append(('make', img)), (Image.new('RGB', (8, 10), (250, 250, 250)), {}))[1]
pv.mannequin_off = lambda: True
_fx_hold = dict(_photo_target, sku='K39994', genre='tops', images=['front.jpg', 'tag.jpg'], images_orig=['front.jpg', 'tag.jpg'],
                photo_v2={'review': 'front_back_unconfirmed', 'redo_cutout': True, 'front_i': 0, 'back_i': 1})
check('①保留＋やり直し指定＋有効な旧番号：やり直しの対象にしない', pv.is_cutout_redo(_fx_hold), False)
pv.redo_cutout(_fx_hold, None)
check('①保留＋やり直し指定：保留・指定・写真順そのまま、加工なし',
      (_fx_hold['images'], _fx_hold['photo_v2'].get('review'), _fx_hold['photo_v2'].get('redo_cutout'), _fx_calls), (['front.jpg', 'tag.jpg'], 'front_back_unconfirmed', True, []))
_fx_hold2 = dict(_fx_hold, photo_v2={'review': 'front_back_unconfirmed', 'redo_cutout': True, 'front_i': 0, 'back_i': 1, 'mannequin': 'ok', 'mannequin_url': 'v2_mannequin.jpg'})
check('①保留中は targets にも入らない（承認済みマネキンがあっても）', pv.targets([_fx_hold2]), [])
_fx_retry = dict(_photo_target, sku='K39995', genre='tops', images=['v2_front.jpg', 'v2_back.jpg', 'tag.jpg', 'detail.jpg'],
                 images_orig=['front.jpg', 'back.jpg', 'tag.jpg', 'detail.jpg'], photo_v2={'error': 'old', 'tries': 1})
check('②旧エラーの再試行は対象', pv.is_target(_fx_retry), True)
pv.process(_fx_retry, None)
check('②再試行：元の正面・背面を候補に残し、元写真を上書きで失わない',
      (_fx_calls[4], _fx_retry['images_orig'], _fx_retry['photo_v2'].get('front_i'), _fx_retry['photo_v2'].get('back_i'), [c for c in _fx_calls if c[0] == 'make']),
      (('pick', ('front.jpg', 'back.jpg', 'tag.jpg', 'detail.jpg')), ['front.jpg', 'back.jpg', 'tag.jpg', 'detail.jpg'], 0, 1, [('make', 'front.jpg'), ('make', 'back.jpg')]))
check('②再試行：並びは加工済み正面・背面→細部（タグ・細部を表裏にしない）',
      _fx_retry['images'], ['/assets/products/k39995/v2_front.jpg', '/assets/products/k39995/v2_back.jpg', 'tag.jpg', 'detail.jpg'])
_fx_calls.clear()
_fx_noorig = dict(_photo_target, sku='K39996', genre='tops', images=['v2_front.jpg', 'v2_back.jpg', 'tag.jpg', 'detail.jpg'], photo_v2={'error': 'old', 'tries': 1})
pv.process(_fx_noorig, None)
check('②元写真の根拠なし：保留・写真順と元写真を変えず、選び直しも加工もしない',
      (_fx_noorig['images'], 'images_orig' in _fx_noorig, _fx_noorig['photo_v2'].get('review'), _fx_calls),
      (['v2_front.jpg', 'v2_back.jpg', 'tag.jpg', 'detail.jpg'], False, 'front_back_unconfirmed', []))
_fx_calls.clear()
_fx_mq = dict(_photo_target, sku='K39997', genre='tops', images=['v2_front.jpg', 'v2_back.jpg', 'v2_mannequin.jpg', 'tag.jpg'],
              images_orig=['front.jpg', 'back.jpg', 'tag.jpg'], photo_v2={'error': 'old', 'tries': 1})
pv.mannequin_off = lambda: False
pv.process(_fx_mq, None)
check('Codex P1：再試行でも掲載中の承認済みマネキンを3枚目に戻し、承認を残す（新しく頼まない）',
      (_fx_mq['images'], _fx_mq['photo_v2'].get('mannequin'), _fx_mq['photo_v2'].get('mannequin_url'), 'v2_mannequin.jpg' in [c[1] for c in _fx_calls if c[0] == 'load']),
      (['/assets/products/k39997/v2_front.jpg', '/assets/products/k39997/v2_back.jpg', 'v2_mannequin.jpg', 'tag.jpg'], 'ok', 'v2_mannequin.jpg', False))
check('書き出しは一時フォルダだけ（商品フォルダに作らない）', os.path.exists(os.path.join(HERE, '..', 'assets', 'products', 'k39995')), False)
pv.load_image, pv.pick_full_shots, pv.make_v2, pv.ROOT, pv.mannequin_off = _fx_keep

# 袖：確かな元があれば割合の差で比べる（K11450：元 0.46〜0.50 の short と 着用 0.55〜0.57 の mid は、組では不一致・割合では許す）
_sa = {k: 'x' for k in pv.V4_KEYS}; _sa.update(pocket_status='exact', pocket_count=2)
_tx = {'text_presence': 'absent'}
check('袖：組で比べると K11450 は不一致（今まで）', pv.compare_v4(_sa, _sa, _tx, _tx, ('short', 0.46, ''), ('mid', 0.55, ''))[0], '不一致')
check('袖：割合の差 0.09 は許す（確かな元がある時）', pv.compare_v4(_sa, _sa, _tx, _tx, ('short', 0.46, ''), ('mid', 0.55, ''), pv.SLEEVE_REF_TOL), ('合格', []))
check('袖：割合の差が許す差より大きい・半袖と長袖に分かれたら不一致',
      [pv.compare_v4(_sa, _sa, _tx, _tx, ('mid', 0.55, ''), ('long', 0.70, ''), 0.12)[0], pv.compare_v4(_sa, _sa, _tx, _tx, ('short', 0.52, ''), ('long', 0.63, ''), 0.12)[0]],
      ['不一致', '不一致'])
_sl = dict(_sa, sleeve_length='sleeveless')
check('袖：両方「袖なし」（ベスト）なら袖を測らない・片方だけなら今までどおり判定不能',
      (pv.compare_v4(_sl, _sl, _tx, _tx, (None, None, 'left_cuff が見えない'), (None, None, 'left_cuff が見えない'))[0],
       pv.compare_v4(_sl, _sa, _tx, _tx, (None, None, 'x'), (None, None, 'x'))[0]), ('合格', '判定不能'))

# 模擬：仕分け（キャッシュ）→ 着せる（参照つき）→ 検品（参照つき）を Gemini なしで通す
_kinds_seq, _calls3 = [], []
_kmap = {0: ('front_full', 'none'), 1: ('back_full', 'none'), 2: ('sleeves_spread', 'none'), 3: ('detail', 'collar'),
         4: ('detail', 'buttons'), 5: ('detail', 'tag'), 6: ('detail', 'damage'), 7: ('sleeves_spread', 'none')}
_pmap = {6: ['pockets', 'damage']}   # 12/7 1回目：ペンキ汚れのあるポケットを damage と呼んだ → parts で pockets を拾う


def _ref_http(path, body=None, timeout=180):
    m = path.split('/')[1].split(':')[0]
    parts = body['contents'][0]['parts']
    txt = ''.join(x.get('text', '') for x in parts)
    _calls3.append((m, sum(1 for x in parts if 'inline_data' in x), txt))
    if 'image' in m:
        return {'candidates': [{'content': {'parts': [{'inlineData': {'mimeType': 'image/png', 'data': PNG64}}]}}],
                'usageMetadata': {'promptTokenCount': 6000, 'candidatesTokenCount': 1120,
                                  'candidatesTokensDetails': [{'modality': 'IMAGE', 'tokenCount': 1120}]}}
    i = len(_kinds_seq); k, d = _kmap[i]; _kinds_seq.append(k)
    j = {'kind': k, 'detail': d, 'parts': _pmap.get(i, [d] if d != 'none' else []), 'sleeve_full': k == 'sleeves_spread'}
    return {'candidates': [{'content': {'parts': [{'text': json.dumps(j)}]}}],
            'usageMetadata': {'promptTokenCount': 300, 'candidatesTokenCount': 10}}


_seen_refs = []


def _fake_check3(src, out, sku, budget, p=None, pose='front', refs=None):
    _seen_refs.append([r for _u, r, _im in (refs or {}).get('images') or []])
    return '合格', '', {}


pv.gemini_http = _ref_http
pv.tryon_check_one = _fake_check3
_kf = pv.kinds_file()
if os.path.exists(_kf):
    os.remove(_kf)
_rpp = dict(_rp_, sku='K30001')
_n3 = len(list(csv.DictReader(open(pv.COST_CSV, encoding='utf-8'))))
open(pv.TRYON_FILE, 'w', encoding='utf-8').write('K30001 F06\n上限 80\n')
pv.make_tryon([_rpp], pv.Budget())
_gen = [c for c in _calls3 if 'image' in c[0]]
check('模擬・参照：写真の仕分けは8枚を1回ずつ（文字の型）', len([c for c in _calls3 if c[0] == pv.TEXT_MODEL]), 8)
check('模擬・参照：着せる絵は画像7枚（モデル＋正面＋えり・袖・ボタン・ポケット・背面）', [c[1] for c in _gen], [7])
check('模擬・参照：頼み文に役割（画像3＝えり・画像4＝袖・画像6＝ポケット）', ('Image 3 is a close-up of the collar' in _gen[0][2], 'Image 4 shows the sleeves laid out flat' in _gen[0][2],
      'Image 6 is a close-up of the pockets' in _gen[0][2], 'do not turn it into a hood' in _gen[0][2]), (True, True, True, True))
check('模擬・参照：検品にも同じ参照を渡す', _seen_refs, [['collar', 'sleeve', 'buttons', 'pockets', 'back']])
check('模擬・参照：キャッシュに8枚（部品 parts と袖が全部見えるか sleeve_full も）', (len(json.load(open(_kf, encoding='utf-8'))['K30001']),
      json.load(open(_kf, encoding='utf-8'))['K30001']['/assets/products/k30001/07.jpg']), (8, {'kind': 'detail', 'detail': 'damage', 'parts': ['pockets', 'damage'], 'sleeve_full': False,
                                                                                                'main': 'none', 'main_size': 0}))
_r3 = list(csv.DictReader(open(pv.COST_CSV, encoding='utf-8')))[_n3:]
check('模擬・参照：台帳に仕分け8行と「参照4枚」の着せる行（参照の分の入力トークンも残る）',
      (sum(1 for r in _r3 if r['処理'] == '写真の仕分け（着せる参照）'), [(r['処理'], r['入力トークン']) for r in _r3 if '着せる試し' in r['処理']]),
      (8, [('着せる試し F06 front cheap（安い型） 参照5枚', '6000')]))
_rd3 = open(os.path.join(pv.TRYON_DIR, pv.now_jst().strftime('%Y%m%d'), 'README.txt'), encoding='utf-8').read()
check('模擬・参照：README に仕分けと参照', ('K30001 写真の仕分け：01.jpg=front_full' in _rd3, 'K30001 参照（コートの表）：collar:04.jpg・sleeve:08.jpg・buttons:05.jpg・pockets:07.jpg・back:02.jpg・front=sleeves_spread・写真なし:hem・写真なし:cuff' in _rd3,
      'この回の上限 80円' in _rd3), (True, True, True))
_calls3.clear(); _seen_refs.clear(); _kinds_seq.clear()
os.remove(os.path.join(pv.TRYON_DIR, pv.now_jst().strftime('%Y%m%d'), 'K30001_F06.jpg'))
open(pv.TRYON_FILE, 'w', encoding='utf-8').write('K30001 F06\n')
pv.make_tryon([_rpp], pv.Budget())
check('模擬・参照：2回目は仕分けを呼ばない（キャッシュ）', ([c[0] for c in _calls3 if c[0] == pv.TEXT_MODEL], len(_seen_refs[0])), ([], 5))
_calls3.clear(); _seen_refs.clear()
os.remove(os.path.join(pv.TRYON_DIR, pv.now_jst().strftime('%Y%m%d'), 'K30001_F06.jpg'))
open(pv.TRYON_FILE, 'w', encoding='utf-8').write('K30001 F06 noref\n')
pv.make_tryon([_rpp], pv.Budget())
check('模擬・参照：noref なら今までどおり2枚', ([c[1] for c in _calls3 if 'image' in c[0]], _seen_refs), ([2], [[]]))
_calls3.clear()
os.remove(os.path.join(pv.TRYON_DIR, pv.now_jst().strftime('%Y%m%d'), 'K30001_F06.jpg'))
pv.tryon_check_one = lambda *a, **k: ('不一致', '模擬', {})
open(pv.TRYON_FILE, 'w', encoding='utf-8').write('K30001 F06\n上限 20\n')
pv.make_tryon([_rpp], pv.Budget())
check('模擬・参照：この回の上限 20円なら、安い型（見込み7円）は作り、上の型（見込み25円）は作らない',
      [c[0] for c in _calls3 if 'image' in c[0]], [pv.IMAGE_MODEL])
check('模擬・参照：上限で止めたことを README に', 'この回の上限 20円を超えそうなので作らず' in open(os.path.join(pv.TRYON_DIR, pv.now_jst().strftime('%Y%m%d'), 'README.txt'), encoding='utf-8').read(), True)

# 検品 v4 に参照を渡す（袖を広げた写真の点・ポケットを細部で数える）
_v4calls = []


def _v4_http(path, body=None, timeout=180):
    txt = ''.join(x.get('text', '') for x in body['contents'][0]['parts'])
    n_img = sum(1 for x in body['contents'][0]['parts'] if 'inline_data' in x)
    _v4calls.append((txt[:60], n_img))
    um = {'promptTokenCount': 500, 'candidatesTokenCount': 50}
    if 'Count the pockets' in txt:
        j = {'pocket_count': 3, 'pocket_status': 'exact'}
    elif 'Detect' in txt:
        j = {'box_2d': [0, 0, 1000, 1000]}
    elif 'Return only the positions' in txt:   # 袖を広げた写真の点：割合 0.55
        j = {'neck_center': {'x': 500, 'y': 0, 'visible': True}, 'hem_center': {'x': 500, 'y': 1000, 'visible': True},
             'left_shoulder': {'x': 400, 'y': 0, 'visible': True}, 'left_cuff': {'x': 400, 'y': 550, 'visible': True},
             'right_shoulder': {'x': 600, 'y': 0, 'visible': True}, 'right_cuff': {'x': 600, 'y': 550, 'visible': True}}
    elif 'Transcribe' in txt or 'text_transcription' in txt:
        j = {'text_presence': 'absent', 'text_transcription': '', 'letters_legible': 'not_applicable', 'text_fully_visible': 'not_applicable'}
    else:
        who_out = 'worn by a model' in txt
        pts = {'neck_center': {'x': 500, 'y': 0, 'visible': True}, 'hem_center': {'x': 500, 'y': 1000, 'visible': True},
               'left_shoulder': {'x': 400, 'y': 0, 'visible': True}, 'left_cuff': {'x': 400, 'y': 580 if who_out else 460, 'visible': True},
               'right_shoulder': {'x': 600, 'y': 0, 'visible': True}, 'right_cuff': {'x': 600, 'y': 580 if who_out else 460, 'visible': True}}
        j = {'garment_type': 'coat', 'sleeve_length': 'long', 'collar_type': 'shirt_collar', 'front_closure': 'buttons', 'button_count_status': 'exact',
             'pocket_status': 'exact', 'pattern_type': 'solid', 'primary_color': 'gray', 'graphic_presence': 'absent', 'text_presence': 'absent',
             'button_count': 5, 'pocket_count': 3 if who_out else 2, 'points': pts}
    return {'candidates': [{'content': {'parts': [{'text': json.dumps(j)}]}}], 'usageMetadata': um}


pv.gemini_http = _v4_http
_im = Image.new('RGB', (400, 500), (128, 128, 128))
_st0 = pv.tryon_check_v4(_im, _im, 'K30001', pv.Budget())
check('検品v4・参照なし：元 0.46（short）と着用 0.58（mid）・ポケット 2と3 → 不一致（今までどおり）', (_st0[0], 'ポケットの数が違う（元=2・着用=3）' in _st0[1]), ('不一致', True))
_v4calls.clear()
_refs = {'images': [('/a/08.jpg', 'sleeve', _im), ('/a/07.jpg', 'pockets', _im)], 'front_spread': False}
_st1 = pv.tryon_check_v4(_im, _im, 'K30001', pv.Budget(), _refs, _rp_)
check('検品v4・参照あり：袖は袖を広げた写真（0.55）と比べて許す・ポケットは細部で数えて 3＝3 → 合格', (_st1[0], _st1[2]['元']['袖の元'], _st1[2]['元']['特徴']['pocket_count']),
      ('合格', '袖を広げた写真', 3))
check('検品v4・参照あり：ポケットは正面＋細部の2枚で数える', [n for t, n in _v4calls if 'Image 1 shows a whole' in t], [2])
_hood_http = lambda path, body=None, timeout=180: (lambda r: (r['candidates'][0]['content']['parts'][0].__setitem__('text', r['candidates'][0]['content']['parts'][0]['text'].replace('"shirt_collar"', '"hood"')) if 'worn by a model' in ''.join(x.get('text', '') for x in body['contents'][0]['parts']) else None, r)[1])(_v4_http(path, body, timeout))
pv.gemini_http = _hood_http
_sth = pv.tryon_check_v4(_im, _im, 'K30001', pv.Budget(), {'images': [('/a/04.jpg', 'collar', _im), ('/a/07.jpg', 'pockets', _im)], 'front_spread': True}, {'spec': [['サイズ', '袖丈56cm・着丈100cm']]})
_sth0 = pv.tryon_check_v4(_im, _im, 'K30001', pv.Budget())
check('検品v4：えりの写真がある時は、えりの名前の違い（shirt_collar と hood）で落とさず部品ごとの検品に任せる・無い時は今までどおり不一致',
      ('襟の形が違う' in _sth[1], 'hood' in _sth[2]['元']['えりのメモ'], '襟の形が違う' in _sth0[1]), (False, True, True))
pv.gemini_http = _v4_http
_st2 = pv.tryon_check_v4(_im, _im, 'K30001', pv.Budget(), {'images': [], 'front_spread': False}, {'spec': [['サイズ', '袖丈30cm・着丈100cm']]})
check('検品v4・参照あり：実寸の袖丈÷着丈（0.3）が一番の元 → 着用 0.58 とは不一致', (_st2[0], _st2[2]['元']['袖の元']), ('不一致', '実寸（袖丈÷着丈）'))
_st3 = pv.tryon_check_v4(_im, _im, 'K30001', pv.Budget(), {'images': [], 'front_spread': True}, {})
check('検品v4・正面が袖を広げた物なら、正面の点で割合の差を許す（ポケットは数え直さない）', (_st3[2]['元']['袖の元'], 'ポケットの数が違う' in _st3[1], '袖の長さ' in _st3[1]),
      ('正面（袖を広げた物）', True, False))

# 見比べの検品にも参照を渡す
_fit_calls.clear(); pv.gemini_http = _fit_http
pv.tryon_fit_check(_im, _im, 'K30001', pv.Budget(), _pants, 'front', _refs)
_fparts = _fit_calls[0][1]['contents'][0]['parts']
check('見比べ・参照あり：画像4枚（元・着用・袖・ポケット）と役割の文（JSON の指示より前）',
      (sum(1 for x in _fparts if 'inline_data' in x), 'Image 3 shows the sleeves of the ORIGINAL' in _fparts[-1]['text'],
       _fparts[-1]['text'].index('Image 4 is a close-up') < _fparts[-1]['text'].index('Return JSON only')), (4, True, True))
pv.tryon_check_one = _real_check_one

print(f'NG {ng}件／{ok + ng}' if ng else f'photo_v2：全部 OK（{ok}件）')
sys.exit(1 if ng else 0)
