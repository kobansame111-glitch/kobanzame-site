"""売れ残りカルーセル（S-1220-01・2026-12-20）：選ぶ → 画像（1080×1350 の JPEG・表紙1＋商品6）を作る。
設計：Project 嶋崎龍4「小判鮫_売れ残りカルーセル投稿_設計1枚」。このファイルは「選ぶ」と「画像」だけ。本文・投稿・止め方は kobanzame-brain の GAS（54番）。

使い方：
  python3 tools/carousel.py --date 2026-12-25            … その日の分を作る（すでにあって6点とも在庫があれば何もしない）
  python3 tools/carousel.py --date 2026-12-25 --dry-run  … 選ぶだけ（画像は作らない・台帳も更新しない）
  python3 tools/carousel.py --date 2026-12-25 --force    … 作り直す
出力：carousel/<日付>/cover.jpg・01.jpg〜06.jpg・manifest.json（公開URL＝ https://kobanzame-kawagoe.com/carousel/<日付>/…）
台帳：data/carousel/ledger.json（品番→最後に選んだ日・回数）。同じ品は28日出さない。

選び方（設計どおり）：
  対象＝掲載中（published・status=available・release が draft でない）・値段あり・写真あり・在庫30日以上（初回登録日から数える）。
  初回登録日の出どころ：data/carousel/first_seen.json（品番→日付。80番の表の写し）があればそれ、無い品は products.json の published_date。
  パターンは A混ぜ → Bレディース → Cメンズ → D1ジャンル の順（台帳の回数で回す）。1回6点。重み＝在庫日数（長い品ほど選ばれやすい）。
  歳末セール中（data/sale.json の期間）は、率のある品に札と割引後の値段。値段が表と食い違う品はセール中は選ばない（割引後の額を保証できない）。
画像：上＝実物写真（グレーの床の写真だけ背景を白く抜く＝photo_gray_to_white.judge と同じ判定。木の台・店内・アクセ・靴は抜かない）／下＝カード（藍地・短い商品名・税込の値段）。AI で作った画像は使わない。
"""
import argparse, datetime as dt, hashlib, io, json, math, os, random, sys, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
PUBLIC = 'https://kobanzame-kawagoe.com'
MIN_DAYS = 30        # 在庫日数の下限
COOLDOWN_DAYS = 28   # 同じ品を出さない日数
N_ITEMS = 6
PATTERNS = ['A', 'B', 'C', 'D']
PATTERN_NAME = {'A': 'ミックス', 'B': 'レディース', 'C': 'メンズ'}
GENRE_JA = {'tops': 'トップス', 'outer': 'アウター', 'acc': 'アクセサリー', 'bottoms': 'ボトムス',
            'shoes': 'シューズ', 'dress': 'ワンピース', 'other': 'その他'}
# 色（小判鮫のカラーチャートの藍地。チャートの正本はこのリポジトリに無いので、色はここ1か所に集めた。変えるときはここだけ）
INDIGO, INDIGO_DK, KINARI, GOLD, RED = (27, 42, 74), (18, 28, 52), (244, 240, 232), (173, 137, 81), (200, 60, 50)
W, H, PHOTO_H = 1080, 1350, 900
FONT_CANDS = ['/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc', '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
              '/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc', '/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf',
              '/usr/share/fonts/truetype/fonts-japanese-gothic.ttf']


def jload(rel, default):
    fp = os.path.join(ROOT, rel)
    return json.load(open(fp, encoding='utf-8')) if os.path.exists(fp) else default


