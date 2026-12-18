// ─────────────────────────────────────────────────────────────
// TLSSC 0x331 补发（no-reboot）—— t2can 移植版
//
// 解决的问题
// ----------
// TLSSC Restore（vehicle_logic.h 的 doInjectTlsscRestore）只做「车发一帧、
// 我们改一帧」的旁路改写：收到车自己发的 0x331 DAS_autopilotConfig，把
// byte0 低 6 位改成 0x1B（SELF_DRIVING）再补发一份改过的。
//
// 但车机（MCU）只在自己启动时读一次 DAS 配置并锁存：若那一刻总线上还没有
// 被改过的 0x331，车机就锁存「封禁」，必须人工重启车机让它重读 —— 这就是
// 每轮上电/休眠唤醒都要捅一次的根因。
//
// 本模块做的事（与 P4 版 eap_norestart.h 一致，去掉 P4 专有依赖）：
//   1) 把「上一次成功补丁过的 0x331 载荷」缓存到 NVS（每上电周期最多写一次）。
//   2) 每次上电（CAN B 就绪）后开 60 秒窗口，前 5 秒 20 Hz、之后 10 Hz 把缓存帧
//      补发回总线——不等车先发。车机启动读配置时总线上已经有 SELF_DRIVING 的
//      0x331。
//   3) 车自己开始发 0x331（6 秒内有新鲜帧）立刻停手，回到原厂跟随模式。
//   4) 车辆休眠唤醒（0x331 长时间消失后重现）重新开窗，覆盖车机重读场景；
//      上电窗口之外每个上电周期最多再开 3 窗，误触发不会滚成反复刷总线。
//
// 安全边界
// --------
//   · 只在「被封车辆 bannedCar + TLSSC 恢复 tlsscRestoreEnabled」都开时动作。
//   · 只走 CAN B（chassis / VH），与 0x331 原生路由一致。
//   · 单次持锁完成「读 epoch → 判屏障 → 发送」，消除两次拿锁的 epoch 竞态
//     （rebootfix 核心）；设 TLS_NR_REBOOTFIX=false 恢复旧行为做 A/B。
//   · 屏障只要求 VH fresh：0x331 只在 CAN B 上发，冷启动 CAN A 晚到不会
//     再让整个窗口被拒。设 TLS_NR_VH_ONLY_BARRIER=false 恢复双新鲜。
//   · Model Y L 不缓存、不补发（该模型 0x331 路由未验证）。
//   · CAN 任务绝不写 flash：NVS 落盘只由 Web 任务在状态轮询时做。
//   · 无缓存帧（首次使用）什么都不发，不做无依据的合成帧。
//   · 所有发送失败只计数，不阻断 CAN 任务。
//
// 本 t2can 版相对 P4 版去掉：独立开关/NVS 开关 key（默认随 TLSSC restore
// 开启）、灯光优先级让路（t2can 无灯光功能）、p4CanSendB（改用持锁 twai）。
// ─────────────────────────────────────────────────────────────
#pragma once

#define TLS_NR_NS      "t2can"     // NVS 命名空间
#define TLS_NR_KEY_HEX "331replay" // 缓存的 0x331 载荷（6 字节 = 12 hex）

// 0x331 DAS_autopilotConfig 的固定长度。补丁只改 byte0 低 6 位、其余原样回放，
// 长度必须和车端一致：宁可整条缓存不要，也不按猜出来的长度往总线写。
#define TLS_NR_DLC                6u

