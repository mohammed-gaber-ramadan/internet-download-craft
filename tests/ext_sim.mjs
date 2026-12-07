// Runs the real extension background script with a fake browser around it.
// Used by tests/bridge_test.py (the bridge must be listening on 127.0.0.1:47614).
//   node ext_sim.mjs chrome    -> Chrome/Edge (downloads.onDeterminingFilename)
//   node ext_sim.mjs firefox   -> Firefox (downloads.onCreated only)
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";
import vm from "node:vm";

const mode = process.argv[2] || "chrome";
const here = path.dirname(fileURLToPath(import.meta.url));
const port = process.env.DCRAFT_TEST_PORT || "47614";
const src = readFileSync(path.join(here, "..", "extension", "src", "background.js"), "utf8")
  .replace("http://127.0.0.1:47614", "http://127.0.0.1:" + port);
const calls = [];
const listeners = {};
const ev = (name) => ({ addListener: (fn) => { listeners[name] = fn; } });
const downloads = new Map();
const settle = (ms = 400) => new Promise((r) => setTimeout(r, ms));

const dl = {
  onCreated: ev("onCreated"),
  cancel: async (id) => { calls.push(["cancel", id]); },
  search: async ({ id }) => [{ id, state: downloads.get(id) || "interrupted" }],
  erase: async ({ id }) => { calls.push(["erase", id]); },
  download: async ({ url }) => { calls.push(["browser-download", url]); },
};
if (mode === "chrome") dl.onDeterminingFilename = ev("determining");

const session = {};
const chrome = {
  storage: { local: { get: async (d) => d, set: async () => {} },
             session: { get: async (d) => Object.assign({}, d, session), set: async (o) => Object.assign(session, o) } },
  webRequest: { onBeforeRequest: ev("beforeRequest"), onResponseStarted: ev("responseStarted") },
  tabs: { onRemoved: ev("tabRemoved"), get: async (id) => ({ id, url: "https://videos.example.com/watch?v=1",
                                                              title: "Nature film" }) },
  action: { setBadgeText: (o) => calls.push(["badge", o.text]), setBadgeBackgroundColor: () => {} },
  cookies: { getAll: async () => [{ name: "session", value: "abc123" }, { name: "lang", value: "en" }] },
  downloads: dl,
  contextMenus: { removeAll: async () => {}, create: (o) => calls.push(["menu", o.id]), onClicked: ev("menuClick") },
  runtime: { onInstalled: ev("installed"), onStartup: ev("startup"), onMessage: ev("message") },
  scripting: { executeScript: async () => [{ result: [
    "https://example.com/a.zip", "https://example.com/about.html", "https://example.com/b.mp4"] }] },
};
const sandbox = { chrome, fetch, AbortSignal, navigator: { userAgent: "Mozilla/5.0 Chrome/131.0 SimTest" }, console, URL,
                  setTimeout, clearTimeout, Date, Set, Map, Promise, JSON, Array, Object };
sandbox.globalThis = sandbox;
vm.runInNewContext(src, sandbox);
await listeners.installed();

const items = [
  { id: 1, url: "https://example.com/files/setup.zip", mime: "application/zip",
    referrer: "https://example.com/downloads", filename: mode === "chrome" ? "setup.zip" : "", totalBytes: 5e6 },
  { id: 2, url: "https://example.com/page.html", mime: "text/html", referrer: "", filename: "", totalBytes: 2000 },
  // address without a file name: Chrome already knows the real name at this point
  { id: 4, url: "https://example.com/get?id=9", mime: "", referrer: "https://example.com/reports",
    filename: mode === "chrome" ? "C:\\Users\\me\\Downloads\\annual-report.pdf" : "", totalBytes: 0 },
];
const suggested = [];
if (mode === "chrome") {
  for (const it of items) {
    const ret = listeners.determining(it, () => suggested.push(it.id));
    calls.push(["determining-returned", it.id, ret]);
  }
  await settle();
} else {
  for (const it of items) await listeners.onCreated(it);
  downloads.set(3, "complete");
  await listeners.onCreated({ id: 3, url: "https://example.com/tiny.zip", mime: "application/zip",
                              referrer: "", filename: "", totalBytes: 10 });
}
await listeners.menuClick({ menuItemId: "dc-link", linkUrl: "https://example.com/video.mp4" },
                          { id: 7, url: "https://example.com/watch", title: "Watch page" });
await listeners.menuClick({ menuItemId: "dc-all" }, { id: 7, url: "https://example.com/list", title: "List" });
const status = await new Promise((res) => { listeners.message({ type: "status" }, null, res); });

// ---- videos on a page (needs the local test server given as the 3rd argument) ----
const base = process.argv[3];
let video = null;
if (base) {
  const ask = (msg, sender) => new Promise((res) => { listeners.message(msg, sender || {}, res); });
  const resp = (url, ct, extra) => listeners.responseStarted({ tabId: 7, url, statusCode: 200,
    responseHeaders: [{ name: "Content-Type", value: ct }].concat(extra || []) });
  resp(base + "/v/master.m3u8", "application/vnd.apple.mpegurl");
  await settle(300);
  resp(base + "/v/hi.m3u8", "application/vnd.apple.mpegurl");
  resp(base + "/v/seg1.ts", "video/mp2t", [{ name: "Content-Length", value: "900000" }]);
  resp(base + "/v/clip.mp4", "video/mp4", [{ name: "Content-Range", value: "bytes 0-1023/5242880" }]);
  resp(base + "/v/tiny.mp4", "video/mp4", [{ name: "Content-Length", value: "300000" }]);
  await settle(300);
  const list = (await ask({ type: "media-list" }, { tab: { id: 7 } })).items;
  const enabled = await ask({ type: "button-enabled" });
  const sent = await ask({ type: "media-download", url: base + "/v/master.m3u8", tabId: 7 });
  listeners.beforeRequest({ tabId: 7, type: "main_frame", url: "https://videos.example.com/next" });
  const after = (await ask({ type: "media-list", tabId: 7 })).items;
  video = { list: list.map((i) => [i.kind, i.label, !!i.master]), enabled, sent, after: after.length,
            badge: calls.filter((c) => c[0] === "badge").map((c) => c[1]) };
}
console.log(JSON.stringify({ mode, calls, suggested, status, usedOnCreated: !!listeners.onCreated, video }));
