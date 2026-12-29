# -*- coding: utf-8 -*-
"""小判鮫 ブログ生成スクリプト v1.0（2026-10-22 新規）
data/blog/posts/<slug>.json → /blog/ 一覧ページ ＋ /blog/<slug>/ 記事ページ

build_site.py の main() の末尾で呼ばれる。
build_site.py が先に head(), foot(), write() などを定義しているので、ここではそれらを使う。

記事JSONの形：
{
  "slug": "af-kempshall",
  "title": "...",
  "date": "2026-10-22",
  "author": "小判鮫",
  "description": "...",
  "cover": "01.jpg",
  "access": "free",          // "free" | "members"（将来の有料化に備えた設計）
  "paid_from": "",            // access を members に切り替える予定日（空なら未定）
  "teaser": "...",            // 無料で読める導入文（HTML）
  "body": "...",              // 本文（HTML）── access="free" ならそのまま出す
  "photos": [                 // 記事に使う写真の一覧
    {"file": "01.jpg", "alt": "正面・全体（フードあり）"},
    ...
  ],
  "tags": ["ダウンジャケット", "Abercrombie & Fitch"],
  "category": "items"         // 項目。"items"（商品の紹介・省略時）| "events"（イベント・お知らせ）
}
"""
import json, os, re, html as _html, glob, datetime

# build_site.py から import されるとき、build_site のグローバルは見えない。
# 必要な変数・関数は build_site から明示的に取得する。
import importlib, sys

def _get_site():
    """build_site.py のモジュールを返す（すでに読み込み済みならそれを使う）"""
    mod = sys.modules.get('build_site') or sys.modules.get('__main__')
    return mod

def _site_var(name, default=None):
    mod = _get_site()
    return getattr(mod, name, default)

ROOT = _site_var('ROOT') or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = _site_var('BASE') or 'https://kobanzame-kawagoe.com'
TODAY = _site_var('TODAY') or os.environ.get('SITE_TODAY') or datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).strftime('%Y-%m-%d')

# 単独ビルド時も構造化公開日の形式・上限を確認する（表示・公開判定とは別）。
def known_blog_date(value):
    site_check = _site_var('known_past_date')
    if callable(site_check):
        return site_check(value)
    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        return None
    try:
        return value if datetime.date.fromisoformat(value) <= datetime.date.fromisoformat(TODAY) else None
    except ValueError:
        return None

BLOG_DIR = os.path.join(ROOT, 'data/blog/posts')
BLOG_ASSETS = '/assets/blog'   # URL上のパス

# ---------- 記事の項目（2026-11-13 龍さん「ブログの項目を分ける」） ----------
# 記事JSONの "category" に左のキーを書く。書いていない記事は「商品の紹介」。
# 一覧は /blog/（すべて）と /blog/category/<キー>/（項目ごと）の両方を作る。
CATEGORIES = [
    ('knowledge', '古着の見分け方'),   # 2026-12-07 タグ・言葉・年代の解説（チャッピー P-1207-09）。記事が1本も無いあいだは一覧もタブも作らない
    ('items', '商品の紹介'),
    ('events', 'イベント・お知らせ'),
]
_ACTIVE_CATS = None   # 公開中の記事がある項目だけ（build で決める）
CATEGORY_NAMES = dict(CATEGORIES)


def post_category(p):
    c = p.get('category') or 'items'
    return c if c in CATEGORY_NAMES else 'items'

# ---------- 記事を読み込む ----------
def load_posts():
    """data/blog/posts/*.json を読んで、新しい順に並べて返す"""
    posts = []
    pat = os.path.join(BLOG_DIR, '*.json')
    for path in glob.glob(pat):
        try:
            p = json.load(open(path, encoding='utf-8'))
        except Exception as e:
            print(f'⚠ ブログ記事を読めませんでした {path}: {e}')
            continue
        # 必須フィールドの確認
        if not p.get('slug') or not p.get('title') or not p.get('date'):
            print(f'⚠ ブログ記事：slug/title/date が足りません {path}')
            continue
        # 未来の日付の記事は下書き扱い（ビルドするが一覧に出さない）
        p['_draft'] = p['date'] > TODAY
        posts.append(p)
    posts.sort(key=lambda p: p['date'], reverse=True)
    return posts


def _esc(s):
    """html.escape のショートカット（build_site.py の esc が無いとき用）"""
    fn = _site_var('esc')
    if fn:
        return fn(s)
    return _html.escape(str(s), quote=True)


