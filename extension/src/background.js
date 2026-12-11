// Download Craft browser integration.
// Hands downloads, links and media to the Download Craft app running on this computer.
"use strict";

const api = globalThis.browser ?? globalThis.chrome;
const action = api.action ?? api.browserAction;
const APP = "http://127.0.0.1:47614";
const MIME_CATCH = new Set([
  "application/zip", "application/x-zip-compressed", "application/x-rar-compressed", "application/vnd.rar",
  "application/x-7z-compressed", "application/gzip", "application/x-tar", "application/x-msdownload",
  "application/x-msi", "application/vnd.microsoft.portable-executable", "application/x-iso9660-image",
  "application/octet-stream", "application/pdf", "application/vnd.android.package-archive",
]);

let appInfo = null;
let lastCheck = 0;
const letThrough = new Set();   // addresses we hand back to the browser on purpose

async function getSettings() {
  return api.storage.local.get({ catchDownloads: true, minSizeKB: 0 });
}

async function ping(force) {
  if (!force && appInfo && Date.now() - lastCheck < 15000) return appInfo;
  lastCheck = Date.now();
  try {
    const r = await fetch(APP + "/ping", { cache: "no-store", signal: AbortSignal.timeout(2500) });
    appInfo = r.ok ? await r.json() : null;
  } catch (e) {
    appInfo = null;
  }
  setBadge(appInfo ? "" : "off");
  return appInfo;
}

function setBadge(text) {
  try {
    action.setBadgeText({ text: text === "off" ? "!" : "" });
    action.setBadgeBackgroundColor({ color: "#b3261e" });
  } catch (e) { /* not important */ }
}

async function cookiesFor(url) {
  try {
    const list = await api.cookies.getAll({ url });
    return list.map((c) => c.name + "=" + c.value).join("; ");
  } catch (e) {
    return "";
  }
}

async function post(path, body) {
  const r = await fetch(APP + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(5000),
  });
  return r.ok;
}

async function sendDownload(url, extra) {
  const body = Object.assign(
    { url, cookies: await cookiesFor(url), userAgent: navigator.userAgent },
    extra || {}
  );
  try {
    return await post("/download", body);
  } catch (e) {
    setBadge("off");
    return false;
  }
}

function extOf(name) {
  const base = (name || "").split(/[\\/]/).pop().split("?")[0];
  const i = base.lastIndexOf(".");
  return i > 0 ? base.slice(i + 1).toLowerCase() : "";
}

function shouldCatch(item, info, settings) {
  const url = item.finalUrl || item.url || "";
  if (!/^(https?|ftp):/i.test(url)) return false;        // blob:, data: stay in the browser
  if (settings.minSizeKB > 0 && item.totalBytes > 0 && item.totalBytes < settings.minSizeKB * 1024) return false;
  const types = new Set(info.types || []);
  let path = "";
  try { path = new URL(url).pathname; } catch (e) { /* ignore */ }
  const e = extOf(item.filename) || extOf(path);
  if (e && types.has(e)) return true;
  const mime = (item.mime || "").toLowerCase();
  return mime.startsWith("video/") || mime.startsWith("audio/") || MIME_CATCH.has(mime);
}

// ---- 1. catch downloads the browser starts -------------------------------------------------
// Should this browser download go to the app instead?
async function wantIt(item) {
  const url = item.finalUrl || item.url;
  if (letThrough.has(url)) { letThrough.delete(url); return false; }
  const settings = await getSettings();
  if (!settings.catchDownloads) return false;
  const info = await ping(false);
  return !!info && shouldCatch(item, info, settings);
}

async function handOver(item) {
  const url = item.finalUrl || item.url;
  const ok = await sendDownload(url, {
    referrer: item.referrer || "",
    filename: (item.filename || "").split(/[\\/]/).pop(),
    source: "download",
  });
  if (!ok) {                                  // app went away: give the download back
    letThrough.add(url);
    api.downloads.download({ url });
  }
}

async function dropFromBrowser(id) {
  try { await api.downloads.cancel(id); } catch (e) { /* already gone */ }
  try { await api.downloads.erase({ id }); } catch (e) { /* ignore */ }
}

