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
| `tools/sync_installer.py` | `docs/manifest-*.json` 的 `version`，以及同源刷机地址 `bin/factory-<lang>-<version>.bin`（同时把 `docs/bin/` 里的镜像换成这个版本） |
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

依次检查四件事：版本一致性（`FW_VERSION` ↔ `docs/manifest-*.json` ↔ 刷机页仍从 manifest 读）、
manifest 是否指向同源 `bin/factory-<lang>-<version>.bin` 且 `docs/bin` 仍被 git 忽略、三个内嵌 header
（`index_html.h` / `index_html_en.h` / `index_html_zh-CN.h`）的语言是否和文件名一致、
两个控制台 header 是否仍在 100 KB gzip 预算内。全过才返回 0，`build_site.py` 和 CI 都可以直接调。

没装 `zopfli` 时体积检查会降级为 `skip` 并说明原因（zlib 压得更大，不能怪页面），
按提示 `pip install -r tools/requirements-dashboard.txt` 后可完整校验。

## 发布清单

1. 把 `Final-Build/` 里 4 个 bin 传到 GitHub Release，tag 用 `#define FW_VERSION` 的原值（当前 `ws2ch-1.1`）；
2. 推 `docs/`，`/.github/workflows/pages.yml` 会发布 Pages：它在部署前用 `gh release download`
   把该 tag 的两张 `*.FULLFLASH.merged.bin` 拉进 `docs/bin/factory-{zh,en}-<version>.bin`，再校验、上传 `docs/`；
3. 一次性设置：仓库 Settings → Pages → Source 选 **GitHub Actions**（旧的分支部署只发 `docs/` 里的文件，
   拉不进 Release 镜像；页面上的固件自检会直接报「不同源」）；
4. `docs/manifest-*.json` 由脚本写，不要手工改（见下节）。

