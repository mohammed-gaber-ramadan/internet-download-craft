"""The Download history window: search the past and see statistics."""
import os
import time
import tkinter as tk
from tkinter import messagebox, ttk

from . import APP_NAME, util, winapi
from .i18n import _

PERIODS = [("All time", None), ("Today", 1), ("Last 7 days", 7), ("Last 30 days", 30)]


class HistoryWindow(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        S = app.S
        self.S = S
        self.h = app.manager.history
        self.title(_("Download history") + " - " + APP_NAME)
        self.geometry(f"{S(1040)}x{S(640)}")
        self.minsize(S(760), S(460))
        app.apply_icon_to(self)
        self.bind("<Escape>", lambda e: self.destroy())
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=S(8), pady=S(8))
        self.nb = nb

        # ---- list
        lf = ttk.Frame(nb, padding=S(8))
        nb.add(lf, text=_("Downloads"))
        top = ttk.Frame(lf)
        top.pack(fill="x")
        ttk.Label(top, text=_("Search")).pack(side="left")
        self.q = tk.StringVar()
        e = ttk.Entry(top, textvariable=self.q, width=34)
        e.pack(side="left", padx=(S(6), S(14)))
        e.bind("<KeyRelease>", lambda ev: self.reload())
        ttk.Label(top, text=_("Period")).pack(side="left")
        self.period = tk.StringVar(value=_(PERIODS[0][0]))
        cb = ttk.Combobox(top, textvariable=self.period, values=[_(p) for p, _d in PERIODS], state="readonly", width=14)
        cb.pack(side="left", padx=(S(6), S(14)))
        cb.bind("<<ComboboxSelected>>", lambda ev: self.reload())
        ttk.Label(top, text=_("Type")).pack(side="left")
        cats = [_("All types")] + [_(c) for c in util.CATEGORIES]
        self.cat = tk.StringVar(value=cats[0])
        cc = ttk.Combobox(top, textvariable=self.cat, values=cats, state="readonly", width=14)
        cc.pack(side="left", padx=(S(6), 0))
        cc.bind("<<ComboboxSelected>>", lambda ev: self.reload())
        self.count = ttk.Label(top, text="", foreground="#5a6678")
        self.count.pack(side="right")

        cols = ("size", "finished", "took", "speed", "site")
        tv = ttk.Treeview(lf, columns=cols, show="tree headings", selectmode="extended")
        tv.heading("#0", text=_("File Name"))
        for c, t, w, a in (("size", "Size", 90, "e"), ("finished", "Finished on", 150, "w"), ("took", "Time taken", 90, "w"),
                           ("speed", "Average speed", 110, "e"), ("site", "Website", 170, "w")):
            tv.heading(c, text=_(t))
            tv.column(c, width=S(w), anchor=a, stretch=c == "site")
        tv.column("#0", width=S(300))
        vs = ttk.Scrollbar(lf, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=vs.set)
        tv.pack(side="left", fill="both", expand=True, pady=(S(8), 0))
        vs.pack(side="left", fill="y", pady=(S(8), 0))
        tv.bind("<Double-1>", lambda e: self.open_file())
        tv.bind("<Return>", lambda e: self.open_file())
        tv.bind("<Delete>", lambda e: self.remove())
        self.tv = tv
        side = ttk.Frame(lf, padding=(S(10), S(8), 0, 0))
        side.pack(side="left", fill="y")
        for label, cmd in (("Open", self.open_file), ("Open folder", self.open_folder),
                           ("Download again", self.again), ("Copy address", self.copy),
                           ("Remove from history", self.remove), ("Clear history...", self.clear)):
            ttk.Button(side, text=_(label), command=cmd, width=20).pack(fill="x", pady=S(2))
        ttk.Label(side, text=_("Removing from history never deletes the file."), foreground="#5a6678",
                  wraplength=S(150)).pack(anchor="w", pady=(S(12), 0))

        # ---- statistics
        sf = ttk.Frame(nb, padding=S(12))
        nb.add(sf, text=_("Statistics"))
        self.sf = sf
        self.items_by_id = {}
        self.reload()
        self.draw_stats()
        nb.bind("<<NotebookTabChanged>>", lambda e: self.draw_stats())
        self.lift()
        self.focus_force()

    # ---------------------------------------------------------------- list
    def _days(self):
        return next((d for p, d in PERIODS if _(p) == self.period.get()), None)

    def _category(self):
        c = self.cat.get()
        return next((k for k in util.CATEGORIES if _(k) == c), None)

    def reload(self):
        items = self.h.search(self.q.get(), self._days(), self._category())
        self.tv.delete(*self.tv.get_children())
        self.items_by_id = {}
        for i in items[:5000]:
            iid = i["id"]
            if iid in self.items_by_id:
                continue
            self.items_by_id[iid] = i
            took = util.fmt_eta(i["seconds"]) or "<1 sec"
            self.tv.insert("", "end", iid=iid, text=" " + i["name"], image=self.app.icons.get(i["category"]),
                           values=(util.fmt_size(i["size"]), util.fmt_date(i["finished"]), took,
                                   util.fmt_rate(i["speed"]), i.get("host", "")))
        total = sum(i["size"] for i in items)
        self.count.configure(text=_("{n} download(s), {size}").format(n=len(items), size=util.fmt_size(total)))

    def selected(self):
        return [self.items_by_id[i] for i in self.tv.selection() if i in self.items_by_id]

    def open_file(self):
        for i in self.selected()[:1]:
            if os.path.exists(i["path"]):
                winapi.open_path(i["path"])
            else:
                messagebox.showinfo(APP_NAME, _("The file is no longer at\n{path}").format(path=i["path"]), parent=self)

    def open_folder(self):
        for i in self.selected()[:1]:
            p = i["path"]
            winapi.show_in_folder(p if os.path.exists(p) else os.path.dirname(p))

    def again(self):
        for i in self.selected()[:1]:
            self.app.new_download(i["url"])

    def copy(self):
        sel = self.selected()
        if sel:
            text = "\n".join(i["url"] for i in sel)
            self.clipboard_clear()
            self.clipboard_append(text)
            self.app._last_clip = text

    def remove(self):
        sel = self.selected()
        if sel:
            self.h.remove([i["id"] for i in sel])
            self.reload()

    def clear(self):
        if messagebox.askyesno(APP_NAME, _("Forget the whole download history?\n\nThe downloaded files stay on your disk."),
                               parent=self):
            self.h.clear()
            self.reload()
            self.draw_stats()

    # ---------------------------------------------------------------- statistics
    def draw_stats(self):
        S, f = self.S, self.sf
        for w in f.winfo_children():
            w.destroy()
        st = self.h.stats()
        theme = getattr(self.app, "theme", None)
        card_bg = theme.c("card") if theme else "#f4f7fb"
        fg = theme.c("fg") if theme else "#1b2533"
        dim = theme.c("dim") if theme else "#5a6678"
        accent = theme.c("accent") if theme else "#0e4fb5"
        cards = ttk.Frame(f)
        cards.pack(fill="x")
        for label, (n, size) in ((_("Today"), st["today"]), (_("Last 7 days"), st["week"]),
                                 (_("Last 30 days"), st["month"]), (_("All time"), st["all"])):
            c = tk.Frame(cards, bg=card_bg, highlightthickness=1, highlightbackground=theme.c("line") if theme else "#dbe3ee")
            c.pack(side="left", fill="x", expand=True, padx=S(4))
            tk.Label(c, text=label, bg=card_bg, fg=dim, font=("Segoe UI", 9)).pack(anchor="w", padx=S(12), pady=(S(8), 0))
            tk.Label(c, text=util.fmt_size(size, "0 Bytes"), bg=card_bg, fg=accent,
                     font=("Segoe UI", 16, "bold")).pack(anchor="w", padx=S(12))
            tk.Label(c, text=_("{n} file(s)").format(n=n), bg=card_bg, fg=fg, font=("Segoe UI", 9)).pack(
                anchor="w", padx=S(12), pady=(0, S(8)))
        facts = ttk.Frame(f)
        facts.pack(fill="x", pady=(S(12), S(4)))
        lines = [(_("Average speed"), util.fmt_rate(st["avg_speed"]) or "-")]
        if st["fastest"]:
            lines.append((_("Fastest download"), f"{st['fastest']['name']}  -  {util.fmt_rate(st['fastest']['speed'])}"))
        if st["largest"]:
            lines.append((_("Largest file"), f"{st['largest']['name']}  -  {util.fmt_size(st['largest']['size'])}"))
        for r, (k, v) in enumerate(lines):
            ttk.Label(facts, text=k, foreground=dim).grid(row=r, column=0, sticky="w", padx=(S(4), S(16)))
            ttk.Label(facts, text=v).grid(row=r, column=1, sticky="w")
        charts = ttk.Frame(f)
        charts.pack(fill="both", expand=True, pady=(S(8), 0))
        self._bar_chart(charts, _("Downloaded per day (last 14 days)"), st["per_day"])
        right = ttk.Frame(charts)
        right.pack(side="left", fill="both", expand=True, padx=(S(16), 0))
        self._share(right, _("By type"), [(_(k), v[1], self.app.icons.get(k)) for k, v in st["categories"]])
        self._share(right, _("Top websites"), [(h, v[1], None) for h, v in st["hosts"]])

    def _bar_chart(self, parent, title, days):
        S = self.S
        theme = getattr(self.app, "theme", None)
        box = ttk.Frame(parent)
        box.pack(side="left", fill="both", expand=True)
        ttk.Label(box, text=title, font=("Segoe UI", 10, "bold")).pack(anchor="w")
        w, h = S(560), S(240)
        bg = theme.c("bg2") if theme else "#ffffff"
        c = tk.Canvas(box, width=w, height=h, bg=bg, highlightthickness=1,
                      highlightbackground=theme.c("line") if theme else "#dbe3ee")
        c.pack(anchor="w", pady=(S(4), 0))
        top = max((d[1] for d in days), default=0) or 1
        n = len(days)
        left, bottom, right_pad, top_pad = S(10), h - S(34), S(10), S(22)
        bw = (w - left - right_pad) / n
        for i, (label, size, count) in enumerate(days):
            x0 = left + i * bw + bw * 0.18
            x1 = left + (i + 1) * bw - bw * 0.18
            bh = (bottom - top_pad) * size / top
            if size:
                c.create_rectangle(x0, bottom - bh, x1, bottom, fill="#2f7fe0", outline="")
                c.create_text((x0 + x1) / 2, bottom - bh - S(8), text=util.fmt_size(size).split(" ")[0],
                              fill=theme.c("dim") if theme else "#5a6678", font=("Segoe UI", 7))
            c.create_text((x0 + x1) / 2, bottom + S(10), text=label.split(" ")[0],
                          fill=theme.c("dim") if theme else "#5a6678", font=("Segoe UI", 7))
            c.create_text((x0 + x1) / 2, bottom + S(22), text=label.split(" ")[1],
                          fill=theme.c("fg") if theme else "#1b2533", font=("Segoe UI", 8))
        c.create_line(left, bottom, w - right_pad, bottom, fill=theme.c("line") if theme else "#a9b6c8")

    def _share(self, parent, title, rows):
        S = self.S
        theme = getattr(self.app, "theme", None)
        ttk.Label(parent, text=title, font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, S(4)))
        total = sum(r[1] for r in rows) or 1
        if not rows:
            ttk.Label(parent, text=_("Nothing yet"), foreground="#5a6678").pack(anchor="w", pady=(0, S(10)))
            return
        for label, size, img in rows[:6]:
            row = ttk.Frame(parent)
            row.pack(fill="x", pady=S(1))
            if img:
                ttk.Label(row, image=img).pack(side="left")
            ttk.Label(row, text=f" {label}", width=18).pack(side="left")
            bar = tk.Canvas(row, width=S(150), height=S(12), highlightthickness=0,
                            bg=theme.c("bg2") if theme else "#e9eef5")
            bar.pack(side="left", padx=S(4))
            bar.create_rectangle(0, 0, S(150) * size / total, S(12), fill="#2fb42a", outline="")
            ttk.Label(row, text=util.fmt_size(size), foreground="#5a6678").pack(side="left", padx=S(4))
        ttk.Frame(parent, height=S(10)).pack()
