# -*- coding: utf-8 -*-
"""小判鮫サイト カスタムプリント古着スウェット 注文ページ v1（2026-12-01 新規・S-1201-01）
仕様書：受付デスク「仕様書_サイト_カスタムプリントスウェット_v1.1」。食い違ったらオーナーの指示が正。

/custom/ を1枚作る。中身（柄・場所・値段・上限・注意）は data/custom.json。
- お客さんが選ぶのは「サイズ」「場所ごとの柄」だけ。色・インクは選べない（小判鮫が決める）。
- 選ぶと、スウェットの前・後ろの線画に柄を重ねた見本がその場で変わる（ブラウザの中だけ。サーバーに送らない）。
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
@media(max-width:520px){.cp-preview{grid-template-columns:1fr}}
</style>"""


def _js(endpoint, cfg):
    # 画面に渡す設定（表示用）。金額の計算もここに持つが、注文時は金額を送らずサーバーが計算し直す。
    data = {
        'enabled': bool(cfg.get('enabled')),
        'bodyEx': cfg.get('body_price_ex', 3000),
        'placeEx': cfg.get('place_price_ex', 2000),
        'tax': cfg.get('tax_rate', 0.1),
        'sizes': cfg.get('sizes', []),
        'places': cfg.get('places', []),
        'designs': cfg.get('designs', []),
        'pxPerCm': cfg.get('px_per_cm', 3),
    }
    return ('<script>(function(){var EP=' + json.dumps(endpoint) + ',CFG=' + json.dumps(data, ensure_ascii=False) + r''';
var $=function(id){return document.getElementById(id)};
function esc(s){return String(s==null?"":s).replace(/[&<>"]/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]})}
function yen(n){return Number(n).toLocaleString("ja-JP")+"円"}
var st={size:(CFG.sizes[0]||""),pick:{},busy:false,key:"",keySig:""};   // key: 同じ選び方で送り直したときは同じ合言葉（サーバーが同じ支払いリンクを返す＝二度押しで二重にならない）   // pick: {placeId: designId}／busy: 注文を送って返事を待っている間 true（柄・サイズを変えても注文ボタンを押せるようにしない）
CFG.places.forEach(function(p){st.pick[p.id]=""});
function placesChosen(){var n=0;CFG.places.forEach(function(p){if(st.pick[p.id])n++});return n}
/* 合計（税込）。サーバー（63c）と同じ式：(ボディ + 1柄 × 場所数) × (1+税)。場所0なら0 */
function totalTax(){var n=placesChosen();if(!n)return 0;var ex=CFG.bodyEx+CFG.placeEx*n;return Math.round(ex*(1+CFG.tax))}
function designById(id){return CFG.designs.filter(function(d){return d.id===id})[0]||null}

/* スウェットの線画（前/後ろ）。body=灰・線=濃いめ。place の中央に柄を重ねる */
function garmentSVG(side){var back=side==="back";
  /* スウェット（長そで・そで口と裾にリブ）。身幅150px≒Sサイズの身幅約50cm＝1cm 3px */
  var body="M92,34 L148,34 L196,48 L230,180 L212,188 L194,98 L194,214 L46,214 L46,98 L28,188 L10,180 L44,48 Z";
  var neck=back?"M92,34 Q120,46 148,34":"M92,34 Q120,58 148,34";
  return '<svg viewBox="0 0 240 222" role="img" aria-label="スウェットの見本">'
    +'<path d="'+body+'" fill="#c8c8c8" stroke="#7a7a7a" stroke-width="2" stroke-linejoin="round"/>'
    +'<path d="'+neck+'" fill="none" stroke="#7a7a7a" stroke-width="2"/>'
    +(back?'':'<path d="M98,36 Q120,52 142,36" fill="none" stroke="#9a9a9a" stroke-width="1.2"/>')   /* 前の首リブ */
    +'<line x1="46" y1="200" x2="194" y2="200" stroke="#7a7a7a" stroke-width="1.5"/>'   /* 裾リブ */
    +'<line x1="14" y1="168" x2="31" y2="174" stroke="#7a7a7a" stroke-width="1.5"/><line x1="226" y1="168" x2="209" y2="174" stroke="#7a7a7a" stroke-width="1.5"/>'   /* そで口リブ */
    +'<line x1="120" y1="'+(back?40:50)+'" x2="120" y2="200" stroke="#999" stroke-width="1" stroke-dasharray="3 3"/>'   /* 十字の目安（4つに分ける） */
    +'<line x1="46" y1="123" x2="194" y2="123" stroke="#999" stroke-width="1" stroke-dasharray="3 3"/>'
    +CFG.places.filter(function(p){return p.side===side}).map(function(p){return '<g id="cp-slot-'+p.id+'"></g>'}).join('')+'</svg>';
}

/* 柄を場所に重ねる（約12cm＝ボディ幅の約1/4で表示。白地の線画をそのまま patch 風に置く） */
function placeCenter(placeId){var p=CFG.places.filter(function(x){return x.id===placeId})[0]||{};return {x:Number(p.x)||100,y:Number(p.y)||110}}
function drawSlot(placeId){
  var g=$("cp-slot-"+placeId);if(!g)return;var id=st.pick[placeId],d=id&&designById(id);
  if(!d){g.innerHTML="";return}
  var k=CFG.pxPerCm||3,w=(Number(d.w_cm)||10)*k,h=(Number(d.h_cm)||10)*k,c=placeCenter(placeId);   // 見本の絵は1cm＝3px（Sサイズの身幅約50cm＝150px）。柄ごとの横×縦（data/custom.json）
  g.innerHTML='<image href="'+esc(d.file)+'" x="'+(c.x-w/2)+'" y="'+(c.y-h/2)+'" width="'+w+'" height="'+h+'" preserveAspectRatio="xMidYMid meet"/>';
}
function renderSum(){
  var n=placesChosen();
  if(!n){$("cp-total").textContent="場所を1つ以上えらんでください";$("cp-total").classList.remove("cp-total")}
  else{$("cp-total").textContent=yen(totalTax())+"（税込・送料込み）";$("cp-total").classList.add("cp-total")}
  var lines=[];CFG.places.forEach(function(p){var d=designById(st.pick[p.id]);lines.push(esc(p.label)+"："+(d?esc(d.name):"なし"))});
  $("cp-sumlines").innerHTML="サイズ "+esc(st.size)+"<br>"+lines.join("<br>");
  var ok=CFG.enabled&&!!EP&&n>0&&!st.busy;var btn=$("cp-order");if(btn){btn.disabled=!ok}
}
function renderDesigns(){
  CFG.places.forEach(function(p){
    var wrap=$("cp-designs-"+p.id);if(!wrap)return;wrap.innerHTML="";
    var none=document.createElement("button");none.type="button";none.setAttribute("aria-pressed",String(!st.pick[p.id]));
    none.innerHTML='<small>なし</small>';none.onclick=function(){if(st.busy)return;st.pick[p.id]="";refresh()};wrap.appendChild(none);
    CFG.designs.forEach(function(d){
      var b=document.createElement("button");b.type="button";b.setAttribute("aria-pressed",String(st.pick[p.id]===d.id));b.dataset.id=d.id;
      b.innerHTML='<img src="'+esc(d.file)+'" alt="'+esc(d.name)+'" loading="lazy"><small>'+esc(d.name)+(d.w_cm?'<br>'+esc(d.w_cm)+'×'+esc(d.h_cm)+'cm':'')+'</small>';
      b.onclick=function(){if(st.busy)return;st.pick[p.id]=d.id;refresh()};wrap.appendChild(b);
    });
  });
}
function renderChosen(){
  var box=$("cp-chosen");if(!box)return;var html="";
  CFG.places.forEach(function(p){var d=designById(st.pick[p.id]);if(!d)return;
    html+='<figure><img src="'+esc(d.file)+'" alt="'+esc(d.name)+'"><figcaption>'+esc(p.label)+'<br>'+esc(d.name)+(d.w_cm?'（'+esc(d.w_cm)+'×'+esc(d.h_cm)+'cm）':'')+'</figcaption></figure>'});
  box.innerHTML=html;$("cp-chosen-h").hidden=!html;
}
function refresh(){
  renderDesigns();CFG.places.forEach(function(p){drawSlot(p.id)});renderChosen();renderSum();
}
function msg(t,bad){var m=$("cp-msg");if(!m)return;m.textContent=t||"";m.hidden=!t;m.className="cp-msg"+(bad?" bad":"")}
/* 送信中は、注文ボタンだけでなくサイズ・柄・刷る位置の操作もすべて止める（送った内容と画面がずれないように・Codex #192 P1） */
function cpLockControls(on){
  Array.prototype.forEach.call(document.querySelectorAll('#cp-sizes button, [id^="cp-designs-"] button'),function(b){b.disabled=on});
}
function order(){
  if(st.busy)return;   /* 送信中は2回目を受け付けない（返事を待つ間に柄を変えても、ボタンは再び押せない） */
  if(!CFG.enabled||!EP){msg("ただいま受付の準備中です。",true);return}
  if(!placesChosen()){msg("プリントする場所を1つ以上えらんでください。",true);return}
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
  /* 場所ごとの見本＋柄えらび */
  var pv=$("cp-preview"),pl=$("cp-places");
  [["front","前（正面から見た向き）"],["back","後ろ（背中側から見た向き）"]].forEach(function(sd){
    var fig=document.createElement("figure");fig.className="cp-garment";fig.innerHTML=garmentSVG(sd[0])+'<figcaption>'+esc(sd[1])+'</figcaption>';pv.appendChild(fig);
  });
  CFG.places.forEach(function(p){
    var box=document.createElement("div");box.className="cp-place";box.innerHTML='<b>'+esc(p.label)+'</b><div class="cp-designs" id="cp-designs-'+p.id+'"></div>';pl.appendChild(box);
  });
  refresh();
  var btn=$("cp-order");if(btn)btn.onclick=order;
});
})();</script>''')


