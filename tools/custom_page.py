# -*- coding: utf-8 -*-
"""小判鮫サイト カスタムプリント古着スウェット 注文ページ v3（2026-12-06 スマホで選びやすく作り直す）／v2（型と大小の柄）／v1（2026-12-01 新規・S-1201-01）
仕様書：受付デスク「仕様書_サイト_カスタムプリントスウェット_v1.1」。食い違ったらオーナーの指示が正。

/custom/ を1枚作る。中身（柄・場所・値段・上限・注意）は data/custom.json。
- 店が組み合わせを決めた「型」（data/custom.json の presets）だけで売る。お客さんはサイズと型をえらぶだけ（自由な組み合わせはやめた・2026-12-06）。
  ONE POINT だけ、左胸の柄を5つの絵つきボタンからえらべる。色・インクは選べない（小判鮫が決める）。
- スマホの画面（2026-12-06・ChatGPT に調べてもらった形）：前後の見本を横に並べて上に止めておく（選びながら見える）／型は絵つきのカード2列×2段／
  柄は絵つきの四角いボタン／サイズは最後・はじめは何もえらばない／合計と「お支払いへ進む」は画面の下に止めておく。
- 注文で送るのは「サイズ・型のID・（ONE POINT なら）柄のID」だけ。場所・金額は送らない（サーバー 66番 が型の中身と金額を決める）。
- 選ぶと、スウェットの前・後ろの見本の画像（data/custom.json の bodies）に柄を重ねた見本がその場で変わる（ブラウザの中だけ。サーバーに送らない）。
- 合計（税込）も同じ画面ですぐ変わる。場所を1つも選ばないと注文できない。
- 注文は今の購入の仕組み（63c・CART_ENDPOINT）に「action: custom」を足して送る。送るのは「サイズ・場所ごとの柄ID」だけ（金額は送らない＝サーバーが計算し直す）。{ok,url} が返ったら Square のお支払い画面へ。
- enabled が true でないとき（63c のカスタム受付がまだ本番に出ていない間）は「準備中」を出し、注文ボタンは出さない。見本と値段は見せる。
- 受付の開始（data/custom.json の open_at・confetti・2026-12-07）：開始前はヘッダーの下から画面の下までの「待合室」（黒地・白いサメ・特大のカウントダウン。UTC の絶対時刻と比べる）を出し、注文ボタンを止める（2026-12-07 待合室に変更）。0 になったら NOW OPEN →紙吹雪→待合室をたたんで下のページへ。
  開始時刻になると開き直さなくても押せる。開始後に初めて開いた人に1回だけ紙吹雪（localStorage に印・動きを減らす設定の人には出さない）。
- ページの下に「STYLE SAMPLE」（data/custom.json の style_samples・着たときのイメージ画像4枚・2026-12-07）。AI 画像なので本文だけに出す（構造化データ・og:image には入れない）。
"""
import json
import hashlib
import os
from datetime import datetime, timedelta, timezone

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_JST = timezone(timedelta(hours=9))
_WD = ['MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT', 'SUN']


_WDJ = ['月', '火', '水', '木', '金', '土', '日']


def close_info(cfg):
    """受付の終了日時（data/custom.json の close_at・2026-12-08 オーナー「リミテッド感を出したい」）。無い・読めないときは None（＝終わらない）。
    書き方・返すものは open_info と同じ。short は "12/20（日）23:59"（曜日つき・ページの「◯まで」に使う）。"""
    return _time_info(cfg.get('close_at'), 'close_at', jp_week=True)


def open_info(cfg):
    """受付の開始日時（data/custom.json の open_at・2026-12-07）。無い・読めないときは None（＝止めない）。
    open_at は時差つきで書く（例 "2026-12-08T20:00:00+09:00"）。時差が無いときは日本時間として読む。
    返すもの：ms＝UTC の絶対時刻（1970年からのミリ秒。ブラウザは端末の時計の地域に関係なくこれと比べる）・
    utc＝"2026-12-08T11:00:00Z"・label＝"2026.12.08 TUE 20:00 JST"・short＝"12/8 20:00"。"""
    return _time_info(cfg.get('open_at'), 'open_at')


def _time_info(s, key, jp_week=False):
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(str(s).strip().replace('Z', '+00:00'))
    except ValueError:
        print('[custom] ' + key + ' を読めませんでした（' + ('カウントダウンは出しません' if key == 'open_at' else '終了日時は使いません') + '）: ' + str(s)[:60])
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=_JST)
    u = dt.astimezone(timezone.utc)
    j = dt.astimezone(_JST)
    return {
        'dt': u,
        'ms': int(u.timestamp() * 1000),
        'utc': u.strftime('%Y-%m-%dT%H:%M:%SZ'),
        'label': j.strftime('%Y.%m.%d ') + _WD[j.weekday()] + j.strftime(' %H:%M JST'),
        'short': ('{}/{}（{}）{}'.format(j.month, j.day, _WDJ[j.weekday()], j.strftime('%H:%M')) if jp_week
                  else '{}/{} {}'.format(j.month, j.day, j.strftime('%H:%M'))),
    }


def _v(url):
    """画像の住所に、中身から作った版の印（?v=…）を付ける。画像を差し替えても、お客さんのブラウザに残った古い画像が出ないように
    （2026-12-06：柄の背景を透明にしたのに、同じ名前の古い白い画像がブラウザに残って白く見えた）。ファイルが無ければそのまま。"""
    if not url or not str(url).startswith('/') or '?' in str(url):
        return url
    f = os.path.join(_ROOT, str(url).lstrip('/'))
    try:
        with open(f, 'rb') as fh:
            return url + '?v=' + hashlib.md5(fh.read()).hexdigest()[:8]
    except OSError:
        return url


def _with_v(items):
    out = []
    for it in items or []:
        it = dict(it)
        if 'file' in it:
            it['file'] = _v(it['file'])
        out.append(it)
    return out


