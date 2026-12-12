# Download Craft governance workflow

Reference for how every change to Download Craft moves from idea to release. It expands the short checklist in [AGENTS.md](../AGENTS.md); when the two differ, update both in the same change.

Last updated: 12 December 2026 (current release 3.4.1, browser extension 1.6.1).

## Roles

| Role | Who | Decides |
|---|---|---|
| Owner | The person who owns Download Craft | What gets built, whether a test copy is good enough, merge, release and push |
| Builder | The AI coding agent (or a developer) | How it is built, checks, reports; never merges, releases or pushes without the owner's word |

## Gates at a glance

| # | Stage | Done when | Needs owner approval |
|---|---|---|---|
| 1 | Branch | Work is on `feature/<name>` or `fix/<name>` from up-to-date `main` | No |
| 2 | Plan | Success criteria, affected workflows, checks and AI model are written down | Only if scope is unclear |
| 3 | Build | Product fits existing UI, guide updated in every language, build succeeds | No |
| 4 | Verify | Relevant checks pass and the screenshot is reviewed | No |
| 5 | Test copy | A test build is in `test-builds/` and the result report is shared | **Yes - owner tests it live** |
| 6 | Release | Version bumped, notes written, packages built, merged to `main`, tagged | **Yes - "merge and release"** |
| 7 | Clean up | Test copy, old build folders and merged branches removed | No (part of release) |
| 8 | Publish | Pushed to GitHub and the release published | **Yes - explicit go-ahead and repository name** |

No stage is skipped. If a stage is blocked, stop and report what is needed.

## 1. Branch

```powershell
git status --short --branch
git switch main
git switch -c feature/<short-name>     # or fix/<short-name>
```

- One branch per change. Continue an existing branch for follow-up work on the same change.
- Never commit work-in-progress straight to `main`. `main` only receives merges of tested work.
- Keep other people's uncommitted work untouched.

## 2. Plan the change

Write down, before editing:

- **Success:** what the owner should be able to do afterwards, in plain words.
- **Touched workflows:** existing features that could break (downloads in progress, resume, saved settings, browser extension, installer upgrade).
- **Checks:** which tests in step 4 prove it, including one failure case.
- **AI model and effort** (record the actual model used):

| Kind of change | Model | Effort |
|---|---|---|
| Wording, docs, guide-only | Fast general model | Low |
| Contained feature or fix in one area | Coding model | Medium |
| Transfer engine, browser integration, saved data, upgrades, installer | Strongest coding model | High |

Raise the effort if investigation uncovers more risk.

## 3. Build the change

- **Fit the product:** reuse existing Windows controls, wording, icons, spacing, keyboard shortcuts and dialogs. Check light and dark looks, English and right-to-left Arabic.
- **Protect user data:** downloads in progress, queues, history, settings and the portable `Data` folder must survive the upgrade. Include interrupt / restart / resume checks when saved work is affected.
- **Update the built-in guide (F1)** in `dotnet/DownloadCraft/Assets/guide.txt` and `guide-ar.txt` (and any other language added later): where the feature is, how to use it, what happens when it cannot finish. Keep chapter order and UI wording identical across languages. Internal-only changes say so in the report.
- **Browser extension changes:** edit the shared scripts in `extension/src`, copy them into both browser packages with `python dotnet/tools/sync_extensions.py`, bump the version in both `manifest.json` files, and test with real website address shapes.
- **Build:** `python dotnet/tools/build_native.py` (publishes to `dist/native-<version>`).

## 4. Verify

Run what the change touches; always the first two for app changes.