# ---------- 表紙の写真の場所（2026-10-22：cover が photos の file と同じなら、その src を使う。一覧の表紙が出ない不具合の直し） ----------
def cover_src(p):
    cover = p.get('cover', '')
    if not cover:
        return ''
    for ph in p.get('photos', []):
        if ph.get('file') == cover and ph.get('src'):
            return ph['src']
    return f"{BLOG_ASSETS}/{p['slug']}/{cover}"


# ---------- 記事の写真を <figure> に ----------
def photo_html(photo, slug):
    """1枚の写真を <figure> で返す"""
    # photos[] に src があればそれを使う（外部URL や /journal/... など）
    # 無ければ既存の BLOG_ASSETS/{slug}/{file} で組み立てる
    if 'src' in photo and photo['src']:
        src = photo['src']
    else:
        src = f'{BLOG_ASSETS}/{slug}/{photo["file"]}'
    alt = _esc(photo.get('alt', ''))
    caption = photo.get('caption', photo.get('alt', ''))
    fig = f'<figure class="blog-photo"><img src="{src}" alt="{alt}" loading="lazy" decoding="async">'
    if caption:
        fig += f'<figcaption>{_esc(caption)}</figcaption>'
    fig += '</figure>'
    return fig


# ---------- 本文の中に写真を差し込む（2026-10-22 龍さん「文章の間に写真」） ----------
# 本文（teaser・body）に <!--photo:05.jpg--> と書くと、その場所に写真1枚。
# <!--photo:05.jpg,09.jpg--> と2枚書くと横並び。ファイル名は photos[] の file と同じ。
# 差し込んだ写真は、最後のギャラリーには出さない。
_PHOTO_MARK = re.compile(r'<!--\s*photo:\s*([^>]+?)\s*-->')


def inline_photos(html, photos, slug, used):
    by_file = {ph['file']: ph for ph in photos}

    def rep(m):
        files = [f.strip() for f in m.group(1).split(',') if f.strip()]
        figs = []
        for f in files:
            ph = by_file.get(f)
            if not ph:
                print(f'  [blog] {slug}: 本文の写真 {f} が photos に無い（飛ばした）')
                continue
            used.add(f)
            figs.append(photo_html(ph, slug))
        if not figs:
            return ''
        cls = 'blog-inline blog-inline-2' if len(figs) > 1 else 'blog-inline'
        return f'<div class="{cls}">' + ''.join(figs) + '</div>'

    return _PHOTO_MARK.sub(rep, html or '')


# ---------- 公開前の点検（ブログの書き方ルール v0 §2-6：数えてログに出すだけ・止めない） ----------
_NG_WORDS = ['レア', '希少', '激レア', '最強', '世界に一つ', '気配', '前世', '転生', '取り置き', '予約', '俺',
             'と思われます', 'ではないでしょうか', 'よく見られる']


_PRODUCTS = None


def _products():
    global _PRODUCTS
    if _PRODUCTS is None:
        try:
            _PRODUCTS = {x.get('slug'): x for x in json.load(open(os.path.join(ROOT, 'data/products.json'), encoding='utf-8'))}
        except Exception:
            _PRODUCTS = {}
    return _PRODUCTS


_PRICE_ROW = re.compile(r'(<tr><th>価格</th><td>)¥[\d,]+(（税込）</td></tr>)')


