// 雷柏鼠标 DeskBox 卡片：由 DeskBox 以常驻后台模式运行 rapoo-probe.exe --watch，
// 实时接收鼠标状态 JSON 行并写入卡片状态，无需任何独立守护进程或开机自启。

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
  if (!text) return;
  let d;
  try {
    d = JSON.parse(text);
  } catch (e) {
    return;
  }
  if (!d || typeof d !== "object") return;
  for (const k of FIELDS) {
    if (d[k] !== undefined && d[k] !== null) {
      ctx.state[k] = String(d[k]);
    }
  }
  ctx.state._probeBeat = String(Date.now());
  ctx.state._probeStatus = "ok";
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
