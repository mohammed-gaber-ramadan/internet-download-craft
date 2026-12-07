"""Version 1.4: proxies (HTTP / SOCKS5), FTP, checksums, virus scan, synchronization queue.

Run:  python tests/net_safety_test.py          (local test servers)
      python tests/net_safety_test.py --net    (also HTTPS through the proxies and a public FTP test file)
"""
import hashlib
import os
import select
import shutil
import socket
import socketserver
import struct
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from dlcraft import engine, netconf, safety  # noqa: E402

OUT = os.path.join(HERE, "out_net")
fails = 0
DATA = {"/files/big.zip": os.urandom(6 * 1024 * 1024)}


def check(name, cond, extra=""):
    global fails
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra and not cond else ""))
    fails += 0 if cond else 1


# ------------------------------------------------------------------ target web server (ranges, Last-Modified)
class Web(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    modified = {"/files/big.zip": "Mon, 23 Nov 2026 10:00:00 GMT"}

    def log_message(self, *a):
        pass

    def do_GET(self):
        body = DATA.get(self.path)
        if body is None:
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        a, b = 0, len(body) - 1
        rng = self.headers.get("Range")
        if rng:
            s, e = rng.split("=")[1].split("-")
            a, b = int(s), int(e) if e else len(body) - 1
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {a}-{b}/{len(body)}")
        else:
            self.send_response(200)
        self.send_header("Content-Length", str(b - a + 1))
        self.send_header("Last-Modified", self.modified.get(self.path, "Mon, 23 Nov 2026 10:00:00 GMT"))
        self.end_headers()
        try:
            self.wfile.write(body[a:b + 1])
        except OSError:
            pass


# ------------------------------------------------------------------ relaying helper
def relay(a, b):
    socks = [a, b]
    try:
        while True:
            r, _, _ = select.select(socks, [], [], 30)
            if not r:
                return
            for s in r:
                data = s.recv(65536)
                if not data:
                    return
                (b if s is a else a).sendall(data)
    except OSError:
        return
    finally:
        for s in socks:
            try:
                s.close()
            except OSError:
                pass


# ------------------------------------------------------------------ HTTP proxy (GET + CONNECT, optional login)
class HttpProxy(socketserver.StreamRequestHandler):
    count = 0
    need = None          # "Basic xxx" when a login is required

    def handle(self):
        line = self.rfile.readline().decode("latin-1").strip()
        headers = []
        while True:
            h = self.rfile.readline().decode("latin-1")
            if h in ("\r\n", "\n", ""):
                break
            headers.append(h.strip())
        if HttpProxy.need and not any(h.lower().startswith("proxy-authorization:") and
                                      h.split(":", 1)[1].strip() == HttpProxy.need for h in headers):
            self.wfile.write(b"HTTP/1.1 407 Proxy Authentication Required\r\nProxy-Authenticate: Basic\r\n"
                             b"Content-Length: 0\r\nConnection: close\r\n\r\n")
            return
        HttpProxy.count += 1
        method, target, _ver = line.split(" ", 2)
        if method == "CONNECT":
            host, port = target.rsplit(":", 1)
            up = socket.create_connection((host, int(port)), timeout=20)
            self.wfile.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
            relay(self.connection, up)
            return
        from urllib.parse import urlsplit
        u = urlsplit(target)
        up = socket.create_connection((u.hostname, u.port or 80), timeout=20)
        path = (u.path or "/") + (("?" + u.query) if u.query else "")
        keep = [h for h in headers if not h.lower().startswith(("proxy-", "connection:"))]
        up.sendall((f"{method} {path} HTTP/1.1\r\n" + "\r\n".join(keep) + "\r\nConnection: close\r\n\r\n").encode())
        relay(self.connection, up)


# ------------------------------------------------------------------ SOCKS5 proxy (optional login)
class Socks5(socketserver.StreamRequestHandler):
    count = 0
    login = None         # (user, password)

    def handle(self):
        c = self.connection
        ver, n = c.recv(2)
        methods = c.recv(n)
        if Socks5.login:
            if 2 not in methods:
                c.sendall(b"\x05\xff")
                return
            c.sendall(b"\x05\x02")
            _v, ul = c.recv(2)
            u = c.recv(ul).decode()
            pl = c.recv(1)[0]
            p = c.recv(pl).decode()
            ok = (u, p) == Socks5.login
            c.sendall(b"\x01" + (b"\x00" if ok else b"\x01"))
            if not ok:
                return
        else:
            c.sendall(b"\x05\x00")
        _v, cmd, _r, atyp = c.recv(4)
        if atyp == 1:
            host = socket.inet_ntoa(c.recv(4))
        elif atyp == 3:
            host = c.recv(c.recv(1)[0]).decode()
        else:
            host = socket.inet_ntop(socket.AF_INET6, c.recv(16))
        port = struct.unpack(">H", c.recv(2))[0]
        try:
            up = socket.create_connection((host, port), timeout=20)
        except OSError:
            c.sendall(b"\x05\x05\x00\x01" + b"\0" * 6)
            return
        Socks5.count += 1
        c.sendall(b"\x05\x00\x00\x01" + socket.inet_aton("127.0.0.1") + struct.pack(">H", 0))
        relay(c, up)


# ------------------------------------------------------------------ a small FTP server (PASV, REST, SIZE)
FTP_FILES = {"/pub/archive.zip": os.urandom(5 * 1024 * 1024)}


class Ftp(socketserver.StreamRequestHandler):
    retr = 0

    def say(self, text):
        self.wfile.write((text + "\r\n").encode())

    def handle(self):
        try:
            self._handle()
        except OSError:          # the client hung up early (it does that when a piece is done)
            pass

    def _handle(self):
        self.say("220 Test FTP")
        pasv, rest, cwd = None, 0, "/"
        for raw in self.rfile:
            parts = raw.decode("latin-1").strip().split(" ", 1)
            cmd, arg = parts[0].upper(), (parts[1] if len(parts) > 1 else "")
            if cmd in ("SIZE", "MDTM", "RETR") and arg and not arg.startswith("/"):
                arg = cwd.rstrip("/") + "/" + arg              # a name inside the current folder
            if cmd == "CWD":
                cwd = arg if arg.startswith("/") else cwd.rstrip("/") + "/" + arg
            if cmd == "USER":
                self.say("331 Password please")
            elif cmd == "PASS":
                self.say("230 Logged in")
            elif cmd == "TYPE":
                self.say("200 Type set")
            elif cmd == "SIZE":
                self.say(f"213 {len(FTP_FILES[arg])}" if arg in FTP_FILES else "550 No such file")
            elif cmd == "MDTM":
                self.say("213 20261123100000" if arg in FTP_FILES else "550 No such file")
            elif cmd == "REST":
                rest = int(arg)
                self.say("350 Restarting")
            elif cmd == "PASV":
                pasv = socket.socket()
                pasv.bind(("127.0.0.1", 0))
                pasv.listen(1)
                p = pasv.getsockname()[1]
                self.say(f"227 Entering Passive Mode (127,0,0,1,{p >> 8},{p & 255})")
            elif cmd == "RETR":
                if arg not in FTP_FILES:
                    self.say("550 No such file")
                    continue
                self.say("150 Sending")
                conn, _ = pasv.accept()
                Ftp.retr += 1
                try:
                    data = FTP_FILES[arg]
                    for i in range(rest, len(data), 65536):
                        conn.sendall(data[i:i + 65536])
                    conn.close()
                    self.say("226 Done")
                except OSError:
                    self.say("426 Aborted")
                rest = 0
                pasv.close()
            elif cmd == "QUIT":
                self.say("221 Bye")
                return
            elif cmd == "PWD":
                self.say(f'257 "{cwd}" is the current directory')
            elif cmd == "CWD":
                self.say("250 Directory changed")
            elif cmd in ("OPTS", "NOOP"):
                self.say("200 OK")
            elif cmd == "FEAT":
                self.say("211 No features")
            else:
                self.say("502 Not here")


def serve(handler, threaded_tcp=True):
    cls = socketserver.ThreadingTCPServer
    cls.allow_reuse_address = True
    cls.daemon_threads = True
    s = cls(("127.0.0.1", 0), handler)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s, s.server_address[1]


def wait(t, secs=120):
    end = time.time() + secs
    while time.time() < end and (t.active or t.status == "Connecting"):
        time.sleep(0.05)
    return t


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    web = ThreadingHTTPServer(("127.0.0.1", 0), Web)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{web.server_address[1]}"
    _hp, hport = serve(HttpProxy)
    _sp, sport = serve(Socks5)
    _fp, fport = serve(Ftp)
    big = DATA["/files/big.zip"]
    m = engine.Manager(None, persist=False)
    m.settings["av_enabled"] = False

    # --- protected password ---
    enc = netconf.protect("p@ss wörd")
    check("proxy password stored encrypted (Windows DPAPI)", enc.startswith("dpapi:") and "p@ss" not in enc
          and netconf.unprotect(enc) == "p@ss wörd")

    def through(mode, port, name, **extra):
        s = dict(m.settings, proxy_mode=mode, proxy_host="127.0.0.1", proxy_port=port, proxy_bypass="", **extra)
        engine.apply_network(s)
        t = m.add(base + "/files/big.zip", f"{name}.zip", OUT)
        wait(t)
        return t

    # --- HTTP proxy ---
    HttpProxy.count = 0
    t = through("http", hport, "via-http-proxy")
    check(f"download through an HTTP proxy, {HttpProxy.count} connections",
          t.status == "Complete" and open(t.path, "rb").read() == big and HttpProxy.count >= 4, t.error)
    HttpProxy.need = "Basic " + __import__("base64").b64encode(b"alice:secret").decode()
    HttpProxy.count = 0
    t = through("http", hport, "via-http-proxy-login", proxy_user="alice", proxy_password=netconf.protect("secret"))
    check("HTTP proxy with a login", t.status == "Complete" and open(t.path, "rb").read() == big, t.error)
    HttpProxy.need = None
    # --- SOCKS5 proxy ---
    Socks5.count = 0
    t = through("socks5", sport, "via-socks")
    check(f"download through a SOCKS5 proxy, {Socks5.count} connections",
          t.status == "Complete" and open(t.path, "rb").read() == big and Socks5.count >= 4, t.error)
    Socks5.login = ("bob", "hunter2")
    t = through("socks5", sport, "via-socks-login", proxy_user="bob", proxy_password=netconf.protect("hunter2"))
    check("SOCKS5 proxy with a login", t.status == "Complete" and open(t.path, "rb").read() == big, t.error)
    t = through("socks5", sport, "via-socks-badlogin", proxy_user="bob", proxy_password=netconf.protect("wrong"))
    check("wrong SOCKS5 password is reported", t.status == "Error" and "password" in t.error.lower(), t.error)
    Socks5.login = None
    # --- bypass list: this computer is reached directly ---
    Socks5.count = 0
    engine.apply_network(dict(m.settings, proxy_mode="socks5", proxy_host="127.0.0.1", proxy_port=sport))
    t = m.add(base + "/files/big.zip", "bypass.zip", OUT)
    wait(t)
    check("addresses on the bypass list skip the proxy", t.status == "Complete" and Socks5.count == 0)

    # --- FTP ---
    engine.apply_network(dict(m.settings, proxy_mode="none"))
    ftp_url = f"ftp://127.0.0.1:{fport}/pub/archive.zip"
    info = engine.probe(ftp_url)
    check("FTP: size, resume support and date read", info["size"] == 5 * 1024 * 1024 and info["resumable"]
          and info["last_modified"] == "20261123100000", str(info))
    Ftp.retr = 0
    t = m.add(ftp_url, "archive.zip", OUT)
    wait(t)
    check(f"FTP: downloaded over {Ftp.retr} connections, byte-exact",
          t.status == "Complete" and open(t.path, "rb").read() == FTP_FILES["/pub/archive.zip"] and Ftp.retr >= 4,
          t.error)
    m.settings["max_conns"] = 2
    t = m.add(ftp_url, "archive-resume.zip", OUT)
    while t.downloaded < 1024 * 1024 and t.active:
        time.sleep(0.01)
    m.stop(t)
    wait(t)
    at = t.downloaded
    m.settings["max_conns"] = 8
    m.start(t)
    wait(t)
    check(f"FTP: pause at {at // 1024} KB and resume",
          t.status == "Complete" and open(t.path, "rb").read() == FTP_FILES["/pub/archive.zip"], t.error)
    t = m.add(f"ftp://127.0.0.1:{fport}/pub/missing.zip", "missing.zip", OUT)
    wait(t)
    check("FTP: missing file reported", t.status == "Error", t.status)
    Socks5.count = 0
    engine.apply_network(dict(m.settings, proxy_mode="socks5", proxy_host="127.0.0.1", proxy_port=sport,
                              proxy_bypass=""))
    t = m.add(ftp_url, "archive-via-socks.zip", OUT)
    wait(t)
    check(f"FTP through the SOCKS5 proxy ({Socks5.count} connections)",
          t.status == "Complete" and open(t.path, "rb").read() == FTP_FILES["/pub/archive.zip"] and Socks5.count > 0,
          t.error)
    engine.apply_network(dict(m.settings, proxy_mode="none"))

    # --- checksums ---
    good = hashlib.sha256(big).hexdigest()
    check("checksum text understood (with a label and a file name)",
          safety.clean_checksum(f"SHA256: {good.upper()}  big.zip") == ("sha256", good))
    t = m.add(base + "/files/big.zip", "checked.zip", OUT, start=False)
    t.checksum_expected = good
    m.start(t)
    wait(t)
    check("correct SHA-256 confirmed after download", t.checksum_result == "OK", t.checksum_result)
    t = m.add(base + "/files/big.zip", "checked-bad.zip", OUT, start=False)
    t.checksum_expected = hashlib.md5(b"something else").hexdigest()
    m.take_events()
    m.start(t)
    wait(t)
    ev = [k for k, _ in m.take_events()]
    check("wrong MD5 flagged as a mismatch and announced", t.checksum_result == "Mismatch" and "checksum_bad" in ev, ev)

    # --- virus scan ---
    sc = safety.scanner(m.settings)
    if sc:
        m.settings["av_enabled"] = True
        t = m.add(base + "/files/big.zip", "scanned.zip", OUT)
        wait(t, 300)
        check(f"scanned with {sc[2]}: {t.scan_text}", t.scan_result == "clean", t.scan_result)
        m.settings["av_enabled"] = False
    else:
        print("SKIP no virus scanner on this computer")

    # --- synchronization queue ---
    qn = "Synchronization queue"
    t = m.add(base + "/files/big.zip", "synced.zip", OUT, queue=qn, start=False)
    m.start_queue(qn)
    wait(t)
    check("file downloaded through the synchronization queue", t.status == "Complete", t.status)
    m.check_for_updates(qn)
    end = time.time() + 30
    while time.time() < end and m.queue(qn).checking:
        time.sleep(0.05)
    check("unchanged file found up to date", t.sync_status.startswith("Up to date"), t.sync_status)
    DATA["/files/big.zip"] = os.urandom(7 * 1024 * 1024)
    Web.modified["/files/big.zip"] = "Fri, 27 Nov 2026 09:00:00 GMT"
    m.check_for_updates(qn)
    end = time.time() + 30
    while time.time() < end and (m.queue(qn).checking or t.status in ("Queued",)):
        time.sleep(0.05)
    wait(t)
    end = time.time() + 30
    while time.time() < end and t.status != "Complete":
        time.sleep(0.05)
    check("new version found and downloaded over the old file",
          t.sync_status.startswith("New version") and t.status == "Complete"
          and open(t.path, "rb").read() == DATA["/files/big.zip"] and t.filename == "synced.zip",
          f"{t.sync_status} {t.status} {t.filename}")
    check("no duplicate file left behind", not os.path.exists(os.path.join(OUT, "synced_1.zip")))

    # --- the real internet ---
    if "--net" in sys.argv:
        for mode, port, name in (("http", hport, "HTTP proxy (CONNECT)"), ("socks5", sport, "SOCKS5 proxy")):
            op = netconf.build_opener(dict(m.settings, proxy_mode=mode, proxy_host="127.0.0.1", proxy_port=port),
                                      engine._ssl_ctx)
            try:
                check(f"HTTPS web page through the {name}",
                      netconf.test_connection(op, "https://test-videos.co.uk/") == 200)
            except Exception as e:  # noqa: BLE001
                check(f"HTTPS web page through the {name}", False, str(e))
        engine.apply_network(dict(m.settings, proxy_mode="system"))
        url = "ftp://ftp.gnu.org/gnu/hello/hello-2.12.tar.gz"
        info = engine.probe(url)
        t = m.add(url, "hello-2.12.tar.gz", OUT)
        wait(t, 180)
        check(f"public FTP file (ftp.gnu.org, {info['size'] // 1024} KB, resume={info['resumable']})",
              t.status == "Complete" and t.size == info["size"] > 0, f"{t.status} {t.error}")
    shutil.rmtree(OUT, ignore_errors=True)
    print("ALL OK" if not fails else f"{fails} FAILED")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
