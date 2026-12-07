"""Build/publish the native app offline using the installed .NET desktop SDK."""
from pathlib import Path
import os
import subprocess
import sys

APP = Path(__file__).resolve().parents[2]
env = os.environ.copy()
profile = APP / '.build-profile'
profile.mkdir(exist_ok=True)
env.update(APPDATA=str(profile), LOCALAPPDATA=str(profile), NUGET_PACKAGES=str(profile / 'packages'))
if not (APP / 'tools/youtube/node.exe').is_file():
    print('WARNING: tools/youtube/node.exe is missing (it is not stored in git). '
          'The YouTube button needs it; run: python dotnet/tools/fetch_node.py', file=sys.stderr)
subprocess.run([sys.executable, str(APP / 'dotnet/tools/export_text.py')], cwd=APP, env=env, check=True)
subprocess.run([sys.executable, str(APP / 'dotnet/tools/sync_extensions.py')], cwd=APP, env=env, check=True)
subprocess.run(['dotnet', 'build', 'dotnet/DownloadCraft', '-c', 'Release', '-nologo', '-v', 'q'], cwd=APP, env=env, check=True)
subprocess.run(['dotnet', 'publish', 'dotnet/DownloadCraft', '-c', 'Release', '--no-restore', '-nologo', '-v', 'q'], cwd=APP, env=env, check=True)
