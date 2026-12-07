# Changelog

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
