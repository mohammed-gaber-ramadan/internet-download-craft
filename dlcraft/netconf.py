"""Network setup: proxies (system / none / HTTP / SOCKS5) and FTP downloads.

Every download, probe and video piece goes through engine._opener, which apply() rebuilds from
the settings. FTP goes through FtpResponse, which looks like an HTTP response to the engine so
the same multi-connection code (with REST offsets) handles it.
"""
import base64
import ftplib
import functools
import hashlib
import http.client
import ipaddress
import socket
import ssl
import struct
import sys
import threading
import urllib.parse
import urllib.request
import weakref

DEFAULT_BYPASS = "localhost, 127.0.0.1, ::1"


# ============================================================================== password protection
def protect(text):
    """Encrypt a secret for this Windows user (DPAPI); falls back to plain base64 elsewhere."""
    if not text:
        return ""
    data = text.encode("utf-8")
    try:
        import ctypes
        from ctypes import wintypes

        class BLOB(ctypes.Structure):
            _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
        buf = ctypes.create_string_buffer(data, len(data))
        src, out = BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), BLOB()
        if ctypes.windll.crypt32.CryptProtectData(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(out)):
            enc = ctypes.string_at(out.pbData, out.cbData)
            ctypes.windll.kernel32.LocalFree(out.pbData)
            return "dpapi:" + base64.b64encode(enc).decode()
    except (OSError, AttributeError):
        pass
    return "b64:" + base64.b64encode(data).decode()


def unprotect(value):
    if not value:
        return ""
    kind, _, b = value.partition(":")
    raw = base64.b64decode(b or "")
    if kind == "b64":
        return raw.decode("utf-8", "replace")
    try:
        import ctypes
        from ctypes import wintypes

        class BLOB(ctypes.Structure):
            _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
        buf = ctypes.create_string_buffer(raw, len(raw))
        src, out = BLOB(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), BLOB()
        if ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(out)):
            dec = ctypes.string_at(out.pbData, out.cbData)
            ctypes.windll.kernel32.LocalFree(out.pbData)
            return dec.decode("utf-8", "replace")
    except (OSError, AttributeError):
        pass
    return ""


# ============================================================================== proxy configuration
class ProxyConfig:
    def __init__(self, settings=None):
        s = settings or {}
        self.mode = s.get("proxy_mode", "system")          # system, none, http, socks5
        self.host = (s.get("proxy_host") or "").strip()
        self.port = int(s.get("proxy_port") or (1080 if self.mode == "socks5" else 8080))
        self.user = s.get("proxy_user") or ""
        self.password = unprotect(s.get("proxy_password") or "")
        self.bypass = [b.strip().lower() for b in (s.get("proxy_bypass", DEFAULT_BYPASS) or "").replace(";", ",")
                       .split(",") if b.strip()]

    @property
    def active(self):
        return self.mode in ("http", "socks5") and bool(self.host)

    def bypassed(self, host):
        host = (host or "").lower().strip("[]")
        for b in self.bypass:
            if b == "<local>" and "." not in host:
                return True
            if b.startswith("*."):
                if host.endswith(b[1:]):
                    return True
            elif host == b or host.endswith("." + b):
                return True
            else:
                try:
                    if "/" in b and ipaddress.ip_address(host) in ipaddress.ip_network(b, strict=False):
                        return True
                except ValueError:
                    pass
        return False


# ============================================================================== SOCKS5
class ProxyError(OSError):
    pass


