"""Dialog windows."""
import os
import re
import threading
import time
import tkinter as tk
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from tkinter import filedialog, messagebox, ttk

from . import APP_NAME, APP_VERSION, desktop, engine, netconf, safety, util, winapi
from .bridge import PORT as BRIDGE_PORT
from .i18n import _, translate_tree


class Dialog(tk.Toplevel):
    def __init__(self, app, title, modal=False):
        super().__init__(app.root)
        self.app = app
        self.S = app.S
        self.title(title)
        self.resizable(False, False)
        # With the main window open the dialog sits on it; with the app in the tray the dialog
        # appears on its own (with its own taskbar button), like a standalone download window.
        self.standalone = app.root.state() in ("withdrawn", "iconic")
        if not self.standalone:
            self.transient(app.root)
        self.body = ttk.Frame(self, padding=self.S(12))
        self.body.pack(fill="both", expand=True)
        self.bind("<Escape>", lambda e: self.destroy())
        self._modal = modal

    def finish_layout(self):
        self.update_idletasks()
        r = self.app.root
        if self.standalone:
            x = (self.winfo_screenwidth() - self.winfo_reqwidth()) // 2
            y = (self.winfo_screenheight() - self.winfo_reqheight()) // 3
        else:
            x = r.winfo_rootx() + (r.winfo_width() - self.winfo_reqwidth()) // 2
            y = r.winfo_rooty() + (r.winfo_height() - self.winfo_reqheight()) // 3
        self.geometry(f"+{max(0, x)}+{max(0, y)}")
        self.app.apply_icon_to(self)
        translate_tree(self)
        if self._modal:
            self.grab_set()
        self.lift()
        self.focus_force()

    def pop_to_front(self):
        """Come in front of the browser and take the keyboard (for windows the browser opened)."""
        self.attributes("-topmost", True)

        def front():
            if self.winfo_exists():
                winapi.bring_to_front(winapi.window_handle(self))
                self.focus_force()
        self.after(60, front)
        self.after(1500, lambda: self.winfo_exists() and self.attributes("-topmost", False))


# ------------------------------------------------------------------------- Add URL
class AddUrlDialog(Dialog):
    def __init__(self, app):
        super().__init__(app, "Enter new address to download", modal=True)
        S, b = self.S, self.body
        clip = ""
        try:
            c = app.root.clipboard_get().strip()
            if util.looks_like_url(c):
                clip = c
        except tk.TclError:
            pass
        ttk.Label(b, text="Address").grid(row=0, column=0, sticky="w")
        self.url = tk.StringVar(value=clip)
        e = ttk.Entry(b, textvariable=self.url, width=70)
        e.grid(row=0, column=1, columnspan=3, sticky="ew", padx=(S(8), 0))
        e.select_range(0, "end")
        e.focus_set()
        self.use_auth = tk.BooleanVar(value=False)
        ttk.Checkbutton(b, text="Use authorization", variable=self.use_auth, command=self._auth).grid(
            row=1, column=1, sticky="w", pady=(S(10), S(4)))
        self.user, self.pw = tk.StringVar(), tk.StringVar()
        ttk.Label(b, text="Login").grid(row=2, column=0, sticky="w")
        self.ue = ttk.Entry(b, textvariable=self.user, width=28, state="disabled")
        self.ue.grid(row=2, column=1, sticky="w", padx=(S(8), 0))
        ttk.Label(b, text="Password").grid(row=3, column=0, sticky="w", pady=S(4))
        self.pe = ttk.Entry(b, textvariable=self.pw, width=28, show="*", state="disabled")
        self.pe.grid(row=3, column=1, sticky="w", padx=(S(8), 0))
        bf = ttk.Frame(b)
        bf.grid(row=4, column=0, columnspan=4, sticky="e", pady=(S(12), 0))
        ttk.Button(bf, text="OK", width=11, command=self.ok, default="active").pack(side="left", padx=S(4))
        ttk.Button(bf, text="Cancel", width=11, command=self.destroy).pack(side="left")
        self.bind("<Return>", lambda e: self.ok())
        self.finish_layout()

    def _auth(self):
        st = "normal" if self.use_auth.get() else "disabled"
        self.ue.configure(state=st)
        self.pe.configure(state=st)

    def ok(self):
        url = self.url.get().strip()
        if not url:
            return
        if "://" not in url:
            url = "http://" + url
        if not util.looks_like_url(url):
            messagebox.showerror(APP_NAME, "Please enter a valid http, https or ftp address.", parent=self)
            return
        auth = (self.user.get(), self.pw.get()) if self.use_auth.get() and self.user.get() else None
        self.destroy()
        FileInfoDialog(self.app, url, auth=auth)


# ------------------------------------------------------------------------- File info
class FileInfoDialog(Dialog):
    def __init__(self, app, url, auth=None, from_clipboard=False, description="", referer="", headers=None,
                 filename_hint="", skip_stream_check=False, checksum=""):
        super().__init__(app, "Download File Info")
        S, b = self.S, self.body
        self.skip_stream_check = skip_stream_check
        self.from_clipboard = from_clipboard
        self.auth = auth
        self.referer = referer
        self.headers = dict(headers or {})
        self.hint = filename_hint if filename_hint and "." in filename_hint else ""
        self.info = None
        self._name_edited = False
        m = app.manager
        name = self.hint or util.filename_from_url(url)
        cat = util.category_for(name)

        ttk.Label(b, text="URL").grid(row=0, column=0, sticky="w")
        self.url = tk.StringVar(value=url)
        ttk.Entry(b, textvariable=self.url, width=64).grid(row=0, column=1, columnspan=3, sticky="ew", padx=(S(8), 0))
        ttk.Label(b, text="Category").grid(row=1, column=0, sticky="w", pady=S(8))
        self.cat = tk.StringVar(value=cat)
        cb = ttk.Combobox(b, textvariable=self.cat, values=util.CATEGORIES, state="readonly", width=20)
        cb.grid(row=1, column=1, sticky="w", padx=(S(8), 0))
        cb.bind("<<ComboboxSelected>>", lambda e: self._cat_changed())
        ttk.Label(b, text="Save As").grid(row=2, column=0, sticky="w")
        self.path = tk.StringVar(value=os.path.join(m.save_dir_for(cat), name))
        pe = ttk.Entry(b, textvariable=self.path, width=58)
        pe.grid(row=2, column=1, columnspan=2, sticky="ew", padx=(S(8), 0))
        pe.bind("<Key>", lambda e: setattr(self, "_name_edited", True))
        ttk.Button(b, text="...", width=3, command=self.browse).grid(row=2, column=3, padx=(S(4), 0))
        self.remember = tk.BooleanVar(value=False)
        self.rem_cb = ttk.Checkbutton(b, text=_("Remember this path for \"{cat}\" category").format(cat=_(cat)),
                                      variable=self.remember)
        self.rem_cb.grid(row=3, column=1, columnspan=3, sticky="w", pady=(S(4), 0))
        ttk.Label(b, text="Description").grid(row=4, column=0, sticky="nw", pady=S(8))
        self.desc = tk.Text(b, width=58, height=3, font=("Segoe UI", 9), relief="solid", bd=1)
        self.desc.insert("1.0", description)
        self.desc_text = description
        self.desc.grid(row=4, column=1, columnspan=3, sticky="ew", padx=(S(8), 0), pady=S(8))
        self.size_lbl = ttk.Label(b, text="File size:  checking...", foreground="#555555")
        self.size_lbl.grid(row=5, column=1, sticky="w", padx=(S(8), 0))
        if self.headers.get("Cookie") or self.referer:
            ttk.Label(b, text="✓ From the browser" + (" (with your login cookies)" if self.headers.get("Cookie") else ""),
                      foreground="#1a7f20").grid(row=5, column=2, columnspan=2, sticky="e")
        ttk.Label(b, text="Checksum").grid(row=6, column=0, sticky="w", pady=(S(8), 0))
        self.checksum = tk.StringVar(value=checksum)
        ttk.Entry(b, textvariable=self.checksum, width=58).grid(row=6, column=1, columnspan=3, sticky="ew",
                                                                padx=(S(8), 0), pady=(S(8), 0))
        ttk.Label(b, text="Optional: paste the MD5 / SHA-1 / SHA-256 the website shows, and the file is checked "
                          "after downloading.", foreground="#666666").grid(row=7, column=1, columnspan=3, sticky="w",
                                                                             padx=(S(8), 0))
        bf = ttk.Frame(b)
        bf.grid(row=8, column=0, columnspan=4, sticky="e", pady=(S(12), 0))
        self.later_btn = ttk.Button(bf, text="Download Later", width=15, command=self.later)
        self.later_btn.pack(side="left", padx=S(4))
        ttk.Button(bf, text="Start Download", width=15, command=self.start, default="active").pack(side="left", padx=S(4))
        ttk.Button(bf, text="Cancel", width=11, command=self.destroy).pack(side="left", padx=(S(4), 0))
        self.bind("<Return>", lambda e: self.start())
        self.finish_layout()
        if from_clipboard:
            self.pop_to_front()
        threading.Thread(target=self._probe, args=(url,), daemon=True).start()
        self.after(200, self._poll)

    def _probe(self, url):
        try:
            self.info = engine.probe(url, self.referer, self.auth, self.headers)
        except Exception as e:  # noqa: BLE001
            self.info = {"error": str(e)}

    def _poll(self):
        if not self.winfo_exists():
            return
        if self.info is None:
            self.after(200, self._poll)
            return
        if "error" in self.info:
            self.size_lbl.configure(text=f"File size:  unknown ({self.info['error'][:60]})", foreground="#b3261e")
            return
        from . import media
        if not self.skip_stream_check and media.kind_of(self.info.get("final_url", ""), self.info.get("content_type", "")):
            # a streaming video playlist, not a file: let the person choose the quality instead
            url = self.url.get().strip()
            self.destroy()
            VideoDialog(self.app, url, self.referer, self.headers, self.desc_text, from_browser=self.from_clipboard)
            return
        sz = util.fmt_size(self.info["size"])
        res = _("resume supported") if self.info["resumable"] else _("resume NOT supported")
        self.size_lbl.configure(text=_("File size:  {size}    ({res})").format(size=sz, res=res))
        if not self._name_edited:
            name = self.info["filename"]
            if self.hint and ("." not in name or name == "index.html"):
                name = self.hint
            cat = util.category_for(name)
            self.cat.set(cat)
            self.path.set(os.path.join(self.app.manager.save_dir_for(cat), name))
            self.rem_cb.configure(text=_("Remember this path for \"{cat}\" category").format(cat=_(cat)))

    def _cat_changed(self):
        name = os.path.basename(self.path.get()) or "download"
        self.path.set(os.path.join(self.app.manager.save_dir_for(self.cat.get()), name))
        self.rem_cb.configure(text=_("Remember this path for \"{cat}\" category").format(cat=_(self.cat.get())))

    def browse(self):
        cur = self.path.get()
        p = filedialog.asksaveasfilename(parent=self, initialdir=os.path.dirname(cur),
                                         initialfile=os.path.basename(cur), title="Save As")
        if p:
            self.path.set(os.path.normpath(p))
            self._name_edited = True

    def _add(self, start, queue=None):
        m = self.app.manager
        url = self.url.get().strip()
        path = self.path.get().strip()
        if not url or not path:
            return None
        dup = next((t for t in m.tasks if t.url == url and t.status != "Complete"), None)
        if dup and not messagebox.askyesno(APP_NAME, "This address is already in the download list.\n\n"
                                           "Add it again as a new download?", parent=self):
            return None
        save_dir, name = os.path.dirname(path), os.path.basename(path)
        if self.remember.get():
            m.settings.setdefault("category_paths", {})[self.cat.get()] = save_dir
        size = self.info.get("size", -1) if self.info and "error" not in self.info else -1
        res = self.info.get("resumable") if self.info and "error" not in self.info else None
        t = m.add(url, name, save_dir, self.cat.get(), self.desc.get("1.0", "end").strip(), self.referer,
                  self.auth, start=False, queue=queue, size=size, resumable=res, headers=self.headers)
        from . import safety
        algo, hexd = safety.clean_checksum(self.checksum.get())
        if hexd:
            t.checksum_expected = hexd
        self.destroy()
        if start:
            self.app.start_task(t)
        return t

    def start(self):
        self._add(True)

    def later(self):
        menu = tk.Menu(self, tearoff=0)
        for q in self.app.manager.queues:
            menu.add_command(label=f"Add to '{q.name}'", command=lambda n=q.name: self._later(n))
        x = self.later_btn.winfo_rootx()
        y = self.later_btn.winfo_rooty() + self.later_btn.winfo_height()
        menu.tk_popup(x, y)

    def _later(self, qname):
        t = self._add(False, qname)
        if t:
            q = self.app.manager.queue(qname)
            if q.running:
                t.status = "Queued"
                self.app.manager.pump_queues()
            else:
                t.status = "Stopped"
            self.app.flash(f"Added to '{qname}'. Press Start Queue to begin.")
            self.app.refresh(force=True)