def sync_price(p):
    """2026-11-14：記事の「この1点の情報」の価格の行を、商品ページの今の値段に合わせる。
    値段は毎日見直されるので、記事に書いた時の値段のままだと商品ページと食い違う。
    販売中の商品で、表の価格の行（¥…（税込））がある記事だけ。売れた商品・文の中の値段は触らない。"""
    pr = _products().get(p.get('slug', ''))
    if not pr or pr.get('status') != 'available':
        return
    try:
        site = int(pr['prices']['site'])
    except Exception:
        return
    exp = ((site * 11 + 99) // 100) * 10   # 商品ページと同じ計算（税抜×1.1 を10円単位に切り上げ）
    body = p.get('body', '') or ''
    new = _PRICE_ROW.sub(lambda m: f'{m.group(1)}¥{exp:,}{m.group(2)}', body)
    if new != body:
        p['body'] = new
        print(f'  [blog] {p.get("slug")}: 価格の行を商品ページの今の値段に合わせた（¥{exp:,}）')


def card_desc(desc):
    """一覧カードの紹介文。120字で文の途中で切らない（§4-2）。
    紹介文は120字以内で「。」で終わる1文にするのが決まり。超える記事は lint が警告する。
    ここでは表示のために、120字を超えるときだけ最後の句点までで切る（句点が無ければ…を付ける）。"""
    desc = desc or ''
    if len(desc) <= 120:
        return desc
    cut = desc[:120]
    best = max(cut.rfind('。'), cut.rfind('！'), cut.rfind('？'))
    if best >= 0:
        return cut[:best + 1]
    return cut.rstrip() + '…'


# ---------- 文章の決まりの点検（仕様書「ブログの文章の決まり」§7-3・§8・docs/ブログの書き方.md） ----------
# 2026-11-30（S-1130-03）：AI を呼ばずに数えて、決まりに外れた記事を知らせる。
# 初めの2週間（〜2026-12-17 ごろ）は警告だけ（止めない）。数を見て 12/17 ごろに「止める」へ。
# S-1130-04：警告は「[blog-style] 注意：…」の形（今の「[blog] と ⚠」＝公開を止める合図とぶつからない）。
# 言葉としきい値は data/blog/style_rules.json に置く（このファイルには書かない）。
_STYLE_RULES = None


def _style_rules():
    global _STYLE_RULES
    if _STYLE_RULES is None:
        try:
            _STYLE_RULES = json.load(open(os.path.join(ROOT, 'data/blog/style_rules.json'), encoding='utf-8'))
        except Exception as e:
            print(f'  [blog-style] 注意：data/blog/style_rules.json を読めませんでした（点検をしません）: {e}')
            _STYLE_RULES = {}
    return _STYLE_RULES


# ビルド1回ぶんの集計：種類 → 本数 ／ 注意が出た記事の数（build_blog() が最後に1行で出す）
_STYLE_KINDS = {}
_STYLE_POSTS = set()


def _strip(h):
    return re.sub(r'<[^>]+>', '', h or '')


def _sentences(raw):
    """本文の HTML を「1つの文」ごとの HTML に分ける（段落・見出し・箇条書き・表の区切りと、。！？で切る）"""
    parts = re.split(r'</p>|</li>|</h[1-6]>|</td>|</th>|</tr>|<br\s*/?>', raw or '')
    out = []
    for part in parts:
        for m in re.finditer(r'[^。！？]*[。！？]?', part):
            seg = m.group(0)
            if _strip(seg).strip():
                out.append(seg)
    return out


def lint_writing_rules(p):
    """docs/ブログの書き方.md の点検（警告のみ）。「[blog-style] 注意：…」の行でログに出し、種類の一覧を返す。"""
    R = _style_rules()
    if not R:
        return []
    slug = p.get('slug', '')
    teaser = p.get('teaser', '') or ''
    body = p.get('body', '') or ''
    raw = teaser + body
    text = _strip(raw)
    desc = p.get('description', '') or ''
    warns = []   # (種類, 文)

    # §4-5 口調づくりの語尾（1本に tone_max_per_post 回を超えたら）
    for w in R.get('tone_words', []):
        n = text.count(w)
        if n > R.get('tone_max_per_post', 1):
            warns.append(('tone', f'「{w}」×{n}（§4-5：各{R.get("tone_max_per_post", 1)}回まで）'))

    # §4-1・10 固定の書き出し・締め
    if R.get('fixed_open') and R['fixed_open'] in text:
        warns.append(('fixed_open', '固定の書き出し「こんにちは。埼玉・川越の古着屋…」（§4-1）'))
    if R.get('fixed_close') and R['fixed_close'] in text:
        warns.append(('fixed_close', '固定の締め「お店で見てみてください。では、また。」（§4-10）'))

    # §4-2 紹介文（description）は120字以内で「。」で終わる1文
    dmax = R.get('description_max_chars', 120)
    if len(desc) > dmax:
        warns.append(('desc_long', f'紹介文が{len(desc)}字（{dmax}字以内で終わる1文に・§4-2）'))
    if desc and not desc.rstrip().endswith(('。', '！', '？')):
        warns.append(('desc_noperiod', '紹介文が「。」で終わっていない（途中で切らない・§4-2）'))
    nsent = len(re.findall(r'[。！？]', desc))
    if nsent > R.get('description_max_sentences', 1):
        warns.append(('desc_multi', f'紹介文が{nsent}文ある（1文に・§4-2）'))

    # §4-3 1段落 paragraph_max_chars 字まで（<p>…</p> で見る）
    pmax = R.get('paragraph_max_chars', 200)
    for m in re.findall(r'<p[^>]*>(.*?)</p>', raw, re.S):
        plen = len(_strip(m))
        if plen > pmax:
            warns.append(('para_long', f'長い段落 {plen}字（{pmax}字まで・§4-3）'))

    # §4-9・11 売れた品を「いま店にある」/「在庫」と書いていないか・品番にリンクがあるか。
    # 判定は記事全体ではなく「1つの文」ごと（S-1130-04）。
    prods = _products()
    by_sku = {(x.get('sku') or '').upper(): x for x in prods.values()}
    sold_marks = R.get('sold_marks', [])
    stock_words = R.get('stock_words', [])
    min_name = R.get('product_name_min_chars', 5)
    linked_slugs = set(re.findall(r'/journal/([a-z0-9-]+)/', raw))
    for sent in _sentences(raw):
        stext = _strip(sent)
        has_sold_mark = any(w in stext for w in sold_marks)
        sold_refs = []
        for s in set(re.findall(r'/journal/([a-z0-9-]+)/', sent)):
            pr = prods.get(s)
            if pr and pr.get('status') != 'available':
                sold_refs.append((pr.get('sku') or s).upper())
        for code in set(re.findall(r'K\d{5}', stext)):
            pr = by_sku.get(code)
            if not pr:
                continue
            if pr.get('status') != 'available':
                sold_refs.append(code)
            if pr.get('slug') not in linked_slugs and not has_sold_mark:
                warns.append(('nolink', f'品番 {code} にリンクが無い（§4-11）'))
        for pr in prods.values():
            nm = (pr.get('product_name') or '').strip()
            if pr.get('status') != 'available' and len(nm) >= min_name and nm in stext:
                sold_refs.append((pr.get('sku') or nm).upper())
        sold_refs = sorted(set(sold_refs))
        if sold_refs and not has_sold_mark and any(w in stext for w in stock_words):
            warns.append(('sold_stock', '売れた品(' + '・'.join(sold_refs) + ')と「いま店にある」「在庫」が同じ文にある（§4-9。◯月◯日時点＋一覧リンクに）'))

    # 同じ種類は1行にまとめる（本数は集計に数える）
    seen = {}
    for kind, msg in warns:
        seen.setdefault(kind, []).append(msg)
    kinds = list(seen)
    if kinds:
        for k in kinds:
            _STYLE_KINDS[k] = _STYLE_KINDS.get(k, 0) + 1
        _STYLE_POSTS.add(slug)
        line = ' / '.join(m for k in kinds for m in sorted(set(seen[k]), key=seen[k].index))
        print(f'  [blog-style] 注意：{slug}: ' + line)
    return kinds


_STYLE_LABELS = {'tone': '語尾', 'fixed_open': '固定の書き出し', 'fixed_close': '固定の締め', 'desc_long': '紹介文が長い',
                 'desc_noperiod': '紹介文が句点で終わらない', 'desc_multi': '紹介文が2文以上', 'para_long': '長い段落',
                 'sold_stock': '売れた品と在庫', 'nolink': '品番にリンクなし'}


def style_summary():
    """ビルドの最後に出す1行（[blog-style] 注意 ◯本（種類ごとの数））。注意が無ければ何も出さない"""
    if not _STYLE_POSTS:
        return ''
    parts = '・'.join(f'{_STYLE_LABELS.get(k, k)}{n}' for k, n in sorted(_STYLE_KINDS.items(), key=lambda kv: -kv[1]))
    return f'[blog-style] 注意 {len(_STYLE_POSTS)}本（{parts}）'


def lint_post(p):
    text = re.sub(r'<[^>]+>', '', (p.get('teaser', '') or '') + (p.get('body', '') or ''))
    # 2026-10-22：商品の記事は、記事の slug＝商品の slug（違うと週1の自動作成が「記事が無い」と思い二重に書く・URL も変わる）
    slug = p.get('slug', '')
    prods = _products()
    if re.match(r'^k\d', slug) and prods and slug not in prods:
        print(f'  [blog] {slug}: ⚠ 記事の slug が商品の slug と違う（商品の slug に合わせる）')
    # 2026-10-22：価格が商品ページと違えばログに出す（税抜×1.1 を10円単位に切り上げ・整数だけで計算）
    pr = prods.get(slug)
    try:
        site = int(pr['prices']['site'])
        exp = ((site * 11 + 99) // 100) * 10
        got = [int(x.replace(',', '')) for x in re.findall(r'¥([\d,]+)', text)]
        if got and exp not in got:
            print(f'  [blog] {slug}: ⚠ 価格が商品ページと違う（記事 {got}・商品ページ ¥{exp:,}）')
    except Exception:
        pass
    hits = [(w, text.count(w)) for w in _NG_WORDS if w in text]
    if hits:
        print(f'  [blog] {p["slug"]}: 点検で見つかった言葉 ' + '・'.join(f'{w}×{n}' for w, n in hits))
    # 2026-11-30（S-1130-03）文章の決まりの点検（警告のみ）
    lint_writing_rules(p)


def gallery_html(photos, slug):
    """写真の一覧をギャラリー風に並べる"""
    if not photos:
        return ''
    figs = '\n'.join(photo_html(ph, slug) for ph in photos)
    return f'<div class="blog-gallery">\n{figs}\n</div>'


# ---------- 記事ページ ----------
def build_post(p):
    """1つの記事ページを生成する"""
    slug = p['slug']
    title = p['title']
    date = p['date']
    desc = p.get('description', title)
    cover = p.get('cover', '')
    access = p.get('access', 'free')
    teaser = p.get('teaser', '')
    sync_price(p)
    body = p.get('body', '')
    photos = p.get('photos', [])
    tags = p.get('tags', [])
    author = p.get('author', '小判鮫')

    # OG画像
    og_image = cover_src(p) or None

    # 構造化データ（BlogPosting）
    ld = {
        '@context': 'https://schema.org',
        '@graph': [
            try_org_node(),
            {
                '@type': 'BlogPosting',
                'headline': title,
                **({'datePublished': date} if known_blog_date(date) else {}),
                '@id': f'{BASE}/blog/{slug}/#article',
                'author': {'@type': 'Organization', '@id': f'{BASE}/#store', 'name': _site_var('SHOP', {}).get('name', '古着屋 小判鮫 KOBANZAME')},
                'publisher': {'@id': f'{BASE}/#store'},
                **_site_var('verified_modified_fields', lambda *a: {})(f'/blog/{slug}/', 'article', date), 'inLanguage': 'ja',
                'isPartOf': {'@type': 'Blog', '@id': f'{BASE}/blog/#blog'},
                **({'about': {'@id': f'{BASE}/journal/{slug}/#product'}} if slug in _products() else {}),
                'description': desc,
                'mainEntityOfPage': {'@type': 'WebPage', '@id': f'{BASE}/blog/{slug}/'},
            }
        ]
    }
    if og_image:
        ld['@graph'][1]['image'] = og_image if og_image.startswith('http') else f'{BASE}{og_image}'

    # 日付の表示
    try:
        dt = datetime.datetime.strptime(date, '%Y-%m-%d')
        date_display = dt.strftime('%Y.%m.%d')
    except ValueError:
        date_display = date

    # 本文の組み立て（本文中の <!--photo:…--> を写真に差し替える）
    used = set()
    teaser = inline_photos(teaser, photos, slug, used)
    body = inline_photos(body, photos, slug, used) if access == 'free' else body
    lint_post(p)
    content_parts = []
    if teaser:
        content_parts.append(f'<div class="blog-teaser">{teaser}</div>')

    if access == 'free':
        # 無料記事：本文をそのまま出す
        if body:
            content_parts.append(f'<div class="blog-body">{body}</div>')
    else:
        # 有料記事（将来用）：teaser だけ出して、残りはプレースホルダー
        content_parts.append('<div class="blog-paywall"><p>続きは会員向けの記事です。</p></div>')

    # 写真ギャラリー（本文の後）：本文に差し込まなかった写真だけ
    rest = [ph for ph in photos if ph['file'] not in used]
    if rest:
        head = '<h2 class="blog-gallery-head">そのほかの写真</h2>' if used else ''
        content_parts.append(head + gallery_html(rest, slug))

    # タグ
    tags_html = ''
    if tags:
        tags_html = '<div class="blog-tags">' + ''.join(f'<span class="tag">{_esc(t)}</span>' for t in tags) + '</div>'

    page_html = try_head('ja', f'{title} | 小判鮫ブログ', desc, f'/blog/{slug}/',
                         og_type='article', image=og_image, extra_ld=ld, noindex=p.get('_draft', False))

    page_html += f'''<main class="blog-main">
  <div class="crumb"><a href="/">HOME</a><span>／</span><a href="/blog/">ブログ</a><span>／</span><span>{_esc(title)}</span></div>
  <article class="blog-article">
    <div class="blog-header">
      <a class="blog-cat-link" href="/blog/category/{post_category(p)}/">{_esc(CATEGORY_NAMES[post_category(p)])}</a>
      <time datetime="{date}">{date_display}</time>
      <h1>{_esc(title)}</h1>
      <p class="blog-author">{_esc(author)}</p>
    </div>
    {''.join(content_parts)}
    {tags_html}
  </article>
</main>
'''
    page_html += try_foot('ja')
    try_write(f'/blog/{slug}/index.html', page_html)
    return f'/blog/{slug}/'


# ---------- 一覧ページ ----------
def category_nav(cat):
    """一覧の上の項目タブ（すべて／項目ごと）"""
    items = [('', 'すべて', '/blog/')] + [(k, n, f'/blog/category/{k}/') for k, n in CATEGORIES if _ACTIVE_CATS is None or k in _ACTIVE_CATS]
    links = []
    for k, n, href in items:
        cur = ' aria-current="page" class="on"' if (k or None) == cat else ''
        links.append(f'<a href="{href}"{cur}>{_esc(n)}</a>')
    return '<nav class="blog-cats" aria-label="ブログの項目">' + ''.join(links) + '</nav>'


def build_index(posts, cat=None):
    """ブログの一覧ページを生成する（cat=None なら /blog/、項目なら /blog/category/<cat>/）"""
    visible = [p for p in posts if not p.get('_draft')]
    if cat:
        visible = [p for p in visible if post_category(p) == cat]

    cards = []
    for p in visible:
        slug = p['slug']
        title = p['title']
        date = p['date']
        desc = p.get('description', '')
        cover = p.get('cover', '')
        tags = p.get('tags', [])
        try:
            dt = datetime.datetime.strptime(date, '%Y-%m-%d')
            date_display = dt.strftime('%Y.%m.%d')
        except ValueError:
            date_display = date

        img_html = ''
        if cover:
            img_html = f'<div class="blog-card-img"><img src="{cover_src(p)}" alt="" loading="lazy" decoding="async"></div>'

        tags_html = ''
        if tags:
            tags_html = '<div class="blog-card-tags">' + ''.join(f'<span class="tag">{_esc(t)}</span>' for t in tags) + '</div>'

        cards.append(f'''<a href="/blog/{slug}/" class="blog-card">
  {img_html}
  <div class="blog-card-body">
    <span class="blog-card-cat">{_esc(CATEGORY_NAMES[post_category(p)])}</span>
    <time datetime="{date}">{date_display}</time>
    <h2>{_esc(title)}</h2>
    <p>{_esc(card_desc(desc))}</p>
    {tags_html}
  </div>
</a>''')

    if not cards:
        body_html = '<p class="blog-empty">記事はまだありません。</p>'
    else:
        body_html = '<div class="blog-grid">\n' + '\n'.join(cards) + '\n</div>'

    if cat:
        path = f'/blog/category/{cat}/'
        cname = CATEGORY_NAMES[cat]
        page_title = f'{cname}｜ブログ｜古着屋 小判鮫（川越の古着・ヴィンテージ）'
        page_desc = f'川越・元町の古民家古着屋「小判鮫」のブログから「{cname}」の記事をまとめています。新しい記事を上から順に載せています。'
        crumb = f'<a href="/">HOME</a><span>／</span><a href="/blog/">ブログ</a><span>／</span><span>{_esc(cname)}</span>'
    else:
        path = '/blog/'
        page_title = 'ブログ｜古着屋 小判鮫（川越の古着・ヴィンテージ）'
        page_desc = '川越・元町の古民家古着屋「小判鮫」のブログ。店頭とサイトに並ぶヴィンテージ古着や一点もの、店頭イベントのお知らせを写真と一緒に載せています。'
        crumb = '<a href="/">HOME</a><span>／</span><span>ブログ</span>'
    blog_ld = {'@context': 'https://schema.org', '@graph': [try_org_node(), {
        '@type': 'Blog', '@id': f'{BASE}{path}#blog', 'name': '小判鮫ブログ', 'url': f'{BASE}{path}', 'inLanguage': 'ja', 'publisher': {'@id': f'{BASE}/#store'},
        'blogPost': [{'@type': 'BlogPosting', '@id': f'{BASE}/blog/{p["slug"]}/#article', 'headline': p['title'], 'url': f'{BASE}/blog/{p["slug"]}/', **({'datePublished': p['date']} if known_blog_date(p['date']) else {})} for p in visible]}]}
    page_html = try_head('ja', page_title, page_desc, path, extra_ld=blog_ld)
    page_html += f'''<main class="blog-main">
  <div class="crumb">{crumb}</div>
  <div class="sec-head"><h1>Blog<small>ブログ</small></h1></div>
  {category_nav(cat)}
  {body_html}
</main>
'''
    page_html += try_foot('ja')
    try_write(path + 'index.html', page_html)
    return [f'/blog/{p["slug"]}/' for p in visible]


# ---------- build_site.py の関数を安全に呼ぶラッパー ----------
def try_head(*a, **kw):
    fn = _site_var('head')
    if fn:
        return fn(*a, **kw)
    return f'<!doctype html><html lang="ja"><head><title>{a[1] if len(a) > 1 else ""}</title></head><body>'

def try_foot(*a, **kw):
    fn = _site_var('foot')
    if fn:
        return fn(*a, **kw)
    return '</body></html>'

def try_write(path, text):
    fn = _site_var('write')
    if fn:
        fn(path, text)
    else:
        full = os.path.join(ROOT, path.lstrip('/'))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        open(full, 'w', encoding='utf-8').write(text)

def try_org_node():
    fn = _site_var('org_node')
    if fn:
        return fn()
    return {'@type': 'Organization', 'name': '古着屋 小判鮫 KOBANZAME'}


# ---------- CSS（build_site.py に追記用） ----------
BLOG_CSS = """
/* ---------- ブログ ---------- */
.blog-main{max-width:760px;margin:0 auto;padding:32px 16px 64px}
.blog-article{margin-top:24px}
.blog-header{margin-bottom:32px}
.blog-header time{font-family:'Libre Franklin',sans-serif;font-size:.85rem;color:var(--usu);letter-spacing:.04em}
.blog-header h1{font-family:'Libre Caslon Text','Noto Sans JP',serif;font-size:1.6rem;line-height:1.5;margin:.4em 0 .3em;color:var(--kinari)}
.blog-header .blog-author{font-size:.85rem;color:var(--usu)}
.blog-teaser,.blog-body{font-size:1rem;line-height:1.85;color:var(--kinari)}
.blog-teaser p,.blog-body p{margin:1.2em 0}
.blog-teaser h2,.blog-body h2{font-family:'Libre Caslon Text','Noto Sans JP',serif;font-size:1.25rem;margin:2em 0 .6em;border-bottom:1px solid var(--line);padding-bottom:.3em}
.blog-teaser h3,.blog-body h3{font-size:1.1rem;margin:1.6em 0 .4em}
.blog-paywall{background:var(--susu);border-radius:8px;padding:24px;margin:2em 0;text-align:center;color:var(--usu)}
.blog-photo{margin:1.5em 0}
.blog-photo img{width:100%;height:auto;border-radius:6px;display:block}
.blog-photo figcaption{font-size:.82rem;color:var(--usu);margin-top:.4em;line-height:1.5}
.blog-inline{margin:1.6em 0}
.blog-inline .blog-photo{margin:0}
.blog-inline-2{display:grid;gap:12px}
@media(min-width:560px){.blog-inline-2{grid-template-columns:1fr 1fr}}
.blog-gallery-head{font-size:1.1rem;margin:2.4em 0 .4em}
.blog-spec{width:100%;border-collapse:collapse;font-size:.92rem;margin:1em 0}
.blog-spec th,.blog-spec td{border-bottom:1px solid var(--line);padding:.55em .4em;text-align:left;vertical-align:top}
.blog-spec th{width:7.5em;color:var(--usu);font-weight:normal;white-space:nowrap}
.blog-gallery{display:grid;gap:16px;margin:2em 0}
@media(min-width:560px){.blog-gallery{grid-template-columns:1fr 1fr}}
.blog-tags{margin:2em 0 0;display:flex;flex-wrap:wrap;gap:8px}
.blog-tags .tag{font-size:.78rem;background:var(--susu);color:var(--usu);padding:4px 12px;border-radius:20px}
.blog-card{display:block;text-decoration:none;color:inherit;border:1px solid var(--line);border-radius:8px;overflow:hidden;transition:box-shadow .2s}
.blog-card:hover{box-shadow:0 4px 16px rgba(0,0,0,.06)}
.blog-card-img img{width:100%;height:200px;object-fit:cover;display:block}
.blog-card-body{padding:16px}
.blog-card-body time{font-family:'Libre Franklin',sans-serif;font-size:.78rem;color:var(--usu)}
.blog-card-body h2{font-size:1.05rem;line-height:1.4;margin:.3em 0;color:var(--kinari)}
.blog-card-body p{font-size:.85rem;color:var(--usu);line-height:1.5;margin:.3em 0 0}
.blog-card-tags{margin-top:8px;display:flex;flex-wrap:wrap;gap:4px}
.blog-card-tags .tag{font-size:.72rem;background:var(--susu);color:var(--usu);padding:2px 8px;border-radius:12px}
.blog-grid{display:grid;gap:24px;margin-top:24px}
@media(min-width:640px){.blog-grid{grid-template-columns:1fr 1fr}}
.blog-empty{color:var(--usu);text-align:center;padding:48px 0}
.blog-cats{display:flex;flex-wrap:wrap;gap:8px;margin:8px 0 4px}
.blog-cats a{font-size:.85rem;text-decoration:none;color:var(--usu);border:1px solid var(--line);padding:6px 14px;border-radius:20px}
.blog-cats a.on{background:var(--kinari);color:var(--sumi,#fff);border-color:var(--kinari)}
.blog-card-cat{display:inline-block;font-size:.72rem;color:var(--usu);border:1px solid var(--line);padding:1px 8px;border-radius:10px;margin-right:8px}
.blog-cat-link{font-size:.8rem;color:var(--usu);margin-right:10px}
"""

# ---------- エントリーポイント ----------
def build_blog():
    """ブログの全ページを生成し、サイトマップ用のURLリストを返す"""
    posts = load_posts()
    if not posts:
        print('ブログ記事なし（スキップ）')
        return []
    _STYLE_KINDS.clear(); _STYLE_POSTS.clear()
    urls = []
    for p in posts:
        # 2026-12-01 連載の日付出し分け：公開日（date）より前は、一覧・サイトマップだけでなく
        # 個別ページ（/blog/<slug>/）そのものを作らない。date が TODAY 以下になった日のビルドで
        # 初めてページが生成され、公開される（_draft は load_posts で date>TODAY のとき True）。
        if p.get('_draft'):
            continue
        url = build_post(p)
        urls.append(url)
    global _ACTIVE_CATS
    _ACTIVE_CATS = {post_category(p) for p in posts if not p.get('_draft')}
    visible_urls = build_index(posts)
    cat_urls = []
    for k, _n in CATEGORIES:
        if k not in _ACTIVE_CATS:
            # 公開中の記事が無い項目は一覧を出さない。前に作った一覧が残っていれば消す（古い一覧が公開され続けないように・Codex P2）
            _old = os.path.join(ROOT, 'blog', 'category', k, 'index.html')
            if _old and os.path.isfile(_old):
                os.remove(_old)
                print(f'[blog] 記事の無い項目「{k}」の古い一覧を消しました')
            continue
        build_index(posts, k)
        cat_urls.append(f'/blog/category/{k}/')
    # 一覧ページ自体も返す
    urls = ['/blog/'] + cat_urls + urls
    print(f'ブログ: {len(posts)} 記事を生成')
    _sum = style_summary()
    if _sum:
        print(_sum)
    return urls


if __name__ == '__main__':
    # build_blog.py を単体で実行すると build_site.py の head()/foot() が無く、
    # ページの <head> が空（meta説明・CSS・canonical・構造化データ・ナビ・計測なし）の
    # 「頭が消えた」ページになってしまう（2026-11-19 実測で確認・PR #141 の原因）。
    # 単体実行は黙って壊れたページを作らず、はっきり失敗して止める（呼び出し側の「失敗したら push しない」に乗せる）。
    if not _site_var('head'):
        sys.stderr.write(
            'build_blog.py は単体で実行しないでください。\n'
            'build_site.py の head()/foot() が無いと、ページの <head> が空になります。\n'
            'ブログを作り直すときはサイト全体のビルドから呼んでください：\n'
            '  python3 tools/build_site.py\n')
        sys.exit(1)
    build_blog()
