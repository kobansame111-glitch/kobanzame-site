"""新しい商品写真の「見た目を揃える」処理 photo_v2（2026-10-09 v1.0・オンライン課A6）

決定（龍さん）
  2026-10-08 ①A：着用イメージはサイズを決めた全身マネキン（男物 身長175cm・胸囲90cm／女物 身長165cm・バスト83cm）。
               実寸（spec「サイズ」）からマネキンのどこまで来るかを計算してAIに伝え、画像の下に「○○のマネキン着用イメージ
               （AI作成／サイズ感は実寸からの推定）」と入れる。
             ②B：本物の写真は背景だけ同じオフホワイトに差し替える。服の画素は元の写真のまま（描き直さない）。
               寄りで撮った写真でも、服が同じ大きさ・同じ余白で真ん中に来るように置き直す。
  2026-10-09 A：背景を揃えた本物の写真は自動でサイトに入れる。マネキン画像は「確認待ち」にし、OKが出たら2枚目に入れる。
             過去の商品は今のまま。PHOTO_V2_FROM 以降に公開された商品だけ。
             画像のAI代は1回ごとに台帳（data/ai_cost/photo_v2.csv）に記録し、上限を超えたら止める。

いつ動くか：GitHub Actions build-site の中（products.json が変わった時）。対象が0件ならすぐ終わる（AIも呼ばない）。
変えるもの：products.json の対象商品の images／thumb と、新しい欄 photo_v2・images_orig。画像は assets/products/<sku>/v2_*.jpg。
やらないこと：元の写真の削除・上書き／過去の商品／マネキン画像の自動公開。
止める：data/ai_cost/STOP というファイルがあれば、AIを一切呼ばない。次の2つの時に自動で作る（作られるとワークフローの最後の段が
      失敗になり、GitHubから龍さんにメールが届く）：①マネキン画像1枚が STOP_PER_IMAGE_YEN を超えた ②この月の合計が MONTH_CAP_YEN に届いた。
      再開は、中身を確認してから data/ai_cost/STOP を消す。
マネキンを止める（2026-11-12 龍さん決定・既定OFF）：マネキン画像は「全体の8割が成功なら続ける・届かなければ止める」。
      実績 OK6・NG15・確認待ち6（成功 約29%）で8割に届かないため停止。機能のコードは消さずに残す。
      次のどれかでマネキンの生成と Batch の依頼を止める（mannequin_off()）：①data/ai_cost/MANNEQUIN_OFF というファイルがある（←いまはこれを置いている＝既定OFF）
      ②環境変数 PHOTO_V2_MANNEQUIN=0　③環境変数 PHOTO_V2_NO_MANNEQUIN=1。背景を揃える処理など、マネキン以外の写真の処理はこのスイッチでは止めない。
      また作る（再開）には data/ai_cost/MANNEQUIN_OFF を消す（環境変数を付けているなら外す）。
鍵：GEMINI_API_KEY（GitHub Secrets・値はログに出さない）。無ければ何もしない。
失敗：その商品は元の写真のまま。HTTP ステータスと本文の先頭をログに出す（握り潰さない）。

2026-11-09 龍さん「なるべくお金をかけずに」（v1.1）
  ①マネキン画像の型を gemini-2.5-flash-image（2027-03-15 に終わる予定）から Nano Banana 2 Lite
    （gemini-3.1-flash-lite-image・画像の型で一番安い・1K だけ）に替える。
  ②マネキン画像は Batch（まとめて頼むと半額）で頼む。その回の実行では頼むだけ（mannequin=queued→batch）、
    結果は次の回の実行で受け取って確認待ち（pending）にする。水曜の公開に間に合わない品は、今と同じくマネキンなしで出る
    （マネキンは確認で OK が出た品だけ2枚目に入るため）。
  ③見本：data/ai_cost/SAMPLE_REQUEST に品番（1行に1つ・3つまで）を書いて置くと、その回は見本だけを作る
    （新旧の型で2枚ずつ・data/ai_cost/samples/YYYYMMDD/。商品データ・サイトは変えない）。作り終えたらファイルを消す。
"""
import base64, csv, datetime, io, json, os, re, sys, urllib.request, urllib.error

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data', 'products.json')
COST_DIR = os.path.join(ROOT, 'data', 'ai_cost')
COST_CSV = os.path.join(COST_DIR, 'photo_v2.csv')
STOP_FILE = os.path.join(COST_DIR, 'STOP')
SAMPLE_FILE = os.path.join(COST_DIR, 'SAMPLE_REQUEST')   # 見本を作る頼み（品番を1行に1つ）
SAMPLE_DIR = os.path.join(COST_DIR, 'samples')
MODEL_FILE = os.path.join(COST_DIR, 'MODEL_REQUEST')     # 2026-11-27：AIの固定モデル（着用画像の人）を作る頼み。中身は M01〜M04・F01〜F04 のどれか（1行に1つ）か all
MODEL_DIR = os.path.join(COST_DIR, 'models')
TRYON_FILE = os.path.join(COST_DIR, 'TRYON_REQUEST')     # 2026-11-27：固定モデルに商品を着せる試し。1行に「品番 モデル」（例 K10153 M02）。12/6 の4人は1着だけ着せる（部品方式）。
# 2026-12-07：既定は「安い型で作る→その場で検品→落ちたら上の型で1回だけ作り直す」。行の後ろに pro で最初から上の型、cheap で安い型だけ（作り直さない）
TRYON_DIR = os.path.join(COST_DIR, 'tryon')
MODEL_PICK = {'M01': '20261127/M01_1', 'M02': '20261127/M02_2', 'F01': '20261127/F01_1', 'F02': '20261127/F02_2',
              'M03': '20261128/M03_1', 'M04': '20261128/M04_1', 'F03': '20261128/F03_2', 'F04': '20261128/F04_1',
              'M05': '20261206/M05_1', 'M06': '20261206/M06_1', 'F05': '20261206/F05_2', 'F06': '20261206/F06_2'}   # 受付デスクが候補から選んだ1枚（12/6 の4人を足した）
TRYCHECK_FILE = os.path.join(COST_DIR, 'TRYCHECK_REQUEST')   # 2026-11-28：着せた写真の検品だけをする頼み。中身は tryon の日付のフォルダ名（例 20261127）
CHECK_ITEMS = ('text_logo', 'print_pattern', 'color', 'sleeve_length', 'neckline_collar', 'buttons_pockets', 'garment_type', 'no_added_details',
               'silhouette_width', 'length')   # 2026-12-07：太さ・丈を足した（12/6 ズボン K11308 が実物より細く描かれたため）
TRYON_PER_IMAGE_YEN = 40.0
TRYON_MAX = 12                  # 1回の試しで作る上限
MANNEQUIN_OFF_FILE = os.path.join(COST_DIR, 'MANNEQUIN_OFF')   # これがあれば、マネキン画像を作らない・Batch で頼まない（2026-11-12 龍さん決定）
SITE = 'https://kobanzame-kawagoe.com'
JST = datetime.timezone(datetime.timedelta(hours=9))

PHOTO_V2_FROM = os.environ.get('PHOTO_V2_FROM', '2026-10-09')   # この日以降に公開された商品だけ
MAX_PER_RUN = int(os.environ.get('PHOTO_V2_MAX', '5'))           # 1回に処理する商品の上限（時間・費用の暴走防止）
TEXT_MODEL = 'gemini-2.5-flash'
IMAGE_MODEL = 'gemini-3.1-flash-lite-image'   # 2026-11-09 Nano Banana 2 Lite（画像の型で一番安い・1K だけ）
OLD_IMAGE_MODEL = 'gemini-2.5-flash-image'    # 2027-03-15 に終わる予定の型。見本の比べ用と、昔の台帳の行の料金用に残す
PRO_IMAGE_MODEL = 'gemini-3-pro-image'        # 2026-11-27 固定モデルづくり用（Nano Banana Pro・Stable）。人を1回だけ作るので一番上の型

# ---- お金のルール（円・推定）。料金が変わったらここを直す ----
USD_JPY = 150.0                       # 為替（推定・固定）
PRICE = {                             # 100万トークンあたりのドル（Google公表の料金。2026-11-09 に公式の料金ページで確かめた値）
    TEXT_MODEL: {'in': 0.30, 'out': 2.50, 'text_out': 2.50},
    OLD_IMAGE_MODEL: {'in': 0.30, 'out': 30.0, 'text_out': 2.50},   # 画像1枚の出力＝約1,290トークン＝0.039ドル＝約5.8円
    IMAGE_MODEL: {'in': 0.25, 'out': 30.0, 'text_out': 1.50},       # 1K の画像1枚＝1,120トークン＝0.0336ドル＝約5.0円。文字と考えた分は 1.50
    PRO_IMAGE_MODEL: {'in': 2.0, 'out': 120.0, 'text_out': 12.0},   # 2026-11-27 推定（1K 画像1枚＝約20円の見込み）。初回の台帳の実測で直す
}
IMAGE_OUT_TOKENS = {OLD_IMAGE_MODEL: 1290, IMAGE_MODEL: 1120, PRO_IMAGE_MODEL: 1120}   # 画像1枚の出力トークン（見込みの計算用）
BATCH_RATE = 0.5                      # Batch（まとめて頼む）は入力も出力も半額（公式の料金ページの Batch の表）
STOP_PER_IMAGE_YEN = 15.0             # 画像1枚を作るのにこれを超えたら止める（ふだんは約2.5円・見本だけ約5〜6円）
MONTH_CAP_YEN = 1200.0                # この処理の1か月の上限（Googleの上限1,500円の内側。21番・ジャンル判定の分を残す）。2026-12-13 龍さん OK：12月だけ 1,000→1,200円（このブランチの中だけ）

BG = (243, 241, 236)                  # サイト共通の背景色（オフホワイト）
BG_LIGHT_ITEM = (226, 222, 214)       # 2026-10-22 龍さんA：白・生成りの服は、この少し濃いグレージュの背景にする（服のふちが溶けないように）
WHITE_ITEM_L = 185                    # 服の明るさ（0〜255・中央値）がこれ以上なら「白い服」とみなす（10/22 実測：白Tシャツ K10153 が197〜199・ストライプ K10990 が166 → 185）
MAX_BRIGHTEN = 5.0                    # 背景が透けて服が明るくなった量（平均・0〜255）がこれ以上なら白飛びとみなし、元の写真のまま使う
CANVAS = (1200, 1500)                 # 4:5
FIT_H, FIT_W = 0.64, 0.62             # 本物の写真：服が占める高さ・幅の上限（2026-10-14 龍さん決定A：寄りすぎなので 0.80/0.78 から下げて余白を広く）
MANNEQUIN_H = 0.86                    # マネキン：頭から足までをキャンバスの高さの86%に固定（＝商品どうしで縮尺が揃う）
FONT = '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'

BODY = {  # マネキンの寸法（床からの高さ cm）
    'men': dict(label='身長175cm・胸囲90cm', height=175, chest=90, shoulder=42, hps=144, waist=106, crotch=82, knee=48),
    'women': dict(label='身長165cm・バスト83cm', height=165, chest=83, shoulder=38, hps=135, waist=102, crotch=76, knee=45),
}
CLOTHES = ('outer', 'tops', 'bottoms', 'dress')   # マネキンに着せるジャンル（靴・アクセ・小物は着せない）

LOG_LINES = []


def log(m):
    print(m, flush=True)
    LOG_LINES.append(str(m))


def now_jst():
    return datetime.datetime.now(JST)


def mannequin_off():
    """マネキン画像を「作らない」か（Batch で頼むのも止める）。既定は OFF＝作らない（2026-11-12 龍さん決定）。
    止める理由：マネキン画像は「全体の8割が成功なら続ける・届かなければ止める」。実績 OK6・NG15・確認待ち6（成功 約29%）で8割に届かないため停止。機能のコードは消さずに残す。
    OFF（作らない）になる条件（どれか1つでも当てはまればOFF）：
      ① data/ai_cost/MANNEQUIN_OFF というファイルがある（←いまはこれを置いている＝既定OFF）
      ② 環境変数 PHOTO_V2_MANNEQUIN=0
      ③ 環境変数 PHOTO_V2_NO_MANNEQUIN=1（前からあるスイッチ）
    また作る（再開）には：①のファイル data/ai_cost/MANNEQUIN_OFF を消す（②③の環境変数を付けているならそれも外す）。
    このスイッチは背景を揃える処理（make_v2）など、マネキン以外の写真の処理は止めない。"""
    if os.environ.get('PHOTO_V2_MANNEQUIN') == '0':
        return True
    if os.environ.get('PHOTO_V2_NO_MANNEQUIN') == '1':
        return True
    if os.path.exists(MANNEQUIN_OFF_FILE):
        return True
    return False


# ===== お金の台帳 ===================================================================

class Budget:
    HEADER = ['日時', '品番', '処理', 'モデル', '入力トークン', '出力トークン', '概算円', '作った画像']

    def __init__(self, products=None):
        os.makedirs(COST_DIR, exist_ok=True)
        if not os.path.exists(COST_CSV):
            with open(COST_CSV, 'w', newline='', encoding='utf-8') as f:
                csv.writer(f).writerow(self.HEADER)
        self.month = now_jst().strftime('%Y-%m')
        self.spent = 0.0
        # まとめて頼んで、まだ受け取っていない分（料金は受け取った時に台帳へ）は、上限の計算では使ったものとして数える
        self.reserved = image_yen_estimate(IMAGE_MODEL, batch=True) * len(waiting_products(products or []))
        with open(COST_CSV, encoding='utf-8') as f:
            for r in csv.DictReader(f):
                if str(r.get('日時', '')).startswith(self.month):
                    try:
                        self.spent += float(r.get('概算円') or 0)
                    except ValueError:
                        log(f'台帳の読めない行を飛ばしました：{r}')

    @staticmethod
    def yen(model, usage, batch=False):
        p = PRICE.get(model, PRICE[OLD_IMAGE_MODEL])   # 知らないモデルは高い方で数える
        i = usage.get('promptTokenCount', 0) or 0
        cand = usage.get('candidatesTokenCount', 0) or 0
        think = usage.get('thoughtsTokenCount', 0) or 0
        o = cand + think
        # 2026-11-09：出力の内訳（画像／文字）が返ってくる時は、画像の分だけ画像の料金、文字と考えた分は文字の料金で数える
        # （1回目の見本で、新しい型の考えた分を画像の料金で数えて1枚 約6.6〜7.0円と高く出たため）。内訳が無い時は今まで通り高い方で
        img = sum((d.get('tokenCount') or 0) for d in (usage.get('candidatesTokensDetails') or []) if d.get('modality') == 'IMAGE')
        cost = (i * p['in'] + img * p['out'] + (o - img) * p['text_out']) if img else (i * p['in'] + o * p['out'])
        return i, o, cost / 1e6 * USD_JPY * (BATCH_RATE if batch else 1.0)

    def record(self, sku, kind, model, res, images=0, batch=False):
        i, o, y = self.yen(model, (res or {}).get('usageMetadata') or {}, batch)
        self.spent += y
        with open(COST_CSV, 'a', newline='', encoding='utf-8') as f:
            csv.writer(f).writerow([now_jst().strftime('%Y-%m-%d %H:%M'), sku, kind, model, i, o, f'{y:.2f}', images])
        return y

    def note(self, sku, kind, model, images=0):
        """お金のかからない記録の1行（着用画像の結果：どちらの型で作ったか・検品の結果）。概算円は 0"""
        with open(COST_CSV, 'a', newline='', encoding='utf-8') as f:
            csv.writer(f).writerow([now_jst().strftime('%Y-%m-%d %H:%M'), sku, kind, model, 0, 0, '0.00', images])

    def can_spend(self, est):
        return self.spent + self.reserved + est <= MONTH_CAP_YEN

    @staticmethod
    def stop(reason):
        os.makedirs(COST_DIR, exist_ok=True)
        with open(STOP_FILE, 'w', encoding='utf-8') as f:
            f.write(f'{now_jst():%Y-%m-%d %H:%M} 停止：{reason}\n確認して問題なければ、このファイルを消すと再開します。\n')
        log(f'⛔ 停止：{reason}（data/ai_cost/STOP を作りました）')


# ===== Gemini =====================================================================

def gemini_logged(budget, sku, kind, model, parts, gen, images=0):
    """Gemini を呼び、成功も失敗も台帳に1行残す（時間切れは料金が分からないので、画像なら1枚分を見込みで数える）"""
    try:
        res = gemini(model, parts, gen)
    except Exception as e:
        est = 0.0 if model == TEXT_MODEL else image_yen_estimate(model)
        budget.spent += est
        with open(COST_CSV, 'a', newline='', encoding='utf-8') as f:
            csv.writer(f).writerow([now_jst().strftime('%Y-%m-%d %H:%M'), sku, kind + '（失敗・料金不明）', model, '', '', f'{est:.2f}', 0])
        raise
    y = budget.record(sku, kind, model, res, images)
    if kind.startswith('見本'):   # 見本の時は、料金の内訳（トークン）もログに残す（PR に実測を書くため）
        log(f'  {sku} {kind} 使ったトークン：{json.dumps(res.get("usageMetadata") or {}, ensure_ascii=False)[:400]}')
    return res, y


TYPICAL_USAGE = {   # 画像1枚の典型の使い方（2026-11-09 見本の実測）
    OLD_IMAGE_MODEL: {'promptTokenCount': 614, 'candidatesTokenCount': 1290,
                      'candidatesTokensDetails': [{'modality': 'IMAGE', 'tokenCount': 1290}]},
    IMAGE_MODEL: {'promptTokenCount': 1476, 'candidatesTokenCount': 1600,     # 新しい型は写真の入力が1,120トークン・文字の出力が400〜470
                  'candidatesTokensDetails': [{'modality': 'IMAGE', 'tokenCount': 1120}]},
}


def image_yen_estimate(model, batch=False):
    """画像1枚の見込みの円（見本の実測から・少し多めに）"""
    u = TYPICAL_USAGE.get(model) or {'promptTokenCount': 600, 'candidatesTokenCount': IMAGE_OUT_TOKENS.get(model, 1290)}
    return Budget.yen(model, u, batch)[2]


API = 'https://generativelanguage.googleapis.com/v1beta'


def gemini_http(path, body=None, timeout=180):
    """Gemini の REST を呼ぶ（body が無ければ GET）。HTTP の失敗は本文の先頭つきで RuntimeError にする"""
    req = urllib.request.Request(f'{API}/{path}', data=json.dumps(body).encode() if body is not None else None,
                                 method='POST' if body is not None else 'GET',
                                 headers={'Content-Type': 'application/json', 'x-goog-api-key': os.environ['GEMINI_API_KEY']})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f'Gemini HTTP {e.code}：{e.read().decode(errors="replace")[:400]}')


def gemini(model, parts, gen):
    return gemini_http(f'models/{model}:generateContent', {'contents': [{'parts': parts}], 'generationConfig': gen})


def img_part(im, q=88):
    b = io.BytesIO(); im.convert('RGB').save(b, 'JPEG', quality=q)
    return {'inline_data': {'mime_type': 'image/jpeg', 'data': base64.b64encode(b.getvalue()).decode()}}


def text_of(res):
    c = (res.get('candidates') or [{}])[0]
    return ''.join(p.get('text', '') for p in (c.get('content') or {}).get('parts', []))


def json_of(res):
    raw = re.sub(r'^```(?:json)?|```$', '', text_of(res).strip(), flags=re.M).strip()
    return json.loads(raw)


def pick_full_shots(images, sku, budget):
    """写真の中から「服の全体が写った正面・背面」を選ぶ"""
    parts = []
    for i, im in enumerate(images[:16]):
        small = im.copy(); small.thumbnail((512, 512))
        parts += [{'text': f'写真{i}番'}, img_part(small, 80)]
    parts.append({'text': '古着の商品写真です。服の「全体」が写っている正面の写真と背面の写真を1枚ずつ選んでください。'
                          '寄りの細部・タグ・ダメージのアップは選ばない。無ければ -1。'
                          'JSONだけ：{"front":番号,"back":番号}'})
    res, _ = gemini_logged(budget, sku, '写真選び', TEXT_MODEL, parts,
                           {'temperature': 0, 'responseMimeType': 'application/json', 'maxOutputTokens': 100,
                            'thinkingConfig': {'thinkingBudget': 0}})
    try:
        j = json_of(res)
        if isinstance(j, list):
            j = j[0] if j else {}
        return check_picks(j.get('front', -1), j.get('back', -1), len(images[:16]))
    except Exception as e:
        raise RuntimeError(f'写真選びの返事が読めない：{text_of(res)[:200]}') from e


def check_picks(front, back, n):
    """AIが選んだ番号が写真の枚数の範囲内か確かめる。正面と背面が同じなら背面は無し（純粋関数・テスト対象）"""
    def ok(v):
        try:
            v = int(v)
        except (TypeError, ValueError):
            return -1
        return v if 0 <= v < n else -1
    f, b = ok(front), ok(back)
    if b == f:
        b = -1
    return f, b


def find_box(j):
    """返事のどこかにある [y0,x0,y1,x1]（0〜1000の数4つ）を探す（純粋関数・テスト対象）"""
    if isinstance(j, dict):
        for k in ('box_2d', 'box', 'bbox', 'bounding_box'):
            if k in j:
                r = find_box(j[k])
                if r:
                    return r
        for v in j.values():
            r = find_box(v)
            if r:
                return r
    elif isinstance(j, list):
        if len(j) == 4 and all(isinstance(v, (int, float)) for v in j):
            y0, x0, y1, x1 = j
            if 0 <= y0 < y1 <= 1000 and 0 <= x0 < x1 <= 1000:
                return [float(v) for v in j]
            return None
        for v in j:
            r = find_box(v)
            if r:
                return r
    return None


def garment_box(im, sku, budget, pad=0.015):
    """Gemini に「売り物の服だけ」を囲む箱を出してもらう（輪郭マスクは返事が壊れやすいので使わない・2026-10-08 試験）"""
    import numpy as np
    small = im.copy(); small.thumbnail((1024, 1024))
    prompt = ('Detect the single garment for sale in this photo (the clothing item only). '
              'The box must cover the whole garment from its top edge (shoulders/collar/waistband) to its hem and both sides, '
              'but exclude hangers, hooks, wall decorations, horns, shelves and mannequin stands as much as possible. '
              'Answer JSON only: {"box_2d":[y0,x0,y1,x1]} normalized to 0-1000.')
    box4 = None
    for attempt in range(2):   # 返事の形が崩れることがある（2026-10-09：box_2d 以外の名前で返ってきた）ので1回だけやり直す
        res, _ = gemini_logged(budget, sku, '服の箱', TEXT_MODEL, [img_part(small), {'text': prompt}],
                               {'temperature': 0, 'responseMimeType': 'application/json', 'maxOutputTokens': 200,
                                'thinkingConfig': {'thinkingBudget': 0}})
        try:
            box4 = find_box(json_of(res))
        except Exception:
            box4 = None
        if box4:
            break
        log(f'  服の箱の返事が読めない（{attempt + 1}回目）：{text_of(res)[:120]}')
    if not box4:
        raise RuntimeError('服の箱が返ってきません')
    y0, x0, y1, x1 = [v / 1000 for v in box4]
    W, H = im.size
    box = np.zeros((H, W), dtype=bool)
    box[max(0, int((y0 - pad) * H)):min(H, int((y1 + pad) * H)), max(0, int((x0 - pad) * W)):min(W, int((x1 + pad) * W))] = True
    return box


# ===== 切り抜き（服の画素は元のまま。透明度だけを決める） =====================

_S = {}


def _session(name):
    from rembg import new_session
    if name not in _S:
        _S[name] = new_session(name)
    return _S[name]


def edge_alpha(im):
    import numpy as np
    from rembg import remove
    return np.array(remove(im, session=_session('isnet-general-use')).split()[-1]).astype(float) / 255


