// Fixtures with LinkedIn's real video address shape (dms.licdn.com/playlist/vid/...), the case 1.5.2 missed.
// Controlled fixtures only; no live LinkedIn traffic. LINKEDIN_EXT_DIR picks another extension folder.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
const base = process.env.LINKEDIN_EXT_DIR ? new URL('file:///' + process.env.LINKEDIN_EXT_DIR.replace(/\\/g, '/') + '/')
                                          : new URL('../extension/src/', import.meta.url);
const read = p => readFileSync(new URL(p, base), 'utf8');
const tick = () => new Promise(resolve => setImmediate(resolve));
const feed = 'https://www.linkedin.com/feed/';
const asset = 'D4E05AQH7xYqk2mPZ9w';
const other = 'D4D05AQEr8sTu1vWx3y';
const v720 = `https://dms.licdn.com/playlist/vid/v2/${asset}/mp4-720p-30fp-crf28/mp4-720p-30fp-crf28/0/1733312345678?e=1734000000&v=beta&t=AbCdEf`;
const v360 = `https://dms.licdn.com/playlist/vid/v2/${asset}/mp4-360p-30fp-crf28/mp4-360p-30fp-crf28/0/1733312345678?e=1734000000&v=beta&t=GhIjKl`;
const otherVid = `https://dms.licdn.com/playlist/vid/v2/${other}/mp4-640p-30fp-crf28/0/1733300000000?e=1734000000&v=beta&t=MnOpQr`;
const cover = `https://media.licdn.com/dms/image/v2/${asset}/videocover-high/videocover-high/0/1733312345678?e=1734000000&v=beta&t=x`;
const hls = `https://dms.licdn.com/playlist/vid/v2/${asset}/hls-720p/master`;

// ---- background: traffic capture -------------------------------------------------------------
const events = {}, posts = [];
const event = name => ({addListener: f => events[name] = f});
const tabs = {7:{id:7,url:feed,title:'Feed | LinkedIn'}, 8:{id:8,url:'https://example.org/',title:'Other'}};
const api = {
  action: {setBadgeText(){}, setBadgeBackgroundColor(){}},
  runtime: {onInstalled:event('installed'), onStartup:event('startup'), onMessage:event('message')},
  storage: {local:{get:async defaults => defaults}},
  downloads: {onDeterminingFilename:event('determine')},
  contextMenus: {onClicked:event('menu')},
  tabs: {get:async id => tabs[id]},
  cookies: {getAll:async () => []},
  webRequest: {onBeforeRequest:event('navigate'), onResponseStarted:event('response')},
};
vm.runInNewContext(read('background.js'), {
  chrome:api, URL, AbortSignal, navigator:{userAgent:'browser fixture'}, setTimeout, clearTimeout,
  fetch:async (url, options) => {
    if (url.endsWith('/ping')) return {ok:true, json:async () => ({videoButton:true})};
    if (url === hls) return {text:async () => '#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1\nlow.m3u8\n'};
    posts.push({endpoint:url, ...JSON.parse(options.body)});
    return {ok:true};
  },
});
const ask = (msg, tab=7) => new Promise(resolve => events.message(msg, {tab:tabs[tab],frameId:0}, resolve));
const response = (url, {tabId=7, mime='video/mp4', headers=[], initiator='https://www.linkedin.com', status=200}={}) =>
  events.response({tabId, url, statusCode:status, initiator, responseHeaders:[{name:'Content-Type',value:mime}, ...headers]});

// A streamed MP4 answer with no length (chunked) used to be dropped as "smaller than 1 MB".
response(v720);
response(v360, {headers:[{name:'Content-Range',value:'bytes 0-65535/412345'}], status:206});
response(cover, {mime:'image/jpeg'});
response(cover.replace('videocover-high','videocover-low'), {mime:'application/octet-stream'});
response(`https://dms.licdn.com/playlist/vid/v2/${asset}/hls-720p/segment7.ts`, {mime:'video/mp2t'});
response(`https://dms.licdn.com/playlist/vid/v2/${asset}/frag/3`, {headers:[{name:'Content-Length',value:'9000'}]});
response('https://licdn.com.evil.example/playlist/vid/v2/x/mp4-720p/0/1', {mime:'application/octet-stream'});
// LinkedIn's service worker fetches without a tab: offered on LinkedIn tabs only.
response(otherVid, {tabId:-1, mime:'application/octet-stream'});
response('https://cdn.example.org/clip.mp4', {tabId:-1, headers:[{name:'Content-Length',value:'9000000'}], initiator:'https://example.org'});
await tick();
let items = (await ask({type:'media-list'})).items;
assert.deepEqual(Array.from(items, i => i.url).sort(), [v720, v360, otherVid].sort(), 'real LinkedIn video addresses are detected');
assert.match(items.find(i => i.url === v720).label, /^MP4 file 720p/);
assert.match(items.find(i => i.url === v360).label, /360p\s+0\.4 MB/);
assert.equal((await ask({type:'media-list'}, 8)).items.length, 0, 'worker media stays on LinkedIn tabs');
assert.equal((await ask({type:'media-list', tabId:7}, 8)).items.length, 3, 'toolbar popup sees LinkedIn media');
assert((await ask({type:'media-download', url:otherVid})).ok);
assert.equal(posts.at(-1).kind, 'file');
assert.equal(posts.at(-1).referrer, feed);
response(hls, {mime:'application/vnd.apple.mpegurl'});
await tick();
items = (await ask({type:'media-list'})).items;
assert.equal(items[0].url, hls);
assert.equal(items[0].kind, 'hls');
console.log('PASS LinkedIn playlist/vid addresses, chunked and ranged MP4, quality labels, cover/segment/lookalike exclusions, worker traffic and HLS');

