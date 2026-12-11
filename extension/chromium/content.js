// Download Craft: a "Download this video" button on videos while they play or under the mouse.
(() => {
  "use strict";
  if (window.__downloadCraftButton) return;
  window.__downloadCraftButton = true;
  const api = globalThis.browser ?? globalThis.chrome;
  let host = null, root = null, btn = null, menu = null, current = null, hideTimer = null, enabled = null;
  let lookup = 0, page = location.href, finding = false, lookupJob = null;
  let lookupStatus = "Finding available formats…", lookupName = "YouTube";
  function cancelLookup() {
    if (lookupJob) { void ask({type:lookupJob.kind + "-cancel", url:lookupJob.url, job:lookupJob.job}); lookupJob = null; }
  }
  function stopLookup() { lookup++; finding = false; cancelLookup(); }
  function youtubePage() {
    return /^(www\.|m\.|music\.)?youtube\.com$/.test(location.hostname) || location.hostname === "youtu.be";
  }
  // Video sites the desktop app reads with its extractor (same list as background.js and the app).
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
  function siteOf(hostname) {
    const h = (hostname || "").toLowerCase().replace(/\.$/, "");
    for (const [name, domains] of SITES) for (const d of domains) if (h === d || h.endsWith("." + d)) return name;
    return null;
  }
  const videoSite = youtubePage() ? null : siteOf(location.hostname);
  // Links that open one post or video, used to find the clicked video's own page in a feed.
  const PERMALINK = [/\/status\/\d+/, /\/(?:p|reel|reels|tv)\/[\w-]{5,}/, /\/(?:videos?|reel|watch)\/|[?&]v=\d|story_fbid=|\/posts\/|\/share\/[vr]\//,
    /\/@[\w.-]+\/video\/\d+/, /\/comments\/\w+/, /\/pin\/\d+/, /\/post\/\w+/, /\/video\/[\w-]+/];
  const POST = "article, [role=article], shreddit-post, [data-testid=tweet], [data-e2e=recommend-list-item-container], [data-e2e=user-post-item]";
  function permalink(href) {
    try {
      const u = new URL(href, location.href);
      if (u.protocol !== "https:" || siteOf(u.hostname) !== videoSite || !PERMALINK.some(r => r.test(u.pathname + u.search))) return null;
      u.hash = "";
      return u.href;
    } catch { return null; }
  }
  // The page of the clicked video: its post's own link in a feed, otherwise this page.
  function postUrl(video) {
    // RedGifs names each clip in its media addresses (media.redgifs.com/Name-mobile.mp4,
    // api.redgifs.com/v2/gifs/name/sd.m3u8); its watch page is what the app can read.
    if (videoSite === "RedGifs" && video) {
      for (const src of [video.currentSrc, video.src, video.poster, video.getAttribute?.("poster")]) {
        const m = /^https:\/\/(?:media|thumbs\d*|api)\.redgifs\.com\/(?:v2\/gifs\/)?([A-Za-z]{6,})(?=[-./?]|$)/.exec(src || "");
        if (m) return "https://www.redgifs.com/watch/" + m[1].toLowerCase();
      }
    }
    let el = video;
    for (let depth = 0; el && depth < 30; depth++) {
      const own = el.getAttribute?.("permalink") || el.getAttribute?.("content-href");
      if (own && permalink(own)) return permalink(own);
      if (el.matches?.(POST)) {
        const links = Array.from(el.querySelectorAll?.("a[href]") || []);
        // The time stamp links to the post itself (X, Bluesky, Tumblr); other links may be quotes or profiles.
        const ordered = links.filter(a => a.querySelector?.("time")).concat(links);
        for (const a of ordered) { const u = permalink(a.getAttribute("href")); if (u) return u; }
      }
      el = el.parentElement || el.getRootNode?.()?.host || null;
    }
    return location.href;
  }
  function notice(text) {
    menu.innerHTML = "";
    const n = document.createElement("span"); n.className = "n"; n.textContent = text;
    menu.appendChild(n); menu.style.display = "block"; clearTimeout(hideTimer);
  }
  function menuAction(label, action) {
    const a = document.createElement("button"); a.className = "i"; a.textContent = label;
    a.addEventListener("click", (e) => { e.stopPropagation(); e.preventDefault(); action(e); });
    menu.appendChild(a);
  }
  function retryNotice(text) { notice(text); menuAction("Try again", onClick); }
  function showLookup() {
    notice(lookupStatus);
    menuAction("Cancel", () => { stopLookup(); retryNotice(lookupName + " lookup cancelled."); });
    menuAction("Try again", (e) => { stopLookup(); void onClick(e); });
  }
  function navigated() {
    if (page === location.href) return;
    page = location.href; lookup++; finding = false; dismissed = new WeakSet(); cancelLookup();
    if (menu) { menu.innerHTML = ""; menu.style.display = "none"; }
  }
  // YouTube reuses the same video element. Invalidate menus and in-flight results on SPA changes.
  document.addEventListener("yt-navigate-start", () => { lookup++; finding = false; cancelLookup(); if (menu) menu.style.display = "none"; });
  document.addEventListener("yt-navigate-finish", navigated);
  addEventListener("popstate", navigated);
  setInterval(navigated, 500);
  addEventListener("pagehide", cancelLookup);

  function ask(msg) {
    return new Promise((res) => {
      // A lost extension callback must never leave the button permanently busy.
      let expired = false;
      const timer = setTimeout(() => { expired = true; res(null); }, 15000);
      const done = r => {
        clearTimeout(timer);
        if (expired && /-formats$/.test(msg.type) && r?.pending)
          void ask({type:msg.type.replace(/-formats$/, "-cancel"), url:msg.url, job:r.job});
        res(r);
      };
      try {
        if (globalThis.browser) {                       // Firefox: promises
          globalThis.browser.runtime.sendMessage(msg).then(done, () => done(null));
        } else {                                        // Chrome / Edge: callback
          chrome.runtime.sendMessage(msg, (r) => { void chrome.runtime.lastError; done(r); });
        }
      } catch (e) { done(null); }
    });
  }

  async function isEnabled() {
    if (enabled === null) {
      const r = await ask({ type: "button-enabled" });
      enabled = !!(r && r.show);
      setTimeout(() => { enabled = null; }, 30000);
    }
    return enabled;
  }

  function build() {
    if (host) return;
    host = document.createElement("div");
    host.style.cssText = "position:fixed;z-index:2147483647;top:0;left:0;display:none;";
    root = host.attachShadow({ mode: "closed" });
    root.innerHTML = `<style>
      .b{all:initial;display:flex;align-items:center;gap:6px;cursor:pointer;font:600 12px "Segoe UI",system-ui,sans-serif;
         color:#fff;background:linear-gradient(#3d93f5,#155bc4);border:1px solid #0d3f86;border-radius:14px;
         padding:5px 12px 5px 8px;box-shadow:0 2px 6px rgba(0,0,0,.35);user-select:none;white-space:nowrap}
      .b:hover{background:linear-gradient(#56a4ff,#1a66d6)}
      .x{all:initial;cursor:pointer;color:#fff;font:700 11px "Segoe UI",sans-serif;margin-left:4px;opacity:.75}
      .m{all:initial;display:none;position:absolute;top:32px;right:0;min-width:260px;background:#fff;color:#1b2533;
         border:1px solid #a9b6c8;border-radius:6px;box-shadow:0 4px 14px rgba(0,0,0,.3);font:12px "Segoe UI",sans-serif;
         padding:4px 0}
      .i{display:block;padding:7px 12px;cursor:pointer;white-space:nowrap}
      button.i{background:none;border:0;width:100%;text-align:left;color:inherit;font:inherit}
      .i:hover{background:#e1eefc}
      .n{display:block;padding:8px 12px;color:#5a6678;white-space:normal;max-width:280px}
    </style>
    <div style="position:relative">
      <div class="b" id="b"><svg width="16" height="16" viewBox="0 0 16 16"><rect x="1" y="1" width="14" height="14" rx="3"
        fill="#fff" opacity=".25"/><path d="M6.5 3h3v4.5H12L8 11.5 4 7.5h2.5z" fill="#fff"/><rect x="3.5" y="12.5" width="9" height="1.6"
        rx=".8" fill="#7fe07a"/></svg>Download this video<span class="x" id="x" title="Hide">&#x2715;</span></div>
      <div class="m" id="m"></div>
    </div>`;
    btn = root.getElementById("b");
    menu = root.getElementById("m");
    btn.addEventListener("click", onClick);
    root.getElementById("x").addEventListener("click", (e) => { e.stopPropagation(); hide(true); });
    (document.fullscreenElement || document.documentElement).appendChild(host);
  }

  let dismissed = new WeakSet();
  function hide(forGood) {
    if (forGood) stopLookup();
    if (!host) return;
    host.style.display = "none";
    menu.style.display = "none";
    if (forGood && current) dismissed.add(current);
  }

  function place() {
    if (!current || !current.isConnected || dismissed.has(current)) { hide(); return; }
    const r = current.getBoundingClientRect();
    if (r.width < 200 || r.height < 110 || r.bottom < 30 || r.top > innerHeight - 30) { hide(); return; }
    build();
    host.style.display = "block";
    const w = host.offsetWidth || 170;
    host.style.left = Math.max(4, Math.min(innerWidth - w - 8, r.right - w - 10)) + "px";
    host.style.top = Math.max(4, r.top + 10) + "px";
  }

  function poke(video) {
    current = video;
    isEnabled().then((on) => {
      if (!on) return;
      place();
      clearTimeout(hideTimer);
      hideTimer = setTimeout(() => { if (menu && menu.style.display !== "block") hide(); }, 4000);
    });
  }

  // Players such as Reddit's draw their <video> inside a web component's shadow root, which the page's
  // own hit test reports only as the component. Look inside open shadow roots too.
  function videoAt(x, y, root = document, depth = 0) {
    for (const el of root.elementsFromPoint(x, y)) {
      if (el instanceof HTMLVideoElement) return el;
      if (depth < 4 && el.shadowRoot && el.shadowRoot !== root && typeof el.shadowRoot.elementsFromPoint === "function") {
        const inner = videoAt(x, y, el.shadowRoot, depth + 1);
        if (inner) return inner;
      }
    }
    return null;
  }

  // Reddit's player element lists what it plays: `src` (the v.redd.it stream, picture and sound) and
  // `packaged-media-json` (ready MP4 files). GIF posts play a plain MP4. Offering these directly avoids
  // waiting for the slower format lookup.
  function redditMedia(video) {
    const items = [];
    const add = (url, kind, label, height = 0) => {
      try {
        const u = new URL(url, location.href);
        if (u.protocol !== "https:" || !/(^|\.)(redd\.it|redditmedia\.com)$/.test(u.hostname) || items.some(i => i.url === u.href)) return;
        items.push({url: u.href, kind, label, height});
      } catch { /* not an address */ }
    };
    const walk = (node, depth = 0) => {
      if (!node || typeof node !== "object" || depth > 8) return;
      if (typeof node.url === "string" && /packaged-media\.redd\.it|v\.redd\.it/.test(node.url)) {
        const h = Number(node.dimensions?.height || node.height || 0);
        add(node.url, "file", "MP4 video with sound" + (h ? ` ${h}p` : ""), h);
      }
      for (const value of Object.values(node)) walk(value, depth + 1);
    };
    let el = video;
    for (let depth = 0; el && depth < 10; depth++) {
      const packaged = el.getAttribute?.("packaged-media-json");
      if (packaged) { try { walk(JSON.parse(packaged)); } catch { /* not JSON */ } }
      const src = el.getAttribute?.("src");
      if (src && /\.m3u8(?:[?#]|$)/i.test(src)) add(src, "hls", "Video stream with sound - choose the quality");
      if (el.matches?.("shreddit-post, article")) break;
      el = el.parentElement || el.getRootNode?.()?.host || null;
    }
    for (const s of [video?.currentSrc, video?.src]) {
      if (/^https:/i.test(s || "") && !/\.(m3u8|mpd)(?:[?#]|$)/i.test(s)) add(s, "file", "This video file (GIF or clip)");
    }
    const files = items.filter(i => i.kind === "file").sort((a, b) => b.height - a.height);
    return items.filter(i => i.kind === "hls").concat(files);
  }

  function quickMenu(items, video) {
    const page = location.href;
    menu.innerHTML = "";
    for (const it of items) {
      const a = document.createElement("span"); a.className = "i"; a.textContent = it.label;
      a.addEventListener("click", (ev) => {
        ev.stopPropagation();
        if (current !== video || location.href !== page) { notice("The video changed. Click Download this video again."); return; }
        send(it);
      });
      menu.appendChild(a);
    }
    menuAction("More formats and MP3 audio…", async () => {
      const error = await formatLookup("site", videoSite, postUrl(video));
      if (error) retryNotice(error);
    });
    menu.style.display = "block";
    clearTimeout(hideTimer);
  }

  // LinkedIn video addresses: https://dms.licdn.com/playlist/vid/v2/<asset>/mp4-720p-30fp-crf28/0/<time>?e=..
  const linkedinSite = /(^|\.)linkedin\.com$/.test(location.hostname);
  function linkedinVideo(url) {
    try {
      const u = new URL(url);
      return u.protocol === "https:" && /(^|\.)licdn\.com$/.test(u.hostname) &&
        /\/(?:playlist\/vid|vid|video|videos)\//i.test(u.pathname) && !/\/image\//i.test(u.pathname) &&
        !/\.(ts|m4s|m4f|aac|cmfv|cmfa|vtt|webvtt|key|m4a?seg|jpe?g|png|webp|gif|avif|svg)$/i.test(u.pathname);
    } catch { return false; }
  }
  function qualityOf(url) {
    try { const m = /(?:^|[\/_-])(\d{3,4})p(?:[\/_-]|$)/i.exec(new URL(url).pathname); return m ? Number(m[1]) : 0; }
    catch { return 0; }
  }
  // Players that stream through MediaSource show a blob: address, so remember LinkedIn media requests
  // as they happen. The page's own timing list stops growing after 250 entries; an observer does not.
  const seenLinkedin = [];
  function noteResource(name) {
    if (!linkedinVideo(name) || seenLinkedin.includes(name)) return;
    seenLinkedin.push(name);
    if (seenLinkedin.length > 200) seenLinkedin.shift();
  }
  if (linkedinSite) {
    try {
      for (const e of globalThis.performance?.getEntriesByType("resource") || []) noteResource(e.name);
      if (typeof PerformanceObserver === "function") {
        new PerformanceObserver(list => { for (const e of list.getEntries()) noteResource(e.name); })
          .observe({type: "resource", buffered: true});
      }
    } catch { /* timing not available */ }
  }

  // LinkedIn lists the qualities of a post's video in a data-sources attribute on the player.
  function declaredSources(video) {
    const found = [];
    let el = video;
    for (let depth = 0; el && depth < 6; depth++, el = el.parentElement) {
      const raw = el.getAttribute?.("data-sources");
      if (!raw) continue;
      try {
        const list = JSON.parse(raw);
        for (const s of Array.isArray(list) ? list : [list]) {
          const src = typeof s === "string" ? s : s && (s.src || s.url);
          if (src) found.push(new URL(src, location.href).href);
        }
      } catch { /* not JSON */ }
      break;
    }
    return found;
  }

  function videoSources(video) {
    if (!video) return [];
    let sources = [video.currentSrc, video.src,
      ...Array.from(video.querySelectorAll?.("source[src]") || [], s => s.src)];
    if (linkedinSite) sources = sources.concat(declaredSources(video));
    sources = [...new Set(sources.filter(s => /^https?:/i.test(s || "")))];
    // Best quality first when the player declares several.
    return sources.sort((a, b) => qualityOf(b) - qualityOf(a));
  }

  function sourceItem(url) {
    const path = new URL(url).pathname.toLowerCase();
    const kind = path.endsWith(".m3u8") ? "hls" : path.endsWith(".mpd") ? "dash" : "file";
    const q = qualityOf(url);
    return {url, kind, label: kind === "file" ? "This video file" + (q ? ` (${q}p)` : "")
                                              : "This video stream - choose the quality"};
  }

  // Video and cover share LinkedIn's asset id (…/image/v2/<asset>/videocover… and …/vid/v2/<asset>/…).
  function posterAsset(video) {
    try {
      const poster = video.poster || video.getAttribute?.("poster") || "";
      return new URL(poster, location.href).pathname.split("/")
        .filter(p => /^[\w-]{12,}$/.test(p) && /\d/.test(p) && /[A-Za-z]/.test(p));
    } catch { return []; }
  }

  async function onClick(e) {
    e.stopPropagation();
    e.preventDefault();
    navigated();
    if (youtubePage()) { await formatLookup("youtube", "YouTube", location.href); return; }
    let failed = null;
    if (videoSite === "Reddit" && current) {
      const quick = redditMedia(current);
      if (quick.length) { quickMenu(quick, current); return; }
    }
    if (videoSite) {
      failed = await formatLookup("site", videoSite, postUrl(current));
      if (!failed) return;
    }
    await mediaMenu(failed);
  }

  // Ask the desktop app for this video's qualities (YouTube and other supported sites), then queue the choice.
  // Returns an error text when a site lookup failed, so the caller can still offer media seen on the page.
  async function formatLookup(kind, name, url) {
    if (finding) { showLookup(); return null; }
    finding = true;
    const request = ++lookup, page = location.href;
    lookupStatus = "Finding available formats…"; lookupName = name;
    showLookup();
    try {
      let r = await ask({ type: kind + "-formats", url });
      let pendingJob = null;
      const deadline = Date.now() + 500000;
      // Each message/HTTP response is short, avoiding Chromium service-worker lifetime limits.
      while (r?.pending && request === lookup && location.href === page && Date.now() < deadline) {
        lookupJob = pendingJob = {kind, url, job:r.job, request};
        lookupStatus = r.status || "Finding available formats…";
        if (menu.style.display === "block") showLookup();
        await new Promise(resolve => setTimeout(resolve, 750));
        if (request !== lookup || location.href !== page) break;
        r = await ask({type:kind + "-result", url, job:pendingJob.job});
      }
      if (r?.pending) {
        void ask({type:kind + "-cancel", url, job:r.job});
        if (request === lookup && location.href === page) retryNotice(name + " format lookup timed out.");
      }
      if (lookupJob?.request === request) lookupJob = null;
      if (request !== lookup || location.href !== page) return null;
      finding = false;
      if (r?.pending) return null;
      if (!r?.ok) {
        if (pendingJob) void ask({type:kind + "-cancel", url, job:pendingJob.job});
        const error = r?.error || "Download Craft is disconnected. Open the desktop app and try again.";
        if (kind !== "youtube") return error;
        retryNotice(error); return null;
      }
      if (!r.items?.length) {
        if (kind !== "youtube") return "No downloadable formats were returned for this video.";
        retryNotice("No downloadable formats were returned for this video."); return null;
      }
      menu.innerHTML = "";
      for (const item of r.items || []) {
        const a = document.createElement("span"); a.className = "i"; a.textContent = item.label;
        a.addEventListener("click", async (ev) => {
          ev.stopPropagation();
          if (location.href !== page || request !== lookup) { notice("The video changed. Click Download this video again."); return; }
          notice("Adding to Download Craft…");
          const sent = await ask({ type: kind + "-download", url: r.url, token: r.token, choice: item.id });
          if (request !== lookup || location.href !== page) return;
          notice(sent?.ok ? "Added to Download Craft queue." : sent?.error || "The desktop connection was lost. Try again.");
        });
        menu.appendChild(a);
      }
      menu.style.display = "block";
    } catch {
      if (request === lookup && location.href === page) {
        cancelLookup(); retryNotice("Could not load video formats. Please try again.");
      }
    } finally { if (request === lookup) finding = false; }
    return null;
  }

  // Video files and streams the browser saw on this page. `note` explains a failed site lookup first.
  async function mediaMenu(note) {
    const video = current, url = location.href;
    const sources = videoSources(video);
    const r = await ask({ type: "media-list" });
    // Feed navigation and autoplay can change the selected video during a reply.
    if (current !== video || location.href !== url || videoSources(video).join() !== sources.join()) return;
    let items = (r && r.items) || [];
    if (note && !items.length && !sources.length) { retryNotice(note); return; }
    // Prefer the clicked player's sources, rather than every video preloaded in a feed.
    if (sources.length) items = sources.map(src => items.find(i => i.url === src) || sourceItem(src));
    if (linkedinSite && !sources.length) {
      // Include media loaded before the extension worker started observing traffic.
      for (const e of globalThis.performance?.getEntriesByType("resource") || []) noteResource(e.name);
      for (const name of seenLinkedin) if (!items.some(i => i.url === name)) items.push(sourceItem(name));
      items = items.filter(i => {
        try { return /(^|\.)licdn\.com$/.test(new URL(i.url).hostname); } catch { return false; }
      }).slice(-40);
      // A feed preloads many videos: keep the ones that belong to the clicked player when we can tell.
      const asset = posterAsset(video);
      const mine = items.filter(i => asset.some(a => i.url.includes(a)));
      if (mine.length) items = mine;
    }
    if (items.length === 1 && !note) { send(items[0]); return; }
    menu.innerHTML = "";
    if (note) {
      const n = document.createElement("span"); n.className = "n";
      n.textContent = note + " Video files found on this page:"; menu.appendChild(n);
    }
    if (!items.length) {
      const n = document.createElement("span");
      n.className = "n";
      n.textContent = "No downloadable video found yet. Play the video for a few seconds and try again. " +
                      "Protected videos can't be downloaded.";
      menu.appendChild(n);
    }
    for (const it of items) {
      const a = document.createElement("span");
      a.className = "i";
      a.textContent = items.length > 1 ? `${items.indexOf(it) + 1}. ${it.label}` : it.label;
      a.addEventListener("click", (ev) => {
        ev.stopPropagation();
        if (current !== video || location.href !== url || videoSources(video).join() !== sources.join()) {
          notice("The video changed. Click Download this video again."); return;
        }
        send(it);
      });
      menu.appendChild(a);
    }
    menu.style.display = "block";
    clearTimeout(hideTimer);
  }

  async function send(item) {
    menu.style.display = "none";
    const r = await ask({ type: "media-download", url: item.url });
    btn.firstChild.nextSibling.textContent = r && r.ok ? "Sent to Download Craft" : "Download Craft is not running";
    setTimeout(() => { if (btn) btn.firstChild.nextSibling.textContent = "Download this video"; hide(); }, 2500);
  }

  document.addEventListener("play", (e) => { if (e.target instanceof HTMLVideoElement) poke(e.target); }, true);
  document.addEventListener("mousemove", (e) => {
    if (host && e.composedPath().includes(host)) { clearTimeout(hideTimer); return; }
    const v = videoAt(e.clientX, e.clientY);
    if (v) poke(v);
  }, { passive: true, capture: true });
  addEventListener("scroll", () => { if (host && host.style.display === "block") place(); }, { passive: true, capture: true });
  addEventListener("resize", () => { if (host && host.style.display === "block") place(); }, { passive: true });
  document.addEventListener("fullscreenchange", () => {
    if (host) { (document.fullscreenElement || document.documentElement).appendChild(host); place(); }
  });
  document.addEventListener("click", (e) => {
    if (menu && !e.composedPath().includes(host)) {
      if (finding) stopLookup();
      menu.style.display = "none";
    }
  }, true);
})();