# ------------------------------------------------------------------------- Video (HLS / DASH)
class VideoDialog(Dialog):
    """Choose the quality of a streaming video and where to save it."""

    def __init__(self, app, url, referer="", headers=None, title="", from_browser=False):
        super().__init__(app, "Download video")
        S, b = self.S, self.body
        self.url, self.referer, self.headers = url, referer, dict(headers or {})
        self.page_title = title
        self.info = None
        self._name_edited = False
        hdr = ttk.Frame(b)
        hdr.grid(row=0, column=0, columnspan=4, sticky="ew", pady=(0, S(8)))
        ttk.Label(hdr, image=app.icons.get("Video")).pack(side="left", padx=(0, S(8)))
        host = urllib.parse.urlsplit(referer or url).netloc
        ttk.Label(hdr, text=(title or "Streaming video")[:80], font=("Segoe UI", 10, "bold")).pack(side="left")
        ttk.Label(hdr, text=f"   {host}", foreground="#5a6678").pack(side="left")
        self.state = ttk.Label(b, text="Reading the video information...", foreground="#9a6700")
        self.state.grid(row=1, column=0, columnspan=4, sticky="w")
        cols = ("res", "rate", "size", "fmt")
        self.q = ttk.Treeview(b, columns=cols, show="tree headings", height=7, selectmode="browse")
        self.q.heading("#0", text="Quality")
        for c, t, w, a in (("res", "Resolution", 100, "w"), ("rate", "Bit rate", 90, "e"),
                           ("size", "Estimated size", 110, "e"), ("fmt", "Format", 90, "w")):
            self.q.heading(c, text=t)
            self.q.column(c, width=S(w), anchor=a, stretch=False)
        self.q.column("#0", width=S(170))
        self.q.grid(row=2, column=0, columnspan=4, sticky="ew", pady=S(6))
        self.q.bind("<<TreeviewSelect>>", lambda e: self._quality_changed())
        ttk.Label(b, text="Audio").grid(row=3, column=0, sticky="w")
        self.audio = tk.StringVar()
        self.audio_cb = ttk.Combobox(b, textvariable=self.audio, state="disabled", width=40)
        self.audio_cb.grid(row=3, column=1, columnspan=3, sticky="w", padx=(S(8), 0))
        ttk.Label(b, text="Save As").grid(row=4, column=0, sticky="w", pady=S(8))
        name = util.safe_filename(title)[:120] if title else os.path.splitext(util.filename_from_url(url))[0]
        if not name or name.lower() in ("master", "index", "playlist", "manifest", "video"):
            name = util.safe_filename(host.replace("www.", "") + " video") if host else "video"
        self.path = tk.StringVar(value=os.path.join(app.manager.save_dir_for("Video"), name + ".mp4"))
        pe = ttk.Entry(b, textvariable=self.path, width=62)
        pe.grid(row=4, column=1, columnspan=2, sticky="ew", padx=(S(8), 0))
        pe.bind("<Key>", lambda e: setattr(self, "_name_edited", True))
        ttk.Button(b, text="...", width=3, command=self.browse).grid(row=4, column=3, padx=(S(4), 0))
        self.note = ttk.Label(b, text="", foreground="#555555", wraplength=S(560))
        self.note.grid(row=5, column=0, columnspan=4, sticky="w")
        bf = ttk.Frame(b)
        bf.grid(row=6, column=0, columnspan=4, sticky="e", pady=(S(10), 0))
        self.file_btn = ttk.Button(bf, text="Download as a normal file", command=self.as_file)
        self.later_btn = ttk.Button(bf, text="Download Later", width=15, command=self.later, state="disabled")
        self.later_btn.pack(side="left", padx=S(4))
        self.start_btn = ttk.Button(bf, text="Start Download", width=15, command=self.start, state="disabled",
                                    default="active")
        self.start_btn.pack(side="left", padx=S(4))
        ttk.Button(bf, text="Cancel", width=11, command=self.destroy).pack(side="left", padx=(S(4), 0))
        self.bind("<Return>", lambda e: self.start())
        self.finish_layout()
        if from_browser:
            self.pop_to_front()
        threading.Thread(target=self._describe, daemon=True).start()
        self.after(200, self._poll)

    def _describe(self):
        from . import media
        try:
            self.info = media.describe(self.url, self.headers, self.referer)
        except Exception as e:  # noqa: BLE001
            self.info = {"error": str(e), "not_stream": "not a stream" in str(e) or "not a video" in str(e)
                         or "not a DASH" in str(e) or "streaming video (HLS" in str(e)}

    def _poll(self):
        if not self.winfo_exists():
            return
        if self.info is None:
            self.after(200, self._poll)
            return
        if "error" in self.info:
            self.state.configure(text=self.info["error"], foreground="#b3261e")
            if self.info.get("not_stream"):
                self.file_btn.pack(side="left", padx=self.S(4), before=self.later_btn)
            return
        i = self.info
        mins = int(i["duration"] // 60)
        self.state.configure(text=f"Length {mins} min {int(i['duration'] % 60)} s  -  {len(i['qualities'])} "
                                  f"quality option(s). Pick one:", foreground="#1a7f20")
        fmt = "MP4" if i["container"] == "mp4" or (self._ffmpeg() and self.app.manager.settings.get("video_to_mp4", True)) \
            else "TS (MPEG)"
        for n, q in enumerate(i["qualities"]):
            self.q.insert("", "end", iid=str(n), text=" " + q["label"].split("  (")[0],
                          values=(q["resolution"], f"{q['bandwidth'] / 1e6:.2f} Mbps" if q["bandwidth"] else "",
                                  ("~" + util.fmt_size(q["est_size"])) if q["est_size"] > 0 else "", fmt))
        self.q.selection_set("0")
        self.later_btn.configure(state="normal")
        self.start_btn.configure(state="normal")
        if not self._name_edited:
            stem = os.path.splitext(self.path.get())[0]
            self.path.set(stem + (".mp4" if fmt == "MP4" else ".ts"))

    def _ffmpeg(self):
        from . import media
        return media.find_ffmpeg(self.app.manager.settings)

    def _quality(self):
        sel = self.q.selection()
        return self.info["qualities"][int(sel[0])] if sel and self.info and "qualities" in self.info else None

    def _audios(self):
        q = self._quality()
        if not q or not q.get("audio_group"):
            return []
        return [a for a in self.info["audios"] if a["group"] == q["audio_group"]]

    def _quality_changed(self):
        auds = self._audios()
        if auds:
            labels = [a["label"] for a in auds]
            self.audio_cb.configure(values=labels, state="readonly")
            default = next((a["label"] for a in auds if a["default"]), labels[0])
            if self.audio.get() not in labels:
                self.audio.set(default)
            joiner = "ffmpeg" if self._ffmpeg() else "the built-in joiner"
            self.note.configure(text=f"Video and sound come separately; they will be joined into one file with {joiner}.")
        else:
            self.audio_cb.configure(values=[], state="disabled")
            self.audio.set("Included in the video")
            self.note.configure(text="")

    def browse(self):
        cur = self.path.get()
        p = filedialog.asksaveasfilename(parent=self, initialdir=os.path.dirname(cur),
                                         initialfile=os.path.basename(cur), title="Save video as",
                                         filetypes=[("Video", "*.mp4 *.ts"), ("All files", "*.*")])
        if p:
            self.path.set(os.path.normpath(p))
            self._name_edited = True

    def _add(self, start, queue=None):
        q = self._quality()
        if not q:
            return None
        auds = self._audios()
        audio = next((a for a in auds if a["label"] == self.audio.get()), auds[0] if auds else None)
        est = q["est_size"]
        if audio and audio.get("bandwidth") and self.info["duration"]:
            est += int(audio["bandwidth"] * self.info["duration"] / 8)
        path = self.path.get().strip()
        m = self.app.manager
        t = m.add_media(self.url, os.path.basename(path), os.path.dirname(path),
                        {"video": q["video"], "audio": audio["track"] if audio else None, "quality": q["label"]},
                        description=self.page_title[:120], referer=self.referer, headers=self.headers,
                        start=False, queue=queue, est_size=est)
        self.destroy()
        if start:
            self.app.start_task(t)
        else:
            t.status = "Queued" if queue and m.queue(queue).running else "Stopped"
            m.pump_queues()
            self.app.flash(f"Added to '{queue}'. Press Start Queue to begin.")
        self.app.refresh(force=True)
        return t

    def start(self):
        if str(self.start_btn["state"]) != "disabled":
            self._add(True)

    def later(self):
        menu = tk.Menu(self, tearoff=0)
        for qq in self.app.manager.queues:
            menu.add_command(label=f"Add to '{qq.name}'", command=lambda n=qq.name: self._add(False, n))
        menu.tk_popup(self.later_btn.winfo_rootx(), self.later_btn.winfo_rooty() + self.later_btn.winfo_height())

    def as_file(self):
        self.destroy()
        FileInfoDialog(self.app, self.url, referer=self.referer, headers=self.headers, description=self.page_title,
                       skip_stream_check=True)


# ------------------------------------------------------------------------- Complete
class CompleteDialog(Dialog):
    def __init__(self, app, t):
        super().__init__(app, "Download complete")
        S, b = self.S, self.body
        self.t = t
        hdr = tk.Frame(b, bg="#ffffff", highlightthickness=1, highlightbackground="#c9d3e0")
        hdr.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, S(10)))
        tk.Label(hdr, image=app.icons.get(t.category), bg="#ffffff").pack(side="left", padx=S(10), pady=S(10))
        tk.Label(hdr, text="Download complete", bg="#ffffff", font=("Segoe UI", 11, "bold"), fg="#1b2533").pack(
            side="left", pady=S(10))
        ttk.Label(b, text="Downloaded").grid(row=1, column=0, sticky="w")
        ttk.Label(b, text=f"{util.fmt_size(t.size)}").grid(row=1, column=1, sticky="w", padx=S(10))
        ttk.Label(b, text="Address").grid(row=2, column=0, sticky="w", pady=S(4))
        ttk.Label(b, text=t.url[:80] + ("..." if len(t.url) > 80 else ""), foreground="#0b57c9").grid(
            row=2, column=1, sticky="w", padx=S(10))
        ttk.Label(b, text="The file saved as").grid(row=3, column=0, sticky="w")
        ttk.Label(b, text=t.path).grid(row=3, column=1, sticky="w", padx=S(10))
        row = 4
        if t.scan_result:
            col = {"clean": "#1a7f20", "threat": "#b3261e"}.get(t.scan_result, "#9a6700")
            mark = {"clean": "✔ ", "threat": "⚠ "}.get(t.scan_result, "")
            ttk.Label(b, text="Virus check").grid(row=row, column=0, sticky="w", pady=(S(4), 0))
            ttk.Label(b, text=mark + t.scan_text, foreground=col).grid(row=row, column=1, sticky="w", padx=S(10),
                                                                       pady=(S(4), 0))
            row += 1
        if t.checksum_result:
            ok = t.checksum_result == "OK"
            ttk.Label(b, text="Checksum").grid(row=row, column=0, sticky="w")
            ttk.Label(b, text="✔ matches - the file is intact" if ok else
                      "✖ does NOT match - the file is damaged or different",
                      foreground="#1a7f20" if ok else "#b3261e").grid(row=row, column=1, sticky="w", padx=S(10))
            row += 1
        bf = ttk.Frame(b)
        bf.grid(row=row, column=0, columnspan=2, sticky="e", pady=(S(14), 0))
        ttk.Button(bf, text="Verify checksum", command=lambda: (self.destroy(), ChecksumDialog(app, t))).pack(
            side="left", padx=S(3))
        ttk.Button(bf, text="Open", width=11, command=self.open, default="active").pack(side="left", padx=S(3))
        ttk.Button(bf, text="Open with...", width=12, command=lambda: (winapi.open_with(t.path), self.destroy())).pack(side="left", padx=S(3))
        ttk.Button(bf, text="Open folder", width=12, command=lambda: (winapi.show_in_folder(t.path), self.destroy())).pack(side="left", padx=S(3))
        ttk.Button(bf, text="Close", width=11, command=self.destroy).pack(side="left", padx=(S(3), 0))
        self.dont = tk.BooleanVar(value=False)
        ttk.Checkbutton(b, text="Don't show this dialog again", variable=self.dont,
                        command=self._dont).grid(row=row + 1, column=0, columnspan=2, sticky="w", pady=(S(10), 0))
        self.finish_layout()
        self.pop_to_front()

    def open(self):
        winapi.open_path(self.t.path)
        self.destroy()

    def _dont(self):
        self.app.manager.settings["show_complete_dialog"] = not self.dont.get()
        self.app.manager.save_soon()


