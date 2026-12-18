from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INO = ROOT / "T2CAN-Universal-v3.30.3.ino"

assert ROOT.name == "T2CAN-Universal-v3.30.3"
assert INO.is_file()
text = INO.read_text()
assert text.startswith("// T2CAN Universal ws2ch-1.0")
assert '#define FW_VERSION "ws2ch-1.0"' in text
assert (ROOT / "docs/guides/FIRMWARE_CHANGELOG.md").read_text().startswith("# T2CAN Universal v3.28.3\n")
assert (ROOT / "docs/guides/FIRMWARE_VALIDATION.md").read_text().startswith(
    "# T2CAN Universal v3.28.3 — Validation\n"
)

print("PASS v3.28.3 package identity")
