# Download Craft

A fast, multi-connection download manager for Windows 10/11 (x64), written in C# / WinForms on .NET 11.

[![Download for Windows x64](docs/download-windows.svg)](https://github.com/mohammed-gaber-ramadan/internet-download-craft/releases/latest)

## Screenshots

![Download Craft in light mode showing download categories and the queue](docs/screenshot.png)

| Dark mode | Download progress |
| --- | --- |
| [![Download Craft’s download queue in dark mode](docs/screenshots/download-queue-dark.png)](docs/screenshots/download-queue-dark.png) | [![Download status showing transfer speed, time remaining, and connection details](docs/screenshots/download-progress.png)](docs/screenshots/download-progress.png) |

Screenshots show sample downloads.

## Features

- **Fast downloads** — up to 32 connections per file with dynamic splitting and connection reuse; pause, resume and refresh expired links.
- **Organised** — categories (Compressed, Documents, Images, Music, Programs, Video), queues, scheduler, speed limiter, download history.
- **Browser integration** — optional Chromium (Chrome/Edge) and Firefox extensions catch downloads, add "Download with Download Craft" to links and show a "Download this video" button.
- **LinkedIn videos** — automatically detects played clips, including short videos and extensionless media links. Click **Download this video** to send a detected clip to the app (extension 1.6.0 recognises LinkedIn's real video addresses; qualities such as MP4 720p/360p are listed best first). Reload the browser extension and refresh LinkedIn after updating; keep Download Craft open. When several clips are buffered, select one from the menu. Protected videos are not supported.
- **Videos from popular sites** — the same "Download this video" button lists qualities (MP4 with sound) or MP3 on Instagram, Facebook, X (Twitter), TikTok, Vimeo, Reddit, Dailymotion, Twitch, SoundCloud, Pinterest, Tumblr, Bilibili, Streamable, Rumble, Bluesky, Kick, VK, OK.ru, Imgur, 9GAG, Odysee, Mixcloud, Bandcamp, TED, Loom and RedGifs (extension 1.6.1). In feeds it picks the clicked post; your sign-in for that site only is passed along so signed-in-only videos work. Private, DRM and live videos are not downloaded.
- **Video & media** — HLS/DASH streams over many connections with quality/audio choice, HLS WebVTT subtitles, YouTube single-video download (MKV or MP3).
- **More sources** — FTP, MEGA public file links (decrypted and verified locally), site grabber, batch downloads, clipboard catching.
- **Networks & safety** — proxies (HTTP/SOCKS5 with encrypted password), checksum checks, antivirus scan of finished files, synchronization queue.
- **Comfort** — tray icon, floating speed window, notifications, light/dark theme, English and Arabic (right-to-left) interface with a built-in guide (F1).

## Download

Get the installer or the portable ZIP from the **[latest Windows release](https://github.com/mohammed-gaber-ramadan/internet-download-craft/releases/latest)**. Both include a private .NET runtime, so nothing else needs to be installed. See [CHANGELOG.md](CHANGELOG.md) for what changed.

## Build from source

Requirements: Windows 10/11 x64, the .NET 11 SDK (Windows Desktop), Python 3.12+.

```
python dotnet/tools/fetch_node.py      # once: downloads and verifies the bundled Node.js (YouTube feature)
python dotnet/tools/build_native.py    # build and publish to dist/native-3.4.1
python main.py                         # start the app
python dotnet/tools/package_release.py # optional: build the Setup EXE and Portable ZIP
```

---

## Release 3.4.1 details

The active product is the native C# Windows application. Its approved appearance is unchanged.

Ready-to-share Windows 10/11 x64 packages are built into [releases/3.4.1](releases/3.4.1/). The EXE and ZIP are intended as GitHub Release assets and are not stored in git. Release notes are in [docs/release-notes-3.4.1.md](docs/release-notes-3.4.1.md); [publishing instructions](docs/PUBLISHING.md) record the remaining GitHub connection step.

- **Download-Craft-3.4.1-Setup-x64.exe** — installs for the current user, offers shortcuts and registers uninstall in Windows Settings.
- **Download-Craft-3.4.1-Portable-x64.zip** — extract everything to a writable folder and open Download Craft.exe. Settings/history stay in Data beside the program.
- **README.txt** — first use, privacy when sharing, browser/video setup and known limits.
- **SHA256SUMS.txt** — checksums for the original distribution files.

Both packages include a private .NET Windows Desktop runtime and original runtime notices. No Python, separate .NET installation or administrator rights are needed. Packages are unsigned. Share the original packages; a used portable Data folder can contain private URLs, cookies and credentials. Downloads use Windows Downloads by default; saved job paths remain tied to their original locations after moving a portable folder.

The browser extensions are optional manual installs and are not published in browser stores. No controlled appearance/speed comparison with the named commercial manager has been performed.

YouTube: reload extension **1.6.0**, refresh the YouTube tab and keep the desktop app open. Click the existing **Download this video** player button and choose a video quality (MKV with sound) or **MP3 audio**. First use shows tool setup and download progress. Cancel or Try again is available during lookup; closing the menu cancels it so the next click starts afresh. Connection stalls return a retry message. The current video's URL is read afresh; Mix/playlist parameters are removed. This action always queues one video. No link copying is needed. Live/upcoming, DRM, private and other access-restricted videos are not bypassed.

Node.js 24.20.0 and its full upstream license are bundled under tools/youtube. On the first YouTube lookup, the app automatically obtains the official yt-dlp Windows executable (including its EJS scripts) and FFmpeg/FFprobe from the upstream yt-dlp GitHub releases, verifies SHA256 manifests and caches them in the profile's tools/youtube folder. This first setup requires HTTPS access to GitHub and may take several minutes. The packages therefore **are not offline-complete for YouTube** in this restricted build environment. Future cached-extractor updates require replacing tools or a new release. Generic HLS/DASH processing retains its existing optional FFmpeg configuration.

Cancel in the download status window stops the YouTube extractor and FFmpeg child process, removes only that job's temporary directory, and keeps completed files. A paused/retried YouTube job starts again from the page URL. See VERIFICATION.md for the distinction between fixture checks and outstanding live YouTube/FFmpeg checks.

MEGA public file links now download in the native engine with decryption, integrity verification and resume. After upgrading, **reload Download Craft Integration (1.6.1) at chrome://extensions, refresh the MEGA tab and keep the app running**. If the old extension points to a separate folder, load the new installed app's extension/chromium folder instead (Tasks > Browser integration shows it). Enable Catch downloads and use minimum size 0 for MEGA button interception. No extension yet? Follow [the release instructions](releases/3.4.1/README.txt). Add URL accepts a complete MEGA file link including its # key without an extension. Other blob/data downloads, MEGA folders and password-protected links remain unsupported.

The installer detects the existing installation, shows Upgrade and preserves its location, user files and profile. Exit the app from its tray or Tasks menu before upgrading.

## Developer commands

Follow the [development workflow](AGENTS.md) before starting a change and when reporting its results. The [governance workflow](docs/GOVERNANCE-WORKFLOW.md) covers approvals, test copies, releases, clean-up and publishing.

- Build/publish preview: `python dotnet/tools/build_native.py`
- Start preview: `python main.py` (dist/native-3.4.1)
- Build distributions offline: `python dotnet/tools/package_release.py`
- Test MEGA engine and browser handoff: `python dotnet/tools/test_mega.py`
- Test YouTube button and native controlled fixtures: `python dotnet/tools/test_youtube.py --packaged`
- Test final distributions: `python tests/release_test.py`
- Clean known generated leftovers: `python dotnet/tools/clean_release.py`

The package builder copies the exact .NET runtime versions required by the published runtimeconfig from the installed SDK's shared runtime folders. It configures the apphost to look only in the bundled runtime folder; it does not modify system-wide .NET. Setup uses the .NET Framework compiler included with Windows and embeds a clean, manifest-listed payload.

Source/test tooling and retained classic migration sources are excluded from releases. Existing legacy streaming jobs and their data must be retained until completed or re-added; see MIGRATION_GAPS.md. See VERIFICATION.md for the actual checked scope.

MEGA transfer quota: Download Craft pauses all connections and keeps saved progress when MEGA reports a quota limit. This service limit cannot be bypassed by the app. Wait until MEGA allows transfers again, then choose Resume; a reset time is not guessed.
