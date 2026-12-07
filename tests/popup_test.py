"""A download handed over by the browser while the app sits in the tray: the download window must
appear by itself (main window stays hidden), and Start must open a progress window on its own.

Run:  python tests/popup_test.py
"""
import os
import shutil
import sys
import threading
import tkinter as tk
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)
sys.path.insert(0, APP)
from dlcraft import dialogs, winapi  # noqa: E402
from dlcraft.progress import ProgressWindow  # noqa: E402
from dlcraft.ui_main import MainWindow  # noqa: E402

DATA = os.urandom(16 * 1024 * 1024)


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_GET(self):
        a, b = 0, len(DATA) - 1
        rng = self.headers.get("Range")
        if rng:
            s, e = rng.split("=")[1].split("-")
            a, b = int(s), int(e) if e else len(DATA) - 1
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {a}-{b}/{len(DATA)}")
        else:
            self.send_response(200)
        self.send_header("Content-Length", str(b - a + 1))
        self.send_header("Content-Disposition", 'attachment; filename="setup-tool.zip"')
        self.end_headers()
        import time
        for i in range(a, b + 1, 64 * 1024):
            try:
                self.wfile.write(DATA[i:min(i + 64 * 1024, b + 1)])
            except OSError:
                return
            time.sleep(0.05)


def pump(root, n=10):
    for _ in range(n):
        root.after(50)
        root.update()


def main():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    data = os.path.join(HERE, "tmp_data")
    shutil.rmtree(data, ignore_errors=True)
    winapi.enable_dpi_awareness()
    root = tk.Tk()
    app = MainWindow(root, data)
    app.manager.settings["save_root"] = os.path.join(data, "Downloads")
    app.manager.settings["tray_hint_shown"] = True
    pump(root)
    app.on_close()                     # into the tray
    pump(root)
    print("main window hidden:", root.state() == "withdrawn")
    url = f"http://127.0.0.1:{srv.server_address[1]}/get?id=7"
    app.handle_command(("browser", "download", {"url": url, "referrer": "https://example.com/page",
                                                 "cookies": "session=1", "userAgent": "Chrome", "filename": "",
                                                 "pageTitle": "Example downloads"}))
    pump(root, 30)
    dlg = [w for w in root.winfo_children() if isinstance(w, dialogs.FileInfoDialog)]
    ok = bool(dlg) and dlg[0].winfo_viewable() == 1
    print("download window shown by itself:", ok, "| main still hidden:", root.state() == "withdrawn")
    print("download window is not tied to the hidden main window:", ok and not dlg[0].wm_transient())
    print("name from the server:", os.path.basename(dlg[0].path.get()))
    winapi.capture_window_png(winapi.window_handle(dlg[0]), os.path.join(APP, "shots", "popup_from_browser.png"))
    dlg[0].start()
    pump(root, 6)
    pw = [w for w in root.winfo_children() if isinstance(w, ProgressWindow)]
    print("progress window shown by itself:", bool(pw) and pw[0].winfo_viewable() == 1)
    if pw:
        pump(root, 6)
        winapi.capture_window_png(winapi.window_handle(pw[0]), os.path.join(APP, "shots", "popup_progress.png"))
    for _ in range(300):
        pump(root, 2)
        if all(t.status == "Complete" for t in app.manager.tasks):
            break
    t = app.manager.tasks[0]
    print("downloaded:", t.status, t.filename, "cookies kept:", t.headers.get("Cookie") == "session=1")
    pump(root, 10)
    done = [w for w in root.winfo_children() if isinstance(w, dialogs.CompleteDialog)]
    print("'Download complete' window shown by itself:", bool(done) and done[0].winfo_viewable() == 1)
    app.exit_app(force=True)
    srv.shutdown()
    shutil.rmtree(data, ignore_errors=True)


if __name__ == "__main__":
    main()
