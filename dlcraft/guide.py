"""The User Guide window (Help > User Guide, F1): contents, search, chapters, practice buttons,
and an export to a web page for reading in the browser or printing."""
import html
import os
import re
import tempfile
import tkinter as tk
from tkinter import ttk

from . import APP_NAME, APP_VERSION, guide_text, icons, samples, winapi

_INLINE = re.compile(r"(\*\*.+?\*\*|`.+?`)")


def parse(text=None):
    chapters = []
    cur = None
    for raw in (text or guide_text.GUIDE).strip().splitlines():
        line = raw.rstrip()
        if line.startswith("= "):
            title, _, icon = line[2:].partition("|")
            cur = {"title": title.strip(), "icon": icon.strip() or "folder", "blocks": [], "plain": title.strip()}
            chapters.append(cur)
            continue
        if cur is None or not line.strip():
            continue
        if line.startswith("== "):
            b = ("h2", line[3:].strip())
        elif line.startswith("- "):
            b = ("bullet", line[2:].strip())
        elif re.match(r"^\d+\. ", line):
            n, _, rest = line.partition(". ")
            b = ("num", n, rest.strip())
        elif line.startswith("> "):
            b = ("tip", line[2:].strip())
        elif line.startswith("! "):
            b = ("warn", line[2:].strip())
        elif line.startswith("@ "):
            parts = [p.strip() for p in line[2:].split("|")] + ["", ""]
            b = ("button", parts[0], parts[1], parts[2])
        else:
            b = ("p", line.strip())
        cur["blocks"].append(b)
        cur["plain"] += "\n" + " ".join(x for x in b[1:] if isinstance(x, str))
    for c in chapters:
        c["plain_lower"] = re.sub(r"[*`]", "", c["plain"]).lower()
    return chapters


