"""Version 1.3: streaming video (HLS / DASH).

Run:  python tests/media_test.py          (local streams only)
      python tests/media_test.py --net    (also real public test streams, checked with ffprobe)
"""
import json
import os
import shutil
import struct
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from dlcraft import engine, media  # noqa: E402

OUT = os.path.join(HERE, "out_media")
fails = 0


def check(name, cond, extra=""):
    global fails
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra and not cond else ""))
    fails += 0 if cond else 1


# ------------------------------------------------------------------ synthetic fragmented MP4
def box(t, p):
    return struct.pack(">I4s", 8 + len(p), t.encode()) + p


def full(t, v, p):
    return box(t, bytes([v, 0, 0, 0]) + p)


def init_seg(track_id, timescale, handler):
    mvhd = full("mvhd", 0, b"\0" * 8 + struct.pack(">II", timescale, 0) + b"\0" * 76 + struct.pack(">I", track_id + 1))
    tkhd = full("tkhd", 0, b"\0" * 8 + struct.pack(">I", track_id) + b"\0" * 68)
    mdhd = full("mdhd", 0, b"\0" * 8 + struct.pack(">II", timescale, 0) + b"\0" * 4)
    hdlr = full("hdlr", 0, b"\0" * 4 + handler.encode() + b"\0" * 13)
    trak = box("trak", tkhd + box("mdia", mdhd + hdlr))
    trex = full("trex", 0, struct.pack(">IIIII", track_id, 1, 0, 0, 0))
    return box("ftyp", b"isom\0\0\0\1isom") + box("moov", mvhd + trak + box("mvex", trex))


def fragment(track_id, seq, t, payload):
    traf = box("traf", full("tfhd", 0, struct.pack(">I", track_id)) + full("tfdt", 1, struct.pack(">Q", t)))
    return box("moof", full("mfhd", 0, struct.pack(">I", seq)) + traf) + box("mdat", payload)


# ------------------------------------------------------------------ local server
FILES = {}
KEY = bytes(range(16))


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_GET(self):
        path = self.path.split("?")[0]
        data = FILES.get(path)
        if data is None:
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        a, b = 0, len(data) - 1
        rng = self.headers.get("Range")
        if rng:
            s, e = rng.split("=")[1].split("-")
            a, b = int(s), int(e) if e else len(data) - 1
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {a}-{b}/{len(data)}")
        else:
            self.send_response(200)
        self.send_header("Content-Length", str(b - a + 1))
        self.end_headers()
        self.wfile.write(data[a:b + 1])


def run_task(m, t, secs=120):
    end = time.time() + secs
    while time.time() < end and (t.active or t.status in ("Connecting",)):
        time.sleep(0.1)
    return t