# ------------------------------------------------------------------------- Delete
class DeleteDialog(Dialog):
    def __init__(self, app, tasks):
        super().__init__(app, "Confirm deletion", modal=True)
        S, b = self.S, self.body
        self.tasks = tasks
        txt = tasks[0].filename if len(tasks) == 1 else f"{len(tasks)} selected downloads"
        ttk.Label(b, text=f"Are you sure you want to remove {txt} from the list?").pack(anchor="w")
        self.also = tk.BooleanVar(value=False)
        if any(t.status == "Complete" for t in tasks):
            ttk.Checkbutton(b, text="Also delete the downloaded file(s) from disk", variable=self.also).pack(
                anchor="w", pady=(S(10), 0))
        ttk.Label(b, text="Unfinished parts are always deleted.", foreground="#555555").pack(anchor="w", pady=S(6))
        bf = ttk.Frame(b)
        bf.pack(anchor="e", pady=(S(8), 0))
        ttk.Button(bf, text="Yes", width=11, command=self.ok, default="active").pack(side="left", padx=S(4))
        ttk.Button(bf, text="No", width=11, command=self.destroy).pack(side="left")
        self.bind("<Return>", lambda e: self.ok())
        self.finish_layout()

    def ok(self):
        for t in self.tasks:
            w = self.app.progress_windows.pop(t.id, None)
            if w:
                w.destroy()
            self.app.manager.remove(t, delete_file=self.also.get())
        self.destroy()
        self.app.refresh()


# ------------------------------------------------------------------------- Properties
class PropertiesDialog(Dialog):
    def __init__(self, app, t):
        super().__init__(app, f"File properties - {t.filename}")
        S, b = self.S, self.body
        self.t = t
        hdr = ttk.Frame(b)
        hdr.grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, S(8)))
        ttk.Label(hdr, image=app.icons.get(t.category)).pack(side="left")
        ttk.Label(hdr, text=" " + t.filename, font=("Segoe UI", 10, "bold")).pack(side="left")
        rows = [("Type", f"{t.category} ({util.ext_of(t.filename).upper() or 'file'})"),
                ("Status", t.status if t.status != "Stopped" else f"Stopped at {t.progress * 100:.2f}%"),
                ("Size", util.fmt_size(t.size)),
                ("Added", util.fmt_date(t.added)),
                ("Resume", "Yes" if t.resumable else "No" if t.resumable is False else "Unknown")]
        for i, (k, v) in enumerate(rows, start=1):
            ttk.Label(b, text=k).grid(row=i, column=0, sticky="w", pady=S(1))
            ttk.Label(b, text=v).grid(row=i, column=1, sticky="w", padx=S(10))
        self.name = tk.StringVar(value=t.filename)
        self.dir = tk.StringVar(value=t.save_dir)
        self.url = tk.StringVar(value=t.url)
        self.ref = tk.StringVar(value=t.referer)
        r = len(rows) + 1
        for k, var in (("File name", self.name), ("Save to", self.dir), ("Address", self.url), ("Referer", self.ref)):
            ttk.Label(b, text=k).grid(row=r, column=0, sticky="w", pady=S(3))
            ttk.Entry(b, textvariable=var, width=60).grid(row=r, column=1, sticky="ew", padx=S(10))
            r += 1
        ttk.Button(b, text="...", width=3, command=self.browse).grid(row=r - 3, column=2)
        ttk.Label(b, text="Description").grid(row=r, column=0, sticky="nw", pady=S(3))
        self.desc = tk.Text(b, width=60, height=3, font=("Segoe UI", 9), relief="solid", bd=1)
        self.desc.insert("1.0", t.description)
        self.desc.grid(row=r, column=1, sticky="ew", padx=S(10), pady=S(3))
        bf = ttk.Frame(b)
        bf.grid(row=r + 1, column=0, columnspan=3, sticky="e", pady=(S(10), 0))
        if t.status == "Complete":
            ttk.Button(bf, text="Open", width=11, command=lambda: winapi.open_path(t.path)).pack(side="left", padx=S(3))
        ttk.Button(bf, text="Open folder", width=12, command=lambda: winapi.show_in_folder(
            t.path if os.path.exists(t.path) else t.save_dir)).pack(side="left", padx=S(3))
        ttk.Button(bf, text="OK", width=11, command=self.ok, default="active").pack(side="left", padx=S(3))
        ttk.Button(bf, text="Cancel", width=11, command=self.destroy).pack(side="left", padx=(S(3), 0))
        self.finish_layout()

    def browse(self):
        d = filedialog.askdirectory(parent=self, initialdir=self.dir.get())
        if d:
            self.dir.set(os.path.normpath(d))

    def ok(self):
        t = self.t
        new_name = util.safe_filename(self.name.get().strip() or t.filename)
        new_dir = self.dir.get().strip() or t.save_dir
        if (new_name != t.filename or os.path.normcase(new_dir) != os.path.normcase(t.save_dir)):
            if t.active:
                messagebox.showwarning(APP_NAME, "Stop the download before moving or renaming it.", parent=self)
                return
            try:
                os.makedirs(new_dir, exist_ok=True)
                src = t.path if t.status == "Complete" else t.part_path
                dst = os.path.join(new_dir, new_name) + ("" if t.status == "Complete" else ".dcpart")
                if os.path.exists(src):
                    os.replace(src, dst)
                t.filename, t.save_dir = new_name, new_dir
            except OSError as e:
                messagebox.showerror(APP_NAME, f"Cannot move the file:\n{e}", parent=self)
                return
        t.url = self.url.get().strip() or t.url
        t.referer = self.ref.get().strip()
        t.description = self.desc.get("1.0", "end").strip()
        self.app.manager.save_soon()
        self.app.refresh(force=True)
        self.destroy()


class ChecksumDialog(Dialog):
    """Work out a file's MD5 / SHA-1 / SHA-256 and compare with the one the website shows."""

    def __init__(self, app, t):
        super().__init__(app, f"Verify checksum - {t.filename}")
        S, b = self.S, self.body
        self.t = t
        self.result = None
        self.cancelled = False
        ttk.Label(b, text=t.filename, font=("Segoe UI", 10, "bold")).grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(b, text=t.path, foreground="#5a6678").grid(row=1, column=0, columnspan=3, sticky="w", pady=(0, S(8)))
        self.bar = ttk.Progressbar(b, length=S(520), mode="determinate", maximum=1.0)
        self.bar.grid(row=2, column=0, columnspan=3, sticky="ew")
        self.vals = {}
        for r, a in enumerate(("md5", "sha1", "sha256"), start=3):
            ttk.Label(b, text=safety.NAMES[a]).grid(row=r, column=0, sticky="w", pady=S(3))
            v = tk.StringVar(value="calculating...")
            e = ttk.Entry(b, textvariable=v, width=72, state="readonly")
            e.grid(row=r, column=1, columnspan=2, sticky="w", padx=S(8))
            self.vals[a] = v
        ttk.Label(b, text="Compare with").grid(row=6, column=0, sticky="w", pady=(S(10), 0))
        self.expect = tk.StringVar(value=t.checksum_expected)
        ce = ttk.Entry(b, textvariable=self.expect, width=72)
        ce.grid(row=6, column=1, columnspan=2, sticky="w", padx=S(8), pady=(S(10), 0))
        self.expect.trace_add("write", lambda *a: self._compare())
        self.verdict = ttk.Label(b, text="Paste the checksum from the website to compare.", foreground="#666666",
                                 font=("Segoe UI", 9, "bold"))
        self.verdict.grid(row=7, column=1, columnspan=2, sticky="w", padx=S(8), pady=S(6))
        bf = ttk.Frame(b)
        bf.grid(row=8, column=0, columnspan=3, sticky="e", pady=(S(8), 0))
        ttk.Button(bf, text="Copy SHA-256", command=lambda: self._copy("sha256")).pack(side="left", padx=S(3))
        ttk.Button(bf, text="Close", width=11, command=self.close).pack(side="left", padx=(S(3), 0))
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.finish_layout()
        self._progress = 0.0
        threading.Thread(target=self._work, daemon=True).start()
        self.after(100, self._poll)

    def _work(self):
        try:
            self.result = safety.hash_file(self.t.path, ("md5", "sha1", "sha256"),
                                           progress=lambda p: setattr(self, "_progress", p),
                                           stop=lambda: self.cancelled)
        except OSError as e:
            self.result = {"error": str(e)}

    def _poll(self):
        if not self.winfo_exists():
            return
        self.bar["value"] = self._progress
        if self.result is None:
            self.after(100, self._poll)
            return
        if "error" in self.result:
            for v in self.vals.values():
                v.set("")
            self.verdict.configure(text="Could not read the file: " + self.result["error"], foreground="#b3261e")
            return
        for a, v in self.vals.items():
            v.set(self.result[a])
        self.bar["value"] = 1.0
        self._compare()

    def _compare(self):
        if not self.result or "error" in self.result:
            return
        algo, want = safety.clean_checksum(self.expect.get())
        if not want:
            if self.expect.get().strip():
                self.verdict.configure(text="That doesn't look like a checksum.", foreground="#9a6700")
            return
        if algo not in self.result:
            got = safety.hash_file(self.t.path, (algo,))
            self.result.update(got or {})
        ok = self.result.get(algo) == want
        self.verdict.configure(text=(f"✔ {safety.NAMES[algo]} matches - the file is intact." if ok else
                                     f"✖ {safety.NAMES[algo]} does NOT match - the file is damaged or different."),
                               foreground="#1a7f20" if ok else "#b3261e")
        self.t.checksum_expected = want
        self.t.checksum_result = "OK" if ok else "Mismatch"
        self.app.manager.save_soon()
        self.app.refresh(force=True)

    def _copy(self, algo):
        if self.result and algo in self.result:
            self.clipboard_clear()
            self.clipboard_append(self.result[algo])
            self.app._last_clip = self.result[algo]

    def close(self):
        self.cancelled = True
        self.destroy()


