"""2.0: automatic number of connections, against three kinds of server.

Run:  python tests/autoconn_test.py
"""
import os
import shutil
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from dlcraft import engine  # noqa: E402

BLOCK = os.urandom(1024 * 1024)
fails = 0


def check(name, cond, extra=""):
    global fails
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra and not cond else ""))
    fails += 0 if cond else 1


def content(a, b):                       # bytes a..b of an endless pattern
    out = bytearray()
    while a <= b:
        o = a % len(BLOCK)
        n = min(len(BLOCK) - o, b - a + 1)
        out += BLOCK[o:o + n]
        a += n
    return bytes(out)


class Base(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    size = 0
    per_conn = 0          # bytes/s each connection may use (0 = no limit)
    total = 0             # bytes/s all connections share (0 = no limit)
    max_conc = 0          # more concurrent connections than this get 503 (0 = no limit)
    conc = 0
    lock = threading.Lock()
    shared = [0.0, 0.0]   # tokens, last time

    def log_message(self, *a):
        pass

    def do_GET(self):
        cls = type(self)
        with cls.lock:
            cls.conc += 1
            busy = cls.max_conc and cls.conc > cls.max_conc
        try:
            if busy:
                self.send_response(503)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            a, b = 0, cls.size - 1
            rng = self.headers.get("Range")
            if rng:
                s, e = rng.split("=")[1].split("-")
                a, b = int(s), int(e) if e else cls.size - 1
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {a}-{b}/{cls.size}")
            else:
                self.send_response(200)
            self.send_header("Content-Length", str(b - a + 1))
            self.end_headers()
            t0, sent, pos = time.monotonic(), 0, a
            while pos <= b:
                n = min(64 * 1024, b - pos + 1)
                if cls.total:
                    while True:
                        with cls.lock:
                            now = time.monotonic()
                            cls.shared[0] = min(cls.total * 0.2, cls.shared[0] + (now - cls.shared[1]) * cls.total)
                            cls.shared[1] = now
                            if cls.shared[0] >= n:
                                cls.shared[0] -= n
                                break
                        time.sleep(0.005)
                self.wfile.write(content(pos, pos + n - 1))
                pos += n
                sent += n
                if cls.per_conn:
                    ahead = sent / cls.per_conn - (time.monotonic() - t0)
                    if ahead > 0:
                        time.sleep(ahead)
        except OSError:
            pass
        finally:
            with cls.lock:
                cls.conc -= 1


def serve(**kw):
    h = type("H", (Base,), dict(kw, conc=0, lock=threading.Lock(), shared=[0.0, time.monotonic()]))
    s = ThreadingHTTPServer(("127.0.0.1", 0), h)
    s.daemon_threads = True
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{s.server_address[1]}/f.bin", s


def intact(path, size):
    with open(path, "rb") as f:
        pos = 0
        while True:
            chunk = f.read(4 * 1024 * 1024)
            if not chunk:
                return pos == size
            if chunk != content(pos, pos + len(chunk) - 1):
                return False
            pos += len(chunk)


out = os.path.join(HERE, "out_auto")
shutil.rmtree(out, ignore_errors=True)
m = engine.Manager(None, persist=False)
m.settings.update(av_enabled=False, auto_conns=True, max_conns=8)     # the usual setting; automatic goes to 16

# 1) each connection is limited: more connections keep helping
url, s1 = serve(size=600 * 1024 * 1024, per_conn=2 * 1024 * 1024)
t = m.add(url, "per-conn.bin", out)
peak = 0
t0 = time.time()
end = t0 + 25
while time.time() < end and t.active:
    peak = max(peak, t.conn_target)
    time.sleep(0.2)
speed = t.downloaded / (time.time() - t0) / 1048576
m.stop(t)
check(f"server limits each connection: climbed to {peak} connections, {speed:.1f} MB/s ({t.conn_note})", peak >= 12)
m.remove(t)

# 2) the server limits the total: more connections don't help, so it stops early
url, s2 = serve(size=80 * 1024 * 1024, total=8 * 1024 * 1024)
t = m.add(url, "total-limit.bin", out)
while t.active:
    time.sleep(0.2)
check(f"server limits the total: settled at {t.conn_target} ({t.conn_note})",
      t.status == "Complete" and t.conn_target <= 8 and "best" in t.conn_note and intact(t.path, 80 * 1024 * 1024),
      f"{t.status} {t.error}")

# 3) the server refuses more than 4 at once (503): it backs off and still finishes
url, s3 = serve(size=60 * 1024 * 1024, per_conn=3 * 1024 * 1024, max_conc=4)
t = m.add(url, "busy.bin", out)
while t.active:
    time.sleep(0.2)
check(f"server says 'busy' past 4 connections: backed off to {t.conn_target}, finished intact ({t.conn_note})",
      t.status == "Complete" and t.conn_target <= 4 and intact(t.path, 60 * 1024 * 1024), f"{t.status} {t.error}")

# 4) automatic off: uses exactly the number set
m.settings["auto_conns"] = False
m.settings["max_conns"] = 8
url, s4 = serve(size=30 * 1024 * 1024, per_conn=4 * 1024 * 1024)
t = m.add(url, "fixed.bin", out)
while t.active:
    time.sleep(0.2)
check(f"automatic off: fixed {t.conn_target} connections", t.status == "Complete" and t.conn_target == 8)
shutil.rmtree(out, ignore_errors=True)
print("ALL OK" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
