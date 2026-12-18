from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT / "T2CAN-Universal-v3.30.3"


assert PKG.is_dir(), "v3.28.3 package must exist"
ino = PKG / "T2CAN-Universal-v3.30.3.ino"
assert ino.is_file(), "v3.28.3 sketch name must match its directory"
text = ino.read_text()
assert text.startswith("// T2CAN Universal ws2ch-1.0")
assert '#define FW_VERSION "ws2ch-1.0"' in text
assert (PKG / "CHANGELOG.md").read_text().startswith("# T2CAN Universal v3.28.3\n")
assert (PKG / "VALIDATION.md").read_text().startswith(
    "# T2CAN Universal v3.28.3 — Validation\n"
)

print("PASS v3.28.3 package identity")
