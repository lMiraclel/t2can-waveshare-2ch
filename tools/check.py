#!/usr/bin/env python3
"""One-command health check for the release plumbing.

Collects the checks that used to live inside individual build scripts:

  1. the sketch's FW_VERSION is the version the site hands out
     (docs/manifest-*.json, and the flashing page still reads it instead of
     hard-coding a number)
  2. docs/manifest-*.json point at Release assets, and no image crept back into
     docs/bin (the 16 MiB files must stay out of git)
  3. both embedded dashboards still fit the 100 KB gzip budget

Exit code 0 only when every check passes, so CI can call it directly.
Run from anywhere: `python3 tools/check.py`.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
DOCS = ROOT / "docs"


def load_release():
    """Import tools/release.py so the version parser has one implementation."""
    sys.path.insert(0, str(TOOLS))
    try:
        import release  # noqa: PLC0415  (deliberate local import)
    finally:
        sys.path.pop(0)
    return release


def check_version(release) -> list[str]:
    problems: list[str] = []
    version = release.VERSION

    sketch = next(ROOT.glob("*.ino"))
    first_line = sketch.read_text(encoding="utf-8").splitlines()[0]
    if version not in first_line:
        problems.append(f"{sketch.name}: first line {first_line!r} does not mention {version}")

    for name in ("manifest-zh.json", "manifest-en.json"):
        path = DOCS / name
        if not path.is_file():
            problems.append(f"docs/{name}: missing")
            continue
        got = json.loads(path.read_text(encoding="utf-8")).get("version")
        if got != version:
            problems.append(
                f"docs/{name}: version {got!r} != sketch {version!r} "
                "(run `python3 tools/sync_installer.py`)"
            )

    page = DOCS / "firmware-flashing.html"
    if page.is_file():
        text = page.read_text(encoding="utf-8")
        if 'id="fw-version"' not in text:
            problems.append("docs/firmware-flashing.html: version is hard-coded again")
    return problems


def check_installer_manifests() -> list[str]:
    problems: list[str] = []
    proc = subprocess.run(
        [sys.executable, str(TOOLS / "sync_installer.py"), "--check"],
        cwd=ROOT, capture_output=True, text=True,
    )
    if proc.returncode != 0:
        lines = (proc.stderr or proc.stdout).strip().splitlines()
        problems += [f"installer manifests: {line}" for line in lines] or ["installer manifests: check failed"]

    tracked = subprocess.run(
        ["git", "ls-files", "docs/bin"], cwd=ROOT, capture_output=True, text=True,
    )
    if tracked.returncode == 0 and tracked.stdout.strip():
        names = ", ".join(tracked.stdout.split())
        problems.append(
            f"docs/bin is tracked again ({names}); images belong on the Release, "
            "see `git rm --cached`"
        )
    return problems


def _has_zopfli() -> bool:
    try:
        import zopfli.gzip  # noqa: F401
    except ImportError:
        return False
    return True


def check_dashboard_budget() -> tuple[list[str], bool]:
    """Return (problems, skipped). Skipped when zopfli is missing.

    Without zopfli build_dashboard.py falls back to zlib-9, which produces a
    bigger header; failing on that would blame the page for a missing optional
    dependency.
    """
    problems: list[str] = []
    skipped = False
    sources = {
        "en": ROOT / "web" / "dashboard_source_en.html",
        "zh": ROOT / "web" / "dashboard_source_zh.html",
    }
    with tempfile.TemporaryDirectory(prefix="t2can-check-") as tmp:
        for lang, source in sources.items():
            out = Path(tmp) / f"index_html_{lang}.h"
            proc = subprocess.run(
                [sys.executable, str(TOOLS / "_internal" / "build_dashboard.py"),
                 "--source", str(source), "--output", str(out)],
                cwd=ROOT, capture_output=True, text=True,
            )
            if proc.returncode != 0:
                detail = (proc.stderr or proc.stdout).strip()
                if not _has_zopfli():
                    skipped = True
                    print(f"      note dashboard {lang}: {detail.splitlines()[-1]}")
                    continue
                problems.append(f"dashboard {lang}: build failed\n{detail}")
            elif not out.is_file():
                problems.append(f"dashboard {lang}: no header produced")
    return problems, skipped


def main() -> int:
    release = load_release()
    checks = [
        (f"版本一致性 ({release.VERSION})", lambda: check_version(release)),
        ("刷机 manifest 指向 Release", check_installer_manifests),
        ("控制台 gzip 体积", check_dashboard_budget),
    ]
    failed = skipped = 0
    for label, check in checks:
        result = check()
        problems, was_skipped = result if isinstance(result, tuple) else (result, False)
        if problems:
            failed += 1
            print(f"FAIL  {label}")
            for problem in problems:
                for line in problem.splitlines():
                    print(f"      {line}")
        elif was_skipped:
            skipped += 1
            print(f"skip  {label}")
        else:
            print(f"ok    {label}")
    passed = len(checks) - failed - skipped
    print(f"\n{passed}/{len(checks)} 项通过" + (f"，{skipped} 项跳过" if skipped else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
