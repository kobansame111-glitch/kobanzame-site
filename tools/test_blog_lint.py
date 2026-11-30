#!/usr/bin/env python3
"""tools/build_blog.py の文章の決まりの点検（lint_writing_rules）と card_desc のテスト。
使い方：python3 tools/test_blog_lint.py（NG が1つでもあれば終了コード1）
AI にはつながない・ネットも使わない（お金はかからない）。
仕様書「ブログの文章の決まり」§7-3／docs/ブログの書き方.md を機械で数える部分だけを見る。
2026-11-30（S-1130-03）新規。"""
import importlib.util, io, os, sys
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('build_blog', os.path.join(HERE, 'build_blog.py'))
bb = importlib.util.module_from_spec(spec)
sys.modules['build_blog'] = bb
spec.loader.exec_module(bb)

ok = ng = 0


def check(name, got, want):
    global ok, ng
    if got == want:
        ok += 1; print('  OK ' + name)
    else:
        ng += 1; print(f'  NG {name}：got {got!r} want {want!r}')


# products.json を読まずに、固定の在庫表（slug→商品）を使う
bb._PRODUCTS = {
    'k11411': {'sku': 'K11411', 'status': 'sold', 'slug': 'k11411'},
    'k11389-tour': {'sku': 'K11389', 'status': 'sold', 'slug': 'k11389-tour'},
    'k11309-a-f-international': {'sku': 'K11309', 'status': 'available', 'slug': 'k11309-a-f-international'},
    'k11552-wpl-11935': {'sku': 'K11552', 'status': 'available', 'slug': 'k11552-wpl-11935'},
}


def warns_for(post):
    """lint_writing_rules が出す1行を文字列で返す（出さなければ ''）"""
    buf = io.StringIO()
    with redirect_stdout(buf):
        bb.lint_writing_rules(post)
    return buf.getvalue()


# ---------- card_desc（§4-2：120字で文の途中で切らない） ----------
print('[card_desc]')
short = 'タグに「WPL 11935」と残る、1980〜90年代頃のライトブルーデニムパンツ。'
check('120字以内はそのまま', bb.card_desc(short), short)
long1 = 'あ' * 60 + '。' + 'い' * 100 + '。'   # 162字・120字目より手前の「。」は60字目
check('120字超は最後の句点までで切る（途中で切らない）', bb.card_desc(long1), 'あ' * 60 + '。')
check('切った結果は「。」で終わる', bb.card_desc(long1).endswith('。'), True)
long2 = 'か' * 200   # 句点が無い
r = bb.card_desc(long2)
check('句点が無い長文は…を付ける', r.endswith('…'), True)
check('句点が無い長文は121字以内（120＋…）', len(r) <= 121, True)

# ---------- lint_writing_rules ----------
print('[lint_writing_rules]')

# 語尾（§4-5：各2回以上で警告）
p = {'slug': 't1', 'description': 'テストの紹介文です。', 'teaser': '', 'body': '<p>いい色ですね。重いですね。</p>'}
check('「ですね」2回で警告', 'ですね' in warns_for(p), True)
p2 = {'slug': 't2', 'description': 'テストの紹介文です。', 'teaser': '', 'body': '<p>いい色ですね。</p>'}
check('「ですね」1回は警告しない', '（文章の決まり）' in warns_for(p2), False)

# 固定の書き出し・締め（§4-1・10）
p = {'slug': 't3', 'description': 'テストの紹介文です。', 'teaser': '<p>こんにちは。埼玉・川越の古着屋「小判鮫」です。</p>', 'body': '<p>本文。</p>'}
check('固定の書き出しを警告', '固定の書き出し' in warns_for(p), True)
p = {'slug': 't4', 'description': 'テストの紹介文です。', 'teaser': '', 'body': '<p>本文。</p><p>お店で見てみてください。では、また。</p>'}
check('固定の締めを警告', '固定の締め' in warns_for(p), True)

# 紹介文（§4-2）
p = {'slug': 't5', 'description': 'あ' * 121 + '。', 'teaser': '', 'body': '<p>本文。</p>'}
check('紹介文120字超を警告', '紹介文が' in warns_for(p), True)
p = {'slug': 't6', 'description': '句点で終わらない紹介文', 'teaser': '', 'body': '<p>本文。</p>'}
check('紹介文が「。」で終わらないを警告', '「。」で終わっていない' in warns_for(p), True)
p = {'slug': 't7', 'description': '短くて句点で終わる紹介文です。', 'teaser': '', 'body': '<p>本文。</p>'}
check('正しい紹介文は警告しない', '紹介文' in warns_for(p), False)

# 1段落200字（§4-3）
p = {'slug': 't8', 'description': '紹介文です。', 'teaser': '', 'body': '<p>' + 'あ' * 201 + '</p>'}
check('長い段落を警告', '長い段落' in warns_for(p), True)
p = {'slug': 't9', 'description': '紹介文です。', 'teaser': '', 'body': '<p>' + 'あ' * 199 + '</p>'}
check('200字以内の段落は警告しない', '長い段落' in warns_for(p), False)

# 売れた品を「いま店にある」/「在庫」（§4-9）
p = {'slug': 't10', 'description': '紹介文です。', 'teaser': '',
     'body': '<p>いま店にある<a href="/journal/k11411/">バルスター</a>。</p>'}
check('売れた品(リンク)＋「いま店にある」で警告', '売れた品' in warns_for(p), True)
p = {'slug': 't11', 'description': '紹介文です。', 'teaser': '',
     'body': '<p>この<a href="/journal/k11309-a-f-international/">カーコート</a>が在庫です。</p>'}
check('在庫ありの品は「在庫」と書いても警告しない', '売れた品' in warns_for(p), False)
p = {'slug': 't12', 'description': '紹介文です。', 'teaser': '',
     'body': '<p>バルスター（SOLD）は売り切れました。<a href="/journal/k11309-a-f-international/">カーコート</a>は在庫あり。</p>'}
check('売れた品にリンクが無く「在庫」も売れた品に掛からなければ警告しない', '売れた品' in warns_for(p), False)

# 品番にリンクが無い（§4-11）
p = {'slug': 't13', 'description': '紹介文です。', 'teaser': '', 'body': '<p>K11552 を紹介します。</p>'}
check('本文の素の品番にリンクが無いと警告', 'リンクが無い' in warns_for(p), True)
p = {'slug': 't14', 'description': '紹介文です。', 'teaser': '',
     'body': '<p><a href="/journal/k11552-wpl-11935/">K11552</a> を紹介します。</p>'}
check('品番にリンクがあれば警告しない', 'リンクが無い' in warns_for(p), False)

print(f'NG {ng}件／{ok + ng}' if ng else f'blog_lint：全部 OK（{ok}件）')
sys.exit(1 if ng else 0)