def socks5_connect(cfg, host, port, timeout):
    """Open a TCP connection to host:port through a SOCKS5 proxy (names resolved by the proxy)."""
    s = socket.create_connection((cfg.host, cfg.port), timeout=timeout)
    try:
        methods = b"\x00\x02" if cfg.user else b"\x00"
        s.sendall(b"\x05" + bytes([len(methods)]) + methods)
        ver, method = _recv(s, 2)
        if ver != 5:
            raise ProxyError("The proxy is not a SOCKS5 proxy")
        if method == 2:
            u, p = cfg.user.encode(), cfg.password.encode()
            s.sendall(b"\x01" + bytes([len(u)]) + u + bytes([len(p)]) + p)
            if _recv(s, 2)[1] != 0:
                raise ProxyError("The proxy refused the user name or password")
        elif method != 0:
            raise ProxyError("The proxy needs a login method that isn't supported")
        try:
            addr = ipaddress.ip_address(host)
            dst = (b"\x01" + addr.packed) if addr.version == 4 else (b"\x04" + addr.packed)
        except ValueError:
            h = host.encode("idna")
            dst = b"\x03" + bytes([len(h)]) + h
        s.sendall(b"\x05\x01\x00" + dst + struct.pack(">H", port))
        rep = _recv(s, 4)
        if rep[1] != 0:
            reasons = {1: "general failure", 2: "not allowed", 3: "network unreachable", 4: "host unreachable",
                       5: "connection refused", 6: "timed out"}
            raise ProxyError("Proxy: " + reasons.get(rep[1], f"error {rep[1]}"))
        atyp = rep[3]
        _recv(s, 4 if atyp == 1 else 16 if atyp == 4 else _recv(s, 1)[0])
        _recv(s, 2)
        return s
    except Exception:
        s.close()
        raise


def _recv(s, n):
    data = b""
    while len(data) < n:
        chunk = s.recv(n - len(data))
        if not chunk:
            raise ProxyError("The proxy closed the connection")
        data += chunk
    return data


def make_connection(cfg, host, port, timeout):
    if cfg and cfg.mode == "socks5" and cfg.active and not cfg.bypassed(host):
        return socks5_connect(cfg, host, port, timeout)
    return socket.create_connection((host, port), timeout=timeout)


class _SocksHTTPConnection(http.client.HTTPConnection):
    def __init__(self, *a, proxy_cfg=None, **kw):
        self._cfg = proxy_cfg
        super().__init__(*a, **kw)

    def connect(self):
        self.sock = make_connection(self._cfg, self.host, self.port, self.timeout)


class _SocksHTTPHandler(urllib.request.HTTPHandler):
    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg

    def http_open(self, req):
        return self.do_open(functools.partial(_SocksHTTPConnection, proxy_cfg=self.cfg), req)


class _BypassProxyHandler(urllib.request.ProxyHandler):
    """An HTTP proxy that is skipped for the addresses in the bypass list."""

    def __init__(self, proxies, cfg):
        super().__init__(proxies)
        self.cfg = cfg

    def proxy_open(self, req, proxy, type):  # noqa: A002 - urllib's signature
        if self.cfg.bypassed(req.host.rsplit(":", 1)[0] if req.host.count(":") == 1 else req.host):
            return None
        return super().proxy_open(req, proxy, type)


# ============================================================================== FTP
class _ProxyFTP(ftplib.FTP):
    """ftplib with connections made through make_connection (so SOCKS5 works for FTP too)."""

    proxy_cfg = None

    def connect(self, host="", port=0, timeout=-999, source_address=None):
        if host:
            self.host = host
        if port > 0:
            self.port = port
        if timeout != -999:
            self.timeout = timeout
        self.sock = make_connection(self.proxy_cfg, self.host, self.port, self.timeout)
        self.af = self.sock.family
        self.file = self.sock.makefile("r", encoding=self.encoding)
        self.welcome = self.getresp()
        return self.welcome

    def ntransfercmd(self, cmd, rest=None):
        host, port = self.makepasv()
        if self.proxy_cfg and self.proxy_cfg.mode == "socks5" and self.proxy_cfg.active:
            host = self.host                     # the server's own name, as the proxy sees it
        conn = make_connection(self.proxy_cfg, host, port, self.timeout)
        try:
            if rest is not None:
                self.sendcmd("REST %s" % rest)
            resp = self.sendcmd(cmd)
            if resp[0] == "2":
                resp = self.getresp()
            if resp[0] != "1":
                raise ftplib.error_reply(resp)
        except BaseException:
            conn.close()
            raise
        size = None
        if resp[:3] == "150":
            size = ftplib.parse150(resp)
        return conn, size


