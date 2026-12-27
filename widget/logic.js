// 雷柏鼠标 DeskBox 卡片（v1.10.2 顺滑版）
// - 列表全部用紧凑单行布局（数值在左、说明/勾选在右），7 个档位一屏完整放下，无滚动裁切。
// - 状态刷新只改字符串字段，不重复重建列表数组，避免全卡片重绘卡顿。
// - 每天自动检查 GitHub 最新版本并在后台静默更新。

const PICKER_META = {
  dpi: { popoverId: "dpiPicker", setArg: "--set-dpi", title: "DPI" },
  rate: { popoverId: "ratePicker", setArg: "--set-rate", title: "回报率" },
  cfg: { popoverId: "configPicker", setArg: "--set-config", title: "配置" },
  perf: { popoverId: "sensorPicker", setArg: "--set-sensor-mode", title: "性能模式" }
};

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

// 把后端原始列表规整成精简单项（只保留 value / label / shortSub 三个短字段）
function buildCompactList(list) {
  if (!Array.isArray(list)) return [];
  return list.map(function (it) {
    let raw = String(it.sub || it.baseSub || "").replace(" · 当前", "").replace("✓ 当前使用", "");
    if (raw.length > 5) raw = raw.slice(0, 5);
    return { value: String(it.value), label: String(it.label || ""), shortSub: raw };
  });
}

function buildSensorRows(curModeVal, curRateHz) {
  const allowed = RR_ALLOWED_BY_HZ[String(curRateHz)] || RR_ALLOWED_BY_HZ["1000"];
  return SENSOR_MODES.map(function (m) {
    const on = String(m.value) === String(curModeVal);
    const ok = allowed.indexOf(Number(m.value)) >= 0;
    return {
      value: m.value,
      label: m.label,
      sub: on ? "✓ 当前" : (ok ? "可选" : "需调回报率"),
      tone: on ? "accent" : (ok ? "subtle" : "default"),
      labelColor: ok ? "default" : "muted",
      subColor: on ? "accent" : (ok ? "muted" : "warning"),
      enabled: ok ? "true" : "false"
    };
  });
}

function refreshLists(ctx, rawDpi, rawRate, rawCfg) {
  if (Array.isArray(rawDpi)) {
    ctx.state.dpiOptions = buildCompactList(rawDpi);
  }
  if (Array.isArray(rawCfg)) {
    ctx.state.configOptions = buildCompactList(rawCfg);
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
  if (String(ctx.state._actionBusy || "") === "true") return;

  if (kind === "perf") {
    const allowed = RR_ALLOWED_BY_HZ[String(ctx.state.m_rate || "1000")] || [2, 1];
    if (allowed.indexOf(Number(value)) < 0) return;
  }
  const exe = getProbePath(ctx);
  if (!exe) return;

  ctx.state._actionBusy = "true";
  ctx.state._optimisticAt = String(Date.now());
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

export function onInit(ctx) {
  if (!Array.isArray(ctx.state.dpiOptions)) ctx.state.dpiOptions = [];
  if (!Array.isArray(ctx.state.rateOptions)) ctx.state.rateOptions = [];
  if (!Array.isArray(ctx.state.configOptions)) ctx.state.configOptions = [];
  if (!Array.isArray(ctx.state.sensorOptions)) ctx.state.sensorOptions = [];
  ctx.state._lastUpdateCheck = ctx.state._lastUpdateCheck || "0";
  ctx.state._updateText = ctx.state._updateText || "";
}

export function onSourceData(ctx, sourceId, rawText) {
  if (sourceId !== "rapooPoll" || !rawText) return;
  // 仅更新勾选与数值字符串，绝不重建选项列表数组，避免轮询导致界面卡顿
}

export function onRapooActionComplete(ctx, res) {
  ctx.state._actionBusy = "false";
  ctx.state._optimisticAt = "0";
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
        "m_sensorMode", "m_sensorModeVal", "m_sensorModeColor", "m_summary", "m_battery"
      ];
      for (const k of fields) {
        if (d[k] !== undefined && d[k] !== null) ctx.state[k] = String(d[k]);
      }
      if (d.m_summary && (d.m_summary.indexOf("操作失败") >= 0 || d.m_summary.indexOf("不支持") >= 0)) {
        ctx.state.m_summary = d.m_summary.replace("操作失败: ", "修改失败：");
      }
      break;
    } catch (e) {}
  }
}

