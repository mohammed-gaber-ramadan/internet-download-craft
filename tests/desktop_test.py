"""Version 1.1 desktop features: tray icon, hide/show, floating window, icon file, single instance.

Run:  python tests/desktop_test.py     (uses a test data folder inside tests/, changes no settings)
"""
import os
import shutil
import sys
import tkinter as tk

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)
sys.path.insert(0, APP)
from dlcraft import desktop, winapi  # noqa: E402
from dlcraft.ui_main import MainWindow  # noqa: E402


def main():
    data = os.path.join(HERE, "tmp_data")
    shutil.rmtree(data, ignore_errors=True)
    os.makedirs(data)
    winapi.enable_dpi_awareness()
    root = tk.Tk()
    app = MainWindow(root, data, demo=False)
    app.manager.settings["tray_hint_shown"] = True
    root.update()
    print("icon file:", os.path.exists(os.path.join(data, desktop.ICO_NAME)))
    print("tray icon ok:", bool(app.tray))
    app.tray.set_tooltip("Download Craft - test")
    app.set_floating(True)
    root.update()
    root.after(300)
    root.update()
    winapi.capture_window_png(int(app.floating.wm_frame(), 16), os.path.join(APP, "shots", "floating.png"))
    print("floating window:", app.floating.winfo_viewable() == 1)
    app.on_close()
    root.update()
    print("hidden to tray:", root.state() == "withdrawn")
    app.tray.commands.put("show")
    for _ in range(5):
        root.after(100)
        root.update()
    print("shown again from tray:", root.state() == "normal")
    srv = desktop.InstanceServer(lambda m: app.messages.put(m))
    if srv.start():
        print("second copy hands over:", desktop.hand_over("noop"))
        srv.sock.close()
    else:
        print("single-instance port busy (the app is open?) - skipped")
    print("start with Windows currently:", desktop.startup_enabled())
    app.set_floating(False)
    app.exit_app(force=True)
    shutil.rmtree(data, ignore_errors=True)
    print("OK")


if __name__ == "__main__":
    main()
