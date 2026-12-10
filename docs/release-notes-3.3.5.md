# Download Craft 3.3.5 - LinkedIn video downloads

Windows 10/11 x64. The installer and portable ZIP include a private .NET runtime; no separate .NET or Python installation is needed.

## What's new

- Download played LinkedIn videos through the existing **Download this video** button, including short clips and extensionless media links.
- The button prefers the video player you clicked. If several clips are buffered, choose the intended clip from the menu. Old choices are cleared after navigation.
- HLS/DASH links retain their stream type for the app's quality chooser. Thumbnail images and individual stream fragments are excluded from video detection.
- Chromium and Firefox integration updated to **1.5.2**.
- Refreshed installer and portable packages, upgrade instructions and SHA-256 checksums.

Existing features include YouTube quality selection (MKV with sound) or MP3 audio, cancellable first-use setup, and MEGA public-file downloading with integrity checking, resume and quota explanations.

## Downloads

| File | Use |
|---|---|
| `Download-Craft-3.3.5-Setup-x64.exe` | Install for the current Windows user, or upgrade while keeping settings and downloads. Exit Download Craft from its tray or Tasks menu first. |
| `Download-Craft-3.3.5-Portable-x64.zip` | Extract everything to a writable folder and open `Download Craft.exe`. Settings stay in the adjacent `Data` folder. |
| `README.txt` | Installation, browser integration and first-use instructions. |
| `SHA256SUMS.txt` | Verify the installer, portable ZIP and README. |
| `release.json` | Package sizes, runtime versions and verification limits. |

## Enable LinkedIn downloading after upgrading

1. Keep the desktop app open.
2. Reload **Download Craft Integration 1.5.2** in the browser. If the extension was loaded from an older app folder, load this release's `extension/chromium` folder instead. Tasks > Browser integration shows the location. Firefox uses `extension/firefox`.
3. Refresh the LinkedIn tab, play a video and click **Download this video** over its player.
4. If a menu lists several buffered clips, choose the intended one.

## Known limits

- Packages are unsigned and may trigger a Windows publisher/SmartScreen notice.
- Extensions require manual installation/reload and are not published in browser stores. Firefox temporary add-ons are removed when the browser restarts.
- DRM/protected content is unsupported.
- First YouTube use downloads yt-dlp and FFmpeg/FFprobe from upstream GitHub releases with SHA-256 verification; HTTPS access is required. Node.js and its license are bundled.
- Generic streaming conversion can require separately configured FFmpeg. MEGA folders and password-protected links remain unsupported; service quotas still apply.
- LinkedIn browser fixtures and packaged app checks are local controlled tests. Live LinkedIn, YouTube and MEGA service downloads remain unverified in the restricted build network.
- Preserve legacy streaming jobs and their data until completed or re-added; migration limits remain in MIGRATION_GAPS.md.

See the attached `SHA256SUMS.txt` for the final package checksums.
