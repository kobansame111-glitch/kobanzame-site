# -*- coding: utf-8 -*-
"""小判鮫サイト カスタムプリント古着スウェット 注文ページ v2（2026-12-06 型と大小の柄を足す）／v1（2026-12-01 新規・S-1201-01）
仕様書：受付デスク「仕様書_サイト_カスタムプリントスウェット_v1.1」。食い違ったらオーナーの指示が正。

/custom/ を1枚作る。中身（柄・場所・値段・上限・注意）は data/custom.json。
- 主役は店が組み合わせを決めた「型」（data/custom.json の presets）。お客さんはサイズと型をえらぶだけ。
  自分で組み合わせたい人は「自分で組み合わせる」から、場所ごとに柄をえらぶ（今までの作り）。色・インクは選べない（小判鮫が決める）。
- 柄には大小がある（kind）。大きい柄は前・後ろの真ん中（大きい柄の場所）だけ、小さい柄は十字で4つに分けたマスだけに置ける。
  前（後ろ）は「大きい柄1つ」か「小さい柄を4マスまで」のどちらか（重なる選び方をしたら、先にえらんでいた方を外して知らせる）。
- 選ぶと、スウェットの前・後ろの見本の画像（data/custom.json の bodies）に柄を重ねた見本がその場で変わる（ブラウザの中だけ。サーバーに送らない）。
- 合計（税込）も同じ画面ですぐ変わる。場所を1つも選ばないと注文できない。
- 注文は今の購入の仕組み（63c・CART_ENDPOINT）に「action: custom」を足して送る。送るのは「サイズ・場所ごとの柄ID」だけ（金額は送らない＝サーバーが計算し直す）。{ok,url} が返ったら Square のお支払い画面へ。
- enabled が true でないとき（63c のカスタム受付がまだ本番に出ていない間）は「準備中」を出し、注文ボタンは出さない。見本と値段は見せる。
"""
import json


def _css():
    return """<style>
.cp{max-width:860px;margin:0 auto}
.cp h1{letter-spacing:.06em}
.cp .cp-lead{color:var(--usu);font-size:14px;line-height:1.8;margin:8px 0 22px}
.cp h2{font-size:16px;margin:26px 0 10px;letter-spacing:.06em}
.cp-preview{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin:6px 0 2px}
.cp-garment{border:1px solid var(--line,#ddd);background:var(--sumi);padding:8px}
.cp-garment figcaption{text-align:center;font-size:12px;color:var(--usu);margin-top:4px}
.cp-garment svg{width:100%;height:auto;display:block}
.cp-note-ink{font-size:12px;color:var(--usu);line-height:1.7;margin:8px 0 0}
.cp-field{margin:8px 0 2px}
.cp-sizes,.cp-designs{display:flex;flex-wrap:wrap;gap:8px;margin:6px 0}
.cp-sizes button,.cp-designs button{min-height:44px;padding:0 14px;border:1px solid var(--line,#ddd);background:var(--sumi);color:var(--kinari);font:inherit;cursor:pointer}
.cp-sizes button[aria-pressed=true]{border:2px solid var(--kin);padding:0 13px}
.cp-designs{gap:10px}
.cp-designs button{display:flex;flex-direction:column;align-items:center;gap:4px;width:92px;padding:8px 6px;line-height:1.3}
.cp-designs button[aria-pressed=true]{border:2px solid var(--kin);padding:7px 5px}
.cp-designs button img{width:68px;height:68px;object-fit:contain;background:#fff}
.cp-chosen{display:grid;grid-template-columns:repeat(auto-fill,minmax(140px,1fr));gap:10px;margin:10px 0 0}
.cp-chosen figure{margin:0;border:1px solid var(--line,#ddd);padding:8px;text-align:center;background:#c8c8c8}
.cp-chosen img{width:100%;height:130px;object-fit:contain;display:block}
.cp-chosen figcaption{font-size:12px;line-height:1.5;margin-top:6px;color:#222}
.cp-steps{margin:0 0 22px;padding-left:1.4em;font-size:14px;line-height:1.9}
.cp-steps li{margin:2px 0}
.cp-steps b{color:var(--kinari)}
.cp-designs button small{font-size:11px;color:var(--usu);text-align:center}
.cp-place{border:1px solid var(--line,#ddd);padding:12px 14px;margin:10px 0}
.cp-place>b{font-size:14px}
.cp-sum{border-top:1px solid var(--line,#ddd);border-bottom:1px solid var(--line,#ddd);padding:14px 0;margin:20px 0;font-size:15px;line-height:1.9}
.cp-sum .cp-total{font-size:22px;font-family:var(--mincho,serif);color:var(--kinari)}
.cp-order{display:block;width:100%;min-height:52px;font-size:16px}
.cp-order:disabled{opacity:.5;cursor:not-allowed}
.cp-sizes button:disabled,.cp-designs button:disabled{opacity:.5;cursor:not-allowed}
.cp-msg{padding:12px 14px;border:1px solid var(--kin);margin:12px 0;font-size:14px;line-height:1.7}
.cp-msg.bad{border-color:#d9534f;color:#e8786f}
.cp-prep{padding:14px 16px;border:1px dashed var(--line,#ccc);color:var(--usu);font-size:14px;line-height:1.8;margin:12px 0}
.cp-rules{color:var(--usu);font-size:13px;line-height:1.8;margin:8px 0 0;padding-left:1.1em}
.cp-rules li{margin:4px 0}
.cp-concept{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:4px 0 22px}
.cp-concept div{border:1px solid var(--line,#ddd);padding:12px 14px}
.cp-concept b{display:block;font-family:var(--mincho,serif);font-size:18px;letter-spacing:.08em;color:var(--kinari);margin-bottom:6px}
.cp-concept p{margin:0;font-size:13px;line-height:1.8;color:var(--usu)}
.cp-presets{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:10px;margin:6px 0}
.cp-presets button{display:block;text-align:left;min-height:44px;padding:12px 14px;border:1px solid var(--line,#ddd);background:var(--sumi);color:var(--kinari);font:inherit;cursor:pointer;line-height:1.6}
.cp-presets button[aria-pressed=true]{border:2px solid var(--kin);padding:11px 13px}
.cp-presets button b{display:block;font-size:16px;letter-spacing:.06em}
.cp-presets button small{display:block;font-size:12px;color:var(--usu)}
.cp-presets button .cp-price{display:block;font-size:14px;margin-top:4px;color:var(--kin)}
.cp-presets button:disabled{opacity:.5;cursor:not-allowed}
.cp-free-lead{font-size:13px;color:var(--usu);line-height:1.8;margin:12px 0 4px}
.cp-place .cp-kind{font-size:11px;color:var(--usu);margin-left:6px}
@media(max-width:520px){.cp-preview,.cp-concept{grid-template-columns:1fr}}
</style>"""


