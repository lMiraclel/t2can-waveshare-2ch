# 变更记录

## ws2ch-1.1

0x331 免重启补发的一轮加固，**固件行为有变**（详见下），其余功能不变。

### 0x331 免重启补发加固
- `0x331` 按固定 6 字节处理（`TLS_NR_DLC`）：长度不符只计入让位与 `lenReject`，不缓存、不回放。
  旧版落盘的 16 hex 缓存判为无效，升级后第一趟重新学一次。
- 让位阈值 2 s → 6 s，避免车端间隔 3~5 s 时补发与真帧交替注入总线。
- 上电窗口之外每个上电周期最多再开 3 窗（`TLS_NR_MAX_WINDOWS`），超出计 `armCapped`。
- CAN 任务停顿 >500 ms 作废本轮静默判据（`TLS_NR_TICK_GAP_MS`），不再把“我们自己没在跑”误判成整车唤醒。
- 状态 JSON 新增 `lenReject` / `armCapped` / `tickStalls` / `maxWindows` 四个字段。

### 刷机页「提取失败」与中文包刷出英文
- 刷机 manifest 改回**同源** `bin/factory-<lang>-<version>.bin`：ESP Web Tools 用 `fetch()` 读固件，
  GitHub Release 资产（302 到 `release-assets.githubusercontent.com`）不带
  `Access-Control-Allow-Origin`，浏览器拦掉响应体，对话框只剩 `Failed to fetch`（中文即「提取失败」）。
- 镜像仍不进 git：`.github/workflows/pages.yml` 在部署前用 `gh release download` 把当前
  `FW_VERSION` 的两张整片镜像放进 `docs/bin/` 再发布（Pages Source 选 GitHub Actions）。
- 刷机页打开即自检：读两个 manifest、判同源、`HEAD` 取大小，不合格就把“刷入”变灰并写明原因。
- `release.py` 每次编译后解出镜像里的 gzip 面板，校验 `<html lang>` 与汉字数（zh-CN > 500 汉字、
  en 0 汉字），语言串了直接失败；开跑先删本次版本的旧产物，编译失败不会再留上一轮的包。
- `tools/check.py` 新增“内嵌面板语言”一项，`index_html*.h` 与文件名语言不符会报出来。
- 刷机镜像文件名带版本（`docs/bin/factory-zh-ws2ch-1.1.bin`），旧的自动清理：固定名会被
  Pages CDN 缓存约 10 分钟，换版瞬间可能出现“新 manifest + 旧镜像”。内容身份另用
  `Final-Build/manifest.json` 的 sha256 对账，文件名对、内容不对一样 FAIL。
- `Final-Build/manifest.json` 新增 `git_sha` / `git_dirty`。`release.py` 编译前比对已发布
  `manifest.json` 的 `git_sha`，同版本号换了代码就退出并提示先升 `FW_VERSION`
  （`--allow-version-reuse` 可强制）；`check.py` 收尾 warn 包与 HEAD 是否对齐；
  Pages workflow 把“固件编自哪个 commit / 本次部署的提交”写进运行摘要。
- 刷机页自检通过时连文件名一起显示（`中文 ws2ch-1.1 · factory-zh-ws2ch-1.1.bin · 整片就绪（gzip 传输 1.2 MB）`）。

## ws2ch-1.0

版本号从 `v3.30.3-ws2can.0` 换成板卡+计数的 `ws2ch-1.0`，固件行为不变。

### 版本号
- `#define FW_VERSION "ws2ch-1.0"`，不再带 `v` 前缀；`release.py`、`sync_installer.py`、
  `build_demo_preview.py` 的解析正则都接受可选的 `v`。
- git tag、`Final-Build/manifest.json` 的 `tag` 和站点 `version` 都直接取 `FW_VERSION`，不再拼 `v`。
- 根目录 sketch 仍叫 `T2CAN-Universal-v3.30.3.ino`；产物名里那一段 `.ws2ch.` 换成完整版本号，
  现在是 `T2CAN-Universal-v3.30.3.ws2ch-1.0.<lang>.{OTA,FULLFLASH.merged}.bin`。

### 刷机页不再从仓库取镜像
- `docs/manifest-*.json` 的 `parts[].path` 改为指向 GitHub Release 的绝对 URL，
  16 MiB 镜像不再进 git；`docs/bin/*.bin` 已从索引移除并加入 `.gitignore`。
- 本地离线调试用 `python3 tools/sync_installer.py --local`，它会临时把镜像写回 `docs/bin/`。
- ESP Web Tools 允许绝对 URL，但要求资产可跨域读取：首次上线需在浏览器控制台确认没有 CORS 报错。

