# Download Craft roadmap

## Product direction — sole native development

The C#/.NET Windows application is the primary product and the only version receiving further development. The Python application is being retired and is retained solely as a migration reference and temporary access to legacy jobs. All roadmap work applies to C#. See ACTIVE_PLAN.md and MIGRATION_GAPS.md for implementation and retirement gates.

Historical 1.x/2.x milestones below describe the retiring Python product, not a guarantee of native parity. The native migration checklist is in MIGRATION_GAPS.md.

## Done in version 1.0
- Multi-connection downloads with dynamic splitting (up to 32 connections per file)
- Pause / resume, refresh expired links, redownload
- Categories: Compressed, Documents, Images, Music, Programs, Video
- Queues, scheduler (one-time or daily), speed limiter, clipboard catching
- Site grabber, batch downloads, import/export, sample links for testing

## Done in version 1.1: everyday comfort
- Tray icon: closing the window keeps downloads running
- Start with Windows, Start menu and desktop shortcuts (Tasks > Install)
- Floating speed window, sound and Windows notification when done
- Only one copy runs; opening it again brings the window back

## Done in version 1.2: catch downloads from the browser
- Browser extension for Chrome, Edge and Firefox catches clicked downloads (Tasks > Browser integration)
- "Download with Download Craft" on links, pictures and videos; "Download all links" on pages
- The browser's login cookies come along, so protected downloads work

## Done in version 1.3: video and media
- "Download this video" button on playing videos; the toolbar button lists a page's videos
- Streaming videos (HLS .m3u8 / DASH .mpd) downloaded piece by piece over many connections
- Choose the quality and audio track; video and sound joined into one MP4
- Protected (DRM) videos and live streams are not downloaded

## Done in version 1.4: networks and safety
- Proxies (Windows settings, HTTP or SOCKS5, with login; password kept encrypted) and FTP downloads over many connections
- Checksum check (MD5 / SHA-1 / SHA-256 / SHA-512) and a virus scan (Microsoft Defender or your own antivirus) of every finished file
- Synchronization queue re-checks finished files and downloads new versions
- Built-in User Guide (F1) with 20 chapters, search, practice downloads and a printable web page

## Video, later
- Record live streams
- Other subtitle formats (DASH text/TTML and embedded captions)

## Publishing the extension
- Publish to the Chrome Web Store and Edge Add-ons (one-click install, no Developer mode)
- Signed Firefox add-on, so it stays installed after Firefox restarts

## Done in version 2.0: polish
- Automatic number of connections per download, and secure sessions reused by new connections
- Windows checks the certificates Python rejects (as browsers do); bad certificates are still refused
- Dark look (or follow Windows) and Arabic language
- Download history with search and statistics (Ctrl+H)

## Done - Version 3.0 for .NET (dist\Download Craft.exe)
- C# / .NET rewrite: launch dist/Download Craft.exe with the companion DLL and runtime configuration; .NET Desktop Runtime 11 is required
- Same main window, toolbar, categories and list; add, info, progress, complete, options windows; tray
- Same fast engine: dynamic splitting, resume, automatic connections, kept-open connections
- Same browser connection (the extension works unchanged); your list and settings carried over

## Done - Version 3.1 for .NET: native integration
- Streaming videos (HLS / DASH) with the quality window
- FTP, checksums and virus scan, synchronization queue, scheduler, grabber and batch
- History, dark look, Arabic, the User Guide, and an installer with Start menu shortcut

## Done - Version 3.2 for .NET: Arabic settings and guide
- All five configuration tabs, controls and theme choices translated into Arabic
- All 21 User Guide chapters in Arabic, with right-to-left reading and Arabic search
- Guide navigation and practice buttons preserved; printable HTML follows the selected language
- Switching language updates an open guide and keeps the selected chapter