def build(write, head, foot, endpoint, shop_name, cfg):
    """カスタムプリント注文ページ /custom/ を書き出す。enabled のとき True を返す（サイトマップに入れる）。"""
    path = '/custom/'
    designs = cfg.get('designs', [])
    notices = cfg.get('notices', [])
    enabled = bool(cfg.get('enabled'))
    body_ex = cfg.get('body_price_ex', 3000)
    place_ex = cfg.get('place_price_ex', 2000)
    tax = cfg.get('tax_rate', 0.1)
    one = round((body_ex + place_ex) * (1 + tax))
    two = round((body_ex + place_ex * 2) * (1 + tax))
    nmax = len(cfg.get('places', []))
    allp = round((body_ex + place_ex * nmax) * (1 + tax))

    order_block = (
        '<button type="button" class="btn kin cp-order" id="cp-order" disabled>お支払いへ進む</button>'
        '<p class="cp-msg" id="cp-msg" hidden></p>'
        '<p class="cp-note-ink">お支払いは Square の画面で行います。カードの番号は当店には届きません。</p>'
    ) if enabled else (
        '<p class="cp-prep">カスタムプリントの受付は、ただいま準備中です。はじまりましたら、このページと Instagram でお知らせします。</p>'
    )

    notices_html = ''.join('<li>' + _esc(n) + '</li>' for n in notices)

    main = _css() + f'''
<main class="wrap page cp">
  <h1>カスタムプリント 古着スウェット</h1>
  <p class="cp-lead">古着のスウェット1枚に、小判鮫オリジナルのタトゥー柄を刷ってお届けします（オンライン限定・受注生産）。</p>
  <ol class="cp-steps">
    <li><b>サイズ</b>をえらぶ（S・M・L・XL）</li>
    <li><b>刷る場所</b>をえらぶ：前と後ろを、それぞれ十字で4つ（左上・右上・左下・右下）に分けた全部で{nmax}か所。いくつでもOK</li>
    <li>場所ごとに<b>柄</b>をえらぶ：大きさは柄ごとに決まっています（どれも10cm前後）</li>
    <li><b>見本と合計</b>を確かめて、お支払いへ</li>
  </ol>
  <p class="cp-note-ink">スウェットの色はランダム、インクは油性の黒か白の1色を小判鮫がえらびます。</p>

  <h2>仕上がりの見本</h2>
  <div class="cp-preview" id="cp-preview"></div>
  <p class="cp-note-ink" id="cp-chosen-h" hidden>えらんだ柄を大きく表示しています（実際の大きさは上の見本のとおり）。</p>
  <div class="cp-chosen" id="cp-chosen"></div>
  <p class="cp-note-ink">※ 見本はイメージです（ボディは灰色・インクは黒で表示）。実際のボディの色はランダム、インクは黒か白を小判鮫がえらびます。</p>

  <h2>1. サイズ</h2>
  <div class="cp-sizes" id="cp-sizes" role="group" aria-label="サイズ"></div>

  <h2>2. プリントする場所と柄</h2>
  <div id="cp-places"></div>

  <h2>3. 合計とお支払い</h2>
  <div class="cp-sum">
    <div id="cp-sumlines"></div>
    <div id="cp-total">場所を1つ以上えらんでください</div>
    <p class="cp-note-ink">1か所 {yen(one)}／2か所 {yen(two)}／全部の{nmax}か所 {yen(allp)}（いずれも税込・送料込み。1か所ふえるごとに {yen(round(place_ex * (1 + tax)))}）。金額はご注文時にサーバーで計算し直します。</p>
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
            tmain = tmain.replace(order_block, '<button type="button" class="btn kin cp-order" id="cp-order" disabled>お支払いへ進む</button><p class="cp-msg" id="cp-msg" hidden></p>', 1).replace(_js(endpoint, cfg), _js(endpoint, tcfg), 1)
        write('/custom/test/index.html', head('ja', 'カスタムプリント（テスト）｜' + shop_name, 'テスト用', '/custom/test/', noindex=True) + tmain + foot('ja'))

    desc = 'あなたの好きな柄をえらぶ、小判鮫のカスタムプリント古着スウェット。オンライン限定・受注生産。サイズと場所ごとの柄をえらぶと、仕上がりの見本がその場で見られます。'
    write(path + 'index.html', head('ja', 'カスタムプリント古着スウェット｜' + shop_name, desc, path, noindex=(not enabled)) + main + foot('ja'))
    return enabled


def _esc(s):
    return str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')


def yen(n):
    return '{:,}'.format(int(n)) + '円'
