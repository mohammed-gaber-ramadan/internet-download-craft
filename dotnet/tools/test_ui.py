"""Exercise native batch/grabber/guide/options controls against a local page."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import shutil
import time
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

APP = Path(__file__).resolve().parents[2]
class Page(BaseHTTPRequestHandler):
    def log_message(self, *args): pass
    def do_GET(self):
        if self.path.startswith('/download.bin'):
            data = b'Z' * (2 * 1024 * 1024)
            start, end = 0, len(data) - 1
            header = self.headers.get('Range')
            if header:
                a, b = header.split('=')[1].split('-')
                start, end = int(a), int(b) if b else end
                self.send_response(206)
                self.send_header('Content-Range', f'bytes {start}-{end}/{len(data)}')
            else:
                self.send_response(200)
            self.send_header('Content-Length', str(end - start + 1))
            self.end_headers()
            try:
                for pos in range(start, end + 1, 16384):
                    self.wfile.write(data[pos:min(end + 1, pos + 16384)])
                    time.sleep(.02)
            except OSError:
                pass
            return
        fixtures = {
            '/subtitles/master.m3u8': b'#EXTM3U\n#EXT-X-MEDIA:TYPE=SUBTITLES,GROUP-ID="subs",NAME="English",LANGUAGE="en",URI="en.m3u8"\n#EXT-X-STREAM-INF:BANDWIDTH=1000000,RESOLUTION=1280x720,SUBTITLES="subs"\nvideo.m3u8\n#EXT-X-STREAM-INF:BANDWIDTH=500000,RESOLUTION=640x360\nvideo.m3u8\n',
            '/subtitles/video.m3u8': b'#EXTM3U\n#EXTINF:10,\nvideo.ts\n#EXT-X-ENDLIST\n',
        }
        if self.path in fixtures:
            data = fixtures[self.path]
            self.send_response(200)
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        data = b'<title>Local samples</title><a href="/range/from-page.zip">File</a><a href="/about.html">About</a><img src="/photo.png">'
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

env = dict(os.environ, APPDATA=str(APP / '.build-profile'), LOCALAPPDATA=str(APP / '.build-profile'), NUGET_PACKAGES=str(APP / '.build-profile/packages'))
subprocess.run(['dotnet', 'build', 'dotnet/EngineTest', '--disable-build-servers', '--configfile', str(APP / 'NuGet.Config'), '-c', 'Release', '-nologo', '-v', 'q'], cwd=APP, env=env, check=True)
server = ThreadingHTTPServer(('127.0.0.1', 0), Page)
threading.Thread(target=server.serve_forever, daemon=True).start()
try:
    with tempfile.TemporaryDirectory(prefix='ui-test-', dir=APP / '.build-profile') as output:
        exe = APP / 'dotnet/EngineTest/bin-verified/Release/net11.0-windows/win-x64/EngineTest.exe'
        result = subprocess.run([str(exe), 'ui', f'http://127.0.0.1:{server.server_port}', output], cwd=APP, env=env, timeout=90)
        if result.returncode == 0:
            shots = APP / 'shots' / 'v3.3' / 'tested'
            shots.mkdir(parents=True, exist_ok=True)
            for artifact in Path(output).glob('*'):
                if artifact.suffix in ('.png', '.html'):
                    shutil.copy2(artifact, shots / artifact.name)
finally:
    server.shutdown()
raise SystemExit(result.returncode)
