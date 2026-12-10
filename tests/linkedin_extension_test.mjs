// Controlled browser fixtures exercise the shipped scripts; no live LinkedIn traffic.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
const read = p => readFileSync(new URL('../extension/' + p, import.meta.url), 'utf8');
const tick = () => new Promise(resolve => setImmediate(resolve));
const pageUrl = 'https://www.linkedin.com/feed/';
const clip = 'https://dms.licdn.com/video/v2/D123/feedshare-video/clip.mp4?token=fixture';
const extensionless = 'https://dms.licdn.com/video/v2/D456/playable';
const other = 'https://dms.licdn.com/video/v2/D789/feedshare-video/other.mp4';
const manifestUrl = 'https://dms.licdn.com/video/v2/D123/playlist.m3u8';
const events = {}, posts = [];
const event = name => ({addListener: f => events[name] = f});
let online = true;
const api = {
  action: {setBadgeText(){}, setBadgeBackgroundColor(){}},
  runtime: {onInstalled:event('installed'), onStartup:event('startup'), onMessage:event('message')},
  storage: {local:{get:async defaults => defaults}},
  downloads: {onDeterminingFilename:event('determine')},
  contextMenus: {onClicked:event('menu')},
  tabs: {get:async () => ({id:7, url:pageUrl, title:'LinkedIn'})},
  cookies: {getAll:async () => [{name:'session', value:'fixture'}]},
  webRequest: {onBeforeRequest:event('navigate'), onResponseStarted:event('response')},
};
vm.runInNewContext(read('src/background.js'), {
  chrome:api, URL, AbortSignal, navigator:{userAgent:'browser fixture'}, setTimeout, clearTimeout,
  fetch:async (url, options) => {
    if (!online) throw Error('offline');
    if (url.endsWith('/ping')) return {ok:true, json:async () => ({videoButton:true})};
    if (url === manifestUrl) return {text:async () => '#EXTM3U\n#EXT-X-ENDLIST'};
    posts.push({endpoint:url, ...JSON.parse(options.body)});
    return {ok:true};
  },
});
const ask = msg => new Promise(resolve => events.message(msg, {tab:{id:7,url:pageUrl,title:'LinkedIn'},frameId:0}, resolve));
const response = (url, mime='video/mp4', size=90000, extra=[]) => events.response({
  tabId:7, url, statusCode:206, responseHeaders:[{name:'Content-Type',value:mime},
    {name:'Content-Length',value:String(size)}, ...extra],
});
for (const browser of ['chromium','firefox']) {
  for (const script of ['background.js','content.js']) assert.equal(read(browser+'/'+script),read('src/'+script));
}
response(clip);
response(extensionless, 'application/octet-stream', 0);
response(other, 'video/mp4', 100, [{name:'Content-Range',value:'bytes 0-99/240000'}]);
response('https://example.org/tiny.mp4');
response('https://licdn.com.evil.example/video/small.mp4');
response('https://dms.licdn.com/video/v2/D123/piece.m4s', 'video/mp4', 2000000);
response('https://dms.licdn.com/video/v2/D123/thumbnail.jpg', 'application/octet-stream');
response('https://dms.licdn.com/image/photo.mp4', 'application/octet-stream', 0);
await tick();
let items = (await ask({type:'media-list'})).items;
assert.deepEqual(Array.from(items, i => i.url).sort(), [clip,extensionless,other].sort());
assert.equal(items.find(i => i.url === other).size, 240000);
assert((await ask({type:'media-download',url:extensionless})).ok);
assert.equal(posts.at(-1).kind, 'file');
assert.equal(posts.at(-1).referrer, pageUrl);
assert.equal(posts.at(-1).cookies, 'session=fixture');
assert.equal(posts.at(-1).userAgent, 'browser fixture');
assert((await ask({type:'media-download',url:manifestUrl})).ok);
assert.equal(posts.at(-1).kind, 'hls'); // DOM-only playlists keep the native quality chooser.
online=false;
assert(!(await ask({type:'media-download',url:clip})).ok);
online=true;
for (let i=0;i<45;i++) response(`https://dms.licdn.com/video/v2/D${i}/clip.mp4`);
await tick();
assert.equal((await ask({type:'media-list'})).items.length,40);
events.navigate({tabId:7});
assert.equal((await ask({type:'media-list'})).items.length,0);
console.log('PASS LinkedIn short/extensionless/range media, host boundaries, segment/image exclusions, context handoff, stream kind, offline, cache and navigation');

