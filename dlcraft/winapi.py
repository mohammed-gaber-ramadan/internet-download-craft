"""Windows-specific helpers (all optional: every function fails quietly elsewhere)."""
import ctypes
import os
import subprocess
import sys

from . import pngenc

IS_WIN = sys.platform == "win32"


def enable_dpi_awareness():
    if not IS_WIN:
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:  # noqa: BLE001
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:  # noqa: BLE001
            pass


def set_app_id(app_id="DownloadCraft.App"):
    if IS_WIN:
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
        except Exception:  # noqa: BLE001
            pass


if IS_WIN:
    from ctypes import wintypes

    _u32 = ctypes.windll.user32
    _g32 = ctypes.windll.gdi32
    _u32.GetDC.restype = wintypes.HDC
    _u32.GetDC.argtypes = [wintypes.HWND]
    _u32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    _u32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    _u32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
    _u32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                  ctypes.c_int, wintypes.UINT]
    _u32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    _u32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
    _u32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    _u32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    _g32.CreateCompatibleDC.restype = wintypes.HDC
    _g32.CreateCompatibleDC.argtypes = [wintypes.HDC]
    _g32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
    _g32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
    _g32.SelectObject.restype = wintypes.HGDIOBJ
    _g32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    _g32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    _g32.DeleteDC.argtypes = [wintypes.HDC]
    _g32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT, ctypes.c_void_p,
                               ctypes.c_void_p, wintypes.UINT]

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long),
                    ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                    ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", ctypes.c_long),
                    ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", wintypes.DWORD),
                    ("biClrImportant", wintypes.DWORD)]


def window_handle(tk_root):
    try:
        return int(tk_root.wm_frame(), 16)
    except Exception:  # noqa: BLE001
        return 0


def make_no_activate(hwnd):
    """Keep a window from taking focus and put it under other windows (used for --screenshot)."""
    if not IS_WIN or not hwnd:
        return
    GWL_EXSTYLE = -20
    WS_EX_NOACTIVATE = 0x08000000
    style = _u32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    _u32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE)


def send_to_bottom(hwnd):
    if not IS_WIN or not hwnd:
        return
    HWND_BOTTOM = 1
    _u32.SetWindowPos(hwnd, HWND_BOTTOM, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)


def bring_to_front(hwnd):
    """Put a window in front and give it the keyboard, even when another program (the browser)
    is in front: Windows only allows that while sharing input with the front program's thread."""
    if not IS_WIN or not hwnd:
        return False
    try:
        u = _u32
        u.GetForegroundWindow.restype = wintypes.HWND
        u.GetWindowThreadProcessId.restype = wintypes.DWORD
        u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.c_void_p]
        u.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
        u.SetForegroundWindow.argtypes = [wintypes.HWND]
        u.BringWindowToTop.argtypes = [wintypes.HWND]
        u.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        fg = u.GetForegroundWindow()
        mine = ctypes.windll.kernel32.GetCurrentThreadId()
        theirs = u.GetWindowThreadProcessId(fg, None) if fg else 0
        attached = bool(theirs and theirs != mine and u.AttachThreadInput(mine, theirs, True))
        u.ShowWindow(hwnd, 5)  # SW_SHOW
        u.BringWindowToTop(hwnd)
        ok = bool(u.SetForegroundWindow(hwnd))
        if attached:
            u.AttachThreadInput(mine, theirs, False)
        return ok
    except Exception:  # noqa: BLE001
        return False


def set_window_icon(hwnd, ico_path):
    """Give a window (title bar, Alt+Tab and taskbar button) the icons from an .ico file."""
    if not IS_WIN or not hwnd or not ico_path:
        return False
    u = _u32
    u.LoadImageW.restype = wintypes.HANDLE
    u.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int,
                             wintypes.UINT]
    u.SendMessageW.restype = ctypes.c_ssize_t
    u.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    ok = False
    for which, metric in ((0, 49), (1, 11)):  # ICON_SMALL / SM_CXSMICON, ICON_BIG / SM_CXICON
        px = u.GetSystemMetrics(metric)
        h = u.LoadImageW(None, ico_path, 1, px, px, 0x10)  # IMAGE_ICON, LR_LOADFROMFILE
        if h:
            u.SendMessageW(hwnd, 0x0080, which, h)  # WM_SETICON
            ok = True
    return ok


def get_window_icon(hwnd, big=True):
    if not IS_WIN or not hwnd:
        return 0
    _u32.SendMessageW.restype = ctypes.c_ssize_t
    _u32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    return _u32.SendMessageW(hwnd, 0x007F, 1 if big else 0, 0)  # WM_GETICON


def capture_window_png(hwnd, path):
    """Render the window (even if covered) with PrintWindow and save it as PNG."""
    if not IS_WIN or not hwnd:
        return False
    rect = wintypes.RECT()
    _u32.GetWindowRect(hwnd, ctypes.byref(rect))
    # visible frame bounds (without the invisible resize border)
    frame = wintypes.RECT()
    try:
        ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(hwnd), 9, ctypes.byref(frame), ctypes.sizeof(frame))
    except Exception:  # noqa: BLE001
        frame = rect
    w, h = rect.right - rect.left, rect.bottom - rect.top
    if w <= 0 or h <= 0:
        return False
    sdc = _u32.GetDC(None)
    mdc = _g32.CreateCompatibleDC(sdc)
    bmp = _g32.CreateCompatibleBitmap(sdc, w, h)
    old = _g32.SelectObject(mdc, bmp)
    ok = _u32.PrintWindow(hwnd, mdc, 2)  # PW_RENDERFULLCONTENT
    bih = BITMAPINFOHEADER()
    bih.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bih.biWidth, bih.biHeight, bih.biPlanes, bih.biBitCount = w, -h, 1, 32
    buf = ctypes.create_string_buffer(w * h * 4)
    _g32.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bih), 0)
    _g32.SelectObject(mdc, old)
    _g32.DeleteObject(bmp)
    _g32.DeleteDC(mdc)
    _u32.ReleaseDC(None, sdc)
    if not ok:
        return False
    x0 = max(0, frame.left - rect.left)
    y0 = max(0, frame.top - rect.top)
    x1 = min(w, x0 + (frame.right - frame.left)) if frame.right > frame.left else w
    y1 = min(h, y0 + (frame.bottom - frame.top)) if frame.bottom > frame.top else h
    raw = buf.raw
    out = bytearray()
    for y in range(y0, y1):
        row = raw[(y * w + x0) * 4:(y * w + x1) * 4]
        px = bytearray(len(row) // 4 * 3)
        px[0::3] = row[2::4]
        px[1::3] = row[1::4]
        px[2::3] = row[0::4]
        out += px
    data = pngenc.encode(x1 - x0, y1 - y0, out, 3)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return True


def open_path(path):
    try:
        if IS_WIN:
            os.startfile(path)  # noqa: S606
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
        return True
    except OSError:
        return False


def open_with(path):
    if IS_WIN:
        subprocess.Popen(["rundll32.exe", "shell32.dll,OpenAs_RunDLL", path])
    else:
        open_path(path)


def show_in_folder(path):
    if IS_WIN and os.path.exists(path):
        subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
    else:
        open_path(os.path.dirname(path) if not os.path.isdir(path) else path)


def shutdown_computer():
    if IS_WIN:
        subprocess.Popen(["shutdown", "/s", "/t", "60", "/c", "Downloads finished. The computer will turn off in 60 seconds."])
