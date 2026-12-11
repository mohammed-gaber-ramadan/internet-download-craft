"""Controlled regression checks. Optional --packaged tests the exact released DLL and running EXE.
The helper EXEs are fixtures, not real yt-dlp/FFmpeg; no live YouTube test is claimed.
"""
from pathlib import Path
import json, os, shutil, socket, subprocess, sys, tempfile, time, urllib.request, zipfile

APP = Path(__file__).resolve().parents[2]
PROFILE = APP / '.build-profile'
ENV = dict(os.environ, APPDATA=str(PROFILE), LOCALAPPDATA=str(PROFILE), NUGET_PACKAGES=str(PROFILE/'packages'))

def run(args, **kw):
    subprocess.run(list(map(str,args)), cwd=APP, env=kw.pop('env',ENV), check=True, **kw)

def port():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0)); return s.getsockname()[1]

def main():
    PROFILE.mkdir(exist_ok=True)
    run([sys.executable,'dotnet/tools/sync_extensions.py'])
    run(['node','tests/youtube_extension_test.mjs'])
    run(['node','tests/sites_extension_test.mjs'])
    run(['dotnet','build','dotnet/EngineTest','-c','Release','-nologo','-v','q'])
    with tempfile.TemporaryDirectory(prefix='youtube-check-',dir=PROFILE) as tmp:
        base=Path(tmp); host=base/'host'; host.mkdir()
        old=APP/'releases/3.3.3/Download-Craft-3.3.3-Portable-x64.zip'
        if old.exists():
            with zipfile.ZipFile(old) as z:(base/'old-content.js').write_bytes(z.read('extension/chromium/content.js'))
            run(['node','tests/youtube_extension_test.mjs'],env=dict(ENV,YOUTUBE_OLD_CONTENT=str(base/'old-content.js')))
        engine=APP/'dotnet/EngineTest/bin-verified/Release/net11.0-windows/win-x64'
        for p in engine.iterdir():
            if p.is_file():shutil.copy2(p,host/p.name)
        packaged='--packaged' in sys.argv
        package=base/'portable'
        if packaged:
            with zipfile.ZipFile(APP/'releases/3.4.0/Download-Craft-3.4.0-Portable-x64.zip') as z:z.extractall(package)
            shutil.copy2(package/'Download Craft.dll',host/'Download Craft.dll')
            for b in ['chromium','firefox']:
                for n in ['background.js','content.js','manifest.json']:
                    assert (package/'extension'/b/n).read_bytes()==(APP/'extension'/b/n).read_bytes(), 'Rebuild package after extension edits'
            # Keep the source-comparison helper outside the distributed package.
            shutil.copytree(APP/'extension/src',base/'extension-source')
        tools=host/'tools/youtube';tools.mkdir(parents=True)
        shutil.copy2(APP/'tools/youtube/node.exe',tools/'node.exe')
        csc=Path(os.environ.get('WINDIR',r'C:\Windows'))/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
        run([csc,'/nologo','/target:exe','/out:'+str(tools/'yt-dlp.exe'),APP/'tests/YoutubeToolFixture.cs'])
        for n in ['ffmpeg.exe','ffprobe.exe']:shutil.copy2(tools/'yt-dlp.exe',tools/n)
        dotnet=package/'runtime/dotnet.exe' if packaged else 'dotnet'
        run([dotnet,host/'EngineTest.dll','youtube','fixture',base/'results'])
        if packaged:
            for p in tools.iterdir():
                if p.is_file():shutil.copy2(p,package/'tools/youtube'/p.name)
            data=base/'data'; data.mkdir()
            state={'Settings':{'SaveRoot':str(base/'downloads'),'CategoryFolders':False,'ShowProgressDialog':False,
                               'ShowCompleteDialog':False,'MonitorClipboard':False,'AvEnabled':False,'MinimizeToTray':False},'Items':[]}
            (data/'downloads3.json').write_text(json.dumps(state))
            bp=port(); ip=port()
            env=dict(ENV,DOWNLOADCRAFT_DATA_DIR=str(data),DOWNLOADCRAFT_TEST_BRIDGE_PORT=str(bp),
                     DOWNLOADCRAFT_TEST_INSTANCE_PORT=str(ip),YOUTUBE_TEST_BRIDGE=f'http://127.0.0.1:{bp}')
            # The JS harness loads the exact shipped scripts, including source consistency checks.
            shutil.copytree(base/'extension-source',package/'extension/src')
            env['YOUTUBE_TEST_EXTENSION']=str(package/'extension')
            proc=subprocess.Popen([str(package/'Download Craft.exe'),'--minimized'],cwd=package,env=env)
            try:
                ready=False
                for _ in range(100):
                    try:
                        with urllib.request.urlopen(env['YOUTUBE_TEST_BRIDGE']+'/ping',timeout=1) as r:
                            info=json.load(r); ready=info.get('youtubeFormats') and info['version']=='3.4.0'
                        if ready:break
                    except OSError:time.sleep(.1)
                assert ready,'Packaged bridge did not start'
                run(['node','tests/youtube_extension_test.mjs'],env=env)
                for _ in range(100):
                    saved=json.loads((data/'downloads3.json').read_text())['Items']
                    if len(saved)==3 and all(i['Status']=='Complete' for i in saved):break
                    time.sleep(.1)
                assert len(saved)==3 and all(i['Status']=='Complete' for i in saved),saved
                assert [i['Url'] for i in saved].count('https://www.youtube.com/watch?v=tj0oa1_WvNM')==2
                assert saved[-1]['Url']=='https://www.youtube.com/watch?v=BaW_jenozKc'
                assert {i['Youtube']['Extension'] for i in saved}=={'mkv','mp3'}
                assert not list((base/'downloads').glob('.dcyoutube-*'))
                print('PASS packaged EXE: shipped button -> actual loopback bridge -> extractor fixtures -> video/MP3 complete, Mix single item and temp cleanup',flush=True)
            finally:
                proc.terminate();proc.wait(timeout=10)
    print('ALL YOUTUBE CONTROLLED CHECKS PASSED (live YouTube/extractor/FFmpeg unverified)',flush=True)

if __name__=='__main__':main()
