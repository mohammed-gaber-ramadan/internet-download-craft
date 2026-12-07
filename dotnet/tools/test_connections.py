"""Count real TCP connections across native metadata probes and successive file pieces."""
from collections import defaultdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import os
import subprocess
import tempfile
import threading

APP = Path(__file__).resolve().parents[2]
DATA = bytes(range(251)) * (3 * 1024 * 1024 // 251 + 1)
DATA = DATA[:3 * 1024 * 1024]
RECORDS = defaultdict(list)
LOCK = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    def handle(self):
        try:
            super().handle()
        except OSError:
            pass

    def do_GET(self):
        mode = self.path.strip("/")
        value = self.headers.get("Range")
        first, last = 0, len(DATA) - 1
        if value and mode != "plain":
            a, b = value.removeprefix("bytes=").split("-")
            first, last = int(a), int(b) if b else last
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {first}-{last}/{len(DATA)}")
        else:
            self.send_response(200)
        chunked = mode == "chunked" and first == last
        self.send_header("Transfer-Encoding" if chunked else "Content-Length",
                         "chunked" if chunked else str(last - first + 1))
        if mode == "close":
            self.send_header("Connection", "close")
            self.close_connection = True
        self.end_headers()
        with LOCK:
            RECORDS[mode].append((self.client_address[1], first, last))
        try:
            if chunked:
                self.wfile.write(b"1\r\n" + DATA[first:first + 1] + b"\r\n0\r\n\r\n")
            else:
                self.wfile.write(DATA[first:last + 1])
        except OSError:
            pass


def main():
    profile = APP / ".build-profile"
    env = dict(os.environ, APPDATA=str(profile), LOCALAPPDATA=str(profile),
               NUGET_PACKAGES=str(profile / "packages"))
    subprocess.run(["dotnet", "build", "dotnet/EngineTest", "--disable-build-servers",
                    "-c", "Release", "-nologo", "-v", "q"], cwd=APP, env=env, check=True)
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    exe = APP / "dotnet/EngineTest/bin-verified/Release/net11.0-windows/win-x64/EngineTest.exe"
    try:
        with tempfile.TemporaryDirectory(prefix="connections-", dir=profile) as folder:
            subprocess.run([str(exe), "connections", f"http://127.0.0.1:{server.server_port}", folder],
                           cwd=APP, env=env, timeout=90, check=True)
        for mode in ("keep", "chunked", "close"):
            records = RECORDS[mode]
            assert len(records) == 10, (mode, records)  # 3 probes + resume probe + 6 pieces
            assert all(a == b == 0 for _, a, b in records[:4]), (mode, "probe requested more than one byte")
            connections = len({port for port, _, _ in records})
            assert connections == (10 if mode == "close" else 1), (mode, connections)
            print(f"PASS {mode}: {len(records)} requests over {connections} TCP connection(s)")
        assert len(RECORDS["plain"]) == 5, RECORDS["plain"]
        print("PASS range-ignoring server: normal single-connection fallback, intact file")
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
