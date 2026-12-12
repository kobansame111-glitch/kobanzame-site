# -*- coding: utf-8 -*-
"""小判鮫 予約ページ v1.0（2026-11-13 新規）
※ 外枠のクラスは rsv（サイト共通の .rv は「ふわっと出る」動きで、最初は見えないため使わない）
/reserve/（予約画面）と /reserve/thanks/（支払いのあとに戻ってくる画面）を作る。

中身（コース・料金・日時・残り人数・営業時間・キャンセルの決まり）は、ページを開いたときに
サイト自動化GASのウェブアプリ（CART_ENDPOINT・65番）から読む＝店がシートを直せば、サイトを作り直さなくてもすぐ変わる。
旧予約サイト（concentsocket）の反省：休業日はそもそも選べない／営業時間は文章で出す／枠はコースの開始時刻から／
支払いは小判鮫の Square／店が自分で直せる。
予約の受付が止まっている（RV_ENABLE が true ではない）ときは「準備中」を出す。
お客さまの名前・電話・メールはこのページから GAS へ送るだけ（サイトには残さない）。
"""
import json


def _css():
    return """<style>
.rsv{max-width:720px;margin:0 auto}
.rsv h2{font-size:17px;margin:28px 0 10px;letter-spacing:.06em}
.rsv .rv-note{color:var(--usu);font-size:13px;line-height:1.7}
.rv-courses{display:grid;gap:10px}
.rv-course{display:block;border:1px solid var(--line,#ddd);padding:14px 16px;cursor:pointer;text-align:left;background:var(--sumi);color:var(--kinari);font:inherit}
.rv-course[aria-pressed="true"]{border:2px solid var(--kin);padding:13px 15px}
.rv-course b{display:block;font-size:15px}
.rv-course span{display:block;font-size:13px;color:var(--usu);margin-top:4px;line-height:1.6}
.rv-cal{border:1px solid var(--line,#ddd)}
.rv-cal-head{display:flex;justify-content:space-between;align-items:center;padding:8px 10px;border-bottom:1px solid var(--line,#ddd)}
.rv-cal-head button{min-width:44px;min-height:40px;background:none;border:1px solid var(--line,#ddd);color:var(--kinari);font:inherit;cursor:pointer}
.rv-cal-head button:disabled{opacity:.3;cursor:default}
.rv-grid{display:grid;grid-template-columns:repeat(7,1fr)}
.rv-grid div,.rv-grid button{aspect-ratio:1/1;display:flex;align-items:center;justify-content:center;font-size:14px;border:0;background:none;color:var(--usu);font-family:inherit}
.rv-grid .wd{aspect-ratio:auto;padding:6px 0;font-size:12px}
.rv-grid button{color:var(--kinari);font-weight:700;cursor:pointer;position:relative}
.rv-grid button::after{content:"";position:absolute;bottom:18%;width:5px;height:5px;border-radius:50%;background:var(--kin)}
.rv-grid button[aria-pressed="true"]{background:var(--kin);color:var(--sumi)}
.rv-grid button[aria-pressed="true"]::after{background:var(--sumi)}
.rv-grid .off{text-decoration:line-through;opacity:.45}
.rv-times{display:flex;flex-wrap:wrap;gap:8px}
.rv-times button{min-height:44px;padding:0 16px;border:1px solid var(--line,#ddd);background:var(--sumi);color:var(--kinari);font:inherit;cursor:pointer}
.rv-times button small{display:block;font-size:11px;color:var(--usu)}
.rv-times button[aria-pressed="true"]{border:2px solid var(--kin)}
.rv-form label{display:block;margin:12px 0 4px;font-size:14px}
.rv-form input,.rv-form select{width:100%;min-height:44px;padding:8px 10px;border:1px solid var(--line,#ccc);font:inherit;background:var(--sumi);color:var(--kinari);box-sizing:border-box}
.rv-form .chk{display:flex;gap:8px;align-items:flex-start;font-size:14px;margin:16px 0}
.rv-form .chk input{width:auto;min-height:0;margin-top:4px}
.rv-sum{border-top:1px solid var(--line,#ddd);border-bottom:1px solid var(--line,#ddd);padding:12px 0;margin:18px 0;font-size:15px;line-height:1.8}
.rv-msg{padding:12px 14px;border:1px solid var(--kin);margin:14px 0;font-size:14px;line-height:1.7}
.rv-empty{color:var(--usu);font-size:14px;padding:10px 0}
/* 2026-11-13 龍さん「なぜ進めないのか分からない」：入っていない欄をその場で赤く・すぐ下に理由 */
.rv-form input[aria-invalid=true],.rv-form .chk.bad{outline:2px solid #d9534f;outline-offset:1px}
.rv-err{color:#e8786f;font-size:13px;margin:6px 0 0;line-height:1.6}
.rv-msg.bad{border-color:#d9534f;color:#e8786f}
.rv-early{color:var(--kin);font-size:13px;margin-top:4px}
.rv-course[disabled]{opacity:.55;cursor:default}
.rv-btns{display:flex;flex-wrap:wrap;gap:10px;margin-top:14px}
.rv-conf dt{font-size:12px;color:var(--usu);margin-top:10px}.rv-conf dd{margin:2px 0 0;font-size:15px;line-height:1.7;white-space:pre-wrap}
/* 2026-11-13 龍さん「読み込み中はくるくる回るのにしよう（待っている感じが少ない）」 */
.rv-spin{display:flex;flex-direction:column;align-items:center;gap:12px;padding:48px 0;color:var(--usu);font-size:13px}
.rv-spin::before{content:'';width:34px;height:34px;border:3px solid currentColor;border-right-color:transparent;border-radius:50%;opacity:.7;animation:rvspin .8s linear infinite}
#rv-submit:disabled::before{content:'';display:inline-block;width:12px;height:12px;margin-right:8px;vertical-align:-1px;border:2px solid currentColor;border-right-color:transparent;border-radius:50%;animation:rvspin .8s linear infinite}
@keyframes rvspin{to{transform:rotate(360deg)}}
@media (prefers-reduced-motion:reduce){.rv-spin::before,#rv-submit:disabled::before{animation-duration:2.4s}}
</style>"""