if (api.downloads.onDeterminingFilename) {
  // Chrome and Edge: this runs before anything is written to disk and before any
  // "Save as" window, and it already knows the real file name. The browser waits for us.
  api.downloads.onDeterminingFilename.addListener((item, suggest) => {
    wantIt(item).then(async (take) => {
      if (!take) { suggest(); return; }
      await dropFromBrowser(item.id);
      await handOver(item);
    }).catch(() => { try { suggest(); } catch (e) { /* ignore */ } });
    return true;                              // we answer asynchronously
  });
} else {
  // Firefox: no such moment, so stop the download right after it starts.
  api.downloads.onCreated.addListener(async (item) => {
    if (!(await wantIt(item))) return;
    try { await api.downloads.cancel(item.id); } catch (e) { /* already gone */ }
    let finished = false;
    try {
      const [now] = await api.downloads.search({ id: item.id });
      finished = !!now && now.state === "complete";
    } catch (e) { /* ignore */ }
    if (finished) return;                     // too small and quick: the browser already has it
    try { await api.downloads.erase({ id: item.id }); } catch (e) { /* ignore */ }
    await handOver(item);
  });
}

// ---- 2. right-click menu ---------------------------------------------------------------------
async function setupMenus() {
  try { await api.contextMenus.removeAll(); } catch (e) { /* ignore */ }
  api.contextMenus.create({ id: "dc-link", title: "Download with Download Craft", contexts: ["link"] });
  api.contextMenus.create({ id: "dc-media", title: "Download this file with Download Craft",
                            contexts: ["image", "video", "audio"] });
  api.contextMenus.create({ id: "dc-all", title: "Download all links with Download Craft", contexts: ["page"] });
}
api.runtime.onInstalled.addListener(setupMenus);
if (api.runtime.onStartup) api.runtime.onStartup.addListener(setupMenus);

async function pageLinks(tabId) {
  const collect = () => Array.from(new Set(
    Array.from(document.querySelectorAll("a[href], img[src], video[src], audio[src], source[src]"))
      .map((e) => e.href || e.currentSrc || e.src).filter((u) => /^(https?|ftp):/i.test(u))));
  if (api.scripting) {
    const res = await api.scripting.executeScript({ target: { tabId }, func: collect });
    return (res && res[0] && res[0].result) || [];
  }
  const res = await api.tabs.executeScript(tabId, { code: "(" + collect.toString() + ")()" });
  return (res && res[0]) || [];
}

api.contextMenus.onClicked.addListener(async (info, tab) => {
  const page = (tab && tab.url) || info.pageUrl || "";
  const title = (tab && tab.title) || "";
  if (!(await ping(true))) { setBadge("off"); return; }
  if (info.menuItemId === "dc-link" && info.linkUrl) {
    await sendDownload(info.linkUrl, { referrer: page, pageTitle: title, source: "link" });
  } else if (info.menuItemId === "dc-media" && info.srcUrl) {
    await sendDownload(info.srcUrl, { referrer: page, pageTitle: title, source: "media" });
  } else if (info.menuItemId === "dc-all" && tab) {
    try {
      const urls = await pageLinks(tab.id);
      await post("/batch", { urls, referrer: page, pageTitle: title, cookies: await cookiesFor(page),
                             userAgent: navigator.userAgent });
    } catch (e) { setBadge("off"); }
  }
});

// ---- 3. videos on the page: spot streams and video files in each tab's traffic -------------
const tabMedia = new Map();     // tabId -> Map(url -> item)
const tabHidden = new Map();    // tabId -> Set(urls of quality lists that belong to a master list)
const SEGMENT = /\.(ts|m4s|m4f|aac|cmfv|cmfa|vtt|webvtt|key|m4a?seg)$/i;
const restored = (async () => {
  try {
    const s = api.storage.session && (await api.storage.session.get({ media: {} }));
    for (const [tab, items] of Object.entries((s && s.media) || {})) {
      tabMedia.set(Number(tab), new Map(items.map((i) => [i.url, i])));
    }
  } catch (e) { /* not available */ }
})();
let saveTimer = null;
function persist() {
  if (!api.storage.session) return;
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => {
    const obj = {};
    for (const [tab, m] of tabMedia) obj[tab] = Array.from(m.values()).slice(-40);
    api.storage.session.set({ media: obj }).catch(() => {});
  }, 300);
}

function header(list, name) {
  const h = (list || []).find((x) => x.name.toLowerCase() === name);
  return h ? h.value : "";
}