def local_tests(base):
    m = engine.Manager(None, persist=False)
    m.settings["use_ffmpeg"] = False
    # --- HLS: master + encrypted TS variant + byte-range variant ---------------------------
    plain = [os.urandom(100_000 + i * 997) for i in range(25)]
    FILES["/hls/key.bin"] = KEY
    lines = ["#EXTM3U", "#EXT-X-VERSION:3", "#EXT-X-TARGETDURATION:4", "#EXT-X-MEDIA-SEQUENCE:0",
             '#EXT-X-KEY:METHOD=AES-128,URI="key.bin"']
    for i, p in enumerate(plain):
        FILES[f"/hls/hi/seg{i}.ts"] = media.AES.encrypt(KEY, (i).to_bytes(16, "big"), p)
        lines += ["#EXTINF:4.0,", f"hi/seg{i}.ts"]
    lines.append("#EXT-X-ENDLIST")
    FILES["/hls/hi.m3u8"] = "\n".join(lines).encode()
    big = b"".join(plain)
    FILES["/hls/lo/all.ts"] = big
    lo = ["#EXTM3U", "#EXT-X-TARGETDURATION:4"]
    off = 0
    for p in plain:
        lo += ["#EXTINF:4.0,", f"#EXT-X-BYTERANGE:{len(p)}@{off}", "lo/all.ts"]
        off += len(p)
    FILES["/hls/lo.m3u8"] = "\n".join(lo + ["#EXT-X-ENDLIST"]).encode()
    FILES["/hls/master.m3u8"] = ("#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=5000000,RESOLUTION=1920x1080\nhi.m3u8\n"
                                 "#EXT-X-STREAM-INF:BANDWIDTH=800000,RESOLUTION=640x360\nlo.m3u8\n").encode()
    info = media.describe(base + "/hls/master.m3u8")
    check("HLS: two qualities listed, best first",
          [q["height"] for q in info["qualities"]] == [1080, 360], str([q["label"] for q in info["qualities"]]))
    check("HLS: length 100 s and size estimated", abs(info["duration"] - 100) < 0.1 and info["qualities"][0]["est_size"] > 0)
    for qi, name in ((0, "encrypted 1080p"), (1, "byte-range 360p")):
        q = info["qualities"][qi]
        t = m.add_media(base + "/hls/master.m3u8", f"clip-{qi}.ts", OUT, {"video": q["video"], "audio": None},
                        est_size=q["est_size"])
        run_task(m, t)
        ok = t.status == "Complete" and open(t.path, "rb").read() == big
        check(f"HLS {name}: downloaded in pieces, decrypted, joined byte-exact", ok, f"{t.status} {t.error}")
    # --- pause / resume ---
    t = m.add_media(base + "/hls/master.m3u8", "clip-resume.ts", OUT,
                    {"video": info["qualities"][0]["video"], "audio": None})
    m.settings["max_conns"] = 2
    while t.media_done < 5 and t.active:
        time.sleep(0.01)
    m.stop(t)
    while t.active:
        time.sleep(0.05)
    paused_at = t.media_done
    m.settings["max_conns"] = 8
    m.start(t)
    run_task(m, t)
    check(f"HLS pause at piece {paused_at} and resume", t.status == "Complete" and open(t.path, "rb").read() == big)
    # --- protection is refused ---
    FILES["/hls/drm.m3u8"] = (b'#EXTM3U\n#EXT-X-KEY:METHOD=SAMPLE-AES,URI="skd://x",KEYFORMAT="com.apple.streamingkeydelivery"\n'
                              b"#EXTINF:4,\na.ts\n#EXT-X-ENDLIST\n")
    try:
        media.describe(base + "/hls/drm.m3u8")
        check("DRM-protected stream refused", False)
    except media.MediaError as e:
        check("DRM-protected stream refused", "protected" in str(e))
    FILES["/hls/live.m3u8"] = b"#EXTM3U\n#EXTINF:4,\na.ts\n"
    try:
        media.describe(base + "/hls/live.m3u8")
        check("live stream explained", False)
    except media.MediaError as e:
        check("live stream explained", "live" in str(e))

    # --- DASH: SegmentTemplate with timeline (video) and numbers (audio); built-in MP4 joiner ---
    v_init, a_init = init_seg(1, 90000, "vide"), init_seg(1, 48000, "soun")
    FILES["/dash/v/init.mp4"], FILES["/dash/a/init.mp4"] = v_init, a_init
    vf, af = [], []
    for i in range(10):
        vf.append(fragment(1, i + 1, i * 180000, os.urandom(50_000)))
        FILES[f"/dash/v/{i * 180000}.m4s"] = vf[-1]
        af.append(fragment(1, i + 1, i * 96000, os.urandom(8_000)))
        FILES[f"/dash/a/seg-{i + 1:03d}.m4s"] = af[-1]
    FILES["/dash/manifest.mpd"] = b"""<?xml version="1.0"?>
<MPD xmlns="urn:mpeg:dash:schema:mpd:2011" type="static" mediaPresentationDuration="PT20S">
 <Period>
  <AdaptationSet contentType="video" mimeType="video/mp4">
   <SegmentTemplate timescale="90000" initialization="$RepresentationID$/init.mp4" media="$RepresentationID$/$Time$.m4s">
    <SegmentTimeline><S t="0" d="180000" r="9"/></SegmentTimeline>
   </SegmentTemplate>
   <Representation id="v" bandwidth="2000000" width="1280" height="720" codecs="avc1.64001f"/>
  </AdaptationSet>
  <AdaptationSet contentType="audio" mimeType="audio/mp4" lang="en">
   <SegmentTemplate timescale="48000" duration="96000" startNumber="1" initialization="a/init.mp4" media="a/seg-$Number%03d$.m4s"/>
   <Representation id="a" bandwidth="128000" codecs="mp4a.40.2"/>
  </AdaptationSet>
 </Period>
</MPD>"""
    info = media.describe(base + "/dash/manifest.mpd")
    q = info["qualities"][0]
    check("DASH: 720p video + English audio listed", q["height"] == 720 and info["audios"]
          and info["audios"][0]["label"].startswith("en"))
    check("DASH: 10 video pieces from the timeline", len(q["video"]["segments"]) == 10)
    check("DASH: 10 audio pieces from the numbers", len(info["audios"][0]["track"]["segments"]) == 10)
    t = m.add_media(base + "/dash/manifest.mpd", "dash-clip.mp4", OUT,
                    {"video": q["video"], "audio": info["audios"][0]["track"]})
    run_task(m, t)
    check("DASH: downloaded and joined into one MP4 (no ffmpeg)", t.status == "Complete", t.error)
    if t.status == "Complete":
        data = open(t.path, "rb").read()
        moov = data[data.find(b"moov") - 4:]
        msize = struct.unpack(">I", moov[:4])[0]
        moov = moov[:msize]
        check("joined MP4 has two tracks", moov.count(b"trak") == 2 and moov.count(b"trex") == 2)
        ids = [struct.unpack(">I", data[i + 8:i + 12])[0] for i in range(len(data)) if data[i:i + 4] == b"tfhd"]
        check("fragments of both tracks, audio renumbered to track 2", sorted(set(ids)) == [1, 2] and len(ids) == 20)
        seqs = [struct.unpack(">I", data[i + 8:i + 12])[0] for i in range(len(data)) if data[i:i + 4] == b"mfhd"]
        check("fragments numbered 1..20 in time order", seqs == list(range(1, 21)))


