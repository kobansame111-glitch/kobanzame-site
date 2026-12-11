# -*- coding: utf-8 -*-
"""日本語・英語のほかの言語（タイ語 /th/・台湾の繁体字中国語 /zh-tw/）を足すための部品（2026-12-05 龍さん「タイ語と台湾にも対応」）。

考え方（英語版と同じ作りに乗せる）
- ページを作るのは今までどおり tools/build_site.py。足す言語のページは「英語のページの作り」をそのまま使い、
  英語の文を data/i18n/<言語>.json の訳に置き換えて作る（訳が無い文は英語のまま出し、作り直しのログに一覧を出す）。
- 商品の説明は data/products_th.json・data/products_zh_tw.json（形は data/products_en.json と同じ・品番ごと）。
  訳がまだ無い商品は英語の説明のまま出し、そのページは検索に出さない（noindex・サイトマップと hreflang に入れない）。
- 値段は円のまま（ドルなどの目安は出さない）。ブランド名・品番・実寸の数字・値段は訳さない。
- 足す言語にあるページ：トップ・商品一覧・商品ページ・カート・お気に入り・特定商取引法の訳・404。
  それ以外（ガイド・法務の要約・ワークショップ・お知らせ）は英語のページへつなぐ。

止め方：下の EXTRA_LANGS を () にすると、足した言語のページを作らなくなる（日本語・英語は今までどおり）。
このファイルはネットにも AI にもつながない。テスト：python3 -I tools/test_site_i18n.py
"""
import json, os, re

EXTRA_LANGS = ('th', 'zh-tw')
# 日本語・英語のページの言語ボタンにも、足した言語のボタンを出すか。False の間は、足した言語のページにだけ4つのボタンが出る
# （日本語・英語のページの見た目を変えないため。出すと決まったら True にする＝この1行だけ）。
SWITCH_ON_BASE = False

META = {
    'th':    {'html': 'th',    'hreflang': 'th',    'og': 'th_TH', 'label': 'ไทย',  'ui': 'th.json',    'products': 'products_th.json'},
    'zh-tw': {'html': 'zh-TW', 'hreflang': 'zh-TW', 'og': 'zh_TW', 'label': '繁中', 'ui': 'zh-tw.json', 'products': 'products_zh_tw.json'},
}
# 商品の訳に入れてよい項目（英語版と同じ7つ）
PRODUCT_KEYS = ('title', 'product_name', 'summary_points', 'lead', 'body_html', 'spec', 'summary_text')

# 足した言語の書体（そのスマホ・PC に入っている書体を使う。新しい書体は読み込まない）。日本語・英語のページには効かない
EXTRA_CSS = (
    'html:lang(th){--mincho:"Noto Sans Thai","Sarabun","Leelawadee UI","Thonburi",system-ui,sans-serif;'
    '--gothic:"Libre Franklin","Noto Sans Thai","Sarabun","Leelawadee UI","Thonburi",system-ui,sans-serif}\n'
    'html:lang(zh-TW){--mincho:"Noto Sans TC","PingFang TC","Microsoft JhengHei",system-ui,sans-serif;'
    '--gothic:"Libre Franklin","Noto Sans TC","PingFang TC","Microsoft JhengHei",system-ui,sans-serif}\n'
    # 2026-12-07 スマホ幅で言語ボタン4つが画面の右にはみ出し（横に約25px揺れる・「繁中」が切れる）たので、足した言語のページだけ詰める。
    # 幅370px以下（小さい Android）では、ロゴの文字（KOBANZAME）を隠して印だけにする。日本語・英語のページには効かない
    '@media(max-width:760px){html:lang(th) .hnav .lang a,html:lang(zh-TW) .hnav .lang a{padding:4px 5px;font-size:11px;letter-spacing:0}}\n'
    '@media(max-width:370px){html:lang(th) .logo .wm,html:lang(zh-TW) .logo .wm{display:none}}\n'
)


def is_extra(lang):
    return lang in EXTRA_LANGS


def prefix(lang):
    """ページの住所の頭。日本語は ''、英語は '/en'、足した言語は '/th'・'/zh-tw'"""
    return '' if lang == 'ja' else '/' + lang


def html_lang(lang):
    """<html lang="…"> と構造化データの inLanguage に入れる値（日本語・英語は今までどおり 'ja'・'en'）"""
    return META[lang]['html'] if lang in META else lang


def hreflang(lang):
    return META[lang]['hreflang'] if lang in META else lang


def og_locale(lang):
    if lang in META:
        return META[lang]['og']
    return 'en_US' if lang == 'en' else 'ja_JP'


