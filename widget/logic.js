// 雷柏鼠标 DeskBox 卡片（v1.10.0）：
// - 原生 command source 定时运行 --poll 刷新鼠标状态与预取的 DPI/回报率/配置列表。
// - 点击磁贴立即弹出本地缓存列表；点选后立即更新界面，后台异步写入硬件。

const FIELDS = [
  "m_online", "m_model", "m_img", "m_conn", "m_connText", "m_connIcon",
  "m_connTone", "m_connColor", "m_battery", "m_batColor", "m_charging",
  "m_dpi", "m_dpiColor", "m_rate", "m_rateColor", "m_config", "m_mode",
  "m_sensorMode", "m_sensorModeVal", "m_sensorModeColor",
  "m_summary", "m_updated"
];

const PICKER_META = {
  dpi: { popoverId: "dpiPicker", setArg: "--set-dpi", title: "DPI" },
  rate: { popoverId: "ratePicker", setArg: "--set-rate", title: "回报率" },
  cfg: { popoverId: "configPicker", setArg: "--set-config", title: "配置" },
  perf: { popoverId: "sensorPicker", setArg: "--set-sensor-mode", title: "性能模式" }
};

const RR_HZ_BY_VAL = { "8": 125, "4": 250, "2": 500, "1": 1000, "132": 2000, "130": 4000, "129": 8000 };

// 官方性能模式定义（value 与寄存器 0~5 一致）
const SENSOR_MODES = [
  { value: "5", short: "狂暴", title: "狂暴竞技模式", icon: "🚀", desc: "≥20K 引擎速率 · 疾速扫描", color: "danger" },
  { value: "4", short: "竞技", title: "竞技超核模式", icon: "⚡", desc: "≥13K FPS 引擎扫描 · 全速竞技", color: "warning" },
  { value: "3", short: "超核", title: "超核模式", icon: "🔥", desc: "超核电竞 · 微秒响应", color: "warning" },
  { value: "2", short: "火力", title: "火力模式", icon: "🎮", desc: "High Performance · 电竞游戏", color: "accent" },
  { value: "1", short: "均衡", title: "均衡模式", icon: "⚖️", desc: "Low Power · 游戏娱乐均衡省电", color: "success" },
  { value: "0", short: "节能", title: "办公节能模式", icon: "🍃", desc: "Office · 最低功耗长效续航", color: "emerald" }
];

// 各回报率（Hz）允许的 sensorMode 值（与官方 A_HUB 一致）
const RR_ALLOWED_BY_HZ = {
  "125": [1, 0], "250": [1, 0], "500": [2, 1, 0], "1000": [5, 4, 3, 2, 1],
  "2000": [5, 4, 3, 2], "4000": [5, 4, 3], "8000": [5, 4, 3]
};

function getProbePath(ctx) {
  if (!ctx.settings) return "";
  return String(ctx.settings.probePath || "").trim();
}

function markActive(list, isActive) {
  return (list || []).map(function (it) {
    const on = isActive(it);
    const baseSub = String(it.baseSub || String(it.sub || "").replace(" · 当前", "").replace("✓ 当前使用", ""));
    const next = {};
    for (const k in it) next[k] = it[k];
    next.baseSub = baseSub;
    next.active = on ? "true" : "false";
    next.tone = on ? "accent" : "subtle";
    next.sub = on ? "✓ 当前使用" : baseSub;
    return next;
  });
}

function buildSensorOptions(ctx) {
  const curVal = String(ctx.state.m_sensorModeVal || "2");
  const curRate = String(ctx.state.m_rate || "1000");
  const allowed = RR_ALLOWED_BY_HZ[curRate] || RR_ALLOWED_BY_HZ["1000"];
  return SENSOR_MODES.map(function (m) {
    const on = String(m.value) === curVal;
    const ok = allowed.indexOf(Number(m.value)) >= 0;
    const next = {
      value: m.value,
      label: m.icon + " " + m.title,
      desc: m.desc,
      active: on ? "true" : "false",
      enabled: ok ? "true" : "false",
      tone: on ? "accent" : (ok ? "subtle" : "default"),
      labelColor: ok ? "default" : "muted",
      sub: on ? "✓ 当前使用" : (ok ? m.desc : "需切换到对应回报率后可用")
    };
    return next;
  });
}

