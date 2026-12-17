#!/usr/bin/env python3
"""Build the Waveshare-only release: EN + ZH app images, factory images, manifest.

Everything is reproducible from the checked-in sources:
  1. rebuild index_html.h for EN and ZH from web/en and web/zh sources
  2. compile both variants with arduino-cli for the Waveshare 2CH FQBN
  3. merge bootloader + partitions + boot_app0 + app into a single 16 MB image
  4. write SHA-256 for every artifact

No step here touches the vehicle; the output is only verified for size,
segment integrity (esptool image-info) and the presence of the Waveshare pin
map / Wi-Fi STA symbols in the linked ELF map.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "tools" / "_internal" / "build_dashboard.py"


def read_fw_version() -> str:
    """Return the sketch's FW_VERSION without the leading "v".

    The sketch is the single source of truth: artifact names, the release tag,
    dist/manifest.json and the linked-image string proof all derive from here.
    """
    sketch = list(ROOT.glob("*.ino"))
    if len(sketch) != 1:
        raise SystemExit(f"expected exactly one .ino in {ROOT}, found {len(sketch)}")
    match = re.search(r'^#define FW_VERSION "v([^"\n]+)"$', sketch[0].read_text(encoding="utf-8"), re.M)
    if not match:
        raise SystemExit(f'no #define FW_VERSION "v..." in {sketch[0].name}')
    return match.group(1)


VERSION = read_fw_version()
RELEASE_TAG = f"v{VERSION}"
FQBN = ("esp32:esp32:esp32s3:FlashSize=16M,PartitionScheme=app3M_fat9M_16MB,USBMode=hwcdc,"
        "CDCOnBoot=cdc,DFUOnBoot=default,MSCOnBoot=default,DebugLevel=none,EraseFlash=none,"
        "EventsCore=1,LoopCore=1,JTAGAdapter=default,UploadMode=default")

EXTRA_FLAGS = "-DBOARD_WAVESHARE_S3_CAN_2CH"
APP_OFFSET = "0x10000"


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    print("+", " ".join(str(c) for c in cmd))
    return subprocess.run([str(c) for c in cmd], check=True, text=True, **kw)


def _arduino_data_dirs() -> list[Path]:
    """Arduino data directories that may hold installed cores."""
    dirs = []
    for env in ("ARDUINO_DIRECTORIES_DATA", "ARDUINO15_HOME"):
        value = os.environ.get(env)
        if value:
            dirs.append(Path(value))
    home = Path.home()
    dirs += [
        home / "Library" / "Arduino15", home / ".arduino15", home / "AppData" / "Local" / "Arduino15",
        ]
    return [d for d in dirs if d.is_dir()]


def _version_key(name: str) -> tuple[int, ...]:
    return tuple(int(p) if p.isdigit() else 0 for p in re.split(r"[.\-]", name))


def esp32_core_dir() -> Path:
    """Newest installed esp32 core, searched in every Arduino data directory."""
    cores = [core for data in _arduino_data_dirs() for core in (data / "packages" / "esp32" / "hardware" / "esp32").glob("*") if
        core.is_dir()]
    if not cores:
        raise SystemExit("no esp32 core found: run `arduino-cli core install esp32:esp32` "
                         "or pass --arduino-cli/--esptool/--boot-app0 explicitly", )
    return max(cores, key=lambda c: _version_key(c.name))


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


def find_esptool(explicit: str | None) -> list[str]:
    """Return the command prefix, e.g. ["esptool"] or [python, ".../esptool.py"]."""
    if explicit:
        return [str(Path(explicit).resolve())]
    found = shutil.which("esptool") or shutil.which("esptool.py")
    if found:
        return [found]
    try:
        bundled = esp32_core_dir() / "tools" / "esptool" / "esptool.py"
    except SystemExit:
        bundled = None
    if bundled is not None and bundled.is_file():
        return [sys.executable, str(bundled)]
    # esp32 core 3.x ships esptool as its own package:
    # packages/esp32/tools/esptool_py/<version>/esptool
    for data in _arduino_data_dirs():
        base = data / "packages" / "esp32" / "tools" / "esptool_py"
        for exe in sorted(base.glob("*/esptool")):
            if exe.is_file():
                return [str(exe)]
        for exe in sorted(base.glob("*/esptool.py")):
            if exe.is_file():
                return [sys.executable, str(exe)]
    raise SystemExit("esptool not found: `pip install esptool` or pass --esptool <path>")


def find_boot_app0(explicit: str | None) -> Path:
    if explicit:
        return Path(explicit).resolve()
    candidate = esp32_core_dir() / "tools" / "partitions" / "boot_app0.bin"
    if candidate.is_file():
        return candidate
    raise SystemExit("boot_app0.bin not found: pass --boot-app0 <path to boot_app0.bin>")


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


def compile_variant(lang: str, header: Path, cli: Path, out_dir: Path, jobs: int = 0) -> Path:
    """Compile one language variant into its own sketch copy (index_html.h swapped)."""
    # Arduino CLI requires the sketch directory to be named after the .ino file.
    ino = next(ROOT.glob("*.ino"))
    lang_root = out_dir / f"lang-{lang}"
    lang_root.mkdir(parents=True, exist_ok=True)
    stage = lang_root / ino.stem
    shutil.copytree(ROOT, stage,
            ignore=shutil.ignore_patterns(".git", "build*", "Final-Build", "__pycache__", "dist", "node_modules", "*.pyc", ".venv",
                    "venv", ".idea", ".vscode", "docs", "tests", "assets", ".pytest_cache", ".mypy_cache", ".ruff_cache", ), )
    shutil.copyfile(header, stage / "index_html.h")
    build = out_dir / f"build-{lang}"
    run([
        cli, "compile", "--jobs", str(jobs), "--fqbn", FQBN, "--build-property", f"compiler.cpp.extra_flags={EXTRA_FLAGS}",
        "--output-dir", build, stage,
        ], )
    apps = list(build.glob("*.ino.bin"))
    if len(apps) != 1:
        raise SystemExit(f"{lang}: expected exactly one app .bin, got {apps}")
    return apps[0]


def merge_factory(lang: str, app: Path, esptool: list[str], partitions_dir: Path, boot_app0: Path, dest: Path) -> None:
    boot = app.parent / app.name.replace(".ino.bin", ".ino.bootloader.bin")
    parts = app.parent / app.name.replace(".ino.bin", ".ino.partitions.bin")
    for required in (boot, parts, boot_app0):
        if not required.is_file():
            raise SystemExit(f"missing {required}")
    run([
        *esptool, "--chip", "esp32s3", "merge-bin", "-o", dest, "--flash-mode", "dio", "--flash-freq", "80m", "--flash-size", "16MB",
        "0x0", boot, "0x8000", parts, "0xe000", boot_app0, APP_OFFSET, app,
        ], )
    run([*esptool, "--chip", "esp32s3", "image-info", dest], stdout=subprocess.DEVNULL)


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
    f"v{VERSION}".encode(),  # this release's version string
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


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arduino-cli", default=None, help="defaults to arduino-cli found on PATH")
    ap.add_argument("--esptool", default=None, help="defaults to esptool, else the esp32 core's bundled esptool.py")
    ap.add_argument("--boot-app0", default=None, help="defaults to <esp32 core>/tools/partitions/boot_app0.bin")
    ap.add_argument("--jobs", type=int, default=0, help="parallel compiler jobs; 0 uses all detected CPU cores (default: 0)", )
    ap.add_argument("--out", default=str(ROOT / "dist"))
    ap.add_argument("--check", action="store_true", help="validate the version plumbing and print the artifact plan, compile nothing")
    args = ap.parse_args()
    if args.jobs < 0:
        ap.error("--jobs must be 0 (automatic) or a positive integer")

    out = Path(args.out).resolve()
    if args.check:
        print(f"sketch       {next(ROOT.glob('*.ino')).name}")
        print(f"version      {VERSION}")
        print(f"release tag  {RELEASE_TAG}")
        for suffix in ("en", "zh"):
            print(f"artifact     T2CAN-ws2ch-v{VERSION}-{suffix}.app.bin")
            print(f"artifact     T2CAN-ws2ch-v{VERSION}-{suffix}.factory.bin")
        print(f"image proof  {REQUIRED_STRINGS[-1].decode()}")
        print(f"output dir   {out}")
        return 0

    cli = find_arduino_cli(args.arduino_cli)
    esptool = find_esptool(args.esptool)
    boot_app0 = find_boot_app0(args.boot_app0)
    out.mkdir(parents=True, exist_ok=True)

    work = Path(tempfile.mkdtemp(prefix="t2can-build-"))
    headers = dashboard_variants()
    manifest: dict[str, object] = {
        "tag": RELEASE_TAG, "version": VERSION, "board": "Waveshare ESP32-S3-CAN-2CH (and -2CH-U)", "fqbn": FQBN,
        "arduino_core": "esp32:esp32@3.3.12", "library": "autowp-mcp2515@1.3.1", "flash_size": "16MB",
        "app_partition": "0x10000 (3MB, dual OTA)", "files": {},
        }

    for lang in ("en", "zh-CN"):
        app = compile_variant(lang, headers[lang], cli, work, args.jobs)
        verify_image(app.parent, app)
        suffix = "zh" if lang == "zh-CN" else "en"
        app_dest = out / f"T2CAN-ws2ch-v{VERSION}-{suffix}.app.bin"
        factory_dest = out / f"T2CAN-ws2ch-v{VERSION}-{suffix}.factory.bin"
        shutil.copyfile(app, app_dest)
        merge_factory(lang, app, esptool, out, boot_app0, factory_dest)
        for f in (app_dest, factory_dest):
            manifest["files"][f.name] = {
                "bytes": f.stat().st_size, "sha256": sha256(f),
                "purpose": ("网页 OTA / Upload firmware" if f is app_dest else "首次烧录或救砖 / First flash or recovery (0x0)"),
                "offset": (APP_OFFSET if f is app_dest else "0x0"),
                }

    manifest_path = out / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    # Publish the same images under docs/, which is what GitHub Pages serves and
    # therefore what the browser installer can reach. Skipping this used to leave
    # docs/bin/ pointing at whatever image had been copied there by hand.
    run([
            sys.executable, ROOT / "tools" / "sync_installer.py", "--dist", str(out), "--version", VERSION,
        ], )

    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
