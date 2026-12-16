# T2CAN · Waveshare ESP32-S3-CAN-2CH 构建与发布说明

## 固定依赖

| 项目 | 值 |
|---|---|
| Arduino CLI | 1.6.0 |
| 核心 | `esp32:esp32@3.3.12` |
| 库 | `autowp-mcp2515@1.3.1` |
| FQBN | `esp32:esp32:esp32s3:FlashSize=16M,PartitionScheme=app3M_fat9M_16MB,USBMode=hwcdc,CDCOnBoot=cdc,PSRAM=opi,LoopCore=1,EventsCore=1` |
| 额外宏 | `-DBOARD_WAVESHARE_S3_CAN_2CH` |

`PSRAM=opi` 必须显式给出。这块板是 ESP32-S3R8（8 MB 八线 PSRAM），菜单默认的 quad 会让
固件起不来。

## 一次生成全部产物

```powershell
python tools/release.py `
  --arduino-cli <arduino-cli.exe> `
  --esptool <esptool.exe> `
  --boot-app0 <esp32核心目录>/tools/partitions/boot_app0.bin `
  --jobs 0 `
  --out dist
```

脚本做的事：

1. 按语言从 `web/dashboard_source_en.html` / `web/dashboard_source_zh.html` 生成 dashboard header，不修改源文件；
2. 两个变体各编译一次；
3. 校验：镜像大小、`esptool image-info` 段、必须存在的函数符号与功能字符串；
4. 生成整片镜像（`esptool merge-bin`，`0x0` 起）；
5. 写 `dist/manifest.json`（字节数与 SHA-256）。

任何一项校验失败都会非零退出，不会产出“看起来成功”的包。

### 校验为什么要看字符串

单调用点的 `static` 函数会被内联，`.text` 里没有符号。所以 `REQUIRED_SYMBOLS` 只列出
多处调用的函数；单点函数改用“只有它才会写出的字符串”证明（例如
`<BODY>Success</BODY>`、`webLoopMaxGapMs`、`331replay`）。

## 只编一个语言（调试用）

```powershell
powershell -File Compile-T2CAN-Variants.ps1 -ArduinoCli <arduino-cli.exe> -Python <python.exe>
```

默认 `--jobs 0` / `-Jobs 0` 会让 Arduino CLI 自动使用检测到的 CPU 核心数；可传入 `4` 等正整数限制并行编译任务数。

产物在 `Final-Build/`，命名 `*.ws2ch.OTA.bin` / `*.ws2ch.FULLFLASH.merged.bin`。

## 发布清单

1. `dist/` 四个 bin + `manifest.json` 上传到 GitHub Release（tag `v3.30.3-ws2ch.3`）；
2. `gh-pages` 分支放 `docs/` 的内容（`docs/` 作为 Pages 发布目录；刷写器在站点根路径 `/`，manifest 中固件路径相对 `bin/`）；
3. GitHub Pages 指向 `gh-pages` 根。

## 发布前的硬性检查

- [ ] 两个变体都过了 `release.py` 的全部校验；
- [ ] `docs/bin/factory-*.bin` 与 `dist/*.factory.bin` 的 SHA-256 一致；
- [ ] `docs/manifest-*.json` 里的 `offset` 是 `0`（整片镜像）；
- [ ] `docs/guides/README.zh-CN.md` 里的接线表与 `WIRING_X179.md` 一致；
- [ ] 明确写出“未在真车验证”。

## 不要做的事

- 不要为了“更实时”去调 CAN 任务优先级或循环节拍；上游的时序是唯一被验证过的部分。
- 不要在 `loop()` 主干里加阻塞调用；`loop()` 只做 1 秒节拍。
- 不要把 `WiFi.mode()` 从 `WIFI_AP_STA` 改成 `WIFI_STA`：热点是唯一的救砖通道。
