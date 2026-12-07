"""Main window: menu, big toolbar, categories tree, download list and status bar."""
import os
import queue
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import messagebox, ttk

from . import APP_NAME, APP_VERSION, desktop, icons, util, winapi
from .i18n import _
from .engine import Manager, Segment, Task

ICON_CACHE_VERSION = "v4"


class IconStore:
    def __init__(self, root, cache_dir, scale):
        self.root = root
        self.cache_dir = cache_dir
        self.scale = scale
        self.images = {}

    def _png(self, key, fn, size, gray):
        name = f"{ICON_CACHE_VERSION}_{key}_{size}{'_g' if gray else ''}.png"
        path = os.path.join(self.cache_dir, name) if self.cache_dir else None
        if path and os.path.exists(path):
            with open(path, "rb") as f:
                return f.read()
        data = icons.render(fn, size, gray)
        if path:
            try:
                os.makedirs(self.cache_dir, exist_ok=True)
                with open(path, "wb") as f:
                    f.write(data)
            except OSError:
                pass
        return data

    def get(self, key, kind="small", gray=False):
        k = (key, kind, gray)
        if k not in self.images:
            if kind == "toolbar":
                fn, size = icons.TOOLBAR[key], int(round(34 * self.scale))
            elif kind == "app":
                fn, size = icons.TOOLBAR[key], int(round(48 * self.scale))
            elif kind == "tiny":
                fn, size = icons.TOOLBAR[key], int(round(16 * self.scale))
            else:
                fn, size = icons.SMALL[key], int(round(16 * self.scale))
            self.images[k] = tk.PhotoImage(master=self.root, data=icons.to_b64(self._png(key, fn, size, gray)))
        return self.images[k]


