"""Download the sample files from the internet and compare 1 connection with 8.

Run:  python tests/real_download.py
"""
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from dlcraft import engine, samples, util  # noqa: E402


def fetch(m, url, conns, out):
    m.settings["max_conns"] = conns
    info = engine.probe(url)
    t = m.add(url, info["filename"], out, start=True)
    t0 = time.monotonic()
    peak = 0
    while t.status != "Complete":
        if t.status == "Error" and not t.active:
            return f"FAILED: {t.error}"
        peak = max(peak, t.active_connections())
        time.sleep(0.1)
    dt = time.monotonic() - t0
    size = os.path.getsize(t.path)
    ok = size == info["size"]
    return (f"{t.filename[:40]:40s} {util.fmt_size(size):>11}  conns={conns} (peak {peak})  "
            f"{dt:5.1f}s  {size / dt / 1048576:6.2f} MB/s  size ok={ok}")


def main():
    out = os.path.join(HERE, "out_real")
    shutil.rmtree(out, ignore_errors=True)
    m = engine.Manager(None, persist=False)
    for _title, url in samples.IMAGES:
        print(fetch(m, url, 8, out))
    v = samples.VIDEOS[0][1]
    print(fetch(m, v, 1, os.path.join(out, "one")))
    print(fetch(m, v, 8, os.path.join(out, "eight")))
    shutil.rmtree(out, ignore_errors=True)


if __name__ == "__main__":
    main()