def _css():
    return """<style>
.cp{max-width:860px;margin:0 auto;padding-bottom:120px}
.cp h1{letter-spacing:.06em;margin-bottom:6px}
.cp .cp-lead{color:var(--usu);font-size:14px;line-height:1.7;margin:4px 0 14px}
.cp h2{font-size:15px;margin:22px 0 10px;letter-spacing:.06em}
.cp h2 .cp-no{display:inline-block;min-width:26px;font-family:var(--mincho,serif);color:var(--kin)}
.cp-concept{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:0 0 14px}
.cp-concept div{border:1px solid var(--line,#ddd);padding:10px 12px}
.cp-concept b{display:block;font-family:var(--mincho,serif);font-size:16px;letter-spacing:.08em;color:var(--kinari);margin-bottom:4px}
.cp-concept p{margin:0;font-size:12px;line-height:1.7;color:var(--usu)}
/* 見本：前後を横に並べ、選んでいる間は上に止めておく（ヘッダーの下） */
.cp-stick{position:sticky;top:var(--hh,68px);z-index:12;background:var(--sumi);box-shadow:0 0 0 100vmax var(--sumi);clip-path:inset(0 -100vmax);padding:6px 0 8px;border-bottom:1px solid var(--line,#ddd)}
.cp-preview{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.cp-garment{margin:0;border:1px solid var(--line,#ddd);background:var(--sumi);padding:4px;cursor:zoom-in}
.cp-garment svg{width:100%;height:min(150px,20dvh);display:block}
.cp-garment figcaption{text-align:center;font-size:11px;color:var(--usu);margin-top:2px}
.cp-stick .cp-hint{font-size:11px;color:var(--usu);text-align:center;margin:4px 0 0}
/* 型のカード（2列×2段・前後の小さい見本つき） */
.cp-presets{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:4px 0}
.cp-presets button{position:relative;display:block;text-align:left;min-height:48px;padding:8px 8px 10px;border:1px solid var(--line,#ddd);background:var(--sumi);color:var(--kinari);font:inherit;cursor:pointer;line-height:1.5}
.cp-presets button[aria-pressed=true]{border:2px solid var(--kinari);padding:7px 7px 9px}
.cp-presets button[aria-pressed=true]::after{content:"✓";position:absolute;top:6px;right:8px;width:22px;height:22px;border-radius:50%;background:var(--kinari);color:var(--sumi);font-size:13px;line-height:22px;text-align:center}
.cp-presets .cp-mini{display:grid;grid-template-columns:1fr 1fr;gap:2px;margin-bottom:6px}
.cp-presets .cp-mini svg{width:100%;height:auto;display:block}
.cp-presets b{display:block;font-size:14px;letter-spacing:.05em}
.cp-presets small{display:block;font-size:11px;color:var(--usu);line-height:1.5}
.cp-presets .cp-price{display:block;font-size:14px;margin-top:2px;color:var(--kin)}
/* 柄（ONE POINT）：絵つきの四角いボタン */
.cp-choose{display:grid;grid-template-columns:repeat(5,1fr);gap:8px;margin:4px 0}
.cp-choose button{display:flex;flex-direction:column;align-items:center;gap:2px;min-height:48px;padding:4px 2px 6px;border:1px solid var(--line,#ddd);background:#c8c8c8;color:#222;font:inherit;cursor:pointer;border-radius:6px}
.cp-choose button[aria-pressed=true]{border:2px solid var(--kinari);padding:3px 1px 5px;box-shadow:0 0 0 1px var(--kinari)}
.cp-choose img{width:56px;height:56px;max-width:100%;object-fit:contain;display:block}
.cp-choose small{font-size:10px;line-height:1.3;text-align:center}
.cp-sizes{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin:4px 0}
.cp-sizes button{min-height:48px;border:1px solid var(--line,#ddd);background:var(--sumi);color:var(--kinari);font:inherit;font-size:16px;cursor:pointer}
.cp-sizes button[aria-pressed=true]{border:2px solid var(--kinari);background:var(--kinari);color:var(--sumi)}
.cp-presets button:disabled,.cp-choose button:disabled,.cp-sizes button:disabled{opacity:.5;cursor:not-allowed}
.cp-note-ink{font-size:12px;color:var(--usu);line-height:1.7;margin:6px 0 0}
.cp-msg{padding:10px 12px;border:1px solid var(--kin);margin:10px 0;font-size:13px;line-height:1.7}
.cp-msg.bad{border-color:#d9534f;color:#e8786f}
.cp-close{display:inline-block;margin:0 0 14px;padding:6px 12px;border:1px solid var(--ink,#111);font-size:13px;letter-spacing:.04em}
.cp-close b{font-weight:700}
.cp-close.is-ended{border-style:dashed;color:var(--usu)}
.cp-prep{padding:12px 14px;border:1px dashed var(--line,#ccc);color:var(--usu);font-size:14px;line-height:1.8;margin:10px 0}
.cp-rules{color:var(--usu);font-size:13px;line-height:1.8;margin:6px 0 0;padding-left:1.1em}
.cp-rules li{margin:4px 0}
.cp details{margin:10px 0;border-top:1px solid var(--line,#ddd);padding-top:8px}
.cp summary{cursor:pointer;font-size:14px;min-height:44px;display:flex;align-items:center}
/* 画面の下に止める合計とボタン */
.cp-bar{position:fixed;left:0;right:0;bottom:0;z-index:30;background:var(--sumi);border-top:1px solid var(--kin);padding:10px 16px calc(10px + env(safe-area-inset-bottom,0px));display:flex;align-items:center;gap:12px}
.cp-bar .cp-sum{flex:1;min-width:0;line-height:1.35}
.cp-bar .cp-total{font-size:22px;font-family:var(--mincho,serif);color:var(--kinari);white-space:nowrap}
.cp-bar .cp-what{font-size:11px;color:var(--usu);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.cp-bar .cp-order{flex:0 0 auto;width:auto;margin:0;min-height:52px;padding:0 18px;font-size:15px}
.cp-order:disabled{opacity:.5;cursor:not-allowed}
.cp-bar .cp-order.cp-wait{white-space:pre-line;font-size:13px;line-height:1.35;letter-spacing:.02em;padding:0 12px;max-width:52%}
@media(min-width:861px){.cp-bar{left:50%;right:auto;width:860px;transform:translateX(-50%)}}
/* 見本の拡大（タップで開く） */
.cp-zoom{position:fixed;inset:0;z-index:1000;background:rgba(0,0,0,.88);display:flex;align-items:center;justify-content:center;padding:16px}
.cp-zoom[hidden]{display:none}
.cp-zoom .cp-zoom-in{width:min(560px,100%);max-height:100%;overflow:auto;background:var(--sumi);padding:8px}
.cp-zoom svg{width:100%;height:auto;display:block}
.cp-zoom button{display:block;width:100%;min-height:48px;margin-top:8px;font:inherit}
@media(max-width:520px){.cp-concept{grid-template-columns:1fr}}
/* STYLE SAMPLE（2026-12-07）：着たときのイメージ画像。スマホは2列・PCは4列 */
.cp-style{margin:28px 0 0;border-top:1px solid var(--line,#ddd);padding-top:6px}
.cp-style h2{font-family:var(--mincho,serif);letter-spacing:.12em}
.cp-style-grid{display:grid;grid-template-columns:repeat(2,1fr);gap:8px;margin:4px 0}
.cp-style-grid figure{margin:0}
.cp-style-grid img{width:100%;height:auto;aspect-ratio:4/5;object-fit:cover;display:block;border:1px solid var(--line,#ddd)}
.cp-style-grid figcaption{font-size:11px;color:var(--usu);line-height:1.5;margin-top:4px}
@media(min-width:700px){.cp-style-grid{grid-template-columns:repeat(4,1fr)}}
/* 受付開始までの「待合室」（2026-12-07・open_at の前だけ）：ヘッダーの下から画面の下まで、黒地に白いサメと特大の数字 */
.cp-cd{position:relative;box-sizing:border-box;min-height:var(--cpw,calc(100svh - var(--hh,68px)));display:flex;flex-direction:column;align-items:center;justify-content:center;gap:clamp(6px,1.4svh,14px);padding:clamp(14px,2.6svh,36px) 12px calc(var(--cpbar,76px) + clamp(48px,7svh,72px));background:#0b0b0b;color:#fff;text-align:center;overflow:hidden}
.cp-cd[hidden]{display:none}
.cp-cd::before{content:"";position:absolute;inset:0;background:radial-gradient(ellipse at 50% 38%,rgba(255,255,255,.07),transparent 62%);pointer-events:none}
.cp-cd>*{position:relative}
.cp-cd .cp-cd-shark{width:min(52vw,25svh,280px);height:auto;aspect-ratio:1;filter:invert(1);opacity:.95;display:block}
.cp-cd .cp-cd-en{font-family:var(--mincho,sans-serif);font-size:12px;letter-spacing:.42em;color:#9a9a9a;margin-right:-.42em}
.cp-cd .cp-cd-ja{font-size:15px;letter-spacing:.1em;color:#fff}
.cp-cd .cp-cd-time{display:flex;justify-content:center;align-items:flex-start;font-family:var(--mincho,sans-serif);font-weight:800;font-size:min(20vw,17svh,170px);line-height:1;color:#fff;font-variant-numeric:tabular-nums;letter-spacing:0}
.cp-cd .cd-g{position:relative;display:inline-flex;flex-direction:column;align-items:center}
.cp-cd .cd-g+.cd-g{margin-left:.32em}
.cp-cd .cd-g+.cd-g::before{content:":";position:absolute;left:-.25em;top:-.04em;width:.18em;text-align:center;color:#b3262d}
.cp-cd .cd-n{display:inline-block;min-width:2ch;text-align:center}
.cp-cd .cd-g small{font-size:max(11px,.1em);font-weight:400;letter-spacing:.2em;color:#9a9a9a;margin-top:.35em;margin-right:-.2em}
.cp-cd .cd-flip{animation:cpCdIn .42s cubic-bezier(.2,.7,.2,1)}
@keyframes cpCdIn{from{opacity:0;transform:translateY(-14%)}to{opacity:1;transform:none}}
.cp-cd .cp-cd-date{font-size:clamp(11px,3.2vw,14px);letter-spacing:.16em;color:#fff;border-top:1px solid #b3262d;padding-top:10px;margin-top:4px}
.cp-cd .cp-cd-date span{color:#9a9a9a}
.cp-cd .cp-cd-down{position:absolute;left:0;right:0;bottom:calc(var(--cpbar,76px) + 4px);font-size:12px;letter-spacing:.08em;color:#bdbdbd;text-decoration:none;padding:8px 0}
.cp-cd .cp-cd-down b{display:block;font-size:18px;line-height:1;margin-bottom:4px;animation:cpCdBob 1.8s ease-in-out infinite}
@keyframes cpCdBob{0%,100%{transform:none}50%{transform:translateY(5px)}}
/* 0 になった瞬間：NOW OPEN（数字の場所に出す）→ 待合室がたたまれて下のページへ */
.cp-cd .cp-cd-now{display:none;font-family:var(--mincho,sans-serif);font-weight:800;font-size:min(14.5vw,17svh,170px);line-height:1;letter-spacing:.04em;color:#fff;white-space:nowrap}
.cp-cd .cp-cd-go{display:none;min-height:52px;padding:0 28px;border:1px solid #fff;background:#fff;color:#0b0b0b;font:inherit;font-size:16px;letter-spacing:.1em;cursor:pointer}
.cp-cd.is-open .cp-cd-time,.cp-cd.is-open .cp-cd-ja,.cp-cd.is-open .cp-cd-en,.cp-cd.is-open .cp-cd-down{display:none}
.cp-cd.is-open .cp-cd-now,.cp-cd.is-open .cp-cd-go{display:block}
.cp-cd.is-open .cp-cd-now{animation:cpCdNow .5s cubic-bezier(.2,.7,.2,1)}
@keyframes cpCdNow{from{opacity:0;transform:scale(.86)}to{opacity:1;transform:none}}
.cp-cd.is-out{min-height:0;transition:height .5s ease,padding .5s ease;padding-top:0;padding-bottom:0}
@media(prefers-reduced-motion:reduce){.cp-cd .cd-flip,.cp-cd .cp-cd-down b,.cp-cd.is-open .cp-cd-now{animation:none}.cp-cd.is-out{transition:none}}
.cp-confetti{position:fixed;inset:0;width:100vw;height:100vh;pointer-events:none;z-index:2000}
</style>"""


