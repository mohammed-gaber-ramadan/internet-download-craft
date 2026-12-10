"""Exercise final shipped artifacts, isolated from the owner's installed application."""
from pathlib import Path
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import zipfile

APP = Path(__file__).resolve().parents[1]
RELEASE = APP / "releases/3.3.6"
SETUP = RELEASE / "Download-Craft-3.3.6-Setup-x64.exe"
ZIP = RELEASE / "Download-Craft-3.3.6-Portable-x64.zip"

def check_payload(folder):
    assert (folder / "Download Craft.dll").read_bytes() == (APP / "dist/native-3.3.6/Download Craft.dll").read_bytes()
    for browser in ("chromium", "firefox"):
        extension = folder / "extension" / browser
        assert json.loads((extension / "manifest.json").read_text())["version"] == "1.5.3"
        for name in ("background.js", "content.js", "mega.js", "popup.js", "popup.html"):
            assert (extension / name).read_text(encoding="utf-8") == (APP / "extension/src" / name).read_text(encoding="utf-8"), name
    assert "LinkedIn:" in (folder / "README.txt").read_text()

def run(args, env, ok=True, timeout=120):
    p = subprocess.run(list(map(str, args)), cwd=APP, env=env, timeout=timeout)
    if (p.returncode == 0) != ok:
        log = Path(env["DOWNLOADCRAFT_SETUP_TEST_ROOT"]) / "setup-error.log"
        raise AssertionError((args, p.returncode, log.read_text() if log.exists() else "No setup error log"))
    return p

def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]

def launch(exe, env, portable=False):
    child = dict(env, DOWNLOADCRAFT_TEST_EXE=str(exe),
                 DOWNLOADCRAFT_TEST_PORTABLE="1" if portable else "0",
                 DOWNLOADCRAFT_TEST_BRIDGE_PORT=str(free_port()),
                 DOWNLOADCRAFT_TEST_INSTANCE_PORT=str(free_port()),
                 DOTNET_ROOT=str(APP / ".build-profile/no-machine-runtime"),
                 DOTNET_MULTILEVEL_LOOKUP="0")
    run([sys.executable, APP / "tests/native_launch_test.py"], child)