#define TLS_NR_WINDOW_MS      60000u  // 每次上电/唤醒的补发窗口
#define TLS_NR_PERIOD_MS        100u  // 补发周期 = 10 Hz
#define TLS_NR_WAKE_FAST_MS    5000u  // 唤醒后的高频段长度
#define TLS_NR_WAKE_PERIOD_MS    50u  // 高频段补发周期 = 20 Hz
#define TLS_NR_MAX_FRAMES       600u  // 单次窗口最多补发帧数
// 车自己在发就让位。2 s 太短：车端间隔 3~5 s 时补发会与真帧交替注入总线，
// 6 s 才盖得住真实间隔（对齐 P4 版 EAP_NR_STOCK_QUIET_MS）。
#define TLS_NR_STOCK_FRESH_MS  6000u  // 车自己在发：6 秒内有帧就让位
// 0x331 消失超过此值视为休眠唤醒。原值 15 s 太宽：车机唤醒后几秒内就重读 DAS，
// 而 15 s 内重现的 0x331 不会重开窗，那一轮要等下一个休眠周期才补得上。
#define TLS_NR_WAKE_GAP_MS     6000u
// 任意 CAN B 帧静默超过此值，恢复即视为整车唤醒，不必等 0x331 出现才判定。
#define TLS_NR_BUS_IDLE_MS     6000u
// 上电那一窗之外，本上电周期最多再开几窗。开窗信号有三路（tx epoch / 恢复计数 /
// 总线静默边沿），没有上限时误触发会叠成反复刷总线。
#define TLS_NR_MAX_WINDOWS        3u
// 两次 tick 的正常间隔远小于此值；超过说明 CAN 任务被卡住（OTA、CSV 导出、
// 看门狗），此时 lastCanBFrameMs 显得很旧，静默判据不能当唤醒证据。
#define TLS_NR_TICK_GAP_MS      500u

// rebootfix 总开关（默认开）。false 恢复旧两次拿锁 + 双新鲜屏障，做 A/B 对比。
static constexpr bool TLS_NR_REBOOTFIX = true;
static constexpr bool TLS_NR_VH_ONLY_BARRIER = true;
static constexpr uint8_t TLS_NR_TX_MASK =
    TLS_NR_VH_ONLY_BARRIER ? CAN_TX_FRESH_VH : CAN_TX_FRESH_BOTH;

// CAN 任务写缓存、Web 任务读缓存并落盘；短临界区取快照避免半更新帧。
static portMUX_TYPE tlsNrMux = portMUX_INITIALIZER_UNLOCKED;

static uint8_t tlsNrFrame[8] = {};
static volatile uint8_t tlsNrFrameLen = 0;
static volatile bool tlsNrFrameValid = false;
static volatile bool tlsNrPersisted = false;
static volatile uint32_t tlsNrStockRx = 0;
static volatile uint32_t tlsNrStockMs = 0;
static volatile uint32_t tlsNrReplayOk = 0;
static volatile uint32_t tlsNrReplayFail = 0;
static volatile uint32_t tlsNrReplayBusy = 0;
static volatile uint32_t tlsNrReplaySkip = 0;
static volatile uint32_t tlsNrGateReject = 0;
static volatile uint32_t tlsNrQueueBusy = 0;
static volatile uint32_t tlsNrYielded = 0;
static volatile uint32_t tlsNrFirstReplayMs = 0;
static volatile uint32_t tlsNrLastReplayMs = 0;
static volatile int16_t tlsNrLastErr = 0;
static volatile uint32_t tlsNrArmedMs = 0;
static volatile uint16_t tlsNrBurst = 0;
static volatile uint32_t tlsNrWakeRearms = 0;
// 总线静默锁存：进入静默时置位，静默结束后消费一次并重开窗。
static volatile bool tlsNrBusIdleLatched = false;
static volatile uint16_t tlsNrArmCapped = 0;   // 被窗口上限拦下的开窗请求
static volatile uint16_t tlsNrTickStalls = 0;  // tick 间隔超阈值次数
static volatile uint16_t tlsNrLenReject = 0;   // 0x331 长度不符被丢弃的次数
static volatile bool tlsNrLenWarned = false;   // 长度告警只打一次
static volatile uint32_t tlsNrLastTickMs = 0;
static volatile uint32_t tlsNrEpochSeen = 0;
static volatile uint32_t tlsNrWakeCountSeen = 0;
static volatile uint32_t tlsNrWakeRearmCount = 0;

// 本模块是否处于工作状态：被封车 + TLSSC 恢复 + 支持该特性 + CHASSIS 拓扑。
static inline bool tlsNrActive() {
  return bannedCar && tlsscRestoreEnabled &&
         activeProfileTlsscRestoreSupported() && activeCanBIsChassis();
}