def _countdown_html(oi):
    """開始前に出す「待合室」（2026-12-07 龍さん「待たせる感じに、ボンと大きく」）。ヘッダーの下から画面の下までの黒い画面に、
    白抜きのサメ・特大のカウントダウン・開始日時・スクロールの合図。数字はブラウザで1秒ごとに書き換える。
    すぐ後ろの小さいスクリプトで、①開始の後に開いた人には描く前に隠す（静的なページは開始前に作られたままなので）
    ②上のお知らせの帯の高さを引いて、画面の下までの高さ（--cpw）を決める。"""
    grp = ''.join('<span class="cd-g"><span class="cd-n" data-u="' + u + '">--</span><small>' + u + '</small></span>' for u in ('時間', '分', '秒'))
    return ('<section class="cp-cd" id="cp-cd" aria-live="off" aria-label="OPEN までのカウントダウン" data-open-at="' + _esc(oi['utc']) + '">'
            '<img class="cp-cd-shark" src="' + _esc(_v('/assets/custom/01.png')) + '" alt="" width="640" height="640" decoding="async" fetchpriority="high">'
            '<div class="cp-cd-en">OPENS IN</div>'
            '<div class="cp-cd-ja">OPEN まで あと</div>'
            '<div class="cp-cd-time" id="cp-cd-time">' + grp + '</div>'
            '<div class="cp-cd-now" aria-hidden="true">NOW OPEN</div>'
            '<button type="button" class="cp-cd-go" id="cp-cd-go">注文する ↓</button>'
            '<div class="cp-cd-date">' + _esc(oi['label']) + ' <span>—</span> ONLINE RELEASE</div>'
            '<a class="cp-cd-down" href="#cp-top"><b aria-hidden="true">↓</b>型・柄・見本は今から見られます</a>'
            '</section>'
            '<script>(function(){var e=document.getElementById("cp-cd");if(!e)return;'
            'if(Date.now()>=' + str(oi['ms']) + '){e.hidden=true;return}'
            'var t=e.getBoundingClientRect().top+(window.scrollY||0);'
            'e.style.setProperty("--cpw",Math.max(420,Math.round(window.innerHeight-t))+"px")})();</script>')


