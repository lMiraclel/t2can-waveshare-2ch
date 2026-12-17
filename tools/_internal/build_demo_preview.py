#!/usr/bin/env python3
"""Build an offline dashboard preview from the current production source."""

import argparse
import base64
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def read_fw_version() -> str:
    """Sketch FW_VERSION is the single source of truth for the version string."""
    sketch = next(ROOT.glob("*.ino"))
    m = re.search(r'^#define\s+FW_VERSION\s+"v([^"\n]+)"', sketch.read_text(encoding="utf-8"), re.M)
    if not m:
        raise SystemExit(f"FW_VERSION not found in {sketch.name}")
    return m.group(1)





def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--lang", choices=("en", "zh"), default="en")
    args = parser.parse_args()

    src = (ROOT / "web" / "dashboard_source_en.html" if args.lang == "en"
           else ROOT / "web" / "dashboard_source_zh.html")
    html = src.read_text(encoding="utf-8")
    for filename, url in (
        ("geist-latin.woff2", "/fonts/geist-lab.woff2"),
        ("geist-mono-latin.woff2", "/fonts/geist-mono-lab.woff2"),
    ):
        data = base64.b64encode((ROOT / "assets" / "fonts" / filename).read_bytes()).decode("ascii")
        html = html.replace(url, "data:font/woff2;base64," + data)

    # Prefer the offline shim that ships with the published demo; it implements
    # the full current API surface. Fall back to the older simulator.
    shim_path = ROOT / "assets" / "js" / "demo_api_snippet.js"
    mock = (shim_path if shim_path.is_file()
            else ROOT / "assets" / "js" / "v38_preview_mock.js").read_text(encoding="utf-8")
    mock = mock.replace("__FW_VERSION__", "v" + read_fw_version())
    controls_css = (ROOT / "assets" / "css" / "v38_preview_controls.css").read_text(encoding="utf-8")
    controls_filename = "v38_preview_controls_zh.html" if args.lang == "zh" else "v38_preview_controls.html"
    controls_html = (ROOT / "assets" / "html" / controls_filename).read_text(encoding="utf-8")
    controls_js = (ROOT / "assets" / "js" / "v38_preview_controls.js").read_text(encoding="utf-8")
    html = html.replace(
        "</head>",
        '<style id="v38-preview-controls-style">\n' + controls_css + "</style>\n"
        + '<script id="v38-production-preview-api">\n' + mock + "</script>\n</head>",
        1,
    )
    html, body_count = re.subn(r"(<body\b[^>]*>)", lambda match: match.group(1) + "\n" + controls_html, html, count=1)
    if body_count != 1:
        raise RuntimeError("Dashboard body tag not found")
    html = html.replace("</body>", '<script id="v38-preview-controls-script">\n' + controls_js + "</script>\n</body>", 1)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(html, encoding="utf-8")
    print(f"preview={args.output} bytes={args.output.stat().st_size}")


if __name__ == "__main__":
    main()
