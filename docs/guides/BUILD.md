# T2CAN · Waveshare ESP32-S3-CAN-2CH 构建与发布说明

> 不知道该跑哪个脚本时看 [`tools/README.md`](../../tools/README.md)：日常只有
> `build_site.py`（发布 demo 页面）和 `release.py`（编译固件）两个命令。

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

```bash
python tools/release.py --out dist
```

三个工具参数都可以省略，脚本按标准布局自动找：

| 参数 | 不传时的查找顺序 |
|---|---|
| `--arduino-cli` | `PATH` → `~/bin` → `/opt/homebrew/bin` → `/usr/local/bin` → `%LOCALAPPDATA%\Programs\arduino-cli` |
| `--esptool` | `PATH` 里的 `esptool` / `esptool.py` → 已装 esp32 核心自带的 `tools/esptool/esptool.py` |
| `--boot-app0` | 最新已装 esp32 核心的 `tools/partitions/boot_app0.bin` |

“已装 esp32 核心”读 `ARDUINO_DIRECTORIES_DATA` / `ARDUINO15_HOME`，没设就依次看
`~/Library/Arduino15`（macOS）、`~/.arduino15`（Linux）、`%LOCALAPPDATA%\Arduino15`（Windows）。
想指定别的版本，显式传参覆盖即可。只验证版本链、不编译：

```bash
python tools/release.py --check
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

## 版本号只有一个真相源

```c
// T2CAN-Universal-v3.30.3-LP_YL.ino
#define FW_VERSION "v3.30.3-ws2can.0"
```

改版本只改这一行，**必须带前导 `v`**（同步脚本用 `"v…"` 取版本）。下游全部自动跟：

| 读取方 | 自动得到 |
|---|---|
| `tools/release.py` | `VERSION`、tag、产物名 `T2CAN-ws2ch-v<版本>-{zh,en}.{app,factory}.bin`、链接后镜像的版本串校验 |
| `tools/sync_installer.py` | `docs/manifest-zh.json` / `manifest-en.json` 的 `version` |
| `docs/firmware-flashing.html` | 页面加载时读 `manifest-zh.json`，不再手写 |

发新版本：

1. 改 `#define FW_VERSION`；
2. `docs/guides/CHANGELOG.md` 顶部加一节 `## v<新版本>`；
3. 跑 `tools/release.py`（自动同步 `docs/bin` 与 manifest）；
4. Release tag 与标题用同一条版本串。

## 一条命令体检

```bash
python tools/check.py
```

依次检查三件事：版本一致性（`FW_VERSION` ↔ `docs/manifest-*.json` ↔ 刷机页仍从 manifest 读）、
`docs/bin` 镜像合法性、两个控制台 header 是否仍在 100 KB gzip 预算内。全过才返回 0，
`build_site.py` 和 CI 都可以直接调。

没装 `zopfli` 时体积检查会降级为 `skip` 并说明原因（zlib 压得更大，不能怪页面），
按提示 `pip install -r tools/requirements-dashboard.txt` 后可完整校验。

## 发布清单

1. `dist/` 四个 bin + `manifest.json` 上传到 GitHub Release（tag `v3.30.3-ws2can.0`）；`dist/` 本身不入库；
2. `gh-pages` 分支放 `docs/` 的内容（`docs/` 作为 Pages 发布目录；刷写器在站点根路径 `/`，manifest 中固件路径相对 `bin/`）；
3. GitHub Pages 指向 `gh-pages` 根；
4. 刷机镜像由脚本同步，不要手工拷贝（见下节）。

## 刷机镜像：docs/bin 是怎么来的

`docs/firmware-flashing.html` 里的 `<esp-web-install-button manifest="manifest-zh.json">`
让浏览器去读 `docs/manifest-zh.json`，其中 `parts[].path = "bin/factory-zh.bin"`、
`offset = 0`。浏览器以 manifest 的 URL 为基准解析相对路径，所以网页刷写用的是
`docs/bin/factory-zh.bin`，**不是** `dist/` 下的文件——Pages 只发布 `docs/`，页面拿不到 `../dist`。

这条链路由脚本维护：

```bash
python3 tools/sync_installer.py --check                        # 只校验，不一致时退出码 1
python3 tools/sync_installer.py                                # dist/ -> docs/
python3 tools/sync_installer.py --source <整片镜像> --lang zh    # 发布任意本地构建
```

- `tools/release.py` 写完 `dist/` 后会自动调用它；
- `dist/` 不进版本库（见 `.gitignore`），只作本地构建目录和 Release 附件来源；网页刷机用的
  镜像始终是 `docs/bin/`，仓库里只保留这一份；
- 自己编完就想刷，用 `--source` 直接把 `Final-Build/*.FULLFLASH.merged.bin` 发到 `docs/bin`，
  不需要 `dist/` 存在；
- 脚本会拒绝 OTA/app 镜像（`0x8000` 处没有分区表魔数），避免 `offset 0` 写坏 bootloader；
- `tools/build_site.py` 开头会跑 `--check`，打包前兜底。

版本号字符串相同不等于文件相同：`docs/bin` 里留着上一次的拷贝时，页面仍显示同一个版本，
刷进去的却是旧构建。`--check` 比的是 SHA-256，不是页面上的版本号。

## 发布前的硬性检查

- [ ] 两个变体都过了 `release.py` 的全部校验；
- [ ] `python3 tools/sync_installer.py --check` 通过（即 `docs/bin/factory-*.bin` 与 `dist/*.factory.bin` 的 SHA-256 一致）；
- [ ] `docs/manifest-*.json` 里的 `offset` 是 `0`（整片镜像）；
- [ ] `docs/guides/README.zh-CN.md` 里的接线表与 `WIRING_X179.md` 一致；
- [ ] 明确写出“未在真车验证”。

## 不要做的事

- 不要为了“更实时”去调 CAN 任务优先级或循环节拍；上游的时序是唯一被验证过的部分。
- 不要在 `loop()` 主干里加阻塞调用；`loop()` 只做 1 秒节拍。
- 不要把 `WiFi.mode()` 从 `WIFI_AP_STA` 改成 `WIFI_STA`：热点是唯一的救砖通道。