class Toolbar(tk.Canvas):
    def __init__(self, master, app, items):
        self.app = app
        sc = app.S
        self.bw, self.bh = sc(64), sc(66)
        super().__init__(master, height=self.bh + sc(8), highlightthickness=0, bd=0)
        self.items = items
        self.buttons = {}
        self.enabled = {}
        self.hover = None
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<Motion>", self._motion)
        self.bind("<Leave>", lambda e: self._set_hover(None))
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<ButtonRelease-1>", self._release)
        self._pressed = None
        self._font = tkfont.Font(family="Segoe UI", size=9)

    def _draw(self):
        self.delete("all")
        w = max(self.winfo_width(), 10)
        h = int(self["height"])
        th = self.app.theme

        def rgb(hexc):
            hexc = hexc.lstrip("#")
            return tuple(int(hexc[i:i + 2], 16) for i in (0, 2, 4))
        top, bot = rgb(th.c("toolbar_top")), rgb(th.c("toolbar_bot"))
        for y in range(h):
            t = y / max(1, h - 1)
            c = "#%02x%02x%02x" % tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3))
            self.create_line(0, y, w, y, fill=c)
        self.create_line(0, h - 1, w, h - 1, fill=th.c("toolbar_line"))
        if not th.dark:
            self.create_line(0, 0, w, 0, fill="#ffffff")
        x = self.app.S(6)
        y0 = self.app.S(4)
        self.buttons = {}
        for it in self.items:
            if it is None:
                self.create_line(x + 3, y0 + 6, x + 3, y0 + self.bh - 6, fill=th.c("toolbar_line"))
                self.create_line(x + 4, y0 + 6, x + 4, y0 + self.bh - 6, fill=th.c("toolbar_top"))
                x += self.app.S(9)
                continue
            key, label, _cmd = it
            en = self.enabled.get(key, True)
            bw = max(self.bw, self._font.measure(label) + self.app.S(12))   # wide labels get wide buttons
            box = (x, y0, x + bw, y0 + self.bh)
            self.buttons[key] = box
            self.create_rectangle(*box, outline="", fill="", tags=("hl", "hl_" + key))
            img = self.app.icons.get(key, "toolbar", gray=not en)
            self.create_image(x + bw // 2, y0 + self.app.S(22), image=img)
            self.create_text(x + bw // 2, y0 + self.bh - self.app.S(12), text=label, font=self._font,
                             fill=th.c("label") if en else th.c("label_off"))
            x += bw + self.app.S(2)
        self._set_hover(self.hover, force=True)

    def _key_at(self, x, y):
        for key, (x0, y0, x1, y1) in self.buttons.items():
            if x0 <= x <= x1 and y0 <= y <= y1:
                return key
        return None

    def _set_hover(self, key, force=False, pressed=False):
        if key == self.hover and not force and not pressed:
            return
        self.itemconfigure("hl", fill="", outline="")
        self.hover = key
        if key and self.enabled.get(key, True):
            th = self.app.theme
            self.itemconfigure("hl_" + key, fill=th.c("press") if pressed else th.c("hover"),
                               outline=th.c("press_line") if pressed else th.c("hover_line"))

    def _motion(self, e):
        self._set_hover(self._key_at(e.x, e.y))

    def _press(self, e):
        self._pressed = self._key_at(e.x, e.y)
        if self._pressed:
            self._set_hover(self._pressed, pressed=True)

    def _release(self, e):
        key = self._key_at(e.x, e.y)
        self._set_hover(key, force=True)
        if key and key == self._pressed and self.enabled.get(key, True):
            for it in self.items:
                if it and it[0] == key:
                    self.after(1, it[2])
        self._pressed = None

    def set_enabled(self, states):
        changed = any(self.enabled.get(k, True) != v for k, v in states.items())
        self.enabled.update(states)
        if changed:
            self._draw()


class MainWindow:
    def __init__(self, root, data_dir, demo=False, theme=None, language=None):
        self.root = root
        self.demo = demo
        self.scale = root.winfo_fpixels("1i") / 96.0
        self.manager = Manager(data_dir, persist=not demo)
        from . import i18n
        from .theme import Theme
        i18n.set_language(language or self.manager.settings.get("language", "en"))
        self.theme = Theme(theme or self.manager.settings.get("theme", "light"))
        self.icons = IconStore(root, os.path.join(data_dir, "icon-cache") if data_dir else None, self.scale)
        self.progress_windows = {}
        self.filter_node = "all"
        self.sort_col, self.sort_rev = None, False
        self._row_cache = {}
        self._last_clip = None
        self._status_msg = ""
        self._status_until = 0

        root.title(APP_NAME)
        root.geometry(f"{self.S(1100)}x{self.S(660)}")
        root.minsize(self.S(720), self.S(420))
        self.data_dir = data_dir
        self._apply_app_icon()
        self._style()
        self._menu()
        self._build()
        if demo:
            self._demo_data()
        self.refresh(force=True)
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        self._bind_keys()
        self.tray = None
        self.floating = None
        self.messages = queue.Queue()
        self.bridge = None
        if not demo:
            from .bridge import BridgeServer
            from . import extension_build
            try:
                extension_build.build()
            except OSError:
                pass
            self.bridge = BridgeServer(lambda kind, data: self.messages.put(("browser", kind, data)),
                                       extra=lambda: {"videoButton": bool(self.manager.settings.get("video_button", True))})
            if not self.bridge.start():
                self.bridge = None
            self._setup_tray()
            if self.manager.settings.get("show_floating"):
                self.set_floating(True)
            self.root.after(500, self._tick)
            self.root.after(200, self._poll_messages)
            self.root.after(1500, self._clip_tick)
            self.root.after(5000, self._schedule_tick)

    # ------------------------------------------------------------------ tray / desktop
    def _apply_app_icon(self):
        """Title-bar, Alt+Tab and taskbar icon for this window and every dialog."""
        import tempfile
        folder = self.data_dir or os.path.join(tempfile.gettempdir(), "DownloadCraftIcons")
        self.ico_path = desktop.ensure_ico(folder)
        r = self.root
        r.iconphoto(True, self.icons.get("app_logo", "app"), self.icons.get("app_logo", "toolbar"))
        if self.ico_path:
            try:
                r.iconbitmap(default=self.ico_path)
            except tk.TclError:
                pass

        def set_native():
            winapi.set_window_icon(winapi.window_handle(r), self.ico_path)
        r.after(50, set_native)
        r.bind("<Map>", lambda e: e.widget is r and set_native(), add="+")

    def apply_icon_to(self, win):
        """Windows that stand on their own get their own taskbar button: give it the app icon."""
        if self.ico_path:
            win.after(30, lambda: win.winfo_exists() and
                      winapi.set_window_icon(winapi.window_handle(win), self.ico_path))

    def _setup_tray(self):
        from .tray import TrayIcon
        ico = self.ico_path
        menu = [("Open Download Craft", "show"), ("Add new download...", "add"), None,
                ("Start queue", "start_queue"), ("Stop all downloads", "stop_all"), None,
                ("Download history...", "history"), ("Floating speed window", "floating"), ("Options...", "options"),
                None, ("Exit", "exit")]
        menu = [(_(x[0]), x[1]) if x else None for x in menu]
        self.tray = TrayIcon(APP_NAME, ico, menu)
        if not self.tray.ok:
            self.tray = None

    def _poll_messages(self):
        cmds = []
        if self.tray:
            while not self.tray.commands.empty():
                cmds.append(self.tray.commands.get_nowait())
        while not self.messages.empty():
            cmds.append(self.messages.get_nowait())
        for c in cmds:
            self.handle_command(c)
        self.root.after(200, self._poll_messages)

    def handle_browser(self, kind, data):
        headers = {}
        if data.get("cookies"):
            headers["Cookie"] = data["cookies"]
        if data.get("userAgent"):
            headers["User-Agent"] = data["userAgent"]
        if kind == "download":
            desc = data.get("pageTitle", "")[:120]
            self.new_download(data["url"], from_clipboard=True, referer=data.get("referrer", ""),
                              headers=headers, filename=data.get("filename", ""), description=desc)
        elif kind == "media":
            title = data.get("pageTitle", "")
            if data["kind"] in ("hls", "dash"):
                from .dialogs import VideoDialog
                VideoDialog(self, data["url"], data.get("referrer", ""), headers, title, from_browser=True)
            else:
                ext = util.ext_of(data["url"].split("?")[0]) or \
                    {"video/webm": "webm", "audio/mpeg": "mp3", "audio/mp4": "m4a"}.get(data.get("mime", ""), "mp4")
                hint = (util.safe_filename(title)[:120] + "." + ext) if title else ""
                self.new_download(data["url"], from_clipboard=True, referer=data.get("referrer", ""),
                                  headers=headers, filename=hint, description=title[:120])
        elif kind == "batch":
            self.show_main()
            from .dialogs import BatchDialog
            BatchDialog(self, list_text="\n".join(data["urls"]), referer=data.get("referrer", ""),
                        headers=headers, filter_types=True)

    def handle_command(self, c):
        if isinstance(c, tuple):
            if c[0] == "browser":
                self.handle_browser(c[1], c[2])
            return
        if c == "show":
            self.show_main()
        elif c == "add":
            self.show_main()
            self.cmd_add_url()
        elif c.startswith("add "):
            self.show_main()
            self.new_download(c[4:].strip())
        elif c == "start_queue":
            self.cmd_start_queue()
        elif c == "stop_all":
            self.cmd_stop_all()
        elif c == "floating":
            self.set_floating(not self.floating)
        elif c == "history":
            self.show_main()
            self.cmd_history()
        elif c == "options":
            self.show_main()
            self.cmd_options()
        elif c == "exit":
            self.exit_app()

    def show_main(self):
        self.root.deiconify()
        if self.root.state() == "iconic":
            self.root.state("normal")
        self.root.lift()
        self.root.focus_force()
        self.root.attributes("-topmost", True)
        self.root.after(300, lambda: self.root.attributes("-topmost", False))
        self.refresh(force=True)

    def hide_to_tray(self):
        for w in list(self.progress_windows.values()):
            w.withdraw_only()
        self.root.withdraw()
        s = self.manager.settings
        if not s.get("tray_hint_shown"):
            s["tray_hint_shown"] = True
            self.manager.save_soon()
            self.tray.notify(APP_NAME, "Still running here and downloading. Double-click to open; "
                             "right-click for the menu and Exit.")

    def set_floating(self, on):
        if on and not self.floating:
            from .floating import FloatingSpeed
            self.floating = FloatingSpeed(self)
        elif not on and self.floating:
            self.floating.destroy()
            self.floating = None
        self.manager.settings["show_floating"] = bool(on)
        if hasattr(self, "float_var"):
            self.float_var.set(bool(on))
        self.manager.save_soon()

    def notify(self, title, text):
        if self.tray and self.manager.settings.get("notify_on_complete", True):
            self.tray.notify(title, text)

    def S(self, v):
        return int(round(v * self.scale))

    # ------------------------------------------------------------------ look
    def _style(self):
        self.theme.apply(self.root, self.scale)
        st = ttk.Style(self.root)
        st.configure("Treeview", rowheight=self.S(21), font=("Segoe UI", 9))
        st.configure("Treeview.Heading", font=("Segoe UI", 9))
        st.configure("Cat.Treeview", rowheight=self.S(21), borderwidth=0)
        st.configure("Status.TLabel", font=("Segoe UI", 9))
        st.configure("Hdr.TLabel", font=("Segoe UI", 9, "bold"))
        st.configure("Link.TLabel", foreground=self.theme.c("link"))

    def _menu(self):
        m = tk.Menu(self.root)
        tasks = tk.Menu(m, tearoff=0)
        tasks.add_command(label=_("Add new download..."), accelerator="Ctrl+N", command=self.cmd_add_url)
        tasks.add_command(label=_("Add batch download..."), command=self.cmd_batch)
        tasks.add_command(label=_("Add batch download from clipboard"), command=self.cmd_batch_clipboard)
        tasks.add_separator()
        tasks.add_command(label=_("Run site grabber..."), command=self.cmd_grabber)
        tasks.add_separator()
        from . import samples
        sm = tk.Menu(tasks, tearoff=0)
        for title, url in samples.IMAGES:
            sm.add_command(label=title, command=lambda u=url: self.new_download(u))
        sm.add_separator()
        for title, url in samples.VIDEOS:
            sm.add_command(label=title, command=lambda u=url: self.new_download(u))
        sm.add_separator()
        sm.add_command(label="Add all samples to the main queue and start", command=self.cmd_all_samples)
        tasks.add_cascade(label=_("Sample downloads for testing"), menu=sm)
        tasks.add_separator()
        tasks.add_command(label=_("Export download list..."), command=self.cmd_export)
        tasks.add_command(label=_("Import download list..."), command=self.cmd_import)
        tasks.add_separator()
        tasks.add_command(label=_("Browser integration (Chrome, Edge, Firefox)..."), command=self.cmd_browser)
        tasks.add_command(label=_("Install / shortcuts / start with Windows..."), command=self.cmd_install)
        tasks.add_separator()
        tasks.add_command(label=_("Exit"), command=self.exit_app)
        m.add_cascade(label=_("Tasks"), menu=tasks)

        f = tk.Menu(m, tearoff=0)
        f.add_command(label=_("Download now"), command=self.cmd_resume)
        f.add_command(label=_("Stop download"), command=self.cmd_stop)
        f.add_command(label=_("Remove"), accelerator="Del", command=self.cmd_delete)
        f.add_command(label=_("Redownload"), command=self.cmd_redownload)
        f.add_separator()
        f.add_command(label=_("Open"), command=self.cmd_open)
        f.add_command(label=_("Open with..."), command=self.cmd_open_with)
        f.add_command(label=_("Open folder"), command=self.cmd_open_folder)
        f.add_separator()
        f.add_command(label=_("Refresh download address..."), command=self.cmd_refresh_address)
        f.add_command(label=_("Verify checksum..."), command=self.cmd_checksum)
        f.add_command(label=_("Properties"), command=self.cmd_properties)
        m.add_cascade(label=_("File"), menu=f)

        d = tk.Menu(m, tearoff=0)
        d.add_command(label=_("Pause all"), command=self.cmd_stop_all)
        d.add_command(label=_("Stop all"), command=self.cmd_stop_all)
        d.add_command(label=_("Delete all completed"), command=self.cmd_delete_completed)
        d.add_separator()
        d.add_command(label=_("Find..."), accelerator="Ctrl+F", command=self.cmd_find)
        d.add_command(label=_("Download history..."), accelerator="Ctrl+H", command=self.cmd_history)
        d.add_separator()
        d.add_command(label=_("Scheduler..."), command=self.cmd_scheduler)
        d.add_command(label=_("Start queue"), command=self.cmd_start_queue)
        d.add_command(label=_("Stop queue"), command=self.cmd_stop_queue)
        d.add_separator()
        self.limit_var = tk.BooleanVar(value=self.manager.settings["global_limit_on"])
        sl = tk.Menu(d, tearoff=0)
        sl.add_checkbutton(label=_("Turn on"), variable=self.limit_var, command=self.cmd_toggle_limit)
        sl.add_command(label=_("Settings..."), command=lambda: self.cmd_options("Connection"))
        d.add_cascade(label=_("Speed Limiter"), menu=sl)
        d.add_command(label=_("Options..."), command=self.cmd_options)
        m.add_cascade(label=_("Downloads"), menu=d)

        v = tk.Menu(m, tearoff=0)
        self.show_cats_var = tk.BooleanVar(value=self.manager.settings.get("show_categories", True))
        self.show_tb_var = tk.BooleanVar(value=self.manager.settings.get("show_toolbar", True))
        v.add_checkbutton(label=_("Show categories"), variable=self.show_cats_var, command=self._apply_view)
        v.add_checkbutton(label=_("Toolbar"), variable=self.show_tb_var, command=self._apply_view)
        self.float_var = tk.BooleanVar(value=bool(self.manager.settings.get("show_floating")))
        v.add_checkbutton(label=_("Floating speed window"), variable=self.float_var,
                          command=lambda: self.set_floating(self.float_var.get()))
        v.add_separator()
        arr = tk.Menu(v, tearoff=0)
        for label, col in (("By name", "#0"), ("By size", "size"), ("By status", "status"),
                           ("By last try date", "lasttry"), ("By description", "desc")):
            arr.add_command(label=_(label), command=lambda c=col: self.sort_by(c))
        v.add_cascade(label=_("Arrange files"), menu=arr)
        v.add_separator()
        self.theme_var = tk.StringVar(value=self.manager.settings.get("theme", "light"))
        tm = tk.Menu(v, tearoff=0)
        for val, label in (("light", "Light"), ("dark", "Dark"), ("system", "Same as Windows")):
            tm.add_radiobutton(label=_(label), value=val, variable=self.theme_var,
                               command=lambda: self.change_look(theme=self.theme_var.get()))
        v.add_cascade(label=_("Theme"), menu=tm)
        from . import i18n
        self.lang_var = tk.StringVar(value=self.manager.settings.get("language", "en"))
        lm = tk.Menu(v, tearoff=0)
        for code, label in i18n.LANGUAGES.items():
            lm.add_radiobutton(label=label, value=code, variable=self.lang_var,
                               command=lambda: self.change_look(language=self.lang_var.get()))
        v.add_cascade(label=_("Language"), menu=lm)
        m.add_cascade(label=_("View"), menu=v)

        h = tk.Menu(m, tearoff=0)
        h.add_command(label=_("User Guide"), accelerator="F1", command=self.cmd_guide)
        h.add_command(label=_("Your first download"), command=lambda: self.cmd_guide("first"))
        h.add_command(label=_("Practice downloads"), command=lambda: self.cmd_guide("practice"))
        h.add_command(label=_("Troubleshooting"), command=lambda: self.cmd_guide("troubleshooting"))
        h.add_separator()
        h.add_command(label=_("Roadmap - what's coming next"), command=self.cmd_roadmap)
        h.add_separator()
        h.add_command(label=_(f"About {APP_NAME}"), command=self.cmd_about)
        m.add_cascade(label=_("Help"), menu=h)
        self.root.config(menu=m)

    def _build(self):
        S = self.S
        th = self.theme
        items = [
            ("add", _("Add URL"), self.cmd_add_url), ("resume", _("Resume"), self.cmd_resume),
            ("stop", _("Stop"), self.cmd_stop), ("stop_all", _("Stop All"), self.cmd_stop_all),
            ("delete", _("Delete"), self.cmd_delete), ("delete_completed", _("Delete Co..."), self.cmd_delete_completed),
            ("options", _("Options"), self.cmd_options), ("scheduler", _("Scheduler"), self.cmd_scheduler),
            ("start_queue", _("Start Qu..."), self.cmd_start_queue), ("stop_queue", _("Stop Qu..."), self.cmd_stop_queue),
            ("grabber", _("Grabber"), self.cmd_grabber), ("batch", _("Batch"), self.cmd_batch),
            None, ("history", _("History"), self.cmd_history),
        ]
        self.toolbar = Toolbar(self.root, self, items)
        self.toolbar.pack(side="top", fill="x")

        self.statusbar = ttk.Frame(self.root)
        self.statusbar.pack(side="bottom", fill="x")
        ttk.Separator(self.statusbar).pack(side="top", fill="x")
        self.status_left = ttk.Label(self.statusbar, text="", style="Status.TLabel", padding=(S(6), S(2)))
        self.status_left.pack(side="left")
        self.status_right = ttk.Label(self.statusbar, text="", style="Status.TLabel", padding=(S(6), S(2)))
        self.status_right.pack(side="right")

        self.body = ttk.PanedWindow(self.root, orient="horizontal")
        self.body.pack(side="top", fill="both", expand=True)

        # categories
        self.left = tk.Frame(self.body, bg=th.c("bg2"), highlightthickness=1, highlightbackground=th.c("toolbar_line"))
        hdr = tk.Frame(self.left, bg=th.c("header"))
        hdr.pack(side="top", fill="x")
        tk.Label(hdr, text=_("Categories"), bg=th.c("header"), fg=th.c("fg"), font=("Segoe UI", 9, "bold"),
                 padx=S(6), pady=S(3)).pack(side="left")
        x = tk.Label(hdr, text="✕", bg=th.c("header"), fg=th.c("dim"), font=("Segoe UI", 8), padx=S(6), cursor="hand2")
        x.pack(side="right")
        x.bind("<Button-1>", lambda e: (self.show_cats_var.set(False), self._apply_view()))
        tk.Frame(self.left, bg=th.c("line"), height=1).pack(side="top", fill="x")
        self.cats = ttk.Treeview(self.left, show="tree", selectmode="browse", style="Cat.Treeview")
        self.cats.pack(side="top", fill="both", expand=True, padx=(S(2), 0), pady=S(2))
        self._fill_categories()
        self.cats.bind("<<TreeviewSelect>>", self._on_cat_select)
        self.body.add(self.left, weight=0)

        # list
        right = ttk.Frame(self.body)
        cols = ("q", "size", "status", "timeleft", "rate", "lasttry", "desc")
        self.list = ttk.Treeview(right, columns=cols, show="tree headings", selectmode="extended")
        heads = {"#0": ("File Name", 270, "w"), "q": ("Q", 28, "center"), "size": ("Size", 92, "e"),
                 "status": ("Status", 92, "w"), "timeleft": ("Time left", 90, "w"),
                 "rate": ("Transfer rate", 104, "w"), "lasttry": ("Last Try Date", 150, "w"),
                 "desc": ("Description", 220, "w")}
        for c, (t, w, a) in heads.items():
            self.list.heading(c, text=_(t), anchor="w" if c == "#0" else a, command=lambda c=c: self.sort_by(c))
            self.list.column(c, width=S(w), minwidth=S(24), anchor=a, stretch=(c == "desc"))
        vs = ttk.Scrollbar(right, orient="vertical", command=self.list.yview)
        hs = ttk.Scrollbar(right, orient="horizontal", command=self.list.xview)
        self.list.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        self.list.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        right.rowconfigure(0, weight=1)
        right.columnconfigure(0, weight=1)
        self.body.add(right, weight=1)
        self.list.tag_configure("error", foreground=th.c("bad"))
        self.list.bind("<<TreeviewSelect>>", lambda e: self._update_toolbar())
        self.list.bind("<Double-1>", self._on_double)
        self.list.bind("<Button-3>", self._on_right_click)
        self.list.bind("<Delete>", lambda e: self.cmd_delete())
        self.list.bind("<Return>", self._on_double)
        self._sash_set = False
        self.body.bind("<Configure>", self._on_body_configure)
        self._ctx = None
        self._apply_view()

    def _on_body_configure(self, e):
        if not self._sash_set and e.width > self.S(400) and len(self.body.panes()) > 1:
            self._sash_set = True
            self.body.sashpos(0, self.S(200))

    def _fill_categories(self):
        c = self.cats
        ic = self.icons.get
        cats = [c for c in util.CATEGORIES if c != "General"]
        c.insert("", "end", "all", text=" " + _("All Downloads"), image=ic("folder_all"), open=True)
        for n in cats:
            c.insert("all", "end", "all/" + n, text=" " + _(n), image=ic(n))
        c.insert("", "end", "unfinished", text=" " + _("Unfinished"), image=ic("folder_unfinished"), open=False)
        for n in cats:
            c.insert("unfinished", "end", "unfinished/" + n, text=" " + _(n), image=ic(n))
        c.insert("", "end", "finished", text=" " + _("Finished"), image=ic("folder_done"), open=False)
        for n in cats:
            c.insert("finished", "end", "finished/" + n, text=" " + _(n), image=ic(n))
        c.insert("", "end", "grabber", text=" " + _("Grabber projects"), image=ic("grabber"))
        c.insert("", "end", "queues", text=" " + _("Queues"), image=ic("folder"), open=True)
        for q in self.manager.queues:
            c.insert("queues", "end", "queue/" + q.name, text=" " + _(q.name), image=ic("queue"))
        c.selection_set("all")

    def _apply_view(self):
        s = self.manager.settings
        s["show_categories"] = self.show_cats_var.get()
        s["show_toolbar"] = self.show_tb_var.get()
        panes = self.body.panes()
        if s["show_categories"] and str(self.left) not in [str(p) for p in panes]:
            self.body.insert(0, self.left, weight=0)
            self.root.after(50, lambda: self.body.sashpos(0, self.S(200)))
        elif not s["show_categories"] and str(self.left) in [str(p) for p in panes]:
            self.body.forget(self.left)
        if s["show_toolbar"]:
            if not self.toolbar.winfo_ismapped():
                self.toolbar.pack(side="top", fill="x", before=self.body)
        else:
            self.toolbar.pack_forget()
        self.manager.save_soon()

    def _bind_keys(self):
        r = self.root
        r.bind_all("<F1>", lambda e: self.cmd_guide())
        r.bind("<Control-n>", lambda e: self.cmd_add_url())
        r.bind("<Control-f>", lambda e: self.cmd_find())
        r.bind("<Control-h>", lambda e: self.cmd_history())
        r.bind("<Control-a>", lambda e: self.list.selection_set(self.list.get_children()))

    # ------------------------------------------------------------------ data
    def _demo_data(self):
        now = time.time()
        root = util.default_download_root()
        rows = [
            ("orbit-studio-setup-x64.exe", 84_320_112, "Complete", now - 86400 * 3, "Image editor installer"),
            ("field-recordings-vol2.zip", 412_998_656, "Downloading", now - 12, "Sample pack"),
            ("quarterly-report-2026.pdf", 3_482_112, "Complete", now - 86400 * 2, ""),
            ("night-drive-mix.mp3", 9_871_360, "Complete", now - 86400, "Podcast episode"),
            ("mountain-lake-6000px.jpg", 3_996_102, "Complete", now - 5400, "Wallpaper"),
            ("travel-vlog-4k.mp4", 1_288_490_188, "Stopped", now - 3600 * 5, "4K version"),
            ("linux-workstation-24.10.iso", 5_871_302_656, "Downloading", now - 40, "Install image"),
            ("source-assets-pack.7z", 268_435_456, "Queued", now - 3600, ""),
            ("lecture-notes-week-7.docx", 1_204_224, "Complete", now - 7200, "Course material"),
            ("vector-icons-bundle.rar", 52_428_800, "Error", now - 900, "Mirror 2"),
            ("ambient-loops-48k.wav", 74_448_896, "Stopped", now - 86400 * 4, ""),
            ("dev-tools-portable.msi", 147_849_216, "Complete", now - 86400 * 6, ""),
        ]
        for name, size, status, last, desc in rows:
            cat = util.category_for(name)
            t = Task("https://downloads.example.com/files/" + name, os.path.join(root, cat), name, cat, desc)
            t.size = size
            t.status = status
            t.last_try = last
            t.resumable = True
            t.added = last
            if status == "Downloading":
                frac = 0.3742 if "zip" in name else 0.6815
                t.segments = [Segment(0, size, int(size * frac))]
                t.speed = 6.24 * 1024 * 1024 if "zip" in name else 11.9 * 1024 * 1024
                t.running = True
            elif status in ("Stopped", "Error"):
                t.segments = [Segment(0, size, int(size * (0.1874 if "mp4" in name else 0.5203)))]
            elif status == "Queued":
                t.queue = "Main download queue"
            self.manager.tasks.append(t)
        self.manager.tasks.sort(key=lambda t: t.added)

    def _filtered(self):
        node = self.filter_node or "all"
        out = []
        for t in self.manager.tasks:
            parts = node.split("/", 1)
            head = parts[0]
            sub = parts[1] if len(parts) > 1 else None
            if head == "queue":
                if t.queue != sub:
                    continue
            elif head == "grabber":
                if not t.description.startswith("Grabber:"):
                    continue
            else:
                if head == "unfinished" and t.status == "Complete":
                    continue
                if head == "finished" and t.status != "Complete":
                    continue
                if sub and t.category != sub:
                    continue
            out.append(t)
        if self.sort_col:
            key = {
                "#0": lambda t: t.filename.lower(), "size": lambda t: t.size, "status": lambda t: (t.status, t.progress),
                "timeleft": lambda t: t.eta() or 0, "rate": lambda t: t.speed, "lasttry": lambda t: t.last_try or 0,
                "desc": lambda t: t.description.lower(), "q": lambda t: t.queue or "",
            }[self.sort_col]
            out.sort(key=key, reverse=self.sort_rev)
        return out

    def _row(self, t):
        if t.status == "Complete":
            status = "Complete"
        elif t.status == "Connecting":
            status = "Connecting..."
        elif t.status == "Joining":
            status = "Joining..."
        elif t.status == "Verifying":
            status = "Checking sum..."
        elif t.status == "Scanning":
            status = "Virus check..."
        elif t.status in ("Queued", "Error"):
            status = t.status
        elif t.size > 0 and t.downloaded > 0:
            status = f"{t.progress * 100:.2f}%"
        elif t.active:
            status = "Receiving..."
        else:
            status = "Stopped"
        q = ""
        if t.queue:
            q = str(next((i + 1 for i, qq in enumerate(self.manager.queues) if qq.name == t.queue), ""))
        last = util.fmt_date(t.completed_at if t.status == "Complete" and t.completed_at else t.last_try)
        size = util.fmt_size(t.size, "")
        if t.kind == "media" and t.status != "Complete" and size:
            size = "~" + size
        return (q, size, _(status), util.fmt_eta(t.eta()) if t.active else "",
                util.fmt_rate(t.speed) if t.active else "", last, t.description)

    def refresh(self, force=False):
        tasks = self._filtered()
        want = [t.id for t in tasks]
        have = list(self.list.get_children())
        for iid in have:
            if iid not in want:
                self.list.delete(iid)
                self._row_cache.pop(iid, None)
        existing = set(self.list.get_children())
        for i, t in enumerate(tasks):
            vals = self._row(t)
            bad = t.status == "Error" or t.scan_result == "threat" or t.checksum_result == "Mismatch"
            tags = ("error",) if bad else ()
            if t.status == "Complete" and t.scan_result == "threat":
                vals = vals[:2] + (_("Virus found!"),) + vals[3:]
            elif t.status == "Complete" and t.checksum_result == "Mismatch":
                vals = vals[:2] + (_("Bad checksum!"),) + vals[3:]
            if t.id not in existing:
                self.list.insert("", i, iid=t.id, text=" " + t.filename, image=self.icons.get(t.category),
                                 values=vals, tags=tags)
                self._row_cache[t.id] = (t.filename, vals, tags)
            else:
                cached = self._row_cache.get(t.id)
                if force or cached != (t.filename, vals, tags):
                    self.list.item(t.id, text=" " + t.filename, values=vals, tags=tags,
                                   image=self.icons.get(t.category))
                    self._row_cache[t.id] = (t.filename, vals, tags)
        if list(self.list.get_children()) != want:
            for i, iid in enumerate(want):
                self.list.move(iid, "", i)
        self._update_toolbar()
        self._update_status()

    def _update_status(self):
        m = self.manager
        active = [t for t in m.tasks if t.active]
        if self._status_msg and time.time() < self._status_until:
            self.status_left.configure(text=self._status_msg)
        elif active:
            self.status_left.configure(text=_("Downloading {n} file(s)").format(n=len(active)))
        else:
            done = sum(1 for t in m.tasks if t.status == "Complete")
            self.status_left.configure(text=_("Ready  -  {n} download(s), {done} complete").format(
                n=len(m.tasks), done=done))
        parts = []
        if m.settings["global_limit_on"]:
            parts.append(_("Speed limiter: {kb} KB/sec").format(kb=m.settings["global_limit_kb"]))
        sp = sum(t.speed for t in active)
        if sp > 0:
            parts.append(_("Total: {rate}").format(rate=util.fmt_rate(sp)))
        self.status_right.configure(text="     ".join(parts))

    def flash(self, msg, secs=6):
        self._status_msg = msg
        self._status_until = time.time() + secs
        self._update_status()

    def selected(self):
        ids = set(self.list.selection())
        return [t for t in self.manager.tasks if t.id in ids]

    def _update_toolbar(self):
        sel = self.selected()
        q = self.manager.queues[0]
        self.toolbar.set_enabled({
            "resume": any(not t.active and t.status != "Complete" for t in sel),
            "stop": any(t.active or t.status in ("Queued", "Connecting") for t in sel),
            "stop_all": any(t.active for t in self.manager.tasks) or any(qq.running for qq in self.manager.queues),
            "delete": bool(sel),
            "delete_completed": any(t.status == "Complete" for t in self.manager.tasks),
            "start_queue": not q.running,
            "stop_queue": q.running,
        })

    def sort_by(self, col):
        if self.sort_col == col:
            self.sort_rev = not self.sort_rev
        else:
            self.sort_col, self.sort_rev = col, False
        self.refresh()

    # ------------------------------------------------------------------ events
    def _on_cat_select(self, _e=None):
        sel = self.cats.selection()
        self.filter_node = sel[0] if sel else "all"
        self.refresh(force=True)

    def _on_double(self, _e=None):
        sel = self.selected()
        if not sel:
            return
        t = sel[0]
        if t.status == "Complete":
            self.cmd_properties()
        elif t.active:
            self.show_progress(t)
        else:
            self.start_task(t)

    def _on_right_click(self, e):
        iid = self.list.identify_row(e.y)
        if iid and iid not in self.list.selection():
            self.list.selection_set(iid)
        sel = self.selected()
        m = tk.Menu(self.root, tearoff=0)
        if sel:
            t = sel[0]
            done = t.status == "Complete"
            m.add_command(label="Open", command=self.cmd_open, state="normal" if done else "disabled")
            m.add_command(label="Open with...", command=self.cmd_open_with, state="normal" if done else "disabled")
            m.add_command(label="Open folder", command=self.cmd_open_folder)
            m.add_separator()
            m.add_command(label="Move/Rename...", command=self.cmd_properties)
            m.add_command(label="Redownload", command=self.cmd_redownload)
            m.add_command(label="Resume download", command=self.cmd_resume,
                          state="disabled" if done or t.active else "normal")
            m.add_command(label="Stop download", command=self.cmd_stop, state="normal" if t.active else "disabled")
            m.add_command(label="Refresh download address...", command=self.cmd_refresh_address,
                          state="disabled" if done else "normal")
            m.add_command(label="Remove", command=self.cmd_delete)
            m.add_separator()
            qm = tk.Menu(m, tearoff=0)
            for q in self.manager.queues:
                qm.add_command(label=q.name, command=lambda n=q.name: self.cmd_add_to_queue(n))
            m.add_cascade(label="Add to queue", menu=qm)
            m.add_command(label="Delete from queue", command=lambda: self.cmd_add_to_queue(None))
            m.add_separator()
            m.add_command(label="Verify checksum...", command=self.cmd_checksum,
                          state="normal" if done else "disabled")
            m.add_command(label="Properties", command=self.cmd_properties)
        else:
            m.add_command(label="Add new download...", command=self.cmd_add_url)
            m.add_command(label="Select all", command=lambda: self.list.selection_set(self.list.get_children()))
        self._translate_menu(m)
        m.tk_popup(e.x_root, e.y_root)

    @staticmethod
    def _translate_menu(m):
        end = m.index("end")
        for i in range(0 if end is None else end + 1):
            if m.type(i) in ("command", "cascade", "checkbutton", "radiobutton"):
                m.entryconfigure(i, label=_(m.entrycget(i, "label")))
                if m.type(i) == "cascade":
                    MainWindow._translate_menu(m.nametowidget(m.entrycget(i, "menu")))

    def _tick(self):
        m = self.manager
        m.tick()
        for kind, obj in m.take_events():
            if kind == "complete":
                self._on_complete(obj)
            elif kind == "error":
                w = self.progress_windows.get(obj.id)
                if w:
                    w.update_view()
                self.flash(f"Download failed: {obj.filename} - {obj.error}", 10)
                if self.root.state() == "withdrawn":
                    self.notify("Download failed", f"{obj.filename}\n{obj.error}")
            elif kind == "queue_done":
                self._on_queue_done(obj)
            elif kind == "checksum_bad":
                self.notify("Checksum does not match", f"{obj.filename} is damaged or not the expected file.")
                messagebox.showwarning(APP_NAME, f"The checksum of\n{obj.filename}\ndoes NOT match the one given.\n\n"
                                       "The file may be damaged or different from what the website offers.\n"
                                       "Redownload it, or check the checksum on the website.", parent=self.root)
            elif kind == "threat":
                self.notify("Virus found", f"{obj.filename}: {obj.scan_text}")
                messagebox.showwarning(APP_NAME, f"{obj.scan_text}:\n{obj.filename}\n\nDon't open this file. "
                                       "Your antivirus may already have removed it.", parent=self.root)
            elif kind == "sync_done":
                q, changed = obj
                self.flash(f"'{q.name}': {changed} new version(s) found" if changed else
                           f"'{q.name}': everything is up to date")
        visible = self.root.state() != "withdrawn"
        if visible:
            self.refresh()
            for w in list(self.progress_windows.values()):
                w.update_view()
        if self.floating:
            self.floating.update_view()
        if self.tray:
            active = [t for t in m.tasks if t.active]
            tip = (f"{APP_NAME} - {len(active)} downloading, {util.fmt_rate(m.total_speed()) or '0 KB/sec'}"
                   if active else f"{APP_NAME} - no active downloads")
            if tip != getattr(self, "_last_tip", None):
                self._last_tip = tip
                self.tray.set_tooltip(tip)
        self.root.after(500, self._tick)

    def _clip_tick(self):
        if self.manager.settings.get("monitor_clipboard", True):
            try:
                text = self.root.clipboard_get()
            except tk.TclError:
                text = None
            if self._last_clip is None:
                self._last_clip = text or ""
            elif text and text != self._last_clip:
                self._last_clip = text
                if util.looks_like_url(text) and util.ext_of(text.split("?")[0]) in util.DOWNLOADABLE_EXT:
                    if not any(t.url == text.strip() for t in self.manager.tasks):
                        self.new_download(text.strip(), from_clipboard=True)
        self.root.after(1000, self._clip_tick)

    def _schedule_tick(self):
        for q in self.manager.sync_due():
            self.flash(f"Checking '{q.name}' for new versions...")
            self.manager.check_for_updates(q.name)
        now = time.localtime()
        hm = time.strftime("%H:%M", now)
        today = time.strftime("%Y-%m-%d", now)
        for q in self.manager.queues:
            day_ok = (not q.daily) or q.days[now.tm_wday]
            if q.schedule_start and day_ok and hm == q.start_time and q.last_started_day != today:
                q.last_started_day = today
                self.manager.start_queue(q.name)
                self.flash(f"Scheduler started '{q.name}'")
                if not q.daily:
                    q.schedule_start = False
            if q.schedule_stop and day_ok and hm == q.stop_time and q.last_stopped_day != today and q.running:
                q.last_stopped_day = today
                self.manager.stop_queue(q.name)
                self.flash(f"Scheduler stopped '{q.name}'")
        self.root.after(15000, self._schedule_tick)

    def _on_complete(self, t):
        w = self.progress_windows.pop(t.id, None)
        if w:
            w.destroy()
        self.flash(f"Download complete: {t.filename}")
        s = self.manager.settings
        if s.get("sound_on_complete", True):
            desktop.play_done_sound()
        if t.open_when_done:
            winapi.open_path(t.path)
        hidden = self.root.state() in ("withdrawn", "iconic")
        if s.get("show_complete_dialog", True) and t.show_complete:
            from .dialogs import CompleteDialog
            CompleteDialog(self, t)
        elif hidden or not self.root.focus_displayof():
            self.notify("Download complete", f"{t.filename}\n{util.fmt_size(t.size)} saved to {t.save_dir}")

    def _on_queue_done(self, q):
        members = [t for t in self.manager.tasks if t.queue == q.name]
        if not members:
            return
        self.flash(f"Queue '{q.name}' finished")
        if q.when_done == "exit":
            self.root.after(3000, lambda: self.exit_app(force=True))
        elif q.when_done == "shutdown":
            if not self.demo:
                self.manager.save()
                winapi.shutdown_computer()
                messagebox.showinfo(APP_NAME, "All queued downloads finished.\n\nThe computer will turn off in "
                                    "60 seconds. Run 'shutdown /a' to cancel.", parent=self.root)

    # ------------------------------------------------------------------ actions
    def show_progress(self, t):
        if self.demo:
            return
        w = self.progress_windows.get(t.id)
        if w and w.winfo_exists():
            w.deiconify()
            w.lift()
            return
        from .progress import ProgressWindow
        self.progress_windows[t.id] = ProgressWindow(self, t)

    def start_task(self, t, show=True):
        if t.status == "Complete":
            return
        if t.resumable is False and t.downloaded > 0:
            if not messagebox.askyesno(APP_NAME, f"The server does not support resuming for\n{t.filename}\n\n"
                                       "The download will start again from the beginning. Continue?",
                                       parent=self.root):
                return
        self.manager.start(t)
        if show and self.manager.settings.get("show_progress_dialog", True):
            self.show_progress(t)
        self.refresh()

    def new_download(self, url="", from_clipboard=False, referer="", headers=None, filename="", description="",
                     checksum=""):
        from .dialogs import FileInfoDialog
        FileInfoDialog(self, url, from_clipboard=from_clipboard, referer=referer, headers=headers,
                       filename_hint=filename, description=description, checksum=checksum)

    def cmd_add_url(self):
        from .dialogs import AddUrlDialog
        AddUrlDialog(self)

    def cmd_resume(self):
        for t in self.selected():
            if not t.active and t.status != "Complete":
                self.start_task(t, show=len(self.selected()) == 1)

    def cmd_stop(self):
        for t in self.selected():
            self.manager.stop(t)
        self.refresh()

    def cmd_stop_all(self):
        self.manager.stop_all()
        self.refresh()

    def cmd_delete(self):
        sel = self.selected()
        if not sel:
            return
        from .dialogs import DeleteDialog
        DeleteDialog(self, sel)

    def cmd_delete_completed(self):
        done = [t for t in self.manager.tasks if t.status == "Complete"]
        if not done:
            return
        if messagebox.askyesno(APP_NAME, f"Remove {len(done)} completed download(s) from the list?\n\n"
                               "The downloaded files stay on disk.", parent=self.root):
            for t in done:
                self.manager.remove(t)
            self.refresh()

    def cmd_redownload(self):
        for t in self.selected():
            if messagebox.askyesno(APP_NAME, f"Download '{t.filename}' again from the beginning?", parent=self.root):
                self.manager.redownload(t)
                self.show_progress(t)
        self.refresh()

    def cmd_open(self):
        for t in self.selected()[:1]:
            if t.status == "Complete" and not winapi.open_path(t.path):
                messagebox.showerror(APP_NAME, f"Cannot open\n{t.path}", parent=self.root)

    def cmd_open_with(self):
        for t in self.selected()[:1]:
            if t.status == "Complete":
                winapi.open_with(t.path)

    def cmd_open_folder(self):
        for t in self.selected()[:1]:
            winapi.show_in_folder(t.path if os.path.exists(t.path) else t.save_dir)

    def cmd_properties(self):
        sel = self.selected()
        if sel:
            from .dialogs import PropertiesDialog
            PropertiesDialog(self, sel[0])

    def cmd_checksum(self):
        sel = [t for t in self.selected() if t.status == "Complete" and os.path.exists(t.path)]
        if not sel:
            messagebox.showinfo(APP_NAME, "Choose a finished download first.", parent=self.root)
            return
        from .dialogs import ChecksumDialog
        ChecksumDialog(self, sel[0])

    def cmd_refresh_address(self):
        sel = self.selected()
        if sel:
            from .dialogs import RefreshAddressDialog
            RefreshAddressDialog(self, sel[0])

    def cmd_add_to_queue(self, name):
        for t in self.selected():
            t.queue = name
            if name and t.status in ("Stopped", "Paused", "Error") and self.manager.queue(name).running:
                t.status = "Queued"
        self.manager.save_soon()
        self.manager.pump_queues()
        self.refresh(force=True)

    def cmd_options(self, tab=None):
        from .dialogs import OptionsDialog
        OptionsDialog(self, tab)

    def cmd_toggle_limit(self):
        self.manager.settings["global_limit_on"] = self.limit_var.get()
        self.manager.apply_global_limit()
        self.manager.save_soon()
        self._update_status()

    def cmd_scheduler(self):
        from .dialogs import SchedulerDialog
        SchedulerDialog(self)

    def cmd_start_queue(self):
        q = self.manager.queues[0]
        if not any(t.queue == q.name and t.status != "Complete" for t in self.manager.tasks):
            messagebox.showinfo(APP_NAME, f"'{q.name}' has no files to download.\n\nAdd files with "
                                "'Download Later' or right-click a file and choose 'Add to queue'.",
                                parent=self.root)
            return
        self.manager.start_queue(q.name)
        self.refresh()

    def cmd_stop_queue(self):
        self.manager.stop_queue(self.manager.queues[0].name)
        self.refresh()

    def cmd_grabber(self):
        from .dialogs import GrabberDialog
        GrabberDialog(self)

    def cmd_batch(self):
        from .dialogs import BatchDialog
        BatchDialog(self)

    def cmd_batch_clipboard(self):
        try:
            text = self.root.clipboard_get()
        except tk.TclError:
            text = ""
        from .dialogs import BatchDialog
        BatchDialog(self, list_text=text)

    def cmd_all_samples(self):
        from . import samples
        m = self.manager
        qn = m.queues[0].name
        for title, url in samples.ALL:
            name = util.filename_from_url(url)
            if "." not in name:
                name += ".jpg"
            cat = util.category_for(name)
            m.add(url, name, m.save_dir_for(cat), cat, title.split(" (")[0], start=False, queue=qn)
        m.start_queue(qn)
        self.flash(f"Added {len(samples.ALL)} sample downloads to '{qn}'")
        self.refresh(force=True)

    def cmd_find(self):
        from .dialogs import FindDialog
        FindDialog(self)

    def cmd_export(self):
        from tkinter import filedialog
        p = filedialog.asksaveasfilename(parent=self.root, defaultextension=".txt",
                                         filetypes=[("Text files", "*.txt")], title="Export download list")
        if p:
            with open(p, "w", encoding="utf-8") as f:
                for t in self.manager.tasks:
                    f.write(t.url + "\n")
            self.flash(f"Exported {len(self.manager.tasks)} address(es)")

    def cmd_import(self):
        from tkinter import filedialog
        p = filedialog.askopenfilename(parent=self.root, filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
                                       title="Import download list")
        if p:
            with open(p, "r", encoding="utf-8", errors="replace") as f:
                text = f.read()
            from .dialogs import BatchDialog
            BatchDialog(self, list_text=text)

    def cmd_roadmap(self):
        from .dialogs import RoadmapDialog
        RoadmapDialog(self)

    def cmd_about(self):
        from .dialogs import AboutDialog
        AboutDialog(self)

    def cmd_guide(self, chapter=None):
        """Open the User Guide (one window), optionally at a chapter whose title contains `chapter`."""
        from .guide import GuideWindow
        w = getattr(self, "guide_window", None)
        if w is not None and w.winfo_exists():
            if chapter:
                w.show(w._find(chapter))
            w.deiconify()
            w.lift()
            w.focus_force()
            return w
        self.guide_window = GuideWindow(self, chapter)
        return self.guide_window

    def cmd_history(self):
        from .history_ui import HistoryWindow
        w = getattr(self, "history_window", None)
        if w is not None and w.winfo_exists():
            w.reload()
            w.deiconify()
            w.lift()
            return w
        self.history_window = HistoryWindow(self)
        return self.history_window

    def change_look(self, theme=None, language=None):
        """Theme and language are applied when the app starts: offer to restart now."""
        s = self.manager.settings
        if theme:
            s["theme"] = theme
        if language:
            s["language"] = language
        self.manager.save()
        msg = ("The new look is used from the next start." if theme else
               "The new language is used from the next start.") + "\n\nRestart Download Craft now?"
        if language == "ar":
            msg += "\n\nسيتم استخدام اللغة العربية بعد إعادة التشغيل. إعادة التشغيل الآن؟"
        if messagebox.askyesno(APP_NAME, msg, parent=self.root):
            self.restart_app()

    def restart_app(self):
        active = [t for t in self.manager.tasks if t.active]
        if active and not messagebox.askyesno(APP_NAME, f"{len(active)} download(s) will pause and continue after "
                                              "the restart. Restart now?", parent=self.root):
            return
        import subprocess
        import sys as _sys
        self.manager.stop_all()
        for t in active:
            if t.thread:
                t.thread.join(timeout=3)
        resume = [t.id for t in active]
        self.manager.settings["resume_after_restart"] = resume
        self.manager.save()
        if self.bridge:
            self.bridge.stop()
        srv = getattr(self, "instance_server", None)
        if srv and srv.sock:
            try:
                srv.sock.close()
            except OSError:
                pass
        if self.tray:
            self.tray.close()
        main_py = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "main.py")
        exe = desktop.pythonw()
        flags = 0x00000008 if _sys.platform == "win32" else 0      # DETACHED_PROCESS
        subprocess.Popen([exe, main_py, "--restarted"], creationflags=flags, close_fds=True)
        self.root.destroy()

    def cmd_browser(self, tab=None):
        from .dialogs import BrowserDialog
        BrowserDialog(self, tab)

    def cmd_install(self):
        from .dialogs import InstallDialog
        InstallDialog(self)

    def on_close(self, force=False):
        """The window's close button: keep running in the tray when that is turned on."""
        if not force and self.tray and self.manager.settings.get("minimize_to_tray", True):
            self.hide_to_tray()
            return
        self.exit_app(force)

    def exit_app(self, force=False):
        active = [t for t in self.manager.tasks if t.active]
        if active and not force:
            if self.root.state() == "withdrawn":
                self.show_main()
            if not messagebox.askyesno(APP_NAME, f"{len(active)} download(s) are in progress.\n\n"
                                       "Stop them and exit? They can be resumed next time.", parent=self.root):
                return
        self.manager.stop_all()
        for t in active:
            if t.thread:
                t.thread.join(timeout=2)
        self.manager.save()
        if self.bridge:
            self.bridge.stop()
        if self.tray:
            self.tray.close()
        self.root.destroy()


def about_text():
    return f"{APP_NAME} {APP_VERSION}"
