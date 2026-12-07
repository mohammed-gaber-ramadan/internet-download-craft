"""Fetch the bundled Node.js runtime used by the YouTube feature (not stored in git).

Downloads the official Node.js 24.20.0 Windows x64 node.exe into tools/youtube/
and refuses it unless its SHA-256 matches the copy shipped in release 3.3.4.
Run: python dotnet/tools/fetch_node.py
"""
from pathlib import Path
import hashlib
import sys
import urllib.request

APP = Path(__file__).resolve().parents[2]
VERSION = "24.20.0"
URL = f"https://nodejs.org/dist/v{VERSION}/win-x64/node.exe"
SHA256 = "5c976096e04e5c2c1f091938926234cc9fbebfe9787ddd149351b3b0ecc707b5"
TARGET = APP / "tools" / "youtube" / "node.exe"


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def main():
    if TARGET.is_file() and digest(TARGET) == SHA256:
        print("node.exe already present and verified:", TARGET)
        return 0
    partial = TARGET.with_suffix(".download")
    print("Downloading", URL)
    try:
        with urllib.request.urlopen(URL, timeout=60) as response, partial.open("wb") as out:
            while chunk := response.read(1 << 20):
                out.write(chunk)
    except OSError as error:
        partial.unlink(missing_ok=True)
        print("Download failed:", error, file=sys.stderr)
        return 1
    actual = digest(partial)
    if actual != SHA256:
        partial.unlink(missing_ok=True)
        print(f"Checksum mismatch: expected {SHA256}, got {actual}", file=sys.stderr)
        return 1
    partial.replace(TARGET)
    print("node.exe saved and verified:", TARGET)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
