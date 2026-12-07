"""Run the .NET tests for streaming video, FTP, safety checks and synchronization.

Run from app/:  python dotnet/tools/test_net2.py [--net]
Reuses the test servers and synthetic MP4 pieces of the classic tests (tests/media_test.py, tests/net_safety_test.py).
"""
import hashlib
import json
import os
import shutil
import socketserver
import subprocess
import sys
import threading
from http.server import ThreadingHTTPServer

APP = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TESTS = os.path.join(APP, "tests") if os.path.isdir(os.path.join(APP, "tests")) else os.path.join(APP, "classic", "tests")
sys.path.insert(0, os.path.dirname(TESTS))
sys.path.insert(0, TESTS)
import media_test as mt  # noqa: E402
import net_safety_test as nt  # noqa: E402
from dlcraft import media  # noqa: E402


def build_files():
    F = mt.FILES
    plain = [os.urandom(100_000 + i * 997) for i in range(25)]
    # A real PES timestamp header in the synthetic first piece establishes a 10-second video clock.
    pts = 900000
    stamp = bytes([0x21 | ((pts >> 29) & 0x0e), (pts >> 22) & 255, ((pts >> 14) & 0xfe) | 1,
                   (pts >> 7) & 255, ((pts << 1) & 0xfe) | 1])
    packet = b'\x47\x40\x00\x10\x00\x00\x01\xe0\x00\x00\x80\x80\x05' + stamp
    packet += b'\xff' * (188 - len(packet))
    plain[0] = packet + b'\x47' + plain[0][189:]
    F["/hls/key.bin"] = mt.KEY
    lines = ["#EXTM3U", "#EXT-X-TARGETDURATION:4", "#EXT-X-MEDIA-SEQUENCE:0", '#EXT-X-KEY:METHOD=AES-128,URI="key.bin"']
    for i, p in enumerate(plain):
        F[f"/hls/hi/seg{i}.ts"] = media.AES.encrypt(mt.KEY, i.to_bytes(16, "big"), p)
        lines += ["#EXTINF:4.0,", f"hi/seg{i}.ts"]
    F["/hls/hi.m3u8"] = "\n".join(lines + ["#EXT-X-ENDLIST"]).encode()
    big = b"".join(plain)
    F["/hls/lo/all.ts"] = big
    lo, off = ["#EXTM3U", "#EXT-X-TARGETDURATION:4"], 0
    for p in plain:
        lo += ["#EXTINF:4.0,", f"#EXT-X-BYTERANGE:{len(p)}@{off}", "lo/all.ts"]
        off += len(p)
    F["/hls/lo.m3u8"] = "\n".join(lo + ["#EXT-X-ENDLIST"]).encode()
    F["/hls/master.m3u8"] = (b"#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=5000000,RESOLUTION=1920x1080\nhi.m3u8\n"
                             b"#EXT-X-STREAM-INF:BANDWIDTH=800000,RESOLUTION=640x360\nlo.m3u8\n")
    F["/hls/master.m3u8"] = F["/hls/master.m3u8"].replace(
        b"#EXTM3U\n", b'#EXTM3U\n#EXT-X-MEDIA:TYPE=SUBTITLES,GROUP-ID="subs",NAME="English",LANGUAGE="en",URI="subs/en.m3u8"\n'
        b'#EXT-X-MEDIA:TYPE=SUBTITLES,GROUP-ID="subs",NAME="Arabic",LANGUAGE="ar",URI="subs/ar.m3u8"\n', 1
    ).replace(b"RESOLUTION=1920x1080", b'RESOLUTION=1920x1080,SUBTITLES="subs"').replace(
        b"RESOLUTION=640x360", b'RESOLUTION=640x360,SUBTITLES="subs"')
    F["/hls/subs/en.m3u8"] = b"#EXTM3U\n#EXTINF:5,\n1.vtt\n#EXTINF:5,\n2.vtt\n#EXT-X-ENDLIST\n"
    F["/hls/subs/ar.m3u8"] = b"#EXTM3U\n#EXTINF:10,\nar.vtt\n#EXT-X-ENDLIST\n"
    F["/hls/subs/1.vtt"] = b"WEBVTT\nX-TIMESTAMP-MAP=LOCAL:00:00:00.000,MPEGTS:900000\n\n00:00.000 --> 00:03.000 align:start\nHello\n\n00:04.000 --> 00:06.000\nAcross boundary\n\n"
    F["/hls/subs/2.vtt"] = b"WEBVTT\nX-TIMESTAMP-MAP=LOCAL:00:00:00.000,MPEGTS:1350000\n\n00:00.000 --> 00:02.000\nSecond piece\n\n"
    F["/hls/subs/ar.vtt"] = "WEBVTT\nX-TIMESTAMP-MAP=LOCAL:00:00:00.000,MPEGTS:900000\n\n00:00.000 --> 00:03.000\nمرحبا بالعالم\n\n".encode()
    F["/hls/subs/bad.m3u8"] = b"#EXTM3U\n#EXTINF:10,\nbad.vtt\n#EXT-X-ENDLIST\n"
    F["/hls/subs/bad.vtt"] = b"<html>Expired session</html>"
    F["/hls/drm.m3u8"] = (b'#EXTM3U\n#EXT-X-KEY:METHOD=SAMPLE-AES,URI="skd://x",KEYFORMAT="com.apple.streamingkeydelivery"\n'
                          b"#EXTINF:4,\na.ts\n#EXT-X-ENDLIST\n")
    F["/hls/live.m3u8"] = b"#EXTM3U\n#EXTINF:4,\na.ts\n"
    F["/dash/v/init.mp4"], F["/dash/a/init.mp4"] = mt.init_seg(1, 90000, "vide"), mt.init_seg(1, 48000, "soun")
    for i in range(10):
        F[f"/dash/v/{i * 180000}.m4s"] = mt.fragment(1, i + 1, i * 180000, os.urandom(50_000))
        F[f"/dash/a/seg-{i + 1:03d}.m4s"] = mt.fragment(1, i + 1, i * 96000, os.urandom(8_000))
    F["/dash/manifest.mpd"] = b"""<?xml version="1.0"?>
<MPD xmlns="urn:mpeg:dash:schema:mpd:2011" type="static" mediaPresentationDuration="PT20S"><Period>
 <AdaptationSet contentType="video" mimeType="video/mp4">
  <SegmentTemplate timescale="90000" initialization="$RepresentationID$/init.mp4" media="$RepresentationID$/$Time$.m4s">
   <SegmentTimeline><S t="0" d="180000" r="9"/></SegmentTimeline></SegmentTemplate>
  <Representation id="v" bandwidth="2000000" width="1280" height="720" codecs="avc1.64001f"/></AdaptationSet>
 <AdaptationSet contentType="audio" mimeType="audio/mp4" lang="en">
  <SegmentTemplate timescale="48000" duration="96000" startNumber="1" initialization="a/init.mp4" media="a/seg-$Number%03d$.m4s"/>
  <Representation id="a" bandwidth="128000" codecs="mp4a.40.2"/></AdaptationSet></Period></MPD>"""
    F["/hls/fmp4.m3u8"] = b'#EXTM3U\n#EXT-X-MEDIA:TYPE=SUBTITLES,GROUP-ID="subs",NAME="English",URI="subs/en.m3u8"\n#EXT-X-STREAM-INF:BANDWIDTH=1000000,RESOLUTION=1280x720,SUBTITLES="subs"\nfmp4-video.m3u8\n'
    F["/hls/fmp4-video.m3u8"] = b'#EXTM3U\n#EXT-X-MAP:URI="init.mp4"\n#EXTINF:10,\nvideo.m4s\n#EXT-X-ENDLIST\n'
    F["/hls/init.mp4"] = mt.init_seg(1, 90000, "vide")
    F["/hls/video.m4s"] = mt.fragment(1, 1, 900000, b'video')
    F["/hls/subs/discontinuous.m3u8"] = b'#EXTM3U\n#EXTINF:5,\n1.vtt\n#EXT-X-DISCONTINUITY\n#EXTINF:5,\n2.vtt\n#EXT-X-ENDLIST\n'
    F["/files/big.zip"] = os.urandom(6 * 1024 * 1024)
    F["/files/sync.zip"] = os.urandom(5 * 1024 * 1024)
    return hashlib.sha256(big).hexdigest(), hashlib.sha256(F["/files/big.zip"]).hexdigest()


