"""Open every window once (sample data, nothing saved) and take pictures into shots/.

Run:  python tests/ui_smoke.py
"""
import os
import sys
import tkinter as tk

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)
sys.path.insert(0, APP)
from dlcraft import dialogs, winapi  # noqa: E402
from dlcraft.progress import ProgressWindow  # noqa: E402
from dlcraft.ui_main import MainWindow  # noqa: E402

SHOTS = os.path.join(APP, "shots")


def snap(w, name):
    w.update()
    w.update_idletasks()
    w.after(300)
    w.update()
    hwnd = int(w.wm_frame(), 16)
    winapi.capture_window_png(hwnd, os.path.join(SHOTS, name + ".png"))


def main():
    winapi.enable_dpi_awareness()
    root = tk.Tk()
    app = MainWindow(root, None, demo=True)
    root.update()
    dl = next(t for t in app.manager.tasks if t.status == "Downloading")
    done = next(t for t in app.manager.tasks if t.status == "Complete")
    app.list.selection_set(dl.id)
    done.scan_result, done.scan_text, done.checksum_result = "clean", "Microsoft Defender: no threats found", "OK"
    from dlcraft.engine import Task
    local = Task("https://downloads.example.com/main.py", APP, "main.py")
    local.status = "Complete"
    local.checksum_expected = "0" * 64
    cases = [
        ("progress", lambda: ProgressWindow(app, dl)),
        ("add_url", lambda: dialogs.AddUrlDialog(app)),
        ("file_info", lambda: dialogs.FileInfoDialog(app, "http://127.0.0.1:9/files/archive.zip")),
        ("complete", lambda: dialogs.CompleteDialog(app, done)),
        ("properties", lambda: dialogs.PropertiesDialog(app, done)),
        ("options", lambda: dialogs.OptionsDialog(app, "Connection")),
        ("options_proxy", lambda: dialogs.OptionsDialog(app, "Proxy")),
        ("options_safety", lambda: dialogs.OptionsDialog(app, "Safety")),
        ("checksum", lambda: dialogs.ChecksumDialog(app, local)),
        ("scheduler", lambda: dialogs.SchedulerDialog(app)),
        ("grabber", lambda: dialogs.GrabberDialog(app)),
        ("batch", lambda: dialogs.BatchDialog(app)),
        ("delete", lambda: dialogs.DeleteDialog(app, [done])),
        ("find", lambda: dialogs.FindDialog(app)),
        ("about", lambda: dialogs.AboutDialog(app)),
        ("roadmap", lambda: dialogs.RoadmapDialog(app)),
        ("install", lambda: dialogs.InstallDialog(app)),
        ("browser", lambda: dialogs.BrowserDialog(app)),
        ("file_info_browser", lambda: dialogs.FileInfoDialog(
            app, "http://127.0.0.1:9/dl?id=42", referer="https://example.com/downloads",
            headers={"Cookie": "session=1"}, filename_hint="team-handbook.pdf", description="Downloads page")),
    ]
    for name, make in cases:
        w = make()
        if hasattr(w, "update_view"):
            w.update_view()
        snap(w, "dlg_" + name)
        try:
            w.grab_release()
        except tk.TclError:
            pass
        w.destroy()
        print("ok", name)
    app.cats.selection_set("finished")
    root.update()
    print("filter finished:", len(app.list.get_children()))
    root.destroy()


if __name__ == "__main__":
    main()