export function onTick(ctx, nowMs) {
  // 仅在首次没有选项缓存、或鼠标切换了配置槽位时，拉取一次选项列表（平时轮询只刷新轻量数值）
  const cfgIdx = String(ctx.state.m_cfgIdx || "0");
  const hasList = Array.isArray(ctx.state.dpiOptions) && ctx.state.dpiOptions.length > 0
    && Array.isArray(ctx.state.configOptions) && ctx.state.configOptions.length > 0;
  if (ctx.state._optCfgIdx === undefined) ctx.state._optCfgIdx = "";
  if (ctx.state._fetchingOpts !== "true" && (!hasList || ctx.state._optCfgIdx !== cfgIdx) && nowMs - Number(ctx.state._optLastTry || 0) > 8000) {
    const exe0 = getProbePath(ctx);
    if (exe0) {
      ctx.state._optLastTry = String(nowMs);
      ctx.state._fetchingOpts = "true";
      ctx.state._optCfgIdx = cfgIdx;
      ctx.dispatch({
        type: "command.run",
        jobKey: "rapooFetchOpts",
        executable: exe0,
        arguments: ["--options"],
        longRunning: false,
        timeoutMs: 10000,
        onComplete: "onFetchOptsComplete"
      });
    }
  }

  // 自动检查 GitHub 新版本（每天一次，由后台命令静默检查并更新）
  const exe = getProbePath(ctx);
  const lastChk = Number(ctx.state._lastUpdateCheck || 0);
  const autoEnabled = !ctx.settings || (ctx.settings.autoUpdate !== false && ctx.settings.autoUpdate !== "false");
  if (exe && autoEnabled && nowMs - lastChk > 86400000 && ctx.state._checkingUpdate !== "true") {
    ctx.state._lastUpdateCheck = String(nowMs);
    ctx.state._checkingUpdate = "true";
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
  if (!exe || ctx.state._checkingUpdate === "true") return;
  ctx.state._checkingUpdate = "true";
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

export function onFetchOptsComplete(ctx, res) {
  ctx.state._fetchingOpts = "false";
  if (!res || res.cancelled) return;
  const raw = res.text || (res.data && res.data.stdout) || "";
  const lines = String(raw).split(/\r?\n/);
  for (let i = lines.length - 1; i >= 0; i--) {
    const s = lines[i].trim();
    if (!s || s[0] !== "{") continue;
    try {
      const d = JSON.parse(s);
      if (d && d.options) {
        refreshLists(ctx, d.options.dpis, null, d.options.cfgs);
        break;
      }
    } catch (e) {}
  }
}

export function onAutoUpdateComplete(ctx, res) {
  ctx.state._checkingUpdate = "false";
  if (!res || res.cancelled) return;
  const raw = res.text || (res.data && res.data.stdout) || "";
  const line = String(raw).trim().split(/\r?\n/).pop();
  if (!line) return;
  try {
    const d = JSON.parse(line);
    if (d) {
      if (d.updated) {
        ctx.state._updateText = "已更新至 v" + String(d.latest || "") + "，正在重启…";
      } else if (d.ok === false) {
        ctx.state._updateText = "检查失败：" + String(d.message || "");
      } else {
        ctx.state._updateText = "当前已是最新版本 v" + String(d.current || "");
      }
    }
  } catch (e) {}
}


export function pickSensorGrid(ctx) {
  if (!ctx || !ctx.state) return;
  ctx.dispatch({ type: "popover.close", popoverId: "sensorPicker" });
  const value = ctx.event && ctx.event.arg !== undefined ? ctx.event.arg : "";
  if (!value) return;
  const allowed = RR_ALLOWED_BY_HZ[String(ctx.state.m_rate || "1000")] || [2, 1];
  if (allowed.indexOf(Number(value)) < 0) return; // disabled mode: just close, do not write
  runSetCommand(ctx, "perf", "--set-sensor-mode", value);
}
