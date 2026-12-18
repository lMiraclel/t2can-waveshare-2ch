#!/usr/bin/env python3
"""Write the browser-installer manifests served by GitHub Pages.

GitHub Pages serves `docs/`, and `docs/firmware-flashing.html` points ESP Web
Tools at `docs/manifest-zh.json` / `docs/manifest-en.json`. ESP Web Tools accepts
an absolute URL in `parts[].path`, so the 16 MiB images live on the GitHub
Release and `docs/` keeps only two ~400 byte manifests — nothing large enters git.

    python3 tools/sync_installer.py            # manifests -> release asset URLs
    python3 tools/sync_installer.py --check    # verify only, write nothing
    python3 tools/sync_installer.py --local    # offline: docs/bin/factory-<lang>.bin

The asset name is fixed by `tools/release.py`
(`<stem>.<FW_VERSION>.<lang>.FULLFLASH.merged.bin`), so a URL always names one
immutable upload. `--local` exists only for testing the page without network: it copies the
image into `docs/bin/`, which is gitignored and must not be committed.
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

# lang -> (local docs/bin file name, docs manifest name, manifest label)
LANGS = {
    "zh": ("factory-zh.bin", "manifest-zh.json", "中文"),
    "en": ("factory-en.bin", "manifest-en.json", "English"),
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


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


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
    doc.setdefault("name", f"T2CAN Waveshare 2CH ({LANGS[lang][2]})")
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


def main() -> int:
    ap = argparse.ArgumentParser(description="Write docs/manifest-*.json for the browser installer.")
    ap.add_argument("--tag", default=None, help="release tag holding the images (default: FW_VERSION)")
    ap.add_argument("--version", default=None, help="defaults to FW_VERSION in the sketch")
    ap.add_argument("--local", action="store_true",
                    help="offline mode: copy images into docs/bin and use relative paths")
    ap.add_argument("--source", action="append", default=[], metavar="LANG=PATH",
                    help="with --local, publish these images instead of Final-Build/ ones")
    ap.add_argument("--bin-dir", default=str(DEFAULT_BIN_DIR),
                    help="with --local, directory holding <sketch>.<version>.<lang>.FULLFLASH.merged.bin")
    ap.add_argument("--check", action="store_true", help="verify only, write nothing")
    args = ap.parse_args()

    version = args.version or firmware_version()
    tag = args.tag or version
    bin_dir = Path(args.bin_dir).resolve()
    overrides = {}
    for item in args.source:
        lang, _, path = item.partition("=")
        if lang not in LANGS or not path:
            ap.error("--source expects LANG=PATH with LANG in " + ",".join(sorted(LANGS)))
        overrides[lang] = Path(path).resolve()

    problems: list[str] = []
    changed = 0

    for lang, (bin_name, manifest_name, _label) in LANGS.items():
        mpath = DOCS / manifest_name
        dst = DOCS / "bin" / bin_name

        if args.local:
            src = overrides.get(lang) or (bin_dir / full_image_name(lang, version))
            part_path = f"bin/{bin_name}"
            if not src.is_file():
                problems.append(f"{src}: not found (pass --source {lang}=<path> to publish a local build)")
            else:
                src_problems = factory_image_problems(src)
                problems.extend(src_problems)
                if not src_problems and not args.check:
                    if dst.is_file() and sha256(src) == sha256(dst):
                        pass
                    else:
                        dst.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(src, dst)
                        changed += 1
                        print(f"copy  docs/bin/{bin_name} <- {src.parent.name}/{src.name} ({sha256(dst)})")
        else:
            part_path = release_url(tag, lang, version)
            if args.check:
                # The asset is not in this clone; only the manifest can be verified.
                if not mpath.is_file():
                    problems.append(f"docs/{manifest_name}: missing (run `python3 tools/sync_installer.py`)")

        doc = build_manifest(
            json.loads(mpath.read_text(encoding="utf-8")) if mpath.is_file() else {},
            lang, part_path, version,
        )

        if mpath.is_file() and not args.check:
            current = json.loads(mpath.read_text(encoding="utf-8"))
            got_path = (current.get("builds") or [{}])[0].get("parts", [{}])[0].get("path")
            if current.get("version") == version and got_path == part_path:
                continue

        text = json.dumps(doc, indent=2, ensure_ascii=False) + "\n"
        if mpath.is_file() and mpath.read_text(encoding="utf-8") == text:
            continue
        if args.check:
            if mpath.is_file():
                current = json.loads(mpath.read_text(encoding="utf-8"))
                got_path = (current.get("builds") or [{}])[0].get("parts", [{}])[0].get("path")
                problems.append(
                    f"docs/{manifest_name}: points at {got_path!r}, expected {part_path!r}"
                    f"{' (--local was passed)' if args.local else ''}"
                )
        else:
            mpath.write_text(text, encoding="utf-8")
            changed += 1
            print(f"write docs/{manifest_name} (version {version}, tag {tag})")

    if args.check:
        for p in problems:
            print(f"FAIL {p}", file=sys.stderr)
        if problems:
            return 1
        print(f"OK: manifests point at {tag} (version {version})")
        return 0

    for p in problems:
        print(f"WARN {p}", file=sys.stderr)
    print(f"sync done for {version}: {changed} file(s) updated")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
