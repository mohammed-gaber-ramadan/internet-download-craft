"""Download Craft - start here.

    python main.py                     open the download manager
    python main.py --screenshot a.png  open with sample downloads, draw ~120 frames,
                                       save a picture of the window and exit
"""
import os
import sys
import tkinter as tk

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from dlcraft import winapi  # noqa: E402
from dlcraft.ui_main import MainWindow  # noqa: E402


def data_dir():
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "DownloadCraft")


def main(argv):
    shot = None
    if "--screenshot" in argv:
        i = argv.index("--screenshot")
        shot = argv[i + 1] if i + 1 < len(argv) else "screenshot.png"
        shot = os.path.abspath(shot)

    def opt(name):
        if name in argv:
            i = argv.index(name)
            return argv[i + 1] if i + 1 < len(argv) else None
        return None
    theme, language = opt("--theme"), opt("--lang")      # for pictures and tests: --theme dark --lang ar
    minimized = "--minimized" in argv
    urls = [a for a in argv if "://" in a]
    server = None
    app_ref = []
    if not shot:
        from dlcraft import desktop
        if "--restarted" in argv:
            import time
            time.sleep(1.5)                       # let the previous copy finish closing
        server = desktop.InstanceServer(lambda msg: app_ref and app_ref[0].messages.put(msg))
        if not server.start():
            # another copy is running: hand it our request and leave
            if desktop.hand_over("add " + urls[0] if urls else ("noop" if minimized else "show")):
                return
            server = None

    winapi.enable_dpi_awareness()
    winapi.set_app_id()
    root = tk.Tk()
    if shot or minimized:
        root.withdraw()
    app = MainWindow(root, None if shot else data_dir(), demo=bool(shot), theme=theme, language=language)
    app_ref.append(app)
    app.instance_server = server
    resume = app.manager.settings.pop("resume_after_restart", None) if not shot else None
    if resume:
        for t in app.manager.tasks:
            if t.id in resume:
                root.after(1200, lambda t=t: app.manager.start(t))
    if minimized and not shot and not app.tray:
        root.deiconify()
    for u in urls:
        root.after(800, lambda u=u: app.new_download(u))
    if not shot and not minimized and not app.manager.settings.get("guide_shown"):
        # the very first start: open the User Guide at its welcome page
        app.manager.settings["guide_shown"] = True
        app.manager.save_soon()
        root.after(1500, app.cmd_guide)

    if shot:
        root.update_idletasks()
        hwnd = winapi.window_handle(root)
        winapi.make_no_activate(hwnd)
        root.deiconify()
        winapi.send_to_bottom(hwnd)
        demo_sel = [t.id for t in app.manager.tasks if t.status == "Downloading"][:1]
        if demo_sel:
            app.list.selection_set(demo_sel)
        state = {"frames": 0}

        def frame():
            state["frames"] += 1
            if state["frames"] == 5:
                winapi.send_to_bottom(hwnd)
            if state["frames"] < 120:
                root.after(16, frame)
                return
            root.update()
            ok = winapi.capture_window_png(hwnd, shot)
            if not ok:
                print("screenshot failed", file=sys.stderr)
            root.destroy()
            sys.exit(0 if ok else 1)

        root.after(16, frame)
    root.mainloop()


if __name__ == "__main__":
    main(sys.argv[1:])
