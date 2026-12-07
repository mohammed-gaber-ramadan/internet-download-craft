"""The download engine: dynamic multi-connection segmented downloading with resume.

How it is fast:
  * The file is split into byte ranges, each fetched over its own connection.
  * When a connection finishes its range it takes over the second half of the
    biggest range still being fetched (dynamic segmentation), so every
    connection stays busy until the very end.
  * Progress is kept per range, so a paused or failed download resumes where
    each connection stopped.
"""
import base64
import json
import os
import shutil
import ssl
import threading
import time
import urllib.error
import urllib.request
import uuid

from . import netconf, util

USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
CHUNK = 256 * 1024
MIN_PIECE = 512 * 1024          # never split a range leaving less than this per half
MAX_RETRIES = 30
TIMEOUT = 30
AUTO_CAP = 16                   # automatic connections may go up to this many

_ssl_ctx = ssl.create_default_context()
_opener = netconf.build_opener({}, _ssl_ctx)


def apply_network(settings):
    """Rebuild the connection maker from the proxy settings (used by every download)."""
    global _opener
    _opener = netconf.build_opener(settings, _ssl_ctx)
    return _opener


class RateLimiter:
    """Token bucket shared by all connections it is handed to. rate in bytes/s, 0 = off."""

    def __init__(self, rate=0):
        self.rate = rate
        self.tokens = 0.0
        self.last = time.monotonic()
        self.lock = threading.Lock()

    def set_rate(self, rate):
        with self.lock:
            self.rate = max(0, int(rate))
            self.tokens = 0.0
            self.last = time.monotonic()

    def consume(self, n):
        if self.rate <= 0:
            return
        with self.lock:
            rate = self.rate
            now = time.monotonic()
            self.tokens = min(rate * 0.5, self.tokens + (now - self.last) * rate)
            self.last = now
            self.tokens -= n
            deficit = -self.tokens
        if deficit > 0 and rate > 0:
            time.sleep(min(deficit / rate, 5.0))


class Segment:
    __slots__ = ("start", "end", "pos", "info", "active", "retries")

    def __init__(self, start, end, pos=None):
        self.start = start
        self.end = end          # exclusive; None when the size is unknown
        self.pos = start if pos is None else pos
        self.info = ""
        self.active = False
        self.retries = 0

    @property
    def remaining(self):
        if self.end is None:
            return 1 << 62
        return max(0, self.end - self.pos)

    def to_json(self):
        return [self.start, self.end, self.pos]


