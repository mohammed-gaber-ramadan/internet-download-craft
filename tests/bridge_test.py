"""Version 1.2: the browser bridge, its safety checks, cookies, and the real extension code (in Node).

Run:  python tests/bridge_test.py
"""
import hashlib
import http.client
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from dlcraft import engine  # noqa: E402
from dlcraft.bridge import BridgeServer  # noqa: E402

got = []
fails = 0


def check(name, cond, extra=""):
    global fails
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra and not cond else ""))
    fails += 0 if cond else 1


PORT = 47699          # a private test port, so a running Download Craft is never disturbed
os.environ["DCRAFT_TEST_PORT"] = str(PORT)


def req(method, path, body=None, headers=None, port=PORT):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    h = {"Content-Type": "application/json"}
    h.update(headers or {})
    c.request(method, path, body=json.dumps(body) if body is not None else None, headers=h)
    r = c.getresponse()
    data = r.read()
    return r.status, dict(r.getheaders()), data


br = BridgeServer(lambda kind, data: got.append((kind, data)), port=PORT)
if not br.start():
    print(f"test port {PORT} busy")
    sys.exit(1)

# ---- safety ------------------------------------------------------------------------------
st, h, d = req("GET", "/ping")
check("ping answers", st == 200 and json.loads(d)["app"] == "Download Craft")
st, h, d = req("GET", "/ping", headers={"Origin": "chrome-extension://abcdef"})
check("extension origin allowed + CORS header", st == 200 and h.get("Access-Control-Allow-Origin") == "chrome-extension://abcdef")
st, *_ = req("POST", "/download", {"url": "https://x.example/a.zip"}, {"Origin": "https://evil.example"})
check("web page origin refused", st == 403)
st, *_ = req("POST", "/download", {"url": "https://x.example/a.zip"}, {"Origin": "null"})
check("sandboxed page refused", st == 403)
st, *_ = req("POST", "/download", {"url": "https://x.example/a.zip"}, {"Host": f"evil.example:{PORT}"})
check("wrong Host (DNS rebinding) refused", st == 403)
st, *_ = req("POST", "/download", {"url": "https://x.example/a.zip"}, {"Content-Type": "text/plain"})
check("non-JSON refused", st == 415)
st, *_ = req("POST", "/download", {"url": "javascript:alert(1)"})
check("bad address refused", st == 400)
check("nothing accepted yet", not got)
st, *_ = req("POST", "/download", {"url": "https://x.example/a.zip", "cookies": "s=1", "filename": "a.zip"},
             {"Origin": "moz-extension://1234", "User-Agent": "Mozilla/5.0 Firefox/133.0"})
check("Firefox extension accepted", st == 200 and got and got[-1][1]["browser"] == "Firefox")

# ---- the real extension code ----------------------------------------------------------------
PAGES = {"/v/master.m3u8": b"#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=3000000,RESOLUTION=1280x720\nhi.m3u8\n",
         "/v/hi.m3u8": b"#EXTM3U\n#EXTINF:4,\nseg1.ts\n#EXT-X-ENDLIST\n"}


