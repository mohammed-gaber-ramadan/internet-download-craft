"""Desktop integration: icon file, start with Windows, shortcuts, single instance, sounds."""
import os
import socket
import struct
import subprocess
import sys
import threading

from . import APP_NAME, icons

IS_WIN = sys.platform == "win32"
APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAIN_PY = os.path.join(APP_DIR, "main.py")
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE = "DownloadCraft"
INSTANCE_PORT = 47613


# ---- icon --------------------------------------------------------------------------
ICO_NAME = "download-craft-v2.ico"


def _bmp_entry(size, rgba):
    """One classic (uncompressed 32-bit) icon image: header, bottom-up BGRA rows, empty AND mask."""
    hdr = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0, 0, 0, 0, 0, 0)
    rows = []
    stride = size * 4
    for y in range(size - 1, -1, -1):
        row = bytearray(rgba[y * stride:(y + 1) * stride])
        row[0::4], row[2::4] = row[2::4], row[0::4]
        rows.append(bytes(row))
    mask_stride = ((size + 31) // 32) * 4
    return hdr + b"".join(rows) + b"\x00" * (mask_stride * size)


def ensure_ico(folder):
    """Write the app icon as a multi-size .ico (classic format every reader understands)."""
    path = os.path.join(folder, ICO_NAME)
    if os.path.exists(path):
        return path
    try:
        os.makedirs(folder, exist_ok=True)
        sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
        blobs_l = [_bmp_entry(s, icons.render_rgba(icons.TOOLBAR["app_logo"], s)) for s in sizes]
        head = struct.pack("<HHH", 0, 1, len(sizes))
        offset = 6 + 16 * len(sizes)
        entries, blobs = b"", b""
        for s, data in zip(sizes, blobs_l):
            entries += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(data), offset)
            offset += len(data)
            blobs += data
        tmp = path + ".tmp"
        with open(tmp, "wb") as f:
            f.write(head + entries + blobs)
        os.replace(tmp, path)
        for old in ("download-craft.ico",):
            try:
                os.remove(os.path.join(folder, old))
            except OSError:
                pass
        return path
    except OSError:
        return None


def pythonw():
    exe = sys.executable
    cand = os.path.join(os.path.dirname(exe), "pythonw.exe")
    return cand if os.path.exists(cand) else exe


def launch_command(minimized=False):
    cmd = f'"{pythonw()}" "{MAIN_PY}"'
    return cmd + (" --minimized" if minimized else "")


# ---- start with Windows --------------------------------------------------------------
def startup_enabled():
    if not IS_WIN:
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, RUN_VALUE)
            return True
    except OSError:
        return False


def set_startup(on):
    if not IS_WIN:
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if on:
                winreg.SetValueEx(k, RUN_VALUE, 0, winreg.REG_SZ, launch_command(minimized=True))
            else:
                try:
                    winreg.DeleteValue(k, RUN_VALUE)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False


# ---- shortcuts -------------------------------------------------------------------------
def _ps(script):
    flags = 0x08000000 if IS_WIN else 0  # CREATE_NO_WINDOW
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                       capture_output=True, text=True, timeout=30, creationflags=flags)
    return r.returncode == 0, (r.stdout + r.stderr).strip()


def _psq(s):
    return "'" + s.replace("'", "''") + "'"


def shortcut_paths():
    start = os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs", APP_NAME + ".lnk")
    ok, out = _ps("[Environment]::GetFolderPath('Desktop')") if IS_WIN else (False, "")
    desk = os.path.join(out.splitlines()[-1] if ok and out else os.path.join(os.path.expanduser("~"), "Desktop"),
                        APP_NAME + ".lnk")
    return start, desk


def create_shortcut(lnk, ico):
    script = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut({_psq(lnk)});"
              f"$s.TargetPath={_psq(pythonw())};$s.Arguments={_psq(chr(34) + MAIN_PY + chr(34))};"
              f"$s.WorkingDirectory={_psq(APP_DIR)};$s.Description={_psq('Fast multi-connection download manager')};"
              + (f"$s.IconLocation={_psq(ico + ',0')};" if ico else "") + "$s.Save()")
    return _ps(script)


def remove_shortcut(lnk):
    try:
        if os.path.exists(lnk):
            os.remove(lnk)
        return True
    except OSError:
        return False


# ---- single instance -------------------------------------------------------------------------
class InstanceServer:
    """The first copy listens on a local port; later copies hand over their request and exit."""

    def __init__(self, on_message):
        self.on_message = on_message
        self.sock = None

    def start(self):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.bind(("127.0.0.1", INSTANCE_PORT))
            s.listen(4)
            self.sock = s
            threading.Thread(target=self._serve, daemon=True).start()
            return True
        except OSError:
            return False

    def _serve(self):
        while True:
            try:
                c, _ = self.sock.accept()
            except OSError:
                return
            with c:
                c.settimeout(2)
                try:
                    data = c.recv(65536).decode("utf-8", "replace").strip()
                except OSError:
                    continue
                if data.startswith("DCRAFT "):
                    self.on_message(data[7:])
                    try:
                        c.sendall(b"ok")
                    except OSError:
                        pass


def hand_over(message):
    """Return True when another copy is running and took the message."""
    try:
        with socket.create_connection(("127.0.0.1", INSTANCE_PORT), timeout=1.5) as c:
            c.sendall(("DCRAFT " + message).encode("utf-8"))
            c.settimeout(2)
            return c.recv(16) == b"ok"
    except OSError:
        return False


# ---- browsers --------------------------------------------------------------------------------
BROWSERS = {
    "chrome": ("Google Chrome", "chrome.exe", r"Google\Chrome\Application\chrome.exe", "chrome://extensions"),
    "edge": ("Microsoft Edge", "msedge.exe", r"Microsoft\Edge\Application\msedge.exe", "edge://extensions"),
    "firefox": ("Mozilla Firefox", "firefox.exe", r"Mozilla Firefox\firefox.exe", "about:debugging#/runtime/this-firefox"),
}


def find_browser(key):
    _name, exe, rel, _page = BROWSERS[key]
    if IS_WIN:
        import winreg
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(hive, r"Software\Microsoft\Windows\CurrentVersion\App Paths\\" + exe) as k:
                    p = winreg.QueryValue(k, None)
                    if p and os.path.exists(p.strip('"')):
                        return p.strip('"')
            except OSError:
                pass
        for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"), os.environ.get("LOCALAPPDATA")):
            if base and os.path.exists(os.path.join(base, rel)):
                return os.path.join(base, rel)
    return None


def open_extensions_page(key):
    exe = find_browser(key)
    if not exe:
        return False
    try:
        subprocess.Popen([exe, BROWSERS[key][3]])
        return True
    except OSError:
        return False


# ---- sound -----------------------------------------------------------------------------------
def play_done_sound():
    if not IS_WIN:
        return
    try:
        import winsound
        winsound.PlaySound("SystemAsterisk", winsound.SND_ALIAS | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
    except Exception:  # noqa: BLE001
        pass
