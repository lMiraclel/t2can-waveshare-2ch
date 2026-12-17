# T2CAN · Waveshare ESP32-S3-CAN-2CH

One board only: **Waveshare ESP32-S3-CAN-2CH / -2CH-U** (ESP32-S3R8, 16 MB flash + 8 MB OPI PSRAM).

Based on upstream [06066060606060/t2can-universal-unlock](https://github.com/06066060606060/t2can-universal-unlock) v3.30.3
(commit `7463e08`), with the 0x331 no-reboot module from
[baicyber/t2can-no-reboot](https://github.com/baicyber/t2can-no-reboot), plus Waveshare pin
support, an optional external Wi-Fi uplink, and a few stability changes.

> ⚠️ Research / educational use only. This firmware writes to a vehicle CAN bus and sends
> frames to vehicle controllers. **Do not use it on public roads or anywhere a fault could
> put people or property at risk.** Wiring, configuration and compliance are your own
> responsibility.

[中文](README.zh-CN.md) · [X179 wiring](WIRING_X179.md) · [0x331 no-reboot](NO_REBOOT.md) · [Changelog](CHANGELOG.md)

> **Wi-Fi note**: this is not an NAPT repeater. The module joins an existing 2.4 GHz
> network (car hotspot, home router, phone hotspot); your phone joins the same network and
> keeps its own internet, and the module stops hijacking DNS once it has an uplink. The
> P4 project's "Wi-Fi repeater" is the other approach — phone stays on the module's AP and
> the module forwards its traffic.

## Board to firmware bus map

| Board terminal | Controller | Firmware role | Pins |
|---|---|---|---|
| `CAN_1` | ESP32-S3 internal TWAI (isolated) | **CAN B · Chassis** | TX=15, RX=16 |
| `CAN_2` | XL2515QF20 (MCP2515-compatible, 16 MHz) | **CAN A · Body** | CS=17, SCLK=21, MOSI=41, MISO=42 |

The dashboard shows `CAN A = BODY` and `CAN B = CHASSIS`, i.e. the reverse order of the
silkscreen. That is expected, not a wiring bug.

## What this repository adds

1. **Waveshare 2CH pins** (`BOARD_WAVESHARE_S3_CAN_2CH`) as the single build target.
2. **0x331 replay no-reboot** (`tlssc_replay.h`), including the NVS flush fix and a UI toggle.
3. **External Wi-Fi (STA)**: join a home router, the car hotspot or a phone hotspot; the
   on-board AP is never torn down.
4. **OTA rollback** (`ota_rollback.h`): a new image must survive 30 s and reach CAN + web init.
5. **Captive portal** (`captive_portal.h`): the dashboard pops up when joining the AP, and the
   DNS lure stops as soon as the uplink is up.
6. **Web loop-health counters** in `/api/system`, measurement only — no timing changes.

See [docs/CHANGELOG.md](CHANGELOG.md) for details.

## Flashing

### Look before you flash

The dashboard was rebuilt with an iOS-style grouped layout: white cards with tinted
icon tiles, two-column feature cards on Home, a floating tab bar, and a
`All settings / Driving assist / Lane & steering / R79 / Lab / System` filter strip on
Settings that only hides rows — it never changes a setting.

The Pages site also hosts the offline console as `dashboard-demo.html` (Chinese and
English builds). It is a pure front-end mock and never contacts a device.

> The restyle is one appended `<style>` block. Remove it and the previous look returns;
> no element id, route or event handler was touched.

- Browser (Chrome / Edge): the installer on the repository Pages site, or the `docs/installer/` folder
- Full image: `esptool.py --chip esp32s3 -p <COM> write_flash 0x0 ...-en.factory.bin`
- OTA from the dashboard: upload `...-en.app.bin`

SHA-256 for every artifact is attached to the GitHub release (`manifest.json`).

## Build

```powershell
powershell -File Compile-T2CAN-Variants.ps1 -ArduinoCli <arduino-cli.exe> -Python <python.exe>
```

Or the release script, which also checks size, `esptool image-info` segments and feature markers:

```powershell
python tools/release.py --arduino-cli <arduino-cli.exe> --esptool <esptool.exe> --boot-app0 <core>/tools/partitions/boot_app0.bin
```

Requires Arduino CLI 1.5+, `esp32:esp32@3.3.12`, `autowp-mcp2515@1.3.1`, Python 3 + `zopfli`.

## Credits & license

- Upstream: [06066060606060/t2can-universal-unlock](https://github.com/06066060606060/t2can-universal-unlock) (GPL-3.0)
- No-reboot: [baicyber/t2can-no-reboot](https://github.com/baicyber/t2can-no-reboot)
- Waveshare support: [YemaoLuo/t2can-universal-unlock](https://github.com/YemaoLuo/t2can-universal-unlock) PR #34
- Hardware: [waveshareteam/ESP32-S3-CAN-2CH](https://github.com/waveshareteam/ESP32-S3-CAN-2CH)

Upstream `LICENSE.txt` and disclaimer are kept; the whole repository stays GPL-3.0.

## Not verified

Nothing here has been validated on a real car. CAN timing, task priorities and the
TWAI/XL2515 parameters are untouched from upstream.
