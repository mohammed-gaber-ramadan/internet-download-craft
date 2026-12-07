"""Check the app icon: the .ico file, the window's small and big icons, and a preview PNG."""
import os
import sys
import tempfile
import tkinter as tk

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)
sys.path.insert(0, APP)
from dlcraft import icons, pngenc, winapi  # noqa: E402
from dlcraft.ui_main import MainWindow  # noqa: E402

winapi.enable_dpi_awareness()
winapi.set_app_id()
root = tk.Tk()
app = MainWindow(root, None, demo=True)
for _ in range(10):
    root.after(50)
    root.update()
hwnd = winapi.window_handle(root)
print("ico file:", app.ico_path, os.path.getsize(app.ico_path), "bytes")
print("small icon set:", bool(winapi.get_window_icon(hwnd, big=False)))
print("big (taskbar) icon set:", bool(winapi.get_window_icon(hwnd, big=True)))
root.destroy()

# preview: the icon at 256, 48, 32, 20 and 16 px side by side on white
sizes = [256, 48, 32, 20, 16]
W, H = sum(sizes) + 10 * (len(sizes) + 1), 256 + 20
canvas = bytearray(b"\xff" * (W * H * 3))
x = 10
for s in sizes:
    px = icons.render_rgba(icons.TOOLBAR["app_logo"], s)
    for yy in range(s):
        for xx in range(s):
            r, g, b, a = px[(yy * s + xx) * 4:(yy * s + xx) * 4 + 4]
            i = ((10 + yy) * W + x + xx) * 3
            for k, c in enumerate((r, g, b)):
                canvas[i + k] = (c * a + 255 * (255 - a)) // 255
    x += s + 10
with open(os.path.join(APP, "shots", "app_icon_preview.png"), "wb") as f:
    f.write(pngenc.encode(W, H, canvas, 3))
print("OK")
