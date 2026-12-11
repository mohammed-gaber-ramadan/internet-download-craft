"""Craft Anything entry point for the sole active C# product. --classic is a retiring reference."""
from pathlib import Path
import os
import subprocess
import sys

APP = Path(__file__).resolve().parent
NATIVE_EXE = APP / 'dist' / 'native-3.4.1' / 'Download Craft.exe'

def main(argv):
    if '--classic' in argv:
        return subprocess.call([sys.executable, str(APP / 'classic_main.py')] + [a for a in argv if a != '--classic'], cwd=APP)
    exe = NATIVE_EXE
    if not exe.is_file():
        print('Build the native app first: python dotnet/tools/build_native.py', file=sys.stderr)
        return 1
    return subprocess.call([str(exe)] + argv, cwd=APP)

if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
