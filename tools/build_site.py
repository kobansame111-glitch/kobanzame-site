# -*- coding: utf-8 -*-
"""小判鮫 公式サイト 生成スクリプト v2.1（2026-10-04 改訂）
GitHub Actions が data/products.json か このファイルの変更時（mainブランチ）に実行する。

v2で変わったこと
- 見た目：古民家の黒い壁に合わせた「墨・生成り・古金」の3色＋濃淡1色。見出しは明朝、本文は角ゴシック
- 日本語／English の切り替え（英語ページは /en/ 以下。英語の商品説明は data/products_en.json）
- 公開の流れ（A案）：products.json の "release" が "draft" の商品は下書き＝ページは作るが検索に出さず一覧にも出さない。
  水曜夜（20時台）のGASが "draft" → "live" に書き換えると一覧に並ぶ（"release" が無い商品は従来どおり published で判断）
- 売れた商品（status=sold）は一覧から消さずSOLDで残す（「売れた一点ものも見る」で表示）
- サイズで探す（身幅±3cm）／こちらも一点もの（取り置きは2026-10-07に廃止）
- 価格：ADD_TAX=True で「Square登録価格（税抜）×1.1 を10円単位に切り上げ」を税込として表示（2026-10-06 から True）。
  ※Squareのオンライン決済にも消費税がかかる設定にしてから True にする（表示と請求額をそろえるため）
- アクセス解析：CF_BEACON_TOKEN に Cloudflare Web Analytics のトークンを入れると全ページに計測タグが入る
- トップの写真：HERO_IMAGE（店内の写真）。写真の上にGoogleマップへのリンク
"""
import json, os, sys, html, re, math, datetime, glob, unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = 'https://kobanzame-kawagoe.com'   # 独自ドメイン取得後はここだけ差し替える
TODAY = os.environ.get('SITE_TODAY') or datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).strftime('%Y-%m-%d')

# 2026-12-28 当日の実公開を確認した実質更新5ページのみ。
# #329 /seisan/・#330 日英TOP/NEWS。build-site runs 52269949344 / 52309280420。
# ほかのURLの日付は推測しない。buildは台帳を作成・更新しない。
VERIFIED_PUBLIC_UPDATES = {'page': {'/': '2026-12-28', '/en/': '2026-12-28', '/news/': '2026-12-28', '/en/news/': '2026-12-28', '/seisan/': '2026-12-28'}, 'article': {}}

def known_past_date(value):
    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        return None
    try:
        day = datetime.date.fromisoformat(value)
        return value if day <= datetime.date.fromisoformat(TODAY) else None
    except ValueError:
        return None

def verified_modified_fields(path, kind='page', since=None):
    value = known_past_date(VERIFIED_PUBLIC_UPDATES.get(kind, {}).get(path))
    if not value or (since is not None and (not known_past_date(since) or value < since)):
        return {}
    return {'dateModified': value}

def sitemap_entry(path):
    value = verified_modified_fields(path).get('dateModified')
    lastmod = f'<lastmod>{value}</lastmod>' if value else ''
    return f'  <url><loc>{BASE}{path}</loc>{lastmod}</url>\n'

ADD_TAX = True           # 2026-10-06 龍さん決定B：Square登録価格は税抜 → 表示・請求とも ×1.1 を10円単位に切り上げ（63番の QP.ADD_TAX と必ず同じにする）
TAX_RATE = 0.10
CF_BEACON_TOKEN = ''     # Cloudflare Web Analytics のトークン（空なら計測タグを入れない）
ANALYTICS_URL = 'https://script.google.com/macros/s/AKfycbxxYc9kZztdwiWOvefrpY6mPHlRUlqLb2SndthCdAUn7BeBXAgZO3i6_JoDxyFQiv3q/exec'       # 64番（自前の簡易計測）のウェブアプリURL。空なら計測しない（2026-10-06 龍さん決定A）
GSC_VERIFY = '2pVJ6dksHBkvBUmm0l3gbrdw8Rgpz4v7zoq4X3eL7ys'          # Google Search Console の確認コード（content="…" の中身だけ。空ならタグを入れない）
BING_VERIFY = ''         # Bing Webmaster Tools の確認コード（同上。Search Consoleから取り込むなら空のままでよい）
META_VERIFY = 'unmn8k763xu62y5itk1fec6lzm4sdb'   # 2026-11-03 Meta（Instagramショッピング）のドメイン認証コード（content="…" の中身だけ。空ならタグを入れない）
HOLD_DAYS = 2            # 店頭取り置きの日数（2026-10-04 決定）※2026-10-07 取り置きは廃止（HOLD_ENABLED=False）
# 2026-11-04 龍さん「カート入れてください」（カートA・まとめ買いでも送料の値引きなし＝B）。
# カートの受付（GAS 63c のウェブアプリの URL）。空のあいだは本番ではカートのボタンを出さない（確認用の住所 *.kobanzame-site.pages.dev だけ見本として出す）
CART_ENDPOINT = 'https://script.google.com/macros/s/AKfycbwqMemm4-Eq5dUa4v7sHWsgQAHxd5sLTJf_Pn50UGC5HK68hN3QoaUo5F7sd1EctPRC9w/exec'   # 2026-11-07 63c番「カートの受付 v1.0」（龍さんが新しいデプロイを作った）
# 2026-11-06 15:20 龍さん決定A（AI値付け設計書 §3-3）：「購入する」（1点）も、商品ごとの支払いリンク（63番）ではなく
# カートの受付（63c番）を通す。押した時に GAS が products.json の「その時のサイトの値段」で Square の支払いリンクを作る。
# True にするのは 63c番のウェブアプリ（CART_ENDPOINT）が動き、試しの購入が済んでから。False の間は今までどおり（63番のリンク）。
BUY_VIA_CART = True   # 2026-11-07 手順書14（龍さん OK）：「購入する」（1点）も 63c番の受付を通す
# 2026-12-01 S-1130-07 item6：購入ボタンを押したあとにつなぐ先へ、商品ページとカートだけ前もって接続を開いておく（preconnect）＝押してから Square へ移るまでを少し速く。
# 各要素は (接続先, crossorigin か)。script.google.com／script.googleusercontent.com は fetch（POST）なので crossorigin、checkout.square.site は画面移動（location.href）なので crossorigin なし。
CART_PRECONNECT = [('https://checkout.square.site', False), ('https://script.google.com', True), ('https://script.googleusercontent.com', True)]
# 2026-11-06 龍さん決定（お客様対応ボット 1A・2A）：サイトの「AIに質問する」欄の受付（新しい GAS のウェブアプリの URL）。
# 空のあいだは欄を出さず、プライバシーポリシーの「AIによる自動応答」の段落も出さない（ボットを出す PR で URL を入れると、両方が同時に出る）
BOT_ENDPOINT = ''
HOLD_ENABLED = False     # 2026-10-07 龍さん決定：一点物なのでサイトも店頭も取り置き不可・先着順
# 2026-10-13 龍さん決定（10/8の「毎日営業」を置き換え）：11月1日から 火〜日 13:00–20:00・月曜定休（祝日の月曜は営業）・7〜8月は22:00まで
NEWHOURS_FROM = '2026-11-01'   # この日以降のビルドで文言が切り替わる
NEWHOURS = TODAY >= NEWHOURS_FROM
NOTICE_FROM = '2026-10-14'     # この日以降〜10/31のビルドで「11/1から」のお知らせを出す（龍さんの告知と合わせる）
NOTICE = (not NEWHOURS) and TODAY >= NOTICE_FROM
# 祝日の月曜（営業する日）。本日営業/定休バッジと案内文で使う。毎年1月に翌年分を足す（2026-10-30 2027-11-22は祝日ではないので外した。2027年の勤労感謝の日11/23は火曜）
# 2027-01-11 は祝日でも休業。トップと商品ページの営業判定の両方で除外。
HOLIDAY_MONDAYS = ['2026-11-23', '2027-03-22', '2027-05-03', '2027-07-19', '2027-09-20', '2027-10-11']
HERO_IMAGE = '/assets/hero-shop.jpg'          # 店内の写真（例 '/assets/hero-shop.jpg'）。空なら掲載中のアウターの写真を使う

SHOP = {
    'name': '古着屋 小判鮫 KOBANZAME',
    'company': '株式会社プラグ',
    'postal': '350-0062',
    # 2026-12-10 連絡先メールは data/contact_email.txt から読む（環境変数 KOBANZAME_CONTACT_EMAIL があればそれを優先）。
    #   理由：メールを直書きしたままだと、ローカルの保護機能がこのスクリプトの実行を止めてしまうため（公開サイトの表示・GitHub Actions の動きは変わらない）。
    'email': (os.environ.get('KOBANZAME_CONTACT_EMAIL') or open(os.path.join(ROOT, 'data/contact_email.txt'), encoding='utf-8').read().strip()),
    'kobutsu': '埼玉県公安委員会 第431080060786号',
    'instagram': 'https://www.instagram.com/remora__used372/',
    'ig_handle': '@remora__used372',
    'mercari': 'https://jp.mercari.com/shops/profile/mCEGcCeE7gengRWWZYg9zV',
    'gmaps': 'https://www.google.com/maps/search/%E5%8F%A4%E7%9D%80%E5%B1%8B+%E5%B0%8F%E5%88%A4%E9%AE%AB+%E5%B7%9D%E8%B6%8A',
    # 2026-10-15 GoogleマップのGBP（古着屋 小判鮫）を直接指すURL。AIが「サイトの店＝マップの店」と結び付けられるよう構造化データに入れる
    'gplace': 'https://www.google.com/maps?cid=18204266440623225705',
}
# 2026-10-15 IndexNow（Bing・Yandexなどに「ページが更新された」と直接知らせる仕組み・無料）の鍵。
# 鍵ファイル /<鍵>.txt をサイトに置き、.github/workflows/indexnow.yml が更新のたびに知らせる。秘密情報ではない（公開して使うもの）
INDEXNOW_KEY = 'b3c3d1957f5e906d6ace2608040a7e04'
ADDR = {'ja': '〒350-0062 埼玉県川越市元町1-14-5', 'en': '1-14-5 Motomachi, Kawagoe, Saitama 350-0062, Japan'}

products = json.load(open(os.path.join(ROOT, 'data/products.json'), encoding='utf-8'))
# 2026-12-06 商品写真の向きを正しくする（21番 AI の判定 → 67番が photo_rotate を書く → ここで回す。tools/photo_rotate.py）
#   2026-12-10 から自動では回さない（data/photo_rotate_auto_on があるときだけ）。向きの検品と直しは tools/photo_orientation.py
try:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import photo_rotate as _photo_rotate
    _photo_rotate.apply_rotations(ROOT, products)
except Exception as _e:   # 失敗してもサイトづくりは止めない
    print(f'  [向き] 回す処理を飛ばしました: {_e}')
# 2026-12-10 値札・手書きの採寸メモが写った写真をサイトの表示から外す（data/photo_hidden.json・消さずに外すだけ。tools/photo_hidden.py）
try:
    import photo_hidden as _photo_hidden
    _n_hidden = _photo_hidden.apply_hidden(ROOT, products)
    if _n_hidden:
        print(f'  [写真を外す] 値札・メモの写真を {_n_hidden}枚、表示から外しました')
except Exception as _e:   # 失敗してもサイトづくりは止めない
    print(f'  [写真を外す] 外す処理を飛ばしました: {_e!r}')
# 2026-12-13 指輪のサイズ表示（data/ring_sizes.json・tools/ring_sizes.py）。ワンサイズ＝仕様表に「◯号（ワンサイズのみ）」、K11603＝号数を選ぶ欄。
#   products.json は GAS が書き直すので、サイズは別ファイルから重ねる。失敗してもサイトづくりは止めない
RING_SIZES = {}
try:
    import ring_sizes as _ring_sizes
    RING_SIZES = _ring_sizes.load(ROOT)
    _n_ring = _ring_sizes.apply_specs(products, RING_SIZES)
    if _n_ring:
        print(f'  [指輪サイズ] {_n_ring}点の仕様表にサイズを重ねました')
except Exception as _e:
    print(f'  [指輪サイズ] 重ねる処理を飛ばしました: {_e!r}')
    RING_SIZES = {}
_en_path = os.path.join(ROOT, 'data/products_en.json')
EN = json.load(open(_en_path, encoding='utf-8')) if os.path.exists(_en_path) else {}
# 2026-12-05 龍さん「タイ語と台湾にも対応」：日本語・英語のほかの言語（/th/・/zh-tw/）。中身と止め方は tools/site_i18n.py。
#   画面の文は data/i18n/<言語>.json（英語の文 → 訳）、商品の説明は data/products_th.json・data/products_zh_tw.json（形は products_en.json と同じ）。
#   訳が無い文・商品は英語のまま出す（訳が無い商品のページは検索に出さない）。値段は円のまま。
import site_i18n as I18N
LANGS = ('ja', 'en') + tuple(I18N.EXTRA_LANGS)
XT = I18N.Tr(ROOT, {'{email}': SHOP['email']})
XP = {_L: I18N.load_products(ROOT, _L) for _L in I18N.EXTRA_LANGS}   # {言語: {品番: 訳}}
def tr(lang, s):
    """英語の文 s を、その言語の文にする（日本語・英語のページではそのまま。訳が無ければ英語のまま）"""
    return XT.t(lang, s)
def has_tr(p, lang):
    """足した言語で、この商品の訳があるか（日本語・英語は True）"""
    return lang not in XP or p['sku'] in XP[lang]
# 2026-11-03 龍さん決定A：お客さまから聞かれたことを商品ページに戻す（商品ごとの Q&A）。data/product_faq.json
_faq_path = os.path.join(ROOT, 'data/product_faq.json')
PFAQ = {k: v for k, v in (json.load(open(_faq_path, encoding='utf-8')) if os.path.exists(_faq_path) else {}).items() if not k.startswith('_')}

# ---------- お知らせ（2026-10-21 龍さん決定A：LINE（AI秘書）→シート→サイト自動化GAS→ data/news.json）----------
# data/news.json の形：{"items":[{"id":"N001","date":"2026-10-21","text":"本文","until":"2026-11-20","band":false}, ...]}
#   id：番号（N＋数字）／date：お知らせの日付／text：本文（文字だけ・HTMLは使わない）／until：この日まで出す（空なら期限なし）
#   band：true なら、いちばん上の帯にも出す（臨時休業など）
# 形がおかしい1件は飛ばす（サイトの作り直しは止めない）。理由はログに出す。期限切れはここで外す。
NEWS_MAX_TEXT = 200      # GAS側の上限（120字）より少し大きめ。超えたら飛ばす（壊れたデータの防止）
NEWS_TOP = 3             # トップに出す件数（新しい順）
NEWS_BAND_MAX = 2        # 上の帯に出す件数
_DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
_NEWS_ODD = re.compile('[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]')
def news_plain(t):
    """llms.txt（AI向けの説明・Markdown）に入れる用：見出し・リンク・箇条書きの記号を全角にして、文として読ませる"""
    return t.translate(str.maketrans({'#': '＃', '[': '［', ']': '］', '(': '（', ')': '）', '*': '＊', '`': '｀', '<': '＜', '>': '＞'}))
def load_news():
    path = os.path.join(ROOT, 'data/news.json')
    if not os.path.exists(path):
        return []
    try:
        raw = json.load(open(path, encoding='utf-8'))
    except Exception as e:
        print('::warning::data/news.json が読めません（お知らせなしで作ります）:', e)
        return []
    items = raw.get('items') if isinstance(raw, dict) else None
    if not isinstance(items, list):
        print('::warning::data/news.json の items が一覧になっていません（お知らせなしで作ります）')
        return []
    out = []
    for it in items:
        if not isinstance(it, dict):
            print('⚠ お知らせ：形が違う1件を飛ばしました'); continue
        nid, d, text = str(it.get('id', '')), str(it.get('date', '')), it.get('text')
        until = str(it.get('until') or '')
        if not re.match(r'^N\d{1,6}$', nid) or not _DATE_RE.match(d) or (until and not _DATE_RE.match(until)):
            print('⚠ お知らせ：番号・日付の形が違うので飛ばしました', nid); continue
        if not isinstance(text, str) or not text.strip() or len(text) > NEWS_MAX_TEXT:
            print('⚠ お知らせ：本文が空か長すぎるので飛ばしました', nid); continue
        if until and until < TODAY:
            continue   # 期限切れ
        text = re.sub(r'\s+', ' ', _NEWS_ODD.sub('', text)).strip()   # 文字の向きを変える記号・幅ゼロの文字は取り除く
        if not text:
            continue
        out.append({'id': nid, 'date': d, 'text': text, 'until': until, 'band': it.get('band') is True})
    out.sort(key=lambda n: (n['date'], int(n['id'][1:])), reverse=True)
    return out
NEWS = load_news()
NEWS_BAND = [n for n in NEWS if n['band']][:NEWS_BAND_MAX]

# ---------- ブラックフライデー（2026-11-10 龍さん決定A）：期間中だけ、上に告知の帯 ----------
# カートの割引（gas/site-automation/63c_cart_v1.gs の QC_SALES）と「必ず同じ日付・率」にする。
# 帯は静的な HTML に埋め込み、見る人の時計ではなく「決まった時刻（日本時間）」で出す／隠す（下の f〜t を Date.now() と比べる）。
# 終わりは「翌0:00・含まない」＝前日の 23:59 まで。商品ごとの値段に取り消し線・通常価格は出さない（二重価格表示を避ける）。
BF_SALES = [
    # 2026-12-10 ブラックフライデー（11/12〜11/15・11/27〜11/29）は終わったので、この表から外した（商品ページ・帯に古いBFの文を残さない。履歴は git）
    # 2026-12-10 歳末セール（龍さん決定）：店頭とサイト同時・12/12 0:00〜（2026-12-22 に 1/11 23:59 まで延長）・品番ごとに 30%／15%／なし（YE_SKU_RATES）。
    # カートの割引（63c の QC_YE_RATES）と同じ表・同じ日付。100円単位の切り上げと原価の下限で率が少し小さくなる品があるので「最大」と書く（景表法・BFと同じ）。
    # 2026-12-22 セールの係（定期タスク・龍さん 12/14 12:05 の任せ＋セールの決まり v2）：初売りは歳末の続き＝同じ品番・同じ率のまま 2027-01-11 23:59 まで延ばした（終わり＝1/12 0:00）。
    {'from': '2026-12-12 00:00', 'to': '2027-01-12 00:00', 'tease_from': '2026-12-11 00:00', 'by_sku': True,
     'ja': 'YEAR END SALE｜対象商品が最大30%OFF（1/11まで・初売りも続けます）', 'en': 'YEAR END SALE | Up to 30% off selected items (until Jan 11)',
     'hero_ja': 'YEAR END SALE ｜ 対象商品が最大30%OFF（1月11日まで）', 'hero_en': 'YEAR END SALE — up to 30% off selected items (until Jan 11)',
     'pill_ja': '歳末・初売りセール 最大{r}%OFF', 'pill_en': 'Year-end sale: up to {r}% off',
     'tease_ja': 'YEAR END SALE｜12/12（土）から 対象商品が最大30%OFF', 'tease_en': 'YEAR END SALE | From Dec 12: up to 30% off selected items',
     'tease_hero_ja': 'YEAR END SALE ｜ 12/12（土）から 対象商品が最大30%OFF', 'tease_hero_en': 'YEAR END SALE — from Dec 12: up to 30% off selected items',
     'tease_pill_ja': '12/12から最大{r}%OFF', 'tease_pill_en': 'Up to {r}% off from Dec 12'},
]
# 歳末セールの品番ごとの率（％）。出どころ：Project の「小判鮫_歳末セール_ラック品番リスト_確定案_2026-12-10」。63c の QC_YE_RATES と同じ表にする。
YE_SKU_RATES = {**{k: 30 for k in ('K10015 K10153 K10159 K10471 K10538 K10562 K10614 K10715 K10743 K10780 K10824 K10835 K10837 K10846 K10854 K10856 K10857 K10889 K10909 K10917 K10951 '
                                   'K10594 K10762 K10907 '  # 12/11 追加分（2026-12-12）
                                   'K11175 K11176').split()},  # 12/12 龍さん：K11175・K11176 を15%→30%（カート #443 と同じ）
                **{k: 15 for k in ('K10962 K10990 K11021 K11054 K11060 K11165 K11181 K11190 K11191 K11197 K11201 K11263 K11265 K11286 K11288 K11306 K11308 K11309 K11314 K11395 '
                                   'K11418 K11419 K11420 K11438 K11449 K11450 K11453 K11454 K11455 K11459 K11472 K11474 K11488 K11492 K11493 K11494 K11509 K11512 K11517 K11523 '
                                   'K11524 K11525 K11526 K11530 K11533 K11535 K11537 K11538 '
                                   'K11501 K11502 K11504 K11505').split()}}  # 最後の行＝12/11 追加分（2026-12-12）
def ye_rate(sku):
    """表示に使う率（SALE のラベル・値段の下の札・商品ページの注記）。2026-12-12：原価の下限で割引がつかない品（YE_PRICE_TABLE の割引後が元の値段以上）は 0
    ＝「SALE」と出しておいて決済では割引されない、を防ぐ（K11453・K11454 が当たっていた）。"""
    r = YE_SKU_RATES.get(sku or '', 0)
    ent = YE_PRICE_TABLE.get(sku or '') if r else None
    if ent and int(ent[1]) >= _ye_tax(int(ent[0])):
        return 0
    return r
def _ye_tax(base):
    return (-(-int(base) * 11 // 100)) * 10   # 税抜→税込（10円単位の切り上げ・sale_page.tax_price と同じ）
# 2026-12-11 歳末セールの割引後の値段（/sale/ に出す額）。{品番: [その時のサイトの値段（税抜）, 割引後の税込額]}。
# カートの受付（63c の qc_discount_）が出す額を、12/11 に全69品で照らし合わせて写した（原価の下限で止まる品があるため、サイトでは計算し直せない）。
# 品の値段（products.json の prices.site）が表の値と違う品は、割引後の額を保証できないので /sale/ に出さない（ビルドのログに残る）。
# 原価が変わった・値段を変えた・率の表（YE_SKU_RATES）を変えたときは、63c と照らし直してこの表を直す（tools/sale_page.py の cart_discount が計算の写し）。
YE_PRICE_TABLE = {   # 2026-12-14 AI値付けで変わっていた18点を龍さんの値段（prices.store）に戻し、割引後を計算し直した（下限が効く K10962・K11054・K10835 は前の割引後＝原価の下限のまま、K11288 は KMS の原価で計算）／2026-12-12 AI値付けで値段が変わった6点（K10846・K10856・K10962・K11021・K11054・K11306）を今の値段と原価で計算し直した
    'K10015': [14080, 10900], 'K10153': [6800, 5300], 'K10159': [8580, 6700], 'K10471': [4800, 3700],
    'K10538': [7100, 5500], 'K10562': [16800, 13000], 'K10614': [10800, 8400], 'K10715': [7800, 6100],
    'K10743': [9800, 7600], 'K10780': [15800, 12200], 'K10824': [7800, 6100], 'K10835': [7800, 6600],
    'K10837': [23800, 18400], 'K10846': [12800, 9900], 'K10854': [6800, 5300], 'K10856': [16800, 13000],
    'K10857': [12800, 9900], 'K10889': [18000, 13900], 'K10909': [7800, 6100], 'K10917': [8800, 6800],
    'K10951': [12800, 9900], 'K10962': [54800, 51300], 'K10990': [15800, 14800], 'K11021': [12800, 12000],
    'K11054': [2000, 1900], 'K11060': [13800, 13000], 'K11165': [7800, 7300], 'K11181': [24800, 23200],
    'K11190': [8800, 8300], 'K11191': [6800, 6400], 'K11197': [9800, 9200], 'K11201': [6800, 6400],
    'K11263': [16800, 15800], 'K11265': [22800, 21400], 'K11286': [13800, 13000], 'K11288': [4500, 4300],
    'K11306': [50300, 47100], 'K11308': [17800, 16700], 'K11309': [18000, 16900], 'K11314': [7800, 7300],
    'K11395': [18000, 16900], 'K11418': [5800, 5500], 'K11419': [16800, 15800], 'K11420': [7800, 7300],
    'K11438': [6800, 6400], 'K11449': [15800, 14800], 'K11450': [17800, 16700], 'K11453': [4400, 4840],
    'K11454': [10800, 11880], 'K11455': [3600, 3400], 'K11459': [4200, 4000], 'K11472': [7800, 7300],
    'K11474': [8800, 8300], 'K11488': [11800, 11100], 'K11492': [6800, 6400], 'K11493': [22000, 20600],
    'K11494': [12800, 12000], 'K11509': [14800, 13900], 'K11512': [3400, 3200], 'K11517': [4800, 4500],
    'K11523': [22800, 21400], 'K11524': [24800, 23200], 'K11525': [18000, 16900], 'K11526': [18000, 16900],
    'K11530': [32800, 30700], 'K11533': [7500, 7100], 'K11535': [5800, 5500], 'K11537': [4100, 3900],
    'K11538': [7200, 6800],
    # 2026-12-12 12/11 追加の9点（#265）：今の値段と KMS の原価で、カート（63c）と同じ計算
    'K10594': [18000, 13900], 'K10762': [12800, 9900], 'K10907': [8800, 6800], 'K11175': [22800, 17600], 'K11176': [17800, 13800], 'K11501': [7200, 6800], 'K11502': [8800, 8300], 'K11504': [13800, 13000], 'K11505': [12800, 12000],
}
_JST = datetime.timezone(datetime.timedelta(hours=9))
def _bf_ms(s):
    return int(datetime.datetime.strptime(s, '%Y-%m-%d %H:%M').replace(tzinfo=_JST).timestamp() * 1000)
BF_PERIODS = [{'f': _bf_ms(s['from']), 't': _bf_ms(s['to']), 'tf': _bf_ms(s['tease_from']), 'ja': s['ja'], 'en': s['en'],
               'hero_ja': s['hero_ja'], 'hero_en': s['hero_en'], 'pill_ja': s['pill_ja'], 'pill_en': s['pill_en'],
               'tease_ja': s['tease_ja'], 'tease_en': s['tease_en'], 'tease_hero_ja': s['tease_hero_ja'], 'tease_hero_en': s['tease_hero_en'],
               'tease_pill_ja': s['tease_pill_ja'], 'tease_pill_en': s['tease_pill_en'], 'k': 1 if s.get('by_sku') else 0} for s in BF_SALES]
BF_STYLE = ('<style>'
  '.bfband{background:#b3261e;color:#fff;text-align:center;font-size:13px;letter-spacing:.04em;padding:7px 12px;font-weight:600;line-height:1.4;white-space:pre-line}'
  'a.bfband{display:block;color:#fff;text-decoration:none}a.bfband[hidden]{display:none}'   # 2026-12-11 帯を /sale/ へのリンクに（hidden が効くように）
  '.bfhero{background:#111;color:#fff;text-align:center;padding:30px 16px;border-top:3px solid var(--kin,#d4af37);border-bottom:3px solid var(--kin,#d4af37)}'
  '.bfhero-in{display:flex;flex-direction:column;align-items:center;gap:8px;line-height:1.1}'
  '.bfhero-k{font-family:var(--roman,"Libre Caslon Text",serif);font-weight:700;letter-spacing:.16em;font-size:clamp(32px,10vw,64px);color:var(--kin,#d4af37)}'
  '.bfhero-t{font-size:clamp(14px,4.2vw,20px);letter-spacing:.03em;font-weight:700}'
  # 2026-11-28 一覧のカードで黒い札が隣の値段に重なっていた → 値段の下に、小さな落ち着いた文字で1行（帯・重ね置きにしない・はみ出しは折り返す）
  '.bfpill{display:block;margin:4px 0 0;color:#b3261e;font-size:11px;font-weight:700;letter-spacing:.02em;line-height:1.4;white-space:normal;overflow-wrap:anywhere;max-width:100%}'
  '.bfpill[hidden]{display:none}'  # hidden 属性が効くように（author CSS の display が UA の [hidden] を上書きしてしまうため）
  '.bar .bfpill{display:block;margin:2px 0 0;padding:0;font-size:10px;width:max-content;max-width:100%;color:#b3261e;opacity:1}'   # 2026-11-20 画面下の購入バーでは値段の下に小さく
  '.bar .bfpill[hidden]{display:none}'
  # 2026-12-12 龍さん：対象商品に分かりやすいラベル＝一覧の写真の左上（8:28 に左下から移動）に赤い「SALE ◯%OFF」（期間中・率のある品だけ。中身は JS が data-t の {r} を率に置き換える）
  '.card .ph .bfbadge{position:absolute;left:6px;top:6px;margin:0;display:inline-block;width:auto;max-width:calc(100% - 64px);white-space:nowrap;background:#b3261e;color:#fff;font-size:10.5px;font-weight:700;letter-spacing:.02em;padding:3px 6px;border-radius:2px;line-height:1.3;z-index:2}'
  '.card .ph .bfbadge[hidden]{display:none}'
  '.card .ph:has(.bfbadge:not([hidden])) .newtag{top:auto;bottom:6px}'   # SALE と NEW が両方ある品は、NEW を右下へ（狭いスマホで重ならない）
  '.bfred{color:#b3261e!important}'   # 上の指定と同じ強さで後ろの display:block が勝ち、割引が無い期間にも空の札が出るのを防ぐ（Codex P3）
  '.bfnote{margin:0 0 12px;padding:10px 12px;border:1px solid #b3261e;border-radius:8px;font-size:13px;line-height:1.7;font-weight:600;color:#b3261e}'
  '.bfnote[hidden]{display:none}'
  '.yeship-inline:not([hidden]){display:block;margin-top:4px}'
  '.bfcount{font-family:var(--roman,"Libre Caslon Text",serif);font-weight:700;font-size:clamp(20px,5.5vw,34px);letter-spacing:.06em;font-variant-numeric:tabular-nums;color:var(--kin,#d4af37);margin-top:2px}'
  '.bfcount small{font-size:.5em;font-weight:600;letter-spacing:.12em;opacity:.85;margin-right:.5em;vertical-align:.2em}'
  '.bffw{position:fixed;inset:0;width:100%;height:100%;pointer-events:none;z-index:9999}'
  '</style>')
def _bf_data(lang):
    lang = I18N.base_lang(lang)   # 足した言語（/th/・/zh-tw/）は、セールの告知の文をまだ用意していないので英語の文
    return json.dumps([{'f': p['f'], 't': p['t'], 'tf': p['tf'],
                        'x': p[lang], 'h': p['hero_' + lang], 'pl': p['pill_' + lang],
                        'tx': p['tease_' + lang], 'th': p['tease_hero_' + lang], 'tpl': p['tease_pill_' + lang], 'k': p['k']} for p in BF_PERIODS], ensure_ascii=False)
def bf_band(lang):
    """期間中だけ：上の帯・トップの大きな告知(#bfhero)・値段の近くの小さな札(.bfpill)を出す。
    見る人の時計ではなく、決まった時刻（日本時間＝epoch）で出す／隠す。取り消し線・元の値段・通常価格は出さない（二重価格表示を避ける）。"""
    if not BF_PERIODS:
        return ''
    cl = ('{pre:"オープンまで あと ",d:"日",h:"時間",m:"分",s:"秒"}' if lang == 'ja'
          else '{pre:"Opens in ",d:"d ",h:"h ",m:"m ",s:"s"}')
    # 元日だけ挨拶、翌日から初売りの名称。既存セールの期間・率・リンクは変更しない。
    ny_ja = 'HAPPY NEW YEAR\n対象商品 最大30%OFF（1/11まで）'
    ny_en = 'HAPPY NEW YEAR\nUp to 30% off selected items (until Jan 11)'
    ny_after_ja = 'NEW YEAR SALE｜対象商品 最大30%OFF（1/11まで）'
    ny_after_en = 'NEW YEAR SALE | Up to 30% off selected items (until Jan 11)'
    ny_config = json.dumps({'f': _bf_ms('2027-01-01 00:00'), 'g': _bf_ms('2027-01-02 00:00'), 't': _bf_ms('2027-01-12 00:00'),
                            'greeting': ny_ja if lang == 'ja' else ny_en, 'after': ny_after_ja if lang == 'ja' else ny_after_en}, ensure_ascii=False)
    js = (
      'var NY=' + ny_config + ';'
      'var P=' + _bf_data(lang) + ',CL=' + cl + ',n=Date.now(),st=null,per=null;'
      'for(var i=0;i<P.length;i++){var p=P[i];'
        'if(n>=p.f&&n<p.t){st="a";per=p;break;}'
        'if(n>=p.tf&&n<p.f){st="t";per=p;break;}}'
      # 2026-11-20 割引の注記は、割引の期間（開始〜終了）かどうかを30秒ごとに見直す＝ページを開いたまま開始・終了をまたいでも表示が合う（Codex P2）。期間外のページでも見直す（開く時に期間外でも、開いたまま始まる場合のため）
      # 2026-12-10 歳末セール：品番ごとの率のセール（k=1）では、率のある商品（data-bfr）にだけ注記を出し、{r} を率に置き換える。カートの注記（data-bfr="c"）は出す。
      # 注記の文は期間の種類で切り替える（data-k0＝一律のセール用・data-k1＝品番ごとのセール用）
      'var ns=document.querySelectorAll(".bfnote");function nt(){var t=Date.now(),a=null;for(var u=0;u<P.length;u++){if(t>=P[u].f&&t<P[u].t){a=P[u];break;}}'
        'var YF=' + str(_bf_ms(YE_SHIP_WIN['from'])) + ',YT=' + str(_bf_ms(YE_SHIP_WIN['to'])) + ';'
        'for(var j=0;j<ns.length;j++){var e=ns[j];if(e.classList.contains("yeship")){e.hidden=!(t>=YF&&t<YT);continue;}var r=e.getAttribute("data-bfr")||"",k=a?a.k:0,sh=!!a&&(!k||r==="c"||+r>0),tx=e.getAttribute(k?"data-k1":"data-k0");if(e.classList.contains("yeexact")&&k!==1)sh=false;'
          'if(sh&&tx!==null)e.textContent=tx.replace("{r}",r);e.hidden=!sh;}}'
      'if(ns.length){nt();setInterval(nt,30000);}'
      'var band=document.getElementById("bfband"),bandTimer;'
      'function syncBand(){if(!band)return;clearTimeout(bandTimer);var t=Date.now(),v="",active=false,next=Infinity;'
        'function boundary(x){if(x>t&&x<next)next=x;}'
        'for(var i=0;i<P.length;i++){var p=P[i];boundary(p.tf);boundary(p.f);boundary(p.t);}'
        'for(var i=0;i<P.length;i++){var p=P[i];if(t>=p.f&&t<p.t){v=p.x;active=true;break;}if(t>=p.tf&&t<p.f){v=p.tx;break;}}'
        'boundary(NY.f);boundary(NY.g);boundary(NY.t);'
        'if(active&&t>=NY.f&&t<NY.t)v=t<NY.g?NY.greeting:NY.after;'
        'if(band.textContent!==v)band.textContent=v;band.hidden=!v;'
        'if(isFinite(next))bandTimer=setTimeout(syncBand,Math.min(next-t,2147483647));}'
      'syncBand();if(band){document.addEventListener("visibilitychange",function(){if(!document.hidden)syncBand();});}'
      'if(!st)return;'
      'var hero=document.getElementById("bfhero"),'
        'ht=hero?hero.querySelector("[data-bfhero-text]"):null,cnt=document.getElementById("bfcount"),'
        'ps=document.querySelectorAll(".bfpill");'
      'function setT(x,h,pl){syncBand();'
        'if(ht)ht.textContent=h;if(hero)hero.hidden=false;'
        'for(var j=0;j<ps.length;j++){var r=ps[j].getAttribute("data-bfr")||"";if(per.k&&!(+r>0)){ps[j].hidden=true;continue;}var dt=ps[j].getAttribute("data-t");ps[j].textContent=(dt&&st==="a"?dt:pl).replace("{r}",r);ps[j].hidden=false;}}'
      'var RM=matchMedia("(prefers-reduced-motion:reduce)").matches;'
      'function fw(){if(RM)return;var c=document.createElement("canvas");c.className="bffw";document.body.appendChild(c);'
        'var ctx=c.getContext("2d"),DPR=Math.min(2,devicePixelRatio||1),W,H;'
        'function sz(){W=c.width=innerWidth*DPR;H=c.height=innerHeight*DPR;}sz();addEventListener("resize",sz);'
        'var Q=[],CO=["#ffd700","#ff6b6b","#4ecdc4","#ffffff","#ffa94d","#b197fc"];'
        'function burst(x,y){var col=CO[(Math.random()*CO.length)|0];for(var k=0;k<64;k++){var a=6.283*k/64,sp=(2+Math.random()*4)*DPR;Q.push({x:x,y:y,vx:Math.cos(a)*sp,vy:Math.sin(a)*sp,l:1,c:col});}}'
        'var t0=Date.now(),sh=0;'
        'function lp(){var el=Date.now()-t0;ctx.clearRect(0,0,W,H);'
          'if(sh<6&&el>sh*450){burst((0.15+Math.random()*0.7)*W,(0.15+Math.random()*0.45)*H);sh++;}'
          'for(var k=Q.length-1;k>=0;k--){var q=Q[k];q.x+=q.vx;q.y+=q.vy;q.vy+=0.045*DPR;q.vx*=0.99;q.l-=0.012;'
            'if(q.l<=0){Q.splice(k,1);continue;}ctx.globalAlpha=Math.max(0,q.l);ctx.fillStyle=q.c;ctx.beginPath();ctx.arc(q.x,q.y,2.6*DPR,0,7);ctx.fill();}'
          'if(el<5000||Q.length){requestAnimationFrame(lp);}else{c.remove();}}lp();}'
      'if(st==="a"){setT(per.x,per.h,per.pl);nt();if(cnt)cnt.hidden=true;if(n<per.f+600000)fw();return;}'
      'setT(per.tx,per.th,per.tpl);'
      'if(cnt){cnt.hidden=false;var iv;'
        'function tk(){var d=per.f-Date.now();if(d<=0){clearInterval(iv);setT(per.x,per.h,per.pl);nt();cnt.hidden=true;fw();return;}'
          'var s=Math.floor(d/1000),dd=Math.floor(s/86400),hh=Math.floor(s%86400/3600),mm=Math.floor(s%3600/60),ss=s%60,o="";'
          'if(dd>0)o+=dd+CL.d;o+=hh+CL.h+mm+CL.m+ss+CL.s;'
          'cnt.innerHTML="<small>"+CL.pre+"</small>"+o;}'
        'tk();iv=setInterval(tk,1000);}'
    )
    # 2026-12-11 日本語の帯は /sale/（セール品の一覧）へのリンクにする（英語のページには /sale/ が無いので今までどおり）
    band_el = ('<a class="bfband" id="bfband" role="status" href="/sale/" hidden></a>' if I18N.base_lang(lang) == 'ja'
               else '<div class="bfband" id="bfband" role="status" hidden></div>')
    return (BF_STYLE + band_el +
            '<script>(function(){function go(){' + js + '}'
            'if(document.readyState!=="loading"){go();}else{document.addEventListener("DOMContentLoaded",go);}})();</script>')
def bf_hero(lang):
    """トップの一番上に出る大きめの告知（期間中だけ・bf_band の script が #bfhero を出す）。
    2026-11-28 告知の整理：大きな見出しは出さない（上の帯と同じことを2回言っていて、商品が下に押し下げられていた）。
    次のセールでも原則出さない。出すときはこの return を外す。"""
    return ''
    if not BF_PERIODS:
        return ''
    return ('<div class="bfhero" id="bfhero" role="status" hidden><div class="bfhero-in">'
            '<span class="bfhero-k">BLACK FRIDAY</span><span class="bfhero-t" data-bfhero-text></span>'
            '<span class="bfcount" id="bfcount" hidden></span></div></div>')
def ye_badge(lang, sku=''):
    """2026-12-12 龍さん：一覧のカードの写真の左下に出す赤いラベル「SALE ◯%OFF」（歳末セールの対象の品番だけ・期間中だけ JS が出す。始まる前は値段の下の札と同じ「12/12から」の文）"""
    r = ye_rate(sku)
    if not BF_PERIODS or not r:
        return ''
    return f'<span class="bfpill bfbadge" data-bfr="{r}" data-t="SALE {{r}}%OFF" hidden></span>'
def bf_pill(lang, sku=''):
    """値段の近くに出る小さな札（期間中だけ）。取り消し線・元の値段は出さない。歳末セール（品番ごと）は率のある品番だけに出る（data-bfr）。"""
    if not BF_PERIODS:
        return ''
    r = ye_rate(sku)
    return '<span class="bfpill"' + (f' data-bfr="{r}"' if r else '') + ' hidden></span>'
# 2026-11-20 修理の列1：割引が「見えない」直し。値段・割引額はサイトで計算しない（カートの受付 63c が原価の下限を見て決めるので、サイトで出すと食い違う）。
# 割引が始まっている間だけ、購入ボタンの上・カートの合計の下に「割引はお支払い画面で反映される」と書く。取り消し線・元の値段・通常価格は出さない（二重価格表示を避ける）。
# 2026-12-10 歳末セール（品番ごとの率）の注記。{r} は商品の率（15 か 30）に JS が置き換える。
YE_NOTE = {
  'pdp':  {'ja': '歳末・初売りセール：この商品は最大{r}%OFF（1/11まで）。表示の値段は割引前です。割引後の金額は、お支払い画面（Square）に表示されます。',
           'en': 'Year-end sale: up to {r}% off this item (until Jan 11). The price shown is before the discount; the discounted amount appears on the checkout screen (Square).'},
  'cart': {'ja': '歳末・初売りセール中は、対象商品が最大15%または30%OFF（品によって異なり、割引のない品もあります）。この合計は割引前です。割引後の金額は、お支払い画面（Square）に表示されます。',
           'en': 'Year-end sale: selected items are up to 15% or 30% off (varies by item; some items are not discounted). This total is before the discount; the discounted amount appears on the checkout screen (Square).'},
}
def ye_exact_price(p):
    """一覧 /sale/ と同じ表・対象判定を再利用する。値段変更・売切・原価下限で割引なし・草稿・旧決済リンクでは額を出さない。"""
    if release(p) != 'live' or not buy_via_cart() or not buyable(p) or is_sold(p) or not ye_rate(p.get('sku')):
        return None
    import sale_page
    items = sale_page.collect([p], YE_SKU_RATES, YE_PRICE_TABLE, is_sold, site_price, log=lambda _msg: None)
    return items[0]['price'] if items else None

def ye_exact_note(p, lang, amount):
    if amount is None:
        return ''
    full = site_price(p)
    tx = (f'セール価格（割引後）{money(amount, lang)} ／ 割引前表示価格 {money(full, lang)}（税込・送料込み）'
          if lang == 'ja' else f'Sale price {money(amount, lang)} / price before discount {money(full, lang)} (tax and domestic shipping included)')
    return f'<p class="bfnote yeexact" data-bfr="{ye_rate(p["sku"])}" data-k1="{esc(tx)}" hidden>{esc(tx)}</p>'

def bf_note(lang, kind, sku='', exact=None):
    """購入ボタンの上・カートの合計の下に出す説明（割引が始まっている間だけ・bf_band の script が #hidden を外す）。
    data-k0＝一律のセール（BF）の文・data-k1＝品番ごとのセール（歳末）の文。data-bfr＝商品の率（カートは "c"）。"""
    if not BF_PERIODS:
        return ''
    bl = I18N.base_lang(lang)
    r = 'c' if kind == 'cart' else (ye_rate(sku) or '')
    template = YE_NOTE[kind][bl]
    if kind == 'pdp' and exact is not None:
        template = (f'歳末・初売りセール：割引後は {money(exact, lang)}（1/11まで）。お支払い画面（Square）で金額をご確認ください。'
                    if bl == 'ja' else f'Year-end sale price: {money(exact, lang)} (until Jan 11). Please confirm the amount on the checkout screen (Square).')
    tx = template.replace('{r}', str(r))
    return '<p class="bfnote"' + (f' data-bfr="{r}"' if r else '') + f' data-k1="{esc(template)}" hidden>' + esc(tx) + '</p>'

# 2026-12-10 龍さん：年末年始は発送開始を 1/6 に。店は 12/28〜31 休み・年内の最終営業は 12/27（日）＝12/26 以降のご注文は 1/6 から順に発送（前の窓 11/24〜12/3 は終わった）
SHIPWIN = {'from': '2026-12-26 00:00', 'to': '2027-01-06 00:00',
           'ja': '12月26日〜1月5日のご注文は、1月6日から順に発送します',
           'en': 'Orders placed Dec 26–Jan 5 will be dispatched from Jan 6, in order.',
           'th': 'คำสั่งซื้อระหว่างวันที่ 26 ธ.ค.–5 ม.ค. จะทยอยจัดส่งตามลำดับตั้งแต่วันที่ 6 ม.ค.',
           'zh-tw': '12月26日至1月5日的訂單，將自1月6日起依序出貨'}
# 2026-12-10 年末の発送のお休み（龍さん決定）：12/28〜12/31 は発送なし。この間のご注文は年明けから順に発送。商品ページ・カートに出す。
# 2026-12-23 発送案内の食い違いを直した：商品ページ・カートの年末の案内も SHIPWIN（12/26 0:00〜1/6 0:00・日本時間）と同じ期間・同じ文にした。
# 12/25 までは通常の発送（決済確認後3日以内・定休日を除く）。12/28〜31 は店頭の休業で、発送の案内とは別。
YE_SHIP_WIN = {'from': '2026-12-24 00:00', 'to': SHIPWIN['to']}   # 実際の発送切替はSHIPWINのまま、事前案内だけ12/24から
def ye_ship_text(lang):
    return SHIPWIN[lang] + ('。' if lang in ('ja', 'zh-tw') else '.' if lang == 'en' else '')
def ye_ship_note(lang, inline=False):
    """商品・カート・特商法・セール一覧で同じ発送期間を事前に案内。実際の通常発送は12/25まで変更しない。"""
    if not BF_PERIODS:
        return ''
    tag = 'span' if inline else 'p'
    cls = 'bfnote yeship' + (' yeship-inline' if inline else '')
    return f'<{tag} class="{cls}" hidden>{esc(ye_ship_text(lang))}</{tag}>'

# ---------- お休みのお知らせ・発送の切り替え（2026-11-11 龍さん・日本時間で自動）----------
# 店舗休業：11/25〜12/4（再開12/5）。お知らせと帯は 11/18 0:00〜12/5 0:00 に自動表示。
# 2026-11-24 龍さん：休みは 12/4（金）まで・12/5（土）再開に変更（前は 12/5 まで・12/6 再開＝11/11 の決定）
# 発送：11/24 0:00〜12/3 0:00 の間だけ、発送の文言を「12/3から順に発送」に切り替える（.shipwhen をJSで差し替え）。
HOLIDAY = {
  'from': '2026-11-18 00:00', 'to': '2026-12-05 00:00',
  'band_ja': '店舗休業：11/25（水）〜12/4（金）。オンラインのご注文は期間中も受付。11/24以降のご注文は12/3から順に発送します。',
  'band_en': 'Shop closed Nov 25–Dec 4. Online orders still accepted; orders from Nov 24 ship from Dec 3.',
  'full_ja': '店舗は12月4日（金）までお休みし、12月5日（土）13:00に再開します。オンラインのご注文は受付中で、12月3日から順に発送します。',
  'full_en': 'The shop is closed until Dec 4 (Fri) and reopens Dec 5 (Sat) at 13:00. Online orders are open and ship from Dec 3, in order.',
}
_HOL_F, _HOL_T = _bf_ms(HOLIDAY['from']), _bf_ms(HOLIDAY['to'])
_SHIP_F, _SHIP_T = _bf_ms(SHIPWIN['from']), _bf_ms(SHIPWIN['to'])
SHIPWIN['en'] = SHIPWIN['en'].rstrip('.')   # 2026-11-23 英語の文の後ろにすでに「.」が続く所（お届けの欄など）で「..」にならないよう、差し替える文の最後の「.」は付けない

# ---------- お知らせ欄にも、店舗休業とブラックフライデーのしくみを出す（2026-11-23 外のレビュー⑤）----------
# 休業：上の帯・お休みの枠と同じ期間（11/18 0:00〜12/5 0:00＝12/4 まで）だけ出す。from の前・until の後は、見る人のスマホ側（NEWS_JS）が隠す。
# ブラックフライデー：カートの割引（gas/site-automation/63c_cart_v1.gs の QC_SALES）と同じ 11/27 0:00〜11/29 23:59。
#   本文は 63c の実際の動きのとおり：クーポン不要・商品ページの「購入する」もカートも 63c の受付を通る（割引は支払いリンクの金額）・
#   割引後の額＝税込×0.8 を100円単位で切り上げ（さらに、お店の下限より下がらない品がある）＝20%が上限で、品によっては20%に満たない。
#   どの品が何%になるかは、お支払い画面（Square）の金額で分かる（サイトでは計算しない）。商品ページの値段は割引前のまま。
_HOL_LAST = (datetime.date.fromisoformat(HOLIDAY['to'][:10]) - datetime.timedelta(days=1)).isoformat()
NEWS_AUTO = [
    # 2026-11-28 告知の整理：お休みはトップの枠1か所にしたので、お知らせ欄からは外す（B1 は使わない）
    # 2026-11-24 龍さん：本日（11/24）は短縮営業。11/24 だけ出す
    {'id': 'B3', 'date': '2026-11-24', 'from': '2026-11-24', 'until': '2026-11-24', 'band': False,
     'text': '本日11月24日（火）は、13:00〜16:00頃までの短縮営業です。'},
    {'id': 'B2', 'date': '2026-11-23', 'from': '', 'until': '2026-11-29', 'band': False,
     # 2026-11-28 告知の整理：1件・短く（割引の細かい説明は商品ページとカートの注記 bf_note にある）
     'text': 'ブラックフライデー：11月29日（日）までオンラインストアがカートで最大20%引き。クーポン不要で、割引後の金額はお支払い画面に出ます。'},
    # 2026-12-10 歳末セール（龍さん決定）：店頭とオンライン同時。店は 12/28〜31 休み＝店頭は 12/27 まで。
    # 2026-12-22 B4 は延長前の文（オンライン 12/31 まで）なので 12/21 で下ろし、延長後の文 B5 に差し替えた。
    {'id': 'B4', 'date': '2026-12-11', 'from': '2026-12-11', 'until': '2026-12-21', 'band': False,
     'link': '/sale/', 'text': 'YEAR END SALE：12月12日（土）から、対象商品が最大30%OFF（品によって15%または30%）。オンラインストアは12月31日（木）まで、店頭は年内最終営業の12月27日（日）まで。オンラインはクーポン不要で、割引後の金額はお支払い画面に出ます。'},
    # 2026-12-22 初売り＝歳末セールの続き（同じ品番・同じ率）。オンラインは 1/11 まで続けて割引。店は 12/28〜31 休み・1/1 から初売り。
    {'id': 'B5', 'date': '2026-12-22', 'from': '2026-12-22', 'until': '2027-01-11', 'band': False,
     'link': '/sale/', 'text': 'YEAR END SALE を初売りまで延長します：対象商品が最大30%OFF（品によって15%または30%）です。店頭の初売りは1/10（日）まで。1/11（月・祝）はお休みです。オンラインセールは1/11まで続きます。1月1日（金）から3日（日）までは、店頭は10時開店です。オンラインはクーポン不要で、割引後の金額はお支払い画面に出ます。12月26日〜1月5日のオンラインのご注文は、1月6日から順に発送します。'},
]
NEWS = sorted(NEWS + [n for n in NEWS_AUTO if not n['until'] or n['until'] >= TODAY], key=lambda n: (n['date'], int(n['id'][1:])), reverse=True)
# 1/1〜3 の開店案内と別に、休業の告知は 1/11 まで表示する（期限は NEWS_JS と共通）。
JAN11_NOTICE = {
    'ja': '店頭の初売りは1/10（日）まで。1/11（月・祝）はお休みです。オンラインセールは1/11まで続きます。',
    'en': 'In-store sale through Jan 10. The shop is closed on Monday, Jan 11. The online sale continues through Jan 11.',
    'th': 'ลดราคาที่หน้าร้านถึง 10 ม.ค. ร้านปิดวันจันทร์ที่ 11 ม.ค. โปรโมชันออนไลน์ถึง 11 ม.ค.',
    'zh-tw': '實體店新年特賣至1/10，1/11（週一、國定假日）店休。網路特賣持續至1/11。',
}

def jan11_notice(lang):
    if not '2027-01-01' <= TODAY <= '2027-01-11':
        return ''
    return f'<div class="holnotice" data-from="2027-01-01" data-until="2027-01-11" lang="{lang}">{html.escape(JAN11_NOTICE[lang])}</div>'

# 初売りの新着掲載は、既存セール・配送の案内と別にする（店頭とオンラインの開始日は別）。
NEW_YEAR_NOTICE = {
    'from': '2026-12-28', 'until': '2027-01-03',
    'ja': ('初売りのお知らせ', '店頭　1/1〜3 各日10時開店', 'オンライン　1/2 10時より順次掲載予定', 'オンライン　初売り新着は順次掲載予定'),
    'en': ('New Year arrivals', 'In-store: Jan 1–3, open at 10 a.m. daily', 'Online listings: planned from Jan 2, 10 a.m. JST', 'Online arrivals: check current listings'),
    'th': ('ประกาศสินค้าเข้าใหม่รับปีใหม่', 'หน้าร้าน: 1–3 ม.ค. เปิด 10:00 น. ทุกวัน', 'ออนไลน์: มีกำหนดเริ่มลงสินค้า 2 ม.ค. 10:00 น. (เวลาญี่ปุ่น)', 'สินค้าเข้าใหม่ออนไลน์: โปรดตรวจสอบรายการสินค้าปัจจุบัน'),
    'zh-tw': ('新年新品上架公告', '實體店：1/1–3 每日上午10時開門', '網路上架：預計1/2 日本時間上午10時起', '網路新品：請查看目前上架情況'),
}
def new_year_notice(lang):
    n = NEW_YEAR_NOTICE
    if lang not in ('ja', 'en', 'th', 'zh-tw') or not (n['from'] <= TODAY <= n['until']):
        return ''
    title, in_store, online, current = n[lang]
    config = json.dumps({'f': _bf_ms(n['from']+' 00:00'), 't': _bf_ms('2027-01-04 00:00'), 'go': _bf_ms('2027-01-02 10:00'), 'before': online, 'after': current}, ensure_ascii=False)
    return (f'<div class="holnotice" id="new-year-notice" data-from="{n["from"]}" data-until="{n["until"]}" lang="{lang}"><b>{html.escape(title)}</b><span>{html.escape(in_store)}</span><br><span data-online>{html.escape(online)}</span></div>'
            '<script>(function(c){var e=document.getElementById("new-year-notice"),o=e.querySelector("[data-online]"),timer;function update(){clearTimeout(timer);var t=Date.now(),v=t<c.go?c.before:c.after,next=t<c.f?c.f:t<c.go?c.go:t<c.t?c.t:Infinity;e.hidden=t<c.f||t>=c.t;if(o.textContent!==v)o.textContent=v;if(isFinite(next))timer=setTimeout(update,Math.min(next-t,2147483647));}update();document.addEventListener("visibilitychange",function(){if(!document.hidden)update();});})(' + config + ');</script>')
HOL_STYLE = ('<style>'
  '.holband{background:#3b4a73;color:#fff;text-align:center;font-size:13px;letter-spacing:.02em;padding:7px 12px;line-height:1.5}'
  # 2026-11-22 トップの大きな黒い四角の正体＝このお知らせの枠。背景に文字色（--kinari＝ほぼ黒）を使っていて、文字も同じ色のため中身が見えない黒い箱になっていた。背景を薄い色（--susu）に、文字を --kinari にして読めるようにする
  '.holnotice{background:var(--susu,#EAE4D8);color:var(--kinari,#120A07);border:1px solid var(--line,#DCD3C3);border-radius:10px;padding:14px 16px;margin:18px var(--gutter,16px);font-size:14px;line-height:1.9}'   # 左右に余白（画面の端にくっつけない）
  '.holnotice b{display:block;margin-bottom:4px;letter-spacing:.04em}'
  '</style>')
# 発送の文言（この語句が本文にあれば .shipwhen で包み、発送期間だけ差し替える）
_SHIP_PHRASES = [
  '決済確認後3日以内に発送（月・火定休を除く）', '決済確認後3日以内に発送（月曜定休を除く）',
  '決済確認後3日以内（月・火定休を除く）に、川越の店舗から発送します', '決済確認後3日以内（月曜定休を除く）に、川越の店舗から発送します',
  'ご注文（決済）の確認後、3日以内（定休日を除く）に発送します',
  'Dispatched within 3 days of payment (closed Mon & Tue)', 'Dispatched within 3 days of payment (closed Mondays)',
  'Dispatched from our Kawagoe shop within 3 days of payment (closed Mon & Tue)',
  # 2026-11-20 購入ボタンの下・よくある質問にも「3日以内」が残り、11/24〜12/3 の本当の発送（12/3から）と食い違っていたので足した
  '決済後3日以内に発送', 'Ships within 3 days',
  '決済の確認後3日以内に、川越の店から発送します（月曜定休を除く）', 'We dispatch within 3 days of payment (excluding our closed days)',
  # 2026-11-23 外のレビュー②：英語の商品ページの「Delivery」の文が囲まれず、11/24〜12/3 も「3日以内」のままだったので足した
  'Dispatched from our Kawagoe shop within 3 days of payment (closed Mondays)',
  # S-1129-02：ガイドページの「遠くて行けないとき」の文が囲まれず、休業中も「3日以内」のままだったので足した
  '決済確認後3日以内（定休日を除く）に川越の店舗から発送します',
  # 2026-12-04：英語の特定商取引法ページ（/en/tokushoho/）の「引渡時期」も休業中に差し替わるように足した
  'Dispatched within 3 days of payment (excluding closed days)',
  # 足した言語は辞書で訳した後に wrap_ship を通るため、実際に表示する文言も囲む。
  'จัดส่งภายใน 3 วันหลังชำระเงิน (หยุดวันจันทร์)', 'จัดส่งจากร้านที่คาวาโกเอะภายใน 3 วันหลังชำระเงิน (หยุดวันจันทร์)',
  'ร้านจัดส่งภายใน 3 วันหลังชำระเงิน (ไม่นับวันหยุดของร้าน)', 'จัดส่งภายใน 3 วัน',
  '付款後 3 天內出貨（週一公休）', '付款後 3 天內由川越店鋪出貨（週一公休）',
  '付款後 3 天內出貨（公休日除外）', '3 天內出貨',
]
def wrap_ship(html):
    """発送の時期の文言を .shipwhen で包む（発送期間中だけJSが差し替える）。長い語句から先に処理。"""
    for ph in sorted(_SHIP_PHRASES, key=len, reverse=True):
        if ph in html and 'shipwhen' not in html.split(ph)[0][-40:]:
            html = html.replace(ph, '<span class="shipwhen">' + ph + '</span>')
    return html
SHIPTILE_HEADS = ('3日以内に発送', 'Ships in 3 days', 'จัดส่งภายใน 3 วัน', '3 天內出貨')
SHIPTILE_TXT = {'ja': ('1/6から順に発送', '12/26〜1/5のご注文'), 'en': ('Ships from Jan 6', 'Orders placed Dec 26–Jan 5'),
                'th': ('ทยอยจัดส่งตั้งแต่ 6 ม.ค.', 'คำสั่งซื้อ 26 ธ.ค.–5 ม.ค.'), 'zh-tw': ('1月6日起依序出貨', '12月26日至1月5日的訂單')}
SHIP_PRE_TXT = {'ja': '12月25日までのご注文：', 'en': 'Orders through Dec 25: ',
                'th': 'คำสั่งซื้อถึงวันที่ 25 ธ.ค.: ', 'zh-tw': '截至12月25日的訂單：'}
def hol_band(lang):
    # 2026-11-28 告知の整理：お休み・発送の案内はトップの「お休みのお知らせ」の枠1か所にする（上の帯の2段目・お知らせ欄には出さない）
    return ''
    return '<div class="holband" id="holband" role="status" hidden>' + esc(HOLIDAY['band_' + lang]) + '</div>'
def hol_notice(lang):
    ttl = 'お休みのお知らせ' if lang == 'ja' else 'Shop closure'
    return '<div class="holnotice" id="holnotice" hidden><b>' + ttl + '</b>' + esc(HOLIDAY['full_' + I18N.base_lang(lang)]) + '</div>'
# 事前案内中は通常発送の対象（12/25まで）を明記し、実発送期間のみ1/6発送へ切り替える。
# 開いたまま日付をまたいでも更新し、期間終了時は元の文・wbr等を戻す。
_SHIP_NOTICE_JS = '''(function(c){
function go(){
 var n=Date.now();
 if(n>=c.hf&&n<c.ht){["holband","holnotice"].forEach(function(id){var e=document.getElementById(id);if(e)e.hidden=false;});}
 var ps=Array.from(document.querySelectorAll(".shipwhen")).map(function(e){return {e:e,html:e.innerHTML,text:e.textContent};});
 var ts=Array.from(document.querySelectorAll(".shiptile")).map(function(e){var b=e.querySelector("b"),p=e.querySelector("span");return {b:b,p:p,bhtml:b&&b.innerHTML,phtml:p&&p.innerHTML,btext:b&&b.textContent};});
 var last=0;
 function ship(){
  var t=Date.now(),st=t>=c.sf&&t<c.st?2:t>=c.pf&&t<c.sf?1:0;
  if(st===last)return;
  ps.forEach(function(x){if(st===0)x.e.innerHTML=x.html;else x.e.textContent=st===2?c.actual:c.pre+x.text;});
  ts.forEach(function(x){
   if(x.b){if(st===0)x.b.innerHTML=x.bhtml;else x.b.textContent=st===2?c.tile[0]:c.pre+x.btext;}
   if(x.p){if(st===2)x.p.textContent=c.tile[1];else if(last===2)x.p.innerHTML=x.phtml;}
  });
  last=st;
 }
 ship();if(ps.length||ts.length)setInterval(ship,30000);
}
if(document.readyState!=="loading")go();else document.addEventListener("DOMContentLoaded",go);
})(__SHIP_CONF__);'''
def site_notice_js(lang):
    cfg = {'hf': _HOL_F, 'ht': _HOL_T, 'pf': _bf_ms(YE_SHIP_WIN['from']), 'sf': _SHIP_F, 'st': _SHIP_T,
           'actual': SHIPWIN[lang], 'pre': SHIP_PRE_TXT[lang], 'tile': SHIPTILE_TXT[lang]}
    return HOL_STYLE + '<script>' + _SHIP_NOTICE_JS.replace('__SHIP_CONF__', json.dumps(cfg, ensure_ascii=False)) + '</script>'

# ---------- 文言（日本語／英語） ----------
T = {
 'ja': {
  'util': '<b>毎週水曜 新着入荷</b>　送料込み・決済確認後3日以内に発送（月・火定休を除く）',
  'nav': [('/#list', '商品一覧'), ('/blog/', 'ブログ'), ('/#store', '店舗'), ('/#faq', 'Q&amp;A')],
  'hero_h': 'One<br>of <em>One.</em>',
  'hero_h1': '川越の古民家古着屋 小判鮫',   # 2026-12-07：見た目の「One of One.」は残し、ページの見出し（h1）に地域の言葉を出す
  'hero_p': '埼玉・川越、築約80年の古民家から。<br>国内外で買い付けたヴィンテージ古着と、オリジナルの「GAW」。<br>どれも一点もので、同じものはありません。',   # 2026-11-04 龍さん：文ごとに改行（PC・スマホとも読みやすく）
  'hero_btn': '一点ものを見る',
  'map': '地図を開く ／ 川越市元町1-14-5',
  'days_h': '営業日', 'days': '水〜日 12:00–20:00（月・火 定休）', 'today_open': '本日営業', 'today_closed': '本日定休',
  'menu': 'メニュー', 'menu_close': '閉じる', 'menu_cats': 'ジャンルで選ぶ', 'menu_all': 'すべての商品', 'menu_more': 'お店のこと',
  'list_h': 'In Stock', 'list_s': 'オンラインで買える一点もの（毎週水曜更新）', 'unit': '点', 'count_unit': '点（在庫・SOLD除く）', 'see_all': 'すべて見る', 'new_in': '新着',
  'kw_l': '文字で探す', 'kw_ph': '例：Levi\'s　90s　デニム', 'pr_l': '値段', 'pr_all': 'すべて',
  'pr_bands': ['〜1万円', '1万〜2万円', '2万円〜'], 'finder_l': '手持ちの服の身幅', 'finder_u': 'cm ±3cmの服を表示', 'finder_sold': '売れた一点ものも見る', 'finder_clear': '条件をクリア',
  'finder_hint': '身幅＝脇の下から脇の下までを平らに置いて測った長さ。いちばん気に入っている服で測るのがおすすめです。',
  'empty_w': '身幅{w}cm前後の服は、いまはありません。毎週水曜に新着が入ります。', 'empty': '条件に合う一点ものは、いまはありません。',
  'fit': '身幅{w}cm（{d}）', 'same': '同じ',
  'one': '1点限り', 'tax': '税込', 'tax_ship': '税込・送料込み',
  'trust': [('送料込み', '表示価格は税込・送料込み'), ('3日以内に発送', '決済確認後（月・火定休を除く）'),
            ('川越の実店舗', '古物商許可 ' + SHOP['kobutsu']), ('お店の評判', '<a href="{gm}" rel="noopener">Googleマップでクチコミを見る</a>')],
  'store_p': '古着屋 小判鮫（KOBANZAME）は、埼玉県川越市元町にある築約80年の古民家で営業している古着屋です。国内外で買い付けたヴィンテージ古着と、小判鮫オリジナルのリメイクアクセサリー「GAW」を扱っています。ブランドや流行ではなく、素材・質感・その一点にしかない空気感で選んでいます。サイトに載っている商品は、店頭にも並んでいます。',
  'store_dl': [('住所', None), ('営業', '12:00–20:00'), ('定休日', '月曜・火曜'), ('お問い合わせ', SHOP['email'])],
  'faq_s': 'よくある質問',
  'buy': '購入する（クレジットカード）', 'buy_s': '購入する', 'soldout': 'SOLD OUT', 'prep': '準備中（まもなく購入できるようになります）',
  'hold_btn': '店頭で見たい・取り置きする（{n}日間）',
  'hold_p': '川越・元町の店頭で{n}日間お取り置きします。下の内容をInstagramのDMかメールで送ってください。',
  'hold_code': '取り置き希望／{sku}／来店予定日：　月　日／お名前：',
  'hold_to': '送り先', 'hold_mail': 'メール', 'hold_note': '店頭やネットで先に売れていた場合は、こちらからご連絡します。',
  'ship': '<b>一点もの・在庫1点。</b>Squareの安全な決済ページへ進みます。<br>先に店頭などで売れていた場合は、全額返金いたします。<br>決済確認後3日以内に発送（月・火定休を除く）',
  'stock1': '在庫1点', 'width': '身幅 {w}cm',
  'assure': ['送料込み・追加料金なし', '会員登録不要', '決済はSquare（カード情報は当店に残りません）', '決済後3日以内に発送／売り切れ時は全額返金'],
  'mercari_buy': 'メルカリで買う', 'ask_ig': 'サイズや状態を質問する（Instagram）',
  'story': 'この一着の話', 'specs': '仕様・サイズ', 'delivery': '配送・返品',
  'howto': '実寸は平置きで測っています。身幅＝脇の下から脇の下、着丈＝襟のつけ根から裾まで。お手持ちの服を同じように測って比べると、サイズの失敗が減ります。',
  'delivery_p': '送料込み。<br>決済確認後3日以内（月・火定休を除く）に、川越の店舗から発送します。<br>古着・一点ものの性質上、お客様都合の返品はお受けしていません。<br>商品説明と著しく異なる場合や発送間違いの場合は、到着後4日以内にメールでご連絡ください。',   # 2026-11-04 龍さん：文ごとに改行
  'byline': '文：小判鮫オーナー・専属バイヤー 龍',
  'related': 'こういうのもおすすめです', 'draft': '下書き（まだ公開していません）｜毎週水曜の夜（20時台）に公開されます',
  'journal_h': 'Journal', 'journal_s': '一点ものの、成り立ちの記録',
  'legal': [('/tokushoho/', '特定商取引法に基づく表記'), ('/privacy/', 'プライバシーポリシー')],
  'gm': 'Googleマップ', 'rank_new': '新品・未使用', 'rank_vin': 'ヴィンテージ（経年あり）', 'rank': '状態 {r}',
  'cats': {'outer': 'アウター', 'tops': 'トップス', 'bottoms': 'パンツ・スカート', 'dress': 'ワンピース', 'shoes': '靴', 'acc': 'アクセサリー・GAW', 'other': '小物・雑貨'},
  'nf_p': 'お探しのページは見つかりませんでした。売れた商品も、ふだんはSOLDとしてページを残しています。', 'nf_btn': 'オンラインで買える一点もの',
  'top_title': '川越の古着屋 小判鮫｜古民家ヴィンテージショップ KOBANZAME',   # 2026-12-07 チャッピー P-1207-08：地域の言葉を先頭に
  'top_desc': '埼玉県川越市元町、築約80年の古民家で営業する古着屋 小判鮫（KOBANZAME）。国内外で買い付けたヴィンテージ古着と、オリジナルのリメイクアクセサリー「GAW」。すべて一点もの。サイトからクレジットカードで購入できます（送料込み）。',
  'jr_title': 'ジャーナル｜古着屋 小判鮫 KOBANZAME', 'jr_desc': '一点ものの古着とGAWアクセサリーの成り立ちの記録。写真と採寸つきで、掲載中の商品はクレジットカードで購入できます（送料込み）。',
  'no_en': '',
 },
 'en': {
  'util': '<b>New arrivals every Wednesday</b>　Shipping included · Dispatched within 3 days of payment (closed Mon & Tue)',
  'nav': [('/en/#list', 'Shop'), ('/blog/', 'Blog'), ('/en/#store', 'Store'), ('/en/#faq', 'FAQ')],
  'hero_h': 'One<br>of <em>One.</em>',
  'hero_h1': 'Kobanzame — a vintage clothing shop in an old house in Kawagoe',
  'hero_p': 'From an 80-year-old wooden house in Kawagoe, Saitama. Vintage clothing sourced in Japan and abroad, and our own remake line, GAW. Every piece is one of a kind.',
  'hero_btn': 'See the pieces',
  'map': 'Open map / 1-14-5 Motomachi, Kawagoe',
  'days_h': 'Open', 'days': 'Wed–Sun 12:00–20:00 (closed Mon & Tue)', 'today_open': 'Open today', 'today_closed': 'Closed today',
  'menu': 'Menu', 'menu_close': 'Close', 'menu_cats': 'Shop by category', 'menu_all': 'All items', 'menu_more': 'About the shop',
  'list_h': 'In Stock', 'list_s': 'One-of-a-kind pieces you can buy online (updated every Wednesday)', 'unit': ' items', 'count_unit': ' for sale', 'see_all': 'See all', 'new_in': 'New in',
  'kw_l': 'Search', 'kw_ph': 'e.g. Levi\'s 90s denim', 'pr_l': 'Price', 'pr_all': 'Any',
  'pr_bands': ['Under ¥10,000', '¥10,000–20,000', '¥20,000 and up'], 'finder_l': 'Chest width of a piece you own', 'finder_u': 'cm — show pieces within ±3 cm', 'finder_sold': 'Show sold pieces', 'finder_clear': 'Clear',
  'finder_hint': 'Chest width = measured flat, armpit to armpit. Measure the piece you like best for the closest match.',
  'empty_w': 'Nothing around {w} cm right now. New pieces arrive every Wednesday.', 'empty': 'Nothing matches right now.',
  'fit': 'Chest {w} cm ({d})', 'same': 'same',
  'one': 'Only 1', 'tax': 'tax incl.', 'tax_ship': 'tax & shipping incl.',
  'trust': [('Shipping included', 'Prices include tax and domestic shipping'), ('Ships in 3 days', 'After payment (closed Mon & Tue)'),
            ('A real shop in Kawagoe', 'Licensed secondhand dealer (Saitama Pref. No. 431080060786)'), ('Reviews', '<a href="{gm}" rel="noopener">Read reviews on Google Maps</a>')],
  'store_p': 'Kobanzame is a vintage clothing shop in an 80-year-old wooden house in Motomachi, Kawagoe, Saitama. We carry vintage clothing sourced in Japan and abroad, and GAW, our own line of remade accessories. We choose by material, texture and the feel of each single piece, not by brand or trend. Everything on this site is also in the shop.',
  'store_dl': [('Address', None), ('Hours', '12:00–20:00'), ('Closed', 'Mondays & Tuesdays'), ('Contact', SHOP['email'])],
  'faq_s': 'Frequently asked questions',
  'buy': 'Buy now (credit card)', 'buy_s': 'Buy now', 'soldout': 'SOLD OUT', 'prep': 'Coming soon',
  'hold_btn': 'See it in the shop / hold it ({n} days)',
  'hold_p': 'We will hold it at the shop in Kawagoe for {n} days. Send the message below by Instagram DM or email.',
  'hold_code': 'Hold request / {sku} / visit date: / name:',
  'hold_to': 'Send to', 'hold_mail': 'Email', 'hold_note': 'If it sells first in the shop or online, we will let you know.',
  'ship': '<b>One of a kind, 1 in stock.</b> You will go to Square\'s secure checkout. If it sells first elsewhere we may not be able to accept your order, and you will get a full refund.<br>Online checkout ships within Japan. For overseas shipping, please contact us before buying. Overseas delivery can take 1–2 weeks, and import duties and taxes are paid by the recipient on delivery.<br>If the payment screen does not open from an overseas connection, please email us at ' + SHOP['email'] + '.',   # S-1129-02
  'stock1': '1 in stock', 'width': 'Chest {w} cm',
  'assure': ['Shipping within Japan included', 'No account needed', 'Secure checkout by Square', 'Ships within 3 days · full refund if sold'],
  'mercari_buy': '', 'ask_ig': 'Ask about size or condition (Instagram)',
  'intl_h': 'Outside Japan?',
  'intl_p': 'Ships from Kawagoe, Japan by FedEx or Japan Post. Please allow 1–2 weeks for delivery (packing, export paperwork and customs). We quote shipping for your country and send a Square invoice. Import duties and taxes are not included: the recipient pays them to the carrier on delivery.',   # 2026-12-09 オーナー「関税は相手が払う・海外は1〜2週間もらう可能性」
  'intl_btn': 'Ask for a shipping quote',
  'intl_no': 'This piece cannot be shipped outside Japan (export rules for the material).',
  'story': 'The story', 'specs': 'Details & size', 'delivery': 'Shipping & returns',
  'howto': 'Measured flat. Chest = armpit to armpit; length = base of collar to hem. Measure a piece you own the same way to compare.',
  'delivery_p': 'Domestic shipping included. Dispatched from our Kawagoe shop within 3 days of payment (closed Mon & Tue). As these are one-of-a-kind vintage items, we do not accept returns for change of mind. If the item differs significantly from the description or we sent the wrong item, email us within 4 days of arrival.',
  'byline': 'Words: Ryu, owner & buyer at Kobanzame',
  'related': 'You might also like these', 'draft': 'Draft (not yet published) | goes live on Wednesday evening (around 8 pm, Japan time)',
  'journal_h': 'Journal', 'journal_s': 'Where each piece comes from',
  'legal': [('/en/legal/', 'Legal notice & privacy'), ('/en/tokushoho/', 'Specified Commercial Transactions Act')],
  'gm': 'Google Maps', 'rank_new': 'New, unused', 'rank_vin': 'Vintage (signs of age)', 'rank': 'Condition {r}',
  'cats': {'outer': 'Outerwear', 'tops': 'Tops', 'bottoms': 'Pants & skirts', 'dress': 'Dresses', 'shoes': 'Shoes', 'acc': 'Accessories & GAW', 'other': 'Goods'},
  'nf_p': 'We could not find that page. Sold pieces usually stay on the site marked SOLD.', 'nf_btn': 'See the pieces',
  'top_title': 'Kobanzame | Vintage clothing shop in Kawagoe, Japan',
  'top_desc': 'Vintage clothing shop in an 80-year-old wooden house in Kawagoe, Saitama. One-of-a-kind pieces from Japan and abroad, plus our remade GAW accessories.',
  'jr_title': 'Journal | Kobanzame, Kawagoe', 'jr_desc': 'Where each one-of-a-kind piece comes from. Listed pieces can be bought online.',
  'no_en': 'English description coming soon. The details below are in Japanese.',
 },
}
# ---------- ワークショップ（2026-10-07 龍さん決定A） ----------
# 予約は外部の予約サイト（concentsocket.com）。このサイトには案内と「予約する」ボタンだけを置く。
# WS_FROM より前の日付で作ったときは、ページもメニューの入り口も出さない（予約受付の開始日に合わせる）。
# 料金は「税込・1人」と書く（2026-11-13 更新。もとは 2026-10-15 の「10/24開催分」）。「期間限定」は終了日が未定だと有利誤認のおそれがあるため使わない。
# 比べる「通常価格」も書かない（二重価格表示にしない）。
WS_FROM = '2026-10-21'
WS_OPEN = TODAY >= WS_FROM
# 予約の受付（2026-10-23 龍さん決定B「予約サイトはまだ準備中にしておいて」）。
# False の間は「予約する」ボタンを出さず「予約は準備中です」と表示し、メニューも「（準備中）」付きにする。
# 予約サイトが整ったら True に戻す（RESERVE の行き先も新しいサイトに）。
# 2026-12-12 龍さん決定：天然石ブレスレットのワークショップは 2027-01-13 から。予約は 2027-01-08 から受ける（入口は /workshop/ → /reserve/）。
#   WS_BOOKING はビルドの日付で決まる。サイトは毎日の商品の更新で作り直されるが、1/8 の0時ちょうどには作り直されないので、
#   ページの中の小さなスクリプトが、見る人の日本時間の日付で「1月8日から受付」と「予約する」ボタンを切り替える（作り直しを待たない）。
WS_BOOKING_FROM = '2027-01-08'
WS_BOOKING = TODAY >= WS_BOOKING_FROM
WS_EARLY_N, WS_EARLY_PRICE = 50, 1100   # 最初の50名さまに限り 1,100円（税込）。50名に届いたかどうかは予約の仕組み（GAS 65番）が数え、ページが読んで切り替える
RESERVE = '/reserve/?c='   # 2026-11-13 自前の予約画面（tools/reserve_page.py・GAS 65番）。旧：concentsocket（友人作）は使わない
WORKSHOPS = [
    # 2026-12-12 天然石を革小物より上に出す（龍さんの決定）。革小物は 'soon'（準備中）のまま
    {'id': 'stone-beads', 'reserve': RESERVE + 'stone-beads', 'price': 1200, 'minutes': 30, 'max': 2, 'early': True,
     'ja': {'name': '天然石ビーズブレスレットワークショップ',
            'lead': '店頭にある天然石のビーズから1種類を選んで、ブレスレットを作ります。完成品はその場でお持ち帰りいただけます。',
            'notes': ['料金には石1種類分が含まれます', '2種類以上使いたい場合は、1種類につき＋100円（当日店頭でお支払い）', '選べる石は、その日の店頭の在庫によって変わります', 'ご予約の料金のお支払いは、当日、店頭でお願いします', '店のセール・割引の対象外です']},
     'en': {'name': 'Natural stone bead bracelet workshop',
            'lead': 'Choose one kind of natural stone bead from what we have in the shop that day and make your own bracelet. Take it home the same day.',
            'notes': ['The price includes one kind of stone', 'Each additional kind is +100 yen, paid in the shop on the day', 'The stones on offer depend on what is in stock that day', 'You pay for your booking in the shop on the day', 'Not eligible for shop sales or discounts']}},
    # 2026-11-13 龍さん決定：真鍮バングルはやめる（加工に時間と手間）。革小物に移す。料金・中身が決まるまで 'soon'（予約ボタンを出さない）
    {'id': 'leather', 'reserve': RESERVE + 'leather', 'price': None, 'minutes': None, 'max': 2, 'soon': True,
     'ja': {'name': '革小物ワークショップ（準備中）',
            'lead': '刻印（スタンプ）を打って、ライターケースや小銭入れなどの革小物を作ります。中身と料金は、決まり次第このページと Instagram でお知らせします。',
            'notes': ['完成品はその場でお持ち帰りいただけます']},
     'en': {'name': 'Leather goods workshop (coming soon)',
            'lead': 'Stamp your own marks and make a small leather piece such as a lighter case or a coin purse. Details and price will be announced here and on Instagram.',
            'notes': ['Take it home the same day']}},
]
if WS_OPEN:
    T_WS_NAV = ({'ja': ('/workshop/', 'ワークショップ'), 'en': ('/en/workshop/', 'Workshops')} if WS_BOOKING else
                {'ja': ('/workshop/', 'ワークショップ（1月8日から予約）'), 'en': ('/en/workshop/', 'Workshops (booking soon)')})   # 2026-12-12：受付の開始日（1/8）を書く。1/8 を過ぎても作り直しが遅れた間は「1月8日から」のままだが、嘘にはならない

CAT_EN = {'outer': 'Outer', 'tops': 'Tops', 'bottoms': 'Bottoms', 'dress': 'Dresses', 'shoes': 'Shoes', 'acc': 'Accessories', 'other': 'Goods'}

# 2026-11-06 方針書 v1.2 §1（龍さん）：AI運営の宣言文と価格注記。文は一字一句そのまま（変えるときは方針書を先に直す）。
# 「値下げしました」などの告知・元の値段との比較・「店頭より安い」などの言い方は入れない。
PRICE_NOTE = {
    'ja': 'オンラインの価格は、店頭の値札とは異なることがあります。',
    'en': 'Online prices may differ from the price tags in the shop.',
}
PRICE_AT_ORDER = {
    'ja': 'ご注文時点で商品ページに表示している価格で販売します。',
    'en': 'We sell at the price shown on the item page at the time of your order.',
}
FAQ_AI_ID = 'faq-ai'   # フッターの「くわしく」からこの質問へ
# 「#faq-ai」で開いたとき、その質問を開いた状態にする
FAQ_OPEN_JS = "<script>(function(){function o(){var h=location.hash.slice(1);if(!h)return;var d=document.getElementById(h);if(d&&d.tagName==='DETAILS')d.open=true;}o();window.addEventListener('hashchange',o);})();</script>"
FAQ = {
 'ja': [
    ('小判鮫はどこにある古着屋ですか？', f'埼玉県川越市元町1-14-5（〒350-0062）にある、築約80年の古民家で営業している古着屋です。運営は{SHOP["company"]}です。'),
    ('営業時間と定休日は？', '12:00〜20:00の営業で、毎週月曜日・火曜日が定休日です。臨時の休みや営業時間の変更はInstagramでお知らせします。'),
    ('どんなものを扱っていますか？', '国内外で買い付けたヴィンテージ古着（メンズ・レディース）と、小判鮫オリジナルのリメイクアクセサリー「GAW」を扱っています。商品はすべて一点ものです。'),
    ('GAWとは何ですか？', '小判鮫オリジナルのリメイクアクセサリーのラインです。古いスプーンなどの素材を、ペンダントやバングルなどの一点ものに作り直しています。'),
    ('通販で買えますか？', 'はい。このサイトに載っている商品は、クレジットカード（Square決済）でそのまま購入できます。メルカリShopsでも販売しています。'),
    ('送料はかかりますか？', 'このサイトで購入した場合、表示価格は税込・送料込みです。'),
    ('いつ届きますか？', 'ご注文（決済）の確認後、3日以内（定休日を除く）に発送します。'),
    ('返品はできますか？', '古着・一点ものの性質上、お客様都合による返品はお受けしていません。商品説明と著しく異なる場合や発送間違いの場合は、到着後4日以内にメールでご連絡ください。'),
    ('取り置きはできますか？', '一点ものなので、サイト・店頭ともお取り置きはしていません。先着順でのご案内です。'),
    ('店頭とネットの在庫は同じですか？', 'はい。このサイト・店頭・メルカリShopsで同じ一点を販売しています（在庫を共有しています）。売れた時点でほかの販路は止まりますが、ごくまれに同時に売れた場合は、先に決済が完了したご注文を優先し、もう一方のお客様にはご連絡のうえ全額返金いたします。'),
    ('ネットの価格は店頭と同じですか？', '異なることがあります。オンラインの価格と店頭の値札は別に管理しているため、違う場合があります。ご注文時点で商品ページに表示している価格で販売します。値引きのご相談はお受けしていません。'),
 ],
 'en': [
    ('Where is Kobanzame?', 'At 1-14-5 Motomachi, Kawagoe, Saitama (350-0062), in an 80-year-old wooden house. The shop is run by Plug Inc.'),
    ('Opening hours?', 'Open 12:00–20:00. Closed every Monday and Tuesday. Changes are announced on Instagram.'),
    ('What do you sell?', 'Vintage clothing sourced in Japan and abroad (men\'s and women\'s) and GAW, our own line of remade accessories. Every piece is one of a kind.'),
    ('What is GAW?', 'Kobanzame\'s own remake accessory line. We turn materials such as old spoons into one-of-a-kind pendants, bangles and more.'),
    ('Can I buy online?', 'Yes. Pieces on this site can be bought by credit card through Square. Online checkout ships within Japan; for overseas shipping, contact us first. Overseas delivery can take 1–2 weeks, and import duties and taxes are paid by the recipient on delivery.'),
    ('Is shipping included?', 'Yes. Prices on this site include tax and domestic shipping.'),
    ('When will it arrive?', 'We dispatch within 3 days of payment (excluding our closed days).'),
    ('Can I return it?', 'As these are one-of-a-kind vintage items, we do not accept returns for change of mind. If the item differs significantly from the description or we sent the wrong item, email us within 4 days of arrival.'),
    ('Can you hold a piece for me?', 'Every piece is one of a kind, so we do not hold items, online or in the shop. First come, first served.'),
    ('Is online stock the same as in the shop?', 'Yes. The same one-of-a-kind pieces are sold on this site, in the shop and on Mercari Shops (shared stock). Other channels are stopped once a piece sells; in the rare case that it sells in two places at once, the order paid first is honoured and the other customer is contacted and fully refunded.'),
    ('Are online prices the same as in the shop?', 'They may differ. Online prices and the in-shop price tags are managed separately. We sell at the price shown on the item page at the time of your order. We do not accept requests for discounts.'),
 ],
}
FAQ_IDS = {}

# ---------- 11月1日からの新しい営業日（火〜日 13:00–20:00・月曜定休）----------
# 〜10/25：今の表示（水〜日 12:00–20:00・月火定休）のまま
# 10/26〜10/31：今の表示＋「11/1から」のお知らせ
# 11/1〜：新しい表示
if NEWHOURS:
    T['ja'].update({
        'util': '<b>毎週水曜 新着入荷</b>　送料込み・決済確認後3日以内に発送（月曜定休を除く）',
        'days': '火〜日 13:00–20:00（月曜定休・祝日は営業）',
        'trust': [(a, '決済確認後（月曜定休を除く）' if a == '3日以内に発送' else b) for a, b in T['ja']['trust']],
        'store_dl': [('住所', None), ('営業', '13:00–20:00／月曜定休（祝日営業）'), ('お問い合わせ', SHOP['email'])],
        'ship': T['ja']['ship'].replace('（月・火定休を除く）', '（月曜定休を除く）'),
        'delivery_p': T['ja']['delivery_p'].replace('3日以内（月・火定休を除く）に', '3日以内（月曜定休を除く）に'),
    })
    T['en'].update({
        'util': '<b>New arrivals every Wednesday</b>　Shipping included · Dispatched within 3 days of payment (closed Mondays)',
        'days': 'Tue–Sun 13:00–20:00 (closed Mon, open on holidays)',
        'trust': [(a, 'After payment (closed Mondays)' if a == 'Ships in 3 days' else b) for a, b in T['en']['trust']],  # 2026-10-30 英語版の「3日以内に発送」の欄が月火定休のまま残っていたので追加
        'store_dl': [('Hours', '13:00–20:00 (until 22:00 in Jul–Aug)') if a == 'Hours' else ('Closed', 'Mondays (open on public holidays)') if a == 'Closed' else (a, b) for a, b in T['en']['store_dl']],
        'delivery_p': T['en']['delivery_p'].replace(' (closed Mon & Tue)', ' (closed Mondays)'),
    })
    FAQ['ja'] = [(q, '13:00〜20:00の営業で、定休日は毎週月曜日です（祝日の月曜は営業）。7〜8月は22:00まで営業します。臨時の休みや営業時間の変更はInstagramでお知らせします。') if q == '営業時間と定休日は？' else (q, a) for q, a in FAQ['ja']]
    FAQ['en'] = [(q, 'Open 13:00–20:00, Tuesday to Sunday. Closed on Mondays (open on public holidays). Until 22:00 in July and August. Changes are announced on Instagram.') if q == 'Opening hours?' else (q, a) for q, a in FAQ['en']]
elif NOTICE:
    T['ja']['util'] += '　<b>11/1から 月曜定休・13時開店</b>'
    T['ja']['days'] += '<span class="soon">11月1日から 火〜日 13:00–20:00（月曜定休・祝日は営業）</span>'
    T['en']['util'] += '　<b>New hours from 1 Nov</b>'
    T['en']['days'] += '<span class="soon">From 1 November: Tue–Sun 13:00–20:00 (closed Mon)</span>'
    FAQ['ja'] = [(q, a + '2026年11月1日からは、火曜〜日曜の13:00〜20:00営業・月曜定休（祝日は営業）になります。') if q == '営業時間と定休日は？' else (q, a) for q, a in FAQ['ja']]
    FAQ['en'] = [(q, a + ' From 1 November 2026: Tuesday to Sunday 13:00–20:00, closed on Mondays.') if q == 'Opening hours?' else (q, a) for q, a in FAQ['en']]
HOURS_LINE = {'ja': ('13:00–20:00・月曜定休' if NEWHOURS else '12:00–20:00・月曜・火曜定休'),
              'en': ('13:00–20:00, closed Mon' if NEWHOURS else '12:00–20:00, closed Mon & Tue')}
CLOSED_WEEKDAYS_JS = '[1]' if NEWHOURS else '[1,2]'   # 本日営業/定休バッジ用（0=日 1=月 2=火）

# お知らせ（帯）：「帯に出す」印のお知らせを、上の帯の先頭に足す（日本語ページだけ）。期限の日を過ぎたら画面側でも隠す
if NEWS_BAND:
    T['ja']['util'] = ''.join(
        f'<span class="nb" data-until="{n["until"]}"><b>{html.escape(n["text"])}</b>　</span>' for n in NEWS_BAND) + T['ja']['util']

# ---------- 共通の小さな関数 ----------
def esc(s):
    return html.escape(str(s))

def pre(lang):
    return I18N.prefix(lang)   # 日本語は ''、英語は '/en'、足した言語は '/th'・'/zh-tw'

def site_price(p):
    base = int(p['prices']['site'])
    # 税込＝税抜×1.1 を10円単位に切り上げ（小数の誤差を避けるため整数で計算：base*11/100 を切り上げて ×10）
    return (-(-base * 11 // 100)) * 10 if ADD_TAX else base

def usd_span(n, lang):
    """2026-11-03 龍さん「英語版にドル表記を、為替で変わるように」：見る人のブラウザがその日の為替でドルを出す（円のまま払う）"""
    return f'<span class="usd" data-jpy="{int(n)}" hidden></span>' if lang == 'en' else ''

# 為替：欧州中央銀行の毎営業日の値（frankfurter）→ だめなら open.er-api.com。ブラウザに6時間だけ覚える。取れなければドルは出さない
USD_JS = '''<script>(function(){var K='kzfx6',H=6*36e5,c=null;try{c=JSON.parse(localStorage.getItem(K)||'null')}catch(e){}
function show(x){if(!x||!(x.r>0))return;var n=document.querySelectorAll('.usd[data-jpy]');n.forEach(function(el){el.textContent='≈ US$'+Math.round(el.getAttribute('data-jpy')*x.r).toLocaleString('en-US');el.title='Rate of '+x.d;el.hidden=false});if(n.length){document.querySelectorAll('.usdnote').forEach(function(el){el.hidden=false})}}
function save(x){try{localStorage.setItem(K,JSON.stringify(x))}catch(e){}show(x)}
if(c&&Date.now()-c.t<H){show(c);return}
fetch('https://api.frankfurter.dev/v1/latest?base=JPY&symbols=USD').then(function(r){return r.json()}).then(function(j){save({r:j.rates.USD,d:j.date,t:Date.now()})})
.catch(function(){fetch('https://open.er-api.com/v6/latest/JPY').then(function(r){return r.json()}).then(function(j){save({r:j.rates.USD,d:String(j.time_last_update_utc||'').slice(5,16),t:Date.now()})}).catch(function(){})})})();</script>'''

# ---------- カート（2026-11-04 カートA） ----------
# 商品ページの「カートに入れる」→ ブラウザに品番を覚える（会員登録なし）→ /cart/ で「まとめて購入」→ GAS 63c が値段と在庫を確かめて
# Square の支払いリンク（明細が複数行）を1本作る → Square の決済画面へ。値段はサイトから送らない（サーバー側で決める）
def buy_via_cart():
    """2026-11-06 決定A：1点の購入もカートの受付（63c番）を通すか。受付の URL が無いあいだは必ず False（63番のリンクのまま）"""
    return bool(BUY_VIA_CART and CART_ENDPOINT)

def _ring_select(sku):
    """号数を選ぶ欄を付ける品か（data/ring_sizes.json の select）"""
    return bool(RING_SIZES.get(str(sku).upper(), {}).get('select'))

def buyable(p):
    """購入ボタンを出してよいか（売れたかどうかは呼ぶ側で見る）。決定Aの後は「サイトの値段がある」こと、それまでは63番のリンクがあること"""
    if not buy_via_cart() and p.get('sku') and _ring_select(p['sku']):
        return False   # 号数を選ぶ品は、受付（63c番）を通さない古いリンクでは売らない（号数が注文に残らないため）
    if buy_via_cart():
        try:
            return site_price(p) > 0
        except (KeyError, TypeError, ValueError):
            return False
    return bool(p['links'].get('square'))

def cart_add_html(p, lang, name, price, path, img):
    return (f'<button type="button" class="btn ghost cartadd" hidden data-sku="{esc(p["sku"])}" data-name="{esc(name)}" '
            f'data-price="{int(price)}" data-url="{esc(path)}" data-img="{esc(img)}">'
            + ('カートに入れる' if lang == 'ja' else tr(lang, 'Add to cart')) + '</button>')

CART_T = {
  'ja': {'add': 'カートに入れる', 'in': 'カートに入っています（カートを見る）', 'added': 'カートに入れました', 'max': 'カートには10点まで入れられます',
         'empty': 'カートは空です。', 'remove': '外す', 'total': '合計（送料込み）', 'gone': '次の商品は、先に売れたためカートから外しました：', 'gone2': 'この商品は今お求めいただけません（カートから外しました）：',
         # S-1129-02：失敗の案内はメール（1点ずつ買い直しても同じ受付を通るので、「1点ずつ」の案内はやめた）。アドレスは SHOP から読む
         'fail': 'うまくいきませんでした。もう一度お試しいただくか、お手数ですが ' + SHOP['email'] + ' までご連絡ください。',   # S-1129-03 P3：通信の一時的な失敗のこともあるので、メールだけを案内せず、まず「もう一度」
         'busy': '少し時間をおいて、もう一度お試しください。', 'prep': '準備中…', 'waitmsg': 'お支払い画面を準備しています。少し時間がかかります（10〜20秒ほど）。まだお支払いは完了していません。',   # S-1129-05：実測（約15秒）に合わせた
         'preview': '（確認用のページです）本番では、ここで Square の決済画面に移ります。',
         'pick': 'サイズ（号）を選んでください', 'pick2': 'サイズ（号）が選ばれていない品をカートから外しました。商品ページでサイズを選んで、もう一度カートに入れてください。', 'sz': '{n}号',
         'sold1': 'この商品は先に売れてしまいました。申し訳ありません。', 'fail1': 'うまくいきませんでした。もう一度お試しいただくか、お手数ですが ' + SHOP['email'] + ' までご連絡ください。'},
  'en': {'add': 'Add to cart', 'in': 'In your cart (view cart)', 'added': 'Added to your cart', 'max': 'You can put up to 10 items in the cart',
         'empty': 'Your cart is empty.', 'remove': 'Remove', 'total': 'Total (shipping within Japan included)', 'gone': 'These items sold before checkout and were removed:', 'gone2': 'These items are not available right now and were removed from your cart:',
         'fail': 'Something went wrong. Please try again, or email us at ' + SHOP['email'] + '.',
         'busy': 'Please wait a moment and try again.', 'prep': 'Preparing…', 'waitmsg': 'Preparing the payment screen. This may take a little while (about 10–20 seconds). You have not been charged yet.',
         'preview': '(Preview page) On the live site this button opens the Square checkout.',
         'pick': 'Please choose a ring size', 'pick2': 'An item without a chosen size was removed from your cart. Please choose a size on the product page and add it again.', 'sz': 'Size {n}',
         'sold1': 'Sorry, this piece has just sold.', 'fail1': 'Something went wrong. Please try again, or email us at ' + SHOP['email'] + '.'},
}

# 2026-12-13 英語ページ（/en/）：押す前に読める1行。決済画面（Square）は日本語で出るので、英語のお客さまに先に伝える（購入ボタンの上・カートの Checkout の上）
PAY_NOTE_EN = 'The payment page is shown in Japanese. You can enter your card, name and address in English. Apple Pay / Google Pay also work.'

def pay_note(lang):
    return f'<p class="ship paynote" style="margin:0 0 12px">{esc(PAY_NOTE_EN)}</p>' if lang == 'en' else ''

CART_JS_BODY = r'''var pv=/^[a-z0-9-]+\.kobanzame-site\.pages\.dev$/.test(location.hostname);if(!EP&&!pv)return;
function get(){try{var a=JSON.parse(localStorage.getItem(K)||"[]");return Array.isArray(a)?a:[]}catch(e){return[]}}
function put(a){try{localStorage.setItem(K,JSON.stringify(a))}catch(e){}cnt()}
function has(s){return get().some(function(x){return x.sku===s})}
/* 2026-12-13 指輪サイズ：号数を選ぶ欄（.ringsize）がある品だけ。欄が無い品は null、未選択は ""、選んだら "14" のような文字 */
function rsz(s){var e=document.querySelector('.ringsize[data-sku="'+s+'"]');return e?e.value:null}
function rpick(s){var e=document.querySelector('.ringsize[data-sku="'+s+'"]');if(e){try{e.scrollIntoView({block:"center",behavior:"smooth"});e.focus({preventScroll:true})}catch(_e){}}toast(T.pick)}
function yen(n){return L==="ja"?Number(n).toLocaleString("ja-JP")+"円":"¥"+Number(n).toLocaleString("en-US")}
function toast(m){if(window.kzToast)kzToast(m)}
var pg=document.getElementById("cartpage");
function cnt(){var n=get().length;document.querySelectorAll(".cartlink").forEach(function(a){a.hidden=!n&&!pg;var c=a.querySelector(".cartn");if(c)c.textContent=n?String(n):""})}
document.querySelectorAll(".cartadd").forEach(function(b){var s=b.getAttribute("data-sku");b.hidden=false;
function st(){var on=has(s);b.classList.toggle("in",on);b.textContent=on?T["in"]:T.add}st();
b.addEventListener("click",function(){if(has(s)){location.href=CU;return}var a=get();if(a.length>=MAX){toast(T.max);return}var rz=rsz(s);if(rz===""){rpick(s);return}
var it={sku:s,name:b.getAttribute("data-name"),price:Number(b.getAttribute("data-price"))||0,url:b.getAttribute("data-url"),img:b.getAttribute("data-img")};if(rz)it.size=Number(rz);a.push(it);put(a);st();toast(T.added)})});
cnt();
/* 2026-11-13 購入ボタンが重い：購入ボタンのあるページ・カートを開いたら、先にGASを起こして商品の一覧を読ませておく（何も売らない・1回のセッションで90秒に1回まで）。S-1129-05：5分→90秒。受付の商品一覧の覚えは120秒（63c の QC.PRODUCTS_CACHE_SEC）なので、それより短い間隔で温めて、覚えが切れたまま押される時間をなくす */
/* S-1130-05・S-1130-06：ページを開いている間（見えている間）は90秒ごとにくり返す。見えなくなったら止め、戻ったらすぐ1回。同じタブで重ねないため、sessionStorage の90秒の間隔はそのまま使う。
   warm は必ず引数なしで呼ぶ（mousedown・touchstart にそのまま渡すとイベントが入って比べが NaN になり、押す直前の温めが動かなかった）。
   次の予約は固定の90秒の時計ではなく「前回の温めの時刻＋90秒」に合わせる（直前に温めたタブで、時計とのずれから約180秒空くのを防ぐ）。前の GET の返事を待っている間は重ねて送らない（30秒で打ち切る） */
var WK="kzwarm",WI=90000,WT=0,WL=0,WF=false,WSF={},WSL={};
function wlast(){var s=0;try{s=Number(sessionStorage.getItem(WK)||0)}catch(e){}return Math.max(s||0,WL)}
function wsched(){if(WT){clearTimeout(WT);WT=0}if(document.visibilityState!=="visible")return;WT=setTimeout(function(){WT=0;warm()},Math.max(1000,wlast()+WI-Date.now()))}
function warm(){if(!(EP&&V))return;try{if(!WF&&Date.now()-wlast()>=WI){WL=Date.now();try{sessionStorage.setItem(WK,String(WL))}catch(e){}WF=true;var c=typeof AbortController!=="undefined"?new AbortController():null,t=c?setTimeout(function(){c.abort()},30000):0,d=function(){clearTimeout(t);WF=false};fetch(EP+"?r=warm",c?{signal:c.signal}:undefined).then(d,d)}}catch(e){WF=false}wsched()}
/* S-1130-07 item1：購入ボタンの品番を先に温める（?r=warm&sku=）＝商品一覧＋その品のSquare種別ID＋セール中は原価表を、押す前に読ませる。品番ごとに90秒に1回・返事待ちは重ねない（何も売らない・書かない）。くり返しの定期温めは上の warm()（引数なし）のまま */
function warms(sku){if(!(EP&&V&&sku))return;try{var k=WK+":"+sku,ss=0;try{ss=Number(sessionStorage.getItem(k)||0)}catch(e){}if(WSF[sku]||Date.now()-Math.max(ss||0,WSL[sku]||0)<WI)return;WSL[sku]=Date.now();try{sessionStorage.setItem(k,String(WSL[sku]))}catch(e){}WSF[sku]=true;var c=typeof AbortController!=="undefined"?new AbortController():null,ab=c?setTimeout(function(){c.abort()},30000):0,d=function(){clearTimeout(ab);WSF[sku]=false},df=function(e){d();try{if(typeof console!=="undefined"&&console.warn)console.warn("[warm] 品番の温めに失敗 sku="+sku+"・理由="+(e&&e.name==="AbortError"?"timeout(30s)":"net")+"（購入は止まりません）")}catch(_e){}};fetch(EP+"?r=warm&sku="+encodeURIComponent(sku),c?{signal:c.signal}:undefined).then(d,df)}catch(e){WSF[sku]=false}}
function wvis(){if(document.visibilityState==="visible")warm();else wsched()}
if(pg||document.querySelector("a.buyc[data-sku]")){wvis();document.addEventListener("visibilitychange",wvis);var _fb=document.querySelector("a.buyc[data-sku]");if(_fb)warms(_fb.getAttribute("data-sku"))}
/* S-1129-02：購入ボタンは1ページに3か所（上・固定バー・下）ある。どれか1つを押したら、全部を「準備中」にして2回目を受け付けない（別のボタンで2回押されて受付が2回走るのを防ぐ） */
var BUSY=false;
/* S-1129-03 P1：計測の印（計測が無い・止めている端末では何もしない）。コードは英小文字だけ・16字まで（受け口の形に合わせる） */
function mark(b){try{if(window.kzMark)kzMark(b)}catch(e){}}
function ecode(j){var c=j&&j.code?String(j.code).toLowerCase().replace(/[^a-z]/g,"").slice(0,16):"";return c||"error"}
function fcode(e){return e&&e.name==="AbortError"?"timeout":"net"}
function ms(t0){return Math.min(999999,Math.max(0,Date.now()-t0))}
/* S-1129-04 P（Codex の案）：1回の「押した」ごとに、でたらめな短い番号（英小文字・数字の8字。お客様とは結びつかない・保存しない）を作り、計測の印（push／go／err）と受付への依頼（n）の両方に入れる＝「押した → 返事が来た → 移動を始めた → 払った」を1本の線でつなぐ */
function rid(){var a="abcdefghijklmnopqrstuvwxyz0123456789",o="",i,v;try{v=new Uint8Array(8);crypto.getRandomValues(v);for(i=0;i<8;i++)o+=a.charAt(v[i]%36)}catch(e){o="";for(i=0;i<8;i++)o+=a.charAt(Math.floor(Math.random()*36))}return o}
/* 2026-12-04 来た道：最初のページで LAND_JS が入れた流入元・最初のページ・UTM（sessionStorage）を、受付への依頼に一緒に入れる。読めなければ null（受付は「来た道：不明」にするだけで、購入は止めない） */
function land(){try{var o=JSON.parse(sessionStorage.getItem("kzland1")||"null");return o&&typeof o==="object"?o:null}catch(e){try{console.warn("[land] 来た道を読めず（購入は続けます・来た道は不明）理由="+(e&&e.name||"error"))}catch(_e){}return null}}
/* S-1129-04 J：受付の返事を待つのは20秒まで。過ぎたら中断して、失敗の文を出し、ボタンを戻す（「数秒かかります」のまま待ち続けない）。AbortController が無い古いブラウザでは、今までどおり待つ */
var TMO=20000;
function post(body){var c=typeof AbortController!=="undefined"?new AbortController():null,t=c?setTimeout(function(){c.abort()},TMO):0;
return fetch(EP,{method:"POST",body:JSON.stringify(body),signal:c?c.signal:undefined}).then(function(r){return r.json()}).then(function(j){clearTimeout(t);return j},function(e){clearTimeout(t);throw e})}
/* S-1130-05：長い案内（お支払い画面を準備しています／少し時間がかかります／まだお支払いは完了していません）は、この黒い案内の1か所だけに出す。画面に固定して、固定バーがあればそのすぐ上に出す（どのボタンから押しても、画面の中に見える）。ボタンの中は「準備中…」と回る印だけ */
var WN=null;
function near(x){if(!WN){WN=document.createElement("div");WN.setAttribute("role","status");WN.style.cssText="position:fixed;left:16px;right:16px;z-index:60;background:#000000;color:#fff;padding:10px 14px;border-radius:8px;font-size:13px;line-height:1.6;text-align:center;box-shadow:0 2px 10px rgba(0,0,0,.3)";WN.addEventListener("click",function(){WN.hidden=true});document.body.appendChild(WN)}
var bar=document.querySelector(".bar"),h=bar&&bar.offsetHeight?bar.offsetHeight:0;WN.style.bottom=(h+8)+"px";WN.textContent=x||"";WN.hidden=!x}
function lock(on){BUSY=on;document.querySelectorAll("a.buyc[data-sku]").forEach(function(x){if(on){x.setAttribute("aria-busy","true");if(x.getAttribute("data-t0")===null)x.setAttribute("data-t0",x.textContent);x.textContent=T.prep}else{x.removeAttribute("aria-busy");if(x.getAttribute("data-t0")!==null){x.textContent=x.getAttribute("data-t0");x.removeAttribute("data-t0")}}})}
/* 決済画面から「戻る」で帰ってきたとき（ブラウザが前の状態を覚えていて、ボタンが「準備中」のまま固まる）は、読み込み直して元に戻す */
window.addEventListener("pageshow",function(ev){if(ev.persisted&&(BUSY||(typeof go!=="undefined"&&go&&go.disabled)))location.reload()});
document.querySelectorAll("a.buyc[data-sku]").forEach(function(b){b.addEventListener("mousedown",function(){warms(b.getAttribute("data-sku"))});b.addEventListener("touchstart",function(){warms(b.getAttribute("data-sku"))},{passive:true});b.addEventListener("click",function(e){if(!EP||!V)return;e.preventDefault();if(BUSY)return;
var s=b.getAttribute("data-sku"),m=document.querySelector(".buymsg");function say1(x){near(x);if(x===T.waitmsg){if(m)m.hidden=true;return}if(m){m.textContent=x;m.hidden=!x;if(x&&m.scrollIntoView&&!b.closest(".bar"))m.scrollIntoView({block:"center",behavior:"smooth"})}else if(x)toast(x)}   /* 待ちの長い文は黒い案内の1か所だけ（ボタンの近くの文には出さない）。失敗の文は黒い案内にも、上のボタンの近くの文にも出す（上のボタンから押した時は文の所へ動かす） */
var rz=rsz(s);if(rz===""){rpick(s);return}
lock(true);say1(T.waitmsg);var t0=Date.now(),id=rid();mark("push:"+id);
var bd={skus:[s],lang:L,n:id,land:land()};if(rz){bd.sizes={};bd.sizes[s]=Number(rz)}
post(bd).then(function(j){mark("jr:"+ms(t0)+":"+id);
if(j&&j.ok&&j.url){mark("go:"+ms(t0)+":"+id);location.href=j.url;return}lock(false);mark("err:"+ecode(j)+":"+id);
/* S-1129-04 K：売れた時（reason が sold・または reason が無い古い受付）だけ「売れました」。商品が無い・非公開・値段が無効など（reason=other）は失敗の文 */
if(j&&j.code==="unavailable"&&j.reason!=="other"){say1(T.sold1)}else if(j&&j.code==="busy"){say1(T.busy)}else if(j&&j.code==="size"){rpick(s);say1(T.pick)}else{say1(T.fail1)}}).catch(function(e){lock(false);mark("err:"+fcode(e)+":"+id);say1(T.fail1)})})});
if(!pg)return;
var ul=document.getElementById("cartlist"),tot=document.getElementById("carttotal"),go=document.getElementById("cartgo"),box=document.getElementById("cartbox"),em=document.getElementById("cartempty"),msg=document.getElementById("cartmsg");
function say(m){msg.textContent=m;msg.hidden=!m}
function esc(x){return String(x==null?"":x).replace(/[&<>"]/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]})}
function draw(){var a=get();em.hidden=!!a.length;box.hidden=!a.length;var sum=0;
ul.innerHTML=a.map(function(x,i){sum+=x.price;return '<li><a href="'+esc(x.url)+'"><img src="'+esc(x.img)+'" alt=""></a><div class="nm"><a href="'+esc(x.url)+'">'+esc(x.name)+'</a><small>ITEM NO. '+esc(x.sku)+(x.size?' ／ '+esc(T.sz.replace("{n}",x.size)):'')+'</small><b>'+yen(x.price)+'</b></div><button type="button" data-i="'+i+'">'+T.remove+'</button></li>'}).join("");
tot.textContent=yen(sum);ul.querySelectorAll("button[data-i]").forEach(function(b){b.addEventListener("click",function(){var a=get();a.splice(Number(b.getAttribute("data-i")),1);put(a);draw()})})}
/* S-1129-06：取り除いた理由で文を分ける。soldMap（品番→売れた）があれば、売れた品だけ「売れたため」、それ以外（商品データに無い・非公開・値段が無効など）は「今お求めいただけません」。soldMap が無い時（受付が売り切れと返した時）は、全部「売れたため」 */
function drop(skus,soldMap){if(!skus||!skus.length)return;var gone=get().filter(function(x){return skus.indexOf(x.sku)>=0});put(get().filter(function(x){return skus.indexOf(x.sku)<0}));draw();
var nm=function(x){return x.name+"（"+x.sku+"）"},so=gone.filter(function(x){return !soldMap||soldMap[x.sku]}),ot=gone.filter(function(x){return soldMap&&!soldMap[x.sku]}),t=[];
if(so.length)t.push(T.gone+" "+so.map(nm).join("、"));if(ot.length)t.push(T.gone2+" "+ot.map(nm).join("、"));if(t.length)say(t.join(" "))}
draw();
fetch("/data/products.json",{cache:"no-store"}).then(function(r){return r.json()}).then(function(ps){var ok={},sold={};ps.forEach(function(p){if(p&&p.sku&&p.status==="sold")sold[p.sku]=1;if(p&&p.sku&&p.status!=="sold"&&(V?(p.prices&&Number(p.prices.site)>0):(p.links&&p.links.square)))ok[p.sku]=1});
drop(get().map(function(x){return x.sku}).filter(function(s){return !ok[s]}),sold)}).catch(function(){});
go.addEventListener("click",function(){var a=get();if(!a.length)return;if(!EP){say(T.preview);return}
go.disabled=true;var g0=go.textContent;go.textContent=T.prep;say(T.waitmsg);var t0=Date.now(),id=rid();mark("push:"+id);
var bd={skus:a.map(function(x){return x.sku}),lang:L,n:id,land:land()},sz={},hs=false;a.forEach(function(x){if(x.size){sz[x.sku]=x.size;hs=true}});if(hs)bd.sizes=sz;
post(bd).then(function(j){mark("jr:"+ms(t0)+":"+id);
if(j&&j.ok&&j.url){mark("go:"+ms(t0)+":"+id);location.href=j.url;return}go.disabled=false;go.textContent=g0;mark("err:"+ecode(j)+":"+id);
if(j&&j.code==="unavailable"&&j.reason!=="other"){drop(j.skus)}else if(j&&j.code==="busy"){say(T.busy)}else if(j&&j.code==="size"){var bs=j.skus||[];put(get().filter(function(x){return bs.indexOf(x.sku)<0}));draw();say(T.pick2)}else{say(T.fail)}}).catch(function(e){go.disabled=false;go.textContent=g0;mark("err:"+fcode(e)+":"+id);say(T.fail)})})
})();</script>'''

def cart_js(lang):
    return ('<script>(function(){var EP=' + json.dumps(CART_ENDPOINT) + ',V=' + ('true' if buy_via_cart() else 'false') + ',L=' + json.dumps(lang) + ',T='
            + json.dumps(CART_T[lang], ensure_ascii=False) + ',K="kzcart1",MAX=10,CU="' + pre(lang) + '/cart/";' + CART_JS_BODY)

CART_PAGE = {
  'ja': {'title': 'カート｜古着屋 小判鮫', 'h1': 'カート', 'back': '商品を見る',
         'notes': ['まとめて1回のお支払いで、1つの荷物でお送りします', '送料込み・追加料金なし（何点でも）', '会員登録不要・決済はSquare（カード情報は当店に残りません）',
                   '一点ものなので、カートに入れても取り置きにはなりません。売り切れが分かった時はお知らせします'],   # S-1129-05：在庫を読めない時も受付を続ける今の作りでは「お支払いの前に必ず」とは約束できないので、弱めた（二重販売の穴をふさぐ P0 が入るまで）
         'ship': '決済確認後3日以内に発送（月曜定休を除く）',   # 2026-11-23 外のレビュー②：「まとめて購入する」の直前にも発送の時期（11/24〜12/3 は .shipwhen が「12/3から順に発送」に差し替わる）
         'go': 'まとめて購入する（クレジットカード）'},
  'en': {'title': 'Cart | Kobanzame Vintage, Kawagoe', 'h1': 'Cart', 'back': 'See the pieces',
         'notes': ['One payment, one parcel', 'Shipping within Japan included, however many items', 'No account needed · secure checkout by Square',
                   'Every piece is one of a kind. The cart does not hold items; if a piece turns out to be sold, we will let you know',
                   'If the payment screen does not open from an overseas connection, please email us at ' + SHOP['email']],   # S-1129-02：Square 側が海外の回線を止めることがある
         'ship': 'Dispatched within 3 days of payment (closed Mondays)',
         'go': 'Check out (credit card)'},
}

USD_NOTE = '<p class="usdnote" hidden>Approximate US$ at today’s exchange rate. You pay in Japanese yen; your card company sets the final amount.</p>'

def money(n, lang):
    return f'{n:,}円' if lang == 'ja' else f'¥{n:,}'   # 英語と足した言語は「¥12,000」（円のまま。ドルなどの目安は英語のページだけ＝usd_span）

def release(p):
    r = p.get('release')
    if r in ('live', 'draft'):
        return r if p.get('published', True) else 'hidden'
    return 'live' if p.get('published') else 'hidden'

def is_sold(p):
    return p.get('status') == 'sold'

# 2026-11-12 龍さん②-2A：英語ページでは、日本語の「ブランド無し」表記だけ英語に置き換える（実在ブランド名はそのまま）
BRAND_EN = {'表記なし': 'Not indicated', 'ノーブランド': 'No brand'}
def brand_disp(p, lang):
    b = (p.get('brand') or '').strip()
    if lang == 'ja':
        return b
    return tr(lang, BRAND_EN[b]) if b in BRAND_EN else b   # 実在のブランド名は訳さない

def cat_of(p):
    # 2026-10-08 products.json に genre（写真から判定したジャンル）があればそれを優先。無ければカテゴリの文字で判定
    if p.get('genre') in ('outer', 'tops', 'bottoms', 'dress', 'shoes', 'acc', 'other'):
        return p['genre']
    c = p.get('category', '')
    if 'ワンピース' in c or 'ドレス' in c: return 'dress'
    if 'アクセサリー' in c: return 'acc'
    if 'アウター' in c or 'ジャケット' in c or 'コート' in c: return 'outer'
    if 'トップス' in c or 'シャツ' in c or 'ニット' in c or 'スウェット' in c: return 'tops'
    if 'パンツ' in c or 'ボトムス' in c or 'スカート' in c: return 'bottoms'
    if '靴' in c or 'シューズ' in c or 'ブーツ' in c: return 'shoes'
    return 'other'

def body_width(p):
    for k, v in p.get('spec', []):
        if k == 'サイズ':
            m = re.search(r'身幅\s*([\d.]+)', v)
            if m:
                return float(m.group(1))
    return None

def cond_rank(p, lang):
    t = T[lang]
    for k, v in p.get('spec', []):
        if k == '状態':
            if re.match(r'^[ABC]：', v): return t['rank'].format(r=v[0])
            if '新品' in v or 'デッドストック' in v: return t['rank_new']
            return t['rank_vin']
    return ''

def abs_url(u):
    """サイト内の画像（/assets/...）を https:// から始まる完全なURLにする（Google・SNSは完全なURLでないと読めない）"""
    return BASE + u if isinstance(u, str) and u.startswith('/') else u

def real_images(p):
    """AIで作ったマネキン画像を除いた、本物の写真だけ（Googleの商品フィード・構造化データ用。AI画像・文字入り画像は不承認の恐れ）"""
    mq = (p.get('photo_v2') or {}).get('mannequin_url')
    aw = (p.get('ai_wear') or {}).get('url')   # 2026-11-28 AIの着用画像も除く
    return [u for u in p['images'] if u not in (mq, aw)] or p['images']

# ===== 一覧カード用の軽いサムネイル（2026-11-15 龍さん「サイト=A」重い件の直し）=====
# 一覧（トップ・ジャンル一覧）のカードは、商品ページ用の大きい写真（1枚400KB〜1MB）をそのまま読んでいて重い。
# 組み立ての時に、ローカルの大きい写真から長辺 THUMB_LONG_EDGE px の WebP を作り、カードではそれを使う。
# ・色や形は変えない（縮小のみ。切り抜き・色補正・向き変更はしない）。
# ・商品ページの大きい写真はそのまま（ここは一覧カード用だけ）。
# ・メルカリ等のリモート画像は今までどおり /medium/ を使う（外部・リポジトリは増えない）。
# ・Pillow が無い／読めない等で失敗したら、元の大きい写真に戻す（サイトづくりは止めない）。
THUMB_LONG_EDGE = 600      # 長辺の目安（px）
THUMB_QUALITY = 80         # WebP の画質（0-100）
_thumb_cache = {}          # 元URL -> (出すURL, 幅, 高さ)
_thumb_stats = {'made': 0, 'reused': 0, 'bytes_out': 0, 'bytes_src': 0, 'failed': 0, 'remote': 0}

def _is_local_asset(u):
    return isinstance(u, str) and (u.startswith('/assets/') or u.startswith('assets/'))

def card_image(u):
    """一覧カード用の画像。ローカルの大きい写真は長辺 THUMB_LONG_EDGE px の WebP に差し替え、
    (出すURL, 幅, 高さ) を返す。リモート画像や失敗時は (元のURL, None, None)。"""
    if not isinstance(u, str) or not u:
        return (u, None, None)
    if u in _thumb_cache:
        return _thumb_cache[u]
    if not _is_local_asset(u):
        _thumb_stats['remote'] += 1
        res = (u, None, None); _thumb_cache[u] = res; return res
    rel = u.lstrip('/')                       # assets/products/<sku>/NN.jpg
    src_fp = os.path.join(ROOT, rel)
    if not os.path.exists(src_fp):
        res = (u, None, None); _thumb_cache[u] = res; return res
    d, fn = os.path.split(rel)
    stem = os.path.splitext(fn)[0]
    out_rel = f'{d}/thumb/{stem}.webp'        # 元の隣の thumb/ に .webp
    out_fp = os.path.join(ROOT, out_rel)
    out_url = '/' + out_rel
    try:
        from PIL import Image
        with Image.open(src_fp) as im:
            w, h = im.size
            scale = THUMB_LONG_EDGE / max(w, h)
            if scale < 1:
                tw, th = max(1, round(w * scale)), max(1, round(h * scale))
            else:
                tw, th = w, h                 # 元が既に小さければ拡大しない
            # 既にサムネがあれば作り直さない（同じ写真はいつも同じ結果。毎回のビルドで無駄に作り直して
            #  再コミットするのを防ぐ）。写真を同じ名前で差し替えたときは thumb/ の該当 .webp を消せば作り直す。
            need = not os.path.exists(out_fp)
            if need:
                os.makedirs(os.path.dirname(out_fp), exist_ok=True)
                rgb = im.convert('RGB')
                thumb = rgb if (tw, th) == (w, h) else rgb.resize((tw, th), Image.LANCZOS)
                thumb.save(out_fp, 'WEBP', quality=THUMB_QUALITY, method=6)
                _thumb_stats['made'] += 1
            else:
                _thumb_stats['reused'] += 1
        _thumb_stats['bytes_out'] += os.path.getsize(out_fp)
        _thumb_stats['bytes_src'] += os.path.getsize(src_fp)
        res = (out_url, tw, th)
    except Exception as e:
        _thumb_stats['failed'] += 1
        print(f'  [thumb] 失敗（元の写真を使う）: {u} … {e}')
        res = (u, None, None)
    _thumb_cache[u] = res
    return res

def thumb_src(p):
    """一覧カードに使う「元の」画像URL（サムネ化前）。"""
    return p.get('thumb') or p['images'][0].replace('/large/', '/medium/')

def thumb_of(p):
    """一覧カードの画像URL（ローカルは軽いWebP、リモートはメルカリ /medium）。"""
    return card_image(thumb_src(p))[0]

def loc(p, key, lang):
    """英語ページでは products_en.json の値を使う（無ければ日本語のまま）。
    足した言語のページでは data/products_<言語>.json の値、無ければ英語、それも無ければ日本語"""
    if lang in XP and p['sku'] in XP[lang] and key in XP[lang][p['sku']]:
        return XP[lang][p['sku']][key]
    if lang != 'ja' and p['sku'] in EN and key in EN[p['sku']]:
        return EN[p['sku']][key]
    return p[key]

def has_en(p):
    return p['sku'] in EN

NO_BRAND = ('表記なし', 'ノーブランド', 'TEST')

def spec_of(p):
    """仕様表（[[項目, 値], ...]）を辞書にする"""
    return {k: v for k, v in p.get('spec', [])}

def color_of(p):
    """色：かっこ書きを外し、「×」区切りを「/」にする（Googleは100文字まで）"""
    c = re.sub(r'[（(].*?[）)]', '', spec_of(p).get('色', '')).strip()
    return re.sub(r'\s*[×✕]\s*', '/', c)[:100]

def size_of(p):
    """サイズ：表記サイズ（L・US 8.5 D など）を優先。表記が無ければ最初の実寸（身幅55.5cm など）"""
    if _ring_select(p.get('sku', '')):
        return ''   # 2026-12-13 号数を選べる指輪（範囲「10〜23号」）は、Google のフィード・一覧に1つのサイズとして出さない
    s = spec_of(p).get('サイズ', '').strip()
    if not s:
        return ''
    head_ = re.split(r'[（(／/]', s)[0].strip()
    head_ = re.sub(r'^(表記|タグ表記|タグ|実寸)\s*', '', head_).strip()
    head_ = head_.split('・')[0].strip()
    return head_[:100]

PRICE_BANDS = [(0, 10000), (10000, 20000), (20000, 10**9)]   # 2026-10-29 値段の絞り込み（税込・下限以上〜上限未満）

def decades_of(p):
    """年代を {'1990s', ...} の形で返す。仕様表の「年代・生産」「年代」だけを読む（商品名の「40s」サイズ等を年代と取り違えないため）。
    「1980〜90年代」のような幅は両方の年代を入れる。Y2K は 2000s。分からなければ空"""
    sp = spec_of(p)
    txt = unicodedata.normalize('NFKC', ' '.join([sp.get('年代・生産', ''), sp.get('年代', '')]))
    out = set()
    if re.search(r'y2k', txt, re.I):
        out.add('2000s')
    for m in re.finditer(r'(?<!\d)(19|20)?(\d)0\s*(?:s|\'s|年代)', txt):
        c = m.group(1) or ('20' if m.group(2) in '012' else '19')
        out.add(f'{c}{m.group(2)}0s')
    m = re.search(r'(?<!\d)(19|20)?(\d)0\s*[〜~\-–]\s*(?:19|20)?(\d)0\s*(?:s|\'s|年代)', txt)   # 「1980〜90年代」の前の方
    if m:
        c = m.group(1) or ('20' if m.group(2) in '012' else '19')
        out.add(f'{c}{m.group(2)}0s')
    return out

def norm_q(x):
    """検索用にそろえる：全角→半角（NFKC）・小文字・アポストロフィを消す（Levi's／LEVI’S／levis を同じにする）"""
    return re.sub(r"['’`]", '', unicodedata.normalize('NFKC', x).lower())

def search_text(p):
    """一覧の文字検索に使う文字（ブランド・商品名・英語名・年代・色・素材・ジャンル）。同じ言葉は1回だけ（ページを重くしない）"""
    sp = spec_of(p)
    parts = [p.get('brand'), p.get('product_name'), p.get('title'), sp.get('年代・生産'), sp.get('年代'),
             sp.get('色'), sp.get('素材'), sp.get('タグの表記'), sp.get('店頭での名前'), p.get('category'),
             ' '.join(sorted(decades_of(p))), T['ja']['cats'].get(cat_of(p), ''), CAT_EN.get(cat_of(p), '')]
    if has_en(p):
        parts += [EN[p['sku']].get('product_name'), EN[p['sku']].get('title')]
    words = norm_q(' '.join(str(x) for x in parts if x is not None)).split()
    return ' '.join(dict.fromkeys(words))[:600]

def reco_score(a, b):
    """2026-10-29 「こういうのもおすすめです」の点数（数字のルールだけ。AIは使わない）
    同じジャンル+4／身幅の差3cm以内+2・6cm以内+1／値段が0.7〜1.4倍+2・0.5〜2倍+1／年代が重なる+2／同じブランド（大文字小文字は区別しない）+2"""
    s = 4 if cat_of(a) == cat_of(b) else 0
    wa, wb = body_width(a), body_width(b)
    if wa is not None and wb is not None:
        d = abs(wa - wb)
        s += 2 if d <= 3 else (1 if d <= 6 else 0)
    pa, pb = site_price(a), site_price(b)
    if pa > 0 and pb > 0:
        r = pb / pa
        s += 2 if 0.7 <= r <= 1.4 else (1 if 0.5 <= r <= 2 else 0)
    if decades_of(a) & decades_of(b):
        s += 2
    ba = (a.get('brand') or '').strip()
    if ba and ba not in NO_BRAND and ba.casefold() == (b.get('brand') or '').strip().casefold():
        s += 2
    return s

def reco_of(p, pool, n=3):
    """点数の高い順。同点なら新しく公開した順"""
    cands = [x for x in pool if x['sku'] != p['sku']]
    cands.sort(key=lambda x: x.get('published_date', ''), reverse=True)
    cands.sort(key=lambda x: reco_score(p, x), reverse=True)   # 安定ソートなので同点は新しい順のまま
    return cands[:n]

def gender_of(p):
    c = p.get('category', '')
    return 'male' if c.startswith('メンズ') else 'female' if c.startswith('レディース') else 'unisex'

def brand_of(p):
    b = (p.get('brand') or '').strip()
    return '' if (not b or any(b.startswith(x) for x in NO_BRAND)) else b

CRUMB_NAMES = {'blog': ('ブログ', 'Blog'), 'journal': ('ジャーナル', 'Journal'), 'news': ('お知らせ', 'News'),
               'workshop': ('ワークショップ', 'Workshops'), 'tokushoho': ('特定商取引法に基づく表記', ''), 'privacy': ('プライバシーポリシー', ''),
               'guide': ('川越で古着屋を探している方へ', 'Kawagoe vintage guide'), 'legal': ('', 'Legal notice & privacy')}
def add_crumb_ld(ld, lang, title, path):
    """2026-10-23 SEO：パンくず（BreadcrumbList）が無いページに、URL から作って足す"""
    if path in ('/', '/en/') or path in tuple(I18N.prefix(_L) + '/' for _L in I18N.EXTRA_LANGS) or path.endswith('404.html'):
        return ld
    g = ld.get('@graph') if isinstance(ld, dict) else None
    if g is None or any(n.get('@type') == 'BreadcrumbList' for n in g):
        return ld
    P = pre(lang)
    segs = [x for x in path[len(P):].strip('/').split('/') if x] if path.startswith(P + '/') else [x for x in path.strip('/').split('/') if x]
    items = [{'@type': 'ListItem', 'position': 1, 'name': 'HOME', 'item': BASE + P + '/'}]
    url = P if segs and segs[0] in ('journal', 'news', 'workshop', 'guide', 'legal') else ''
    for i, sg in enumerate(segs):
        url += '/' + sg
        nm = CRUMB_NAMES.get(sg, ('', ''))[0 if lang == 'ja' else 1] or CRUMB_NAMES.get(sg, ('', ''))[0]
        if I18N.is_extra(lang):
            nm = tr(lang, CRUMB_NAMES.get(sg, ('', ''))[1]) or nm   # 足した言語：英語の名前を訳す（英語の名前が無い物は今までどおり）
        if i == len(segs) - 1 and (i > 0 or not nm):
            nm = re.split(r'｜| \| ', title)[0]
        items.append({'@type': 'ListItem', 'position': len(items) + 1, 'name': nm or sg, 'item': BASE + url + '/'})
    g.append({'@type': 'BreadcrumbList', 'itemListElement': items})
    return ld

def jld(obj):
    return '<script type="application/ld+json">' + json.dumps(obj, ensure_ascii=False, separators=(',', ':')) + '</script>'

def org_node():
    return {
        '@type': 'ClothingStore', '@id': BASE + '/#store',
        'name': SHOP['name'], 'alternateName': ['小判鮫', 'KOBANZAME', 'こばんざめ', 'Remora', 'Remora Vintage Clothing Kawagoe'],   # Remora＝小判鮫の英名（2026-10-15 龍さん）。Bingマップ等にこの名前で載っているため
        'description': '埼玉県川越市、築約80年の古民家で営業する古着屋。国内外で買い付けたヴィンテージ古着と、小判鮫オリジナルのリメイクアクセサリー「GAW」を扱う。商品はすべて一点もの。',
        'url': BASE + '/', 'email': SHOP['email'],
        'image': BASE + '/assets/hero-shop.jpg', 'logo': BASE + '/assets/seal-256.png' if os.path.exists(os.path.join(ROOT, 'assets/seal-256.png')) else BASE + '/assets/seal-128.png',
        'priceRange': PRICE_RANGE,
        'address': {'@type': 'PostalAddress', 'postalCode': SHOP['postal'], 'addressRegion': '埼玉県',
                    'addressLocality': '川越市', 'streetAddress': '元町1-14-5', 'addressCountry': 'JP'},
        'openingHours': ('Tu-Su 13:00-20:00' if NEWHOURS else 'We-Su 12:00-20:00'), 'currenciesAccepted': 'JPY', 'paymentAccepted': 'クレジットカード',
        'hasMap': SHOP['gplace'],
        'geo': {'@type': 'GeoCoordinates', 'latitude': 35.9253165, 'longitude': 139.4832435},   # Googleマップの店舗ページの座標（2026-10-06）
        'openingHoursSpecification': [{'@type': 'OpeningHoursSpecification',
                                       'dayOfWeek': (['Tuesday'] if NEWHOURS else []) + ['Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'],
                                       'opens': ('13:00' if NEWHOURS else '12:00'), 'closes': '20:00'}],
        'parentOrganization': {'@type': 'Organization', 'name': SHOP['company']},
        'sameAs': [SHOP['instagram'], SHOP['mercari'], SHOP['gplace']],
    }

# ---------- 見た目 ----------
# 配色の原理：ベース70%＝墨（古民家の黒い壁）／メイン25%＝生成り（文字と紙の面）／アクセント5%＝古金（値段・ボタン・細線だけ）
# ＋濃淡の4色目＝煤竹（写真の台紙や面の区切り。墨より一段明るい黒）。明るさの差で奥行きを出し、色の数は増やさない。
CSS = r'''
:root{
  /* 2026-10-08 見た目を「白地×黒・写真主役」のセレクトショップ調へ（変数名は旧のまま・中身だけ入れ替え） */
  --sumi:#ffffff;      /* 地：白 */
  --susu:#f3f3f1;      /* 面の区切り：ごく薄いグレー */
  --kinari:#111111;    /* 文字：黒 */
  --kin:#111111;       /* アクセント：黒（ボタン・細線） */
  --usu:#686868;       /* 補助の文字（白地でコントラスト5.6） */
  --line:#e2e2e2;      /* 罫線 */
  --sold:#c0392b;      /* SOLD（売れた印だけに使う） */
  --mincho:"Noto Sans JP","Hiragino Sans","Yu Gothic",system-ui,sans-serif;   /* 2026-12-12 龍さん＋チャッピー：日本語は Noto Sans JP（癖が少なくスマホで読みやすい） */
  --roman:"Libre Caslon Text","Noto Sans JP",serif;
  --gothic:"Libre Franklin","Noto Sans JP","Hiragino Sans","Yu Gothic",system-ui,sans-serif;   /* 2026-12-12 英字の小見出し・ボタン・値段は Libre Franklin（古いアメリカの看板・印刷物の無骨さ。Jost は幾何学的で現代寄りだった） */
  --gutter:16px; color-scheme:light;
}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--sumi);color:var(--kinari);font-family:var(--gothic);font-size:15px;line-height:1.85;letter-spacing:.02em;-webkit-font-smoothing:antialiased}
img{display:block;max-width:100%}a{color:inherit}button{font:inherit;color:inherit;background:none;border:0;cursor:pointer}
:focus-visible{outline:2px solid var(--kin);outline-offset:3px}
.wrap{max-width:1240px;margin:0 auto;padding-inline:var(--gutter)}
.hair{height:1px;background:linear-gradient(90deg,transparent,var(--kin),transparent);opacity:.7}
.util{background:var(--susu);color:var(--usu);font-size:12px;letter-spacing:.08em;text-align:center;padding:8px var(--gutter);border-bottom:1px solid var(--line)}
.util b{color:var(--kin);font-weight:500}
header.site{position:sticky;top:0;z-index:20;background:rgba(255,255,255,.86);backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px);border-bottom:1px solid var(--line)}
header.site .wrap{display:flex;align-items:center;justify-content:space-between;gap:16px;min-height:64px}
.hl{display:flex;align-items:center;gap:14px}
.logo{display:flex;align-items:baseline;gap:12px;text-decoration:none}
.logo b{font-family:var(--mincho);font-weight:800;font-size:22px;letter-spacing:.14em}
.logo span{font-family:var(--roman);font-size:14px;letter-spacing:.32em;color:var(--kin)}
.hnav{display:flex;align-items:center;gap:22px}
.hnav a{font-size:13px;letter-spacing:.1em;text-decoration:none;color:var(--usu);white-space:nowrap}
.hnav a:hover{color:var(--kinari)}
.lang{display:flex;border:1px solid var(--line)}
.menubtn{display:inline-flex;align-items:center;gap:8px;background:none;border:1px solid var(--line);color:var(--kinari);font:inherit;font-size:12px;letter-spacing:.1em;padding:6px 10px;cursor:pointer}
.menubtn i{display:block;width:16px;height:2px;background:currentColor;position:relative}
.menubtn i::before,.menubtn i::after{content:"";position:absolute;left:0;width:16px;height:2px;background:currentColor}
.menubtn i::before{top:-5px}.menubtn i::after{top:5px}
.menubtn:hover{border-color:var(--kin)}
.drawer-bg{position:fixed;inset:0;background:rgba(0,0,0,.55);z-index:40}
.drawer{position:fixed;top:0;left:0;bottom:0;width:min(320px,86vw);background:var(--sumi);border-right:1px solid var(--line);z-index:41;padding:18px 20px 28px;overflow-y:auto;transform:translateX(-102%);transition:transform .2s ease}
.drawer.open{transform:none}
[hidden]{display:none!important}   /* 2026-10-09：.card{display:flex} などが hidden を上書きして、絞り込みで消したカードが見えたままだった不具合の修正 */
.drawer-bg[hidden]{display:none}
.drawer .dh{display:flex;justify-content:space-between;align-items:center;margin-bottom:18px}
.drawer .dh b{font-family:var(--mincho);font-size:18px;letter-spacing:.14em}
.drawer .x{background:none;border:1px solid var(--line);color:var(--kinari);font:inherit;font-size:12px;padding:5px 10px;cursor:pointer}
.drawer h3{font-size:11px;letter-spacing:.2em;color:var(--kin);font-weight:500;margin:20px 0 6px}
.drawer ul{list-style:none;margin:0;padding:0}
.drawer li a{display:flex;justify-content:space-between;align-items:baseline;padding:12px 2px;border-bottom:1px solid var(--line);color:var(--kinari);text-decoration:none;font-size:15px}
.drawer li a small{color:var(--usu);font-size:12px}
.drawer li a:hover{color:var(--kin)}
@media(prefers-reduced-motion:reduce){.drawer{transition:none}}
.lang a{font-size:12px;padding:4px 10px;color:var(--usu)}
.lang a[aria-current="true"]{background:var(--kinari);color:var(--sumi)}
@media(max-width:760px){.logo span{display:none}.hl{gap:10px}.hnav{gap:12px}.hnav a.n{display:none}}
.hero{position:relative;overflow:hidden;border-bottom:1px solid var(--line)}
.hero .wrap{display:grid;grid-template-columns:minmax(0,1fr)}
.hero-ph{position:relative}
.hero-img{width:100%;height:auto;aspect-ratio:1/1;object-fit:cover;object-position:50% 50%}
.hero-ph{position:relative}.hero-ph .hero-slide{position:absolute;inset:0;height:100%;opacity:0;transition:opacity 1.2s ease}.hero-ph .hero-slide.on{opacity:1}
.herobox{position:absolute;left:12px;bottom:12px;right:12px;display:flex;flex-direction:column;align-items:flex-start;gap:6px}
.days{display:inline-flex;flex-wrap:wrap;align-items:center;gap:8px;background:rgba(255,255,255,.9);border:1px solid var(--line);color:var(--kinari);font-size:12px;letter-spacing:.06em;padding:7px 12px}
.days b{color:var(--kin);font-weight:500}
.days .today{border:1px solid var(--kin);color:var(--kin);font-size:11px;padding:1px 6px}
.days .today.closed{border-color:var(--usu);color:var(--usu)}
.days .soon{flex-basis:100%;order:3;color:var(--kin)}
.maplink{display:inline-flex;align-items:center;gap:8px;background:rgba(255,255,255,.9);border:1px solid var(--kin);color:var(--kinari);font-size:12px;letter-spacing:.06em;padding:8px 12px;text-decoration:none}
.maplink svg{width:14px;height:14px;flex:none}
.hero-copy{padding:32px 0 40px}
.hero .hero-big{font-family:var(--roman);font-weight:500;font-style:italic;font-size:clamp(56px,11vw,120px);line-height:.92;letter-spacing:.01em}
.hero .hero-big em{font-style:italic;color:var(--kin)}
.hero .hero-guide{margin:14px 0 0;font-size:13px}.hero .hero-guide a{text-decoration:underline;text-underline-offset:3px}
.hero .hero-h1{font-size:15px;font-weight:700;letter-spacing:.08em;line-height:1.6;margin:14px 0 0}
.hero p{font-family:var(--mincho);font-size:16px;margin-top:18px;max-width:28em;color:var(--kinari)}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:10px;min-height:52px;padding:0 28px;letter-spacing:.12em;text-decoration:none;border:1px solid var(--kin);color:var(--kinari);font-size:14px;text-align:center}
.btn:hover{background:rgba(0,0,0,.05)}
.ws{display:grid;gap:20px;margin-top:24px}
.ws article{border:1px solid var(--line);background:var(--susu);padding:22px 20px}
.ws h2{font-family:var(--mincho);font-size:19px;margin:0 0 6px;color:var(--kinari)}
.ws .price{font-family:var(--mincho);font-size:22px;color:var(--kin)}
.ws .price small{font-size:12px;color:var(--usu);margin-left:8px;letter-spacing:.06em}
.ws .meta{color:var(--usu);font-size:13px;margin:4px 0 12px}
.ws ul{margin:10px 0 18px 1.2em;color:var(--usu);font-size:13px}
@media(min-width:860px){.ws{grid-template-columns:1fr 1fr}}
.btn.kin{background:var(--kin);color:var(--sumi);font-weight:700;width:100%}
.btn.kin:hover{background:#333}
.btn.ghost{width:100%}
.hero .btn{margin-top:26px}
@media(min-width:900px){.hero .wrap{grid-template-columns:minmax(0,1.2fr) minmax(0,1fr);align-items:center;gap:56px}.hero-img{aspect-ratio:4/5;max-height:680px}.hero-copy{padding:0}}
.catrow{display:flex;flex-wrap:wrap;gap:8px;margin-top:36px}
.catrow button{border:1px solid var(--line);padding:10px 16px;font-size:13px;letter-spacing:.08em;color:var(--usu)}
.catrow button small{font-family:var(--roman);font-size:13px;margin-left:8px;color:var(--kin);letter-spacing:.12em}
.catrow button[aria-pressed="true"]{border-color:var(--kin);color:var(--kinari);background:var(--susu)}
.sec-head{display:flex;align-items:baseline;justify-content:space-between;gap:12px;margin:44px 0 16px}
.sec-head h2,.store h2,.related h2{font-family:var(--roman);font-weight:500;font-size:44px;line-height:1;letter-spacing:.02em}
.sec-head h2 small,.related h2 small{display:block;font-family:var(--mincho);font-size:14px;margin-top:10px;color:var(--usu);letter-spacing:.08em}
.sec-head .count{font-size:13px;color:var(--usu);font-variant-numeric:tabular-nums}
.finder{display:flex;flex-wrap:wrap;align-items:center;gap:10px 16px;margin-bottom:24px;padding:14px 0;border-block:1px solid var(--line);font-size:13px}
.finder input[type=search],.finder select{height:40px;background:var(--susu);color:var(--kinari);border:1px solid var(--kin);border-radius:0;padding:0 8px;font:inherit;font-size:16px}
.finder .frow{flex-basis:100%;display:flex;align-items:center;gap:10px}
.finder .fgrp{display:inline-flex;align-items:center;gap:8px;margin-right:8px}
.finder input[type=search]{flex:1 1 auto;min-width:0}
.finder input[type=number]{width:5.5em;height:40px;background:var(--susu);color:var(--kinari);border:1px solid var(--kin);border-radius:0;padding:0 8px;font:inherit;font-size:16px}
.finder .hint{font-size:12px;color:var(--usu);flex-basis:100%}
.finder .chk{display:flex;align-items:center;gap:6px;color:var(--usu)}
.finder .chk input{accent-color:var(--kin)}
.finder button.clear{font-size:12px;text-decoration:underline;color:var(--usu)}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:28px 12px}
@media(min-width:900px){.grid{grid-template-columns:repeat(3,minmax(0,1fr));gap:44px 20px}}
.card{display:flex;flex-direction:column;gap:6px;min-width:0;text-decoration:none}
.card .ph{position:relative;background:var(--susu);aspect-ratio:4/5;overflow:hidden}
.pr,.price,.bar b,.sl-pr,#carttotal{font-variant-numeric:lining-nums tabular-nums}   /* 2026-12-12 値段の数字の幅をそろえる（チャッピー案） */
.card .ph img{width:100%;height:100%;object-fit:cover;transition:transform .6s ease,opacity .3s}
.card:hover .ph img{transform:scale(1.025)}
.tag{position:absolute;right:0;top:0;background:var(--sumi);color:var(--kin);font-size:11px;letter-spacing:.12em;padding:4px 10px;border-left:1px solid var(--kin);border-bottom:1px solid var(--kin)}
.card .brand{font-family:var(--roman);font-size:15px;letter-spacing:.14em;color:var(--kin);margin-top:4px}
.card .nm{font-size:13.5px;line-height:1.6;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.card .pr{font-family:var(--mincho);font-weight:700;font-size:17px;font-variant-numeric:tabular-nums}
.card .pr small{font-family:var(--gothic);font-weight:400;font-size:11px;color:var(--usu);margin-left:6px}
.card .fit{font-size:12px;border:1px solid var(--line);padding:1px 6px;align-self:flex-start;color:var(--kinari)}
.card.sold .ph img{opacity:.45}
.card.sold .ph:after{content:"SOLD";position:absolute;inset:0;display:grid;place-items:center;font-family:var(--roman);font-size:34px;letter-spacing:.3em;color:var(--sold)}
.empty{grid-column:1/-1;border:1px dashed var(--line);padding:28px 16px;text-align:center;color:var(--usu);font-size:14px}
.trust{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));border-block:1px solid var(--line);margin-top:64px}
@media(min-width:900px){.trust{grid-template-columns:repeat(4,minmax(0,1fr))}}
.trust div{padding:22px 16px;min-width:0;border-right:1px solid var(--line)}
.trust div:last-child{border-right:0}
.trust b{display:block;font-family:var(--mincho);font-size:15px;color:var(--kin)}
.trust span{font-size:12.5px;color:var(--usu)}
.trust a{color:var(--kinari)}
.store{display:grid;grid-template-columns:minmax(0,1fr);gap:24px;padding-block:56px}
@media(min-width:900px){.store{grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:64px}}
.store p{margin-top:14px;max-width:34em;font-family:var(--mincho)}
.store dl,.lawtable dl{display:grid;grid-template-columns:7.5em minmax(0,1fr);gap:12px 14px;border-top:1px solid var(--kin);padding-top:18px;font-size:14px}
.store dt,.lawtable dt{color:var(--usu)}
.store dd a{color:var(--kin)}
.faq{padding-block:8px 64px;max-width:860px}
details{border-bottom:1px solid var(--line)}
details summary{list-style:none;cursor:pointer;display:flex;justify-content:space-between;align-items:center;gap:12px;padding:16px 0;font-family:var(--mincho);font-weight:700;font-size:15px}
details summary::-webkit-details-marker{display:none}
details summary:after{content:"+";font-family:var(--roman);font-size:24px;line-height:1;color:var(--kin)}
details[open] summary:after{content:"−"}
.faq details p{padding-bottom:16px;font-size:14px;color:var(--usu)}
footer.site{background:var(--susu);border-top:1px solid var(--line);padding-block:40px;font-size:12px;line-height:2;color:var(--usu)}
footer.site .wrap{display:grid;gap:16px}
footer.site .big{font-family:var(--roman);font-style:italic;font-size:48px;line-height:1;color:var(--kinari)}
footer.site a{color:var(--kinari)}
.crumb{font-size:12px;color:var(--usu);padding-block:16px;display:flex;gap:8px;flex-wrap:wrap}
.pdp{display:grid;grid-template-columns:minmax(0,1fr);gap:24px;padding-bottom:40px}
@media(min-width:900px){.pdp{grid-template-columns:minmax(0,1.35fr) minmax(0,1fr);gap:56px}}
.gal{display:flex;gap:8px;overflow-x:auto;scroll-snap-type:x mandatory;margin-inline:calc(var(--gutter)*-1);padding-inline:var(--gutter);scrollbar-width:none}
.gal::-webkit-scrollbar{display:none}
.gal img{flex:0 0 86%;aspect-ratio:4/5;object-fit:cover;background:var(--susu);scroll-snap-align:center}
.gal.one img{flex-basis:100%}
.galcount{font-size:12px;color:var(--usu);margin-top:8px;font-variant-numeric:tabular-nums}
@media(min-width:900px){.gal{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));overflow:visible;margin:0;padding:0}.gal img{width:100%}.gal.one{grid-template-columns:minmax(0,1fr)}.galcount{display:none}}
.info{min-width:0}
@media(min-width:900px){.info{position:sticky;top:90px;align-self:start}}
.info .brand{font-family:var(--roman);font-size:18px;letter-spacing:.16em;color:var(--kin)}
.info h1{font-family:var(--mincho);font-weight:700;font-size:22px;line-height:1.55;margin-top:4px;text-wrap:balance}
.info .ttl{font-family:var(--mincho);font-size:14px;color:var(--usu);margin-top:6px}
.info .sku{font-family:var(--roman);font-size:13px;letter-spacing:.2em;color:var(--usu);margin-top:6px}
.info .price{font-family:var(--mincho);font-weight:700;font-size:30px;margin-top:16px;color:var(--kinari);font-variant-numeric:tabular-nums}
.info .price small{font-family:var(--gothic);font-size:12px;font-weight:400;color:var(--usu);margin-left:8px}
.info .pnote{margin:4px 0 0;font-size:12px;line-height:1.6;color:var(--usu)}
.facts{display:flex;flex-wrap:wrap;gap:6px;margin-top:14px}
.facts span{border:1px solid var(--line);font-size:12px;padding:3px 10px;color:var(--kinari)}
.facts span.one{border-color:var(--kin);color:var(--kin)}
.facts span.soldf{border-color:var(--sold);color:var(--sold)}
.noen{font-size:12px;color:var(--usu);border-left:2px solid var(--kin);padding-left:10px;margin-top:12px}
.buybox{margin-top:20px;display:grid;gap:10px}
.buybox .btn.kin{min-height:62px;font-size:16px;letter-spacing:.14em}
.assure-h{margin:6px 0 0;font-size:13px;font-weight:700}
.buybox .btn.mercari-s{min-height:44px;border:0;text-decoration:underline;font-size:12px;letter-spacing:normal;color:var(--usu)}
.usd{display:block;font-size:12.5px;color:var(--usu);font-weight:400;margin-top:2px}
.price .usd{font-size:14px}
.usdnote{font-size:11.5px;color:var(--usu);margin:2px 0 0}
.pfaq{margin:6px 0 0;font-size:13.5px;line-height:1.7}
.pfaq dt{font-weight:600;margin-top:10px}
.pfaq dd{margin:2px 0 0}
.pinfo{display:grid;grid-template-columns:5.5em 1fr;gap:6px 12px;margin:14px 0 0;padding:12px 0;border-top:1px solid var(--line);border-bottom:1px solid var(--line);font-size:13.5px;line-height:1.6}
.pinfo dt{color:var(--usu);font-weight:500}
.pinfo dd{margin:0}
.assure{list-style:none;margin:2px 0 0;padding:0;display:grid;gap:4px;font-size:13px;line-height:1.6}
.assure li{padding-left:1.4em;position:relative}
.assure li::before{content:"✓";position:absolute;left:0;color:var(--kin)}
.cartadd{width:100%}
.sizepick{margin:0 0 12px}.sizepick label{display:block;font-size:13px;margin-bottom:4px}.sizepick select{width:100%;font:inherit;font-size:16px;padding:10px 12px;background:var(--susu,#EAE4D8);color:inherit;border:1px solid var(--line,#DCD3C3);border-radius:6px}.sizepick .ship{margin:6px 0 0}
.cartadd.in{border-color:var(--kin);color:var(--kin)}
.cartlink{text-decoration:none;display:inline-flex;align-items:center;gap:4px;font-size:13px;letter-spacing:.06em;margin-right:12px;white-space:nowrap}
.cartlink[hidden]{display:none}
header.site .tabs a.cartlink[hidden]{display:none}
@media(max-width:760px){header.site .hl .cartlink{display:none!important}}
.cartn{display:inline-block;min-width:1.5em;margin-left:4px;padding:0 5px;border-radius:9px;background:var(--kin);color:#fff;font-size:11px;text-align:center}
.cartlist{list-style:none;margin:16px 0;padding:0;display:grid;gap:12px}
.cartlist li{display:grid;grid-template-columns:72px 1fr auto;gap:12px;align-items:center;border-bottom:1px solid var(--line);padding-bottom:12px}
.cartlist img{width:72px;height:96px;object-fit:cover;background:#eee}
.cartlist .nm{font-size:14px;line-height:1.5}
.cartlist .nm small{display:block;opacity:.7}
.cartlist button{font-size:12px;background:none;border:1px solid var(--line);padding:4px 8px;cursor:pointer}
.carttotal{display:flex;justify-content:space-between;font-size:18px;font-weight:600;margin:8px 0 14px}
.cartmsg{font-size:14px;line-height:1.7;padding:10px 12px;border:1px solid var(--kin);margin:12px 0}
.askig{font-size:12.5px;color:var(--usu)}
.intl{border:1px solid var(--line);padding:12px 14px;display:grid;gap:8px;font-size:13px;line-height:1.7}
.intl p{margin:0}
.card .sz{font-size:12px;color:var(--usu)}
.newtop{padding:18px 0 6px}
.newtop .bhead{display:flex;align-items:baseline;justify-content:space-between;gap:12px;margin-bottom:12px}
.newtop h2{margin:0;font-size:18px;letter-spacing:.08em}
.newtop h2 small{display:block;font-size:11.5px;letter-spacing:.04em;opacity:.8;margin-top:2px}
.soldout{display:block;border:1px solid var(--sold);color:var(--sold);text-align:center;padding:14px;letter-spacing:.16em}
.ship{font-size:12.5px;color:var(--usu);line-height:1.8}
.ship b{color:var(--kinari);font-weight:500}
.holdbox{border:1px solid var(--line);background:var(--susu);padding:14px;font-size:13.5px;display:grid;gap:8px}
.holdbox code{font-family:var(--gothic);background:var(--sumi);border:1px solid var(--line);padding:3px 8px;user-select:all;display:inline-block}
.holdbox a{color:var(--kin)}
.points{margin-top:22px;border-top:1px solid var(--kin)}
.points li{list-style:none;padding:11px 0 11px 18px;border-bottom:1px solid var(--line);position:relative;font-size:14px}
.points li:before{content:"";position:absolute;left:2px;top:22px;width:6px;height:1px;background:var(--kin)}
.story{padding-bottom:16px;font-family:var(--mincho);font-size:15px;line-height:2}
.story h2{font-size:14px;font-weight:700;margin:18px 0 4px;color:var(--kin)}
.story h2:first-child{margin-top:0}
.story p{margin:0 0 1em}   /* 2026-10-29 龍さん：文が詰まって見えるので段落の間をあける */
.spec{display:grid;grid-template-columns:6.5em minmax(0,1fr);gap:8px 12px;font-size:14px;padding-bottom:12px}
.spec dt{color:var(--usu)}
.howto{font-size:12.5px;color:var(--usu);padding-bottom:16px}
.byline{font-size:12px;color:var(--usu);padding-block:16px}
.related{border-top:1px solid var(--line);padding-block:40px 140px}
@media(min-width:900px){.related{padding-bottom:72px}}
.related h2{font-size:36px;margin-bottom:20px}
@media(max-width:600px){.related .grid>:nth-child(3){display:none}}
.bar{position:fixed;left:0;right:0;bottom:0;z-index:30;background:rgba(255,255,255,.97);border-top:1px solid var(--kin);padding:10px var(--gutter) calc(10px + env(safe-area-inset-bottom,0px));display:flex;align-items:center;gap:12px}
.bar b{font-family:var(--mincho);font-size:19px;white-space:nowrap;font-variant-numeric:tabular-nums}
.bar .btn{min-height:48px;flex:1}
@media(min-width:900px){.bar{display:none!important}}
.draftnote{background:var(--kin);color:var(--sumi);font-size:13px;font-weight:700;text-align:center;padding:8px var(--gutter)}
.page{padding-block:36px 72px;max-width:860px}
.page h1{font-family:var(--mincho);font-size:26px;margin-bottom:18px}
.page h2{font-family:var(--mincho);font-size:16px;margin:24px 0 6px;color:var(--kin)}
.page p{color:var(--kinari)}
.nf{padding-block:72px;text-align:center}
.nf h1{font-family:var(--roman);font-style:italic;font-weight:500;font-size:72px;line-height:1}
.nf p{margin:18px auto 26px;max-width:28em;color:var(--usu)}
/* ---- 2026-10-08 セレクトショップ調（白地・写真主役）の上書き ---- */
body{font-size:15px;letter-spacing:.01em}
.util{background:var(--kinari);color:var(--sumi);border-bottom:0;font-size:11.5px;letter-spacing:.1em}
.util b{color:var(--kin2);font-weight:600}
header.site .wrap{display:grid;grid-template-columns:1fr auto 1fr;min-height:68px}
header.site .hnav{justify-self:end}
.logo{flex-direction:column;align-items:center;gap:2px;line-height:1}
.logo b{font-family:var(--roman);font-weight:700;font-size:22px;letter-spacing:.18em}
.logo span{font-family:var(--gothic);font-size:9.5px;letter-spacing:.32em;color:var(--usu)}
.hnav a{font-family:var(--gothic);font-size:12px;letter-spacing:.14em;text-transform:uppercase}
.menubtn{border-color:transparent;padding-left:0;white-space:nowrap;font-family:var(--gothic);letter-spacing:.14em}
.menubtn:hover{border-color:transparent;opacity:.6}
.lang{border-color:var(--line)}
@media(max-width:760px){.logo span{display:block;font-size:8.5px}.logo b{font-size:18px}.hnav .lang a{padding:4px 7px}}
.tiles{padding-top:10px}
.tgrid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px;max-width:none;padding-inline:6px}
@media(min-width:640px){.tgrid{gap:10px;padding-inline:10px}}
@media(min-width:1000px){.tgrid{grid-template-columns:repeat(3,minmax(0,1fr))}}
.tile{position:relative;display:block;aspect-ratio:1/1;overflow:hidden;background:var(--susu);text-decoration:none}
.tile img{width:100%;height:100%;object-fit:cover;transition:transform .7s ease}
.tile:hover img{transform:scale(1.03)}
.tile:after{content:"";position:absolute;inset:0;background:linear-gradient(180deg,transparent 45%,rgba(0,0,0,.42))}
.tile .tt{position:absolute;left:12px;right:12px;bottom:22px;z-index:1;display:flex;flex-direction:column;align-items:center;gap:12px;text-align:center}
.tile .tt b{font-family:var(--roman);font-weight:700;font-size:clamp(20px,2.3vw,28px);line-height:1.25;color:#fff;text-shadow:0 1px 12px rgba(0,0,0,.35)}
.tile .tt i{font-style:normal;font-family:var(--gothic);font-size:12px;letter-spacing:.12em;background:var(--sumi);color:var(--kinari);padding:8px 18px}
@media(max-width:639px){.tile .tt{bottom:12px;gap:8px}.tile .tt b{font-size:14px}.tile .tt i{font-size:10px;padding:6px 10px}.menubtn{font-size:0;gap:0}}
.hero{border-bottom:0;margin-top:56px}
.hero .hero-big{font-family:var(--roman);font-style:normal;font-weight:400;font-size:clamp(44px,8vw,92px);letter-spacing:0}
.hero .hero-big em{font-style:normal;color:var(--kinari)}
.hero p{font-family:var(--mincho)}
.days,.maplink{border-color:var(--line);color:var(--kinari)}
.days b{color:var(--kinari);font-weight:600}
.days .today{border-color:var(--kinari);color:var(--kinari)}
.btn{border-color:var(--kinari);font-family:var(--gothic);letter-spacing:.14em;min-height:48px}
.btn.kin{background:var(--kin);color:#fff;font-weight:500}
.sec-head h2,.store h2,.related h2{font-family:var(--gothic);font-weight:500;font-size:22px;letter-spacing:.16em;text-transform:uppercase}
.sec-head h2 small,.related h2 small{font-family:var(--mincho);text-transform:none;letter-spacing:.06em}
.catrow button{font-family:var(--gothic);color:var(--kinari)}
.catrow button small{font-family:var(--gothic);color:var(--usu);font-size:11px}
.catrow button[aria-pressed="true"]{background:var(--kinari);color:var(--sumi);border-color:var(--kinari)}
.catrow button[aria-pressed="true"] small{color:#ddd}
.finder input[type=number]{background:var(--sumi);border-color:var(--kinari)}
.finder input[type=search],.finder select{background:var(--sumi);border-color:var(--kinari)}
.card .ph{aspect-ratio:1/1}
.card .brand{font-family:var(--gothic);font-size:12px;font-weight:600;letter-spacing:.14em;text-transform:uppercase;color:var(--kinari)}
.card .nm{color:var(--usu);font-size:13px}
.card .pr{font-family:var(--gothic);font-weight:500;font-size:15px}
.tag{background:var(--sumi);color:var(--kinari);border:0;font-family:var(--gothic);font-size:10.5px;padding:3px 8px;top:8px;right:8px}
.card.sold .ph:after{font-family:var(--gothic);font-size:20px;letter-spacing:.3em}
.trust b{color:var(--kinari);font-family:var(--mincho)}
.store dl{border-top-color:var(--kinari)}
.store dd a,.holdbox a{color:var(--kinari);text-decoration:underline}
details summary{font-family:var(--mincho)}
details summary:after{font-family:var(--gothic);color:var(--kinari)}
footer.site{background:var(--kinari);border-top:0;color:#999999;font-size:11.5px}
footer.site .big{font-family:var(--roman);font-style:normal;font-weight:700;font-size:28px;letter-spacing:.18em}
.blocks{display:flex;flex-direction:column;gap:56px}
.block .bhead{display:flex;align-items:flex-end;justify-content:space-between;gap:12px;border-bottom:1px solid var(--kinari);padding-bottom:10px;margin-bottom:18px}
.block h3{font-family:var(--gothic);font-weight:500;font-size:18px;letter-spacing:.18em;line-height:1}
.block h3 small{display:block;font-family:var(--mincho);font-size:12.5px;letter-spacing:.06em;color:var(--usu);margin-top:8px}
.ball{font-family:var(--gothic);font-size:12px;letter-spacing:.12em;color:var(--kinari);border:1px solid var(--kinari);padding:8px 14px;white-space:nowrap;min-height:40px}
.ball span{margin-left:8px;color:var(--usu);font-variant-numeric:tabular-nums}
.ball:hover{background:var(--kinari);color:var(--sumi)}.ball:hover span{color:#ddd}
.brow{display:grid;grid-auto-flow:column;grid-auto-columns:46%;gap:12px;overflow-x:auto;scroll-snap-type:x mandatory;padding-bottom:8px;-webkit-overflow-scrolling:touch}
.brow .card{scroll-snap-align:start}
@media(min-width:900px){.brow{grid-auto-flow:row;grid-template-columns:repeat(4,minmax(0,1fr));grid-auto-columns:auto;overflow:visible;gap:40px 20px}}
footer.site .hair{background:var(--line);opacity:1}
.info .brand{font-family:var(--gothic);font-size:13px;font-weight:600;letter-spacing:.16em;text-transform:uppercase;color:var(--kinari)}
.info h1{font-family:var(--mincho)}
.info .price{font-family:var(--gothic);font-weight:500;font-size:26px}
.info .sku{font-family:var(--gothic)}
.facts span.one{border-color:var(--kinari);color:var(--kinari)}
.points{border-top-color:var(--kinari)}
.points li:before{background:var(--kinari)}
.story{font-family:var(--mincho)}
.story h2,.page h2{color:var(--kinari)}
.bar{border-top-color:var(--line)}
.bar b{font-family:var(--gothic);font-weight:500}
.draftnote{background:var(--kinari);color:var(--sumi)}
.nf h1{font-family:var(--roman);font-style:normal}
.gal img{aspect-ratio:1/1}
/* ---- 2026-10-09 A案「漆喰と墨」：店の壁と梁の色。地＝漆喰、文字＝墨、アクセント＝柿渋（買うボタン）と真鍮（細線） ---- */
:root{--sumi:#F4F0E8;--susu:#EAE4D8;--kinari:#120A07;--kin:#7C4412;--kin2:#AD8951;--usu:#5E554C;--line:#DCD3C3}
/* 2026-12-09 色味を落ち着かせる（MoMA のサイトのカラーチャートを参考）：茶・生成りの色味を抜き、白・黒・灰色の段階（MoMA の 111〜eee）に。SOLD だけ MoMA の赤 */
:root{--sumi:#FFFFFF;--susu:#EEEEEE;--kinari:#000000;--kin:#000000;--kin2:#CCCCCC;--usu:#666666;--line:#DDDDDD;--sold:#E42D00}
header.site{background:rgba(255,255,255,.94);border-bottom:1px solid var(--line)}
.logo{flex-direction:row;align-items:center;gap:10px;text-decoration:none}
.logo img{width:44px;height:44px;flex:none}
.logo .wm{display:flex;flex-direction:column;gap:3px;line-height:1}
@media(max-width:760px){.logo img{width:36px;height:36px}.logo{gap:8px}}
/* S-1129-01a：スマホ幅(375px)でロゴが「KOBANZAM／E」と途中で折れていた。1行に収める */
@media(max-width:760px){.logo .wm{min-width:0}.logo b{white-space:nowrap;font-size:16px;letter-spacing:.1em}}
.btn.kin:hover{background:#444444}
/* 2026-11-13 購入ボタン：押したらすぐ「準備中」と分かるように（二度押しも防ぐ） */
.buyc[aria-busy=true],#cartgo:disabled{opacity:.65;cursor:wait;pointer-events:none;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.buyc[aria-busy=true]::before,#cartgo:disabled::before{content:'';display:inline-block;width:12px;height:12px;margin-right:8px;vertical-align:-1px;border:2px solid currentColor;border-right-color:transparent;border-radius:50%;animation:kzspin .8s linear infinite}
@keyframes kzspin{to{transform:rotate(360deg)}}
.block .bhead{border-bottom-color:var(--kin2)}
.card .pr{color:var(--kinari)}
.tile:after{background:linear-gradient(180deg,transparent 45%,rgba(0,0,0,.5))}
footer.site{position:relative;overflow:hidden;padding-block:56px 48px}
footer.site .wrap{position:relative;z-index:1}
footer.site a{color:var(--sumi)}
footer.site .big{display:flex;align-items:center;gap:14px;color:var(--sumi)}
footer.site .big img{width:64px;height:64px}
footer.site .hair{background:var(--kin2);opacity:.6}
footer.site:after{content:"";position:absolute;right:-40px;bottom:-30px;width:300px;height:288px;background:url(/assets/jaw-light-400.png) center/contain no-repeat;opacity:.05;pointer-events:none}
/* ---- 2026-10-09 圧迫感を減らす・動きをつける ---- */
html:lang(ja) body{word-break:keep-all;overflow-wrap:anywhere;line-break:strict}
p,li,dd,.nm,.hero p{text-wrap:pretty}
h1,h2,h3{text-wrap:balance}
.card .ph{aspect-ratio:4/5}
.gal img{aspect-ratio:4/5}
.card .ph img{width:100%;height:100%;object-fit:cover;transition:opacity .45s ease,transform .9s ease}
.card .ph img.alt{position:absolute;inset:0;opacity:0}
@media(hover:hover){.card:hover .ph img.alt{opacity:1}.card:hover .ph img:not(.alt){transform:scale(1.02)}}
.tgrid{gap:12px;padding-inline:var(--gutter)}
@media(min-width:640px){.tgrid{gap:20px;padding-inline:24px}}
.tile:after{background:linear-gradient(180deg,transparent 60%,rgba(0,0,0,.32))}
.tile .tt b{font-family:var(--gothic);font-weight:500;letter-spacing:.14em;font-size:clamp(14px,1.6vw,20px)}
.tile img{transition:transform 1.6s ease}
.tile:hover img{transform:scale(1.05)}
.blocks{gap:88px}
.brow{gap:20px}
@media(min-width:900px){.brow{gap:56px 28px}}
.rv{opacity:0;transform:translateY(18px);transition:opacity .8s ease,transform .8s ease}
.rv.in{opacity:1;transform:none}
header.site{transition:box-shadow .3s ease}
header.site.sc{box-shadow:0 6px 20px -14px rgba(0,0,0,.35)}
.btn,.ball{transition:background .25s ease,color .25s ease}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
'''
PIN = '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M12 2a7 7 0 0 0-7 7c0 5.2 7 13 7 13s7-7.8 7-13a7 7 0 0 0-7-7zm0 9.5A2.5 2.5 0 1 1 12 6.5a2.5 2.5 0 0 1 0 5z"/></svg>'

# 英語版が無い日本語だけのページ。EN ボタンは英語のトップへ、hreflang は出さない（2026-11-14 点検）
JA_ONLY_PREFIXES = ('/blog/', '/automation/', '/reserve/', '/custom/', '/seisan/')   # 2026-12-01 S-1201-01 Codex：カスタム注文ページは日本語だけ（EN ボタンが存在しない /en/custom/ に飛ばず、hreflang も出さない）

def has_en_pair(path, lang):
    return not (lang == 'ja' and path.startswith(JA_ONLY_PREFIXES))

JA_ONLY_PREFIXES = JA_ONLY_PREFIXES + ('/sold/', '/sale/')   # 2026-12-11 /sale/（歳末セールの一覧）も日本語だけ。（/sold/ は 2026-12-02）  # 2026-12-02 S-1201-03：売れた商品の一覧は日本語だけ（EN ボタンは英語のトップへ・hreflang は出さない）

def other_path(path, lang):
    """切り替え先（日本語⇔英語）のパス。英語ページが無いもの（特商法・プライバシー）は英語の法務ページへ"""
    if lang == 'ja':
        if path == '/tokushoho/':
            return '/en/tokushoho/'   # 2026-12-04 英語の特商法ページができたので、特商法は英語の特商法ページへ（プライバシーは英語の法務要約へ）
        if path == '/privacy/':
            return '/en/legal/'
        if not has_en_pair(path, lang):
            return '/en/'
        return '/en' + path
    p = path[3:] if path.startswith('/en') else path
    return '/tokushoho/' if p == '/legal/' else (p or '/')

def lang_paths(path, lang, xlangs=None):
    """このページの、言語ごとの住所 {言語: パス}（2026-12-05 足した言語 /th/・/zh-tw/ のため）。
    日本語・英語は今までどおり other_path で決める。足した言語は、日本語と英語が同じ形の組（/x/ と /en/x/）で、
    その言語にもあるページ（tools/site_i18n.py の has_extra_page）のときだけ入る。
    xlangs：足した言語のうち、入れてよい言語（商品ページで「訳がある言語だけ」にする時に渡す。None なら全部）"""
    if lang in ('ja', 'en'):
        alt = other_path(path, lang)
        ja_p, en_p = (path, alt) if lang == 'ja' else (alt, path)
        out = {'ja': ja_p, 'en': en_p}
        if not (has_en_pair(path, lang) and en_p == '/en' + ja_p):
            return out
    else:
        ja_p = I18N.strip_prefix(lang, path)
        out = {'ja': ja_p, 'en': other_path(ja_p, 'ja')}
    for _L in I18N.EXTRA_LANGS:
        xp = I18N.extra_path(_L, ja_p)
        if xp and (xlangs is None or _L in xlangs):
            out[_L] = xp
    return out

# 2026-12-04 来た道（kobanzame-brain の 63e）：その訪問（タブ）の最初のページで、流入元・最初のページ・UTM を sessionStorage に1回だけ入れる。
#   購入ボタン・カートの「まとめて購入する」が、品番と一緒に受付（63c）へ送る＝売れた時の台帳と LINE に「来た道：Google → /en/journal/…（英語）」が出る。
#   流入元は 64番の計測（TRACK_JS）と同じ考え方：referrer の hostname だけ（パス・クエリは取らない）。自分のサイトからは "(site)"、referrer が無ければ空（＝直接）。
#   最初のページはパスだけ＋utm_source／utm_medium／utm_campaign だけ（ほかのクエリ・# は取らない）。utm は英数字と . _ - だけ・小文字。
#   localStorage・Cookie・IP・端末の情報は使わない（sessionStorage はタブを閉じると消える）。どこにも送らない（購入の時に受付へ渡すだけ）。
LAND_JS = r"""<script>(function(){try{var K="kzland1";if(sessionStorage.getItem(K))return;var r="";try{var h=document.referrer?new URL(document.referrer).hostname.toLowerCase():"";r=h&&h===location.hostname?"(site)":h}catch(e){r=""}
var q=location.search,g=function(k){var m=q.match(new RegExp("[?&]utm_"+k+"=([A-Za-z0-9._-]{1,60})(?:&|$)"));return m?m[1].toLowerCase():""},us=g("source"),um=g("medium"),uc=g("campaign"),u=[];
if(us)u.push("utm_source="+us);if(um)u.push("utm_medium="+um);if(uc)u.push("utm_campaign="+uc);
sessionStorage.setItem(K,JSON.stringify({ref:r,lp:location.pathname.slice(0,200)+(u.length?"?"+u.join("&"):""),us:us,um:um,uc:uc}))}catch(e){try{console.warn("[land] 来た道を覚えられず（購入は止まりません）理由="+(e&&e.name||"error"))}catch(_e){}}})();</script>"""

# 64番：ページが開かれた時と、決まったボタン（購入・メルカリ・取り置き・Instagram・地図）が押された時に1件ずつ送る。
# 2026-10-28：リンクに ?utm_source=threads&utm_campaign=new-20261028 のような印があれば、流入元（ref）をその印にする（Threads からのクリック数を数えるため）。
# 2026-11-05（AI値付けの段階0）：一覧の商品カード（売れていないもの）が画面に半分以上見えたら品番を覚え、ページを離れる時にまとめて1件（t:'imp'・最大40品番ずつ）送る。
#   リンクを押した時・20品番たまった時にも送る（スマホでページを離れる瞬間の送信が落ちることがあるため）。
#   「♡ お気に入りに入れる」を押した時（入れる時だけ・外す時は送らない）は click の fav。受け取る側は 64番（kobanzame-brain の gas/site-analytics-64）。
# 個人を見分ける情報（Cookie・端末ID・IP等）は送らない。スタッフは一度 ?nolog=1 を付けて開くと、その端末からは送られない。
TRACK_JS = """<script>
(function(){var U='__URL__';if(!U||navigator.webdriver||/bot|crawl|spider|slurp|lighthouse|headless/i.test(navigator.userAgent))return;
try{if(/[?&]nolog=1/.test(location.search))localStorage.setItem('kbz_nolog','1');if(/[?&]nolog=0/.test(location.search))localStorage.removeItem('kbz_nolog');if(localStorage.getItem('kbz_nolog')==='1')return;}catch(e){}
function sku(){var el=document.querySelector('.sku');var m=el&&el.textContent.match(/[A-Z]{1,3}\\d{3,6}/);return m?m[0]:'';}
function send(o){o.p=location.pathname;o.sku=sku();o.lang=document.documentElement.lang||'';o.dev=/Mobi|Android|iPhone/i.test(navigator.userAgent)?'m':'d';
try{var h=document.referrer?new URL(document.referrer).hostname:'';o.ref=(h===location.hostname)?'':h;}catch(e){o.ref='';}
try{var us=(location.search.match(/[?&]utm_source=([A-Za-z0-9-]{1,30})/)||[])[1];if(us){var uc=(location.search.match(/[?&]utm_campaign=([A-Za-z0-9-]{1,40})/)||[])[1];o.ref=(us+(uc?'-'+uc:'')).toLowerCase();}}catch(e){}
var b=JSON.stringify(o);try{if(navigator.sendBeacon&&navigator.sendBeacon(U,new Blob([b],{type:'text/plain'})))return;}catch(e){}
try{fetch(U,{method:'POST',body:b,mode:'no-cors',keepalive:true});}catch(e){}}
/* S-1129-03 P1：買う流れの印。受付（カート JS）から呼ぶ。go:<ms>＝返事が来て決済画面へ移り始めた（押してからのミリ秒）／err:<code>＝失敗などの文を出した。?nolog=1 の端末・ボットでは、この上で止まるので送られない */
window.kzMark=function(b){send({t:'click',btn:b});};
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',function(){send({t:'pv'});});else send({t:'pv'});
document.addEventListener('click',function(e){var a=e.target.closest&&e.target.closest('a,button');if(!a)return;var h=a.getAttribute('href')||'',k='';if(h&&typeof flush==='function')flush();
if(a.id==='favbtn'){if(a.getAttribute('aria-pressed')!=='true')k='fav';}else if(a.id==='holdbtn')k='hold';else if(/square\\.link/.test(h)||(a.classList&&a.classList.contains('buyc')))k='buy';else if(a.id==='cartgo')k='cartgo';/* S-1129-06：カートの「まとめて購入する」（#cartgo）は、既存の buy には足さず別の印 cartgo で数える（週報の「購入ボタン」の数字の意味を変えないため） */else if(/mercari/.test(h))k='mercari';else if(/instagram\\.com/.test(h))k='instagram';else if(/google\\.[a-z.]+\\/maps|maps\\.app\\.goo\\.gl|goo\\.gl\\/maps/.test(h))k='map';
if(k)send({t:'click',btn:k});},true);
/* 2026-12-14 2枚目以降の写真が見えた印：商品ページで、2枚目以降の写真が画面に半分以上見えたら click の photo2 を1ページにつき1回だけ送る（着画が効いたかを数字で見るため）。通知は半分の線をまたぐたびに来る（少し入っただけ・半分未満へ出ていく時も）ので、送る前に intersectionRatio が0.5以上かを確かめる。
   読み込んだ時にもう見えている写真（PC は2枚並ぶ）は数えず、そのあと見えた物だけ数える（スワイプ・スクロール）。拡大表示で2枚目以降へ進んだ時は、下の window.kzPhoto2 を呼ぶ。個人を見分ける情報は送らない */
var p2=0;window.kzPhoto2=function(){if(p2)return;p2=1;send({t:'click',btn:'photo2'});};
function photo2(){var g=document.getElementById('gal');if(!g||!('IntersectionObserver' in window))return;var ims=[].slice.call(g.querySelectorAll('img'));if(ims.length<2)return;var first=true;
var io=new IntersectionObserver(function(es){var init=first;first=false;if(init)return;es.forEach(function(en){if(en.isIntersecting&&en.intersectionRatio>=0.5&&ims.indexOf(en.target)>0)window.kzPhoto2();});if(p2)io.disconnect();},{threshold:[0,0.5]});
ims.forEach(function(im){io.observe(im);});}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',photo2);else photo2();
var seen={},q=[];function flush(){while(q.length)send({t:'imp',skus:q.splice(0,40)});}
function watch(){if(!('IntersectionObserver' in window))return;var io=new IntersectionObserver(function(es){es.forEach(function(en){if(!en.isIntersecting)return;var s=en.target.getAttribute('data-sku');io.unobserve(en.target);if(s&&!seen[s]){seen[s]=1;q.push(s);}});if(q.length>=20)flush();},{threshold:0.5});
document.querySelectorAll('a.card[data-sku]:not(.sold)').forEach(function(c){io.observe(c);});}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',watch);else watch();
document.addEventListener('visibilitychange',function(){if(document.visibilityState==='hidden')flush();});window.addEventListener('pagehide',flush);
})();
</script>"""

# お知らせ：期限（data-until）の日を過ぎたものを、見ている人のスマホ側で隠す（日本時間で判定。作り直しが遅れても出しっぱなしにしない）
NEWS_JS = '''<script>document.addEventListener('DOMContentLoaded',function(){try{var d=new Date(Date.now()+324e5).toISOString().slice(0,10);document.querySelectorAll('[data-until],[data-from]').forEach(function(e){var u=e.getAttribute('data-until'),f=e.getAttribute('data-from');if((u&&u<d)||(f&&f>d))e.hidden=true;});}catch(x){}});</script>'''   # 2026-11-23 data-from（この日から出す）にも対応。期限の前後どちらでも、日本時間の今日で隠す

def news_items_html(items):
    """お知らせの一覧（<li>）。本文は文字として出す（HTMLにしない）"""
    return '\n'.join(
        f'      <li data-until="{n["until"]}"' + (f' data-from="{n["from"]}"' if n.get('from') else '') + f'><time datetime="{n["date"]}">{n["date"].replace("-", ".")}</time><p>{html.escape(n["text"])}' + (f' <a href="{n["link"]}">セール品の一覧を見る</a>' if n.get('link') else '') + '</p></li>'
        for n in items)

def k11619_shipping(page, p, lang, rel, sold, can_buy):
    """Clarify the existing domestic checkout and overseas quote paths on one live PDP."""
    if lang != 'en' or p['sku'] != 'K11619' or rel != 'live' or sold or not can_buy:
        return page
    # The quote button is only generated for exportable pieces. Move it, never synthesize a mailto.
    block = re.search(r'<div class="intl"><b>Outside Japan[?]</b><p>([^<]+)</p>(<a class="btn ghost" href="mailto:[^"]+">[^<]+</a>)</div>', page)
    if not block:
        return page
    details, quote = block.groups()
    if 'Shipping%20quote%3A%20K11619' not in quote:
        return page
    changes = [
        ('Shipping included · ', 'Shipping within Japan included · '),
        ('<small>tax & shipping incl.</small>', '<small>incl. tax & shipping within Japan</small>'),
        (block.group(0), ''),
        ('<p class="ship paynote"', '<div class="intl"><b>Outside Japan?</b>' +
         quote + '<details><summary>Delivery and import fees</summary><p>' +
         details + '</p></details></div><p class="ship paynote"'),
        ('>Buy now (credit card)</a>', '>Buy now · Ship to Japan</a>'),
        ('>Buy now</a>', '>Ship to Japan</a>'),
    ]
    if any(page.count(old) != 1 for old, _ in changes):
        print('Warning: K11619 English delivery markup changed; recheck the preview')
        return page
    for old, new in changes:
        page = page.replace(old, new, 1)
    return page


def head(lang, title, desc, path, og_type='website', image=None, extra_ld=None, noindex=False, extra_preconnect=None, xlangs=None):
    """xlangs（2026-12-05）：足した言語（/th/・/zh-tw/）のうち、このページの訳がある言語。hreflang に入れるのはその言語だけ。None なら全部"""
    t = T[lang]
    if len(desc) > 160:   # 2026-10-23 SEO：検索結果で切れないよう説明文は160字まで
        desc = desc[:157].rstrip() + '…'
    url = BASE + path
    img = abs_url(image) or 'https://assets.mercari-shops-static.com/-/large/plain/2JX8ZaipBiPKYk5f7ApJKD.jpg'
    ld = extra_ld if extra_ld is not None else {'@context': 'https://schema.org', '@graph': [org_node()]}
    beacon = ('<script defer src="https://static.cloudflareinsights.com/beacon.min.js" data-cf-beacon=\'{"token": "' + CF_BEACON_TOKEN + '"}\'></script>'
              if CF_BEACON_TOKEN else '')
    track = TRACK_JS.replace('__URL__', ANALYTICS_URL) if ANALYTICS_URL else ''
    verify = ((f'<meta name="google-site-verification" content="{esc(GSC_VERIFY)}">\n' if GSC_VERIFY else '') +
              (f'<meta name="msvalidate.01" content="{esc(BING_VERIFY)}">\n' if BING_VERIFY else '') +
              (f'<meta name="facebook-domain-verification" content="{esc(META_VERIFY)}">\n' if META_VERIFY else '')) if path in ('/', '/en/') else ''
    sw = lang_paths(path, lang)             # 言語ボタンの行き先（足した言語は、訳がまだ無いページにも行ける）
    xlp = lang_paths(path, lang, xlangs)    # hreflang に入れる住所（訳がある言語だけ）
    ja_url = BASE + sw['ja']
    en_url = BASE + sw['en']
    navs =''.join(f'<a class="n" href="{h}">{l}</a>' for h, l in t['nav'] + ([T_WS_NAV[lang]] if WS_OPEN else []))
    ja_cur = 'true' if lang == 'ja' else 'false'
    en_cur = 'true' if lang == 'en' else 'false'
    tabs = tabs_html(lang, path)
    xhref = ''.join(f'<link rel="alternate" hreflang="{I18N.hreflang(_L)}" href="{BASE}{xlp[_L]}">\n' for _L in I18N.EXTRA_LANGS if _L in xlp)
    hreflang = (f'<link rel="alternate" hreflang="ja" href="{ja_url}">\n'
                f'<link rel="alternate" hreflang="en" href="{en_url}">\n'
                f'<link rel="alternate" hreflang="x-default" href="{ja_url}">\n' + xhref) if (has_en_pair(path, lang) and (lang in ('ja', 'en') or lang in xlp)) else ''
    # 言語ボタン：日本語・英語のページは今までどおり2つ（I18N.SWITCH_ON_BASE を True にすると、足した言語のボタンも出る）。足した言語のページは4つ
    xsw = ''.join(f'<a href="{sw.get(_L) or I18N.prefix(_L) + "/"}" lang="{I18N.html_lang(_L)}" aria-current="{"true" if lang == _L else "false"}">{I18N.label(_L)}</a>'
                  for _L in I18N.EXTRA_LANGS) if (I18N.is_extra(lang) or I18N.SWITCH_ON_BASE) else ''
    # 2026-12-01 S-1130-07 item6：商品ページ・カートだけ、購入後につなぐ先へ前もって接続（preconnect）。extra_preconnect は (接続先, crossoriginか) の並び
    pc = ''.join('<link rel="dns-prefetch" href="%s"><link rel="preconnect" href="%s"%s>' % (o, o, ' crossorigin' if x else '') for (o, x) in (extra_preconnect or []))
    return f'''<!doctype html>
<html lang="{I18N.html_lang(lang)}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
{'<meta name="robots" content="noindex">' if noindex else ''}
<meta name="theme-color" content="#ffffff">
<meta property="og:type" content="{og_type}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{esc(img)}">
<meta property="og:site_name" content="{SHOP['name']}">
<meta property="og:locale" content="{I18N.og_locale(lang)}">
<meta name="twitter:card" content="summary_large_image">
<link rel="canonical" href="{url}">
{hreflang}<link rel="alternate" type="text/plain" title="llms.txt" href="/llms.txt">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>{pc}
<link href="https://fonts.googleapis.com/css2?family=Libre+Caslon+Text:wght@400;700&family=Libre+Franklin:wght@400;600;700&family=Noto+Sans+JP:wght@400;500;700&display=swap" rel="stylesheet">
<link rel="icon" type="image/png" href="/assets/favicon-48.png"><link rel="apple-touch-icon" href="/assets/apple-touch-icon.png">
<link rel="stylesheet" href="/assets/site.css">
{jld(add_crumb_ld(ld, lang, title, path))}
{LAND_JS}{beacon}{track}
{verify}</head>
<body>
{bf_band(lang)}{hol_band(lang)}{site_notice_js(lang)}<div class="util">{wrap_ship(t['util'])}</div>{NEWS_JS if NEWS else ''}
<header class="site"><div class="wrap">
  <div class="hl"><button type="button" class="menubtn" id="menubtn" aria-expanded="false" aria-controls="drawer"><i aria-hidden="true"></i>{t['menu']}</button><a class="cartlink" href="{pre(lang)}/cart/" aria-label="{'カート' if lang == 'ja' else tr(lang, 'Cart')}" hidden><svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path d="M6 8h12l-1 12H7L6 8zm3 0V6a3 3 0 0 1 6 0v2" fill="none" stroke="currentColor" stroke-width="1.6"/></svg><span class="ct">{'カート' if lang == 'ja' else tr(lang, 'Cart')}</span><span class="cartn"></span></a></div>
  <a class="logo" href="{pre(lang)}/" aria-label="小判鮫 KOBANZAME"><img src="/assets/seal-128.png" alt="" width="44" height="44"><span class="wm"><b>KOBANZAME</b><span>小判鮫 ・ KAWAGOE</span></span></a>
  <div class="hnav">{navs}
    <nav class="lang" aria-label="言語 / Language"><a href="{sw['ja']}" lang="ja" aria-current="{ja_cur}">日本語</a><a href="{sw['en']}" lang="en" aria-current="{en_cur}">EN</a>{xsw}</nav>
  </div>
</div>{tabs}</header>
''' + drawer_html(lang)

REVEAL_JS = '''<div class="toast" id="toast" role="status" aria-live="polite"></div>
<script>
(function(){
  var h=document.querySelector('header.site');
  function hh(){if(h)document.documentElement.style.setProperty('--hh',h.offsetHeight+'px');} hh(); addEventListener('resize',hh);
  var to=document.getElementById('toast'),tm;
  window.kzToast=function(m){if(!to)return;to.textContent=m;to.classList.add('on');clearTimeout(tm);tm=setTimeout(function(){to.classList.remove('on');},2200);};
  document.querySelectorAll('.ph>img:first-child,.tile img,.blog-card-img img').forEach(function(i){
    var p=i.parentNode; function d(){p.classList.add('ld');}
    if(i.complete&&i.naturalWidth)d(); else {i.addEventListener('load',d);i.addEventListener('error',d);}
  });
})();
</script>
<script>
(function(){
  var q=document.querySelectorAll('.card,.sec-head,.block .bhead,.store,.faq,.story,.trust,.tile');
  if(!('IntersectionObserver' in window)||matchMedia('(prefers-reduced-motion:reduce)').matches)return;
  var io=new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting){e.target.classList.add('in');io.unobserve(e.target);}});},{rootMargin:'0px 0px -8% 0px'});
  q.forEach(function(el,i){el.classList.add('rv');el.style.transitionDelay=(i%4)*60+'ms';io.observe(el);});
  setTimeout(function(){q.forEach(function(el){if(el.getBoundingClientRect().top<innerHeight)el.classList.add('in');});},1500);  // 念のため：画面内のものは1.5秒後には必ず見せる
  var h=document.querySelector('header.site');addEventListener('scroll',function(){h.classList.toggle('sc',scrollY>40);},{passive:true});
})();
</script>'''

# 2026-10-23 龍さん決定A：スマホでもメニューが見えるように、ロゴの下に文字のタブを常に出す（古着屋 BerBerJin などの「上に SHOP・BLOG」の形）
TABS = {'ja': [('list', '商品'), ('new', '新着'), ('blog', 'ブログ'), ('store', 'お店')],
        'en': [('list', 'Shop'), ('new', 'New in'), ('blog', 'Blog'), ('store', 'Store')]}
def tabs_html(lang, path):
    P = pre(lang)
    href = {'list': f'{P}/#list', 'new': f'{P}/?cat=new#list', 'blog': '/blog/', 'store': f'{P}/#store'}
    has_new = any(is_new(p) for p in avail_live)
    cur = 'blog' if path.startswith('/blog') else ''
    items = ''.join(f'<a href="{href[k]}"' + (' data-cat="new"' if k == 'new' else (' data-cat=""' if k == 'list' else '')) + (' aria-current="page"' if k == cur else '') + f'>{l}</a>'
                    for k, l in TABS[lang] if k != 'new' or has_new)
    items += f'<a class="cartlink tabcart" href="{P}/cart/" hidden>{"カート" if lang == "ja" else tr(lang, "Cart")}<span class="cartn"></span></a>'   # 2026-11-04 カート（中身があるときだけ）
    return f'<nav class="tabs" aria-label="{"メイン" if lang == "ja" else tr(lang, "Main")}">{items}</nav>'

YE_SALE = next((x for x in BF_SALES if x.get('by_sku')), None)
def drawer_sale(lang):
    """2026-12-12 龍さん：サイドメニューの一番上に赤い「SALE」（/sale/ へ・日本語だけ・セールの期間中だけ）。
    ビルドの日がセールの終わり以降なら出さない。開いたまま終わりをまたいでも、ページの中の時刻判定で隠す（/sale/ は終わるとトップへ移る）。"""
    if not YE_SALE or I18N.base_lang(lang) != 'ja' or TODAY >= YE_SALE['to'][:10]:
        return ''
    f, e = _bf_ms(YE_SALE['from']), _bf_ms(YE_SALE['to'])
    return (f'<ul class="dsale" id="dsale"><li><a href="/sale/" class="bfred" style="font-weight:700;letter-spacing:.12em">SALE'
            f'<small class="bfred">歳末・初売りセール 最大30%OFF</small></a></li></ul>'
            f'<script>(function(){{var n=Date.now(),u=document.getElementById("dsale");if(u&&(n>={e}||n<{_bf_ms(YE_SALE["tease_from"])}))u.hidden=true;}})();</script>')
def drawer_html(lang):
    t = T[lang]
    P = pre(lang)
    n_all = len([p for p in live if not is_sold(p)])
    n_new = len([p for p in avail_live if is_new(p)])
    cats = (f'<li><a href="{P}/?cat=new#list" data-cat="new">{NEW_LABEL[lang]}<small>{n_new}</small></a></li>' if n_new else '') + ''.join(f'<li><a href="{P}/?cat={c}#list" data-cat="{c}">{t["cats"][c]}<small>{len([p for p in live if not is_sold(p) and cat_of(p) == c])}</small></a></li>' for c in CATS_PRESENT)
    more = ''.join(f'<li><a href="{h}">{l}</a></li>' for h, l in t['nav'][1:] + ([T_WS_NAV[lang]] if WS_OPEN else []) + [(f'{P}/favorites/', '♡ ' + KX.TX[lang]['fav_title'])])
    return f'''<div class="drawer-bg" id="drawerbg" hidden></div>
<nav class="drawer" id="drawer" aria-label="{t['menu']}" aria-hidden="true">
  <div class="dh"><b>小判鮫</b><button type="button" class="x" id="drawerx">{t['menu_close']}</button></div>
  {drawer_sale(lang)}<h3>{t['menu_cats']}</h3>
  <ul><li><a href="{P}/#list" data-cat="">{t['menu_all']}<small>{n_all}</small></a></li>{cats}</ul>
  <h3>{t['menu_more']}</h3>
  <ul>{more}</ul>
</nav>
<script>
(function(){{
  var b=document.getElementById('menubtn'),d=document.getElementById('drawer'),bg=document.getElementById('drawerbg'),x=document.getElementById('drawerx');
  function open(){{d.classList.add('open');d.setAttribute('aria-hidden','false');bg.hidden=false;b.setAttribute('aria-expanded','true');var a=d.querySelector('a');if(a)a.focus();}}
  function close(){{d.classList.remove('open');d.setAttribute('aria-hidden','true');bg.hidden=true;b.setAttribute('aria-expanded','false');}}
  b.addEventListener('click',function(){{d.classList.contains('open')?close():open();}});
  x.addEventListener('click',function(){{close();b.focus();}}); bg.addEventListener('click',close);
  document.addEventListener('keydown',function(e){{if(e.key==='Escape'&&d.classList.contains('open')){{close();b.focus();}}}});
  document.querySelectorAll('#drawer a[data-cat],header.site .tabs a[data-cat]').forEach(function(a){{a.addEventListener('click',function(e){{
    if(!document.getElementById('grid'))return;
    e.preventDefault();close();
    document.dispatchEvent(new CustomEvent('kz:cat',{{detail:a.dataset.cat||null}}));
    history.replaceState(null,'',a.getAttribute('href'));
    var l=document.getElementById('list');if(l)l.scrollIntoView();
  }});}});
}})();
</script>
'''

def foot(lang, *, partnerships=False):
    t = T[lang]
    P = pre(lang)
    ja = lang == 'ja'
    lic = ('古物商許可：' + SHOP['kobutsu']) if ja else tr(lang, 'Licensed secondhand dealer: Saitama Prefectural Public Safety Commission No. 431080060786')
    hours = HOURS_LINE[lang]
    X = lambda s: tr(lang, s)   # 足した言語（/th/・/zh-tw/）では英語の文を訳す。英語のページではそのまま
    def col(h, links):
        return f'<div class="fcol"><h3>{h}</h3><ul>' + ''.join(f'<li><a href="{u}"' + (' rel="noopener"' if u.startswith('http') else '') + f'>{l}</a></li>' for u, l in links) + '</ul></div>'
    # 2026-10-23 龍さん「一番下に小さいメニューしかない」→ お買い物／読みもの／お店 の3列に分ける
    shop = [(f'{P}/#list', t['menu_all'])] + ([(f'{P}/?cat=new#list', NEW_LABEL[lang])] if any(is_new(p) for p in avail_live) else []) \
         + [(f'{P}/?cat={c}#list', t['cats'][c]) for c in CATS_PRESENT] + [(SHOP['mercari'], 'メルカリShops' if ja else X('Mercari Shops'))]
    read = [('/blog/', 'ブログ' if ja else X('Blog (Japanese)')), ('/guide/' if ja else '/en/guide/', '川越で古着屋を探している方へ' if ja else (X('Kawagoe vintage guide (English)') if I18N.is_extra(lang) else 'Kawagoe vintage guide'))] \
         + ([('/news/', 'お知らせ')] if ja and NEWS else []) \
         + ([('/automation/', '小判鮫サポート（お店の仕組みづくり）')] if ja else []) \
         + [('https://oldpawnnotes.com/', '英語の解説サイト Old Pawn Notes（同じ運営者）' if ja else 'Old Pawn Notes — vintage guides (same owner)')]   # 2026-12-14 龍さん OK：OPN への入り口
    store =[(f'{P}/#store', '場所・営業時間' if ja else X('Address & hours')), (f'{P}/#faq', 'よくある質問' if ja else X('FAQ'))] \
          + ([T_WS_NAV[lang]] if WS_OPEN else []) + [(SHOP['gmaps'], t['gm']), (SHOP['instagram'], 'Instagram')]
    if partnerships:
        label, subject, brief = {
            'ja': ('合同企画・ポップアップのご相談（メール）', '提携のご相談', 'お名前・屋号：\n企画内容（ポップアップ、撮影衣装など）：\nご希望の時期・場所：'),
            'en': ('Collaborations & pop-ups (email)', 'Partnership inquiry', 'Name / brand:\nProposal (pop-up, styling for a shoot, etc.):\nDates and location:'),
            'zh-tw': ('合作與快閃活動洽詢（電子郵件）', '合作洽詢', '姓名或品牌：\n合作內容（快閃活動、拍攝服裝等）：\n預計時間與地點：'),
            'th': ('ติดต่อร่วมงานหรือจัดป๊อปอัปทางอีเมล', 'สอบถามเรื่องการร่วมงาน', 'ชื่อหรือแบรนด์:\nรายละเอียด (เช่น ร้านป๊อปอัป หรือเสื้อผ้าสำหรับถ่ายภาพ):\nวันและสถานที่:'),
        }[lang]
        quote = urllib.parse.quote
        query = 'subject=' + quote('[Kobanzame Web] ' + subject) + '&body=' + quote(brief.replace('\n', '\r\n'))
        store.append((esc('mailto:' + SHOP['email'] + '?' + query), label))
    cols = col('お買い物' if ja else X('Shop'), shop) + col('読みもの' if ja else X('Read'), read) + col('お店' if ja else X('The shop'), store)
    legal = '　・　'.join(f'<a href="{h}">{l}</a>' for h, l in t['legal'])
    return f'''<footer class="site"><div class="wrap">
  <div class="big"><img src="/assets/seal-light-256.png" alt="" width="64" height="64">Kobanzame</div>
  <nav class="fcols" aria-label="{'サイトの案内' if ja else X('Site map')}">{cols}</nav>
  <div class="hair"></div>
  <div>古着屋 小判鮫／{ADDR[lang]}／{hours}<br>
    {lic}<br>
    {legal}
  </div>
</div></footer>
{REVEAL_JS}
{USD_JS if lang == 'en' else ''}
{cart_js(lang)}
</body>
</html>
'''

try:
    import budoux
    _BX = budoux.load_default_japanese_parser()
except Exception:   # 入っていなくてもサイトは作る（改行が少し不自然になるだけ）
    _BX = None
_SKIP = re.compile(r'(<(script|style|title|textarea|code|option)\b.*?</\2>|<[^>]+>|&#?\w+;)', re.S | re.I)
def wbr(html):
    """本文の日本語の文節の切れ目に <wbr> を入れる（タグ・スクリプトの中は触らない）"""
    if _BX is None or '<body' not in html:
        return html
    head, body = html.split('<body', 1)
    parts, pos = [], 0
    for m in _SKIP.finditer(body):
        parts.append(_wbr_text(body[pos:m.start()])); parts.append(m.group(0)); pos = m.end()
    parts.append(_wbr_text(body[pos:]))
    return head + '<body' + ''.join(parts)
def _wbr_text(t):
    if not re.search(r'[ぁ-んァ-ヶ一-龯]', t) or len(t) < 8:
        return t
    return '<wbr>'.join(_BX.parse(t))

_WRITTEN = set()
def write(path, text):
    if path.endswith('.html') and not I18N.is_extra_path(path):   # 日本語の文節の切れ目（budoux）は、足した言語（/th/・/zh-tw/）のページには入れない（漢字の並びを日本語として切ってしまうため）
        text = wbr(text)
    full = os.path.join(ROOT, path.lstrip('/'))
    os.makedirs(os.path.dirname(full), exist_ok=True)
    open(full, 'w', encoding='utf-8').write(text)
    _WRITTEN.add(os.path.normpath(full))   # 2026-11-23 この回に作ったページの記録（作り直されない古いページを見つけるため）

# 2026-10-14 使いやすさの直し（龍さん決定A：デジタル庁デザインシステムの考え方＝押せる広さ44px以上・小さすぎる文字を使わない。見た目は変えない）
A11Y_CSS = """
.menubtn{min-width:44px;min-height:44px;justify-content:center;margin-inline:-8px}
.lang a{min-height:44px;display:inline-flex;align-items:center}
#drawerx,button.ball{min-height:44px}
#myw{min-height:44px}
footer.site a{display:inline-flex;align-items:center;min-height:44px}
.finder button.clear{min-height:44px;padding-inline:8px}
label.chk{display:inline-flex;align-items:center;gap:8px;min-height:44px;cursor:pointer}
label.chk input{width:20px;height:20px}
.util{font-size:13px}
footer.site{font-size:13px}
.drawer h3,.days .today,.tag,.card .pr small,.catrow button small{font-size:12px}
@media(max-width:639px){.tile .tt i{font-size:12px;padding:8px 14px}}
"""
# 2026-10-21 お知らせ欄（トップの営業日の下・/news/）。見出しは既存の .sec-head h2 と同じ見た目にそろえる
# 2026-10-23 メニューを分かりやすく（スマホの文字タブ・3列のフッター・トップのブログ欄・ブログ一覧の見出し・WSの準備中）
NAV_CSS = """
header.site .tabs{display:none}
@media(max-width:760px){
  header.site .tabs{display:flex;border-top:1px solid var(--line)}
  header.site .tabs a{flex:1;display:flex;align-items:center;justify-content:center;min-height:44px;font-family:var(--gothic);font-size:13px;letter-spacing:.12em;color:var(--kinari);text-decoration:none}
  header.site .tabs a[aria-current="page"]{box-shadow:inset 0 -2px 0 var(--kin)}
  [id]{scroll-margin-top:calc(var(--hh,112px) + 56px)}
}
/* 今いる場所（パンくず）をヘッダーの下に貼りつける。ジャンルを押すとその一覧に戻れる */
.crumb{position:sticky;top:var(--hh,68px);z-index:15;background:var(--sumi);box-shadow:0 0 0 100vmax var(--sumi);clip-path:inset(0 -100vmax);padding-block:10px;align-items:center}
.crumb>span:last-child{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0;flex:1}
.crumb{flex-wrap:nowrap}
.crumb a{min-height:32px;display:inline-flex;align-items:center;white-space:nowrap}
.herebar{position:sticky;top:var(--hh,68px);z-index:15;display:flex;gap:8px;align-items:center;justify-content:space-between;background:var(--sumi);box-shadow:0 0 0 100vmax var(--sumi);clip-path:inset(0 -100vmax);padding-block:8px;border-bottom:1px solid var(--line)}
.herebar[hidden]{display:none}
.herebar button{font:inherit;font-size:13px;background:none;border:0;color:var(--kinari);min-height:40px;cursor:pointer;padding:0 4px}
.herebar .back{border:1px solid var(--line);padding:0 12px;white-space:nowrap}
/* トースト（画面の下に少しだけ出る短いお知らせ） */
.toast{position:fixed;left:50%;bottom:24px;transform:translate(-50%,16px);background:var(--kinari);color:var(--sumi);font-size:13px;padding:10px 18px;border-radius:999px;opacity:0;pointer-events:none;transition:opacity .25s,transform .25s;z-index:50;max-width:calc(100% - 32px);text-align:center}
.toast.on{opacity:1;transform:translate(-50%,0)}
/* S-1129-01a：スマホの商品ページは下に固定の購入バーがあり、「カートに入れました」がバーの「購入する」に重なっていた。バーの上に出す */
@media(max-width:760px){.toast{bottom:calc(88px + env(safe-area-inset-bottom,0px))}}
/* スケルトン（写真が読み込まれるまで、灰色の枠を光らせる） */
@keyframes kzsk{0%{background-position:100% 0}100%{background-position:-100% 0}}
.ph:not(.ld),.tile:not(.ld),.blog-card-img:not(.ld){background:linear-gradient(90deg,#e7e0d4 25%,#f2ede4 50%,#e7e0d4 75%);background-size:200% 100%;animation:kzsk 1.3s linear infinite}
.blog-card-img{min-height:200px;background:var(--susu)}
@media(prefers-reduced-motion:reduce){.ph,.tile,.blog-card-img{animation:none!important}}
footer.site .fcols{display:grid;gap:24px 32px;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));margin:8px 0 4px}
footer.site .fcols h3{font-family:var(--gothic);font-size:12px;font-weight:500;letter-spacing:.16em;color:#fff;margin:0 0 6px}
footer.site .fcols ul{list-style:none;margin:0;padding:0}
footer.site .fcols li a{display:inline-flex;align-items:center;min-height:32px;font-size:13px;text-decoration:none}
footer.site .fcols li a:hover{text-decoration:underline}
.blogtop .sec-head .more{font-size:13px;color:var(--kin);min-height:44px;display:inline-flex;align-items:center}
.blog-grid-3{margin-top:8px}
@media(min-width:900px){.blog-grid-3{grid-template-columns:repeat(3,1fr)}}
.blog-card-body h3{font-size:1rem;line-height:1.5;margin:.3em 0 0;color:var(--kinari)}
.blog-main .sec-head h1{font-family:var(--gothic);font-weight:500;font-size:22px;line-height:1;letter-spacing:.16em;text-transform:uppercase}
.blog-main .sec-head h1 small{display:block;font-family:var(--mincho);font-size:14px;margin-top:10px;color:var(--usu);letter-spacing:.06em;text-transform:none}
/* ブログのタグが、商品カードの「1点限り」の位置指定を受けて画面の右上に浮いていたのを直す */
.blog-card-tags .tag,.blog-tags .tag{position:static;inset:auto;transform:none}
/* 2026-10-23 龍さん「横にスクロールする商品の列が上下にも少し動いて、縦のスクロールが引っかかる」→ 列の中は縦に動かさない */
@media(max-width:899px){.brow,.gal{overflow-y:hidden;overscroll-behavior-x:contain}}
.jhead h1{font-family:var(--gothic);font-weight:500;font-size:22px;line-height:1;letter-spacing:.16em;text-transform:uppercase}
.jhead h1 small{display:block;font-family:var(--mincho);font-size:14px;margin-top:10px;color:var(--usu);letter-spacing:.06em;text-transform:none}
.toblog{margin-top:20px}.toblog a{color:var(--kin);min-height:44px;display:inline-flex;align-items:center}
.ws-off{margin-top:12px;padding:12px 14px;border:1px dashed var(--line);color:var(--usu);font-size:14px}
.ws .ws-early{margin:6px 0 2px;color:var(--kin);font-size:14px;line-height:1.7}
"""

NEWS_CSS = """
.news .sec-head{margin-top:32px}
.news .sec-head h1{font-family:var(--gothic);font-weight:500;font-size:22px;line-height:1;letter-spacing:.16em;text-transform:uppercase}
.news .sec-head h1 small{display:block;font-family:var(--mincho);font-size:14px;margin-top:10px;color:var(--usu);letter-spacing:.06em;text-transform:none}
.news .sec-head .more{font-size:13px;color:var(--kin);min-height:44px;display:inline-flex;align-items:center}
.newslist{list-style:none;margin:0 0 8px;padding:0;border-top:1px solid var(--kin)}
.newslist li{display:grid;grid-template-columns:minmax(0,1fr);gap:4px;padding:14px 0;border-bottom:1px solid var(--line);font-size:14px;line-height:1.8}
@media(min-width:640px){.newslist li{grid-template-columns:7.5em minmax(0,1fr);gap:16px}}
.newslist time{font-family:var(--roman);font-size:13px;letter-spacing:.08em;color:var(--usu)}
.newslist p{margin:0;overflow-wrap:anywhere}
.newsnone{font-size:14px;color:var(--usu);padding:14px 0}
.util .nb b{font-weight:600}
.newtag{position:absolute;right:6px;top:6px;background:var(--kin);color:#fff;font-family:var(--gothic);font-size:10.5px;font-weight:600;letter-spacing:.08em;padding:3px 6px}
"""
# ブログのCSSを先に読み込む（build_blog.py は ROOT, BASE 等を参照するので、ここで import できる）
from build_blog import BLOG_CSS
# 2026-10-31 龍さん要望：商品写真をクリック（タップ）すると大きく開き、もう一度押すとズーム（Amazonのような見え方）
ZOOM_CSS = """
.gal img{cursor:zoom-in}
.lb{position:fixed;inset:0;z-index:1000;background:#120A07;display:flex;align-items:center;justify-content:center;touch-action:none}
.lb[hidden]{display:none}
.lb .lbv{width:100%;height:100%;overflow:hidden;display:flex;align-items:center;justify-content:center}
.lb .lbv img{max-width:100%;max-height:100%;object-fit:contain;cursor:zoom-in;transition:transform .25s ease;user-select:none;-webkit-user-select:none;-webkit-user-drag:none;-webkit-touch-callout:none}
.lb.zoom .lbv img{cursor:zoom-out}
.lb.pan .lbv img{transition:none}
.lb.single .lbp,.lb.single .lbn{display:none}
.lb button{position:absolute;background:rgba(255,255,255,.92);color:#000000;border:0;width:48px;height:48px;font-size:22px;line-height:48px;cursor:pointer;font-family:var(--gothic)}
.lb .lbx{top:12px;right:12px}
.lb .lbp{left:12px;top:50%;transform:translateY(-50%)}
.lb .lbn{right:12px;top:50%;transform:translateY(-50%)}
.lb .lbc{position:absolute;left:12px;top:12px;line-height:24px;color:#FFFFFF;font-size:13px;font-variant-numeric:tabular-nums;background:rgba(0,0,0,.6);padding:4px 12px}
.lb .lbh{position:absolute;left:50%;bottom:16px;transform:translateX(-50%);color:#FFFFFF;font-size:12px;opacity:.8;white-space:nowrap}
.lb.zoom .lbh,.lb.zoom .lbp,.lb.zoom .lbn{display:none}
@media(max-width:640px){.lb .lbp,.lb .lbn{display:none}}
"""
import site_extras as KX   # 2026-10-31 お気に入り＋比較・店頭で見たい・手持ちの服と比べる（中身は tools/site_extras.py）
KX.TR = tr   # 2026-12-05 足した言語（/th/・/zh-tw/）で、site_extras の中の英語の文も訳す
write('/assets/site.css', CSS.strip() + '\n' + A11Y_CSS.strip() + '\n' + NEWS_CSS.strip() + '\n' + BLOG_CSS.strip() + '\n' + NAV_CSS.strip() + '\n' + ZOOM_CSS.strip() + '\n' + KX.EXTRAS_CSS.strip() + '\n' + I18N.EXTRA_CSS)

# 2026-10-23 龍さん決定：トップにブログの新着3本を写真つきで出す（日本語だけ。ブログは日本語のみのため）
def blog_top_html(lang, n=3):
    if lang != 'ja':
        return ''
    try:
        from build_blog import load_posts, cover_src
    except Exception:
        return ''
    posts = [p for p in load_posts() if not p.get('_draft')]
    posts.sort(key=lambda p: (p['date'], p['slug']), reverse=True)
    if not posts:
        return ''
    def _cover_tag(p):   # ブログ一覧のカバーも軽いWebPに（2026-11-15 重い件の直し）
        u, bw, bh = card_image(cover_src(p))
        dim = f' width="{bw}" height="{bh}"' if bw else ''
        return f'<img src="{esc(u)}" alt="" loading="lazy" decoding="async"{dim}>'
    cards = ''.join(f'''<a href="/blog/{p['slug']}/" class="blog-card"><div class="blog-card-img">{_cover_tag(p)}</div>'''
                    f'''<div class="blog-card-body"><time datetime="{p['date']}">{p['date'].replace('-', '.')}</time><h3>{esc(p['title'])}</h3></div></a>''' for p in posts[:n])
    return f'''    <section class="blogtop" aria-labelledby="blog-h">
      <div class="sec-head"><h2 id="blog-h">Blog<small>ブログ</small></h2><a class="more" href="/blog/">すべて見る</a></div>
      <div class="blog-grid blog-grid-3">{cards}</div>
    </section>
'''

# ---------- 一覧 ----------
# 2026-10-21 龍さん「新着が一番上に出てこない」：一覧（全部・絞り込み・ジャーナル）を公開日の新しい順に。
# 2026-12-16 龍さん「リング・カバン・ネックレスが交互に並んでいる」：同じ日は、カテゴリ（種類）ごとにまとめて、同じ種類の中は品番順に。
BLOG_SLUGS = {os.path.splitext(os.path.basename(f))[0] for f in glob.glob(os.path.join(ROOT, 'data/blog/posts/*.json'))}
live = sorted(sorted([p for p in products if release(p) == 'live'], key=lambda p: (str(p.get('category', '')), str(p.get('sku', '')))), key=lambda p: str(p.get('published_date', '')), reverse=True)   # 2回に分けて並べる＝公開日の新しい順のまま、同じ日の中は種類→品番（Python の並べ替えは同じ値の順を崩さない）
avail_live = [p for p in live if not is_sold(p)]
# 2026-12-02 S-1201-03：売れた商品の扱い（tools/sold_policy.py）。売れた日は data/sold_dates.json（ビルドが初めて sold を見た日を記録＝次の自動再生成のコミットに入る）。
#   売れてから30日は一覧に SOLD のまま残す（1ページの30%まで・在庫ありの後ろ）。過ぎた物は /sold/ に移す（商品ページはそのまま・SoldOut）
import sold_policy
SOLD_DATES, _sold_changed = sold_policy.stamp_new_sold(live, sold_policy.load_dates(ROOT), TODAY)
if _sold_changed:
    sold_policy.save_dates(ROOT, SOLD_DATES)
recent_sold, old_sold = sold_policy.partition(live, SOLD_DATES, TODAY)
# 2026-12-14 着用画像（ai_wear_）の掲載台帳（tools/ai_wear_ledger.py）。着画が購入ボタンに効いたかを後で数字で見るため、「初めて載った日」を data/ai_wear_ledger.json に足していく
#   （台帳に無い品番×ファイルだけをその日の日付で足す。既存の行は書き換えない・消さない。次の自動再生成のコミットに入る）
import ai_wear_ledger
ai_wear_ledger.update(ROOT, live, TODAY)
list_live = sold_policy.listing(avail_live, recent_sold)

def sold_link_html(lang):
    """2026-12-04 Codex P2：一覧から /sold/（売れて30日を過ぎた商品）へ進めるリンク。/sold/ は日本語だけなので日本語の一覧にだけ出す。1点も無ければ出さない"""
    return sold_policy.sold_link(lang, len(old_sold))

_prices = sorted(site_price(p) for p in avail_live) or [0]
PRICE_RANGE = f'¥{_prices[0]:,}〜¥{_prices[-1]:,}'
CATS_PRESENT = [c for c in ['outer', 'tops', 'bottoms', 'dress', 'shoes', 'acc', 'other'] if any(cat_of(p) == c for p in live)]

def alt_img(p):
    """2枚目の写真（PCでカーソルを乗せた時だけ見える）。マネキン画像は使わない"""
    ims = [u for u in p.get('images', [])[1:] if u not in ((p.get('photo_v2') or {}).get('mannequin_url'), (p.get('ai_wear') or {}).get('url'))]   # 2026-11-28 AIの着用画像も使わない
    if not (ims and not is_sold(p)):
        return ''
    url, aw, ah = card_image(ims[0].replace("/large/", "/medium/"))   # ローカルは軽いWebP、リモートは /medium
    dim = f' width="{aw}" height="{ah}"' if aw else ''
    return f'<img class="alt" src="{esc(url)}" alt="" loading="lazy" aria-hidden="true"{dim}>'

NEW_DAYS = 6   # 2026-10-22 龍さん：水曜の公開から次の水曜の公開の前日まで「NEW」を付ける（毎週水曜に作り直されるので、先週分は自然に外れる）

def is_new(p):
    try:
        d = datetime.date.fromisoformat(str(p.get('published_date', ''))[:10])
        return (datetime.date.fromisoformat(TODAY) - d).days <= NEW_DAYS
    except ValueError:
        return False

JP_CHAR_RE = re.compile(r'[ぁ-んァ-ヶ一-龯]')   # ひらがな・カタカナ・漢字（日本語の名前かどうかの判定）
def disp_name(p, lang):
    """商品の名前として画面に出す文字。日本語ページで product_name に日本語が1文字も無く（K11265 の "Leather Utility Vest" など）、
    日本語の題名（title）がある品は、title を出す（2026-11-23 外のレビュー）。英語ページと、ふつうの品は今までどおり product_name。"""
    n = loc(p, 'product_name', lang)
    if lang == 'ja' and not JP_CHAR_RE.search(n or ''):
        t = p.get('title') or ''
        if JP_CHAR_RE.search(t):
            return t
    return n

def card_html(p, lang, lazy=True, findable=False):
    t = T[lang]
    w = body_width(p)
    sold = is_sold(p)
    lz = ' loading="lazy"' if lazy else ''
    tag = ''   # 2026-12-12 龍さん：「1点限り」の札は出さない（今後も。古着はもともと一点物なので言わなくてよい）
    if not sold and is_new(p):   # 2026-10-22 龍さん：新着が分かるように（公開から NEW_DAYS 日以内）
        tag += '<span class="newtag">NEW</span>'
    wv = '' if w is None else f'{w:g}'
    _cturl, _ctw, _cth = card_image(thumb_src(p))   # 一覧カードは軽いWebP（ローカル）／メルカリ /medium（リモート）
    _ctdim = f' width="{_ctw}" height="{_cth}"' if _ctw else ''
    return (f'<a class="card{" sold" if sold else ""}" href="{pre(lang)}/journal/{p["slug"]}/" data-sku="{esc(p.get("sku", ""))}" data-cat="{cat_of(p)}" data-new="{1 if (not sold and is_new(p)) else 0}" data-w="{wv}" data-sold="{1 if sold else 0}"' + (f' data-p="{site_price(p)}" data-q="{esc(search_text(p))}"' if findable else '') + '>'
            f'<div class="ph"><img src="{esc(_cturl)}" alt="{esc(disp_name(p, lang))}"{lz}{_ctdim}>{alt_img(p)}{tag}{'' if sold else ye_badge(lang, p.get("sku", ""))}</div>'
            f'<div class="brand">{esc(brand_disp(p, lang))}</div><div class="nm">{esc(disp_name(p, lang))}</div>'
            + (f'<div class="sz">{T[lang]["width"].format(w=wv)}</div>' if (wv and not sold) else '') +   # 2026-11-03 一覧で身幅が分かるように
            f'<span class="fit" hidden></span>'
            f'<div class="pr">{money(site_price(p), lang)}<small>{t["tax"]}</small>{usd_span(site_price(p), lang)}{bf_pill(lang, p.get("sku", ""))}</div></a>')

import urllib.parse
# 2026-11-03 法務の目（v0 §7）：輸出に許可が要る恐れのある素材は、英語ページで海外発送の見積を出さない
NO_EXPORT_RE = re.compile(r'(パイソン|python|蛇革|ヘビ革|スネーク|snake|クロコ|croc|ワニ革|alligator|リザード|lizard|オーストリッチ|ostrich|珊瑚|サンゴ|コーラル|coral|べっ甲|鼈甲|tortoise|象牙|ivory)', re.I)
# 2026-11-03 龍さん「状態A・サイズ…のように、項目名つきで分かりやすく」：価格の下に「商品情報」の表
COND_MEAN = {'A': '目立つ傷・汚れなし', 'B': '使用感・小さな傷あり', 'C': '目立つ傷・汚れあり'}
INFO_KEYS = {
    'ja': [('ブランド', 'ブランド'), ('サイズ', 'サイズ'), ('状態', '状態'), ('素材', '素材'), ('色', '色'), ('年代・生産', '年代'), ('年代', '年代'), ('原産国', '生産国')],
    'en': [('Brand', 'Brand'), ('Size', 'Size'), ('Condition', 'Condition'), ('Materials', 'Materials'), ('Colour', 'Colour'), ('Era', 'Era'), ('Made', 'Made')],
}

def info_rows(p, lang):
    spec = {k: v for k, v in loc(p, 'spec', lang)}
    rows = [('商品名' if lang == 'ja' else tr(lang, 'Item'), disp_name(p, lang))]
    seen = set()
    for key, label in INFO_KEYS[lang if has_tr(p, lang) else 'en']:   # 足した言語で訳がまだ無い商品は、仕様表が英語なので英語の項目名で読む
        v = str(spec.get(key, '')).strip()
        if not v or label in seen:
            continue
        if lang == 'ja' and key == '状態':
            m = re.match(r'^([ABC])[：:]\s*(.*)$', v)
            if m:
                rest = m.group(2).strip()
                v = f'{m.group(1)}（{COND_MEAN[m.group(1)]}）' + ('' if (not rest or rest.startswith('写真')) else f'　{rest}')
        rows.append((label, v))
        seen.add(label)
    for f in PFAQ.get(p['sku'], []):   # 聞かれて答えた寸法などを表にも出す
        s = f.get('spec' if lang == 'ja' else 'spec_en')   # 足した言語は英語の答え（商品ごとの Q&A の訳はまだ無い）
        if s and len(s) == 2:
            rows.append((s[0], s[1]))
    return rows

# 2026-11-03 龍さん決定A：全商品に共通のよくある質問（短く）。商品ごとの Q&A（PFAQ）があれば先に出す
COMMON_FAQ = {
    'ja': [('サイズはどう測っていますか？', '平置きで測っています。お手持ちの服を同じように平置きして比べると、サイズ感が分かりやすいかと思います。'),   # 2026-11-04 龍さんの文
           ('送料はかかりますか？', '表示の価格は送料込みです。追加の料金はかかりません。'),
           ('いつ届きますか？', '決済の確認後3日以内に、川越の店から発送します（月曜定休を除く）。'),
           ('お店で見ることはできますか？', 'オンラインに在庫がある商品は、店頭でもご覧になることができます。確実にご覧になりたい場合や、いらっしゃる時にご覧になりたい場合は、一度ご連絡ください。'),   # 2026-11-05 龍さんの文
           ('ほかに聞きたいことがあるときは？', 'InstagramのDM、またはメールでのお問い合わせをお待ちしております。')],   # 2026-11-04 龍さんの文
    'en': [('How do you measure?', 'Laid flat. Compare with a piece you own, laid flat the same way.'),
           ('Is shipping included?', 'Within Japan, yes. Outside Japan, ask for a shipping quote. Overseas delivery can take 1–2 weeks, and import duties and taxes are paid by the recipient on delivery.'),
           ('Can I see it in the shop?', 'Items in stock online can also be seen in the shop. If you want to be sure, or want to see it when you visit, please contact us first.'),
           ('Other questions?', 'Please send us an Instagram DM or an email.')],
}

# ---------- Old Pawn Notes の解説記事へのリンク（2026-12-07 チャッピー P-1207-08）----------
# OPN（同じ運営者の英語の解説サイト）で、その品番の実物を使って書いた記事がある商品だけに出す。表は data/opn_links.json。
_OPN_FILE = os.path.join(ROOT, 'data', 'opn_links.json')
try:
    OPN_LINKS = json.load(open(_OPN_FILE, encoding='utf-8')).get('links', {})
except FileNotFoundError:
    OPN_LINKS = {}
except Exception as _e:
    # 読めないときもサイトは作るが、解説記事のリンクが全部消えるので必ず知らせる（Codex P1）
    print(f'[opn] 注意：{_OPN_FILE} が読めないため、商品ページの解説記事リンクを出しません：{_e!r}')
    OPN_LINKS = {}
def _opn_title(t):
    # 記事名の中の「1981」のような1年単位の年は、このサイトの決まり（10年単位）に合わせて「1980s」と出す（Codex P1）
    return re.sub(r'\b(19|20)(\d)\d\b', lambda m: m.group(1) + m.group(2) + '0s', str(t))
# 2026-12-14 龍さん OK：同じ品番の記事が無い英語の商品ページには、品の種類で合う記事を1本だけ出す。表は data/opn_topic_links.json（上から順に最初に当たった1本）。
_OPN_TOPIC_FILE = os.path.join(ROOT, 'data', 'opn_topic_links.json')
try:
    OPN_TOPICS = json.load(open(_OPN_TOPIC_FILE, encoding='utf-8')).get('rules', [])
except FileNotFoundError:
    OPN_TOPICS = []
except Exception as _e:
    print(f'[opn] 注意：{_OPN_TOPIC_FILE} が読めないため、種類で選ぶ解説記事リンクを出しません：{_e!r}')
    OPN_TOPICS = []
def opn_topic(p):
    """品の種類で合う OPN の記事（純粋関数・テスト対象）。売れた品・当たらない品は None。"""
    if p.get('status') != 'available':
        return None
    text = json.dumps([p.get('title'), p.get('product_name'), p.get('brand'), p.get('material'), p.get('spec')], ensure_ascii=False)
    for r in OPN_TOPICS:
        if re.search(r['match'], text, re.I) and not (r.get('unless') and re.search(r['unless'], text, re.I)):
            return {'slug': r['slug'], 'title': r['title']}
    return None
# 英語トップの「Read before you buy」（表示のあった記事を3本まで）
OPN_TOP = [('japanese-silver-hallmarks', 'Japanese silver marks: what SV925, SV950 and 純銀 mean'),
           ('old-uniqlo-tags', 'Old Uniqlo tags: dating a Uniqlo piece by its neck tag'),
           ('reading-us-military-clothing-labels', 'Reading a US military clothing label')]
def opn_top_html(lang):
    if lang != 'en':
        return ''
    lis = ''.join(f'<li><a href="https://oldpawnnotes.com/{s}/" rel="noopener">{esc(t)}</a></li>' for s, t in OPN_TOP)
    return (f'<section class="opntop" aria-label="Read before you buy"><div class="wrap"><h2>Read before you buy</h2>'
            f'<ul class="opn">{lis}</ul><p class="ship">Old Pawn Notes is run by the same people as this shop.</p></div></section>')

def opn_html(p, lang):
    arts = OPN_LINKS.get(str(p.get('sku', '')).upper(), [])[:2]
    if not arts and lang == 'en':
        t = opn_topic(p)
        arts = [t] if t else []
    if not arts:
        return ''
    head_t = 'この品を使った解説記事（英語・同じ運営者の Old Pawn Notes）' if lang == 'ja' else 'Read more about this piece (Old Pawn Notes — same owner)'
    lis = ''.join(f'<li><a href="https://oldpawnnotes.com/{esc(a["slug"])}/" rel="noopener">{esc(_opn_title(a["title"]))}</a></li>' for a in arts)
    return f'<details><summary>{head_t}</summary><ul class="opn">{lis}</ul></details>'

def pfaq_html(p, lang):
    own = [((f.get('q_en') or f['q']) if lang != 'ja' else f['q'], (f.get('a_en') or f['a']) if lang != 'ja' else f['a']) for f in PFAQ.get(p['sku'], [])]   # 足した言語は英語の Q&A（訳はまだ無い）
    items = own + COMMON_FAQ[lang]
    def answer(a, i):
        if i == len(items) - 1 and lang == 'ja':
            return (f'<a href="mailto:{esc(SHOP["email"])}">メール</a>でのお問い合わせをお待ちしております。'
                    f'<a href="{esc(SHOP["instagram"])}" rel="noopener">InstagramのDM</a>からもご連絡いただけます。')
        if i == len(items) - 1 and lang == 'en':
            return (f'Please contact us by <a href="mailto:{esc(SHOP["email"])}">email</a>. '
                    f'You can also send us an <a href="{esc(SHOP["instagram"])}" rel="noopener">Instagram DM</a>.')
        return wrap_ship(esc(a))
    body = ''.join(f'<dt>{esc(q)}</dt><dd>{answer(a, i)}</dd>' for i, (q, a) in enumerate(items))
    return f'<details{" open" if own else ""}><summary>{"よくある質問" if lang == "ja" else tr(lang, "Questions")}</summary><dl class="pfaq">{body}</dl></details>'

import arrival_notice
NEWTOP_N = 6   # 2026-11-03 龍さん決定A：トップの1画面目に今週の新着の実物（写真・値段・身幅）

def newtop_html(lang):
    """トップ最上段：新しい順の売り物6点。新着（NEW_DAYS 以内）が少なければ新しい順で足す。"""
    P = pre(lang)
    ps = sorted(avail_live, key=lambda p: p.get('published_date', ''), reverse=True)[:NEWTOP_N]
    if not ps:
        return ''
    ja = lang == 'ja'
    cards = ''.join(card_html(p, lang, lazy=(i >= 2)) for i, p in enumerate(ps))
    return (f'<section class="newtop" aria-label="{"今週の新着" if ja else tr(lang, "New this week")}"><div class="wrap">'
            f'<div class="bhead"><h2>NEW ARRIVAL<small>{"毎週水曜20時に新着" if ja else tr(lang, "New pieces every Wednesday, 8 pm JST")}</small></h2>'
            f'<a class="ball" href="{P}/?cat=new#list">{"新着をすべて見る" if ja else tr(lang, "See all new")}</a></div>'
            f'{arrival_notice.html(lang, arrival_notice.latest_date(avail_live))}'   # 2026-12-04 C-1123-01：入荷の無い水曜だけ1行出す（tools/arrival_notice.py）
            f'<div class="grid">{cards}</div></div></section>')

def tiles_html(lang):
    """トップ最上段の写真タイル（カテゴリごとに新しい順の1枚目）。写真が主役・文字は最小限。"""
    P = pre(lang)
    out = []
    for c in CATS_PRESENT:
        ps = [p for p in avail_live if cat_of(p) == c]
        if not ps:
            continue
        ps = sorted(ps, key=lambda p: p.get('published_date', ''), reverse=True)
        img, _tw, _th = card_image(thumb_src(ps[0]))
        _tdim = f' width="{_tw}" height="{_th}"' if _tw else ''
        lab = CAT_EN[c].upper()
        out.append(f'<a class="tile" href="{P}/?cat={c}#list" data-cat="{c}"><img src="{esc(img)}" alt="{esc(T[lang]["cats"][c])}"{_tdim}'
                   + (' fetchpriority="high"' if not out else ' loading="lazy"') + f'><span class="tt"><b>{lab} - NEW ARRIVAL</b><i>SHOP NOW</i></span></a>')
    return ''.join(out[:6])

BLOCK_MAX = 8   # 1ジャンルのブロックに出す点数（新しい順）

def blocks_html(lang):
    """2026-10-09 トップの一覧をジャンルごとのブロックに分ける（絞り込み・身幅・SOLD表示を使った時は、今までどおり全部の一覧に切り替わる）"""
    t = T[lang]
    out = []
    news = [p for p in avail_live if is_new(p)]   # 2026-10-22 龍さん：トップのジャンル別の一番上に「新着」のブロック
    if news:
        cards = ''.join(card_html(p, lang) for p in news[:BLOCK_MAX])
        out.append(f'<section class="block" data-cat="new"><div class="bhead"><h3>NEW ARRIVAL<small>{NEW_LABEL[lang]}</small></h3>'
                   f'<button type="button" class="ball" data-filter="new">{t["see_all"]}<span>{len(news)}{t["unit"]}</span></button></div>'
                   f'<div class="brow">{cards}</div></section>')
    for c in CATS_PRESENT:
        ps = sorted([p for p in avail_live if cat_of(p) == c], key=lambda p: p.get('published_date', ''), reverse=True)
        if not ps:
            continue
        cards = ''.join(card_html(p, lang) for p in ps[:BLOCK_MAX])
        out.append(f'<section class="block" data-cat="{c}"><div class="bhead"><h3>{CAT_EN[c].upper()}<small>{t["cats"][c]}</small></h3>'
                   f'<button type="button" class="ball" data-filter="{c}">{t["see_all"]}<span>{len(ps)}{t["unit"]}</span></button></div>'
                   f'<div class="brow">{cards}</div></section>')
    return '\n'.join(out)

NEW_LABEL = {'ja': '新着', 'en': 'New in'}   # 2026-10-22 龍さん「NEWだけを見る欄がない」

def catrow(lang):
    t = T[lang]
    new = (f'<button type="button" data-filter="new" aria-pressed="false">{NEW_LABEL[lang]}<small>NEW</small></button>'
           if any(is_new(p) for p in avail_live) else '')
    return new + ''.join(f'<button type="button" data-filter="{c}" aria-pressed="false">{t["cats"][c]}<small>{CAT_EN[c]}</small></button>' for c in CATS_PRESENT)

def finder(lang):
    t = T[lang]
    return f'''<div class="finder">
  <div class="frow"><label for="kw">{t['kw_l']}</label><input type="search" id="kw" maxlength="40" autocomplete="off" placeholder="{esc(t['kw_ph'])}"></div>
  <span class="fgrp"><label for="pr">{t['pr_l']}</label><select id="pr"><option value="">{t['pr_all']}</option>{''.join(f'<option value="{i}">{b}</option>' for i, b in enumerate(t['pr_bands']))}</select></span>
  <label for="myw">{t['finder_l']}</label>
  <input type="number" id="myw" inputmode="decimal" min="30" max="90" step="0.5" placeholder="55">
  <span>{t['finder_u']}</span>
  <label class="chk"><input type="checkbox" id="showsold"> {t['finder_sold']}</label>
  <button type="button" class="clear" id="clear">{t['finder_clear']}</button>
  <span class="hint">{t['finder_hint']}</span>
</div>'''

def list_js(lang):
    t = T[lang]
    msg = json.dumps({'empty_w': t['empty_w'], 'empty': t['empty'], 'fit': t['fit'], 'same': t['same'], 'unit': t['unit'], 'count_unit': t['count_unit'],
                      'labels': dict(t['cats'], new=NEW_LABEL[lang]), 'here': 'いま見ているのは' if lang == 'ja' else tr(lang, 'Showing'),
                      'shown': '{c}を表示（{n}）' if lang == 'ja' else tr(lang, 'Showing {c} ({n})'), 'all': 'すべての商品を表示' if lang == 'ja' else tr(lang, 'Showing all items'), 'bands': PRICE_BANDS}, ensure_ascii=False)
    return '''<script>
(function(){
  var M=''' + msg + ''';
  var filter=null, grid=document.getElementById('grid'); if(!grid) return;
  var kw=document.getElementById('kw'), pr=document.getElementById('pr'), myw=document.getElementById('myw'), showsold=document.getElementById('showsold'), cnt=document.getElementById('count'), blocks=document.getElementById('blocks');
  var empty=document.createElement('div'); empty.className='empty'; empty.hidden=true; grid.appendChild(empty);
  function apply(){
    var my=parseFloat(myw.value), n=0, na=0;
    var words=(kw?kw.value:'').normalize('NFKC').toLowerCase().replace(/['’`]/g,'').split(/\\s+/).filter(Boolean), band=(pr&&pr.value!=='')?M.bands[+pr.value]:null;
    var plain=!filter&&isNaN(my)&&!showsold.checked&&!words.length&&!band;   // 何も絞っていない時はジャンルごとのブロックを見せる
    if(blocks){blocks.hidden=!plain; grid.hidden=plain;}
    grid.querySelectorAll('.card').forEach(function(c){
      var notsold=c.dataset.sold!=='1';
      var ok=(!filter||(filter==='new'?c.dataset.new==='1':c.dataset.cat===filter));
      var w=c.dataset.w===''?null:parseFloat(c.dataset.w), fit=c.querySelector('.fit');
      if(!isNaN(my)) ok=ok&&w!==null&&Math.abs(w-my)<=3;
      if(words.length){var q=c.dataset.q||''; ok=ok&&words.every(function(x){return q.indexOf(x)>=0;});}
      if(band){var pv=parseInt(c.dataset.p,10)||0; ok=ok&&pv>=band[0]&&pv<band[1];}
      if(!isNaN(my)&&w!==null){var d=w-my; fit.textContent=M.fit.replace('{w}',w).replace('{d}',d===0?M.same:(d>0?'+':'')+d.toFixed(1)+'cm'); fit.hidden=false;} else fit.hidden=true;
      if(ok&&notsold) na++;
      var vis=ok&&(showsold.checked||notsold);
      c.hidden=!vis; if(vis) n++;
    });
    empty.hidden=n>0;
    empty.textContent=!isNaN(my)?M.empty_w.replace('{w}',my):M.empty;
    if(cnt) cnt.textContent=na+M.count_unit;
    document.querySelectorAll('.catrow button').forEach(function(b){b.setAttribute('aria-pressed',String(b.dataset.filter===filter));});
    var hb=document.getElementById('herebar');
    if(hb){hb.hidden=!filter; if(filter) document.getElementById('herego').innerHTML=M.here+' <b>'+(M.labels[filter]||filter)+'</b>（'+n+M.unit+'）';}
    return n;
  }
  function tell(){var n=apply(); if(window.kzToast) kzToast(filter?M.shown.replace('{c}',M.labels[filter]||filter).replace('{n}',n+M.unit):M.all);}
  var hg=document.getElementById('herego'); if(hg) hg.addEventListener('click',function(){var l=document.getElementById('list');if(l)l.scrollIntoView({behavior:'smooth'});});
  var hbk=document.getElementById('hereback'); if(hbk) hbk.addEventListener('click',function(){filter=null;tell();history.replaceState(null,'',location.pathname+'#list');});
  document.querySelectorAll('.catrow button').forEach(function(b){b.addEventListener('click',function(){filter=(filter===b.dataset.filter?null:b.dataset.filter);tell();});});
  document.querySelectorAll('.ball').forEach(function(b){b.addEventListener('click',function(){filter=b.dataset.filter;tell();var l=document.getElementById('list');if(l)l.scrollIntoView({behavior:'smooth'});});});
  var q=(location.search.match(/[?&]cat=([a-z]+)/)||[])[1]; if(q&&document.querySelector('.catrow button[data-filter="'+q+'"]')) filter=q;
  document.addEventListener('kz:cat',function(e){filter=e.detail||null;tell();});
  myw.addEventListener('input',apply); showsold.addEventListener('change',apply); if(kw) kw.addEventListener('input',apply); if(pr) pr.addEventListener('change',apply);
  document.getElementById('clear').addEventListener('click',function(){myw.value='';if(kw)kw.value='';if(pr)pr.value='';showsold.checked=false;filter=null;apply();});
  apply();
  var td=document.getElementById('today');
  if(td){
    // Date-only opening-day status, based on JST regardless of the visitor's time zone.
    var j=new Date(Date.now()+324e5),dw=j.getUTCDay(),ymd=j.toISOString().slice(0,10),hol='''+json.dumps(HOLIDAY_MONDAYS)+''';
    var closedSpecial=ymd>='2026-12-28'&&ymd<='2026-12-31',openSpecial=ymd>='2027-01-01'&&ymd<='2027-01-03';
    var open=closedSpecial?false:openSpecial?true:((ymd>='''+"'"+NEWHOURS_FROM+"'"+'''?[1]:[1,2]).indexOf(dw)<0||hol.indexOf(ymd)>=0);
    var hours=td.dataset.hoursLang, todayHours=document.getElementById('today-hours');
    if(todayHours&&ymd==='2027-01-11'){
      todayHours.textContent=({'ja':'1/11（月・祝）休業','en':'Closed Jan 11','th':'ปิดทำการ 11 ม.ค.','zh-tw':'1/11 店休'})[hours];
    }else if(todayHours&&(hours==='ja'||hours==='en')){
      if(closedSpecial) todayHours.textContent=hours==='ja'?'12/28〜31 臨時休業':'Closed Dec 28–31';
      else if(openSpecial) todayHours.textContent=ymd==='2027-01-01'?'10:00–20:00':(hours==='ja'?'10:00 開店':'Opens at 10:00');
    }
    td.textContent=open?td.dataset.open:((closedSpecial||ymd==='2027-01-11')&&hours==='ja'?'本日休業':td.dataset.closed);
    td.className=open?'today':'today closed'; td.hidden=false;
  }
})();
</script>'''

def faq_ld(lang):
    return {'@type': 'FAQPage', '@id': BASE + pre(lang) + '/#faq',
            'mainEntity': [{'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in FAQ[lang]]}

hero_p = next((p for p in avail_live if cat_of(p) == 'outer'), avail_live[0] if avail_live else None)
HERO_SRCSET = (' srcset="/assets/hero-shop-800.jpg 800w, /assets/hero-shop.jpg 1200w" sizes="(min-width:900px) 55vw, 100vw" width="1200" height="1600"' if HERO_IMAGE == '/assets/hero-shop.jpg' else '')
HERO_SRC = HERO_IMAGE or (hero_p['images'][0] if hero_p else 'https://assets.mercari-shops-static.com/-/large/plain/2JX8ZaipBiPKYk5f7ApJKD.jpg')
# 2026-11-04 龍さん「店内の写真をスライドショーに」：assets/hero/ に置いた写真（.jpg・名前順）を、トップの店内写真のあとに順に切り替える。無ければ1枚のまま
HERO_SLIDES = sorted('/assets/hero/' + f for f in os.listdir(os.path.join(ROOT, 'assets/hero')) if f.lower().endswith('.jpg')) if os.path.isdir(os.path.join(ROOT, 'assets/hero')) else []
HERO_SLIDES_HTML = ''.join(f'<img class="hero-img hero-slide" src="{esc(u)}" alt="" loading="lazy" decoding="async">' for u in HERO_SLIDES)
HERO_SLIDE_JS = '' if not HERO_SLIDES else '''<script>(function(){var s=[].slice.call(document.querySelectorAll('.hero-ph .hero-slide'));if(!s.length||matchMedia('(prefers-reduced-motion:reduce)').matches)return;var i=-1;setInterval(function(){if(i>=0)s[i].classList.remove('on');i=(i+1)%(s.length+1);if(i<s.length)s[i].classList.add('on');else i=-1;},5000);})();</script>'''

# ---------- 足した言語（/th/・/zh-tw/）の文言（2026-12-05）----------
# 英語の文言の写しを作り、data/i18n/<言語>.json にある訳で置き換える（訳が無い文は英語のまま・最後にログへ一覧）。
# 文の中の '/en/…' は、その言語にあるページ（トップ・一覧・商品・カート・お気に入り・特商法）だけ '/th/…' などに付け替わる。
NO_TR_NOTE = 'This description has not been translated yet. The details below are in English.'
NO_EN_NOTE_X = 'This description has not been translated yet. The details below are in Japanese.'
for _L in I18N.EXTRA_LANGS:
    T[_L] = XT.clone(_L, T['en'])
    FAQ[_L] = XT.clone(_L, FAQ['en'])
    ADDR[_L] = ADDR['en']                       # 住所は英語の書き方のまま（海外からの郵便・地図で通じる形）
    HOURS_LINE[_L] = tr(_L, HOURS_LINE['en'])
    PRICE_NOTE[_L] = tr(_L, PRICE_NOTE['en'])
    PRICE_AT_ORDER[_L] = tr(_L, PRICE_AT_ORDER['en'])
    CART_T[_L] = XT.clone(_L, CART_T['en'])
    CART_PAGE[_L] = XT.clone(_L, CART_PAGE['en'])
    NEW_LABEL[_L] = tr(_L, NEW_LABEL['en'])
    INFO_KEYS[_L] = [(tr(_L, k), tr(_L, l)) for k, l in INFO_KEYS['en']]   # 商品の訳（data/products_<言語>.json）の仕様表は、この訳した項目名で書く
    COMMON_FAQ[_L] = XT.clone(_L, COMMON_FAQ['en'])
    TABS[_L] = [(k, tr(_L, l)) for k, l in TABS['en']]
    if WS_OPEN:
        T_WS_NAV[_L] = (T_WS_NAV['en'][0], tr(_L, T_WS_NAV['en'][1] + ' (English)'))   # ワークショップのページは英語のページへ
    KX.TX[_L] = XT.clone(_L, KX.TX['en'])
    KX.MEASURE_LABEL[_L] = XT.clone(_L, KX.MEASURE_LABEL['en'])

for lang in LANGS:
    t = T[lang]
    P = pre(lang)
    cards ='\n'.join(card_html(p, lang, findable=True) for p in list_live)   # 検索用の文字は絞り込む一覧のカードだけに付ける（ページを重くしない）。S-1201-03：在庫あり＋売れて30日以内の SOLD（全体の30%まで）
    top_ld = {'@context': 'https://schema.org', '@graph': [org_node(), faq_ld(lang),
              {'@type': 'WebSite', '@id': BASE + P + '/#website', 'url': BASE + P + '/', 'name': SHOP['name'], 'inLanguage': I18N.html_lang(lang),
               'publisher': {'@id': BASE + '/#store'}}]}
    faq_html = '\n'.join(f'    <details' + (f' id="{FAQ_IDS[q]}"' if q in FAQ_IDS else '') + f'><summary>{esc(q)}</summary><p>{wrap_ship(esc(a))}</p></details>' for q, a in FAQ[lang])
    # 2026-11-20 「3日以内に発送」の欄は、11/24〜12/3 だけ「12/3から順に発送」に差し替える（site_notice_js が .shiptile の b・span を書き換える）
    trust = ''.join((f'<div class="shiptile"><b>{h}</b><span>{s.format(gm=SHOP["gmaps"])}</span></div>' if h in SHIPTILE_HEADS
                     else f'<div><b>{h}</b><span>{s.format(gm=SHOP["gmaps"])}</span></div>') for h, s in t['trust'])
    mail_link = f'<a href="mailto:{esc(SHOP["email"])}">{esc(SHOP["email"])}</a>'
    store_dl = ''.join(f'<dt>{k}</dt><dd>{ADDR[lang] + " ・ <a href=" + chr(34) + SHOP["gmaps"] + chr(34) + " rel=" + chr(34) + "noopener" + chr(34) + ">" + t["gm"] + "</a>" if v is None else mail_link if v == SHOP["email"] else v}</dd>' for k, v in t['store_dl'])
    hero_alt = '小判鮫の店内（川越・元町の古民家）' if lang == 'ja' else tr(lang, 'Inside Kobanzame, an old wooden house in Kawagoe')
    # お知らせ欄（日本語のトップだけ・お知らせが1件以上あるときだけ出す）
    news_section = '' if (lang != 'ja' or not NEWS) else f'''  <section class="news" id="news" aria-labelledby="news-h">
    <div class="wrap">
      <div class="sec-head"><h2 id="news-h">News<small>お知らせ</small></h2>{'<a class="more" href="/news/">すべて見る</a>' if len(NEWS) > NEWS_TOP else ''}</div>
      <ul class="newslist">
{news_items_html(NEWS[:NEWS_TOP])}
      </ul>
    </div>
  </section>
'''
    top = head(lang, t['top_title'], t['top_desc'], P + '/', extra_ld=top_ld) + f'''
<main>
  {bf_hero(lang)}
  {hol_notice(lang)}
  {new_year_notice(lang)}
  {jan11_notice(lang) if lang != 'ja' else ''}
  {'<div class="wrap" style="padding-block:14px"><a class="btn" href="/firstsale/">初売りの品を見る</a></div>' if lang == 'ja' else ''}
  {newtop_html(lang)}
  {opn_top_html(lang)}
  <section class="tiles" aria-label="{'カテゴリ' if lang == 'ja' else tr(lang, 'Categories')}">
    <div class="wrap tgrid">{tiles_html(lang)}</div>
  </section>
  <section class="hero">
    <div class="wrap">
      <div class="hero-ph">
        <img class="hero-img" src="{esc(HERO_SRC)}"{HERO_SRCSET} alt="{hero_alt}" fetchpriority="high">{HERO_SLIDES_HTML}
        <div class="herobox">
          <div class="days"><b>{t['days_h']}</b><span id="today-hours">{t['days']}</span><span class="today" id="today" hidden data-open="{t['today_open']}" data-closed="{t['today_closed']}" data-hours-lang="{lang}"></span></div>
          <a class="maplink" href="{SHOP['gmaps']}" rel="noopener">{PIN}{t['map']}</a>
        </div>
      </div>
      <div class="hero-copy">
        <div class="hero-big">{t['hero_h']}</div>
        <h1 class="hero-h1">{t['hero_h1']}</h1>
        <p>{t['hero_p']}</p>
        <a class="btn" href="#list">{t['hero_btn']}</a>
        <p class="hero-guide"><a href="{'/en' if I18N.is_extra(lang) else P}/guide/">{'はじめての方へ：川越で古着屋を探している方へ' if lang == 'ja' else esc(tr(lang, 'Kawagoe vintage guide (English)')) if I18N.is_extra(lang) else 'First time in Kawagoe? Our shop guide'}</a></p>
      </div>
    </div>
  </section>{HERO_SLIDE_JS}
{news_section}  <div class="wrap">
    <div class="herebar" id="herebar" hidden><button type="button" class="here" id="herego"></button><button type="button" class="back" id="hereback">{'すべての商品に戻る' if lang == 'ja' else tr(lang, 'Show all')}</button></div>
    <div class="catrow" role="group">{catrow(lang)}</div>
    <div class="sec-head" id="list"><h2>{t['list_h']}<small>{t['list_s']}</small></h2><span class="count" id="count">{len(avail_live)}{t['count_unit']}</span></div>
    {finder(lang)}
    <div class="blocks" id="blocks">
{blocks_html(lang)}
    </div>
    <div class="grid" id="grid" hidden>
{cards}
    </div>
{sold_link_html(lang)}{blog_top_html(lang)}    <div class="trust">{trust}</div>
    <section class="store" id="store">
      <div><h2>The Shop</h2><p>{t['store_p']}</p></div>
      <dl>{store_dl}</dl>
    </section>
    <section class="faq" id="faq">
      <div class="sec-head" style="margin-top:0"><h2>Q&amp;A<small>{t['faq_s']}</small></h2></div>
{faq_html}
    {FAQ_OPEN_JS}
    </section>
  </div>
</main>
{list_js(lang)}
''' + foot(lang, partnerships=True)
    write(P + '/index.html', top)

    # ジャーナル（一覧の別入口）
    list_ld = {'@context': 'https://schema.org', '@graph': [org_node(),
               {'@type': 'CollectionPage', 'name': t['jr_title'], 'url': BASE + P + '/journal/', 'inLanguage': I18N.html_lang(lang),
                'mainEntity': {'@type': 'ItemList', 'itemListElement': [
                    {'@type': 'ListItem', 'position': i + 1, 'url': BASE + P + f"/journal/{p['slug']}/", 'name': disp_name(p, lang)}
                    for i, p in enumerate(list_live)]}}]}
    jl = head(lang, t['jr_title'], t['jr_desc'], P + '/journal/', extra_ld=list_ld) + f'''
<main class="wrap">
  <div class="crumb"><a href="{P}/">HOME</a><span>／</span><span>JOURNAL</span></div>
  <div class="catrow" role="group" style="margin-top:4px">{catrow(lang)}</div>
  <div class="sec-head jhead"><h1>{t['journal_h']}<small>{t['journal_s']}</small></h1><span class="count" id="count">{len(avail_live)}{t['count_unit']}</span></div>
  {finder(lang)}
  <div class="grid" id="grid">
{cards}
  </div>
{sold_link_html(lang)}  <div style="height:72px"></div>
</main>
{list_js(lang)}
''' + foot(lang)
    write(P + '/journal/index.html', jl)
    if lang == 'ja':   # S-1201-03：売れて30日を過ぎた商品の一覧（日本語のみ）
        sold_policy.build_sold_page(write, head, foot, card_html, old_sold, BASE, SHOP['name'], org_node, lambda p: disp_name(p, 'ja'), site_price)

    # 商品ページ
    GAL_JS = '''<script>
(function(){
  var g=document.getElementById('gal'), c=document.getElementById('galcount'); if(g&&c){
  var n=g.children.length;
  function upd(){var w=g.firstElementChild.getBoundingClientRect().width+8; c.textContent=(Math.round(g.scrollLeft/w)+1)+' / '+n;}
  g.addEventListener('scroll',upd,{passive:true}); upd();}
  var hb=document.getElementById('holdbtn'), hx=document.getElementById('holdbox');
  if(hb&&hx){hb.addEventListener('click',function(){hx.hidden=!hx.hidden; hb.setAttribute('aria-expanded',String(!hx.hidden));});}
})();
/* 2026-10-31 写真の拡大表示：写真を押す→全画面で開く／もう一度押す→2.5倍ズーム（PCはマウスを動かすと見る場所が動く・スマホは指でなぞる）／左右で次の写真／Escか×か写真の外の黒い所で閉じる */
(function(){
  var g=document.getElementById('gal'); if(!g) return;
  var ims=[].slice.call(g.querySelectorAll('img')); if(!ims.length) return;
  var en=document.documentElement.lang==='en', S=2.5, lb, view, big, cnt, cur=0, zoomed=false, ox=50, oy=50, dn=null;
  function build(){
    lb=document.createElement('div'); lb.className='lb'; lb.hidden=true;
    lb.setAttribute('role','dialog'); lb.setAttribute('aria-modal','true'); lb.setAttribute('aria-label',en?'Photo viewer':'写真の拡大表示');
    lb.innerHTML='<div class="lbv"><img alt=""></div><div class="lbh"></div><div class="lbc"></div>'
      +'<button type="button" class="lbp" aria-label="'+(en?'Previous photo':'前の写真')+'">&#8249;</button>'
      +'<button type="button" class="lbn" aria-label="'+(en?'Next photo':'次の写真')+'">&#8250;</button>'
      +'<button type="button" class="lbx" aria-label="'+(en?'Close':'閉じる')+'">&#10005;</button>';
    document.body.appendChild(lb);
    view=lb.querySelector('.lbv'); big=view.querySelector('img'); cnt=lb.querySelector('.lbc');
    lb.querySelector('.lbh').textContent=en?'Click or tap the photo to zoom':'写真を押すとズームします';
    if(ims.length===1) lb.classList.add('single');
    big.draggable=false; big.addEventListener('dragstart',function(e){e.preventDefault();});
    lb.querySelector('.lbx').addEventListener('click',close);
    lb.querySelector('.lbp').addEventListener('click',function(){show(cur-1);});
    lb.querySelector('.lbn').addEventListener('click',function(){show(cur+1);});
    view.addEventListener('pointerdown',function(e){if(!e.isPrimary) return; dn={x:e.clientX,y:e.clientY,ox:ox,oy:oy};});
    view.addEventListener('pointermove',function(e){
      if(!zoomed||!e.isPrimary) return; lb.classList.add('pan');
      if(e.pointerType==='mouse'&&!dn){ /* PC：マウスの位置を見る（Amazonと同じ） */
        var w=big.offsetWidth, h=big.offsetHeight, L=(view.clientWidth-w)/2, T=(view.clientHeight-h)/2, vr=view.getBoundingClientRect();
        setO((e.clientX-vr.left-L)/w*100,(e.clientY-vr.top-T)/h*100); return; }
      if(dn){ /* 指（またはマウスのドラッグ）でなぞる：なぞった方向に写真が動く */
        setO(dn.ox-(e.clientX-dn.x)/big.offsetWidth*100/(S-1), dn.oy-(e.clientY-dn.y)/big.offsetHeight*100/(S-1)); }
    });
    view.addEventListener('pointerup',function(e){
      if(!dn||!e.isPrimary) return; var dx=e.clientX-dn.x, dy=e.clientY-dn.y, moved=Math.abs(dx)>10||Math.abs(dy)>10; dn=null;
      if(!moved){ if(e.target===big) toggle(e); else if(!zoomed) close(); return; }
      if(!zoomed&&Math.abs(dx)>50&&Math.abs(dx)>Math.abs(dy)) show(cur+(dx<0?1:-1));
    });
    view.addEventListener('pointercancel',function(){dn=null;});
    document.addEventListener('keydown',function(e){
      if(lb.hidden) return;
      if(e.key==='Escape'){ zoomed?unzoom():close(); }
      else if(e.key==='ArrowRight') show(cur+1);
      else if(e.key==='ArrowLeft') show(cur-1);
    });
  }
  function setO(x,y){ ox=Math.max(0,Math.min(100,x)); oy=Math.max(0,Math.min(100,y)); big.style.transformOrigin=ox+'% '+oy+'%'; }
  function toggle(e){
    if(zoomed){ unzoom(); return; }
    var w=big.offsetWidth, h=big.offsetHeight, vr=view.getBoundingClientRect(), L=(view.clientWidth-w)/2, T=(view.clientHeight-h)/2;
    setO((e.clientX-vr.left-L)/w*100,(e.clientY-vr.top-T)/h*100);
    zoomed=true; lb.classList.remove('pan'); lb.classList.add('zoom'); big.style.transform='scale('+S+')';
  }
  function unzoom(){ zoomed=false; lb.classList.remove('zoom','pan'); big.style.transform=''; }
  function show(i){
    var n=ims.length; cur=(i%n+n)%n; unzoom(); setO(50,50);
    big.src=ims[cur].currentSrc||ims[cur].src; big.alt=ims[cur].alt||''; cnt.textContent=(cur+1)+' / '+n;
    if(cur>0&&window.kzPhoto2) window.kzPhoto2();   /* 2026-12-14 拡大表示で2枚目以降を見たら photo2（1ページ1回・計測が無い時は何もしない） */
  }
  var opener=null;
  function open(i){ if(!lb) build(); opener=document.activeElement; show(i); lb.hidden=false; document.documentElement.style.overflow='hidden'; lb.querySelector('.lbx').focus(); }
  function close(){ unzoom(); lb.hidden=true; try{ g.scrollTo({left:ims[cur].offsetLeft-g.offsetLeft-(g.clientWidth-ims[cur].offsetWidth)/2}); }catch(x){} /* スマホ：一覧の写真をビューアで見ていた写真に合わせる */ document.documentElement.style.overflow=''; if(opener&&opener.focus) opener.focus(); }
  ims.forEach(function(im,i){
    im.setAttribute('tabindex','0'); im.setAttribute('role','button');
    im.setAttribute('aria-label',(im.alt||'')+(en?' (open larger)':'（拡大して見る）'));
    var sx=null, sy=null;
    im.addEventListener('pointerdown',function(e){sx=e.clientX; sy=e.clientY;});
    im.addEventListener('click',function(e){ var moved=(sx!==null&&e.detail!==0)&&(Math.abs(e.clientX-sx)>10||Math.abs(e.clientY-sy)>10); sx=sy=null; if(moved) return; open(i); }); /* スマホで横にめくった時は開かない */
    im.addEventListener('keydown',function(e){ if(e.key==='Enter'||e.key===' '){ e.preventDefault(); open(i);} });
  });
})();
</script>'''
    # 足した言語のページでは、写真の拡大の案内（閉じる・次の写真など）を英語の文にする（日本語のページ以外は英語、の判定に替えるだけ。訳はまだ無い）
    _gal_js = GAL_JS.replace("document.documentElement.lang==='en'", "document.documentElement.lang!=='ja'") if I18N.is_extra(lang) else GAL_JS
    _xl_ok = tuple(_L for _L in I18N.EXTRA_LANGS)   # 下で商品ごとに「訳がある言語」に絞る
    for p in products:
        rel = release(p)
        if rel == 'hidden':
            continue
        path = P + f"/journal/{p['slug']}/"
        _xl = tuple(_L for _L in _xl_ok if p['sku'] in XP[_L])   # この商品の訳がある、足した言語（hreflang に入れるのはこれだけ）
        price = site_price(p)
        sold = is_sold(p)
        name = disp_name(p, lang)   # 2026-11-23 日本語ページで product_name が英語だけの品は、日本語の題名（見出し・カート・構造化データも）
        offer = {'@type': 'Offer', 'price': str(price), 'priceCurrency': 'JPY',
                 'availability': 'https://schema.org/SoldOut' if sold else 'https://schema.org/InStock',
                 'itemCondition': 'https://schema.org/' + p.get('item_condition', 'UsedCondition'), 'url': BASE + path,
                 'seller': {'@id': BASE + '/#store'},
                 'hasMerchantReturnPolicy': {'@type': 'MerchantReturnPolicy', 'applicableCountry': 'JP', 'returnPolicyCategory': 'https://schema.org/MerchantReturnNotPermitted'},
                 'shippingDetails': {'@type': 'OfferShippingDetails',
                                     'shippingRate': {'@type': 'MonetaryAmount', 'value': '0', 'currency': 'JPY'},
                                     'shippingDestination': {'@type': 'DefinedRegion', 'addressCountry': 'JP'},
                                     'deliveryTime': {'@type': 'ShippingDeliveryTime',
                                                      'handlingTime': {'@type': 'QuantitativeValue', 'minValue': 0, 'maxValue': 3, 'unitCode': 'DAY'},
                                                      'transitTime': {'@type': 'QuantitativeValue', 'minValue': 1, 'maxValue': 3, 'unitCode': 'DAY'}}}}
        author = {'@type': 'Person', 'name': '龍' if lang == 'ja' else 'Ryu', 'jobTitle': '小判鮫オーナー・専属バイヤー' if lang == 'ja' else tr(lang, 'Owner & buyer, Kobanzame'), 'worksFor': {'@id': BASE + '/#store'}}
        ld = {'@context': 'https://schema.org', '@graph': [
            {'@type': 'Product', '@id': BASE + path + '#product', 'name': name, 'sku': p['sku'],
             'description': loc(p, 'summary_text', lang), 'image': [abs_url(u) for u in real_images(p)], 'brand': {'@type': 'Brand', 'name': p['brand']},
             'material': p.get('material', ''), 'category': p.get('category', ''), 'offers': offer,
             **({'color': color_of(p)} if color_of(p) else {}), **({'size': size_of(p)} if size_of(p) else {}),
             'audience': {'@type': 'PeopleAudience', 'suggestedGender': gender_of(p)},
             'additionalProperty': [{'@type': 'PropertyValue', 'name': k, 'value': v} for k, v in p.get('spec', []) if k not in ('発送',)],
             **({'subjectOf': {'@type': 'BlogPosting', 'url': BASE + '/blog/' + p['slug'] + '/'}} if p['slug'] in BLOG_SLUGS else {})},
            {'@type': 'BlogPosting', '@id': BASE + path + '#article', 'headline': loc(p, 'title', lang), 'image': abs_url(p['images'][0]),
             **({'datePublished': p['published_date']} if known_past_date(p.get('published_date')) else {}),
             **verified_modified_fields(path, 'article', p.get('published_date')), 'inLanguage': I18N.html_lang(lang if has_tr(p, lang) else 'en'),
             'author': author, 'publisher': {'@id': BASE + '/#store'}, 'about': {'@id': BASE + path + '#product'}, 'mainEntityOfPage': BASE + path},
            {'@type': 'BreadcrumbList', 'itemListElement': [
                {'@type': 'ListItem', 'position': 1, 'name': 'HOME', 'item': BASE + P + '/'},
                {'@type': 'ListItem', 'position': 2, 'name': t['cats'][cat_of(p)], 'item': BASE + P + f'/?cat={cat_of(p)}'},
                {'@type': 'ListItem', 'position': 3, 'name': name, 'item': BASE + path}]},
            org_node()]}
        imgs = p['images']
        gallery = ''.join('<img src="{}" alt="{} {}"{}>'.format(esc(u), esc(name), i + 1, ' fetchpriority="high"' if i == 0 else ' loading="lazy"')
                          for i, u in enumerate(imgs))
        points = ''.join(f'<li>{esc(s)}</li>' for s in loc(p, 'summary_points', lang) if not s.startswith('価格'))
        spec = ''.join(f'<dt>{esc(k)}</dt><dd>{esc(v)}</dd>' for k, v in loc(p, 'spec', lang))
        w = body_width(p)
        facts = f'<span class="soldf">SOLD</span>' if sold else f'<span class="one">{t["stock1"]}</span>'
        rk = cond_rank(p, lang)
        facts += (f'<span>{rk}</span>' if rk else '') + (f'<span>{t["width"].format(w=f"{w:g}")}</span>' if w is not None else '')
        paynote = ''
        _ye_exact = ye_exact_price(p)
        if sold:
            buy, bar, bfn = f'<span class="soldout">{t["soldout"]}</span>', '', ''   # 2026-11-20 売れた商品の枝にも bfn（割引の注記）を作る（無いと NameError で組み立てが止まる）
        elif buyable(p):
            if buy_via_cart():   # 2026-11-06 決定A：押した時に 63c番がその時の値段で支払いリンクを作る（JS は CART_JS_BODY の .buyc）
                sq = '#buy'   # 63番の古いリンク（前の値段のまま）には飛ばさない＝表示と決済の値段を必ずそろえる
                dk = f' data-sku="{esc(p["sku"])}"'
                buy = _ring_sizes.select_html(RING_SIZES, p['sku'], lang) if RING_SIZES else ''   # 2026-12-13 指輪：号数を選ぶ欄（K11603）
                buy += f'<a class="btn kin buyc" href="{sq}"{dk} rel="noopener">{t["buy"]}</a><p class="buymsg" hidden></p>'
                bar_btn = f'<a class="btn kin buyc" href="{sq}"{dk} rel="noopener">{t["buy_s"]}</a>'
            else:
                sq = esc(p['links']['square'])
                buy = f'<a class="btn kin" href="{sq}" rel="noopener">{t["buy"]}</a>'
                bar_btn = f'<a class="btn kin" href="{sq}" rel="noopener">{t["buy_s"]}</a>'
            paynote = pay_note(lang)
            buy += cart_add_html(p, lang, name, price, path, imgs[0] if imgs else '')   # 2026-11-04 カートA（受付が動くまで hidden）
            bar = f'<div class="bar"><b>{money(price, lang)}{bf_pill(lang, p["sku"])}</b>{bar_btn}</div>'
            bfn = bf_note(lang, 'pdp', p['sku'], exact=_ye_exact)   # 2026-11-20 購入ボタンの上に「割引はお支払い画面で反映」（割引が始まっている間だけ表示）
        else:
            buy, bar, bfn = f'<span class="soldout">{t["prep"]}</span>', '', ''
        hold = '' if (sold or not HOLD_ENABLED) else f'''<button type="button" class="btn ghost" id="holdbtn" aria-expanded="false" aria-controls="holdbox">{t['hold_btn'].format(n=HOLD_DAYS)}</button>
        <div class="holdbox" id="holdbox" hidden>
          <p>{t['hold_p'].format(n=HOLD_DAYS)}</p>
          <p><code>{esc(t['hold_code'].format(sku=p['sku']))}</code></p>
          <p>{t['hold_to']}：<a href="{SHOP['instagram']}" rel="noopener">Instagram（{SHOP['ig_handle']}）</a> ／ {t['hold_mail']} <code>{SHOP['email']}</code></p>
          <p class="ship">{t['hold_note']}</p>
        </div>'''
        noen = f'<p class="noen">{t["no_en"]}</p>' if (lang == 'en' and not has_en(p)) else ''
        if I18N.is_extra(lang) and not has_tr(p, lang):   # 足した言語で訳がまだ無い商品：英語（英語も無ければ日本語）の説明のまま出す、と1行ことわる
            noen = f'<p class="noen">{esc(tr(lang, NO_TR_NOTE if has_en(p) else NO_EN_NOTE_X))}</p>'
        # 2026-11-03 龍さん決定（全部A）：購入ボタンの下に短い安心の4行／メルカリでも買える／質問の入口／英語は海外発送の見積
        assure = ''
        if sold or not buyable(p):
            buy_extra = f'<div class="ship">{wrap_ship(t["ship"])}</div>' if not sold else ''
        else:
            _ah = 'このサイトで買うと' if lang == 'ja' else tr(lang, 'When you buy on this site')
            assure = f'<p class="assure-h">{esc(_ah)}</p><ul class="assure">' + ''.join(f'<li>{wrap_ship(esc(x))}</li>' for x in t['assure']) + '</ul>'   # 購入ボタンのすぐ下（発送の文言は 11/24〜12/3 に差し替わる）
            if lang == 'ja' and p['links'].get('mercari'):
                assure += f'<a class="btn ghost mercari-s" href="{esc(p["links"]["mercari"])}" rel="noopener">{t["mercari_buy"]}</a>'
            buy_extra = f'<a class="askig" href="{SHOP["instagram"]}" rel="noopener">{t["ask_ig"]}</a>'
            if lang != 'ja':   # 英語と足した言語：海外発送の見積の案内（送料は国ごとに見積・関税と輸入時の税はお客さま負担）
                if NO_EXPORT_RE.search(' '.join(str(x) for x in (p.get('title', ''), p.get('product_name', ''), p.get('material', ''), json.dumps(p.get('spec', ''), ensure_ascii=False)))):
                    buy_extra += f'<div class="intl"><b>{t["intl_h"]}</b><p>{t["intl_no"]}</p></div>'
                else:
                    _sub = urllib.parse.quote(f'Shipping quote: {p["sku"]}')
                    _body = urllib.parse.quote(f'Item: {p["sku"]}\nCountry:\nPostal code:\n')
                    buy_extra += (f'<div class="intl"><b>{t["intl_h"]}</b><p>{t["intl_p"]}</p>'
                                  f'<a class="btn ghost" href="mailto:{SHOP["email"]}?subject={_sub}&body={_body}">{t["intl_btn"]}</a></div>')
        draft_banner = f'<div class="draftnote">{t["draft"]}</div>' if rel == 'draft' else ''
        relp = reco_of(p, avail_live, 4 if sold else 3)   # 2026-10-29 点数づけ（reco_score）に変更。S-1201-03：SOLD の商品ページには、似ている在庫あり（点数が高い順）を4点
        rel_cards = ''.join(card_html(x, lang) for x in relp)
        if sold:
            _rh = ('似ている在庫あり<small>この品は売れました</small>' if lang == 'ja' else tr(lang, 'Similar pieces in stock<small>This piece has sold</small>'))
        else:
            _rh = f'Recommended<small>{t["related"]}</small>'
        related = f'<section class="related"><h2>{_rh}</h2><div class="grid">{rel_cards}</div></section>' if rel_cards else ''
        # 2026-11-23 外のレビュー：日本語ページの大きな見出しに日本語が1文字も無い品（K11265 の "Leather Utility Vest" など）は、日本語の題名（title）を見出しにして、英語名は下に小さく出す。英語ページは今のまま
        _h1, _h1sub = name, loc(p, 'title', lang)
        if lang == 'ja' and name != loc(p, 'product_name', lang):   # 日本語の題名を見出しにした品（disp_name）は、英語名を見出しの下に小さく出す
            _h1sub = loc(p, 'product_name', lang)
        ttl = name   # 2026-12-14 龍さん：検索で探される名前（ブランド・型名・タグの言葉）が先に来るよう、ページの題名（<title>）を見出しと同じ商品名に。キャッチコピー（title）は見出しの下に残る
        _no_tr = (lang == 'en' and not has_en(p)) or (I18N.is_extra(lang) and not has_tr(p, lang) and not has_en(p))   # 英語も、その言語の訳も無い商品（説明は日本語のまま出る）
        if _no_tr:
            _b = p['brand'] if str(p.get('brand', '')).isascii() and p.get('brand') else 'Vintage'
            ttl = f"{_b} {CAT_EN.get(cat_of(p), '')} ({p['sku']})".replace('  ', ' ').strip()
        suf = f"｜{SHOP['name']}" if lang == 'ja' else ' | Kobanzame Vintage, Kawagoe'
        if len(ttl + suf) > 60:
            suf = '｜小判鮫 川越' if lang == 'ja' else ' | Kobanzame'
        pdesc = loc(p, 'summary_text', lang)
        if _no_tr:   # 訳が無い商品の英語ページ（と足した言語のページ）は、日本語ページと同じ説明文にしない
            pdesc = f"{_b} {CAT_EN.get(cat_of(p), 'item')} ({p['sku']}), one of a kind, at Kobanzame vintage clothing shop in Kawagoe, Japan. Full description in Japanese."
        page = head(lang, ttl + suf, pdesc, path, og_type='article',
                    image=imgs[0], extra_ld=ld, noindex=(p.get('noindex', False) or rel == 'draft' or (I18N.is_extra(lang) and not has_tr(p, lang))),   # 足した言語で訳がまだ無い商品のページは検索に出さない（中身が英語のため）
                    extra_preconnect=(CART_PRECONNECT if buy_via_cart() else None), xlangs=_xl) + f'''{draft_banner}
<main class="wrap">
  <div class="crumb"><a href="{P}/">HOME</a><span>／</span><a href="{P}/?cat={cat_of(p)}#list">{t['cats'][cat_of(p)]}</a><span>／</span><span>{esc(p['sku'])}</span></div>
  <div class="pdp">
    <div>
      <div class="gal{' one' if len(imgs) == 1 else ''}" id="gal">{gallery}</div>
      <div class="galcount" id="galcount"></div>
    </div>
    <div class="info">
      <div class="brand">{esc(brand_disp(p, lang))}</div>
      <h1>{esc(_h1)}</h1>
      <div class="ttl">{esc(_h1sub)}</div>
      <div class="sku">ITEM NO. {esc(p['sku'])}</div>
      <div class="price">{money(price, lang)}<small>{t['tax_ship']}</small>{usd_span(price, lang)}{bf_pill(lang, p["sku"])}</div>
      {ye_exact_note(p, lang, _ye_exact)}
      <p class="pnote">{PRICE_NOTE[lang]}</p>
      {USD_NOTE if lang == 'en' else ''}
      <div class="facts">{facts}</div>
      <dl class="pinfo">{''.join(f'<dt>{esc(k)}</dt><dd>{esc(v)}</dd>' for k, v in info_rows(p, lang))}</dl>
      {noen}
      <div class="buybox">
        {bfn}{ye_ship_note(lang) if not sold else ''}
        {paynote}{buy}
        {assure}
        {hold}
        {KX.product_buy_html(p, lang, sold, HOURS_LINE[lang], ADDR[lang], SHOP['gmaps'])}
        {buy_extra}
      </div>
      <ul class="points">{points}</ul>
      <details open><summary>{t['story']}</summary><div class="story">{('<p>' + esc(loc(p, 'lead', lang)) + '</p>') if loc(p, 'lead', lang) else ''}
{loc(p, 'body_html', lang)}</div></details>
      <details><summary>{t['specs']}</summary><dl class="spec">{spec}</dl>{('<p class="howto">' + t['howto'] + '</p>') if cat_of(p) in ('outer', 'tops', 'bottoms', 'dress') else ''}</details>
      {opn_html(p, lang)}
      {KX.product_fit_html(p, lang, cat_of(p))}
      <details><summary>{t['delivery']}</summary><div class="story"><p>{wrap_ship(t['delivery_p'])}</p></div></details>
      {pfaq_html(p, lang)}
      <div class="byline">{t['byline']}</div>
      {('<p class="toblog"><a href="/blog/' + p['slug'] + '/">' + ('この一着のことをブログで読む →' if lang == 'ja' else tr(lang, 'Read about this piece on our blog (Japanese) →')) + '</a></p>') if p['slug'] in BLOG_SLUGS else ''}
    </div>
  </div>
  {related}
</main>
{bar}
{_gal_js}
{KX.extras_js(lang, HOLIDAY_MONDAYS, NEWHOURS_FROM, CLOSED_WEEKDAYS_JS)}
''' + foot(lang)
        if lang == 'en' and p['sku'] == 'K11619':
            page = k11619_shipping(page, p, lang, rel, sold, not sold and buyable(p))
        write(path + 'index.html', page)

    # 404（日本語は /404.html、英語は /en/404.html。2026-10-08 英語切り替えのリンク切れを修正）
    if lang == 'ja':
        nf = head('ja', 'ページが見つかりません｜古着屋 小判鮫 KOBANZAME', 'お探しのページは見つかりませんでした。', '/404.html', noindex=True) + f'''
<main class="wrap nf"><h1>Not Found</h1><p>{t['nf_p']}</p><a class="btn" href="/#list">{t['nf_btn']}</a></main>
''' + foot('ja')
        write('/404.html', nf)
    elif I18N.is_extra(lang):   # 足した言語の 404（/th/404.html・/zh-tw/404.html）。Cloudflare Pages は、いちばん近い階層の 404.html を出す
        nf = head(lang, tr(lang, 'Page not found | Kobanzame vintage, Kawagoe'), tr(lang, 'We could not find that page.'), P + '/404.html', noindex=True) + f'''
<main class="wrap nf"><h1>Not Found</h1><p>{t['nf_p']}</p><a class="btn" href="{P}/#list">{t['nf_btn']}</a></main>
''' + foot(lang)
        write(P + '/404.html', nf)
    else:
        nf = head('en', 'Page not found | Kobanzame vintage, Kawagoe', 'We could not find that page.', '/en/404.html', noindex=True) + f'''
<main class="wrap nf"><h1>Not Found</h1><p>{t['nf_p']}</p><a class="btn" href="/en/#list">{t['nf_btn']}</a></main>
''' + foot('en')
        write('/en/404.html', nf)

# ---------- 特定商取引法に基づく表記（日本語） ----------
LAW = [
    ('販売業者', SHOP['company']), ('運営統括責任者', '嶋崎龍'), ('所在地', ADDR['ja']),
    ('電話番号', '請求があった場合には遅滞なく開示いたします。'), ('メールアドレス', SHOP['email']),
    ('販売価格', '各商品ページに税込価格で表示しています。' + PRICE_NOTE['ja'] + PRICE_AT_ORDER['ja']),   # 2026-11-06 方針書 v1.2 §1
    ('商品代金以外の必要料金', '送料は販売価格に含まれます（当店負担）。決済手数料はかかりません。'),
    ('支払方法', 'クレジットカード（Square の決済ページで決済）'), ('支払時期', 'ご注文時に決済が確定します。'),
    ('引渡時期', 'ご注文（決済）の確認後、3日以内（' + '定休日' + 'を除く）に発送します。'), ('販売数量', '各商品とも1点限りです。'),
    ('返品・交換', '古着・一点ものの性質上、お客様都合による返品・交換はお受けしておりません。商品説明と著しく異なる場合や当店の発送間違いの場合は、商品到着後4日以内にメールでご連絡ください。返品送料は当店が負担し、返金または交換にて対応いたします。'),
    ('申込みの撤回・解除', '通信販売にはクーリング・オフ制度は適用されません。上記「返品・交換」の条件に従います。'),
    ('品切れの場合', '店頭・他の販路で先に売れた場合は、ご注文をお受けできないことがあります。その際はご連絡のうえ全額返金いたします。'),
    ('古物商許可', f"{SHOP['kobutsu']}（{SHOP['company']}）"),
]
law_html = ''.join(f'<dt>{esc(k)}</dt><dd>{wrap_ship(esc(v)) + ye_ship_note("ja") if k == "引渡時期" else esc(v)}</dd>' for k, v in LAW)

# 2026-11-07 お客様対応ボット 段1（kobanzame-brain の設計書 §4-1・11/6 龍さん 1A）：ボットが「答えてよい事実」を、サイトの文と同じ値から書き出す。
# 画面は変えない。ボットはこのファイルと products.json だけを読む（サイトとボットの答えがずれないように）。人の名前・電話番号は入れない。
def _plain(s):
    return re.sub(r'\s+', ' ', re.sub(r'<br\s*/?>', ' ', re.sub(r'<(?!br)[^>]+>', '', str(s)))).strip()
_LAWD = dict(LAW)
BOT_FACTS = {
    'version': TODAY,
    'note': 'お客様対応ボットが答えてよい事実（tools/build_site.py が毎回書き出す。手で直さない）',
    'ja': {
        'price_note': PRICE_NOTE['ja'], 'price_at_order': PRICE_AT_ORDER['ja'],
        'shipping': _LAWD['商品代金以外の必要料金'], 'delivery': _plain(T['ja']['delivery_p']), 'dispatch': _LAWD['引渡時期'],
        'returns': _LAWD['返品・交換'], 'cancel': _LAWD['申込みの撤回・解除'], 'sold_elsewhere': _LAWD['品切れの場合'],
        'payment': _LAWD['支払方法'], 'payment_time': _LAWD['支払時期'], 'quantity': _LAWD['販売数量'],
        'hours': _plain(T['ja']['days']), 'store': [['住所', ADDR['ja']]] + [[k, _plain(v)] for k, v in T['ja']['store_dl'] if k in ('営業', '定休日')],
        'hold': '取り置き・予約は、すべての販路でお受けしていません（一点ものなので先着順です）。',
        'faq': [[q, _plain(a)] for q, a in FAQ['ja']],
    },
    'en': {
        'price_note': PRICE_NOTE['en'], 'price_at_order': PRICE_AT_ORDER['en'],
        'delivery': _plain(T['en']['delivery_p']), 'hours': _plain(T['en']['days']),
        'store': [['Address', ADDR['en']]] + [[k, _plain(v)] for k, v in T['en']['store_dl'] if k in ('Hours', 'Closed')],
        'hold': 'We do not hold or reserve items on any channel (every piece is one of a kind, first come, first served).',
        'faq': [[q, _plain(a)] for q, a in FAQ['en']],
    },
    'contact': {'email': SHOP['email'], 'instagram': SHOP['instagram']},
}
write('/bot/facts.json', json.dumps(BOT_FACTS, ensure_ascii=False, indent=1) + '\n')
write('/tokushoho/index.html', head('ja', '特定商取引法に基づく表記｜古着屋 小判鮫', '古着屋 小判鮫（運営：株式会社プラグ）の特定商取引法に基づく表記。販売価格（税込・送料込み）、支払い方法、発送の時期、返品・交換の条件、古物商許可番号を載せています。', '/tokushoho/') + f'''
<main class="wrap page lawtable"><h1>特定商取引法に基づく表記</h1><dl>{law_html}</dl><p style="color:var(--usu);font-size:13px;margin-top:24px">制定：2026年9月30日</p></main>
''' + foot('ja'))

# ---------- 特定商取引法に基づく表記（英語訳。正式な表記は日本語ページ） ----------
# 2026-12-04：海外のお客さまへの返事に付けるため、/tokushoho/ の全項目を英語に訳したページ。項目は日本語と同じ・足さない。
LAW_EN = [
    ('Seller', 'Plug Inc. (Kobanzame)'),
    ('Operations manager', 'Ryu Shimazaki'),
    ('Address', ADDR['en']),
    ('Phone number', 'Disclosed without delay upon request.'),
    ('Email', SHOP['email']),
    ('Sale price', 'Shown on each item page including tax. ' + PRICE_NOTE['en'] + ' ' + PRICE_AT_ORDER['en']),
    ('Fees other than the product price', 'Shipping is included in the sale price (we cover it). There are no payment-processing fees.'),
    ('Payment method', "Credit card (processed on Square's checkout page)."),
    ('Payment timing', 'Payment is confirmed at the time of your order.'),
    ('Delivery timing', 'Dispatched within 3 days of payment (excluding closed days).'),
    ('Quantity for sale', 'One piece only for each item.'),
    ('Returns and exchanges', "As these are secondhand, one-of-a-kind items, we do not accept returns or exchanges for customer reasons (such as size). If an item differs significantly from its description, or we sent the wrong item, please email us within 4 days of the item's arrival; we will cover the return shipping and respond with a refund or an exchange."),
    ('Withdrawal and cancellation of orders', 'Cooling-off does not apply to mail-order sales. The conditions under "Returns and exchanges" above apply.'),
    ('If an item is out of stock', 'If an item sells first in the shop or through another channel, we may be unable to accept your order. In that case we will contact you and give a full refund.'),
    ('Secondhand dealer licence', 'Saitama Prefectural Public Safety Commission No. 431080060786 (Plug Inc.)'),
]
law_en_html = ''.join(f'<dt>{esc(k)}</dt><dd>{wrap_ship(esc(v)) + ye_ship_note("en") if k == "Delivery timing" else esc(v)}</dd>' for k, v in LAW_EN)
write('/en/tokushoho/index.html', head('en', 'Specified Commercial Transactions Act notice | Kobanzame', 'English translation of the legal notice (Specified Commercial Transactions Act) for Kobanzame (Plug Inc.): seller, address, prices, payment, delivery, returns and exchanges, and secondhand dealer licence.', '/en/tokushoho/') + f'''
<main class="wrap page lawtable"><h1>Specified Commercial Transactions Act notice</h1>
<p class="lawnote" style="margin-bottom:20px">This is an English translation of our Japanese legal notice (<a href="/tokushoho/">/tokushoho/</a>, established September 30, 2026). If there is any difference, the Japanese version applies.</p>
<dl>{law_en_html}</dl><p style="color:var(--usu);font-size:13px;margin-top:24px">Established: September 30, 2026</p></main>
''' + foot('en'))

# ---------- 特定商取引法に基づく表記（足した言語の訳 /th/tokushoho/・/zh-tw/tokushoho/。正式な表記は日本語ページ） ----------
# 2026-12-05：英語の訳（LAW_EN）と同じ項目・同じ中身を、data/i18n/<言語>.json の訳で出す。項目は足さない。訳が無い項目は英語のまま出る。
XT.ph['{manager}'] = dict(LAW_EN)['Operations manager']   # 責任者の名前は訳のファイルに書かない（公開リポジトリの決まり）。札にして、訳さずそのまま出す
for _L in I18N.EXTRA_LANGS:
    _xpre = I18N.prefix(_L)
    _law_ship = '<span class="shipwhen">' + esc(tr(_L, dict(LAW_EN)['Delivery timing'])) + '</span>' + ye_ship_note(_L)
    _law_x = ''.join(f'<dt>{esc(tr(_L, k))}</dt><dd>{_law_ship if k == "Delivery timing" else esc(tr(_L, v))}</dd>' for k, v in LAW_EN)
    _law_note = tr(_L, 'This is a translation of our Japanese legal notice (<a href="/tokushoho/">/tokushoho/</a>, established September 30, 2026). If there is any difference, the Japanese version applies.')
    write(_xpre + '/tokushoho/index.html', head(_L, tr(_L, 'Specified Commercial Transactions Act notice | Kobanzame'), tr(_L, 'Translation of the legal notice (Specified Commercial Transactions Act) for Kobanzame (Plug Inc.): seller, address, prices, payment, delivery, returns and exchanges, and secondhand dealer licence.'), _xpre + '/tokushoho/') + f'''
<main class="wrap page lawtable"><h1>{esc(tr(_L, 'Specified Commercial Transactions Act notice'))}</h1>
<p class="lawnote" style="margin-bottom:20px">{_law_note}</p>
<dl>{_law_x}</dl><p style="color:var(--usu);font-size:13px;margin-top:24px">{esc(tr(_L, 'Established: September 30, 2026'))}</p></main>
''' + foot(_L))

# 2026-11-06 龍さん決定（ボット 2A）：ボットが動いている間だけ出す段落（BOT_ENDPOINT が空なら出さない）
_PRIV_BOT_JA = ('  <h2>AIによる自動応答</h2><p>サイトの「AIに質問する」欄に書かれた質問は、返事を作るために AI のサービス（外部の事業者）へ送ります。'
                '記録に残すのは質問の種類と要点・商品番号までで、お名前・連絡先は残しません。'
                '人間のスタッフからの返信を希望して入力されたメールアドレスは、その返信のためだけに使い、返信のあと30日で削除します。</p>\n') if BOT_ENDPOINT else ''
_PRIV_BOT_EN = (' Questions typed into the "Ask AI" box are sent to an AI service (an outside provider) to write the answer; we keep only the type of question, a one-line summary and the item number, not your name or contact details. An email address you enter to get a reply from our staff is used only for that reply and deleted 30 days after we reply.') if BOT_ENDPOINT else ''
write('/privacy/index.html', head('ja', 'プライバシーポリシー｜古着屋 小判鮫', '古着屋 小判鮫（運営：株式会社プラグ）のプライバシーポリシー。ご注文やお問い合わせでお預かりする個人情報の使い道と、カード情報の扱い（Square が処理し、当店は持たない）について。', '/privacy/') + f'''
<main class="wrap page">
  <h1>プライバシーポリシー</h1>
  <p>古着屋 小判鮫（運営：{SHOP['company']}。以下「当店」）は、お客様の個人情報を適切に取り扱います。</p>
  <h2>取得する情報</h2><p>ご注文・お問い合わせ・販売（外部プラットフォームを含む）に際して、お名前・連絡先・配送先など、取引に必要な範囲の情報を取得します。</p>
  <h2>利用目的</h2><p>商品の発送、お問い合わせへの対応、取引に必要なご連絡のために利用し、目的の範囲を超えて利用しません。</p>
  <h2>決済について</h2><p>本サイトでのお支払いは Square 株式会社の決済ページで処理されます。当店はクレジットカード番号を取得・保存しません。</p>
  <h2>第三者提供</h2><p>法令に基づく場合を除き、ご本人の同意なく第三者に提供しません。配送など取引に必要な範囲で委託先に提供する場合があります。</p>
  <h2>アクセス解析</h2><p>サイトの改善のためアクセス状況を測定することがあります。個人を特定する情報は含みません。</p>
{_PRIV_BOT_JA}  <h2>お問い合わせ</h2><p>本ポリシーに関するお問い合わせは {SHOP['email']} までお願いいたします。</p>
  <p style="color:var(--usu);font-size:13px;margin-top:20px">制定：2026年9月／改定：2026年10月</p>
</main>
''' + foot('ja'))

# ---------- 英語の法務ページ（要約。正式な表記は日本語ページ） ----------
write('/en/legal/index.html', head('en', 'Legal notice & privacy | Kobanzame', 'Seller information and privacy summary for Kobanzame (Plug Inc.).', '/en/legal/') + f'''
<main class="wrap page">
  <h1>Legal notice &amp; privacy</h1>
  <p>This is an English summary. The official notices are the Japanese pages: <a href="/tokushoho/">特定商取引法に基づく表記</a> and <a href="/privacy/">プライバシーポリシー</a>.</p>
  <h2>Seller</h2><p>Plug Inc. (Kobanzame). Responsible: Ryu Shimazaki. {ADDR['en']}. Email: {SHOP['email']}. Phone number disclosed on request.</p>
  <h2>Prices and payment</h2><p>Prices are shown including tax and domestic shipping. {PRICE_NOTE['en']} {PRICE_AT_ORDER['en']} Payment by credit card through Square's checkout; the order is confirmed at payment.</p>
  <h2>Delivery</h2><p><span class="shipwhen">Dispatched within 3 days of payment (excluding closed days)</span>. Online checkout ships within Japan; contact us before buying for overseas shipping. Overseas delivery can take 1–2 weeks (packing, export paperwork and customs). Import duties and taxes are not included and are paid by the recipient to the carrier on delivery.</p>{ye_ship_note('en')}
  <h2>Returns</h2><p>No returns for change of mind on one-of-a-kind vintage items. If the item differs significantly from the description or we sent the wrong item, email us within 4 days of arrival; we cover return shipping and refund or exchange.</p>
  <h2>Licence</h2><p>Licensed secondhand dealer: Saitama Prefectural Public Safety Commission No. 431080060786.</p>
  <h2>Privacy</h2><p>We collect only what an order or inquiry needs (name, contact, delivery address) and use it only for that purpose. Card details are processed by Square; we never receive or store card numbers. We do not share personal data without consent except as required by law or for delivery.{_PRIV_BOT_EN}</p>
</main>
''' + foot('en'))

# ---------- ワークショップのページ（WS_FROM 以降だけ作る） ----------
# 小さなスクリプト：①見る人の日本時間の日付で「1月8日から受付」⇄「予約する」を切り替える ②1/8 以降だけ、予約の仕組み（GAS 65番）から
#   天然石の先着の残りを読み、0名なら「最初の50名さまに限り…」を終了の文に替える（読めない・通信失敗のときは何も変えない＝予約の画面と確認の画面が正）
WS_JS = ('<script>(function(){try{var d=new Date(Date.now()+324e5).toISOString().slice(0,10);var A=function(s){return document.querySelectorAll(s)};'
         'A("[data-ws-pre]").forEach(function(e){e.style.display=d>=e.getAttribute("data-ws-pre")?"none":""});'
         'A("[data-ws-book]").forEach(function(e){e.style.display=d>=e.getAttribute("data-ws-book")?"":"none"});'
         'if(d>="' + WS_BOOKING_FROM + '"&&' + json.dumps(CART_ENDPOINT) + '){fetch(' + json.dumps(CART_ENDPOINT) + '+"?r=reserve",{cache:"no-store"}).then(function(r){return r.json()}).then(function(c){'
         'var o=c&&c.ok&&(c.courses||[]).filter(function(x){return x.id==="stone-beads"})[0];if(!o||!o.early||o.early.left>0)return;'
         'A("[data-ws-early]").forEach(function(e){e.style.display="none"});A("[data-ws-early-end]").forEach(function(e){e.style.display=""})}).catch(function(){})}'
         '}catch(x){}})();</script>')
if WS_OPEN:
    for lang in ('ja', 'en'):
        P = pre(lang)
        path = P + '/workshop/'
        if lang == 'ja':
            title = 'ワークショップ｜古着屋 小判鮫（川越・元町の古民家）'
            desc = '川越・元町の古民家古着屋 小判鮫のワークショップ。天然石ビーズブレスレット（約30分・1回2名まで）、革小物（準備中）。完成品はその場でお持ち帰りいただけます。ご予約はオンラインで（2027年1月8日から受付）。'
            h1, intro = 'ワークショップ', '小判鮫の店内で、ものづくりの時間を。どちらも完成品はその場でお持ち帰りいただけます。'
            limited = '税込・1人'
            end_note = '開催する日と時間は、店の都合で決めています。ご予約の画面に出ている日時からお選びください（日時は、決まり次第、予約の画面に足していきます）。'
            meta = '所要 約{m}分・1回 最大{n}名'
            btn = '予約する（日時を選ぶ）'
            btn_pre = '1月8日から受付します'
            btn_off = '予約は準備中です（受付を始めたら、このページと Instagram でお知らせします）'
            early_on = f'最初の{WS_EARLY_N}名さまに限り、{WS_EARLY_PRICE:,}円でお受けします'
            early_end = f'最初の{WS_EARLY_N}名さまの受付は終了しました。現在の料金は上のとおりです。'
            place = f'会場：古着屋 小判鮫（{ADDR["ja"]}）／' + ('定休日 月曜（祝日は営業）' if NEWHOURS else '定休日 月曜・火曜')
        else:
            title = 'Workshops | Kobanzame, Kawagoe'
            desc = 'Workshops at Kobanzame, a vintage shop in an old wooden house in Kawagoe: natural stone bead bracelet (about 30 minutes, up to 2 people), leather goods (coming soon). Book online from January 8, 2027.'
            h1, intro = 'Workshops', 'Make something in our old wooden shop. You take your piece home the same day.'
            limited = 'tax incl., per person'
            end_note = 'We choose the session dates and times ourselves. Please pick from the dates and times shown on the booking page (we add new ones as they are decided).'
            meta = 'About {m} min · up to {n} people per session'
            btn = 'Book a time'
            btn_pre = 'Booking opens on January 8'
            btn_off = 'Booking is coming soon (we will announce it here and on Instagram)'
            early_on = f'For the first {WS_EARLY_N} guests only, we offer this at ¥{WS_EARLY_PRICE:,} (tax incl.)'
            early_end = f'The first {WS_EARLY_N} places have been taken. The price above now applies.'
            place = f'Venue: Kobanzame, {ADDR["en"]} / ' + ('closed Mondays (open on holidays)' if NEWHOURS else 'closed Mondays and Tuesdays')
        cards, svc = '', []
        _hide = ' style="display:none"'   # [hidden] は .btn の表示指定に負けるので、style で隠す（下の小さなスクリプトが日付で切り替える）
        for w in WORKSHOPS:
            x = w[lang]
            notes = ''.join(f'<li>{esc(n)}</li>' for n in x['notes'])
            soon = w.get('soon')
            if soon:
                action = f'<p class="ws-off" role="note">{btn_off}</p>'
            else:
                # 1/8 より前は「1月8日から受付します」だけ（押せない）。1/8 から「予約する」。作り直しを待たず、見る人の日本時間の日付で切り替える
                action = (f'<p class="ws-off" role="note" data-ws-pre="{WS_BOOKING_FROM}"' + (_hide if WS_BOOKING else '') + f'>{btn_pre}</p>'
                          f'<a class="btn kin" href="{w["reserve"]}" rel="noopener" data-ws-book="{WS_BOOKING_FROM}"' + ('' if WS_BOOKING else _hide) + f'>{btn}</a>')
            # 最初の50名の表示（景品表示法：数が実際と合っていること）。50名に届いたら、ページが予約の仕組みの数を読んで終了の文に切り替える。
            # 「通常◯円のところ」「期間限定」「残りわずか」は使わない（残りの人数はこのページには出さない。予約の画面にだけ出す）
            early = (f'<p class="ws-early" data-ws-early>{esc(early_on)}</p><p class="ws-early" data-ws-early-end style="display:none">{esc(early_end)}</p>'
                     if w.get('early') else '')
            cards += (f'<article id="{w["id"]}"><h2>{esc(x["name"])}</h2>'
                      + ('' if soon else f'<div class="price">{money(w["price"], lang)}<small>{limited}</small></div>' + early
                                         + f'<div class="meta">{meta.format(m=w["minutes"], n=w["max"])}</div>')
                      + f'<p>{esc(x["lead"])}</p><ul>{notes}</ul>'
                      + action
                      + '</article>')
            if soon:
                continue
            svc.append({'@type': 'Service', 'name': x['name'], 'description': x['lead'], 'provider': {'@id': BASE + '/#store'},
                        'areaServed': '川越市' if lang == 'ja' else 'Kawagoe',
                        'offers': dict({'@type': 'Offer', 'price': str(w['price']), 'priceCurrency': 'JPY'}, **({'url': w['reserve']} if WS_BOOKING else {}))})
        ld = {'@context': 'https://schema.org', '@graph': [org_node()] + svc}
        write(path + 'index.html', head(lang, title, desc, path, extra_ld=ld) + f'''
<main class="wrap page">
  <h1>{h1}</h1>
  <p>{esc(intro)}</p>
  <div class="ws">{cards}</div>
  <p style="color:var(--usu);font-size:13px;margin-top:20px">{esc(end_note)}<br>{esc(place)}</p>
</main>
''' + WS_JS + foot(lang))

# ---------- 予約画面（2026-11-13・自前の予約の仕組み。中身はGAS 65番から読む。noindex・サイトマップに入れない） ----------
import reserve_page
reserve_page.build(write, head, foot, CART_ENDPOINT, SHOP['name'])

# ---------- カスタムプリント古着スウェット 注文ページ（2026-12-01・S-1201-01・仕様書 v1.1） ----------
# 設定は data/custom.json。注文は 63c（CART_ENDPOINT）に action:custom を足して送る。金額はサーバーが計算し直す。
# enabled が true のときだけサイトマップに入れる（63c のカスタム受付が本番に出てから、オーナーが true にする）。
import custom_page
try:
    with open(os.path.join(ROOT, 'data/custom.json'), encoding='utf-8') as _cf:
        CUSTOM_CFG = json.load(_cf)
except Exception as _ce:
    # S-1201-01 Codex：設定が読めない・壊れている時は、受付を止めたページ（準備中）を作る＝安全側。ただし黙って捨てず、対象ファイルと例外の種類・内容をビルドのログに残す（受付が突然「準備中」に変わった時に原因が分かるように）
    print('[custom] data/custom.json を読めませんでした（受付を止めた「準備中」のページを作ります）: ' + type(_ce).__name__ + ': ' + str(_ce)[:300])
    CUSTOM_CFG = {'enabled': False}
CUSTOM_ENABLED = custom_page.build(write, head, foot, CART_ENDPOINT, SHOP['name'], CUSTOM_CFG)

# ---------- レンタルスペース「ハコ」の1枚ページ /hako/（2026-12-04・tools/hako_page.py） ----------
# 中身は data/hako.json。enabled が true でない間は作らない（公開はオーナーの OK のあと）。サイトマップ・メニューには入れない。
import hako_page
HAKO_CFG, _hako_err = hako_page.load(ROOT)
if _hako_err:
    print('[hako] data/hako.json を読めませんでした（/hako/ は作りません）: ' + _hako_err)
hako_page.build(write, head, foot, SHOP['name'], HAKO_CFG)

# ---------- 歳末セールの一覧 /sale/（2026-12-11・tools/sale_page.py）----------
# 対象＝YE_SKU_RATES の品で売れていない物。割引後の値段は YE_PRICE_TABLE（カート 63c と同じ額）。期間は BF_SALES の歳末セールと同じ。
# 1/11 23:59 を過ぎると、トップへ移すだけのページになる（ページ内の日付判定＋ビルド）。2026-12-22 初売りまで延長（前は 12/31）。
import sale_page
_ye = BF_SALES[-1]
SALE_ITEMS = sale_page.collect(avail_live, YE_SKU_RATES, YE_PRICE_TABLE, is_sold, site_price)
SALE_COUNT = sale_page.build(write, head, foot, SALE_ITEMS, lambda p: card_image(thumb_src(p)), lambda p: disp_name(p, 'ja'),
                             lambda p: brand_disp(p, 'ja'), esc, SHOP['name'], org_node, BASE, TODAY, _ye['from'], _ye['to'],
                             '<span class="shipwhen">オンラインのご注文は、決済確認後3日以内（定休日を除く）に発送します。</span>' + ye_ship_note('ja', inline=True))   # 12/26〜1/6 は site_notice_js が SHIPWIN の文に差し替える
print('[sale] /sale/ に並べた点数: %d' % SALE_COUNT)

# ---------- 川越で古着屋を探している人向けの案内ページ（AI検索・検索エンジン対策 2026-10-06） ----------
# AIや検索で「川越 古着屋」と聞かれたときに、そのまま答えになる文章を1ページにまとめる。
# 他店との比較や「川越で一番」などの言い切りは書かない（景表法・事実確認できないため）。
_pr = sorted(site_price(p) for p in avail_live)
GUIDE = {
 'ja': {
  'path': '/guide/', 'title': '川越で古着屋を探している方へ｜古着屋 小判鮫（川越・元町の古民家）',
  'desc': '埼玉県川越市元町の古民家古着屋 小判鮫の案内。場所・営業時間・定休日・扱っている古着・価格帯・通販の買い方をまとめました。',
  'h1': '川越で古着屋を探している方へ',
  'lead': '古着屋 小判鮫（こばんざめ／KOBANZAME）は、埼玉県川越市元町にある古着屋です。築約80年の古民家をそのまま使った店内に、国内外で買い付けたヴィンテージ古着と、オリジナルのリメイクアクセサリー「GAW」を並べています。川越観光のついでに立ち寄っていただける場所です。',
  'secs': [
   ('場所と営業時間', f'住所は{ADDR["ja"]}。蔵造りの町並みと同じ、川越の元町エリアにあります。' + ('営業は13:00〜20:00（7〜8月は22:00まで）、定休日は毎週月曜日です（祝日の月曜は営業）' if NEWHOURS else '営業は12:00〜20:00、定休日は毎週月曜日・火曜日です' + ('（2026年11月1日からは火曜〜日曜の13:00〜20:00・月曜定休）' if NOTICE else '')) + f'。臨時の休みや営業時間の変更はInstagram（{SHOP["ig_handle"]}）でお知らせします。'),
   ('どんな古着があるか', 'アメリカ・ヨーロッパなどのヴィンテージ古着を中心に、メンズ・レディースの両方を扱っています。アウター、シャツやTシャツ、ワンピース、靴、小物まで。ブランドや流行ではなく、素材・質感・その一点にしかない雰囲気で選んでいるので、すべて一点ものです。'),
   ('価格の目安', (f'このサイトに掲載中の一点ものは、{money(_pr[0], "ja")}〜{money(_pr[-1], "ja")}（税込・送料込み）です。店頭の価格は商品ごとに異なります。' if _pr else '価格は商品ごとに異なります。サイトに掲載中の商品ページでご確認ください。')),
   ('新着入荷', '毎週水曜日に新しい一点ものが入ります。このサイトにも水曜日の夜（20時台）に新着を掲載しています。'),
   ('GAW（オリジナルのリメイクアクセサリー）', '古いスプーンなどの素材を、ペンダントやバングルなどに作り直した、小判鮫オリジナルのアクセサリーです。こちらも一点ものです。'),
   ('取り置きについて', 'すべて一点ものなので、サイト・店頭ともお取り置きはしていません。先着順です。気になる一点は、お早めにご来店いただくか、このサイトからご購入ください。'),
   ('遠くて行けないとき', 'このサイトに載っている商品は、クレジットカード（Square決済）でそのまま購入できます。送料込みで、決済確認後3日以内（' + '定休日' + 'を除く）に川越の店舗から発送します。メルカリShopsでも販売しています。'),
   ('サイズ選びのコツ', '実寸は平置きで測っています。お手持ちのいちばん気に入っている服の身幅（脇の下から脇の下まで）を測って比べると、サイズの失敗が減ります。トップページの「手持ちの服の身幅」に数字を入れると、近いサイズの服だけを表示できます。'),
  ],
  'faq': [
   ('川越の小判鮫はどこにありますか？', f'{ADDR["ja"]}にあります。築約80年の古民家で営業している古着屋です。'),
   ('定休日はいつですか？', ('毎週月曜日が定休日です（祝日の月曜は営業）。営業時間は13:00〜20:00（7〜8月は22:00まで）です。臨時休業はInstagramでお知らせします。' if NEWHOURS else '毎週月曜日・火曜日が定休日です。営業時間は12:00〜20:00です。' + ('2026年11月1日からは、火曜〜日曜の13:00〜20:00営業・月曜定休になります。' if NOTICE else ''))),
   ('メンズもレディースもありますか？', 'あります。メンズ・レディースどちらのヴィンテージ古着も扱っています。'),
   ('新しい商品はいつ入りますか？', '毎週水曜日に新着が入ります。'),
   ('川越まで行けなくても買えますか？', 'このサイトからクレジットカードで購入できます（送料込み）。メルカリShopsでも販売しています。'),
  ],
  'cta': '掲載中の一点ものを見る', 'back': '/#list', 'crumb': '川越の古着屋 案内',
 },
 'en': {
  'path': '/en/guide/', 'title': 'Looking for a vintage shop in Kawagoe? | Kobanzame',
  'desc': 'A guide to Kobanzame, a vintage clothing shop in an old wooden house in Motomachi, Kawagoe, Saitama: location, hours, what we carry, prices and buying online.',
  'h1': 'Looking for a vintage shop in Kawagoe?',
  'lead': 'Kobanzame is a vintage clothing shop in Motomachi, Kawagoe, Saitama, set in an 80-year-old wooden house. We carry vintage clothing sourced in Japan and abroad, and GAW, our own line of remade accessories. It is an easy stop while you explore Kawagoe.',
  'secs': [
   ('Location and hours', f'{ADDR["en"]}, in the Motomachi area of Kawagoe, the same area as Kawagoe’s old kurazukuri (clay-walled merchant house) streets. ' + ('Open 13:00–20:00 (until 22:00 in July–August), closed every Monday except public holidays' if NEWHOURS else 'Open 12:00–20:00, closed every Monday and Tuesday' + (' (from 1 November 2026: Tuesday–Sunday 13:00–20:00, closed Mondays)' if NOTICE else '')) + f'. Changes are announced on Instagram ({SHOP["ig_handle"]}).'),
   ('What you will find', 'Mostly vintage clothing from the US and Europe, for men and women: outerwear, shirts and tees, dresses, shoes and small goods. We choose by material, texture and the feel of each piece rather than brand or trend, so everything is one of a kind.'),
   ('Prices', (f'Pieces listed on this site range from {money(_pr[0], "en")} to {money(_pr[-1], "en")} (tax and domestic shipping included). In-store prices vary by item.' if _pr else 'Prices vary by item. See each item page on this site.')),
   ('New arrivals', 'New pieces arrive every Wednesday, and go up on this site on Wednesday evening (around 8 pm, Japan time).'),
   ('GAW', 'Our own accessory line: old materials such as spoons remade into pendants, bangles and more. Each one is one of a kind.'),
   ('Holding a piece', 'Every piece is one of a kind, so we do not hold items, online or in the shop. First come, first served.'),
   ('Buying online', 'Pieces on this site can be bought by credit card through Square. Online checkout ships within Japan; for overseas shipping, please contact us before buying. Overseas delivery can take 1–2 weeks, and import duties and taxes are paid by the recipient on delivery.'),
  ],
  'faq': [
   ('Where is Kobanzame?', f'At {ADDR["en"]}, in an 80-year-old wooden house.'),
   ('When is it closed?', ('Every Monday (open on public holidays). Open 13:00–20:00 Tuesday to Sunday, until 22:00 in July–August.' if NEWHOURS else 'Every Monday and Tuesday. Open 12:00–20:00 on other days.' + (' From 1 November 2026: Tuesday–Sunday 13:00–20:00, closed Mondays.' if NOTICE else ''))),
   ('Do you have both men\'s and women\'s clothing?', 'Yes, both.'),
   ('When do new pieces arrive?', 'Every Wednesday.'),
   ('Can I shop tax-free?', 'Tax-free shopping is not available at our shop. Prices include Japanese consumption tax.'),   # 2026-11-03 龍さん決定B（確認が済むまで）
  ],
  'cta': 'See the pieces', 'back': '/en/#list', 'crumb': 'Kawagoe vintage guide',
 },
}
for lang, g in GUIDE.items():
    P = pre(lang)
    g_faq_ld = {'@type': 'FAQPage', '@id': BASE + g['path'] + '#faq',
                'mainEntity': [{'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in g['faq']]}
    g_ld = {'@context': 'https://schema.org', '@graph': [
        org_node(), g_faq_ld,
        {'@type': 'WebPage', '@id': BASE + g['path'] + '#page', 'url': BASE + g['path'], 'name': g['title'], 'inLanguage': lang,
         'about': {'@id': BASE + '/#store'}, **verified_modified_fields(g['path'])},
        {'@type': 'BreadcrumbList', 'itemListElement': [
            {'@type': 'ListItem', 'position': 1, 'name': 'HOME', 'item': BASE + P + '/'},
            {'@type': 'ListItem', 'position': 2, 'name': g['crumb'], 'item': BASE + g['path']}]}]}
    # S-1129-04（Codex の指摘）：ガイドの本文・Q&A も wrap_ship を通す（通さないと、11/24〜12/3 も「3日以内」のままで、発送日の案内が他のページとずれる）
    guide_updates = new_year_notice(lang) + jan11_notice(lang) + f'<p><a href="{P}/news/">{esc("臨時休業・営業時間・入荷日の最新情報は公式のお知らせで確認" if lang == "ja" else "See official news for holiday hours and changes to opening or arrival dates")}</a></p>\n'
    guide_contact = f'<p><a href="mailto:{esc(SHOP["email"])}">{esc("商品についてメールで問い合わせる" if lang == "ja" else "Email us about an item or overseas shipping")}</a></p>\n'
    secs = ''.join(f'  <h2>{esc(h)}</h2><p>{wrap_ship(esc(b))}</p>\n' + (guide_updates if i == 0 else '') + (guide_contact if h == ('遠くて行けないとき' if lang == 'ja' else 'Buying online') else '') for i, (h, b) in enumerate(g['secs']))
    gfaq = ''.join(f'  <details><summary>{esc(q)}</summary><p>{wrap_ship(esc(a))}</p></details>\n' for q, a in g['faq'])
    write(g['path'] + 'index.html', head(lang, g['title'], g['desc'], g['path'], extra_ld=g_ld) + f'''
<main class="wrap page">
  <h1>{esc(g['h1'])}</h1>
  <p>{esc(g['lead'])}</p>
{secs}  <section class="faq" id="faq"><h2>Q&amp;A</h2>
{gfaq}  </section>
  <p style="margin-top:28px"><a class="btn" href="{g['back']}">{esc(g['cta'])}</a></p>
</main>
''' + foot(lang))

# ---------- カートのページ（/cart/・/en/cart/・検索には出さない） ----------
for _cl in LANGS:
    _c = CART_PAGE[_cl]
    _cpath = pre(_cl) + '/cart/'
    write(_cpath + 'index.html', head(_cl, _c['title'], _c['title'], _cpath, noindex=True, extra_preconnect=(CART_PRECONNECT if buy_via_cart() else None)) + f"""
<main class="wrap page" id="cartpage">
  <h1>{esc(_c['h1'])}</h1>
  <p class="cartmsg" id="cartmsg" hidden></p>
  <div id="cartempty"><p>{esc(CART_T[_cl]['empty'])}</p><p><a class="btn" href="{pre(_cl)}/#list">{esc(_c['back'])}</a></p></div>
  <div id="cartbox" hidden>
    <ul class="cartlist" id="cartlist"></ul>
    <div class="carttotal"><span>{esc(CART_T[_cl]['total'])}</span><span id="carttotal"></span></div>
    {bf_note(_cl, 'cart')}{ye_ship_note(_cl)}
    <p class="ship cartship" style="margin:0 0 12px">{wrap_ship(esc(_c['ship']))}</p>
    {pay_note(_cl)}
    <button type="button" class="btn kin" id="cartgo" style="width:100%">{esc(_c['go'])}</button>
    <ul class="assure" style="margin-top:12px">{''.join(f'<li>{esc(x)}</li>' for x in _c['notes'])}</ul>
    <p class="cartlegal" style="margin-top:12px;font-size:12px"><a href="{pre(_cl)}/tokushoho/">{'特定商取引法に基づく表記' if _cl == 'ja' else tr(_cl, 'Specified Commercial Transactions Act notice')}</a></p>
  </div>
</main>
""" + foot(_cl))

# ---------- /automation/：2026-11-02 に「お店の仕組みづくり」として作り、2026-11-07 に小判鮫サポートの販売ページへ作り替え（URL は同じ） ----------
import urllib.parse
AUTO_MAIL = 'kobanzame.support@gmail.com'   # 予備の連絡先（申し込みは LINE が主）
# ---------- 小判鮫サポートの販売ページ（/automation/）----------
# 2026-11-17 に見せ方を作り直し（URL は同じ）。urllib.parse と AUTO_MAIL はこの上（2026-11-07 版）の定義をそのまま使う。
# 見せ方の決まり（2026-11-17 龍さん）：
#  ・1区切り1メッセージ（見出し1行＋短い文）。区切りの間は大きくあける。数字は大きく、説明は小さく。
#  ・スマホで縦に1枚ずつ（料金を横に3つ並べない）。
#  ・難しい言葉を使わない（伴走・導入・連携・最適化・DX・松竹梅は使わない）。
#  ・言い切り（必ず・絶対・◯割減）は使わない。他店やお客さまの名前は書かない。Square は前に出さない（スタートパックで一言だけ）。
# 値段・文言はこの SUPPORT と SUPPORT_TAX_NOTE・SUPPORT_COUNT_NOTE だけで変える（HTML は手で直さない）。金額はすべて税抜。
SUPPORT_LINE = 'https://line.me/R/ti/p/@161gjpew'   # 小判鮫サポートの LINE（「個別の見本を申し込む」用。ID @161gjpew）
# 「まず見本を見る（無料）」の飛び先。小判鮫サポートの仕組みで作った、説明文＋採寸表のある実際の商品ページ（在庫中・NANUK ニットカーディガン）。
# 在庫が売り切れて見られなくなったら、別の掲載中の商品ページ（実寸のある物）に差し替える。
SUPPORT_SAMPLE = BASE + '/journal/k11546-nanuk/'
SUPPORT_TAX_NOTE = '金額はすべて税抜です（消費税が別にかかります）。'
SUPPORT_COUNT_NOTE = '点数の数え方：下書きまで作った商品を数えます。「NG」にした物も数えます（こちらの都合で作り直した物は数えません）。'
SUPPORT = {
  'path': '/automation/',
  # 2026-12-03 ChatGPT P-1203-02 と相談して入口を変えた（龍さん「売り物が整ってるか確かめて進めて」）：
  #  最初に売るのは「出品作業を短くする（写真30点パック）」。自社ウェブ・月額は下に残す。自社サイトの売上を実績のように見せない。
  'title': '古着の出品作業を、もっと短く。｜小判鮫サポート',
  'desc': '川越の古着屋「小判鮫」が自分の店で使っている出品の仕組みを、ほかの古着屋さんにも。商品の写真や実寸から、説明文と採寸表の下書きを作ります。今の販売サイトのままで使えます。写真30点パック 3,000円（税抜）。',
  # ① いちばん上
  'h1': '古着の出品作業を、もっと短く。',
  'hero_sub': '古着の写真と実寸から、商品説明と採寸表を。今の販売先はそのままで。',
  'cta': '説明文と採寸表の見本を見る',        # ①の見本カードと同じ商品ページ（説明文＋採寸表の実物）へ
  'cta_line': '自分の店の見本を頼む（LINE）',  # LINE で、あなたのお店用の見本を申し込む
  'biz': 'お店・事業者さま向けのサービスです。',
  # ①の説明のすぐ下に出す「実物の見本」カード（実際の出品例 K11546 NANUK・写真は元画像=v2_でない 01.jpg。売れた後も見本として読めるよう「在庫中」は固定で書かない）
  'sample_card': {
    'img': '/assets/products/k11546/01.jpg',
    'alt': '小判鮫サポートで作った実際の出品例。NANUK ネイビー ニットカーディガンの商品写真（品番 K11546）',
    'name': 'NANUK ネイビー ニットカーディガン（品番 K11546）',
    'excerpt': '素材：ウール50%・アクリル50%。色：ネイビー地・フェアアイル調マルチカラー幾何学柄（赤・グレー・白・緑・紫）。状態：ピリング（毛玉）多数、正面中央に毛羽立ち・ほつれ、内側にスナッグ多数。',
    'size': '実寸　身幅58cm・着丈71cm・肩幅59cm',
    'note': 'これは小判鮫サポートの仕組みで作った実際の出品例（商品ページ）です。ボタンから全体を見られます。',
  },
  # ② できること（絵文字, 見出し, 説明）
  'cando': [
    ('✍️', '説明文と採寸表の下書きを作る', '商品の写真と実寸を送ると、説明文と採寸表の下書きが届きます。載せるかどうかは、お店で決めます。'),
    ('🛒', '今の販売サイトのまま', 'メルカリ用のデータもお返しします。販売サイトを変える必要はありません。'),
    ('🏠', '必要になったら、自社ウェブも', '売れたら在庫が0になる自社ウェブや、在庫の仕組みもお手伝いできます。'),
  ],
  # ③ 時間
  'time_big': '閉店後の45分が、0分に。',
  'time_mid': '売上をまとめて在庫表を直す作業は、自動になりました。',
  'time_tiny': '小判鮫の店主の記録（2026年10月・1営業日45分以上・少なめに見た数字）',
  # ④ お金（月に30万円売るお店の場合）
  'money_big': '月30万円売ると、手数料などはこれだけ。',
  # (名前, 金額, 内訳, これが小判鮫か)
  'money_rows': [
    ('売上の10%を取られるサイト', '30,000円', '', False),
    ('小判鮫サポート「ひとりで」', '12,780円', '月額1,980円＋カード決済3.6%で計算。出品料は別です（使った分だけ・ふつう出品1点300円）。1回の買い物6,000円・月50件として計算しています。', True),
    ('「ひとりで」＋出品も50点頼む場合', '27,780円', '上の12,780円に、ふつう出品300円×50点＝15,000円を足した金額です。', True),
  ],
  'money_tiny': '売上が大きいほど差が開きます（月50万円なら 50,000円 と 19,980円）。',
  # ⑤ まず試す（名前, 金額, 説明）
  'try_h': 'まず試す',
  'try_sub': 'どれも、続けなくて大丈夫です。',
  'try_cards': [
    ('写真30点パック', '3,000円', '送るもの：商品の写真と実寸。返るもの：商品説明・採寸表・メルカリ用データ。30点 3,000円（税抜）・継続契約なし。'),
    ('見本を見る', '0円', '小判鮫で実際に使っている説明文と採寸表の見本をお送りします。商品の写真と実寸をいただければ、あなたのお店の見本も作れます（写真10枚ほど・約5日）。'),
    ('スタートパック', '9,800円（1か月）', 'あなたのお店のウェブを1か月使えます。売れたら在庫0・LINEでお知らせ、まで体験できます。カード決済（Square）の登録もお手伝いします。自動で続きません。'),
  ],
  # 自社サイトの売上はまだ小さいので、売上が増える実績のようには書かない（2026-12-03 ChatGPT P-1203-02）
  'honest': '小判鮫では、この仕組みを実際の店の運営に使っています。今確かめられている効果は、出品や売上・在庫の作業が減ったことです。自社ウェブで売上が増えるかは、まだ確かめている途中で、売上が増えることを約束するサービスではありません。',
  'money_show': False,   # 手数料の比べ（月30万円の例）は 12/4〜12/17 の営業試験のあいだ出さない（出品料を含まない例のため）
  # ⑥ 続けるなら（名前, 金額, 小さな但し書き, 中身）
  'keep_h': '続けるなら',
  'keep_sub': '続けるプランは、どれも初期費用0円です。月額のほかに、出品を頼んだ分の出品料がかかります（税抜）。',
  'keep_cards': [
    ('ひとりで', '月1,980円', 'ネットの売上が月6万円未満の月は0円。', 'お店のウェブ・決済・在庫0の自動・LINEのお知らせ・仕組みの見守り。相談はLINEで、返事は2日以内。'),
    ('いっしょに', '月14,800円', '最低6か月。', 'ひとりでの中身に加えて、月1回オンラインで相談。在庫・売上の台帳／経理／SNS自動投稿などの仕組みを3つまで。'),
    ('まるごとプロデュース', '月49,800円', '最低6か月。', 'いっしょにの中身に加えて、月1回お店に伺います（交通費は場所によりご相談）。売れ筋と値付けの目安を毎月お届けします。'),
  ],
  # ⑦ 出品の料金（使った分だけ）（名前, 金額, 説明）
  'list_h': '出品の料金',
  'list_sub': '使った分だけ。',
  'list_cards': [
    ('ふつう出品', '1点 300円', '商品文・採寸表・サイト掲載・メルカリ用データ。'),
    ('熱量出品', '1点 800円', 'ふつう出品に加えて、店主のひとこと・お店の言葉で書く・年代や素材の下調べ。'),
  ],
  # モニターは「条件つきの別のプラン」。条件（先着3店・3か月・使っているお店として紹介）を値段より先に書く。
  # 「通常・定価・今だけ・◯円→◯円・おトク・割引」や取消線は使わない（2026-11-17 龍さん）。(名前, 条件, 金額)
  'monitor': ('モニター', '条件：先着3店・3か月・使っているお店として紹介させていただくこと。', 'ふつう出品 1点 50円／熱量出品 1点 150円'),
  # ⑧ やめたいとき・Q&A
  'stop_h': 'やめたいとき・よくあるご質問',
  'stop_p': 'ひとりでは、毎月いつでもやめられます。いっしょに・まるごとプロデュースは、最低6か月です。やめても仕組みはお店に残ります（直しと改善は止まります）。',
  # 2026-11-26：Manus のレビュー（営業メールから来た人がつまずかない5問）を足した。言い切りすぎない・料金は条件ごと書く。
  'faq': [('AIはどこまで作りますか？', '商品の写真と実寸から、商品の説明文と採寸表の下書きを作ります。お店は中身を見て、気になる下書きだけ「NG」と返せば大丈夫です。載せるかどうかの最後の判断は、お店でお願いします。'),
          ('写真やお客さまの情報をAIに送っても大丈夫ですか？', '送っていただくのは、商品の写真と採寸に要る情報だけです。お客さまの名前・住所・電話番号などは送らないでください。写真は弊社（株式会社プラグ）のGoogleドライブに保存し、ご契約の期間が終わるまで保管します。期間が終わったら消します。'),
          ('料金は？　売れなかった月は？', '続けるプランは初期費用0円です。ひとりでは月1,980円（税抜）で、ネットの売上が月6万円未満の月は0円です。お試しはスタートパック9,800円（1か月・自動で続きません）。別に、出品を頼んだ分の出品料（1点300円〜・税抜）がかかります。'),
          ('途中でやめられますか？　データはどうなりますか？', 'ひとりでは毎月いつでもやめられます。いっしょに・まるごとプロデュースは最低6か月です。やめても仕組みはお店に残ります（直しと改善は止まります）。データは小判鮫サポートの公式LINEでお渡しします。くわしい渡し方・消し方は、お申し込みのあとに別にご案内します。'),
          ('在庫の間違いや二重販売は起きませんか？', '売れた商品は在庫が自動で0になり、LINEでお知らせが届きます。ただ、店頭やほかの売り場でほぼ同時に売れることはあり、ゼロにはできません。注文が入ったら、お店でも在庫を確かめてください。'),
          ('パソコンやプログラミングの知識は要りますか？', '要りません。お店がするのは、商品の写真を撮り、実寸を添えて送ることと、気になる下書きだけ「NG」と返すことです。'),
          ('どんな道具が要りますか？', 'スマホとLINE、Googleのアカウントがあれば始められます。'),
          ('どこの地域でも頼めますか？', '全国どこでも伺います（沖縄でも）。打ち合わせはオンラインでもできます。訪問の交通費は、場所に合わせてご相談します。')],
}
_a = SUPPORT
_a_ld = {'@context': 'https://schema.org', '@graph': [
    org_node(),
    {'@type': 'FAQPage', '@id': BASE + _a['path'] + '#faq',
     'mainEntity': [{'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in _a['faq']]},
    {'@type': 'WebPage', '@id': BASE + _a['path'] + '#page', 'url': BASE + _a['path'], 'name': _a['title'], 'inLanguage': 'ja', **verified_modified_fields(_a['path'])},
    {'@type': 'BreadcrumbList', 'itemListElement': [
        {'@type': 'ListItem', 'position': 1, 'name': 'HOME', 'item': BASE + '/'},
        {'@type': 'ListItem', 'position': 2, 'name': '小判鮫サポート', 'item': BASE + _a['path']}]}]}
_a_mailto = 'mailto:' + AUTO_MAIL + '?subject=' + urllib.parse.quote('小判鮫サポートの見本（無料）')
_a_cando = ''.join(f'<div class="sp-do"><span class="sp-em">{esc(em)}</span><b>{esc(t)}</b><p>{esc(d)}</p></div>' for em, t, d in _a['cando'])
_a_money = ''.join(f'<div class="sp-cmp-row{" sp-cmp-ours" if ours else ""}"><span class="sp-cmp-name">{esc(nm)}</span><span class="sp-cmp-num">{esc(num)}</span>' + (f'<span class="sp-cmp-sub">{esc(sub)}</span>' if sub else '') + '</div>' for nm, num, sub, ours in _a['money_rows'])
_a_try = ''.join(f'<div class="sp-card"><span class="sp-nm">{esc(nm)}</span><span class="sp-pr">{esc(pr)}</span><p class="sp-ds">{esc(ds)}</p></div>' for nm, pr, ds in _a['try_cards'])
_a_keep = ''.join(f'<div class="sp-card"><span class="sp-nm">{esc(nm)}</span><span class="sp-pr">{esc(pr)}</span><span class="sp-cond">{esc(cond)}</span><p class="sp-ds">{esc(ds)}</p></div>' for nm, pr, cond, ds in _a['keep_cards'])
_a_list = ''.join(f'<div class="sp-card"><span class="sp-nm">{esc(nm)}</span><span class="sp-pr">{esc(pr)}</span><p class="sp-ds">{esc(ds)}</p></div>' for nm, pr, ds in _a['list_cards'])
_a_money_sec = (f'''  <section class="sp-sec sp-money">
    <p class="sp-big">{esc(_a['money_big'])}</p>
    <div class="sp-cmp">{_a_money}</div>
    <p class="sp-tiny">{esc(_a['money_tiny'])}</p>
  </section>
''' if _a.get('money_show', True) else '')
_mn = _a['monitor']
_a_monitor = f'<div class="sp-card sp-mon"><span class="sp-tag">条件つきの別プラン</span><span class="sp-nm">{esc(_mn[0])}</span><p class="sp-cond-lead">{esc(_mn[1])}</p><span class="sp-pr2">{esc(_mn[2])}</span></div>'
_a_faq = ''.join(f'    <details><summary>{esc(q)}</summary><p>{esc(a)}</p></details>\n' for q, a in _a['faq'])
_sc = _a['sample_card']
_a_excard = (f'<figure class="sp-ex"><img src="{_sc["img"]}" alt="{esc(_sc["alt"])}" decoding="async">'
             f'<figcaption class="sp-ex-body"><span class="sp-ex-tag">これが見本（実際に作ったもの）</span>'
             f'<b class="sp-ex-name">{esc(_sc["name"])}</b>'
             f'<p class="sp-ex-ds">{esc(_sc["excerpt"])}</p>'
             f'<p class="sp-ex-size">{esc(_sc["size"])}</p>'
             f'<span class="sp-ex-note">{esc(_sc["note"])}</span></figcaption></figure>')
write(_a['path'] + 'index.html', head('ja', _a['title'], _a['desc'], _a['path'], extra_ld=_a_ld) + f"""
<style>
.sp{{font-family:"Hiragino Kaku Gothic ProN","Hiragino Sans","Noto Sans JP","Yu Gothic",Meiryo,sans-serif;color:#1d1d1f;letter-spacing:.02em}}
.sp h1,.sp h2{{font-family:inherit}}
.sp-sec{{margin:60px 0}}
.sp-h{{font-size:22px;font-weight:800;text-align:center;margin:0 0 6px;line-height:1.4}}
.sp-h-sub{{text-align:center;font-size:14px;color:#555;margin:0 0 24px}}
.sp-hero{{background:linear-gradient(160deg,#fff7e8 0%,#eaf5ff 100%);border-radius:22px;padding:40px 22px 34px;margin:14px 0 56px;text-align:center}}
.sp-hero h1{{font-size:clamp(27px,7.6vw,40px);line-height:1.4;font-weight:800;margin:0 0 14px;letter-spacing:.01em}}
.sp-hero .sp-sub{{font-size:15px;color:#333;font-weight:700;margin:0 0 24px;line-height:1.8}}
.sp-cta{{display:inline-flex;align-items:center;justify-content:center;min-height:60px;padding:0 28px;border-radius:999px;background:#1d1d1f;color:#fff;font-size:17px;font-weight:800;text-decoration:none;letter-spacing:.03em;max-width:100%}}
.sp-cta-sub{{display:inline-flex;align-items:center;justify-content:center;min-height:50px;padding:0 24px;border-radius:999px;background:#06c755;color:#fff;font-size:15px;font-weight:800;text-decoration:none;letter-spacing:.03em;max-width:100%}}
.sp-cta-row{{display:flex;flex-direction:column;align-items:center;gap:12px}}
.sp-ex{{background:#fff;border:1px solid #e8e8e8;border-radius:16px;padding:14px;margin:0 0 22px;text-align:left;box-shadow:0 1px 6px rgba(0,0,0,.06)}}
.sp-ex img{{width:100%;max-height:260px;object-fit:cover;border-radius:10px;display:block}}
.sp-ex-body{{padding:12px 4px 2px;margin:0}}
.sp-ex-tag{{display:inline-block;background:#1d1d1f;color:#fff;font-size:11px;font-weight:800;border-radius:999px;padding:3px 10px;margin:0 0 8px;letter-spacing:.03em}}
.sp-ex-name{{font-size:15px;font-weight:800;display:block;line-height:1.5;margin:0 0 6px}}
.sp-ex-ds{{font-size:13px;color:#444;line-height:1.85;margin:0 0 6px}}
.sp-ex-size{{font-size:13px;font-weight:700;color:#1d1d1f;margin:0 0 6px}}
.sp-ex-note{{font-size:11px;color:#777;line-height:1.7;margin:0}}
.sp-biz{{font-size:12px;color:#666;margin:18px 0 0}}
.sp-cando{{display:grid;gap:18px}}
.sp-do{{background:#fff;border:1px solid #ececec;border-radius:16px;padding:20px;box-shadow:0 1px 5px rgba(0,0,0,.04)}}
.sp-do .sp-em{{font-size:30px;display:block;margin-bottom:8px;line-height:1}}
.sp-do b{{font-size:18px;font-weight:800;display:block;margin-bottom:6px;line-height:1.5}}
.sp-do p{{margin:0;font-size:14px;color:#444;line-height:1.8}}
.sp-big{{font-size:clamp(26px,7.2vw,37px);font-weight:800;text-align:center;line-height:1.4;margin:0 0 16px}}
.sp-mid{{text-align:center;font-size:15px;color:#333;margin:0 0 10px;line-height:1.8}}
.sp-tiny{{text-align:center;font-size:12px;color:#888;margin:14px 0 0;line-height:1.8}}
.sp-cmp{{display:grid;gap:12px;margin:0}}
.sp-cmp-row{{background:#f6f7f9;border-radius:16px;padding:18px 20px;display:grid;gap:4px}}
.sp-cmp-ours{{background:#eafaef;border:2px solid #06c755}}
.sp-cmp-name{{font-size:14px;font-weight:700;color:#333}}
.sp-cmp-num{{font-size:clamp(28px,8vw,36px);font-weight:800;line-height:1.1;font-variant-numeric:tabular-nums}}
.sp-cmp-sub{{font-size:12px;color:#666}}
.sp-cards{{display:grid;gap:16px}}
.sp-card{{background:#fff;border:1px solid #e8e8e8;border-radius:16px;padding:20px}}
.sp-nm{{font-size:17px;font-weight:800;display:block}}
.sp-cond{{display:block;font-size:12px;color:#777;margin-top:2px}}
.sp-cond-lead{{font-size:13px;color:#444;margin:8px 0 4px;line-height:1.8}}
.sp-pr{{font-size:clamp(24px,6.4vw,30px);font-weight:800;line-height:1.2;display:block;margin:8px 0;font-variant-numeric:tabular-nums}}
.sp-pr2{{font-size:17px;font-weight:800;line-height:1.6;display:block;margin:8px 0}}
.sp-ds{{margin:0;font-size:14px;color:#444;line-height:1.9}}
.sp-mon{{border:2px dashed #cda43a;background:#fffdf4}}
.sp-tag{{display:inline-block;background:#cda43a;color:#fff;font-size:11px;font-weight:800;border-radius:999px;padding:3px 12px;margin-bottom:10px;letter-spacing:.03em}}
.sp-ctawrap{{text-align:center;margin:26px 0 6px}}
.sp-sample{{text-align:center;font-size:13px;margin:12px 0 0}}
.sp-sample a{{color:#0b4a80;font-weight:700}}
.sp-note{{font-size:12px;color:#555;margin:18px 0 0;line-height:1.9}}
.sp-stop{{background:#f6f7f9;border-radius:16px;padding:18px 20px;font-size:15px;line-height:1.95;margin:0 0 10px}}
.sp-stop p{{margin:0}}
.sp .faq details{{border-bottom:1px solid #e5e5e5;padding:12px 2px}}
.sp .faq summary{{font-weight:700;font-size:15px}}
.sp .faq p{{margin:8px 0 0;font-size:14px;color:#444;line-height:1.9}}
.util .nb{{display:none}}   /* 店の臨時休業などの帯は、サポートのページでは出さない（2026-12-03） */
.sp-contact{{text-align:center;font-size:13px;color:#555;margin:48px 0 8px;line-height:1.95}}
</style>
<main class="wrap page sp">
  <section class="sp-hero">
    <h1>{esc(_a['h1'])}</h1>
    <p class="sp-sub">{esc(_a['hero_sub'])}</p>
    {_a_excard}
    <div class="sp-cta-row"><a class="sp-cta" href="{SUPPORT_SAMPLE}">{esc(_a['cta'])}</a><a class="sp-cta-sub" href="{SUPPORT_LINE}" rel="noopener">{esc(_a['cta_line'])}</a></div>
    <p class="sp-biz">{esc(_a['biz'])}</p>
  </section>

  <section class="sp-sec sp-cando">{_a_cando}</section>

{_a_money_sec}
  <section class="sp-sec">
    <h2 class="sp-h">{esc(_a['try_h'])}</h2>
    <p class="sp-h-sub">{esc(_a['try_sub'])}</p>
    <div class="sp-cards">{_a_try}</div>
    <div class="sp-ctawrap sp-cta-row"><a class="sp-cta" href="{SUPPORT_SAMPLE}">{esc(_a['cta'])}</a><a class="sp-cta-sub" href="{SUPPORT_LINE}" rel="noopener">{esc(_a['cta_line'])}</a></div>
    <p class="sp-note">{esc(_a['honest'])}</p>
  </section>

  <section class="sp-sec">
    <h2 class="sp-h">{esc(_a['keep_h'])}</h2>
    <p class="sp-h-sub">{esc(_a['keep_sub'])}</p>
    <div class="sp-cards">{_a_keep}</div>
  </section>

  <section class="sp-sec">
    <h2 class="sp-h">{esc(_a['list_h'])}</h2>
    <p class="sp-h-sub">{esc(_a['list_sub'])}</p>
    <div class="sp-cards">{_a_list}{_a_monitor}</div>
    <p class="sp-note">{esc(SUPPORT_COUNT_NOTE)}<br>{esc(SUPPORT_TAX_NOTE)}</p>
  </section>

  <section class="sp-sec sp-time">
    <p class="sp-big">{esc(_a['time_big'])}</p>
    <p class="sp-mid">{esc(_a['time_mid'])}</p>
    <p class="sp-tiny">{esc(_a['time_tiny'])}</p>
  </section>

  <section class="sp-sec">
    <h2 class="sp-h">{esc(_a['stop_h'])}</h2>
    <div class="sp-stop"><p>{esc(_a['stop_p'])}</p></div>
    <div class="faq" id="faq">
{_a_faq}    </div>
  </section>

  <p class="sp-contact">LINEが使えないときは：<a href="{_a_mailto}">{esc(AUTO_MAIL)}</a><br>株式会社プラグ 小判鮫サポート ・ <a href="/tokushoho/">会社の情報（特定商取引法に基づく表記）</a></p>
</main>
""" + foot('ja'))

# ---------- 委託・共同売場の月末精算（/seisan/）：2026-12-07 オーナーの指示「委託精算を1番に売る」（チャッピー P-1207-01・計画書 v4）----------
# 値段・文言はこの SEISAN だけで変える（HTML は手で直さない）。金額は税抜。言い切り・他店の名前・効果の約束は書かない。
SEISAN = {
  'path': '/seisan/',
  'title': '委託・共同売場の月末精算を、自動に。｜小判鮫サポート',
  'desc': '委託販売・共同売場のお店へ。レジの売上記録から、作家さん・持ち主ごとの精算表を毎月作ります。川越の古着屋「小判鮫」の店主が、友人と共同でやっている売場で使っている仕組み。初期49,800円（税込54,780円）＋月4,980円（税込5,478円）。',
  'eyebrow': '委託販売・共同売場を運営するお店へ',
  'h1': '月末の売上を、持ち主ごとの確認明細に。',
  'sub': 'レジの売上記録から、作家さん・持ち主ごとの精算表を作ります。川越の古着屋「小判鮫」の店主が、友人と共同でやっている売場で使っている仕組みです。',
  'video': '/assets/support/seisan_mihon.mp4?v=20261229',
  'poster': '/assets/support/seisan_mihon_poster.jpg?v=20261229',
  'video_note': '17秒の説明用見本（架空データで売上を振り分け、合計する例です。手数料・返品等は別途確認。作業時間や導入成果を示すものではありません）',
  'cta_line': 'うちの店でも使えるか聞いてみる',
  'cta_sub': 'LINEで15分・無料・資料はいりません',
  'cta_fit': 'Square に対応。お店の設定・持ち主の分け方・売上記録を確認して、導入できるかを無料で確かめます。ほかのレジは CSV で確認します。',
  'cando': [
    ('🏷️', '持ち主を品番で分ける', '品番の頭の文字や印で、どの作家さん・どの持ち主の物かを分けます。品番の付け方が決まっていれば、レジは1台のままで使えます。'),
    ('🧾', '締め日に精算表', '月の締め日に、持ち主ごとの売上・点数・明細の表ができます。そのまま作家さんに渡せる形です。'),
    ('✅', '確定の前に見直せる', '返品・値引き・品番の打ち間違いは、締め日のあとの下書きの表で確かめ、直してから確定します。'),
    ('🔔', '止まったら知らせる', '毎月の集計が動かなかったことに気づいたら、LINE でお知らせします。'),
  ],
  'flow_h': '始めるまでの流れ',
  'flow': [
    ('無料の相談（15分・LINE）', '今の精算のやり方を聞かせてください。資料はいりません。'),
    ('見本を見る（希望するときだけ）', 'レジの書き出し1か月分から、事前に確認した必要な項目だけ（お客さまの名前・連絡先・カード情報などは除いたもの）をいただければ、あなたのお店の精算表の見本を作ってお見せします。'),
    ('お申し込み', '見本と料金に納得してから。ここまでは無料です。'),
    ('設定', '締め日・持ち主の分け方・手数料の計算をお店に合わせて作ります。必要なものがそろってから、目安は2週間です。導入前の照合で問題がないことを確認してから、開始日をご案内します。'),
    ('毎月の運用', '締め日ごとに精算表ができます。'),
  ],
  'fit_h': '使えるお店',
  'fit_list': [
    '品番（または印）で、どの持ち主の物かを分けられるお店',
    'レジから、商品ごとの売上の記録を取り出せるお店（Square も、品番や持ち主の分け方、売上の記録を確認してからつなぎます。ほかのレジは CSV で確かめます）',
    '作家さん・持ち主の人数や、月の売上の件数は、最初の相談でお聞きして確かめます',
  ],
  'price_h': '料金',
  'price_cards': [
    ('はじめるとき', '初期 49,800円', '（税込 54,780円）', 'あなたのお店の精算のきまり（締め日・持ち主の分け方・手数料や棚代の計算）に合わせて作ります。'),
    ('毎月', '月 4,980円', '（税込 5,478円）', '毎月の集計と精算表づくり、止まっていないかの見張り、止まったときの直し、持ち主が増えた・手数料が変わったなどの小さな設定の変更。'),
  ],
  'cancel': 'やめるときは、前の月の末日までに LINE でお知らせください。翌月から月額はかかりません。それまでの精算表はお店に残ります。初期費用は、設定を始める前ならキャンセルできます（設定を始めたあとはお返ししません）。お支払いの方法は、お申し込みのときにご案内します。',
  'honest': '売上を増やすことを約束するサービスではありません。税金の計算・申告はしません（売上の集計と精算表まで）。',
  'data_h': '売上データの扱い',
  'data_p': '売れた日・品番や持ち主の印・金額など、精算に必要な項目だけを使います。重複、返品や値引きの照合に必要な場合は、取引を区別できる番号や内訳も確認し、必要な列は事前にお伝えします。お客さまの名前・連絡先・カード情報など、精算に不要な情報は送る前に除いてください。いただいた記録は精算表を作るためだけに使い、見られるのはお店と小判鮫サポートの担当だけです。やめたときは、こちらの手元の写しを消します。',
  'faq': [
    ('作家さんが何十人いても使えますか？', '持ち主ごとに品番の頭の文字や印を決めておけば、同じ形で分けられます。人数と月の売上の件数は、最初の相談で確かめます。'),
    ('手数料や棚代の計算もできますか？', 'お店のきまり（売上の◯%・月の棚代など）に合わせて計算します。きまりは最初にお聞きして、表に入れます。'),
    ('相談のときに、売上のデータを出す必要はありますか？', 'いりません。見本を見たいときだけ、1か月分の書き出しをお願いしています。'),
    ('やめたいときは？', '前の月の末日までに LINE でお知らせください。翌月から月額はかかりません。それまでの精算表はお店に残ります。'),
  ],
}
_s = SEISAN
_s_mail_body = '委託精算の利用可否を確認したいです。\r\n1. レジ・売上システム（分かる範囲）：\r\n2. 作家さん・持ち主の人数（目安）：\r\n3. 今の精算で困っている作業：\r\n※最初は実データや添付ファイル不要です。'
_s_mailto = 'mailto:' + AUTO_MAIL + '?subject=' + urllib.parse.quote('委託精算の導入可否について') + '&body=' + urllib.parse.quote(_s_mail_body)
_s_ld = {'@context': 'https://schema.org', '@graph': [org_node(),
    {'@type': 'FAQPage', '@id': BASE + _s['path'] + '#faq', 'mainEntity': [{'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in _s['faq']]},
    {'@type': 'WebPage', '@id': BASE + _s['path'] + '#page', 'url': BASE + _s['path'], 'name': _s['title'], 'inLanguage': 'ja', **verified_modified_fields(_s['path'])}]}
_s_cando = ''.join(f'<div class="sp-do"><span class="sp-em">{esc(em)}</span><b>{esc(t)}</b><p>{esc(d)}</p></div>' for em, t, d in _s['cando'])
_s_price = ''.join(f'<div class="sp-card"><span class="sp-nm">{esc(nm)}</span><span class="sp-pr">{esc(pr)}</span><span class="sp-cond">{esc(cond)}</span><p class="sp-ds">{esc(ds)}</p></div>' for nm, pr, cond, ds in _s['price_cards'])
_s_flow = ''.join(f'<li><b>{esc(t)}</b><p>{esc(d)}</p></li>' for t, d in _s['flow'])
_s_fit = ''.join(f'<li>{esc(t)}</li>' for t in _s['fit_list'])
_s_faq = ''.join(f'    <details><summary>{esc(q)}</summary><p>{esc(a)}</p></details>\n' for q, a in _s['faq'])
write(_s['path'] + 'index.html', head('ja', _s['title'], _s['desc'], _s['path'], extra_ld=_s_ld) + f"""
<style>
.sp{{font-family:"Hiragino Kaku Gothic ProN","Hiragino Sans","Noto Sans JP","Yu Gothic",Meiryo,sans-serif;color:#1d1d1f;letter-spacing:.02em}}
.sp-sec{{margin:56px 0}}
.sp-h{{font-size:22px;font-weight:800;text-align:center;margin:0 0 18px;line-height:1.4}}
.sp-hero{{background:linear-gradient(160deg,#fff7e8 0%,#eaf5ff 100%);border-radius:22px;padding:36px 20px 30px;margin:14px 0 48px;text-align:center}}
.sp-hero h1{{font-size:clamp(24px,6.6vw,34px);line-height:1.4;font-weight:800;margin:0 0 12px}}
.sp-hero .sp-sub{{font-size:15px;color:#333;font-weight:700;margin:0 0 20px;line-height:1.8}}
.sp-video{{width:100%;max-width:420px;border-radius:14px;display:block;margin:0 auto 8px;box-shadow:0 1px 8px rgba(0,0,0,.1)}}
.sp-vnote{{font-size:11px;color:#777;margin:0 0 20px}}
.sp-cta-sub{{display:inline-flex;align-items:center;justify-content:center;min-height:54px;padding:0 24px;border-radius:999px;background:#06c755;color:#fff;font-size:15px;font-weight:800;text-decoration:none;max-width:100%}}
.sp-eye{{font-size:13px;font-weight:800;color:#06a046;margin:0 0 10px}}
.sp-ctasub{{font-size:12px;color:#333;font-weight:700;margin:10px 0 4px}}
.sp-ctafit{{font-size:11px;color:#666;margin:0;line-height:1.8}}
.sp-flow{{margin:0;padding-left:1.4em}}
.sp-flow li{{margin:0 0 14px}}
.sp-flow b{{font-size:16px}}
.sp-flow p{{margin:4px 0 0;font-size:14px;color:#444;line-height:1.9}}
.sp-fit{{margin:0;padding-left:1.2em;font-size:14px;color:#444;line-height:1.9}}
.sp-card+.sp-card{{margin-top:14px}}
.sp-cando{{display:grid;gap:16px}}
.sp-do{{background:#fff;border:1px solid #ececec;border-radius:16px;padding:20px}}
.sp-do .sp-em{{font-size:28px;display:block;margin-bottom:8px;line-height:1}}
.sp-do b{{font-size:18px;font-weight:800;display:block;margin-bottom:6px}}
.sp-do p,.sp-ds,.sp-free{{margin:0;font-size:14px;color:#444;line-height:1.9}}
.sp-card{{background:#fff;border:2px solid #06c755;border-radius:16px;padding:20px}}
.sp-nm{{font-size:17px;font-weight:800;display:block}}
.sp-pr{{font-size:clamp(24px,6.4vw,30px);font-weight:800;display:block;margin:8px 0 0}}
.sp-cond{{display:block;font-size:16px;font-weight:700;margin:0 0 10px}}
.sp-note{{font-size:12px;color:#555;margin:16px 0 0;line-height:1.9}}
.sp .faq details{{border-bottom:1px solid #e5e5e5;padding:12px 2px}}
.sp .faq summary{{font-weight:700;font-size:15px}}
.sp .faq p{{margin:8px 0 0;font-size:14px;color:#444;line-height:1.9}}
.util .nb{{display:none}}
.sp-contact{{text-align:center;font-size:13px;color:#555;margin:44px 0 8px;line-height:1.95}}
</style>
<main class="wrap page sp">
  <section class="sp-hero">
    <p class="sp-eye">{esc(_s['eyebrow'])}</p>
    <h1>{esc(_s['h1'])}</h1>
    <p class="sp-sub">{esc(_s['sub'])}</p>
    <video class="sp-video" src="{_s['video']}" poster="{_s['poster']}" controls muted playsinline preload="metadata"></video>
    <p class="sp-vnote">{esc(_s['video_note'])}</p>
    <a class="sp-cta-sub" href="{SUPPORT_LINE}" rel="noopener">{esc(_s['cta_line'])}</a>
    <p class="sp-ctasub">{esc(_s['cta_sub'])}</p>
    <p class="sp-ctafit">{esc(_s['cta_fit'])}</p>
    <p class="sp-ctafit">LINEを使わない方は <a href="{html.escape(_s_mailto, quote=True)}">メールで利用可否を聞く</a>。最初は実データ・添付不要です。</p>
  </section>
  <section class="sp-sec sp-cando">{_s_cando}</section>
  <section class="sp-sec">
    <h2 class="sp-h">{esc(_s['flow_h'])}</h2>
    <ol class="sp-flow">{_s_flow}</ol>
  </section>
  <section class="sp-sec">
    <h2 class="sp-h">{esc(_s['fit_h'])}</h2>
    <ul class="sp-fit">{_s_fit}</ul>
  </section>
  <section class="sp-sec">
    <h2 class="sp-h">{esc(_s['price_h'])}</h2>
    {_s_price}
    <p class="sp-note">{esc(_s['cancel'])}</p>
    <p class="sp-note">{esc(_s['honest'])}</p>
  </section>
  <section class="sp-sec">
    <h2 class="sp-h">{esc(_s['data_h'])}</h2>
    <p class="sp-free">{esc(_s['data_p'])}</p>
  </section>
  <section class="sp-sec">
    <h2 class="sp-h">よくあるご質問</h2>
    <div class="faq" id="faq">
{_s_faq}    </div>
  </section>
  <p class="sp-contact">LINEが使えないときは：<a href="{html.escape(_s_mailto, quote=True)}">{esc(AUTO_MAIL)}</a><br>株式会社プラグ 小判鮫サポート ・ <a href="/tokushoho/">会社の情報（特定商取引法に基づく表記）</a></p>
</main>
""" + foot('ja'))

# ---------- お知らせ一覧（/news/・/en/news/）----------
# お知らせが0件でもページは作る（古いページが残って期限切れの文が出続けないように、毎回上書きする）
for lang in ('ja', 'en'):
    P = pre(lang)
    if lang == 'ja':
        nt, nd = 'お知らせ｜古着屋 小判鮫 KOBANZAME', '古着屋 小判鮫（川越・元町）からのお知らせです。臨時休業・営業時間の変更・イベントなどのお知らせを、日付つきで載せています。'
        empty, note = '今お知らせはありません。', ''
    else:
        nt, nd = 'News | Kobanzame', 'News from Kobanzame, a vintage clothing shop in Kawagoe (posted in Japanese).'
        empty, note = 'There is no news at the moment.', '<p class="noen">News is posted in Japanese. Opening hours in English are on the <a href="/en/#store">top page</a>.</p>'
    body = (f'<ul class="newslist" lang="ja">\n{news_items_html(NEWS)}\n  </ul>' if NEWS else f'<p class="newsnone">{empty}</p>')
    write(P + '/news/index.html', head(lang, nt, nd, P + '/news/') + f'''
<main class="wrap news">
  <div class="crumb"><a href="{P}/">HOME</a><span>／</span><span>NEWS</span></div>
  <div class="sec-head"><h1 id="news-h">News<small>{'お知らせ' if lang == 'ja' else 'Shop news'}</small></h1></div>
  {new_year_notice(lang)}
  {jan11_notice(lang) if lang == 'en' else ''}
  {note}
  {body}
</main>
''' + foot(lang))

# ---------- お気に入り（2026-10-31・tools/site_extras.py）：人ごとのページなので検索には出さない（noindex・sitemap に入れない）----------
write('/assets/items.json', KX.items_json(live, loc, site_price, is_sold, thumb_of, XP))
for lang in LANGS:
    _t = KX.TX[lang]
    write(pre(lang) + '/favorites/index.html', head(lang, _t['fav_title'] + ('｜' + SHOP['name'] if lang == 'ja' else ' | Kobanzame'), _t['fav_local'], pre(lang) + '/favorites/', noindex=True)
          + KX.favorites_page_main(lang) + KX.favorites_js(lang) + foot(lang))

# ---------- ブログ ----------
from build_blog import build_blog
blog_urls = build_blog()

# ---------- robots.txt / sitemap.xml / llms.txt ----------
pages = []
for lang in ('ja', 'en'):
    P = pre(lang)
    pages += [P + '/', P + '/journal/'] + [P + f"/journal/{p['slug']}/" for p in live]
pages += ['/tokushoho/', '/privacy/', '/en/legal/', '/guide/', '/en/guide/', '/automation/', '/seisan/'] + (['/workshop/', '/en/workshop/'] if WS_OPEN else [])
pages += ['/news/', '/en/news/']
# 2026-12-05 足した言語（/th/・/zh-tw/）：トップ・一覧・特商法の訳と、訳がある商品のページだけサイトマップに入れる（訳が無い商品のページは noindex）
for _L in I18N.EXTRA_LANGS:
    _xpre = I18N.prefix(_L)
    pages += [_xpre + '/', _xpre + '/journal/', _xpre + '/tokushoho/'] + [_xpre + f"/journal/{p['slug']}/" for p in live if p['sku'] in XP[_L]]
if old_sold:   # S-1201-03：売れて30日を過ぎた商品の一覧
    pages += ['/sold/']
if CUSTOM_ENABLED:   # カスタムプリント注文ページ（受付が始まってから＝enabled のときだけ検索に出す）
    pages += ['/custom/']
if SALE_COUNT:   # 2026-12-11 歳末セールの一覧（期間中だけ）
    pages += ['/sale/']
pages += blog_urls   # ブログのページ
write('/robots.txt', f'''# 小判鮫 公式サイト：検索エンジン・AI検索のどちらにも公開
User-agent: *
Allow: /

User-agent: GPTBot
Allow: /

User-agent: OAI-SearchBot
Allow: /

User-agent: ClaudeBot
Allow: /

User-agent: PerplexityBot
Allow: /

User-agent: Google-Extended
Allow: /

Sitemap: {BASE}/sitemap.xml
''')
write(f'/{INDEXNOW_KEY}.txt', INDEXNOW_KEY)
write('/sitemap.xml', '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
      ''.join(sitemap_entry(u) for u in pages) + '</urlset>\n')
from build_blog import load_posts as _lp
blog_llms = '\n'.join(f"- [{b['title']}]({BASE}/blog/{b['slug']}/): {b.get('description', '')}" for b in _lp() if not b.get('_draft'))
# 2026-12-02 AI 向けの商品一覧（S-1201 ③・tools/ai_feed.py）：許可リストの項目だけ（名前・ブランド・サイズ・税込価格・在庫あり／SOLD・写真・ページ）。SOLD は必ず SOLD と出す
import ai_feed
AI_FEED = ai_feed.build(products, BASE, TODAY, lambda p: disp_name(p, 'ja'), site_price, size_of, real_images)
write('/ai/products.json', ai_feed.dumps(AI_FEED))
items = '\n'.join(ai_feed.llms_line(e) for e in AI_FEED['items'])
write('/llms.txt', f'''# 古着屋 小判鮫（KOBANZAME）

> 埼玉県川越市元町1-14-5の、築約80年の古民家で営業している古着屋。国内外で買い付けたヴィンテージ古着と、小判鮫オリジナルのリメイクアクセサリー「GAW」を扱う。商品はすべて一点もの。運営は{SHOP['company']}。英語ページは {BASE}/en/ 。

## 基本情報
- 店名: 古着屋 小判鮫（こばんざめ / KOBANZAME）。英名は Remora（Remora Vintage Clothing Kawagoe）
- 所在地: {ADDR['ja']}（地図: {SHOP['gmaps']}）
- 営業時間: {'13:00〜20:00（7〜8月は22:00まで）・月曜定休（祝日は営業）・臨時休業はInstagramでお知らせ' if NEWHOURS else '12:00〜20:00・月曜・火曜定休' + ('。2026年11月1日から火〜日 13:00〜20:00・月曜定休' if NOTICE else '')}
- 新着: 毎週水曜
- 取扱い: ヴィンテージ古着（メンズ・レディース）、ヨーロッパ・アメリカの古着、オリジナルのリメイクアクセサリー「GAW」
- 買い方: 店頭／このサイト（クレジットカード・Square決済・送料込み）／メルカリShops
- 取り置き: なし（一点ものなので、サイト・店頭とも先着順）
- 発送: 決済確認後3日以内（{'月曜の定休日を除く' if NEWHOURS else '月曜・火曜の定休日を除く'}）
- 古物商許可: {SHOP['kobutsu']}
- お問い合わせ: {SHOP['email']}
- Instagram: {SHOP['instagram']}

{('## お知らせ（' + TODAY + ' 時点）' + chr(10) + chr(10).join('- ' + n['date'] + ': ' + news_plain(n['text']) + ('（' + n['until'] + 'まで）' if n['until'] else '') for n in NEWS) + chr(10) + chr(10)) if NEWS else ''}## ページ
- [トップ・よくある質問]({BASE}/)
- [お知らせ]({BASE}/news/)
- [ジャーナル]({BASE}/journal/)
- [川越で古着屋を探している方へ（案内）]({BASE}/guide/)
- [ブログ]({BASE}/blog/)
- [小判鮫サポート（古着屋・一点ものの店向け：撮るだけでお店のサイトに並ぶ仕組み）]({BASE}/automation/)
{'- [ワークショップ（天然石ビーズブレスレット・革小物（準備中）・' + ('予約受付中' if WS_BOOKING else '予約は2027年1月8日から') + '）](' + BASE + '/workshop/)' + chr(10) if WS_OPEN else ''}- [English]({BASE}/en/)
- [特定商取引法に基づく表記]({BASE}/tokushoho/)
- [プライバシーポリシー]({BASE}/privacy/)

## よくある質問
{chr(10).join('- ' + q + ' — ' + a for q, a in FAQ['ja'])}

## ブログ（商品の紹介・読みもの）
{blog_llms}

## 掲載中の商品（{AI_FEED['count']}点・在庫あり{AI_FEED['in_stock_count']}点）
機械向けの一覧（JSON）: {BASE}/ai/products.json （名前・ブランド・サイズ・税込価格・在庫あり／SOLD・写真・ページのURL）。商品はすべて一点もの。SOLD と書いてある品は売れていて買えません。
{items}
''')
# ---------- Google Merchant Center 用の商品一覧（2026-10-06 龍さん決定A） ----------
# Googleのショッピング・AIモード・Googleレンズに無料で載せるための商品データ。
# 載せるのは「公開中・売れていない・購入ボタンがある」商品だけ。売れたら次の再生成で一覧から消える。
# 価格はサイトの表示価格（税込・送料込み）と同じ。古着にはJANコードが無いので identifier_exists=no。
def _x(s):
    return html.escape(str(s), quote=True)
feed_items = []
for p in avail_live:
    if not buyable(p):
        continue
    imgs = [abs_url(u) for u in real_images(p)[:11]]
    cond = 'new' if p.get('item_condition') == 'NewCondition' else 'used'
    b = brand_of(p)
    fields = [
        ('g:id', p['sku']), ('title', p['product_name'][:150]),
        ('description', p['summary_text'][:5000]),
        ('link', BASE + '/journal/' + p['slug'] + '/'), ('g:image_link', imgs[0]),
    ] + [('g:additional_image_link', u) for u in imgs[1:]] + [
        ('g:availability', 'in_stock'), ('g:price', f"{site_price(p)} JPY"), ('g:condition', cond),
    ] + ([('g:brand', b)] if b else []) + [
        ('g:identifier_exists', 'no'), ('g:product_type', p.get('category', '').replace('／', ' > ')),
    ] + ([('g:gender', gender_of(p)), ('g:age_group', 'adult')] if not p.get('category', '').startswith('小物') else []) + ([('g:color', color_of(p))] if color_of(p) else []) + ([('g:size', size_of(p))] if size_of(p) else [])
    xml = ''.join(f'      <{k}>{_x(v)}</{k}>\n' for k, v in fields)
    xml += '      <g:shipping><g:country>JP</g:country><g:price>0 JPY</g:price></g:shipping>\n'
    feed_items.append('    <item>\n' + xml + '    </item>\n')
write('/feed/google.xml', '<?xml version="1.0" encoding="UTF-8"?>\n'
      '<rss version="2.0" xmlns:g="http://base.google.com/ns/1.0">\n  <channel>\n'
      f'    <title>{_x(SHOP["name"])}</title>\n    <link>{BASE}/</link>\n'
      '    <description>古着屋 小判鮫の一点もの（税込・送料込み）</description>\n'
      + ''.join(feed_items) + '  </channel>\n</rss>\n')

print('built', len(pages), 'pages', '/ feed', len(feed_items), 'items')
XT.report()   # 足した言語で、訳が無く英語のまま出した文の一覧（サイトは作る）

# 一覧カード用サムネイル（WebP）の結果（2026-11-15 重い件の直し）
_ts = _thumb_stats
if _ts['made'] or _ts['reused'] or _ts['failed']:
    _n = _ts['made'] + _ts['reused']
    _save = _ts['bytes_src'] - _ts['bytes_out']
    print(f"[thumb] 一覧カード用WebP {_n}枚（新規{_ts['made']}・再利用{_ts['reused']}・失敗{_ts['failed']}）"
          f" / サムネ合計 {_ts['bytes_out']/1e6:.2f}MB（元の該当写真 {_ts['bytes_src']/1e6:.2f}MB → {_save/1e6:.2f}MB 軽量化）"
          f" / リモート画像はそのまま {_ts['remote']}参照")

# ---------- 公開を取りやめた下書きの古い商品ページを消す（2026-12-23）----------
# 下書き（release が draft/live）を published:false に戻した品は、上でページを作らない（hidden）。ところが、前の回に作った
# 日本語・英語・足した言語のページが残り、購入ボタン・カートが出たままになっていた（K11234）。この回に作らなかった
# その品番のページだけを消す（404 にする）。release が無い昔からの非公開の品（在庫見張りのテスト用など）のページは触らない。写真は消さない。
def _remove_hidden_draft_pages():
    gone = []
    for _p in products:
        if release(_p) != 'hidden' or _p.get('release') not in ('live', 'draft') or not _p.get('slug'):
            continue
        for _lang in LANGS:
            _dir = os.path.join(ROOT, 'journal') if _lang == 'ja' else os.path.join(ROOT, _lang, 'journal')
            _f = os.path.normpath(os.path.join(_dir, _p['slug'], 'index.html'))
            if os.path.isfile(_f) and _f not in _WRITTEN:
                os.remove(_f)
                try:
                    os.rmdir(os.path.dirname(_f))   # 空になったフォルダだけ消す（ほかのファイルがあれば残す）
                except OSError:
                    pass
                gone.append(os.path.relpath(_f, ROOT))
    if gone:
        print(f'[hidden] 公開をやめた下書きの古い商品ページ {len(gone)} 枚を消しました: ' + ', '.join(gone))
_remove_hidden_draft_pages()

# ---------- 作り直されない古い商品ページのメニューの数（2026-11-23 外のレビュー③）----------
# 商品データに無くなった品番のページ（SOLD 表示で残してあるもの）は、作り直しで書き直されないため、メニューの「すべての商品」「アウター」などの数が
# 古いまま（54ではなく55など）になっていた。ここで、この回に作らなかった商品ページのメニューの数を、いまの数に合わせる（ページのほかの所は触らない）。
def _refresh_stale_drawer_counts():
    fixed = []
    for _lang in LANGS:
        _n = {'': len([p for p in live if not is_sold(p)]), 'new': len([p for p in avail_live if is_new(p)])}
        for _c in CATS_PRESENT:
            _n[_c] = len([p for p in live if not is_sold(p) and cat_of(p) == _c])
        _dir = os.path.join(ROOT, 'journal') if _lang == 'ja' else os.path.join(ROOT, _lang, 'journal')
        if not os.path.isdir(_dir):
            continue
        for _name in sorted(os.listdir(_dir)):
            _f = os.path.normpath(os.path.join(_dir, _name, 'index.html'))
            if not os.path.isfile(_f) or _f in _WRITTEN:
                continue
            _t = open(_f, encoding='utf-8').read()
            _a = _t.find('<nav class="drawer"')
            _b = _t.find('</nav>', _a)
            if _a < 0 or _b < 0:
                continue   # 「移転しました」の転送ページなど（メニューが無いページ）は触らない
            _d = _t[_a:_b]
            _d2 = _d
            for _cat, _cnt in _n.items():
                if _cat == 'new' and not _cnt:
                    _d2 = re.sub(r'<li><a href="[^"]*" data-cat="new">(?:(?!</li>).)*</li>', '', _d2, flags=re.S)   # 新着が0点なら、メニューの「新着」を消す（作り直したページと同じ）
                    continue
                _d2 = re.sub(r'(data-cat="' + re.escape(_cat) + r'">(?:(?!</a>).)*?<small>)\d+(</small>)', lambda m: m.group(1) + str(_cnt) + m.group(2), _d2, flags=re.S)
            if _d2 != _d:
                open(_f, 'w', encoding='utf-8').write(_t[:_a] + _d2 + _t[_b:])
                fixed.append(os.path.relpath(_f, ROOT))
    if fixed:
        print(f'[stale] 作り直されない古い商品ページ {len(fixed)} 枚のメニューの数を、いまの数に合わせました: ' + ', '.join(fixed))
_refresh_stale_drawer_counts()

# ---------- 文章の点検（2026-10-09 龍さん決定：語尾は「です・ます」で言い切る） ----------
# 止めはしない（サイトは作る）。言い切っていない文があれば、作り直しのログに一覧を出す。
_END_OK = re.compile(r'(です|ます|ました|ません|でした|ましょう|ください)[。！]?$')
_vague = []
for _p in products:
    if release(_p) != 'live':
        continue
    for _k in ('summary_text', 'lead', 'body_html'):
        _v = _p.get(_k) or ''
        _chunks = re.findall(r'<p>(.*?)</p>', _v, re.S) if _k == 'body_html' else [_v]
        for _c in _chunks:
            for _s in re.split(r'(?<=。)', _c):
                _s = _s.strip()
                if _s and not _END_OK.search(re.sub(r'（[^（]*）(?=。?$)', '', re.sub(r'」+(?=。?$)', '', _s))):
                    _vague.append(f"{_p['sku']} {_k}: {_s}")
if _vague:
    print(f'⚠ 言い切っていない文が {len(_vague)} 件あります（直すと良い）:')
    for _l in _vague[:30]:
        print('  ', _l)
