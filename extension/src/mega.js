// Capture the public file's Download action BEFORE MEGA starts decrypting to a browser file.
// A browser blob is local to its tab and cannot be downloaded by a desktop HTTP client.
(() => {
  "use strict";
  if (window.top !== window || window.__downloadCraftMega) return;
  window.__downloadCraftMega = true;
  const api = globalThis.browser ?? globalThis.chrome;
  let enabled = false, busy = false, bypass = null, minSizeKB = 0;
  function ask(message) {
    return new Promise((resolve) => {
      try {
        if (globalThis.browser) api.runtime.sendMessage(message).then(resolve, () => resolve(null));
        else api.runtime.sendMessage(message, (r) => { void api.runtime.lastError; resolve(r); });
      } catch { resolve(null); }
    });
  }
  async function refresh() {
    const r = await ask({ type: "mega-status" });
    enabled = !!(r && r.enabled);
    minSizeKB = (r && r.minSizeKB) || 0;
  }
  function notice(text) {
    let box = document.getElementById("download-craft-mega-notice");
    if (!box) {
      box = document.createElement("div");
      box.id = "download-craft-mega-notice";
      box.setAttribute("role", "status");
      box.style.cssText = "position:fixed;bottom:24px;left:24px;z-index:2147483647;padding:16px;max-width:420px;border-radius:8px;background:#163e60;color:white;font:14px system-ui;box-shadow:0 2px 12px #0005";
      document.documentElement.appendChild(box);
    }
    box.textContent = text;
    setTimeout(() => box.remove(), 8000);
  }
  window.addEventListener("click", async (event) => {
    if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    const el = event.target && event.target.closest && event.target.closest(
      ".download-file, .js-download, .js-standard-download, .download.button, .download.big-button, button, a, [role='button']");
    if (!el || el.disabled || el.getAttribute("aria-disabled") === "true" || el.closest(".disabled")) return;
    // Scope textual fallbacks to the public-file panel; never intercept Save to MEGA/account actions.
    const label = (el.textContent || el.getAttribute("aria-label") || "").trim().replace(/\s+/g, " ");
    const known = el.matches(".download-file, .js-standard-download");
    const publicPanel = el.closest(".download-page, .dl-widget-container, .mega-overlay-view");
    if (!known && !(publicPanel && /^(Download|Download file|Download in browser|تنزيل|تحميل|تنزيل الملف|تحميل الملف)$/i.test(label))) return;
    if (bypass === el) { bypass = null; return; }
    // Leave offline/disabled integration and minimum-size filtering in the browser with
    // its original user gesture (the file picker depends on that gesture).
    if (!enabled || minSizeKB > 0) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    if (busy) return;
    busy = true;
    const r = await ask({ type: "mega-download" });
    busy = false;
    if (r && r.ok) notice("Sent to Download Craft. Choose where to save in the app.");
    else {
      enabled = false;
      bypass = el;
      notice("Download Craft could not accept this file. Click Download again to use your browser, or open the app and retry.");
    }
  }, true);
  refresh();
  setInterval(refresh, 5000);
  window.addEventListener("hashchange", refresh);
})();
