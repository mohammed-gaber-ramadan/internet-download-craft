"""Streaming video: HLS (.m3u8) and DASH (.mpd).

* reads the stream's playlists and lists the qualities (resolution, bit rate, estimated size)
* downloads the pieces ("segments") over many connections at once, with resume
* decrypts AES-128 streams (keys published by the stream itself, via Windows' own AES)
* joins the pieces into one file; separate video and audio are joined into one MP4 with
  ffmpeg when it is installed, or with the built-in fragmented-MP4 joiner
* DRM-protected videos (Widevine, PlayReady, FairPlay, SAMPLE-AES) are refused
"""
import ctypes
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from . import util

IS_WIN = sys.platform == "win32"
DRM_MESSAGE = ("This video is protected (DRM). Download Craft does not download protected videos.")


class MediaError(Exception):
    pass


# ============================================================================== networking
def fetch(url, headers=None, referer="", byterange=None, limit=None, timeout=30):
    from . import engine
    h = {"User-Agent": engine.USER_AGENT, "Accept": "*/*", "Accept-Encoding": "identity"}
    for k, v in (headers or {}).items():
        if k in ("Cookie", "User-Agent") and v:
            h[k] = v
    if referer:
        h["Referer"] = referer
        try:
            p = urllib.parse.urlsplit(referer)
            h["Origin"] = f"{p.scheme}://{p.netloc}"
        except ValueError:
            pass
    if byterange:
        length, offset = byterange
        h["Range"] = f"bytes={offset}-{offset + length - 1}"
    req = urllib.request.Request(url, headers=h)
    with engine._opener.open(req, timeout=timeout) as r:
        data = r.read(limit) if limit else r.read()
        return data, r.geturl(), r.headers.get("Content-Type", "")


# ============================================================================== AES-128 (Windows CNG)
class _Aes:
    def __init__(self):
        self.ok = False
        if not IS_WIN:
            return
        try:
            self.b = ctypes.windll.bcrypt
            self.alg = ctypes.c_void_p()
            if self.b.BCryptOpenAlgorithmProvider(ctypes.byref(self.alg), ctypes.c_wchar_p("AES"), None, 0):
                return
            mode = ctypes.create_unicode_buffer("ChainingModeCBC")
            if self.b.BCryptSetProperty(self.alg, ctypes.c_wchar_p("ChainingMode"), mode,
                                        ctypes.sizeof(mode), 0):
                return
            self.ok = True
        except (OSError, AttributeError):
            self.ok = False

    def _run(self, fn, key, iv, data, padding):
        if not self.ok:
            raise MediaError("This stream is encrypted and needs Windows to decrypt it.")
        hkey = ctypes.c_void_p()
        kb = ctypes.create_string_buffer(bytes(key), len(key))
        if self.b.BCryptGenerateSymmetricKey(self.alg, ctypes.byref(hkey), None, 0, kb, len(key), 0):
            raise MediaError("Bad decryption key")
        try:
            ivb = ctypes.create_string_buffer(bytes(iv), 16)
            inb = ctypes.create_string_buffer(bytes(data), len(data))
            size = len(data) + 16
            outb = ctypes.create_string_buffer(size)
            res = ctypes.c_ulong(0)
            st = fn(hkey, inb, len(data), None, ivb, 16, outb, size, ctypes.byref(res), 1 if padding else 0)
            if st:
                raise MediaError("Decryption failed")
            return outb.raw[:res.value]
        finally:
            self.b.BCryptDestroyKey(hkey)

    def decrypt(self, key, iv, data):
        try:
            return self._run(self.b.BCryptDecrypt, key, iv, data, True)
        except MediaError:
            if len(data) % 16:
                raise
            return self._run(self.b.BCryptDecrypt, key, iv, data, False)

    def encrypt(self, key, iv, data):
        return self._run(self.b.BCryptEncrypt, key, iv, data, True)


AES = _Aes()


# ============================================================================== HLS
_ATTR = re.compile(r'([A-Z0-9-]+)=("[^"]*"|[^,]*)')


def _attrs(s):
    return {k: v.strip('"') for k, v in _ATTR.findall(s)}


