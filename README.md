# T2CAN · Waveshare ESP32-S3-CAN-2CH

面向 **Waveshare ESP32-S3-CAN-2CH / -2CH-U** 的 T2CAN 固件。双路 CAN、网页控制面板、网页刷机与 OTA 自动回滚、外部 Wi-Fi 接入、0x331 免重启补发。

> ⚠️ 仅供台架测试、代码审阅与研究学习。固件会直接向车辆控制器发送报文，**不要在任何公共道路或可能危及人身、财产安全的场合使用**。接线、配置与合规由使用者自行负责。

## 快速入口

| 我想…… | 去哪 |
|---|---|
| 直接用浏览器刷固件 | [网页刷机页](https://lmiraclel.github.io/t2can-waveshare-2ch/firmware-flashing.html)（Chrome / Edge） |
| 先看看界面长什么样 | [离线演示](https://lmiraclel.github.io/t2can-waveshare-2ch/dashboard-demo-zh.html?previewAp=OFF&previewModel=3&previewTopology=2&previewTurn=1)（纯前端 mock，不连设备） |
| 从零开始接线、刷机、配置 | [完整使用指南](docs/guides/README.zh-CN.md) |
| 查针脚和终端电阻 | [X179 接线说明](docs/guides/WIRING_X179.md) |
| 搞清楚“免重启”是什么 | [0x331 免重启说明](docs/guides/NO_REBOOT.md) |
| 自己编译、发版 | [编译与发布](docs/guides/BUILD.md) · [Release 模板](docs/guides/RELEASE_TEMPLATE.md) |
| 看改了什么 | [变更记录](docs/guides/CHANGELOG.md) |

## 适用硬件

只有一块板：**Waveshare ESP32-S3-CAN-2CH / -2CH-U**（ESP32-S3R8，16 MB Flash + 8 MB OPI PSRAM）。其它板子不保证可用。

| 板上端子 | 控制器 | 固件角色 |
|---|---|---|
| `CAN_1` | ESP32-S3 内置 TWAI（隔离） | **CAN B · Chassis 底盘**（TX=15, RX=16） |
| `CAN_2` | XL2515QF20（MCP2515 兼容，16 MHz） | **CAN A · Body 车身**（CS=17, SCLK=21, MOSI=41, MISO=42） |

面板显示 `CAN A = BODY`、`CAN B = CHASSIS`，和丝印 `CAN_1` / `CAN_2` **顺序相反**，这是正常的。

## 能做什么

- **驾驶辅助** — NAG 提醒抑制与 NAG 模式、ADV EAP、EU UNLOCK、TLSSC 恢复、R79 解锁（实验）
- **功能** — NOA 自动打灯、自动变道、ULC、AP 驾驶档位、视觉限速、电池预热、踏板映射、国家码
- **实验功能** — 总线抓包、诊断
- **系统** — 热点 + 外部 Wi-Fi 共存、网页 OTA 与自动回滚、S3XY 按键配对、设备信息

设置页按「驾驶辅助 / 功能 / 实验功能 / 系统」分段；主题只是追加的 `<style>` 块，删掉即回原版外观。

## 刷写

| 场景 | 用哪个文件 | 偏移 |
|---|---|---|
| 新板 / 救砖 / 第一次 | `*.FULLFLASH.merged.bin`（16 MiB 整片） | `0x0` |
| 已联网，只想升级 | `*.OTA.bin` | `0x10000` |
| 想用浏览器 | 网页刷机页，选串口，等进度条 | 自动 |

整片镜像会清空 NVS（车辆配置、Wi-Fi、S3XY 配对都要重设）；OTA 只写 app 分区，失败会自己回滚。

## 首次上手

1. 连热点 `T2CAN-XXXX`，密码 `12345678`，手机会自动弹出控制面板；没弹就开 `http://192.168.4.1`
2. 选车型（Model 3 旧款 / Model 3 Highland / Model Y Juniper / Model Y L）和拓扑，常规 3/Y 选「车身 + 底盘」
3. 先看首页两路总线到 `LIVE`（`CAN A · BODY` / `CAN B · CHASSIS`），确认在收帧再开功能
4. 少折腾为先：只开 `ADV EAP` 和 `EU UNLOCK`，其余先别动

## 版本与产物

版本号只有一个来源 —— sketch 里的 `#define FW_VERSION "ws2ch-1.0"`。改这一行，tag、产物名、页面显示全跟着走。

产物命名 `<sketch>.<版本>.<语言>.{OTA,FULLFLASH.merged}.bin`，4 个文件传到对应 tag 的 GitHub Release；仓库不存镜像，网页刷机读 `docs/manifest-*.json` 里的 Release 地址。

## 自己编译

macOS / Linux：

```bash
python3 tools/release.py   # 编译中英两版、打包、写 manifest
python3 tools/check.py     # 体检：版本一致性 / manifest / gzip 预算
```

Windows：`powershell -File Compile-T2CAN-Variants.ps1 -ArduinoCli <arduino-cli.exe> -Python <python.exe>`

依赖：Arduino CLI 1.5+、`esp32:esp32@3.3.12`、`autowp-mcp2515@1.3.1`、Python 3 + `zopfli`。产物落在 `Final-Build/`，两个入口文件名一致。

## 许可与来源

- 上游：[06066060606060/t2can-universal-unlock](https://github.com/06066060606060/t2can-universal-unlock)（GPL-3.0）
- 0x331 免重启：[baicyber/t2can-no-reboot](https://github.com/baicyber/t2can-no-reboot)
- Waveshare 支持：[YemaoLuo/t2can-universal-unlock](https://github.com/YemaoLuo/t2can-universal-unlock) PR #34
- 硬件参考：[waveshareteam/ESP32-S3-CAN-2CH](https://github.com/waveshareteam/ESP32-S3-CAN-2CH)

保留上游 `LICENSE.txt` 与免责声明。
