"""Time the classic engine on the same real file the .NET test uses (to compare on today's line)."""
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from dlcraft import engine  # noqa: E402

out = os.path.join(HERE, "out_cmp")
shutil.rmtree(out, ignore_errors=True)
m = engine.Manager(None, persist=False)
m.settings["av_enabled"] = False
t0 = time.time()
t = m.add("https://test-videos.co.uk/vids/bigbuckbunny/mp4/h264/1080/Big_Buck_Bunny_1080_10s_30MB.mp4", "bbb.mp4", out)
while t.active or t.status == "Connecting":
    time.sleep(0.2)
dt = time.time() - t0
print(f"classic engine: {t.status} in {dt:.1f}s = {t.size / dt / 1048576:.2f} MB/s ({t.conn_note})")
shutil.rmtree(out, ignore_errors=True)