def parse_m3u8(text, base):
    lines = [ln.strip() for ln in text.replace("\r", "").split("\n")]
    if not lines or not lines[0].lstrip("\ufeff").startswith("#EXTM3U"):
        raise MediaError("This address is not a video stream playlist.")
    res = {"master": False, "variants": [], "audio": [], "segments": [], "endlist": False, "drm": False,
           "fmp4": False, "duration": 0.0}
    key, seq, mp, pending, dur, br_next = None, 0, None, None, None, 0
    byterange = None
    for ln in lines[1:]:
        if not ln:
            continue
        if ln.startswith("#EXT-X-STREAM-INF:"):
            pending = _attrs(ln.split(":", 1)[1])
            res["master"] = True
        elif ln.startswith("#EXT-X-MEDIA:"):
            a = _attrs(ln.split(":", 1)[1])
            if a.get("TYPE") == "AUDIO":
                res["audio"].append({"group": a.get("GROUP-ID", ""), "name": a.get("NAME", "Audio"),
                                     "language": a.get("LANGUAGE", ""), "default": a.get("DEFAULT") == "YES",
                                     "url": urllib.parse.urljoin(base, a["URI"]) if a.get("URI") else None})
        elif ln.startswith("#EXT-X-MEDIA-SEQUENCE:"):
            seq = int(ln.split(":", 1)[1] or 0)
        elif ln.startswith(("#EXT-X-KEY:", "#EXT-X-SESSION-KEY:")):
            a = _attrs(ln.split(":", 1)[1])
            method = a.get("METHOD", "NONE")
            fmt = a.get("KEYFORMAT", "identity")
            if method.startswith("SAMPLE-AES") or (method != "NONE" and fmt != "identity"):
                res["drm"] = True
            if ln.startswith("#EXT-X-KEY:"):
                key = None if method == "NONE" else {"uri": urllib.parse.urljoin(base, a.get("URI", "")),
                                                     "iv": a.get("IV")}
        elif ln.startswith("#EXT-X-MAP:"):
            a = _attrs(ln.split(":", 1)[1])
            r = None
            if a.get("BYTERANGE"):
                n, _, o = a["BYTERANGE"].partition("@")
                r = [int(n), int(o or 0)]
            mp = {"url": urllib.parse.urljoin(base, a["URI"]), "range": r}
            res["fmp4"] = True
        elif ln.startswith("#EXTINF:"):
            try:
                dur = float(ln.split(":", 1)[1].split(",")[0])
            except ValueError:
                dur = 0.0
        elif ln.startswith("#EXT-X-BYTERANGE:"):
            n, _, o = ln.split(":", 1)[1].partition("@")
            off = int(o) if o else br_next
            byterange = [int(n), off]
            br_next = off + int(n)
        elif ln.startswith("#EXT-X-ENDLIST") or ln == "#EXT-X-PLAYLIST-TYPE:VOD":
            res["endlist"] = True
        elif not ln.startswith("#"):
            url = urllib.parse.urljoin(base, ln)
            if pending is not None:
                res["variants"].append({
                    "url": url, "bandwidth": int(pending.get("AVERAGE-BANDWIDTH") or pending.get("BANDWIDTH") or 0),
                    "resolution": pending.get("RESOLUTION", ""), "codecs": pending.get("CODECS", ""),
                    "audio": pending.get("AUDIO"), "fps": pending.get("FRAME-RATE", "")})
                pending = None
            else:
                k = None
                if key:
                    iv = key["iv"]
                    k = {"uri": key["uri"], "iv": iv[2:] if iv and iv.lower().startswith("0x") else
                         "%032x" % seq}
                if url.lower().split("?")[0].endswith((".m4s", ".mp4", ".cmfv", ".cmfa")):
                    res["fmp4"] = True
                res["segments"].append({"url": url, "range": byterange, "key": k, "duration": dur or 0.0})
                res["duration"] += dur or 0.0
                seq += 1
                dur, byterange = None, None
    res["map"] = mp
    return res


# ============================================================================== DASH
def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _child(el, name):
    for c in el:
        if _local(c.tag) == name:
            return c
    return None


def _children(el, name):
    return [c for c in el if _local(c.tag) == name]


def _iso_duration(s):
    if not s:
        return 0.0
    m = re.match(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:([\d.]+)S)?)?", s)
    if not m:
        return 0.0
    d, h, mi, se = m.groups()
    return int(d or 0) * 86400 + int(h or 0) * 3600 + int(mi or 0) * 60 + float(se or 0)


def _fill(tpl, rep_id, bandwidth, number=None, t=None):
    def sub(m):
        name, width = m.group(1), m.group(3)
        if name == "":
            return "$"
        val = {"RepresentationID": rep_id, "Bandwidth": bandwidth, "Number": number, "Time": t}.get(name)
        if val is None:
            return m.group(0)
        return str(val).zfill(int(width)) if width and name != "RepresentationID" else str(val)
    return re.sub(r"\$(RepresentationID|Number|Bandwidth|Time|)(%0(\d+)d)?\$", sub, tpl)


def _base(el, base):
    b = _child(el, "BaseURL")
    return urllib.parse.urljoin(base, b.text.strip()) if b is not None and b.text else base


