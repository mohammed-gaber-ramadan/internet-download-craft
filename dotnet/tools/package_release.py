"""Windows x64 release: private runtimes, portable ZIP and per-user setup.
Core app works offline; missing YouTube extractor/FFmpeg prepare on first online use.
Run: python dotnet/tools/package_release.py
Only app/ is modified. Runtime redistribution notices are retained.
"""
from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess
import sys
import zipfile

APP = Path(__file__).resolve().parents[2]
VERSION = "3.3.6"
RELEASE = APP / "releases" / VERSION
WORK = APP / ".build-profile" / "release"
DOTNET = Path(os.environ.get("ProgramW6432", r"C:\Program Files")) / "dotnet"
ENV = dict(os.environ, APPDATA=str(APP / ".build-profile"),
           LOCALAPPDATA=str(APP / ".build-profile"),
           NUGET_PACKAGES=str(APP / ".build-profile" / "packages"))

def clean(path):
    path = path.resolve()
    if not path.is_relative_to(APP.resolve()) or path == APP.resolve():
        raise ValueError("Cleanup must stay inside app/")
    if path.exists():
        shutil.rmtree(path)

def run(args):
    print("Running:", *map(str, args), flush=True)
    subprocess.run(list(map(str, args)), cwd=APP, env=ENV, check=True)

def zip_tree(folder, destination):
    with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for p in sorted(folder.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(folder).as_posix())

def compiler(output, extra):
    csc = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    run([csc, "/nologo", "/target:winexe", "/platform:x64", "/optimize+",
         "/reference:System.Windows.Forms.dll", "/reference:System.Drawing.dll",
         "/reference:System.IO.Compression.dll", "/reference:System.IO.Compression.FileSystem.dll",
         "/reference:Microsoft.CSharp.dll", "/win32manifest:" + str(APP / "packaging/setup.manifest"),
         "/win32icon:" + str(APP / "dotnet/DownloadCraft/Assets/app.ico"), "/out:" + str(output),
         *extra, APP / "packaging/Setup.cs"])

def main():
    if not (APP / "tools/youtube/node.exe").is_file():
        raise SystemExit("tools/youtube/node.exe is missing; run python dotnet/tools/fetch_node.py first")
    WORK.mkdir(parents=True, exist_ok=True)
    RELEASE.mkdir(parents=True, exist_ok=True)
    run([sys.executable, "dotnet/tools/build_native.py"])
    stage = WORK / "payload"
    clean(stage)
    stage.mkdir()
    # App-relative lookup prevents an installed machine runtime from hiding a broken package.
    run([DOTNET / "dotnet.exe", "publish", "dotnet/DownloadCraft", "-c", "Release",
         "--no-restore", "-nologo", "-v", "q", "-p:AppHostDotNetSearch=AppRelative",
         "-p:AppHostRelativeDotNet=runtime", "-p:PublishDir=" + str(stage) + os.sep])
    config = json.loads((stage / "Download Craft.runtimeconfig.json").read_text())
    frameworks = config["runtimeOptions"]["frameworks"]
    versions = {f["name"]: f["version"] for f in frameworks}
    runtime = stage / "runtime"
    runtime.mkdir()
    for name in ["dotnet.exe", "LICENSE.txt", "ThirdPartyNotices.txt"]:
        shutil.copy2(DOTNET / name, runtime / name)
    core_version = versions["Microsoft.NETCore.App"]
    shutil.copytree(DOTNET / "host/fxr" / core_version, runtime / "host/fxr" / core_version)
    for name, version in versions.items():
        shutil.copytree(DOTNET / "shared" / name / version, runtime / "shared" / name / version)
    shutil.copy2(APP / "packaging/README.txt", stage / "README.txt")
    compiler(stage / "Uninstall.exe", ["/define:UNINSTALL"])
    manifest = sorted(p.relative_to(stage).as_posix() for p in stage.rglob("*") if p.is_file())
    (stage / "installed-files.txt").write_text("\n".join(manifest) + "\n", encoding="utf-8")
    payload = WORK / "payload.zip"
    zip_tree(stage, payload)
    setup = RELEASE / f"Download-Craft-{VERSION}-Setup-x64.exe"
    compiler(setup, ["/resource:" + str(payload) + ",payload.zip"])
    portable = WORK / "portable"
    clean(portable)
    shutil.copytree(stage, portable)
    (portable / "Uninstall.exe").unlink()
    (portable / "installed-files.txt").unlink()
    (portable / "portable.flag").write_text("Store the profile in the Data folder next to the application.\n")
    portable_zip = RELEASE / f"Download-Craft-{VERSION}-Portable-x64.zip"
    zip_tree(portable, portable_zip)
    shutil.copy2(APP / "packaging/README.txt", RELEASE / "README.txt")
    files = [setup, portable_zip, RELEASE / "README.txt"]
    (RELEASE / "SHA256SUMS.txt").write_text("".join(
        hashlib.file_digest(p.open("rb"), "sha256").hexdigest() + "  " + p.name + "\n" for p in files))
    (RELEASE / "release.json").write_text(json.dumps({
        "version": VERSION, "platform": "Windows 10/11 x64",
        "runtime": versions, "runtime_lookup": "app-relative only",
        "files": [{"name": p.name, "bytes": p.stat().st_size} for p in files],
        "signed": False,
        "youtube": {"node": "24.20.0 bundled with upstream license", "yt_dlp_ffmpeg": "HTTPS upstream SHA256-verified first-use preparation",
                    "live_verification": "not performed: restricted build network"}}, indent=2))
    print("Release ready:", RELEASE, flush=True)

if __name__ == "__main__":
    main()
