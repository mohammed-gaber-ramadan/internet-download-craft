"""The per-download progress window with connection details."""
import tkinter as tk
from tkinter import ttk

from . import util
from .i18n import _, translate_tree


class ProgressWindow(tk.Toplevel):
    def __init__(self, app, task):
        super().__init__(app.root)
        self.app = app
        self.task = task
        S = app.S
        self.S = S
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self.withdraw_only)
        self.details = True

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=S(8), pady=(S(8), S(4)))
        f = ttk.Frame(nb, padding=S(10))
        nb.add(f, text="Download status")
        self.url_lbl = ttk.Label(f, text=task.url, foreground="#0b57c9", width=70)
        self.url_lbl.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, S(6)))
        f.columnconfigure(1, weight=1)
        self.vals = {}
        rows = ["Status", "File size", "Downloaded", "Transfer rate", "Time left", "Resume capability", "Connections"]
        for i, name in enumerate(rows, start=1):
            ttk.Label(f, text=name).grid(row=i, column=0, sticky="w", pady=S(1))
            v = ttk.Label(f, text="", font=("Segoe UI", 9, "bold" if name == "Status" else "normal"))
            v.grid(row=i, column=1, sticky="w", padx=(S(16), 0))
            self.vals[name] = v
        self.th = app.theme
        self.bar = tk.Canvas(f, height=S(18), width=S(480), highlightthickness=0, bg=self.th.c("bg"))
        self.bar.grid(row=8, column=0, columnspan=2, sticky="ew", pady=(S(10), S(8)))
        btns = ttk.Frame(f)
        btns.grid(row=9, column=0, columnspan=2, sticky="ew")
        self.det_btn = ttk.Button(btns, text="<< Hide details", command=self.toggle_details, width=16)
        self.det_btn.pack(side="left")
        self.cancel_btn = ttk.Button(btns, text="Cancel", command=self.cancel, width=11)
        self.cancel_btn.pack(side="right")
        self.pause_btn = ttk.Button(btns, text="Pause", command=self.pause_resume, width=11)
        self.pause_btn.pack(side="right", padx=S(6))

        self.det = ttk.Frame(f)
        self.det.grid(row=10, column=0, columnspan=2, sticky="nsew", pady=(S(10), 0))
        ttk.Label(self.det, text="Start positions and download progress by connections").pack(anchor="w")
        self.segbar = tk.Canvas(self.det, height=S(20), width=S(480), highlightthickness=0, bg=self.th.c("bg"))
        self.segbar.pack(fill="x", pady=(S(4), S(6)))
        self.conns = ttk.Treeview(self.det, columns=("dl", "info"), show="headings", height=6)
        self.conns.heading("#0", text="N.")
        self.conns.configure(show="tree headings")
        self.conns.column("#0", width=S(44), anchor="w", stretch=False)
        self.conns.heading("dl", text="Downloaded")
        self.conns.column("dl", width=S(130), anchor="e", stretch=False)
        self.conns.heading("info", text="Info")
        self.conns.column("info", width=S(300), anchor="w")
        self.conns.pack(fill="both", expand=True)

        # speed limiter
        g = ttk.Frame(nb, padding=S(12))
        nb.add(g, text="Speed Limiter")
        self.lim_on = tk.BooleanVar(value=task.speed_limit > 0)
        self.lim_kb = tk.StringVar(value=str(task.speed_limit // 1024 if task.speed_limit else 200))
        ttk.Checkbutton(g, text="Use speed limiter for this download", variable=self.lim_on,
                        command=self.apply_limit).grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(g, text="Maximum download speed").grid(row=1, column=0, sticky="w", pady=S(10))
        sp = ttk.Spinbox(g, from_=1, to=1_000_000, increment=50, textvariable=self.lim_kb, width=10)
        sp.grid(row=1, column=1, padx=S(8))
        ttk.Label(g, text="KB/sec").grid(row=1, column=2, sticky="w")
        ttk.Button(g, text="Apply", command=self.apply_limit).grid(row=2, column=0, sticky="w")
        ttk.Label(g, text="Limit this download so browsing and other programs stay responsive.",
                  foreground="#555555").grid(row=3, column=0, columnspan=3, sticky="w", pady=(S(14), 0))

        # options on completion
        h = ttk.Frame(nb, padding=S(12))
        nb.add(h, text="Options on completion")
        self.show_done = tk.BooleanVar(value=task.show_complete)
        self.open_done = tk.BooleanVar(value=task.open_when_done)
        ttk.Checkbutton(h, text="Show download complete dialog", variable=self.show_done,
                        command=self.apply_opts).pack(anchor="w")
        ttk.Checkbutton(h, text="Open the file when the download is complete", variable=self.open_done,
                        command=self.apply_opts).pack(anchor="w", pady=S(6))

        self.update_view()
        app.apply_icon_to(self)
        translate_tree(self)
        if app.root.state() in ("withdrawn", "iconic"):
            # the app is in the tray: show the progress window on its own
            self.update_idletasks()
            self.geometry(f"+{(self.winfo_screenwidth() - self.winfo_reqwidth()) // 2}"
                          f"+{(self.winfo_screenheight() - self.winfo_reqheight()) // 3}")
        else:
            self.transient(app.root)
            self.geometry(f"+{app.root.winfo_rootx() + S(120)}+{app.root.winfo_rooty() + S(90)}")

    # ---------------------------------------------------------------- actions
    def withdraw_only(self):
        self.app.progress_windows.pop(self.task.id, None)
        self.destroy()

    def toggle_details(self):
        self.details = not self.details
        if self.details:
            self.det.grid()
            self.det_btn.configure(text=_("<< Hide details"))
        else:
            self.det.grid_remove()
            self.det_btn.configure(text=_("Show details >>"))

    def pause_resume(self):
        t = self.task
        if t.active:
            self.app.manager.stop(t)
        else:
            self.app.start_task(t, show=False)
        self.after(150, self.update_view)

    def cancel(self):
        self.app.manager.stop(self.task)
        self.withdraw_only()
        self.app.refresh()

    def apply_limit(self):
        try:
            kb = max(1, int(float(self.lim_kb.get())))
        except ValueError:
            kb = 200
        self.task.speed_limit = kb * 1024 if self.lim_on.get() else 0
        self.task.limiter.set_rate(self.task.speed_limit)
        self.app.manager.save_soon()

    def apply_opts(self):
        self.task.show_complete = self.show_done.get()
        self.task.open_when_done = self.open_done.get()
        self.app.manager.save_soon()

    # ---------------------------------------------------------------- view
    def update_view(self):
        if not self.winfo_exists():
            return
        t = self.task
        S = self.S
        pct = t.progress * 100
        self.title(f"{pct:.0f}% {t.filename}" if t.size > 0 else t.filename)
        media = t.kind == "media"
        if t.status == "Error":
            status = f"Error: {t.error}"
        elif t.status == "Connecting":
            status = "Reading the video stream..." if media else "Connecting..."
        elif t.status == "Joining":
            status = "Joining the video pieces into one file..."
        elif t.active and media:
            status = f"Receiving video pieces ({t.media_done} of {t.media_total})"
        elif t.active:
            status = "Receiving data..."
        elif t.status == "Complete":
            status = "Complete"
        else:
            status = "Paused"
        status = _(status) if not status.startswith("Error:") else _("Error") + status[5:]
        self.vals["Status"].configure(text=status[:90], foreground=self.th.c("bad") if t.status == "Error"
                                      else self.th.c("fg"))
        dl = t.downloaded
        if media and t.status != "Complete":
            est = dl / t.progress if t.progress > 0.02 else t.size
            self.vals["File size"].configure(text=f"~{util.fmt_size(est)}  (estimated)" if est and est > 0 else "Unknown")
            q = (t.media or {}).get("quality", "")
            self.vals["Downloaded"].configure(text=f"{util.fmt_size(dl)}  ( {pct:.2f} % )" + (f"   -   {q}" if q else ""))
        else:
            self.vals["File size"].configure(text=util.fmt_size(t.size))
            self.vals["Downloaded"].configure(text=f"{util.fmt_size(dl)}  ( {pct:.2f} % )" if t.size > 0 else util.fmt_size(dl))
        self.vals["Transfer rate"].configure(text=util.fmt_rate(t.speed) or "-")
        self.vals["Time left"].configure(text=util.fmt_eta(t.eta()) or "-")
        rc = "Yes" if t.resumable else ("No" if t.resumable is False else "Unknown")
        self.vals["Resume capability"].configure(text=_(rc), foreground=self.th.c("good") if t.resumable
                                                 else self.th.c("bad"))
        if media:
            self.vals["Connections"].configure(text=str(len(t.media_workers) or t.max_conns))
        else:
            note = t.conn_note or str(t.conn_target)
            if "(" in note:                        # "6 (automatic - trying more)" -> translate the words
                n, _sep, rest = note.partition(" (")
                note = f"{n} ({_(rest.rstrip(')'))})"
            self.vals["Connections"].configure(text=note)
        self.pause_btn.configure(text=_("Pause") if t.active else (_("Retry") if t.status == "Error" else _("Resume")))

        # overall bar
        c = self.bar
        c.delete("all")
        w = max(c.winfo_width(), S(480))
        hgt = S(18)
        c.create_rectangle(0, 0, w - 1, hgt - 1, outline=self.th.c("bar_line"), fill=self.th.c("bar_bg"))
        fw = int((w - 4) * t.progress)
        if fw > 0:
            for y in range(2, hgt - 2):
                k = (y - 2) / max(1, hgt - 5)
                col = "#%02x%02x%02x" % (int(90 - 40 * k), int(170 - 60 * k), int(250 - 40 * k))
                c.create_line(2, y, 2 + fw, y, fill=col)

        # segments bar
        s = self.segbar
        s.delete("all")
        w = max(s.winfo_width(), S(480))
        hgt = S(20)
        s.create_rectangle(0, 0, w - 1, hgt - 1, outline=self.th.c("bar_line"), fill=self.th.c("bar_bg"))
        if media:
            self._media_view(s, w, hgt)
            return
        with t.lock:
            segs = [(g.start, g.end, g.pos, g.info, g.active) for g in t.segments]
        if t.size > 0:
            sc = (w - 2) / t.size
            for a, b, p, _i, act in segs:
                x0, x1 = 1 + a * sc, 1 + p * sc
                if x1 > x0:
                    s.create_rectangle(x0, 2, x1, hgt - 3, outline="", fill="#2f7fe0" if act else "#7fa9d8")
                s.create_line(x0, 1, x0, hgt - 1, fill="#c0392b")
        elif t.status == "Complete":
            s.create_rectangle(1, 2, w - 2, hgt - 3, outline="", fill="#7fa9d8")

        # connections list
        existing = self.conns.get_children()
        shown = [g for g in segs if g[4] or (g[2] - g[0]) > 0]
        for i, (a, b, p, info, act) in enumerate(shown):
            iid = str(i)
            vals = (util.fmt_size(p - a), _(info) if act else (_("Done") if b is not None and p >= b else _("Waiting")))
            if iid in existing:
                self.conns.item(iid, text=str(i + 1), values=vals)
            else:
                self.conns.insert("", "end", iid=iid, text=str(i + 1), values=vals)
        for iid in existing:
            if int(iid) >= len(shown):
                self.conns.delete(iid)

    def _media_view(self, s, w, hgt):
        """Video downloads: one mark per piece (done / being received), and what each connection does."""
        t = self.task
        state = bytes(t.media_state)
        n = len(state)
        if n:
            sc = (w - 2) / n
            run_start, run_val = 0, state[0]
            for i in range(1, n + 1):
                v = state[i] if i < n else -1
                if v != run_val:
                    if run_val:
                        s.create_rectangle(1 + run_start * sc, 2, 1 + i * sc, hgt - 3, outline="",
                                           fill="#2f7fe0" if run_val == 2 else "#9cc6f5")
                    run_start, run_val = i, v
        elif t.status == "Complete":
            s.create_rectangle(1, 2, w - 2, hgt - 3, outline="", fill="#7fa9d8")
        workers = list(t.media_workers)
        existing = self.conns.get_children()
        for i, info in enumerate(workers):
            iid = str(i)
            vals = ("", info)
            if iid in existing:
                self.conns.item(iid, text=str(i + 1), values=vals)
            else:
                self.conns.insert("", "end", iid=iid, text=str(i + 1), values=vals)
        for iid in existing:
            if int(iid) >= len(workers):
                self.conns.delete(iid)
