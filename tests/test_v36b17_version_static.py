from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
ino=next(ROOT.glob('*.ino')).read_text(errors='ignore')
changelog=(ROOT/'docs/guides/FIRMWARE_CHANGELOG.md').read_text(errors='ignore')
validation=(ROOT/'docs/guides/FIRMWARE_VALIDATION.md').read_text(errors='ignore')
html=(ROOT/'web/dashboard_source_en.html').read_text(errors='ignore')

assert '#define FW_VERSION "ws2ch-1.0"' in ino
assert changelog.startswith('# T2CAN Universal v3.28.3\n')
assert validation.startswith('# T2CAN Universal v3.28.3 — Validation\n')
assert 'T2CAN_2027_FULL_BLEED' in html
assert 'T2CAN_V38_DETAIL_COMPONENTS' in html
assert 'Mode H' in html and 'Mode H · Rev.' not in html
assert 'Natural Grip' not in html
assert 'OPPOSITE CARRIER' in html
print('v3.7.3 version/dashboard contract passed')
