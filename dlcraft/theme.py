"""Light and dark looks. Light keeps the native Windows look ('vista'); dark restyles every ttk widget
('clam'), darkens the Windows title bars, and recolors the few hand-colored parts of the windows."""
import sys
import tkinter as tk
from tkinter import ttk

IS_WIN = sys.platform == "win32"

LIGHT = {
    "bg": "#f0f0f0", "bg2": "#ffffff", "fg": "#1b2533", "dim": "#5a6678", "line": "#c9d3e0", "accent": "#0e4fb5",
    "select": "#0078d7", "card": "#f4f7fb", "header": "#e9eef5", "toolbar_top": "#fafbfd", "toolbar_bot": "#dde5f0",
    "toolbar_line": "#a9b6c8", "hover": "#e1eefc", "hover_line": "#9cc0ea", "press": "#c5dcf5",
    "press_line": "#6f9fd6", "label": "#1b2533", "label_off": "#8a94a3", "tip": "#eaf3ff", "warn": "#fff3e0",
    "code_bg": "#eef1f5", "code_fg": "#0b3f86", "link": "#0b57c9", "good": "#1a7f20", "bad": "#b3261e",
    "amber": "#9a6700", "h1": "#0d3f86", "bar_bg": "#ffffff", "bar_line": "#8a9ab0", "hit": "#ffe066",
}
DARK = {
    "bg": "#1f2329", "bg2": "#272c34", "fg": "#e6e9ee", "dim": "#a3adbb", "line": "#3b4350", "accent": "#5aa8ff",
    "select": "#2f6fc4", "card": "#272c34", "header": "#2b313a", "toolbar_top": "#2b313a", "toolbar_bot": "#22272e",
    "toolbar_line": "#3b4350", "hover": "#33404f", "hover_line": "#4d6a8f", "press": "#2c4a70",
    "press_line": "#5aa8ff", "label": "#e6e9ee", "label_off": "#6e7785", "tip": "#1f3350", "warn": "#3d3020",
    "code_bg": "#2f3640", "code_fg": "#9ccaff", "link": "#6cb2ff", "good": "#5fd06a", "bad": "#ff7b72",
    "amber": "#e3b341", "h1": "#8cc4ff", "bar_bg": "#272c34", "bar_line": "#4a5563", "hit": "#7a6312",
}

# the light colors written by hand in the windows, and what they become in the dark look
_FG_MAP = {"#555555": "dim", "#666666": "dim", "#5a6678": "dim", "#444444": "dim", "#333333": "fg", "#4a5668": "dim",
           "#1b2533": "fg", "#000000": "fg", "black": "fg", "#1a7f20": "good", "#b3261e": "bad", "#0b57c9": "link",
           "#9a6700": "amber", "#0b3f86": "code_fg", "#0d3f86": "h1", "#2d7be0": "link"}
_BG_MAP = {"#ffffff": "bg2", "white": "bg2", "#f4f8fd": "bg2", "#e9eef5": "header", "#f0f0f0": "bg",
           "#f4f7fb": "card", "#eaf3ff": "tip", "#fff3e0": "warn", "#e1eefc": "hover", "#dfe6ef": "line",
           "#c9d3e0": "line", "systembuttonface": "bg", "systemwindow": "bg2"}


def windows_prefers_dark():
    if not IS_WIN:
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
    except OSError:
        return False


