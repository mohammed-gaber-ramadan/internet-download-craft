# Download Craft 3.4.0 - Video downloads from 26 popular websites

Windows 10/11 x64. The installer and portable ZIP include a private .NET runtime; no separate .NET or Python installation is needed. This release updates **both** the desktop app and the browser extension (**1.6.0**); install them together.

## What's new

The **Download this video** button on the video player now works on the most popular video and social websites, not only YouTube and LinkedIn. Play the video, click the button, and pick a quality or MP3 from the menu. Downloads go through the same queue, progress window, pause/cancel and history as every other download.

- **Quality menu on every supported site.** The menu lists the available qualities best first, for example **1080p video + audio (MP4)**, **720p video + audio (MP4)** and **MP3 audio**. Picture and sound are joined automatically. MP4 is used whenever the site's formats allow it, otherwise MKV.
- **Works in feeds.** On timelines and feeds (X, Instagram, Facebook, TikTok, Reddit, Bluesky, Tumblr…) the button finds the post you clicked, not the page you are on.
- **Signed-in videos.** Many Instagram, Facebook and X videos are only shown to signed-in people. If you are signed in to the site in your browser, your sign-in for **that site only** is passed to Download Craft so it can see the same video you see. It is never sent anywhere else.
- **Posts with several videos** (X, Instagram carousels, Reddit galleries) offer their first video.
- **Clear messages when a site refuses.** Sign-in needed, rate limits, private, removed, DRM-protected or live videos each get a plain explanation, and the menu still lists any video files the browser saw on the page.
- **Video tools stay current.** Websites change how they serve video often. The app now refreshes its video extractor once a week from its official release, verified by checksum, so downloads keep working. If the update can't be fetched, the working copy is kept.
- English and Arabic guide (F1) have a new section on downloading from these sites.

## Supported websites

| Website | What you can download |
|---|---|
| **YouTube** | Videos and Shorts in every available quality (MKV with sound), or MP3 audio. *Unchanged from earlier versions.* |
| **LinkedIn** | Videos in posts, feeds and promoted posts (MP4). *Unchanged from 3.3.6.* |
| **Instagram** | Reels, video posts, carousel videos and IGTV; signed-in-only videos when you are signed in. MP4 or MP3. |
| **Facebook** | Video posts, Reels, Watch videos and fb.watch links; signed-in-only videos when you are signed in. MP4 or MP3. |
| **X (Twitter)** | Videos and GIF-videos in posts and timelines (x.com and twitter.com links). MP4 or MP3. |
| **TikTok** | Videos from video pages and the For You feed. MP4 or MP3. |
| **Vimeo** | Public videos and embedded Vimeo players on other websites. MP4/MKV or MP3. |
| **Reddit** | Video posts (including v.redd.it) in posts and feeds, with sound joined. MP4 or MP3. |
| **Dailymotion** | Videos (including dai.ly short links). MP4 or MP3. |
| **Twitch** | Clips and past broadcasts (VODs). Live streams are not supported. |
| **SoundCloud** | Tracks as MP3 audio. |
| **Pinterest** | Video Pins (including pin.it links). |
| **Tumblr** | Video posts. |
| **Bilibili** | Videos (bilibili.com, bilibili.tv and b23.tv links). |
| **Streamable** | Videos. |
| **Rumble** | Videos. |
| **Bluesky** | Videos in posts and feeds. |
| **Kick** | Clips and past broadcasts. Live streams are not supported. |
| **VK** | Videos (vk.com and vkvideo.ru). |
| **OK.ru** | Videos. |
| **Imgur** | Videos and GIF-videos. |
| **9GAG** | Videos. |
| **Odysee** | Videos. |
| **Mixcloud** | Shows and mixes as MP3 audio. |
| **Bandcamp** | Tracks as MP3 audio (where the artist allows streaming). |
| **TED** | Talks. |
| **Loom** | Shared videos. |

**Any other website:** the button keeps working as before for ordinary video files and HLS/DASH streams the browser plays, with the app's own quality chooser and multi-connection downloading. MEGA public file links (decryption, integrity check, resume) and all other features are unchanged.

## Downloads

| File | Use |
|---|---|
| `Download-Craft-3.4.0-Setup-x64.exe` | Install for the current Windows user, or upgrade 3.3.x while keeping settings and downloads. Exit Download Craft from its tray or Tasks menu first. |
| `Download-Craft-3.4.0-Portable-x64.zip` | Extract everything to a writable folder and open `Download Craft.exe`. Settings stay in the adjacent `Data` folder. |
| `README.txt` | Installation, browser integration and first-use instructions. |
| `SHA256SUMS.txt` | Verify the installer, portable ZIP and README. |
| `release.json` | Package sizes, runtime versions and verification limits. |

## After upgrading

1. Install 3.4.0 and keep the desktop app open.
2. Update the browser extension to **1.6.0**: at `chrome://extensions` (or `edge://extensions`) reload **Download Craft Integration**, or remove it and **Load unpacked** this release's `extension/chromium` folder (Tasks > Browser integration shows where it is). Firefox uses `extension/firefox`. If you used a test copy, remove it first.
3. Refresh the video pages you have open, play a video and click **Download this video**.
4. The first video download after installing may take a minute while the app prepares its video tools.

An older desktop app with the new extension answers *"Update the Download Craft desktop app"*; update both together.

## Known limits

- Private videos, DRM-protected content (Netflix, Disney+, Spotify and similar), and live streams are not downloaded. Access restrictions are never bypassed.
- Only download videos you have the right to keep: your own, freely licensed ones, or ones the site allows you to download.
- Websites change often; a site can stop working until the weekly video-tool update catches up. Very new site changes may need a later update.
- A post with several videos offers only its first video in this version.
- Packages are unsigned and may trigger a Windows publisher/SmartScreen notice. The extension is installed manually and is not yet published in browser stores; Firefox temporary add-ons are removed when the browser restarts.
- First use (and the weekly update) downloads the video tools from their official GitHub releases with SHA-256 verification; HTTPS access to GitHub is required.
- Automated checks use controlled test data for every site; live behaviour on each website depends on that website.

See the attached `SHA256SUMS.txt` for the final package checksums.
