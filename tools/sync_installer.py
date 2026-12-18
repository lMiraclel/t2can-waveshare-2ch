#!/usr/bin/env python3
"""Write the browser-installer manifests served by GitHub Pages.

GitHub Pages serves `docs/`, and `docs/firmware-flashing.html` points ESP Web
Tools at `docs/manifest-zh.json` / `docs/manifest-en.json`.

Two rules, both learned the hard way:

1. **The image must be same-origin with the page.** ESP Web Tools reads
   `parts[].path` with `fetch()`; a GitHub Release asset redirects to
   `release-assets.githubusercontent.com`, which sends no
   `Access-Control-Allow-Origin`, so the browser blocks the body and the dialog
   ends in "Failed to fetch" (中文界面里就是「提取失败」). Downloading that URL in a
   plain tab works, which is why the link always looked fine.

2. **The file name carries the version.** `bin/factory-zh-ws2ch-1.1.bin` cannot
   silently stand in for another build: Pages' CDN caches a path for ~10 minutes,
   so a fixed `factory-zh.bin` can pair a fresh manifest with the previous image,
   and a human looking at `docs/bin/` sees no version at all. The copy is also
   checked against the SHA-256 in `Final-Build/manifest.json` when that file is
   present.

    python3 tools/sync_installer.py                   # copy from Final-Build/ + write manifests
    python3 tools/sync_installer.py --check           # verify manifests only
    python3 tools/sync_installer.py --check --require-images   # + images present and hash-matching
    python3 tools/sync_installer.py --release-urls    # old behaviour: absolute Release URLs (CORS-blocked)

The images themselves stay out of git (`.gitignore` keeps `docs/bin/*.bin`); the
Pages workflow (`.github/workflows/pages.yml`) downloads the Release assets of
`FW_VERSION` into `docs/bin/` right before publishing, so the deployed page
serves them from its own origin while the repository stays small.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
DEFAULT_BIN_DIR = ROOT / "Final-Build"

REPO = "lMiraclel/t2can-waveshare-2ch"
RELEASE_BASE = f"https://github.com/{REPO}/releases/download"

# lang -> (docs manifest name, manifest label)
LANGS = {
    "zh": ("manifest-zh.json", "中文"),
    "en": ("manifest-en.json", "English"),
}

PARTITION_MAGIC_OFFSET = 0x8000
PARTITION_MAGIC = b"\xaa\x50"
MIN_IMAGE_BYTES = 1_048_576


def firmware_version() -> str:
    ino = next(ROOT.glob("*.ino"))
    m = re.search(r'#define\s+FW_VERSION\s+"(?:v)?([^"]+)"', ino.read_text(encoding="utf-8"))
    if not m:
        raise SystemExit("FW_VERSION not found in the sketch")
    return m.group(1)


def sketch_stem() -> str:
    """Artifact prefix, shared with tools/release.py and the Windows script."""
    return next(ROOT.glob("*.ino")).stem


def full_image_name(lang: str, version: str, stem: str | None = None) -> str:
    return f"{stem or sketch_stem()}.{version}.{lang}.FULLFLASH.merged.bin"


def release_url(tag: str, lang: str, version: str, stem: str | None = None) -> str:
    return f"{RELEASE_BASE}/{tag}/{full_image_name(lang, version, stem)}"


def bin_file_name(lang: str, version: str) -> str:
    """docs/bin name for a language — version included on purpose (see module docstring)."""
    return f"factory-{lang}-{version}.bin"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def expected_sha(bin_dir: Path, lang: str, version: str) -> str | None:
    """SHA-256 of this image according to Final-Build/manifest.json, if it is there."""
    manifest = bin_dir / "manifest.json"
    if not manifest.is_file():
        return None
    try:
        files = json.loads(manifest.read_text(encoding="utf-8")).get("files") or {}
    except ValueError:
        return None
    entry = files.get(full_image_name(lang, version))
    return entry.get("sha256") if isinstance(entry, dict) else None


def factory_image_problems(path: Path) -> list[str]:
    """Reject OTA/app images, which would be written at 0x0 and brick the boot."""
    data = path.read_bytes()
    problems: list[str] = []
    if len(data) < MIN_IMAGE_BYTES:
        problems.append(f"{path.name}: only {len(data)} bytes, not a full flash image")
    if not data or data[0] != 0xE9:
        problems.append(f"{path.name}: missing the 0xE9 ESP image header")
    if data[PARTITION_MAGIC_OFFSET:PARTITION_MAGIC_OFFSET + 2] != PARTITION_MAGIC:
        problems.append(
            f"{path.name}: no partition table at 0x{PARTITION_MAGIC_OFFSET:X}; this looks like an "
            "OTA/app image. Use the *.FULLFLASH.merged.bin image."
        )
    return problems


def build_manifest(existing: dict, lang: str, part_path: str, version: str) -> dict:
    """Rewrite only the fields this project owns; keep upstream keys intact."""
    doc = dict(existing)
    doc.setdefault("name", f"T2CAN Waveshare 2CH ({LANGS[lang][1]})")
    doc.setdefault("home_assistant_domain", "t2can")
    doc.setdefault("new_install_prompt_erase", True)
    doc.setdefault("new_install_improv_wait_time", 0)
    doc["version"] = version
    doc["builds"] = [{
        "chipFamily": "ESP32-S3",
        "improv": False,
        "parts": [{"path": part_path, "offset": 0}],
    }]
    return doc


def manifest_part_path(path: Path) -> str | None:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    builds = doc.get("builds") or []
    if not builds:
        return None
    parts = builds[0].get("parts") or []
    return parts[0].get("path") if parts else None


def prune_old_images(lang: str, keep: Path) -> None:
    """Drop this language's images from earlier versions (and the pre-versioning name).

    Each Pages deploy starts from a clean checkout, so this only matters locally,
    but a stale 16 MiB neighbour in docs/bin is exactly how the wrong image gets
    uploaded by hand.
    """
    folder = keep.parent
    for stale in folder.glob(f"factory-{lang}-*.bin"):
        if stale.name != keep.name:
            stale.unlink()
            print(f"prune docs/bin/{stale.name}")
    legacy = folder / f"factory-{lang}.bin"
    if legacy.is_file():
        legacy.unlink()
        print(f"prune docs/bin/{legacy.name}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Write docs/manifest-*.json for the browser installer.")
    ap.add_argument("--tag", default=None, help="release tag holding the images (default: FW_VERSION)")
    ap.add_argument("--version", default=None, help="defaults to FW_VERSION in the sketch")
    ap.add_argument("--release-urls", action="store_true",
                    help="absolute GitHub Release URLs (browser fetch is blocked by CORS; do not use on Pages)")
    ap.add_argument("--local", action="store_true",
                    help="deprecated alias: docs/bin + relative paths is now the default")
    ap.add_argument("--source", action="append", default=[], metavar="LANG=PATH",
                    help="publish these images instead of the Final-Build/ ones")
    ap.add_argument("--bin-dir", default=str(DEFAULT_BIN_DIR),
                    help="directory holding <sketch>.<version>.<lang>.FULLFLASH.merged.bin and manifest.json")
    ap.add_argument("--check", action="store_true", help="verify only, write nothing")
    ap.add_argument("--require-images", action="store_true",
                    help="with --check: also fail when docs/bin is empty or the hash disagrees")
    args = ap.parse_args()

    version = args.version or firmware_version()
    tag = args.tag or version
    bin_dir = Path(args.bin_dir).resolve()
    same_origin = not args.release_urls
    overrides = {}
    for item in args.source:
        lang, _, path = item.partition("=")
        if lang not in LANGS or not path:
            ap.error("--source expects LANG=PATH with LANG in " + ",".join(sorted(LANGS)))
        overrides[lang] = Path(path).resolve()

    problems: list[str] = []
    changed = 0

    for lang, (manifest_name, _label) in LANGS.items():
        mpath = DOCS / manifest_name
        bin_name = bin_file_name(lang, version)
        dst = DOCS / "bin" / bin_name

        if same_origin:
            src = overrides.get(lang) or (bin_dir / full_image_name(lang, version))
            part_path = f"bin/{bin_name}"
            want_sha = expected_sha(bin_dir, lang, version)
            if args.check:
                if not dst.is_file():
                    if args.require_images:
                        problems.append(f"docs/bin/{bin_name}: missing; the page would 404. "
                                        "Run `python3 tools/sync_installer.py`")
                elif want_sha and sha256(dst) != want_sha:
                    problems.append(
                        f"docs/bin/{bin_name}: sha256 {sha256(dst)[:12]} != Final-Build/manifest.json "
                        f"{want_sha[:12]} — 这里的镜像不是这个版本编出来的")
            elif not src.is_file():
                problems.append(f"{src}: not found (pass --source {lang}=<path> to publish a local build)")
            else:
                src_problems = factory_image_problems(src)
                problems.extend(src_problems)
                if not src_problems and (want_sha is None or sha256(src) == want_sha):
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    prune_old_images(lang, dst)
                    if not (dst.is_file() and sha256(src) == sha256(dst)):
                        shutil.copyfile(src, dst)
                        changed += 1
                        print(f"copy  docs/bin/{bin_name} <- {src.parent.name}/{src.name} ({sha256(dst)[:12]})")
                elif not src_problems:
                    problems.append(
                        f"{src.name}: sha256 {sha256(src)[:12]} != Final-Build/manifest.json {want_sha[:12]}")
        else:
            part_path = release_url(tag, lang, version)

        doc = build_manifest(
            json.loads(mpath.read_text(encoding="utf-8")) if mpath.is_file() else {},
            lang, part_path, version,
        )

        if args.check:
            if not mpath.is_file():
                problems.append(f"docs/{manifest_name}: missing (run `python3 tools/sync_installer.py`)")
                continue
            current = json.loads(mpath.read_text(encoding="utf-8"))
            got_path = manifest_part_path(mpath)
            if current.get("version") != version:
                problems.append(f"docs/{manifest_name}: version {current.get('version')!r}, sketch has {version!r}")
            if got_path != part_path:
                problems.append(f"docs/{manifest_name}: points at {got_path!r}, expected {part_path!r}")
            if got_path and got_path.startswith(("http://", "https://")):
                problems.append(
                    f"docs/{manifest_name}: {got_path!r} is cross-origin; the browser blocks it "
                    "(CORS) and the installer shows「提取失败」/\"Failed to fetch\"")
            continue

        if mpath.is_file():
            current = json.loads(mpath.read_text(encoding="utf-8"))
            if current.get("version") == version and manifest_part_path(mpath) == part_path:
                continue
            if mpath.read_text(encoding="utf-8") == json.dumps(doc, indent=2, ensure_ascii=False) + "\n":
                continue

        # newline="" keeps LF even on Windows, so CI and the working copy agree
        with mpath.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")
        changed += 1
        print(f"write docs/{manifest_name} (version {version}, "
              f"{'bin/' if same_origin else tag} → {part_path})")

    if args.check:
        for p in problems:
            print(f"FAIL {p}", file=sys.stderr)
        if problems:
            return 1
        print(f"OK: manifests point at same-origin bin/factory-<lang>-{version}.bin")
        return 0

    for p in problems:
        print(f"WARN {p}", file=sys.stderr)
    print(f"sync done for {version}: {changed} file(s) updated")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
