// Multi-site video downloads (Instagram, Facebook, X, TikTok, Vimeo, Reddit and more) through the shipped
// background/content scripts with browser doubles. No live site traffic.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
const read = p => readFileSync(new URL('../extension/' + p, import.meta.url), 'utf8');
const tick = () => new Promise(r => setImmediate(r));

// ---- one site list everywhere ----------------------------------------------------------------
const table = src => {
  const block = /const SITES = \[([\s\S]*?)\n\s*\];/.exec(src)[1];
  return Array.from(block.matchAll(/\["([^"]+)", \[([^\]]*)\]\]/g), m => [m[1], m[2].replace(/"/g, '').split(/,\s*/)]);
};
const cs = readFileSync(new URL('../dotnet/DownloadCraft/Core/Sites.cs', import.meta.url), 'utf8');
const native = Array.from(cs.matchAll(/new\("([^"]+)", new\[\] \{ ([^}]*) \}/g), m => [m[1], m[2].replace(/"/g, '').trim().split(/,\s*/)]);
assert(native.length >= 25);
assert.deepEqual(table(read('src/background.js')), native, 'background.js and the app list the same sites');
assert.deepEqual(table(read('src/content.js')), native, 'content.js and the app list the same sites');
for (const name of ['Instagram','Facebook','X (Twitter)','TikTok','Vimeo','Reddit','Dailymotion','Twitch','SoundCloud','Pinterest'])
  assert(native.some(([n]) => n === name), name);
for (const b of ['chromium','firefox']) for (const f of ['background.js','content.js']) assert.equal(read(b+'/'+f), read('src/'+f));
console.log(`PASS one list of ${native.length} supported sites shared by the app and both browsers`);

// ---- background: requests reach the app only for the page's own site -------------------------
const events = {}, posts = [];
const event = n => ({addListener: f => events[n] = f});
let pingReply = {videoButton:true, youtubeFormats:true, siteFormats:true, sites:native.map(([n]) => n)};
const tabs = {1:{id:1,url:'https://x.com/home'}, 2:{id:2,url:'https://example.org/'}, 3:{id:3,url:'https://www.instagram.com/'}};
const api = {action:{setBadgeText(){},setBadgeBackgroundColor(){}}, storage:{local:{get:async d=>d}},
  downloads:{onDeterminingFilename:event('determine')}, contextMenus:{onClicked:event('menu')},
  runtime:{onInstalled:event('installed'),onStartup:event('startup'),onMessage:event('message')},
  tabs:{get:async id => tabs[id]}, cookies:{getAll:async ({url}) => [{name:'auth', value:'for ' + new URL(url).hostname}]}};
vm.runInNewContext(read('src/background.js'), {chrome:api, URL, AbortSignal, navigator:{userAgent:'Fixture Browser/1'}, setTimeout, clearTimeout,
  fetch:async (url, options) => {
    if (url.endsWith('/ping')) return {ok:true, json:async () => pingReply};
    const body = JSON.parse(options.body); posts.push({endpoint:url, ...body});
    return {ok:true, json:async () => ({ok:true, pending:true, job:'j1'})};
  }});
