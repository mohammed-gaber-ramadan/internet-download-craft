"""After a download: checksums (MD5 / SHA-1 / SHA-256 / SHA-512) and a virus scan."""
import glob
import hashlib
import os
import re
import shlex
import subprocess
import sys

IS_WIN = sys.platform == "win32"
ALGOS = {32: "md5", 40: "sha1", 64: "sha256", 128: "sha512"}
NAMES = {"md5": "MD5", "sha1": "SHA-1", "sha256": "SHA-256", "sha512": "SHA-512"}
DEFAULT_SCAN_TYPES = "exe msi msix appx zip rar 7z cab iso jar bat cmd ps1 vbs js scr dll com doc docm xls xlsm pdf apk"


def clean_checksum(text):
    """Accepts 'abc...', 'SHA256: abc...', 'abc...  file.zip'; returns (algo, hex) or (None, '')."""
    text = (text or "").strip()
    m = re.search(r"\b([0-9a-fA-F]{128}|[0-9a-fA-F]{64}|[0-9a-fA-F]{40}|[0-9a-fA-F]{32})\b", text)
    if not m:
        return None, ""
    h = m.group(1).lower()
    return ALGOS[len(h)], h


def hash_file(path, algos=("md5", "sha1", "sha256"), progress=None, stop=None):
    hs = {a: hashlib.new(a) for a in algos}
    total = os.path.getsize(path) or 1
    done = 0
    with open(path, "rb") as f:
        while True:
            if stop and stop():
                return None
            chunk = f.read(4 * 1024 * 1024)
            if not chunk:
                break
            for h in hs.values():
                h.update(chunk)
            done += len(chunk)
            if progress:
                progress(done / total)
    return {a: h.hexdigest() for a, h in hs.items()}


# ---- virus scan ------------------------------------------------------------------------------
def find_defender():
    if not IS_WIN:
        return None
    pd = os.environ.get("ProgramData", r"C:\ProgramData")
    plats = sorted(glob.glob(os.path.join(pd, "Microsoft", "Windows Defender", "Platform", "*", "MpCmdRun.exe")))
    if plats:
        return plats[-1]
    p = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Windows Defender", "MpCmdRun.exe")
    return p if os.path.exists(p) else None


def scanner(settings):
    """(program, arguments template, display name) or None."""
    prog = (settings.get("av_program") or "").strip()
    if prog and os.path.exists(prog):
        return prog, settings.get("av_args") or '"[FILE]"', os.path.splitext(os.path.basename(prog))[0]
    d = find_defender()
    if d:
        return d, '-Scan -ScanType 3 -File "[FILE]"', "Microsoft Defender"
    return None


def should_scan(settings, filename):
    if not settings.get("av_enabled", True):
        return False
    types = (settings.get("av_types") or DEFAULT_SCAN_TYPES).lower().replace(",", " ").split()
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    return "*" in types or ext in types


def scan_file(path, settings, timeout=300):
    """Returns (verdict, text). verdict: clean, threat, failed, none (no scanner)."""
    sc = scanner(settings)
    if not sc:
        return "none", "No virus scanner was found"
    prog, args, name = sc
    argv = [prog] + [a.replace("[FILE]", path) for a in shlex.split(args.replace("\\", "\\\\"), posix=True)]
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout,
                           creationflags=0x08000000 if IS_WIN else 0)
    except (OSError, subprocess.TimeoutExpired) as e:
        return "failed", f"{name} could not scan the file ({e})"
    out = (r.stdout or "") + (r.stderr or "")
    if "Defender" in name:
        if r.returncode == 0:
            return "clean", f"{name}: no threats found"
        if r.returncode == 2 or "found" in out.lower() and "threat" in out.lower():
            return "threat", f"{name} found a threat in this file and dealt with it"
        return "failed", f"{name} could not scan the file (code {r.returncode})"
    if r.returncode == 0:
        return "clean", f"{name}: no threats found"
    return "threat", f"{name} reported a problem (code {r.returncode}) - check its report"
