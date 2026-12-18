# T2CAN · Waveshare ESP32-S3-CAN-2CH

面向 **Waveshare ESP32-S3-CAN-2CH / -2CH-U** 的 T2CAN 固件：从 Model 3/Y 的 X179 诊断口接两路 CAN，网页面板读写、网页刷机、OTA 自动回滚、外部 Wi-Fi 接入、0x331 免重启补发。

> ⚠️ 仅供台架测试、代码审阅与研究学习。固件会直接向车辆控制器发送报文，**不要在任何公共道路、公共停车场或载人场合使用**。接线、配置与合规由使用者自行负责。

## 两路 CAN，两个角色

X179 上并排走的对内总线速率都是 **500 kbit/s**，改不了也不该改。本板两个通道分别对应：

| 通道 | 端子 | 控制器 | 车上总线 | 管什么 |
|---|---|---|---|---|
| **CAN A · BODY** | `CAN_2` | XL2515QF20（MCP2515 兼容，16 MHz） | 车身 CAN（X179-9/10） | 灯光、门锁、雨刮、座椅、车身控制器 |
| **CAN B · CHASSIS** | `CAN_1` | ESP32-S3 内置 TWAI（经隔离器） | 底盘 CAN（X179-13/14） | 转向（EPS）、制动、召唤 |

面板里的拓扑只有两项，跟你实际接的两路线一致：

| 拓扑 | CAN A（`CAN_2`） | CAN B（`CAN_1`） | 能开什么 |
|---|---|---|---|
| **车身 CAN + 底盘 CAN**（推荐） | 车身 VH | 底盘 CH | ADV EAP、EU Unlock、R79、转向灯相关 |
| **PARTY CAN + 底盘 CAN** | 智驾 PARTY | 底盘 CH | Nag-killer、R79 |

`CAN_2` 一次只能接一套总线，所以两种拓扑**互斥**；面板里选哪一个，决定哪一路参与收发。

## 快速入口

