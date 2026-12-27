// 雷柏鼠标 DeskBox 卡片：
// 1. 由 DeskBox 以常驻后台模式运行 rapoo-probe.exe --watch，实时接收鼠标状态 JSON 行。
// 2. 点击 DPI / 回报率 / 配置磁贴弹出原生选项列表（Popover），选择具体档位后直接写入鼠标。

const FIELDS = [
  "m_online", "m_model", "m_img", "m_conn", "m_connText", "m_connIcon",
  "m_connTone", "m_connColor", "m_battery", "m_batColor", "m_charging",
  "m_dpi", "m_dpiColor", "m_rate", "m_rateColor", "m_config", "m_mode",
  "m_summary", "m_updated"
];

const PICKER_META = {
  dpi: { popoverId: "dpiPicker", setArg: "--set-dpi", title: "DPI" },
  rate: { popoverId: "ratePicker", setArg: "--set-rate", title: "回报率" },
  cfg: { popoverId: "configPicker", setArg: "--set-config", title: "配置" }
};

function getProbePath(ctx) {
  if (!ctx.settings) return "";
  return String(ctx.settings.probePath || "").trim();
}

function ensureComputed(ctx) {
  if (!ctx.computed.dpiOptions) ctx.computed.dpiOptions = [];
  if (!ctx.computed.rateOptions) ctx.computed.rateOptions = [];
  if (!ctx.computed.configOptions) ctx.computed.configOptions = [];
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

function applyOptions(ctx, opts) {
  if (!opts || typeof opts !== "object") return;
  ensureComputed(ctx);
  if (Array.isArray(opts.dpis)) ctx.computed.dpiOptions = opts.dpis;
  if (Array.isArray(opts.rates)) ctx.computed.rateOptions = opts.rates;
  if (Array.isArray(opts.cfgs)) ctx.computed.configOptions = opts.cfgs;
  refreshHighlights(ctx);
}

function refreshHighlights(ctx) {
  ensureComputed(ctx);
  const curDpi = String(ctx.state.m_dpi || "");
  const curRate = String(ctx.state.m_rate || "");
  const curCfg = String(ctx.state.m_config || "");
  const mark = function (list, isActive) {
    return list.map(function (it) {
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
  };
  ctx.computed.dpiOptions = mark(ctx.computed.dpiOptions || [], function (it) {
    return String(it.label || "") === curDpi + " DPI";
  });
  ctx.computed.rateOptions = mark(ctx.computed.rateOptions || [], function (it) {
    return String(it.label || "") === curRate + " Hz";
  });
  ctx.computed.configOptions = mark(ctx.computed.configOptions || [], function (it) {
    return String(it.label || "") === curCfg;
  });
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
  for (const k of FIELDS) {
    if (d[k] !== undefined && d[k] !== null) {
      ctx.state[k] = String(d[k]);
    }
  }
  if (d.options) applyOptions(ctx, d.options);
  else refreshHighlights(ctx);
  ctx.state._probeBeat = String(Date.now());
  ctx.state._probeStatus = "ok";
  return true;
}

function openPicker(ctx, kind) {
  const meta = PICKER_META[kind];
  if (!meta) return;
  const exe = getProbePath(ctx);
  ctx.state._pickerKind = kind;
  if (!exe) {
    ctx.state.m_summary = "请先在设置中选择 rapoo-probe.exe 路径";
    return;
  }
  ensureComputed(ctx);
  refreshHighlights(ctx);
  ctx.state._pickerLoading = "true";
  ctx.dispatch([
    { type: "popover.open", popoverId: meta.popoverId },
    {
      type: "command.run",
      jobKey: "rapooOptions",
      executable: exe,
      arguments: ["--options"],
      longRunning: false,
      timeoutMs: 8000,
      onComplete: "onOptionsComplete"
    }
  ]);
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

export function pickOption(ctx) {
  if (!ctx || !ctx.state) return;
  const exe = getProbePath(ctx);
  const ev = ctx.event || {};
  const value = String(ev.arg !== undefined && ev.arg !== null ? ev.arg : "").trim();
  const kind = String(ctx.state._pickerKind || "dpi");
  const meta = PICKER_META[kind] || PICKER_META.dpi;
  if (!exe) {
    ctx.state.m_summary = "请先在设置中选择 rapoo-probe.exe 路径";
    return;
  }
  ctx.dispatch({ type: "popover.close", popoverId: meta.popoverId });
  if (!value || value === "undefined" || value === "null") return;
  if (String(ctx.state._actionBusy || "") === "true") return;

  ctx.state._actionBusy = "true";
  ctx.state._actionType = meta.setArg;
  ctx.state._actionLabel = meta.title;
  ctx.state.m_summary = "正在设置" + meta.title + "…";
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
  ensureComputed(ctx);
  ctx.state._probeBeat = String(Date.now());
  ctx.state._pickerKind = "dpi";
  const exe = getProbePath(ctx);
  if (!exe) {
    ctx.state._probeStatus = "no_path";
    ctx.state.m_summary = "请在设置中选择 rapoo-probe.exe 路径";
    return;
  }
  startWatch(ctx, exe);
}

export function onRapooProgress(ctx, p) {
  if (!p) return;
  const line = p.line || p.text || "";
  if (line) applyPayload(ctx, line);
}

export function onRapooComplete(ctx, res) {
  ctx.state._probeStatus = "stopped";
  if (!res || !res.cancelled) {
    ctx.state.m_summary = "读取器已退出，正在自动重连…";
  }
}

export function onOptionsComplete(ctx, res) {
  ctx.state._pickerLoading = "false";
  if (!res || res.cancelled) return;
  const raw = res.text || (res.data && res.data.stdout) || "";
  const lines = String(raw).split(/\r?\n/).map(function (s) { return s.trim(); }).filter(function (s) { return s.length > 0; });
  for (let i = lines.length - 1; i >= 0; i--) {
    if (applyPayload(ctx, lines[i])) break;
  }
}

export function onRapooActionComplete(ctx, res) {
  ctx.state._actionBusy = "false";
  if (!res) return;
  if (!res.cancelled && res.ok === false) {
    ctx.state.m_summary = "修改失败：" + String(res.error || "命令执行失败").slice(0, 40);
    return;
  }
  if (res.cancelled) return;
  const raw = res.text || res.stdout || (res.data && res.data.stdout) || "";
  const lines = String(raw).split(/\r?\n/).map(function (s) { return s.trim(); }).filter(function (s) { return s.length > 0; });
  for (let i = lines.length - 1; i >= 0; i--) {
    if (applyPayload(ctx, lines[i])) break;
  }
}

export function onTick(ctx, nowMs) {
  const exe = getProbePath(ctx);
  if (!exe) {
    if (ctx.state._probeStatus !== "no_path") {
      ctx.state._probeStatus = "no_path";
      ctx.state.m_summary = "请在设置中选择 rapoo-probe.exe 路径";
    }
    return;
  }
  const now = Date.now();
  const beat = Number(ctx.state._probeBeat || 0);
  const started = Number(ctx.state._probeLastStart || 0);
  const activePath = String(ctx.state._probePath || "");
  const last = Math.max(beat, started);
  if (activePath !== exe || now - last > 8000) {
    startWatch(ctx, exe);
  }
}