// ── 开窗：一次上电 / 一次休眠唤醒都重新开始 60 s 补发窗口 ───────────
static void tlsNrArmWindow(const char *why, uint32_t now) {
  bool capped = false;
  portENTER_CRITICAL(&tlsNrMux);
  // 上电那一窗不经过这里（tick 里 armedMs==0 直接开始计时），所以这里数的是
  // 「上电窗口之外的额外开窗」。
  if (tlsNrWakeRearmCount >= TLS_NR_MAX_WINDOWS) {
    capped = true;
  } else {
    tlsNrArmedMs = now ? now : 1u;
    tlsNrBurst = 0;
    tlsNrLastReplayMs = 0;
    // 重开窗意味着车机可能刚重启并重读 DAS，旧的「车自己在发」判断不再成立。
    tlsNrStockMs = 0;
    if (tlsNrWakeRearms != UINT32_MAX) tlsNrWakeRearms++;
    tlsNrWakeRearmCount++;
  }
  portEXIT_CRITICAL(&tlsNrMux);
  if (capped) {
    if (tlsNrArmCapped != UINT16_MAX) tlsNrArmCapped++;
    T2CAN_SERIAL_PRINTF("[TLSSC] replay window re-arm capped (%s), %u already used\n",
                        why, (unsigned)tlsNrWakeRearmCount);
    return;
  }
  T2CAN_SERIAL_PRINTF("[TLSSC] replay window re-armed (%s) at %lu ms (%u/%u)\n",
                      why, (unsigned long)now, (unsigned)tlsNrWakeRearmCount,
                      (unsigned)TLS_NR_MAX_WINDOWS);
}

// ── 唤醒判定：epoch 变化 / 恢复计数变化 / CAN B 静默后恢复 ──────────
// 只靠「0x331 消失再出现」会漏掉两种真实场景：车机重启但 0x331 一直是热的，
// 以及整车唤醒后 0x331 还没开始发、车机已经在读配置。因此这里用总线级信号。
static void tlsNrDetectWake(uint32_t now) {
  bool rearm = false;
  const char *why = nullptr;

  // tick 间隔防抖：任务被卡住时 lastCanBFrameMs 会显得很旧，恢复后第一轮就会把
  // 「我们自己没在跑」误判成「整车静默后唤醒」。间隔超阈值就作废本轮静默计时；
  // epoch / 恢复计数仍要跟，那是真事件。
  const uint32_t tickGap = tlsNrLastTickMs ? (uint32_t)(now - tlsNrLastTickMs) : 0u;
  tlsNrLastTickMs = now ? now : 1u;
  const bool tickStalled = tickGap > TLS_NR_TICK_GAP_MS;
  if (tickStalled) {
    tlsNrBusIdleLatched = false;
    if (tlsNrTickStalls != UINT16_MAX) tlsNrTickStalls++;
  }

  const uint32_t epoch = canTxEpochSnapshot();
  if (epoch != 0u && tlsNrEpochSeen != 0u && epoch != tlsNrEpochSeen) {
    rearm = true;
    why = "tx epoch";
  }
  if (epoch != 0u) tlsNrEpochSeen = epoch;

  const uint32_t wakeCount = canRecoveryWakeCount;
  if (tlsNrWakeCountSeen != 0u && wakeCount != tlsNrWakeCountSeen) {
    rearm = true;
    if (!why) why = "recovery wake";
  }
  tlsNrWakeCountSeen = wakeCount;

  // 总线静默锁存：只在「静默结束」时触发一次，避免唤醒后每帧都重开窗。
  const uint32_t lastB = lastCanBFrameMs;
  if (!tickStalled && lastB != 0u) {
    const uint32_t gap = (uint32_t)(now - lastB);
    if (gap > TLS_NR_BUS_IDLE_MS) {
      tlsNrBusIdleLatched = true;
    } else if (tlsNrBusIdleLatched) {
      tlsNrBusIdleLatched = false;
      rearm = true;
      if (!why) why = "bus wake";
    }
  }

  if (rearm) tlsNrArmWindow(why ? why : "wake", now);
}