def _js(endpoint, cfg):
    # 画面に渡す設定（表示用）。金額の計算もここに持つが、注文時は金額を送らずサーバー（66番）が計算し直す。
    data = {
        'enabled': bool(cfg.get('enabled')),
        'bodyEx': cfg.get('body_price_ex', 3000),
        'placeEx': cfg.get('place_price_ex', 2000),
        'placeExL': cfg.get('place_price_ex_l', 3000),
        'tax': cfg.get('tax_rate', 0.1),
        'sizes': cfg.get('sizes', []),
        'places': cfg.get('places', []),
        'designs': cfg.get('designs', []),
        'presets': cfg.get('presets', []),
        'pxPerCm': cfg.get('px_per_cm', 3),
        'bodies': {k: v for k, v in (cfg.get('bodies') or {}).items() if not k.startswith('_')},
    }
    return ('<script>(function(){var EP=' + json.dumps(endpoint) + ',CFG=' + json.dumps(data, ensure_ascii=False) + r''';
var $=function(id){return document.getElementById(id)};
function esc(s){return String(s==null?"":s).replace(/[&<>"]/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]})}
function yen(n){return Number(n).toLocaleString("ja-JP")+"円"}
/* pick: {placeId: designId}／mode: えらんだ型のID・"free"（自分で組み合わせる）・""（まだ）／busy: 注文を送って返事を待っている間 true
   key: 同じ選び方で送り直したときは同じ合言葉（サーバーが同じ支払いリンクを返す＝二度押しで二重にならない） */
var st={size:(CFG.sizes[0]||""),pick:{},mode:"",busy:false,key:"",keySig:""};
CFG.places.forEach(function(p){st.pick[p.id]=""});
function placeById(id){return CFG.places.filter(function(p){return p.id===id})[0]||null}
function designById(id){return CFG.designs.filter(function(d){return d.id===id})[0]||null}
function presetById(id){return CFG.presets.filter(function(p){return p.id===id})[0]||null}
function placesChosen(){var n=0;CFG.places.forEach(function(p){if(st.pick[p.id])n++});return n}
/* 合計（税込）。サーバー（66番）と同じ式：(ボディ + 場所ごとの値段（小さい柄の場所・大きい柄の場所）) × (1+税)。場所0なら0 */
function totalOf(pick){var ex=CFG.bodyEx,n=0;CFG.places.forEach(function(p){if(pick[p.id]){n++;ex+=(p.kind==="L"?CFG.placeExL:CFG.placeEx)}});return n?Math.round(ex*(1+CFG.tax)):0}
function totalTax(){return totalOf(st.pick)}
/* 柄の実際の大きさ（cm）：場所の枠（横×縦）に、柄の縦横の比のまま収める */
function sizeOf(d,p){var bw=Number(p.box_w_cm)||8,bh=Number(p.box_h_cm)||10,rw=Number(d.ratio_w)||1,rh=Number(d.ratio_h)||1,w=bw,h=bw*rh/rw;if(h>bh){h=bh;w=bh*rw/rh}return{w:Math.round(w*2)/2,h:Math.round(h*2)/2}}
function sizeText(d,p){var z=sizeOf(d,p);return "横"+z.w+"×縦"+z.h+"cm"}

/* 見本のボディ（前/後ろ）。ChatGPT で作ったスウェットの画像（背景は透明・data/custom.json の bodies） */
function garmentSVG(side){var b=(CFG.bodies||{})[side]||{};
  var W=Number(b.w)||744,H=Number(b.h)||715;
  return '<svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="スウェットの見本（'+(side==="back"?"後ろ":"前")+'）">'
    +'<image href="'+esc(b.file||"")+'" x="0" y="0" width="'+W+'" height="'+H+'"/>'
    +CFG.places.filter(function(p){return p.side===side}).map(function(p){return '<g id="cp-slot-'+p.id+'"></g>'}).join('')+'</svg>';
}
/* 柄を場所に重ねる（見本の画像は1cm＝px_per_cm。x＝柄の中心・top＝柄の上の端） */
function drawSlot(placeId){
  var g=$("cp-slot-"+placeId);if(!g)return;var p=placeById(placeId),id=st.pick[placeId],d=id&&designById(id);
  if(!d||!p){g.innerHTML="";return}
  var k=CFG.pxPerCm||3,z=sizeOf(d,p),w=z.w*k,h=z.h*k;
  g.innerHTML='<image href="'+esc(d.file)+'" x="'+(Number(p.x)-w/2)+'" y="'+Number(p.top)+'" width="'+w+'" height="'+h+'" preserveAspectRatio="xMidYMid meet"/>';
}
function renderSum(){
  var n=placesChosen();
  if(!n){$("cp-total").textContent="型をえらぶか、場所を1つ以上えらんでください";$("cp-total").classList.remove("cp-total")}
  else{$("cp-total").textContent=yen(totalTax())+"（税込・送料込み）";$("cp-total").classList.add("cp-total")}
  var pr=presetById(st.mode),lines=[];
  CFG.places.forEach(function(p){var d=designById(st.pick[p.id]);if(d)lines.push(esc(p.label)+"："+esc(d.name)+"（"+sizeText(d,p)+"）")});
  $("cp-sumlines").innerHTML="サイズ "+esc(st.size)+"<br>"+(pr?"型："+esc(pr.name)+"<br>":(st.mode==="free"?"自分で組み合わせる<br>":""))+lines.join("<br>");
  var ok=CFG.enabled&&!!EP&&n>0&&!st.busy;var btn=$("cp-order");if(btn){btn.disabled=!ok}
}
function renderPresets(){
  var wrap=$("cp-presets");if(!wrap)return;wrap.innerHTML="";
  CFG.presets.forEach(function(pr){
    var b=document.createElement("button");b.type="button";b.dataset.id=pr.id;b.setAttribute("aria-pressed",String(st.mode===pr.id));
    b.innerHTML='<b>'+esc(pr.name)+'</b><small>'+esc(pr.desc)+'</small><span class="cp-price">'+yen(totalOf(pr.picks||{}))+'（税込）</span>';
    b.onclick=function(){if(st.busy)return;choosePreset(pr)};wrap.appendChild(b);
  });
  var f=document.createElement("button");f.type="button";f.dataset.id="free";f.setAttribute("aria-pressed",String(st.mode==="free"));
  f.innerHTML='<b>自分で組み合わせる</b><small>場所ごとに、柄を自由にえらべます。</small><span class="cp-price">'+yen(totalOf({f_tr:"x"}))+'〜（税込）</span>';
  f.onclick=function(){if(st.busy)return;st.mode="free";msg("");refresh()};wrap.appendChild(f);
  $("cp-free").hidden=st.mode!=="free";
}
function choosePreset(pr){
  CFG.places.forEach(function(p){st.pick[p.id]=""});
  Object.keys(pr.picks||{}).forEach(function(id){if(placeById(id))st.pick[id]=pr.picks[id]});
  st.mode=pr.id;msg("");refresh();
}
/* 自分で組み合わせる：場所に柄を置く。同じ面で大きい柄と小さい柄が重なる時は、先にえらんでいた方を外して知らせる */
function pickDesign(p,id){
  st.mode="free";st.pick[p.id]=id;var cleared=false;
  if(id)CFG.places.forEach(function(q){if(q.side===p.side&&q.kind!==p.kind&&st.pick[q.id]){st.pick[q.id]="";cleared=true}});
  var face=p.side==="back"?"後ろ":"前";
  msg(cleared?(p.kind==="L"?face+"に大きい柄をえらんだので、"+face+"の小さい柄は外しました。":face+"に小さい柄をえらんだので、"+face+"の大きい柄は外しました。"):"");
  refresh();
}
function renderDesigns(){
  CFG.places.forEach(function(p){
    var wrap=$("cp-designs-"+p.id);if(!wrap)return;wrap.innerHTML="";
    var none=document.createElement("button");none.type="button";none.setAttribute("aria-pressed",String(!st.pick[p.id]));
    none.innerHTML='<small>なし</small>';none.onclick=function(){if(st.busy)return;pickDesign(p,"")};wrap.appendChild(none);
    CFG.designs.filter(function(d){return d.kind===p.kind}).forEach(function(d){
      var b=document.createElement("button");b.type="button";b.setAttribute("aria-pressed",String(st.pick[p.id]===d.id));b.dataset.id=d.id;
      b.innerHTML='<img src="'+esc(d.file)+'" alt="'+esc(d.name)+'" loading="lazy"><small>'+esc(d.name)+'<br>'+sizeText(d,p)+'</small>';
      b.onclick=function(){if(st.busy)return;pickDesign(p,d.id)};wrap.appendChild(b);
    });
  });
}
function renderChosen(){
  var box=$("cp-chosen");if(!box)return;var html="";
  CFG.places.forEach(function(p){var d=designById(st.pick[p.id]);if(!d)return;
    html+='<figure><img src="'+esc(d.file)+'" alt="'+esc(d.name)+'"><figcaption>'+esc(p.label)+'<br>'+esc(d.name)+'（'+sizeText(d,p)+'）</figcaption></figure>'});
  box.innerHTML=html;$("cp-chosen-h").hidden=!html;
}
function refresh(){
  renderPresets();renderDesigns();CFG.places.forEach(function(p){drawSlot(p.id)});renderChosen();renderSum();
}
function msg(t,bad){var m=$("cp-msg");if(!m)return;m.textContent=t||"";m.hidden=!t;m.className="cp-msg"+(bad?" bad":"")}
/* 送信中は、注文ボタンだけでなくサイズ・型・柄の操作もすべて止める（送った内容と画面がずれないように・Codex #192 P1） */
function cpLockControls(on){
  Array.prototype.forEach.call(document.querySelectorAll('#cp-sizes button, #cp-presets button, [id^="cp-designs-"] button'),function(b){b.disabled=on});
}
function order(){
  if(st.busy)return;   /* 送信中は2回目を受け付けない（返事を待つ間に柄を変えても、ボタンは再び押せない） */
  if(!CFG.enabled||!EP){msg("ただいま受付の準備中です。",true);return}
  if(!placesChosen()){msg("型をえらぶか、プリントする場所を1つ以上えらんでください。",true);return}
  st.busy=true;cpLockControls(true);var btn=$("cp-order");btn.disabled=true;var t0=btn.textContent;btn.textContent="準備中…";
  /* 送るのは サイズ・場所ごとの柄ID だけ（金額は送らない＝サーバーが計算し直す） */
  var body={action:"custom",size:st.size};CFG.places.forEach(function(p){body[p.id]=st.pick[p.id]||""});
  var sig=JSON.stringify(body);if(!st.key||st.keySig!==sig){st.key="k"+Date.now().toString(36)+Math.random().toString(36).slice(2,12);st.keySig=sig}body.key=st.key;
  fetch(EP,{method:"POST",headers:{"Content-Type":"text/plain;charset=utf-8"},body:JSON.stringify(body)}).then(function(r){return r.json()}).then(function(j){
    if(j&&j.ok&&j.url){btn.textContent="お支払いの画面へ移ります…";location.href=j.url;return}
    st.busy=false;cpLockControls(false);btn.textContent=t0;renderSum();
    if(j&&j.code==="full")msg("ただいま受付が混み合っています（同時にお作りできる数に達しました）。少し時間をおいてお試しください。",true);
    else if(j&&j.code==="closed")msg("ただいまカスタムプリントの受付を止めています。",true);
    else msg("うまく受け付けられませんでした。少し時間をおいて、もう一度お試しください。",true);
  }).catch(function(){st.busy=false;cpLockControls(false);btn.textContent=t0;renderSum();msg("通信がうまくいきませんでした。電波の良い所で、もう一度お試しください。",true)});
}
document.addEventListener("DOMContentLoaded",function(){
  /* サイズ */
  var sb=$("cp-sizes");CFG.sizes.forEach(function(s){
    var b=document.createElement("button");b.type="button";b.textContent=s;b.setAttribute("aria-pressed",String(s===st.size));
    b.onclick=function(){if(st.busy)return;st.size=s;Array.prototype.forEach.call(sb.children,function(x){x.setAttribute("aria-pressed",String(x.textContent===s))});renderSum()};sb.appendChild(b);   /* サイズを変えたら、合計欄の「サイズ ◯」も更新する（表示と送る内容を一致させる） */
  });
  /* 見本＋自分で組み合わせる時の場所ごとの柄えらび（大きい柄の場所・小さい柄の場所の順） */
  var pv=$("cp-preview"),pl=$("cp-places");
  [["front","前（正面から見た向き）"],["back","後ろ（背中側から見た向き）"]].forEach(function(sd){
    var fig=document.createElement("figure");fig.className="cp-garment";fig.innerHTML=garmentSVG(sd[0])+'<figcaption>'+esc(sd[1])+'</figcaption>';pv.appendChild(fig);
  });
  CFG.places.forEach(function(p){
    var box=document.createElement("div");box.className="cp-place";box.innerHTML='<b>'+esc(p.label)+'</b><span class="cp-kind">'+(p.kind==="L"?"大きい柄":"小さい柄")+'</span><div class="cp-designs" id="cp-designs-'+p.id+'"></div>';pl.appendChild(box);
  });
  if(CFG.presets.length)choosePreset(CFG.presets[0]);else refresh();   /* はじめは先頭の型をえらんだ状態で見せる */
  var btn=$("cp-order");if(btn)btn.onclick=order;
});
})();</script>''')