// LinkedIn serves its videos from its own media CDN, mostly as extensionless signed MP4s such as
// https://dms.licdn.com/playlist/vid/v2/<asset>/mp4-720p-30fp-crf28/0/<time>?e=..&t=..
// Match the host boundary and a video path, never thumbnails, video covers or lookalike domains.
function linkedinVideo(url) {
  try {
    const u = new URL(url);
    return u.protocol === "https:" && /(^|\.)licdn\.com$/.test(u.hostname) &&
      /\/(?:playlist\/vid|vid|video|videos)\//i.test(u.pathname) && !/\/image\//i.test(u.pathname) &&
      !SEGMENT.test(u.pathname) && !/\.(?:jpe?g|png|webp|gif|avif|svg)$/i.test(u.pathname);
  } catch { return false; }
}

function linkedinPage(url) {
  try { return /(^|\.)linkedin\.com$/.test(new URL(url).hostname); } catch { return false; }
}

// "mp4-720p-30fp-crf28" -> 720
function qualityOf(url) {
  const m = /(?:^|[\/_-])(\d{3,4})p(?:[\/_-]|$)/i.exec((() => { try { return new URL(url).pathname; } catch { return ""; } })());
  return m ? Number(m[1]) : 0;
}

// LinkedIn's service worker can fetch media for the page; those requests carry no tab.
// They are kept here and offered on LinkedIn tabs only.
const SHARED = -1;

function mediaKind(url, mime = "") {
  try {
    const path = new URL(url).pathname.toLowerCase();
    if (path.endsWith(".m3u8") || mime.includes("mpegurl")) return "hls";
    if (path.endsWith(".mpd") || mime.includes("dash+xml")) return "dash";
  } catch { /* invalid address */ }
  return "file";
}

function mediaList(tabId, pageUrl) {
  const m = tabMedia.get(tabId);
  let items = m ? Array.from(m.values()) : [];
  const shared = tabMedia.get(SHARED);
  if (shared && tabId !== SHARED && linkedinPage(pageUrl || "")) {
    const recent = Date.now() - 30 * 60 * 1000;
    for (const i of shared.values()) if (i.time >= recent && !items.some((x) => x.url === i.url)) items.push(i);
  }
  if (!items.length) return [];
  if (items.some((i) => i.kind === "hls" && i.master)) items = items.filter((i) => i.kind !== "hls" || i.master);
  const order = { hls: 0, dash: 0, file: 1 };
  items.sort((a, b) => order[a.kind] - order[b.kind] || (b.size || 0) - (a.size || 0) || b.time - a.time);
  return items.map((i) => Object.assign({}, i, { label: labelOf(i) }));
}

function labelOf(i) {
  if (i.kind === "hls") return i.master ? "Video stream - choose the quality" : "Video stream";
  if (i.kind === "dash") return "Video stream (DASH) - choose the quality";
  let type = ((i.mime || "").split("/")[1] || "").replace(/^octet-stream$/, "");
  if (!type && linkedinVideo(i.url)) type = "mp4";
  const q = qualityOf(i.url);
  const mb = i.size ? `  ${(i.size / 1048576).toFixed(1)} MB` : "";
  return `${(type || "video").toUpperCase()} file${q ? " " + q + "p" : ""}${mb}`;
}

function setCount(tabId) {
  if (tabId < 0) return;
  const n = mediaList(tabId).length;
  try {
    action.setBadgeText({ tabId, text: n ? String(n) : "" });
    action.setBadgeBackgroundColor({ tabId, color: "#1f7a2a" });
  } catch (e) { /* ignore */ }
}

async function addMedia(tabId, item) {
  await restored;
  let m = tabMedia.get(tabId);
  if (!m) { m = new Map(); tabMedia.set(tabId, m); }
  const hidden = tabHidden.get(tabId) || new Set();
  if (m.has(item.url) || hidden.has(item.url)) return;
  if (item.kind === "hls") {
    try {
      const txt = await (await fetch(item.url, { credentials: "include" })).text();
      if (txt.includes("#EXT-X-STREAM-INF")) {
        item.master = true;
        for (const line of txt.split(/\r?\n/)) {
          if (line && !line.startsWith("#")) {
            const u = new URL(line.trim(), item.url).href;
            hidden.add(u);
            m.delete(u);
          }
        }
        tabHidden.set(tabId, hidden);
      } else if (!txt.includes("#EXT-X-ENDLIST")) {
        item.live = true;
      }
    } catch (e) { /* keep it anyway */ }
    if (item.live) return;                    // live broadcasts are not offered
  }
  m.set(item.url, item);
  while (m.size > 40) m.delete(m.keys().next().value);
  setCount(tabId);
  persist();
}