// ── NVS ───────────────────────────────────────────────────────
static void tlsNrLoad() {
  Preferences p;
  // 无论有没有缓存，都要把「唤醒计数基线」对齐到当前值，否则第一帧就会
  // 被当成一次唤醒而多开一个窗口。
  tlsNrWakeCountSeen = canRecoveryWakeCount;
  tlsNrEpochSeen = canTxEpochSnapshot();
  if (!p.begin(TLS_NR_NS, true)) return;
  String hex = p.getString(TLS_NR_KEY_HEX, "");
  p.end();

  // 定长 6 字节 = 12 hex。旧版写进去的 16 hex 缓存判为无效，第一趟重新学一次。
  if (hex.length() == TLS_NR_DLC * 2u) {
    bool ok = true;
    for (uint8_t i = 0; i < TLS_NR_DLC; i++) {
      const char hi = hex[i * 2], lo = hex[i * 2 + 1];
      auto nib = [](char c) -> int8_t {
        if (c >= '0' && c <= '9') return (int8_t)(c - '0');
        if (c >= 'a' && c <= 'f') return (int8_t)(c - 'a' + 10);
        if (c >= 'A' && c <= 'F') return (int8_t)(c - 'A' + 10);
        return -1;
      };
      const int8_t a = nib(hi), b = nib(lo);
      if (a < 0 || b < 0) { ok = false; break; }
      tlsNrFrame[i] = (uint8_t)((a << 4) | b);
    }
    // 只接受已打过 SELF_DRIVING 补丁的载荷（对齐作者 eapNrRecordValid）。
    if (ok && (tlsNrFrame[0] & 0x3FU) == 0x1BU) {
      tlsNrFrameLen = TLS_NR_DLC;
      tlsNrFrameValid = true;
    }
  }
  tlsNrPersisted = tlsNrFrameValid;  // 已从 NVS 读回，本轮不必再写
}

// 每上电周期最多写一次；只允许 Web 任务调用，CAN 任务绝不写 flash。
static void tlsNrPersistFrame() {
  if (tlsNrPersisted || !tlsNrFrameValid) return;
  uint8_t frame[8] = {};
  uint8_t len = 0;
  portENTER_CRITICAL(&tlsNrMux);
  if (tlsNrPersisted || !tlsNrFrameValid) { portEXIT_CRITICAL(&tlsNrMux); return; }
  len = tlsNrFrameLen > TLS_NR_DLC ? TLS_NR_DLC : tlsNrFrameLen;
  memcpy(frame, tlsNrFrame, 8);
  portEXIT_CRITICAL(&tlsNrMux);
  char hex[TLS_NR_DLC * 2u + 1u];
  for (uint8_t i = 0; i < len; i++)
    snprintf(hex + i * 2, 3, "%02X", frame[i]);
  hex[len * 2] = '\0';
  Preferences p;
  if (!p.begin(TLS_NR_NS, false)) return;
  const size_t n = p.putString(TLS_NR_KEY_HEX, hex);
  p.end();
  if (n > 0) tlsNrPersisted = true;
}

// ── 车端 0x331 观察：记录「车确实在自己发」+ 缓存补丁后载荷 ──
// 由 can_runtime.h 的 CAN B 分发在 doInjectTlsscRestore 之后调用。
// 开关关着也缓存（只写 RAM），用户开启 TLSSC restore 时不会白等一轮上电。
static void tlsNrObserve331(const twai_message_t &f) {
  if (f.extd || f.rtr) return;
  const uint32_t now = (uint32_t)millis();
  if (f.data_length_code != TLS_NR_DLC) {
    // 长度对不上就不缓存、不补发：按错长度回放等于往总线写一条形状不对的 DAS
    // 帧。但仍然记「车在发」→ 让位，绝不跟真帧抢总线。计数 + 只打一次日志，
    // 避免「一直不补发」变成查不出原因的无声故障。
    tlsNrStockMs = now ? now : 1u;
    if (tlsNrLenReject != UINT16_MAX) tlsNrLenReject++;
    if (!tlsNrLenWarned) {
      tlsNrLenWarned = true;
      T2CAN_SERIAL_PRINTF("[TLSSC] 0x331 DLC=%u, expected %u; cache skipped\n",
                          (unsigned)f.data_length_code, (unsigned)TLS_NR_DLC);
    }
    return;
  }
  if (TLS_NR_REBOOTFIX && activeProfileIsYl()) return;  // YL 路由未验证，不缓存
  tlsNrStockRx++;
  // 休眠唤醒：0x331 长时间消失后重现 → 车机 MCU 重启并重读 DAS 配置；
  // t2can 设备没断过电，上电窗口早已过期，这里重新开窗。
  // 总线级的唤醒判定在 tlsNrTick() 里做；这里只补 0x331 自身的静默判据。
  // tick 刚停顿过就不算车休眠，那是我们没在跑。
  const uint32_t tickGap = tlsNrLastTickMs ? (uint32_t)(now - tlsNrLastTickMs) : 0u;
  if (tlsNrActive() && tlsNrFrameValid && tlsNrStockMs != 0 &&
      tickGap <= TLS_NR_TICK_GAP_MS &&
      (uint32_t)(now - tlsNrStockMs) >= TLS_NR_WAKE_GAP_MS) {
    tlsNrArmWindow("0x331 gap", now);
  }
  tlsNrStockMs = now;
  // 只缓存要用的形状：byte0 高 2 位保留、低 6 位强制 SELF_DRIVING。
  uint8_t patched[8] = {};
  for (uint8_t i = 0; i < TLS_NR_DLC; i++) patched[i] = f.data[i];
  patched[0] = (uint8_t)((patched[0] & 0xC0U) | 0x1BU);
  bool changed = (tlsNrFrameLen != TLS_NR_DLC) || !tlsNrFrameValid;
  for (uint8_t i = 0; i < TLS_NR_DLC && !changed; i++)
    if (tlsNrFrame[i] != patched[i]) changed = true;
  if (changed) {
    portENTER_CRITICAL(&tlsNrMux);
    for (uint8_t i = 0; i < TLS_NR_DLC; i++) tlsNrFrame[i] = patched[i];
    tlsNrFrameLen = TLS_NR_DLC;
    tlsNrFrameValid = true;
    portEXIT_CRITICAL(&tlsNrMux);
    // RX 热路径绝不写 flash；落盘由 Web 任务的 1 s 节拍完成。
  }
}