def build(write, head, foot, endpoint, shop_name, cfg):
    """カスタムプリント注文ページ /custom/ を書き出す。enabled のとき True を返す（サイトマップに入れる）。"""
    path = '/custom/'
    notices = cfg.get('notices', [])
    enabled = bool(cfg.get('enabled'))
    body_ex = cfg.get('body_price_ex', 3000)
    place_ex = cfg.get('place_price_ex', 2000)
    place_ex_l = cfg.get('place_price_ex_l', 3000)
    tax = cfg.get('tax_rate', 0.1)
    body_t = round(body_ex * (1 + tax))
    small_t = round(place_ex * (1 + tax))
    large_t = round(place_ex_l * (1 + tax))

    order_block = (
        '<button type="button" class="btn kin cp-order" id="cp-order" disabled>お支払いへ進む</button>'
        '<p class="cp-msg" id="cp-msg" hidden></p>'
        '<p class="cp-note-ink">※ ボディの色・ブランド・インクの色はご指定いただけません。</p>'
        '<p class="cp-note-ink">お支払いは Square の画面で行います。カードの番号は当店には届きません。</p>'
    ) if enabled else (
        '<p class="cp-prep">カスタムプリントの受付は、ただいま準備中です。はじまりましたら、このページと Instagram でお知らせします。</p>'
        '<p class="cp-msg" id="cp-msg" hidden></p>'
    )

    notices_html = ''.join('<li>' + _esc(n) + '</li>' for n in notices)
    concept_html = ''.join('<div><b>' + _esc(c[0]) + '</b><p>' + _esc(c[1]) + '</p></div>' for c in cfg.get('concept', []))

    main = _css() + f'''
<main class="wrap page cp">
  <h1>カスタムプリント 古着スウェット</h1>
  <p class="cp-lead">古着のスウェット1枚に、小判鮫オリジナルのタトゥー柄を刷ってお届けします（オンライン限定・受注生産）。</p>
  <div class="cp-concept">{concept_html}</div>
  <ol class="cp-steps">
    <li><b>サイズ</b>をえらぶ（S・M・L・XL）</li>
    <li><b>型</b>をえらぶ：柄の組み合わせは小判鮫が決めています。自分で組み合わせることもできます</li>
    <li><b>見本と合計</b>を確かめて、お支払いへ</li>
  </ol>

  <h2>仕上がりの見本</h2>
  <div class="cp-preview" id="cp-preview"></div>
  <p class="cp-note-ink" id="cp-chosen-h" hidden>えらんだ柄を大きく表示しています（実際の大きさは上の見本のとおり）。</p>
  <div class="cp-chosen" id="cp-chosen"></div>
  <p class="cp-note-ink">※ 見本はイメージです（ボディは灰色・インクは黒で表示）。届くボディの色とインクの色（白か黒）は、1着ずつ違います。</p>

  <h2>1. サイズ</h2>
  <div class="cp-sizes" id="cp-sizes" role="group" aria-label="サイズ"></div>

  <h2>2. 型をえらぶ</h2>
  <div class="cp-presets" id="cp-presets" role="group" aria-label="型"></div>
  <div id="cp-free" hidden>
    <p class="cp-free-lead">前と後ろは、それぞれ「真ん中に大きい柄を1つ」か「十字で4つに分けたマスに小さい柄」のどちらかです（両方はえらべません）。大きい柄はサメとコバンザメ・招き猫パンサー、小さい柄はそれ以外の3つです。</p>
    <div id="cp-places"></div>
  </div>

  <h2>3. 合計とお支払い</h2>
  <div class="cp-sum">
    <div id="cp-sumlines"></div>
    <div id="cp-total">型をえらぶか、場所を1つ以上えらんでください</div>
    <p class="cp-note-ink">ボディ {yen(body_t)}＋小さい柄 1か所 {yen(small_t)}／大きい柄 1か所 {yen(large_t)}（いずれも税込・送料込み）。金額はご注文時にサーバーで計算し直します。</p>
  </div>
  {order_block}

  <h2>ご注文の前に</h2>
  <ul class="cp-rules">{notices_html}
    <li>特定商取引法に基づく表記は <a href="/tokushoho/">こちら</a> をご覧ください。</li>
  </ul>
</main>
''' + _js(endpoint, cfg)

    if cfg.get('test_page'):   # オーナーの試し用（隠しページ・検索に出さない・サイトマップに入れない）。受付の可否はサーバー（66番の CP_ENABLE）が決める
        tcfg = dict(cfg, enabled=True)
        tmain = main.replace('<h1>カスタムプリント 古着スウェット</h1>', '<p class="cp-prep">【テスト用のページ】公開前の試しです。お支払いの画面まで進めます（払わずに戻れば何も起きません）。</p><h1>カスタムプリント 古着スウェット</h1>', 1)
        if not enabled:
            tmain = tmain.replace(order_block, '<button type="button" class="btn kin cp-order" id="cp-order" disabled>お支払いへ進む</button><p class="cp-msg" id="cp-msg" hidden></p><p class="cp-note-ink">※ ボディの色・ブランド・インクの色はご指定いただけません。</p>', 1).replace(_js(endpoint, cfg), _js(endpoint, tcfg), 1)
        write('/custom/test/index.html', head('ja', 'カスタムプリント（テスト）｜' + shop_name, 'テスト用', '/custom/test/', noindex=True) + tmain + foot('ja'))

    desc = '小判鮫が買い付けた古着のスウェットに、オリジナルのタトゥー柄を刷ってお届けします。柄の組み合わせ（型）をえらぶだけ。オンライン限定・受注生産。'
    write(path + 'index.html', head('ja', 'カスタムプリント古着スウェット｜' + shop_name, desc, path, noindex=(not enabled)) + main + foot('ja'))
    return enabled


def _esc(s):
    return str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')


def yen(n):
    return '{:,}'.format(int(n)) + '円'
