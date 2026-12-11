# Changelog

## 3.4.1 - 11 December 2026 - easier help, faster Reddit, RedGifs (extension 1.6.1)

- RedGifs: the video button now looks the clip up through the video extractor (watch pages, feeds and RedGifs clips inside Reddit posts). Before, it handed over RedGifs' API playlist, which needs a short-lived access key, so downloads failed with HTTP 403.
- In-app guide (English and Arabic) reorganised: new chapters "Get the most out of Download Craft" (10 quick wins), "Video websites" (every one of the 28 sites and what it downloads, signed-in videos, LinkedIn, what each refusal message means, weekly video-tool update) and "MEGA file links"; extension update steps; video troubleshooting; developer notes removed from the welcome page.
- Guide window: real bullets with indentation, indented numbered steps, labelled and coloured Tip/Important notes, spacing between sections, bold text placed correctly, and buttons that jump to the new chapters. "Open as web page" exports proper lists and tip boxes.
- Reddit: the video button menu opens immediately with what Reddit's player already lists (the v.redd.it stream with sound and ready MP4 files; GIF posts' MP4), and **More formats and MP3 audio…** runs the full lookup on request. Videos drawn inside the player's shadow root are now found on hover, so the button appears reliably. Reddit GIFs (".gif?format=mp4") are saved as .mp4.
- "Preparing video download tools for first use" is shown only during real first-time setup, not before every lookup.
- Roadmap note updated (next: automatic app updates and store-published extension).

## 3.4.0 - 11 December 2026 - video downloads from 26 websites (extension 1.6.0)

- The "Download this video" button now lists qualities (MP4 with sound) or MP3 on Instagram, Facebook, X (Twitter), TikTok, Vimeo, Reddit, Dailymotion, Twitch, SoundCloud, Pinterest, Tumblr, Bilibili, Streamable, Rumble, Bluesky, Kick, VK, OK.ru, Imgur, 9GAG, Odysee, Mixcloud, Bandcamp, TED and Loom, through the same extractor, queue, progress and cancel as YouTube.
- In feeds (X timeline, Reddit, Instagram, Facebook, TikTok) the button finds the clicked post's own link. Multi-video posts offer their first video.
- Signed-in-only videos: the browser's cookies and identity for that one site are passed to the extractor for lookup and download (kept with the job for resume, like other downloads' headers). YouTube keeps its earlier behaviour.
- When a site refuses (sign-in, rate limit, unsupported page), the menu explains why and still lists video files the browser saw on the page.
- The video extractor refreshes itself weekly from its official release (checksum-verified); failures keep the working copy.
- One site list shared by the app and both browser scripts; lookalike hosts, plain http, other sites' pages and home pages are refused. First-use tool messages now say "video tools" rather than "YouTube".
- Desktop app must be updated together with the extension; an older app answers "Update the Download Craft desktop app".

## 3.3.6 - 9 December 2026

Browser extension 1.5.3 (confirmed by the owner on live LinkedIn). The desktop engine is unchanged from 3.3.5. Reload the extension (it must show 1.5.3) and refresh LinkedIn after upgrading; keep Download Craft open.

- LinkedIn fix: 1.5.2 only recognised video addresses containing "/video/", but LinkedIn serves videos as extensionless MP4s under dms.licdn.com/playlist/vid/…, so played videos were reported as "No downloadable video found yet". Those addresses are now recognised, including streamed answers without a size.
- Streaming (blob:) LinkedIn players: qualities declared on the player (data-sources) are offered best first; otherwise LinkedIn video requests seen on the page are used (beyond the browser's 250-entry timing limit), narrowed to the clicked post by its cover image.
- LinkedIn media fetched by the site's service worker (no tab) is offered on LinkedIn tabs only. Labels show the quality, e.g. "MP4 file 720p". Video covers and stream fragments stay excluded.

## 3.3.5 - 9 December 2026

- LinkedIn: automatically detect played videos, including short clips, partial responses and extensionless media URLs.
- The existing "Download this video" button prefers the selected player; buffered feed clips can be selected from a menu. Stale video choices are discarded after navigation.
- LinkedIn HLS/DASH links keep their stream type for the native quality chooser; thumbnail images and individual stream fragments are excluded.
- Browser extension 1.5.2 for Chromium and Firefox. Reload the extension and refresh LinkedIn after upgrading; keep Download Craft open.
- Updated Windows x64 installer and portable ZIP with private .NET runtime, installation instructions and SHA-256 checksums. Installer upgrades retain settings and downloads.
- Existing YouTube quality/MP3 selection, cancellation and MEGA public-file/quota handling are retained. Protected content remains unsupported.

## 3.3.4 — 30 November 2026

- YouTube: the "Download this video" player button works from the page URL even when no stream was captured; choose a video quality (MKV with sound) or MP3 audio.
- YouTube: first-use tool setup shows its stage and progress; Cancel and Try again during lookup; closing the menu cancels the lookup so the next click starts fresh (extension 1.5.1).
- YouTube: bounded connect/read/extraction timeouts; stalled setups return a retry message.
- Cancelling a YouTube job stops the extractor and FFmpeg processes and removes only that job's temporary files.
- Node.js 24.20.0 is bundled; yt-dlp and FFmpeg are fetched once from their official releases and SHA-256 verified.

## 3.3.3 — 29 November 2026

- MEGA transfer quota is handled as a resumable pause: progress is kept, the reason is explained (English/Arabic) and Resume continues.

## 3.3.2 — 29 November 2026

- MEGA public file links download in the native engine with local decryption, integrity check and resume.
- Browser extension 1.4.0 hands MEGA's Download button to the app.
- The installer detects an existing installation and offers Upgrade, keeping settings and downloads.

## 3.3.1 — 28 November 2026

- First shareable release: per-user installer and portable ZIP with a private .NET runtime and checksums.
- Modern flat command bar, status badges and refreshed light/dark colours.
- Connection reuse for faster starts; HLS WebVTT subtitles.

## Earlier

See [ROADMAP.md](ROADMAP.md) for the history of versions 1.0 – 3.3.
