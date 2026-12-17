# tools 使用说明

日常只有两个动作，加一个体检。

| 我想做 | 命令 |
|---|---|
| **发布 demo 页面**（重建 `docs/dashboard-demo-zh/en.html`） | `python3 tools/build_site.py` |
| **编译中英文固件**、打包、同步刷机镜像 | `python3 tools/release.py` |
| 改完东西先体检 | `python3 tools/check.py` |

`release.py` 跑完会自动把镜像同步进 `docs/bin` 并更新 `docs/manifest-*.json`，
**不需要**再单独跑 `sync_installer.py`。

## 进阶

| 我想做 | 命令 |
|---|---|
| 已有编译好的 bin，只更新刷机页 | `python3 tools/sync_installer.py --source <factory.bin> --lang zh` |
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
  release.py               ② 编译 + 打包 + 同步
  check.py                 ③ 体检（版本 / 镜像 / 体积）
  sync_installer.py        进阶：更新刷机镜像
  _internal/
    build_dashboard.py     生成 index_html.h
    build_demo_preview.py  生成 docs/dashboard-demo-*.html
  generators/              一次性生成器，产物已入库
  requirements-dashboard.txt
```