function syncComputedFromCache(ctx) {
  ctx.state.dpiOptions = markActive(Array.isArray(ctx.state.dpiOptions) ? ctx.state.dpiOptions : [], function (it) {
    return String(it.label || "") === String(ctx.state.m_dpi || "") + " DPI";
  });
  ctx.state.rateOptions = markActive(Array.isArray(ctx.state.rateOptions) ? ctx.state.rateOptions : [], function (it) {
    return String(it.label || "") === String(ctx.state.m_rate || "") + " Hz";
  });
  ctx.state.configOptions = markActive(Array.isArray(ctx.state.configOptions) ? ctx.state.configOptions : [], function (it) {
    return String(it.label || "") === String(ctx.state.m_config || "");
  });
  ctx.state.sensorOptions = buildSensorOptions(ctx);
}

function saveOptionsToCache(ctx, opts) {
  if (!opts || typeof opts !== "object") return;
  if (Array.isArray(opts.dpis)) ctx.state.dpiOptions = opts.dpis;
  if (Array.isArray(opts.rates)) ctx.state.rateOptions = opts.rates;
  if (Array.isArray(opts.cfgs)) ctx.state.configOptions = opts.cfgs;
  syncComputedFromCache(ctx);
}

function applyPayload(ctx, text) {
  if (!text) return false;
  let d;
  try {
    d = JSON.parse(text);
  } catch (e) {
    return false;
  }
  if (!d || typeof d !== "object") return false;
  const optPending = Number(ctx.state._optimisticAt || 0) > 0 && Date.now() - Number(ctx.state._optimisticAt || 0) < 1200;
  for (const k of FIELDS) {
    if (d[k] !== undefined && d[k] !== null) {
      if (optPending && (k === "m_dpi" || k === "m_rate" || k === "m_config" || k === "m_sensorMode" || k === "m_sensorModeVal" || k === "m_summary")) continue;
      ctx.state[k] = String(d[k]);
    }
  }
  // 若本次返回附带新的性能模式但前端仍在乐观保护期，不覆盖
  if (d.options) saveOptionsToCache(ctx, d.options);
  else syncComputedFromCache(ctx);
  return true;
}

function parseLastJson(res) {
  if (!res) return null;
  const raw = res.text || res.stdout || (res.data && res.data.stdout) || "";
  const lines = String(raw).split(/\r?\n/);
  for (let i = lines.length - 1; i >= 0; i--) {
    const s = lines[i].trim();
    if (!s || s[0] !== "{") continue;
    try { return JSON.parse(s); } catch (e) {}
  }
  return null;
}

function openPicker(ctx, kind) {
  const meta = PICKER_META[kind];
  if (!meta) return;
  ctx.state._pickerKind = kind;
  syncComputedFromCache(ctx);
  ctx.dispatch({ type: "popover.open", popoverId: meta.popoverId });
}

export function openDpiPicker(ctx) { openPicker(ctx, "dpi"); }
export function openRatePicker(ctx) { openPicker(ctx, "rate"); }
export function openConfigPicker(ctx) { openPicker(ctx, "cfg"); }
export function openSensorPicker(ctx) { openPicker(ctx, "perf"); }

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
        ctx.state.m_sensorMode = m.icon + m.short;
        ctx.state.m_sensorModeVal = m.value;
        ctx.state.m_sensorModeColor = m.color;
        break;
      }
    }
  }
  syncComputedFromCache(ctx);
}