def parse_mpd(text, base):
    try:
        root = ET.fromstring(text)
    except ET.ParseError as e:
        raise MediaError(f"This video description could not be read ({e}).") from None
    if _local(root.tag) != "MPD":
        raise MediaError("This address is not a DASH video description.")
    live = root.get("type") == "dynamic"
    total = _iso_duration(root.get("mediaPresentationDuration"))
    drm = any(_local(e.tag) == "ContentProtection" for e in root.iter())
    base = _base(root, base)
    periods = _children(root, "Period")
    if not periods:
        raise MediaError("The video description has no content.")
    period = max(periods, key=lambda p: _iso_duration(p.get("duration")) or 0) if len(periods) > 1 else periods[0]
    pdur = _iso_duration(period.get("duration")) or total
    pbase = _base(period, base)
    video, audio = [], []
    for aset in _children(period, "AdaptationSet"):
        abase = _base(aset, pbase)
        a_tpl = _child(aset, "SegmentTemplate")
        for rep in _children(aset, "Representation"):
            mime = rep.get("mimeType") or aset.get("mimeType") or ""
            ctype = aset.get("contentType") or mime.split("/")[0]
            if ctype not in ("video", "audio"):
                continue
            rid, bw = rep.get("id", ""), int(rep.get("bandwidth") or 0)
            rbase = _base(rep, abase)
            tpl = _child(rep, "SegmentTemplate")
            attrs = dict(a_tpl.attrib) if a_tpl is not None else {}
            if tpl is not None:
                attrs.update(tpl.attrib)
            timeline_el = (tpl if tpl is not None and _child(tpl, "SegmentTimeline") is not None else a_tpl)
            item = {"id": rid, "bandwidth": bw, "width": int(rep.get("width") or aset.get("width") or 0),
                    "height": int(rep.get("height") or aset.get("height") or 0),
                    "codecs": rep.get("codecs") or aset.get("codecs") or "", "mime": mime,
                    "lang": aset.get("lang", ""), "init": None, "segments": [], "single": None}
            if attrs.get("media"):
                ts = int(attrs.get("timescale", 1))
                start = int(attrs.get("startNumber", 1))
                if attrs.get("initialization"):
                    item["init"] = {"url": urllib.parse.urljoin(rbase, _fill(attrs["initialization"], rid, bw)),
                                    "range": None}
                tl = _child(timeline_el, "SegmentTimeline") if timeline_el is not None else None
                if tl is not None:
                    t, n = 0, start
                    for s in _children(tl, "S"):
                        if s.get("t") is not None:
                            t = int(s.get("t"))
                        d, r = int(s.get("d")), int(s.get("r") or 0)
                        if r < 0:
                            r = max(0, math.ceil((pdur * ts - t) / d) - 1)
                        for _ in range(r + 1):
                            item["segments"].append({"url": urllib.parse.urljoin(
                                rbase, _fill(attrs["media"], rid, bw, n, t)), "range": None})
                            t += d
                            n += 1
                else:
                    d = int(attrs.get("duration") or 0)
                    if not d or not pdur:
                        raise MediaError("The video description does not say how long the video is.")
                    count = math.ceil(pdur * ts / d - 1e-9)
                    for n in range(start, start + count):
                        item["segments"].append({"url": urllib.parse.urljoin(
                            rbase, _fill(attrs["media"], rid, bw, n)), "range": None})
            elif _child(rep, "SegmentList") is not None or _child(aset, "SegmentList") is not None:
                sl = _child(rep, "SegmentList") or _child(aset, "SegmentList")
                ini = _child(sl, "Initialization")
                if ini is not None:
                    item["init"] = {"url": urllib.parse.urljoin(rbase, ini.get("sourceURL") or ""),
                                    "range": _range(ini.get("range"))}
                for su in _children(sl, "SegmentURL"):
                    item["segments"].append({"url": urllib.parse.urljoin(rbase, su.get("media") or ""),
                                             "range": _range(su.get("mediaRange"))})
            else:
                item["single"] = rbase          # one file (SegmentBase): downloaded in ranged chunks
            (video if ctype == "video" else audio).append(item)
    return {"live": live, "drm": drm, "duration": pdur, "video": video, "audio": audio}


def _range(s):
    if not s:
        return None
    a, _, b = s.partition("-")
    return [int(b) - int(a) + 1, int(a)]


# ============================================================================== describing a stream
def kind_of(url, content_type="", text=""):
    path = urllib.parse.urlsplit(url).path.lower()
    ct = (content_type or "").lower()
    if path.endswith(".m3u8") or "mpegurl" in ct or text.lstrip("\ufeff").startswith("#EXTM3U"):
        return "hls"
    if path.endswith(".mpd") or "dash+xml" in ct or "<MPD" in text[:2000]:
        return "dash"
    return None


def _label(height, bw):
    q = f"{height}p" if height else "Unknown"
    return f"{q}  ({bw / 1e6:.1f} Mbps)" if bw else q