### 控制台
- 系统设置移除“上游项目”和“上游 Discord”两条外链，只保留源代码与固件下载。

## v3.30.3-ws2can.0

固件行为与 `v3.30.3-ws2ch.3` 完全一致，**只改版本号的来源与命名**。

### 版本号收敛到一处

- 版本号现在只有 sketch 里的 `#define FW_VERSION "v3.30.3-ws2can.0"` 一个真相源。
- `tools/release.py` 不再硬编码 `VERSION`，改为从 sketch 解析 `FW_VERSION`；
  `dist/` 产物名、`manifest.json` 的 `tag` / `version`、链接后镜像的版本串校验都跟着它走。
- `docs/manifest-zh.json` / `docs/manifest-en.json` 的 `version` 仍由 `tools/sync_installer.py` 写入。
- `docs/firmware-flashing.html` 不再手写版本，页面加载时从 `manifest-zh.json` 读取，
  读不到（比如本地 `file://` 打开）就显示 `—`。

### 版本后缀改名

- `ws2ch` → `ws2can`，避免和产物名前缀 `T2CAN-ws2ch-` 叠在一起看不出哪个是版本。
- 本地构建后跑 `python3 tools/sync_installer.py` 刷新 `docs/`；走 `release.py` 时会自动同步。
- 浏览器有缓存，改完版本记得硬刷新刷机页。

### 刻意没做

- 没有改任何 C/C++ 行为、CAN 参数或注入策略。`FW_VERSION` 只用于显示和产物命名，
  固件里没有任何版本比较逻辑。

## v3.30.3-ws2ch.3

只改网页控制台的呈现，**没有动 CAN 时序、任务优先级、TWAI/XL2515 参数、任何注入策略**。

### 界面：改成 iOS 分组卡片风格

- 设置页换成白卡片 + 彩色图标块的列表，每项一个分类图标，标题 15px、说明 12px，
  开关换成 iOS 样式（51×31，绿色）。
- 首页功能块改成两列卡片：图标 + 标题 + 副标题 + 右上角开关，替代原来挤在一条里的三格。
- 底部导航改成悬浮胶囊，带「主页 / 设备 / 设置」图标。
- 首页三格指标（接管状态 / S3XY / 转向灯）合成一张卡片，中间用细分隔线。
- CAN A / CAN B 与 R79 注入卡片统一成 20px 圆角、统一字号层级。
- 深色模式同步调整，保持与浅色一致的信息层级。

### 设置页：按用途筛选

设置页顶部加了 `全部 / 驾驶辅助 / 变道与转向 / R79 解锁 / 车身与舒适 / 实验室 / 系统`
一排筛选条，只隐藏行、不改任何设置值。分类打在行的 `data-t2g` 上，删掉脚本也不会影响功能。

### 在线体验

- `docs/installer/demo/` 新增功能总览页，功能条目、图标、名称直接从 `web/dashboard_source_en.html`
  解析而来（`tools/builders/build_showcase.py`），不会和固件说的不一致。
- 同时发布离线 dashboard（`docs/installer/demo/dashboard.html`），整页 mock，不连接任何设备。
- 安装页顶部加入口，可以先看界面再决定要不要刷。

### 刻意没做

- 没动元素 id、路由、`data-panel` 约定与任何事件处理器；主题只是一个追加的
  `<style>`，删掉即回到原样。
- 没加新的 CAN 路径、没有新的后台任务、没有改启动顺序。
- 没有引入外部 CDN：图标是内联 SVG，字体仍然内嵌，离线热点下完全可用。

### 体积

- 内嵌网页 gzip：英文 92,119 B、中文 95,863 B，仍在 `build_dashboard.py` 的
  100 KB 上限内（超出会直接构建失败）。

### 未验证

- 仍然是**没有真车验证**。这次没有改总线行为，界面截图来自离线 mock。

## v3.30.3-ws2ch.2

只改 0x331 免重启的唤醒路径，其余（CAN 时序、任务优先级、TWAI/XL2515 参数）不动。
参考对象是 ESP32-P4 三路 CAN 项目
`VictorHall6055/P4can-universal-noreboot-plus`（v3.35.3.3 起）对同一个问题的修法。

### 唤醒重开窗口：从「等 0x331」改成「看总线」

旧实现只在 `0x331` 本身消失 >15 s 后重现时才重开窗口。两个真实场景会被漏掉：
车机重启但 `0x331` 一直是热的；整车唤醒后车机已在读 DAS、而 `0x331` 还没开始发。