| 我想…… | 去哪 |
|---|---|
| 直接用浏览器刷固件 | [网页刷机页](https://lmiraclel.github.io/t2can-waveshare-2ch/firmware-flashing.html)（Chrome / Edge） |
| 先看看界面长什么样 | [离线演示](https://lmiraclel.github.io/t2can-waveshare-2ch/dashboard-demo-zh.html?previewAp=OFF&previewModel=3&previewTopology=2&previewTurn=1)（纯前端 mock，不连设备） |
| 从零开始接线、刷机、配置 | [完整使用指南](docs/guides/README.zh-CN.md) |
| 查针脚、面视图和终端电阻 | [X179 接线说明](docs/guides/WIRING_X179.md) |
| 搞清楚「免重启」是什么 | [0x331 免重启说明](docs/guides/NO_REBOOT.md) |
| 自己编译、发版 | [编译与发布](docs/guides/BUILD.md) · [Release 模板](docs/guides/RELEASE_TEMPLATE.md) |
| 看改了什么 | [变更记录](docs/guides/CHANGELOG.md) |

## 硬件

**Waveshare ESP32-S3-CAN-2CH / -2CH-U**（ESP32-S3R8，16 MB Flash + 8 MB OPI PSRAM）。其它板子不保证可用。

| 板上端子 | 控制器 | 固件角色 | 引脚 |
|---|---|---|---|
| `CAN_1` | ESP32-S3 内置 TWAI（经隔离器） | **CAN B · Chassis 底盘** | TX=15, RX=16 |
| `CAN_2` | XL2515QF20（MCP2515 兼容，16 MHz） | **CAN A · Body 车身** | CS=17, SCLK=21, MOSI=41, MISO=42 |

面板显示 `CAN A = BODY`、`CAN B = CHASSIS`，和丝印 `CAN_1` / `CAN_2` **顺序相反**，这是正常的。

板上有 `R23`（`CAN_1`）和 `R30`（`CAN_2`）两个 120 Ω 终端电阻位，**出厂不贴，接车时也不要贴**：X179 对应针位在整车断电时量应为 **≈60 Ω**（车上两端 120 Ω 并联）。模块再并一个 120 Ω 会掉到约 40 Ω，直接引起 bus-off。

## 能做什么

- **驾驶辅助** — NAG 提醒抑制与 NAG 模式、ADV EAP、EU UNLOCK、TLSSC 恢复、R79 解锁（实验）
- **功能** — NOA 自动打灯、自动变道、ULC、AP 驾驶档位、视觉限速、电池预热、踏板映射、国家码
- **实验功能** — 总线抓包、诊断
- **系统** — 热点 + 外部 Wi-Fi 共存、网页 OTA 与自动回滚、S3XY 按键配对、设备信息

设置页按「驾驶辅助 / 功能 / 实验功能 / 系统」分段；主题只是追加的 `<style>` 块，删掉即回原版外观。

**TLSSC 恢复不要去碰**：它会让未解除封锁的车辆当场被封，风险最高的一档。

## 刷写

| 场景 | 用哪个文件 | 偏移 | 工具 |
|---|---|---|---|
| 新板 / 救砖 / 第一次 | `*.FULLFLASH.merged.bin`（16 MiB 整片） | `0x0` | 网页刷机页，或 esptool |
| 已联网，只想升级 | `*.OTA.bin` | `0x10000` | 面板里的 Upload firmware |
| 想用浏览器 | 网页刷机页选串口，等进度条 | 自动 | 不需要装驱动（CDC） |

命令行整片刷写（Windows，`COM5` 换成你的口）：

```powershell
python -m esptool --chip esp32s3 -p COM5 -b 460800 write_flash --flash_mode qio --flash_size 16MB 0x0 T2CAN-Universal-v3.30.3.ws2ch-1.1.zh.FULLFLASH.merged.bin
```

芯片型号和 Flash 容量必须与本板一致（`esp32s3` + `16MB`）；别处抄来的 `--chip` / `--flash_size` 直接改过来用，写错要么报错要么变砖。

整片镜像会清空 NVS（车辆配置、Wi-Fi、S3XY 配对都要重设）；OTA 只写 app 分区，失败会自己回滚。

## 首次上手

1. 连热点 `T2CAN-XXXX`，密码 `12345678`，手机会自动弹出控制面板；没弹就开 `http://192.168.4.1`
2. 选车型和拓扑。2021 款 Model Y（中国产 VIN 以 LRW 开头）选 **「Model Y 旧款」**；车型选错，固件会停在「安全锁定」，一个功能都不会生效。转向控制方式（拨杆 / 方向盘按键）只在 **Model 3 Highland** 下追问，旧款 3/Y 没有这一步
3. 拓扑只有两项：**「车身 CAN + 底盘 CAN」** 或 **「PARTY CAN + 底盘 CAN」**，跟你实际接的两路线一致
4. 先看首页两路总线到 `LIVE`（`CAN A · BODY` / `CAN B · CHASSIS`），确认在收帧再开功能
5. 少折腾为先：只开 `ADV EAP` 和 `EU UNLOCK`，其余先别动

## 供电

- **首选手套箱 USB-A → USB-C**（副驾手套箱左侧那个口）：改线为零、可逆，车辆休眠后自动断电，不亏小电瓶
- 备选：X181（OBD-II，主驾脚坑上方、仪表台下沿）**16 脚 ACC 12 V** → 降压到 5 V，串 1 A 保险丝，线径 ≥0.5 mm²
- 整机典型约 0.25 A，Wi-Fi 发射冲高约 0.6 A，5 V 供电给足 1 A；低于 4.6 V 会出现反复重启
- **不要用 X181 的 3 / 11 脚取电**：这两脚是诊断以太网 RX+/RX−

## 安全红线

1. 只在台架或封闭私有场地测试，公共道路一次都不行
2. X179 断电插拔：中控屏「安全 → 关闭电源」，等 **8–10 分钟**整车休眠，再动插头
3. 手上永远留一个独立断电手段：拔 USB（或拔 X181 取电线）
4. 车辆静止、P 档、脚踩刹车时才逐项开功能
5. 转向、ABS 报错或车辆行为异常，**立刻停止注入**，断电、恢复原状、读 DTC

## 版本与产物

版本号只有一个来源 —— sketch 里的 `#define FW_VERSION "ws2ch-1.1"`。改这一行，tag、产物名、页面显示全跟着走。

产物命名 `<sketch>.<版本>.<语言>.{OTA,FULLFLASH.merged}.bin`，4 个文件加 `manifest.json` 传到对应 tag 的 GitHub Release；仓库不存镜像，网页刷机读 `docs/manifest-*.json` 里指向 Pages 同源 `docs/bin/factory-<语言>-<版本>.bin` 的路径（由 `.github/workflows/pages.yml` 在部署前从 Release 拉取）。

## 自己编译

macOS / Linux：

```bash
python3 tools/release.py   # 编译中英两版、打包、写 manifest
python3 tools/check.py     # 体检：版本一致性 / manifest 同源 / 内嵌面板语言 / gzip 预算
```

Windows：

```powershell
cd C:\Users\lujih\CLionProjects\t2can-waveshare-2ch
.\.venv\Scripts\python.exe tools\release.py
.\.venv\Scripts\python.exe tools\check.py
```

依赖：Arduino CLI 1.5+、`esp32:esp32@3.3.12`、`autowp-mcp2515@1.3.1`、Python 3 + `zopfli`。产物落在 `Final-Build/`。

## 许可与来源

- 上游固件：[06066060606060/t2can-universal-unlock](https://github.com/06066060606060/t2can-universal-unlock)（GPL-3.0）
- 0x331 免重启：[baicyber/t2can-no-reboot](https://github.com/baicyber/t2can-no-reboot)
- Waveshare 支持：[YemaoLuo/t2can-universal-unlock](https://github.com/YemaoLuo/t2can-universal-unlock) PR #34
- 硬件参考：[waveshareteam/ESP32-S3-CAN-2CH](https://github.com/waveshareteam/ESP32-S3-CAN-2CH)

保留上游 `LICENSE.txt` 与免责声明。
