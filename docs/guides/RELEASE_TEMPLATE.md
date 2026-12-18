# Release 说明模板

发版时把下面 `---` 之间的内容整块复制到 GitHub Release 的 Description，替换 `{{…}}` 占位符即可。

- **Title**：`T2CAN Universal {{VERSION}}`
- **Tag**：`{{VERSION}}` 原值，一字不差地等于 sketch 里的 `#define FW_VERSION`（不要自己加 `v`）
- 资产就是 `Final-Build/` 里那 4 个文件，名字不要改
- 站点地址：`https://lmiraclel.github.io/t2can-waveshare-2ch/`

| 占位符 | 取值来源 |
|---|---|
| `{{VERSION}}` | 根目录 `.ino` 的 `#define FW_VERSION "…"`，当前 `ws2ch-1.1` |
| `{{SKETCH}}` | 根目录 `.ino` 文件名（不含 `.ino`），当前 `T2CAN-Universal-v3.30.3` |
| 四个文件名、大小、sha256、偏移 | `Final-Build/manifest.json`（`python3 tools/release.py` 生成） |

---

## 版本

- 固件版本：`{{VERSION}}`（源码 `{{SKETCH}}.ino`）
- 适用硬件：Waveshare ESP32-S3-CAN-2CH / -2CH-U（16 MB flash + 8 MB OPI PSRAM）
- 编译环境：`esp32:esp32@3.3.12`，FQBN `esp32:esp32:esp32s3:FlashSize=16M,PartitionScheme=app3M_fat9M_16MB,USBMode=hwcdc,CDCOnBoot=cdc,PSRAM=opi`

## 本次变更

- {{变更点 1}}
- {{变更点 2}}
- {{如有行为变化，写清影响范围；只改命名就写明“固件行为与上一版一致”}}

## 下载哪个

| 文件 | 烧写偏移 | 大小 | SHA-256 |
|---|---|---|---|
| `{{SKETCH}}.{{VERSION}}.zh.FULLFLASH.merged.bin` | `0x0` | 16,777,216 | `{{sha256}}` |
| `{{SKETCH}}.{{VERSION}}.zh.OTA.bin` | `0x10000` | {{bytes}} | `{{sha256}}` |
| `{{SKETCH}}.{{VERSION}}.en.FULLFLASH.merged.bin` | `0x0` | 16,777,216 | `{{sha256}}` |
| `{{SKETCH}}.{{VERSION}}.en.OTA.bin` | `0x10000` | {{bytes}} | `{{sha256}}` |

- **第一次刷 / 救砖** → `*.FULLFLASH.merged.bin`，整片 16 MiB，含 bootloader 与分区表，写到 `0x0`
- **已经能上网、只想升级固件** → `*.OTA.bin`，只写 app 分区，失败可回滚
- `zh` 是中文界面，`en` 是英文界面，功能相同

## 刷写

### 网页（推荐，新板 / 救砖）

1. 用 Chrome 或 Edge 打开 https://lmiraclel.github.io/t2can-waveshare-2ch/firmware-flashing.html
2. 点“刷入中文版”或“刷入英文版”，选串口，等进度条走完
3. 刷完会清空 NVS：车辆配置、Wi-Fi、S3XY 配对都要重设

### 命令行

```bash
esptool.py --chip esp32s3 -p <串口> write_flash 0x0 {{SKETCH}}.{{VERSION}}.zh.FULLFLASH.merged.bin
```

### 已联网时 OTA

控制面板 → 设置 → 固件更新，选 `{{SKETCH}}.{{VERSION}}.zh.OTA.bin` 上传。只写 app 分区，失败可回滚。

## 校验

```bash
shasum -a 256 {{SKETCH}}.{{VERSION}}.zh.FULLFLASH.merged.bin
```

与上表比对，不一致不要刷。

## 注意

- 刷写期间 CAN 功能停止，不要断电、不要拔 USB
- 整片镜像会覆盖整个 flash，NVS 里的配置会丢；OTA 不清 NVS
- 验证范围：两个语言变体均通过编译、链接后镜像结构校验（0x0 的 `0xE9` 头、0x8000 的分区表）与版本串校验；{{是否已装车验证}}

---

## 复用提示

- 版本号只有一个来源：改 `#define FW_VERSION` 之后，产物名、tag、manifest 全跟着变，模板里的 `{{VERSION}}` 也只需换一处
- 大小和 sha256 直接从 `Final-Build/manifest.json` 抄，不要手算
- 刷机页的 manifest 指向同源 `bin/factory-{{LANG}}-{{VERSION}}.bin`，那两张图由 Pages workflow 从 `{{VERSION}}` 这个 Release 拉取，
  所以 **Release 必须先建好**，否则 workflow 直接失败（不会再出现“页面能打开、刷写却提取失败”）
- 建 Release 的顺序：先 Publish 一个无资产的空 Release，再分两批附件上传（两个 OTA，再两个 16 MiB 整片），
  最后把 `Final-Build/manifest.json` 也传上去：下一次同版本号再打时，`release.py` 靠它记的 `git_sha`
  判断“代码变了但版本号没升”并直接拦住
