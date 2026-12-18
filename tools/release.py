#!/usr/bin/env python3
"""Build the Waveshare-only release: EN + ZH OTA and full-flash images, manifest.

Everything is reproducible from the checked-in sources:
  1. rebuild index_html.h for EN and ZH from web/en and web/zh sources
  2. compile both variants with arduino-cli for the Waveshare 2CH FQBN, using
     --build-path so the esp32 core's own *.ino.merged.bin lands next to the app
  3. copy the app as *.OTA.bin and the core's 16 MiB merged image as
     *.FULLFLASH.merged.bin into Final-Build/ (same names the Windows script emits)
  4. write SHA-256 for every artifact, then point docs/manifest-*.json at the
     Release URLs of those files (the images themselves stay out of git)

The 16 MiB full image is not built here: the core's merge recipe
(platform.txt `recipe.hooks.objcopy.postobjcopy.3`) already produces it with
bootloader 0x0 / partitions 0x8000 / boot_app0 0xe000 / app 0x10000, padded to
the whole flash. This script only copies and verifies it.

No step here touches the vehicle; the output is verified for size, the
0xE9 / 0xAA50 image headers and the presence of the Waveshare pin map / Wi-Fi
STA symbols in the linked ELF map.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
BUILD = TOOLS / "_internal" / "build_dashboard.py"
OUT_DIR = ROOT / "Final-Build"

SKETCHES = list(ROOT.glob("*.ino"))
if len(SKETCHES) != 1:
    raise SystemExit(f"expected exactly one .ino in {ROOT}, found {len(SKETCHES)}")
SKETCH = SKETCHES[0]
STEM = SKETCH.stem
FLASH_BYTES = 16 * 1024 * 1024
APP_OFFSET = "0x10000"


def read_fw_version() -> str:
    """Return the sketch's FW_VERSION verbatim, minus an optional leading "v".

    The sketch is the single source of truth: the release tag,
    Final-Build/manifest.json and the linked-image string proof all derive here.
    The value is a scheme token, not a bare semver: "ws2ch-1.1" names the board
    family and its own release counter, so the tag is the same string as-is.
    """
    match = re.search(r'^#define FW_VERSION "(?:v)?([^"\n]+)"$', SKETCH.read_text(encoding="utf-8"), re.M)
    if not match:
        raise SystemExit(f'no #define FW_VERSION "..." in {SKETCH.name}')
    return match.group(1)


VERSION = read_fw_version()
RELEASE_TAG = VERSION
# Must stay identical, token for token, to $options in Compile-T2CAN-Variants.ps1:
# PSRAM=opi is not an optional nicety, it selects the 8 MB octal PSRAM that the
# Waveshare -2CH-U carries and pulls in -DBOARD_HAS_PSRAM plus the qio_opi libs.
# Dropping it silently built quad-PSRAM firmware with no usable SPIRAM heap.
FQBN = ("esp32:esp32:esp32s3:FlashSize=16M,PartitionScheme=app3M_fat9M_16MB,USBMode=hwcdc,"
        "CDCOnBoot=cdc,DFUOnBoot=default,MSCOnBoot=default,DebugLevel=none,EraseFlash=none,"
        "EventsCore=1,LoopCore=1,JTAGAdapter=default,UploadMode=default,PSRAM=opi")

EXTRA_FLAGS = "-DBOARD_WAVESHARE_S3_CAN_2CH"

# Language key of the dashboard source -> artifact suffix.
LANGS = {"en": "en", "zh-CN": "zh"}


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    print("+", " ".join(str(c) for c in cmd))
    return subprocess.run([str(c) for c in cmd], check=True, text=True, **kw)


def git(*args: str) -> str:
    """Read-only git query; "" when git or the repository is unavailable."""
    try:
        return subprocess.run(
            ["git", *args], cwd=ROOT, check=True, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


GIT_SHA = git("rev-parse", "--short=12", "HEAD") or "unknown"
GIT_DIRTY = bool(git("status", "--porcelain"))


def published_manifest(tag: str) -> dict | None:
    """manifest.json stored on the Release for `tag`, or None if it has none.

    Every image's identity is recorded there, including the commit it was built
    from, so a second build of the same version number can be caught before it
    spends ten minutes compiling and overwrites a published release.
    """
    remote = git("remote", "get-url", "origin")
    match = re.search(r"github\.com[:/]+([^/]+)/([^/\s]+?)(?:\.git)?$", remote)
    if not match:
        return None
    owner, repo = match.group(1), match.group(2)
    api = f"https://api.github.com/repos/{owner}/{repo}/releases/tags/{tag}"
    try:
        with urllib.request.urlopen(
            urllib.request.Request(api, headers={"Accept": "application/vnd.github+json"}), timeout=20
        ) as resp:
            release = json.load(resp)
        asset = next(a for a in release.get("assets", []) if a.get("name") == "manifest.json")
        with urllib.request.urlopen(asset["browser_download_url"], timeout=20) as resp:
            return json.load(resp)
    except Exception:  # noqa: BLE001  (404 = not published yet; offline = skip the guard)
        return None


def check_version_unused() -> None:
    """Refuse to rebuild a version that is already published from another commit.

    This is the guard for "I changed the firmware but forgot to bump FW_VERSION":
    without it the fresh images silently take the old version's file names, and
    anyone flashing "the same version" gets different code than last time.
    """
    published = published_manifest(RELEASE_TAG)
    if not published:
        print(f"  version {VERSION}: nothing published under this tag yet")
        return
    built_from = published.get("git_sha")
    if not built_from:
        print(f"  version {VERSION}: published before git_sha was recorded, guard skipped")
        return
    if built_from == GIT_SHA:
        print(f"  version {VERSION}: already published from this commit ({GIT_SHA})")
        return
    raise SystemExit(
        f"版本号没升：Release {RELEASE_TAG} 已经用 {built_from} 编过，现在 HEAD 是 {GIT_SHA}"
        f"{' (工作区有未提交改动)' if GIT_DIRTY else ''}。\n"
        f"先把 {SKETCH.name} 里的 #define FW_VERSION 升一版（例如 ws2ch-1.2），"
        "确认就是要重发同一版本时再加 --allow-version-reuse。"
    )


def find_arduino_cli(explicit: str | None) -> Path:
    if explicit:
        return Path(explicit).resolve()
    candidates = [Path(p) for p in (shutil.which("arduino-cli"),) if p]
    candidates += [
        Path.home() / "bin" / "arduino-cli", Path("/opt/homebrew/bin/arduino-cli"), Path("/usr/local/bin/arduino-cli"),
        Path.home() / "AppData" / "Local" / "Programs" / "arduino-cli" / "arduino-cli.exe",
        ]
    for path in candidates:
        if path.is_file():
            return path.resolve()
    raise SystemExit("arduino-cli not found: add it to PATH or pass --arduino-cli <path>")


def dashboard_variants() -> dict[str, Path]:
    """Regenerate index_html.h per language into a temp dir, leave sources alone."""
    out = Path(tempfile.mkdtemp(prefix="t2can-dash-"))
    # Keep both language sources explicit: build_dashboard.py's standalone
    # default is English, but releases need one header from each source.
    sources = {
        "en": ROOT / "web" / "dashboard_source_en.html", "zh-CN": ROOT / "web" / "dashboard_source_zh.html",
        }
    for name, source in sources.items():
        dest = out / f"index_html_{name}.h"
        run([sys.executable, BUILD, "--source", source, "--output", dest], cwd=ROOT)
    return {"en": out / "index_html_en.h", "zh-CN": out / "index_html_zh-CN.h"}


def compile_variant(lang: str, header: Path, cli: Path, out_dir: Path, jobs: int = 0) -> tuple[Path, Path]:
    """Compile one language variant into its own sketch copy (index_html.h swapped).

    Returns (app bin, build dir); the build dir also holds the core's
    *.ino.merged.bin that becomes the full-flash image.
    """
    # Arduino CLI requires the sketch directory to be named after the .ino file.
    lang_root = out_dir / f"lang-{lang}"
    lang_root.mkdir(parents=True, exist_ok=True)
    stage = lang_root / STEM
    shutil.copytree(ROOT, stage,
            ignore=shutil.ignore_patterns(".git", "build*", "Final-Build", "__pycache__", "dist", "node_modules", "*.pyc",
                    ".venv", "venv", ".idea", ".vscode", "docs", "tests", "assets", ".pytest_cache", ".mypy_cache", ".ruff_cache", ), )
    shutil.copyfile(header, stage / "index_html.h")
    build = out_dir / f"build-{lang}"
    run([
        cli, "compile", "--jobs", str(jobs), "--fqbn", FQBN, "--build-property", f"compiler.cpp.extra_flags={EXTRA_FLAGS}",
        "--build-path", build, stage,
        ], )
    apps = list(build.glob("*.ino.bin"))
    if len(apps) != 1:
        raise SystemExit(f"{lang}: expected exactly one app .bin, got {apps}")
    return apps[0], build


# Functions that are called from more than one place must exist as real bodies.
REQUIRED_SYMBOLS = (
    "httpWifiStaApply", "httpNotFound", "tlsNrPersistFrame", "otaRollbackConfirm",
    )

# A single-call-site static helper is legitimately inlined away, so it has no
# symbol at all. Prove those features by a string that only their code emits.
REQUIRED_STRINGS = (
    b"<BODY>Success</BODY>",  # captive_portal.h Apple probe body
    b"/hotspot-detect.html",  # captive portal probe path
    b"t2can",  # mDNS hostname
    b"wifista",  # STA NVS namespace
    b"/api/wifi/sta/apply",  # STA route registered
    b"331replay",  # 0x331 replay NVS key
    b"/api/tlssc-replay/status",  # replay diagnostics route
    b"pending-verify",  # OTA rollback state machine
    b"webLoopMaxGapMs",  # web task loop-health diagnostics
    f"{VERSION}".encode(),  # this release's version string
    )


def verify_image(build: Path, app: Path) -> None:
    """Fail unless each feature is present as real code, not just a literal."""
    maps = list(build.glob("*.map"))
    if len(maps) != 1:
        raise SystemExit("expected one .map file")
    text = maps[0].read_text(encoding="utf-8", errors="ignore")
    missing = [sym for sym in REQUIRED_SYMBOLS if f".text._ZL{len(sym)}{sym}" not in text and f".text.{sym}" not in text]
    if missing:
        raise SystemExit(f"missing emitted function bodies: {missing}")

    blob = app.read_bytes()
    absent = [s.decode() for s in REQUIRED_STRINGS if s not in blob]
    if absent:
        raise SystemExit(f"missing feature strings in {app.name}: {absent}")
    print(f"  verified {app.name}: {len(blob)} bytes, all feature markers present")


def embedded_dashboard(app: Path) -> str:
    """Return the gzip'd dashboard HTML that ended up inside the app image.

    This is the only honest way to answer "中文包刷出来是英文": the language is a
    byte property of the shipped image, not of the build log.
    """
    data = app.read_bytes()
    start = 0
    while True:
        i = data.find(b"\x1f\x8b\x08", start)
        if i < 0:
            break
        try:
            html = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(data[i:])
        except zlib.error:
            start = i + 1
            continue
        if b"<html" in html:
            return html.decode("utf-8", "replace")
        start = i + 1
    raise SystemExit(f"{app.name}: no embedded dashboard html found; index_html.h was not the dashboard")


def verify_language(app: Path, lang: str) -> None:
    """Fail unless the image really carries the dashboard of the language it is named after."""
    html = embedded_dashboard(app)
    cjk = len(re.findall(r"[\u4e00-\u9fff]", html))
    match = re.search(r'<html[^>]*lang="?([A-Za-z-]+)', html)
    page_lang = match.group(1) if match else "?"
    if lang == "zh-CN" and (page_lang != "zh-CN" or cjk < 500):
        raise SystemExit(f"{app.name}: 中文变体里嵌的是 {page_lang}、{cjk} 个汉字 —— 语言串了，"
                         "先查 web/dashboard_source_zh.html 和 build_dashboard.py 的 --source")
    if lang == "en" and (page_lang != "en" or cjk):
        raise SystemExit(f"{app.name}: 英文变体里嵌的是 {page_lang}、{cjk} 个汉字 —— 语言串了，"
                         "先查 web/dashboard_source_en.html")
    print(f"  language ok: {app.name} -> {page_lang}, {cjk} 汉字")


def verify_factory(image: Path) -> None:
    """A full-flash image must cover all 16 MiB and carry both headers."""
    size = image.stat().st_size
    if size != FLASH_BYTES:
        raise SystemExit(f"{image.name}: {size} bytes, expected {FLASH_BYTES} (16 MiB)")
    head = image.open("rb").read(0x8002)
    if head[0] != 0xE9:
        raise SystemExit(f"{image.name}: no 0xE9 ESP image header at 0x0")
    if head[0x8000:0x8002] != b"\xaa\x50":
        raise SystemExit(f"{image.name}: no partition table at 0x8000")
    print(f"  verified {image.name}: {size} bytes, headers at 0x0 and 0x8000")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def artifact_names(suffix: str) -> tuple[str, str]:
    """(OTA, full flash) file names — identical to Compile-T2CAN-Variants.ps1.

    The second token is FW_VERSION verbatim ("ws2ch-1.1"): it carries the board
    family and the build counter at once, so every release gets its own
    self-describing name instead of a fixed ".ws2ch." marker.
    """
    return (f"{STEM}.{VERSION}.{suffix}.OTA.bin",
            f"{STEM}.{VERSION}.{suffix}.FULLFLASH.merged.bin")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arduino-cli", default=None, help="defaults to arduino-cli found on PATH")
    ap.add_argument("--jobs", type=int, default=0, help="parallel compiler jobs; 0 uses all detected CPU cores (default: 0)", )
    ap.add_argument("--out", default=str(OUT_DIR), help="artifact directory (default: Final-Build)")
    ap.add_argument("--check", action="store_true", help="validate the version plumbing and print the artifact plan, compile nothing")
    ap.add_argument("--allow-version-reuse", action="store_true", help="build a version number that is already published from another commit")
    args = ap.parse_args()
    if args.jobs < 0:
        ap.error("--jobs must be 0 (automatic) or a positive integer")

    out = Path(args.out).resolve()
    if args.check:
        print(f"sketch       {SKETCH.name}")
        print(f"version      {VERSION}")
        print(f"release tag  {RELEASE_TAG}")
        print(f"build from   {GIT_SHA}{' (dirty working tree)' if GIT_DIRTY else ''}")
        for suffix in LANGS.values():
            ota, full = artifact_names(suffix)
            print(f"artifact     {ota}")
            print(f"artifact     {full}  (16 MiB, from the core's merged.bin)")
        print(f"image proof  {REQUIRED_STRINGS[-1].decode()}")
        print(f"output dir   {out}")
        return 0

    if not args.allow_version_reuse:
        check_version_unused()

    cli = find_arduino_cli(args.arduino_cli)
    out.mkdir(parents=True, exist_ok=True)

    # A failed variant used to leave the previous run's file behind under the same
    # name, so "zh" could still be last run's en image and nobody noticed until it
    # was flashed. Start from an empty slot for this version instead.
    for suffix in LANGS.values():
        for name in artifact_names(suffix):
            stale = out / name
            if stale.is_file():
                stale.unlink()
                print(f"  removed stale {name}")

    work = Path(tempfile.mkdtemp(prefix="t2can-build-"))
    headers = dashboard_variants()
    manifest: dict[str, object] = {
        "tag": RELEASE_TAG, "version": VERSION, "git_sha": GIT_SHA, "git_dirty": GIT_DIRTY,
        "board": "Waveshare ESP32-S3-CAN-2CH (and -2CH-U)", "fqbn": FQBN,
        "arduino_core": "esp32:esp32@3.3.12", "library": "autowp-mcp2515@1.3.1", "flash_size": "16MB",
        "app_partition": "0x10000 (3MB, dual OTA)", "files": {},
        }

    for lang, suffix in LANGS.items():
        app, build = compile_variant(lang, headers[lang], cli, work, args.jobs)
        verify_image(build, app)
        verify_language(app, lang)

        merged = build / f"{STEM}.ino.merged.bin"
        if not merged.is_file():
            raise SystemExit(f"{lang}: {merged.name} missing — the installed esp32 core does not merge "
                             "binaries (recipe.hooks.objcopy.postobjcopy.3)")
        ota_name, full_name = artifact_names(suffix)
        ota_dest = out / ota_name
        full_dest = out / full_name
        shutil.copyfile(app, ota_dest)
        shutil.copyfile(merged, full_dest)
        verify_factory(full_dest)

        for path, purpose, offset in (
            (ota_dest, "网页 OTA / Upload firmware", APP_OFFSET),
            (full_dest, "首次烧录或救砖 / First flash or recovery (0x0)", "0x0"),
        ):
            manifest["files"][path.name] = {
                "bytes": path.stat().st_size, "sha256": sha256(path), "purpose": purpose, "offset": offset,
                }

    manifest_path = out / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    # Publish the same images under docs/, which is what GitHub Pages serves and
    # therefore what the browser installer can reach. Skipping this used to leave
    # docs/bin/ pointing at whatever image had been copied there by hand.
    run([
            sys.executable, TOOLS / "sync_installer.py", "--version", VERSION, "--tag", RELEASE_TAG,
        ], )

    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
