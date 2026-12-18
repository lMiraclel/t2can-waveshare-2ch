# T2CAN · Waveshare ESP32-S3-CAN-2CH

[English](README.en.md)

面向 **Waveshare ESP32-S3-CAN-2CH / -2CH-U** 的 T2CAN 固件。提供双路 CAN、网页控制面板、OTA 更新与回滚、外部 Wi-Fi 接入，以及 0x331 免重启补发功能。

## 快速访问
- [网页刷写固件](https://lmiraclel.github.io/t2can-waveshare-2ch/firmware-flashing.html)
- [仪表离线演示](https://lmiraclel.github.io/t2can-waveshare-2ch/dashboard-demo-zh.html?previewAp=OFF&previewModel=3&previewTopology=2&previewTurn=1)
- [中文完整教程](docs/guides/README.zh-CN.md) 
- [X179 接线说明](docs/guides/WIRING_X179.md) 
- [0x331 免重启说明](docs/guides/NO_REBOOT.md)
- [变更记录](docs/guides/CHANGELOG.md) 
- [编译指南](docs/guides/BUILD.md)

## 适用硬件

仅支持 Waveshare ESP32-S3-CAN-2CH / -2CH-U（ESP32-S3R8，16 MB Flash、8 MB OPI PSRAM）。板上 `CAN_1` 对应固件 CAN B（Chassis），`CAN_2` 对应 CAN A（Body）；接线前请先看 X179 接线说明。

> ⚠️ 仅供台架测试、代码审阅及研究学习。固件会向车辆 CAN 总线发送报文；请勿在公共道路或可能危及人身、财产安全的环境中使用。
