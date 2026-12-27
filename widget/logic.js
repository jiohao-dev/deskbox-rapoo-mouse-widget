// 雷柏鼠标 DeskBox 卡片（v1.9.1 流畅版）：
// 1. DeskBox 后台常驻 rapoo-probe.exe --watch 实时刷新鼠标状态；后台静默预取档位列表。
// 2. 选项列表持久化缓存在 ctx.state 中，点击磁贴零等待立即弹出。
// 3. 点选后立即关闭浮层并更新界面数值，后台极速写入硬件并用真实返回值校准。

const FIELDS = [
  "m_online", "m_model", "m_img", "m_conn", "m_connText", "m_connIcon",
  "m_connTone", "m_connColor", "m_battery", "m_batColor", "m_charging",
  "m_dpi", "m_dpiColor", "m_rate", "m_rateColor", "m_config", "m_mode",
  "m_summary", "m_updated"
];

const PICKER_META = {
  dpi: { popoverId: "dpiPicker", setArg: "--set-dpi", title: "DPI", cacheKey: "_cacheDpi" },
  rate: { popoverId: "ratePicker", setArg: "--set-rate", title: "回报率", cacheKey: "_cacheRate" },
  cfg: { popoverId: "configPicker", setArg: "--set-config", title: "配置", cacheKey: "_cacheCfg" }
};

const RR_HZ_BY_VAL = { "8": 125, "4": 250, "2": 500, "1": 1000, "132": 2000, "130": 4000, "129": 8000 };

function getProbePath(ctx) {
  if (!ctx.settings) return "";
  return String(ctx.settings.probePath || "").trim();
}