def _style_html(cfg):
    """STYLE SAMPLE の節（data/custom.json の style_samples）。無い・空なら何も出さない。
    AI で作ったイメージ画像なので、ここ（ページの本文）だけに出す。構造化データ・og:image・商品フィードには入れない。"""
    ss = cfg.get('style_samples') or {}
    items = [it for it in (ss.get('items') or []) if it.get('file')]
    if not items:
        return ''
    figs = ''.join(
        '<figure><img src="' + _esc(_v(it['file'])) + '" alt="' + _esc(it.get('alt', '')) + '" width="1080" height="1350" loading="lazy" decoding="async">'
        + ('<figcaption>' + _esc(it['caption']) + '</figcaption>' if it.get('caption') else '') + '</figure>'
        for it in items)
    note = ss.get('note', '')
    return ('<section class="cp-style" aria-label="スタイルサンプル">'
            '<h2>' + _esc(ss.get('title') or 'STYLE SAMPLE') + '</h2>'
            + ('<p class="cp-note-ink">' + _esc(note) + '</p>' if note else '')
            + '<div class="cp-style-grid">' + figs + '</div></section>')


def _js(endpoint, cfg):
    # 画面に渡す設定（表示用）。金額の計算もここに持つが、注文時は金額を送らずサーバー（66番）が計算し直す。
    oi = open_info(cfg)
    ci = close_info(cfg)
    data = {
        'enabled': bool(cfg.get('enabled')),
        # 受付の開始（UTC の絶対時刻・ミリ秒）。null なら止めない。ブラウザは Date.now()（地域に関係ない絶対時刻）と比べる
        'openAt': oi['ms'] if oi else None,
        'openShort': oi['short'] if oi else '',
        # 受付の終了（UTC の絶対時刻・ミリ秒）。null なら終わらない。過ぎたら注文ボタンを止めて「受付は終了しました」
        'closeAt': ci['ms'] if ci else None,
        'closeShort': ci['short'] if ci else '',
        'confetti': bool(cfg.get('confetti')) and bool(oi),
        'bodyEx': cfg.get('body_price_ex', 3000),
        'placeEx': cfg.get('place_price_ex', 2000),
        'placeExL': cfg.get('place_price_ex_l', 3000),
        'placeExO': cfg.get('place_price_ex_o', 2500),
        'tax': cfg.get('tax_rate', 0.1),
        'sizes': cfg.get('sizes', []),
        'places': cfg.get('places', []),
        'designs': _with_v(cfg.get('designs', [])),
        'presets': cfg.get('presets', []),
        'tag': _with_v([{k: v for k, v in (cfg.get('print_tag') or {}).items() if not k.startswith('_')}])[0],
        'pxPerCm': cfg.get('px_per_cm', 3),
        'bodies': {k: _with_v([v])[0] for k, v in (cfg.get('bodies') or {}).items() if not k.startswith('_')},
    }
    return ('<script>(function(){var EP=' + json.dumps(endpoint) + ',CFG=' + json.dumps(data, ensure_ascii=False) + r''';
var $=function(id){return document.getElementById(id)};
function esc(s){return String(s==null?"":s).replace(/[&<>"]/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]})}
function yen(n){return Number(n).toLocaleString("ja-JP")+"円"}
/* pick: {placeId: designId}／mode: えらんだ型のID・""（まだ）／size: えらんだサイズ（はじめは ""＝まだ）／busy: 注文を送って返事を待っている間 true
   key: 同じ選び方で送り直したときは同じ合言葉（サーバーが同じ支払いリンクを返す＝二度押しで二重にならない） */
var st={size:"",pick:{},mode:"",busy:false,key:"",keySig:""};
CFG.places.forEach(function(p){st.pick[p.id]=""});
function placeById(id){return CFG.places.filter(function(p){return p.id===id})[0]||null}
function designById(id){return CFG.designs.filter(function(d){return d.id===id})[0]||null}
function presetById(id){return CFG.presets.filter(function(p){return p.id===id})[0]||null}
function placesChosen(){var n=0;CFG.places.forEach(function(p){if(st.pick[p.id])n++});return n}
/* 合計（税込）。サーバー（66番）と同じ式：(ボディ + 場所ごとの値段) × (1+税)。ONE POINT（えらべる左胸）は 1か所 placeExO。場所0なら0 */
function totalOf(pick,pr){var ex=CFG.bodyEx,n=0;CFG.places.forEach(function(p){if(pick[p.id]){n++;ex+=(pr&&pr.choose?CFG.placeExO:(p.kind==="L"?CFG.placeExL:CFG.placeEx))}});return n?Math.round(ex*(1+CFG.tax)):0}
function picksOf(pr){var k={};if(pr.choose){k[pr.choose.place]=pr.choose.default||pr.choose.designs[0]}else{Object.keys(pr.picks||{}).forEach(function(id){k[id]=pr.picks[id]})}return k}
function totalTax(){return totalOf(st.pick,presetById(st.mode))}
/* 柄の実際の大きさ（cm）：場所の枠（横×縦）に、柄の縦横の比のまま収める */
function sizeOf(d,p){var bw=Number(p.box_w_cm)||8,bh=Number(p.box_h_cm)||10,rw=Number(d.ratio_w)||1,rh=Number(d.ratio_h)||1,w=bw,h=bw*rh/rw;if(h>bh){h=bh;w=bh*rw/rh}return{w:Math.round(w*2)/2,h:Math.round(h*2)/2}}
function sizeText(d,p){var z=sizeOf(d,p);return "横"+z.w+"×縦"+z.h+"cm"}

/* 見本（前/後ろ）の SVG。pick の柄を、見本の画像の縮尺（1cm＝px_per_cm）で重ねる。ids=true のときだけ要素に ID を付ける（大きい見本用） */
function garmentSVG(side,pick,ids){var b=(CFG.bodies||{})[side]||{};
  var W=Number(b.w)||744,H=Number(b.h)||715,k=CFG.pxPerCm||3,out="";
  CFG.places.filter(function(p){return p.side===side}).forEach(function(p){
    var d=pick[p.id]&&designById(pick[p.id]),g="";
    if(d){var z=sizeOf(d,p),w=z.w*k,h=z.h*k;g='<image href="'+esc(d.file)+'" x="'+(Number(p.x)-w/2)+'" y="'+Number(p.top)+'" width="'+w+'" height="'+h+'" preserveAspectRatio="xMidYMid meet"/>'}
    out+='<g'+(ids?' id="cp-slot-'+p.id+'"':'')+'>'+g+'</g>';
  });
  return '<svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="スウェットの見本（'+(side==="back"?"後ろ":"前")+'）">'
    +'<image href="'+esc(b.file||"")+'" x="0" y="0" width="'+W+'" height="'+H+'"/>'+tagSVG(side,ids)+out+'</svg>';
}
/* 首の内側のプリントタグ（全部の型に付く）。前から見たときに、首の開きの奥（後ろ身頃の内側）に見える位置に置く */
function tagSVG(side,ids){var t=CFG.tag||{};if(!t.file||t.side!==side)return "";
  var k=CFG.pxPerCm||3,w=(Number(t.w_cm)||6)*k,h=(Number(t.h_cm)||6)*k,x=Number(t.x)-w/2,y=Number(t.top);
  return '<g'+(ids?' id="cp-tag"':'')+' opacity=".85"><image href="'+esc(t.file)+'" x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'"/>'
    +'<text'+(ids?' id="cp-tag-size"':'')+' x="'+(x+w*(Number(t.size_x)||.85))+'" y="'+(y+h*(Number(t.size_y)||.79))+'" font-size="'+(h*(Number(t.size_font)||.19))+'" font-weight="900" text-anchor="middle" dominant-baseline="central" fill="#111" font-family="sans-serif">'+esc(st.size||"")+'</text></g>';
}
function renderPreview(){
  var pv=$("cp-preview");if(!pv)return;
  pv.innerHTML=[["front","前"],["back","後ろ"]].map(function(sd){return '<figure class="cp-garment" data-side="'+sd[0]+'">'+garmentSVG(sd[0],st.pick,true)+'<figcaption>'+sd[1]+'</figcaption></figure>'}).join('');
  Array.prototype.forEach.call(pv.querySelectorAll(".cp-garment"),function(f){f.onclick=function(){openZoom(f.dataset.side)}});
}
function openZoom(side){var z=$("cp-zoom");if(!z)return;$("cp-zoom-svg").innerHTML=garmentSVG(side,st.pick,false);z.hidden=false}
function renderPresets(){
  var wrap=$("cp-presets");if(!wrap)return;wrap.innerHTML="";
  CFG.presets.forEach(function(pr){
    var pk=(st.mode===pr.id)?st.pick:picksOf(pr);   /* えらんでいる型は、今の柄（ONE POINT の柄の変更も）で小さい見本を描く */
    var b=document.createElement("button");b.type="button";b.dataset.id=pr.id;b.setAttribute("aria-pressed",String(st.mode===pr.id));
    b.innerHTML='<span class="cp-mini">'+garmentSVG("front",pk,false)+garmentSVG("back",pk,false)+'</span><b>'+esc(pr.name)+'</b><small>'+esc(pr.desc)+'</small><span class="cp-price">'+yen(totalOf(picksOf(pr),pr))+'（税込）</span>';
    b.onclick=function(){if(st.busy)return;choosePreset(pr)};wrap.appendChild(b);
  });
}
/* ONE POINT のときだけ、左胸の柄を絵つきの四角いボタンで5つ並べる */
function renderChoose(){
  var pr=presetById(st.mode),sec=$("cp-choose-sec"),box=$("cp-choose");if(!sec||!box)return;
  if(!pr||!pr.choose){sec.hidden=true;box.innerHTML="";return}
  var p=placeById(pr.choose.place),cur=st.pick[pr.choose.place];sec.hidden=false;box.innerHTML="";
  pr.choose.designs.forEach(function(id){var d=designById(id);if(!d)return;
    var b=document.createElement("button");b.type="button";b.dataset.id=id;b.setAttribute("aria-pressed",String(id===cur));b.title=d.name+"（"+sizeText(d,p)+"）";
    b.innerHTML='<img src="'+esc(d.file)+'" alt="'+esc(d.name)+'"><small>'+esc(d.short||d.name)+'</small>';
    b.onclick=function(){if(st.busy)return;st.pick[pr.choose.place]=id;refresh()};box.appendChild(b);
  });
}
function renderSizes(){
  var sb=$("cp-sizes");if(!sb)return;
  Array.prototype.forEach.call(sb.children,function(x){x.setAttribute("aria-pressed",String(x.textContent===st.size))});
}
function renderSum(){
  var ts=$("cp-tag-size");if(ts)ts.textContent=st.size||"";   /* プリントタグのサイズの欄＝えらんだサイズ */
  var pr=presetById(st.mode),n=placesChosen();
  var tot=$("cp-total");   /* 受付を止めている間（enabled=false）は下の欄が無い。無くても止まらないように（Codex #222 P2） */
  if(tot){if(!pr||!n){tot.textContent="型をえらんでください"}else{tot.textContent=yen(totalTax())}}
  var what=[];if(pr)what.push(pr.name);
  if(pr&&pr.choose){var d=designById(st.pick[pr.choose.place]);if(d)what.push(d.short||d.name)}
  what.push(st.size?("サイズ "+st.size):"サイズをえらんでください");
  var wt=$("cp-what");if(wt)wt.textContent=what.join(" ／ ")+(pr&&n?"（税込・送料込み）":"");
  /* 注文の中身（くわしく）：場所と柄と大きさ */
  var lines=[];CFG.places.forEach(function(p){var d=designById(st.pick[p.id]);if(d)lines.push(esc(p.label)+"："+esc(d.name)+"（"+sizeText(d,p)+"）")});
  var t=CFG.tag||{};if(t.file&&n)lines.push(esc(t.label||"")+"（横"+esc(t.w_cm)+"×縦"+esc(t.h_cm)+"cm）");
  var sl=$("cp-sumlines");if(sl)sl.innerHTML=(st.size?"サイズ "+esc(st.size):"サイズ：まだ")+"<br>"+(pr?"型："+esc(pr.name)+"<br>":"")+lines.join("<br>");
  var open=isOpen();
  var ok=CFG.enabled&&!!EP&&open&&n>0&&!!pr&&!!st.size&&!st.busy;var needSize=CFG.enabled&&!!EP&&open&&n>0&&!!pr&&!st.size&&!st.busy;var btn=$("cp-order");if(btn){btn.disabled=!(ok||needSize);if(!st.busy){var end=isEnded();btn.textContent=open?ORDER_LABEL:(end?"受付は\n終了しました":(CFG.openShort+" から\n注文できます"));btn.classList.toggle("cp-wait",!open)}}
  var cl=$("cp-close");if(cl&&isEnded()&&!cl.classList.contains("is-ended")){cl.textContent="カスタムプリントの受付は "+CFG.closeShort+" で終了しました。ありがとうございました。";cl.classList.add("is-ended")}
}
/* ---- 受付の開始（open_at）：カウントダウン・開始前は注文を止める・開始後に紙吹雪（2026-12-07） ----
   時刻は端末の地域（タイムゾーン）に関係ない絶対時刻（Date.now()）で比べる。端末の時計が大きくずれているときは、
   このページを配ったサーバーの時刻（Date ヘッダー）で直す（取れなければ端末の時計のまま）。本当の受付の可否はサーバー（66番）が決める。 */
var ORDER_LABEL="お支払いへ進む",OFF=0,cdTimer=null,lastOpen=null;
function nowMs(){return Date.now()+OFF}
function isEnded(){return !!CFG.closeAt&&nowMs()>=CFG.closeAt}
function isOpen(){return (!CFG.openAt||nowMs()>=CFG.openAt)&&!isEnded()}
function pad(n){return (n<10?"0":"")+n}
var CKEY="kbz-custom-confetti-"+CFG.openAt;
function seenConfetti(){try{return window.localStorage.getItem(CKEY)==="1"}catch(e){return false}}   /* 読めないときは「まだ見ていない」＝出すだけ */
function markConfetti(){try{window.localStorage.setItem(CKEY,"1")}catch(e){}}
function confetti(){
  if(!CFG.confetti)return;markConfetti();
  try{if(window.matchMedia&&window.matchMedia("(prefers-reduced-motion: reduce)").matches)return}catch(e){}   /* 動きを減らす設定の人には出さない */
  var c=document.createElement("canvas"),x=c.getContext&&c.getContext("2d");if(!x)return;
  var W=window.innerWidth,H=window.innerHeight,dpr=Math.min(window.devicePixelRatio||1,2);
  c.className="cp-confetti";c.id="cp-confetti";c.setAttribute("aria-hidden","true");c.width=W*dpr;c.height=H*dpr;x.scale(dpr,dpr);document.body.appendChild(c);
  var COL=["#ffffff","#ffffff","#111111","#111111","#8a8a8a","#c8c8c8","#b3262d"],P=[],N=Math.min(260,90+Math.round(W*H/2600));
  /* 左下・右下から斜め上に打ち上げ＋真ん中から全方向にバーン */
  for(var i=0;i<N;i++){var k=i%3,a,v,ox,oy;
    if(k===0){ox=0;oy=H;a=-Math.PI/2+0.2+Math.random()*0.7;v=15+Math.random()*14}
    else if(k===1){ox=W;oy=H;a=-Math.PI/2-0.2-Math.random()*0.7;v=15+Math.random()*14}
    else{ox=W/2;oy=H*0.35;a=Math.random()*Math.PI*2;v=5+Math.random()*12}
    P.push({x:ox,y:oy,vx:Math.cos(a)*v,vy:Math.sin(a)*v,w:5+Math.random()*6,h:8+Math.random()*8,r:Math.random()*6.28,vr:(Math.random()-.5)*0.4,t:Math.random()*6.28,col:COL[i%COL.length]})}
  var T=3000,t0=null;   /* 3秒で消える（最後の0.7秒で薄く） */
  function step(ts){if(t0===null)t0=ts;var e=ts-t0;x.clearRect(0,0,W,H);x.globalAlpha=e>T-700?Math.max(0,(T-e)/700):1;
    P.forEach(function(p){p.vx*=0.96;p.vy=Math.min(p.vy*0.96+0.22,3.2);p.x+=p.vx+Math.sin(p.t)*0.9;p.y+=p.vy;p.r+=p.vr;p.t+=0.1;
      x.save();x.translate(p.x,p.y);x.rotate(p.r);x.scale(1,Math.cos(p.t));x.fillStyle=p.col;x.fillRect(-p.w/2,-p.h/2,p.w,p.h);
      if(p.col==="#ffffff"){x.strokeStyle="rgba(0,0,0,.25)";x.lineWidth=1;x.strokeRect(-p.w/2,-p.h/2,p.w,p.h)}x.restore()});
    if(e<T)window.requestAnimationFrame(step);else if(c.parentNode)c.parentNode.removeChild(c)}
  window.requestAnimationFrame(step);
}
function tick(){
  if(!CFG.openAt)return;
  var cd=$("cp-cd"),r=CFG.openAt-nowMs(),open=r<=0;
  if(!open){var s=Math.ceil(r/1000),h=Math.floor(s/3600),m=Math.floor(s%3600/60),sec=s%60;
    if(cd)cd.hidden=false;
    setNum("時間",pad(h));setNum("分",pad(m));setNum("秒",pad(sec));
    if(cd)cd.setAttribute("aria-label","OPEN まで あと "+h+"時間"+m+"分"+sec+"秒")}
  if(lastOpen!==open){var was=lastOpen;lastOpen=open;renderSum();
    if(open&&was===false&&!isEnded()){confetti();nowOpen()}   /* カウントダウン中に開いていて 0 になった瞬間：NOW OPEN → たたむ */
  }
  if(open&&cd&&!cd.classList.contains("is-open"))cd.hidden=true;   /* 開始の後に開いた人には待合室を出さない */
  clearTimeout(cdTimer);cdTimer=null;
  if(!open)cdTimer=setTimeout(tick,(r%1000||1000)+15);   /* 次の秒の変わり目に合わせて動かす（0 になる瞬間が最大1秒遅れないように） */
}
function reduced(){try{return !!(window.matchMedia&&window.matchMedia("(prefers-reduced-motion: reduce)").matches)}catch(e){return false}}
/* 待合室の数字：変わった所だけ書き換え、変わった数字は少し上からふっと入る（動きを減らす設定の人には CSS で止める） */
function setNum(u,v){var cd=$("cp-cd");if(!cd)return;var n=cd.querySelector('.cd-n[data-u="'+u+'"]');if(!n||n.textContent===v)return;
  var first=n.textContent==="--";n.textContent=v;if(!first){n.classList.remove("cd-flip");void n.offsetWidth;n.classList.add("cd-flip")}}
/* 待合室をたたんで、下のページ（説明・型・注文欄）を見せる。もう下まで読み進めていた人は、見ている所がずれないように戻す */
var cdClosed=false;
function closeWait(){var cd=$("cp-cd");if(!cd||cdClosed)return;cdClosed=true;
  var h=cd.offsetHeight,below=(window.scrollY||0)>cd.offsetTop+h-10;
  if(below||reduced()){cd.hidden=true;if(below)window.scrollBy(0,-h);return}
  cd.style.height=h+"px";void cd.offsetHeight;cd.classList.add("is-out");cd.style.height="0px";
  var done=false,fin=function(){if(done)return;done=true;cd.hidden=true;cd.style.height=""};
  cd.addEventListener("transitionend",function(e){if(e.target===cd)fin()});setTimeout(fin,650)}
/* 0 になった瞬間：待合室が「NOW OPEN」に切り替わる（紙吹雪は confetti()）。1.4秒後に待合室がたたまれて下のページへ（「注文する ↓」ですぐ進める） */
function nowOpen(){var cd=$("cp-cd");if(!cd)return;cd.classList.add("is-open");cd.setAttribute("aria-label","NOW OPEN");
  var go=$("cp-cd-go");if(go)go.onclick=closeWait;setTimeout(closeWait,1400)}
/* サーバーの時刻（Date ヘッダー）を1回だけ見る。1.2秒で返らなければ端末の時計のまま進める */
function syncClock(done){var fin=false,end=function(){if(!fin){fin=true;done()}};
  try{var t1=Date.now();fetch(location.href,{method:"HEAD",cache:"no-store"}).then(function(r){var d=Date.parse(r.headers.get("date")||"");
    if(!isNaN(d)){var off=d+(Date.now()-t1)/2-Date.now();if(Math.abs(off)>30000)OFF=off}end()}).catch(end)}catch(e){end();return}
  setTimeout(end,1200)}
/* 受付の終了（close_at・2026-12-08）：ページを開いたまま終了時刻を過ぎたら、ボタンを止めて「終了しました」に変える */
function watchClose(){if(!CFG.closeAt)return;var r=CFG.closeAt-nowMs();if(r<=0){renderSum();return}
  setTimeout(watchClose,Math.min(r+50,6*3600*1000))}
function startOpenAt(){
  if(!CFG.openAt)return;
  var bar=$("cp-bar"),cd0=$("cp-cd");if(bar&&cd0)cd0.style.setProperty("--cpbar",bar.offsetHeight+"px");   /* 下に止めた注文の欄に、待合室の下（スクロールの合図）が隠れないように */
  lastOpen=!CFG.openAt||nowMs()>=CFG.openAt;tick();   /* 「開始したか」だけで比べる（終了の後に開いた人に、開始の演出を出さない・Codex #241 P2） */
  syncClock(function(){tick();
    if(lastOpen&&!isEnded()&&!seenConfetti())confetti()});   /* 開始後に初めて開いた人には1回だけ */
}
function choosePreset(pr){
  CFG.places.forEach(function(p){st.pick[p.id]=""});
  var k=picksOf(pr);Object.keys(k).forEach(function(id){if(placeById(id))st.pick[id]=k[id]});
  st.mode=pr.id;msg("");refresh();
}
function refresh(){renderPreview();renderPresets();renderChoose();renderSizes();renderSum()}
function msg(t,bad){var m=$("cp-msg");if(!m)return;m.textContent=t||"";m.hidden=!t;m.className="cp-msg"+(bad?" bad":"")}
/* 送信中は、注文ボタンだけでなくサイズ・型・柄の操作もすべて止める（送った内容と画面がずれないように・Codex #192 P1） */
function cpLockControls(on){
  Array.prototype.forEach.call(document.querySelectorAll('#cp-sizes button, #cp-presets button, #cp-choose button'),function(b){b.disabled=on});
}
function order(){
  if(st.busy)return;   /* 送信中は2回目を受け付けない（返事を待つ間に柄を変えても、ボタンは再び押せない） */
  if(!CFG.enabled||!EP){msg("ただいま受付の準備中です。",true);return}
  if(isEnded()){msg("カスタムプリントの受付は終了しました。",true);renderSum();return}   /* 終了の後は送らない */
  if(!isOpen()){msg(CFG.openShort+" から注文できます。",true);return}   /* 開始前は送らない（無理に押されても） */
  var pr=presetById(st.mode);if(!pr||!placesChosen()){msg("型をえらんでください。",true);return}
  if(!st.size){msg("サイズをえらんでください。",true);var sz=$("cp-sizes");if(sz&&sz.scrollIntoView)sz.scrollIntoView({behavior:"smooth",block:"center"});return}
  st.busy=true;cpLockControls(true);var btn=$("cp-order");btn.disabled=true;var t0=btn.textContent;btn.textContent="準備中…";
  /* 送るのは サイズ・型のID・（ONE POINT なら）柄のID だけ（場所・金額は送らない＝サーバーが型の中身と金額を決める） */
  var body={action:"custom",size:st.size,menu:pr.id,design:(pr.choose?(st.pick[pr.choose.place]||""):"")};
  var sig=JSON.stringify(body);if(!st.key||st.keySig!==sig){st.key="k"+Date.now().toString(36)+Math.random().toString(36).slice(2,12);st.keySig=sig}body.key=st.key;
  fetch(EP,{method:"POST",headers:{"Content-Type":"text/plain;charset=utf-8"},body:JSON.stringify(body)}).then(function(r){return r.json()}).then(function(j){
    if(j&&j.ok&&j.url){btn.textContent="お支払いの画面へ移ります…";location.href=j.url;return}
    st.busy=false;cpLockControls(false);btn.textContent=t0;renderSum();
    if(j&&j.code==="full")msg("ただいま受付が混み合っています（同時にお作りできる数に達しました）。少し時間をおいてお試しください。",true);
    else if(j&&j.code==="closed")msg("ただいまカスタムプリントの受付を止めています。",true);
    else if(j&&j.code==="ended")msg("カスタムプリントの受付は終了しました。",true);   /* サーバー（66番）が終了の後を断ったとき */
    else if(j&&j.code==="notyet")msg((CFG.openShort||"開始の時刻")+" から注文できます。",true);   /* サーバー（66番）が開始前を断るようになったとき用 */
    else msg("うまく受け付けられませんでした。少し時間をおいて、もう一度お試しください。",true);
  }).catch(function(){st.busy=false;cpLockControls(false);btn.textContent=t0;renderSum();msg("通信がうまくいきませんでした。電波の良い所で、もう一度お試しください。",true)});
}
document.addEventListener("DOMContentLoaded",function(){
  /* サイズ（はじめは何もえらばない・まちがってSで頼む事故を防ぐ） */
  var sb=$("cp-sizes");CFG.sizes.forEach(function(s){
    var b=document.createElement("button");b.type="button";b.textContent=s;b.setAttribute("aria-pressed","false");
    b.onclick=function(){if(st.busy)return;st.size=s;msg("");renderSizes();renderSum()};sb.appendChild(b);
  });
  var z=$("cp-zoom");if(z){z.onclick=function(e){if(e.target===z||e.target.id==="cp-zoom-close")z.hidden=true}}
  if(CFG.presets.length)choosePreset(CFG.presets[0]);else refresh();   /* はじめは先頭の型をえらんだ状態で見せる */
  var btn=$("cp-order");if(btn)btn.onclick=order;
  startOpenAt();
  if(CFG.closeAt){if(CFG.openAt)setTimeout(watchClose,1500);else syncClock(function(){renderSum();watchClose()})}   /* 時計合わせ（syncClock）のあとに見張りを始める */
});
})();</script>''')


