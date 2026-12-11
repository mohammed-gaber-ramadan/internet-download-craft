"""Run the built .NET Download Craft.exe with arguments (the exe name has a space in it).

    python dotnet/tools/run_exe.py [--publish] -- <arguments for the exe>
"""
import os
import subprocess
import sys

APP = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
args = sys.argv[1:]
publish = "--publish" in args
if "--" in args:
    args = args[args.index("--") + 1:]
base = os.path.join(APP, "dotnet", "DownloadCraft", "bin-verified", "Release", "net11.0-windows", "win-x64")
def newest_publish():
    """The most recent dist/native-X.Y.Z folder (older ones are removed after each release)."""
    dist = os.path.join(APP, "dist")
    found = [d for d in os.listdir(dist) if d.startswith("native-")] if os.path.isdir(dist) else []
    if not found:
        sys.exit("No published build in dist/: run python dotnet/tools/build_native.py first")
    newest = max(found, key=lambda d: tuple(int(p) for p in d[len("native-"):].split(".") if p.isdigit()))
    return os.path.join(dist, newest, "Download Craft.exe")


exe = newest_publish() if publish else os.path.join(base, "Download Craft.exe")
args = [os.path.abspath(a) if a.endswith(".png") else a for a in args]
r = subprocess.run([exe] + args, timeout=180)
print("exit", r.returncode)
sys.exit(r.returncode)