顺序很重要：**先发 Release，再推 docs/**。tag 不存在时 workflow 会明确报错并停住，
不会发出一个镜像指向空地址的页面。

## 刷机镜像：manifest 指向同源文件

`docs/firmware-flashing.html` 里的 `<esp-web-install-button manifest="manifest-zh.json">`
让浏览器去读 `docs/manifest-zh.json`，其中 `parts[].path = "bin/factory-zh-ws2ch-1.1.bin"`、
`offset = 0` —— **和页面同一个源**。

为什么不能指向 GitHub Release：ESP Web Tools 用 `fetch()` 读 `parts[].path`。
Release 资产会 302 到 `release-assets.githubusercontent.com`（Azure Blob），
那个响应**不带 `Access-Control-Allow-Origin`**，浏览器直接拦掉响应体，
安装对话框最后只剩 `Failed to fetch`，中文界面里就是**「提取失败」**。
在浏览器地址栏直接开那个 URL 是能下载的，所以只看链接永远看不出问题。

```bash
python3 tools/sync_installer.py                      # 默认：拷进 docs/bin，manifest 写 bin/factory-<lang>-<version>.bin
python3 tools/sync_installer.py --check              # 只校验（干净 clone 里没有 docs/bin 也能过）
python3 tools/sync_installer.py --check --require-images   # 连镜像文件一起校验（build_site/CI 用）
python3 tools/sync_installer.py --release-urls       # 旧行为：绝对 Release URL（会被 CORS 拦，别在 Pages 上用）
```

- `tools/release.py` 打完包会自动调用它（默认同源模式）；
- 资产名形如 `<sketch>.<FW_VERSION>.<lang>.FULLFLASH.merged.bin`，版本在名字里，每个 tag 天然唯一；
- **镜像文件名也带版本**：`factory-zh-ws2ch-1.1.bin`，换版就是换文件名（旧的会被自动删掉）。
  固定成 `factory-zh.bin` 时，Pages 的 CDN 对同一路径缓存约 10 分钟，
  换版瞬间可能出现“新 manifest + 旧镜像”，而浏览器和人都分辨不出来；
- **内容身份也要对**：`sync_installer.py` 用 `Final-Build/manifest.json` 里的 sha256 对账，
  文件名对、内容不对照样报 FAIL（“这里的镜像不是这个版本编出来的”）；
- `docs/bin/` 由本地脚本或 Pages workflow 生成，已加入 `.gitignore`，不要提交；
- 会拒绝 OTA/app 镜像（`0x8000` 处没有分区表魔数），避免 `offset 0` 写坏 bootloader；
- `tools/build_site.py` 开头会带 `--require-images` 跑一遍，打包前兜底；
- 刷机页自身也有一段自检：打开页面就读两个 manifest、判同源、`HEAD` 拿大小，
  不合格就把“刷入”按钮变灰并写明原因，不用等到点下去才看 `Failed to fetch`；
  通过时连文件名一起显示（`中文 ws2ch-1.1 · factory-zh-ws2ch-1.1.bin · 整片就绪（gzip 传输 1.2 MB）`），
  刷之前就知道手里是哪一版。
  注意那个 1.2 MB 是**传输**体积：GitHub Pages 会把 16 MiB 整片（大部分是 0xFF）压到 ~1.2 MB，
  浏览器下载时自动解压，`Accept-Encoding` 脚本改不了，所以页面直说“gzip 传输”，不冒充镜像大小。
  本地 `http.server` 不压，那里显示的就是 `16.0 MB`。

## 忘记升版本号：三道闸

`#define FW_VERSION` 是唯一版本源，但它不会自己变。忘改的结果不是报错，而是
**新固件顶着旧版本号发布**，刷机的人以为刷的是同一版，代码其实是新的。现在的闸门：

1. `tools/release.py` 编译前先查该 tag 已发布的 `manifest.json`：里面记录的
   `git_sha` 和当前 HEAD 不同就直接退出，并提示先升 `FW_VERSION`
   （确认就是要重发同一版时加 `--allow-version-reuse`）；
2. `manifest.json` 里从此记录 `git_sha` / `git_dirty`，`tools/check.py` 收尾会 warn：
   `Final-Build 是 <sha> 编的，当前 HEAD 是 <sha>`；
3. Pages workflow 把“Release 里的固件编自哪个 commit / 本次部署的提交”写进运行摘要，
   两者不一致一眼能看出来。

## 中文包刷出来是英文：先量一下镜像

`release.py` 现在会在每次编译后解出镜像里那段 gzip 面板（`index_html.h` 的
`INDEX_HTML_GZ`），检查 `<html lang=…>` 和汉字数：zh-CN 必须 `lang=zh-CN` 且汉字 > 500，
en 必须 `lang=en` 且 0 汉字，否则直接非零退出。手工核对同一个事实：

```bash
python3 - <<'PY'
import gzip, io, re, sys
data = open(sys.argv[1], 'rb').read()          # OTA 或 FULLFLASH 都行
i = data.find(b'\x1f\x8b\x08')
html = gzip.GzipFile(fileobj=io.BytesIO(data[i:])).read().decode('utf-8', 'replace')
print(re.search(r'<html[^>]*lang="?([A-Za-z-]+)', html).group(1),
      len(re.findall(r'[\u4e00-\u9fff]', html)), '汉字')
PY Final-Build/T2CAN-Universal-v3.30.3.ws2ch-1.1.zh.OTA.bin
```

顺带把“残留旧文件”也堵上了：每次 `release.py` 开跑会先删掉本次版本的 4 个旧产物，
某个语言编译失败时目录里就是空的，不会留一个看起来成功、其实是上一轮的包。

## 发布前的硬性检查

- [ ] 两个变体都过了 `release.py` 的全部校验（含语言校验）；
- [ ] 改了固件就先动 `#define FW_VERSION`：`release.py` 没报“版本号没升”才算过；
- [ ] `python3 tools/sync_installer.py --check --require-images` 通过；
- [ ] `docs/manifest-*.json` 里 `path` 是 `bin/factory-<lang>-<version>.bin`、`offset` 是 `0`（整片镜像）；
- [ ] 刷机页顶部显示“固件自检通过：中文 … · 英文 …”，文件名形如 `factory-zh-ws2ch-1.1.bin`
      （Pages 上是“整片就绪（gzip 传输 1.2 MB）”，本地是 `16.0 MB`）；
- [ ] `docs/guides/README.zh-CN.md` 里的接线表与 `WIRING_X179.md` 一致；
- [ ] 明确写出“未在真车验证”。

## 不要做的事

- 不要为了“更实时”去调 CAN 任务优先级或循环节拍；上游的时序是唯一被验证过的部分。
- 不要在 `loop()` 主干里加阻塞调用；`loop()` 只做 1 秒节拍。
- 不要把 `WiFi.mode()` 从 `WIFI_AP_STA` 改成 `WIFI_STA`：热点是唯一的救砖通道。