def label(lang):
    return META[lang]['label']


def base_lang(lang):
    """期間限定の告知（セール・休業）など、足した言語の文をまだ用意していない所で使う言語（英語）"""
    return lang if lang in ('ja', 'en') else 'en'


# ---------- 住所（パス） ----------
# 足した言語にあるページ（日本語のパスで言う）。ここに無いページは、足した言語では作らない
_EXTRA_EXACT = ('/', '/journal/', '/cart/', '/favorites/', '/tokushoho/', '/404.html')


def has_extra_page(ja_path):
    return ja_path in _EXTRA_EXACT or bool(re.match(r'^/journal/[^/]+/$', ja_path or ''))


def extra_path(lang, ja_path):
    """日本語のパス → 足した言語のパス。その言語に無いページなら None"""
    return (prefix(lang) + ja_path) if (is_extra(lang) and has_extra_page(ja_path)) else None


def strip_prefix(lang, path):
    """足した言語のパス → 日本語のパス（'/th/journal/x/' → '/journal/x/'）"""
    p = prefix(lang)
    if p and (path == p or path.startswith(p + '/')):
        return path[len(p):] or '/'
    return path


def is_extra_path(path):
    """このパスは足した言語のページか（'/th/…'・'/zh-tw/…'）"""
    return any(path == prefix(L) or path.startswith(prefix(L) + '/') for L in EXTRA_LANGS)


# 文の中の '/en/…' を、足した言語にあるページのときだけ '/th/…' に替える（ガイド・法務の要約などは英語のページのまま）
_REPATH = re.compile(r'(?<![A-Za-z0-9.:/_-])/en/(?=$|[#?"\']|journal/|cart/|favorites/|tokushoho/)')


def repath(lang, s):
    return _REPATH.sub(prefix(lang) + '/', s) if (is_extra(lang) and '/en/' in s) else s


# ---------- 訳のデータ ----------
def _load_json(path):
    if not os.path.exists(path):
        print('::warning::訳のファイルがありません（英語のまま作ります）: ' + path)
        return {}
    try:
        return json.load(open(path, encoding='utf-8'))
    except Exception as e:   # 壊れていたら止める（握りつぶさない）。直すか EXTRA_LANGS から外す
        raise SystemExit('訳のファイルが読めません: %s … %s' % (path, e))


def load_ui(root, lang):
    """data/i18n/<言語>.json → (訳の辞書 {英語の文: 訳}, 英語のまま出すと決めた文の集合)"""
    raw = _load_json(os.path.join(root, 'data', 'i18n', META[lang]['ui']))
    strings = raw.get('strings') if isinstance(raw, dict) else None
    keep = raw.get('keep') if isinstance(raw, dict) else None
    return ({k: v for k, v in (strings or {}).items() if isinstance(k, str) and isinstance(v, str) and v.strip()},
            set(x for x in (keep or []) if isinstance(x, str)))


def load_products(root, lang):
    """data/products_<言語>.json → {品番: {7つの項目}}。知らない項目は読まない（値段・在庫などを訳のファイルから変えられないように）"""
    raw = _load_json(os.path.join(root, 'data', META[lang]['products']))
    out = {}
    for sku, v in (raw.items() if isinstance(raw, dict) else []):
        if sku.startswith('_') or not isinstance(v, dict):
            continue
        out[sku] = {k: v[k] for k in PRODUCT_KEYS if k in v}
    return out


_TOKEN = re.compile(r'\{\w+\}')
_LATIN = re.compile(r'[A-Za-z]')
_PATH = re.compile(r'/[^\s<>]*')   # '/en/#list' などサイトの中の住所だけの文は訳す物が無い（repath が付け替える）


