"""Small always-on-top window that shows the total download speed."""
import tkinter as tk

from . import util
from .i18n import _


class FloatingSpeed(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        S = app.S
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        try:
            self.attributes("-alpha", 0.93)
        except tk.TclError:
            pass
        self.configure(bg="#1d5fb8")
        inner = tk.Frame(self, bg="#f4f8fd")
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        self.icon = tk.Label(inner, image=app.icons.get("folder_unfinished"), bg="#f4f8fd")
        self.icon.pack(side="left", padx=(S(6), S(4)), pady=S(4))
        box = tk.Frame(inner, bg="#f4f8fd")
        box.pack(side="left", fill="both", expand=True, padx=(0, S(8)))
        self.speed = tk.Label(box, text="0 KB/sec", bg="#f4f8fd", fg="#0b3f86", font=("Segoe UI", 10, "bold"),
                              anchor="w")
        self.speed.pack(fill="x")
        self.info = tk.Label(box, text="No active downloads", bg="#f4f8fd", fg="#4a5668", font=("Segoe UI", 8),
                             anchor="w")
        self.info.pack(fill="x")
        self.bar = tk.Canvas(inner, width=S(6), bg="#dfe6ef", highlightthickness=0)
        self.bar.pack(side="right", fill="y", pady=S(3), padx=(0, S(3)))
        self.geometry(f"{S(200)}x{S(44)}")
        pos = app.manager.settings.get("float_pos")
        if pos:
            self.geometry(f"+{pos[0]}+{pos[1]}")
        else:
            sw = self.winfo_screenwidth()
            self.geometry(f"+{sw - S(240)}+{S(80)}")
        for w in (self, inner, box, self.speed, self.info, self.icon):
            w.bind("<ButtonPress-1>", self._start_move)
            w.bind("<B1-Motion>", self._move)
            w.bind("<ButtonRelease-1>", self._end_move)
            w.bind("<Double-Button-1>", lambda e: app.show_main())
            w.bind("<Button-3>", self._menu)
        self._drag = None

    def _start_move(self, e):
        self._drag = (e.x_root - self.winfo_x(), e.y_root - self.winfo_y())

    def _move(self, e):
        if self._drag:
            self.geometry(f"+{e.x_root - self._drag[0]}+{e.y_root - self._drag[1]}")

    def _end_move(self, _e):
        self._drag = None
        self.app.manager.settings["float_pos"] = [self.winfo_x(), self.winfo_y()]
        self.app.manager.save_soon()

    def _menu(self, e):
        m = tk.Menu(self, tearoff=0)
        m.add_command(label=_("Open Download Craft"), command=self.app.show_main)
        m.add_command(label=_("Add new download..."), command=lambda: (self.app.show_main(), self.app.cmd_add_url()))
        m.add_command(label=_("Stop all"), command=self.app.cmd_stop_all)
        m.add_separator()
        m.add_command(label=_("Hide this window"), command=lambda: self.app.set_floating(False))
        m.tk_popup(e.x_root, e.y_root)

    def update_view(self):
        tasks = [t for t in self.app.manager.tasks if t.active]
        sp = sum(t.speed for t in tasks)
        self.speed.configure(text=util.fmt_rate(sp) or "0 KB/sec")
        if tasks:
            size = sum(t.size for t in tasks if t.size > 0)
            done = sum(t.downloaded for t in tasks if t.size > 0)
            frac = done / size if size else 0
            self.info.configure(text=_("{n} downloading  -  {pct}%").format(n=len(tasks), pct=f"{frac * 100:.0f}"))
        else:
            frac = 0
            self.info.configure(text=_("No active downloads"))
        c = self.bar
        c.delete("all")
        h = max(c.winfo_height(), 10)
        c.create_rectangle(0, h - int(h * frac), 10, h, fill="#2f7fe0", outline="")