async function player({src=clip, captured=[{url:other,kind:'file',label:'Other feed video'}], resources=[], firefox=false, delay=false}={}) {
  const ev={}, sent=[];
  class Element {
    constructor(){this.style={};this.children=[];this.listeners={};this.isConnected=true;this.textContent='';}
    addEventListener(n,f){this.listeners[n]=f;}
    appendChild(c){this.children.push(c);}
    set innerHTML(v){this.children=[];}
    attachShadow(){
      const b=new Element(),x=new Element(),m=new Element();
      b.firstChild={nextSibling:{textContent:'Download this video'}};
      this.shadow={b,x,m};return {set innerHTML(v){},getElementById:n=>({b,x,m})[n]};
    }
    getBoundingClientRect(){return {width:600,height:400,bottom:500,top:30,right:900};}
  }
  class Video extends Element {querySelectorAll(){return [];}}
  const document={documentElement:new Element(),addEventListener:(n,f)=>ev[n]=f,createElement:()=>new Element(),elementsFromPoint:()=>[]};
  let host, pending;
  document.documentElement.appendChild=h=>host=h;
  const location=new URL(pageUrl);
  const reply=async msg=>{
    sent.push(msg);
    if(msg.type==='button-enabled')return {show:true};
    if(msg.type==='media-list'){
      if(delay)await new Promise(r=>pending=r);
      return {items:captured.map(i=>({...i}))};
    }
    return {ok:true};
  };
  const runtime = firefox ? {browser:{runtime:{sendMessage:reply}}} :
    {chrome:{runtime:{sendMessage:(msg,cb)=>{reply(msg).then(cb);}}}};
  vm.runInNewContext(read('src/content.js'), {
    window:{},document,location,HTMLVideoElement:Video,URL,...runtime,
    performance:{getEntriesByType:()=>resources.map(name=>({name}))},
    setTimeout:()=>0,clearTimeout(){},setInterval(){},addEventListener:(n,f)=>ev[n]=f,
    innerWidth:1200,innerHeight:800,
  });
  const video=new Video();video.currentSrc=src;
  ev.play({target:video});await tick();
  const event=()=>({stopPropagation(){},preventDefault(){},composedPath:()=>[host]});
  return {sent,video,location,menu:host.shadow.m,
    click:()=>host.shadow.b.listeners.click(event()),
    choose:i=>host.shadow.m.children[i].listeners.click(event()),
    release:()=>pending(),
  };
}
for (const firefox of [false,true]) {
  let p=await player({firefox});await p.click();await tick();
  assert.equal(p.sent.at(-1).type,'media-download');assert.equal(p.sent.at(-1).url,clip);
  p=await player({firefox,src:'blob:linkedin-player',captured:[{url:clip,kind:'file',label:'MP4 file'}]});
  await p.click();await tick();assert.equal(p.sent.at(-1).url,clip);
  p=await player({firefox,src:'blob:linkedin-player',captured:[],resources:[clip,'https://licdn.com.evil.example/video/no.mp4']});
  await p.click();await tick();assert.equal(p.sent.at(-1).url,clip);
  p=await player({firefox,src:'blob:linkedin-player',captured:[{url:clip,label:'Clip'},{url:other,label:'Other'}]});
  await p.click();assert(!p.sent.some(m=>m.type==='media-download'));assert.equal(p.menu.children.length,2);
  p.video.currentSrc=other;p.choose(0);assert(!p.sent.some(m=>m.type==='media-download'));
  assert.match(p.menu.children[0].textContent,/video changed/);
  p=await player({firefox,delay:true});const loading=p.click();p.location.href='https://www.linkedin.com/posts/next';p.release();await loading;
  assert(!p.sent.some(m=>m.type==='media-download'));
  p=await player({firefox,src:'blob:linkedin-player',captured:[]});await p.click();
  assert.match(p.menu.children[0].textContent,/Play the video/);
  console.log('PASS '+(firefox?'Firefox':'Chromium')+' selected feed player, blob capture, buffered sources, multiple clips, stale selection/navigation and no-media feedback');
}
