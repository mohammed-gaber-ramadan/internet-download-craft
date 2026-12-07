# Publishing to GitHub

The repository is prepared locally (branch `main`, tag `v3.3.4`). Nothing has been pushed yet.

## 1. Create the repository and push the code

Create an empty repository on GitHub (no README, licence or .gitignore), then from this folder:

```
git remote add origin https://github.com/OWNER/REPO.git
git push -u origin main
git push origin v3.3.4
```

Or with the GitHub CLI, in one step: `gh repo create REPO --private --source . --push` (use `--public` for a public repository), then `git push origin v3.3.4`.

## 2. Publish the release with its packages

The installer and portable ZIP (about 110 MB each) are not stored in git; attach them to the release:

```
gh release create v3.3.4 --title "Download Craft 3.3.4" --notes-file docs/release-notes-3.3.4.md ^
  releases/3.3.4/Download-Craft-3.3.4-Setup-x64.exe ^
  releases/3.3.4/Download-Craft-3.3.4-Portable-x64.zip ^
  releases/3.3.4/README.txt releases/3.3.4/SHA256SUMS.txt
```

Replace `OWNER/REPO` in `docs/release-notes-3.3.4.md` with the real repository first, or edit the release text on GitHub afterwards.

## Before going public

- Add a `LICENSE` file if others may reuse the code (without one, all rights are reserved).
- `tools/youtube/node.exe` is not in git; developers run `python dotnet/tools/fetch_node.py` once.
