"""Download the guide's practice files once and print their size and SHA-256 (for the guide's text)."""
import hashlib
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from dlcraft import engine  # noqa: E402

out = os.path.join(HERE, "out_hash")
shutil.rmtree(out, ignore_errors=True)
m = engine.Manager(None, persist=False)
m.settings["av_enabled"] = False
for url in ("ftp://ftp.gnu.org/gnu/hello/hello-2.12.tar.gz",
            "https://test-videos.co.uk/vids/bigbuckbunny/mp4/h264/1080/Big_Buck_Bunny_1080_10s_30MB.mp4"):
    t = m.add(url, url.rsplit("/", 1)[-1], out)
    while t.active or t.status == "Connecting":
        time.sleep(0.2)
    data = open(t.path, "rb").read() if t.status == "Complete" else b""
    print(url, t.status, len(data), hashlib.sha256(data).hexdigest() if data else t.error)
shutil.rmtree(out, ignore_errors=True)