// ---- page button ---------------------------------------------------------------------------------
async function player({src='', poster='', attrs={}, parentAttrs={}, captured=[], resources=[], observed=[], firefox=false}={}) {
  const ev={}, sent=[];
  class Element {
    constructor(){this.style={};this.children=[];this.listeners={};this.isConnected=true;this.textContent='';this.attrs={};this.parentElement=null;}
    addEventListener(n,f){this.listeners[n]=f;}
    appendChild(c){this.children.push(c);}
    getAttribute(n){return n in this.attrs ? this.attrs[n] : null;}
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
  let host;
  document.documentElement.appendChild=h=>host=h;
  const location=new URL(feed);
  const reply=async msg=>{
    sent.push(msg);
    if(msg.type==='button-enabled')return {show:true};
    if(msg.type==='media-list')return {items:captured.map(url=>({url,kind:'file',label:'MP4 file'}))};
    return {ok:true};
  };
  const runtime = firefox ? {browser:{runtime:{sendMessage:reply}}} :
    {chrome:{runtime:{sendMessage:(msg,cb)=>{reply(msg).then(cb);}}}};
  let observer=null;
  class PerformanceObserver {constructor(f){observer=f;} observe(){}}
  vm.runInNewContext(read('content.js'), {
    window:{},document,location,HTMLVideoElement:Video,URL,...runtime,PerformanceObserver,
    performance:{getEntriesByType:()=>resources.map(name=>({name}))},
    setTimeout:()=>0,clearTimeout(){},setInterval(){},addEventListener:(n,f)=>ev[n]=f,
    innerWidth:1200,innerHeight:800,
  });
  if (observer) observer({getEntries:()=>observed.map(name=>({name}))});
  const video=new Video();video.currentSrc=src;video.poster=poster;video.attrs=attrs;
  const wrap=new Element();wrap.attrs=parentAttrs;video.parentElement=wrap;
  ev.play({target:video});await tick();
  const event=()=>({stopPropagation(){},preventDefault(){},composedPath:()=>[host]});
  return {sent,menu:host.shadow.m,click:()=>host.shadow.b.listeners.click(event())};
}
const declared = JSON.stringify([{src:v360,type:'video/mp4'},{src:v720,type:'video/mp4'}]);
for (const firefox of [false,true]) {
  const name = firefox ? 'Firefox' : 'Chromium';
  // Direct LinkedIn source address (extensionless).
  let p=await player({firefox,src:v720});await p.click();await tick();
  assert.equal(p.sent.at(-1).type,'media-download');assert.equal(p.sent.at(-1).url,v720);
  // Streaming player (blob:) that declares its qualities on the player: offered best first.
  p=await player({firefox,src:'blob:https://www.linkedin.com/1',parentAttrs:{'data-sources':declared}});
  await p.click();await tick();
  assert(!p.sent.some(m=>m.type==='media-download'));
  assert.equal(p.menu.children.length,2);
  assert.match(p.menu.children[0].textContent,/720p/);
  p=await player({firefox,src:'blob:https://www.linkedin.com/1',attrs:{'data-sources':JSON.stringify([{src:v720}])}});
  await p.click();await tick();assert.equal(p.sent.at(-1).url,v720);
  // Streaming player, nothing declared: requests the page made, extensionless, after 250 timing entries.
  p=await player({firefox,src:'blob:https://www.linkedin.com/2',poster:cover,observed:[v720,cover,otherVid]});
  await p.click();await tick();
  assert.equal(p.sent.at(-1).type,'media-download');assert.equal(p.sent.at(-1).url,v720,'feed: poster picks the clicked video');
  p=await player({firefox,src:'blob:https://www.linkedin.com/3',poster:cover,captured:[otherVid,v360],resources:[v720]});
  await p.click();await tick();
  assert(!p.sent.some(m=>m.type==='media-download'));
  assert.equal(p.menu.children.length,2,'only the clicked video\'s qualities are listed');
  // Unknown poster: every LinkedIn video seen is listed rather than "nothing found".
  p=await player({firefox,src:'blob:https://www.linkedin.com/4',observed:[v720,otherVid]});
  await p.click();await tick();
  assert.equal(p.menu.children.length,2);
  assert(!/Play the video/.test(p.menu.children[0].textContent));
  // Truly nothing: the explanation is still shown.
  p=await player({firefox,src:'blob:https://www.linkedin.com/5'});
  await p.click();await tick();
  assert.match(p.menu.children[0].textContent,/Play the video/);
  console.log(`PASS ${name} LinkedIn direct source, declared qualities, streaming player with observed requests, poster match and no-media feedback`);
}
