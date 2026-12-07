"""Check the sample links: size, file name and whether they allow resume / several connections.

Run:  python tests/probe_samples.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dlcraft import engine, samples, util  # noqa: E402

for title, url in samples.ALL + samples.CANDIDATES:
    try:
        i = engine.probe(url)
        print(f"OK   {util.fmt_size(i['size']):>12}  resume={i['resumable']!s:5}  {i['filename']}  <- {title}")
    except Exception as e:  # noqa: BLE001
        print(f"FAIL {title}: {e}  ({url})")