## Done ? Version 3.3: sole native product and migration completion
- C#/.NET is the sole development target; Python is retiring. The normal launcher opens dist/native-3.3/Download Craft.exe. Native single-instance routing uses loopback port 47615, separate from browser integration on 47614 and the retiring Python/3.2 listener on 47613.
- Reference ribbon order, Batch/History, original icons, compact controls, blue-grey gradient, category close/reopen and Grabber projects filter.
- Find (Ctrl+F), clipboard batch, move/rename with partial-file preservation and overwrite protection, Open with, limiter menu, toolbar visibility, sorting and live Theme/Language menus.
- Fixed canonical caption preservation and native menu translation coverage; repeated English/Arabic changes refresh ribbon, nested menus, tray, context menu, rows and guide.
- Native guide assets are authoritative, with visible contents, bold headings, numbered workflows, scoped shortcut reference, linked HTML contents and verified Arabic RTL. Completion and Properties expose safety results.
- See VERIFICATION.md for exact checks and MIGRATION_GAPS.md for retirement gates. Historical feature lists above do not claim every legacy setting has a native editor.

## Next ideas
### Completed next step: modern native interface (28 November 2026)
- Owner confirmed everyday native tools and normal launcher. The requested next step is a visual refresh of that active product.
- Flat command bar with original line icons, primary Add URL action and overflow; spacious category navigation and download rows; current-filter counts, status badges and small progress indicators; consistent light/dark palette, title bars and dialog buttons.
- Existing commands, shortcuts, queues, browser integration and engine are retained. Arabic uses native mirrored list/tree drawing for readable filenames, controls and category icons, with modern spacing and colors.
- Build, workflow/launch checks and screenshots are recorded in VERIFICATION.md. Commercial speed equivalence remains unmeasured; no original benchmark was supplied.

### Completed next step: connection reuse (28 November 2026)
- The native engine already pools HTTP connections. File checks now request and fully consume a single byte, preserving that connection for successive pieces instead of abandoning a whole-file response.
- A local connection-counting regression verifies four file checks and six successive pieces over one TCP connection, including chunked probe responses. Servers that close connections or ignore ranges retain their fallback behavior. No public-network speed claim is made.
- See ACTIVE_PLAN.md and VERIFICATION.md for build and verification status.

### Completed next step: HLS subtitles (29 November 2026)

- Choose an offered subtitle language in Download video, or leave None. Subtitle choices follow the selected quality's HLS group and are retained in saved jobs.
- Continuous on-demand WebVTT tracks download with the existing piece cache, session cookies, cancellation and pause/resume. A separate UTF-8 .vtt file is saved beside the video; Properties shows its path. Existing captions are preserved.
- Cue timing uses the video presentation clock (MPEG-TS or fragmented MP4), handles timestamp maps and 33-bit wrap, and removes repeated boundary cues. ffmpeg is not needed for captions.
- DASH text, TTML, embedded captions, live recording and subtitle discontinuities remain future work. See VERIFICATION.md for checked scope.

### Later ideas
- Add more languages

## Native launch and verification
- Craft Anything runs main.py, which launches dist/native-3.3/Download Craft.exe. Keep that complete folder together. The older root dist executable is superseded.
- Retiring Python reference: python main.py --classic (or python classic_main.py). No further feature development; do not remove it until legacy streaming jobs are resolved. Only one current native instance runs at a time. Close retired versions before using browser handoff; their legacy browser bridge uses the same port.
- Build and refresh embedded text: python dotnet/tools/build_native.py. Keep all files in dist/ together.
- Core checks: python dotnet/tools/test_net.py; media/FTP/safety/sync: python dotnet/tools/test_net2.py; UI controls: python dotnet/tools/test_ui.py.
- Native Arabic covers all menus and ribbon labels, common controls, all configuration tabs and all 21 guide chapters. Some detailed tool/engine messages remain English. Native text assets are maintained under dotnet/DownloadCraft/Assets, independently of Python.

## Shipped native distribution: 3.3.1

Windows 10/11 x64 per-user Setup and portable ZIP with an app-private desktop runtime, manifest-based upgrade/removal, portable Data profile, optional shortcuts, checksums and first-use/sharing instructions. Approved appearance retained. Final packages and lifecycle checks recorded in VERIFICATION.md; real Windows Apps registration remains an owner acceptance check outside the managed sandbox. Browser-store publishing and code signing remain future distribution work.
