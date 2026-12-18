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

产物在 `Final-Build/`，命名 `<sketch>.<FW_VERSION>.<lang>.{OTA,FULLFLASH.merged}.bin`，
当前即 `T2CAN-Universal-v3.30.3.ws2ch-1.1.<lang>.…`。

## 版本号只有一个真相源

```c
// T2CAN-Universal-v3.30.3.ino
#define FW_VERSION "ws2ch-1.1"
```

改版本只改这一行，前导 `v` 可写可不写（解析正则 `"(?:v)?…"`）。版本串本身是
“板卡代号-序号”形式，不再强制 semver。下游全部自动跟：

| 读取方 | 自动得到 |
|---|---|
| `tools/release.py` | `VERSION`、Release tag（= `FW_VERSION`）、产物名 `T2CAN-Universal-v3.30.3.ws2ch-1.1.<lang>.{OTA,FULLFLASH.merged}.bin`、链接后镜像的版本串校验 |
| `tools/sync_installer.py` | `docs/manifest-*.json` 的 `version`，以及指向 `…/releases/download/<tag>/<产物名>` 的刷机地址 |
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
manifest 是否指向 Release 且 `docs/bin` 没被重新纳入 git、两个控制台 header 是否仍在 100 KB gzip 预算内。
全过才返回 0，`build_site.py` 和 CI 都可以直接调。

没装 `zopfli` 时体积检查会降级为 `skip` 并说明原因（zlib 压得更大，不能怪页面），
按提示 `pip install -r tools/requirements-dashboard.txt` 后可完整校验。

## 发布清单

1. 把 `Final-Build/` 里 4 个 bin 传到 GitHub Release，tag 用 `#define FW_VERSION` 的原值（当前 `ws2ch-1.1`）；
2. `docs/` 作为 Pages 发布目录，只含页面 + 两个 manifest，镜像不在其中；
3. GitHub Pages 指向 `docs/`；
4. `docs/manifest-*.json` 由脚本写，不要手工改（见下节）。

## 刷机镜像：manifest 指向 Release 资产

`docs/firmware-flashing.html` 里的 `<esp-web-install-button manifest="manifest-zh.json">`
让浏览器去读 `docs/manifest-zh.json`，其中
`parts[].path = "https://github.com/lMiraclel/t2can-waveshare-2ch/releases/download/<tag>/<产物名>"`、
`offset = 0`。ESP Web Tools 允许 `path` 是绝对 URL，所以 16 MiB 镜像留在 Release，
`docs/` 里只有一个几百字节的 manifest，git 不会因为镜像越滚越大。

```bash
python3 tools/sync_installer.py              # 按 FW_VERSION 写 manifest（指向 Release）
python3 tools/sync_installer.py --check      # 只校验，不一致时退出码 1
python3 tools/sync_installer.py --tag <tag>  # 指向别的 tag
python3 tools/sync_installer.py --local      # 离线调试：拷进 docs/bin，用相对路径
```

- `tools/release.py` 打完包会自动调用它；
- 资产名形如 `<sketch>.<FW_VERSION>.<lang>.FULLFLASH.merged.bin`，版本在名字里，每个 tag 天然唯一；
- `docs/bin/` 只在 `--local` 时出现，已加入 `.gitignore`，不要提交；
- `--local` 会拒绝 OTA/app 镜像（`0x8000` 处没有分区表魔数），避免 `offset 0` 写坏 bootloader；
- `tools/build_site.py` 开头会跑 `--check`，打包前兜底。

跨域：镜像从 `github.com` 302 到 `objects.githubusercontent.com`，浏览器要能读响应体才能刷写。
首次上线打开刷机页看控制台，出现 CORS 报错就把同一份镜像再挂到 jsDelivr 或对象存储，改 manifest 一行即可。

## 发布前的硬性检查

- [ ] 两个变体都过了 `release.py` 的全部校验；
- [ ] `python3 tools/sync_installer.py --check` 通过，且 Release 上确实存在 manifest 指向的那个资产名；
- [ ] `docs/manifest-*.json` 里的 `offset` 是 `0`（整片镜像）；
- [ ] `docs/guides/README.zh-CN.md` 里的接线表与 `WIRING_X179.md` 一致；
- [ ] 明确写出“未在真车验证”。

## 不要做的事

- 不要为了“更实时”去调 CAN 任务优先级或循环节拍；上游的时序是唯一被验证过的部分。
- 不要在 `loop()` 主干里加阻塞调用；`loop()` 只做 1 秒节拍。
- 不要把 `WiFi.mode()` 从 `WIFI_AP_STA` 改成 `WIFI_STA`：热点是唯一的救砖通道。