def describe(url, headers=None, referer=""):
    """Read a stream and list its qualities. Returns a dict (see the keys below)."""
    data, final, ctype = fetch(url, headers, referer, limit=8 * 1024 * 1024)
    text = data.decode("utf-8", "replace")
    kind = kind_of(final, ctype, text)
    info = {"kind": kind, "url": final, "qualities": [], "audios": [], "duration": 0.0, "container": "mp4",
            "drm": False, "live": False}
    if kind == "hls":
        pl = parse_m3u8(text, final)
        info["drm"] = pl["drm"]
        if pl["master"]:
            variants = sorted(pl["variants"], key=lambda v: v["bandwidth"], reverse=True)
            if not variants:
                raise MediaError("The stream lists no video.")
            best, _, _ = fetch(variants[0]["url"], headers, referer, limit=8 * 1024 * 1024)
            sub = parse_m3u8(best.decode("utf-8", "replace"), variants[0]["url"])
            info["drm"] = info["drm"] or sub["drm"]
            info["live"] = not sub["endlist"]
            info["duration"] = sub["duration"]
            info["container"] = "mp4" if sub["fmp4"] else "ts"
            seen = set()
            for v in variants:
                h = int(v["resolution"].split("x")[1]) if "x" in v["resolution"] else 0
                key = (v["resolution"], v["bandwidth"])
                if key in seen:
                    continue
                seen.add(key)
                group = [a for a in pl["audio"] if a["group"] == v["audio"] and a["url"]]
                info["qualities"].append({
                    "label": _label(h, v["bandwidth"]), "height": h, "resolution": v["resolution"],
                    "bandwidth": v["bandwidth"], "est_size": int(v["bandwidth"] * info["duration"] / 8),
                    "video": {"type": "hls", "url": v["url"]}, "audio_group": v["audio"] if group else None})
            for a in pl["audio"]:
                if a["url"]:
                    info["audios"].append({"label": a["name"] + (f" ({a['language']})" if a["language"] else ""),
                                           "group": a["group"], "default": a["default"],
                                           "track": {"type": "hls", "url": a["url"]}})
        else:
            info["live"] = not pl["endlist"]
            info["duration"] = pl["duration"]
            info["container"] = "mp4" if pl["fmp4"] else "ts"
            info["qualities"].append({"label": "Original quality", "height": 0, "resolution": "",
                                      "bandwidth": 0, "est_size": -1, "video": {"type": "hls", "url": final},
                                      "audio_group": None})
    elif kind == "dash":
        mpd = parse_mpd(text, final)
        info.update(drm=mpd["drm"], live=mpd["live"], duration=mpd["duration"], container="mp4")
        for v in sorted(mpd["video"], key=lambda r: (r["height"], r["bandwidth"]), reverse=True):
            info["qualities"].append({
                "label": _label(v["height"], v["bandwidth"]), "height": v["height"],
                "resolution": f"{v['width']}x{v['height']}" if v["width"] else "", "bandwidth": v["bandwidth"],
                "est_size": int(v["bandwidth"] * mpd["duration"] / 8), "video": _dash_track(v),
                "audio_group": "dash" if mpd["audio"] else None})
        for a in sorted(mpd["audio"], key=lambda r: r["bandwidth"], reverse=True):
            info["audios"].append({"label": f"{a['lang'] or 'Audio'}  ({a['bandwidth'] // 1000} kbps)",
                                   "group": "dash", "default": False, "track": _dash_track(a),
                                   "bandwidth": a["bandwidth"]})
        if info["audios"]:
            info["audios"][0]["default"] = True
        if not info["qualities"] and info["audios"]:        # audio-only stream
            a = info["audios"][0]
            info["qualities"].append({"label": "Audio only", "height": 0, "resolution": "", "bandwidth": 0,
                                      "est_size": int(a.get("bandwidth", 0) * mpd["duration"] / 8),
                                      "video": a["track"], "audio_group": None})
    else:
        raise MediaError("This address is not a streaming video (HLS or DASH).")
    if info["drm"]:
        raise MediaError(DRM_MESSAGE)
    if info["live"]:
        raise MediaError("This is a live stream. Recording live streams is not supported yet.")
    if not info["qualities"]:
        raise MediaError("No video was found in this stream.")
    return info


def _dash_track(rep):
    if rep["single"]:
        return {"type": "single", "url": rep["single"]}
    return {"type": "dash", "init": rep["init"], "segments": rep["segments"]}


# ============================================================================== planning a download
def resolve_track(track, headers, referer):
    """Turn a track into {'init': piece|None, 'pieces': [...]} with every piece's address."""
    if track["type"] == "hls":
        data, final, _ = fetch(track["url"], headers, referer, limit=16 * 1024 * 1024)
        pl = parse_m3u8(data.decode("utf-8", "replace"), final)
        if pl["drm"]:
            raise MediaError(DRM_MESSAGE)
        if pl["master"]:
            v = max(pl["variants"], key=lambda x: x["bandwidth"])
            return resolve_track({"type": "hls", "url": v["url"]}, headers, referer)
        if not pl["endlist"]:
            raise MediaError("This is a live stream. Recording live streams is not supported yet.")
        return {"init": pl["map"], "pieces": [{"url": s["url"], "range": s["range"], "key": s["key"]}
                                              for s in pl["segments"]], "fmp4": pl["fmp4"]}
    if track["type"] == "dash":
        return {"init": track["init"], "pieces": [dict(p, key=None) for p in track["segments"]], "fmp4": True}
    # one big file: split into 2 MB ranges so several connections share it
    from . import engine
    info = engine.probe(track["url"], referer, None, headers)
    size = info["size"]
    if size <= 0 or not info["resumable"]:
        return {"init": None, "pieces": [{"url": track["url"], "range": None, "key": None}], "fmp4": True}
    step = 2 * 1024 * 1024
    return {"init": None, "fmp4": True,
            "pieces": [{"url": track["url"], "range": [min(step, size - o), o], "key": None}
                       for o in range(0, size, step)]}


