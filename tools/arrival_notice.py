# -*- coding: utf-8 -*-
"""入荷の無い水曜の告知（2026-12-04 新規・C-1123-01）

何をするか：トップの「NEW ARRIVAL」の見出しの下に、新着の無い週だけ1行出す。
  日本語「今週の水曜（12/3）は、新着の入荷がありません。」／英語 "No new arrivals this Wednesday (Dec 3)."

元になる事実：data/announce.json（火曜 21:05 ごろに tools/announce.py が書く。水曜に公開予定の商品が0点なら count が 0）。
  announce.json が変わっても build-site は動かない（announce.yml の説明のとおり）ので、ページを作る時には埋め込まず、
  お客さんのブラウザが /data/announce.json を読んで決める。読めない・形が違う時は何も出さない（今と同じ表示）。
  読めなかった理由（HTTP の番号・解析の失敗）は、ブラウザのコンソールに console.warn で残す（黙って捨てない）。

出す条件（全部そろった時だけ）：
  1. count がちょうど 0（数字）
  2. publish_date が水曜の日付
  3. 今が「その前日（火曜）21:00」から「次の火曜 21:00」の間（日本時間）
  4. その水曜以降に公開された商品がページに無い（latest＝ページを作った時の、売り物の一番新しい公開日。
     火曜の夜のあとに公開OKが出て水曜に新着が並んだ時は、出さない）

値段・在庫・購入の流れには触らない。
"""
import json
import re

SRC = '/data/announce.json'

# 判定（純粋関数・tools/test_arrival_notice.py が node で試す）。meta＝announce.json の中身、nowMs＝今（ミリ秒）、latest＝'YYYY-MM-DD' か ''。
# 返り値：出さない時は null、出す時は {m: 月, d: 日}。
JS_DECIDE = (
    'function noarrDecide(meta,nowMs,latest){'
    'if(!meta||meta.count!==0||typeof meta.publish_date!=="string")return null;'
    'var x=/^(\\d{4})-(\\d{2})-(\\d{2})$/.exec(meta.publish_date);if(!x)return null;'
    'var y=+x[1],m=+x[2],d=+x[3],day0=Date.UTC(y,m-1,d);'
    'var dt=new Date(day0);if(dt.getUTCMonth()!==m-1||dt.getUTCDate()!==d||dt.getUTCDay()!==3)return null;'
    'var from=day0-12*3600000,until=from+7*86400000;'   # 日本時間の前日21:00＝UTC の前日12:00
    'if(!(nowMs>=from&&nowMs<until))return null;'
    'if(typeof latest==="string"&&/^\\d{4}-\\d{2}-\\d{2}/.test(latest)&&latest.slice(0,10)>=meta.publish_date)return null;'
    'return {m:m,d:d};}'
)

_MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

CSS = '<style>.noarr{margin:6px 0 12px;font-size:13px;line-height:1.7;color:var(--usu)}</style>'


def latest_date(products):
    """売り物の一番新しい公開日（'YYYY-MM-DD'）。無ければ ''。"""
    ds = [str(p.get('published_date') or '')[:10] for p in products]
    ds = [d for d in ds if re.match(r'^\d{4}-\d{2}-\d{2}$', d)]
    return max(ds) if ds else ''


def html(lang, latest=''):
    """トップに置く1行（最初は隠しておき、条件がそろった時だけブラウザが出す）。"""
    ja = lang == 'ja'
    latest = latest if re.match(r'^\d{4}-\d{2}-\d{2}$', str(latest or '')) else ''
    text = ('"今週の水曜（"+r.m+"/"+r.d+"）は、新着の入荷がありません。"' if ja
            else '"No new arrivals this Wednesday ("+' + json.dumps(_MON) + '[r.m-1]+" "+r.d+")."')
    return (CSS + f'<p class="noarr" id="noarr" role="status" hidden data-latest="{latest}"></p>'
            '<script>(function(){' + JS_DECIDE +
            'var e=document.getElementById("noarr");if(!e||!window.fetch)return;'
            f'fetch("{SRC}",{{cache:"no-cache"}}).then(function(x){{if(!x.ok)throw new Error("HTTP "+x.status);return x.json();}}).then(function(meta){{'
            'var r=noarrDecide(meta,Date.now(),e.getAttribute("data-latest")||"");if(!r)return;'
            'e.textContent=' + text + ';e.hidden=false;'
            '}).catch(function(err){if(window.console&&console.warn)console.warn("[noarr] ' + SRC + ' を読めませんでした（入荷の案内は出しません）:",err&&err.message||err);});})();</script>')
