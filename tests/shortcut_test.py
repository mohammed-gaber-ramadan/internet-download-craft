"""Create a shortcut inside tests/ (not in Start menu or Desktop) to prove the shortcut code works."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from dlcraft import desktop  # noqa: E402

tmp = os.path.join(HERE, "tmp_data")
ico = desktop.ensure_ico(tmp)
lnk = os.path.join(tmp, "Download Craft.lnk")
ok, out = desktop.create_shortcut(lnk, ico)
print("created:", ok, os.path.exists(lnk), out[:200])
print("start menu path:", desktop.shortcut_paths()[0])
desktop.remove_shortcut(lnk)
os.remove(ico)
os.rmdir(tmp)
print("removed:", not os.path.exists(lnk))
