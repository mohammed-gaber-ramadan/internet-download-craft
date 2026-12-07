"""Remove a bounded allowlist of generated leftovers, never user profiles/downloads."""
from pathlib import Path
import ctypes
from ctypes import wintypes
import shutil

APP = Path(__file__).resolve().parents[2]
kernel = ctypes.WinDLL("kernel32", use_last_error=True)
kernel.CreateFileW.restype = wintypes.HANDLE
kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                               wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
kernel.CloseHandle.argtypes = [wintypes.HANDLE]

def remove(target):
    if target.is_symlink() or target.is_junction():
        raise ValueError("Cleanup refuses links/junctions")
    target = target.resolve()
    if not target.is_relative_to(APP.resolve()) or target == APP.resolve():
        raise ValueError("Cleanup escaped app/")
    if not target.exists():
        return
    files = list(target.rglob("*")) if target.is_dir() else [target]
    if any(p.is_symlink() or p.is_junction() for p in [target, *files]):
        raise ValueError("Cleanup refuses links/junctions")
    # Preflight all files before removing an obsolete publish. Keep a running preview intact.
    for p in files:
        if p.is_file():
            handle = kernel.CreateFileW(str(p), 0x80000000, 0, None, 3, 0, None)
            if handle == wintypes.HANDLE(-1).value:
                print("Kept (in use):", target.relative_to(APP))
                return
            kernel.CloseHandle(handle)
    if target.is_dir():
        shutil.rmtree(target)
    else:
        target.unlink()
    print("Removed:", target.relative_to(APP))

for filename in ["Download Craft.exe", "Download Craft.dll", "Download Craft.deps.json",
                 "Download Craft.runtimeconfig.json", "startup.log", "extension", "native-3.3"]:
    remove(APP / "dist" / filename)
remove(APP / "finish_native.py")  # obsolete one-time migration patcher
for project in ("DownloadCraft", "EngineTest"):
    for folder in ("bin", "obj"):
        remove(APP / "dotnet" / project / folder)  # active builds use bin-verified/obj-verified
# Scratch copies of release payloads are recreated by package_release.py, not needed by users.
remove(APP / ".build-profile" / "release")
for folder in [APP / "__pycache__", APP / "dotnet/tools/__pycache__", APP / "tests/__pycache__"]:
    remove(folder)
