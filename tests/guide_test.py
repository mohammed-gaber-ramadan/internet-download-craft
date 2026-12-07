"""The User Guide: every chapter renders, search works, every button's action exists, the web page export.

Run:  python tests/guide_test.py
"""
import os
import sys
import tkinter as tk

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)
sys.path.insert(0, APP)
from dlcraft import guide, winapi  # noqa: E402
from dlcraft.ui_main import MainWindow  # noqa: E402

fails = 0


def check(name, cond, extra=""):
    global fails
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra and not cond else ""))
    fails += 0 if cond else 1


def pump(root, n=6):
    for _ in range(n):
        root.after(40)
        root.update()


winapi.enable_dpi_awareness()
root = tk.Tk()
app = MainWindow(root, None, demo=True)
pump(root)
chapters = guide.parse()
check(f"{len(chapters)} chapters in the guide", len(chapters) >= 18)
w = app.cmd_guide()
pump(root)
check("guide window opens", w.winfo_viewable() == 1)
known = {"chapter", "options", "browser", "scheduler", "install", "roadmap", "open_downloads", "practice", "history"}
practice = {"image", "video_file", "checksum", "ftp", "stream", "batch", "queue"}
bad = []
for i, c in enumerate(chapters):
    w.show(i)
    pump(root, 2)
    if len(w.text.get("1.0", "end").strip()) < 200:
        bad.append(c["title"])
    for b in c["blocks"]:
        if b[0] == "button":
            kind, _, arg = b[1].partition(":")
            if kind not in known or (kind == "practice" and arg not in practice) or \
                    (kind == "chapter" and w._find(arg) == 0 and arg):
                bad.append(f"{c['title']}: {b[1]}")
check("every chapter renders with real content and every button is wired", not bad, str(bad))
w.show(w._find("ftp"))
pump(root, 4)
winapi.capture_window_png(winapi.window_handle(w), os.path.join(APP, "shots", "guide_ftp.png"))
w.q.set("checksum")
w._search()
pump(root, 4)
n = len(w.toc.get_children())
check(f"search 'checksum' finds {n} chapters and highlights matches", n >= 3 and len(w.hits) > 0)
winapi.capture_window_png(winapi.window_handle(w), os.path.join(APP, "shots", "guide_search.png"))
w.q.set("")
w._search()
check("clearing the search shows every chapter again", len(w.toc.get_children()) == len(chapters))
html = w.to_html()
check("web page version has every chapter", all(c["title"].split(" (")[0] in html for c in chapters)
      and html.count("<h1 class='ch'") == len(chapters))
with open(os.path.join(APP, "shots", "guide.html"), "w", encoding="utf-8") as f:
    f.write(html)
app.cmd_guide("practice")
pump(root, 3)
check("Help > Practice downloads jumps to that chapter", "Practice" in chapters[w.index]["title"])
w.run("practice:ftp")
pump(root, 30)
from dlcraft import dialogs  # noqa: E402
d = [x for x in root.winfo_children() if isinstance(x, dialogs.FileInfoDialog)]
check("'Try it: FTP' opens the download window with the address and checksum filled in",
      bool(d) and d[0].url.get().startswith("ftp://ftp.gnu.org") and len(d[0].checksum.get()) == 64)
for x in d:
    x.destroy()
w.close()
root.destroy()
print("ALL OK" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
