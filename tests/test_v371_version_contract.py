from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
INO = next(ROOT.glob("*.ino")).read_text(encoding="utf-8")
CHANGELOG = (ROOT / "docs/guides/FIRMWARE_CHANGELOG.md").read_text(encoding="utf-8")
VALIDATION = (ROOT / "docs/guides/FIRMWARE_VALIDATION.md").read_text(encoding="utf-8")


assert '#define FW_VERSION "ws2ch-1.1"' in INO
assert INO.startswith("// T2CAN Universal ws2ch-1.1")
assert CHANGELOG.startswith("# T2CAN Universal v3.28.3\n")
assert VALIDATION.startswith("# T2CAN Universal v3.28.3 — Validation\n")

print("PASS v3.7.3 firmware identity contract")