# ============================================================================== ffmpeg
def find_ffmpeg(settings=None):
    if settings is not None and not settings.get("use_ffmpeg", True):
        return None
    p = (settings or {}).get("ffmpeg_path")
    if p and os.path.exists(p):
        return p
    p = shutil.which("ffmpeg")
    if p:
        return p
    if IS_WIN:
        local = os.environ.get("LOCALAPPDATA", "")
        pk = os.path.join(local, "Microsoft", "WinGet", "Packages")
        if os.path.isdir(pk):
            for d in os.listdir(pk):
                if d.lower().startswith("gyan.ffmpeg"):
                    for root, _dirs, files in os.walk(os.path.join(pk, d)):
                        if "ffmpeg.exe" in files:
                            return os.path.join(root, "ffmpeg.exe")
        for c in (r"C:\ffmpeg\bin\ffmpeg.exe", os.path.join(os.environ.get("ProgramFiles", ""), "ffmpeg", "bin",
                                                             "ffmpeg.exe")):
            if os.path.exists(c):
                return c
    return None


def run_ffmpeg(ffmpeg, inputs, out):
    args = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y"]
    for i in inputs:
        args += ["-i", i]
    args += ["-map", "0"] + (["-map", "1"] if len(inputs) > 1 else []) + ["-c", "copy"]
    if out.lower().endswith(".mp4"):
        args += ["-movflags", "+faststart"]
        if any(i.lower().endswith((".ts", ".aac")) for i in inputs):
            args += ["-bsf:a", "aac_adtstoasc"]
    args.append(out)
    flags = 0x08000000 if IS_WIN else 0
    r = subprocess.run(args, capture_output=True, text=True, creationflags=flags)
    if r.returncode != 0:
        raise MediaError("ffmpeg could not join the video: " + (r.stderr.strip().splitlines() or ["?"])[-1])


# ============================================================================== fragmented MP4 joiner
def _boxes(f, start, end):
    """Yield (type, offset, size, header_size) for boxes in a file between start and end."""
    pos = start
    while pos + 8 <= end:
        f.seek(pos)
        hdr = f.read(16)
        size, typ = struct.unpack(">I4s", hdr[:8])
        hs = 8
        if size == 1:
            size = struct.unpack(">Q", hdr[8:16])[0]
            hs = 16
        elif size == 0:
            size = end - pos
        if size < hs:
            break
        yield typ.decode("latin-1"), pos, size, hs
        pos += size


def _mem_boxes(buf, start, end):
    pos = start
    while pos + 8 <= end:
        size, typ = struct.unpack(">I4s", buf[pos:pos + 8])
        hs = 8
        if size == 1:
            size = struct.unpack(">Q", buf[pos + 8:pos + 16])[0]
            hs = 16
        elif size == 0:
            size = end - pos
        if size < hs:
            break
        yield typ.decode("latin-1"), pos, size, hs
        pos += size


def _box(typ, payload):
    return struct.pack(">I4s", 8 + len(payload), typ.encode()) + payload


def _track_info(moov):
    """track_ID and timescale of the first track in a moov payload (bytes)."""
    for t, p, s, h in _mem_boxes(moov, 0, len(moov)):
        if t == "trak":
            tid, ts = 1, 1
            for t2, p2, s2, h2 in _mem_boxes(moov, p + h, p + s):
                if t2 == "tkhd":
                    v = moov[p2 + h2]
                    tid = struct.unpack(">I", moov[p2 + h2 + (20 if v == 1 else 12):][:4])[0]
                if t2 == "mdia":
                    for t3, p3, s3, h3 in _mem_boxes(moov, p2 + h2, p2 + s2):
                        if t3 == "mdhd":
                            v = moov[p3 + h3]
                            ts = struct.unpack(">I", moov[p3 + h3 + (20 if v == 1 else 12):][:4])[0]
            return tid, ts
    return 1, 1


def _set_track_id(buf, box_type, new_id, start, end):
    """Rewrite the track_ID inside every box_type (tkhd/trex/tfhd) found below start..end (in place)."""
    for t, p, s, h in _mem_boxes(buf, start, end):
        if t == box_type:
            v = buf[p + h]
            off = p + h + ((20 if v == 1 else 12) if t == "tkhd" else 4)
            buf[off:off + 4] = struct.pack(">I", new_id)
        elif t in ("moov", "trak", "mvex", "moof", "traf", "mdia"):
            _set_track_id(buf, box_type, new_id, p + h, p + s)