class Task:
    def __init__(self, url, save_dir, filename, category=None, description="", referer="",
                 auth=None, max_conns=8):
        self.id = uuid.uuid4().hex[:12]
        self.url = url
        self.save_dir = save_dir
        self.filename = filename
        self.category = category or util.category_for(filename)
        self.description = description
        self.referer = referer
        self.auth = auth            # (user, password) or None
        self.headers = {}           # extra request headers from the browser (Cookie, User-Agent)
        self.kind = "file"          # "file" or "media" (a streaming video: HLS / DASH)
        self.media = None           # for media: {"video": track, "audio": track|None, "quality": label...}
        self.media_total = 0        # runtime counters for media downloads
        self.media_done = 0
        self.media_bytes = 0
        self.media_state = bytearray()
        self.media_workers = []
        self.active_seconds = 0.0      # 2.0: time spent downloading (all sessions together)
        self.session_start = None
        self.conn_target = max_conns   # 2.0: how many connections the download uses right now
        self.conn_note = ""
        self.server_busy = False
        # 1.4: safety checks and synchronization
        self.checksum_expected = ""   # hex the person pasted (MD5 / SHA-1 / SHA-256 / SHA-512)
        self.checksum_result = ""     # "", "OK", "Mismatch"
        self.scan_result = ""         # "", clean, threat, failed, none
        self.scan_text = ""
        self.remote = {}              # size / last_modified / etag the server gave for this file
        self.sync_status = ""         # what the last synchronization check found
        self.replace_existing = False
        self.max_conns = max_conns
        self.size = -1
        self.resumable = None
        self.status = "Stopped"     # Stopped, Queued, Connecting, Downloading, Complete, Error, Paused
        self.error = ""
        self.added = time.time()
        self.last_try = None
        self.completed_at = None
        self.queue = None           # queue name or None
        self.segments = []
        self.speed_limit = 0        # bytes/s, 0 = off
        self.open_when_done = False
        self.show_complete = True
        # runtime
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.thread = None
        self.running = False
        self.limiter = RateLimiter(0)
        self.speed = 0.0
        self._last_bytes = None
        self._last_t = None

    # ---- derived values -------------------------------------------------
    @property
    def path(self):
        return os.path.join(self.save_dir, self.filename)

    @property
    def part_path(self):
        return self.path + ".dcpart"

    @property
    def downloaded(self):
        if self.status == "Complete":
            return max(self.size, 0)
        if self.kind == "media":
            return self.media_bytes
        with self.lock:
            return sum(s.pos - s.start for s in self.segments)

    @property
    def progress(self):
        if self.status == "Complete":
            return 1.0
        if self.kind == "media":
            return self.media_done / self.media_total if self.media_total else 0.0
        if self.size and self.size > 0:
            return min(1.0, self.downloaded / self.size)
        return 0.0

    @property
    def active(self):
        return self.running

    def eta(self):
        if self.speed <= 1:
            return None
        if self.kind == "media":
            p = self.progress
            if p <= 0.005:
                return None
            return self.downloaded * (1 - p) / p / self.speed
        if self.size <= 0:
            return None
        return (self.size - self.downloaded) / self.speed

    def active_connections(self):
        with self.lock:
            return sum(1 for s in self.segments if s.active)

    def sample_speed(self):
        now = time.monotonic()
        d = self.downloaded
        if self._last_t is None or not self.active:
            self._last_t, self._last_bytes = now, d
            if not self.active:
                self.speed = 0.0
            return
        dt = now - self._last_t
        if dt < 0.25:
            return
        inst = max(0, d - self._last_bytes) / dt
        self.speed = inst if self.speed <= 0 else self.speed * 0.6 + inst * 0.4
        self._last_t, self._last_bytes = now, d

    # ---- persistence ----------------------------------------------------
    def to_json(self):
        with self.lock:
            segs = [s.to_json() for s in self.segments]
        return {
            "id": self.id, "url": self.url, "save_dir": self.save_dir, "filename": self.filename,
            "category": self.category, "description": self.description, "referer": self.referer,
            "auth": list(self.auth) if self.auth else None, "max_conns": self.max_conns,
            "size": self.size, "resumable": self.resumable,
            "status": self.status if self.status in ("Complete", "Error") else "Stopped",
            "error": self.error, "added": self.added, "last_try": self.last_try,
            "completed_at": self.completed_at, "queue": self.queue, "segments": segs,
            "speed_limit": self.speed_limit, "open_when_done": self.open_when_done,
            "headers": self.headers, "kind": self.kind, "media": self.media,
            "checksum_expected": self.checksum_expected, "checksum_result": self.checksum_result,
            "scan_result": self.scan_result, "scan_text": self.scan_text, "remote": self.remote,
            "sync_status": self.sync_status, "replace_existing": self.replace_existing,
            "active_seconds": round(self.active_seconds, 2),
        }

    @classmethod
    def from_json(cls, d):
        t = cls(d["url"], d["save_dir"], d["filename"], d.get("category"), d.get("description", ""),
                d.get("referer", ""), tuple(d["auth"]) if d.get("auth") else None, d.get("max_conns", 8))
        t.id = d.get("id", t.id)
        t.size = d.get("size", -1)
        t.resumable = d.get("resumable")
        t.status = d.get("status", "Stopped")
        t.error = d.get("error", "")
        t.added = d.get("added", t.added)
        t.last_try = d.get("last_try")
        t.completed_at = d.get("completed_at")
        t.queue = d.get("queue")
        t.speed_limit = d.get("speed_limit", 0)
        t.open_when_done = d.get("open_when_done", False)
        t.headers = dict(d.get("headers") or {})
        t.kind = d.get("kind", "file")
        t.media = d.get("media")
        for k in ("checksum_expected", "checksum_result", "scan_result", "scan_text", "sync_status"):
            setattr(t, k, d.get(k) or "")
        t.remote = d.get("remote") or {}
        t.replace_existing = bool(d.get("replace_existing"))
        t.active_seconds = float(d.get("active_seconds") or 0)
        t.segments = [Segment(a, b, p) for a, b, p in d.get("segments", [])]
        return t

    # ---- network --------------------------------------------------------
    def _request(self, start=None, end=None):
        if self.url.lower().startswith("ftp://"):
            return netconf.FtpResponse(self.url, start, TIMEOUT, netconf.CURRENT)
        headers = {"User-Agent": USER_AGENT, "Accept": "*/*", "Accept-Encoding": "identity"}
        if self.referer:
            headers["Referer"] = self.referer
        if self.auth:
            tok = base64.b64encode(f"{self.auth[0]}:{self.auth[1]}".encode()).decode()
            headers["Authorization"] = "Basic " + tok
        for k, v in (self.headers or {}).items():
            if k in ("Cookie", "User-Agent") and v:
                headers[k] = v
        if start is not None:
            headers["Range"] = f"bytes={start}-" if end is None else f"bytes={start}-{end - 1}"
        req = urllib.request.Request(self.url, headers=headers)
        return _opener.open(req, timeout=TIMEOUT)