// ── 持锁发送：一次拿锁完成「读 epoch → 判屏障 → twai_transmit」────
// 不复用 canTxTwaiTransmit（它内部会再拿一次锁，导致二次拿锁竞态）。
// 调用前必须已持有 canTxBarrierMutex。
static esp_err_t tlsNrTransmitLocked(const twai_message_t *msg) {
  const uint32_t epoch = canTxBarrierState.epoch;
  if (!twaiReady ||
      !canTxBarrierAllowsMaskedPure(canTxBarrierState, epoch, TLS_NR_TX_MASK))
    return ESP_ERR_INVALID_STATE;
  return twai_transmit(msg, 0);
}

// ── 周期性补发：由 CAN B 任务的 service 段调用 ─────────────────
static void tlsNrTick() {
  const bool active = tlsNrActive();
  const uint32_t now = (uint32_t)millis();
  // 唤醒判定在门控之外执行：用户关掉开关时也要跟上 epoch / 唤醒计数，
  // 否则下次开启会被当成一次「epoch 变化」而误开窗。
  tlsNrDetectWake(now);
  if (!active) return;
  if (!twaiReady || canTxAdministrativeHold || canUsbPassive()) return;

  if (tlsNrArmedMs == 0) tlsNrArmedMs = now ? now : 1u;
  if ((uint32_t)(now - tlsNrArmedMs) > TLS_NR_WINDOW_MS) return;
  if (tlsNrBurst >= TLS_NR_MAX_FRAMES) return;
  if (!tlsNrFrameValid) { tlsNrReplaySkip++; return; }

  // 车自己在发 0x331 就让位：读改重发那条路已覆盖，不与真帧抢总线。
  if (tlsNrStockMs && (uint32_t)(now - tlsNrStockMs) < TLS_NR_STOCK_FRESH_MS) {
    tlsNrYielded++;
    return;
  }
  // 唤醒后前 5 秒用 20 Hz 抢占补发：车机重读 DAS 就发生在这几秒里，
  // 10 Hz 有可能整段错过。之后回落到 10 Hz，总帧数上限不变。
  const uint32_t period = ((uint32_t)(now - tlsNrArmedMs) < TLS_NR_WAKE_FAST_MS)
                              ? TLS_NR_WAKE_PERIOD_MS
                              : TLS_NR_PERIOD_MS;
  if (tlsNrLastReplayMs && (uint32_t)(now - tlsNrLastReplayMs) < period) return;
  if (TLS_NR_REBOOTFIX && activeProfileIsYl()) { tlsNrReplaySkip++; return; }

  twai_message_t out = {};
  out.identifier = 0x331;
  out.extd = 0;
  out.rtr = 0;
  out.data_length_code = tlsNrFrameLen;
  for (uint8_t i = 0; i < tlsNrFrameLen; i++) out.data[i] = tlsNrFrame[i];

  esp_err_t err;
  if (TLS_NR_REBOOTFIX) {
    if (!canTxBarrierMutex || xSemaphoreTake(canTxBarrierMutex, 0) != pdTRUE) {
      tlsNrReplayBusy++;
      tlsNrLastErr = (int16_t)ESP_ERR_TIMEOUT;
      return;
    }
    // 持锁一次完成；TLS_NR_TX_MASK 只要求 VH fresh。
    const bool barrierFresh = canTxBarrierAllowsMaskedPure(
        canTxBarrierState, canTxBarrierState.epoch, TLS_NR_TX_MASK);
    if (!barrierFresh) {
      tlsNrGateReject++;
      err = ESP_ERR_INVALID_STATE;
    } else {
      err = tlsNrTransmitLocked(&out);
    }
    xSemaphoreGive(canTxBarrierMutex);
  } else {
    // A/B 旧行为：两次拿锁 + 双新鲜屏障。
    const uint32_t epoch = canTxEpochSnapshot();
    err = canTxTwaiTransmit(&out, epoch);
  }
  tlsNrLastErr = (int16_t)err;
  if (err == ESP_ERR_TIMEOUT) {
    tlsNrReplayBusy++;
    tlsNrQueueBusy++;
    return;  // 不推进节流、不计入 burst，下个周期自然重试
  }
  tlsNrLastReplayMs = now ? now : 1u;
  tlsNrBurst++;
  if (err == ESP_OK) {
    tlsNrReplayOk++;
    if (tlsNrFirstReplayMs == 0) tlsNrFirstReplayMs = tlsNrLastReplayMs;
  } else {
    tlsNrReplayFail++;
  }
}

