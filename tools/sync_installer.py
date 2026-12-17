#!/usr/bin/env python3
"""Publish a compiled firmware image into docs/ for the browser installer.

GitHub Pages serves docs/, and `docs/firmware-flashing.html` points ESP Web Tools
at `docs/manifest-zh.json`, whose `parts[].path` is "bin/factory-zh.bin"
(resolved relative to the manifest). The page has no file picker: whatever file
sits at `docs/bin/factory-zh.bin` is what gets flashed, no matter what you built
locally. This script is the supported way to put your build there.

    python3 tools/sync_installer.py --check                     # verify only
    python3 tools/sync_installer.py                             # dist/ -> docs/
    python3 tools/sync_installer.py --source my.merged.bin --lang zh

`--source` publishes any local build, so dist/ does not have to be in the repo.
Both modes refuse app-only (OTA) images: the manifest writes at offset 0, which
needs a full image containing the bootloader and the partition table.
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

# lang -> (docs/bin file name, docs manifest name, manifest label)
LANGS = {
    "zh": ("factory-zh.bin", "manifest-zh.json", "中文"),
    "en": ("factory-en.bin", "manifest-en.json", "English"),
}

PARTITION_MAGIC_OFFSET = 0x8000
PARTITION_MAGIC = b"\xaa\x50"
MIN_IMAGE_BYTES = 1_048_576


def firmware_version() -> str:
    ino = next(ROOT.glob("*.ino"))
    m = re.search(r'#define\s+FW_VERSION\s+"v([^"]+)"', ino.read_text(encoding="utf-8"))
    if not m:
        raise SystemExit("FW_VERSION not found in the sketch")
    return m.group(1)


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
            "OTA/app image. Use the *.FULLFLASH.merged.bin or *.factory.bin full image."
        )
    return problems


def build_manifest(existing: dict, lang: str, bin_name: str, version: str) -> dict:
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
        "parts": [{"path": f"bin/{bin_name}", "offset": 0}],
    }]
    return doc


def main() -> int:
    ap = argparse.ArgumentParser(description="Publish a build into docs/bin.")
    ap.add_argument("--dist", default=str(ROOT / "dist"),
                    help="directory holding T2CAN-ws2ch-v<version>-<lang>.factory.bin")
    ap.add_argument("--source", default=None,
                    help="publish this image instead of looking in --dist")
    ap.add_argument("--lang", choices=sorted(LANGS), default=None,
                    help="language slot to fill; required together with --source")
    ap.add_argument("--version", default=None, help="defaults to FW_VERSION in the sketch")
    ap.add_argument("--check", action="store_true", help="verify only, write nothing")
    args = ap.parse_args()

    if bool(args.source) != bool(args.lang):
        ap.error("--source and --lang must be used together")

    dist = Path(args.dist).resolve()
    version = args.version or firmware_version()
    targets = [args.lang] if args.lang else list(LANGS)
    problems: list[str] = []
    changed = 0

    for lang in targets:
        bin_name, manifest_name, _label = LANGS[lang]
        dst = DOCS / "bin" / bin_name
        mpath = DOCS / manifest_name

        if args.source:
            src = Path(args.source).resolve()
        else:
            src = dist / f"T2CAN-ws2ch-v{version}-{lang}.factory.bin"

        doc = build_manifest(
            json.loads(mpath.read_text(encoding="utf-8")) if mpath.is_file() else {},
            lang, bin_name, version,
        )

        src_ok = False
        if not src.is_file():
            if args.check:
                # Nothing to compare against when dist/ is not tracked: only
                # require that what docs/ ships is itself a usable full image.
                if not dst.is_file():
                    problems.append(f"docs/bin/{bin_name}: missing")
                else:
                    problems.extend(factory_image_problems(dst))
            else:
                problems.append(f"{src}: not found (pass --source to publish a local build)")
        else:
            src_problems = factory_image_problems(src)
            problems.extend(src_problems)
            src_ok = not src_problems

        if src_ok:
            # Compare against dist/ only when the image came from dist/: --source
            # means "this file is the truth", and dist/ need not be in the repo.
            if not args.source and dst.is_file() and sha256(src) == sha256(dst):
                pass
            elif args.check:
                problems.append(f"docs/bin/{bin_name}: differs from {src.name}")
            else:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dst)
                changed += 1
                print(f"copy  docs/bin/{bin_name} <- {src.name} ({sha256(dst)})")

        text = json.dumps(doc, indent=2, ensure_ascii=False) + "\n"
        if not mpath.is_file() or mpath.read_text(encoding="utf-8") != text:
            if args.check:
                problems.append(f"docs/{manifest_name}: out of date")
            else:
                mpath.write_text(text, encoding="utf-8")
                changed += 1
                print(f"write docs/{manifest_name} (version {version})")

    if args.check:
        for p in problems:
            print(f"FAIL {p}", file=sys.stderr)
        if problems:
            return 1
        print(f"OK: docs/bin matches the expected image (version {version})")
        return 0

    for p in problems:
        print(f"WARN {p}", file=sys.stderr)
    print(f"sync done for {version}: {changed} file(s) updated")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