def main():
    for line in (RELEASE / "SHA256SUMS.txt").read_text().splitlines():
        digest, filename = line.split("  ", 1)
        with (RELEASE / filename).open("rb") as stream:
            assert hashlib.file_digest(stream, "sha256").hexdigest() == digest
    print("PASS released file checksums", flush=True)
    with tempfile.TemporaryDirectory(prefix="release-test-", dir=APP / ".build-profile") as work:
        base = Path(work)
        env = dict(os.environ, DOWNLOADCRAFT_SETUP_TEST_ROOT=str(base))
        target = base / "Installed app"
        portable = base / "Portable app"
        with zipfile.ZipFile(ZIP) as z:
            assert z.testzip() is None
            names = z.namelist()
            assert "portable.flag" in names
            assert "Download Craft.exe" in names
            assert "extension/chromium/manifest.json" in names
            assert "extension/firefox/manifest.json" in names
            assert "tools/youtube/node.exe" in names and "tools/youtube/NODE-LICENSE.txt" in names
            assert "tools/youtube/yt-dlp.exe" not in names, "Controlled extractor must never ship"
            assert "runtime/LICENSE.txt" in names and "runtime/ThirdPartyNotices.txt" in names
            assert not any(n.startswith(("Data/", ".build-profile/", "shots/", "tests/")) or
                           n.endswith((".pdb", ".py", ".dcpart", "downloads3.json", "history.json")) for n in names)
            z.extractall(portable)
        check_payload(portable)
        print("PASS portable archive integrity, required runtime/extensions/notices and no personal/test files", flush=True)
        old_setup = APP / 'releases/3.3.5/Download-Craft-3.3.5-Setup-x64.exe'
        if old_setup.exists():
            run([old_setup, "--test-install", target], env)
            # Upgrade the actual previous package, retaining a user-owned file and profile.
            (target / 'upgrade-kept.txt').write_text('keep across 3.3.5 -> 3.3.6')
            profile = base / 'profile'
            profile.mkdir(exist_ok=True)
            (profile / 'upgrade-kept.json').write_text('{"keep":true}')
        run([SETUP, "--test-install", target], env)
        check_payload(target)
        if old_setup.exists():
            assert (target / 'upgrade-kept.txt').read_text() == 'keep across 3.3.5 -> 3.3.6'
            assert (base / 'profile/upgrade-kept.json').read_text() == '{"keep":true}'
            assert json.loads((target / 'extension/chromium/manifest.json').read_text())['version'] == '1.5.3'
            assert (target / 'extension/chromium/mega.js').is_file()
            print('PASS actual 3.3.5 -> 3.3.6 in-place upgrade keeps user files/profile and updates extension', flush=True)
        registration = base / "uninstall-registration.txt"
        fields = dict(line.split("=", 1) for line in registration.read_text(encoding="utf-8-sig").splitlines())
        assert fields["InstallLocation"] == str(target)
        assert fields["DisplayVersion"] == "3.3.6"
        assert str(target / "Uninstall.exe") in fields["UninstallString"]
        for folder in ("StartMenu", "Desktop"):
            assert (base / folder / "Download Craft.lnk").is_file()
        print("PASS setup payload, uninstall registration metadata and both shortcuts (workspace-only; OS registry write is sandbox-blocked)", flush=True)
        launch(target / "Download Craft.exe", env)
        launch(portable / "Download Craft.exe", env, portable=True)
        # The host must fail if its PRIVATE runtime is missing, even with .NET installed on the test PC.
        fxr = portable / "runtime/host/fxr"
        fxr.rename(fxr.with_name("fxr-disabled"))
        try:
            no_gui = dict(env, DOTNET_DISABLE_GUI_ERRORS="1")
            run([portable / "Download Craft.exe", "--screenshot", base / "unexpected.png"], no_gui, ok=False, timeout=15)
            assert not (base / "unexpected.png").exists()
        finally:
            fxr.with_name("fxr-disabled").rename(fxr)
        print("PASS app uses only its packaged runtime; missing private runtime cannot fall back to machine .NET", flush=True)
        # A new PC / drive can open the same portable profile; original job paths stay explicit.
        moved = base / "Moved portable"
        portable.rename(moved)
        before = json.loads((moved / "Data/downloads3.json").read_text(encoding="utf-8-sig"))
        assert len(before["Settings"]) > 5
        before["Settings"]["GlobalLimitKb"] = 777
        (moved / "Data/downloads3.json").write_text(json.dumps(before))
        launch(moved / "Download Craft.exe", env, portable=True)
        assert json.loads((moved / "Data/downloads3.json").read_text(encoding="utf-8-sig"))["Settings"]["GlobalLimitKb"] == 777
        print("PASS moved portable folder starts and retains its Data profile", flush=True)
        keep = target / "my-downloaded-file.txt"
        keep.write_text("keep this user file")
        data = target / "Data"
        data.mkdir()
        (data / "keep.json").write_text('{"keep":true}')
        obsolete = target / "old-release-file.txt"
        obsolete.write_text("obsolete")
        manifest = target / "installed-files.txt"
        manifest.write_text(manifest.read_text() + "old-release-file.txt\n")
        run([SETUP, "--test-install", target], env)
        assert not obsolete.exists()
        assert keep.read_text() == "keep this user file" and (data / "keep.json").exists()
        print("PASS upgrade replaces app files, removes manifest-listed leftovers and preserves unrelated files/data", flush=True)
        # Refuse a target without an installation manifest.
        foreign = base / "Unrelated"
        foreign.mkdir()
        (foreign / "keep.txt").write_text("keep")
        run([SETUP, "--extract", foreign], env, ok=False)
        assert (foreign / "keep.txt").read_text() == "keep"
        print("PASS setup refuses a nonempty unrelated directory", flush=True)
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateFileW.restype = wintypes.HANDLE
        kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                      ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        lock = kernel.CreateFileW(str(target / "Download Craft.dll"), 0x80000000, 0, None, 3, 0, None)
        assert lock != wintypes.HANDLE(-1).value
        try:
            run([SETUP, "--extract", target], env, ok=False)
            assert keep.exists()
        finally:
            kernel.CloseHandle(lock)
        print("PASS locked/running app files cause a safe update refusal", flush=True)
        helper = base / "Uninstall-test.exe"
        shutil.copy2(target / "Uninstall.exe", helper)
        original_manifest = manifest.read_text()
        outside = base / "outside.txt"
        outside.write_text("outside")
        manifest.write_text(original_manifest + "../outside.txt\n")
        run([helper, "--test-remove", target], env, ok=False)
        assert outside.read_text() == "outside" and (target / "Download Craft.exe").exists()
        manifest.write_text(original_manifest)
        print("PASS removal rejects a traversal manifest before deleting any package file", flush=True)
        run([helper, "--test-remove", target], env)
        assert not (target / "Download Craft.exe").exists()
        assert keep.exists() and (data / "keep.json").exists()
        assert not (base / "StartMenu/Download Craft.lnk").exists()
        assert not (base / "Desktop/Download Craft.lnk").exists()
        assert not registration.exists(), "Uninstall registration metadata remains"
        print("PASS uninstall removes package files/shortcuts/registration metadata and keeps downloaded files/settings", flush=True)
    print("ALL RELEASE CHECKS PASSED", flush=True)

if __name__ == "__main__":
    main()
