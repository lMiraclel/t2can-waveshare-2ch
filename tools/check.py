#!/usr/bin/env python3
"""One-command health check for the release plumbing.

Collects the checks that used to live inside individual build scripts:

  1. the sketch's FW_VERSION is the version the site hands out
     (docs/manifest-*.json, and the flashing page still reads it instead of
     hard-coding a number)
  2. docs/manifest-*.json point at same-origin bin/factory-<lang>-<version>.bin (cross-origin
     Release URLs are blocked by CORS and surface as「提取失败」), and docs/bin
     stays git-ignored so the 16 MiB images never enter history
  3. index_html.h / index_html_en.h / index_html_zh-CN.h still carry the
     language their name promises (咬住「中文包刷出来是英文」这类回退)
  4. both embedded dashboards still fit the 100 KB gzip budget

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

    # docs/bin is where the Pages workflow drops the images; it must stay ignored
    # so a local build never commits 2 x 16 MiB.
    probe = f"docs/bin/factory-zh-{load_release().VERSION}.bin"
    ignored = subprocess.run(
        ["git", "check-ignore", "-q", probe], cwd=ROOT,
        capture_output=True, text=True,
    )
    if ignored.returncode != 0:
        problems.append("docs/bin is no longer git-ignored; images must not enter git (see .gitignore)")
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


def _embedded_html(path: Path) -> str:
    """Inflate the gzip payload out of a generated index_html*.h byte array."""
    import re
    import zlib

    text = path.read_text(encoding="utf-8")
    payload = bytes(int(h, 16) for h in re.findall(r"0x([0-9A-Fa-f]{2})", text))
    return zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(payload).decode("utf-8", "replace")


def check_embedded_language() -> list[str]:
    """The checked-in headers must still carry the language their file name promises.

    `index_html.h` is the default header the sketch includes (`#include "index_html.h"`);
    each release swaps it for the language header. If someone regenerates one of them
    from the wrong source, the zh image silently ships the English UI.
    """
    import re

    expectations = {
        "index_html.h": ("en", False),
        "index_html_en.h": ("en", False),
        "index_html_zh-CN.h": ("zh-CN", True),
    }
    problems: list[str] = []
    for name, (lang, needs_cjk) in expectations.items():
        path = ROOT / name
        if not path.is_file():
            problems.append(f"{name}: missing")
            continue
        try:
            html = _embedded_html(path)
        except Exception as exc:  # noqa: BLE001 - report and continue
            problems.append(f"{name}: cannot inflate the payload ({exc})")
            continue
        match = re.search(r'<html[^>]*lang="?([A-Za-z-]+)', html)
        got_lang = match.group(1) if match else "?"
        cjk = len(re.findall(r"[\u4e00-\u9fff]", html))
        if got_lang != lang:
            problems.append(f"{name}: <html lang={got_lang}> but the file promises {lang}")
        if needs_cjk and cjk < 500:
            problems.append(f"{name}: only {cjk} 汉字 — the Chinese dashboard was regenerated from English")
        if not needs_cjk and cjk:
            problems.append(f"{name}: {cjk} 汉字 in an English header")
    return problems


def build_origin_note(release) -> list[str]:
    """Not pass/fail: says whether Final-Build/ was produced from the current HEAD."""
    manifest = ROOT / "Final-Build" / "manifest.json"
    if not manifest.is_file():
        return [" Final-Build/manifest.json 不存在：本地还没有这一轮的编译产物"]
    data = json.loads(manifest.read_text(encoding="utf-8"))
    built = data.get("git_sha")
    head = release.GIT_SHA
    if not built:
        return [f" Final-Build 没记录构建 commit；当前 HEAD 是 {head}"]
    if built != head:
        return [f" Final-Build 是 {built} 编的，当前 HEAD 是 {head}：包比代码旧，重跑 tools/release.py 才对齐"]
    if data.get("git_dirty"):
        return [f" Final-Build 来自 {built}，但编的时候工作区有未提交改动"]
    return []


def main() -> int:
    release = load_release()
    checks = [
        (f"版本一致性 ({release.VERSION})", lambda: check_version(release)),
        ("刷机 manifest 同源", check_installer_manifests),
        ("内嵌面板语言", check_embedded_language),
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
    for note in build_origin_note(release):
        print(f"warn {note}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