const ask = (msg, tab=1, frameUrl) => new Promise(r => events.message(msg, {tab:tabs[tab], frameId:0, url:frameUrl ?? tabs[tab].url}, r));
const status = 'https://x.com/someone/status/1790000000000000000';
let r = await ask({type:'site-formats', url:status + '#reply'});
assert(r.ok && r.pending);
assert.equal(posts.at(-1).endpoint, 'http://127.0.0.1:47614/youtube/formats');
assert.equal(posts.at(-1).url, status);
assert.equal(posts.at(-1).cookies, 'auth=for x.com', 'signed-in cookies for that site only');
assert.equal(posts.at(-1).userAgent, 'Fixture Browser/1');
await ask({type:'site-result', url:status, job:'j1'});
assert.equal(posts.at(-1).endpoint.endsWith('/youtube/result'), true);
assert.equal(posts.at(-1).cookies, undefined, 'cookies are only sent to look the video up');
const before = posts.length;
for (const [msg, tab, frame, why] of [
  [{type:'site-formats', url:status}, 2, undefined, 'another site cannot ask for an X video'],
  [{type:'site-formats', url:'https://x.com.evil.example/a/status/1'}, 1, undefined, 'lookalike host'],
  [{type:'site-formats', url:'http://x.com/a/status/1'}, 1, undefined, 'plain http'],
  [{type:'site-formats', url:'https://x.com/'}, 1, undefined, 'a home page is not a video'],
  [{type:'site-formats', url:'https://www.instagram.com/reel/Cabc123/'}, 1, undefined, 'X page asking for Instagram'],
]) { r = await ask(msg, tab, frame); assert(!r.ok, why); }
assert.equal(posts.length, before, 'refused requests never reach the app');
r = await ask({type:'site-formats', url:'https://www.instagram.com/reel/Cabc123/'}, 3);
assert(r.ok); assert.equal(posts.at(-1).cookies, 'auth=for www.instagram.com');
// An embedded Vimeo player frame on another site may ask for its own video.
r = await ask({type:'site-formats', url:'https://player.vimeo.com/video/76979871'}, 2, 'https://player.vimeo.com/video/76979871');
assert(r.ok);
// A RedGifs clip shown inside a Reddit post comes from its own RedGifs frame.
r = await ask({type:'site-formats', url:'https://www.redgifs.com/ifr/subduedusablesilkworm'}, 2, 'https://www.redgifs.com/ifr/subduedusablesilkworm');
assert(r.ok); assert.equal(posts.at(-1).url, 'https://www.redgifs.com/ifr/subduedusablesilkworm');
pingReply = {videoButton:true, youtubeFormats:true};
r = await ask({type:'site-formats', url:status});
assert.match(r.error, /Update the Download Craft desktop app/);
console.log('PASS site lookups: same-site pages and player frames only, cookies and browser identity for lookup, old app, lookalikes and home pages refused');

// ---- page button: the clicked post in a feed --------------------------------------------------
function el(tag, attrs={}, kids=[]) {
  const e = {tag, attrs, children:[], parentElement:null, style:{}, listeners:{}, textContent:'', isConnected:true,
    getAttribute:n => n in attrs ? attrs[n] : null,
    matches(sel) { return sel.split(',').some(s => { s = s.trim();
      const m = /^([a-z-]+)?(?:\[([\w-]+)(?:=([\w-]+))?\])?$/.exec(s); if (!m) return false;
      return (!m[1] || m[1] === tag) && (!m[2] || (m[2] in attrs && (!m[3] || attrs[m[2]] === m[3]))); }); },
    querySelectorAll(sel) { const out = []; const walk = n => { for (const c of n.children) { if (c.matches(sel.replace('[href]','')) && (sel !== 'a[href]' || 'href' in c.attrs)) out.push(c); walk(c); } }; walk(e); return out; },
    querySelector(sel) { return e.querySelectorAll(sel)[0] || null; },
    addEventListener(n,f){e.listeners[n]=f;}, appendChild(c){e.children.push(c);}, set innerHTML(v){e.children=[];},
    getBoundingClientRect:() => ({width:600,height:400,bottom:500,top:30,right:900}),
  };
  for (const k of kids) { k.parentElement = e; e.children.push(k); }
  return e;
}
async function page(url, video, replies, {hit = null} = {}) {
  const ev = {}, sent = [];
  const document = {documentElement:el('html'), addEventListener:(n,f)=>ev[n]=f, createElement:t=>el(t), elementsFromPoint:()=>hit ? [hit] : []};
  let host; document.documentElement.appendChild = h => host = h;
  const shadow = {b:el('b'), x:el('x'), m:el('m')}; shadow.b.firstChild = {nextSibling:{textContent:''}};
  document.createElement = t => { const e = el(t); if (t === 'div') e.attachShadow = () => ({set innerHTML(v){}, getElementById:n=>shadow[n]}); return e; };
  const location = new URL(url);
  const reply = async msg => { sent.push(msg); return msg.type === 'button-enabled' ? {show:true} : (replies[msg.type] ?? (() => ({ok:true})))(msg); };
  class HTMLVideoElement {}
  Object.setPrototypeOf(video, HTMLVideoElement.prototype);
  vm.runInNewContext(read('src/content.js'), {window:{}, document, location, HTMLVideoElement, URL,
    chrome:{runtime:{sendMessage:(msg, cb) => { reply(msg).then(cb); }}},
    setTimeout:(f, ms) => ms < 1000 ? setTimeout(f, ms) : 0, clearTimeout(){}, setInterval(){}, addEventListener:(n,f)=>ev[n]=f,
    innerWidth:1200, innerHeight:800});
  if (hit) { ev.mousemove({clientX:10, clientY:10, composedPath:() => []}); } else ev.play({target:video});
  await tick(); await tick();
  const event = () => ({stopPropagation(){}, preventDefault(){}, composedPath:() => [host]});
  return {sent, menu:shadow.m, click:() => shadow.b.listeners.click(event()), choose:i => shadow.m.children[i].listeners.click(event())};
}
const formats = {ok:true, url:status, token:'t', items:[{id:0,label:'1080p video + audio (MP4)'},{id:1,label:'MP3 audio'}]};
// X timeline: profile link, a quoted post (no time stamp) and the post's own time-stamp link.
let video = el('video', {src:'blob:https://x.com/1'});
let feed = el('main', {}, [el('article', {}, [
  el('a', {href:'/someone'}), el('a', {href:'/other/status/1111111111'}),
  el('a', {href:'/someone/status/1790000000000000000'}, [el('time')]), el('div', {}, [el('div', {}, [video])])])]);
