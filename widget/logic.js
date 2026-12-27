// 雷柏鼠标 DeskBox 卡片（v1.10.5）
// - 状态与选项列表均由 DeskBox 原生 command source（--poll）通过 stateMap 自动写入 state，零命令回调死锁。
// - 仅当选项字符串变化时才生成一次列表数组，平时轮询只刷新数值，丝滑无重绘卡顿。
// - 每天自动检查 GitHub 最新 Release 并自动升级。

const RR_HZ_BY_VAL = { "8": 125, "4": 250, "2": 500, "1": 1000, "132": 2000, "130": 4000, "129": 8000 };

const SENSOR_MODES = [
  { value: "5", short: "狂暴", label: "🚀 狂暴竞技模式", color: "danger" },
  { value: "4", short: "竞技", label: "⚡ 竞技超核模式", color: "warning" },
  { value: "3", short: "超核", label: "🔥 超核模式", color: "warning" },
  { value: "2", short: "火力", label: "🎮 火力模式", color: "accent" },
  { value: "1", short: "均衡", label: "⚖️ 均衡模式", color: "success" },
  { value: "0", short: "节能", label: "🍃 办公节能模式", color: "emerald" }
];

const RR_ALLOWED_BY_HZ = {
  "125": [1, 0], "250": [1, 0], "500": [2, 1, 0], "1000": [5, 4, 3, 2, 1],
  "2000": [5, 4, 3, 2], "4000": [5, 4, 3], "8000": [5, 4, 3]
};

function getProbePath(ctx) {
  if (!ctx.settings) return "";
  return String(ctx.settings.probePath || "").trim();
}

// 解析精简选项串 {"c":0,"d":[[档位序号,DPI],...],"k":[[配置序号,"名称"],...]} -> 卡片网格所需结构
function applyCompactOptions(ctx) {
  const raw = String(ctx.state.m_optPayload || "");
  if (!raw) return;
  if (raw === String(ctx.state._optPayloadApplied || "")) return;
  try {
    const d = JSON.parse(raw);
    if (!d || !Array.isArray(d.d)) return;
    ctx.state.dpiOptions = d.d.map(function (pair) {
      return { value: String(pair[0]), label: String(pair[1]) + " DPI" };
    });
    if (Array.isArray(d.k)) {
      ctx.state.configOptions = d.k.map(function (pair) {
        return { value: String(pair[0]), label: String(pair[1]) };
      });
    }
    ctx.state._optPayloadApplied = raw;
  } catch (e) {
    ctx.state._optParseErr = String(e).slice(0, 40);
  }
}

function applyOptimistic(ctx, kind, value) {
  if (kind === "dpi") {
    for (const it of ctx.state.dpiOptions || []) {
      if (String(it.value) === String(value)) {
        const num = parseInt(String(it.label || ""), 10);
        if (num > 0) ctx.state.m_dpi = String(num);
        break;
      }
    }
  } else if (kind === "rate") {
    const hz = RR_HZ_BY_VAL[String(value)];
    if (hz) ctx.state.m_rate = String(hz);
  } else if (kind === "cfg") {
    for (const it of ctx.state.configOptions || []) {
      if (String(it.value) === String(value)) {
        ctx.state.m_config = String(it.label || "");
        break;
      }
    }
  } else if (kind === "perf") {
    for (const m of SENSOR_MODES) {
      if (String(m.value) === String(value)) {
        ctx.state.m_sensorMode = m.label.split(" ")[0] + m.short;
        ctx.state.m_sensorModeVal = m.value;
        ctx.state.m_sensorModeColor = m.color;
        break;
      }
    }
  }
}

function runSetCommand(ctx, kind, setArg, value) {
  value = String(value !== undefined && value !== null ? value : "").trim();
  if (!value || value === "undefined" || value === "null") return;
  // 用时间戳做短防抖（1.5秒）而非布尔锁，避免某次回调丢失导致永久无法点击
  const now = Date.now();
  if (now - Number(ctx.state._lastSetAt || 0) < 1500) return;

  if (kind === "perf") {
    const allowed = RR_ALLOWED_BY_HZ[String(ctx.state.m_rate || "1000")] || [2, 1];
    if (allowed.indexOf(Number(value)) < 0) return;
  }
  const exe = getProbePath(ctx);
  if (!exe) {
    ctx.state.m_summary = "请先在设置中选择 rapoo-probe.exe 路径";
    return;
  }

  ctx.state._lastSetAt = String(now);
  ctx.state._actionBusy = "true";
  applyOptimistic(ctx, kind, value);

  ctx.dispatch({
    type: "command.run",
    jobKey: "rapooAction",
    executable: exe,
    arguments: [setArg, value],
    longRunning: false,
    timeoutMs: 8000,
    onComplete: "onRapooActionComplete"
  });
}