def probe(url, referer="", auth=None, headers=None):
    """Ask the server for size, name and range support. Returns a dict."""
    t = Task(url, "", "", referer=referer, auth=auth)
    t.headers = dict(headers or {})
    info = {"size": -1, "resumable": False, "filename": util.filename_from_url(url), "final_url": url,
            "content_type": "", "last_modified": "", "etag": ""}
    if url.lower().startswith("ftp://"):
        info.update(netconf.ftp_probe(url, TIMEOUT, netconf.CURRENT))
        return info
    with t._request(0, None) as r:
        info["final_url"] = r.geturl()
        info["content_type"] = r.headers.get("Content-Type", "")
        info["last_modified"] = r.headers.get("Last-Modified", "") or ""
        info["etag"] = r.headers.get("ETag", "") or ""
        name = util.filename_from_disposition(r.headers.get("Content-Disposition"))
        if not name:
            name = util.filename_from_url(r.geturl())
            if "." not in name:
                ctype = info["content_type"].split(";")[0].strip().lower()
                ext = {"image/jpeg": ".jpg", "image/png": ".png", "image/gif": ".gif", "image/webp": ".webp",
                       "video/mp4": ".mp4", "audio/mpeg": ".mp3", "application/pdf": ".pdf",
                       "application/zip": ".zip", "text/html": ".html"}.get(ctype)
                if not ext and ctype:
                    import mimetypes
                    ext = mimetypes.guess_extension(ctype)
                if ext:
                    name += ext
        info["filename"] = name
        status = getattr(r, "status", 200)
        cr = r.headers.get("Content-Range", "")
        if status == 206 and "/" in cr:
            total = cr.rsplit("/", 1)[-1].strip()
            if total.isdigit():
                info["size"] = int(total)
                info["resumable"] = True
        if info["size"] < 0:
            cl = r.headers.get("Content-Length")
            if cl and cl.isdigit():
                info["size"] = int(cl)
    return info


