"""Small helpers shared by the engine and the interface."""
import os
import re
import time
import urllib.parse

CATEGORIES = ["Compressed", "Documents", "Images", "Music", "Programs", "Video", "General"]

CATEGORY_EXT = {
    "Compressed": "zip rar r00 r01 arj gz tgz sit sitx sea ace bz2 7z xz tar lz lzma zst cab iso img dmg",
    "Documents": "doc docx pdf ppt pptx pps ppsx xls xlsx txt rtf odt ods odp epub csv md chm djvu",
    "Images": "jpg jpeg jpe jfif png gif bmp webp tif tiff svg ico heic heif avif psd raw cr2 nef arw dng",
    "Music": "mp3 wav wma mpa ram ra aac aif aiff m4a flac ogg opus mid midi",
    "Programs": "exe msi msix appx apk jar bat cmd deb rpm pkg run bin",
    "Video": "avi mpg mpe mpeg asf wmv mov qt rm rmvb mp4 flv m4v webm ogv mkv ts 3gp vob m2ts m3u8 mpd",
}
_EXT_TO_CAT = {}
for _cat, _exts in CATEGORY_EXT.items():
    for _e in _exts.split():
        _EXT_TO_CAT[_e] = _cat

DOWNLOADABLE_EXT = set(_EXT_TO_CAT)


def ext_of(name):
    base = name.rsplit("/", 1)[-1]
    if "." not in base:
        return ""
    return base.rsplit(".", 1)[-1].lower()


def category_for(name):
    return _EXT_TO_CAT.get(ext_of(name), "General")


def fmt_size(n, unknown="Unknown"):
    if n is None or n < 0:
        return unknown
    if n < 1024:
        return f"{n} Bytes"
    for unit in ("KB", "MB", "GB", "TB"):
        n /= 1024.0
        if n < 1024 or unit == "TB":
            if unit == "KB":
                return f"{n:.2f} KB"
            return f"{n:.3f} {unit}" if n < 100 else f"{n:.2f} {unit}"
    return f"{n:.2f} TB"


def fmt_rate(bps):
    from .i18n import _
    if bps is None or bps <= 0:
        return ""
    if bps < 1024 * 1024:
        return f"{bps / 1024:.2f} {_('KB/sec')}"
    return f"{bps / (1024 * 1024):.3f} {_('MB/sec')}"


def fmt_eta(seconds):
    from .i18n import _
    if seconds is None or seconds < 0 or seconds == float("inf"):
        return ""
    seconds = int(seconds + 0.5)
    if seconds < 60:
        return f"{seconds} {_('sec')}"
    m, s = divmod(seconds, 60)
    if m < 60:
        return f"{m} {_('min')} {s} {_('sec')}"
    h, m = divmod(m, 60)
    if h < 24:
        return f"{h} {_('hr')} {m} {_('min')}"
    d, h = divmod(h, 24)
    return f"{d} {_('day(s)')} {h} {_('hr')}"


def fmt_date(ts):
    if not ts:
        return ""
    return time.strftime("%b %d %I:%M:%S %p", time.localtime(ts))


_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def safe_filename(name):
    name = _BAD.sub("_", name).strip().strip(".")
    return name[:200] or "download"


def filename_from_url(url):
    path = urllib.parse.urlsplit(url).path
    base = urllib.parse.unquote(path.rsplit("/", 1)[-1])
    return safe_filename(base) if base else "index.html"


def filename_from_disposition(value):
    if not value:
        return None
    m = re.search(r"filename\*\s*=\s*([^']*)'[^']*'([^;]+)", value, re.I)
    if m:
        try:
            return safe_filename(urllib.parse.unquote(m.group(2).strip().strip('"'), encoding=m.group(1) or "utf-8"))
        except LookupError:
            return safe_filename(urllib.parse.unquote(m.group(2)))
    m = re.search(r'filename\s*=\s*"([^"]+)"', value, re.I) or re.search(r"filename\s*=\s*([^;]+)", value, re.I)
    if m:
        return safe_filename(m.group(1).strip())
    return None


def unique_path(path, also_taken=()):
    if not os.path.exists(path) and not os.path.exists(path + ".dcpart") and path not in also_taken:
        return path
    root, ext = os.path.splitext(path)
    i = 1
    while True:
        cand = f"{root}_{i}{ext}"
        if not os.path.exists(cand) and not os.path.exists(cand + ".dcpart") and cand not in also_taken:
            return cand
        i += 1


def looks_like_url(text):
    if not text:
        return False
    text = text.strip()
    if "\n" in text or " " in text or len(text) > 4000:
        return False
    return bool(re.match(r"^(https?|ftp)://[^\s/$.?#].[^\s]*$", text, re.I))


def host_of(url):
    try:
        h = urllib.parse.urlsplit(url).hostname or ""
    except ValueError:
        return ""
    return h[4:] if h.startswith("www.") else h


def default_download_root():
    return os.path.join(os.path.expanduser("~"), "Downloads")