def tax_price(base):
    """税抜→税込（10円単位の切り上げ・build_site._ye_tax と同じ）"""
    return (-(-int(base) * 11 // 100)) * 10


def sale_info(prod, today, sale):
    """歳末セール中で率のある品なら {'rate':率,'after':割引後の税込}。セールでなければ None。
    値段が sale.json の表と食い違う品は 'mismatch' を返す（呼び出し側で外す）。"""
    if not sale or not (sale['from'][:10] <= today < sale['to'][:10]):
        return None
    ent = (sale.get('by_sku') or {}).get(prod['sku'])
    if not ent or not ent.get('rate'):
        return None
    site = int((prod.get('prices') or {}).get('site') or 0)
    if site != int(ent['base']):
        return 'mismatch'
    if int(ent['after']) >= tax_price(site):
        return None            # 原価の下限で割引がつかない品（build_site.ye_rate と同じ）
    return {'rate': int(ent['rate']), 'after': int(ent['after'])}


def first_seen(prod, fs):
    s = fs.get(prod['sku']) or prod.get('published_date')
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except Exception:
        return None


def eligible(products, today, fs, ledger, sale):
    """選べる品（理由つきで外した品も数える）。戻り値：(候補のリスト, 外した理由の数)"""
    td = dt.date.fromisoformat(today)
    out, why = [], {}

    def no(r):
        why[r] = why.get(r, 0) + 1
    for p in products:
        if not p.get('published') or p.get('status') != 'available' or p.get('release') == 'draft':
            continue
        if not int((p.get('prices') or {}).get('site') or 0):
            no('値段なし'); continue
        if not (p.get('images') or []):
            no('写真なし'); continue
        d0 = first_seen(p, fs)
        if not d0:
            no('初回登録日なし'); continue
        days = (td - d0).days
        if days < MIN_DAYS:
            no('在庫30日未満'); continue
        last = (ledger.get('items') or {}).get(p['sku'], {}).get('last')
        if last and (td - dt.date.fromisoformat(last)).days < COOLDOWN_DAYS:
            no('28日以内に出した'); continue
        s = sale_info(p, today, sale)
        if s == 'mismatch':
            no('セールの表と値段が違う'); continue
        out.append({'p': p, 'days': days, 'sale': s})
    return out, why


def gender_of(p):
    head = (p.get('category') or '').split('／')[0]
    return 'B' if head == 'レディース' else 'C' if head == 'メンズ' else ''


def pick_pattern(ledger, cands):
    """台帳の回数で A→B→C→D を回す。足りないパターン（6点そろわない）は次へ飛ばす。戻り値：(パターン, ジャンル or None, 候補)"""
    n = int(ledger.get('runs', 0))
    genres = sorted({c['p'].get('genre') for c in cands if c['p'].get('genre')})
    for k in range(len(PATTERNS)):
        pat = PATTERNS[(n + k) % 4]
        if pat == 'A':
            pool, g = cands, None
        elif pat in ('B', 'C'):
            pool, g = [c for c in cands if gender_of(c['p']) == pat], None
        else:
            gl = [x for x in genres if sum(1 for c in cands if c['p'].get('genre') == x) >= N_ITEMS]
            if not gl:
                continue
            g = gl[int(ledger.get('d_runs', 0)) % len(gl)]
            pool = [c for c in cands if c['p'].get('genre') == g]
        if len(pool) >= N_ITEMS:
            return pat, g, pool
    return None, None, []


def weighted_sample(pool, k, seed):
    """重み＝在庫日数で、重ならずに k 点（日付から決まる乱数＝同じ日は同じ結果）"""
    rnd = random.Random(seed)
    pool, out = list(pool), []
    while pool and len(out) < k:
        tot = sum(c['days'] for c in pool)
        r, acc = rnd.uniform(0, tot), 0
        for i, c in enumerate(pool):
            acc += c['days']
            if r <= acc:
                out.append(pool.pop(i)); break
    return out


def short_name(p, limit=24):
    n = (p.get('product_name') or p.get('title') or '').split('（')[0].split('(')[0].strip()
    return n if len(n) <= limit else n[:limit - 1] + '…'


def select(products, today, fs, ledger, sale):
    cands, why = eligible(products, today, fs, ledger, sale)
    pat, genre, pool = pick_pattern(ledger, cands)
    if not pat:
        return None, why, len(cands)
    seed = int(hashlib.sha256(today.encode()).hexdigest()[:12], 16)
    picks = weighted_sample(pool, N_ITEMS, seed)
    return {'pattern': pat, 'genre': genre, 'picks': picks}, why, len(cands)


# ---------------- 画像 ----------------
def _font(size):
    from PIL import ImageFont
    for f in FONT_CANDS:
        if os.path.exists(f):
            return ImageFont.truetype(f, size)
    raise SystemExit('日本語フォントが見つからない（Actions では fonts-noto-cjk を入れる）')


def _fetch(url):
    if url.startswith('/'):
        return open(os.path.join(ROOT, url.lstrip('/')), 'rb').read()
    req = urllib.request.Request(url, headers={'User-Agent': 'kobanzame-carousel/1'})
    return urllib.request.urlopen(req, timeout=40).read()


def load_photo(p):
    """実物写真を返す。(PIL画像, 背景を抜いたか, 理由)。グレーの床の写真だけ白く抜く（アクセ・靴は元のまま）"""
    from PIL import Image
    im = Image.open(io.BytesIO(_fetch(p['images'][0]))).convert('RGB')
    if p.get('genre') in ('acc', 'shoes'):
        return im, False, 'アクセ・靴は元のまま'
    try:
        import numpy as np
        import photo_gray_to_white as g
        arr = np.asarray(im).astype('float32')
        ok, why, sa = g.judge(arr, g.alpha_of(im))
        if ok:
            return Image.fromarray(g.to_white(arr, sa)), True, why
        return im, False, why
    except Exception as e:                      # 切り抜き道具が無い・失敗 → 元の写真のまま（止めない・理由は manifest に残す）
        return im, False, f'切り抜きを使えず元のまま：{e!r}'[:200]


def _wrap(draw, text, font, maxw, lines):
    out, cur = [], ''
    for ch in text:
        if draw.textlength(cur + ch, font=font) > maxw and cur:
            out.append(cur); cur = ch
        else:
            cur += ch
    out.append(cur)
    if len(out) > lines:
        out = out[:lines]; out[-1] = out[-1][:-1] + '…'
    return out


def render_cover(label, sub, today):
    from PIL import Image, ImageDraw
    im = Image.new('RGB', (W, H), INDIGO)
    d = ImageDraw.Draw(im)
    d.rectangle([60, 60, W - 60, H - 60], outline=GOLD, width=3)
    d.text((W // 2, 300), '小判鮫', font=_font(64), fill=GOLD, anchor='mm')
    d.text((W // 2, 360), 'KOBANZAME  川越の古着屋', font=_font(28), fill=KINARI, anchor='mm')
    d.text((W // 2, 640), label, font=_font(130 if len(label) <= 6 else 96), fill=KINARI, anchor='mm')
    d.text((W // 2, 800), sub, font=_font(44), fill=GOLD, anchor='mm')
    d.text((W // 2, 1000), '店主が選んだ6点', font=_font(56), fill=KINARI, anchor='mm')
    d.text((W // 2, 1230), today.replace('-', '.'), font=_font(30), fill=GOLD, anchor='mm')
    return im


def render_item(photo, cut, p, sale):
    from PIL import Image, ImageDraw, ImageOps
    im = Image.new('RGB', (W, H), INDIGO)
    panel = Image.new('RGB', (W, PHOTO_H), (255, 255, 255))
    if cut:                                   # 抜いた写真は白地に余白つきで全体を見せる
        ph = ImageOps.contain(photo, (W - 80, PHOTO_H - 60))
        panel.paste(ph, ((W - ph.width) // 2, (PHOTO_H - ph.height) // 2))
    else:                                     # そのままの写真は枠いっぱいに（中央で切る）
        panel = ImageOps.fit(photo, (W, PHOTO_H), centering=(0.5, 0.45))
    im.paste(panel, (0, 0))
    d = ImageDraw.Draw(im)
    d.rectangle([0, PHOTO_H, W, PHOTO_H + 6], fill=GOLD)
    y0 = PHOTO_H + 6
    d.rectangle([0, y0, W, H], fill=INDIGO)
    f_name = _font(46)
    for i, ln in enumerate(_wrap(d, short_name(p), f_name, W - 120, 2)):
        d.text((60, y0 + 40 + i * 62), ln, font=f_name, fill=KINARI)
    base = int(p['prices']['site'])
    if sale:
        d.rounded_rectangle([60, y0 + 190, 470, y0 + 250], radius=8, fill=RED)
        d.text((265, y0 + 220), f"歳末セール 最大{sale['rate']}%OFF", font=_font(30), fill=(255, 255, 255), anchor='mm')
        yen = sale['after']
    else:
        yen = tax_price(base)
    d.text((60, y0 + 330), f'¥{yen:,}', font=_font(78), fill=KINARI, anchor='lm')
    wprice = d.textlength(f'¥{yen:,}', font=_font(78))
    d.text((60 + wprice + 16, y0 + 345), '税込', font=_font(32), fill=GOLD, anchor='lm')
    d.text((W - 60, y0 + 345), '小判鮫 KOBANZAME', font=_font(26), fill=GOLD, anchor='rm')
    return im


def save_jpeg(im, fp):
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    im.save(fp, 'JPEG', quality=90, optimize=True)


def build(today, dry=False, force=False):
    products = jload('data/products.json', [])
    fs = jload('data/carousel/first_seen.json', {})
    ledger = jload('data/carousel/ledger.json', {'runs': 0, 'd_runs': 0, 'items': {}, 'dates': {}})
    sale = jload('data/sale.json', None)
    outdir = os.path.join(ROOT, 'carousel', today)
    mf = os.path.join(outdir, 'manifest.json')
    avail = {p['sku'] for p in products if p.get('published') and p.get('status') == 'available'}
    if os.path.exists(mf) and not force:
        m = json.load(open(mf, encoding='utf-8'))
        gone = [i['sku'] for i in m['items'] if i['sku'] not in avail]
        if not gone:
            print('すでにある・6点とも在庫あり＝何もしない'); return m
        print('売れた品があるので作り直す：', gone)
        ledger = _undo(ledger, today)
    sel, why, ncand = select(products, today, fs, ledger, sale)
    if not sel:
        print('選べない（6点そろうパターンが無い）', why); sys.exit(2)
    print(f"パターン {sel['pattern']}{'（'+sel['genre']+'）' if sel['genre'] else ''}／候補 {ncand}／外した {why}")
    for c in sel['picks']:
        print(' ', c['p']['sku'], c['days'], '日', short_name(c['p']), c['sale'] or '')
    if dry:
        return None
    label = PATTERN_NAME.get(sel['pattern']) or GENRE_JA.get(sel['genre'], sel['genre'])
    sub = {'A': 'いろいろ混ぜて', 'B': 'レディースから', 'C': 'メンズから', 'D': 'このジャンルだけ'}[sel['pattern']]
    save_jpeg(render_cover(label, sub, today), os.path.join(outdir, 'cover.jpg'))
    items = []
    for n, c in enumerate(sel['picks'], 1):
        p = c['p']
        photo, cut, why_cut = load_photo(p)
        save_jpeg(render_item(photo, cut, p, c['sale']), os.path.join(outdir, f'{n:02d}.jpg'))
        yen = c['sale']['after'] if c['sale'] else tax_price(p['prices']['site'])
        items.append({'n': n, 'sku': p['sku'], 'slug': p.get('slug'), 'name': short_name(p), 'title': p.get('title'),
                      'product_name': p.get('product_name'), 'brand': p.get('brand'), 'material': p.get('material'),
                      'category': p.get('category'), 'summary_points': p.get('summary_points'), 'lead': p.get('lead'),
                      'price_tax_in': yen, 'sale_rate': (c['sale'] or {}).get('rate'), 'days': c['days'],
                      'cut_out': cut, 'cut_why': why_cut, 'image': f'{PUBLIC}/carousel/{today}/{n:02d}.jpg',
                      'url': f"{PUBLIC}/journal/{p['slug']}/" if p.get('slug') else None})
    m = {'date': today, 'pattern': sel['pattern'], 'pattern_name': label, 'genre': sel['genre'], 'sale_active': bool(sale and sale['from'][:10] <= today < sale['to'][:10]),
         'cover': f'{PUBLIC}/carousel/{today}/cover.jpg', 'items': items, 'reply_url': f'{PUBLIC}/sale/' if (sale and sale['from'][:10] <= today < sale['to'][:10]) else f'{PUBLIC}/',
         'first_seen_source': 'data/carousel/first_seen.json' if fs else 'products.json の published_date（80番の表の写しが無いため）'}
    json.dump(m, open(mf, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    ledger['runs'] = int(ledger.get('runs', 0)) + 1
    if sel['pattern'] == 'D':
        ledger['d_runs'] = int(ledger.get('d_runs', 0)) + 1
    ledger.setdefault('dates', {})[today] = {'pattern': sel['pattern'], 'skus': [i['sku'] for i in items]}
    for i in items:
        e = ledger.setdefault('items', {}).setdefault(i['sku'], {'count': 0})
        e['last'] = today; e['count'] += 1
    os.makedirs(os.path.join(ROOT, 'data', 'carousel'), exist_ok=True)
    json.dump(ledger, open(os.path.join(ROOT, 'data/carousel/ledger.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1, sort_keys=True)
    return m


def _undo(ledger, today):
    """同じ日の作り直し：その日の台帳の記録を取り消す（同じ日に2回数えない）"""
    rec = (ledger.get('dates') or {}).pop(today, None)
    if not rec:
        return ledger
    ledger['runs'] = max(0, int(ledger.get('runs', 0)) - 1)
    if rec['pattern'] == 'D':
        ledger['d_runs'] = max(0, int(ledger.get('d_runs', 0)) - 1)
    for s in rec['skus']:
        e = ledger['items'].get(s)
        if e:
            e['count'] -= 1
            if e['count'] <= 0 or e.get('last') == today:
                prev = [d for d, r in ledger['dates'].items() if s in r['skus']]
                if prev:
                    e['last'] = max(prev)
                else:
                    ledger['items'].pop(s, None)
    return ledger


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--date', default=dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).strftime('%Y-%m-%d'))
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--force', action='store_true')
    a = ap.parse_args()
    build(a.date, a.dry_run, a.force)
