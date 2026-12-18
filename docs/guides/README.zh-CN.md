# T2CAN 使用指南 · Waveshare ESP32-S3-CAN-2CH

这是 [T2CAN](../../README.md) 的完整手册：接线 → 刷机 → 配置 → 常见问题。只想赶紧刷个固件，直接去[网页刷机页](https://lmiraclel.github.io/t2can-waveshare-2ch/firmware-flashing.html)。

固件基于上游 [06066060606060/t2can-universal-unlock](https://github.com/06066060606060/t2can-universal-unlock) v3.30.3，并入 [baicyber/t2can-no-reboot](https://github.com/baicyber/t2can-no-reboot) 的 0x331 免重启模块，再加 Waveshare 引脚支持与外部 Wi-Fi（STA）。

> ⚠️ 仅用于台架测试、代码审阅与研究 / 教育。固件会直接向车辆控制器发送报文，**不要在任何公共道路或可能造成人身 / 财产风险的场合使用**。

## 一、这块板对到哪个总线

只支持 **Waveshare ESP32-S3-CAN-2CH / -2CH-U**（ESP32-S3R8，16 MB Flash + 8 MB OPI PSRAM）。

| 板上端子 | 控制器 | 固件角色 | 引脚 |
|---|---|---|---|
| `CAN_1` | ESP32-S3 内置 TWAI（经隔离器） | **CAN B · Chassis 底盘** | TX=15, RX=16 |
| `CAN_2` | XL2515QF20（MCP2515 兼容，16 MHz 晶振） | **CAN A · Body 车身** | CS=17, SCLK=21, MOSI=41, MISO=42 |

XL2515 没有复位引脚（`MCP2515_RST = -1`），复位都走 SPI；INT（GPIO 18）不接，驱动轮询。

> **最容易搞混的一点**：面板显示 `CAN A = BODY`、`CAN B = CHASSIS`，丝印却是 `CAN_1` / `CAN_2`，顺序相反是正常的。按下表接好，面板上 `CAN A · BODY` 与 `CAN B · CHASSIS` 都显示 `LIVE` 就对了。

## 二、Model Y X179 诊断口怎么接

来源：Tesla 官方电路参考 `service.tesla.cn` · Model Y · `prog-188` · connector `x179`。连接器 Tesla PN `1042620-02-A`（住友 `6098-5620`，20 孔），端子 `1099529-00-A`（住友 `8100-3623`，约 0.35 mm²）。细节见 [WIRING_X179.md](WIRING_X179.md)。

### EAP 用途（推荐）

| 功能 | X179 针脚 | 线色 | 板上端子 |
|---|---:|---|---|
| Chassis CAN H | **13** | DKGN/WH | `CAN_1` H |
| Chassis CAN L | **14** | GN | `CAN_1` L |
| Body CAN H | **9** | BN/WH | `CAN_2` H |
| Body CAN L | **10** | BN | `CAN_2` L |

Party CAN（2 / 3）不接。

### 另一种拓扑：扭矩 NAG（没有 ADV EAP）

| 功能 | X179 | 板上端子 |
|---|---:|---|
| Party CAN H / L | 2 / 3 | `CAN_2` H / L |
| Chassis CAN H / L | 13 / 14 | `CAN_1` H / L |

常规 3/Y 只有两路 CAN，**EAP 与扭矩 NAG 互斥**，只能二选一。

### 接线要点

- 端子只有 **H / L**，**没有 SGND**。隔离侧参考地是板内 `SGND`，不要把 X179-20（车身地）接到逻辑地，否则隔离失效。
- **X179-1 不是 12V**，那孔是空的，别接电源。
- 双绞线成对走，尽量短，不和电源线捆一起。
- **不要在中途再并 120 Ω**。板上 `R23`（`CAN_1`）、`R30`（`CAN_2`）两个终端电阻位出厂通常不贴；作为中途分支接入时应保持不贴，只有模块装在总线物理末端才需要装。

## 三、刷写

| 场景 | 文件 | 偏移 | 备注 |
|---|---|---|---|
| 新板 / 救砖 / 第一次 | `*.zh.FULLFLASH.merged.bin`（16 MiB 整片） | `0x0` | 清空 NVS：车辆配置、Wi-Fi、S3XY 配对都要重设 |
| 已联网，只升级固件 | `*.zh.OTA.bin` | `0x10000` | 只写 app 分区，失败自动回滚 |
| 手边只有浏览器 | 网页刷机页选串口 | 自动 | 需要 Chrome / Edge |

网页刷写：

1. 打开[刷机页](https://lmiraclel.github.io/t2can-waveshare-2ch/firmware-flashing.html)，点「刷入中文版」。
2. 选串口（macOS 是 `/dev/cu.usbmodem*`，Windows 是 `COMx`），确认。
3. 进度条走完自动重启，页面版本号来自 `docs/manifest-zh.json`。

命令行线刷整片：

```bash
esptool.py --chip esp32s3 -p <串口> write_flash 0x0 T2CAN-Universal-v3.30.3.ws2ch-1.1.zh.FULLFLASH.merged.bin
```

OTA：控制面板 → 设置 → 固件更新 → 选 `*.zh.OTA.bin` 上传。

> 镜像不在仓库里，网页读 `docs/manifest-*.json` 里的 GitHub Release 地址。若刷机页能开、点刷写报 404，说明对应 tag 的 Release 还没传资产。

## 四、刷完之后

1. 连热点 `T2CAN-XXXX`（`T2CAN-` 加 MAC 后两字节），密码 `12345678`。手机通常会**自动弹出**面板；没弹就手动开 `http://192.168.4.1`。
2. 选车型（Model 3 旧款 / Model 3 Highland / Model Y Juniper / Model Y L）和拓扑，常规 3/Y 选「车身 + 底盘」，另一种是「PARTY + 底盘」（扭矩 NAG 拓扑）。
3. 看首页两路总线状态：`CAN A · BODY` / `CAN B · CHASSIS` 的数值变成 `LIVE` 才说明在收帧，此时再逐项开功能。
4. 想少折腾：只开 `ADV EAP` 和 `EU UNLOCK`，其余（TLSSC、NAG、实验功能、FSD 可视化）先别动。

## 五、0x331 免重启

### 它解决什么

原版 TLSSC Restore 是“车发一帧 0x331、我们改一帧”的旁路改写。但车机（MCU）只在自己启动时读一次 DAS 配置并锁存：那一刻总线上若没有被改过的 0x331，车机就锁存“封禁”，必须人工重启车机重读。

### 这一版怎么做

把上次补丁过的 0x331 载荷存进 NVS，**每次上电后开 60 秒窗口、前 5 秒 20 Hz 之后 10 Hz 主动补发**，不等车先发；车自己开始发 0x331（6 秒内有新帧）就立即让位，回到原厂跟随模式。

| 阶段 | 行为 |
|---|---|
| 上电 / CAN B 就绪 | 开窗 60 s，前 5 s 20 Hz、之后 10 Hz（上限 600 帧） |
| 车自己在发 0x331（6 秒内有新帧） | 立即停手，改回“车发一帧、改一帧” |
| 60 s 到 | 停止主动补发，只跟随 |
| 0x331 消失 >6 s 后又出现（休眠唤醒） | 重新开窗一次 |
| 上电窗口之外再开窗 | 每个上电周期最多 3 次，超出只计数 |
| CAN 任务停顿 >500 ms | 作废本轮静默判据，不算唤醒 |
| NVS 没有缓存帧（全新模块） | 什么都不发，不合成帧 |

准确说法：**每次上电 / 每次休眠唤醒补发一次，窗口 60 秒**，不是一直固定发。

### 怎么开

设置 → 危险区，两个开关都要开：`恢复 TLSSC`、`封禁车辆 · 0x331 免重启`。下方“补发状态”会显示 `已激活 · 已补发 N 帧`。

### 第一趟要“学”

全新模块 NVS 里没有载荷，第一次上电不会补发。先正常跑一趟，让车自己发 0x331（TLSSC Restore 关着也会缓存，只是不改总线），载荷落进 NVS；**之后**每次上电前 60 秒就会主动补发。

> 这一版修了原版一个坑：原版只在打开网页轮询状态时才把缓存写进 NVS，某趟车没开网页缓存就丢了。现在 web 任务每秒检查一次，不开网页也会落盘。

## 六、外部 Wi-Fi（手机不再断网）

模块自己开热点时，手机连上去就没外网。现在可以让模块**去连外部 2.4 GHz 网络**（家里路由、车机热点、手机热点都行），手机留在同一网络，一边上网一边开面板。

用法：控制面板 → 设置 → 无线连接 → **外部 Wi-Fi**，填 SSID 和密码 → 「连接外部 Wi-Fi」。连上后显示 `已连接 · <SSID>`、本机 IP 和信号强度；手机连同一热点，访问 `http://t2can.local/` 或那个 IP。

设计上的保证：

- **自身热点永远保留**（`WIFI_AP_STA`），密码填错也不会把自己锁在外面，旧热点照旧在 `192.168.4.1` 应答。
- 连不上时按 **20 / 40 / 80 秒**退避重试，不在停车时狂扫。
- OTA 期间暂停 STA 维护，不抢带宽。
- 加了 mDNS `t2can.local`，链路变化时重新绑定，热点和外部网络都能解析。

> 车机热点若开了“客户端隔离”，手机和模块互不可见，这种情况只能用模块自己的热点。

**为什么不做 NAPT 中继**：P4 那套（`VictorHall6055/P4can-universal-noreboot-plus` 的 `p4_uplink.h`）把 AP 侧流量转发出去，手机连模块热点也能上网，代价是 NAT、DHCP DNS 代理、网段冲突检测一整套复杂度。这里选的是**同网共存**：模块作为 STA 加入上游，手机也连上游，没人转发流量，少一层就少一类故障；代价是手机要连车机 / 家里的热点。

## 七、稳定性设计

**OTA 回滚** — 核心带 `CONFIG_APP_ROLLBACK_ENABLE`，但默认在 `setup()` 之前就把新镜像标为有效，等于没保护。这一版接管 `verifyRollbackLater()`，让新镜像保持 `PENDING_VERIFY`，**同时满足**才确认：运行满 30 秒、且启动走过了 CAN 初始化和 web 任务。任何在那之前的复位（panic、看门狗、掉电）都会让 bootloader 回到旧固件。主动重启（改配置、恢复出厂、OTA 完成）前都会先确认，避免把好镜像回滚掉。

**热点自动弹出** — 连上 `T2CAN-XXXX` 后 DNS 把域名指到模块，探测请求 302 到面板；已经打开过面板的客户端，Apple 探测返回 Success，避免 iPhone 因为“无外网”丢掉 Wi-Fi。只在热点模式下运行，走外部 Wi-Fi 时 DNS 不劫持。

**界面** — iOS 分组卡片风格，设置页按「驾驶辅助 / 功能 / 实验功能 / 系统」分段；主题只是追加的 `<style>` 块，删掉即回原版外观，元素 id、路由、事件处理器都没动。

**不想先刷机** — Pages 上有离线控制台演示（[中文](https://lmiraclel.github.io/t2can-waveshare-2ch/dashboard-demo-zh.html) / [英文](https://lmiraclel.github.io/t2can-waveshare-2ch/dashboard-demo-en.html)），纯前端 mock，不连设备。

## 八、自己编译与发版

版本号只有一个来源：sketch 里的 `#define FW_VERSION "ws2ch-1.1"`。tag、产物名、页面显示、manifest 全部跟着它走，别处不用手改。

macOS / Linux：

```bash
python3 tools/release.py            # 编译中英两版、打包、写 manifest
python3 tools/release.py --check    # 只编译校验、不写产物
python3 tools/check.py              # 版本一致性 / manifest / gzip 预算
python3 tools/sync_installer.py --check   # 刷机页 manifest 是否指向对的 Release
```

Windows：

```powershell
powershell -File Compile-T2CAN-Variants.ps1 -ArduinoCli <arduino-cli.exe> -Python <python.exe>
```

依赖：Arduino CLI 1.5+、`esp32:esp32@3.3.12`、`autowp-mcp2515@1.3.1`、Python 3 + `zopfli`。产物落在 `Final-Build/`：`<sketch>.<版本>.<语言>.{OTA,FULLFLASH.merged}.bin`，附 `manifest.json` 记录大小与 SHA-256。发版流程、CI 与 Release 步骤见 [BUILD.md](BUILD.md)，说明文案用 [RELEASE_TEMPLATE.md](RELEASE_TEMPLATE.md)。

## 九、常见问题

| 现象 | 原因 / 处理 |
|---|---|
| 刷机页打得开，点刷写 404 | 对应 tag 的 Release 缺整片资产；确认 4 个文件都上传了 |
| 刷完车机配置全没了 | 整片镜像清 NVS，属正常；重设车辆配置与 Wi-Fi |
| 连上热点不弹面板 | iPhone 关掉“专用 Wi-Fi 地址”或直接开 `http://192.168.4.1` |
| 面板只在热点下能开 | 走外部 Wi-Fi 时 DNS 不劫持，用 IP 或 `t2can.local` |
| 外部 Wi-Fi 连不上 | 检查是否 5 GHz 专用 SSID、密码、客户端隔离；模块会按 20/40/80 秒重试 |
| 新固件起不来 | 30 秒 / 初始化没走完的复位会自动回滚到上一版 |
| OTA 后设置被重置 | OTA 不动 NVS；若重置过，重新配置即可 |

## 十、来源与许可

- 上游：[06066060606060/t2can-universal-unlock](https://github.com/06066060606060/t2can-universal-unlock)（GPL-3.0）
- 免重启：[baicyber/t2can-no-reboot](https://github.com/baicyber/t2can-no-reboot)
- Waveshare 支持：[YemaoLuo/t2can-universal-unlock](https://github.com/YemaoLuo/t2can-universal-unlock) PR #34
- 硬件参考：[waveshareteam/ESP32-S3-CAN-2CH](https://github.com/waveshareteam/ESP32-S3-CAN-2CH)

保留上游 `LICENSE.txt` 与免责声明。本仓库分发成品与本次改动源码，仅供研究 / 教育用途。
