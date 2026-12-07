"""Builds the ready-to-load browser extension folders from extension/src:
extension/chromium (Chrome, Edge, Brave, Opera - Manifest V3) and extension/firefox (Manifest V2)."""
import json
import os
import shutil

from . import APP_VERSION, icons

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXT_DIR = os.path.join(APP_DIR, "extension")
SRC = os.path.join(EXT_DIR, "src")
EXT_VERSION = "1.3.0"   # 1.3.0: spots videos, 'Download this video' button (unchanged in app 1.4)
CONTENT = [{"matches": ["<all_urls>"], "js": ["content.js"], "all_frames": True, "run_at": "document_idle"}]
NAME = "Download Craft Integration"
DESC = "Hands downloads, links and videos to the Download Craft download manager for faster downloading."
ICONS = {"16": "icons/icon16.png", "32": "icons/icon32.png", "48": "icons/icon48.png", "128": "icons/icon128.png"}


def _manifest(browser):
    if browser == "chromium":
        return {
            "manifest_version": 3, "name": NAME, "version": EXT_VERSION, "description": DESC,
            "permissions": ["downloads", "contextMenus", "cookies", "storage", "scripting", "webRequest"],
            "host_permissions": ["<all_urls>"],
            "background": {"service_worker": "background.js"},
            "content_scripts": CONTENT,
            "action": {"default_title": "Download Craft", "default_popup": "popup.html", "default_icon": ICONS},
            "icons": ICONS,
        }
    return {
        "manifest_version": 2, "name": NAME, "version": EXT_VERSION, "description": DESC,
        "permissions": ["downloads", "contextMenus", "cookies", "storage", "tabs", "webRequest", "<all_urls>"],
        "background": {"scripts": ["background.js"]},
        "content_scripts": CONTENT,
        "browser_action": {"default_title": "Download Craft", "default_popup": "popup.html", "default_icon": ICONS},
        "icons": ICONS,
        "browser_specific_settings": {"gecko": {"id": "integration@downloadcraft.app", "strict_min_version": "109.0"}},
    }


def folder(browser):
    return os.path.join(EXT_DIR, browser)


def build(force=False):
    """(Re)write both folders. Returns {browser: path}."""
    out = {}
    pngs = None
    for browser in ("chromium", "firefox"):
        dst = folder(browser)
        stamp = os.path.join(dst, "manifest.json")
        if not force and os.path.exists(stamp):
            try:
                with open(stamp, encoding="utf-8") as f:
                    if json.load(f).get("version") == EXT_VERSION:
                        out[browser] = dst
                        continue
            except (OSError, ValueError):
                pass
        if pngs is None:
            pngs = {s: icons.render(icons.TOOLBAR["app_logo"], int(s)) for s in ICONS}
        os.makedirs(os.path.join(dst, "icons"), exist_ok=True)
        for name in ("background.js", "content.js", "popup.html", "popup.js"):
            shutil.copyfile(os.path.join(SRC, name), os.path.join(dst, name))
        for s, data in pngs.items():
            with open(os.path.join(dst, ICONS[s]), "wb") as f:
                f.write(data)
        with open(stamp, "w", encoding="utf-8") as f:
            json.dump(_manifest(browser), f, indent=2)
        out[browser] = dst
    return out


if __name__ == "__main__":
    print(build(force=True))