# ------------------------------------------------------------------ real public test streams
def ffprobe(path):
    exe = shutil.which("ffprobe")
    if not exe:
        ff = media.find_ffmpeg()
        exe = os.path.join(os.path.dirname(ff), "ffprobe.exe") if ff else None
    if not exe or not os.path.exists(exe):
        return None
    r = subprocess.run([exe, "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height:format=duration",
                        "-of", "json", path], capture_output=True, text=True)
    return json.loads(r.stdout or "{}")


def net_tests():
    m = engine.Manager(None, persist=False)
    streams = [
        ("HLS transport stream (Mux test stream)", "https://test-streams.mux.dev/x36xhzz/x36xhzz.m3u8", True),
        ("HLS fMP4 + separate audio (Apple test stream)",
         "https://devstreaming-cdn.apple.com/videos/streaming/examples/img_bipbop_adv_example_fmp4/master.m3u8", True),
        ("DASH video + audio (Akamai test stream)", "https://dash.akamaized.net/akamai/bbb_30fps/bbb_30fps.mpd", True),
        ("DASH video + audio, built-in joiner", "https://dash.akamaized.net/akamai/bbb_30fps/bbb_30fps.mpd", False),
    ]
    for name, url, use_ff in streams:
        m.settings["use_ffmpeg"] = use_ff
        try:
            info = media.describe(url)
        except Exception as e:  # noqa: BLE001
            check(f"{name}: read", False, str(e))
            continue
        q = min(info["qualities"], key=lambda x: x["bandwidth"] or 1e12)
        audio = None
        if q["audio_group"]:
            group = [a for a in info["audios"] if a["group"] == q["audio_group"]]
            audio = (next((a for a in group if a["default"]), None) or group[0])["track"] if group else None
        med = {"video": q["video"], "audio": audio, "limit_pieces": 6}
        t = m.add_media(url, "net-" + str(abs(hash(name)) % 1000) + ".mp4", OUT, med)
        t0 = time.time()
        run_task(m, t, 300)
        ok = t.status == "Complete"
        pr = ffprobe(t.path) if ok else None
        kinds = sorted(s.get("codec_type") for s in (pr or {}).get("streams", []))
        desc = f"{len(info['qualities'])} qualities, took {q['label']}, {t.filename}, {t.size // 1024} KB, " \
               f"{time.time() - t0:.0f}s, streams={kinds}"
        want = ["audio", "video"] if (audio or "x36" in url) else ["video"]
        check(f"{name}: {desc}", ok and pr is not None and all(k in kinds for k in want), t.error)


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    local_tests(f"http://127.0.0.1:{srv.server_address[1]}")
    if "--net" in sys.argv:
        net_tests()
    srv.shutdown()
    shutil.rmtree(OUT, ignore_errors=True)
    print("ALL OK" if not fails else f"{fails} FAILED")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
