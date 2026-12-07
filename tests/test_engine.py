"""Engine test against a local server that throttles every connection.

Run:  python tests/test_engine.py
"""
import hashlib
import os
import shutil
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from dlcraft import engine  # noqa: E402

DATA = os.urandom(24 * 1024 * 1024)
SHA = hashlib.sha256(DATA).hexdigest()
PER_CONN = 3 * 1024 * 1024  # bytes/s per connection


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_GET(self):
        ranges = self.path.startswith("/range")
        chunked = self.path.startswith("/chunked")
        rng = self.headers.get("Range")
        start, end = 0, len(DATA) - 1
        if ranges and rng:
            a, b = rng.split("=")[1].split("-")
            start = int(a)
            end = int(b) if b else len(DATA) - 1
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{len(DATA)}")
        else:
            self.send_response(200)
        body_len = end - start + 1
        if chunked:
            self.send_header("Transfer-Encoding", "chunked")
        else:
            self.send_header("Content-Length", str(body_len))
        self.send_header("Content-Type", "application/zip")
        self.end_headers()
        pos = start
        t0 = time.monotonic()
        sent = 0
        try:
            while pos <= end:
                n = min(64 * 1024, end - pos + 1)
                piece = DATA[pos:pos + n]
                if chunked:
                    self.wfile.write(b"%x\r\n" % len(piece) + piece + b"\r\n")
                else:
                    self.wfile.write(piece)
                pos += n
                sent += n
                ahead = sent / PER_CONN - (time.monotonic() - t0)
                if ahead > 0:
                    time.sleep(ahead)
            if chunked:
                self.wfile.write(b"0\r\n\r\n")
        except (ConnectionError, OSError):
            pass


def run(m, url, name, conns, pause_at=None):
    m.settings["max_conns"] = conns
    out = os.path.join(HERE, "out")
    t = m.add(url, name, out, start=True)
    t0 = time.monotonic()
    paused = False
    while t.status != "Complete":
        if t.status == "Error" and not t.active:
            raise SystemExit(f"FAILED {name}: {t.error}")
        if pause_at and not paused and t.progress > pause_at:
            m.stop(t)
            while t.active:
                time.sleep(0.05)
            print(f"   paused at {t.progress * 100:.1f}% ({len(t.segments)} parts)")
            paused = True
            m.start(t)
        time.sleep(0.05)
    dt = time.monotonic() - t0
    with open(t.path, "rb") as f:
        ok = hashlib.sha256(f.read()).hexdigest() == SHA
    print(f"{name:28s} conns={conns:2d}  {dt:5.2f}s  {len(DATA) / dt / 1048576:6.2f} MB/s  intact={ok}")
    if not ok:
        raise SystemExit("CORRUPT FILE")
    return dt


def main():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    out = os.path.join(HERE, "out")
    shutil.rmtree(out, ignore_errors=True)
    m = engine.Manager(None, persist=False)
    base = f"http://127.0.0.1:{port}"
    t1 = run(m, base + "/range/a.zip", "1 connection", 1)
    t8 = run(m, base + "/range/b.zip", "8 connections", 8)
    run(m, base + "/range/c.zip", "8 connections + pause", 8, pause_at=0.4)
    run(m, base + "/plain/d.zip", "no range support", 8)
    run(m, base + "/chunked/e.zip", "unknown length", 8)
    print(f"speed-up with 8 connections: x{t1 / t8:.1f}")
    srv.shutdown()
    shutil.rmtree(out, ignore_errors=True)
    print("ALL OK")


if __name__ == "__main__":
    main()
