"""2.0 windows in a chosen look and language; pictures go to shots/v2_<look>_<lang>_<window>.png

Run:  python tests/v2_ui_test.py dark en
      python tests/v2_ui_test.py light ar
"""
import os
import random
import sys
import time
import tkinter as tk

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)
sys.path.insert(0, APP)
from dlcraft import dialogs, winapi  # noqa: E402
from dlcraft.history_ui import HistoryWindow  # noqa: E402
from dlcraft.progress import ProgressWindow  # noqa: E402
from dlcraft.ui_main import MainWindow  # noqa: E402

look, lang = (sys.argv[1:3] + ["light", "en"])[:2] if len(sys.argv) > 2 else ("dark", "en")
SHOTS = os.path.join(APP, "shots")


def snap(w, name):
    for _ in range(6):
        w.after(50)
        w.update()
    winapi.capture_window_png(int(w.wm_frame(), 16), os.path.join(SHOTS, f"v2_{look}_{lang}_{name}.png"))


winapi.enable_dpi_awareness()
root = tk.Tk()
app = MainWindow(root, None, demo=True, theme=look, language=lang)
root.update()
# two weeks of example history
rnd = random.Random(7)
names = [("ubuntu-desktop.iso", "Compressed", "releases.ubuntu.com"), ("annual-report.pdf", "Documents", "example.org"),
         ("holiday-photos.zip", "Compressed", "photos.example.net"), ("podcast-81.mp3", "Music", "podcasts.example.com"),
         ("tutorial-4k.mp4", "Video", "videos.example.com"), ("editor-setup.exe", "Programs", "downloads.example.com"),
         ("wallpaper.jpg", "Images", "images.example.com")]
now = time.time()
for i in range(60):
    n, cat, host = rnd.choice(names)
    size = rnd.randint(2, 900) * 1024 * 1024
    secs = size / (rnd.uniform(1.5, 14) * 1024 * 1024)
    app.manager.history.items.append({"id": f"h{i}", "name": n, "url": f"https://{host}/{n}", "path": f"C:\\Downloads\\{n}",
                                      "size": size, "category": cat, "kind": "file",
                                      "finished": now - rnd.uniform(0, 13.9) * 86400, "seconds": secs,
                                      "speed": int(size / secs), "description": "", "scan": "clean", "checksum": "",
                                      "host": host})
app.manager.history.items.sort(key=lambda i: i["finished"])
snap(root, "main")
dl = next(t for t in app.manager.tasks if t.status == "Downloading")
dl.conn_note = "8 (automatic - best for this server)"
done = next(t for t in app.manager.tasks if t.status == "Complete")
done.scan_result, done.scan_text = "clean", "Microsoft Defender: no threats found"
for name, make in (("fileinfo", lambda: dialogs.FileInfoDialog(app, "http://127.0.0.1:9/files/report.pdf")),
                   ("progress", lambda: ProgressWindow(app, dl)),
                   ("complete", lambda: dialogs.CompleteDialog(app, done)),
                   ("options", lambda: dialogs.OptionsDialog(app, "General"))):
    w = make()
    if hasattr(w, "update_view"):
        w.update_view()
    snap(w, name)
    try:
        w.grab_release()
    except tk.TclError:
        pass
    w.destroy()
h = HistoryWindow(app)
snap(h, "history_list")
h.nb.select(1)
h.draw_stats()
snap(h, "history_stats")
h.destroy()
g = app.cmd_guide("ftp")
snap(g, "guide")
g.close()
print("ok", look, lang)
root.destroy()
