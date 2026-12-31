// Offline runtime regression against pages generated with SITE_TODAY=2026-12-31.
// node tools/test_newyear_banner.js (run build_site.py first)
const fs=require('fs'),vm=require('vm'),assert=require('assert'),path=require('path');
const root=path.join(__dirname,'..');
const times=[
 ['2026-12-31T23:59:59+09:00','YEAR END SALE',true,false],
 ['2027-01-01T00:00:00+09:00','HAPPY NEW YEAR',true,false],
 ['2027-01-01T23:59:59+09:00','HAPPY NEW YEAR',true,false],
 ['2027-01-02T00:00:00+09:00','NEW YEAR SALE',true,false],
 ['2027-01-02T09:59:59+09:00','NEW YEAR SALE',true,false],
 ['2027-01-02T10:00:00+09:00','NEW YEAR SALE',true,true],
 ['2027-01-03T23:59:59+09:00','NEW YEAR SALE',true,true],
 ['2027-01-04T00:00:00+09:00','NEW YEAR SALE',false,true],
 ['2027-01-11T23:59:59+09:00','NEW YEAR SALE',false,true],
 ['2027-01-12T00:00:00+09:00','',false,true],
];
let count=0;
for(const page of ['index.html','en/index.html','th/index.html','zh-tw/index.html','news/index.html','en/news/index.html','guide/index.html','en/guide/index.html']){
 const html=fs.readFileSync(path.join(root,page),'utf8');
 const scripts=[...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m=>m[1]);
 const sale=scripts.find(s=>s.includes('function syncBand()'));
 const notice=scripts.find(s=>s.includes('getElementById("new-year-notice")'));
 assert(sale&&notice,page+' generated scripts');
 assert(html.includes('white-space:pre-line}'),page+' greeting line break CSS');
 assert(!html.includes('現物の確認と公開条件'),page+' internal customer-facing text');
 const ja=!/^(en|th|zh-tw)\//.test(page);
 if(ja)assert(/<a class="bfband"[^>]*href="\/sale\/"[^>]*>/.test(html),page+' sale link');
 for(const replay of [false,true]){
  let now=Date.parse(times[0][0]),callbacks=[],events=[],timerId=0;
  let online={textContent:''}, band={textContent:'',hidden:true}, info={hidden:false,querySelector:()=>online};
  let ctx={Date:{now:()=>now},document:{readyState:'complete',getElementById:(id)=>id==='bfband'?band:id==='new-year-notice'?info:null,querySelectorAll:()=>[],addEventListener:(n,f)=>events.push(f)},setInterval:()=>{throw Error('unexpected interval')},clearInterval:()=>{},setTimeout:(f,d)=>{assert(d>0&&d<=2147483647);const id=++timerId;callbacks.push({f,at:now+d,id});return id;},clearTimeout:(id)=>{callbacks=callbacks.filter(x=>x.id!==id)},matchMedia:()=>({matches:true})};
  const reload=(t)=>{now=t;callbacks=[];events=[];band.hidden=true;band.textContent='';vm.runInNewContext(sale,ctx);vm.runInNewContext(notice,ctx);};
  if(replay)reload(now);
  let priorOnline='';
  for(const [stamp,label,visible,after] of times){
   now=Date.parse(stamp);
   if(replay){const due=callbacks.filter(x=>x.at<=now);callbacks=callbacks.filter(x=>x.at>now);due.forEach(x=>x.f());assert(callbacks.length<=2,page+' bounded single timers');} else reload(now);
   assert.strictEqual(band.hidden,!label,page+stamp+' band hidden');
   assert.strictEqual(band.textContent.startsWith(label),true,page+stamp+' band text');
   if(label)assert(ja?band.textContent.includes('30%OFF'):band.textContent.includes('30% off'),page+stamp+' sale amount');
   if(label==='HAPPY NEW YEAR')assert(band.textContent.startsWith('HAPPY NEW YEAR\n'),page+' greeting first line');
   assert.strictEqual(info.hidden,!visible,page+stamp+' notice visibility');
   if(!after)priorOnline=online.textContent;
   if(after&&visible)assert.notStrictEqual(online.textContent,priorOnline,page+' revised after planned time');
   if(stamp.endsWith('T00:00:00+09:00')&&replay)events.forEach(f=>f());
   count++;
  }
 }
}
console.log(count+' boundary checks OK (fresh load and open-tab transition, 8 pages)');
