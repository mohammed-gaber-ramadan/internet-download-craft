"""Regression for picture-9: FTP probe failures must exit 1, never crash CoreCLR.

Run after test_net2.py, which builds EngineTest. All servers are local.
"""
from pathlib import Path
import json
import os
import subprocess
import tempfile
import threading
from http.server import ThreadingHTTPServer

import test_net2 as fixtures

APP = Path(fixtures.APP)
EXE = APP / 'dotnet/EngineTest/bin-verified/Release/net11.0-windows/win-x64/EngineTest.exe'
env = dict(os.environ, APPDATA=str(APP / '.build-profile'), LOCALAPPDATA=str(APP / '.build-profile'))


def run(args):
    return subprocess.run([str(EXE), *map(str, args)], cwd=APP, env=env,
                          capture_output=True, text=True, timeout=60)


for args in ([], ['media'], ['ui'], ['ui', 'http://127.0.0.1', 'out', '--net']):
    result = run(args)
    assert result.returncode == 2 and 'Usage:' in result.stderr, result
print('PASS incomplete or invalid arguments show usage and exit 2')


class UnsupportedFtp(fixtures.nt.Ftp):
    def say(self, text):
        super().say('502 Command not implemented' if text.startswith('550 ') else text)


hls, big = fixtures.build_files()
with ThreadingHTTPServer(('127.0.0.1', 0), fixtures.Handler) as web:
    web.daemon_threads = True
    threading.Thread(target=web.serve_forever, daemon=True).start()
    try:
        with tempfile.TemporaryDirectory(prefix='runner-errors-', dir=APP / '.build-profile') as output:
            expected = Path(output) / 'expected.json'
            expected.write_text(json.dumps({'hls': hls, 'big': big}))
            for handler, code in ((fixtures.nt.Ftp, '550'), (UnsupportedFtp, '502')):
                ftp, port = fixtures.nt.serve(handler)
                try:
                    result = run(['media', f'http://127.0.0.1:{web.server_port}',
                                  f'ftp://127.0.0.1:{port}/pub/missing.zip', expected, output])
                    assert result.returncode == 1, (result.returncode, result.stdout, result.stderr)
                    assert 'FAIL EngineTest: System.Net.WebException' in result.stderr, result.stderr
                    assert f'({code})' in result.stderr and 'FtpProbeAsync' in result.stderr, result.stderr
                    assert 'Unhandled exception.' not in result.stderr, result.stderr
                    print(f'PASS FTP {code} probe failure reports diagnostics and exits 1 without a runtime crash')
                finally:
                    ftp.shutdown()
                    ftp.server_close()
    finally:
        web.shutdown()