class RefreshAddressDialog(Dialog):
    def __init__(self, app, t):
        super().__init__(app, "Refresh download address", modal=True)
        S, b = self.S, self.body
        self.t = t
        ttk.Label(b, text="When a download link has expired, paste a fresh address for the same file.\n"
                          "The download continues from where it stopped.", foreground="#333333").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, S(8)))
        ttk.Label(b, text="Current").grid(row=1, column=0, sticky="w")
        ttk.Label(b, text=t.url[:90], foreground="#0b57c9").grid(row=1, column=1, sticky="w", padx=S(8))
        ttk.Label(b, text="New address").grid(row=2, column=0, sticky="w", pady=S(8))
        self.url = tk.StringVar()
        e = ttk.Entry(b, textvariable=self.url, width=70)
        e.grid(row=2, column=1, padx=S(8))
        e.focus_set()
        bf = ttk.Frame(b)
        bf.grid(row=3, column=0, columnspan=2, sticky="e")
        ttk.Button(bf, text="OK", width=11, command=self.ok).pack(side="left", padx=S(4))
        ttk.Button(bf, text="Cancel", width=11, command=self.destroy).pack(side="left")
        self.finish_layout()

    def ok(self):
        u = self.url.get().strip()
        if util.looks_like_url(u):
            was = self.t.active
            self.app.manager.stop(self.t)
            self.t.url = u
            self.app.manager.save_soon()
            self.destroy()
            if was:
                self.app.root.after(1500, lambda: self.app.start_task(self.t))