def _tfdt(buf):
    for t, p, s, h in _mem_boxes(buf, 8, len(buf)):
        if t == "traf":
            for t2, p2, s2, h2 in _mem_boxes(buf, p + h, p + s):
                if t2 == "tfdt":
                    v = buf[p2 + h2]
                    return struct.unpack(">Q" if v == 1 else ">I", buf[p2 + h2 + 4:p2 + h2 + (12 if v == 1 else 8)])[0]
    return 0


def _index(path):
    """ftyp bytes, moov bytes, and [(offset, size, decode_time)] of each moof+mdat fragment."""
    frags, ftyp, moov = [], None, None
    with open(path, "rb") as f:
        end = os.path.getsize(path)
        boxes = list(_boxes(f, 0, end))
        i = 0
        while i < len(boxes):
            t, p, s, h = boxes[i]
            if t == "ftyp" and ftyp is None:
                f.seek(p)
                ftyp = f.read(s)
            elif t == "moov" and moov is None:
                f.seek(p)
                moov = bytearray(f.read(s))
            elif t == "moof":
                f.seek(p)
                head = bytearray(f.read(s))
                j = i + 1
                while j < len(boxes) and boxes[j][0] not in ("mdat", "moof"):
                    j += 1
                if j < len(boxes) and boxes[j][0] == "mdat":
                    frags.append((p, boxes[j][1] + boxes[j][2] - p, _tfdt(head)))
                    i = j + 1
                    continue
            i += 1
    if moov is None:
        raise MediaError("The video pieces are not in MP4 format.")
    return ftyp, moov, frags


def merge_fmp4(video_path, audio_path, out_path):
    """Join a fragmented-MP4 video track and audio track into one MP4 (no re-encoding)."""
    vftyp, vmoov, vfr = _index(video_path)
    _aftyp, amoov, afr = _index(audio_path)
    vid, vts = _track_info(bytes(vmoov[8:]))
    _aid, ats = _track_info(bytes(amoov[8:]))
    new_id = vid + 1
    _set_track_id(amoov, "tkhd", new_id, 8, len(amoov))
    _set_track_id(amoov, "trex", new_id, 8, len(amoov))
    # pieces of the new moov: everything from the video moov, the audio trak, both trex
    vparts, a_trak, a_trex, v_mvex_children = [], None, None, []
    for t, p, s, h in _mem_boxes(vmoov, 8, len(vmoov)):
        if t == "mvex":
            v_mvex_children = [bytes(vmoov[p2:p2 + s2]) for _t2, p2, s2, _h2 in _mem_boxes(vmoov, p + h, p + s)]
            vparts.append(("mvex", None))
        elif t == "mvhd":
            mv = bytearray(vmoov[p:p + s])
            mv[-4:] = struct.pack(">I", new_id + 1)          # next_track_ID
            vparts.append(("mvhd", bytes(mv)))
        else:
            vparts.append((t, bytes(vmoov[p:p + s])))
    for t, p, s, h in _mem_boxes(amoov, 8, len(amoov)):
        if t == "trak" and a_trak is None:
            a_trak = bytes(amoov[p:p + s])
        elif t == "mvex":
            for t2, p2, s2, _h2 in _mem_boxes(amoov, p + h, p + s):
                if t2 == "trex" and a_trex is None:
                    a_trex = bytes(amoov[p2:p2 + s2])
    if a_trak is None:
        raise MediaError("The audio pieces have no audio track.")
    last_trak = max((i for i, x in enumerate(vparts) if x[0] == "trak"), default=len(vparts) - 1)
    out_moov = b""
    for i, (t, data) in enumerate(vparts):
        out_moov += _box("mvex", b"".join(v_mvex_children) + (a_trex or b"")) if t == "mvex" else data
        if i == last_trak:
            out_moov += a_trak
    moov_box = _box("moov", out_moov)
    # fragments in decode-time order, renumbered
    items = [(d / max(vts, 1), video_path, off, size, None) for off, size, d in vfr]
    items += [(d / max(ats, 1), audio_path, off, size, new_id) for off, size, d in afr]
    items.sort(key=lambda x: x[0])
    tmp = out_path + ".tmp"
    with open(tmp, "wb") as out, open(video_path, "rb") as fv, open(audio_path, "rb") as fa:
        out.write(vftyp or _box("ftyp", b"isom\x00\x00\x02\x00isomiso6mp41"))
        out.write(moov_box)
        seq = 1
        for _t, src, off, size, tid in items:
            f = fv if src == video_path else fa
            f.seek(off)
            msize, _ = struct.unpack(">I4s", f.read(8))
            f.seek(off)
            moof = bytearray(f.read(msize))
            for t, p, s, h in _mem_boxes(moof, 8, len(moof)):
                if t == "mfhd":
                    moof[p + h + 4:p + h + 8] = struct.pack(">I", seq)
            if tid:
                _set_track_id(moof, "tfhd", tid, 8, len(moof))
            out.write(moof)
            left = size - msize
            while left > 0:
                chunk = f.read(min(left, 4 * 1024 * 1024))
                if not chunk:
                    break
                out.write(chunk)
                left -= len(chunk)
            seq += 1
    os.replace(tmp, out_path)


