# -*- coding: utf-8 -*-
"""値札・手書きの採寸メモが写った写真を、サイトの表示から外す（2026-12-10 龍さん「歳末セールの前に外す」）。

なぜ必要か：店頭の値札（値段が読める）や手書きの採寸メモの写真は、お客さまに見せる写真ではない。
  特に歳末セールの間は、値札の値段と、サイトの値段（割引後はお支払い画面）が食い違って見えて、
  二重価格（景品表示法）の誤解を招くおそれがある。

どう外すか（消さない・あとで戻せる）：
  - 外す写真は data/photo_hidden.json に {"K10471": ["15.jpg", "16.jpg"]} の形で書く。写真のファイルは消さない。
  - サイトを作るとき（build_site.py の最初）に、その品番の images から外す。商品ページ・一覧・お気に入り・
    構造化データ（Product の image）・/ai/products.json・Googleのフィード、すべてこの images から作るので、1か所で全部から消える。
  - 1枚目（一覧のサムネイル）が外す対象のときは、次の写真が1枚目になる（thumb が対象のときも同じ）。
  - 戻すとき：data/photo_hidden.json からその行を消す（または unhide）。写真は残っているので、次のサイトづくりで元に戻る。
  - data/products.json は書き換えない（下書きづくり・在庫見張りの GAS が書き直しても外れたままにするため、別ファイルにした）。

注意：写真のファイル自体は assets/products/<品番>/ に残るので、URL を直接知っている人は見られる。
  完全に消したいときは別に龍さんの OK を取って git rm する（ここではしない）。

使い方（python3 tools/photo_hidden.py ...）：
  list                                   … いま外している写真の一覧
  hide k10471/15.jpg k10471/16.jpg ...   … 外す写真を足す（data/photo_hidden.json に書く）
  unhide k10471/15.jpg ...               … 戻す
  find k10471 [k11584 ...]               … 値札・メモっぽい写真の候補を出す（目で見て決める補助。見落とす／間違えることがある）
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HIDDEN = 'data/photo_hidden.json'


def load(root=ROOT):
    """{品番(大文字): [ファイル名,…]}（「_」で始まるキーは説明なので飛ばす）"""
    fp = os.path.join(root, HIDDEN)
    if not os.path.exists(fp):
        return {}
    try:
        with open(fp, encoding='utf-8') as f:
            d = json.load(f)
    except Exception as e:
        print(f'  [写真を外す] {fp} が読めません（何も外さずに進みます）: {e!r}')
        return {}
    if not isinstance(d, dict):
        return {}
    out = {}
    for k, v in d.items():
        if str(k).startswith('_') or not isinstance(v, list):
            continue
        out[str(k).upper()] = [str(x) for x in v if x]
    return out


def apply_hidden(root, products):
    """products の images（と thumb）から、外す写真を取り除く。取り除いた数を返す。
    - 外した結果、写真が1枚も残らない品は触らない（空のページを作らない）。
    - ファイル名は URL の最後の部分で照合する（/assets/products/k10471/15.jpg → 15.jpg）。"""
    hid = load(root)
    if not hid:
        return 0
    n = 0
    for p in products:
        names = set(hid.get(str(p.get('sku', '')).upper(), []))
        if not names:
            continue
        imgs = list(p.get('images') or [])
        keep = [u for u in imgs if str(u).split('?')[0].rsplit('/', 1)[-1] not in names]
        if not keep:
            print(f"  [写真を外す] {p.get('sku')}: 外すと写真が残らないので外しません")
            continue
        n += len(imgs) - len(keep)
        p['images'] = keep
        th = str(p.get('thumb') or '')
        if th and th.split('?')[0].rsplit('/', 1)[-1] in names:
            p['thumb'] = keep[0]   # サムネイルが対象のときは、次の写真を1枚目（サムネイル）にする
    return n


def _split(item):
    sku, _, name = item.replace('\\', '/').strip('/').rpartition('/')
    sku = sku.rsplit('/', 1)[-1]
    if not sku or not name:
        raise ValueError(f'{item!r} は k10471/15.jpg の形で書いてください')
    return sku.upper(), name


def save(d, root=ROOT):
    fp = os.path.join(root, HIDDEN)
    cur = {}
    if os.path.exists(fp):
        with open(fp, encoding='utf-8') as f:
            cur = json.load(f)
    head = {k: v for k, v in cur.items() if str(k).startswith('_')}
    body = {k: sorted(set(v)) for k, v in sorted(d.items()) if v}
    tmp = fp + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump({**head, **body}, f, ensure_ascii=False, indent=1)
        f.write('\n')
    os.replace(tmp, fp)


def hide(root, items):
    d = load(root)
    for it in items:
        sku, name = _split(it)
        d.setdefault(sku, []).append(name)
    save(d, root)
    return d


def unhide(root, items):
    d = load(root)
    for it in items:
        sku, name = _split(it)
        if name in d.get(sku, []):
            d[sku].remove(name)
    save(d, root)
    return d


def tag_like(path):
    """値札（茶色い札＋白いラベル）や手書きメモ（白い紙）が大きく写っていそうな写真か（補助。目で見て決める）。
    返り値：(茶色い札の色の割合, 白い紙の割合, 候補か)。写真の大きさは縮めて見る。"""
    from PIL import Image, ImageOps
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im).convert('RGB')
        im.thumbnail((120, 120))
        px = list(im.getdata())
    n = max(1, len(px))
    kraft = sum(1 for r, g, b in px if 130 < r < 215 and 100 < g < 180 and 60 < b < 140 and r - b > 45 and r > g > b) / n
    white = sum(1 for r, g, b in px if min(r, g, b) > 200 and max(r, g, b) - min(r, g, b) < 25) / n
    return kraft, white, ((0.08 < kraft < 0.42 and white > 0.06) or white > 0.20)


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ''
    if cmd == 'list':
        d = load()
        for sku, names in sorted(d.items()):
            print(sku, ' '.join(names))
        print(f'{len(d)}品番・{sum(len(v) for v in d.values())}枚')
    elif cmd == 'hide' and len(argv) > 2:
        hide(ROOT, argv[2:])
        print('書きました（data/photo_hidden.json）。サイトを作り直すと外れます。')
    elif cmd == 'unhide' and len(argv) > 2:
        unhide(ROOT, argv[2:])
        print('戻しました（data/photo_hidden.json）。')
    elif cmd == 'find' and len(argv) > 2:
        for sku in argv[2:]:
            dd = os.path.join(ROOT, 'assets', 'products', sku.lower())
            for name in sorted(os.listdir(dd)) if os.path.isdir(dd) else []:
                if name.endswith('.jpg') and not name.startswith('v2_'):
                    k, w, c = tag_like(os.path.join(dd, name))
                    if c:
                        print(f'{sku.lower()}/{name}  茶色い札={k:.2f} 白い紙={w:.2f}  ← 値札・メモ候補')
    else:
        print(__doc__)


if __name__ == '__main__':
    main(sys.argv)