def _ftp_login(url, timeout, cfg):
    p = urllib.parse.urlsplit(url)
    f = _ProxyFTP()
    f.proxy_cfg = cfg
    f.connect(p.hostname, p.port or 21, timeout=timeout)
    user = urllib.parse.unquote(p.username) if p.username else "anonymous"
    pw = urllib.parse.unquote(p.password) if p.password else ("anonymous@" if user == "anonymous" else "")
    f.login(user, pw)
    f.voidcmd("TYPE I")
    return f, urllib.parse.unquote(p.path or "/")


class FtpResponse:
    """A byte stream from an FTP server that behaves like the HTTP responses the engine reads."""

    def __init__(self, url, start=None, timeout=30, cfg=None):
        self.url = url
        self.ftp, path = _ftp_login(url, timeout, cfg)
        self.status = 206 if start is not None else 200
        self.headers = {}
        try:
            self.conn, _ = self.ftp.ntransfercmd("RETR " + path, rest=start or None)
        except Exception:
            self.ftp.close()
            raise
        self.conn.settimeout(timeout)

    def geturl(self):
        return self.url

    def read1(self, n=65536):
        return self.conn.recv(n)

    def read(self, n=-1):
        if n is None or n < 0:
            chunks = []
            while True:
                c = self.conn.recv(262144)
                if not c:
                    return b"".join(chunks)
                chunks.append(c)
        return self.conn.recv(n)

    def close(self):
        try:
            self.conn.close()
        except OSError:
            pass
        try:
            self.ftp.sock.settimeout(3)
            self.ftp.close()
        except (OSError, EOFError, AttributeError):
            pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def ftp_probe(url, timeout=30, cfg=None):
    f, path = _ftp_login(url, timeout, cfg)
    try:
        size = -1
        try:
            size = f.size(path) or -1
        except ftplib.all_errors:
            pass
        resumable = False
        try:
            resumable = f.sendcmd("REST 0").startswith("350")
        except ftplib.all_errors:
            pass
        last_mod = ""
        try:
            last_mod = f.sendcmd("MDTM " + path).split(" ", 1)[1].strip()
        except ftplib.all_errors:
            pass
        return {"size": size, "resumable": bool(resumable and size > 0), "last_modified": last_mod}
    finally:
        try:
            f.quit()
        except ftplib.all_errors + (EOFError,):
            f.close()


# ============================================================================== secure connections
# 1) Python checks the certificate first (fast). 2) If that fails, Windows checks it the way
# browsers do (it fetches missing intermediate and root certificates by itself). 3) Secure
# sessions are reused, so the extra connections of a download start faster.
USE_WINDOWS_CERTS = True
TLS_STATS = {"new": 0, "reused": 0, "windows_checked": 0}
_WIN_TRUSTED = {}          # host -> sha256 of the leaf certificate Windows accepted
_LIVE = {}                 # (context id, host) -> WeakSet of open TLS sockets (their sessions are reused)
_lock = threading.Lock()


def _noverify_ctx():
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


_NOVERIFY = _noverify_ctx()


def _session_for(ctx, host):
    with _lock:
        for s in list(_LIVE.get((id(ctx), host), ())):
            try:
                sess = s.session
            except (ValueError, AttributeError, OSError):
                continue
            if sess is not None and getattr(sess, "has_ticket", True):
                return sess
    return None


def _remember(ctx, host, s):
    with _lock:
        _LIVE.setdefault((id(ctx), host), weakref.WeakSet()).add(s)
    TLS_STATS["reused" if s.session_reused else "new"] += 1


def _wrap(ctx, raw, host):
    sess = _session_for(ctx, host)
    try:
        s = ctx.wrap_socket(raw, server_hostname=host, session=sess)
    except ssl.SSLError:                    # certificate problems etc. (also a ValueError): let the caller decide
        raise
    except ValueError:                      # a session from another context: start fresh
        s = ctx.wrap_socket(raw, server_hostname=host)
    _remember(ctx, host, s)
    return s


