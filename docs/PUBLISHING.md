# Publish Download Craft 3.4.1

The release is prepared locally on `main` with annotated tag `v3.4.1`. Binaries are in `releases/3.4.1/` and excluded from git; release notes and small package metadata are committed. The existing `v3.4.0`, `v3.3.6`, `v3.3.5` and `v3.3.4` tags and older packages are retained.

No GitHub remote is configured in this checkout. Outbound GitHub access is blocked in the build environment, so no remote merge, push or GitHub release is claimed. Connect the intended repository and authenticate GitHub CLI on a computer with network access before proceeding.

## Connect and reconcile the remote

From `app/`, replace `OWNER/REPO` with the intended repository:

```powershell
$repo = 'OWNER/REPO'
git remote add origin "https://github.com/$repo.git"
git fetch origin
git log --oneline --left-right main...origin/main
```

If the remote has existing history, review and reconcile it before pushing. Do not overwrite remote history or force-push. If reconciliation changes release contents, rebuild, retest and create a new release version before publishing.

For an empty repository or reviewed compatible history, push main and the prepared tag:

```powershell
git push origin main
git push origin v3.4.1
```

## Create a draft GitHub release

Run these PowerShell commands only after both pushes succeed:

```powershell
$releaseArgs = @(
    'release', 'create', 'v3.4.1', '--repo', $repo,
    '--verify-tag', '--draft', '--title', 'Download Craft 3.4.1 - Easier help, faster Reddit, RedGifs',
    '--notes-file', 'docs/release-notes-3.4.1.md',
    'releases/3.4.1/Download-Craft-3.4.1-Setup-x64.exe',
    'releases/3.4.1/Download-Craft-3.4.1-Portable-x64.zip',
    'releases/3.4.1/README.txt', 'releases/3.4.1/SHA256SUMS.txt',
    'releases/3.4.1/release.json'
)
gh @releaseArgs
gh release view v3.4.1 --repo $repo --json url,isDraft,targetCommitish,assets
```

Review the draft's notes and five assets, then publish when ready:

```powershell
gh release edit v3.4.1 --repo $repo --draft=false
gh release view v3.4.1 --repo $repo --json url,isDraft,assets
```