class GuideWindow(tk.Toplevel):
    def __init__(self, app, chapter=None):
        super().__init__(app.root)
        self.app = app
        S = app.S
        self.S = S
        self.chapters = parse()
        self.index = 0
        self.hits = []
        self.hit_pos = 0
        self.title(f"{APP_NAME} - User Guide")
        self.geometry(f"{S(1060)}x{S(700)}")
        self.minsize(S(760), S(480))
        app.apply_icon_to(self)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda e: self.close())

        # header
        head = tk.Frame(self, bg="#0e4fb5")
        head.pack(side="top", fill="x")
        tk.Label(head, image=app.icons.get("app_logo", "toolbar"), bg="#0e4fb5").pack(side="left", padx=(S(14), S(8)),
                                                                                   pady=S(8))
        tk.Label(head, text=f"{APP_NAME} User Guide", bg="#0e4fb5", fg="#ffffff",
                 font=("Segoe UI", 14, "bold")).pack(side="left")
        tk.Label(head, text=f"   version {APP_VERSION}", bg="#0e4fb5", fg="#cfe2ff",
                 font=("Segoe UI", 9)).pack(side="left", pady=(S(6), 0))

        # bottom bar
        bar = ttk.Frame(self, padding=(S(10), S(6)))
        bar.pack(side="bottom", fill="x")
        self.prev_btn = ttk.Button(bar, text="◀  Previous", command=lambda: self.show(self.index - 1))
        self.prev_btn.pack(side="left")
        self.next_btn = ttk.Button(bar, text="Next  ▶", command=lambda: self.show(self.index + 1))
        self.next_btn.pack(side="left", padx=S(6))
        self.pos = ttk.Label(bar, text="", foreground="#5a6678")
        self.pos.pack(side="left", padx=S(10))
        ttk.Button(bar, text="Close", width=10, command=self.close).pack(side="right")
        ttk.Button(bar, text="Open as web page (print)", command=self.export).pack(side="right", padx=S(6))

        body = ttk.PanedWindow(self, orient="horizontal")
        body.pack(side="top", fill="both", expand=True)

        # contents + search
        left = ttk.Frame(body, padding=(S(8), S(8), 0, S(8)))
        sf = ttk.Frame(left)
        sf.pack(fill="x")
        ttk.Label(sf, text="Search").pack(side="left")
        self.q = tk.StringVar()
        se = ttk.Entry(sf, textvariable=self.q)
        se.pack(side="left", fill="x", expand=True, padx=(S(6), 0))
        se.bind("<KeyRelease>", lambda e: self._search() if e.keysym != "Return" else None)
        se.bind("<Return>", lambda e: self._next_hit())
        self.found = ttk.Label(left, text="", foreground="#5a6678")
        self.found.pack(anchor="w", pady=(S(2), S(4)))
        self.toc = ttk.Treeview(left, show="tree", selectmode="browse")
        self.toc.pack(fill="both", expand=True)
        self.toc.bind("<<TreeviewSelect>>", self._toc_select)
        body.add(left, weight=0)

        # reading area
        right = ttk.Frame(body)
        th = app.theme
        self.th = th
        self.text = tk.Text(right, wrap="word", padx=S(28), pady=S(18), font=("Segoe UI", 10), relief="flat",
                            bg=th.c("bg2"), fg=th.c("fg"), cursor="arrow", spacing1=S(2), spacing3=S(4),
                            highlightthickness=0, borderwidth=0)
        vs = ttk.Scrollbar(right, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=vs.set)
        vs.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        body.add(right, weight=1)
        self._tags()
        self.text.bind("<Key>", lambda e: None if (e.state & 4 and e.keysym.lower() in ("c", "a")) else "break")
        self.after(30, lambda: body.sashpos(0, S(320)))
        self._fill_toc()
        self.show(self._find(chapter) if chapter else 0)
        self.lift()
        self.focus_force()

    # ---------------------------------------------------------------- look
    def _tags(self):
        S, t, th = self.S, self.text, self.th
        t.tag_configure("h1", font=("Segoe UI", 18, "bold"), foreground=th.c("h1"), spacing3=S(10))
        t.tag_configure("h2", font=("Segoe UI", 12, "bold"), foreground=th.c("fg"), spacing1=S(14), spacing3=S(4))
        t.tag_configure("p", spacing3=S(6), lmargin1=0, lmargin2=0)
        t.tag_configure("bullet", lmargin1=S(14), lmargin2=S(30), spacing3=S(3))
        t.tag_configure("num", lmargin1=S(14), lmargin2=S(34), spacing3=S(3))
        t.tag_configure("numlabel", font=("Segoe UI", 10, "bold"), foreground=th.c("accent"))
        t.tag_configure("tip", background=th.c("tip"), lmargin1=S(12), lmargin2=S(12), rmargin=S(16),
                        spacing1=S(8), spacing3=S(8))
        t.tag_configure("warn", background=th.c("warn"), lmargin1=S(12), lmargin2=S(12), rmargin=S(16),
                        spacing1=S(8), spacing3=S(8))
        t.tag_configure("boxlabel", font=("Segoe UI", 10, "bold"))
        t.tag_configure("bold", font=("Segoe UI", 10, "bold"))
        t.tag_configure("code", font=("Consolas", 10), foreground=th.c("code_fg"), background=th.c("code_bg"))
        t.tag_configure("btnline", lmargin1=S(14), spacing1=S(6), spacing3=S(6))
        t.tag_configure("note", foreground=th.c("dim"))
        t.tag_configure("hit", background=th.c("hit"))
        t.tag_raise("hit")
        st = ttk.Style(self)
        st.configure("Guide.TButton", font=("Segoe UI", 9, "bold"), padding=(S(10), S(3)))

    def _fill_toc(self, only=None):
        self.toc.delete(*self.toc.get_children())
        for i, c in enumerate(self.chapters):
            if only is not None and i not in only:
                continue
            self.toc.insert("", "end", iid=str(i), text=f" {c['title']}", image=self._icon(c["icon"]))

    def _icon(self, name):
        try:
            return self.app.icons.get(name, "small" if name in icons.SMALL else "tiny")
        except Exception:  # noqa: BLE001
            return self.app.icons.get("folder")

    # ---------------------------------------------------------------- showing a chapter
    def _find(self, key):
        key = (key or "").lower()
        for i, c in enumerate(self.chapters):
            if key in c["title"].lower():
                return i
        return 0

    def show(self, i):
        if not self.chapters:
            return
        i = max(0, min(len(self.chapters) - 1, i))
        self.index = i
        c = self.chapters[i]
        t = self.text
        t.configure(state="normal")
        for w in t.window_names():
            try:
                self.nametowidget(w).destroy()
            except (KeyError, tk.TclError):
                pass
        t.delete("1.0", "end")
        t.insert("end", c["title"] + "\n", "h1")
        for b in c["blocks"]:
            kind = b[0]
            if kind == "h2":
                t.insert("end", b[1] + "\n", "h2")
            elif kind == "p":
                self._inline(b[1], "p")
                t.insert("end", "\n", "p")
            elif kind == "bullet":
                t.insert("end", "•  ", "bullet")
                self._inline(b[1], "bullet")
                t.insert("end", "\n", "bullet")
            elif kind == "num":
                t.insert("end", f"{b[1]}.  ", ("num", "numlabel"))
                self._inline(b[2], "num")
                t.insert("end", "\n", "num")
            elif kind in ("tip", "warn"):
                t.insert("end", ("Tip:  " if kind == "tip" else "⚠  Careful:  "), (kind, "boxlabel"))
                self._inline(b[1], kind)
                t.insert("end", "\n", kind)
            elif kind == "button":
                _k, action, label, note = b
                btn = ttk.Button(t, text=label, style="Guide.TButton", cursor="hand2",
                                 command=lambda a=action: self.run(a))
                t.insert("end", "", "btnline")
                t.window_create("end", window=btn)
                if note:
                    t.insert("end", "   " + note, ("btnline", "note"))
                t.insert("end", "\n", "btnline")
        t.configure(state="disabled")
        t.yview_moveto(0)
        self.pos.configure(text=f"Chapter {i + 1} of {len(self.chapters)}")
        self.prev_btn.configure(state="normal" if i > 0 else "disabled")
        self.next_btn.configure(state="normal" if i < len(self.chapters) - 1 else "disabled")
        if self.toc.exists(str(i)) and self.toc.selection() != (str(i),):
            self.toc.selection_set(str(i))
            self.toc.see(str(i))
        self._highlight()

    def _inline(self, text, base):
        for part in _INLINE.split(text):
            if not part:
                continue
            if part.startswith("**") and part.endswith("**"):
                self.text.insert("end", part[2:-2], (base, "bold"))
            elif part.startswith("`") and part.endswith("`"):
                self.text.insert("end", part[1:-1], (base, "code"))
            else:
                self.text.insert("end", part, base)

    def _toc_select(self, _e=None):
        sel = self.toc.selection()
        if sel and int(sel[0]) != self.index:
            self.show(int(sel[0]))

    # ---------------------------------------------------------------- search
    def _search(self):
        q = self.q.get().strip().lower()
        if not q:
            self._fill_toc()
            self.found.configure(text="")
            self.toc.selection_set(str(self.index))
            self._highlight()
            return
        matches = [i for i, c in enumerate(self.chapters) if q in c["plain_lower"]]
        self._fill_toc(set(matches))
        self.found.configure(text=f"{len(matches)} chapter(s) mention “{self.q.get().strip()}”"
                             if matches else "Nothing found - try another word")
        if matches:
            if self.index not in matches:
                self.show(matches[0])
            else:
                self.toc.selection_set(str(self.index))
                self._highlight()

    def _highlight(self):
        t = self.text
        t.tag_remove("hit", "1.0", "end")
        self.hits = []
        q = self.q.get().strip()
        if not q:
            return
        start = "1.0"
        while True:
            pos = t.search(q, start, stopindex="end", nocase=True)
            if not pos:
                break
            end = f"{pos}+{len(q)}c"
            t.tag_add("hit", pos, end)
            self.hits.append(pos)
            start = end
        self.hit_pos = 0
        if self.hits:
            t.see(self.hits[0])

    def _next_hit(self):
        if not self.hits:
            return
        self.hit_pos = (self.hit_pos + 1) % len(self.hits)
        self.text.see(self.hits[self.hit_pos])

    # ---------------------------------------------------------------- actions
    def run(self, action):
        a = self.app
        kind, _, arg = action.partition(":")
        g = guide_text
        if kind == "chapter":
            self.show(self._find(arg))
            return
        if kind == "options":
            a.cmd_options(arg or None)
        elif kind == "browser":
            a.cmd_browser()
        elif kind == "scheduler":
            a.cmd_scheduler()
        elif kind == "install":
            a.cmd_install()
        elif kind == "roadmap":
            a.cmd_roadmap()
        elif kind == "history":
            a.cmd_history()
        elif kind == "open_downloads":
            root = a.manager.settings.get("save_root")
            os.makedirs(root, exist_ok=True)
            winapi.open_path(root)
        elif kind == "practice":
            if arg == "image":
                a.new_download(samples.IMAGES[1][1])
            elif arg in ("video_file", "checksum"):
                a.new_download(g.VIDEO_FILE_SAMPLE, checksum=g.VIDEO_FILE_SHA256)
            elif arg == "ftp":
                a.new_download(g.FTP_SAMPLE, checksum=g.FTP_SAMPLE_SHA256)
            elif arg == "stream":
                from .dialogs import VideoDialog
                VideoDialog(a, g.STREAM_SAMPLE, title="Big Buck Bunny (public test stream)")
            elif arg == "batch":
                from .dialogs import BatchDialog
                BatchDialog(a, list_text="\n".join(u for _t, u in samples.ALL))
            elif arg == "queue":
                a.cmd_all_samples()
                a.show_main()

    # ---------------------------------------------------------------- web page
    def to_html(self):
        def inline(s):
            s = html.escape(s)
            s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
            return re.sub(r"`(.+?)`", r"<code>\1</code>", s)
        out = [f"<!doctype html><html><head><meta charset='utf-8'><title>{APP_NAME} User Guide</title><style>"
               "body{font:15px/1.55 'Segoe UI',system-ui,sans-serif;color:#1b2533;max-width:860px;margin:0 auto;padding:24px}"
               "header{background:#0e4fb5;color:#fff;padding:22px 26px;border-radius:10px;margin-bottom:24px}"
               "header h1{margin:0;font-size:28px}header p{margin:4px 0 0;color:#cfe2ff}"
               "nav{columns:2;background:#f4f7fb;border:1px solid #dbe3ee;border-radius:8px;padding:12px 24px}"
               "nav a{color:#0b57c9;text-decoration:none;display:block;padding:2px 0}"
               "h1.ch{color:#0d3f86;border-bottom:2px solid #dbe3ee;padding-bottom:6px;margin-top:48px;page-break-before:always}"
               "h2{font-size:18px;margin:22px 0 6px}code{font-family:Consolas,monospace;background:#eef1f5;color:#0b3f86;"
               "padding:1px 5px;border-radius:4px;word-break:break-all}.tip,.warn{padding:10px 14px;border-radius:8px;margin:10px 0}"
               ".tip{background:#eaf3ff}.warn{background:#fff3e0}.btn{display:inline-block;border:1px solid #9cc0ea;"
               "background:#f1f7ff;border-radius:5px;padding:3px 10px;font-weight:600;font-size:13px}"
               ".note{color:#5a6678;font-size:13px}@media print{nav{columns:2}a{color:#000}}"
               "</style></head><body>",
               f"<header><h1>{APP_NAME} User Guide</h1><p>Version {APP_VERSION} - everything about using the app</p></header>",
               "<nav>" + "".join(f"<a href='#c{i}'>{i + 1}. {html.escape(c['title'])}</a>"
                                 for i, c in enumerate(self.chapters)) + "</nav>"]
        for i, c in enumerate(self.chapters):
            out.append(f"<h1 class='ch' id='c{i}'>{i + 1}. {html.escape(c['title'])}</h1>")
            lst = None
            for b in c["blocks"]:
                k = b[0]
                want = "ul" if k == "bullet" else "ol" if k == "num" else None
                if lst and lst != want:
                    out.append(f"</{lst}>")
                    lst = None
                if want and not lst:
                    out.append(f"<{want}>")
                    lst = want
                if k == "h2":
                    out.append(f"<h2>{inline(b[1])}</h2>")
                elif k == "p":
                    out.append(f"<p>{inline(b[1])}</p>")
                elif k == "bullet":
                    out.append(f"<li>{inline(b[1])}</li>")
                elif k == "num":
                    out.append(f"<li value='{b[1]}'>{inline(b[2])}</li>")
                elif k == "tip":
                    out.append(f"<div class='tip'><b>Tip:</b> {inline(b[1])}</div>")
                elif k == "warn":
                    out.append(f"<div class='warn'><b>&#9888; Careful:</b> {inline(b[1])}</div>")
                elif k == "button":
                    if not b[1].startswith("chapter"):
                        out.append(f"<p>In the app: <span class='btn'>{html.escape(b[2])}</span> "
                                   f"<span class='note'>{html.escape(b[3])}</span></p>")
            if lst:
                out.append(f"</{lst}>")
        out.append("</body></html>")
        return "".join(out)

    def export(self):
        path = os.path.join(tempfile.gettempdir(), f"{APP_NAME} - User Guide.html")
        with open(path, "w", encoding="utf-8") as f:
            f.write(self.to_html())
        winapi.open_path(path)
        return path

    def close(self):
        if getattr(self.app, "guide_window", None) is self:
            self.app.guide_window = None
        self.destroy()