let p = await page('https://x.com/home', video, {'site-formats':() => formats});
await p.click(); await tick();
assert.equal(p.sent.find(m => m.type === 'site-formats').url, status, 'the clicked post, not the timeline or a quote');
assert(!p.sent.some(m => m.type === 'media-list'));
assert.equal(p.menu.children.map(c => c.textContent).join('|'), '1080p video + audio (MP4)|MP3 audio');
await p.choose(0); await tick();
assert.deepEqual({...p.sent.at(-1)}, {type:'site-download', url:status, token:'t', choice:0});
assert.match(p.menu.children[0].textContent, /Added to Download Craft queue/);
// Reddit: the post element carries its own permalink.
video = el('video', {});
feed = el('shreddit-post', {permalink:'/r/videos/comments/abc123/funny_clip/'}, [el('div', {}, [video])]);
p = await page('https://www.reddit.com/', video, {'site-formats':() => formats});
await p.click(); await tick();
assert.equal(p.sent.find(m => m.type === 'site-formats').url, 'https://www.reddit.com/r/videos/comments/abc123/funny_clip/');
// Instagram reel page: no post link around the player, so the page itself.
video = el('video', {}); el('section', {}, [video]);
p = await page('https://www.instagram.com/reel/Cabc123xyz/', video, {'site-formats':() => formats});
await p.click(); await tick();
assert.equal(p.sent.find(m => m.type === 'site-formats').url, 'https://www.instagram.com/reel/Cabc123xyz/');
// The site refuses (sign-in needed): explain it, and still offer files the browser saw.
video = el('video', {}); el('section', {}, [video]);
const signIn = 'Instagram only shows this video to signed-in people.';
p = await page('https://www.instagram.com/reel/Cabc123xyz/', video, {'site-formats':() => ({ok:false, error:signIn}),
  'media-list':() => ({items:[{url:'https://scontent.cdninstagram.com/v.mp4', kind:'file', label:'MP4 file  4.0 MB'}]})});
await p.click(); await tick(); await tick();
assert.match(p.menu.children[0].textContent, /signed-in people\. Video files found on this page/);
assert.equal(p.menu.children[1].textContent, 'MP4 file  4.0 MB');
// Nothing seen either: the explanation with Try again.
p = await page('https://www.instagram.com/reel/Cabc123xyz/', video, {'site-formats':() => ({ok:false, error:signIn}), 'media-list':() => ({items:[]})});
await p.click(); await tick(); await tick();
assert.equal(p.menu.children[0].textContent, signIn); assert.equal(p.menu.children[1].textContent, 'Try again');
// Reddit: the player lists its stream and ready MP4 files, so the menu appears at once (no format lookup),
// and the video inside the player's shadow root is found when hovering.
const packaged = JSON.stringify({playbackMp4s:{permutations:[
  {source:{url:'https://packaged-media.redd.it/abc123/pb/m2-res_480p.mp4?m=x', dimensions:{width:854, height:480}}},
  {source:{url:'https://packaged-media.redd.it/abc123/pb/m2-res_720p.mp4?m=y', dimensions:{width:1280, height:720}}}]}});