class Handler(mt.H):
    modified = {"/files/sync.zip": "Mon, 23 Nov 2026 10:00:00 GMT"}

    def handle(self):
        try:
            super().handle()
        except OSError:
            pass

    def end_headers(self):
        if self.path in self.modified:
            self.send_header("Last-Modified", self.modified[self.path])
        super().end_headers()

    def do_GET(self):
        if self.path.startswith("/hls/subs/") and self.headers.get("Cookie") != "subtitle_test=allowed":
            self.send_error(403)
            return
        if self.path == "/change-sync":
            mt.FILES["/files/sync.zip"] = os.urandom(7 * 1024 * 1024)
            Handler.modified["/files/sync.zip"] = "Fri, 27 Nov 2026 09:00:00 GMT"
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        super().do_GET()


def main():
    profile = os.path.join(APP, '.build-profile')
    os.makedirs(profile, exist_ok=True)
    os.environ.update(APPDATA=profile, LOCALAPPDATA=profile, NUGET_PACKAGES=os.path.join(profile, 'packages'))
    proj = os.path.join(APP, "dotnet", "EngineTest")
    if subprocess.run(["dotnet", "build", "--disable-build-servers", "--configfile", os.path.join(APP, "NuGet.Config"), "-nologo", "-v", "q", "-c", "Release"], cwd=proj).returncode:
        sys.exit(1)
    hls, big = build_files()
    web = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    web.daemon_threads = True
    threading.Thread(target=web.serve_forever, daemon=True).start()
    _f, fport = nt.serve(nt.Ftp)
    out = os.path.join(APP, "dotnet", "test_out2")
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    exp = os.path.join(out, "expected.json")
    with open(exp, "w") as f:
        json.dump({"hls": hls, "big": big, "ftp": hashlib.sha256(nt.FTP_FILES["/pub/archive.zip"]).hexdigest()}, f)
    exe = os.path.join(proj, "bin-verified", "Release", "net11.0-windows", "win-x64", "EngineTest.exe")
    r = subprocess.run([exe, "media", f"http://127.0.0.1:{web.server_address[1]}", f"ftp://127.0.0.1:{fport}/pub/archive.zip",
                        exp, out] + (["--net"] if "--net" in sys.argv else []), timeout=1200)
    shutil.rmtree(out, ignore_errors=True)
    sys.exit(r.returncode)


if __name__ == "__main__":
    main()
