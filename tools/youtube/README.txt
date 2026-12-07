Node.js 24.20.0 Windows x64, unmodified; full upstream license in NODE-LICENSE.txt.
Source/license: https://github.com/nodejs/node/tree/v24.20.0

The app resolves only canonical single YouTube video URLs. It uses official
yt-dlp.exe (EJS included) and FFmpeg/FFprobe via YoutubeTools.cs. Missing tools
are downloaded once on first use from the upstream HTTPS release endpoints,
verified against their SHA256 manifests and cached in the user's private Data
folder. No Python installation is required. Restricted build-network access
prevented bundling these two downloaded packages and live YouTube acceptance.

Upstream:
https://github.com/yt-dlp/yt-dlp
https://github.com/yt-dlp/yt-dlp/wiki/EJS
https://github.com/yt-dlp/FFmpeg-Builds

This folder contains NO test extractor/converter fixtures. Tests create those
only in isolated, temporary test directories and never put them in a release.