export function setDpiValue(ctx) { runSetCommand(ctx, "dpi", "--set-dpi", ctx && ctx.event && ctx.event.arg); }
export function setRateValue(ctx) { runSetCommand(ctx, "rate", "--set-rate", ctx && ctx.event && ctx.event.arg); }
export function setConfigValue(ctx) { runSetCommand(ctx, "cfg", "--set-config", ctx && ctx.event && ctx.event.arg); }
export function setSensorValue(ctx) { runSetCommand(ctx, "perf", "--set-sensor-mode", ctx && ctx.event && ctx.event.arg); }

export function pickSensorGrid(ctx) {
  if (!ctx || !ctx.state) return;
  ctx.dispatch({ type: "popover.close", popoverId: "sensorPicker" });
  setSensorValue(ctx);
}

export function onInit(ctx) {
  if (!Array.isArray(ctx.state.dpiOptions)) ctx.state.dpiOptions = [];
  if (!Array.isArray(ctx.state.configOptions)) ctx.state.configOptions = [];
  ctx.state._lastUpdateCheck = ctx.state._lastUpdateCheck || "0";
  ctx.state._updateText = ctx.state._updateText || "";
  applyCompactOptions(ctx);
}

export function onSourceData(ctx, sourceId, rawText) {
  if (sourceId !== "rapooPoll") return;
  applyCompactOptions(ctx);
}

export function onRapooActionComplete(ctx, res) {
  ctx.state._actionBusy = "false";
  if (!res || res.cancelled) return;
  const raw = res.text || res.stdout || (res.data && res.data.stdout) || "";
  const lines = String(raw).split(/\r?\n/);
  for (let i = lines.length - 1; i >= 0; i--) {
    const s = lines[i].trim();
    if (!s || s[0] !== "{") continue;
    try {
      const d = JSON.parse(s);
      const fields = [
        "m_dpi", "m_dpiColor", "m_rate", "m_rateColor", "m_config",
        "m_sensorMode", "m_sensorModeVal", "m_sensorModeColor", "m_summary", "m_battery", "m_cfgIdx"
      ];
      for (const k of fields) {
        if (d[k] !== undefined && d[k] !== null) ctx.state[k] = String(d[k]);
      }
      if (d.m_summary && (d.m_summary.indexOf("操作失败") >= 0 || d.m_summary.indexOf("不支持") >= 0)) {
        ctx.state.m_summary = d.m_summary.replace("操作失败: ", "修改失败：");
      }
      // 如果切换了配置槽位，让下次轮询附带的新配置列表自动刷新（清掉已应用标记前判断内容不同）
      break;
    } catch (e) {}
  }
}

export function onTick(ctx, nowMs) {
  applyCompactOptions(ctx);

  const exe = getProbePath(ctx);
  const lastChk = Number(ctx.state._lastUpdateCheck || 0);
  const autoEnabled = !ctx.settings || (ctx.settings.autoUpdate !== false && ctx.settings.autoUpdate !== "false");
  if (exe && autoEnabled && nowMs - lastChk > 86400000 && nowMs - Number(ctx.state._lastChkAttempt || 0) > 120000) {
    ctx.state._lastUpdateCheck = String(nowMs);
    ctx.state._lastChkAttempt = String(nowMs);
    ctx.dispatch({
      type: "command.run",
      jobKey: "rapooAutoUpdate",
      executable: exe,
      arguments: ["--auto-update"],
      longRunning: false,
      timeoutMs: 60000,
      onComplete: "onAutoUpdateComplete"
    });
  }
}

export function checkUpdateNow(ctx) {
  const exe = getProbePath(ctx);
  if (!exe) return;
  ctx.state._updateText = "正在检查最新版本…";
  ctx.dispatch({
    type: "command.run",
    jobKey: "rapooAutoUpdate",
    executable: exe,
    arguments: ["--auto-update", "--force-update"],
    longRunning: false,
    timeoutMs: 60000,
    onComplete: "onAutoUpdateComplete"
  });
}

export function onAutoUpdateComplete(ctx, res) {
  if (!res || res.cancelled) return;
  const raw = res.text || (res.data && res.data.stdout) || "";
  const line = String(raw).trim().split(/\r?\n/).pop();
  if (!line) return;
  try {
    const d = JSON.parse(line);
    if (d && d.updated) {
      ctx.state._updateText = "已更新至 v" + String(d.latest || "") + "，正在重启…";
    } else if (d && d.ok === false) {
      ctx.state._updateText = "检查失败：" + String(d.message || "");
    } else if (d) {
      ctx.state._updateText = "当前已是最新版本 v" + String(d.current || "");
    }
  } catch (e) {}
}
