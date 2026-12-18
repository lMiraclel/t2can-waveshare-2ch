# T2CAN · Waveshare ESP32-S3-CAN-2CH

只支持一块板：**Waveshare ESP32-S3-CAN-2CH / -2CH-U**（ESP32-S3R8，16 MB Flash + 8 MB OPI PSRAM）。
固件基于上游 [06066060606060/t2can-universal-unlock](https://github.com/06066060606060/t2can-universal-unlock) v3.30.3，
并入 [baicyber/t2can-no-reboot](https://github.com/baicyber/t2can-no-reboot) 的 0x331 免重启模块，
再加 Waveshare 引脚支持与外部 Wi-Fi（STA）。

> ⚠️ 仅用于台架测试、代码审阅与研究/教育。固件会直接向车辆控制器发送报文，
> **不要在任何公共道路或可能造成人身/财产风险的场合使用**。接线、配置与合规由使用者自行负责。

## 一、这块板子对到固件的哪个总线

| 板上端子 | 控制器 | 固件角色 | 引脚 |
|---|---|---|---|
| `CAN_1` | ESP32-S3 内置 TWAI（经隔离器） | **CAN B · Chassis 底盘** | TX=15, RX=16 |
| `CAN_2` | XL2515QF20（MCP2515 兼容，16 MHz 晶振） | **CAN A · Body 车身** | CS=17, SCLK=21, MOSI=41, MISO=42 |

XL2515 没有复位引脚，`MCP2515_RST = -1`，所有复位都走 SPI（`Can_A.reset()`）。INT（GPIO 18）未使用，驱动轮询。

> **最容易搞混的一点**：控制面板上显示 `CAN A = BODY`、`CAN B = CHASSIS`，
> 而板子丝印是 `CAN_1` / `CAN_2`。两者顺序相反，这是正常的。
> 按下面表的接法，面板显示 `CAN A LIVE BODY · READY` / `CAN B LIVE CHASSIS · RUNNING` 就是对的。

## 二、Model Y X179 诊断口怎么接

来源：Tesla 官方电路参考 `service.tesla.cn` · Model Y · `prog-188` · connector `x179`。
连接器 Tesla PN `1042620-02-A`（住友 `6098-5620`，20 孔），端子 `1099529-00-A`（住友 `8100-3623`，约 0.35 mm²）。

### EAP 用途（推荐）

| 功能 | X179 针脚 | 线色 | 板上端子 |
|---|---:|---|---|
| Chassis CAN H | **13** | DKGN/WH | `CAN_1` H |
| Chassis CAN L | **14** | GN | `CAN_1` L |
| Body CAN H | **9** | BN/WH | `CAN_2` H |
| Body CAN L | **10** | BN | `CAN_2` L |

Party CAN（2/3）不接。

### 接线要点

- `CAN_1` / `CAN_2` 端子只有 **H / L** 两根，**没有 SGND**。隔离侧的参考地是板内的 `SGND`，不要把 X179-20（车身地）接到逻辑地，否则隔离失效。
- **X179-1 不是 12V**，这一孔是空的，别去接电源。
- 双绞线走线，H/L 成对，尽量短；不要和电源线捆在一起。
- **不要在总线中间再并一个 120 Ω**。板上有 `R23`（CAN_1）和 `R30`（CAN_2）两个终端电阻位置，出厂通常不贴；作为中途分支接入时应当**不贴**。只有把模块接在总线物理末端时才需要装。

### 另一种拓扑（扭矩 NAG，没有 Advanced EAP）

| 功能 | X179 | 板上端子 |
|---|---:|---|
| Party CAN H | 2 | `CAN_2` H |
| Party CAN L | 3 | `CAN_2` L |
| Chassis CAN H | 13 | `CAN_1` H |
| Chassis CAN L | 14 | `CAN_1` L |

常规 3/Y 只有两路 CAN，**EAP 与扭矩 NAG 互斥**，只能二选一。

## 三、第一次刷写

### 方式 A：网页刷写（推荐给新板 / 救砖）

打开 GitHub Pages 地址，用 **Chrome / Edge**，点“刷入中文版”，选串口，等进度条走完。
刷写会清空 NVS：车辆配置、Wi-Fi、S3XY 配对都要重设。

### 方式 B：整片镜像线刷

```
esptool.py --chip esp32s3 -p <COM口> write_flash 0x0 T2CAN-Universal-v3.30.3.ws2ch-1.0.zh.FULLFLASH.merged.bin
```

### 方式 C：已能上网时 OTA

控制面板 → 设置 → 固件更新，选 `...ws2ch-1.0.zh.OTA.bin` 上传。只写 app 分区，失败可回滚。

## 四、刷完之后

1. 连 `T2CAN-XXXX` 热点，密码 `12345678`。手机会**自动弹出**控制面板（captive portal）；没弹就手动开 `http://192.168.4.1`。
2. 选车型与拓扑。常规 3/Y 选 **Body + Chassis**。
3. 先在 **Listen-Only** 下确认两路都在收帧，再开注入。
4. 想少折腾：只开 **Advanced EAP** 和 **EU Unlock**，其余（TLSSC、NAG、LAB、FSD 可视化）先别动。

## 五、0x331 免重启（车机不用再手动重启）

### 它解决什么

原版 TLSSC Restore 是“车发一帧 0x331、我们改一帧”的旁路改写。但车机（MCU）只在自己启动时读一次 DAS 配置并锁存：那一刻总线上若没有被改过的 0x331，车机就锁存“封禁”，必须人工重启车机重读。

### 这一版怎么做

把上次补丁过的 0x331 载荷存进 NVS，**每次上电后开 60 秒窗口、以 10 Hz 主动补发**，不等车先发。车自己开始发 0x331（2 秒内有新帧）就立即让位，回到原厂跟随模式。

| 阶段 | 行为 |
|---|---|
| 上电 / CAN B 就绪 | 开窗 60 s，10 Hz 补发（上限 600 帧） |
| 车自己在发 0x331 | 立即停手，改回“车发一帧、改一帧” |
| 60 s 到 | 停止主动补发，只跟随 |
| 0x331 消失 >15 s 后又出现（休眠唤醒） | 重新开窗一次 |
| NVS 没有缓存帧（全新模块） | 什么都不发，不合成帧 |

所以准确说法是：**每次上电 / 每次休眠唤醒补发一次，窗口 60 秒**，不是一直固定发。

### 怎么开

设置 → 危险区，**两个开关都要开**：

- `恢复 TLSSC`
- `封禁车辆 · 0x331 免重启`

下面的“补发状态”会显示 `已激活 · 已补发 N 帧`。

### 第一趟要“学”

全新模块 NVS 里没有载荷，第一次上电不会补发。先正常跑一趟，让车自己发 0x331（TLSSC Restore 关着也会缓存，只是不改总线），载荷落进 NVS；**之后**每次上电前 60 秒就会主动补发。

> 这一版额外修了一个坑：原版只在打开网页轮询状态时才把缓存写进 NVS，也就是说某趟车没开网页，缓存就丢了。现在 web 任务每秒检查一次，不开网页也会落盘。

## 六、外部 Wi-Fi（手机不再断网）

模块自己开热点时，手机连上去就没外网了。现在可以让模块**去连外部 2.4 GHz 网络**：家里路由、车机自带热点、手机热点都行。连上之后手机留在同一网络，一边上网一边开控制面板。

### 用法

控制面板 → 设置 → 无线连接 → **外部 Wi-Fi**：

1. 填 SSID 和密码，点“连接外部 Wi-Fi”。
2. 连上后状态显示 `已连接 · <SSID>`、本机 IP 和信号强度。
3. 手机连同一个热点，访问 `http://t2can.local/` 或那个 IP。

### 设计上的保证

- **自身热点永远保留**（`WIFI_AP_STA`），密码填错也不会把自己锁在外面：旧热点照旧在 `192.168.4.1` 应答。
- 连不上时按 **20 / 40 / 80 秒**退避重试，不在停车时狂扫。
- OTA 期间暂停 STA 维护，不抢带宽。
- 加 mDNS `t2can.local`，并在链路变化时重新绑定，热点和外部网络都能解析。

> 车机热点若开了“客户端隔离”，手机和模块之间会互不可见，这种情况只能用模块自己的热点。

### 和 P4 版的「Wi-Fi 中继」不是同一种做法

ESP32-P4 那套（`VictorHall6055/P4can-universal-noreboot-plus` 的 `p4_uplink.h`）做的是
**NAPT 中继**：模块 AP 保持开着，STA 连上游热点，模块把 AP 侧客户端的流量转发出去
（`WiFi.AP.enableNAPT(true)`、`WiFi.STA.setDefault()`、DHCP 下发本地 DNS）。
好处是手机**不用换网络**，连模块热点也能上网。

这里没有做 NAPT，做的是**同一网络共存**：模块自己作为 STA 加入车机热点或家里路由，
手机也连同一个热点，于是两边各自都有外网；模块在有上行时关闭 DNS 劫持，
不会再像纯 AP 那样把手机的所有域名指到模块。打开 `http://t2can.local/` 或模块的 IP 即可。

| | 本仓库（AP_STA 共存） | P4 版（NAPT 中继） |
|---|---|---|
| 手机连谁 | 同一个上游热点 | 模块自己的热点 |
| 谁转发流量 | **没有人转发**，手机直接用上游路由 | 模块转发 |
| 断网风险 | 上游热点挂了，两边一起没网 | 上游挂了，手机仍连模块但没外网 |
| 救砖通道 | 模块热点始终在 `192.168.4.1` | 同一个热点，NAPT 失败时仍可访问 |
| 额外复杂度 | 低（无 NAPT/DHCP/DNS 代理） | 高（NAT、DHCP DNS、网段冲突检测） |

稳定性优先时选左边：少一层转发就少一类故障；代价是手机要连车机/家里的热点。
如果明确希望“手机连模块热点也能上网”，才需要 NAPT，那要另外移植，不在本版范围内。

## 七、稳定性设计（这一版新增）

### 界面与在线演示

控制面板改成 iOS 分组卡片风格：设置页是白卡片 + 彩色图标块，首页功能项是两列卡片，
底部导航是悬浮胶囊。设置页顶部多了一排
`全部 / 驾驶辅助 / 变道与转向 / R79 解锁 / 车身与舒适 / 实验室 / 系统` 筛选条，
只是隐藏行，不改任何设置值。

不想先刷机也可以看界面：GitHub Pages 上有 **`dashboard-demo.html` 离线控制台**
（中文版 / 英文版各一份）。纯前端 mock，不连接任何设备。

> 主题只是一个追加的 `<style>` 块，删除即回到原版外观；元素 id、路由与事件处理器一个没动。

### OTA 回滚

核心带 `CONFIG_APP_ROLLBACK_ENABLE`，但默认会在 `setup()` 之前就把新镜像标记为有效，等于没有保护。这一版接管 `verifyRollbackLater()`，让新镜像保持 `PENDING_VERIFY`，**同时满足**才确认：

1. 运行满 30 秒；
2. 启动走过了 CAN 初始化和 web 任务。

任何在那之前的复位（panic、看门狗、掉电）都会让 bootloader 下次启动回到旧固件。也就是说刷坏了不是“模块变砖”，而是**自己退回上一版**。

主动重启（改配置、恢复出厂、OTA 完成）之前都会先确认，避免把好镜像回滚掉。

### 热点自动弹出

连上 `T2CAN-XXXX` 后，DNS 把所有域名解析到模块，系统探测请求 302 到控制面板，手机自动弹出页面。已经打开过面板的客户端，Apple 探测返回 Success，避免 iPhone 因为“无外网”把 Wi-Fi 丢掉。**只在热点模式下运行**，走外部 Wi-Fi 时 DNS 不会被劫持。

### 其它

- 编译核心固定 `esp32:esp32@3.3.12`，库固定 `autowp-mcp2515@1.3.1`。
- 发布脚本 `tools/release.py` 做三件事：尺寸、`esptool image-info` 段校验、关键功能符号/字符串校验。
- 每个产物出 SHA-256，写进 `manifest.json`。

## 八、自己编译

```
powershell -File Compile-T2CAN-Variants.ps1 -ArduinoCli <arduino-cli.exe> -Python <python.exe>
```

或直接跑发布脚本：

```
python tools/release.py --arduino-cli <arduino-cli.exe> --esptool <esptool.exe> --boot-app0 <核心目录>/tools/partitions/boot_app0.bin
```

依赖：Arduino CLI 1.5+、`esp32:esp32@3.3.12`、`autowp-mcp2515@1.3.1`、Python 3 + `zopfli`。

## 九、法务与来源

- 上游：[06066060606060/t2can-universal-unlock](https://github.com/06066060606060/t2can-universal-unlock)（GPL-3.0）
- 免重启：[baicyber/t2can-no-reboot](https://github.com/baicyber/t2can-no-reboot)
- Waveshare 支持：[YemaoLuo/t2can-universal-unlock](https://github.com/YemaoLuo/t2can-universal-unlock) PR #34
- 硬件参考：[waveshareteam/ESP32-S3-CAN-2CH](https://github.com/waveshareteam/ESP32-S3-CAN-2CH)

保留上游 LICENSE 与免责声明。本仓库分发成品与本次改动源码，仅供研究 / 教育用途。