# ============================================================================== the runner
class MediaRunner:
    """Downloads a media task: every piece of every track over several connections, then joins them."""

    def __init__(self, task, manager):
        self.task = task
        self.manager = manager
        self.keys = {}
        self.keys_lock = threading.Lock()

    @property
    def parts_dir(self):
        return self.task.path + ".dcparts"

    def run(self):
        t = self.task
        t.stop_event.clear()
        t.status = "Connecting"
        t.error = ""
        t.last_try = time.time()
        t.resumable = True
        t.limiter.set_rate(t.speed_limit)
        try:
            os.makedirs(self.parts_dir, exist_ok=True)
            plan = self._plan()
            if t.stop_event.is_set():
                t.status = "Paused"
                return
            t.status = "Downloading"
            self._download(plan)
            if t.stop_event.is_set():
                t.status = "Paused"
                return
            if t.media_done < t.media_total:
                raise MediaError(t.error or "Some video pieces could not be downloaded.")
            t.status = "Joining"
            for i in range(len(t.media_workers)):
                t.media_workers[i] = "Joining the pieces..."
            self._join(plan)
            self.manager.after_download(t)
            t.status = "Complete"
            t.completed_at = time.time()
            t.error = ""
            shutil.rmtree(self.parts_dir, ignore_errors=True)
            self.manager.post_event("complete", t)
        except Exception as e:  # noqa: BLE001 - shown to the user
            t.status = "Error"
            t.error = str(e) or e.__class__.__name__
            self.manager.post_event("error", t)
        finally:
            t.speed = 0.0
            t.running = False
            t.media_workers = []
            self.manager.save_soon()
            self.manager.task_finished(t)

    # ---------------------------------------------------------------- plan
    def _plan(self):
        t = self.task
        p = os.path.join(self.parts_dir, "plan.json")
        if os.path.exists(p):
            try:
                with open(p, encoding="utf-8") as f:
                    plan = json.load(f)
                self._count(plan)
                return plan
            except (OSError, ValueError):
                pass
        m = t.media
        tracks = [dict(resolve_track(m["video"], t.headers, t.referer), name="video")]
        if m.get("audio"):
            tracks.append(dict(resolve_track(m["audio"], t.headers, t.referer), name="audio"))
        limit = m.get("limit_pieces")       # used by tests
        if limit:
            for tr in tracks:
                tr["pieces"] = tr["pieces"][:limit]
        plan = {"tracks": tracks}
        with open(p, "w", encoding="utf-8") as f:
            json.dump(plan, f)
        self._count(plan)
        return plan

    def _piece_path(self, ti, pi):
        return os.path.join(self.parts_dir, f"{ti}_{pi:06d}.bin")

    def _count(self, plan):
        t = self.task
        total, done, nbytes = 0, 0, 0
        state = []
        for ti, tr in enumerate(plan["tracks"]):
            for pi in range(len(tr["pieces"])):
                total += 1
                fp = self._piece_path(ti, pi)
                if os.path.exists(fp):
                    done += 1
                    nbytes += os.path.getsize(fp)
                    state.append(2)
                else:
                    state.append(0)
        with t.lock:
            t.media_total, t.media_done, t.media_bytes = total, done, nbytes
            t.media_state = bytearray(state)

    # ---------------------------------------------------------------- download
    def _download(self, plan):
        t = self.task
        jobs = []
        flat = 0
        for ti, tr in enumerate(plan["tracks"]):
            if tr.get("init"):
                ip = os.path.join(self.parts_dir, f"{ti}_init.bin")
                if not os.path.exists(ip):
                    data, _, _ = fetch(tr["init"]["url"], t.headers, t.referer, tr["init"].get("range"))
                    with open(ip + ".tmp", "wb") as f:
                        f.write(data)
                    os.replace(ip + ".tmp", ip)
            for pi, piece in enumerate(tr["pieces"]):
                if t.media_state[flat] != 2:
                    jobs.append((ti, pi, flat, piece))
                flat += 1
        lock = threading.Lock()
        n = max(1, min(t.max_conns, len(jobs)))
        t.media_workers = ["Connecting..."] * n
        failures = []

        def worker(w):
            while not t.stop_event.is_set():
                with lock:
                    if not jobs:
                        break
                    job = jobs.pop(0)
                ti, pi, flat_i, piece = job
                t.media_state[flat_i] = 1
                ok = False
                for attempt in range(1, 9):
                    if t.stop_event.is_set():
                        break
                    try:
                        t.media_workers[w] = f"Piece {flat_i + 1} of {t.media_total} - receiving data..."
                        self._get_piece(ti, pi, piece, w)
                        ok = True
                        break
                    except Exception as e:  # noqa: BLE001
                        t.media_workers[w] = f"Piece {flat_i + 1}: retrying ({attempt}) - {e}"[:90]
                        t.error = str(e)
                        t.stop_event.wait(min(2 * attempt, 10))
                if ok:
                    t.media_state[flat_i] = 2
                    with t.lock:
                        t.media_done += 1
                else:
                    t.media_state[flat_i] = 0
                    if not t.stop_event.is_set():
                        failures.append(flat_i)
            t.media_workers[w] = "Finished" if not t.stop_event.is_set() else "Paused"

        threads = [threading.Thread(target=worker, args=(i,), daemon=True) for i in range(n)]
        for th in threads:
            th.start()
        for th in threads:
            while th.is_alive():
                th.join(0.3)
                self.manager.save_maybe()

    def _get_piece(self, ti, pi, piece, w):
        t = self.task
        from . import engine
        headers = {"User-Agent": engine.USER_AGENT, "Accept": "*/*", "Accept-Encoding": "identity"}
        for k, v in (t.headers or {}).items():
            if k in ("Cookie", "User-Agent") and v:
                headers[k] = v
        if t.referer:
            headers["Referer"] = t.referer
        if piece.get("range"):
            length, offset = piece["range"]
            headers["Range"] = f"bytes={offset}-{offset + length - 1}"
        req = urllib.request.Request(piece["url"], headers=headers)
        chunks = []
        got = 0
        with engine._opener.open(req, timeout=engine.TIMEOUT) as r:
            while not t.stop_event.is_set():
                data = r.read1(256 * 1024) if hasattr(r, "read1") else r.read(256 * 1024)
                if not data:
                    break
                chunks.append(data)
                got += len(data)
                with t.lock:
                    t.media_bytes += len(data)
                t.limiter.consume(len(data))
                self.manager.limiter.consume(len(data))
        if t.stop_event.is_set():
            with t.lock:
                t.media_bytes -= got
            raise MediaError("stopped")
        body = b"".join(chunks)
        if piece.get("key"):
            body = AES.decrypt(self._key(piece["key"]["uri"]), bytes.fromhex(piece["key"]["iv"].zfill(32)), body)
        fp = self._piece_path(ti, pi)
        with open(fp + ".tmp", "wb") as f:
            f.write(body)
        os.replace(fp + ".tmp", fp)
        with t.lock:                       # count what is stored (decryption may trim padding)
            t.media_bytes += len(body) - got

    def _key(self, uri):
        with self.keys_lock:
            if uri not in self.keys:
                data, _, _ = fetch(uri, self.task.headers, self.task.referer, limit=64)
                if len(data) != 16:
                    raise MediaError("The stream's decryption key could not be read.")
                self.keys[uri] = data
            return self.keys[uri]

    # ---------------------------------------------------------------- join
    def _join(self, plan):
        t = self.task
        outs = []
        for ti, tr in enumerate(plan["tracks"]):
            ext = ".mp4" if tr.get("fmp4") else ".ts"
            out = os.path.join(self.parts_dir, f"{tr['name']}{ext}")
            with open(out, "wb") as o:
                ip = os.path.join(self.parts_dir, f"{ti}_init.bin")
                if os.path.exists(ip):
                    with open(ip, "rb") as f:
                        shutil.copyfileobj(f, o)
                for pi in range(len(tr["pieces"])):
                    with open(self._piece_path(ti, pi), "rb") as f:
                        shutil.copyfileobj(f, o, 4 * 1024 * 1024)
            outs.append(out)
        ff = find_ffmpeg(self.manager.settings)
        want_mp4 = self.manager.settings.get("video_to_mp4", True)
        root, _ = os.path.splitext(t.path)
        if len(outs) == 1:
            src = outs[0]
            if src.endswith(".ts") and ff and want_mp4:
                final = util.unique_path(root + ".mp4")
                run_ffmpeg(ff, [src], final)
            else:
                final = util.unique_path(root + os.path.splitext(src)[1])
                os.replace(src, final)
        else:
            final = util.unique_path(root + ".mp4")
            if ff:
                run_ffmpeg(ff, outs, final)
            elif all(o.endswith(".mp4") for o in outs):
                merge_fmp4(outs[0], outs[1], final)
            else:
                # no ffmpeg and transport-stream pieces: keep video and audio side by side
                final = util.unique_path(root + os.path.splitext(outs[0])[1])
                os.replace(outs[0], final)
                os.replace(outs[1], util.unique_path(root + " (audio)" + os.path.splitext(outs[1])[1]))
        t.filename = os.path.basename(final)
        t.size = os.path.getsize(final)