class DownloadRunner:
    """Runs one task on its own controller thread with a worker per connection."""

    def __init__(self, task, manager):
        self.task = task
        self.manager = manager
        self.workers = []

    # controller -----------------------------------------------------------
    def run(self):
        t = self.task
        t.stop_event.clear()
        t.status = "Connecting"
        t.error = ""
        t.last_try = time.time()
        t.limiter.set_rate(t.speed_limit)
        t.server_busy = False
        if self.manager.settings.get("auto_conns", True) and t.max_conns >= 4:
            # start with the usual 8 and try more (up to 16, or the maximum set when it is higher)
            t.max_conns = max(t.max_conns, AUTO_CAP)
            start = min(8, t.max_conns)
            t.conn_target = start
            t.conn_note = f"{start} (automatic - finding the best number)"
            self.auto = {"t": time.monotonic(), "bytes": 0, "best": None, "best_n": start, "settled": False,
                         "warm": True}
        else:
            t.conn_target = t.max_conns
            t.conn_note = str(t.max_conns)
            self.auto = None
        try:
            self._prepare()
            if self.auto:
                self.auto["bytes"] = t.downloaded
                self.auto["t"] = time.monotonic()
            if not t.resumable:
                t.conn_note = "1 (this server allows only one)"
            if t.stop_event.is_set():
                t.status = "Paused"
                return
            t.status = "Downloading"
            self._download_loop()
            if t.stop_event.is_set():
                t.status = "Paused"
                return
            if any(s.remaining > 0 for s in t.segments):
                raise IOError(t.error or "Connections failed too many times")
            self._finish()
        except Exception as e:  # noqa: BLE001 - shown to the user
            t.status = "Error"
            t.error = str(e) or e.__class__.__name__
            self.manager.post_event("error", t)
        finally:
            for s in t.segments:
                s.active = False
            t.speed = 0.0
            t.running = False
            self.manager.save_soon()
            self.manager.task_finished(t)

    def _prepare(self):
        t = self.task
        os.makedirs(t.save_dir, exist_ok=True)
        fresh = not t.segments or not os.path.exists(t.part_path)
        if not fresh and t.resumable:
            # verify the link still serves the same file
            info = probe(t.url, t.referer, t.auth, t.headers)
            if info["size"] != t.size or not info["resumable"]:
                fresh = True
        if fresh:
            info = probe(t.url, t.referer, t.auth, t.headers)
            t.size = info["size"]
            t.resumable = bool(info["resumable"] and info["size"] > 0)
            t.remote = {"size": info["size"], "last_modified": info.get("last_modified", ""),
                        "etag": info.get("etag", "")}
            with open(t.part_path, "wb") as f:
                if t.size > 0:
                    f.truncate(t.size)
            with t.lock:
                if t.resumable:
                    n = max(1, min(t.conn_target, t.size // MIN_PIECE or 1))
                    step = t.size // n
                    t.segments = [Segment(i * step, (i + 1) * step if i < n - 1 else t.size) for i in range(n)]
                else:
                    t.segments = [Segment(0, t.size if t.size > 0 else None)]
        elif not t.resumable:
            with t.lock:
                t.segments = [Segment(0, t.size if t.size > 0 else None)]
            with open(t.part_path, "wb"):
                pass
        self.manager.save_soon()

    def _spawn(self, seg):
        seg.active = True
        seg.info = "Connecting..."
        th = threading.Thread(target=self._worker, args=(seg,), daemon=True)
        self.workers.append(th)
        th.start()

    def _tune(self, active_count):
        """Automatic connections: add 2 while that makes the download faster; settle when it stops helping
        or when the server says it's busy (HTTP 429/503)."""
        t = self.task
        a = self.auto
        if not a or not t.resumable:
            return
        now = time.monotonic()
        if t.server_busy:                   # keep backing off while the server keeps saying it's busy
            t.server_busy = False
            if now - a.get("busy_t", 0) > 1.0:
                a["busy_t"] = now
                t.conn_target = max(1, min(t.conn_target, active_count) - 2)
                a["settled"] = True
                t.conn_note = f"{t.conn_target} (automatic - the server asked for fewer)"
            return
        if a["settled"]:
            return
        if now - a["t"] < 1.5 or active_count < t.conn_target:
            return
        dl = t.downloaded
        speed = (dl - a["bytes"]) / (now - a["t"])
        a["t"], a["bytes"] = now, dl
        if a["warm"]:                       # the first window only warms the connections up
            a["warm"] = False
            return
        if a["best"] is None or speed > a["best"] * 1.10:
            a["best"], a["best_n"] = speed, t.conn_target
            if t.conn_target < t.max_conns:
                t.conn_target = min(t.max_conns, t.conn_target + 2)
                t.conn_note = f"{t.conn_target} (automatic - trying more)"
                a["warm"] = True
                return
        else:
            t.conn_target = a["best_n"]
        a["settled"] = True
        t.conn_note = f"{t.conn_target} (automatic - best for this server)"

    def _download_loop(self):
        t = self.task
        with t.lock:
            pending = [s for s in t.segments if s.remaining > 0]
        for s in pending[: t.conn_target]:
            self._spawn(s)
        while not t.stop_event.wait(0.15):
            with t.lock:
                active = [s for s in t.segments if s.active]
                idle = [s for s in t.segments if not s.active and s.remaining > 0 and s.retries < MAX_RETRIES]
                unfinished = [s for s in t.segments if s.remaining > 0]
            if not unfinished:
                break
            if not active and not idle:
                break
            self._tune(len(active))
            free = t.conn_target - len(active)
            for s in idle[:max(0, free)]:
                self._spawn(s)
                free -= 1
            if t.resumable:
                while free > 0:
                    new = self._split_biggest()
                    if not new:
                        break
                    self._spawn(new)
                    free -= 1
            self.manager.save_maybe()
        for th in self.workers:
            th.join(timeout=TIMEOUT + 5)

    def _split_biggest(self):
        t = self.task
        with t.lock:
            cands = [s for s in t.segments if s.active and s.end is not None and s.remaining >= 2 * MIN_PIECE]
            if not cands:
                return None
            big = max(cands, key=lambda s: s.remaining)
            mid = big.pos + big.remaining // 2
            new = Segment(mid, big.end)
            big.end = mid
            idx = t.segments.index(big)
            t.segments.insert(idx + 1, new)
            return new

    # worker ---------------------------------------------------------------
    def _worker(self, seg):
        t = self.task
        global_limiter = self.manager.limiter
        try:
            while not t.stop_event.is_set() and seg.remaining > 0:
                try:
                    if t.resumable:
                        r = t._request(seg.pos, seg.end)
                    else:
                        r = t._request()
                    with r:
                        if t.resumable and getattr(r, "status", 200) != 206:
                            raise IOError("Server stopped accepting ranges")
                        seg.info = "Receiving data..."
                        with open(t.part_path, "r+b") as f:
                            f.seek(seg.pos)
                            while not t.stop_event.is_set():
                                with t.lock:
                                    room = seg.remaining
                                if room <= 0:
                                    break
                                want = min(CHUNK, room)
                                if t.limiter.rate or global_limiter.rate:
                                    want = min(want, 16 * 1024)
                                data = r.read1(want) if hasattr(r, "read1") else r.read(want)
                                if not data:
                                    break
                                with t.lock:
                                    allowed = min(len(data), seg.remaining)
                                if allowed <= 0:
                                    break
                                f.write(data[:allowed] if allowed < len(data) else data)
                                with t.lock:
                                    seg.pos += allowed
                                t.limiter.consume(allowed)
                                global_limiter.consume(allowed)
                    if seg.end is None:
                        # unknown length: the end of the stream is the end of the file
                        with t.lock:
                            seg.end = seg.pos
                        t.size = seg.pos
                        break
                    if seg.remaining > 0 and not t.stop_event.is_set():
                        raise IOError("Connection closed early")
                except (urllib.error.HTTPError,) as e:
                    seg.retries += 1
                    seg.info = f"Server error {e.code}"
                    t.error = f"HTTP {e.code} {e.reason}"
                    if e.code in (401, 403, 404, 410) and seg.pos == seg.start:
                        seg.retries = MAX_RETRIES
                    if e.code in (429, 503):           # "too many connections": use fewer
                        t.server_busy = True
                    if seg.retries >= MAX_RETRIES or not t.resumable:
                        return
                    t.stop_event.wait(min(2 * seg.retries, 10))
                except netconf.ftplib.error_perm as e:      # FTP: no such file, no permission...
                    seg.info = f"FTP server: {e}"[:80]
                    t.error = f"FTP server: {e}"
                    seg.retries = MAX_RETRIES
                    return
                except Exception as e:  # noqa: BLE001
                    seg.retries += 1
                    seg.info = f"Retrying ({seg.retries}): {e}"[:80]
                    t.error = str(e)
                    if seg.retries >= MAX_RETRIES:
                        return
                    if not t.resumable:
                        with t.lock:
                            seg.pos = seg.start
                    t.stop_event.wait(min(2 * seg.retries, 10))
            if seg.remaining <= 0:
                seg.info = "Finished"
        finally:
            seg.active = False

    def _finish(self):
        t = self.task
        target = t.path
        if os.path.exists(target):
            if t.replace_existing:                  # a newer version from the synchronization queue
                try:
                    os.replace(t.part_path, target)
                except PermissionError:             # the old file is open somewhere: keep both
                    target = util.unique_path(target)
                    t.filename = os.path.basename(target)
            else:
                target = util.unique_path(target)
                t.filename = os.path.basename(target)
        if os.path.exists(t.part_path):
            os.replace(t.part_path, target)
        t.replace_existing = False
        t.size = os.path.getsize(target)
        with t.lock:
            t.segments = []
        self.manager.after_download(t)
        t.status = "Complete"
        t.completed_at = time.time()
        t.error = ""
        self.manager.post_event("complete", t)


class Queue:
    def __init__(self, name, max_parallel=2):
        self.name = name
        self.max_parallel = max_parallel
        self.running = False
        # scheduler
        self.schedule_start = False
        self.start_time = "23:00"
        self.daily = False
        self.days = [True] * 7      # Mon..Sun
        self.schedule_stop = False
        self.stop_time = "07:30"
        self.when_done = "nothing"  # nothing, exit, shutdown
        self.last_started_day = None
        self.last_stopped_day = None
        # synchronization: re-check finished files and download newer versions
        self.sync = name == "Synchronization queue"
        self.sync_every_hours = 24 if self.sync else 0
        self.last_sync = 0.0
        self.checking = False

    def to_json(self):
        return {k: getattr(self, k) for k in ("name", "max_parallel", "schedule_start", "start_time", "daily",
                                               "days", "schedule_stop", "stop_time", "when_done", "sync",
                                               "sync_every_hours", "last_sync")}

    @classmethod
    def from_json(cls, d):
        q = cls(d.get("name", "Main download queue"))
        for k, v in d.items():
            if hasattr(q, k):
                setattr(q, k, v)
        return q


DEFAULT_SETTINGS = {
    "max_conns": 8,
    "save_root": util.default_download_root(),
    "category_folders": True,
    "category_paths": {},
    "global_limit_on": False,
    "global_limit_kb": 500,
    "monitor_clipboard": True,
    "show_start_dialog": True,
    "show_progress_dialog": True,
    "show_complete_dialog": True,
    "show_categories": True,
    "show_toolbar": True,
    "video_to_mp4": True,          # save streams as .mp4 (needs ffmpeg for transport-stream videos)
    "use_ffmpeg": True,
    "ffmpeg_path": "",
    "video_button": True,          # browser shows 'Download this video' on playing videos
    "minimize_to_tray": True,
    "notify_on_complete": True,
    "sound_on_complete": True,
    "show_floating": False,
    "float_pos": None,
    "tray_hint_shown": False,
    "grabber_types": "zip rar 7z exe msi pdf mp3 mp4 mkv avi iso jpg png gif",
    # 1.4: network and safety
    "proxy_mode": "system",        # system, none, http, socks5
    "proxy_host": "",
    "proxy_port": 8080,
    "proxy_user": "",
    "proxy_password": "",          # protected with Windows DPAPI (see netconf.protect)
    "proxy_bypass": netconf.DEFAULT_BYPASS,
    "av_enabled": True,            # scan finished files (Microsoft Defender unless another program is set)
    "av_program": "",
    "av_args": "",
    "av_types": "",
    "verify_checksums": True,
    # 2.0
    "windows_certs": True,         # let Windows check certificates Python rejects (as browsers do)
    "auto_conns": True,            # find the best number of connections for each download
    "theme": "light",              # light, dark, system
    "language": "en",              # en, ar
    "keep_history": True,
}


class Manager:
    def __init__(self, data_dir, persist=True):
        self.data_dir = data_dir
        self.persist = persist
        self.tasks = []
        self.settings = dict(DEFAULT_SETTINGS)
        self.queues = [Queue("Main download queue", 2), Queue("Synchronization queue", 1)]
        self.limiter = RateLimiter(0)
        self.events = []
        self.events_lock = threading.Lock()
        self._dirty = False
        self._last_save = 0.0
        self.load()
        from .history import History
        self.history = History(data_dir if persist else None)
        self.apply_global_limit()
        if persist:                     # tests and the picture mode keep the default connections
            apply_network(self.settings)

    # ---- settings / persistence -------------------------------------------------
    @property
    def state_path(self):
        return os.path.join(self.data_dir, "downloads.json")

    def load(self):
        if not self.persist or not os.path.exists(self.state_path):
            return
        try:
            with open(self.state_path, "r", encoding="utf-8") as f:
                d = json.load(f)
            self.settings.update(d.get("settings", {}))
            self.tasks = [Task.from_json(x) for x in d.get("tasks", [])]
            for t in self.tasks:  # files sorted before the Images group existed
                if t.category == "General" and util.category_for(t.filename) == "Images":
                    t.category = "Images"
            qs = d.get("queues")
            if qs:
                self.queues = [Queue.from_json(q) for q in qs]
                for q in self.queues:      # queues saved before 1.4 learn their sync defaults
                    if q.name == "Synchronization queue" and "sync" not in next(
                            (x for x in qs if x.get("name") == q.name), {}):
                        q.sync, q.sync_every_hours = True, 24
        except Exception:  # noqa: BLE001 - a damaged file must not stop the app
            pass

    def save(self):
        if not self.persist:
            return
        try:
            os.makedirs(self.data_dir, exist_ok=True)
            d = {"settings": self.settings, "tasks": [t.to_json() for t in self.tasks],
                 "queues": [q.to_json() for q in self.queues]}
            tmp = self.state_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(d, f, indent=1)
            os.replace(tmp, self.state_path)
            self._dirty = False
            self._last_save = time.monotonic()
        except OSError:
            pass

    def save_soon(self):
        self._dirty = True

    def save_maybe(self):
        if time.monotonic() - self._last_save > 5:
            self._dirty = True

    def apply_global_limit(self):
        s = self.settings
        self.limiter.set_rate(s["global_limit_kb"] * 1024 if s["global_limit_on"] else 0)

    def save_dir_for(self, category):
        s = self.settings
        custom = s.get("category_paths", {}).get(category)
        if custom:
            return custom
        if s.get("category_folders", True) and category != "General":
            return os.path.join(s["save_root"], category)
        return s["save_root"]

    # ---- tasks -----------------------------------------------------------------
    def add(self, url, filename, save_dir, category=None, description="", referer="", auth=None,
            start=True, queue=None, size=-1, resumable=None, headers=None):
        taken = {t.path for t in self.tasks if t.status != "Complete"}
        path = util.unique_path(os.path.join(save_dir, util.safe_filename(filename)), taken)
        t = Task(url, save_dir, os.path.basename(path), category, description, referer, auth,
                 self.settings["max_conns"])
        t.headers = dict(headers or {})
        t.size = size
        t.resumable = resumable
        t.queue = queue
        self.tasks.append(t)
        self.save_soon()
        if start:
            self.start(t)
        elif queue:
            t.status = "Queued"
        return t

    def start(self, t):
        if t.active or t.status == "Complete":
            return
        t.max_conns = self.settings["max_conns"]
        if t.kind == "media":
            from .media import MediaRunner
            runner = MediaRunner(t, self)
        else:
            runner = DownloadRunner(t, self)
        t.status = "Connecting"
        t.running = True
        t.session_start = time.monotonic()
        t.thread = threading.Thread(target=runner.run, daemon=True)
        t.thread.start()

    def stop(self, t):
        if t.active:
            t.stop_event.set()
        elif t.status in ("Queued", "Connecting"):
            t.status = "Stopped"

    def stop_all(self):
        for q in self.queues:
            q.running = False
        for t in self.tasks:
            self.stop(t)

    def remove(self, t, delete_file=False):
        self.stop(t)
        if t.thread:
            t.thread.join(timeout=3)
        if t in self.tasks:
            self.tasks.remove(t)
        for p in ([t.part_path] + ([t.path] if delete_file and t.status == "Complete" else [])):
            try:
                if os.path.exists(p):
                    os.remove(p)
            except OSError:
                pass
        if t.kind == "media":
            shutil.rmtree(t.path + ".dcparts", ignore_errors=True)
        self.save_soon()

    def add_media(self, url, filename, save_dir, media, description="", referer="", headers=None,
                  start=True, queue=None, est_size=-1):
        """A streaming video (HLS/DASH). media = {"video": track, "audio": track|None, "quality": label}."""
        t = self.add(url, filename, save_dir, "Video", description, referer, None, start=False, queue=queue,
                     size=est_size, resumable=True, headers=headers)
        t.kind = "media"
        t.media = media
        if start:
            self.start(t)
        return t

    def redownload(self, t):
        self.stop(t)
        if t.thread:
            t.thread.join(timeout=3)
        if t.kind == "media":
            shutil.rmtree(t.path + ".dcparts", ignore_errors=True)
            t.media_total = t.media_done = t.media_bytes = 0
        with t.lock:
            t.segments = []
        try:
            if os.path.exists(t.part_path):
                os.remove(t.part_path)
        except OSError:
            pass
        t.status = "Stopped"
        t.size = -1
        self.start(t)

    def task_finished(self, t):
        if getattr(t, "session_start", None):
            t.active_seconds += time.monotonic() - t.session_start
            t.session_start = None
        self.pump_queues()

    # ---- after a download: checksum and virus scan ----------------------------------------------
    def after_download(self, t):
        from . import safety
        path = t.path
        t.checksum_result = ""
        if t.checksum_expected and self.settings.get("verify_checksums", True):
            algo, want = safety.clean_checksum(t.checksum_expected)
            if algo:
                t.status = "Verifying"
                got = safety.hash_file(path, (algo,))
                t.checksum_result = "OK" if got and got[algo] == want else "Mismatch"
                if t.checksum_result == "Mismatch":
                    self.post_event("checksum_bad", t)
        t.scan_result, t.scan_text = "", ""
        if safety.should_scan(self.settings, t.filename) and os.path.exists(path):
            t.status = "Scanning"
            t.scan_result, t.scan_text = safety.scan_file(path, self.settings)
            if t.scan_result == "threat":
                self.post_event("threat", t)

    # ---- synchronization queue: look for newer versions of finished files -------------------------
    def check_for_updates(self, qname, start_after=True):
        """On a thread: ask the server about every finished file in the queue; download the changed ones."""
        q = self.queue(qname)
        if q.checking:
            return
        q.checking = True

        def work():
            changed = 0
            try:
                for t in [x for x in self.tasks if x.queue == q.name]:
                    if t.status != "Complete" or t.kind == "media":
                        continue
                    t.sync_status = "Checking..."
                    try:
                        info = probe(t.url, t.referer, t.auth, t.headers)
                    except Exception as e:  # noqa: BLE001
                        t.sync_status = f"Check failed: {e}"[:80]
                        continue
                    old = t.remote or {}
                    new_size = info["size"]
                    differs = (
                        (new_size > 0 and new_size != (old.get("size") if old.get("size", -1) > 0 else t.size))
                        or (info.get("last_modified") and old.get("last_modified")
                            and info["last_modified"] != old["last_modified"])
                        or (info.get("etag") and old.get("etag") and info["etag"] != old["etag"]))
                    stamp = time.strftime("%b %d %H:%M")
                    if differs:
                        changed += 1
                        t.sync_status = f"New version found {stamp}"
                        t.replace_existing = True
                        with t.lock:
                            t.segments = []
                        t.size = -1
                        t.status = "Queued"
                    else:
                        t.sync_status = f"Up to date ({stamp})"
                        if not old:
                            t.remote = {"size": new_size, "last_modified": info.get("last_modified", ""),
                                        "etag": info.get("etag", "")}
            finally:
                q.last_sync = time.time()
                q.checking = False
                self.save_soon()
                self.post_event("sync_done", (q, changed))
                if start_after and any(t.queue == q.name and t.status in ("Queued", "Stopped", "Error")
                                       for t in self.tasks):
                    self.start_queue(q.name)

        threading.Thread(target=work, daemon=True).start()

    def sync_due(self):
        """Queues whose regular check is due now."""
        now = time.time()
        for q in self.queues:
            if q.sync and not q.last_sync:      # first check one full interval after the queue is set up
                q.last_sync = now
        return [q for q in self.queues
                if q.sync and q.sync_every_hours and not q.checking and now - (q.last_sync or 0) >= q.sync_every_hours * 3600
                and any(t.queue == q.name for t in self.tasks)]

    def post_event(self, kind, t):
        if kind == "complete" and self.settings.get("keep_history", True):
            if getattr(t, "session_start", None):          # count the session that just ended
                t.active_seconds += time.monotonic() - t.session_start
                t.session_start = None
            try:
                self.history.record(t)
            except Exception:  # noqa: BLE001 - history must never break a download
                pass
        with self.events_lock:
            self.events.append((kind, t))

    def take_events(self):
        with self.events_lock:
            ev, self.events = self.events, []
        return ev

    # ---- queues ----------------------------------------------------------------
    def queue(self, name):
        for q in self.queues:
            if q.name == name:
                return q
        return self.queues[0]

    def start_queue(self, name=None):
        q = self.queue(name or self.queues[0].name)
        q.running = True
        for t in self.tasks:
            if t.queue == q.name and t.status in ("Stopped", "Paused", "Error"):
                t.status = "Queued"
        self.pump_queues()

    def stop_queue(self, name=None):
        q = self.queue(name or self.queues[0].name)
        q.running = False
        for t in self.tasks:
            if t.queue == q.name:
                if t.active:
                    self.stop(t)
                elif t.status == "Queued":
                    t.status = "Stopped"

    def pump_queues(self):
        finished = []
        for q in self.queues:
            if not q.running:
                continue
            members = [t for t in self.tasks if t.queue == q.name]
            running = [t for t in members if t.active]
            waiting = [t for t in members if not t.active and t.status == "Queued"]
            for t in waiting[: max(0, q.max_parallel - len(running))]:
                self.start(t)
            if not running and not waiting:
                q.running = False
                finished.append(q)
        for q in finished:
            self.post_event("queue_done", q)

    def tick(self):
        for t in self.tasks:
            t.sample_speed()
        if self._dirty:
            self.save()

    def total_speed(self):
        return sum(t.speed for t in self.tasks if t.active)
