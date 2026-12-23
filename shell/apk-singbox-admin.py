"""Resolve the LuCI release once per ImageBuilder run and verify the image."""
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

PACKAGE = "luci-app-singbox-admin"
REPO = f"yukiinagato/{PACKAGE}"


def fetch(url):
    return subprocess.check_output([
        "curl", "-q", "-fsSL", "--proto", "=https", "--retry", "3",
        "--connect-timeout", "15", "--max-time", "90", url,
    ])


def prepare():
    release = json.loads(fetch(f"https://api.github.com/repos/{REPO}/releases/latest"))
    tag = release["tag_name"]
    if release["draft"] or release["prerelease"] or not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
        sys.exit(f"{PACKAGE}: expected a stable release, got {tag}")

    pattern = re.compile(rf"{PACKAGE}_({re.escape(tag[1:])}-r[0-9]+)_all\.apk")
    candidates = []
    for asset in release["assets"]:
        match = pattern.fullmatch(asset["name"])
        if match:
            candidates.append((asset, match.group(1)))
    if len(candidates) != 1:
        sys.exit(f"{PACKAGE}: expected one matching APK for {tag}, found {len(candidates)}")
    asset, version = candidates[0]
    digest = asset.get("digest") or ""
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        sys.exit(f"{PACKAGE}: missing or invalid SHA-256 for {tag}")

    url = f"https://github.com/{REPO}/releases/download/{tag}/{asset['name']}"
    if asset["browser_download_url"] != url:
        sys.exit(f"{PACKAGE}: unexpected release URL for {tag}")
    data = fetch(url)
    if not data or "sha256:" + hashlib.sha256(data).hexdigest() != digest:
        sys.exit(f"{PACKAGE}: SHA-256 mismatch for {tag}")
    # mkndx resolves local files by package name and full version.
    Path(f"packages/{PACKAGE}-{version}.apk").write_bytes(data)
    print(f"{url} verified ({digest})", file=sys.stderr)
    print(version)


def verify(version):
    apk = Path(f"packages/{PACKAGE}-{version}.apk")
    manifests = [p for p in Path("bin/targets").glob("*/*/*.manifest")
                 if p.stat().st_mtime_ns >= apk.stat().st_mtime_ns]
    if not manifests:
        sys.exit(f"{PACKAGE}: no manifest from this build")
    for path in manifests:
        rows = [line.strip() for line in path.read_text().splitlines()
                if line.startswith(PACKAGE + " - ")]
        if rows != [f"{PACKAGE} - {version}"]:
            sys.exit(f"{path}: expected {PACKAGE} {version}, found {rows}")
        print(f"{path}: verified {PACKAGE} {version}")


if __name__ == "__main__":
    if sys.argv[1:] == ["prepare"]:
        prepare()
    elif len(sys.argv) == 3 and sys.argv[1] == "verify":
        verify(sys.argv[2])
    else:
        sys.exit("usage: apk-singbox-admin.py prepare | verify VERSION")
