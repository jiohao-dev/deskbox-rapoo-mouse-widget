// 雷柏鼠标 DeskBox 卡片（v1.11.0）
// - 首次使用引导：检测「未选程序」与「未开命令权限」，卡片正面显示两步引导条。
// - 支持一键选择程序文件（存于 state.customProbePath，免手动进设置填路径）与 source.refresh 刷新权限。
// - 显示版本号小字与圆圈手动更新按钮。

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
  if (!ctx || !ctx.settings) return "";
  const custom = String(ctx.state.customProbePath || "").trim();
  if (custom) return custom;
  return String(ctx.settings.probePath || "").trim();
}

function updateSetupStage(ctx) {
  const exe = getProbePath(ctx);
  const permDenied = String(ctx.state.sourceStatus || "") === "permission_denied"
    || String(ctx.state["sourceStatus.rapooPoll"] || "") === "permission_denied"
    || String(ctx.state.m_permDenied || "") === "true";
  if (!exe) {
    ctx.state.setupStage = "need_file";
  } else if (permDenied) {
    ctx.state.setupStage = "need_perm";
  } else if (String(ctx.state.m_online || "") === "true") {
    ctx.state.setupStage = "ready";
  } else {
    // 程序已选但还未收到数据：若启动超过 6 秒仍无数据且无权限拒绝，通常也是权限或权限确认未开启
    ctx.state.setupStage = ctx.state.setupStage === "ready" ? "ready" : "init";
  }
}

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
  } catch (e) {}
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
  const now = Date.now();
  if (now - Number(ctx.state._lastSetAt || 0) < 1500) return;

  if (kind === "perf") {
    const allowed = RR_ALLOWED_BY_HZ[String(ctx.state.m_rate || "1000")] || [2, 1];
    if (allowed.indexOf(Number(value)) < 0) return;
  }
  const exe = getProbePath(ctx);
  if (!exe) {
    ctx.state.m_summary = "请先选择 rapoo-probe.exe";
    ctx.state.setupStage = "need_file";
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

// 用户通过「① 选择程序」按钮选择 rapoo-probe.exe 后的回调
export function onProbeFilePicked(ctx, res) {
  if (!res || res.cancelled || res.ok === false) return;
  // 兼容多种返回路径字段：res.path / res.filePath / res.data.path / ctx.event.path / files[0].path
  const d = res.data || {};
  const ev = ctx.event || {};
  let p = res.path || res.filePath || d.path || d.filePath || ev.path || ev.filePath || "";
  if (!p && Array.isArray(res.files) && res.files.length) p = res.files[0].path || "";
  if (!p && Array.isArray(d.files) && d.files.length) p = d.files[0].path || "";
  if (!p && Array.isArray(ev.files) && ev.files.length) p = ev.files[0].path || "";
  // res.text 里也可能直接是路径文本
  if (!p && res.text && /\.exe$/i.test(String(res.text).trim())) p = String(res.text).trim();

  if (p) {
    ctx.state.customProbePath = String(p);
    ctx.state.m_permDenied = "false";
    ctx.state._lastUpdateCheck = String(Date.now()); // 避免刚设置完立即触发自动更新打断使用
    ctx.dispatch([
      { type: "source.refresh", targetId: "rapooPoll" }
    ]);
    ctx.state.m_summary = "已选择程序，正在读取…";
  } else {
    ctx.state.m_summary = "选择已取消，可重试或右键→设置选择文件";
  }
}

export function retryAfterPerm(ctx) {
  ctx.state.m_permDenied = "false";
  ctx.state.sourceStatus = "idle";
  ctx.state["sourceStatus.rapooPoll"] = "idle";
  updateSetupStage(ctx);
  ctx.dispatch({ type: "source.refresh", targetId: "rapooPoll" });
}

export function onInit(ctx) {
  if (!Array.isArray(ctx.state.dpiOptions)) ctx.state.dpiOptions = [];
  if (!Array.isArray(ctx.state.configOptions)) ctx.state.configOptions = [];
  ctx.state.m_versionText = "v1.11.0";
  ctx.state.m_permDenied = "false";
  ctx.state._lastUpdateCheck = String(Date.now());
  updateSetupStage(ctx);
  applyCompactOptions(ctx);
}

export function onSourceData(ctx, sourceId, rawText) {
  if (sourceId !== "rapooPoll") return;
  ctx.state.m_permDenied = "false";
  ctx.state.setupStage = "ready";
  applyCompactOptions(ctx);
}

export function onRapooActionComplete(ctx, res) {
  ctx.state._actionBusy = "false";
  if (!res || res.cancelled) return;
  if (res.status === "permission_denied" || res.ok === false) {
    ctx.state.m_permDenied = "true";
    updateSetupStage(ctx);
    if (res.status === "permission_denied") return;
  }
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
      break;
    } catch (e) {}
  }
}

export function onTick(ctx, nowMs) {
  // 如果 sourceStatus 被 DeskBox 更新为 permission_denied，同步到 state 触发引导条
  const srcSt = String(ctx.state.sourceStatus || "");
  if (srcSt === "permission_denied" && ctx.state.m_permDenied !== "true") {
    ctx.state.m_permDenied = "true";
  }
  if (String(ctx.state.m_online || "") === "true" && srcSt !== "permission_denied" && ctx.state.m_permDenied === "true") {
    ctx.state.m_permDenied = "false";
  }
  updateSetupStage(ctx);
  applyCompactOptions(ctx);
  const ut = String(ctx.state._updateText || "");
  if ((ut.indexOf("已是最新") === 0 || ut.indexOf("检查失败") === 0) && nowMs - Number(ctx.state._updShownAt || 0) > 8000) {
    ctx.state._updateText = "";
  }

  const exe = getProbePath(ctx);
  const lastChk = Number(ctx.state._lastUpdateCheck || 0);
  const autoEnabled = !ctx.settings || (ctx.settings.autoUpdate !== false && ctx.settings.autoUpdate !== "false");
  if (exe && autoEnabled && String(ctx.state.m_online || "") === "true" && nowMs - lastChk > 86400000 && nowMs - Number(ctx.state._lastChkAttempt || 0) > 120000) {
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
  if (!ctx || !ctx.state) return;
  const exe = getProbePath(ctx);
  if (!exe) {
    ctx.state._updateText = "请先选择程序文件";
    ctx.state.setupStage = "need_file";
    return;
  }
  ctx.state._updateText = "正在检查更新…";
  ctx.state._updShownAt = "0";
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
  if (!res || res.cancelled) {
    ctx.state._updateText = "v" + String(ctx.state.m_versionText || "").replace(/^v/, "");
    return;
  }
  const raw = res.text || (res.data && res.data.stdout) || "";
  const line = String(raw).trim().split(/\r?\n/).pop();
  try {
    const d = JSON.parse(line || "{}");
    if (d && d.updated) {
      ctx.state._updateText = "正在更新并重启…";
    } else if (d && d.ok === false) {
      ctx.state._updateText = "检查失败";
      ctx.state._updShownAt = String(Date.now());
    } else {
      ctx.state._updateText = "已是最新 v" + String(d.current || "1.11.0");
      ctx.state._updShownAt = String(Date.now());
    }
  } catch (e) {
    ctx.state._updateText = String(ctx.state.m_versionText || "v1.11.0");
  }
}
