"""Export Download Craft's code-drawn icons as PNG files (and the app .ico) for the .NET version.

Run from app/:  python dotnet/tools/export_assets.py
"""
import os
import sys

APP = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, APP)
from dlcraft import desktop, icons  # noqa: E402

import shutil  # noqa: E402

shutil.rmtree(os.path.join(APP, "dotnet", "probe"), ignore_errors=True)    # the first build test
OUT = os.path.join(APP, "dotnet", "DownloadCraft", "Assets")
os.makedirs(OUT, exist_ok=True)
n = 0
for key, fn in icons.TOOLBAR.items():
    for size in (32, 48):
        for gray in (False, True):
            with open(os.path.join(OUT, f"tb_{key}_{size}{'_g' if gray else ''}.png"), "wb") as f:
                f.write(icons.render(fn, size, gray))
            n += 1
for key, fn in icons.SMALL.items():
    for size in (16, 24, 32):
        with open(os.path.join(OUT, f"sm_{key}_{size}.png"), "wb") as f:
            f.write(icons.render(fn, size))
        n += 1
ico = os.path.join(OUT, "app.ico")
if os.path.exists(ico):
    os.remove(ico)
tmp = desktop.ensure_ico(OUT)
os.replace(tmp, ico)
print(f"{n} pictures and app.ico written to {OUT}")
