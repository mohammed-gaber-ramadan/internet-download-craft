"""Local bridge for the browser extension.

Listens on 127.0.0.1 only. Requests are accepted only from browser extensions (or local
programs that send no Origin); web pages cannot use it because browsers always send their
page origin, and the Host header is checked against DNS-rebinding tricks."""
import json
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import APP_NAME, APP_VERSION, util

PORT = 47614
EXT_SCHEMES = ("chrome-extension://", "moz-extension://", "extension://", "ms-browser-extension://")
MAX_BODY = 4 * 1024 * 1024


def _browser_name(ua, origin):
    ua = ua or ""
    if (origin or "").startswith("moz-extension://") or "Firefox/" in ua:
        return "Firefox"
    if "Edg/" in ua:
        return "Edge"
    if "OPR/" in ua:
        return "Opera"
    if "Chrome/" in ua:
        return "Chrome"
    return "Browser"


class BridgeServer:
    def __init__(self, on_request, port=PORT, extra=None):
        self.on_request = on_request      # called (kind, data) on a server thread
        self.extra = extra                # returns more /ping fields (settings the extension follows)
        self.port = port
        self.httpd = None
        self.contacts = {}                # browser name -> last contact time
        self.received = 0

    def start(self):
        bridge = self

        class Handler(BaseHTTPRequestHandler):
            server_version = "DownloadCraftBridge/1"

            def log_message(self, *a):
                pass

            def _origin_ok(self):
                host = (self.headers.get("Host") or "").lower()
                if host not in (f"127.0.0.1:{bridge.port}", f"localhost:{bridge.port}"):
                    return False
                origin = self.headers.get("Origin")
                return origin is None or origin.startswith(EXT_SCHEMES)

            def _send(self, code, obj):
                body = json.dumps(obj).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                origin = self.headers.get("Origin")
                if origin and origin.startswith(EXT_SCHEMES):
                    self.send_header("Access-Control-Allow-Origin", origin)
                    self.send_header("Vary", "Origin")
                self.end_headers()
                self.wfile.write(body)

            def _seen(self, ua=None):
                name = _browser_name(ua or self.headers.get("User-Agent"), self.headers.get("Origin"))
                bridge.contacts[name] = time.time()
                return name

            def do_OPTIONS(self):  # noqa: N802
                if not self._origin_ok():
                    self._send(403, {"ok": False, "error": "not allowed"})
                    return
                self.send_response(204)
                origin = self.headers.get("Origin")
                if origin:
                    self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Access-Control-Allow-Methods", "GET, POST")
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
                self.send_header("Content-Length", "0")
                self.end_headers()

            def do_GET(self):  # noqa: N802
                if not self._origin_ok():
                    self._send(403, {"ok": False, "error": "not allowed"})
                    return
                if self.path.split("?")[0] == "/ping":
                    self._seen()
                    info = {"ok": True, "app": APP_NAME, "version": APP_VERSION,
                            "types": sorted(util.DOWNLOADABLE_EXT - {"m3u8", "mpd"}), "videoButton": True}
                    if bridge.extra:
                        try:
                            info.update(bridge.extra())
                        except Exception:  # noqa: BLE001
                            pass
                    self._send(200, info)
                else:
                    self._send(404, {"ok": False, "error": "unknown"})

            def do_POST(self):  # noqa: N802
                if not self._origin_ok():
                    self._send(403, {"ok": False, "error": "not allowed"})
                    return
                kind = self.path.split("?")[0].strip("/")
                if kind not in ("download", "batch", "media"):
                    self._send(404, {"ok": False, "error": "unknown"})
                    return
                if "json" not in (self.headers.get("Content-Type") or ""):
                    self._send(415, {"ok": False, "error": "send JSON"})
                    return
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    n = 0
                if n <= 0 or n > MAX_BODY:
                    self._send(413, {"ok": False, "error": "bad size"})
                    return
                try:
                    data = json.loads(self.rfile.read(n).decode("utf-8"))
                except (ValueError, UnicodeDecodeError):
                    self._send(400, {"ok": False, "error": "bad JSON"})
                    return
                clean = bridge.validate(kind, data)
                if clean is None:
                    self._send(400, {"ok": False, "error": "no usable address"})
                    return
                clean["browser"] = self._seen(clean.get("userAgent"))
                bridge.received += 1
                bridge.on_request(kind, clean)
                self._send(200, {"ok": True})

        class ExclusiveServer(ThreadingHTTPServer):
            allow_reuse_address = False      # never share the port with another program

            def server_bind(self):
                import socket
                if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                    self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                super().server_bind()

        try:
            self.httpd = ExclusiveServer(("127.0.0.1", self.port), Handler)
        except OSError:
            self.httpd = None
            return False
        self.httpd.daemon_threads = True
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        return True

    @staticmethod
    def _good_url(u):
        if not isinstance(u, str) or len(u) > 8000:
            return None
        u = u.strip()
        p = urllib.parse.urlsplit(u)
        return u if p.scheme in ("http", "https", "ftp") and p.netloc else None

    def validate(self, kind, data):
        if not isinstance(data, dict):
            return None

        def s(key, limit):
            v = data.get(key)
            return v[:limit] if isinstance(v, str) else ""
        common = {"referrer": self._good_url(data.get("referrer")) or "", "cookies": s("cookies", 16000),
                  "userAgent": s("userAgent", 600), "pageTitle": s("pageTitle", 300)}
        if kind == "download":
            url = self._good_url(data.get("url"))
            if not url:
                return None
            name = util.safe_filename(s("filename", 250)) if s("filename", 250) else ""
            return dict(common, url=url, filename=name, source=s("source", 20))
        if kind == "media":
            url = self._good_url(data.get("url"))
            mk = s("kind", 10)
            if not url or mk not in ("hls", "dash", "file"):
                return None
            return dict(common, url=url, kind=mk, mime=s("mime", 80))
        urls = [u for u in (self._good_url(x) for x in (data.get("urls") or [])[:5000]) if u]
        if not urls:
            return None
        return dict(common, urls=list(dict.fromkeys(urls)))

    def stop(self):
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None