def windows_trusts(chain_der, hostname):
    """Ask Windows (CryptoAPI, as browsers do) whether this certificate chain is valid for hostname."""
    if not chain_der:
        return False
    try:
        import ctypes
        from ctypes import wintypes
    except ImportError:
        return False
    try:
        c = ctypes.windll.crypt32
    except (AttributeError, OSError):
        return False

    class CERT_ENHKEY_USAGE(ctypes.Structure):
        _fields_ = [("cUsageIdentifier", wintypes.DWORD), ("rgpszUsageIdentifier", ctypes.POINTER(ctypes.c_char_p))]

    class CERT_USAGE_MATCH(ctypes.Structure):
        _fields_ = [("dwType", wintypes.DWORD), ("Usage", CERT_ENHKEY_USAGE)]

    class CERT_CHAIN_PARA(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("RequestedUsage", CERT_USAGE_MATCH)]

    class SSL_EXTRA(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("dwAuthType", wintypes.DWORD), ("fdwChecks", wintypes.DWORD),
                    ("pwszServerName", wintypes.LPWSTR)]

    class POLICY_PARA(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("dwFlags", wintypes.DWORD), ("pvExtraPolicyPara", ctypes.c_void_p)]

    class POLICY_STATUS(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("dwError", wintypes.DWORD), ("lChainIndex", wintypes.LONG),
                    ("lElementIndex", wintypes.LONG), ("pvExtraPolicyStatus", ctypes.c_void_p)]

    c.CertCreateCertificateContext.restype = ctypes.c_void_p
    c.CertCreateCertificateContext.argtypes = [wintypes.DWORD, ctypes.c_char_p, wintypes.DWORD]
    c.CertOpenStore.restype = ctypes.c_void_p
    c.CertOpenStore.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p]
    c.CertAddEncodedCertificateToStore.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.c_char_p, wintypes.DWORD,
                                                   wintypes.DWORD, ctypes.c_void_p]
    c.CertGetCertificateChain.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                                          ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p]
    c.CertVerifyCertificateChainPolicy.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    c.CertFreeCertificateChain.argtypes = [ctypes.c_void_p]
    c.CertFreeCertificateContext.argtypes = [ctypes.c_void_p]
    c.CertCloseStore.argtypes = [ctypes.c_void_p, wintypes.DWORD]
    enc = 0x00010001                       # X509_ASN_ENCODING | PKCS_7_ASN_ENCODING
    leaf = c.CertCreateCertificateContext(enc, chain_der[0], len(chain_der[0]))
    if not leaf:
        return False
    store = c.CertOpenStore(ctypes.c_void_p(2), 0, None, 0, None)     # CERT_STORE_PROV_MEMORY
    chain = ctypes.c_void_p()
    try:
        for der in chain_der[1:]:
            c.CertAddEncodedCertificateToStore(store, enc, der, len(der), 4, None)   # CERT_STORE_ADD_ALWAYS
        oid = (ctypes.c_char_p * 1)(b"1.3.6.1.5.5.7.3.1")                           # server authentication
        para = CERT_CHAIN_PARA()
        para.cbSize = ctypes.sizeof(para)
        para.RequestedUsage.dwType = 0
        para.RequestedUsage.Usage.cUsageIdentifier = 1
        para.RequestedUsage.Usage.rgpszUsageIdentifier = oid
        if not c.CertGetCertificateChain(None, leaf, None, store, ctypes.byref(para), 0, None, ctypes.byref(chain)):
            return False
        extra = SSL_EXTRA(ctypes.sizeof(SSL_EXTRA), 2, 0, hostname)                  # AUTHTYPE_SERVER
        pp = POLICY_PARA(ctypes.sizeof(POLICY_PARA), 0, ctypes.cast(ctypes.pointer(extra), ctypes.c_void_p))
        st = POLICY_STATUS()
        st.cbSize = ctypes.sizeof(st)
        if not c.CertVerifyCertificateChainPolicy(ctypes.c_void_p(4), chain, ctypes.byref(pp), ctypes.byref(st)):
            return False                                                            # CERT_CHAIN_POLICY_SSL
        return st.dwError == 0
    finally:
        if chain:
            c.CertFreeCertificateChain(chain)
        c.CertFreeCertificateContext(leaf)
        if store:
            c.CertCloseStore(store, 0)


