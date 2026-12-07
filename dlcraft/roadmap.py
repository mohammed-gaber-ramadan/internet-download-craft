"""The product roadmap, shown in Help > Roadmap and kept in ROADMAP.md."""

DONE = [
    "Multi-connection downloads with dynamic splitting (up to 32 connections per file)",
    "Pause / resume, refresh expired links, redownload",
    "Categories: Compressed, Documents, Images, Music, Programs, Video",
    "Queues, scheduler (one-time or daily), speed limiter, clipboard catching",
    "Site grabber, batch downloads, import/export, sample links for testing",
    "1.1: tray icon - closing the window keeps downloads running",
    "1.1: start with Windows, Start menu and desktop shortcuts (Tasks > Install)",
    "1.1: floating speed window, sound and Windows notification when done",
    "1.1: only one copy runs; opening it again brings the window back",
    "1.2: browser extension for Chrome, Edge and Firefox catches clicked downloads (Tasks > Browser integration)",
    "1.2: 'Download with Download Craft' on links, pictures and videos; 'Download all links' on pages",
    "1.2: the browser's login cookies come along, so protected downloads work",
    "1.3: 'Download this video' button on playing videos; the toolbar button lists a page's videos",
    "1.3: streaming videos (HLS .m3u8 / DASH .mpd) downloaded piece by piece over many connections",
    "1.3: choose the quality and audio track; video and sound joined into one MP4",
    "1.4: proxies (Windows settings, HTTP or SOCKS5, with login) and FTP downloads over many connections",
    "1.4: checksum check (MD5 / SHA-1 / SHA-256 / SHA-512) and a virus scan of every finished file",
    "1.4: synchronization queue re-checks finished files and downloads new versions",
    "1.4: built-in User Guide (F1) with 20 chapters, search, practice downloads and a printable web page",
    "2.0: automatic number of connections per download, and secure sessions reused by new connections",
    "2.0: Windows checks the certificates Python rejects (as browsers do); bad certificates are still refused",
    "2.0: dark look (or follow Windows) and Arabic language",
    "2.0: download history with search and statistics (Ctrl+H)",
]

PHASES = [
    ("Version 3.0 for .NET - done (dist\\Download Craft.exe)", [
        "C# / .NET rewrite: one 1.4 MB Download Craft.exe, no Python needed",
        "Same main window, toolbar, categories and list; add, info, progress, complete, options windows; tray",
        "Same fast engine: dynamic splitting, resume, automatic connections, kept-open connections",
        "Same browser connection (the extension works unchanged); your list and settings carried over",
    ]),
    ("Next - Version 3.1 for .NET: bring over the rest", [
        "Streaming videos (HLS / DASH) with the quality window",
        "FTP, checksums and virus scan, synchronization queue, scheduler, grabber and batch",
        "History, dark look, Arabic, the User Guide, and an installer with Start menu shortcut",
    ]),
    ("Next ideas", [
        "Translate the settings windows and the User Guide into Arabic; add more languages",
        "Keep one connection open for several pieces of a file (fewer new connections)",
    ]),
    ("Video, later", [
        "Record live streams",
        "Subtitles from streaming videos",
    ]),
    ("Publishing the extension", [
        "Publish to the Chrome Web Store and Edge Add-ons (one-click install, no Developer mode)",
        "Signed Firefox add-on, so it stays installed after Firefox restarts",
    ]),
]


def as_text():
    lines = ["Already done (versions 1.0 to 2.0):"]
    lines += [f"   ✓  {x}" for x in DONE]
    for title, items in PHASES:
        lines += ["", title]
        lines += [f"   •  {x}" for x in items]
    return "\n".join(lines)
