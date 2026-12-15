# T2CAN · Waveshare ESP32-S3-CAN-2CH

T2CAN firmware for the **Waveshare ESP32-S3-CAN-2CH / -2CH-U**. Features include dual CAN, a browser dashboard, OTA updates with rollback, external Wi-Fi connectivity, and 0x331 no-reboot replay.

[简体中文](README.md)

## Quick links

- [Firmware flashing](docs/firmware-flashing.html) · [Release manifest and checksums](dist/manifest.json)
- [Offline dashboard demo](docs/dashboard-demo-en.html) · [Feature overview](docs/features-en.html)
- [Full English guide](docs/guides/README.en.md) · [中文完整教程](docs/guides/README.zh-CN.md)
- [X179 wiring](docs/guides/WIRING_X179.md) · [0x331 no-reboot](docs/guides/NO_REBOOT.md)
- [Changelog](docs/guides/CHANGELOG.md) · [Build guide](docs/guides/BUILD.md)

## Supported hardware

Only the Waveshare ESP32-S3-CAN-2CH / -2CH-U is supported (ESP32-S3R8, 16 MB flash, 8 MB OPI PSRAM). Board terminal `CAN_1` maps to firmware CAN B (Chassis); `CAN_2` maps to CAN A (Body). See the X179 wiring guide before connecting it.

> ⚠️ For bench testing, code review, and research or education only. This firmware transmits on a vehicle CAN bus. Do not use it on public roads or anywhere a fault could endanger people or property.