class Pages(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        body = PAGES.get(self.path, b"")
        self.send_response(200 if body else 404)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


pages = ThreadingHTTPServer(("127.0.0.1", 0), Pages)
threading.Thread(target=pages.serve_forever, daemon=True).start()
PAGES_BASE = f"http://127.0.0.1:{pages.server_address[1]}"


def run_sim(mode):
    got.clear()
    r = subprocess.run(["node", os.path.join(HERE, "ext_sim.mjs"), mode] + ([PAGES_BASE] if mode == "chrome" else []),
                       capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        print(r.stderr)
        return {"calls": [], "status": {}, "suggested": []}
    return json.loads(r.stdout.strip().splitlines()[-1])


# Chrome / Edge: caught before the download starts
sim = run_sim("chrome")
calls = sim["calls"]
print(f"-- Chrome/Edge mode")
check("menus created", ["menu", "dc-link"] in calls and ["menu", "dc-all"] in calls)
check("browser told to wait for our answer", ["determining-returned", 1, True] in calls)
check("uses the 'about to start' moment, not after start", not sim["usedOnCreated"])
check("zip stopped before it was written", ["cancel", 1] in calls and ["erase", 1] in calls and 1 not in sim["suggested"])
check("web page left to the browser", 2 in sim["suggested"] and ["cancel", 2] not in calls)
check("address without a name caught by its real name (pdf)", ["cancel", 4] in calls)
dl = [d for k, d in got if k == "download"]
check("download handed over with cookies, referrer and name",
      any(d["url"].endswith("setup.zip") and "session=abc123" in d["cookies"] and d["referrer"].endswith("/downloads")
          and d["filename"] == "setup.zip" for d in dl))
check("pdf handed over as annual-report.pdf", any(d["filename"] == "annual-report.pdf" for d in dl))
check("right-click link handed over", any(d["url"].endswith("video.mp4") and d["source"] == "link" for d in dl))
check("exactly 3 downloads handed over", len(dl) == 3)
bt = [d for k, d in got if k == "batch"]
check("'download all links' sends the page's links", bt and len(bt[0]["urls"]) == 3)
check("popup sees the app", sim["status"].get("connected") is True)
check("browser recognised as Chrome", "Chrome" in br.contacts)
v = sim.get("video") or {}
print("-- videos on a page")
lst = v.get("list", [])
check("stream list found and marked as the master list", lst and lst[0][0] == "hls" and lst[0][2], str(lst))
check("its quality list, stream pieces and tiny clips are not offered separately", len(lst) == 2, str(lst))
check("5 MB video file offered with its size", any(k == "file" and "5.0 MB" in label for k, label, _ in lst), str(lst))
check("button turned on by the app", (v.get("enabled") or {}).get("show") is True)
md = [d for k, d in got if k == "media"]
check("video stream sent to the app with page title and cookies",
      v.get("sent", {}).get("ok") and md and md[0]["kind"] == "hls" and md[0]["pageTitle"] == "Nature film"
      and "session=abc123" in md[0]["cookies"], str(md))
check("list cleared when the tab opens another page", v.get("after") == 0)
check("toolbar badge counts the videos", "2" in v.get("badge", []), str(v.get("badge")))

# Firefox: stopped right after it starts
sim = run_sim("firefox")
calls = sim["calls"]
print(f"-- Firefox mode")
check("zip download cancelled in the browser", ["cancel", 1] in calls and ["erase", 1] in calls)
check("web page not caught", ["cancel", 2] not in calls)
check("finished tiny file left to the browser", ["cancel", 3] in calls and ["erase", 3] not in calls)
dl = [d for k, d in got if k == "download"]
check("zip and right-click link handed over", len(dl) == 2)
br.stop()

# ---- cookies reach the server -----------------------------------------------------------------
DATA = os.urandom(3 * 1024 * 1024)


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_GET(self):
        if "session=abc123" not in (self.headers.get("Cookie") or ""):
            self.send_response(403)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        a, b = 0, len(DATA) - 1
        rng = self.headers.get("Range")
        if rng:
            s, e = rng.split("=")[1].split("-")
            a, b = int(s), int(e) if e else len(DATA) - 1
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {a}-{b}/{len(DATA)}")
        else:
            self.send_response(200)
        self.send_header("Content-Length", str(b - a + 1))
        self.end_headers()
        self.wfile.write(DATA[a:b + 1])


srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{srv.server_address[1]}/private/report.zip"
try:
    engine.probe(url)
    check("login-protected file refused without cookies", False)
except Exception:  # noqa: BLE001
    check("login-protected file refused without cookies", True)
out = os.path.join(HERE, "out_cookie")
shutil.rmtree(out, ignore_errors=True)
m = engine.Manager(None, persist=False)
t = m.add(url, "report.zip", out, headers={"Cookie": "session=abc123"})
for _ in range(200):
    if t.status in ("Complete", "Error") and not t.active:
        break
    time.sleep(0.05)
ok = t.status == "Complete" and hashlib.sha256(open(t.path, "rb").read()).digest() == hashlib.sha256(DATA).digest()
check(f"downloads with the browser's cookies over {len(DATA) // 1048576} MB, several connections", ok)
srv.shutdown()
shutil.rmtree(out, ignore_errors=True)
print("ALL OK" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