export function pickOption(ctx) {
  if (!ctx || !ctx.state) return;
  const ev = ctx.event || {};
  const value = String(ev.arg !== undefined && ev.arg !== null ? ev.arg : "").trim();
  const kind = String(ctx.state._pickerKind || "dpi");
  const meta = PICKER_META[kind] || PICKER_META.dpi;

  ctx.dispatch({ type: "popover.close", popoverId: meta.popoverId });
  if (!value || value === "undefined" || value === "null") return;
  if (String(ctx.state._actionBusy || "") === "true") return;

  // 性能模式不支持当前回报率时给出提示而不写入
  if (kind === "perf") {
    const curRate = String(ctx.state.m_rate || "1000");
    const allowed = RR_ALLOWED_BY_HZ[curRate] || [2, 1];
    if (allowed.indexOf(Number(value)) < 0) {
      ctx.state.m_summary = "当前回报率不支持该性能模式";
      return;
    }
  }

  const exe = getProbePath(ctx);
  if (!exe) {
    ctx.state.m_summary = "请先在设置中选择 rapoo-probe.exe 路径";
    return;
  }

  ctx.state._actionBusy = "true";
  ctx.state._optimisticAt = String(Date.now());
  ctx.state.m_summary = meta.title + "正在应用…";
  applyOptimistic(ctx, kind, value);

  ctx.dispatch({
    type: "command.run",
    id: "mouseAction",
    jobKey: "rapooAction",
    executable: exe,
    arguments: [meta.setArg, value],
    longRunning: false,
    timeoutMs: 10000,
    onComplete: "onRapooActionComplete"
  });
}

export function onInit(ctx) {
  if (!Array.isArray(ctx.state.dpiOptions)) ctx.state.dpiOptions = [];
  if (!Array.isArray(ctx.state.rateOptions)) ctx.state.rateOptions = [];
  if (!Array.isArray(ctx.state.configOptions)) ctx.state.configOptions = [];
  if (!Array.isArray(ctx.state.sensorOptions)) ctx.state.sensorOptions = [];
  syncComputedFromCache(ctx);
  ctx.state._pickerKind = "dpi";
}

export function onSourceData(ctx, sourceId, rawText) {
  if (sourceId !== "rapooPoll") return;
  if (rawText) {
    try {
      const d = JSON.parse(rawText);
      if (d && d.options) saveOptionsToCache(ctx, d.options);
    } catch (e) {}
  }
  syncComputedFromCache(ctx);
}

export function onRapooActionComplete(ctx, res) {
  ctx.state._actionBusy = "false";
  ctx.state._optimisticAt = "0";
  if (!res) return;
  if (!res.cancelled && res.ok === false) {
    ctx.state.m_summary = "修改失败：" + String(res.error || "命令执行失败").slice(0, 40);
    return;
  }
  if (res.cancelled) return;
  const d = parseLastJson(res);
  if (d) {
    if (d.m_summary && d.m_summary.indexOf("操作失败") === 0) {
      ctx.state.m_summary = d.m_summary;
    }
    applyPayload(ctx, JSON.stringify(d));
    // 若后端返回操作失败（如模式不受支持），显示错误信息并刷新性能模式列表
    if (d.m_summary && (d.m_summary.indexOf("操作失败") === 0 || d.m_summary.indexOf("不支持") >= 0)) {
      ctx.state.m_summary = d.m_summary.replace("操作失败: ", "修改失败：");
    }
  } else {
    ctx.state.m_summary = ctx.state.m_dpi + " DPI · " + ctx.state.m_rate + "Hz · " + ctx.state.m_config;
  }
  syncComputedFromCache(ctx);
}

export function onTick(ctx, nowMs) {
  const rawOpt = ctx.state.m_optJson;
  if (rawOpt && rawOpt !== ctx.state._optHandled) {
    try {
      const opts = JSON.parse(rawOpt);
      saveOptionsToCache(ctx, opts);
      ctx.state._optHandled = String(rawOpt);
    } catch (e) {}
  }
  const sig = String(ctx.state.m_dpi) + "|" + String(ctx.state.m_rate) + "|" + String(ctx.state.m_config) + "|" + String(ctx.state.m_sensorModeVal);
  if (sig !== ctx.state._lastHlSig) {
    ctx.state._lastHlSig = sig;
    syncComputedFromCache(ctx);
  }
}