if (api.webRequest) {
  api.webRequest.onBeforeRequest.addListener((d) => {
    if (d.tabId >= 0) { tabMedia.delete(d.tabId); tabHidden.delete(d.tabId); setCount(d.tabId); persist(); }
  }, { urls: ["<all_urls>"], types: ["main_frame"] });

  api.webRequest.onResponseStarted.addListener((d) => {
    if (d.statusCode >= 400 || !/^https?:/i.test(d.url)) return;
    const li = linkedinVideo(d.url);
    let tabId = d.tabId;
    if (tabId < 0) {
      // Only LinkedIn's own worker traffic is kept without a tab; everything else needs one.
      if (!li || !linkedinPage(d.initiator || d.originUrl || d.documentUrl || "")) return;
      tabId = SHARED;
    }
    const ct = header(d.responseHeaders, "content-type").split(";")[0].trim().toLowerCase();
    let path = "";
    try { path = new URL(d.url).pathname.toLowerCase(); } catch (e) { return; }
    let kind = null;
    let size = 0;
    if (path.endsWith(".m3u8") || ct.includes("mpegurl")) kind = "hls";
    else if (path.endsWith(".mpd") || ct.includes("dash+xml")) kind = "dash";
    else if ((ct.startsWith("video/") || ct.startsWith("audio/") ||
              (li && (ct === "" || ct === "application/octet-stream" || ct === "binary/octet-stream" ||
                      path.endsWith(".mp4")))) &&
             ct !== "video/mp2t" && !SEGMENT.test(path)) {
      const cr = header(d.responseHeaders, "content-range");
      size = Number(cr.includes("/") ? cr.split("/").pop() : header(d.responseHeaders, "content-length")) || 0;
      // LinkedIn clips can be short, but tiny unranged pieces are stream fragments, not videos.
      if (li ? (size > 0 && size < 48 * 1024 && !cr) : size < (ct.startsWith("audio/") ? 300 * 1024 : 1024 * 1024)) return;
      kind = "file";
    }
    if (!kind) return;
    addMedia(tabId, { url: d.url, kind, mime: ct, size, time: Date.now() });
  }, { urls: ["<all_urls>"] }, ["responseHeaders"]);
}

if (api.tabs && api.tabs.onRemoved) {
  api.tabs.onRemoved.addListener((tabId) => { tabMedia.delete(tabId); tabHidden.delete(tabId); persist(); });
}

async function sendMedia(item, tab) {
  if (!(await ping(true))) { setBadge("off"); return false; }
  const page = (tab && tab.url) || "";
  try {
    return await post("/media", {
      url: item.url, kind: item.kind, mime: item.mime || "", referrer: page,
      pageTitle: (tab && tab.title) || "", cookies: await cookiesFor(item.url), userAgent: navigator.userAgent,
    });
  } catch (e) {
    setBadge("off");
    return false;
  }
}

// ---- 4. messages from the popup and the page button -----------------------------------------
function youtubeUrl(value) {
  try {
    const u = new URL(value);
    if (u.protocol !== "https:" || u.port || u.username || u.password) return null;
    let id;
    if (u.hostname === "youtu.be") id = u.pathname.slice(1);
    else if (["youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"].includes(u.hostname)) {
      if (u.pathname === "/watch" && u.searchParams.getAll("v").length === 1) id = u.searchParams.get("v");
      else id = /^\/(?:shorts|embed|live)\/([\w-]{11})\/?$/.exec(u.pathname)?.[1];
    }
    return /^[\w-]{11}$/.test(id || "") ? "https://www.youtube.com/watch?v=" + id : null;
  } catch { return null; }
}

