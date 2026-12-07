"use strict";
const api = globalThis.browser ?? globalThis.chrome;

async function init() {
  const s = await api.storage.local.get({ catchDownloads: true, minSizeKB: 0 });
  const box = document.getElementById("catch");
  const min = document.getElementById("min");
  box.checked = s.catchDownloads;
  min.value = s.minSizeKB;
  box.addEventListener("change", () => api.storage.local.set({ catchDownloads: box.checked }));
  min.addEventListener("change", () => api.storage.local.set({ minSizeKB: Math.max(0, Number(min.value) || 0) }));

  const st = document.getElementById("status");
  const tx = document.getElementById("stext");
  try {
    const r = await api.runtime.sendMessage({ type: "status" });
    if (r && r.connected) {
      st.className = "status on";
      tx.textContent = "Connected to Download Craft " + r.version;
    } else {
      st.className = "status off";
      tx.textContent = "Download Craft is not running - open it first";
    }
  } catch (e) {
    st.className = "status off";
    tx.textContent = "Download Craft is not running - open it first";
  }

  const box2 = document.getElementById("media");
  try {
    const [tab] = await api.tabs.query({ active: true, currentWindow: true });
    const r = await api.runtime.sendMessage({ type: "media-list", tabId: tab.id });
    const items = (r && r.items) || [];
    box2.innerHTML = "";
    if (!items.length) {
      box2.innerHTML = '<span class="none">None found yet. Start playing the video, then open this again.</span>';
    }
    for (const it of items) {
      const b = document.createElement("button");
      b.textContent = "⬇  " + it.label;
      b.title = it.url;
      b.addEventListener("click", async () => {
        const res = await api.runtime.sendMessage({ type: "media-download", tabId: tab.id, url: it.url });
        b.textContent = res && res.ok ? "✔  Sent to Download Craft" : "✖  Download Craft is not running";
        if (res && res.ok) setTimeout(() => window.close(), 700);
      });
      box2.appendChild(b);
    }
  } catch (e) {
    box2.innerHTML = '<span class="none">Not available on this page.</span>';
  }
}
init();