def _js(endpoint):
    return '<script>(function(){var EP=' + json.dumps(endpoint) + r''';
var $=function(id){return document.getElementById(id)};
function stopSpin(){var l=$('rv-loading');if(l)l.className='rv-empty'}
var st={cfg:null,course:null,date:null,time:null,month:null,expect:0,flash:''};
function esc(s){return String(s==null?'':s).replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
function yen(n){return Number(n).toLocaleString('ja-JP')+'円'}
var WD=['日','月','火','水','木','金','土'];
function dJa(d){var p=d.split('-');var w=new Date(Date.UTC(+p[0],+p[1]-1,+p[2])).getUTCDay();return (+p[1])+'月'+(+p[2])+'日（'+WD[w]+'）'}
function show(id,on){$(id).hidden=!on}
function msg(t,bad){var m=$('rv-msg');m.textContent=t;m.hidden=!t;m.className='rv-msg'+(bad?' bad':'')}
/* 欄ごとのエラー：欄を赤くして、すぐ下に理由を出す */
var FIELDS=['rv-name','rv-tel','rv-email','rv-agree'];
function ferr(id,t){var el=$(id),box=id==='rv-agree'?el.parentNode:el,e=$(id+'-err');
  if(!e){e=document.createElement('p');e.className='rv-err';e.id=id+'-err';box.parentNode.insertBefore(e,box.nextSibling)}
  e.textContent=t||'';e.hidden=!t;
  if(id==='rv-agree'){box.classList.toggle('bad',!!t)}else{if(t){el.setAttribute('aria-invalid','true');el.setAttribute('aria-describedby',e.id)}else el.removeAttribute('aria-invalid')}}
function clearErr(){FIELDS.forEach(function(id){ferr(id,'')})}
function digits(v){return String(v||'').replace(/[０-９]/g,function(c){return String.fromCharCode(c.charCodeAt(0)-65248)}).replace(/[^0-9]/g,'')}
function check(){var bad=[],first=null;function add(id,t,label){ferr(id,t);bad.push(label);if(!first)first=id}
  var nm=$('rv-name').value.trim(),tl=digits($('rv-tel').value),em=$('rv-email').value.trim();
  if(!nm)add('rv-name','お名前が入っていません。','お名前');
  if(!tl)add('rv-tel','電話番号が入っていません。','電話番号');else if(tl.length<10||tl.length>11)add('rv-tel','電話番号は数字10〜11けたで入れてください（ハイフンはあってもなくても大丈夫です）。','電話番号');
  if(!em)add('rv-email','メールアドレスが入っていません。','メールアドレス');else if(!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(em))add('rv-email','メールアドレスの形をご確認ください（例：name@example.com）。','メールアドレス');
  if(!$('rv-agree').checked)add('rv-agree','キャンセルの決まりと、ご連絡先の使い方をご確認のうえ、チェックを入れてください。','確認のチェック');
  if(first){msg('まだ進めません。'+bad.join('・')+' をご確認ください（赤い所）。',true);var el=$(first);el.scrollIntoView({behavior:'smooth',block:'center'});try{el.focus({preventScroll:true})}catch(x){}}
  return !first}
function load(){
  if(!EP){stopSpin();$('rv-loading').textContent='予約の受付は準備中です。';return}
  fetch(EP+'?r=reserve',{cache:'no-store'}).then(function(r){return r.json()}).then(function(c){
    if(!c||!c.ok){stopSpin();$('rv-loading').textContent='予約の受付は準備中です。始めたら、このページと Instagram でお知らせします。';return}
    st.cfg=c;show('rv-loading',false);show('rv-app',true);
    $('rv-hours').textContent='営業時間：'+c.hours;
    if(c.note){$('rv-top').textContent=c.note;show('rv-top',true)}
    $('rv-cancel').textContent=c.cancelPolicy||'';
    var box=$('rv-courses');box.innerHTML='';
    if(!c.courses.length){box.innerHTML='<p class="rv-empty">いま予約できるコースはありません。</p>';return}
    c.courses.forEach(function(co){
      var b=document.createElement('button');b.type='button';b.className='rv-course';b.setAttribute('aria-pressed','false');b.dataset.id=co.id;
      var ex=co.early&&co.early.left>0?'<span class="rv-early">最初の50名さまに限り、'+yen(co.early.price)+'でお受けします（先着の残り '+co.early.left+'名）</span>':'';
      var yet=co.notYet?'<span class="rv-early">'+dJa(co.notYet)+'から受付します</span>':'';
      b.innerHTML='<b>'+esc(co.name)+'　'+yen(co.price)+'<small>（1人・税込）</small></b><span>'+esc(co.desc)+(co.minutes?'<br>所要 約'+co.minutes+'分・1回 最大'+co.maxPeople+'名':'')+'</span>'+ex+yet+(co.pay==='店頭'?'<span>お支払いは当日、店頭で</span>':'');
      if(co.notYet)b.setAttribute('aria-disabled','true');
      b.onclick=function(){pickCourse(co.id)};box.appendChild(b);
    });
    var q=new URLSearchParams(location.search).get('c');
    if(q&&c.courses.some(function(x){return x.id===q}))pickCourse(q);else if(c.courses.length===1)pickCourse(c.courses[0].id);
    if(st.flash){var t=$('rv-top');t.textContent=st.flash;t.className='rv-msg bad';t.hidden=false;st.flash='';t.scrollIntoView({behavior:'smooth',block:'start'})}   /* 読み直しのあとも残す知らせ（金額が変わった・満席） */
  }).catch(function(){stopSpin();$('rv-loading').textContent='読み込めませんでした。少し時間をおいて、もう一度開いてください。'});
}
function course(){return st.cfg.courses.filter(function(x){return x.id===st.course})[0]}
function pickCourse(id){
  st.course=id;st.date=null;st.time=null;msg('');
  Array.prototype.forEach.call(document.querySelectorAll('.rv-course'),function(b){b.setAttribute('aria-pressed',String(b.dataset.id===id))});
  var co=course();show('rv-step2',true);show('rv-step3',false);show('rv-step4',false);show('rv-step5',false);
  $('rv-cancel').textContent=co.cancelPolicy||st.cfg.cancelPolicy||'';
  if(co.notYet){$('rv-cal').innerHTML='<p class="rv-empty">'+dJa(co.notYet)+'から受付します。受付を始めたら、ここから日時を選べます。</p>';return}
  if(!co.slots.length){$('rv-cal').innerHTML='<p class="rv-empty">いま選べる日時がありません（満席か、受付前です）。</p>';return}
  var f=co.slots[0].date.split('-');st.month=[+f[0],+f[1]];cal();
}
function cal(){
  var co=course(),y=st.month[0],m=st.month[1];
  var days={};co.slots.forEach(function(s){days[s.date]=1});
  var first=co.slots[0].date.slice(0,7),last=co.slots[co.slots.length-1].date.slice(0,7);
  var key=y+'-'+('0'+m).slice(-2);
  var h='<div class="rv-cal-head"><button type="button" id="rv-prev" aria-label="前の月"'+(key<=first?' disabled':'')+'>‹</button><b>'+y+'年'+m+'月</b><button type="button" id="rv-next" aria-label="次の月"'+(key>=last?' disabled':'')+'>›</button></div><div class="rv-grid">';
  WD.forEach(function(w){h+='<div class="wd">'+w+'</div>'});
  var start=new Date(Date.UTC(y,m-1,1)).getUTCDay(),n=new Date(Date.UTC(y,m,0)).getUTCDate();
  for(var i=0;i<start;i++)h+='<div></div>';
  for(var d=1;d<=n;d++){var ds=key+'-'+('0'+d).slice(-2);
    h+=days[ds]?'<button type="button" data-d="'+ds+'" aria-pressed="'+(ds===st.date)+'" aria-label="'+dJa(ds)+' 予約できます">'+d+'</button>':'<div class="off" aria-hidden="true">'+d+'</div>'}
  h+='</div>';$('rv-cal').innerHTML=h;
  $('rv-prev').onclick=function(){st.month=m===1?[y-1,12]:[y,m-1];cal()};
  $('rv-next').onclick=function(){st.month=m===12?[y+1,1]:[y,m+1];cal()};
  Array.prototype.forEach.call(document.querySelectorAll('.rv-grid button'),function(b){b.onclick=function(){pickDate(b.dataset.d)}});
}
function pickDate(d){
  st.date=d;st.time=null;cal();msg('');
  var t=$('rv-times');t.innerHTML='';
  course().slots.filter(function(s){return s.date===d}).forEach(function(s){
    var b=document.createElement('button');b.type='button';b.setAttribute('aria-pressed','false');
    b.innerHTML=s.time+'<small>残り'+s.left+'名</small>';b.onclick=function(){pickTime(s,b)};t.appendChild(b)});
  $('rv-date-label').textContent=dJa(d);show('rv-step3',true);show('rv-step4',false);show('rv-step5',false);
}
function pickTime(s,b){
  st.time=s.time;Array.prototype.forEach.call(document.querySelectorAll('.rv-times button'),function(x){x.setAttribute('aria-pressed',String(x===b))});
  var sel=$('rv-people');sel.innerHTML='';for(var i=1;i<=s.left;i++){var o=document.createElement('option');o.value=i;o.textContent=i+'名';sel.appendChild(o)}
  show('rv-step4',true);sum();$('rv-step4').scrollIntoView({behavior:'smooth',block:'start'});
}
/* 先着の料金の割り振り（表示用）。確定の金額はサーバーが決め直し、ここで見せた合計と違えば確定しない（expect） */
function split(co,p){var e=co.early,l=e?Math.max(0,e.left):0,n1=Math.min(p,l),n2=p-n1;return{n1:n1,n2:n2,total:(e?n1*e.price:0)+n2*co.price}}
function detail(co,s){var a=[];if(s.n1>0)a.push(yen(co.early.price)+'×'+s.n1+'名');if(s.n2>0)a.push(yen(co.price)+'×'+s.n2+'名');return a.join('＋')}
function sum(){var co=course(),p=Number($('rv-people').value||1),s=split(co,p);st.expect=s.total;
  $('rv-sum').innerHTML=esc(co.name)+'<br>'+dJa(st.date)+' '+st.time+'・'+p+'名'+(co.early?'<br>'+esc(detail(co,s)):'')+'<br><b>'+(co.pay==='店頭'?'料金 合計 '+yen(s.total)+'（税込・お支払いは当日、店頭で）':'お支払い '+yen(s.total)+'（税込）')+'</b>'}
/* 2026-12-12 特定商取引法の「申込みの最終確認」：入力のあと、日時・人数・合計・支払い・キャンセルを見せて、「確定する」を押して初めて申し込みになる */
function submit(e){
  e.preventDefault();msg('');clearErr();
  if(!check())return;
  var co=course(),p=Number($('rv-people').value),s=split(co,p);st.expect=s.total;
  var pay=co.pay==='店頭'?'当日、店頭でお支払いください（今は払いません）':'このあと Square の画面でお支払い（30分以内）';
  var c=st.cfg;
  $('rv-confirm-body').innerHTML='<dl class="rv-conf"><dt>ご予約の内容</dt><dd>'+esc(co.name)+'\n'+st.date.slice(0,4)+'年'+dJa(st.date)+' '+st.time+'・'+p+'名'+'</dd>'
    +'<dt>料金（税込）</dt><dd>'+(co.early?esc(detail(co,s))+'\n':'')+'合計 '+yen(s.total)+'</dd>'
    +'<dt>お支払いの時期と方法</dt><dd>'+esc(pay)+'</dd>'
    +'<dt>キャンセルについて</dt><dd>'+esc(co.cancelPolicy||c.cancelPolicy||'')+'</dd>'
    +'<dt>お名前・ご連絡先</dt><dd>'+esc($('rv-name').value)+'\n'+esc($('rv-tel').value)+'\n'+esc($('rv-email').value)+'</dd>'
    +'<dt>事業者</dt><dd>'+esc(c.shop||'')+'（株式会社プラグ）\n'+esc(c.address||'')+(c.contact?'\nお問い合わせ：'+esc(c.contact):'')+'</dd></dl>';
  $('rv-final').textContent=co.pay==='店頭'?'この内容で予約を確定する':'この内容で予約して、お支払いへ進む';
  show('rv-step4',false);show('rv-step5',true);msg2('');$('rv-step5').scrollIntoView({behavior:'smooth',block:'start'});
}
function msg2(t,bad){var m=$('rv-msg2');m.textContent=t;m.hidden=!t;m.className='rv-msg'+(bad?' bad':'')}
function back(){show('rv-step5',false);show('rv-step4',true);msg2('');$('rv-step4').scrollIntoView({behavior:'smooth',block:'start'})}
function send(){
  var co=course();
  var body={action:'reserve',course:st.course,date:st.date,time:st.time,people:Number($('rv-people').value),
    name:$('rv-name').value,tel:$('rv-tel').value,email:$('rv-email').value,agree:true,expect:st.expect};
  var btn=$('rv-final'),label=btn.textContent;btn.disabled=true;$('rv-back').disabled=true;btn.textContent='受付中…';
  function reopen(){btn.disabled=false;$('rv-back').disabled=false;btn.textContent=label}
  fetch(EP,{method:'POST',headers:{'Content-Type':'text/plain;charset=utf-8'},body:JSON.stringify(body)}).then(function(r){return r.json()}).then(function(r){
    if(r&&r.ok&&r.url){btn.textContent='お支払いの画面へ移ります…';location.href=r.url;return}
    if(r&&r.ok&&r.done){$('rv-app').innerHTML='<div class="rv-msg">ご予約を承りました。確認のメールをお送りしました。<br>'+esc(co.name)+'<br>'+st.date.slice(0,4)+'年'+dJa(st.date)+' '+st.time+'・'+body.people+'名'+(r.detail?'<br>'+esc(r.detail):'')+'<br>合計 '+yen(r.total)+'（税込）'+(r.pay==='店頭'?'・お支払いは当日、店頭で':'')+(r.id?'<br>予約番号 '+esc(r.id):'')+'</div>';window.scrollTo(0,0);return}
    reopen();
    if(r&&r.code==='changed'){st.flash='料金が変わりました（先着の人数が埋まったなどのため）。今の料金は 合計 '+yen(r.total)+' です。日時をもう一度お選びのうえ、内容をご確認ください。';back();load();return}
    var c=r&&r.code,f=r&&r.field;
    var FMAP={name:['rv-name','お名前をご確認ください。'],tel:['rv-tel','電話番号は数字10〜11けたで入れてください。'],email:['rv-email','メールアドレスをご確認ください。'],agree:['rv-agree','確認のチェックを入れてください。']};
    if(c==='full'||c==='unavailable'){st.flash='ごめんなさい。この日時はちょうど埋まってしまいました。別の日時をお選びください。';back();load()}
    else if(c==='bad'&&FMAP[f]){back();ferr(FMAP[f][0],FMAP[f][1]);msg('まだ進めません。赤い所をご確認ください。',true);$(FMAP[f][0]).scrollIntoView({behavior:'smooth',block:'center'})}
    else if(c==='bad'){back();msg('日時か人数の選び方がうまく受け付けられませんでした。日にちと時間を選び直してください。',true)}
    else if(c==='busy')msg2('いま混み合っています。少し時間をおいて、もう一度ボタンを押してください。',true);
    else if(c==='closed')msg2('いま予約の受付を止めています。少し時間をおいてお試しください。',true);
    else msg2('うまく受け付けられませんでした。少し時間をおいて、もう一度お試しください。',true);
  }).catch(function(){reopen();msg2('通信がうまくいきませんでした。電波の良い所で、もう一度お試しください。',true)});
}
document.addEventListener('DOMContentLoaded',function(){$('rv-people').onchange=sum;$('rv-form').onsubmit=submit;$('rv-final').onclick=send;$('rv-back').onclick=back;
  FIELDS.forEach(function(id){$(id).addEventListener(id==='rv-agree'?'change':'input',function(){ferr(id,'');if(!document.querySelector('.rv-err:not([hidden])'))msg('')})});load()});
})();</script>'''


