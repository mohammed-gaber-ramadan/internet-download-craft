# Active plan — native Windows product

11 December 2026: release 3.4.1 / extension 1.6.1: rewritten English/Arabic guide (quick wins, video websites, MEGA chapters; readable guide window), RedGifs support, instant Reddit video menu, owner-confirmed working. Packages in releases/3.4.1, notes in docs/release-notes-3.4.1.md. Merged to local main with tag v3.4.1; not pushed.

11 December 2026: release 3.4.0 / extension 1.6.0 adds video downloads from 26 websites (Instagram, Facebook, X, TikTok, Vimeo, Reddit and more) through the player button, plus a weekly verified extractor refresh. Packages in releases/3.4.0, notes in docs/release-notes-3.4.0.md, checks in VERIFICATION.md. Merged to local main with tag v3.4.0; not pushed.

9 December 2026: release 3.3.6 / extension 1.5.3 fixes LinkedIn detection for the real dms.licdn.com/playlist/vid addresses (owner confirmed on live LinkedIn). Packages in releases/3.3.6, notes in docs/release-notes-3.3.6.md, checks in VERIFICATION.md. Merged to local main with tag v3.3.6; not pushed.

9 December 2026: distribution release 3.3.5 / extension 1.5.2 includes LinkedIn video detection and selected-player handoff. Installer and portable ZIP are under releases/3.3.5 with installation instructions, checksums and metadata; release notes are in docs/release-notes-3.3.5.md. Native build/publish, LinkedIn/YouTube/MEGA extension fixtures, packaged YouTube fixtures, final distribution lifecycle checks and rebuild_check pass. Release branch merged into local main with annotated v3.3.5 tag. GitHub publication requires the intended repository remote and network access; see docs/PUBLISHING.md. Live service acceptance remains unverified.

30 November 2026 picture-16 follow-up: extension 1.5.1 fixes the busy flag retained after menu closure. Closing cancels the lookup, repeated clicks show progress, and Cancel/Try again remain available. First-use setup reports its current stage and downloaded MB through the existing polling bridge; stalled tool reads stop after 30 seconds and format extraction stops after 90 seconds. Late/stale results cannot overwrite a newer lookup. Rebuilt the 3.3.4 distributions; packaged YouTube regressions, release lifecycle checks, MEGA extension checks and rebuild_check pass. See VERIFICATION.md for exact coverage and live-network limits.

30 November 2026: YouTube button follow-up, release 3.3.4 / extension 1.5.0. The captured-stream-only failure is reproduced with the old shipped content script. The same button now reads the current tab URL, strips playlist/Mix parameters and requests formats through the existing loopback bridge even with no captured media. Short polling avoids Chromium worker timeout; stale navigation/one-use format tokens prevent old-video selection. The queue runs yt-dlp with bundled Node and FFmpeg merging/MP3 extraction. Cancellation kills the process tree, removes only per-job temporary files and preserves finished files. Controlled tests pass; live YouTube and actual FFmpeg acceptance remain unverified because the managed environment blocks external tool downloads. yt-dlp/FFmpeg are prepared and SHA256-verified on first online use; Node is bundled. See VERIFICATION.md for exact shipped-build coverage.

29 November 2026 follow-up: release 3.3.3 handles MEGA's transfer quota as a resumable pause. API -17 and HTTP 509 stop all transfer workers, retain ciphertext and segment positions, preserve the quota explanation across restart, and avoid queue completion exit/shutdown actions. The English/Arabic status window explains the service limit and offers Resume. Updated installer/portable artifacts are in releases/3.3.3; checks are recorded in VERIFICATION.md.

The C#/.NET Windows application is the primary product and the only version receiving further development. The Python application is being retired; its files are retained only as a migration reference. All implementation in this plan belongs to the C# app. Python build/launch/test helpers are tooling, not a second product.

1. Record evidence from attachments/picture-5.png through picture-8.png and compare the current native implementation with the retiring app.
2. Restore the missing ribbon actions, category navigation, menu workflows and shortcuts while retaining native media, FTP, safety, history, sync and integration features. Fix live language changes across menus, ribbon, context menus and guide.
3. Make the native embedded guide authoritative; add visible contents, formatted headings, numbered instructions, accurate feature descriptions and a shortcut reference in English and Arabic. Verify RTL and repeated language changes.
4. Build/publish; run engine and UI checks and the normal-launch test; capture comparable screenshots; run rebuild_check. Record results and retirement blockers in VERIFICATION.md and MIGRATION_GAPS.md.

