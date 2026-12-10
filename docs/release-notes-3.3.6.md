# Download Craft 3.3.6 - LinkedIn video download fix

Windows 10/11 x64. The installer and portable ZIP include a private .NET runtime; no separate .NET or Python installation is needed.

## What's fixed

- LinkedIn videos are found again. Extension 1.5.2 did not recognise the addresses LinkedIn actually uses for its videos, so the **Download this video** button answered "No downloadable video found yet". Feed, post-page and promoted videos are now detected, including videos LinkedIn streams without announcing a size.
- When a LinkedIn player offers several qualities, the menu lists them best first (for example **MP4 file 720p**, **360p**). In a feed with several loaded videos, the clicked post's video is picked automatically when it can be matched.
- Chromium and Firefox integration updated to **1.5.3**. The desktop download engine is unchanged from 3.3.5.

Existing features include YouTube quality selection (MKV with sound) or MP3 audio, and MEGA public-file downloading with integrity checking, resume and quota explanations.

## Downloads

| File | Use |
|---|---|
| `Download-Craft-3.3.6-Setup-x64.exe` | Install for the current Windows user, or upgrade while keeping settings and downloads. Exit Download Craft from its tray or Tasks menu first. |
| `Download-Craft-3.3.6-Portable-x64.zip` | Extract everything to a writable folder and open `Download Craft.exe`. Settings stay in the adjacent `Data` folder. |
| `README.txt` | Installation, browser integration and first-use instructions. |
| `SHA256SUMS.txt` | Verify the installer, portable ZIP and README. |
| `release.json` | Package sizes, runtime versions and verification limits. |

## After upgrading

1. Keep the desktop app open.
2. Reload **Download Craft Integration** in the browser; it must show **1.5.3**. If the extension was loaded from an older app folder (or a test copy), remove it and load this release's `extension/chromium` folder instead. Tasks > Browser integration shows the location. Firefox uses `extension/firefox`.
3. Refresh the LinkedIn tab, play a video for a few seconds and click **Download this video** over its player.

## Known limits

- Packages are unsigned and may trigger a Windows publisher/SmartScreen notice.
- Extensions require manual installation/reload and are not published in browser stores. Firefox temporary add-ons are removed when the browser restarts.
- DRM/protected content is unsupported.
- LinkedIn downloading was confirmed by the owner on the live site; automated checks use controlled fixtures with LinkedIn's real address format.
- First YouTube use downloads yt-dlp and FFmpeg/FFprobe from upstream GitHub releases with SHA-256 verification; HTTPS access is required.
- MEGA folders and password-protected links remain unsupported; service quotas still apply.

See the attached `SHA256SUMS.txt` for the final package checksums.