async function youtubeRequest(msg, sender) {
  if (!sender.tab || sender.frameId !== 0) return { ok: false, error: "Use the button on the main YouTube video page." };
  // tabs.get reads the live URL; sender.tab may be an old snapshot after SPA navigation.
  let tab = await api.tabs.get(sender.tab.id);
  const url = msg.type === "youtube-cancel" ? youtubeUrl(msg.url) : youtubeUrl(tab.url);
  if (!url || url !== youtubeUrl(msg.url)) return { ok: false, error: "The video changed. Click Download this video again." };
  const info = await ping(true);
  if (!info) return { ok: false, error: "Download Craft is disconnected. Open the desktop app and try again." };
  if (!info.youtubeFormats) return { ok: false, error: "Update the Download Craft desktop app to use YouTube formats." };
  try {
    const request = async (path, body) => {
      const r = await fetch(APP + path, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
        signal: AbortSignal.timeout(10000),
      });
      const data = await r.json();
      if (!r.ok) throw new Error(data.error || "Desktop request failed");
      return data;
    };
    const paths = {"youtube-formats":"/youtube/formats", "youtube-download":"/youtube/download",
                   "youtube-result":"/youtube/result", "youtube-cancel":"/youtube/cancel"};
    const data = await request(paths[msg.type], {
      url, token: msg.token, choice: msg.choice, job: msg.job,
    });
    tab = await api.tabs.get(sender.tab.id);
    if (msg.type !== "youtube-cancel" && youtubeUrl(tab.url) !== url) {
      if (data.job) await request("/youtube/cancel", {url, job:data.job});
      return { ok: false, error: "The video changed. Click Download this video again." };
    }
    return data;
  } catch (e) {
    return { ok: false, error: e.name === "TimeoutError" ? "YouTube format lookup timed out. Try again." : "The desktop connection was lost. Open Download Craft and try again." };
  }
}

// Video sites the desktop app reads with its extractor (same list as content.js and the app's Sites.cs).
const SITES = [
  ["YouTube", ["youtube.com", "youtu.be"]], ["Instagram", ["instagram.com"]],
  ["Facebook", ["facebook.com", "fb.watch", "fb.com"]], ["X (Twitter)", ["x.com", "twitter.com"]],
  ["TikTok", ["tiktok.com"]], ["Vimeo", ["vimeo.com"]], ["Reddit", ["reddit.com", "redd.it"]],
  ["Dailymotion", ["dailymotion.com", "dai.ly"]], ["Twitch", ["twitch.tv"]], ["SoundCloud", ["soundcloud.com"]],
  ["Pinterest", ["pinterest.com", "pin.it"]], ["Tumblr", ["tumblr.com"]], ["Bilibili", ["bilibili.com", "bilibili.tv", "b23.tv"]],
  ["Streamable", ["streamable.com"]], ["Rumble", ["rumble.com"]], ["Bluesky", ["bsky.app"]], ["Kick", ["kick.com"]],
  ["VK", ["vk.com", "vkvideo.ru"]], ["OK.ru", ["ok.ru"]], ["Imgur", ["imgur.com"]], ["9GAG", ["9gag.com"]],
  ["Odysee", ["odysee.com"]], ["Mixcloud", ["mixcloud.com"]], ["Bandcamp", ["bandcamp.com"]], ["TED", ["ted.com"]],
  ["Loom", ["loom.com"]], ["RedGifs", ["redgifs.com"]],
];

function siteOf(value) {
  try {
    const h = new URL(value).hostname.toLowerCase().replace(/\.$/, "");
    for (const [name, domains] of SITES) for (const d of domains) if (h === d || h.endsWith("." + d)) return name;
  } catch { /* not an address */ }
  return null;
}

// A post or video address on a supported site other than YouTube (which keeps its own stricter path).
function siteUrl(value) {
  try {
    const u = new URL(value);
    const site = siteOf(value);
    if (u.protocol !== "https:" || u.port || u.username || u.password || !site || site === "YouTube" || u.pathname.length <= 1) return null;
    u.hash = "";
    return { site, url: u.href };
  } catch { return null; }
}

