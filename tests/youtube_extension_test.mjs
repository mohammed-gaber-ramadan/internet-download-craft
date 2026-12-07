// Real shipped background/content scripts, browser doubles; no live YouTube traffic.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import path from 'node:path';
const read=p=>readFileSync(process.env.YOUTUBE_TEST_EXTENSION ? path.join(process.env.YOUTUBE_TEST_EXTENSION,p) : new URL('../extension/'+p,import.meta.url),'utf8');
const mix='https://www.youtube.com/watch?v=tj0oa1_WvNM&list=RDtj0oa1_WvNM&start_radio=1';
const clean='https://www.youtube.com/watch?v=tj0oa1_WvNM';
const next='https://www.youtube.com/watch?v=BaW_jenozKc';
let tabUrl=mix, online=true, delay=null;
const events={}, posts=[];
const event=n=>({addListener:f=>events[n]=f});
const api={action:{setBadgeText(){},setBadgeBackgroundColor(){}},
  storage:{local:{get:async d=>d}}, downloads:{onDeterminingFilename:event('determine')},
  runtime:{onInstalled:event('installed'),onStartup:event('startup'),onMessage:event('message')},
  contextMenus:{onClicked:event('menu')}, tabs:{get:async()=>({id:7,url:tabUrl})},
  cookies:{getAll:async()=>[]}};
const realFetch=globalThis.fetch;
const bridge=process.env.YOUTUBE_TEST_BRIDGE;
vm.runInNewContext(read('src/background.js'),{chrome:api,URL,AbortSignal,navigator:{userAgent:'fixture'},setTimeout,clearTimeout,
  fetch:async(url,options)=>{
    if(!online)throw Error('offline');
    if(bridge)return realFetch(url.replace('http://127.0.0.1:47614',bridge),options);
    if(url.endsWith('/ping'))return {ok:true,json:async()=>({videoButton:true,youtubeFormats:true})};
    const body=JSON.parse(options.body);posts.push({endpoint:url,...body});
    if(delay)await delay;
    return {ok:true,json:async()=>url.endsWith('/formats')?{ok:true,url:body.url,token:'selected',items:[{id:0,label:'1080p video + audio (MKV)'},{id:1,label:'MP3 audio'}]}:{ok:true}};
  }});
const ask=msg=>new Promise(resolve=>events.message(msg,{tab:{id:7,url:mix},frameId:0},resolve));
for(const b of ['chromium','firefox'])for(const f of ['background.js','content.js'])assert.equal(read(b+'/'+f),read('src/'+f));
if(!bridge){
  assert((await ask({type:'youtube-formats',url:mix})).ok);
  assert.equal(posts.at(-1).endpoint.endsWith('/youtube/formats'),true);assert.equal(posts.at(-1).url,clean);
  assert.equal(posts.at(-1).token,undefined);
  tabUrl=next;assert(!(await ask({type:'youtube-download',url:clean,token:'selected',choice:0})).ok);
  const r=await ask({type:'youtube-formats',url:next});assert.equal(r.url,next);
  online=false;assert.match((await ask({type:'youtube-formats',url:next})).error,/disconnected/);online=true;
  tabUrl=mix;let release;delay=new Promise(r=>release=r);const pending=ask({type:'youtube-formats',url:mix});
  await new Promise(r=>setImmediate(r));tabUrl=next;release();assert(!(await pending).ok);delay=null;
  console.log('PASS trusted live tab, Mix normalization, zero-stream extraction, SPA stale selection/lookup, disconnected errors');
}