def build(write, head, foot, endpoint, shop_name, cfg, now=None):
    """カスタムプリント注文ページ /custom/ を書き出す。enabled のとき True を返す（サイトマップに入れる）。
    now：作る時刻（テスト用。ふだんは今）。open_at より前に作ったときは、待合室（カウントダウン）と「◯/◯ ◯:◯ から注文できます」のボタンで作る。
    開始の後に作り直したときは箱を出さない（ブラウザ側でも、開始時刻を過ぎたら箱を隠してボタンを押せるようにする）。"""
    path = '/custom/'
    notices = cfg.get('notices', [])
    enabled = bool(cfg.get('enabled'))
    oi = open_info(cfg)
    now = now or datetime.now(timezone.utc)
    ci = close_info(cfg)
    ended = bool(ci) and now >= ci['dt']
    before_open = bool(oi) and now < oi['dt'] and not ended
    countdown = _countdown_html(oi) if before_open else ''
    btn_text = (oi['short'] + ' から\n注文できます') if before_open else 'お支払いへ進む'
    if ended:
        btn_text = '受付は\n終了しました'
    # 「◯まで」の1行（期間限定）。終了の後は「終了しました」。ブラウザ側でも終了時刻を過ぎたら書き換える
    if ci:
        close_html = ('<p class="cp-close' + (' is-ended' if ended else '') + '" id="cp-close">'
                      + (_esc('カスタムプリントの受付は ' + ci['short'] + ' で終了しました。ありがとうございました。') if ended
                         else '期間限定｜受付は <b>' + _esc(ci['short']) + '</b> まで')
                      + '</p>')
    else:
        close_html = ''

    def bar(text):
        return (
            '<div class="cp-bar" id="cp-bar"><div class="cp-sum"><div class="cp-total" id="cp-total">型をえらんでください</div><div class="cp-what" id="cp-what"></div></div>'
            '<button type="button" class="btn kin cp-order' + (' cp-wait' if '\n' in text else '') + '" id="cp-order" disabled>' + _esc(text) + '</button></div>'
        )
    prep = '<p class="cp-prep">カスタムプリントの受付は、ただいま準備中です。はじまりましたら、このページと Instagram でお知らせします。</p>'

    notices_html = ''.join('<li>' + _esc(n) + '</li>' for n in notices)
    concept_html = ''.join('<div><b>' + _esc(c[0]) + '</b><p>' + _esc(c[1]) + '</p></div>' for c in cfg.get('concept', []))
    style_html = _style_html(cfg)

    def page(ordering, cd='', btn='お支払いへ進む'):
        return _css() + f'''
{cd}<main class="wrap page cp" id="cp-top">
  {{TESTNOTE}}<h1>カスタムプリント 古着スウェット</h1>
  <p class="cp-lead">古着のスウェット1枚に、小判鮫オリジナルのタトゥー柄を刷ってお届けします（オンライン限定・受注生産）。</p>
  {{CLOSE}}
  <div class="cp-concept">{concept_html}</div>

  <div class="cp-stick">
    <div class="cp-preview" id="cp-preview"></div>
    <p class="cp-hint">見本はイメージ（灰色のボディ・黒のインク）。タップで拡大</p>
  </div>

  <h2><span class="cp-no">01</span>型をえらぶ</h2>
  <div class="cp-presets" id="cp-presets" role="group" aria-label="型"></div>

  <section id="cp-choose-sec" hidden>
    <h2><span class="cp-no">02</span>左胸の柄をえらぶ</h2>
    <div class="cp-choose" id="cp-choose" role="group" aria-label="左胸の柄"></div>
  </section>

  <h2><span class="cp-no">03</span>サイズをえらぶ</h2>
  <div class="cp-sizes" id="cp-sizes" role="group" aria-label="サイズ"></div>
  <p class="cp-note-ink">古着なので、同じサイズでも1着ずつ大きさが少し違います。</p>

  <p class="cp-msg" id="cp-msg" hidden></p>
  {'' if ordering else prep}
  <p class="cp-note-ink">※ ボディの色・ブランド・インクの色（白か黒）はご指定いただけません。値段は型ごとに決まっています（税込・送料込み。ご注文時にサーバーで計算し直します）。</p>
  <p class="cp-note-ink">お支払いは Square の画面で行います。カード番号や個人情報などは Square が管理し、当店では保管いたしません（お届け先は発送のためだけに使います）。</p>

  <details>
    <summary>ご注文の中身・ご注文の前に</summary>
    <div class="cp-note-ink" id="cp-sumlines"></div>
    <ul class="cp-rules">{notices_html}
      <li>特定商取引法に基づく表記は <a href="/tokushoho/">こちら</a> をご覧ください。</li>
    </ul>
  </details>
  {style_html}
</main>
<div class="cp-zoom" id="cp-zoom" hidden><div class="cp-zoom-in"><div id="cp-zoom-svg"></div><button type="button" class="btn" id="cp-zoom-close">閉じる</button></div></div>
{bar(btn) if ordering else ''}
'''

    main = page(enabled, countdown, btn_text).replace('{TESTNOTE}', '').replace('{CLOSE}', close_html) + _js(endpoint, cfg)

    if cfg.get('test_page'):   # オーナーの試し用（隠しページ・検索に出さない・サイトマップに入れない）。受付の可否はサーバー（66番の CP_ENABLE）が決める
        tcfg = dict(cfg, enabled=True, open_at=None, close_at=None)   # 試し用は開始時刻で止めない（カウントダウン・紙吹雪も出さない）
        tmain = page(True).replace('{CLOSE}', '').replace('{TESTNOTE}', '<p class="cp-prep">【テスト用のページ】公開前の試しです。お支払いの画面まで進めます（払わずに戻れば何も起きません）。</p>') + _js(endpoint, tcfg)
        write('/custom/test/index.html', head('ja', 'カスタムプリント（テスト）｜' + shop_name, 'テスト用', '/custom/test/', noindex=True) + tmain + foot('ja'))

    desc = '小判鮫が買い付けた古着のスウェットに、オリジナルのタトゥー柄を刷ってお届けします。柄の組み合わせ（型）をえらぶだけ。オンライン限定・受注生産。'
    write(path + 'index.html', head('ja', 'カスタムプリント古着スウェット｜' + shop_name, desc, path, noindex=(not enabled)) + main + foot('ja'))
    return enabled


def _esc(s):
    return str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')


def yen(n):
    return '{:,}'.format(int(n)) + '円'