class Tr:
    """英語の文 → 足した言語の文。placeholders は {'{email}': 'アドレス'} のように、訳のファイルに書きたくない値（連絡先など）を札に替える"""

    def __init__(self, root, placeholders=None, langs=EXTRA_LANGS):
        self.ph = dict(placeholders or {})
        self.ui, self.keep, self.missing = {}, {}, {}
        for L in langs:
            self.ui[L], self.keep[L] = load_ui(root, L)
            self.missing[L] = {}

    def key_of(self, s):
        for token, value in self.ph.items():
            if value:
                s = s.replace(value, token)
        return s

    def t(self, lang, s):
        """1つの文を訳す。日本語・英語はそのまま。訳が無ければ英語のまま返し、missing に覚える"""
        if lang not in self.ui or not isinstance(s, str) or not s:
            return s
        key = self.key_of(s)
        v = self.ui[lang].get(key)
        if v is None:
            if key not in self.keep[lang] and not _PATH.fullmatch(key) and _LATIN.search(_TOKEN.sub('', re.sub(r'<[^>]+>|&#?\w+;|https?://\S+', '', key))):
                self.missing[lang][key] = 1   # 英字のある文だけ数える（時刻・記号・連絡先だけの文は訳す物が無い）
            return s
        for token, value in self.ph.items():
            v = v.replace(token, value)
        return v

    def clone(self, lang, obj):
        """辞書・一覧・組の中の文を全部訳した写しを作る（辞書のキーは訳さない）。文の中の '/en/…' は、その言語にあるページなら付け替える"""
        if isinstance(obj, str):
            return repath(lang, self.t(lang, obj))
        if isinstance(obj, dict):
            return {k: self.clone(lang, v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [self.clone(lang, v) for v in obj]
        if isinstance(obj, tuple):
            return tuple(self.clone(lang, v) for v in obj)
        return obj

    def report(self):
        """訳が無くて英語のまま出した文を、作り直しのログに出す（サイトは作る）"""
        for L, m in self.missing.items():
            if m:
                print('⚠ %s：訳が無く英語のまま出した文が %d 件（data/i18n/%s に足す）:' % (L, len(m), META[L]['ui']))
                for k in list(m)[:40]:
                    print('   ', k[:120])


# ---------- 訳の点検（テストと、訳を足す係が使う） ----------
_TAG = re.compile(r'</?[a-zA-Z][^>]*>')
_NUM = re.compile(r'\d+(?:[.,]\d+)*')


def markup_of(s):
    """文の中のタグと {札}（並び順は問わない）"""
    return sorted(_TAG.findall(s)), sorted(_TOKEN.findall(s))


def check_ui_pair(src, dst):
    """英語の文と訳で、タグと {札} が同じか。違えば理由の文、同じなら ''"""
    a, b = markup_of(src), markup_of(dst)
    if a[0] != b[0]:
        return 'タグが違う'
    if a[1] != b[1]:
        return '{札} が違う'
    return ''


def numbers_of(v):
    """文・一覧の中の数字を全部（順番は問わない）。「50〜90」「3 × 5」「1980」など"""
    if isinstance(v, str):
        return sorted(x.replace(',', '') for x in _NUM.findall(_TAG.sub(' ', v)))   # タグの中の数字（h2 など）は数えない
    if isinstance(v, (list, tuple)):
        out = []
        for x in v:
            out += numbers_of(x)
        return sorted(out)
    return []


def check_product(sku, en, tr):
    """商品の訳の点検（英語の訳と比べる）。問題の文の一覧を返す（空なら合格）
    ・7つの項目がそろっている ・仕様表の行の数が同じ ・数字（実寸・年代）が英語と同じ ・body_html のタグが同じ ・値段を書いていない"""
    bad = []
    for k in PRODUCT_KEYS:
        if k not in tr or not tr[k]:
            bad.append('%s：項目 %s が無い' % (sku, k))
    if bad:
        return bad
    if not isinstance(tr['spec'], list) or len(tr['spec']) != len(en.get('spec', [])):
        bad.append('%s：仕様表の行の数が英語と違う' % sku)
    elif any((not isinstance(r, list)) or len(r) != 2 for r in tr['spec']):
        bad.append('%s：仕様表の行は [項目, 値] の形' % sku)
    else:
        for (ek, ev), (tk, tv) in zip(en['spec'], tr['spec']):
            if numbers_of(ev) != numbers_of(tv):
                bad.append('%s：仕様表「%s」の数字が英語と違う（%s → %s）' % (sku, ek, ev, tv))
    for k in ('summary_points', 'lead', 'body_html', 'summary_text', 'product_name', 'title'):
        if numbers_of(en.get(k, '')) != numbers_of(tr[k]):
            bad.append('%s：%s の数字が英語と違う' % (sku, k))
    if sorted(_TAG.findall(en.get('body_html', ''))) != sorted(_TAG.findall(tr['body_html'])):
        bad.append('%s：body_html のタグが英語と違う' % sku)
    if len(tr['summary_points']) != len(en.get('summary_points', [])):
        bad.append('%s：summary_points の数が英語と違う' % sku)
    blob = json.dumps(tr, ensure_ascii=False)
    if re.search(r'[¥￥฿]|NT\$|US\$|日圓|บาท|เยน|円', blob):
        bad.append('%s：値段・通貨を書いている（値段はサイトが円で出す。訳には書かない）' % sku)
    return bad
