"""Version 1.3 in the app: a video stream from the browser -> quality window -> download -> one file.

Run:  python tests/video_ui_test.py
"""
import os
import shutil
import sys
import threading
import time
import tkinter as tk
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)
sys.path.insert(0, APP)
from dlcraft import dialogs, winapi  # noqa: E402
from dlcraft.progress import ProgressWindow  # noqa: E402
from dlcraft.ui_main import MainWindow  # noqa: E402

SEGS = [os.urandom(300_000) for _ in range(40)]
FILES = {
    "/s/master.m3u8": (b"#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=6000000,RESOLUTION=1920x1080\nhd.m3u8\n"
                       b"#EXT-X-STREAM-INF:BANDWIDTH=2500000,RESOLUTION=1280x720\nhd.m3u8\n"
                       b"#EXT-X-STREAM-INF:BANDWIDTH=900000,RESOLUTION=640x360\nhd.m3u8\n"),
    "/s/hd.m3u8": ("#EXTM3U\n#EXT-X-TARGETDURATION:6\n" + "".join(f"#EXTINF:6.0,\nseg{i}.ts\n" for i in range(40))
                   + "#EXT-X-ENDLIST\n").encode(),
}
for i, s in enumerate(SEGS):
    FILES[f"/s/seg{i}.ts"] = s


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_GET(self):
        body = FILES.get(self.path.split("?")[0])
        if body is None:
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        for i in range(0, len(body), 32 * 1024):
            try:
                self.wfile.write(body[i:i + 32 * 1024])
            except OSError:
                return
            time.sleep(0.05)


def pump(root, n=10):
    for _ in range(n):
        root.after(50)
        root.update()


def find(root, cls):
    return [w for w in root.winfo_children() if isinstance(w, cls)]


def main():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    data = os.path.join(HERE, "tmp_data")
    shutil.rmtree(data, ignore_errors=True)
    winapi.enable_dpi_awareness()
    root = tk.Tk()
    app = MainWindow(root, data)
    s = app.manager.settings
    s.update(save_root=os.path.join(data, "Downloads"), use_ffmpeg=False, tray_hint_shown=True)
    pump(root)
    app.handle_command(("browser", "media", {"url": base + "/s/master.m3u8", "kind": "hls",
                                              "referrer": "https://videos.example.com/watch?v=42",
                                              "pageTitle": "Mountain lake timelapse", "cookies": "s=1",
                                              "userAgent": "Chrome", "mime": ""}))
    for _ in range(60):
        pump(root, 2)
        d = find(root, dialogs.VideoDialog)
        if d and d[0].info:
            break
    pump(root, 6)
    d = find(root, dialogs.VideoDialog)
    ok = bool(d) and d[0].info and "qualities" in d[0].info
    print("quality window opened:", ok)
    if not ok:
        print(d and d[0].info)
        return
    dlg = d[0]
    rows = [dlg.q.item(i, "text").strip() for i in dlg.q.get_children()]
    print("qualities:", rows)
    print("file name from the page title:", os.path.basename(dlg.path.get()))
    winapi.capture_window_png(winapi.window_handle(dlg), os.path.join(APP, "shots", "dlg_video.png"))
    dlg.q.selection_set("1")                      # pick 720p
    pump(root, 2)
    dlg.start()
    pump(root, 8)
    pw = find(root, ProgressWindow)
    if pw:
        pump(root, 8)
        winapi.capture_window_png(winapi.window_handle(pw[0]), os.path.join(APP, "shots", "video_progress.png"))
    t = app.manager.tasks[-1]
    for _ in range(600):
        pump(root, 2)
        if not t.active and t.status in ("Complete", "Error"):
            break
    ok = t.status == "Complete" and open(t.path, "rb").read() == b"".join(SEGS)
    print("download:", t.status, t.filename, t.error, "| quality:", t.media.get("quality"),
          "| file byte-exact:", ok)
    root.state("normal")
    app.show_main()
    pump(root, 10)
    winapi.capture_window_png(winapi.window_handle(root), os.path.join(APP, "shots", "video_in_list.png"))
    app.exit_app(force=True)
    srv.shutdown()
    shutil.rmtree(data, ignore_errors=True)


if __name__ == "__main__":
    main()
