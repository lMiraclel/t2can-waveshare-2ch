#!/usr/bin/env python3
"""Assemble the GitHub Pages tree (docs/) from the installer, showcase and demo.

`docs/` is published to the `gh-pages` branch and is also served from the
repository root of that branch, so every link here is relative:
  /firmware-flashing.html  installer (ESP Web Tools)
  /features-zh.html, /features-en.html  feature showcase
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


def main() -> None:
    run("builders/build_showcase.py")
    run("builders/build_demo_preview.py", str(DEMO / "dashboard-demo-zh.html"), "--lang", "zh")
    run("builders/build_demo_preview.py", str(DEMO / "dashboard-demo-en.html"), "--lang", "en")
    for name in ("features-zh.html", "features-en.html"):
        path = ROOT / "docs" / name
        print(f"{path.relative_to(ROOT)}: {path.stat().st_size} bytes")


if __name__ == "__main__":
    main()
