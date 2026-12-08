# Model Y X179 诊断口接线（Tesla 官方电路参考）

来源：Tesla `service.tesla.cn` · Model Y · `prog-188` · connector `x179`
（`/ElectricalReference/prog-188/connector/x179/`，cavity 2/3/9/10/13/14/20）。

实物件号：

- 连接器 Tesla PN **`1042620-02-A`**（住友 **`6098-5620`**，20 孔）
- 端子 Tesla PN **`1099529-00-A`**（住友 **`8100-3623`**，线径约 0.35 mm²）

## X179 引脚表（只列与本项目相关的孔）

| 孔位 | 官方名称 | 线色 | 含义 |
|---:|---|---|---|
| 1 | — | — | **空位，不是 +12V，不要接** |
| 2 | Party CAN P | YE/LTBU | Party CAN H |
| 3 | Party CAN N | YE | Party CAN L |
| 9 | BD CAN P | BN/WH | Body CAN H |
| 10 | BD CAN N | BN | Body CAN L |
| 13 | CH CAN P | DKGN/WH | Chassis CAN H |
| 14 | CH CAN N | GN | Chassis CAN L |
| 20 | GND | BK | 车身地（**不要接到模块逻辑地**） |

## 接法一：Advanced EAP（常规 3/Y，推荐）

| 信号 | X179 | Waveshare 端子 |
|---|---:|---|
| Chassis CAN H | **13** | `CAN_1` · H |
| Chassis CAN L | **14** | `CAN_1` · L |
| Body CAN H | **9** | `CAN_2` · H |
| Body CAN L | **10** | `CAN_2` · L |

Party CAN（2/3）不接。

## 接法二：扭矩 NAG（没有 Advanced EAP 时）

| 信号 | X179 | Waveshare 端子 |
|---|---:|---|
| Party CAN H | **2** | `CAN_2` · H |
| Party CAN L | **3** | `CAN_2` · L |
| Chassis CAN H | **13** | `CAN_1` · H |
| Chassis CAN L | **14** | `CAN_1` · L |

常规 3/Y 只有两路 CAN，**EAP 与扭矩 NAG 互斥**，只能二选一。

## 为什么 `CAN_1` 在面板上显示成 `CAN B`

| 板上丝印 | 控制器 | 固件角色 |
|---|---|---|
| `CAN_1` | ESP32-S3 内置 TWAI（经隔离器） | **CAN B · Chassis** |
| `CAN_2` | XL2515QF20（MCP2515 兼容，16 MHz） | **CAN A · Body** |

面板按固件角色命名，所以和丝印顺序相反。接对线之后应当看到：

```
CAN A LIVE BODY · READY
CAN B LIVE CHASSIS · RUNNING
```

如果两路反过来（A 显示 CHASSIS），说明 9/10 与 13/14 接反了，不是固件问题。

## 接线硬性要求

- **不要接 X179-1**：这一孔是空的，官方电路图里没有 +12V。
- **不要把 X179-20 接到模块的逻辑地**：模块两侧是隔离的，隔离侧的参考地是板内 `SGND`；把车身地并到逻辑地会让隔离失效，还可能把总线噪声带进 MCU。
- 端子上只有 **H / L**，没有 SGND 引出，这是正常的。
- 双绞线成对走线、尽量短，不要和电源线捆在一起。
- **不要在总线中间再并 120 Ω**。板上有 `R23`（`CAN_1`）和 `R30`（`CAN_2`）两个终端电阻位，出厂通常不贴；作为中途分支接入时应当保持不贴。只有模块接在总线物理末端时才装。
- 模块由 USB 或车上的常电供电时，注意共地只走隔离侧，不要额外飞一根地线。

## 上车前的自检顺序

1. 只插 USB，不接车：控制面板能打开，`CAN A / CAN B` 都显示 `READY`。
2. 接上 X179，开 **Listen-Only**：两路都应有帧，且 `trafficAgeMs` 在几百毫秒内。
3. 看 `CAN A` 是否是 BODY、`CAN B` 是否是 CHASSIS；反了就检查 9/10 与 13/14。
4. 两路都稳定收帧之后，再逐个打开功能。