# ------------------------------------------------------------------------- Options
class OptionsDialog(Dialog):
    SPEEDS = [("Low speed: Dial Up modem / ISDN / Bluetooth", 1), ("Medium speed: Direct connection / Wi-Fi", 4),
              ("High speed: Broadband (8 connections)", 8), ("Very high speed: Fiber (16 connections)", 16),
              ("Maximum: 24 connections", 24), ("Maximum: 32 connections", 32)]

    def __init__(self, app, tab=None):
        super().__init__(app, "Download Craft Configuration", modal=True)
        S, b = self.S, self.body
        s = app.manager.settings
        nb = ttk.Notebook(b)
        nb.pack(fill="both", expand=True)
        tabs = {}

        g = ttk.Frame(nb, padding=S(12))
        nb.add(g, text="General")
        tabs["General"] = g
        self.v = {k: tk.BooleanVar(value=s[k]) for k in
                  ("monitor_clipboard", "show_start_dialog", "show_progress_dialog", "show_complete_dialog",
                   "category_folders", "global_limit_on")}
        ttk.Label(g, text="Catching downloads", style="Hdr.TLabel").pack(anchor="w")
        ttk.Checkbutton(g, text="Watch the clipboard and offer to download copied file links",
                        variable=self.v["monitor_clipboard"]).pack(anchor="w", pady=S(4))
        bl = ttk.Label(g, text="Catch downloads from Chrome, Edge and Firefox: Tasks > Browser integration...",
                       style="Link.TLabel", cursor="hand2")
        bl.pack(anchor="w", pady=(0, S(10)))
        bl.bind("<Button-1>", lambda e: (self.destroy(), app.cmd_browser()))
        ttk.Label(g, text="Windows", style="Hdr.TLabel").pack(anchor="w")
        ttk.Checkbutton(g, text="Show the progress window when a download starts",
                        variable=self.v["show_progress_dialog"]).pack(anchor="w", pady=S(2))
        ttk.Checkbutton(g, text="Show the 'Download complete' window",
                        variable=self.v["show_complete_dialog"]).pack(anchor="w", pady=S(2))
        for k in ("minimize_to_tray", "notify_on_complete", "sound_on_complete"):
            self.v[k] = tk.BooleanVar(value=s.get(k, True))
        ttk.Label(g, text="Desktop", style="Hdr.TLabel").pack(anchor="w", pady=(S(10), 0))
        ttk.Checkbutton(g, text="Closing the window keeps Download Craft running in the tray (notification area)",
                        variable=self.v["minimize_to_tray"]).pack(anchor="w", pady=S(2))
        ttk.Checkbutton(g, text="Show a Windows notification when a download finishes",
                        variable=self.v["notify_on_complete"]).pack(anchor="w", pady=S(2))
        ttk.Checkbutton(g, text="Play a sound when a download finishes",
                        variable=self.v["sound_on_complete"]).pack(anchor="w", pady=S(2))
        self.startup_was = desktop.startup_enabled()
        self.startup = tk.BooleanVar(value=self.startup_was)
        ttk.Checkbutton(g, text="Start Download Craft when Windows starts (opens quietly in the tray)",
                        variable=self.startup).pack(anchor="w", pady=S(2))
        from . import i18n
        ttk.Label(g, text="Look and language", style="Hdr.TLabel").pack(anchor="w", pady=(S(10), 0))
        lf = ttk.Frame(g)
        lf.pack(anchor="w", pady=S(2))
        self.themes = {"light": "Light", "dark": "Dark", "system": "Same as Windows"}
        self.theme_was = s.get("theme", "light")
        self.theme_v = tk.StringVar(value=self.themes.get(self.theme_was, "Light"))
        ttk.Label(lf, text="Theme").grid(row=0, column=0, sticky="w")
        ttk.Combobox(lf, textvariable=self.theme_v, values=list(self.themes.values()), state="readonly",
                     width=18).grid(row=0, column=1, sticky="w", padx=S(8))
        self.lang_was = s.get("language", "en")
        self.lang_v = tk.StringVar(value=i18n.LANGUAGES.get(self.lang_was, "English"))
        ttk.Label(lf, text="Language").grid(row=0, column=2, sticky="w", padx=(S(16), 0))
        ttk.Combobox(lf, textvariable=self.lang_v, values=list(i18n.LANGUAGES.values()), state="readonly",
                     width=18).grid(row=0, column=3, sticky="w", padx=S(8))
        self.v["keep_history"] = tk.BooleanVar(value=s.get("keep_history", True))
        ttk.Checkbutton(g, text="Keep a history of finished downloads (Downloads > Download history)",
                        variable=self.v["keep_history"]).pack(anchor="w", pady=S(2))

        c = ttk.Frame(nb, padding=S(12))
        nb.add(c, text="Connection")
        tabs["Connection"] = c
        ttk.Label(c, text="Connection type / speed").grid(row=0, column=0, sticky="w")
        cur = s["max_conns"]
        labels = [l for l, _ in self.SPEEDS]
        sel = next((l for l, n in self.SPEEDS if n == cur), None)
        self.speed = tk.StringVar(value=sel or labels[2])
        ttk.Combobox(c, textvariable=self.speed, values=labels, state="readonly", width=44).grid(
            row=0, column=1, sticky="w", padx=S(8))
        ttk.Label(c, text="Max. connections number").grid(row=1, column=0, sticky="w", pady=S(10))
        self.conns = tk.StringVar(value=str(cur))
        cf = ttk.Frame(c)
        cf.grid(row=1, column=1, sticky="w", padx=S(8))
        ttk.Spinbox(cf, from_=1, to=32, textvariable=self.conns, width=6).pack(side="left")
        self.v["auto_conns"] = tk.BooleanVar(value=s.get("auto_conns", True))
        ttk.Checkbutton(cf, text="Find the best number automatically (up to this many)",
                        variable=self.v["auto_conns"]).pack(side="left", padx=(S(10), 0))
        self.speed.trace_add("write", lambda *a: self.conns.set(str(dict(self.SPEEDS)[self.speed.get()])))
        ttk.Separator(c).grid(row=2, column=0, columnspan=2, sticky="ew", pady=S(8))
        ttk.Checkbutton(c, text="Use speed limiter for all downloads", variable=self.v["global_limit_on"]).grid(
            row=3, column=0, columnspan=2, sticky="w")
        ttk.Label(c, text="Maximum download speed (KB/sec)").grid(row=4, column=0, sticky="w", pady=S(8))
        self.limit = tk.StringVar(value=str(s["global_limit_kb"]))
        ttk.Spinbox(c, from_=1, to=10_000_000, increment=50, textvariable=self.limit, width=10).grid(
            row=4, column=1, sticky="w", padx=S(8))
        ttk.Label(c, text="More connections download faster from servers that allow it.\n"
                          "Each file is split into parts and every finished connection helps the slowest one.",
                  foreground="#555555").grid(row=5, column=0, columnspan=2, sticky="w", pady=(S(12), 0))

        sv = ttk.Frame(nb, padding=S(12))
        nb.add(sv, text="Save To")
        tabs["Save To"] = sv
        ttk.Label(sv, text="Default download directory").grid(row=0, column=0, sticky="w")
        self.root_dir = tk.StringVar(value=s["save_root"])
        ttk.Entry(sv, textvariable=self.root_dir, width=56).grid(row=1, column=0, sticky="ew", pady=S(4))
        ttk.Button(sv, text="Browse...", command=self.browse).grid(row=1, column=1, padx=S(6))
        ttk.Checkbutton(sv, text="Save each category in its own folder (Compressed, Documents, Music...)",
                        variable=self.v["category_folders"]).grid(row=2, column=0, columnspan=2, sticky="w", pady=S(8))
        paths = s.get("category_paths", {})
        txt = "\n".join(f"{k}: {v}" for k, v in paths.items()) or "No category has its own remembered path."
        ttk.Label(sv, text="Remembered category paths", style="Hdr.TLabel").grid(row=3, column=0, sticky="w", pady=(S(6), 0))
        ttk.Label(sv, text=txt, foreground="#444444").grid(row=4, column=0, columnspan=2, sticky="w")
        ttk.Button(sv, text="Forget remembered paths", command=self.forget_paths).grid(row=5, column=0, sticky="w", pady=S(8))

        ft = ttk.Frame(nb, padding=S(12))
        nb.add(ft, text="File types")
        tabs["File types"] = ft
        ttk.Label(ft, text="Copied links ending with these extensions are offered for download,\n"
                           "and files are sorted into categories by them:").pack(anchor="w")
        for cat, exts in util.CATEGORY_EXT.items():
            row = ttk.Frame(ft)
            row.pack(fill="x", pady=S(3))
            ttk.Label(row, image=app.icons.get(cat)).pack(side="left")
            ttk.Label(row, text=f" {cat}:", width=13).pack(side="left")
            ttk.Label(row, text=exts.upper(), wraplength=S(420), foreground="#333333").pack(side="left")

        vt = ttk.Frame(nb, padding=S(12))
        nb.add(vt, text="Video")
        tabs["Video"] = vt
        for k in ("video_button", "video_to_mp4", "use_ffmpeg"):
            self.v[k] = tk.BooleanVar(value=s.get(k, True))
        ttk.Checkbutton(vt, text="Show a 'Download this video' button on videos in the browser",
                        variable=self.v["video_button"]).grid(row=0, column=0, columnspan=3, sticky="w", pady=S(2))
        ttk.Checkbutton(vt, text="Save streaming videos as MP4 files", variable=self.v["video_to_mp4"]).grid(
            row=1, column=0, columnspan=3, sticky="w", pady=S(2))
        ttk.Checkbutton(vt, text="Use ffmpeg (when installed) to join video and sound", variable=self.v["use_ffmpeg"]).grid(
            row=2, column=0, columnspan=3, sticky="w", pady=S(2))
        ttk.Label(vt, text="ffmpeg program").grid(row=3, column=0, sticky="w", pady=(S(10), 0))
        self.ffpath = tk.StringVar(value=s.get("ffmpeg_path", ""))
        ttk.Entry(vt, textvariable=self.ffpath, width=48).grid(row=3, column=1, sticky="ew", padx=S(6), pady=(S(10), 0))
        ttk.Button(vt, text="Browse...", command=self._browse_ff).grid(row=3, column=2, pady=(S(10), 0))
        from . import media
        found = media.find_ffmpeg(dict(s, use_ffmpeg=True))
        ttk.Label(vt, text=(f"Found: {found}" if found else
                            "ffmpeg was not found. Videos whose sound comes separately are still joined for MP4 "
                            "streams;\nTS streams are then saved as .ts files (VLC and most players open them)."),
                  foreground="#1a7f20" if found else "#9a6700", wraplength=S(520)).grid(
            row=4, column=0, columnspan=3, sticky="w", pady=S(6))
        ttk.Label(vt, text="Streaming videos (HLS .m3u8 and DASH .mpd) are downloaded piece by piece over several\n"
                           "connections. Protected (DRM) videos and live streams are not downloaded.",
                  foreground="#555555").grid(row=5, column=0, columnspan=3, sticky="w", pady=(S(10), 0))

        # ---- Proxy
        px = ttk.Frame(nb, padding=S(12))
        nb.add(px, text="Proxy")
        tabs["Proxy"] = px
        self.pmode = tk.StringVar(value=s.get("proxy_mode", "system"))
        for i, (val, label) in enumerate((("system", "Use the Windows proxy settings (recommended)"),
                                          ("none", "No proxy - connect directly"),
                                          ("http", "HTTP proxy"), ("socks5", "SOCKS5 proxy"))):
            ttk.Radiobutton(px, text=label, value=val, variable=self.pmode, command=self._pmode).grid(
                row=i, column=0, columnspan=4, sticky="w", pady=S(1))
        self.phost = tk.StringVar(value=s.get("proxy_host", ""))
        self.pport = tk.StringVar(value=str(s.get("proxy_port", 8080)))
        self.puser = tk.StringVar(value=s.get("proxy_user", ""))
        self._pw_stored = s.get("proxy_password", "")
        self.ppass = tk.StringVar(value="●" * 8 if self._pw_stored else "")
        self.pbypass = tk.StringVar(value=s.get("proxy_bypass", netconf.DEFAULT_BYPASS))
        self.pentries = []
        for r, (label, var, w, show) in enumerate((("Address", self.phost, 34, None), ("Port", self.pport, 8, None),
                                                    ("User name", self.puser, 24, None),
                                                    ("Password", self.ppass, 24, "●")), start=4):
            ttk.Label(px, text=label).grid(row=r, column=0, sticky="w", padx=(S(20), 0), pady=S(2))
            e = ttk.Entry(px, textvariable=var, width=w, show=show or "")
            e.grid(row=r, column=1, sticky="w", padx=S(6), pady=S(2))
            self.pentries.append(e)
        ttk.Label(px, text="(leave the user name empty when the proxy needs no login; the password is kept "
                           "encrypted for your Windows account)", foreground="#666666", wraplength=S(520)).grid(
            row=8, column=0, columnspan=4, sticky="w", padx=(S(20), 0))
        self.v["windows_certs"] = tk.BooleanVar(value=s.get("windows_certs", True))
        ttk.Checkbutton(px, text="Let Windows check security certificates that Python rejects (as browsers do)",
                        variable=self.v["windows_certs"]).grid(row=11, column=0, columnspan=4, sticky="w",
                                                               pady=(S(10), 0))
        ttk.Label(px, text="Don't use the proxy for").grid(row=9, column=0, sticky="w", pady=(S(10), 0))
        ttk.Entry(px, textvariable=self.pbypass, width=48).grid(row=9, column=1, columnspan=3, sticky="w",
                                                                padx=S(6), pady=(S(10), 0))
        tf = ttk.Frame(px)
        tf.grid(row=10, column=0, columnspan=4, sticky="w", pady=(S(12), 0))
        ttk.Button(tf, text="Test the connection", command=self._test_proxy).pack(side="left")
        self.ptest = ttk.Label(tf, text="")
        self.ptest.pack(side="left", padx=S(10))
        self._pmode()

        # ---- Safety
        sf = ttk.Frame(nb, padding=S(12))
        nb.add(sf, text="Safety")
        tabs["Safety"] = sf
        for k in ("av_enabled", "verify_checksums"):
            self.v[k] = tk.BooleanVar(value=s.get(k, True))
        ttk.Label(sf, text="Virus check", style="Hdr.TLabel").grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Checkbutton(sf, text="Scan downloaded files for viruses when they finish",
                        variable=self.v["av_enabled"]).grid(row=1, column=0, columnspan=3, sticky="w", pady=S(2))
        defender = safety.find_defender()
        ttk.Label(sf, text=(f"Uses Microsoft Defender ({defender})" if defender else
                            "Microsoft Defender was not found - choose your antivirus program below."),
                  foreground="#1a7f20" if defender else "#9a6700", wraplength=S(540)).grid(
            row=2, column=0, columnspan=3, sticky="w", padx=(S(20), 0))
        ttk.Label(sf, text="Other antivirus program").grid(row=3, column=0, sticky="w", pady=(S(8), 0))
        self.avprog = tk.StringVar(value=s.get("av_program", ""))
        ttk.Entry(sf, textvariable=self.avprog, width=44).grid(row=3, column=1, sticky="w", padx=S(6), pady=(S(8), 0))
        ttk.Button(sf, text="Browse...", command=self._browse_av).grid(row=3, column=2, pady=(S(8), 0))
        ttk.Label(sf, text="Its parameters").grid(row=4, column=0, sticky="w", pady=S(2))
        self.avargs = tk.StringVar(value=s.get("av_args", "") or '"[FILE]"')
        ttk.Entry(sf, textvariable=self.avargs, width=44).grid(row=4, column=1, sticky="w", padx=S(6))
        ttk.Label(sf, text="([FILE] is replaced by the downloaded file)", foreground="#666666").grid(
            row=4, column=2, sticky="w")
        ttk.Label(sf, text="Scan these file types").grid(row=5, column=0, sticky="w", pady=S(2))
        self.avtypes = tk.StringVar(value=s.get("av_types", "") or safety.DEFAULT_SCAN_TYPES)
        ttk.Entry(sf, textvariable=self.avtypes, width=60).grid(row=5, column=1, columnspan=2, sticky="w", padx=S(6))
        ttk.Label(sf, text="Checksums", style="Hdr.TLabel").grid(row=6, column=0, columnspan=3, sticky="w", pady=(S(12), 0))
        ttk.Checkbutton(sf, text="Check a download against the checksum given when it was added",
                        variable=self.v["verify_checksums"]).grid(row=7, column=0, columnspan=3, sticky="w", pady=S(2))
        ttk.Label(sf, text="Any finished file can be checked later: right-click it and choose 'Verify checksum'.",
                  foreground="#666666").grid(row=8, column=0, columnspan=3, sticky="w", padx=(S(20), 0))

        if tab in tabs:
            nb.select(tabs[tab])
        bf = ttk.Frame(b)
        bf.pack(anchor="e", pady=(S(10), 0))
        ttk.Button(bf, text="OK", width=11, command=self.ok, default="active").pack(side="left", padx=S(4))
        ttk.Button(bf, text="Cancel", width=11, command=self.destroy).pack(side="left")
        self.finish_layout()

    def browse(self):
        d = filedialog.askdirectory(parent=self, initialdir=self.root_dir.get())
        if d:
            self.root_dir.set(os.path.normpath(d))

    def _browse_ff(self):
        p = filedialog.askopenfilename(parent=self, title="Where is ffmpeg.exe?",
                                       filetypes=[("ffmpeg", "ffmpeg.exe"), ("Programs", "*.exe")])
        if p:
            self.ffpath.set(os.path.normpath(p))

    def _pmode(self):
        st = "normal" if self.pmode.get() in ("http", "socks5") else "disabled"
        for e in self.pentries:
            e.configure(state=st)
        if self.pmode.get() == "socks5" and self.pport.get() in ("", "8080"):
            self.pport.set("1080")
        elif self.pmode.get() == "http" and self.pport.get() in ("", "1080"):
            self.pport.set("8080")

    def _proxy_values(self):
        pw = self.ppass.get()
        stored = self._pw_stored if pw == "●" * 8 else netconf.protect(pw)
        try:
            port = int(self.pport.get())
        except ValueError:
            port = 8080
        return {"proxy_mode": self.pmode.get(), "proxy_host": self.phost.get().strip(), "proxy_port": port,
                "proxy_user": self.puser.get().strip(), "proxy_password": stored,
                "proxy_bypass": self.pbypass.get().strip()}

    def _test_proxy(self):
        vals = dict(self.app.manager.settings, **self._proxy_values())
        self.ptest.configure(text="Testing...", foreground="#9a6700")
        result = {}

        def work():
            from . import engine
            try:
                op = netconf.build_opener(vals, engine._ssl_ctx)
                result["ok"] = netconf.test_connection(op, "https://www.bing.com/") == 200
            except Exception as e:  # noqa: BLE001
                result["err"] = str(e)
            finally:
                netconf.build_opener(self.app.manager.settings, engine._ssl_ctx)   # keep the current setting

        def poll():
            if not self.winfo_exists():
                return
            if not result:
                self.after(200, poll)
            elif result.get("ok"):
                self.ptest.configure(text="✔ Connected to the internet", foreground="#1a7f20")
            else:
                self.ptest.configure(text="✖ " + result.get("err", "No answer")[:80], foreground="#b3261e")
        threading.Thread(target=work, daemon=True).start()
        poll()

    def _browse_av(self):
        p = filedialog.askopenfilename(parent=self, title="Antivirus program (its command-line scanner)",
                                       filetypes=[("Programs", "*.exe")])
        if p:
            self.avprog.set(os.path.normpath(p))

    def forget_paths(self):
        self.app.manager.settings["category_paths"] = {}
        messagebox.showinfo(APP_NAME, "Remembered category paths were cleared.", parent=self)

    def ok(self):
        m = self.app.manager
        s = m.settings
        for k, var in self.v.items():
            s[k] = var.get()
        try:
            s["max_conns"] = max(1, min(32, int(self.conns.get())))
        except ValueError:
            pass
        try:
            s["global_limit_kb"] = max(1, int(float(self.limit.get())))
        except ValueError:
            pass
        s["save_root"] = self.root_dir.get().strip() or s["save_root"]
        s["ffmpeg_path"] = self.ffpath.get().strip()
        s.update(self._proxy_values())
        s["av_program"] = self.avprog.get().strip()
        s["av_args"] = self.avargs.get().strip() if s["av_program"] else ""
        s["av_types"] = self.avtypes.get().strip()
        from . import engine
        engine.apply_network(s)
        if self.startup.get() != self.startup_was and not desktop.set_startup(self.startup.get()):
            messagebox.showwarning(APP_NAME, "Could not change the 'start with Windows' setting.", parent=self)
        m.apply_global_limit()
        self.app.limit_var.set(s["global_limit_on"])
        from . import i18n
        new_theme = next((k for k, v in self.themes.items() if v == self.theme_v.get()), "light")
        new_lang = next((k for k, v in i18n.LANGUAGES.items() if v == self.lang_v.get()), "en")
        m.save_soon()
        self.app.refresh()
        self.destroy()
        if new_theme != self.theme_was or new_lang != self.lang_was:
            self.app.theme_var.set(new_theme)
            self.app.lang_var.set(new_lang)
            self.app.change_look(theme=new_theme if new_theme != self.theme_was else None,
                                 language=new_lang if new_lang != self.lang_was else None)


