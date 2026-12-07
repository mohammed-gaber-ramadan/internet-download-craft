"""Build and run the .NET engine tests against local test servers (throttled per connection).

Run from app/:  python dotnet/tools/test_net.py
"""
import hashlib
import os
import shutil
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

APP = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.urandom(24 * 1024 * 1024)
PER_CONN = 3 * 1024 * 1024


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def handle(self):
        try:
            super().handle()
        except OSError:          # .NET closes spare kept-open connections: not an error
            pass

    def do_GET(self):
        if "missing" in self.path:
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        ranges, chunked = self.path.startswith("/range"), self.path.startswith("/chunked")
        a, b = 0, len(DATA) - 1
        rng = self.headers.get("Range")
        if ranges and rng:
            s, e = rng.split("=")[1].split("-")
            a, b = int(s), int(e) if e else len(DATA) - 1
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {a}-{b}/{len(DATA)}")
        else:
            self.send_response(200)
        if chunked:
            self.send_header("Transfer-Encoding", "chunked")
        else:
            self.send_header("Content-Length", str(b - a + 1))
        self.end_headers()
        t0, sent, pos = time.monotonic(), 0, a
        try:
            while pos <= b:
                piece = DATA[pos:pos + 64 * 1024 if pos + 64 * 1024 <= b + 1 else b + 1]
                self.wfile.write((b"%x\r\n" % len(piece) + piece + b"\r\n") if chunked else piece)
                pos += len(piece)
                sent += len(piece)
                ahead = sent / PER_CONN - (time.monotonic() - t0)
                if ahead > 0:
                    time.sleep(ahead)
            if chunked:
                self.wfile.write(b"0\r\n\r\n")
        except OSError:
            pass


def main():
    profile = os.path.join(APP, '.build-profile')
    os.makedirs(profile, exist_ok=True)
    os.environ.update(APPDATA=profile, LOCALAPPDATA=profile, NUGET_PACKAGES=os.path.join(profile, 'packages'))
    proj = os.path.join(APP, "dotnet", "EngineTest")
    r = subprocess.run(["dotnet", "build", "--disable-build-servers", "--configfile", os.path.join(APP, "NuGet.Config"), "-nologo", "-v", "q", "-c", "Release"], cwd=proj)
    if r.returncode:
        sys.exit(r.returncode)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    out = os.path.join(APP, "dotnet", "test_out")
    shutil.rmtree(out, ignore_errors=True)
    exe = os.path.join(proj, "bin-verified", "Release", "net11.0-windows", "win-x64", "EngineTest.exe")
    r = subprocess.run([exe, base + "/range/big.zip", base + "/plain/big.zip", base + "/chunked/big.zip",
                        hashlib.sha256(DATA).hexdigest(), out] + (["--net"] if "--net" in sys.argv else []), timeout=600)
    shutil.rmtree(out, ignore_errors=True)
    srv.shutdown()
    sys.exit(r.returncode)


if __name__ == "__main__":
    main()