Status (28 November 2026): native workflows and the actual launch entry point are confirmed by the owner. The migration implementation and local UI/launch checks are complete; the remaining environment-specific limits are recorded in MIGRATION_GAPS.md.

## Completed roadmap step: modern native appearance

- Replace the classic gradient ribbon with a flat command bar, original line icons, a clear Add URL action and a visible overflow button for smaller windows.
- Add a section heading and counts for the current filter, more space in the sidebar and download rows, readable status badges and progress indicators, and consistent light/dark colors and dialog buttons.
- Preserve all existing commands, shortcuts, download behavior and saved settings. Retain native RTL drawing for Arabic lists/trees, their category icons and expansion state; keep the modern spacing, command bar and palette.
- Build/publish and run the existing workflow and normal-launch checks, inspect screenshots, and run rebuild_check. See VERIFICATION.md for results.

## Completed roadmap increment: persistent download connections

- Keep the existing shared HTTP connection pool and dynamic splitting. Request a single byte during file checks instead of opening a response for the whole file, and consume the complete small response so its connection can serve download pieces.
- Preserve non-range server fallback, servers that close connections, and cancellation/read timeouts. No settings change is needed.
- Verify real TCP connection counts and byte-exact files with `python dotnet/tools/test_connections.py`; run core/media regressions, native build/publish and normal launch, then `rebuild_check`. Record final results in VERIFICATION.md.

Status (28 November 2026): implemented and verified. Connection-counting, core and media regression suites, native build/publish, published launch and `rebuild_check` all pass. See VERIFICATION.md for the measured scope.

## Roadmap increment: HLS WebVTT subtitles

- Add a language choice to Download video, scoped to the selected quality's subtitle group. Default to None, with English/Arabic labels and guide instructions. Persist the selected track and completed caption path.
- Use native media piece downloading/caching for captions; combine WebVTT safely, preserve Unicode and cue settings, remove duplicate boundary cues, and align MPEG-TS/fMP4 presentation clocks and HLS mappings. Save a separate .vtt file without overwriting existing captions; expose its location in Properties.
- Verify authenticated downloading, actual partial pause/resume, timestamp mapping/wrap, MP4 clocks, invalid tracks and saved jobs. Build/publish, check UI/normal launch and run rebuild_check. Continuous on-demand HLS WebVTT is this increment's scope; discontinuities, other text formats and live recording remain separate.

Status (29 November 2026): implemented and locally verified. Subtitle/media and UI regression suites pass, native build/publish has zero warnings/errors, normal launch and rebuild_check pass. See VERIFICATION.md for scope and real-desktop/player acceptance limits.

## Completed distribution release: 3.3.1

The approved appearance is retained. Offline installer and portable Windows x64 packages with a private runtime, sharing instructions and checksums are under releases/3.3.1. Final artifact lifecycle checks, native/core regressions and rebuild_check pass. Known generated leftovers were removed; migration source/data are retained. OS Apps registration is implemented; its real registry write is blocked in this sandbox, so shared metadata and workspace shortcuts were checked instead. See VERIFICATION.md and README.md for the verified scope and unsigned-package/browser/video limits.


## MEGA handoff and upgrade release: 3.3.2 (29 November 2026)

The native engine now resolves public MEGA file links, decrypts attributes/content locally, verifies the whole-file MAC before completion and resumes persisted ciphertext partials. Extension 1.4.0 captures the public-file Download click before browser file-picker/blob handling. Ordinary blob/data downloads remain in the browser. Offline/disabled/older-app/minimum-size-filter cases keep browser behavior; failed handoff gives an explicit retry notice. Reload the extension and refresh the MEGA tab after upgrading; the app must be running.

The stable per-user installer identity is retained. Setup detects an existing manifest, offers Upgrade, reuses the registered installation directory and preserves profile/downloads; it still refuses locked app files. Installer and portable releases are under releases/3.3.2 with the private runtime, checksums and updated instructions. See VERIFICATION.md for scoped checks and live-network/registry limitations.