// ── 状态 JSON（Web 任务调用；顺便完成 NVS 落盘）────────────────
static String tlsNrStatusJson() {
  tlsNrPersistFrame();  // 只在 Web 任务写 flash
  String j = "{";
  j += "\"active\":"; j += tlsNrActive() ? "true" : "false";
  j += ",\"banned\":"; j += bannedCar ? "true" : "false";
  j += ",\"restore\":"; j += tlsscRestoreEnabled ? "true" : "false";
  j += ",\"cacheValid\":"; j += tlsNrFrameValid ? "true" : "false";
  j += ",\"cacheLen\":"; j += String((unsigned)tlsNrFrameLen);
  j += ",\"stockRx\":"; j += String((unsigned long)tlsNrStockRx);
  j += ",\"lenReject\":"; j += String((unsigned)tlsNrLenReject);
  j += ",\"replayOk\":"; j += String((unsigned long)tlsNrReplayOk);
  j += ",\"replayFail\":"; j += String((unsigned long)tlsNrReplayFail);
  j += ",\"replayBusy\":"; j += String((unsigned long)tlsNrReplayBusy);
  j += ",\"gateReject\":"; j += String((unsigned long)tlsNrGateReject);
  j += ",\"queueBusy\":"; j += String((unsigned long)tlsNrQueueBusy);
  j += ",\"yielded\":"; j += String((unsigned long)tlsNrYielded);
  j += ",\"firstReplayMs\":"; j += String((unsigned long)tlsNrFirstReplayMs);
  j += ",\"txMask\":"; j += String((unsigned)TLS_NR_TX_MASK);
  j += ",\"burst\":"; j += String((unsigned)tlsNrBurst);
  j += ",\"wakeRearms\":"; j += String((unsigned long)tlsNrWakeRearms);
  j += ",\"wakeRearmCount\":"; j += String((unsigned long)tlsNrWakeRearmCount);
  j += ",\"maxWindows\":"; j += String((unsigned)TLS_NR_MAX_WINDOWS);
  j += ",\"armCapped\":"; j += String((unsigned)tlsNrArmCapped);
  j += ",\"tickStalls\":"; j += String((unsigned)tlsNrTickStalls);
  j += ",\"busIdleLatched\":"; j += tlsNrBusIdleLatched ? "true" : "false";
  j += ",\"wakeFastPeriodMs\":"; j += String((unsigned)TLS_NR_WAKE_PERIOD_MS);
  j += ",\"wakeFastWindowMs\":"; j += String((unsigned)TLS_NR_WAKE_FAST_MS);
  j += ",\"wakeGapMs\":"; j += String((unsigned)TLS_NR_WAKE_GAP_MS);
  j += ",\"periodMs\":"; j += String((unsigned)TLS_NR_PERIOD_MS);
  j += ",\"lastErr\":"; j += String((int)tlsNrLastErr);
  j += ",\"rebootfix\":"; j += TLS_NR_REBOOTFIX ? "true" : "false";
  j += "}";
  return j;
}
