#!/usr/bin/env python3
"""Assemble the GitHub Pages tree (docs/) from the installer and demo.

`docs/` is published to GitHub Pages by `.github/workflows/pages.yml`, which also
drops the Release images into `docs/bin/` so the page serves them same-origin,
so every link here is relative:
  /firmware-flashing.html  installer (ESP Web Tools)
  /dashboard-demo-zh.html, /dashboard-demo-en.html  offline dashboard mock
"""
from __future__ import annotations

import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
WEB = ROOT / "docs"
DEMO = WEB


def run(script: str, *args: str) -> None:
    subprocess.run([sys.executable, str(ROOT / "tools" / script), *args],
                   check=True, cwd=ROOT)


def verify_installer() -> None:
    """Fail the site build when docs/bin drifted from the image it should ship.

    The browser installer flashes docs/bin/factory-<lang>-<version>.bin, so a stale or missing copy
    ships the wrong image while every version string still matches. The check itself
    lives in tools/sync_installer.py so there is only one implementation.
    """
    proc = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "sync_installer.py"), "--check", "--require-images"],
        cwd=ROOT, text=True, capture_output=True,
    )
    if proc.stdout.strip():
        print(proc.stdout.strip())
    if proc.returncode != 0:
        if proc.stderr.strip():
            print(proc.stderr.strip())
        raise SystemExit(
            "installer images are stale: run `python3 tools/sync_installer.py`, "
            "then build the site again"
        )


def main() -> None:
    verify_installer()
    run("_internal/build_demo_preview.py", str(DEMO / "dashboard-demo-zh.html"), "--lang", "zh")
    run("_internal/build_demo_preview.py", str(DEMO / "dashboard-demo-en.html"), "--lang", "en")
    for name in ("dashboard-demo-zh.html", "dashboard-demo-en.html"):
        path = DEMO / name
        print(f"{path.relative_to(ROOT)}: {path.stat().st_size} bytes")


if __name__ == "__main__":
    main()