def cloth_mask(im):
    """服だけを見分けるモデル（ハンガー・壁の飾りは服と見なさない）。上下・全身の3枚を重ねる"""
    import numpy as np
    from PIL import ImageChops
    from rembg import remove
    m = remove(im, session=_session('u2net_cloth_seg'), only_mask=True).convert('L')
    h = im.height
    parts = [m.crop((0, k * h, m.width, (k + 1) * h)) for k in range(max(1, m.height // h))]
    out = parts[0]
    for p in parts[1:]:
        out = ImageChops.lighter(out, p)
    return np.array(out.resize(im.size)) > 100


def cutout(im, sku, budget, pad=0.015):
    """箱（Gemini）∩ 服の形（cloth_seg）× 輪郭（isnet）＝ 服だけの透明度"""
    import numpy as np
    from PIL import Image, ImageFilter
    from scipy import ndimage as ndi
    box = garment_box(im, sku, budget, pad)
    reg = ndi.binary_closing(cloth_mask(im) & box, iterations=6)
    if reg.sum() < 0.03 * box.sum():          # 服の形が取れない時は箱だけで（ハンガーが少し残ることがある）
        reg = box
    reg = ndi.binary_fill_holes(reg)
    lab, k = ndi.label(reg)
    if k == 0:
        raise RuntimeError('服の範囲が空です')
    reg = lab == (np.argmax(ndi.sum(reg, lab, range(1, k + 1))) + 1)
    reg = ndi.binary_dilation(ndi.binary_fill_holes(reg), iterations=4)
    soft = np.array(Image.fromarray((reg * 255).astype('uint8')).filter(ImageFilter.GaussianBlur(2))) / 255
    a = np.clip(edge_alpha(im) * soft, 0, 1)
    # 2026-10-21 龍さん「白くなりすぎ」：輪郭のモデルが服の内側を半透明と判定すると、背景のオフホワイトが透けて服が白っぽくなる。
    # 服の内側（輪郭から12画素以上内側）は透明度をなくす（元の写真の色のまま）。
    core = ndi.binary_erosion(reg, iterations=12)
    # 2026-10-21 22:1x：服と背景が同じような灰色だと、内側に完全な透明（穴）が残った（K11314）。内側は全部不透明にする
    a = np.where(core, 1.0, a)
    if a.sum() < 0.05 * a.size:
        raise RuntimeError('切り抜いた服が小さすぎます（失敗の可能性）')
    rgba = im.convert('RGBA'); rgba.putalpha(Image.fromarray((a * 255).astype('uint8')))
    return rgba


def tone_check(rgba):
    """2026-10-22 龍さんA：AIを使わない数字の検査（無料・毎回同じ答え）。
    ①服の内側で、背景が透けて元の写真より明るくなった量（平均）＝ brighten
    ②服の明るさ（中央値）＝ garment_l（白い服かどうか）
    服の画素は元の写真のまま使うので、明るさが変わるのは「透けた分」だけ。だからこの差＝白飛びの量になる"""
    import numpy as np
    from scipy import ndimage as ndi
    arr = np.asarray(rgba).astype(float)
    a = arr[..., 3] / 255
    lum = arr[..., 0] * 0.299 + arr[..., 1] * 0.587 + arr[..., 2] * 0.114
    region = ndi.binary_fill_holes(a > 0.05)            # 服の範囲（半透明の所も含む）
    inner = ndi.binary_erosion(region, iterations=6)    # ふち（もともと半透明でよい所）を除いた内側
    if inner.sum() < 1000:
        inner = region
    bg_l = BG[0] * 0.299 + BG[1] * 0.587 + BG[2] * 0.114
    brighten = float(np.mean((1 - a[inner]) * np.clip(bg_l - lum[inner], 0, None))) if inner.any() else 0.0
    garment_l = float(np.median(lum[inner])) if inner.any() else 0.0
    return round(brighten, 1), round(garment_l, 1)


def make_v2(im, sku, budget, rejected_path=None):
    """切り抜き → 数字の検査 → 置く → AIの仕上がり確認。だめなら RuntimeError（元の写真のまま使う）。
    2026-10-22：「裾・袖が切れる」で不合格なら、服の箱を広げて（余白1.5%→6%）1回だけやり直す。
    不合格の画像は rejected_path に残す（サイトには使わない・あとで目で確かめる用）
    戻り値：(画像, 検査の記録)"""
    try:
        return _make_v2(im, sku, budget, 0.015, rejected_path)
    except RuntimeError as e:
        if '切' not in str(e) and '欠' not in str(e):
            raise
        log(f'  {sku}: 「{e}」→ 服の箱を広げてもう1回')
        out, info = _make_v2(im, sku, budget, 0.06, rejected_path)
        info['pad'] = 0.06
        return out, info


def _make_v2(im, sku, budget, pad, rejected_path):
    rgba = cutout(im, sku, budget, pad)
    brighten, garment_l = tone_check(rgba)
    info = {'brighten': brighten, 'garment_l': garment_l}
    if brighten >= MAX_BRIGHTEN:
        raise RuntimeError(f'数字の検査で不合格：背景が透けて明るくなった量 {brighten}（{MAX_BRIGHTEN}以上）＝白飛び')
    white = garment_l >= WHITE_ITEM_L
    info['bg'] = 'light_item' if white else 'normal'
    out = place(rgba, FIT_H, FIT_W, bg=BG_LIGHT_ITEM if white else None)
    ok, why = quality_ok(out, sku, budget)
    if not ok:
        if rejected_path:
            try:
                out.save(rejected_path, quality=80, optimize=True)
            except Exception as e2:
                log(f'  不合格の画像を残せない：{e2!r}')
        raise RuntimeError(f'仕上がり確認で不合格：{why}')
    return out, info


def quality_ok(img, sku, budget):
    """できた画像をAIに見せて、服以外の物（壁の飾り・角・棚・切れ端）が残っていないか、服が欠けていないかを確かめる。
    ダメなら元の写真のまま使う（本物の写真は確認なしで自動公開するので、その安全装置）。ハンガーは残っていてよい"""
    small = img.copy(); small.thumbnail((768, 768))
    prompt = ('This is an automatically cut-out product photo of a garment on a plain off-white background. '
              'Check two things: (1) Is any leftover object other than the garment visible, such as wall decorations, horns, '
              'plaques, shelves, wall pieces, floor, or blotches of the old background? A clothes hanger is acceptable. '
              '(2) Is any part of the garment visibly cut off or missing (holes, chopped hem or sleeve)? '
              'Answer JSON only: {"clean": true or false, "problem": "short reason in Japanese or empty"}')
    res, _ = gemini_logged(budget, sku, '仕上がり確認', TEXT_MODEL, [img_part(small), {'text': prompt}],
                           {'temperature': 0, 'responseMimeType': 'application/json', 'maxOutputTokens': 120,
                            'thinkingConfig': {'thinkingBudget': 0}})
    try:
        j = json_of(res)
    except Exception:
        return False, f'確認の返事が読めない：{text_of(res)[:80]}'
    if isinstance(j, list):
        j = j[0] if j else {}
    return bool(j.get('clean')), str(j.get('problem', ''))[:100]


def place(rgba, fit_h, fit_w, shadow=True, bg=None):
    """切り抜いた物を、同じ大きさ・同じ余白でキャンバスの真ん中に置く"""
    from PIL import Image, ImageFilter
    obj = rgba.crop(rgba.getbbox())
    s = min(CANVAS[1] * fit_h / obj.height, CANVAS[0] * fit_w / obj.width)
    obj = obj.resize((max(1, int(obj.width * s)), max(1, int(obj.height * s))), Image.LANCZOS)
    canvas = Image.new('RGBA', CANVAS, (bg or BG) + (255,))
    x, y = (CANVAS[0] - obj.width) // 2, (CANVAS[1] - obj.height) // 2
    if shadow:
        sh = Image.new('RGBA', obj.size, (60, 50, 40, 0)); sh.putalpha(obj.split()[-1].point(lambda v: int(v * 0.16)))
        canvas.alpha_composite(sh.filter(ImageFilter.GaussianBlur(14)), (x + 10, y + 16))
    canvas.alpha_composite(obj, (x, y))
    return canvas.convert('RGB')


# ===== マネキン着用イメージ ==========================================================

def parse_measures(p):
    size = ''
    for row in p.get('spec', []):
        if len(row) >= 2 and row[0] == 'サイズ':
            size = row[1]
    # 書き方がいろいろ（「身幅50cm・着丈57cm」「肩幅37／身幅49.5／着丈125cm」「平置き：ウエスト36／総丈78cm」）なので、cm は無くてもよい
    return {k: float(v) for k, v in re.findall(r'(肩幅|身幅|着丈|袖丈|裄丈|ウエスト|股下|総丈|ヒップ|わたり|裾幅|すそ幅)\s*[:：]?\s*([\d]+(?:\.\d+)?)', size)}


def body_for(p):
    return BODY['women'] if p.get('genre') == 'dress' or 'レディース' in p.get('category', '') else BODY['men']


def fit_text(p, b, m):
    """実寸 → 「マネキンのどこまで来るか」の文章（AIへの指示）"""
    lines = [f'Mannequin size: height {b["height"]} cm, chest circumference {b["chest"]} cm, shoulder width {b["shoulder"]} cm. '
             f'Landmarks measured from the floor: shoulder/neck point {b["hps"]} cm, waist {b["waist"]} cm, crotch {b["crotch"]} cm, knee {b["knee"]} cm.']
    g = p.get('genre')
    length = m.get('着丈') or m.get('総丈')
    if g in ('outer', 'tops', 'dress') and length:
        hem = b['hps'] - length
        where = ('above the waist' if hem > b['waist'] else 'between waist and crotch' if hem > b['crotch']
                 else 'between crotch and knee' if hem > b['knee'] else 'below the knee')
        lines.append(f'The garment length is {length:.0f} cm, so its hem must end about {hem:.0f} cm above the floor ({where}).')
    if '身幅' in m:
        ease = m['身幅'] * 2 - b['chest']
        fit = 'tight' if ease < 4 else 'regular' if ease < 14 else 'loose' if ease < 26 else 'very oversized'
        lines.append(f'Chest width laid flat is {m["身幅"]:.0f} cm (circumference about {m["身幅"]*2:.0f} cm vs mannequin {b["chest"]} cm): a {fit} fit.')
    if '肩幅' in m:
        d = m['肩幅'] - b['shoulder']
        lines.append(f'Shoulder width is {m["肩幅"]:.0f} cm vs mannequin {b["shoulder"]} cm: shoulder seams sit '
                     + ('inside the mannequin shoulder line.' if d < -2 else 'on the shoulder line.' if d <= 3 else 'dropped below the shoulder.'))
    if '袖丈' in m:
        lines.append(f'Sleeve length is {m["袖丈"]:.0f} cm from the shoulder seam.')
    if g == 'bottoms' and '総丈' in m and '股下' not in m:
        lines.append(f'Total length is {m["総丈"]:.0f} cm from the waistband, so the hem ends about {b["waist"]-m["総丈"]:.0f} cm above the floor.')
    if g == 'bottoms' and '股下' in m:
        lines.append(f'Inseam is {m["股下"]:.0f} cm, so the hem ends about {b["crotch"]-m["股下"]:.0f} cm above the floor.')
    return ' '.join(lines)


def mannequin_prompt(p, b, m):
    return ('This photo shows a vintage garment for sale. Create a new product photo of EXACTLY this same garment worn by '
              'a plain matte white full-body mannequin without facial features, standing straight, front view. '
              'Show the whole mannequin from head to feet. Keep the garment identical: same color, pattern, print, logos, tags, '
              'buttons (same number), stitching, fabric texture, fading, wear and proportions. Do not add, remove or redesign '
              'anything on it. Do not add other clothes except plain white simple trousers if the item is a top, no accessories, '
              'no people, no text. Plain flat off-white background (#F3F1EC), soft even studio light. '
              # 2026-10-14 追加：K11265 で汚れが消え・値札が描かれ・脚が短くなったため
              'Keep every stain, paint mark, scratch, crack and other damage exactly where it is on the original; never clean or repair it. '
              'Do not draw price tags, paper tags, labels hanging from the garment, or hangers. '
              'The mannequin must have realistic adult proportions: legs are about half of the total height, crotch at about 47% of the height from the floor. '
              + fit_text(p, b, m))


MANNEQUIN_GEN = {'responseModalities': ['IMAGE', 'TEXT']}   # 新しい型は 1K だけなので大きさの指定はしない（既定が 1K）


def front_part(front):
    """元の写真（長い辺を2048画素まで・まとめて頼む時の大きさの上限20MBに余裕を持たせる）"""
    small = front.copy(); small.thumbnail((2048, 2048))
    return img_part(small)


def image_from_response(res):
    """Gemini の返事から画像を1枚取り出す。無ければ理由つきで RuntimeError（純粋関数に近い・テスト対象）"""
    from PIL import Image
    for part in ((res.get('candidates') or [{}])[0].get('content') or {}).get('parts', []):
        d = part.get('inlineData') or part.get('inline_data')
        if d and d.get('data'):
            return Image.open(io.BytesIO(base64.b64decode(d['data']))).convert('RGB')
    c = (res.get('candidates') or [{}])[0]
    raise RuntimeError(f'マネキン画像が返ってきません finish={c.get("finishReason")} {json.dumps(res.get("promptFeedback", {}))[:200]} {text_of(res)[:120]}')


def mannequin_image(p, front, b, m, budget, model=IMAGE_MODEL, kind='マネキン画像'):
    """その場で1枚作る（見本づくり用。ふだんのマネキン画像は Batch で頼む）"""
    res, y = gemini_logged(budget, p['sku'], kind, model, [front_part(front), {'text': mannequin_prompt(p, b, m)}],
                           MANNEQUIN_GEN, images=1)
    if y > STOP_PER_IMAGE_YEN:
        Budget.stop(f'{p["sku"]} のマネキン画像1枚が {y:.1f}円（上限 {STOP_PER_IMAGE_YEN:.0f}円）')
    return image_from_response(res)


def finish_mannequin(raw, b):
    """AIの画像 → 背景をそろえて置き、下に「AI作成」の一文を入れる"""
    from PIL import Image
    rgba = raw.convert('RGBA'); rgba.putalpha(Image.fromarray((edge_alpha(raw) * 255).astype('uint8')))
    return caption(place(rgba, MANNEQUIN_H, 0.9, shadow=False),
                   f'{b["label"]}のマネキン着用イメージ（AI作成／サイズ感は実寸からの推定）')


# ===== マネキン画像を Batch（まとめて・半額）で頼む／受け取る（2026-11-09） ==================

BATCH_MAX = 20                         # 1回にまとめて頼む上限（1件 約0.5MB なので 20MB に余裕あり）
BATCH_WAIT_STATES = ('PENDING', 'RUNNING', 'UNSPECIFIED', '')


def waiting_products(products):
    """頼む前（queued）と、頼んで受け取る前（batch）の商品"""
    return [p for p in products if (p.get('photo_v2') or {}).get('mannequin') in ('queued', 'batch')]


def batch_state(st):
    """Batch の状態を短い言葉に（JOB_STATE_SUCCEEDED / BATCH_STATE_SUCCEEDED → SUCCEEDED）。done=false なら RUNNING（純粋関数・テスト対象）"""
    s = str((st.get('metadata') or {}).get('state') or st.get('state') or '')
    s = s.split('_STATE_')[-1] if '_STATE_' in s else s
    if not s and st.get('done') is False:
        return 'RUNNING'
    return s


def inlined_responses(st):
    """終わった Batch から、1件ずつの返事の一覧を取り出す（置き場所が2通りあるので両方見る・純粋関数・テスト対象）"""
    for holder in (st.get('response') or {}, (st.get('metadata') or {}).get('output') or {}, st.get('dest') or {}, st.get('output') or {}):
        ir = holder.get('inlinedResponses')
        if isinstance(ir, dict):
            ir = ir.get('inlinedResponses')
        if isinstance(ir, list):
            return ir
    return []


def batch_body(items, stamp):
    """items＝[(key, request)] → batchGenerateContent に送る本文（純粋関数・テスト対象）"""
    return {'batch': {'display_name': f'kobanzame-mannequin-{stamp}',
                      'input_config': {'requests': {'requests': [{'request': r, 'metadata': {'key': k}} for k, r in items]}}}}


def mark_queued(v, p, b, m):
    """マネキン画像を「頼む予定」にする（この回の最後にまとめて頼む）"""
    v.update({'mannequin': 'queued', 'mannequin_body': b['label'], 'measures': m})
    v.pop('mannequin_url', None)      # 前の画像（NG になった物など）は使わない
    v.pop('mannequin_error', None)


def submit_batch(products, budget):
    """queued の商品をまとめて1つの Batch で頼む。成功→ batch（名前と鍵を残す）、失敗→ error。頼んだ数を返す"""
    if mannequin_off():               # マネキンOFF（2026-11-12 龍さん）＝ Batch で頼まない
        return 0
    queued = [p for p in products if (p.get('photo_v2') or {}).get('mannequin') == 'queued'][:BATCH_MAX]
    if not queued:
        return 0
    stamp = now_jst().strftime('%Y%m%d-%H%M')
    items, ok = [], []
    for p in queued:
        v = p['photo_v2']
        try:
            src = p.get('images_orig') or p['images']
            fi = v.get('front_i', 0)
            front = load_image(src[fi] if isinstance(fi, int) and 0 <= fi < len(src) else src[0])
            b, m = body_for(p), parse_measures(p)
            items.append((f'{p["sku"]}-{stamp}', {'contents': [{'parts': [front_part(front), {'text': mannequin_prompt(p, b, m)}]}],
                                                   'generationConfig': MANNEQUIN_GEN}))
            ok.append(p)
        except Exception as e:
            v.update({'mannequin': 'error', 'mannequin_error': f'頼む前の準備で失敗：{e!r}'[:300]})
            log(f'{p["sku"]}: マネキン画像を頼めません：{e!r}')
    if not items:
        return 0
    try:
        res = gemini_http(f'models/{IMAGE_MODEL}:batchGenerateContent', batch_body(items, stamp), timeout=300)
        name = res.get('name') or (res.get('metadata') or {}).get('name')
        if not name:
            raise RuntimeError(f'Batch の名前が返ってきません：{json.dumps(res)[:200]}')
    except Exception as e:
        for p in ok:
            p['photo_v2'].update({'mannequin': 'error', 'mannequin_error': f'まとめて頼めませんでした：{e!r}'[:300]})
        log(f'マネキン画像をまとめて頼めませんでした（{len(ok)}件・マネキンなしのまま）：{e!r}')
        return 0
    for (key, _), p in zip(items, ok):
        p['photo_v2'].update({'mannequin': 'batch', 'mannequin_batch': name, 'mannequin_key': key,
                              'mannequin_model': IMAGE_MODEL, 'mannequin_asked': now_jst().strftime('%Y-%m-%d %H:%M')})
    log(f'マネキン画像を {len(ok)}件 まとめて頼みました（{name}・結果は次の回の実行で受け取る）')
    return len(ok)


def collect_batches(products, budget):
    """頼んであった Batch の結果を受け取る。終わった分は画像にして確認待ち（pending）へ。料金は1枚ずつ台帳へ。変えた数を返す"""
    if mannequin_off():               # マネキンOFF（2026-11-12 龍さん）＝受け取りもしない（再開したら続きから受け取る）
        n = sum(1 for p in products if (p.get('photo_v2') or {}).get('mannequin') == 'batch')
        if n:
            log(f'マネキンOFF：受け取り待ちの Batch が {n}件 ありますが、OFFの間は受け取りません（MANNEQUIN_OFF を消すと再開します）')
        return 0
    groups = {}
    for p in products:
        v = p.get('photo_v2') or {}
        if v.get('mannequin') == 'batch' and v.get('mannequin_batch'):
            groups.setdefault(v['mannequin_batch'], []).append(p)
    changed = 0
    for name, ps in groups.items():
        try:
            st = gemini_http(name, timeout=120)
        except Exception as e:
            log(f'Batch {name} の様子が読めません（次の回にもう一度）：{e!r}')
            continue
        state = batch_state(st)
        if state in BATCH_WAIT_STATES:
            log(f'Batch {name}：まだ終わっていません（{state or "不明"}・{len(ps)}件）')
            continue
        if state != 'SUCCEEDED':
            for p in ps:
                p['photo_v2'].update({'mannequin': 'error', 'mannequin_error': f'まとめて頼んだ分が {state} で終わりました'})
            log(f'Batch {name}：{state}（{len(ps)}件はマネキンなしのまま）')
            changed += len(ps)
            continue
        by_key = {str((r.get('metadata') or {}).get('key')): r for r in inlined_responses(st)}
        for p in ps:
            v = p['photo_v2']
            r = by_key.get(str(v.get('mannequin_key')))
            changed += 1
            try:
                if not r:
                    raise RuntimeError('結果の一覧にこの品がありません')
                if r.get('error'):
                    raise RuntimeError(f'エラー：{json.dumps(r["error"], ensure_ascii=False)[:200]}')
                res = r.get('response') or {}
                y = budget.record(p['sku'], 'マネキン画像（まとめて）', v.get('mannequin_model') or IMAGE_MODEL, res, images=1, batch=True)
                budget.reserved = max(0.0, budget.reserved - image_yen_estimate(IMAGE_MODEL, batch=True))
                if y > STOP_PER_IMAGE_YEN:
                    Budget.stop(f'{p["sku"]} のマネキン画像1枚が {y:.1f}円（上限 {STOP_PER_IMAGE_YEN:.0f}円）')
                b = body_for(p)
                rel = f'/assets/products/{p["sku"].lower()}'
                od = os.path.join(ROOT, rel.lstrip('/')); os.makedirs(od, exist_ok=True)
                finish_mannequin(image_from_response(res), b).save(os.path.join(od, 'v2_mannequin.jpg'), quality=88, optimize=True)
                for k in ('mannequin_batch', 'mannequin_key', 'mannequin_error'):
                    v.pop(k, None)
                v.update({'mannequin': 'pending', 'mannequin_url': f'{rel}/v2_mannequin.jpg', 'mannequin_body': b['label'],
                          'mannequin_date': now_jst().strftime('%Y-%m-%d')})
                log(f'{p["sku"]}: マネキン画像を受け取りました（確認待ち）')
            except Exception as e:
                v.update({'mannequin': 'error', 'mannequin_error': repr(e)[:300]})
                for k in ('mannequin_batch', 'mannequin_key'):
                    v.pop(k, None)
                log(f'{p["sku"]}: マネキン画像の受け取りで失敗（マネキンなしのまま）：{e!r}')
    return changed


# ===== 見本（新旧の型で2枚ずつ・2026-11-09） ==========================================

def sample_skus(text):
    """SAMPLE_REQUEST の中身から品番を取り出す（K＋5桁・重なりなし・3つまで。純粋関数・テスト対象）"""
    out = []
    for s in re.findall(r'\bK\d{5}\b', text.upper()):
        if s not in out:
            out.append(s)
    return out[:3]


def dump_b64(path, width=8000):
    """ファイルを base64 にして、印つきの行に分けてログに出す（LOG_LINES には入れない）"""
    data = base64.b64encode(open(path, 'rb').read()).decode()
    name = os.path.basename(path)
    chunks = [data[k:k + width] for k in range(0, len(data), width)]
    for n, c in enumerate(chunks):
        print(f'SAMPLE_B64 {name} {n + 1}/{len(chunks)} {c}', flush=True)


def make_samples(products, budget):
    """見本だけを作る（商品データ・サイトの写真は変えない）。新旧の型で2枚ずつ、その場で作る（Batch を待たないので標準の料金）"""
    skus = sample_skus(open(SAMPLE_FILE, encoding='utf-8').read())
    od = os.path.join(SAMPLE_DIR, now_jst().strftime('%Y%m%d')); os.makedirs(od, exist_ok=True)
    lines = [f'マネキン画像の見本（{now_jst():%Y-%m-%d %H:%M}・旧＝{OLD_IMAGE_MODEL}／新＝{IMAGE_MODEL}）']
    for sku in skus:
        p = next((x for x in products if x.get('sku') == sku), None)
        if not p:
            lines.append(f'{sku}：商品データに無い'); continue
        v = p.get('photo_v2') or {}
        src = p.get('images_orig') or p.get('images') or []
        fi = v.get('front_i', 0)
        if not src:
            lines.append(f'{sku}：写真が無い'); continue
        front = load_image(src[fi] if isinstance(fi, int) and 0 <= fi < len(src) else src[0])
        b, m = body_for(p), parse_measures(p)
        for model, tag in ((OLD_IMAGE_MODEL, 'old'), (IMAGE_MODEL, 'new')):
            for n in (1, 2):
                if os.path.exists(STOP_FILE) or not budget.can_spend(STOP_PER_IMAGE_YEN):
                    lines.append(f'{sku} {tag}{n}：お金の上限で作らず'); continue
                before = budget.spent
                try:
                    finish_mannequin(mannequin_image(p, front, b, m, budget, model, f'見本（{"旧" if tag == "old" else "新"}の型）'), b).save(
                        os.path.join(od, f'{sku}_{tag}_{n}.jpg'), quality=88, optimize=True)
                    lines.append(f'{sku}_{tag}_{n}.jpg：{budget.spent - before:.2f}円')
                except Exception as e:
                    lines.append(f'{sku} {tag}{n}：失敗 {e!r}'[:300])
                log(lines[-1])
    with open(os.path.join(od, 'README.txt'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    # main 以外のブランチで動かすと、最後のコミットの段が止まって画像が残らない（2026-11-09 1回目）。
    # 取り出せるように、画像をログにも文字で書き出す（公開リポジトリなのでログは誰でも見られる＝商品写真と同じ扱い）
    for name in sorted(os.listdir(od)):
        if name.endswith('.jpg'):
            dump_b64(os.path.join(od, name))
    os.remove(SAMPLE_FILE)
    log(f'見本を {od} に作りました（SAMPLE_REQUEST は消しました）')


# ===== 固定モデル（着用画像の人）を作る（2026-11-27・龍さん「進めましょう」） ==========================
# 方針：服はAIに描かせない。AIが作るのは人だけで、最初に1回作って固定し、毎回同じ画像を使う（成功29%で止めたマネキンの反省）。
# この段では人の画像を作って見本の置き場に置くだけ。商品データ・サイトは変えない。どれを使うかは受付デスクが画像を見て決める。

MODEL_SPECS = {   # 実在しない大人。顔・髪・体型・姿勢・照明・背景をそろえる
    'M01': ('men', 'a slim man in his late 20s, about 170 cm tall, short dark hair, calm neutral expression'),
    'M02': ('men', 'a man in his early 30s with a solid build, about 180 cm tall, short dark wavy hair, calm neutral expression'),
    'F01': ('women', 'a petite woman in her late 20s, about 155 cm tall, shoulder-length dark hair tied back, calm neutral expression'),
    'F02': ('women', 'a woman in her early 30s with an average build, about 165 cm tall, long dark hair tied back, calm neutral expression'),
    # 2026-11-27 夜：アジア人／西洋人の比べを体型でそろえるための組（M01↔M03・M02↔M04・F01↔F03・F02↔F04）
    'M03': ('men', 'a slim white European man in his late 20s, about 170 cm tall, short brown hair, calm neutral expression'),
    'M04': ('men', 'an East Asian man in his early 30s with a solid build, about 180 cm tall, short black hair, calm neutral expression'),
    'F03': ('women', 'a petite white European woman in her late 20s, about 155 cm tall, shoulder-length brown hair tied back, calm neutral expression'),
    'F04': ('women', 'an East Asian woman in her early 30s with an average build, about 165 cm tall, long black hair tied back, calm neutral expression'),
    # 2026-12-06 龍さん「おじさんおばさんすぎる。もう少しクールに」：20代・古着屋のルックブックの空気感。体の寸法は MODEL_BODY（コーデの寸法合わせ用）
    'M05': ('men', 'a slim Japanese man aged 23, about 172 cm tall, medium-length black hair with a loose center part, sharp features, cool composed expression (not smiling), the look of a model in a Tokyo vintage clothing shop lookbook'),
    'M06': ('men', 'a lean Japanese man aged 26, about 180 cm tall, very short cropped black hair, defined jawline, cool composed expression (not smiling), the look of a model in a Tokyo vintage clothing shop lookbook'),
    'F05': ('women', 'a petite Japanese woman aged 23, about 158 cm tall, chin-length black bob with straight bangs, cool composed expression (not smiling), the look of a model in a Tokyo vintage clothing shop lookbook'),
    'F06': ('women', 'a slender Japanese woman aged 26, about 166 cm tall, long black hair tied in a low sleek ponytail, cool composed expression (not smiling), the look of a model in a Tokyo vintage clothing shop lookbook'),
}
MODEL_V2 = ('M05', 'M06', 'F05', 'F06')   # 元の服＝白T・黒い細身のズボン・黒い靴（コーデの商品が無い所に残っても地味に見えない）
MODEL_BODY = {   # cm。コーデの寸法合わせに使う（仕様書 v1.1 §3-1）
    'M05': {'身長': 172, '肩幅': 44, '胸囲': 88, 'ウエスト': 76, '股下': 78},
    'M06': {'身長': 180, '肩幅': 47, '胸囲': 96, 'ウエスト': 84, '股下': 82},
    'F05': {'身長': 158, '肩幅': 37, '胸囲': 80, 'ウエスト': 62, '股下': 72},
    'F06': {'身長': 166, '肩幅': 39, '胸囲': 84, 'ウエスト': 66, '股下': 76},
}
MODEL_TRIES = 2                 # 1人につき候補を2枚
MODEL_PER_IMAGE_YEN = 40.0      # 固定モデルは1回きりなので、1枚の上限を見本より高くする（ふだんの15円は変えない）
MODEL_GEN = {'responseModalities': ['IMAGE', 'TEXT'], 'imageConfig': {'aspectRatio': '4:5'}}


def model_ids(text):
    """MODEL_REQUEST の中身から作る人を決める（all なら全員・重なりなし。純粋関数・テスト対象）"""
    t = text.upper()
    if re.search(r'\bALL\b', t):
        return list(MODEL_SPECS)
    out = []
    for m in re.findall(r'\b[MF]0[1-8]\b', t):
        if m not in out:
            out.append(m)
    return out


def model_prompt(mid):
    """固定モデルの頼み文（純粋関数・テスト対象）"""
    _, who = MODEL_SPECS[mid]
    r, g, b = BG
    wear = ('Wearing a plain white crew-neck T-shirt, slim plain black trousers and plain black leather shoes. ' if mid in MODEL_V2
            else 'Wearing a plain fitted light-gray crew-neck T-shirt and slim plain light-gray trousers, plain white sneakers. ')
    return (f'Full-body studio photograph of {who}. This is a fictional person; do not resemble any real or famous person. '
            'Head to toe fully in frame with some space above the head and below the feet. Standing straight, facing the camera, '
            'feet shoulder-width apart, arms relaxed and held slightly away from the body so the torso outline is fully visible. '
            + wear +
            'No logos, no text, no jewelry, no tattoos, no bag, no hat. '
            f'Seamless plain off-white background (RGB {r},{g},{b}), soft even front lighting, no strong shadows, '
            'camera at chest height, 50mm lens look, sharp focus, natural skin, photorealistic. '
            'Vertical 4:5 image.')


def make_models(budget):
    """固定モデルの候補を作り、models/YYYYMMDD/ に置く（商品データ・サイトは変えない）"""
    ids = model_ids(open(MODEL_FILE, encoding='utf-8').read())
    od = os.path.join(MODEL_DIR, now_jst().strftime('%Y%m%d')); os.makedirs(od, exist_ok=True)
    lines = [f'固定モデルの候補（{now_jst():%Y-%m-%d %H:%M}・型 {PRO_IMAGE_MODEL}）']
    if not ids:
        lines.append('MODEL_REQUEST に M01・M02・F01・F02 か all が書かれていない')
    for mid in ids:
        for n in range(1, MODEL_TRIES + 1):
            if os.path.exists(STOP_FILE) or not budget.can_spend(MODEL_PER_IMAGE_YEN):
                lines.append(f'{mid}_{n}：お金の上限で作らず'); log(lines[-1]); continue
            before = budget.spent
            try:
                res, y = gemini_logged(budget, mid, '固定モデル', PRO_IMAGE_MODEL, [{'text': model_prompt(mid)}], MODEL_GEN, images=1)
                if y > MODEL_PER_IMAGE_YEN:
                    Budget.stop(f'固定モデル {mid} の1枚が {y:.1f}円（上限 {MODEL_PER_IMAGE_YEN:.0f}円）')
                image_from_response(res).save(os.path.join(od, f'{mid}_{n}.jpg'), quality=90, optimize=True)
                lines.append(f'{mid}_{n}.jpg：{budget.spent - before:.2f}円')
            except Exception as e:
                lines.append(f'{mid}_{n}：失敗 {e!r}'[:300])
            log(lines[-1])
    with open(os.path.join(od, 'README.txt'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n' + '頼み文の例（M01）：' + (model_prompt('M01') if 'M01' in MODEL_SPECS else '') + '\n')
    for name in sorted(os.listdir(od)):   # main 以外で動いた時にも取り出せるよう、ログにも書き出す（見本と同じ）
        if name.endswith('.jpg'):
            dump_b64(os.path.join(od, name))
    os.remove(MODEL_FILE)
    log(f'固定モデルの候補を {od} に作りました（MODEL_REQUEST は消しました）')


# ===== 固定モデルに商品を着せる試し（2026-11-27・龍さん「おけい」） =====================================
# Python で服の写真を切り抜いて重ねるだけでは紙人形のようで着た写真に見えなかった（11/27 手元の試し）。
# そこで上位の型に「同じ人」と「この服」を渡し、服の柄・文字・色・形を変えないように着せてもらう。試しは見本の置き場だけ。

def tryon_requests(text):
    """TRYON_REQUEST の中身 →［(品番, モデル)］（重なりなし・上限 TRYON_MAX・純粋関数・テスト対象）"""
    out = []
    for line in text.splitlines():
        m = re.match(r'\s*(K\d{5})\s+([MF]0[1-8])\b', line.strip(), re.I)
        if m:
            pair = (m.group(1).upper(), m.group(2).upper())
            if pair not in out:
                out.append(pair)
    return out[:TRYON_MAX]


# 2026-12-06 龍さん：ラルフローレンの商品ページの並び（全身の正面・後ろ姿・胸から上）を参考にする。
# TRYON_REQUEST の行の後ろに front／back／bust を書くと、その向きを作る（書かなければ今までどおり front だけ）。
TRYON_POSES = ('front', 'back', 'bust')


def tryon_poses(text):
    """TRYON_REQUEST の中身 → {品番: [向き…]}（書かなければ ['front']・純粋関数・テスト対象）"""
    out = {}
    for line in text.splitlines():
        m = re.match(r'\s*(K\d{5})\s+[MF]0[1-8]\b(.*)', line.strip(), re.I)
        if m:
            poses = [w for w in re.findall(r'[a-z]+', m.group(2).lower()) if w in TRYON_POSES]
            out.setdefault(m.group(1).upper(), list(dict.fromkeys(poses)) or ['front'])
    return out


# 2026-12-06 龍さん：着用画像を1つ下の安い型（IMAGE_MODEL＝マネキン・背景そろえと同じ型）でも作って、上の型と比べる。
# TRYON_REQUEST の行の後ろに cheap と書くと、その行は安い型で作る（書かなければ今までどおり PRO_IMAGE_MODEL）。
# 安い型の行は front だけ・ファイル名は <品番>_<モデル>_cheap.jpg（上の型の絵を上書きしない・検品と掲載の正規表現に当たらない＝サイトに出ない）。
TRYON_CHEAP_MODEL = IMAGE_MODEL
# 安い型は 1K だけなので大きさ（imageSize）は指定しない（MANNEQUIN_GEN と同じ）。縦 4:5 は上の型（MODEL_GEN）と同じに頼む
TRYON_CHEAP_GEN = {'responseModalities': ['IMAGE', 'TEXT'], 'imageConfig': {'aspectRatio': '4:5'}}


def tryon_cheap(text):
    """TRYON_REQUEST の中身 → 安い型で作る（品番, モデル）の集まり（行の後ろに cheap・純粋関数・テスト対象）"""
    out = set()
    for line in text.splitlines():
        m = re.match(r'\s*(K\d{5})\s+([MF]0[1-8])\b(.*)', line.strip(), re.I)
        if m and 'cheap' in re.findall(r'[a-z]+', m.group(3).lower()):
            out.add((m.group(1).upper(), m.group(2).upper()))
    return out


# 2026-12-07：行ごとの作り方。auto（既定）＝安い型→検品→落ちたら上の型で1回／pro＝上の型だけ／cheap＝安い型だけ（作り直さない）
TRYON_TIERS = {'auto': ('cheap', 'pro'), 'pro': ('pro',), 'cheap': ('cheap',)}


def tryon_modes(text):
    """TRYON_REQUEST の中身 → {(品番, モデル): 'auto'|'pro'|'cheap'}（純粋関数・テスト対象）。pro と cheap の両方なら pro"""
    out = {}
    for line in text.splitlines():
        m = re.match(r'\s*(K\d{5})\s+([MF]0[1-8])\b(.*)', line.strip(), re.I)
        if m:
            words = re.findall(r'[a-z]+', m.group(3).lower())
            out.setdefault((m.group(1).upper(), m.group(2).upper()), 'pro' if 'pro' in words else 'cheap' if 'cheap' in words else 'auto')
    return out


def tryon_noref(text):
    """TRYON_REQUEST の中身 → 参照の写真を使わない（品番, モデル）の集まり（行の後ろに noref・純粋関数・テスト対象）"""
    out = set()
    for line in text.splitlines():
        m = re.match(r'\s*(K\d{5})\s+([MF]0[1-8])\b(.*)', line.strip(), re.I)
        if m and 'noref' in re.findall(r'[a-z]+', m.group(3).lower()):
            out.add((m.group(1).upper(), m.group(2).upper()))
    return out


def tryon_run_cap(text):
    """TRYON_REQUEST の「上限 80」「cap 80」→ この回に使ってよい円（無ければ None・純粋関数・テスト対象）。月の上限とは別にこの回だけを止める"""
    m = re.search(r'(?:上限|cap)\s*[:：=]?\s*([0-9]+(?:\.[0-9]+)?)', text, re.I)
    return float(m.group(1)) if m else None


def tryon_try_name(sku, mid, tier):
    """正面の1回の試しのファイル名（純粋関数・テスト対象）：安い型 <品番>_<モデル>_cheap.jpg／上の型 <品番>_<モデル>_pro.jpg。
    検品に合格した絵だけを <品番>_<モデル>.jpg に名前を変える（掲載はこの名前で合格の物だけ）"""
    return f'{sku}_{mid}_{tier}.jpg'


def bottom_width_ok(p):
    """ズボンの太さを決める実寸（わたり幅か裾幅）があるか（純粋関数・テスト対象）。どちらも無ければ作らない（太さを当てずっぽうで描かせない）"""
    return spec_cm(p, 'わたり幅?') is not None or spec_cm(p, '裾幅') is not None


def tryon_out_name(sku, mid, pose, cheap=False):
    """着せた絵のファイル名（純粋関数・テスト対象）。安い型は front だけで <品番>_<モデル>_cheap.jpg"""
    if cheap:
        return f'{sku}_{mid}_cheap.jpg'
    return f'{sku}_{mid}.jpg' if pose == 'front' else f'{sku}_{mid}_{pose}.jpg'


def back_image(p):
    """背面の写真（v2_back）の場所。無ければ None（推測で選ばない・純粋関数・テスト対象）"""
    for u in p.get('images') or []:
        if 'v2_back' in str(u):
            return u
    return None


def front_image(p):
    """正面の写真：v2_front → v2_ で始まらない最初の写真 → 1枚目（12/6 の4人だけで使う。1枚目が背面の商品があるため・純粋関数・テスト対象）"""
    imgs = [str(u) for u in (p.get('images') or [])]
    for u in imgs:
        if 'v2_front' in u:
            return u
    for u in imgs:
        if 'v2_' not in u.rsplit('/', 1)[-1]:
            return u
    return imgs[0] if imgs else None


def tryon_pose_text(pose):
    """向きごとの頼み文の頭（純粋関数）"""
    if pose == 'back':
        return ('Image 2 shows the BACK of the garment. Create a photo of the SAME person from image 1, seen from directly behind '
                '(back view, full body, standing naturally, same background, lighting and camera distance), wearing the garment. '
                'Show the back of the garment exactly as in image 2. ')
    if pose == 'bust':
        return ('Create a close-up photo of the SAME person from image 1, framed from the mid-chest up to the top of the head, '
                'facing the camera, same background and lighting, wearing the garment. Show the collar, neckline, fabric texture '
                'and upper buttons clearly. ')
    return ''


def spec_cm(p, word):
    """商品の説明（spec・サイズの欄）から「身幅57cm」などの数字を拾う（無ければ None・純粋関数・テスト対象）"""
    sp = p.get('spec') or {}
    text = ' '.join(f'{k} {v}' for k, v in (sp.items() if isinstance(sp, dict) else sp))
    m = re.search(word + r'\s*([0-9]+(?:\.[0-9]+)?)', text)
    return float(m.group(1)) if m else None


# 2026-12-06 龍さん「部品方式（レゴ方式）」：12/6 の4人（MODEL_V2）には商品を1着だけ着せ、あとで服の部分を切り出して重ねる。
# そのため、元の絵（画像1）と同じ姿勢・立ち位置・カメラ・画角・背景のまま、指定した服だけを変えてもらう。
TOP_WORDS = ('トップス', 'アウター', 'ジャケット', 'コート', 'ブルゾン', 'ベスト', 'ニット', 'スウェット', 'シャツ', 'パーカー', 'カーディガン')
BOTTOM_WORDS = ('パンツ', 'デニム', 'スラックス', 'ショーツ', 'ジーンズ', 'トラウザー')
NOT_WEAR_WORDS = ('スカート', 'ワンピース', '靴', 'アクセサリー', '小物', '帽子', 'ベルト', 'テスト')
OUTER_WORDS = ('アウター', 'ジャケット', 'コート', 'ブルゾン')


def garment_kind(p):
    """商品の種類 → 'top'（白Tの上に重ねる）／'bottom'（黒ズボンと入れ替える）／None（作らない）。純粋関数・テスト対象"""
    c = str(p.get('category') or '')
    if any(w in c for w in NOT_WEAR_WORDS):
        return None
    if any(w in c for w in TOP_WORDS):        # 「デニムジャケット」は上に重ねる物（先に見る）
        return 'top'
    if any(w in c for w in BOTTOM_WORDS):
        return 'bottom'
    return {'tops': 'top', 'outer': 'top', 'bottoms': 'bottom'}.get(p.get('genre'))


def is_outer(p):
    """アウターか（前を開けて着せる・2026-12-07 に「閉じる」から変えた・純粋関数）"""
    return p.get('genre') == 'outer' or any(w in str(p.get('category') or '') for w in OUTER_WORDS)


def waist_round_cm(v):
    """ウエストの実寸を1周の長さにする（60cm 未満は平置きとみなして2倍・純粋関数・テスト対象）"""
    return None if v is None else (v * 2 if v < 60 else v)


def nearest_model(p, mids):
    """トップスの実寸（身幅×2 と 胸囲・肩幅）が体に近いモデル（数字が無ければ None・純粋関数・テスト対象）"""
    chest, sh = spec_cm(p, '身幅'), spec_cm(p, '肩幅')
    if chest is None or sh is None:
        return None
    return min(mids, key=lambda m: (abs(chest * 2 - MODEL_BODY[m]['胸囲']) + abs(sh - MODEL_BODY[m]['肩幅']), mids.index(m)))


def pants_fit(p, mid):
    """パンツがモデルに合うか：ウエスト −4〜+8cm・股下 −3〜+6cm（数字が無ければ False・純粋関数・テスト対象）"""
    w, ins = waist_round_cm(spec_cm(p, 'ウエスト')), spec_cm(p, '股下')
    if w is None or ins is None:
        return False
    b = MODEL_BODY[mid]
    return -4 <= w - b['ウエスト'] <= 8 and -3 <= ins - b['股下'] <= 6


def tryon_prompt_v2(p, mid, pose='front'):
    """12/6 の4人（MODEL_V2）向けの着せる頼み文（純粋関数・テスト対象）。kind が None の商品には使わない"""
    kind = garment_kind(p)
    size = []
    if kind == 'bottom':
        w = spec_cm(p, 'ウエスト')
        if w:
            size.append(f'waist {waist_round_cm(w):g} cm around')
        for word, en in (('股下', 'inseam'), ('わたり幅?', 'thigh width (flat)'), ('裾幅', 'hem width (flat)')):
            v = spec_cm(p, word)
            if v:
                size.append(f'{en} {v:g} cm')
    else:
        for w, en in (('身幅', 'chest width (flat)'), ('着丈', 'body length'), ('肩幅', 'shoulder width'), ('袖丈', 'sleeve length')):
            v = spec_cm(p, w)
            if v:
                size.append(f'{en} {v:g} cm')
    size_txt = ('Real garment measurements: ' + ', '.join(size) + '. Make the fit on the body consistent with these. ') if size else ''
    if pose == 'front':
        keep = ('IMPORTANT: this picture will later be layered exactly on top of image 1, so it must line up with image 1. '
                'Keep the SAME person (same face, hair and body shape), the SAME pose, the SAME standing position in the frame, '
                'the SAME camera position, the SAME framing and crop, and the SAME background and lighting as image 1. '
                'Do not move the outline of the person: the head, hands and feet must stay in exactly the same positions as in image 1. '
                'Change ONLY the clothing named below; everything else stays exactly as in image 1. ')
    else:
        keep = 'Keep the SAME person (same face, hair and body shape) and the SAME background and lighting as image 1. '
    if kind == 'bottom':
        wear = ('Replace the plain black trousers with the trousers from image 2. '
                'Keep the plain white T-shirt exactly as in image 1, worn untucked (hanging outside over the waistband), '
                'and keep the plain black shoes exactly as in image 1. '
                'Do not make the legs slimmer or wider than in image 2; keep the exact silhouette (leg width, taper and length) of image 2. ')
    else:
        wear = ('Dress the person in the garment from image 2 worn OVER the plain white T-shirt (layered on top of it). '
                + ('Wear it OPEN at the front (unbuttoned or unzipped), so the white T-shirt underneath shows. ' if is_outer(p) else '') +
                'Keep the plain black trousers and plain black shoes exactly as in image 1. ')
    return ('Image 1 is a fashion model. Image 2 is a real one-of-a-kind second-hand garment photographed on its own. '
            + keep + wear +
            'Reproduce the garment EXACTLY: same colors, prints, text and logos (letter for letter), stripes and pattern spacing, '
            'collar, buttons, pockets, cuffs, hem, fading and visible wear. Do not add, remove, redraw or invent any print, text, logo or detail. '
            'If a part of the garment is not visible in image 2, keep it plain and consistent rather than inventing details. '
            + size_txt +
            'Natural realistic drape and fit. Photorealistic, vertical 4:5.')


def tryon_prompt(p, mid=None, pose='front'):
    """着せる頼み文（純粋関数・テスト対象）。12/6 の4人（MODEL_V2）は tryon_prompt_v2、それ以外は今までの文のまま"""
    if mid in MODEL_V2:
        return tryon_prompt_v2(p, mid, pose)
    size = []
    for w, en in (('身幅', 'chest width (flat)'), ('着丈', 'body length'), ('肩幅', 'shoulder width'), ('袖丈', 'sleeve length')):
        v = spec_cm(p, w)
        if v:
            size.append(f'{en} {v:g} cm')
    size_txt = ('Real garment measurements: ' + ', '.join(size) + '. Make the fit on the body consistent with these. ') if size else ''
    return ('Image 1 is a fashion model. Image 2 is a real one-of-a-kind second-hand garment photographed on its own. '
            'Create a photo of the SAME person from image 1 (same face, hair, body shape, pose, background, lighting and camera) '
            'wearing the garment from image 2 as the top layer, replacing the plain gray T-shirt. '
            'Reproduce the garment EXACTLY: same colors, prints, text and logos (letter for letter), stripes and pattern spacing, '
            'collar, buttons, pockets, cuffs, hem, fading and visible wear. Do not add, remove, redraw or invent any print, text, logo or detail. '
            'If a part of the garment is not visible in image 2, keep it plain and consistent rather than inventing details. '
            + size_txt +
            'Natural realistic drape and fit. Keep the gray trousers and white sneakers. Photorealistic, vertical 4:5.')


# ===== 着せる時の参照写真（2026-12-07 13:46 龍さん「袖を広げた写真・細部の写真も組み合わせて1個を作る」） ==========
# 今までは「モデルの絵＋v2_front（背景を抜いた正面）1枚」だけで着せ、検品も v2_front とだけ比べていた。
# 12/7 K11450（ロングコート）は v2_front の袖の割合が半袖寄りに測れて2回とも「袖の長さが違う」、K11265（革ベスト）は「ポケットの数が違う」で落ちた。
# そこで ①その商品の実物の写真を安い文字の型で1枚ずつ仕分け（全体の正面／全体の背面／袖を広げた物／細部／その他・商品ごとにキャッシュ）
# ②着せる時に「袖を広げた物」「細部」から最大4枚を参照として足し、頼み文で役割を書く
# ③検品でも、袖は「実寸（袖丈÷着丈）→袖を広げた写真の点」で、ポケットは細部の写真で数えて比べる。見比べの検品にも参照の写真を渡す。
# 1回に渡せる画像の数（Google の公式の文書・2026-12-07 に確かめた）：gemini-3.1-flash-lite-image・gemini-3-pro-image とも 1回の頼みに最大14枚
# （URL で渡す時は10枚まで。ここは画像を本文に入れて渡す）。ここで使うのは最大6枚（モデル＋正面＋参照4枚）。
# 12/6 の4人（MODEL_V2）の正面だけで使う。TRYON_REQUEST の行の後ろに noref と書くと、今までどおり参照なしで作る。
PHOTO_KINDS = ('front_full', 'back_full', 'sleeves_spread', 'detail', 'other')
# 2026-12-07 14:13 龍さん「写真を選ぶ仕組みのルールを整える」：えり・フード（hood）・裾（hem）を部品に足す（K11450 の「えりがフードになった」）
PHOTO_DETAILS = ('pockets', 'buttons', 'collar', 'hood', 'cuff', 'hem', 'tag', 'fabric', 'damage', 'none')
PHOTO_PARTS = ('pockets', 'buttons', 'collar', 'hood', 'cuff', 'hem', 'tag', 'fabric', 'damage')
# 12/7 1回目の試しで分かったこと：細部を1つの名前だけで答えさせると、ペンキ汚れのあるポケットの写真を damage、ポケットとボタンの写真を buttons と呼び、
# ポケットの写真が参照に入らなかった。平置きで袖まで写った正面（K11450 の 03）も front_full と呼んだ。
# そこで「写っている部品を全部（parts）」と「袖が肩から袖口までまっすぐ全部見えるか（sleeve_full）」も答えさせる（v2）。
# v3（12/7 夕方）：「一番大きく写っている部品（main）」と「それが写真の何％を占めるか（main_size）」も答えさせ、同じ部品の写真が何枚もある時は一番大きい物を1枚選ぶ。

# ---- 写真の選び方のルール（v1・2026-12-07）----------------------------------------------------------
# 1回の頼みに渡せる画像は最大14枚（Google の公式の文書・安い型も上の型も）。枠の使い方：モデル1＋正面1＋参照 最大12枚。
# 参照は服の種類ごとに「どの部品をどの順で1枚ずつ」入れるかを決める（REF_RULES）。同じ部品の写真が何枚もあれば一番大きく写っている物を1枚。
# えり（えり・フード）は、えりのある服では必ず1枚入れる（12/7 K11450 の失敗：参照にえりの写真が無く、えりがフードに描き替わった）。
# タグ・生地・傷のアップ、背景をそろえた v2_・着用画像 ai_wear_（AI の加工）は参照に入れない（実物の写真だけ）。
IMAGE_SLOTS = 14                                     # 1回の頼みに渡せる画像の上限（公式）
REF_MAX = IMAGE_SLOTS - 2                            # 参照の上限（モデルの絵と正面の2枚は別）
REF_RULES = {   # 服の種類 → 参照に入れる部品（役割）の順。この順で1枚ずつ。写真が無い部品は飛ばす
    'coat':   ('collar', 'sleeve', 'buttons', 'pockets', 'hem', 'back', 'cuff'),
    'jacket': ('collar', 'sleeve', 'buttons', 'pockets', 'cuff', 'hem', 'back'),
    'vest':   ('collar', 'buttons', 'pockets', 'hem', 'back'),
    'pants':  ('buttons', 'pockets', 'hem', 'back'),
    'top':    ('collar', 'sleeve', 'cuff', 'buttons', 'pockets', 'hem', 'back'),
}
REF_TYPE_JA = {'coat': 'コート', 'jacket': 'アウター・ジャケット', 'vest': 'ベスト', 'pants': 'パンツ', 'top': 'シャツ・ニット・トップス'}
REF_MUST = ('collar',)                               # 服の種類の表にあれば必ず入れたい部品（無ければ README に「えりの写真なし」と残す）
ROLE_PARTS = {'collar': ('collar', 'hood'), 'buttons': ('buttons',), 'pockets': ('pockets',), 'cuff': ('cuff',), 'hem': ('hem',)}
REF_DETAIL_ORDER = ('pockets', 'buttons', 'collar', 'cuff')   # 服の種類が分からない時（今までの順）
NO_REF_MAIN = ('tag', 'fabric', 'damage')            # これが一番大きく写っている写真は参照に入れない（タグを描き足させない）
PHOTO_KIND_MAX = 20                                 # 1商品で仕分ける写真の上限（12/7：16→20。下書きの商品は20枚あり、正面が13枚目以降のことがある）
KIND_SCHEMA = {'type': 'OBJECT', 'properties': {
    'kind': {'type': 'STRING', 'enum': list(PHOTO_KINDS)},
    'detail': {'type': 'STRING', 'enum': list(PHOTO_DETAILS)},
    'parts': {'type': 'ARRAY', 'items': {'type': 'STRING', 'enum': list(PHOTO_PARTS)}},
    'sleeve_full': {'type': 'BOOLEAN'},
    'main': {'type': 'STRING', 'enum': list(PHOTO_PARTS) + ['none']},
    'main_size': {'type': 'INTEGER'}}, 'required': ['kind', 'detail', 'parts', 'sleeve_full', 'main', 'main_size']}
SLEEVE_REF_TOL = 0.12       # 袖を確かめる元（実寸・袖を広げた写真）がある時：袖の割合（袖÷身頃）の差がこれより大きければ「袖の長さが違う」
TRYON_EST_YEN = {'cheap': 8.0, 'pro': 25.0}   # 1回分（作る＋参照＋検品）の見込み。頼みの「上限 ◯円」で止める判断にだけ使う（台帳は実際の料金）。12/7：参照が増えたので安い型 7→8


def ref_type(p):
    """商品 → 参照の選び方の種類（coat／jacket／vest／pants／top・純粋関数・テスト対象）"""
    c = str((p or {}).get('category') or '')
    if 'ベスト' in c:
        return 'vest'
    if garment_kind(p or {}) == 'bottom':
        return 'pants'
    if 'コート' in c:
        return 'coat'
    if is_outer(p or {}):
        return 'jacket'
    return 'top'


def kinds_file():
    return os.path.join(COST_DIR, 'photo_kinds.json')


def kind_prompt():
    return ('This is one photo from a second-hand clothing shop listing. Classify it. kind: '
            'front_full = the WHOLE garment seen from the front (hanging or laid flat); '
            'back_full = the WHOLE garment seen from the back; '
            'sleeves_spread = a sleeve is laid out straight so that its full length from the shoulder seam to the cuff is visible '
            '(answer this even if the whole garment is also visible, as long as at least one sleeve is fully visible and not folded); '
            'detail = a close-up of one part of the garment; other = anything else. '
            'detail (only for kind=detail, otherwise none): pockets, buttons (buttons, snaps or zips), collar (collar, lapel or neckline), '
            'hood, cuff (end of a sleeve), hem (bottom edge of the garment or of trouser legs), tag (labels and tags), '
            'fabric (texture or lining), damage (stains, holes or wear). '
            'parts = EVERY one of these parts that is clearly visible in the photo (pockets, buttons, collar, hood, cuff, hem, tag, fabric, damage); '
            'for example a close-up of a pocket with a paint stain is ["pockets", "damage"]. '
            'sleeve_full = true only if at least one sleeve is visible in full, straight, from the shoulder seam to the cuff (not folded, not cut off). '
            'main = the ONE part that is shown the largest / is the subject of the photo (none for a whole-garment photo). '
            'main_size = how much of the photo that main part fills, in percent (0-100; 0 if main is none). '
            'Return JSON only: {"kind": "...", "detail": "...", "parts": [...], "sleeve_full": true|false, "main": "...", "main_size": 0}')


def orig_photos(p):
    """仕分ける実物の写真（背景をそろえた v2_・着用画像 ai_wear_ は除く・純粋関数・テスト対象）"""
    src = p.get('images_orig') or p.get('images') or []
    out = []
    for u in src:
        n = str(u).rsplit('/', 1)[-1]
        if n.startswith('v2_') or n.startswith('ai_wear_') or u in out:
            continue
        out.append(str(u))
    return out[:PHOTO_KIND_MAX]


def origin_photos(p):
    """v2_front・v2_back の元になった実物の写真（参照から外す・純粋関数・テスト対象）→ (正面の元, 背面の元)"""
    v = p.get('photo_v2') or {}
    orig = p.get('images_orig') or []
    pick = lambda i: orig[i] if isinstance(i, int) and 0 <= i < len(orig) else None
    return pick(v.get('front_i')), pick(v.get('back_i'))


def has_v2_front(p):
    return any('v2_front' in str(u) for u in (p or {}).get('images') or [])


def front_source(p, kinds):
    """着せる時の正面（画像2）：v2_front があればそれ。無ければ（水曜の下書きなど背景をそろえる前の商品）仕分けの
    「全体の正面」で袖が全部見える物 → 全体の正面 → 今までの front_image（純粋関数・テスト対象）。
    12/7：K11528 は1枚目が背面で、front_image だと背面を正面として渡してしまうため"""
    if has_v2_front(p):
        return front_image(p)
    own = set(orig_photos(p))
    ok = [(u, k) for u, k in (kinds or {}).items() if not k.get('error') and (not own or u in own)]
    for want_full in (True, False):
        for u, k in ok:
            if k.get('kind') == 'front_full' and (k.get('sleeve_full') or not want_full):
                return u
    return front_image(p)


def _role_score(k, role):
    """同じ部品の写真が何枚もある時の順位（小さいほど先）：その部品が一番大きく写っている→写真の何％か→細部の写真。
    えりは「えりが一番大きい写真」を「フードが一番大きい写真」より先にする（12/7 K11450：フードの写真を渡すとフードを描きやすい）"""
    ps = ROLE_PARTS.get(role, (role,))
    return (ps.index(k.get('main')) if k.get('main') in ps else len(ps), -int(k.get('main_size') or 0), 0 if k.get('kind') == 'detail' else 1)


def pick_refs_plan(p, kinds, n=REF_MAX):
    """仕分けの結果 →（［(写真, 役割)］, 入れたかったが写真が無い役割）。純粋関数・テスト対象。
    服の種類ごとの表（REF_RULES）の順に、役割ごと1枚ずつ。同じ部品の写真が何枚もあれば一番大きく写っている物。1枚の写真は1つの役割だけ。
    正面（画像2）と v2_front の元は外す。タグ・生地・傷が一番大きく写っている写真は入れない"""
    fo, _bo = origin_photos(p)
    front = front_source(p, kinds)
    skip = {fo, front, front_image(p) if has_v2_front(p) else None}
    own = set(orig_photos(p))
    cand = [(u, k) for u, k in (kinds or {}).items() if u not in skip and not k.get('error') and (not own or u in own)]
    used, out, missing = set(), [], []
    for role in REF_RULES[ref_type(p)]:
        if role == 'sleeve':
            # 袖：袖を広げた物 → 全体の正面・背面で袖が肩から袖口まで全部見える物
            c = [u for u, k in cand if k.get('kind') == 'sleeves_spread'] + \
                [u for u, k in cand if k.get('kind') in ('front_full', 'back_full') and k.get('sleeve_full')]
        elif role == 'back':
            c = [u for u, k in sorted(cand, key=lambda x: 0 if x[1].get('sleeve_full') else 1) if k.get('kind') == 'back_full']
        else:
            parts_of = lambda k: k.get('parts') if 'parts' in k else [k.get('detail')]
            c = [u for u, k in sorted(cand, key=lambda x: _role_score(x[1], role))
                 if k.get('kind') in ('detail', 'other', 'front_full', 'back_full', 'sleeves_spread')
                 and any(x in (parts_of(k) or []) for x in ROLE_PARTS[role])
                 and k.get('main') not in NO_REF_MAIN   # 仕分け v2 までの行（main が無い）は parts だけで見る
                 and (k.get('kind') == 'detail' or k.get('main') in ROLE_PARTS[role])]   # 全体の写真は、その部品が一番大きく写っている時だけ
        c = [u for u in c if u not in used]
        if c:
            out.append((c[0], role)); used.add(c[0])
        else:
            missing.append(role)
    if front_is_spread(p, kinds):
        # 正面が袖を広げた物なら、袖の参照が無くても足りている
        missing = [r for r in missing if r != 'sleeve']
    return out[:n], missing


def pick_refs(p, kinds, n=REF_MAX):
    """仕分けの結果 → 参照に足す［(写真, 役割)］（pick_refs_plan の写真の方だけ・純粋関数・テスト対象）"""
    return pick_refs_plan(p, kinds, n)[0]


def front_is_spread(p, kinds):
    """正面の写真（v2_front の元。無ければ front_source）が「袖を広げた物」と仕分けられたか（純粋関数・テスト対象）"""
    fo, _ = origin_photos(p)
    fo = fo or (None if has_v2_front(p) else front_source(p, kinds))
    k = (kinds or {}).get(fo, {}) if fo else {}
    return bool(k.get('kind') == 'sleeves_spread' or (k.get('kind') == 'front_full' and k.get('sleeve_full')))


def load_kinds():
    try:
        return json.load(open(kinds_file(), encoding='utf-8'))
    except Exception:
        return {}


def save_kinds(kinds):
    with open(kinds_file(), 'w', encoding='utf-8') as f:
        json.dump(kinds, f, ensure_ascii=False, indent=1, sort_keys=True)


def classify_photos(p, budget, kinds=None, only_cache=False):
    """その商品の実物の写真を1枚ずつ仕分ける → {写真: {'kind', 'detail'}}。キャッシュ（data/ai_cost/photo_kinds.json）にある写真は呼ばない。
    only_cache=True なら AI を呼ばず、キャッシュにある分だけを返す（検品だけの頼み TRYCHECK で使う）"""
    sku = str(p.get('sku', '')).upper()
    kinds = load_kinds() if kinds is None else kinds
    got = kinds.setdefault(sku, {})
    new = 0
    for u in orig_photos(p):
        if (u in got and 'main' in got[u] and not got[u].get('error')) or only_cache:   # 仕分け v1・v2（main が無い）・読めなかった行は仕分け直す
            continue
        if os.path.exists(STOP_FILE) or not budget.can_spend(1.0):
            log(f'  {sku} 写真の仕分け：お金の上限・STOP で止めた（{u} は仕分けず）'); break
        try:
            im = load_image(u); im.thumbnail((768, 768))
            res, _ = _api(gemini_logged, budget, sku, '写真の仕分け（着せる参照）', TEXT_MODEL, [img_part(im, 82), {'text': kind_prompt()}],
                          {'temperature': 0, 'responseMimeType': 'application/json', 'responseSchema': KIND_SCHEMA,
                           'maxOutputTokens': 300, 'thinkingConfig': {'thinkingBudget': 0}})
            j = json_of(res)
            j = j[0] if isinstance(j, list) and j else j
            k, d = str(j.get('kind', 'other')), str(j.get('detail', 'none'))
            mn = str(j.get('main', 'none'))
            try:
                ms = max(0, min(100, int(j.get('main_size') or 0)))
            except (TypeError, ValueError):
                ms = 0
            got[u] = {'kind': k if k in PHOTO_KINDS else 'other', 'detail': d if d in PHOTO_DETAILS else 'none',
                      'parts': [x for x in (j.get('parts') or []) if x in PHOTO_PARTS], 'sleeve_full': j.get('sleeve_full') is True,
                      'main': mn if mn in PHOTO_PARTS else 'none', 'main_size': ms}
        except ApiStop:
            raise
        except Exception as e:
            log(f'  {sku} 写真の仕分けが読めない（{u}）：{str(e)[:120]}')
            got[u] = {'kind': 'other', 'detail': 'none', 'parts': [], 'sleeve_full': False, 'main': 'none', 'main_size': 0, 'error': str(e)[:80]}
        new += 1
    if new:
        save_kinds(kinds)
    return {u: got[u] for u in orig_photos(p) if u in got}


REF_ROLE_GEN = {
    'sleeve': 'shows the sleeves laid out flat: this is the TRUE sleeve length. Make the sleeves end exactly where they end in this image '
              '(do not shorten them and do not roll them up)',
    'pockets': 'is a close-up of the pockets: copy the exact number, position and shape of the pockets (flaps, zips, stitching)',
    'buttons': 'is a close-up of the buttons / closures: copy their exact number, spacing, color and type',
    # 12/7 K11450：えりの写真が無く、シャツのえりがフードに描き替わった → えりはえりのまま・フードはかぶらせない
    'collar': 'is a close-up of the collar / neckline: copy its exact shape, size and material. The collar must stay exactly this collar: '
              'do not turn it into a hood and do not put a hood up on the head. If the garment also has a hood, it hangs down behind the collar',
    'cuff': 'is a close-up of the cuffs: copy their exact shape and material (no added tabs or buttons)',
    'hem': 'is a close-up of the hem (bottom edge): copy its exact shape and finish (straight, curved, slits, rib or band)',
    'back': 'shows the BACK of the same garment: use it for the overall shape, length and seams only (the person still faces the camera)',
}
REF_ROLE_CHECK = {
    'sleeve': 'shows the sleeves of the ORIGINAL garment laid out flat: use it (and the real measurements) to judge sleeve_length',
    'pockets': 'is a close-up of the ORIGINAL pockets: use it to judge buttons_pockets (number, position and shape of pockets)',
    'buttons': 'is a close-up of the ORIGINAL buttons / closures: use it to judge buttons_pockets',
    'collar': 'is a close-up of the ORIGINAL collar: use it to judge neckline_collar (a collar drawn as a hood is "different")',
    'cuff': 'is a close-up of the ORIGINAL cuffs: use it to judge sleeve_length and no_added_details',
    'hem': 'is a close-up of the ORIGINAL hem: use it to judge length and no_added_details',
    'back': 'shows the BACK of the ORIGINAL garment: use it to judge garment_type, silhouette_width and length',
}


def ref_gen_text(roles, start=3, front_spread=False, p=None):
    """着せる頼み文に足す参照の説明（純粋関数・テスト対象）。roles は役割の並び（画像3から）"""
    t = ''
    if roles:
        t = (f'Images {start} to {start + len(roles) - 1} are extra real photos of the SAME garment as image 2 (not other garments). '
             if len(roles) > 1 else f'Image {start} is an extra real photo of the SAME garment as image 2 (not another garment). ')
        t += ' '.join(f'Image {start + i} {REF_ROLE_GEN[r]}.' for i, r in enumerate(roles)) + ' '
        t += 'Use these extra photos only to get the details right; the person must wear ONE garment (image 2). '
    if front_spread and 'sleeve' not in roles:
        t += 'In image 2 the sleeves are laid out flat: that is the TRUE sleeve length; do not shorten the sleeves. '
    sl, bl = spec_cm(p or {}, '袖丈'), spec_cm(p or {}, '着丈')
    if sl and bl:
        t += f'The real sleeve length is {sl:g} cm and the body length is {bl:g} cm. '
    return t


def ref_check_text(roles, start=3, p=None):
    """見比べの検品の頼み文に足す参照の説明（純粋関数・テスト対象）"""
    if not roles:
        return ''
    t = ' '.join(f'Image {start + i} {REF_ROLE_CHECK[r]}.' for i, r in enumerate(roles)) + ' '
    sl = spec_cm(p or {}, '袖丈')
    if sl:
        t += f'Real sleeve length: {sl:g} cm. '
    return ('Images 3 and later are extra real photos of the SAME original garment as image 1 (close-ups or other angles), '
            'not other garments. ' + t + 'An item is "different" only if image 2 disagrees with image 1 AND these extra photos. ')


def spec_sleeve_ratio(p):
    """実寸の袖丈÷着丈（両方あれば・純粋関数・テスト対象）。検品で「元の袖の割合」に使う（写真より確か）"""
    sl, bl = spec_cm(p or {}, '袖丈'), spec_cm(p or {}, '着丈')
    return round(sl / bl, 2) if sl and bl else None


def sleeve_class(r):
    return 'short' if r <= SLEEVE_SHORT_MAX else 'long' if r >= SLEEVE_LONG_MIN else 'mid'


def tryon_refs(p, budget, kinds=None, only_cache=False):
    """着せる時と検品に使う参照の一式（写真の仕分けはキャッシュを使う）→ dict。参照が1枚も無く、正面が袖を広げた物でもなく、実寸の袖丈も無ければ None。
    'front' は着せる時の正面（v2_front が無い商品は仕分けの「全体の正面」）、'missing' は表にあるのに写真が無かった部品"""
    k = classify_photos(p, budget, kinds, only_cache)
    picks, missing = pick_refs_plan(p, k)
    spread = front_is_spread(p, k)
    if not picks and not spread and spec_sleeve_ratio(p) is None:
        return None
    ims = []
    for u, role in picks:
        try:
            im = load_image(u); im.thumbnail((1024, 1024))
            ims.append((u, role, im))
        except Exception as e:
            log(f'  {p.get("sku")} 参照の写真が読めず外す（{u}）：{str(e)[:100]}')
    return {'images': ims, 'front_spread': spread, 'kinds': k, 'front': front_source(p, k), 'missing': missing, 'type': ref_type(p)}


def refs_summary(refs):
    """README・CHECK_detail に残す参照の中身（純粋関数）"""
    if not refs:
        return []
    return ([f'{r}:{u.rsplit("/", 1)[-1]}' for u, r, _ in refs.get('images') or []] + (['front=sleeves_spread'] if refs.get('front_spread') else [])
            + [f'写真なし:{r}' for r in refs.get('missing') or []])


TRYON_CHECK_YEN = 3.0     # 検品1回の前に、月の上限にこれだけ余裕があるかを見る（実績は1枚 約0.8〜1.2円）


class TryonStop(Exception):
    """この回はもう AI を呼ばない（残高切れ 402・回数の上限 429）"""


def _tryon_generate(p, mid, pose, tier, src_url, od, name, budget, refs=None):
    """1枚だけ作って od/name に置く → この1枚の円。お金の上限・STOP は呼ぶ前に見る（呼び出し側）。
    refs（tryon_refs の結果）があれば、袖を広げた写真・細部の写真を画像3から足し、頼み文に役割を書く（2026-12-07）"""
    model, gen = (TRYON_CHEAP_MODEL, TRYON_CHEAP_GEN) if tier == 'cheap' else (PRO_IMAGE_MODEL, MODEL_GEN)
    sku = p.get('sku')
    model_im = load_image('/' + os.path.relpath(os.path.join(MODEL_DIR, MODEL_PICK[mid] + '.jpg'), ROOT))
    g_im = load_image(src_url)
    g_im.thumbnail((1200, 1500))
    text = tryon_pose_text(pose) + (tryon_prompt(p, mid, pose) if mid in MODEL_V2 else tryon_prompt(p) if pose == 'front' else tryon_prompt(p).replace('same face, hair, body shape, pose, background, lighting and camera', 'same face, hair, body shape, background and lighting'))
    ref_ims = [(r, im) for _u, r, im in (refs or {}).get('images') or []]
    if refs:
        text += ' ' + ref_gen_text([r for r, _ in ref_ims], 3, refs.get('front_spread'), p)
    kind = f'着せる試し {mid} {pose}' + (' cheap（安い型）' if tier == 'cheap' else '') + (f' 参照{len(ref_ims)}枚' if refs else '')
    try:
        res, y = gemini_logged(budget, sku, kind, model,
                               [img_part(model_im), img_part(g_im)] + [img_part(im, 85) for _, im in ref_ims] + [{'text': text}], gen, images=1)
    except RuntimeError as e:
        if 'HTTP 402' in str(e) or 'HTTP 429' in str(e):
            raise TryonStop(str(e)[:160])
        raise
    if y > TRYON_PER_IMAGE_YEN:
        Budget.stop(f'着せる試し {sku} の1枚が {y:.1f}円（上限 {TRYON_PER_IMAGE_YEN:.0f}円）')
    image_from_response(res).save(os.path.join(od, name), quality=90, optimize=True)
    g_im.save(os.path.join(od, f'{sku}_src.jpg' if pose != 'back' else f'{sku}_src_back.jpg'), quality=85)
    return y


def _tryon_check_file(p, pose, od, name, budget, refs=None):
    """作った絵をその場で検品 →（状態, 理由, 中身, 円）。検品できない時は「システム障害」（載せない）。refs があれば検品にも渡す"""
    from PIL import Image
    src = os.path.join(od, f'{p.get("sku")}_src_back.jpg' if pose == 'back' else f'{p.get("sku")}_src.jpg')
    if os.path.exists(STOP_FILE) or not budget.can_spend(TRYON_CHECK_YEN):
        return 'システム障害', '検品せず（お金の上限・STOP）', {}, 0.0
    if not os.path.exists(src):
        return 'システム障害', '元の写真が無い', {}, 0.0
    before = budget.spent
    try:
        st, why, det = tryon_check_one(Image.open(src).convert('RGB'), Image.open(os.path.join(od, name)).convert('RGB'), p.get('sku'), budget, p, pose,
                                       **({'refs': refs} if refs else {}))
    except ApiStop as e:
        raise TryonStop(str(e))
    except Exception as e:
        st, why, det = 'システム障害', f'検品が途中で失敗：{str(e)[:120]}', {}
    return st, why, det, budget.spent - before


def _save_check(od, results):
    """その場の検品の結果を CHECK_detail.json に足し（同じ名前は新しい方）、CHECK.txt に追記する"""
    if not results:
        return
    dp = os.path.join(od, 'CHECK_detail.json')
    try:
        details = json.load(open(dp, encoding='utf-8')) if os.path.exists(dp) else {}
    except Exception:
        details = {}
    for name, d in results:
        details[name] = d
    with open(dp, 'w', encoding='utf-8') as fh:
        json.dump(details, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(od, 'CHECK.txt'), 'a', encoding='utf-8') as fh:
        fh.write(f'その場の検品 v5（{now_jst():%Y-%m-%d %H:%M}・型 {TEXT_MODEL}）\n'
                 + '\n'.join(f'{n}：{d.get("状態")}（{d.get("型", "")}）' + (f'　{d.get("理由")}' if d.get('理由') else '') for n, d in results) + '\n')


def make_tryon(products, budget):
    """TRYON_REQUEST の組を作り、tryon/YYYYMMDD/ に置く（商品データ・サイトは変えない）。
    2026-12-07：正面は「安い型で作る→その場で検品→不合格（検品できない時も）なら上の型で1回だけ作り直す→それも検品」。
    合格した絵だけを <品番>_<モデル>.jpg にする（掲載 TRYPUBLISH はこの名前の合格だけ）。どちらの型で作ったか・検品の結果は README と台帳（csv）に残す。
    行の後ろに pro で最初から上の型・cheap で安い型だけ。後ろ姿（back）・胸から上（bust）は今までどおり上の型で作り、検品だけその場でする（載せない）。"""
    text = open(TRYON_FILE, encoding='utf-8').read()
    pairs = tryon_requests(text)
    poses = tryon_poses(text)
    modes = tryon_modes(text)
    noref = tryon_noref(text)
    run_cap = tryon_run_cap(text)
    run_start = budget.spent
    try:
        csv_start = sum(1 for _ in open(COST_CSV, encoding='utf-8'))
    except Exception:
        csv_start = 0
    kinds = load_kinds()
    by = {p.get('sku'): p for p in products}
    od = os.path.join(TRYON_DIR, now_jst().strftime('%Y%m%d')); os.makedirs(od, exist_ok=True)
    lines = [f'===== 着せる試し（{now_jst():%Y-%m-%d %H:%M}・安い型 {TRYON_CHEAP_MODEL}→落ちたら上の型 {PRO_IMAGE_MODEL}・行の後ろの pro／cheap で変える・検品 v5'
             + '・正面は袖を広げた写真・細部の写真も参照（noref で外す）' + (f'・この回の上限 {run_cap:g}円' if run_cap else '') + '） =====']
    results = []
    stopped = ''

    def say(t):
        lines.append(t); log(t)

    for sku, mid in pairs:
        if stopped:
            say(f'{sku} {mid}：作らず（この回は止めた：{stopped}）'); continue
        p = by.get(sku)
        if not p:
            say(f'{sku} {mid}：商品データに無い'); continue
        kind = garment_kind(p) if mid in MODEL_V2 else 'top'
        if kind is None:
            say(f'{sku} {mid}：作らず（服の種類が トップス・アウター・パンツ のどれでもない：{p.get("category")}）'); continue
        if kind == 'bottom' and not bottom_width_ok(p):
            say(f'{sku} {mid}：作らず（ズボンの実寸に わたり幅・裾幅 のどちらも無い＝太さを確かめられない。採寸して説明に足してから）'); continue
        mode = modes.get((sku, mid), 'auto')
        sku_poses = poses.get(sku, ['front'])
        if mode == 'cheap' and sku_poses != ['front']:
            say(f'{sku} {mid}：安い型（cheap）は front だけ作る（{"・".join(x for x in sku_poses if x != "front")} は作らず）')
            sku_poses = ['front']
        if kind == 'bottom' and sku_poses != ['front']:
            say(f'{sku} {mid}：パンツは front だけ作る（{"・".join(x for x in sku_poses if x != "front")} は作らず）')
            sku_poses = ['front']
        for pose in sku_poses:
            if stopped:
                break
            src_url = back_image(p) if pose == 'back' else front_image(p) if mid in MODEL_V2 else (p.get('images') or [None])[0]
            final = tryon_out_name(sku, mid, pose)
            if not src_url:
                say(f'{final}：背面の写真（v2_back）が無いので作らず'); continue
            tiers = TRYON_TIERS[mode] if pose == 'front' else ('pro',)
            refs = None
            if pose == 'front' and mid in MODEL_V2 and (sku, mid) not in noref:
                try:
                    refs = tryon_refs(p, budget, kinds)
                except ApiStop as e:
                    stopped = str(e)[:120]; say(f'{final}：止めた（写真の仕分けで残高切れ・回数の上限）：{stopped}'); break
                except Exception as e:
                    say(f'{final}：参照の写真を用意できず、参照なしで作る：{str(e)[:120]}')
                k = (refs or {}).get('kinds') or {}
                say(f'{sku} 写真の仕分け：' + '・'.join(f'{u.rsplit("/", 1)[-1]}={v.get("kind")}' + (f'/{"+".join(v.get("parts") or [v.get("detail")])}' if v.get('kind') == 'detail' else '')
                                                    + ('（袖が全部見える）' if v.get('sleeve_full') else '') for u, v in k.items())
                    if k else f'{sku} 写真の仕分け：仕分ける写真なし')
                say(f'{sku} 参照（{REF_TYPE_JA.get(ref_type(p))}の表）：' + ('・'.join(refs_summary(refs)) or 'なし（実寸の袖丈÷着丈だけ）') if refs else f'{sku} 参照：なし（今までどおり正面1枚）')
                if refs and refs.get('front') and not has_v2_front(p) and refs['front'] != src_url:
                    # 12/7：背景をそろえる前の商品（水曜の下書き）は v2_front が無いので、仕分けの「全体の正面」を画像2にする
                    say(f'{sku} 正面：v2_front が無いので仕分けの全体の正面 {refs["front"].rsplit("/", 1)[-1]} を使う（今までの選び方なら {src_url.rsplit("/", 1)[-1]}）')
                    src_url = refs['front']
            passed, notes = None, []
            for n, tier in enumerate(tiers):
                name = tryon_try_name(sku, mid, tier) if pose == 'front' else final
                model = TRYON_CHEAP_MODEL if tier == 'cheap' else PRO_IMAGE_MODEL
                if os.path.exists(STOP_FILE) or not budget.can_spend(TRYON_PER_IMAGE_YEN):
                    say(f'{name}：お金の上限（1枚 {TRYON_PER_IMAGE_YEN:.0f}円・月 {MONTH_CAP_YEN:.0f}円）か STOP で作らず'); notes.append(f'{tier} 上限で作らず'); break
                if run_cap is not None and budget.spent - run_start + TRYON_EST_YEN[tier] > run_cap:
                    say(f'{name}：この回の上限 {run_cap:g}円を超えそうなので作らず（使った {budget.spent - run_start:.2f}円＋見込み {TRYON_EST_YEN[tier]:g}円）')
                    notes.append(f'{tier} この回の上限で作らず'); break
                try:
                    y = _tryon_generate(p, mid, pose, tier, src_url, od, name, budget, refs)
                except TryonStop as e:
                    stopped = str(e)[:120]; say(f'{name}：止めた（残高切れ・回数の上限。この回の残りは呼ばない）：{stopped}'); break
                except Exception as e:
                    say(f'{name}：失敗 {e!r}'[:300]); notes.append(f'{tier} 作れず'); continue
                try:
                    st, why, det, cy = _tryon_check_file(p, pose, od, name, budget, refs)
                except TryonStop as e:
                    stopped = str(e)[:120]
                    st, why, det, cy = 'システム障害', f'検品の途中で止めた：{stopped}', {}, 0.0
                say(f'{name}：{y:.2f}円・検品 {st}（{cy:.2f}円）' + (f'　{why}' if why else ''))
                notes.append(f'{tier} {st}')
                budget.note(sku, f'着用画像の結果 {mid} {pose} {tier}：{st}', model, 1 if st == '合格' else 0)
                d = dict(det or {}, 状態=st, 理由=why, 型=model)
                if refs:
                    d['参照'] = refs_summary(refs)
                if st == '合格':
                    passed = (name, d)
                    break
                results.append((name, d))
                if stopped:
                    break
            if pose != 'front':
                if passed:
                    results.append(passed)
                continue
            if passed:
                name, d = passed
                if os.path.exists(os.path.join(od, final)):
                    results.append((name, d))
                    say(f'{final}：前の絵があるので上書きせず（合格の絵は {name} のまま・掲載には使わない）')
                else:
                    os.replace(os.path.join(od, name), os.path.join(od, final))
                    results.append((final, d))
                    say(f'{final}：合格（{d["型"]} で作った・{"→".join(notes)}）')
            elif notes:
                why = '安い型だけの指定なので作り直さない' if mode == 'cheap' else '上の型だけの指定' if mode == 'pro' else '安い型も上の型も合格せず'
                say(f'{final}：作らず（{why}：{"→".join(notes)}）')
    _save_check(od, results)
    # 2026-12-06：上書きでなく追記にする（同じ日に2回動かすと前の回の行が消えていたため）。回ごとに見出し行（=====）を付ける
    rp = os.path.join(od, 'README.txt')
    with open(rp, 'a', encoding='utf-8') as f:
        f.write(('\n' if os.path.exists(rp) and os.path.getsize(rp) else '') + '\n'.join(lines) + '\n')
    for name in sorted(os.listdir(od)):
        if name.endswith('.jpg') and '_src' not in name or name in ('README.txt', 'CHECK.txt', 'CHECK_detail.json'):
            dump_b64(os.path.join(od, name))
    if os.path.exists(kinds_file()):
        dump_b64(kinds_file())
    # 2026-12-07：ワークフローの最後の push が弾かれても台帳の行を取り出せるように、この回に足した行をログに出す
    try:
        for row in open(COST_CSV, encoding='utf-8').read().splitlines()[csv_start:]:
            print(f'COST_ROW {row}', flush=True)
    except Exception:
        pass
    log(f'この回の AI 代：{budget.spent - run_start:.2f}円' + (f'（この回の上限 {run_cap:g}円）' if run_cap else ''))
    os.remove(TRYON_FILE)
    log(f'着せる試しを {od} に作りました（TRYON_REQUEST は消しました）')


# ===== 着せた写真の検品（2026-11-28） ============================================================
# 元の写真と着せた写真を別のAIに見比べさせ、1項目でも「違う」「分からない」があれば載せない。
# 11/27 の10点で、ハーレーのロゴの文字崩れ（K10856）と、半袖のニットが長袖になった（K11488）を止められるかで確かめる。

CHECK_DESC = {
    'text_logo': 'every letter of any text, logo or brand name (spelling must match exactly)',
    'print_pattern': 'graphics, prints, stripes, checks, pattern layout and spacing',
    'color': 'garment colors and fading',
    'sleeve_length': 'short vs long sleeves and where the sleeve ends',
    'neckline_collar': 'neckline, collar, hood shape',
    # 2026-12-07：数と並びを厳しく（安い型がボタンの並びを崩した）
    'buttons_pockets': 'the EXACT number of buttons, snaps, zips and pockets you can see, AND their arrangement '
                       '(spacing, rows, single or double breasted, which side, flap or no flap); answer "same" only if both the count and the layout match',
    'garment_type': 'same kind of garment',
    'no_added_details': 'nothing added that is not in image 1 (new text, graphics, pockets, logos)',
    # 2026-12-07：太さ・丈（12/6 ズボン K11308 が実物より細く描かれた）
    'silhouette_width': 'body width / leg width and overall silhouette (straight, tapered, flared, boxy, slim): '
                        'answer "different" if image 2 draws the garment noticeably slimmer or wider than image 1 and the real measurements',
    'length': 'garment length: where the hem ends on the body (body length of a top, leg length and hem position of trousers) '
              'must match image 1 and the real measurements',
}


def fit_measures(p):
    """検品の判断材料にする実寸の文（無ければ空・純粋関数・テスト対象）：身幅・着丈・わたり幅・裾幅・股下"""
    got = []
    for word, en in (('身幅', 'chest width (flat)'), ('着丈', 'body length'), ('わたり幅?', 'thigh width (flat)'),
                     ('裾幅', 'hem width (flat)'), ('股下', 'inseam')):
        v = spec_cm(p or {}, word)
        if v:
            got.append(f'{en} {v:g} cm')
    return ('Real measurements of this garment: ' + ', '.join(got) + '. Use them to judge silhouette_width and length. ') if got else ''


def check_items_for(pose='front'):
    """向きごとの検品の項目（純粋関数・テスト対象）。胸から上（bust）は丈と袖が写らないので見ない"""
    return tuple(k for k in CHECK_ITEMS if not (pose == 'bust' and k in ('length', 'sleeve_length')))


def tryon_check_prompt(measures='', items=CHECK_ITEMS, pose='front'):
    keys = ', '.join(f'"{k}"' for k in items)
    view = {'back': 'Both images show the BACK of the garment. ',
            'bust': 'Image 2 is a close-up from the chest up: judge only what is visible in both images. '}.get(pose, '')
    return ('Image 1 is the ORIGINAL photo of a real one-of-a-kind second-hand garment. Image 2 is an AI-generated photo of a model wearing it. '
            + view + 'Check strictly whether the garment in image 2 is the SAME as in image 1. Compare: '
            + '; '.join(f'{k} = {CHECK_DESC[k]}' for k in items) + '. ' + measures +
            'For each item answer "same", "different" or "unsure" (use "unsure" if you cannot see it clearly in both images). '
            f'Return JSON only: {{"items": {{{keys}: "same|different|unsure"}}, "problem": "short reason in Japanese, empty if all same"}}')


def tryon_verdict(j, items=CHECK_ITEMS):
    """検品の返事 →（載せてよいか, 理由）。全部の項目が same のときだけ True（純粋関数・テスト対象）"""
    if isinstance(j, list):
        j = j[0] if j else {}
    got = (j or {}).get('items') or {}
    bad = [k for k in items if str(got.get(k, '')).strip().lower() != 'same']
    if not bad:
        return True, ''
    return False, ('・'.join(f'{k}={got.get(k, "無回答")}' for k in bad) + ' ' + str((j or {}).get('problem', ''))).strip()[:200]


def fit_status(j, items=CHECK_ITEMS):
    """検品の返事 →（状態, 理由）。different が1つでもあれば不一致・same 以外があれば判定不能・全部 same で合格（純粋関数・テスト対象）"""
    if isinstance(j, list):
        j = j[0] if j else {}
    ok, why = tryon_verdict(j, items)
    if ok:
        return '合格', ''
    got = (j or {}).get('items') or {}
    return ('不一致' if any(str(got.get(k, '')).strip().lower() == 'different' for k in items) else '判定不能'), why


def tryon_check(src, out, sku, budget, p=None, pose='front'):
    """2枚を見比べる検品（CHECK_ITEMS）→（載せてよいか, 理由）"""
    st, why, _ = tryon_fit_check(src, out, sku, budget, p, pose)
    return st == '合格', why


def tryon_fit_check(src, out, sku, budget, p=None, pose='front', refs=None):
    """2枚を見比べる検品（CHECK_ITEMS・実寸つき）→（状態, 理由, 返事）。2026-12-07 から v4 のあとに足す（太さ・丈・ボタンの並び）。
    refs があれば、袖を広げた写真・細部の写真を画像3から足し、どの項目をどの写真で見るかを頼み文に書く"""
    items = check_items_for(pose)
    a, b = src.copy(), out.copy()
    a.thumbnail((1024, 1024)); b.thumbnail((1024, 1024))
    ref_ims = [(r, im) for _u, r, im in (refs or {}).get('images') or []]
    extra = []
    for _r, im in ref_ims:
        x = im.copy(); x.thumbnail((768, 768)); extra.append(img_part(x, 85))
    res, _ = _api(gemini_logged, budget, sku, '着せた写真の検品（太さ・丈ほか）' + (f' 参照{len(ref_ims)}枚' if refs else ''), TEXT_MODEL,
                  [img_part(a), img_part(b)] + extra + [{'text': tryon_check_prompt(fit_measures(p) + ref_check_text([r for r, _ in ref_ims], 3, p), items, pose)}],
                  {'temperature': 0, 'responseMimeType': 'application/json', 'maxOutputTokens': 1200,
                   'thinkingConfig': {'thinkingBudget': 512}})
    try:
        j = json_of(res)
    except Exception:
        return '判定不能', f'検品の返事が読めない：{text_of(res)[:80]}', {}
    st, why = fit_status(j, items)
    return st, why, j


# ===== 検品 v2（2026-11-28：ChatGPT・Manus・Gemini の3つの答えから） ==================================
# v1 は「2枚を一度に見比べて」と頼んだので、AI が似ていると思い込み、文字崩れ・袖の長さを見逃した。
# v2 は ①服だけを切り出して大きくする ②1枚ずつ別々に、決まった形（JSON の型）で特徴を書き出させる
# ③比べるのは Python（AI に「同じ？」と聞かない）④「分からない」「隠れている」は全部ダメ ⑤文字は別にもう1回読ませて食い違えばダメ。
# Tesseract（文字読みの道具）は .github/workflows の変更が要るので入れず、Gemini の2回読みで代える。

UNSURE = {'', 'unclear', 'hidden', 'unknown', 'none_visible'}
GARMENT_ENUMS = {
    'garment_type': ['t_shirt', 'shirt', 'knit_sweater', 'cardigan', 'sweatshirt_hoodie', 'jacket', 'coat', 'vest',
                     'dress', 'skirt', 'pants', 'shorts', 'other', 'unclear'],
    'sleeve_length': ['sleeveless', 'short', 'elbow', 'three_quarter', 'long', 'not_applicable', 'hidden', 'unclear'],
    'collar_type': ['crew_neck', 'v_neck', 'polo_collar', 'shirt_collar', 'hood', 'turtleneck', 'mock_neck',
                    'lapel', 'stand_collar', 'not_applicable', 'other', 'hidden', 'unclear'],
    'front_closure': ['none', 'buttons', 'zipper', 'snaps', 'other', 'hidden', 'unclear'],
    'button_count_status': ['exact', 'not_applicable', 'hidden', 'unclear'],
    'pocket_status': ['exact', 'hidden', 'unclear'],
    'pattern_type': ['solid', 'stripe', 'check_plaid', 'graphic_print', 'allover_print', 'knit_texture', 'other', 'unclear'],
    'primary_color': ['black', 'white', 'off_white_cream', 'gray', 'navy', 'blue', 'light_blue', 'green', 'olive_khaki',
                      'brown', 'beige_tan', 'red', 'burgundy', 'pink', 'purple', 'yellow', 'orange', 'multicolor', 'unclear'],
    'graphic_presence': ['present', 'absent', 'unclear'],
    'text_presence': ['present', 'absent', 'unclear'],
}
GARMENT_SCHEMA = {'type': 'OBJECT', 'properties': dict(
    {k: {'type': 'STRING', 'enum': v} for k, v in GARMENT_ENUMS.items()},
    button_count={'type': 'INTEGER'}, pocket_count={'type': 'INTEGER'}),
    'required': list(GARMENT_ENUMS) + ['button_count', 'pocket_count']}
TEXT_SCHEMA = {'type': 'OBJECT', 'properties': {
    'text_presence': {'type': 'STRING', 'enum': ['present', 'absent', 'unclear']},
    'text_transcription': {'type': 'STRING'},
    'letters_legible': {'type': 'STRING', 'enum': ['yes', 'no', 'unclear', 'not_applicable']},
    'text_fully_visible': {'type': 'STRING', 'enum': ['yes', 'no', 'unclear', 'not_applicable']}},
    'required': ['text_presence', 'text_transcription', 'letters_legible', 'text_fully_visible']}
COMPARE_KEYS = ('garment_type', 'sleeve_length', 'collar_type', 'front_closure', 'pattern_type', 'primary_color')
# 2026-11-28 v2 の試しで分かったこと：ボタンの数（スナップ・袖口まで数える）と「絵柄の有無」（小さなワッペンも数える）は
# 平置きと着用で数え方がぶれ、正しい服まで止めた。この2つは比べない。服の種類は大まかな組で比べる。柄の other・編み地は比べない。
GARMENT_GROUP = {'t_shirt': 'top', 'shirt': 'top', 'knit_sweater': 'top', 'cardigan': 'top', 'sweatshirt_hoodie': 'top', 'other': 'top',
                 'jacket': 'outer', 'coat': 'outer', 'vest': 'outer', 'dress': 'dress', 'skirt': 'bottom', 'pants': 'bottom', 'shorts': 'bottom'}
LOOSE_PATTERNS = {'other', 'knit_texture'}
SLEEVE_RATIO_GAP = 0.25   # 袖の長さ（身頃に対する割合）がこれ以上違えば止める
NEAR_COLORS = [{'navy', 'blue'}, {'blue', 'light_blue'}, {'white', 'off_white_cream'},
               {'off_white_cream', 'yellow'}, {'off_white_cream', 'beige_tan'}]   # 11/28 v4.2：生成りのカーディガンを yellow と呼んだ   # 光の当たり方で名前が揺れる組だけ同じとみなす
JA = {'garment_type': '服の種類', 'sleeve_length': '袖の長さ', 'collar_type': '襟', 'front_closure': '前の留め方',
      'pattern_type': '柄', 'primary_color': '主な色', 'graphic_presence': '絵柄', 'text_presence': '文字'}


def garment_attr_prompt(who):
    return (f'This is a cropped photo of {who}. Describe ONLY this one garment, as you actually see it in THIS photo. '
            'Do not guess from typical designs. If a part is covered by arms, hair, other clothes or cut off, answer "hidden". '
            'If you cannot see it clearly enough, answer "unclear". Count buttons and pockets you can actually see; '
            'button_count_status/pocket_status = "exact" only when you can see the whole area and are sure of the count '
            '(a faint or flat patch pocket still counts). text_presence = letters, numbers or words that are part of the DESIGN '
            '(printed or embroidered graphics); ignore sewn-in brand labels, neck tags, size tags and care tags. '
            'sleeve_length: judge by where the sleeve actually ends, NOT by what is typical for this kind of garment. '
            'In a flat-lay photo, compare the sleeve with the body: a sleeve ending far above the hem line is short or elbow length.')


def text_read_prompt(who):
    return (f'This is a cropped photo of {who}. Read ONLY letters/numbers/words that are part of the garment DESIGN '
            '(printed or embroidered graphics). Ignore the background and ignore sewn-in brand labels, neck tags, size tags and care tags. Transcribe them exactly as they appear, in UPPERCASE, without correcting spelling or '
            'filling in letters you cannot see. letters_legible = "no" if any letter looks malformed, melted or garbled. '
            'text_fully_visible = "no" if any part of the text is covered or cut off. If there is no text: text_presence="absent", '
            'text_transcription="", letters_legible="not_applicable", text_fully_visible="not_applicable".')


def norm_text(s):
    """文字の読みを比べやすくする：大文字・英数字とかなだけ残す（純粋関数・テスト対象）"""
    return re.sub(r'[^0-9A-Z぀-ヿ一-鿿]', '', str(s or '').upper())


def _near_color(a, b):
    return a == b or any({a, b} <= g for g in NEAR_COLORS)


def compare_attrs(src, out, src_text, out_text):
    """元の写真と着せた写真の書き出しを Python で比べる →（載せてよいか, 理由のリスト）。純粋関数・テスト対象。
    「分からない・隠れている」はどちらの写真でもダメ。数・文字は完全に一致したときだけ通す。"""
    bad = []
    src, out, src_text, out_text = src or {}, out or {}, src_text or {}, out_text or {}
    for k in COMPARE_KEYS:
        a, b = str(src.get(k, '')).lower(), str(out.get(k, '')).lower()
        if a in UNSURE or b in UNSURE:
            bad.append(f'{JA[k]}が分からない（元={a or "無回答"}・着用={b or "無回答"}）')
        elif k == 'garment_type':
            if GARMENT_GROUP.get(a, a) != GARMENT_GROUP.get(b, b):
                bad.append(f'{JA[k]}が違う（元={a}・着用={b}）')
        elif k == 'pattern_type':
            if a != b and not ({a, b} & LOOSE_PATTERNS):
                bad.append(f'{JA[k]}が違う（元={a}・着用={b}）')
        elif k == 'primary_color':
            if not (_near_color(a, b) or 'multicolor' in (a, b)):
                bad.append(f'{JA[k]}が違う（元={a}・着用={b}）')
        elif a != b:
            bad.append(f'{JA[k]}が違う（元={a}・着用={b}）')
    try:
        ra, rb = float(src.get('sleeve_to_body_ratio')), float(out.get('sleeve_to_body_ratio'))
        if abs(ra - rb) >= SLEEVE_RATIO_GAP:
            bad.append(f'袖の長さの割合が違う（元={ra:.2f}・着用={rb:.2f}）')
    except (TypeError, ValueError):
        bad.append('袖の長さの割合が読めない')
    if src.get('pocket_status') != 'exact' or out.get('pocket_status') != 'exact':
        bad.append(f'ポケットが数えられない（元={src.get("pocket_status")}・着用={out.get("pocket_status")}）')
    elif src.get('pocket_count') != out.get('pocket_count'):
        bad.append(f'ポケットの数が違う（元={src.get("pocket_count")}・着用={out.get("pocket_count")}）')
    # 文字：同じ写真の2回の読み（特徴の書き出し・文字だけの読み）が食い違ったらダメ。両方「無い」なら同じとみなす
    pres = {}
    for name, attrs, txt in (('元', src, src_text), ('着用', out, out_text)):
        p1, p2 = str(attrs.get('text_presence', '')).lower(), str(txt.get('text_presence', '')).lower()
        if p1 in UNSURE or p2 in UNSURE or p1 != p2:
            bad.append(f'{name}の写真の文字の有無が定まらない（1回目={p1 or "無回答"}・2回目={p2 or "無回答"}）')
        pres[name] = p2
    if pres.get('元') in ('present', 'absent') and pres.get('着用') in ('present', 'absent'):
        if pres['元'] != pres['着用']:
            bad.append(f'文字の有無が違う（元={pres["元"]}・着用={pres["着用"]}）')
        elif pres['元'] == 'present':
            for name, txt in (('元', src_text), ('着用', out_text)):
                if txt.get('letters_legible') != 'yes':
                    bad.append(f'{name}の写真の文字が崩れている・読めない（{txt.get("letters_legible")}）')
                if txt.get('text_fully_visible') != 'yes':
                    bad.append(f'{name}の写真の文字が一部隠れている（{txt.get("text_fully_visible")}）')
            a, b = norm_text(src_text.get('text_transcription')), norm_text(out_text.get('text_transcription'))
            if not a or a != b:
                bad.append(f'文字が違う（元「{a}」・着用「{b}」）')
    return (not bad), bad


def crop_to_garment(im, sku, budget, what, pad=0.03):
    """服だけを箱で切り出す（取れなければ写真全体のまま）"""
    small = im.copy(); small.thumbnail((1024, 1024))
    prompt = (f'Detect {what}. The box must cover that whole garment from its top edge to its hem and both sleeves, '
              'and nothing else if possible. Answer JSON only: {"box_2d":[y0,x0,y1,x1]} normalized to 0-1000.')
    try:
        res, _ = gemini_logged(budget, sku, '検品v2 服の箱', TEXT_MODEL, [img_part(small), {'text': prompt}],
                               {'temperature': 0, 'responseMimeType': 'application/json', 'maxOutputTokens': 200,
                                'thinkingConfig': {'thinkingBudget': 0}})
        box = find_box(json_of(res))
    except Exception as e:
        log(f'  {sku} 服の箱が取れず全体で見ます：{e}')
        box = None
    if not box:
        return im
    W, H = im.size
    y0, x0, y1, x1 = [v / 1000 for v in box]
    return im.crop((max(0, int((x0 - pad) * W)), max(0, int((y0 - pad) * H)), min(W, int((x1 + pad) * W)), min(H, int((y1 + pad) * H))))


def extract_garment(im, sku, budget, who, label, with_points=False):
    """1枚だけを見て、特徴（型どおり）と文字の読み（別に1回）を書き出す →（特徴, 文字）。
    with_points=True なら特徴と同じ呼び出しで袖の点の位置も返させる（v4.1・費用を下げるため。特徴の中の 'points' に入る）"""
    big = im.copy(); big.thumbnail((1536, 1536))
    out = []
    attr_prompt, attr_schema = garment_attr_prompt(who), GARMENT_SCHEMA
    if with_points:
        attr_prompt += ' ALSO return "points": ' + points_prompt(who).split('Return only ', 1)[1]
        attr_schema = dict(GARMENT_SCHEMA, properties=dict(GARMENT_SCHEMA['properties'], points=POINT_SCHEMA),
                           required=GARMENT_SCHEMA['required'] + ['points'])
    for kind, prompt, schema, think in (('特徴', attr_prompt, attr_schema, 512),
                                        ('文字', text_read_prompt(who), TEXT_SCHEMA, 1024)):
        res, _ = gemini_logged(budget, sku, f'検品v2 {label}の{kind}', TEXT_MODEL, [img_part(big, 92), {'text': prompt}],
                               {'temperature': 0, 'responseMimeType': 'application/json', 'responseSchema': schema,
                                'maxOutputTokens': 1500, 'thinkingConfig': {'thinkingBudget': think}})
        try:
            j = json_of(res)
            out.append(j[0] if isinstance(j, list) and j else j)
        except Exception:
            out.append({})
    return out[0], out[1]


def tryon_check_v2(src, out, sku, budget):
    """元の写真と着せた写真を別々に書き出して Python で比べる →（載せてよいか, 理由, 書き出しの中身）"""
    src_c = crop_to_garment(src, sku, budget, 'the single garment for sale in this photo (the clothing item only, not hangers or background)')
    s_attr, s_text = extract_garment(src_c, sku, budget, 'a second-hand garment for sale', '元')
    gtype = s_attr.get('garment_type', 'garment')
    out_c = crop_to_garment(out, sku, budget, f'the {gtype} the model is wearing (only that garment, not the other clothes)')
    o_attr, o_text = extract_garment(out_c, sku, budget, f'a {gtype} worn by a model', '着用')
    ok, bad = compare_attrs(s_attr, o_attr, s_text, o_text)
    return ok, '・'.join(bad)[:300], {'元': [s_attr, s_text], '着用': [o_attr, o_text]}


# ===== 検品 v4（2026-11-28：外の2つの答え＋試作から） ===============================================
# 変えた所：①AI には数字や合否を答えさせない（袖は「点の位置」だけ返させ、長さは Python で測る）
# ②結果を 合格／不一致／判定不能／システム障害 に分ける（掲載は合格だけ）③402（残高切れ）が出たらその回は止める
# ④襟は名前でなく大まかな形の組で比べる ⑤文字の有無が同じ写真で食い違ったら、上半分を拡大・明暗を強めて1回だけ読み直す
# 平置きの袖を画素だけで測る試作は、半袖と長袖の数字が重なって使えなかった（Project の仕分け文書）。

class ApiStop(Exception):
    """残高切れ（402）など、この回はもう呼ばない方がよい故障"""


V4_STATUS = ('合格', '不一致', '判定不能', 'システム障害')
# 11/28 v4.2：ジャケットの襟を lapel と shirt_collar で呼び分けたので、折り返しのある襟は1つの組にする
COLLAR_GROUP = {'crew_neck': 'round', 'v_neck': 'v', 'polo_collar': 'collared', 'shirt_collar': 'collared',
                'hood': 'hood', 'turtleneck': 'stand', 'mock_neck': 'stand', 'stand_collar': 'stand',
                'lapel': 'collared', 'not_applicable': 'none', 'other': 'other'}
CLOSURE_GROUP = {'buttons': 'buttons_snaps', 'snaps': 'buttons_snaps'}   # 11/28 v4.2：コーチジャケットのスナップを buttons と呼んだ
V4_KEYS = ('garment_type', 'collar_type', 'front_closure', 'pattern_type', 'primary_color')   # 袖の名前（sleeve_length）は比べない
SLEEVE_SHORT_MAX = 0.52    # 袖（肩→袖口）÷ 身頃（首→裾）がこれ以下なら半袖の組（11/28 v4 の実測：着用の半袖T が 0.49 まで出たので 0.42→0.52）
SLEEVE_LONG_MIN = 0.62     # これ以上なら長袖の組。間は「中くらい」（肘丈・七分）
SLEEVE_LR_GAP = 0.20       # 左右の袖の割合がこれ以上違えば、点の位置が怪しいので判定不能
POINT_NAMES = ('neck_center', 'left_shoulder', 'right_shoulder', 'left_cuff', 'right_cuff', 'hem_center')
POINT_SCHEMA = {'type': 'OBJECT', 'properties': {n: {'type': 'OBJECT', 'properties': {
    'x': {'type': 'INTEGER'}, 'y': {'type': 'INTEGER'}, 'visible': {'type': 'BOOLEAN'}}, 'required': ['x', 'y', 'visible']}
    for n in POINT_NAMES}, 'required': list(POINT_NAMES)}


def points_prompt(who):
    return (f'This is a cropped photo of {who}. Return only the positions of these points ON THE GARMENT, '
            'as integer coordinates normalized to 0-1000 (x from the left edge, y from the top edge of THIS image): '
            'neck_center = center of the neckline where the collar meets the body; '
            'left_shoulder / right_shoulder = where each sleeve starts at the shoulder seam (left/right as seen in the image); '
            'left_cuff / right_cuff = center of the END of each sleeve of the GARMENT (not the hand, wrist or elbow of a person); '
            'hem_center = center of the bottom edge of the garment body. '
            'If a point is covered, folded or outside the image, set visible=false (still give your best x,y). '
            'Do not answer with typical positions; point to what is actually in this image.')


# 2026-12-13：ズボン（パンツ・ショーツ）は袖が無いので袖を測らない。代わりに 裾幅・ウエスト幅・股上 を「股下の長さ＝1」とした割合で比べる
# （着用の絵ではウエストが上着で隠れることが多いので、ウエストは両方見える時だけ比べる。股上は当てにならないので比べない。股下の実寸の長さは、あとの見比べの検品が実寸で見る）
LEG_TYPES = ('pants', 'shorts')
LEG_TOL = 0.30             # 割合の差（元の値に対する相対）がこれより大きければ不一致
LEG_WAIST_JUDGE = False    # ウエスト幅を合否に使うか。2026-12-13：着用は白Tを外に出して着せるのでウエストが隠れ、AI が当てずっぽうの点を返す
                           # （4枚とも着用の幅が 1.6〜2.0倍に出た。裾幅は ±5％ で合った）。測った値は記録に残し、合否には使わない
FLAT_TO_WORN = 2 / 3.141592653589793   # 平置きの幅＝脚まわりの半分。着用を正面から見た幅＝直径＝まわり÷π。だから 平置き×2/π ≒ 0.637 が着用の見かけの幅
                                       # （2026-12-13 実測：4枚とも 着用÷元＝0.61〜0.65 で、この値と合った）
LEG_POINT_NAMES = ('waist_left', 'waist_right', 'crotch', 'left_hem_outer', 'left_hem_inner', 'right_hem_inner', 'right_hem_outer')
LEG_MUST = ('crotch', 'left_hem_outer', 'left_hem_inner', 'right_hem_inner', 'right_hem_outer')   # 見えないと測れない点
LEG_POINT_SCHEMA = {'type': 'OBJECT', 'properties': {n: {'type': 'OBJECT', 'properties': {
    'x': {'type': 'INTEGER'}, 'y': {'type': 'INTEGER'}, 'visible': {'type': 'BOOLEAN'}}, 'required': ['x', 'y', 'visible']}
    for n in LEG_POINT_NAMES}, 'required': list(LEG_POINT_NAMES)}


def leg_points_prompt(who):
    return (f'This is a cropped photo of {who} (trousers / pants / shorts). Return only the positions of these points ON THE GARMENT, '
            'as integer coordinates normalized to 0-1000 (x from the left edge, y from the top edge of THIS image): '
            'waist_left / waist_right = the two ends of the top edge of the waistband (left/right as seen in the image); '
            'crotch = the point where the two legs join (the bottom of the crotch seam); '
            'left_hem_outer / left_hem_inner = the two ends of the bottom opening of the LEFT leg as seen in the image '
            '(outer = the side away from the other leg, inner = the side toward the other leg); '
            'right_hem_inner / right_hem_outer = the same for the RIGHT leg as seen in the image. '
            'If a point is covered (for example the waist hidden under a shirt), folded or outside the image, set visible=false (still give your best x,y). '
            'Do not answer with typical positions; point to what is actually in this image.')


def leg_from_points(pts, w, h):
    """ズボンの点（0〜1000）と画像の大きさ → ({'hem':裾幅÷股下, 'waist':ウエスト幅÷股下 or None, 'rise':股上÷股下 or None}, 理由)。
    決められない時は (None, 理由)。純粋関数・テスト対象。ウエストは2点とも見える時だけ"""
    pts = pts or {}

    def ok(n):
        q = pts.get(n) or {}
        return bool(q.get('visible')) and isinstance(q.get('x'), (int, float)) and isinstance(q.get('y'), (int, float))
    for n in LEG_MUST:
        if not ok(n):
            return None, f'{n} が見えない'
    xy = {n: (pts[n]['x'] * w / 1000, pts[n]['y'] * h / 1000) for n in LEG_POINT_NAMES if ok(n)}
    dist = lambda a, b: ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5
    hem_mid = (sum(xy[n][0] for n in LEG_MUST[1:]) / 4, sum(xy[n][1] for n in LEG_MUST[1:]) / 4)
    inseam = dist(xy['crotch'], hem_mid)
    if inseam < 0.15 * h:
        return None, '股下が短すぎる（点が怪しい）'
    hem = (dist(xy['left_hem_outer'], xy['left_hem_inner']) + dist(xy['right_hem_inner'], xy['right_hem_outer'])) / 2 / inseam
    out = {'hem': round(hem, 3), 'waist': None, 'rise': None}
    if ok('waist_left') and ok('waist_right'):
        out['waist'] = round(dist(xy['waist_left'], xy['waist_right']) / inseam, 3)
        wm = ((xy['waist_left'][0] + xy['waist_right'][0]) / 2, (xy['waist_left'][1] + xy['waist_right'][1]) / 2)
        out['rise'] = round(dist(wm, xy['crotch']) / inseam, 3)
    return out, ''


def compare_legs(s_leg, o_leg, tol=LEG_TOL):
    """元（平置き）と着用のズボンの割合を比べる → (違いの理由のリスト, 分からない理由のリスト)。純粋関数・テスト対象。
    元の幅は平置きなので 2/π を掛けて、着用を正面から見た幅にそろえてから比べる。
    比べるのは 裾幅。ウエスト幅は LEG_WAIST_JUDGE が True の時だけ（両方見える時のみ）。股上は着用でウエストが隠れると点が当てにならないので比べない（測った値は記録に残る）"""
    diff, unsure = [], []
    (s, sw), (o, ow) = s_leg or (None, '無い'), o_leg or (None, '無い')
    if not s or not o:
        return diff, [f'ズボンの裾幅・股下が測れない（元：{sw or "測れた"}・着用：{ow or "測れた"}）']
    for key, ja in (('hem', '裾幅（股下に対する割合）'), ('waist', 'ウエスト幅（股下に対する割合）')):
        if key == 'waist' and not LEG_WAIST_JUDGE:
            continue
        a, b = s.get(key), o.get(key)
        if a is None or b is None:
            continue   # ウエストは着用で上着に隠れることが多い。見える時だけ比べる
        a = a * FLAT_TO_WORN
        if a > 0 and abs(a - b) / a > tol:
            diff.append(f'{ja}が違う（元={round(a, 3)}（平置き×2/π）・着用={b}・許す差 {int(tol * 100)}％）')
    return diff, unsure


def sleeve_from_points(pts, w, h):
    """点の位置（0〜1000）と画像の大きさ → (袖の組, 割合, 理由)。純粋関数・テスト対象。
    組は 'short' / 'mid' / 'long'、決められない時は None と理由"""
    pts = pts or {}
    for n in POINT_NAMES:
        p = pts.get(n) or {}
        if not p.get('visible') or not isinstance(p.get('x'), (int, float)) or not isinstance(p.get('y'), (int, float)):
            return None, None, f'{n} が見えない'
    xy = {n: (pts[n]['x'] * w / 1000, pts[n]['y'] * h / 1000) for n in POINT_NAMES}
    dist = lambda a, b: ((xy[a][0] - xy[b][0]) ** 2 + (xy[a][1] - xy[b][1]) ** 2) ** 0.5
    body = dist('neck_center', 'hem_center')
    if body < 0.2 * h:
        return None, None, '身頃の長さが短すぎる（点が怪しい）'
    rl, rr = dist('left_shoulder', 'left_cuff') / body, dist('right_shoulder', 'right_cuff') / body
    if abs(rl - rr) >= SLEEVE_LR_GAP:
        return None, round((rl + rr) / 2, 2), f'左右の袖の割合が違いすぎる（{rl:.2f}・{rr:.2f}）'
    r = (rl + rr) / 2
    cls = 'short' if r <= SLEEVE_SHORT_MAX else 'long' if r >= SLEEVE_LONG_MIN else 'mid'
    return cls, round(r, 2), ''


def compare_v4(src, out, src_text, out_text, s_sleeve, o_sleeve, sleeve_tol=None, leg=None):
    """→（状態, 理由のリスト）。状態は 合格／不一致／判定不能。純粋関数・テスト対象。
    はっきりした違いが1つでもあれば「不一致」、違いは無いが分からない所があれば「判定不能」。
    sleeve_tol（2026-12-07）：元の袖の割合が確かな元（実寸の袖丈÷着丈・袖を広げた写真）から取れた時は、組（short/mid/long）でなく
    割合の差で比べる（差が sleeve_tol より大きいか、半袖と長袖に分かれたら不一致）。"""
    diff, unsure = [], []
    src, out, src_text, out_text = src or {}, out or {}, src_text or {}, out_text or {}
    for k in V4_KEYS:
        a, b = str(src.get(k, '')).lower(), str(out.get(k, '')).lower()
        if a in UNSURE or b in UNSURE:
            unsure.append(f'{JA[k]}が分からない（元={a or "無回答"}・着用={b or "無回答"}）')
        elif k == 'garment_type':
            if GARMENT_GROUP.get(a, a) != GARMENT_GROUP.get(b, b):
                diff.append(f'{JA[k]}が違う（元={a}・着用={b}）')
        elif k == 'collar_type':
            if COLLAR_GROUP.get(a, a) != COLLAR_GROUP.get(b, b):
                diff.append(f'{JA[k]}の形が違う（元={a}・着用={b}）')
        elif k == 'front_closure':
            if CLOSURE_GROUP.get(a, a) != CLOSURE_GROUP.get(b, b):
                diff.append(f'{JA[k]}が違う（元={a}・着用={b}）')
        elif k == 'pattern_type':
            if a != b and not ({a, b} & LOOSE_PATTERNS):
                diff.append(f'{JA[k]}が違う（元={a}・着用={b}）')
        elif k == 'primary_color':
            if not (_near_color(a, b) or 'multicolor' in (a, b)):
                diff.append(f'{JA[k]}が違う（元={a}・着用={b}）')
        elif a != b:
            diff.append(f'{JA[k]}が違う（元={a}・着用={b}）')
    # 袖：点の位置から Python で測った組で比べる
    (sc, sr, sw), (oc, orr, ow) = s_sleeve or (None, None, '無い'), o_sleeve or (None, None, '無い')
    ga, gb = str(src.get('garment_type', '')).lower(), str(out.get('garment_type', '')).lower()
    if ga in LEG_TYPES and gb in LEG_TYPES:
        # 2026-12-13：ズボンは袖を測らない。裾幅・ウエスト幅・股上を、股下の長さ＝1の割合で比べる（leg＝(元の測り, 着用の測り)）
        d2, u2 = compare_legs(*(leg or (None, None)))
        diff += d2; unsure += u2
    elif GARMENT_GROUP.get(ga) == 'bottom' and GARMENT_GROUP.get(gb) == 'bottom':
        pass   # スカートも袖が無い（脚の測りは無い。丈・太さはあとの見比べの検品が実寸で見る）
    elif str(src.get('sleeve_length', '')).lower() == 'sleeveless' and str(out.get('sleeve_length', '')).lower() == 'sleeveless':
        pass   # 2026-12-07：ベストなど袖の無い服は、両方とも「袖なし」なら袖を測らない（袖口の点が無いので、今までは必ず判定不能だった）
    elif sleeve_tol is not None and sc and oc and sr is not None and orr is not None:
        if abs(sr - orr) > sleeve_tol or {sc, oc} == {'short', 'long'}:
            diff.append(f'袖の長さが違う（元={sr}・着用={orr}・許す差 {sleeve_tol}）')
    elif sc and oc:
        if sc != oc:
            diff.append(f'袖の長さが違う（元={sc} {sr}・着用={oc} {orr}）')
        elif sc == 'mid':
            unsure.append(f'袖が中くらいの長さで決めきれない（元={sr}・着用={orr}）')
    else:
        unsure.append(f'袖の長さが測れない（元：{sw or sc}・着用：{ow or oc}）')
    # ポケット：hidden は「無い」と扱わない
    if src.get('pocket_status') != 'exact' or out.get('pocket_status') != 'exact':
        unsure.append(f'ポケットが数えられない（元={src.get("pocket_status")}・着用={out.get("pocket_status")}）')
    elif src.get('pocket_count') != out.get('pocket_count'):
        diff.append(f'ポケットの数が違う（元={src.get("pocket_count")}・着用={out.get("pocket_count")}）')
    # 文字：それぞれの写真の「文字だけの読み」（食い違いは読み直し済み）で比べる
    ps, po = str(src_text.get('text_presence', '')).lower(), str(out_text.get('text_presence', '')).lower()
    if ps not in ('present', 'absent') or po not in ('present', 'absent'):
        unsure.append(f'文字の有無が定まらない（元={ps or "無回答"}・着用={po or "無回答"}）')
    elif ps != po:
        diff.append(f'文字の有無が違う（元={ps}・着用={po}）')
    elif ps == 'present':
        a, b = norm_text(src_text.get('text_transcription')), norm_text(out_text.get('text_transcription'))
        if a and b and a != b:
            diff.append(f'文字が違う（元「{a}」・着用「{b}」）')
        if out_text.get('letters_legible') == 'no':
            diff.append('着用の写真の文字が崩れている')
        for name, txt in (('元', src_text), ('着用', out_text)):
            if txt.get('letters_legible') not in ('yes', 'no') or txt.get('text_fully_visible') != 'yes' \
                    or (txt is src_text and txt.get('letters_legible') == 'no'):
                unsure.append(f'{name}の写真の文字が読み切れない（読める={txt.get("letters_legible")}・全部見える={txt.get("text_fully_visible")}）')
        if not a or not b:
            unsure.append('文字の書き起こしが空')
    if diff:
        return '不一致', diff + unsure
    if unsure:
        return '判定不能', unsure
    return '合格', []


def reread_text(im, sku, budget, who, label):
    """文字の有無が食い違った時の読み直し：服の上60%を2倍に拡大し、明暗を強めて1回だけ読む"""
    from PIL import ImageOps
    W, H = im.size
    part = ImageOps.autocontrast(im.crop((0, 0, W, int(H * 0.6))), cutoff=1)
    part = part.resize((W * 2, int(H * 0.6) * 2))
    part.thumbnail((1536, 1536))
    res, _ = gemini_logged(budget, sku, f'検品v4 {label}の文字の読み直し', TEXT_MODEL, [img_part(part, 92), {'text': text_read_prompt(who)}],
                           {'temperature': 0, 'responseMimeType': 'application/json', 'responseSchema': TEXT_SCHEMA,
                            'maxOutputTokens': 1500, 'thinkingConfig': {'thinkingBudget': 1024}})
    try:
        return json_of(res)
    except Exception:
        return {}


def settle_text(attrs, txt, again_fn):
    """同じ写真の2回の読み（特徴の書き出し・文字だけの読み）が食い違ったら、読み直し1回の結果で決める。
    読み直しが「文字だけの読み」と同じなら採用、違えば「定まらない」にする（純粋に近い関数・テスト対象）"""
    p1, p2 = str(attrs.get('text_presence', '')).lower(), str(txt.get('text_presence', '')).lower()
    if p1 == p2 and p1 in ('present', 'absent'):
        return txt, ''
    again = again_fn() or {}
    p3 = str(again.get('text_presence', '')).lower()
    if p3 in ('present', 'absent') and p3 == p2:
        return txt, f'読み直しで{p3}に決定'
    if p3 in ('present', 'absent') and p3 == p1:
        return again, f'読み直しで{p3}に決定'
    return dict(txt, text_presence='unclear'), f'読み直しても定まらない（{p1}・{p2}・{p3}）'


def garment_points(im, sku, budget, who, label):
    big = im.copy(); big.thumbnail((1024, 1024))
    res, _ = gemini_logged(budget, sku, f'検品v4 {label}の袖の点', TEXT_MODEL, [img_part(big, 90), {'text': points_prompt(who)}],
                           {'temperature': 0, 'responseMimeType': 'application/json', 'responseSchema': POINT_SCHEMA,
                            'maxOutputTokens': 1500, 'thinkingConfig': {'thinkingBudget': 512}})
    try:
        pts = json_of(res)
    except Exception:
        pts = {}
    return pts, sleeve_from_points(pts, *im.size)


def garment_leg_points(im, sku, budget, who, label):
    big = im.copy(); big.thumbnail((1024, 1024))
    res, _ = gemini_logged(budget, sku, f'検品v5 {label}のズボンの点', TEXT_MODEL, [img_part(big, 90), {'text': leg_points_prompt(who)}],
                           {'temperature': 0, 'responseMimeType': 'application/json', 'responseSchema': LEG_POINT_SCHEMA,
                            'maxOutputTokens': 1500, 'thinkingConfig': {'thinkingBudget': 512}})
    try:
        pts = json_of(res)
    except Exception:
        pts = {}
    return pts, leg_from_points(pts, *im.size)


def _api(fn, *a):
    try:
        return fn(*a)
    except RuntimeError as e:
        if 'HTTP 402' in str(e) or 'HTTP 429' in str(e):
            raise ApiStop(str(e)[:160])
        raise


POCKET_SCHEMA = {'type': 'OBJECT', 'properties': {
    'pocket_count': {'type': 'INTEGER'}, 'pocket_status': {'type': 'STRING', 'enum': ['exact', 'unclear']}},
    'required': ['pocket_count', 'pocket_status']}


def pocket_count_prompt(n):
    return (f'Image 1 shows a whole second-hand garment. Images 2 to {n} are close-ups of the SAME garment (not other garments). '
            'Count the pockets on the OUTSIDE of the garment that would be visible from the front when it is worn '
            '(patch, flap, welt and zip pockets; not inside pockets). Count each pocket only once even if it appears in several images. '
            'If you cannot be sure, set pocket_status to "unclear". Return JSON only: {"pocket_count": number, "pocket_status": "exact|unclear"}')


def count_pockets_refs(front, details, sku, budget):
    """正面＋細部（ポケット）の写真でポケットを数える →（数, 'exact'|'unclear'）。2026-12-07：v2_front だけで数えると隠れたポケットを数え違えたため"""
    parts = []
    for im in [front] + list(details):
        x = im.copy(); x.thumbnail((1024, 1024)); parts.append(img_part(x, 88))
    res, _ = gemini_logged(budget, sku, '検品 ポケットを細部の写真で数える', TEXT_MODEL, parts + [{'text': pocket_count_prompt(len(parts))}],
                           {'temperature': 0, 'responseMimeType': 'application/json', 'responseSchema': POCKET_SCHEMA,
                            'maxOutputTokens': 600, 'thinkingConfig': {'thinkingBudget': 512}})
    try:
        j = json_of(res)
        j = j[0] if isinstance(j, list) and j else j
        return int(j.get('pocket_count')), str(j.get('pocket_status'))
    except Exception:
        return None, 'unclear'


def tryon_check_v4(src, out, sku, budget, refs=None, p=None):
    """→（状態, 理由, 書き出しの中身）。refs（2026-12-07）があれば、元の袖の割合を 実寸（袖丈÷着丈）→袖を広げた写真→正面（袖を広げた物）の順で決めて
    割合の差で比べ、ポケットは正面＋細部の写真で数え直す"""
    src_c = _api(crop_to_garment, src, sku, budget, 'the single garment for sale in this photo (the clothing item only, not hangers or background)')
    hint_bottom = bool(p) and p.get('genre') == 'bottoms'   # 2026-12-13：ズボンと分かっていれば、袖の点は頼まない
    s_attr, s_text = _api(extract_garment, src_c, sku, budget, 'a second-hand garment laid flat for sale', '元', not hint_bottom)
    gtype = s_attr.get('garment_type', 'garment')
    out_c = _api(crop_to_garment, out, sku, budget, f'the {gtype} the model is wearing (only that garment, not the other clothes)')
    o_attr, o_text = _api(extract_garment, out_c, sku, budget, f'a {gtype} worn by a model', '着用', not hint_bottom)
    s_text, s_note = settle_text(s_attr, s_text, lambda: _api(reread_text, src_c, sku, budget, 'a second-hand garment for sale', '元'))
    o_text, o_note = settle_text(o_attr, o_text, lambda: _api(reread_text, out_c, sku, budget, f'a {gtype} worn by a model', '着用'))
    # v4.1：袖の点は特徴と同じ呼び出しで取る（別の呼び出しは 10点で約5円かかっていた）
    s_pts, o_pts = s_attr.pop('points', {}) or {}, o_attr.pop('points', {}) or {}
    s_sl, o_sl = sleeve_from_points(s_pts, *src_c.size), sleeve_from_points(o_pts, *out_c.size)
    tol, sl_from, pk_note, collar_note = None, '正面（v2_front）', '', ''
    if refs:
        r = spec_sleeve_ratio(p)
        sl_im = next((im for _u, role, im in refs.get('images') or [] if role == 'sleeve'), None)
        if r is not None:
            s_sl, tol, sl_from = (sleeve_class(r), r, ''), SLEEVE_REF_TOL, '実寸（袖丈÷着丈）'
        else:
            got = None
            if sl_im is not None:
                _pts, got = _api(garment_points, sl_im, sku, budget, 'a second-hand garment laid flat for sale', '元（袖を広げた写真）')
            if got and got[0]:
                s_sl, tol, sl_from = got, SLEEVE_REF_TOL, '袖を広げた写真'
            elif refs.get('front_spread') and s_sl and s_sl[0]:
                tol, sl_from = SLEEVE_REF_TOL, '正面（袖を広げた物）'
        # 2026-12-07 夕方：えりの写真が参照にある時は、えりの形を名前（shirt_collar／hood）で比べず、部品ごとの検品（えり＝えりの写真）で決める。
        # K11450 は実物どおり「グレーのシャツのえり＋後ろに垂れたネイビーのフード」に描けたが、着用の絵の書き出しが hood と呼んで落ちた
        if any(role == 'collar' for _u, role, _im in refs.get('images') or []):
            a, b = str(s_attr.get('collar_type', '')).lower(), str(o_attr.get('collar_type', '')).lower()
            if COLLAR_GROUP.get(a, a) != COLLAR_GROUP.get(b, b) and a not in UNSURE and b not in UNSURE:
                collar_note = f'えりの名前は元={a}・着用={b}（えりの写真との部品ごとの検品で決める）'
                o_attr['collar_type'] = s_attr.get('collar_type')
        pk = [im for _u, role, im in refs.get('images') or [] if role == 'pockets']
        if pk:
            n, st = _api(count_pockets_refs, src_c, pk, sku, budget)
            pk_note = f'細部の写真で数えた：{n}（{st}）・v2_front だけ：{s_attr.get("pocket_count")}（{s_attr.get("pocket_status")}）'
            if st == 'exact' and n is not None:
                s_attr['pocket_count'], s_attr['pocket_status'] = n, 'exact'
    leg, s_lp, o_lp = None, {}, {}
    if str(s_attr.get('garment_type', '')).lower() in LEG_TYPES and str(o_attr.get('garment_type', '')).lower() in LEG_TYPES:
        s_lp, s_leg = _api(garment_leg_points, src_c, sku, budget, 'a second-hand pair of trousers laid flat for sale', '元')
        o_lp, o_leg = _api(garment_leg_points, out_c, sku, budget, f'a {gtype} worn by a model', '着用')
        leg = (s_leg, o_leg)
        s_sl = o_sl = (None, None, 'ズボンなので袖は測らない')
    status, why = compare_v4(s_attr, o_attr, s_text, o_text, s_sl, o_sl, tol, leg)
    detail = {'元': {'特徴': s_attr, '文字': s_text, '文字のメモ': s_note, '袖の点': s_pts, '袖': s_sl, '袖の元': sl_from, 'ポケットのメモ': pk_note, 'えりのメモ': collar_note},
              '着用': {'特徴': o_attr, '文字': o_text, '文字のメモ': o_note, '袖の点': o_pts, '袖': o_sl}}
    if leg:
        for k, lp, (m, why_l) in (('元', s_lp, leg[0]), ('着用', o_lp, leg[1])):
            detail[k]['ズボンの点'], detail[k]['ズボンの測り'], detail[k]['ズボンのメモ'] = lp, m, why_l
    return status, '・'.join(why)[:400], detail


# ===== 部品ごとの検品（2026-12-07 14:13 龍さん「写真を選ぶ仕組みのルールを整える」） ==========================
# 着用の絵の部品を、その部品の参照写真と1つずつ比べる（えり＝えりの写真・ポケット＝ポケットの写真…）。
# 袖は割合で（v4）、背面は正面の絵に写らないので、ここでは見ない。えりは必ず「同じ」が要る（見えない・分からないも通さない）。
PART_CHECK_ROLES = ('collar', 'buttons', 'pockets', 'cuff', 'hem')
PART_MUST_SAME = ('collar',)
PART_ANSWERS = ('same', 'different', 'hidden', 'unsure')
PART_DESC = {'collar': 'the collar / neckline: shape, size and material (a collar replaced by a hood, or a hood worn up on the head, is "different"; '
                       'a hood hanging down behind the collar is fine only if the close-up also shows that hood)',
             'buttons': 'the buttons / snaps / zip: type, color, number and spacing',
             'pockets': 'the pockets: number, position and shape (flaps, zips)',
             'cuff': 'the cuffs: shape and material', 'hem': 'the hem: shape and finish'}
PART_NAME = {'collar': 'collar / neckline', 'buttons': 'buttons / closures', 'pockets': 'pockets', 'cuff': 'cuffs', 'hem': 'hem'}


def part_check_roles(refs):
    """部品ごとの検品で見る［(役割, 画像)］（参照の順・純粋関数・テスト対象）"""
    return [(r, im) for _u, r, im in (refs or {}).get('images') or [] if r in PART_CHECK_ROLES]


def part_check_prompt(roles):
    n = len(roles)
    lines = ' '.join(f'Image {i + 2} is a real close-up of the ORIGINAL {PART_NAME[r]}: compare "{r}" = {PART_DESC[r]}.' for i, r in enumerate(roles))
    keys = ', '.join(f'"{r}": "same|different|hidden|unsure"' for r in roles)
    return ('Image 1 is an AI-generated photo of a model wearing a real one-of-a-kind second-hand garment. '
            f'Images 2 to {n + 1} are real close-up photos of parts of that ORIGINAL garment (the same garment, not other garments). '
            + lines + ' For each part, look ONLY at that part in image 1 and compare it with its close-up. '
            'Answer "same" if it matches, "different" if it is clearly a different shape/type/number, "hidden" if that part is not visible in image 1, '
            '"unsure" if you cannot tell. '
            f'Return JSON only: {{"parts": {{{keys}}}, "problem": "short reason in Japanese, empty if all same"}}')


def part_status(j, roles):
    """部品ごとの検品の返事 →（状態, 理由）。純粋関数・テスト対象。
    different が1つでもあれば不一致。えり（PART_MUST_SAME）が same 以外なら判定不能。ほかの部品の hidden・unsure は通す（腕で隠れることがある）"""
    if isinstance(j, list):
        j = j[0] if j else {}
    got = (j or {}).get('parts') or {}
    ans = {r: str(got.get(r, '')).strip().lower() for r in roles}
    diff = [r for r in roles if ans[r] == 'different']
    if diff:
        return '不一致', ('部品が違う：' + '・'.join(f'{r}={ans[r]}' for r in diff) + ' ' + str((j or {}).get('problem', ''))).strip()[:200]
    must = [r for r in roles if r in PART_MUST_SAME and ans[r] != 'same']
    if must:
        return '判定不能', ('えりを確かめられない：' + '・'.join(f'{r}={ans[r] or "無回答"}' for r in must)).strip()[:200]
    return '合格', ''


def tryon_part_check(out, refs, sku, budget):
    """着用の絵の部品を、対応する参照写真と1つずつ比べる →（状態, 理由, 返事）。見る部品が無ければ（'合格', '', {}）で呼ばない"""
    pr = part_check_roles(refs)
    if not pr:
        return '合格', '', {}
    roles = [r for r, _ in pr]
    b = out.copy(); b.thumbnail((1024, 1024))
    extra = []
    for _r, im in pr:
        x = im.copy(); x.thumbnail((768, 768)); extra.append(img_part(x, 85))
    res, _ = _api(gemini_logged, budget, sku, f'検品 部品ごと（{"・".join(roles)}）', TEXT_MODEL,
                  [img_part(b)] + extra + [{'text': part_check_prompt(roles)}],
                  {'temperature': 0, 'responseMimeType': 'application/json', 'maxOutputTokens': 800,
                   'thinkingConfig': {'thinkingBudget': 512}})
    try:
        j = json_of(res)
    except Exception:
        return '判定不能', f'部品ごとの検品の返事が読めない：{text_of(res)[:80]}', {}
    st, why = part_status(j, roles)
    return st, why, j


STATUS_ORDER = ('不一致', 'システム障害', '判定不能', '合格')   # 2つの検品の結果を合わせる時は、左ほど強い


def combine_status(*sts):
    """2つの検品の状態を合わせる（純粋関数・テスト対象）。1つでも不一致なら不一致・全部合格の時だけ合格"""
    for s in STATUS_ORDER:
        if s in sts:
            return s
    return 'システム障害'


def tryon_check_one(src, out, sku, budget, p=None, pose='front', refs=None):
    """検品 v5（2026-12-07）→（状態, 理由, 中身）。v4.2（1枚ずつ書き出して Python で比べる）に合格した物だけ、
    2枚を見比べる検品（CHECK_ITEMS：太さ・丈・ボタンとポケットの数と並び ほか・実寸つき）を足す。両方とも合格で「合格」。
    胸から上（bust）は袖・裾が写らず v4.2 が測れないので、見比べの検品（丈・袖を除く）だけ。"""
    if pose == 'bust':
        st, why, j = tryon_fit_check(src, out, sku, budget, p, pose)
        return st, why, {'見比べ': j, '検品': 'v5（見比べだけ）'}
    st4, why4, det = tryon_check_v4(src, out, sku, budget, refs, p) if refs else tryon_check_v4(src, out, sku, budget)
    det = dict(det or {}, 検品='v5' + ('（参照つき・部品ごと）' if refs else ''))
    if st4 != '合格':
        return st4, why4, det
    if refs and part_check_roles(refs):
        # 2026-12-07：部品ごとの検品（えり＝えりの写真・ポケット＝ポケットの写真…）。v4 に合格した物だけ
        stp, whyp, jp = tryon_part_check(out, refs, sku, budget)
        det['部品ごと'] = jp
        if stp != '合格':
            return stp, whyp, det
    st, why, j = tryon_fit_check(src, out, sku, budget, p, pose, refs) if refs else tryon_fit_check(src, out, sku, budget, p, pose)
    det['見比べ'] = j
    return combine_status(st4, st), why, det


CHECK_NAME_RX = r'(K\d{5})_([MF]0[1-8])(?:_(cheap|pro|back|bust))?\.jpg$'   # 2026-12-07：正面・安い型・上の型・後ろ姿・胸から上を検品する


def check_target(name):
    """ファイル名 →（品番, モデル, 向き, 元の写真の名前）。検品しない名前は None（純粋関数・テスト対象）"""
    m = re.match(CHECK_NAME_RX, name)
    if not m:
        return None
    pose = m.group(3) if m.group(3) in ('back', 'bust') else 'front'
    return m.group(1), m.group(2), pose, f'{m.group(1)}_src_back.jpg' if pose == 'back' else f'{m.group(1)}_src.jpg'


def check_tryon_folder(budget, products=None):
    from PIL import Image
    folders = re.findall(r'\b(\d{8})\b', open(TRYCHECK_FILE, encoding='utf-8').read())
    by = {str(p.get('sku', '')).upper(): p for p in (products or [])}
    stopped = ''
    for f in folders:
        od = os.path.join(TRYON_DIR, f)
        if not os.path.isdir(od):
            log(f'検品：{od} が無い'); continue
        rows, details, count = [], {}, {k: 0 for k in V4_STATUS}
        for name in sorted(os.listdir(od)):
            t = check_target(name)
            if not t:
                continue
            sku, _mid, pose, src_name = t
            src = os.path.join(od, src_name)
            if stopped:
                status, why, detail = 'システム障害', f'この回は止めた：{stopped}', {}
            elif not os.path.exists(src) or not budget.can_spend(TRYON_CHECK_YEN):
                status, why, detail = 'システム障害', f'元の写真（{src_name}）が無い・お金の上限', {}
            else:
                try:
                    # 2026-12-07：正面（12/6 の4人）は、写真の仕分けのキャッシュがあれば参照の写真も使う（ここでは仕分けの AI は呼ばない）
                    refs = tryon_refs(by[sku], budget, None, True) if pose == 'front' and _mid in MODEL_V2 and sku in by else None
                    status, why, detail = tryon_check_one(Image.open(src).convert('RGB'), Image.open(os.path.join(od, name)).convert('RGB'),
                                                          sku, budget, by.get(sku), pose, **({'refs': refs} if refs else {}))
                except ApiStop as e:
                    stopped = str(e)[:120]
                    status, why, detail = 'システム障害', f'残高切れ・回数の上限（この回の残りは呼ばない）：{stopped}', {}
                except Exception as e:
                    status, why, detail = 'システム障害', f'検品が途中で失敗：{str(e)[:120]}', {}
            count[status] += 1
            on_site = re.match(r'(K\d{5})_([MF]0[1-8])\.jpg$', name) and status == '合格'
            rows.append(f'{name}：{status}' + ('（載せてよい）' if on_site else '（載せない）') + (f'　{why}' if why else ''))
            details[name] = dict(detail, 状態=status)
            log(rows[-1])
        with open(os.path.join(od, 'CHECK.txt'), 'w', encoding='utf-8') as fh:
            fh.write(f'検品 v5（{now_jst():%Y-%m-%d %H:%M}・型 {TEXT_MODEL}・v4.2＋見比べ（太さ・丈）・載せるのは <品番>_<モデル>.jpg の合格だけ）　'
                     + '・'.join(f'{k}{v}' for k, v in count.items()) + '\n' + '\n'.join(rows) + '\n')
        with open(os.path.join(od, 'CHECK_detail.json'), 'w', encoding='utf-8') as fh:
            json.dump(details, fh, ensure_ascii=False, indent=1)
    os.remove(TRYCHECK_FILE)


# ===== 検品に合格した着用画像をサイトに載せる（2026-11-28） =======================================
# TRYPUBLISH_REQUEST に tryon の日付フォルダ名（例 20261127）を書くと、そのフォルダの CHECK_detail.json で
# 状態が「合格」の着用画像だけを、商品の2枚目に入れる（1枚目＝実物の写真はそのまま）。
# 画像の下に「AIで作成した着用イメージです」の帯を付ける。Google の商品フィード・構造化データ・一覧のカーソル写真には使わない（build_site.py）。
# 売り切れ・非公開・まだ背景をそろえる前の商品・もう着用画像がある商品には入れない。AI は呼ばない（お金はかからない）。
TRYPUB_FILE = os.path.join(COST_DIR, 'TRYPUBLISH_REQUEST')
AI_WEAR_NOTE = 'AIで作成した着用イメージです（実物は1枚目の写真）  AI-generated try-on image'


def publish_plan(products, details, folder):
    """→［(品番, モデル, 着用画像のファイル名)］（純粋関数・テスト対象）。合格だけ・載せてよい商品だけ"""
    by = {str(p.get('sku', '')).upper(): p for p in products}
    out = []
    for name, d in sorted((details or {}).items()):
        m = re.match(r'(K\d{5})_([MF]0[1-8])\.jpg$', name)
        if not m or (d or {}).get('状態') != '合格':
            continue
        p = by.get(m.group(1))
        # 2026-12-07：水曜の下書き（release=draft・published=false）にも入れてよい（ページに出るのは公開と一緒）。
        # 公開のとき背景をそろえる処理（process）は ai_wear を写真として扱わず、2枚目に残す（keep_ai_wear）
        hidden = p.get('published') is False and p.get('release') != 'draft' if p else True
        if (not p or p.get('status') != 'available' or hidden or p.get('noindex')
                or p.get('ai_wear') or not p.get('images') or is_target(p) or m.group(1) in [o[0] for o in out]):
            continue
        out.append((m.group(1), m.group(2), name))
    return out


def ai_wear_caption(im):
    """画像の下に帯を足して注記を書く（画像は切らない）"""
    from PIL import Image, ImageDraw, ImageFont
    W, H = im.size
    bar = max(56, W // 16)
    out = Image.new('RGB', (W, H + bar), BG)
    out.paste(im.convert('RGB'), (0, 0))
    d = ImageDraw.Draw(out)
    size = bar // 3
    f = ImageFont.truetype(FONT, size)
    while d.textlength(AI_WEAR_NOTE, font=f) > W * 0.94 and size > 12:
        size -= 1; f = ImageFont.truetype(FONT, size)
    d.text(((W - d.textlength(AI_WEAR_NOTE, font=f)) / 2, H + (bar - size) / 2 - 2), AI_WEAR_NOTE, fill=(90, 90, 90), font=f)
    return out


def publish_tryon(products):
    """→ 載せた件数。products をその場で書き換える（保存は呼び出し側）"""
    from PIL import Image
    n = 0
    for folder in re.findall(r'\b(\d{8})\b', open(TRYPUB_FILE, encoding='utf-8').read()):
        od = os.path.join(TRYON_DIR, folder)
        dp = os.path.join(od, 'CHECK_detail.json')
        if not os.path.exists(dp):
            log(f'載せる：{dp} が無い（先に検品を）'); continue
        lines = [f'サイトに載せた（{now_jst():%Y-%m-%d %H:%M}）']
        by = {str(p.get('sku', '')).upper(): p for p in products}
        for sku, mid, name in publish_plan(products, json.load(open(dp, encoding='utf-8')), folder):
            p = by[sku]
            rel_dir = os.path.dirname(p['images'][0]) if str(p['images'][0]).startswith('/assets/products/') else f'/assets/products/{sku.lower()}'
            url = f'{rel_dir}/ai_wear_{mid}.jpg'
            os.makedirs(os.path.join(ROOT, rel_dir.lstrip('/')), exist_ok=True)
            ai_wear_caption(Image.open(os.path.join(od, name))).save(os.path.join(ROOT, url.lstrip('/')), quality=88, optimize=True)
            p['images'] = p['images'][:1] + [url] + p['images'][1:]
            p['ai_wear'] = {'url': url, 'model': mid, 'checked': folder, 'check': 'v5'}
            n += 1
            lines.append(f'{sku}：{url}'); log(lines[-1])
        with open(os.path.join(od, 'PUBLISHED.txt'), 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines) + '\n')
    os.remove(TRYPUB_FILE)
    return n


def caption(im, text):
    from PIL import Image, ImageDraw, ImageFont
    W, H = im.size
    bar = 92
    out = Image.new('RGB', (W, H), BG)
    out.paste(im.crop((0, 0, W, H - bar)), (0, 0))
    d = ImageDraw.Draw(out)
    f = ImageFont.truetype(FONT, 30)
    d.text(((W - d.textlength(text, font=f)) / 2, H - bar + 28), text, fill=(90, 90, 90), font=f)
    return out


# ===== 対象の判定（純粋関数・テスト対象） ===========================================

def is_target(p, start=None):
    start = start or PHOTO_V2_FROM
    d = str(p.get('published_date', ''))
    if not re.match(r'^\d{4}-\d{2}-\d{2}', d):   # 「2026/10/01」などの形は比べられないので対象にしない
        return False
    return (p.get('status') == 'available' and p.get('published') is not False and not p.get('noindex')
            and d >= start and bool(p.get('images'))
            and (not p.get('photo_v2') or (p['photo_v2'].get('error') and p['photo_v2'].get('tries', 0) < 2)))   # 失敗は2回まで


def new_image_list(images, front_i, back_i, front_url, back_url, mannequin_url=None):
    """並び：1 正面（背景を揃えた）／2 マネキン（OKの時だけ）／3 背面（背景を揃えた）／4〜 残りの本物の写真（元のまま）"""
    rest = [u for k, u in enumerate(images) if k not in (front_i, back_i)]
    # 2026-12-09 オーナー「1枚目が裏」：正面が失敗して背面だけできた時も、1枚目は元の正面の写真にする（背面は正面の後ろ）。
    # 10-22 の「背面を1枚目に」はやめた（背景はそろっても、裏が1枚目だと何の服か分からないため）
    head = [front_url] if front_url else ([images[front_i]] if front_i >= 0 else [])
    if mannequin_url:
        head.append(mannequin_url)
    if back_url:
        head.append(back_url)
    elif back_i >= 0:
        head.append(images[back_i])
    return head + rest


def apply_approvals(products):
    """photo_v2.mannequin が "ok" になった商品は、マネキン画像を2枚目に入れる（人の確認が済んだもの）"""
    n = 0
    for p in products:
        v = p.get('photo_v2') or {}
        if v.get('mannequin') == 'ok' and v.get('mannequin_url') and v['mannequin_url'] not in p['images']:
            p['images'] = p['images'][:1] + [v['mannequin_url']] + p['images'][1:]
            n += 1
    return n


# ===== 本体 =========================================================================

def load_image(u):
    from PIL import Image
    if u.startswith('/'):
        path = os.path.join(ROOT, u.lstrip('/'))
        if os.path.exists(path):
            return Image.open(path).convert('RGB')
        u = SITE + u
    req = urllib.request.Request(u, headers={'User-Agent': 'kobanzame-site-bot'})
    with urllib.request.urlopen(req, timeout=30) as r:
        return Image.open(io.BytesIO(r.read())).convert('RGB')


# ===== 写真の向きを直す（2026-11-29） ===================================================
# 床に置いて真上から撮ると、スマホが縦横を取り違えて「首が右（左）」の横向き写真になることがある
# （2026-11-28 龍さん「この商品たくさんの写真が横向きです」・5商品31枚を手で直した）。
# v1（#183）は「服の上が写真のどの辺にあるか」を聞いたが、試験で 96枚中 当たり45・外れ39（左右の取り違えが多い）だったので止めた。
# v2：1枚の写真を 0・90・180・270度 回した4つを並べた1枚の絵を作り、「服がまっすぐ立っているのはどれか」を選ばせる。
#     回すと決めた写真は、回したあとの写真で並べ順を変えてもう一度選ばせ、「回さないもの」が選ばれた時だけ保存する（2回聞く）。
# ORIENT_ON が True になるまでは、新しい商品の写真は回さない（試験 ORIENT_TEST_REQUEST だけ動く）。
ORIENT_ON = False          # 試験で外れ0・当たり9割以上を確かめてから True にする（別の PR）
ORIENT_DEGS = (0, 90, 180, 270)   # PIL の rotate は左回り
ORIENT_LABELS = 'ABCD'
ORIENT_SCHEMA = {'type': 'OBJECT', 'properties': {'upright': {'type': 'STRING', 'enum': list(ORIENT_LABELS) + ['unclear']}},
                 'required': ['upright']}
ORIENT_TEST_FILE = os.path.join(COST_DIR, 'ORIENT_TEST_REQUEST')   # 品番を書くと、向きの見分けを試すだけ（サイトは変えない）
ORIENT_TEST_DIR = os.path.join(COST_DIR, 'orient_test')


def orient_panel(im, order):
    """写真を order の度数で回した4つを 2×2 に並べ、A〜D の文字を付けた1枚の絵にする"""
    from PIL import Image, ImageDraw
    cell = 320
    sheet = Image.new('RGB', (cell * 2, cell * 2 + 40), (255, 255, 255))
    dr = ImageDraw.Draw(sheet)
    for k, d in enumerate(order):
        t = im.rotate(d, expand=True); t.thumbnail((cell - 30, cell - 30))
        x, y = (k % 2) * cell, (k // 2) * (cell + 20)
        sheet.paste(t, (x + (cell - t.size[0]) // 2, y + 22 + (cell - 30 - t.size[1]) // 2))
        dr.rectangle([x + 4, y + 2, x + 26, y + 20], fill=(0, 0, 0))
        dr.text((x + 10, y + 5), ORIENT_LABELS[k], fill=(255, 255, 255))
    return sheet


def pick_upright(im, order, sku, budget, label):
    """4つの向きから「まっすぐ」を選ばせ、その度数を返す（分からない・読めない時は None）"""
    prompt = ('This picture shows the SAME photo of a used garment four times (A, B, C, D), each rotated differently. '
              'Which one shows the garment UPRIGHT, as a person would see it hanging or laid flat: neck/collar at the TOP for tops, '
              'jackets and dresses; waistband at the TOP for pants and skirts? If the photo is a close-up where you cannot tell '
              '(tag, label, fabric texture, button, zipper), answer "unclear". Do not guess.')
    res, _ = gemini_logged(budget, sku, f'写真の向き{label}', TEXT_MODEL, [img_part(orient_panel(im, order), 85), {'text': prompt}],
                           {'temperature': 0, 'responseMimeType': 'application/json', 'responseSchema': ORIENT_SCHEMA,
                            'maxOutputTokens': 100, 'thinkingConfig': {'thinkingBudget': 0}})
    try:
        a = json_of(res).get('upright')
    except Exception as e:
        log(f'{sku}: 写真の向きの答えが読めない（回さない）：{e!r}')
        return None
    return order[ORIENT_LABELS.index(a)] if a in ORIENT_LABELS else None


def orient_order(n):
    """並べ順を写真ごとにずらす（いつも同じ位置ばかり選ぶくせを避ける）"""
    return ORIENT_DEGS[n % 4:] + ORIENT_DEGS[:n % 4]


def fix_orientation(p, images, budget):
    """横・逆さの写真をその場で回して保存する → {写真の番号: 回した度数}。images も回した写真に入れ替える"""
    if not ORIENT_ON or p.get('genre') not in CLOTHES:
        return {}
    sku = p['sku']
    done = {}
    for i, u in enumerate(p['images'][:len(images)]):
        path = os.path.join(ROOT, u.lstrip('/'))
        if not u.startswith('/assets/products/') or not os.path.exists(path):
            continue
        d = pick_upright(images[i], orient_order(i), sku, budget, '1回目')
        if not d:
            continue
        turned = images[i].rotate(d, expand=True)
        if pick_upright(turned, orient_order(i + 2), sku, budget, '2回目（回したあと）') != 0:
            log(f'{sku}: 写真{i + 1}は2回目の確認で「まっすぐ」にならなかったので、元のまま（1回目={d}度）')
            continue
        turned.save(path, 'JPEG', quality=90, optimize=True)
        images[i] = turned
        done[i] = d
        stem = os.path.splitext(os.path.basename(path))[0]
        for w in (os.path.join(os.path.dirname(path), 'thumb', stem + '.webp'),):
            if os.path.exists(w):
                os.remove(w)   # 一覧の小さい版はサイトの作り直しで正しい向きで作り直される
        thumb = os.path.join(os.path.dirname(path), 'thumb.jpg')
        if i == 0 and os.path.exists(thumb):   # thumb.jpg は1枚目から作られているので同じだけ回す
            from PIL import Image
            Image.open(thumb).convert('RGB').rotate(d, expand=True).save(thumb, 'JPEG', quality=90, optimize=True)
            tw = os.path.join(os.path.dirname(path), 'thumb', 'thumb.webp')
            if os.path.exists(tw):
                os.remove(tw)
    if done:
        log(f'{sku}: 横・逆さの写真 {len(done)}枚の向きを直しました：' + '・'.join(f'{i + 1}枚目を左に{d}度' for i, d in done.items()))
    return done


def orient_test(products, budget):
    """ORIENT_TEST_REQUEST の品番の写真を、わざと決まった向きに回して聞き、当たるかを数える（サイトは変えない）。
    本番と同じ2回聞きで「最後に保存されるか」まで数える：当たり＝正しく直る／見送り＝回さない／外れ＝間違った向きで保存される"""
    want = re.findall(r'\bK\d{5}\b', open(ORIENT_TEST_FILE, encoding='utf-8').read().upper())
    by = {p['sku']: p for p in products}
    rows, count = [], {'当たり': 0, '見送り': 0, '外れ': 0}
    for k, sku in enumerate(want):
        p = by.get(sku)
        if not p or not budget.can_spend(2.0):
            rows.append(f'{sku}：無い・お金の上限'); continue
        urls = [u for u in (p.get('images_orig') or p['images'])[:12] if u.startswith('/assets/products/') and '/v2_' not in u]
        for i, u in enumerate(urls):
            d = ORIENT_DEGS[(k + i) % 4]
            im = load_image(u).rotate(d, expand=True)
            need = (360 - d) % 360                      # まっすぐに戻すのに要る度数
            got = pick_upright(im, orient_order(i), sku, budget, '（試験1回目）')
            final = 0
            if got:
                ok2 = pick_upright(im.rotate(got, expand=True), orient_order(i + 2), sku, budget, '（試験2回目）') == 0
                final = got if ok2 else 0
            if final == 0:
                r = '当たり' if need == 0 else '見送り'
            else:
                r = '当たり' if final == need else '外れ'
            count[r] += 1
            rows.append(f'{sku} {os.path.basename(u)} 左に{d}度回した → 要る{need}度・1回目{got}・保存{final}：{r}')
    os.makedirs(ORIENT_TEST_DIR, exist_ok=True)
    with open(os.path.join(ORIENT_TEST_DIR, now_jst().strftime('%Y%m%d_%H%M') + '_v2.txt'), 'w', encoding='utf-8') as fh:
        fh.write(f'写真の向きの試験 v2（4つ並べて選ぶ・2回聞き）（{now_jst():%Y-%m-%d %H:%M}・型 {TEXT_MODEL}）　'
                 + '・'.join(f'{a}{b}' for a, b in count.items())
                 + '\n※当たり＝正しく直る（元から正しい物はそのまま）／見送り＝回さない／外れ＝間違った向きで保存される\n' + '\n'.join(rows) + '\n')
    log('写真の向きの試験 v2：' + '・'.join(f'{a}{b}' for a, b in count.items()))
    os.remove(ORIENT_TEST_FILE)


def ai_wear_url(p):
    """着用画像（AI）の場所。images にあればそれ（純粋関数・テスト対象）"""
    u = (p.get('ai_wear') or {}).get('url')
    return u if u and u in (p.get('images') or []) else None


def keep_ai_wear(images, url):
    """並べ直した写真の2枚目に着用画像を戻す（無ければそのまま・純粋関数・テスト対象）"""
    if not url:
        return images
    rest = [u for u in images if u != url]
    return rest[:1] + [url] + rest[1:]


def process(p, budget):
    sku = p['sku']
    rel = f'/assets/products/{sku.lower()}'
    od = os.path.join(ROOT, rel.lstrip('/')); os.makedirs(od, exist_ok=True)
    # 2026-12-07：水曜の下書きに先に入れた着用画像（ai_wear_）は実物の写真ではないので、正面・背面を選ぶ写真から外し、並べ直したあと2枚目に戻す
    aw = ai_wear_url(p)
    if aw:
        p['images'] = [u for u in p['images'] if u != aw]
    images = [load_image(u) for u in p['images'][:16]]
    orient = fix_orientation(p, images, budget)   # 2026-11-29 横向きの写真を先に直す（背景をそろえた写真も正しい向きになる）
    front_i, back_i = pick_full_shots(images, sku, budget)
    log(f'{sku}: 全体の写真 正面={front_i} 背面={back_i}（0から数える）')
    urls = {}
    for key, idx in (('front', front_i), ('back', back_i)):
        if idx < 0:
            continue
        try:
            out, info = make_v2(images[idx], sku, budget, os.path.join(od, f'v2_{key}_rejected.jpg'))
            out.save(os.path.join(od, f'v2_{key}.jpg'), quality=88, optimize=True)
            urls[key] = f'{rel}/v2_{key}.jpg'
            urls[key + '_check'] = info
            if key == 'front':   # 一覧用の小さい画像（スマホで重くならないように）
                small = out.copy(); small.thumbnail((600, 750)); small.save(os.path.join(od, 'v2_thumb.jpg'), quality=82, optimize=True)
            log(f'{sku} {key}: 背景を揃えました')
        except Exception as e:
            urls[key + '_error'] = repr(e)[:300]
            log(f'{sku} {key}: 失敗 → 元の写真のまま：{e!r}')
    v = {'date': now_jst().strftime('%Y-%m-%d'), 'front_i': front_i, 'back_i': back_i,
         **{(k if k.endswith(('_error', '_check')) else k + '_url'): u for k, u in urls.items()},
         **({'orient': {str(i + 1): d for i, d in orient.items()}} if orient else {})}
    # マネキン（服のジャンルだけ）。2026-11-09：この回は「頼む予定」にするだけ。回の最後に Batch でまとめて頼み、次の回で受け取る
    if p.get('genre') in CLOTHES and front_i >= 0 and not os.path.exists(STOP_FILE) and not mannequin_off():
        if not budget.can_spend(image_yen_estimate(IMAGE_MODEL, batch=True)):
            v['mannequin'] = 'skipped-budget'
            Budget.stop(f'この月の写真v2のAI代が上限 {MONTH_CAP_YEN:.0f}円 に届きました（使用 {budget.spent:.0f}円）')
        else:
            b, m = body_for(p), parse_measures(p)
            mark_queued(v, p, b, m)
            budget.reserved += image_yen_estimate(IMAGE_MODEL, batch=True)
            log(f'{sku}: マネキン画像はまとめて頼みます（受け取りは次の回）実寸 {m}')
    p['images_orig'] = list(p['images'])
    p['images'] = keep_ai_wear(new_image_list(p['images'], front_i, back_i, urls.get('front'), urls.get('back')), aw)   # *_error は並びに使わない
    if urls.get('front'):   # 2026-12-09：一覧の小さい画像は正面だけ。正面が失敗した時は元の thumb.jpg（正面）のまま
        p['thumb'] = f'{rel}/v2_thumb.jpg'
    p['photo_v2'] = v


def is_mannequin_retry(p):
    """photo_v2.mannequin が "retry" の商品は、マネキン画像だけを1回作り直す（2026-10-14 追加・人がNGにした時用）"""
    v = p.get('photo_v2') or {}
    return (not mannequin_off() and p.get('status') == 'available' and v.get('mannequin') == 'retry' and v.get('mannequin_retries', 0) < 1
            and p.get('genre') in CLOTHES and bool(p.get('images_orig') or p.get('images')))


def is_cutout_redo(p):
    """photo_v2.redo_cutout が true の商品は、背景を揃えた正面・背面の写真だけを作り直す（2026-10-21 追加・切り抜きの直し用）。
    マネキン画像と、その確認の状態（pending/ok/ng）は変えない。1回だけ（終わったら redo_cutout を消す）"""
    v = p.get('photo_v2') or {}
    return (p.get('status') == 'available' and v.get('redo_cutout') is True and bool(p.get('images_orig')))


def targets(products):
    only = [x.strip() for x in os.environ.get('PHOTO_V2_ONLY', '').split(',') if x.strip()]   # 試験用：品番を絞る
    return [p for p in products if (is_target(p) or is_mannequin_retry(p) or is_cutout_redo(p)) and (not only or p['sku'] in only)]


def redo_cutout(p, budget):
    """背景を揃えた写真（正面・背面）だけを、元の写真から作り直す。並びは「正面／（OKならマネキン）／背面／残り」に組み直す"""
    v = p['photo_v2']
    v.pop('redo_cutout', None)
    sku = p['sku']
    rel = f'/assets/products/{sku.lower()}'
    od = os.path.join(ROOT, rel.lstrip('/')); os.makedirs(od, exist_ok=True)
    src = p['images_orig']
    urls = {}
    for key in ('front', 'back'):
        idx = v.get(key + '_i', -1)
        if not (isinstance(idx, int) and 0 <= idx < len(src)):
            continue
        try:
            out, info = make_v2(load_image(src[idx]), sku, budget, os.path.join(od, f'v2_{key}_rejected.jpg'))
            v[key + '_check'] = info
            out.save(os.path.join(od, f'v2_{key}.jpg'), quality=88, optimize=True)
            urls[key] = f'{rel}/v2_{key}.jpg'
            if key == 'front':
                small = out.copy(); small.thumbnail((600, 750)); small.save(os.path.join(od, 'v2_thumb.jpg'), quality=82, optimize=True)
            v.pop(key + '_error', None); v[key + '_url'] = urls[key]
            log(f'{sku} {key}: 作り直しました')
        except Exception as e:
            v.pop(key + '_url', None); v[key + '_error'] = repr(e)[:300]
            log(f'{sku} {key}: 作り直し失敗 → 元の写真のまま：{e!r}')
    mq = v.get('mannequin_url') if v.get('mannequin') == 'ok' else None
    p['images'] = keep_ai_wear(new_image_list(src, v.get('front_i', -1), v.get('back_i', -1), urls.get('front'), urls.get('back'), mq), ai_wear_url(p))   # 12/7 着用画像を落とさない
    p['thumb'] = f'{rel}/v2_thumb.jpg' if urls.get('front') else (f'{rel}/thumb.jpg' if os.path.exists(os.path.join(od, 'thumb.jpg')) else p.get('thumb'))
    v['redone'] = now_jst().strftime('%Y-%m-%d')


def remake_mannequin(p, budget):
    """マネキン画像だけ作り直す。背景をそろえた写真・並びは変えない。
    2026-11-09：その場では作らず「頼む予定（queued）」にし、回の最後に Batch で頼む。受け取ったら確認待ち（pending）"""
    if mannequin_off():               # マネキンOFF（2026-11-12 龍さん）＝作り直しもしない（retry のまま残す）
        return
    v = p['photo_v2']
    v['mannequin_retries'] = v.get('mannequin_retries', 0) + 1
    if not budget.can_spend(image_yen_estimate(IMAGE_MODEL, batch=True)):
        Budget.stop(f'この月の写真v2のAI代が上限 {MONTH_CAP_YEN:.0f}円 に届きました（使用 {budget.spent:.0f}円）')
        return
    mark_queued(v, p, body_for(p), parse_measures(p))   # 2026-11-09：作り直しも Batch でまとめて頼む
    budget.reserved += image_yen_estimate(IMAGE_MODEL, batch=True)
    log(f'{p["sku"]}: マネキン画像の作り直しをまとめて頼みます（受け取りは次の回）')


def save_products(products):
    """一時ファイルに書いてから置き換える（書きかけで止まっても products.json が壊れない）"""
    tmp = DATA + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(json.dumps(products, ensure_ascii=False, indent=1) + '\n')
    os.replace(tmp, DATA)


def main():
    try:
        return _main()
    except Exception as e:   # 写真の処理が失敗しても、サイトの作り直し（SOLDの反映）は止めない
        import traceback
        log(f'写真v2 全体のエラー（サイトの作り直しは続ける）：{e!r}')
        log(traceback.format_exc()[-1500:])
        return 0


def _main():
    products = json.load(open(DATA, encoding='utf-8'))
    if '--check' in sys.argv:          # 対象の件数だけ出す（ワークフローが重い道具を入れるか決める）
        # 2026-11-09：まとめて頼んで受け取る前の品（画像にする時に切り抜きの道具が要る）と、見本の頼みも数える
        n = (len(targets(products)) + len(waiting_products(products)) + (1 if os.path.exists(SAMPLE_FILE) else 0)
             + (1 if os.path.exists(MODEL_FILE) else 0)
             + (1 if os.path.exists(TRYON_FILE) else 0)
             + (1 if os.path.exists(TRYCHECK_FILE) else 0)
             + (1 if os.path.exists(TRYPUB_FILE) else 0)
             + (1 if os.path.exists(ORIENT_TEST_FILE) else 0)
             if os.environ.get('GEMINI_API_KEY') and not os.path.exists(STOP_FILE) else 0)
        print(n)
        out = os.environ.get('GITHUB_OUTPUT')
        if out:
            open(out, 'a').write(f'count={n}\n')
        return 0
    changed = apply_approvals(products)
    if changed:
        log(f'マネキン画像のOKを {changed}件 反映しました')
    if os.path.exists(TRYPUB_FILE):   # 2026-11-28 検品に合格した着用画像を載せる（AI は呼ばない）
        got = publish_tryon(products)
        save_products(products)
        log(f'着用画像を {got}件 サイトに載せました')
        changed = changed or 1
    if os.path.exists(STOP_FILE):
        log('⛔ data/ai_cost/STOP があるので、AIは呼びません：' + open(STOP_FILE, encoding='utf-8').read().strip())
    elif not os.environ.get('GEMINI_API_KEY'):
        log('GEMINI_API_KEY が無いので何もしません')
    elif os.path.exists(ORIENT_TEST_FILE):
        # 写真の向きの試験だけをする（商品データ・サイトの写真は変えない）。失敗しても頼みは消す（ふだんの処理を止めない）
        budget = Budget(products)
        try:
            orient_test(products, budget)
        except Exception as e:
            log(f'写真の向きの試験が失敗：{e!r}')
            if os.path.exists(ORIENT_TEST_FILE):
                os.remove(ORIENT_TEST_FILE)
        log(f'今月のこの処理のAI代（概算）：{budget.spent:.1f}円／上限 {MONTH_CAP_YEN:.0f}円')
        changed = changed or 1
    elif os.path.exists(TRYCHECK_FILE):
        budget = Budget(products)
        check_tryon_folder(budget, products)
        log(f'今月のこの処理のAI代（概算）：{budget.spent:.1f}円／上限 {MONTH_CAP_YEN:.0f}円')
        changed = changed or 1
    elif os.path.exists(TRYON_FILE):
        # 着せる試しの頼みがある回は、それだけを作る（商品データ・サイトの写真は変えない）
        budget = Budget(products)
        make_tryon(products, budget)
        log(f'今月のこの処理のAI代（概算）：{budget.spent:.1f}円／上限 {MONTH_CAP_YEN:.0f}円')
        changed = changed or 1
    elif os.path.exists(MODEL_FILE):
        # 固定モデルの頼みがある回は、それだけを作る（商品データ・サイトの写真は変えない）
        budget = Budget(products)
        make_models(budget)
        log(f'今月のこの処理のAI代（概算）：{budget.spent:.1f}円／上限 {MONTH_CAP_YEN:.0f}円')
        changed = changed or 1
    elif os.path.exists(SAMPLE_FILE):
        # 見本の頼みがある回は、見本だけを作る（商品データ・サイトの写真は変えない）
        budget = Budget(products)
        make_samples(products, budget)
        log(f'今月のこの処理のAI代（概算）：{budget.spent:.1f}円／上限 {MONTH_CAP_YEN:.0f}円')
        changed = changed or 1
    else:
        budget = Budget(products)
        got = collect_batches(products, budget)   # 前の回にまとめて頼んだマネキン画像を受け取る
        if got:
            changed += got
            save_products(products)
        for p in targets(products)[:MAX_PER_RUN]:
            if os.path.exists(STOP_FILE):
                break
            before = json.dumps(p, ensure_ascii=False, sort_keys=True)
            try:
                if is_cutout_redo(p):
                    redo_cutout(p, budget)
                elif is_mannequin_retry(p):
                    remake_mannequin(p, budget)
                else:
                    process(p, budget)
                changed += 1
                save_products(products)   # 1商品ごとに保存
            except Exception as e:
                p.clear(); p.update(json.loads(before))   # 途中まで書き換えた商品は元に戻す
                tries = (p.get('photo_v2') or {}).get('tries', 0) + 1
                p['photo_v2'] = {'error': repr(e)[:300], 'tries': tries, 'date': now_jst().strftime('%Y-%m-%d')}
                save_products(products)
                changed += 1
                log(f'{p["sku"]}: エラー（元の写真のまま。{"次回もう一度試す" if tries < 2 else "2回失敗したのでやめる"}）：{e!r}')
        if not os.path.exists(STOP_FILE) and submit_batch(products, budget):   # この回の分をまとめて頼む（半額）
            changed += 1
            save_products(products)
        log(f'今月のこの処理のAI代（概算）：{budget.spent:.1f}円・受け取り待ちの見込み {budget.reserved:.1f}円／上限 {MONTH_CAP_YEN:.0f}円')
    if changed and LOG_LINES:
        os.makedirs(COST_DIR, exist_ok=True)
        with open(os.path.join(COST_DIR, 'photo_v2_last_run.txt'), 'w', encoding='utf-8') as f:   # 直近の実行の記録（何をして何が失敗したか）
            f.write(now_jst().strftime('%Y-%m-%d %H:%M') + '\n' + '\n'.join(LOG_LINES) + '\n')
    if changed:
        save_products(products)
    return 0   # 止まった時の知らせは、ワークフローの最後の段（STOP があれば失敗＝GitHubからメール）で出す


if __name__ == '__main__':
    sys.exit(main())
