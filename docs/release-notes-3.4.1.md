# Download Craft 3.4.1 - Easier help, faster Reddit, RedGifs

Windows 10/11 x64. The installer and portable ZIP include a private .NET runtime; no separate .NET or Python installation is needed. This release updates the desktop app and the browser extension (**1.6.1**); install them together.

## What's new

### A help guide that is easy to read, in English and Arabic
Press **F1** to open it.
- **New chapter: Get the most out of Download Craft** - ten quick wins, each with a button to try it: add the browser extension, one-click video downloads, staying signed in, the tray, automatic connections, night-time queues, Batch and Grabber, safety checks, History, and Dark look / Arabic.
- **New chapter: Video websites** - every supported website and what it downloads, step-by-step instructions, signed-in videos, LinkedIn, what each message means when a website says no, and the weekly video-tool update.
- **New chapter: MEGA file links** - how to download from MEGA, and what happens at MEGA's transfer limit.
- Extension update steps, and new troubleshooting answers for video downloads.
- The guide window now shows real bullet points, indented steps, highlighted **Tip** and **Important** notes, and space between sections. Buttons on the first page jump straight to the new chapters.
- **Open as web page** exports the same layout for printing or reading in a browser.

### RedGifs videos
RedGifs is now a supported video website. The **Download this video** button shows a quality menu on RedGifs watch pages and feeds, and for RedGifs clips shown inside Reddit posts. Before, the browser handed Download Craft a RedGifs stream that needs a short-lived access key, so the download failed with *HTTP 403 Forbidden*.

### Faster Reddit
- The **Download this video** menu on Reddit now opens **at once**. It lists what Reddit's player already offers: the video stream with sound, and ready MP4 files in each quality. GIF posts offer their MP4.
- **More formats and MP3 audio…** at the bottom of the menu runs the full format lookup only when you want it.
- The button now appears reliably on Reddit's player.
- Reddit GIFs are saved as **.mp4** (they are videos), not as a misleading .gif.

### Smaller improvements
- "Preparing video download tools for first use" now appears only during the real first-time setup, not before every video lookup.
- The roadmap note in the guide is updated: next are automatic app updates and the extension in the Chrome and Edge stores.

## Supported video websites (28)

YouTube, Instagram, Facebook, X (Twitter), TikTok, LinkedIn, Vimeo, Reddit, Dailymotion, Twitch, Kick, SoundCloud, Mixcloud, Bandcamp, Pinterest, Tumblr, Bluesky, 9GAG, Imgur, Bilibili, VK, OK.ru, Rumble, Odysee, Streamable, TED, Loom and **RedGifs** (new). See the **Video websites** chapter in the guide (F1) for what each one downloads. Any other website keeps working for the video files and streams the browser plays.

## Downloads

| File | Use |
|---|---|
| `Download-Craft-3.4.1-Setup-x64.exe` | Install for the current Windows user, or upgrade 3.4.0 / 3.3.x while keeping settings and downloads. Exit Download Craft from its tray or Tasks menu first. |
| `Download-Craft-3.4.1-Portable-x64.zip` | Extract everything to a writable folder and open `Download Craft.exe`. Settings stay in the adjacent `Data` folder. |
| `README.txt` | Installation, browser integration and first-use instructions. |
| `SHA256SUMS.txt` | Verify the installer, portable ZIP and README. |
| `release.json` | Package sizes, runtime versions and verification limits. |

## After upgrading

1. Install 3.4.1 and keep the desktop app open.
2. At `chrome://extensions` (or `edge://extensions`) press the reload icon on **Download Craft Integration**; it must show **1.6.1**. If you used a test copy or an older app folder, remove it and **Load unpacked** this release's `extension/chromium` folder (Tasks > Browser integration shows where it is). Firefox uses `extension/firefox`.
3. Refresh the pages you have open.

## Known limits

- Private, DRM-protected and live videos are not downloaded. Only download videos you have the right to keep.
- Websites change often; a website can stop working until the weekly video-tool update catches up.
- On Reddit, the instant menu uses what Reddit's player lists; if a post doesn't list it, the button uses the normal format lookup.
- Packages are unsigned and may trigger a Windows publisher/SmartScreen notice. The extension is installed manually and is not yet in browser stores.

See the attached `SHA256SUMS.txt` for the final package checksums.