- 新增 `tlsNrDetectWake()`：`TX epoch` 变化、`canRecoveryWakeCount` 变化、
  任意 CAN B 帧静默 >6 s 后恢复，三者任一都重开窗口。
- 静默锁存只在「静默结束」时消费一次，避免唤醒后每帧都重开窗。
- `0x331` 自身的静默判据从 **15 s 收紧到 6 s**。

### 唤醒后 5 秒 20 Hz 抢占补发

车机重读 DAS 就在唤醒后最初几秒，原来的固定 10 Hz 有可能整段错过。
现在窗口开头 5 s 用 50 ms 周期（20 Hz），之后回落到 100 ms（10 Hz），
单窗口 600 帧上限不变，总注入量不增加。

### 诊断

`/api/tlssc-replay/status` 新增 `wakeRearmCount`、`busIdleLatched`、
`wakeFastPeriodMs`、`wakeFastWindowMs`、`wakeGapMs`、`periodMs`。

### 没有借鉴的部分

- **NAPT 中继上网**（P4 的 `p4_uplink.h`）：我们的 STA 是「模块加入同一网络」，
  不是「模块替客户端转发」，手机本来就有外网，不需要 NAPT。
- **伪公网地址 `100.100.1.1`**：Android 客户端才需要绕过 `192.168.x.x` 限制。
- **CAN GPIO 动态改脚**：这块板引脚固定，多一个可改错的入口没有收益。
- **最高优先级抢占任务**：上游把 0x331 补发放进独立高优先级任务。我们的补发在
  CAN B 任务内同步执行，再加一个更高优先级任务会改变已经被验证过的调度。

## v3.30.3-ws2ch.1

首次发布。基线为上游 `06066060606060/t2can-universal-unlock` v3.30.3（`7463e08`），
目标硬件固定为 Waveshare ESP32-S3-CAN-2CH / -2CH-U。

### 硬件

- 新增 `BOARD_WAVESHARE_S3_CAN_2CH`：TWAI `TX=15 / RX=16`，XL2515 `CS=17 / SCLK=21 /
  MOSI=41 / MISO=42`，`MCP2515_RST = -1`（无复位脚，全部走 SPI `Can_A.reset()`）。
- 删除 T-2CAN 目标，仓库只有一个构建目标与一条发布路径。

### 免重启（0x331 补发）

- 并入 `baicyber/t2can-no-reboot` 的 `tlssc_replay.h`：上电 60 s 窗口、10 Hz 主动补发，
  车端自己发 `0x331` 就让位，休眠唤醒重新开窗。
- 修：NVS 落盘原来只在仪表板轮询时发生，没开网页就丢缓存 → 改为 web 任务每秒检查。
- 修：`bannedCar` 在网页上没有任何开关，补发门控永远不满足 → 补 UI 开关与实时状态。

### 网络

- 新增外部 Wi-Fi（STA）：`wifista` NVS 命名空间，20/40/80 s 退避，OTA 期间暂停，
  AP 始终保持（`WIFI_AP_STA`），密码填错也能回到 `192.168.4.1`。
- 新增 mDNS `t2can.local`，链路变化时重新绑定。
- 新增 `captive_portal.h`：连模块热点自动弹出面板；已打开过面板的客户端，Apple 探测
  返回 `Success` 避免 iOS 丢掉 Wi-Fi。
- 修：STA 连上外网后 DNS 仍在劫持（`captivePortalStop()` 从未被调用），手机会被
  解析到模块、等于没有外网 → 现在按上行状态自动启停门户，并在重开时避免把未打开面板
  的客户端永久判成「可用」。

### 稳定性

- 新增 `ota_rollback.h`：接管弱符号 `verifyRollbackLater()`，新镜像保持
  `PENDING_VERIFY`，需同时满足 30 s 运行与「CAN 已初始化 + web 已启动」才确认；
  主动重启前先确认，避免把好镜像回滚。
- 新增 web 任务 loop-health：`webLoopLastGapMs` / `webLoopMaxGapMs` /
  `webLoopSlowCount`，只测量不改优先级与时序。
- 确认 OTA 维护路径在无复位脚时用 SPI 复位把 XL2515 留在 Configuration 模式，
  刷写期间不会继续收/发。

### 发布工程

- `tools/release.py`：中英文各出 OTA 与整片镜像，做尺寸、`esptool image-info`
  段校验、功能符号与字符串校验，并写 `manifest.json`。
- ESB Web Tools 安装器（`docs/installer/`），只支持 ESP32-S3 + 16 MB。

### 未验证

- 没有任何一项在真车上验证过。CAN 时序、任务优先级、TWAI/XL2515 参数沿用上游，
  未做改动。