function parseList(raw) {
  if (!raw) return [];
  try {
    const arr = typeof raw === "string" ? JSON.parse(raw) : raw;
    return Array.isArray(arr) ? arr : [];
  } catch (e) {
    return [];
  }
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

function syncComputedFromCache(ctx) {
  ctx.state.dpiOptions = markActive(Array.isArray(ctx.state.dpiOptions) ? ctx.state.dpiOptions : parseList(ctx.state._cacheDpi), function (it) {
    return String(it.label || "") === String(ctx.state.m_dpi || "") + " DPI";
  });
  ctx.state.rateOptions = markActive(Array.isArray(ctx.state.rateOptions) ? ctx.state.rateOptions : parseList(ctx.state._cacheRate), function (it) {
    return String(it.label || "") === String(ctx.state.m_rate || "") + " Hz";
  });
  ctx.state.configOptions = markActive(Array.isArray(ctx.state.configOptions) ? ctx.state.configOptions : parseList(ctx.state._cacheCfg), function (it) {
    return String(it.label || "") === String(ctx.state.m_config || "");
  });
}

function saveOptionsToCache(ctx, opts) {
  if (!opts || typeof opts !== "object") return;
  if (Array.isArray(opts.dpis)) ctx.state.dpiOptions = opts.dpis;
  if (Array.isArray(opts.rates)) ctx.state.rateOptions = opts.rates;
  if (Array.isArray(opts.cfgs)) ctx.state.configOptions = opts.cfgs;
  ctx.state._optionsCachedAt = String(Date.now());
  syncComputedFromCache(ctx);
}

function startWatch(ctx, exe) {
  const now = Date.now();
  ctx.state._probeLastStart = String(now);
  ctx.state._probeBeat = String(now);
  ctx.state._probePath = exe;
  ctx.state._probeStatus = "starting";
  ctx.dispatch([
    { type: "job.cancel", jobKey: "rapooWatch" },
    {
      type: "command.run",
      id: "rapooWatch",
      jobKey: "rapooWatch",
      executable: exe,
      arguments: ["--watch"],
      longRunning: true,
      onProgress: "onRapooProgress",
      onComplete: "onRapooComplete"
    }
  ]);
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
  // 刚点击完本地乐观更新后的 1.2 秒内，忽略后台旧轮询数值，防止数值闪回
  const optPending = Number(ctx.state._optimisticAt || 0) > 0 && Date.now() - Number(ctx.state._optimisticAt || 0) < 1200;
  for (const k of FIELDS) {
    if (d[k] !== undefined && d[k] !== null) {
      if (optPending && (k === "m_dpi" || k === "m_rate" || k === "m_config" || k === "m_summary")) continue;
      ctx.state[k] = String(d[k]);
    }
  }
  if (d.options) {
    saveOptionsToCache(ctx, d.options);
  } else {
    syncComputedFromCache(ctx);
  }
  ctx.state._probeBeat = String(Date.now());
  ctx.state._probeStatus = "ok";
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
  // 纯本地缓存渲染：不触发任何外部命令，点击即秒开
  ctx.state._pickerKind = kind;
  syncComputedFromCache(ctx);
  ctx.dispatch({ type: "popover.open", popoverId: meta.popoverId });
}

export function openDpiPicker(ctx) {
  openPicker(ctx, "dpi");
}

export function openRatePicker(ctx) {
  openPicker(ctx, "rate");
}

export function openConfigPicker(ctx) {
  openPicker(ctx, "cfg");
}

function applyOptimistic(ctx, kind, value) {
  if (kind === "dpi") {
    const list = Array.isArray(ctx.state.dpiOptions) ? ctx.state.dpiOptions : [];
    for (const it of list) {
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
    const list = Array.isArray(ctx.state.configOptions) ? ctx.state.configOptions : [];
    for (const it of list) {
      if (String(it.value) === String(value)) {
        ctx.state.m_config = String(it.label || "");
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

  // 立即关闭浮层并更新卡片数值（零等待视觉反馈）
  ctx.dispatch({ type: "popover.close", popoverId: meta.popoverId });
  if (!value || value === "undefined" || value === "null") return;
  if (String(ctx.state._actionBusy || "") === "true") return;

  const exe = getProbePath(ctx);
  if (!exe) {
    ctx.state.m_summary = "请先在设置中选择 rapoo-probe.exe 路径";
    return;
  }

  ctx.state._actionBusy = "true";
  ctx.state._optimisticAt = String(Date.now());
  ctx.state.m_summary = meta.title + "已设为选中项，正在写入…";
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
  syncComputedFromCache(ctx);
  ctx.state._pickerKind = "dpi";
}

// 实时状态由 DeskBox 原生 command source（--poll）通过 stateMap 自动刷新；
// 收到后台数据源数据时，若是选项列表附带则同步缓存（--poll 不返回 options，主列表靠预读缓存）。
export function onSourceData(ctx, sourceId, rawText) {
  if (sourceId !== "rapooPoll") return;
  ctx.state._lastPoll = String(Date.now());
  if (rawText) {
    try {
      const d = JSON.parse(rawText);
      if (d && d.options) saveOptionsToCache(ctx, d.options);
    } catch (e) {}
  }
  // 后台轮询更新数值后同步刷新列表里的「✓ 当前使用」高亮
  syncComputedFromCache(ctx);
}

export function onOptionsComplete(ctx, res) {
  ctx.state._loadingOptions = "false";
  if (!res || res.cancelled) return;
  const d = parseLastJson(res);
  if (d && d.options) {
    saveOptionsToCache(ctx, d.options);
  }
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
    applyPayload(ctx, JSON.stringify(d));
  } else {
    ctx.state.m_summary = ctx.state.m_dpi + " DPI · " + ctx.state.m_rate + "Hz · " + ctx.state.m_config;
  }
  syncComputedFromCache(ctx);
}

export function onTick(ctx, nowMs) {
  // 原生 command source（--poll）每轮通过 m_optJson 携带预取的选项列表
  const rawOpt = ctx.state.m_optJson;
  if (rawOpt && rawOpt !== ctx.state._optHandled) {
    try {
      const opts = JSON.parse(rawOpt);
      saveOptionsToCache(ctx, opts);
      ctx.state._optHandled = String(rawOpt);
    } catch (e) {}
  }
  // 当鼠标数值被后台轮询刷新时，同步刷新列表「✓ 当前使用」高亮
  const sig = String(ctx.state.m_dpi) + "|" + String(ctx.state.m_rate) + "|" + String(ctx.state.m_config);
  if (sig !== ctx.state._lastHlSig) {
    ctx.state._lastHlSig = sig;
    syncComputedFromCache(ctx);
  }
}