def build(write, head, foot, endpoint, shop_name):
    """予約画面とお礼の画面を書き出す。返すのは作ったパスの一覧（サイトマップには入れない）"""
    path = '/reserve/'
    main = _css() + '''
<main class="wrap page rsv">
  <h1>ご予約</h1>
  <p class="rv-note" id="rv-hours"></p>
  <p class="rv-msg" id="rv-top" hidden></p>
  <p class="rv-spin" id="rv-loading" role="status" aria-live="polite">読み込んでいます</p>
  <div id="rv-app" hidden>
    <h2>1. コースを選ぶ</h2>
    <div class="rv-courses" id="rv-courses"></div>
    <section id="rv-step2" hidden>
      <h2>2. 日にちを選ぶ</h2>
      <p class="rv-note">● のついた日が予約できます。定休日・休業日・満席の日は選べません。</p>
      <div class="rv-cal" id="rv-cal"></div>
    </section>
    <section id="rv-step3" hidden>
      <h2>3. 時間を選ぶ（<span id="rv-date-label"></span>）</h2>
      <div class="rv-times" id="rv-times"></div>
    </section>
    <section id="rv-step4" hidden>
      <h2>4. 人数とご連絡先</h2>
      <form class="rv-form" id="rv-form" novalidate>
        <label for="rv-people">人数</label>
        <select id="rv-people"></select>
        <label for="rv-name">お名前</label>
        <input id="rv-name" autocomplete="name" maxlength="40" required>
        <label for="rv-tel">電話番号</label>
        <input id="rv-tel" type="tel" autocomplete="tel" inputmode="tel" maxlength="16" required>
        <label for="rv-email">メールアドレス（予約の確認と前日のお知らせを送ります）</label>
        <input id="rv-email" type="email" autocomplete="email" maxlength="120" required>
        <div class="rv-sum" id="rv-sum"></div>
        <p class="rv-note"><b>キャンセルについて</b><br><span id="rv-cancel"></span></p>
        <p class="rv-note"><b>ご連絡先の使い方</b><br>お名前・電話番号・メールアドレスは、このご予約の確認とご連絡だけに使います。お支払いは Square の画面で行い、カードの番号は当店には届きません。</p>
        <label class="chk"><input type="checkbox" id="rv-agree"> キャンセルの決まりと、ご連絡先の使い方を確認しました</label>
        <p class="rv-msg" id="rv-msg" hidden></p>
        <button class="btn kin" type="submit" id="rv-submit">ご予約の内容を確認する</button>
        <p class="rv-note">この次の画面で、日時・人数・料金・お支払い・キャンセルの決まりを確認してから、予約を確定します（ここではまだ確定しません）。</p>
      </form>
    </section>
    <section id="rv-step5" hidden>
      <h2>5. 内容のご確認</h2>
      <div class="rv-sum" id="rv-confirm-body"></div>
      <p class="rv-msg" id="rv-msg2" hidden></p>
      <div class="rv-btns">
        <button class="btn kin" type="button" id="rv-final">この内容で予約を確定する</button>
        <button class="btn" type="button" id="rv-back">内容を直す</button>
      </div>
      <p class="rv-note">料金は、確定のときにもう一度計算します。ここで見せた合計と違うときは、確定せずにお知らせします。お支払いを前にするコースでは、30分以内にお支払いがない場合、ご予約は取り消しになります。</p>
    </section>
  </div>
</main>
''' + _js(endpoint)
    write(path + 'index.html', head('ja', 'ご予約｜' + shop_name, 'ワークショップのご予約。空いている日時を選んで、そのままお支払いまでできます。', path, noindex=True) + main + foot('ja'))

    tpath = '/reserve/thanks/'
    tmain = '''
<main class="wrap page rsv">
  <h1>お支払いありがとうございます</h1>
  <p>ご予約の確定まで、15分ほどかかることがあります。確定すると、ご入力のメールアドレスに確認のメールが届きます。</p>
  <p class="rv-note">30分たってもメールが届かないときは、迷惑メールのフォルダもご確認のうえ、Instagram の DM でお知らせください。</p>
  <p><a class="btn" href="/">トップへ戻る</a></p>
</main>
'''
    write(tpath + 'index.html', head('ja', 'お支払いありがとうございます｜' + shop_name, 'ご予約のお支払いが済みました。', tpath, noindex=True) + tmain + foot('ja'))
    return [path, tpath]
