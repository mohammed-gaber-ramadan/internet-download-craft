## Download Craft 3.3.4

Windows 10/11 (64-bit). Both packages include a private .NET runtime — no separate .NET, Python or administrator rights needed.

### Downloads

| File | What it is |
|---|---|
| `Download-Craft-3.3.4-Setup-x64.exe` | Installer for the current Windows user. Detects an older version and offers **Upgrade**, keeping settings and downloads. |
| `Download-Craft-3.3.4-Portable-x64.zip` | Extract everything to a writable folder and open `Download Craft.exe`. Settings stay in the `Data` folder beside it. |
| `README.txt` | First use, browser extension setup and known limits. |
| `SHA256SUMS.txt` | Checksums of the files above. |

### What's new

- YouTube "Download this video" button: pick a video quality (MKV with sound) or MP3 audio; works from the page address even when no stream was captured.
- First-use YouTube setup shows progress; Cancel and Try again during lookup; closing the menu cancels it (browser extension 1.5.1 — reload it and refresh YouTube after upgrading).
- Timeouts for stalled connections, and cancelling a YouTube job cleans up only its own temporary files.

See [CHANGELOG.md](https://github.com/OWNER/REPO/blob/main/CHANGELOG.md) for earlier releases.

### Known limits

- The packages are **not code-signed**, so Windows SmartScreen may warn on first run ("More info" → "Run anyway").
- The first YouTube download fetches yt-dlp and FFmpeg from their official GitHub releases (HTTPS, SHA-256 verified); this needs internet access and can take a few minutes.
- Live/upcoming, DRM-protected and private videos are not downloaded. MEGA folders and password-protected links are not supported.
- The browser extensions are manual installs (not in the Chrome/Firefox stores): Tasks → Browser integration shows how.

### SHA-256

```
b79bdf8f852db2f912505945fb1e47f714604ec02ecf931bfca516f95ab29fe5  Download-Craft-3.3.4-Setup-x64.exe
3700ac7c9f976527932345e6334c6a86b1bff8776f03e3bae0fd3d8f2c593f0f  Download-Craft-3.3.4-Portable-x64.zip
97cdd78f78f8af0b779fa68fbbd0ae5b14faf3b2b13fa788fb642f64fc432ff6  README.txt
```