| Area | Command |
|---|---|
| Downloads and transfer engine | `python dotnet/tools/test_net.py` |
| Desktop workflows and guide | `python dotnet/tools/test_ui.py` |
| Connection handling | `python dotnet/tools/test_connections.py` |
| MEGA links | `python dotnet/tools/test_mega.py` |
| Video sites / extension button | `python dotnet/tools/test_youtube.py --packaged` |
| Error messages from the runner | `python dotnet/tools/test_runner_errors.py` |
| Final packages | `python tests/release_test.py` |
| Look of the window | `python main.py --screenshot shots/review.png`, then open and inspect the picture |
| Craft Anything comparison | Rebuild check |

- Test the normal entry point with one success case and one relevant failure case.
- Use isolated test data, never the owner's real profile.
- Fix failures and rerun the affected checks before moving on. Speed claims need measured numbers and the test conditions.
- When the owner says not to run regression tests for a task (for example a documentation-only update), skip them and say so in the report.

## 5. Test copy and owner review

1. Mark the commit as testing, e.g. `3.4.2 (testing): <summary>`.
2. Put a runnable copy in `test-builds/<version>-<name>/` (ignored by git), plus the matching extension folder when it changed.
3. Share the **result report**:
   - branch name and what to try, step by step;
   - extension version to reload, if any;
   - guide languages updated;
   - checks run and their results, fixes made;
   - known limits and anything not verified;
   - state: local branch / merged / released.
4. **Wait.** The owner tests it live. Feedback goes back to stage 3 on the same branch.

## 6. Release (only after the owner says "merge and release")

1. **Bump the version** everywhere it appears:
   - `dotnet/DownloadCraft/DownloadCraft.csproj` (`Version`, `PublishDir`)
   - `dotnet/tools/package_release.py` (`VERSION`)
   - `packaging/Setup.cs` (assembly versions and `Version`)
   - `packaging/README.txt`
   - extension `manifest.json` files when the extension changed
   - version references in `README.md` and test scripts such as `dotnet/tools/test_youtube.py`
2. **Write the record:**
   - `CHANGELOG.md` entry at the top: version, date, headline, extension version.
   - `docs/release-notes-<version>.md`: what's new in plain words, supported sites if changed, downloads table, after-upgrading steps, known limits.
   - `docs/PUBLISHING.md` updated to the new tag, title and asset names.
3. **Package:** `python dotnet/tools/package_release.py` into `releases/<version>/` (Setup EXE, Portable ZIP, README.txt, SHA256SUMS.txt, release.json). The EXE and ZIP stay out of git.
4. **Verify packages:** `python tests/release_test.py` (skip only when the owner said so; report it).
5. **Commit, merge and tag:**

```powershell
git commit -am "Release Download Craft <version>: <headline>"
git switch main
git merge --no-ff feature/<name> -m "Merge release <version>: <headline>"
git tag -a v<version> -m "Download Craft <version>"
```

Versioning: patch (`3.4.x`) for fixes and small improvements, minor (`3.x.0`) for new feature areas, major for breaking changes to saved data or installs.

## 7. Clean up after every release

- Delete the `test-builds/` copy for the released change.
- Delete older `dist/native-*` folders; keep only the current version.
- Delete merged branches: `git branch -d feature/<name>`.
- Run `python dotnet/tools/clean_release.py` for known generated leftovers.
- Keep `releases/<version>/` folders and all tags.

## 8. Publish (only with explicit go-ahead)

Pushing and GitHub releases are public and hard to undo. They happen only when the owner says so and names the repository. Follow [PUBLISHING.md](PUBLISHING.md): add the remote, reconcile, push `main` and the tag, create a **draft** release with the five assets, let the owner review, then publish. Never force-push or rewrite published history.

## Standing rules

- The owner's words decide merge, release and push; a builder never assumes them.
- Never commit secrets, cookies, private URLs or the owner's personal data; a used portable `Data` folder is never shared.
- Downloaded tools (yt-dlp, FFmpeg, Node.js) are checksum-verified; keep it that way.
- Only support downloading content users have the right to keep; DRM, private and live content stay unsupported.
- Keep this document, `AGENTS.md` and `README.md` consistent whenever the process changes.
