"""Verify published native launch, browser bridge and single-instance handoff together."""
from pathlib import Path
import ctypes
from ctypes import wintypes
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))
from main import NATIVE_EXE as DEFAULT_EXE
NATIVE_EXE = Path(os.environ.get('DOWNLOADCRAFT_TEST_EXE', str(DEFAULT_EXE)))
LAUNCH = [str(NATIVE_EXE)] if 'DOWNLOADCRAFT_TEST_EXE' in os.environ else [sys.executable, str(APP / 'main.py')]
PORTABLE = os.environ.get('DOWNLOADCRAFT_TEST_PORTABLE') == '1'
BRIDGE_PORT = int(os.environ.get('DOWNLOADCRAFT_TEST_BRIDGE_PORT', '47614'))
user = ctypes.WinDLL('user32', use_last_error=True)
kernel = ctypes.WinDLL('kernel32', use_last_error=True)
kernel.OpenProcess.restype = wintypes.HANDLE
kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
kernel.CloseHandle.argtypes = [wintypes.HANDLE]
callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user.IsIconic.argtypes = [wintypes.HWND]
user.IsWindowVisible.argtypes = [wintypes.HWND]

def ping():
    # The extension protocol must stay on 47614; handoff must not occupy it.
    request = urllib.request.Request(f'http://127.0.0.1:{BRIDGE_PORT}/ping', headers={
        'Origin': 'chrome-extension://native-launch-test',
        'User-Agent': 'Chrome/NativeLaunchTest',
    })
    with urllib.request.urlopen(request, timeout=3) as response:
        assert response.status == 200, response.status
        payload = json.load(response)
        assert payload['ok'] and payload['app'] == 'Download Craft', payload

with tempfile.TemporaryDirectory(prefix='native-launch-', dir=APP / '.build-profile') as profile:
    data = NATIVE_EXE.parent / 'Data' if PORTABLE else Path(profile) / 'DownloadCraft'
    data.mkdir(exist_ok=True)
    state_path = data / 'downloads3.json'
    state = json.loads(state_path.read_text(encoding='utf-8-sig')) if state_path.exists() else {'Settings': {}, 'Items': []}
    state['Settings'].update(ImportedClassic=True, MonitorClipboard=False, MinimizeToTray=False)
    state_path.write_text(json.dumps(state))
    env = dict(os.environ, APPDATA=profile)
    if PORTABLE:
        env.pop('DOWNLOADCRAFT_DATA_DIR', None)
    else:
        env['DOWNLOADCRAFT_DATA_DIR'] = str(data)
    process = subprocess.Popen(LAUNCH, cwd=APP, env=env)
    found = []

    @callback_type
    def visit(hwnd, _):
        title = ctypes.create_unicode_buffer(512)
        user.GetWindowTextW(hwnd, title, 512)
        if title.value != 'Download Craft':
            return True
        pid = wintypes.DWORD()
        user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        handle = kernel.OpenProcess(0x1000, False, pid.value)
        if handle:
            path = ctypes.create_unicode_buffer(32768)
            size = wintypes.DWORD(len(path))
            if kernel.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size)) and Path(path.value).resolve() == NATIVE_EXE.resolve():
                found.append((hwnd, pid.value, path.value))
            kernel.CloseHandle(handle)
        return True

    try:
        deadline = time.monotonic() + 15
        while not found and time.monotonic() < deadline and process.poll() is None:
            user.EnumWindows(visit, 0)
            time.sleep(.1)
        assert found, f'Normal launch did not open the published native window (launcher exit={process.poll()})'
        print('PASS normal launch: native .NET window, PID', found[0][1], found[0][2])
        hwnd, pid, _ = found[0]
        ping()
        print(f'PASS browser extension GET 127.0.0.1:{BRIDGE_PORT}/ping returns HTTP 200')
        user.PostMessageW(hwnd, 0x0112, 0xF020, 0)  # WM_SYSCOMMAND / SC_MINIMIZE
        deadline = time.monotonic() + 5
        while not user.IsIconic(hwnd) and time.monotonic() < deadline:
            time.sleep(.05)
        assert user.IsIconic(hwnd), 'First window did not minimize before handoff'
        second = subprocess.Popen(LAUNCH, cwd=APP, env=env)
        try:
            assert second.wait(timeout=10) == 0, 'Second launch did not exit after handoff'
        finally:
            if second.poll() is None:
                # Close any unexpected duplicate through its normal window-close path.
                found.clear()
                user.EnumWindows(visit, 0)
                for other_hwnd, other_pid, _ in found:
                    if other_pid != pid:
                        user.PostMessageW(other_hwnd, 0x0010, 0, 0)
                second.wait(timeout=15)
        deadline = time.monotonic() + 5
        while user.IsIconic(hwnd) and time.monotonic() < deadline:
            time.sleep(.05)
        found.clear()
        user.EnumWindows(visit, 0)
        assert [(h, p) for h, p, _ in found] == [(hwnd, pid)], f'Duplicate or replaced window: {found}'
        assert user.IsWindowVisible(hwnd) and not user.IsIconic(hwnd), 'Handoff did not restore the existing window'
        assert process.poll() is None, 'Original app exited during handoff'
        ping()
        print('PASS second launch exits successfully, restores the same HWND/PID, and keeps the browser bridge running')
        user.PostMessageW(found[0][0], 0x0010, 0, 0)
        assert process.wait(timeout=15) == 0, 'Native app did not close cleanly'
        saved = json.loads((data / 'downloads3.json').read_text(encoding='utf-8-sig'))
        assert len(saved['Settings']) > 5, 'Native state was not saved in the isolated test profile'
        if PORTABLE:
            assert not (Path(profile) / 'DownloadCraft').exists(), 'Portable wrote a roaming profile'
            assert data == NATIVE_EXE.parent / 'Data'
            print('PASS portable saves next to the EXE and leaves the roaming profile untouched')
        print('PASS native close saves state and exits cleanly')
    finally:
        if process.poll() is None:
            for hwnd, _, _ in found:
                user.PostMessageW(hwnd, 0x0010, 0, 0)
            process.wait(timeout=15)
