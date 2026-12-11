// Run the shipped scripts with browser/page doubles, including the Save-picker click path.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
const read = (p) => readFileSync(new URL('../extension/' + p, import.meta.url), 'utf8');
const url = 'https://mega.nz/file/abcdefgh#' + 'A'.repeat(43);
const tick = () => new Promise(r => setImmediate(r));
for (const browser of ['chromium','firefox']) {
  const manifest = JSON.parse(read(browser+'/manifest.json'));
  assert.equal(manifest.version, '1.6.0');
  assert(manifest.content_scripts.some(x => x.js.includes('mega.js') && x.run_at === 'document_start'));
  for (const script of ['background.js','mega.js']) assert.equal(read(browser+'/'+script),read('src/'+script));
}
let online = true, catchDownloads = true, newApp = true;
const sent = [], listeners = {};
const ev = name => ({addListener: f => listeners[name] = f});
const api = {
  action: {setBadgeText(){},setBadgeBackgroundColor(){}},
  storage:{local:{get:async d=>({...d,catchDownloads})}},
  downloads:{onDeterminingFilename:ev('determine')},
  runtime:{onInstalled:ev('installed'),onStartup:ev('startup'),onMessage:ev('message')},
  contextMenus:{onClicked:ev('menu')},
};
vm.runInNewContext(read('src/background.js'), {
  chrome:api, URL, AbortSignal, navigator:{userAgent:'test'},setTimeout,clearTimeout,
  fetch:async (u, options) => {
    if(!online) throw new Error('offline');
    if(u.endsWith('/ping')) return {ok:true,json:async()=>({megaFiles:newApp,types:['zip']})};
    sent.push(JSON.parse(options.body));return {ok:true};
  }
});
const ask = (type, sender = {tab:{url,title:'file'},frameId:0}) => new Promise(resolve=>listeners.message({type},sender,resolve));
assert((await ask('mega-status')).enabled);
assert((await ask('mega-download')).ok);assert.equal(sent[0].url,url);
assert.equal(sent[0].source,'mega');assert(!sent[0].url.startsWith('blob:'));
assert(!(await ask('mega-download',{tab:{url:'https://evil.example'},frameId:0})).ok);
assert(!(await ask('mega-download',{tab:{url},frameId:1})).ok);
assert(!(await ask('mega-download',{tab:{url:url.replace('mega.nz','mega.nz.evil.example')},frameId:0})).ok);
catchDownloads=false;assert(!(await ask('mega-download')).ok);catchDownloads=true;
newApp=false;assert(!(await ask('mega-status')).enabled);newApp=true;
online=false;assert(!(await ask('mega-download')).ok);online=true;
console.log('PASS shipped manifests/source consistency, original keyed link, trusted main frame, settings, old app and offline fallback');

async function page({connected=true, accept=true, min=0}={}) {
  const events={}, posted=[], notices=[];
  const win={addEventListener:(type,f)=>events[type]=f};win.top=win;
  const document={getElementById:()=>null,createElement:()=>({setAttribute(){},style:{},remove(){}}),documentElement:{appendChild:n=>notices.push(n)}};
  vm.runInNewContext(read('src/mega.js'),{
    window:win,document,setInterval:()=>{},setTimeout:()=>{},
    chrome:{runtime:{sendMessage:(m,cb)=>{posted.push(m.type);cb(m.type==='mega-status'?{enabled:connected,minSizeKB:min}:{ok:accept});}}}
  });
  await tick();
  function button(text='Download',known=false,panel=true){return {
    textContent:text, getAttribute:()=>null,matches:()=>known,
    closest:s=>s==='.disabled'?null:s.includes('.download-page')?(panel?{}:null):this,
  };}
  async function click(el,extra={}){
    let stopped=false;
    const e={target:{closest:()=>el},button:0,preventDefault(){stopped=true;},stopImmediatePropagation(){stopped=true;},...extra};
    await events.click(e);return stopped;
  }
  return {posted,notices,click,button};
}
let p=await page();
assert(await p.click(p.button()));assert(p.posted.includes('mega-download'));assert(p.notices[0].textContent.includes('Sent'));
for(const label of ['Save to MEGA account','Download MEGA app','Play'])assert(!await p.click(p.button(label)));
assert(!await p.click(p.button('Download',false,false)));
assert(!await p.click(p.button(),{ctrlKey:true}));
p=await page({connected:false});assert(!await p.click(p.button()));assert(!p.posted.includes('mega-download'));
p=await page({accept:false});const b=p.button();assert(await p.click(b));assert(!await p.click(b));
assert(p.notices[0].textContent.includes('Click Download again'));
p=await page({min:100});assert(!await p.click(p.button()));
p=await page();assert(await p.click(p.button('تحميل')));
console.log('PASS capture before page picker, Arabic, account actions untouched, disabled/offline original gesture, failed handoff retry and size-filter fallback');