class Theme:
    def __init__(self, mode="light"):
        self.mode = mode
        self.dark = mode == "dark" or (mode == "system" and windows_prefers_dark())
        self.p = DARK if self.dark else LIGHT

    def c(self, name):
        return self.p.get(name, name)

    # ---------------------------------------------------------------- apply to the app
    def apply(self, root, scale=1.0):
        st = ttk.Style(root)
        if not self.dark:
            if "vista" in st.theme_names():
                st.theme_use("vista")
            return
        p = self.p
        st.theme_use("clam")
        st.configure(".", background=p["bg"], foreground=p["fg"], fieldbackground=p["bg2"], bordercolor=p["line"],
                     darkcolor=p["bg"], lightcolor=p["bg"], troughcolor=p["bg2"], selectbackground=p["select"],
                     selectforeground="#ffffff", insertcolor=p["fg"], focuscolor=p["accent"], arrowcolor=p["fg"])
        st.map(".", foreground=[("disabled", p["label_off"])], background=[("disabled", p["bg"])])
        st.configure("TButton", background="#343b46", bordercolor=p["line"], padding=(8, 3))
        st.map("TButton", background=[("pressed", p["press"]), ("active", "#3d4654"), ("disabled", p["bg"])],
               bordercolor=[("focus", p["accent"])])
        st.configure("TEntry", fieldbackground=p["bg2"], foreground=p["fg"], insertcolor=p["fg"])
        st.map("TEntry", fieldbackground=[("readonly", p["bg"]), ("disabled", p["bg"])])
        st.configure("TCombobox", fieldbackground=p["bg2"], background="#343b46", foreground=p["fg"])
        st.map("TCombobox", fieldbackground=[("readonly", p["bg2"]), ("disabled", p["bg"])],
               foreground=[("readonly", p["fg"])], selectbackground=[("readonly", p["bg2"])],
               selectforeground=[("readonly", p["fg"])])
        st.configure("TSpinbox", fieldbackground=p["bg2"], background="#343b46", foreground=p["fg"])
        st.configure("TCheckbutton", indicatorbackground=p["bg2"], indicatorforeground=p["fg"])
        st.map("TCheckbutton", indicatorbackground=[("selected", p["select"]), ("active", p["hover"])],
               background=[("active", p["bg"])])
        st.configure("TRadiobutton", indicatorbackground=p["bg2"], indicatorforeground="#ffffff")
        st.map("TRadiobutton", indicatorbackground=[("selected", p["select"]), ("active", p["hover"])],
               background=[("active", p["bg"])])
        st.configure("TNotebook", background=p["bg"], bordercolor=p["line"], tabmargins=(2, 4, 2, 0))
        st.configure("TNotebook.Tab", background="#2b313a", foreground=p["dim"], padding=(10, 4),
                     bordercolor=p["line"])
        st.map("TNotebook.Tab", background=[("selected", p["bg2"])], foreground=[("selected", p["fg"])])
        st.configure("Treeview", background=p["bg2"], fieldbackground=p["bg2"], foreground=p["fg"],
                     bordercolor=p["line"])
        st.map("Treeview", background=[("selected", p["select"])], foreground=[("selected", "#ffffff")])
        st.configure("Treeview.Heading", background="#2b313a", foreground=p["fg"], bordercolor=p["line"],
                     relief="flat")
        st.map("Treeview.Heading", background=[("active", "#343b46")])
        st.configure("Vertical.TScrollbar", background="#343b46", troughcolor=p["bg"], bordercolor=p["bg"],
                     arrowcolor=p["dim"])
        st.configure("Horizontal.TScrollbar", background="#343b46", troughcolor=p["bg"], bordercolor=p["bg"],
                     arrowcolor=p["dim"])
        st.configure("TProgressbar", background="#2f7fe0", troughcolor=p["bg2"], bordercolor=p["line"])
        st.configure("TLabelframe", background=p["bg"], bordercolor=p["line"])
        st.configure("TLabelframe.Label", background=p["bg"], foreground=p["fg"])
        st.configure("TSeparator", background=p["line"])
        st.configure("TPanedwindow", background=p["line"])
        st.configure("Sash", sashthickness=4, gripcount=0, background=p["line"])
        root.configure(bg=p["bg"])
        for opt, val in (("*Text.background", p["bg2"]), ("*Text.foreground", p["fg"]),
                         ("*Text.insertBackground", p["fg"]), ("*Text.selectBackground", p["select"]),
                         ("*Listbox.background", p["bg2"]), ("*Listbox.foreground", p["fg"]),
                         ("*Listbox.selectBackground", p["select"]), ("*TCombobox*Listbox.background", p["bg2"]),
                         ("*TCombobox*Listbox.foreground", p["fg"]), ("*Menu.background", p["bg2"]),
                         ("*Menu.foreground", p["fg"]), ("*Menu.activeBackground", p["select"]),
                         ("*Canvas.background", p["bg"]), ("*Toplevel.background", p["bg"])):
            root.option_add(opt, val)
        root.bind_class("Toplevel", "<Map>", lambda e: self._on_map(e.widget), add="+")
        root.bind("<Map>", lambda e: self._on_map(e.widget) if e.widget is root else None, add="+")
        self._translate_live_colors()

    def _translate_live_colors(self):
        """Colors the app sets while running (red errors, green results...) get their dark versions too."""
        p = self.p

        def fix(kw):
            for k in ("foreground", "fg"):
                v = kw.get(k)
                if isinstance(v, str) and v.lower() in _FG_MAP:
                    kw[k] = p[_FG_MAP[v.lower()]]
            for k in ("background", "bg"):
                v = kw.get(k)
                if isinstance(v, str) and v.lower() in _BG_MAP:
                    kw[k] = p[_BG_MAP[v.lower()]]
            return kw
        for cls in (ttk.Label, tk.Label):
            if getattr(cls, "_dc_wrapped", False):
                continue
            orig_conf = cls.configure
            orig_init = cls.__init__

            def conf(self_, cnf=None, _orig=orig_conf, **kw):
                return _orig(self_, cnf, **fix(kw))

            def init(self_, master=None, _orig=orig_init, **kw):
                _orig(self_, master, **fix(kw))
            cls.configure = cls.config = conf
            cls.__init__ = init
            cls._dc_wrapped = True

    def _on_map(self, win):
        try:
            if getattr(win, "_dc_themed", False):
                return
            win._dc_themed = True
            win.configure(bg=self.p["bg"])
            self.dark_title(win)
            self.recolor(win)
        except tk.TclError:
            pass

    def dark_title(self, win):
        if not (IS_WIN and self.dark):
            return
        try:
            import ctypes
            hwnd = int(win.wm_frame(), 16)
            val = ctypes.c_int(1)
            for attr in (20, 19):           # DWMWA_USE_IMMERSIVE_DARK_MODE (new / older Windows 10)
                if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(val), 4) == 0:
                    break
        except Exception:  # noqa: BLE001
            pass

    def recolor(self, w):
        """Turn the hand-written light colors of a window (and everything in it) into dark ones."""
        if not self.dark:
            return
        p = self.p
        try:
            cls = w.winfo_class()
        except tk.TclError:
            return
        try:
            if cls.startswith("T") and cls not in ("Text", "Toplevel"):          # ttk widgets
                if cls in ("TLabel",):
                    fg = str(w.cget("foreground")).lower()
                    if fg in _FG_MAP:
                        w.configure(foreground=p[_FG_MAP[fg]])
            else:
                for opt, mp in (("background", _BG_MAP), ("foreground", _FG_MAP),
                                ("highlightbackground", _BG_MAP), ("activebackground", _BG_MAP)):
                    try:
                        v = str(w.cget(opt)).lower()
                    except tk.TclError:
                        continue
                    if v in mp:
                        w.configure(**{opt: p[mp[v]]})
                    elif opt == "background" and cls in ("Frame", "Label", "Canvas", "Toplevel") and v.startswith("system"):
                        w.configure(background=p["bg"])
                if cls == "Text":
                    w.configure(insertbackground=p["fg"])
        except tk.TclError:
            pass
        for child in w.winfo_children():
            self.recolor(child)
