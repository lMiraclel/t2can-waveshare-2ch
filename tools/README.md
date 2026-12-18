# tools 使用说明

日常只有两个动作，加一个体检。

| 我想做 | 命令 |
|---|---|
| **发布 demo 页面**（重建 `docs/dashboard-demo-zh/en.html`） | `python3 tools/build_site.py` |
| **编译中英文固件**、打包、更新刷机地址 | `python3 tools/release.py` |
| 改完东西先体检 | `python3 tools/check.py` |

`release.py` 跑完会自动更新 `docs/manifest-*.json`，把刷机地址指向**同源**的
`bin/factory-<lang>.bin`，并把 `Final-Build/` 里的整片镜像拷进 `docs/bin/`，
**不需要**再单独跑 `sync_installer.py`。

刷机地址必须是同源：ESP Web Tools 用 `fetch()` 读固件，GitHub Release 资产
（`…/releases/download/…` 会 302 到 `release-assets.githubusercontent.com`）不带
`Access-Control-Allow-Origin`，浏览器直接拦响应体，页面只会显示「提取失败」。
所以镜像不进 git，而是由 `.github/workflows/pages.yml` 在部署前从 Release 拉进
`docs/bin/` 再发布（Pages 的 Source 要选 GitHub Actions）。`docs/bin/` 已在 `.gitignore` 里。

两个入口（`release.py` 和 `Compile-T2CAN-Variants.ps1`）的产物落在同一个 `Final-Build/`，
文件名一致，命名跟着根目录那个 `.ino` 走：

| 文件 | 烧写偏移 | 大小 |
|---|---|---|
| `Final-Build/<ino>.<版本>.<en\|zh>.OTA.bin` | 0x10000 | ≈1.7 MB（网页 OTA / Upload） |
| `Final-Build/<ino>.<版本>.<en\|zh>.FULLFLASH.merged.bin` | 0x0 | 16 MiB（整片，0xFF 补齐） |

`FULLFLASH` 不是脚本自己拼的：arduino-cli 按 esp32 core 的 recipe 生成
`*.ino.merged.bin`（bootloader 0x0 / 分区表 0x8000 / boot_app0 0xe000 / app 0x10000，
`--pad-to-size` 补到 16 MiB），两个入口都只是把它拷出来改名。

## 进阶

| 我想做 | 命令 |
|---|---|
| 已有编译好的整片镜像，本地离线调试刷机页 | `python3 tools/sync_installer.py --source zh=<xxx.FULLFLASH.merged.bin>` |
| 从别的目录取镜像 | `python3 tools/sync_installer.py --bin-dir <dir>` |
| 只校验 manifest 与 `docs/bin/` 是否一致 | `python3 tools/sync_installer.py --check --require-images` |
| 指向别的 tag（`--release-urls` 时才用） | `python3 tools/sync_installer.py --release-urls --tag <tag>` |
| 只看版本号、tag 和产物名，不编译 | `python3 tools/release.py --check` |
| 单独重建内嵌控制台 header | `python3 tools/_internal/build_dashboard.py --source web/dashboard_source_zh.html --output index_html.h` |

## 不需要手动跑的

- `_internal/`：被上面的命令调用。
  - `build_dashboard.py` 生成 `index_html.h`（`release.py`、`check.py`、`Compile-T2CAN-Variants.ps1` 都调它）
  - `build_demo_preview.py` 生成 `docs/dashboard-demo-*.html`（`build_site.py` 调它）
- `generators/`：一次性资产生成器，产物已经入库。
  - `build_dashboard_icon.py`、`build_lab_fonts.py`：只有重做图标或字体时才跑。
  - `inject_ios_theme.py`：**不要重跑**，它会把 iOS 主题整段重复注入
    `web/dashboard_source_{zh,en}.html`。产物里那句 “Injected by tools/builders/inject_ios_theme.py”
    是生成当时的路径记录。
- `requirements-dashboard.txt`：`zopfli`，让 header 压到发布体积。不装会退化成 zlib，
  `check.py` 的体积检查会标 `skip`。

## 目录

```
tools/
  build_site.py            ① 发布 demo 页面
  release.py               ② 编译 + 打包 + 写 manifest
  check.py                 ③ 体检（版本 / manifest / 体积）
  sync_installer.py        进阶：刷机地址与 docs/bin（默认同源）
  _internal/
    build_dashboard.py     生成 index_html.h
    build_demo_preview.py  生成 docs/dashboard-demo-*.html
  generators/              一次性生成器，产物已入库
  requirements-dashboard.txt
```