# ------------------------------------------------------------------------- Scheduler
class SchedulerDialog(Dialog):
    DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

    def __init__(self, app):
        super().__init__(app, "Scheduler")
        S, b = self.S, self.body
        self.m = app.manager
        left = ttk.Frame(b)
        left.grid(row=0, column=0, sticky="ns", padx=(0, S(10)))
        ttk.Label(left, text="Queues").pack(anchor="w")
        self.qlist = tk.Listbox(left, height=12, width=24, exportselection=False, font=("Segoe UI", 9),
                                activestyle="none", relief="solid", bd=1)
        self.qlist.pack(fill="y", expand=True)
        for q in self.m.queues:
            self.qlist.insert("end", q.name)
        self.qlist.selection_set(0)
        self.qlist.bind("<<ListboxSelect>>", lambda e: self.load())
        ttk.Button(left, text="New queue", command=self.new_queue).pack(fill="x", pady=(S(6), 0))

        nb = ttk.Notebook(b)
        nb.grid(row=0, column=1, sticky="nsew")
        sc = ttk.Frame(nb, padding=S(10))
        nb.add(sc, text="Schedule")
        self.mode = tk.StringVar(value="once")
        self.start_on = tk.BooleanVar()
        self.start_t = tk.StringVar()
        self.stop_on = tk.BooleanVar()
        self.stop_t = tk.StringVar()
        self.par = tk.StringVar()
        self.done = tk.StringVar()
        self.days = [tk.BooleanVar() for _ in range(7)]
        ttk.Checkbutton(sc, text="Start download at", variable=self.start_on).grid(row=0, column=0, sticky="w")
        ttk.Entry(sc, textvariable=self.start_t, width=8).grid(row=0, column=1, sticky="w")
        ttk.Label(sc, text="(HH:MM, 24-hour)", foreground="#666666").grid(row=0, column=2, sticky="w", padx=S(6))
        ttk.Radiobutton(sc, text="One-time downloading", value="once", variable=self.mode).grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(S(6), 0))
        ttk.Radiobutton(sc, text="Daily", value="daily", variable=self.mode).grid(row=2, column=0, sticky="w")
        df = ttk.Frame(sc)
        df.grid(row=3, column=0, columnspan=3, sticky="w", padx=(S(20), 0))
        for i, d in enumerate(self.DAYS):
            ttk.Checkbutton(df, text=d, variable=self.days[i]).grid(row=i // 4, column=i % 4, sticky="w", padx=(0, S(8)))
        ttk.Checkbutton(sc, text="Stop download at", variable=self.stop_on).grid(row=4, column=0, sticky="w", pady=(S(10), 0))
        ttk.Entry(sc, textvariable=self.stop_t, width=8).grid(row=4, column=1, sticky="w", pady=(S(10), 0))
        ttk.Label(sc, text="Download").grid(row=5, column=0, sticky="w", pady=S(10))
        pf = ttk.Frame(sc)
        pf.grid(row=5, column=1, columnspan=2, sticky="w")
        ttk.Spinbox(pf, from_=1, to=10, textvariable=self.par, width=4).pack(side="left")
        ttk.Label(pf, text=" files at the same time").pack(side="left")
        ttk.Label(sc, text="When done").grid(row=6, column=0, sticky="w")
        ttk.Combobox(sc, textvariable=self.done, state="readonly", width=28,
                     values=["Do nothing", "Exit Download Craft", "Turn off computer"]).grid(
            row=6, column=1, columnspan=2, sticky="w")
        sy = ttk.LabelFrame(sc, text=" Synchronization ", padding=S(8))
        sy.grid(row=7, column=0, columnspan=3, sticky="ew", pady=(S(12), 0))
        self.sync_on = tk.BooleanVar()
        self.sync_hours = tk.StringVar()
        ttk.Checkbutton(sy, text="Check finished files on their websites every", variable=self.sync_on).grid(
            row=0, column=0, sticky="w")
        ttk.Spinbox(sy, from_=1, to=720, textvariable=self.sync_hours, width=5).grid(row=0, column=1, padx=S(4))
        ttk.Label(sy, text="hours, and download new versions").grid(row=0, column=2, sticky="w")
        self.sync_info = ttk.Label(sy, text="", foreground="#5a6678")
        self.sync_info.grid(row=1, column=0, columnspan=2, sticky="w", pady=(S(4), 0))
        ttk.Button(sy, text="Check now", command=self.check_now).grid(row=1, column=2, sticky="e", pady=(S(4), 0))

        fl = ttk.Frame(nb, padding=S(10))
        nb.add(fl, text="Files in the queue")
        self.files = ttk.Treeview(fl, columns=("size", "status", "sync"), show="tree headings", height=10)
        self.files.heading("#0", text="File Name")
        self.files.heading("size", text="Size")
        self.files.heading("status", text="Status")
        self.files.heading("sync", text="Last check")
        self.files.column("#0", width=S(230))
        self.files.column("size", width=S(85), anchor="e")
        self.files.column("status", width=S(80))
        self.files.column("sync", width=S(170))
        self.files.grid(row=0, column=0, rowspan=4, sticky="nsew")
        ttk.Button(fl, text="Move up", command=lambda: self.move(-1)).grid(row=0, column=1, sticky="ew", padx=S(6))
        ttk.Button(fl, text="Move down", command=lambda: self.move(1)).grid(row=1, column=1, sticky="ew", padx=S(6), pady=S(4))
        ttk.Button(fl, text="Remove", command=self.remove_file).grid(row=2, column=1, sticky="ew", padx=S(6))

        bf = ttk.Frame(b)
        bf.grid(row=1, column=0, columnspan=2, sticky="e", pady=(S(10), 0))
        ttk.Button(bf, text="Start now", width=11, command=self.start_now).pack(side="left", padx=S(3))
        ttk.Button(bf, text="Stop", width=11, command=self.stop_now).pack(side="left", padx=S(3))
        ttk.Button(bf, text="Apply", width=11, command=self.apply).pack(side="left", padx=S(3))
        ttk.Button(bf, text="Close", width=11, command=self.close).pack(side="left", padx=(S(3), 0))
        self.load()
        self.finish_layout()

    def cur(self):
        sel = self.qlist.curselection()
        return self.m.queues[sel[0] if sel else 0]

    def load(self):
        q = self.cur()
        self.mode.set("daily" if q.daily else "once")
        self.start_on.set(q.schedule_start)
        self.start_t.set(q.start_time)
        self.stop_on.set(q.schedule_stop)
        self.stop_t.set(q.stop_time)
        self.par.set(str(q.max_parallel))
        self.done.set({"nothing": "Do nothing", "exit": "Exit Download Craft", "shutdown": "Turn off computer"}[q.when_done])
        for i in range(7):
            self.days[i].set(q.days[i])
        self.sync_on.set(bool(q.sync and q.sync_every_hours))
        self.sync_hours.set(str(q.sync_every_hours or 24))
        self.load_files()

    def load_files(self):
        q = self.cur()
        self.files.delete(*self.files.get_children())
        for t in self.m.tasks:
            if t.queue == q.name:
                self.files.insert("", "end", iid=t.id, text=" " + t.filename, image=self.app.icons.get(t.category),
                                  values=(util.fmt_size(t.size, ""), t.status, t.sync_status))
        if q.checking:
            self.sync_info.configure(text="Checking now...")
        elif q.last_sync:
            self.sync_info.configure(text="Last checked " + util.fmt_date(q.last_sync))
        else:
            self.sync_info.configure(text="Not checked yet")

    def check_now(self):
        if self.apply():
            q = self.cur()
            self.m.check_for_updates(q.name)
            self.after(300, self._watch_check)

    def _watch_check(self):
        if not self.winfo_exists():
            return
        self.load_files()
        if self.cur().checking:
            self.after(500, self._watch_check)

    def apply(self):
        q = self.cur()
        for label, var in (("start", self.start_t), ("stop", self.stop_t)):
            if not re.match(r"^([01]?\d|2[0-3]):[0-5]\d$", var.get().strip()):
                messagebox.showerror(APP_NAME, f"The {label} time must look like 23:30.", parent=self)
                return False
        q.daily = self.mode.get() == "daily"
        q.schedule_start = self.start_on.get()
        q.start_time = "%02d:%s" % tuple((int(self.start_t.get().split(":")[0]), self.start_t.get().split(":")[1]))
        q.schedule_stop = self.stop_on.get()
        q.stop_time = "%02d:%s" % tuple((int(self.stop_t.get().split(":")[0]), self.stop_t.get().split(":")[1]))
        try:
            q.max_parallel = max(1, min(10, int(self.par.get())))
        except ValueError:
            pass
        q.when_done = {"Do nothing": "nothing", "Exit Download Craft": "exit", "Turn off computer": "shutdown"}[self.done.get()]
        q.days = [v.get() for v in self.days]
        q.last_started_day = None
        try:
            hours = max(1, min(720, int(self.sync_hours.get())))
        except ValueError:
            hours = 24
        q.sync = bool(self.sync_on.get())
        q.sync_every_hours = hours if q.sync else 0
        if q.sync and not q.last_sync:
            q.last_sync = time.time()          # first regular check one interval from now
        self.m.save_soon()
        return True

    def start_now(self):
        if self.apply():
            self.m.start_queue(self.cur().name)
            self.app.refresh()
            self.load_files()

    def stop_now(self):
        self.m.stop_queue(self.cur().name)
        self.app.refresh()
        self.load_files()

    def close(self):
        if self.apply():
            self.destroy()

    def new_queue(self):
        n = len(self.m.queues) + 1
        q = engine.Queue(f"Queue {n}", 2)
        self.m.queues.append(q)
        self.qlist.insert("end", q.name)
        self.app.cats.insert("queues", "end", "queue/" + q.name, text=" " + q.name, image=self.app.icons.get("queue"))
        self.qlist.selection_clear(0, "end")
        self.qlist.selection_set("end")
        self.load()

    def move(self, d):
        sel = self.files.selection()
        if not sel:
            return
        tasks = self.m.tasks
        t = next(x for x in tasks if x.id == sel[0])
        members = [x for x in tasks if x.queue == t.queue]
        i = members.index(t)
        j = i + d
        if 0 <= j < len(members):
            other = members[j]
            a, b = tasks.index(t), tasks.index(other)
            tasks[a], tasks[b] = tasks[b], tasks[a]
            self.load_files()
            self.files.selection_set(t.id)
            self.app.refresh()

    def remove_file(self):
        for iid in self.files.selection():
            t = next((x for x in self.m.tasks if x.id == iid), None)
            if t:
                t.queue = None
        self.load_files()
        self.app.refresh(force=True)


# ------------------------------------------------------------------------- Grabber
class _LinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.title = ""
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        for k in ("href", "src", "data-src"):
            if a.get(k):
                self.links.append(a[k])
        if tag == "title":
            self._in_title = True

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data


def _fetch_html(url):
    req = urllib.request.Request(url, headers={"User-Agent": engine.USER_AGENT})
    with engine._opener.open(req, timeout=20) as r:
        ctype = r.headers.get("Content-Type", "")
        if "html" not in ctype and "xml" not in ctype:
            return r.geturl(), ""
        data = r.read(8 * 1024 * 1024)
        cs = r.headers.get_content_charset() or "utf-8"
        return r.geturl(), data.decode(cs, errors="replace")


class GrabberDialog(Dialog):
    def __init__(self, app):
        super().__init__(app, "Grabber - find files on a web site")
        S, b = self.S, self.body
        ttk.Label(b, text="Start page address").grid(row=0, column=0, sticky="w")
        self.url = tk.StringVar()
        try:
            c = app.root.clipboard_get().strip()
            if util.looks_like_url(c):
                self.url.set(c)
        except tk.TclError:
            pass
        ttk.Entry(b, textvariable=self.url, width=66).grid(row=0, column=1, columnspan=2, sticky="ew", padx=S(8))
        ttk.Label(b, text="File types").grid(row=1, column=0, sticky="w", pady=S(6))
        self.types = tk.StringVar(value=app.manager.settings.get("grabber_types", ""))
        ttk.Entry(b, textvariable=self.types, width=66).grid(row=1, column=1, columnspan=2, sticky="ew", padx=S(8))
        self.deep = tk.BooleanVar(value=False)
        ttk.Checkbutton(b, text="Also explore pages linked from the start page (same site, one level)",
                        variable=self.deep).grid(row=2, column=1, sticky="w", padx=S(8))
        self.go_btn = ttk.Button(b, text="Grab", width=11, command=self.grab)
        self.go_btn.grid(row=2, column=2, sticky="e")
        self.found = ttk.Treeview(b, columns=("chk", "type", "url"), show="headings", height=14)
        for c, t, w in (("chk", "", 28), ("type", "Type", 70), ("url", "Address", 520)):
            self.found.heading(c, text=t)
            self.found.column(c, width=S(w), anchor="center" if c == "chk" else "w", stretch=(c == "url"))
        self.found.grid(row=3, column=0, columnspan=3, sticky="nsew", pady=S(8))
        self.found.bind("<Button-1>", self._toggle)
        self.state = ttk.Label(b, text="Enter a page address and press Grab.", foreground="#555555")
        self.state.grid(row=4, column=0, columnspan=3, sticky="w")
        bf = ttk.Frame(b)
        bf.grid(row=5, column=0, columnspan=3, sticky="e", pady=(S(8), 0))
        ttk.Button(bf, text="Check all", width=11, command=lambda: self._all(True)).pack(side="left", padx=S(3))
        ttk.Button(bf, text="Uncheck all", width=11, command=lambda: self._all(False)).pack(side="left", padx=S(3))
        ttk.Button(bf, text="Download checked", width=17, command=self.download).pack(side="left", padx=S(3))
        ttk.Button(bf, text="Close", width=11, command=self.destroy).pack(side="left", padx=(S(3), 0))
        self.result = None
        self.page_title = ""
        self.finish_layout()

    def _all(self, v):
        for iid in self.found.get_children():
            self.found.set(iid, "chk", "☑" if v else "☐")

    def _toggle(self, e):
        if self.found.identify_region(e.x, e.y) != "cell":
            return
        iid = self.found.identify_row(e.y)
        if iid:
            cur = self.found.set(iid, "chk")
            self.found.set(iid, "chk", "☐" if cur == "☑" else "☑")

    def grab(self):
        url = self.url.get().strip()
        if "://" not in url:
            url = "https://" + url
        exts = {x.strip(". *").lower() for x in re.split(r"[\s,;]+", self.types.get()) if x.strip()}
        if not exts:
            return
        self.app.manager.settings["grabber_types"] = self.types.get()
        self.found.delete(*self.found.get_children())
        self.go_btn.configure(state="disabled")
        self.state.configure(text="Reading the page...")
        self.result = None
        threading.Thread(target=self._work, args=(url, exts, self.deep.get()), daemon=True).start()
        self.after(300, self._poll)

    def _work(self, url, exts, deep):
        found, seen_pages = {}, set()
        try:
            pages = [url]
            depth = 0
            while pages and depth <= (1 if deep else 0):
                nxt = []
                for p in pages[:40]:
                    if p in seen_pages:
                        continue
                    seen_pages.add(p)
                    try:
                        final, html = _fetch_html(p)
                    except Exception:  # noqa: BLE001
                        if p == url:
                            raise
                        continue
                    lp = _LinkParser()
                    lp.feed(html)
                    if p == url:
                        self.page_title = lp.title.strip()
                    host = urllib.parse.urlsplit(final).netloc
                    for link in lp.links:
                        absu = urllib.parse.urljoin(final, link.strip()).split("#")[0]
                        if not absu.lower().startswith(("http://", "https://")):
                            continue
                        e = util.ext_of(urllib.parse.urlsplit(absu).path)
                        if e in exts:
                            found.setdefault(absu, e)
                        elif deep and urllib.parse.urlsplit(absu).netloc == host and e in ("", "html", "htm", "php", "aspx"):
                            nxt.append(absu)
                pages = nxt
                depth += 1
            self.result = ("ok", found, len(seen_pages))
        except Exception as e:  # noqa: BLE001
            self.result = ("error", str(e), 0)

    def _poll(self):
        if not self.winfo_exists():
            return
        if self.result is None:
            self.after(300, self._poll)
            return
        self.go_btn.configure(state="normal")
        kind, data, pages = self.result
        if kind == "error":
            self.state.configure(text=f"Could not read the page: {data}")
            return
        for i, (u, e) in enumerate(sorted(data.items())):
            self.found.insert("", "end", iid=str(i), values=("☑", e.upper(), u))
        self.state.configure(text=f"Found {len(data)} file(s) on {pages} page(s).")

    def download(self):
        urls = [self.found.set(i, "url") for i in self.found.get_children() if self.found.set(i, "chk") == "☑"]
        if not urls:
            return
        m = self.app.manager
        qn = m.queues[0].name
        label = "Grabber: " + (self.page_title[:60] or urllib.parse.urlsplit(self.url.get()).netloc)
        for u in urls:
            name = util.filename_from_url(u)
            cat = util.category_for(name)
            m.add(u, name, m.save_dir_for(cat), cat, label, referer=self.url.get().strip(), start=False, queue=qn)
        m.start_queue(qn)
        self.app.flash(f"Grabber added {len(urls)} file(s) to '{qn}'")
        self.app.refresh(force=True)
        self.destroy()


# ------------------------------------------------------------------------- Batch
class BatchDialog(Dialog):
    def __init__(self, app, list_text=None, referer="", headers=None, filter_types=False):
        super().__init__(app, "Add batch download")
        S, b = self.S, self.body
        self.referer = referer
        self.headers = dict(headers or {})
        if list_text and filter_types:
            all_urls = re.findall(r"(?:https?|ftp)://[^\s\"'<>]+", list_text)
            files = [u for u in all_urls
                     if util.ext_of(urllib.parse.urlsplit(u).path) in util.DOWNLOADABLE_EXT]
            list_text = "\n".join(files)
            self.title(f"Download links from the page - {len(files)} file(s) of {len(all_urls)} link(s)")
        nb = ttk.Notebook(b)
        nb.pack(fill="both", expand=True)
        self.nb = nb
        p = ttk.Frame(nb, padding=S(10))
        nb.add(p, text="Address pattern")
        ttk.Label(p, text="Address with a wildcard (*), for example  https://example.com/pics/photo*.jpg").grid(
            row=0, column=0, columnspan=6, sticky="w")
        self.pattern = tk.StringVar()
        ttk.Entry(p, textvariable=self.pattern, width=70).grid(row=1, column=0, columnspan=6, sticky="ew", pady=S(6))
        self.kind = tk.StringVar(value="numbers")
        ttk.Radiobutton(p, text="Numbers  from", value="numbers", variable=self.kind).grid(row=2, column=0, sticky="w")
        self.n_from, self.n_to, self.width = tk.StringVar(value="1"), tk.StringVar(value="10"), tk.StringVar(value="0")
        ttk.Spinbox(p, from_=0, to=999999, textvariable=self.n_from, width=8).grid(row=2, column=1)
        ttk.Label(p, text=" to ").grid(row=2, column=2)
        ttk.Spinbox(p, from_=0, to=999999, textvariable=self.n_to, width=8).grid(row=2, column=3)
        ttk.Label(p, text="  wildcard size").grid(row=2, column=4)
        ttk.Spinbox(p, from_=0, to=10, textvariable=self.width, width=4).grid(row=2, column=5)
        ttk.Radiobutton(p, text="Letters  from  a  to  z", value="letters", variable=self.kind).grid(
            row=3, column=0, columnspan=4, sticky="w", pady=S(6))
        l = ttk.Frame(nb, padding=S(10))
        nb.add(l, text="List of addresses")
        ttk.Label(l, text="One address per line:").pack(anchor="w")
        self.text = tk.Text(l, width=76, height=9, font=("Consolas", 9), relief="solid", bd=1)
        self.text.pack(fill="both", expand=True, pady=S(4))
        if list_text:
            urls = re.findall(r"(?:https?|ftp)://[^\s\"'<>]+", list_text)
            self.text.insert("1.0", "\n".join(urls))
            nb.select(l)
        self.start = tk.BooleanVar(value=True)
        ttk.Checkbutton(b, text="Start the queue now", variable=self.start).pack(anchor="w", pady=(S(8), 0))
        self.preview = ttk.Label(b, text="", foreground="#555555")
        self.preview.pack(anchor="w")
        bf = ttk.Frame(b)
        bf.pack(anchor="e", pady=(S(8), 0))
        ttk.Button(bf, text="Preview", width=11, command=self.show_preview).pack(side="left", padx=S(3))
        ttk.Button(bf, text="Add to queue", width=13, command=self.ok, default="active").pack(side="left", padx=S(3))
        ttk.Button(bf, text="Cancel", width=11, command=self.destroy).pack(side="left", padx=(S(3), 0))
        self.finish_layout()

    def urls(self):
        if self.nb.index("current") == 1:
            return [u.strip() for u in self.text.get("1.0", "end").splitlines() if util.looks_like_url(u.strip())]
        pat = self.pattern.get().strip()
        if "*" not in pat:
            return []
        if self.kind.get() == "letters":
            return [pat.replace("*", chr(c)) for c in range(ord("a"), ord("z") + 1)]
        try:
            a, z, w = int(self.n_from.get()), int(self.n_to.get()), int(self.width.get())
        except ValueError:
            return []
        if z < a or z - a > 10000:
            return []
        return [pat.replace("*", str(i).zfill(w)) for i in range(a, z + 1)]

    def show_preview(self):
        u = self.urls()
        if not u:
            self.preview.configure(text="No addresses yet.")
        else:
            self.preview.configure(text=f"{len(u)} address(es): {u[0]}" + (f"  ...  {u[-1]}" if len(u) > 1 else ""))

    def ok(self):
        urls = self.urls()
        if not urls:
            self.show_preview()
            return
        m = self.app.manager
        qn = m.queues[0].name
        for u in urls:
            name = util.filename_from_url(u)
            cat = util.category_for(name)
            m.add(u, name, m.save_dir_for(cat), cat, "", referer=self.referer, start=False, queue=qn,
                  headers=self.headers)
        if self.start.get():
            m.start_queue(qn)
        self.app.flash(f"Added {len(urls)} download(s) to '{qn}'")
        self.app.refresh(force=True)
        self.destroy()


# ------------------------------------------------------------------------- Find / About
class FindDialog(Dialog):
    def __init__(self, app):
        super().__init__(app, "Find")
        S, b = self.S, self.body
        ttk.Label(b, text="File name or address contains").grid(row=0, column=0, sticky="w")
        self.q = tk.StringVar()
        e = ttk.Entry(b, textvariable=self.q, width=40)
        e.grid(row=1, column=0, pady=S(6))
        e.focus_set()
        ttk.Button(b, text="Find next", command=self.find).grid(row=1, column=1, padx=S(6))
        self.bind("<Return>", lambda ev: self.find())
        self._last = -1
        self.finish_layout()

    def find(self):
        q = self.q.get().strip().lower()
        if not q:
            return
        items = self.app.list.get_children()
        tasks = {t.id: t for t in self.app.manager.tasks}
        for k in range(1, len(items) + 1):
            i = (self._last + k) % len(items)
            t = tasks.get(items[i])
            if t and (q in t.filename.lower() or q in t.url.lower() or q in t.description.lower()):
                self._last = i
                self.app.list.selection_set(items[i])
                self.app.list.see(items[i])
                return
        messagebox.showinfo(APP_NAME, "Nothing found in the current category.", parent=self)


class BrowserDialog(Dialog):
    STEPS = {
        "chrome": [
            "Press 'Open the extensions page' below (or type chrome://extensions in the address bar).",
            "Turn on 'Developer mode' (switch at the top right).",
            "Press 'Load unpacked' and choose the extension folder shown below.",
            "Pin the Download Craft button next to the address bar (puzzle icon > pin).",
        ],
        "edge": [
            "Press 'Open the extensions page' below (or type edge://extensions in the address bar).",
            "Turn on 'Developer mode' (switch on the left side).",
            "Press 'Load unpacked' and choose the extension folder shown below.",
            "Show the Download Craft button in the toolbar (puzzle icon > eye icon).",
        ],
        "firefox": [
            "Press 'Open the extensions page' below (or type about:debugging in the address bar).",
            "Press 'Load Temporary Add-on...' and open manifest.json in the extension folder below.",
            "Firefox removes add-ons loaded this way when it closes. To keep it for good, the add-on "
            "must be signed by Mozilla (planned), or use Firefox Developer Edition.",
        ],
    }

    def __init__(self, app, tab=None):
        super().__init__(app, "Browser integration")
        from . import extension_build
        S, b = self.S, self.body
        self.paths = extension_build.build()
        hdr = ttk.Frame(b)
        hdr.pack(fill="x", pady=(0, S(8)))
        ttk.Label(hdr, image=app.icons.get("app_logo", "app")).pack(side="left", padx=(0, S(10)))
        txt = ttk.Frame(hdr)
        txt.pack(side="left", fill="x")
        ttk.Label(txt, text="Catch downloads from your web browser", font=("Segoe UI", 11, "bold")).pack(anchor="w")
        ttk.Label(txt, text="With the extension, clicked downloads go straight to Download Craft, and links,\n"
                            "pictures and videos get 'Download with Download Craft' on their right-click menu.\n"
                            "Your login cookies come along, so downloads that need you signed in work too.",
                  foreground="#444444").pack(anchor="w")
        self.status = ttk.Label(b, text="", font=("Segoe UI", 9, "bold"))
        self.status.pack(anchor="w", pady=(S(4), S(8)))
        nb = ttk.Notebook(b)
        nb.pack(fill="both", expand=True)
        tabs = {}
        for key, folder_key in (("chrome", "chromium"), ("edge", "chromium"), ("firefox", "firefox")):
            f = ttk.Frame(nb, padding=S(12))
            nb.add(f, text=desktop.BROWSERS[key][0])
            tabs[key] = f
            found = desktop.find_browser(key)
            for i, step in enumerate(self.STEPS[key], start=1):
                ttk.Label(f, text=f"{i}.", width=3).grid(row=i, column=0, sticky="nw", pady=S(2))
                ttk.Label(f, text=step, wraplength=S(520)).grid(row=i, column=1, columnspan=3, sticky="w", pady=S(2))
            path = self.paths.get(folder_key, "")
            ttk.Label(f, text="Extension folder:").grid(row=10, column=0, columnspan=2, sticky="w", pady=(S(12), 0))
            e = ttk.Entry(f, width=72)
            e.insert(0, path)
            e.configure(state="readonly")
            e.grid(row=11, column=0, columnspan=4, sticky="ew", pady=S(4))
            bf = ttk.Frame(f)
            bf.grid(row=12, column=0, columnspan=4, sticky="w", pady=(S(6), 0))
            ttk.Button(bf, text="Open the extensions page", state="normal" if found else "disabled",
                       command=lambda k=key: self._open_page(k)).pack(side="left", padx=(0, S(6)))
            ttk.Button(bf, text="Copy folder path", command=lambda p=path: self._copy(p)).pack(side="left", padx=S(6))
            ttk.Button(bf, text="Open folder", command=lambda p=path: winapi.open_path(p)).pack(side="left", padx=S(6))
            if not found:
                ttk.Label(f, text=f"{desktop.BROWSERS[key][0]} was not found on this computer.",
                          foreground="#b3261e").grid(row=13, column=0, columnspan=4, sticky="w", pady=(S(6), 0))
        if tab in tabs:
            nb.select(tabs[tab])
        else:
            for key in ("chrome", "edge", "firefox"):
                if desktop.find_browser(key):
                    nb.select(tabs[key])
                    break
        bf = ttk.Frame(b)
        bf.pack(fill="x", pady=(S(10), 0))
        ttk.Label(bf, text="The connection only accepts this computer's browser extensions - web pages can't use it.",
                  foreground="#666666").pack(side="left")
        ttk.Button(bf, text="Close", width=11, command=self.destroy).pack(side="right")
        self._refresh()
        self.finish_layout()

    def _open_page(self, key):
        if not desktop.open_extensions_page(key):
            messagebox.showerror(APP_NAME, "Could not open the browser.", parent=self)

    def _copy(self, path):
        self.clipboard_clear()
        self.clipboard_append(path)
        self.app._last_clip = path

    def _refresh(self):
        if not self.winfo_exists():
            return
        br = self.app.bridge
        if not br:
            self.status.configure(text="✖ The browser connection is not running (another program may be using "
                                       f"port {BRIDGE_PORT}).",
                                  foreground="#b3261e")
        elif br.contacts:
            parts = [f"{name} ({int(time.time() - t)} s ago)" for name, t in sorted(br.contacts.items())]
            self.status.configure(text="✔ Connected: " + ", ".join(parts), foreground="#1a7f20")
        else:
            self.status.configure(text="● Ready - waiting for the extension to connect...", foreground="#9a6700")
        self.after(1000, self._refresh)


class InstallDialog(Dialog):
    def __init__(self, app):
        super().__init__(app, f"Install {APP_NAME}", modal=True)
        S, b = self.S, self.body
        self.start_lnk, self.desk_lnk = desktop.shortcut_paths()
        self.was = {"start": os.path.exists(self.start_lnk), "desk": os.path.exists(self.desk_lnk),
                    "boot": desktop.startup_enabled()}
        hdr = ttk.Frame(b)
        hdr.pack(anchor="w", pady=(0, S(10)))
        ttk.Label(hdr, image=app.icons.get("app_logo", "app")).pack(side="left", padx=(0, S(10)))
        ttk.Label(hdr, text=f"Install {APP_NAME} like a normal Windows program",
                  font=("Segoe UI", 11, "bold")).pack(side="left")
        self.v = {k: tk.BooleanVar(value=v or k != "boot") for k, v in self.was.items()}
        if any(self.was.values()):
            for k, v in self.was.items():
                self.v[k].set(v)
        ttk.Checkbutton(b, text="Start menu shortcut  (search for \"Download Craft\" in Start)",
                        variable=self.v["start"]).pack(anchor="w", pady=S(2))
        ttk.Checkbutton(b, text="Desktop shortcut", variable=self.v["desk"]).pack(anchor="w", pady=S(2))
        ttk.Checkbutton(b, text="Start with Windows (opens quietly in the tray)",
                        variable=self.v["boot"]).pack(anchor="w", pady=S(2))
        ttk.Label(b, text=f"The program stays in:\n{desktop.APP_DIR}", foreground="#555555").pack(
            anchor="w", pady=(S(10), 0))
        self.state = ttk.Label(b, text="", foreground="#1a7f20")
        self.state.pack(anchor="w", pady=(S(6), 0))
        bf = ttk.Frame(b)
        bf.pack(anchor="e", pady=(S(10), 0))
        ttk.Button(bf, text="Apply", width=11, command=self.apply, default="active").pack(side="left", padx=S(3))
        ttk.Button(bf, text="Remove all", width=11, command=self.remove_all).pack(side="left", padx=S(3))
        ttk.Button(bf, text="Close", width=11, command=self.destroy).pack(side="left", padx=(S(3), 0))
        self.finish_layout()

    def apply(self):
        ico = self.app.ico_path
        problems = []
        for key, lnk in (("start", self.start_lnk), ("desk", self.desk_lnk)):
            if self.v[key].get():
                ok, out = desktop.create_shortcut(lnk, ico)
                if not ok:
                    problems.append(out[:120])
            else:
                desktop.remove_shortcut(lnk)
        if self.v["boot"].get() != desktop.startup_enabled() and not desktop.set_startup(self.v["boot"].get()):
            problems.append("could not change start with Windows")
        if problems:
            self.state.configure(text="Some steps failed: " + "; ".join(problems), foreground="#b3261e")
        else:
            self.state.configure(text="Done.", foreground="#1a7f20")

    def remove_all(self):
        for k in self.v:
            self.v[k].set(False)
        self.apply()
        self.state.configure(text="Shortcuts and start with Windows were removed.")


class RoadmapDialog(Dialog):
    def __init__(self, app):
        super().__init__(app, f"{APP_NAME} roadmap")
        from . import roadmap
        S, b = self.S, self.body
        ttk.Label(b, text="What's coming next", font=("Segoe UI", 12, "bold")).pack(anchor="w")
        txt = tk.Text(b, width=78, height=30, font=("Segoe UI", 9), relief="solid", bd=1, wrap="word",
                      padx=S(8), pady=S(6))
        txt.tag_configure("h", font=("Segoe UI", 10, "bold"), foreground="#0b57c9", spacing1=S(6))
        txt.tag_configure("done", foreground="#1a7f20")
        for line in roadmap.as_text().splitlines():
            tag = "h" if line and not line.startswith(" ") else ("done" if "✓" in line else "")
            txt.insert("end", line + "\n", tag)
        txt.configure(state="disabled")
        frame = ttk.Frame(b)
        frame.pack(fill="both", expand=True, pady=(S(6), 0))
        sb = ttk.Scrollbar(frame, orient="vertical", command=txt.yview)
        txt.configure(yscrollcommand=sb.set)
        sb.pack(in_=frame, side="right", fill="y")
        txt.pack(in_=frame, side="left", fill="both", expand=True)
        txt.lift(frame)
        ttk.Button(b, text="Close", width=11, command=self.destroy).pack(anchor="e", pady=(S(10), 0))
        self.finish_layout()


class AboutDialog(Dialog):
    def __init__(self, app):
        super().__init__(app, f"About {APP_NAME}", modal=True)
        S, b = self.S, self.body
        ttk.Label(b, image=app.icons.get("app_logo", "app")).grid(row=0, column=0, rowspan=3, padx=(0, S(14)))
        ttk.Label(b, text=f"{APP_NAME} {APP_VERSION}", font=("Segoe UI", 13, "bold")).grid(row=0, column=1, sticky="w")
        ttk.Label(b, text="A fast multi-connection download manager.").grid(row=1, column=1, sticky="w")
        ttk.Label(b, text="Dynamic file segmentation - resume - queues - scheduler - grabber",
                  foreground="#555555").grid(row=2, column=1, sticky="w")
        ttk.Button(b, text="OK", width=11, command=self.destroy).grid(row=3, column=1, sticky="e", pady=(S(12), 0))
        self.finish_layout()
