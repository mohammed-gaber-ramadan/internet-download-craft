"""Independent crypto fixtures, native download/resume/error tests and shipped extension checks."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

APP = Path(__file__).resolve().parents[2]
profile = APP / '.build-profile'
profile.mkdir(exist_ok=True)
env = dict(os.environ, APPDATA=str(profile), LOCALAPPDATA=str(profile), NUGET_PACKAGES=str(profile/'packages'))

def run(args):
    subprocess.run(list(map(str,args)), cwd=APP,env=env,check=True)

run([sys.executable, 'dotnet/tools/sync_extensions.py'])
run(['node','tests/mega_extension_test.mjs'])
run(['dotnet','build','dotnet/EngineTest','-c','Release','-nologo','-v','q'])
with tempfile.TemporaryDirectory(prefix='mega-check-', dir=profile) as temp:
    base = Path(temp)
    run(['node','tests/mega_fixture.mjs',base/'fixtures'])
    run(['dotnet','dotnet/EngineTest/bin-verified/Release/net11.0-windows/win-x64/EngineTest.dll','mega',base/'fixtures',base/'results'])
    shots = APP / 'shots' / 'mega-quota'
    shots.mkdir(parents=True, exist_ok=True)
    for shot in (base/'results').glob('mega-quota-*.png'):
        shutil.copy2(shot, shots/shot.name)