async function siteRequest(msg, sender) {
  if (!sender.tab) return { ok: false, error: "Use the button on the video's page." };
  const target = siteUrl(msg.url);
  if (!target) return { ok: false, error: "Open the post or video itself, then try again." };
  let tab = sender.tab;
  try { tab = await api.tabs.get(sender.tab.id); } catch (e) { /* keep the sender's copy */ }
  // Only the page (or its player frame) on that same site may ask for one of its videos.
  if (![sender.url, tab && tab.url].some((u) => siteOf(u || "") === target.site))
    return { ok: false, error: "The video changed. Click Download this video again." };
  const info = await ping(true);
  if (!info) return { ok: false, error: "Download Craft is disconnected. Open the desktop app and try again." };
  if (!info.siteFormats || !(info.sites || []).includes(target.site))
    return { ok: false, error: `Update the Download Craft desktop app to download videos from ${target.site}.` };
  const paths = {"site-formats":"/youtube/formats", "site-download":"/youtube/download",
                 "site-result":"/youtube/result", "site-cancel":"/youtube/cancel"};
  const body = { url: target.url, token: msg.token, choice: msg.choice, job: msg.job };
  // Signed-in sites (Instagram, Facebook, X...) only show many videos to their own visitors.
  if (msg.type === "site-formats") { body.cookies = await cookiesFor(target.url); body.userAgent = navigator.userAgent; }
  try {
    const r = await fetch(APP + paths[msg.type], {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
      signal: AbortSignal.timeout(10000),
    });
    const data = await r.json();
    if (!r.ok) throw new Error(data.error || "Desktop request failed");
    return data;
  } catch (e) {
    return { ok: false, error: e.name === "TimeoutError" ? `${target.site} format lookup timed out. Try again.`
                                                         : "The desktop connection was lost. Open Download Craft and try again." };
  }
}

function megaLink(url) {
  try {
    const u = new URL(url);
    return u.protocol === "https:" && /^(www\.)?mega\.(nz|co\.nz)$/.test(u.hostname) &&
      (/^\/file\/[\w-]{8}#[\w-]{43}$/.test(u.pathname + u.hash) || /^\/#![\w-]{8}![\w-]{43}$/.test(u.pathname + u.hash));
  } catch { return false; }
}

api.runtime.onMessage.addListener((msg, sender, reply) => {
  if (!msg) return false;
  if (["youtube-formats", "youtube-download", "youtube-result", "youtube-cancel"].includes(msg.type)) {
    youtubeRequest(msg, sender).then(reply, () => reply({ ok: false, error: "Cannot read the current tab. Refresh the page and try again." }));
    return true;
  }
  if (["site-formats", "site-download", "site-result", "site-cancel"].includes(msg.type)) {
    siteRequest(msg, sender).then(reply, () => reply({ ok: false, error: "Cannot read the current tab. Refresh the page and try again." }));
    return true;
  }
  if (msg.type === "mega-status" || msg.type === "mega-download") {
    (async () => {
      // Trust the actual sending page; never a URL supplied by another page/frame.
      const url = sender.tab && sender.tab.url;
      if (sender.frameId !== 0 || !megaLink(url)) { reply({ ok: false, enabled: false }); return; }
      const settings = await getSettings();
      const info = await ping(true);
      const enabled = settings.catchDownloads && !!info && info.megaFiles === true;
      if (msg.type === "mega-status") { reply({ enabled, minSizeKB: settings.minSizeKB }); return; }
      reply({ ok: enabled && await sendDownload(url, { source: "mega", pageTitle: sender.tab.title || "" }) });
    })().catch(() => reply({ ok: false, enabled: false }));
    return true;
  }
  if (msg.type === "status") {
    ping(true).then((i) => reply({ connected: !!i, version: i ? i.version : "" }));
    return true;
  }
  if (msg.type === "button-enabled") {
    ping(false).then((i) => reply({ show: !!i && i.videoButton !== false }));
    return true;
  }
  if (msg.type === "media-list" || msg.type === "media-download") {
    const tabId = msg.tabId ?? (sender.tab && sender.tab.id);
    (async () => {
      await restored;
      let tab = msg.tabId == null ? sender.tab : null;
      if (!tab && tabId != null) { try { tab = await api.tabs.get(tabId); } catch (e) { tab = null; } }
      const list = mediaList(tabId, tab && tab.url);
      if (msg.type === "media-list") { reply({ items: list }); return; }
      let item = list.find((i) => i.url === msg.url);
      if (!item && /^https?:/i.test(msg.url || "")) item = { url: msg.url, kind: mediaKind(msg.url), mime: "" };
      reply({ ok: item ? await sendMedia(item, tab) : false });
    })().catch(() => reply(msg.type === "media-list" ? { items: [] } : { ok: false }));
    return true;
  }
  return false;
});

ping(true);