video = el('video', {}); video.currentSrc = 'blob:https://www.reddit.com/7';
let player = el('shreddit-player-2', {src:'https://v.redd.it/abc123/HLSPlaylist.m3u8?a=1&v=1&f=sd', 'packaged-media-json':packaged});
player.shadowRoot = {elementsFromPoint:() => [video]};
video.getRootNode = () => ({host:player});
el('shreddit-post', {permalink:'/r/videos/comments/abc123/clip/'}, [player]);
p = await page('https://www.reddit.com/', video, {'site-formats':() => formats}, {hit:player});
await p.click(); await tick();
assert(!p.sent.some(m => m.type === 'site-formats'), 'no waiting for the format lookup');
assert.deepEqual(p.menu.children.map(c => c.textContent), ['Video stream with sound - choose the quality',
  'MP4 video with sound 720p', 'MP4 video with sound 480p', 'More formats and MP3 audio…']);
await p.choose(1); await tick();
assert.equal(p.sent.at(-1).type, 'media-download');
assert.equal(p.sent.at(-1).url, 'https://packaged-media.redd.it/abc123/pb/m2-res_720p.mp4?m=y');
await p.click(); await tick(); await p.choose(3); await tick();
assert.equal(p.sent.find(m => m.type === 'site-formats').url, 'https://www.reddit.com/r/videos/comments/abc123/clip/');
assert.equal(p.menu.children[1].textContent, 'MP3 audio');
// A Reddit GIF plays a plain MP4.
video = el('video', {}); video.currentSrc = 'https://preview.redd.it/funny-cat.gif?format=mp4&s=abc';
el('shreddit-post', {permalink:'/r/gifs/comments/def456/cat/'}, [el('div', {}, [video])]);
p = await page('https://www.reddit.com/r/gifs/', video, {});
await p.click(); await tick();
assert.equal(p.menu.children[0].textContent, 'This video file (GIF or clip)');
await p.choose(0); await tick();
assert.equal(p.sent.at(-1).url, 'https://preview.redd.it/funny-cat.gif?format=mp4&s=abc');
// RedGifs: the clicked clip in a feed is named by its media addresses (the API playlist alone returns 403).
video = el('video', {}); video.currentSrc = 'blob:https://www.redgifs.com/9'; video.poster = 'https://media.redgifs.com/SubduedUsableSilkworm-poster.jpg';
el('div', {}, [video]);
p = await page('https://www.redgifs.com/niches/funny', video, {'site-formats':() => formats});
await p.click(); await tick();
assert.equal(p.sent.find(m => m.type === 'site-formats').url, 'https://www.redgifs.com/watch/subduedusablesilkworm');
video = el('video', {}); video.currentSrc = 'https://api.redgifs.com/v2/gifs/subduedusablesilkworm/sd.m3u8'; el('div', {}, [video]);
p = await page('https://www.redgifs.com/watch/othername', video, {'site-formats':() => formats});
await p.click(); await tick();
assert.equal(p.sent.find(m => m.type === 'site-formats').url, 'https://www.redgifs.com/watch/subduedusablesilkworm');
// A page that isn't a supported site keeps the captured-media path.
video = el('video', {}); video.currentSrc = 'https://cdn.example.org/clip.mp4';
p = await page('https://example.org/watch', video, {'media-list':() => ({items:[]})});
await p.click(); await tick(); await tick();
assert(!p.sent.some(m => /^site-/.test(m.type))); assert.equal(p.sent.at(-1).type, 'media-download');
console.log('PASS page button: X time-stamp post, Reddit permalink, Instagram reel page, sign-in message with page files, other sites unchanged');
