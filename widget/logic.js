// 雷柏鼠标 DeskBox 卡片：
// 1. 由 DeskBox 以常驻后台模式运行 rapoo-probe.exe --watch，实时接收鼠标状态 JSON 行。
// 2. 点击 DPI / 回报率 / 配置磁贴时，调用 rapoo-probe.exe 对应参数切换命令并立即刷新卡片。

const FIELDS = [
  "m_online", "m_model", "m_img", "m_conn", "m_connText", "m_connIcon",
  "m_connTone", "m_connColor", "m_battery", "m_batColor", "m_charging",
  "m_dpi", "m_dpiColor", "m_rate", "m_rateColor", "m_config", "m_mode",
  "m_summary", "m_updated"
];

function getProbePath(ctx) {
  if (!ctx.settings) return "";
  return String(ctx.settings.probePath || "").trim();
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
  for (const k of FIELDS) {
    if (d[k] !== undefined && d[k] !== null) {
      ctx.state[k] = String(d[k]);
    }
  }
  ctx.state._probeBeat = String(Date.now());
  ctx.state._probeStatus = "ok";
  return true;
}

function runAction(ctx, arg, label) {
  const exe = getProbePath(ctx);
  if (!exe) {
    ctx.state.m_summary = "请先在设置中选择 rapoo-probe.exe 路径";
    return;
  }
  if (String(ctx.state._actionBusy || "") === "true") return;
  ctx.state._actionBusy = "true";
  ctx.state._actionType = arg;
  ctx.state._actionLabel = label;
  ctx.dispatch({
    type: "command.run",
    id: "mouseAction",
    jobKey: "rapooAction",
    executable: exe,
    arguments: [arg],
    longRunning: false,
    timeoutMs: 8000,
    onComplete: "onRapooActionComplete"
  });
}

export function cycleDpi(ctx) {
  runAction(ctx, "--cycle-dpi", "DPI");
}

export function cycleRate(ctx) {
  runAction(ctx, "--cycle-rate", "回报率");
}

export function cycleConfig(ctx) {
  runAction(ctx, "--cycle-config", "配置");
}

export function onInit(ctx) {
  ctx.state._probeBeat = String(Date.now());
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
