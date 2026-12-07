# Python retirement and native migration review

C#/.NET is the primary and sole actively developed product. Python is being retired and receives no feature development.

## Observed comparison

All four supplied pictures were opened and inspected. Picture 5 is Python; picture 6 is C# at the same 1917-pixel width. Picture 7 shows the native guide; picture 8 demonstrates mixed menu languages.

| Area | Gap in the starting C# implementation | Action |
| --- | --- | --- |
| Ribbon | Batch and History absent; Grabber before queue controls; flat background; wider spacing | Restore Python action order, Batch/History and separator, shared original icons, gradient renderer, compact spacing and complete tooltips |
| Categories | Grabber projects and close-panel control absent | Add functional Grabber filter and close/reopen control |
| Workflows | Clipboard batch, Find, Open with, move/rename, global limiter shortcut menu, toolbar visibility and arrange menu absent | Add native controls using current native engine; preserve existing native tools |
| Shortcuts | Ctrl+F missing; guide describes actions inconsistently | Restore Ctrl+F, verify Ctrl+N/H/A, Delete, Enter, F1, Alt+F4; document focus scope |
| Guide | Flat body strips heading markup; no explicit contents heading or linked HTML contents; some Python-only settings described | Format headings and emphasis, expose contents, add HTML anchors and native-specific feature instructions in both languages |
| Language | Alias translations can become the stored original; menu translations incomplete; tray not revisited | Preserve canonical source captions, cover native menus, refresh tray/dynamic rows on language changes; test repeated EN/AR round trips |
| Product direction | Roadmap still describes both apps and guide build imports Python product modules | State sole native development; embed and maintain native guide/translation assets independently |

## Preserved native features

HTTP multi-connection downloads, partial resume, queues/scheduler, synchronization, FTP, HLS/DASH quality selection, checksum and antivirus checks, browser bridge/extensions, history, dark/system themes, Arabic settings and guide, tray/floating window, installer and data import remain in scope.

## Retirement gate

Do not delete legacy data or Python sources yet. The classic importer deliberately skips legacy streaming-video jobs; unfinished legacy streams must be completed or re-added in C# (partial media caches are incompatible). External HTTPS/speed, extension installation/store publication, actual startup/installer changes and shutdown need user-environment acceptance. Local tests cannot establish these outcomes. Continuous on-demand HLS WebVTT subtitles were implemented and locally verified on 29 November 2026. Live recording and other subtitle formats remain future features, not implemented parity claims.

Verification status (28 November 2026): owner confirmed everyday native tools and the actual native launch entry point. Local workflow/launch checks pass; see VERIFICATION.md for the current interface refresh and the remaining environment-specific limits. This confirmation does not remove the legacy-stream data precautions above.

Distribution status (29 November 2026): 3.3.1 Setup/portable release packages include a private .NET desktop runtime; the developer publish still uses installed .NET. Package/launch/lifecycle checks pass; OS Apps registration and startup-entry removal remain environment acceptance checks because sandbox registry writes are blocked. Packages are unsigned. No appearance or commercial speed equivalence is claimed. Legacy migration sources/data remain retained.