async function page(url,lookupResponse,source,options={}){
  const ev={}, sent=[], timers=[], scheduled=[];
  class El{
    constructor(){this.style={};this.children=[];this.listeners={};this.textContent='';this.isConnected=true;}
    addEventListener(n,f){this.listeners[n]=f;}appendChild(c){this.children.push(c);}
    set innerHTML(v){this.children=[];}get innerHTML(){return '';}
    attachShadow(){const b=new El(),x=new El(),m=new El();this.shadow={b,x,m};return {set innerHTML(v){},getElementById:n=>({b,x,m})[n]};}
    getBoundingClientRect(){return {width:800,height:450,bottom:500,top:30,right:900};}
  }
  class Video extends El{}
  const document={documentElement:new El(),addEventListener:(n,f)=>ev[n]=f,createElement:()=>new El(),elementsFromPoint:()=>[]};
  const location=new URL(url);let host;
  document.documentElement.appendChild=h=>host=h;
  const runtime={sendMessage:(msg,cb)=>{
    sent.push(msg);
    if(msg.type==='button-enabled')return cb({show:true});
    if(options.reply && options.reply(msg,cb))return;
    if(lookupResponse&&msg.type==='youtube-formats')return lookupResponse(msg,cb);
    ask(msg).then(cb);
  }};
  const browserApi=options.firefox ? {browser:{runtime:{sendMessage:msg=>new Promise(cb=>runtime.sendMessage(msg,cb))}}} : {chrome:{runtime}};
  vm.runInNewContext(source || read('chromium/content.js'),{window:{},document,location,HTMLVideoElement:Video,
    ...browserApi,setTimeout:(f,ms)=>{
      if(ms<1000)return setTimeout(f,ms);
      const timer={f,ms};scheduled.push(timer);return timer;
    },clearTimeout:id=>{if(id&&typeof id==='object'&&id.f)id.f=null;else clearTimeout(id);},setInterval:f=>timers.push(f),addEventListener:(n,f)=>ev[n]=f,
    innerWidth:1200,innerHeight:800,URL});
  const video=new Video();video.currentSrc='blob:youtube-mse';await ev.play({target:video});await new Promise(r=>setImmediate(r));
  const event=()=>({stopPropagation(){},preventDefault(){},composedPath:()=>[host]});
  const click=()=>{ev.click(event());return host.shadow.b.listeners.click(event());};
  const choose=i=>host.shadow.m.children[i].listeners.click(event());
  const close=()=>ev.click({composedPath:()=>[]});
  const hide=()=>host.shadow.x.listeners.click(event());
  return {sent,click,choose,close,hide,scheduled,menu:()=>host.shadow.m,location,timers};
}
tabUrl=mix;
if(process.env.YOUTUBE_OLD_CONTENT){
  const old=await page(mix,null,readFileSync(process.env.YOUTUBE_OLD_CONTENT,'utf8'));await old.click();
  assert(old.sent.some(x=>x.type==='media-list'));
  assert.match(old.menu().children[0].textContent,/No downloadable video found yet/);
  console.log('PASS reproduced original 3.3.3 button failure: blob playback + empty detector stops without contacting extractor');
}
const p=await page(mix);await p.click();assert(!p.sent.some(x=>x.type==='media-list'));
assert(p.menu().children.some(x=>x.textContent==='MP3 audio'));
await p.choose(0);assert(p.sent.some(x=>x.type==='youtube-download'));assert.match(p.menu().children[0].textContent,/Added/);
await p.click();await p.choose(p.menu().children.length-1);assert(p.sent.at(-1).type==='youtube-download');
console.log('PASS existing player button reaches formats and video/MP3 queue with blob source and zero detector media');
if(bridge){
  tabUrl=next;const n=await page(next);await n.click();await n.choose(0);
  assert.equal(n.sent.at(-1).url,next);
  console.log('PASS packaged bridge queues new video after same-tab navigation');
}
if(!bridge){
  let complete;const q=await page(mix,(_,cb)=>complete=cb);const loading=q.click();
  assert.equal(q.menu().children[0].textContent,'Finding available formats…');
  q.location.href=next;q.timers[0]();complete({ok:true,items:[{label:'old video'}]});await loading;
  assert(!q.menu().children.some(x=>x.textContent==='old video'));
  tabUrl=next;const n=await page(next);await n.click();await n.choose(0);assert.equal(n.sent.at(-1).url,next);
  const other=await page('https://example.org/video');
  // Generic sites continue to ask the detector, even with no captured URLs.
  await other.click();assert(other.sent.some(x=>x.type==='media-list'));
  console.log('PASS loading state, navigation discards old result, new video target, non-YouTube detector path');

  for(const firefox of [false,true]){
    tabUrl=mix;
    let result, job=0;
    const slow=await page(mix,null,null,{firefox,reply:(msg,cb)=>{
      if(msg.type==='youtube-formats'){cb({ok:true,pending:true,job:'job'+(++job),status:'First-time YouTube setup: downloading video tools (2 MB)…'});return true;}
      if(msg.type==='youtube-result'){result=cb;return true;}
      if(msg.type==='youtube-cancel'){cb({ok:true});return true;}
    }});
    const loading=slow.click();
    await new Promise(r=>setImmediate(r));
    assert.match(slow.menu().children[0].textContent,/First-time YouTube setup/);
    // A second button click keeps visible feedback and does not start a duplicate lookup.
    await slow.click();assert.equal(job,1);assert.equal(slow.menu().style.display,'block');
    while(!result)await new Promise(r=>setTimeout(r,10));
    const oldResult=result;result=null;
    slow.close();assert.equal(slow.menu().style.display,'none');
    assert(slow.sent.some(m=>m.type==='youtube-cancel'&&m.job==='job1'));
    const retry=slow.click();await new Promise(r=>setImmediate(r));assert.equal(job,2);
    oldResult({ok:true,items:[{label:'stale formats'}]});await loading;
    assert(!slow.menu().children.some(c=>c.textContent==='stale formats'));
    while(!result)await new Promise(r=>setTimeout(r,10));
    result({ok:false,error:'YouTube setup timed out. Check your connection to GitHub and try again.'});await retry;
    assert.match(slow.menu().children[0].textContent,/timed out/);
    assert.equal(slow.menu().children[1].textContent,'Try again');
    // The visible retry button starts a new request; Cancel unlocks the main button too.
    slow.choose(1);await new Promise(r=>setImmediate(r));assert.equal(job,3);
    slow.choose(1);assert.match(slow.menu().children[0].textContent,/cancelled/);
    assert(slow.sent.some(m=>m.type==='youtube-cancel'&&m.job==='job3'));
    slow.hide();
    console.log('PASS '+(firefox?'Firefox':'Chromium')+' progress, re-click, close/retry, stale replies, setup error and Cancel');
  }
  // Closing before the initial reply must cancel the job when its id finally arrives.
  let initial;
  const early=await page(mix,(_,cb)=>initial=cb);const earlyLoading=early.click();early.close();
  initial({ok:true,pending:true,job:'late-job'});await earlyLoading;
  assert(early.sent.some(m=>m.type==='youtube-cancel'&&m.job==='late-job'));
  assert.equal(early.menu().style.display,'none');
  let late;
  const lost=await page(mix,(_,cb)=>late=cb);const lostLoading=lost.click();
  lost.scheduled.find(t=>t.ms===15000&&t.f).f();await lostLoading;
  assert.match(lost.menu().children[0].textContent,/disconnected/);
  assert.equal(lost.menu().children[1].textContent,'Try again');
  late({ok:true,pending:true,job:'late-timeout-job'});
  assert(lost.sent.some(m=>m.type==='youtube-cancel'&&m.job==='late-timeout-job'));
  const lostRetry=lost.click();assert.equal(lost.sent.filter(m=>m.type==='youtube-formats').length,2);
  lost.scheduled.findLast(t=>t.ms===15000&&t.f).f();
  await lostRetry;
  console.log('PASS close before initial reply and lost callback timeout leave button retryable');
}