def secure(ctx, raw, host, reconnect):
    """Turn a connected socket into a checked TLS socket (see the notes above)."""
    fp = _WIN_TRUSTED.get(host)
    if fp:                                  # Windows already approved this site's certificate
        s = _wrap(_NOVERIFY, raw, host)
        if hashlib.sha256(s.getpeercert(True) or b"").hexdigest() == fp:
            return s
        s.close()
        raw = reconnect()
    else:
        try:
            return _wrap(ctx, raw, host)
        except ssl.SSLCertVerificationError as e:
            if not USE_WINDOWS_CERTS or sys.platform != "win32":
                raise
            first_error = e
        raw = reconnect()
    s = _wrap(_NOVERIFY, raw, host)
    chain = s.get_unverified_chain() or []
    TLS_STATS["windows_checked"] += 1
    if windows_trusts(chain, host):
        _WIN_TRUSTED[host] = hashlib.sha256(chain[0]).hexdigest()
        return s
    s.close()
    _WIN_TRUSTED.pop(host, None)
    raise ssl.SSLCertVerificationError(1, f"The website's security certificate is not trusted ({host})") \
        if not fp else ssl.SSLCertVerificationError(1, f"The website's certificate changed and is not trusted ({host})")


class _SecureHTTPSConnection(http.client.HTTPSConnection):
    """HTTPS (direct, through an HTTP proxy tunnel, or through SOCKS5) with the checks above."""

    def __init__(self, *a, proxy_cfg=None, **kw):
        self._cfg = proxy_cfg
        super().__init__(*a, **kw)

    def _raw(self):
        if self._cfg is not None and self._cfg.mode == "socks5" and self._cfg.active:
            return make_connection(self._cfg, self.host, self.port, self.timeout)
        sock = socket.create_connection((self.host, self.port), self.timeout, self.source_address)
        if self._tunnel_host:
            self.sock = sock
            self._tunnel()
            sock = self.sock
        return sock

    def connect(self):
        host = self._tunnel_host or self.host
        self.sock = secure(self._context, self._raw(), host, self._raw)


class _SecureHTTPSHandler(urllib.request.HTTPSHandler):
    def __init__(self, ctx, cfg=None):
        super().__init__(context=ctx)
        self.ctx = ctx
        self.cfg = cfg

    def https_open(self, req):
        return self.do_open(functools.partial(_SecureHTTPSConnection, proxy_cfg=self.cfg), req, context=self.ctx)


# ============================================================================== building the opener
CURRENT = ProxyConfig({})


def build_opener(settings, ssl_ctx):
    global CURRENT, USE_WINDOWS_CERTS
    cfg = ProxyConfig(settings)
    CURRENT = cfg
    USE_WINDOWS_CERTS = bool((settings or {}).get("windows_certs", True))
    if cfg.mode == "none":
        return urllib.request.build_opener(urllib.request.ProxyHandler({}), _SecureHTTPSHandler(ssl_ctx))
    if cfg.mode == "http" and cfg.active:
        cred = ""
        if cfg.user:
            cred = urllib.parse.quote(cfg.user, safe="") + ":" + urllib.parse.quote(cfg.password, safe="") + "@"
        purl = f"http://{cred}{cfg.host}:{cfg.port}"
        return urllib.request.build_opener(_BypassProxyHandler({"http": purl, "https": purl}, cfg),
                                           _SecureHTTPSHandler(ssl_ctx))
    if cfg.mode == "socks5" and cfg.active:
        return urllib.request.build_opener(urllib.request.ProxyHandler({}), _SocksHTTPHandler(cfg),
                                           _SecureHTTPSHandler(ssl_ctx, cfg))
    # system settings (Windows Internet Options / environment)
    return urllib.request.build_opener(_SecureHTTPSHandler(ssl_ctx))


def test_connection(opener, url="https://www.example.com/", timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with opener.open(req, timeout=timeout) as r:
        r.read(1024)
        return r.status
