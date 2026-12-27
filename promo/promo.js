(function () {
  'use strict';
  var $ = function (id) { return document.getElementById(id); };
  var qsa = function (sel) { return Array.prototype.slice.call(document.querySelectorAll(sel)); };
  var clamp01 = function (x) { return x < 0 ? 0 : x > 1 ? 1 : x; };
  var easeOut = function (x) { x = clamp01(x); return 1 - Math.pow(1 - x, 3); };
  var fade = function (t, i0, i1, o0, o1) {
    if (t < i0) return 0;
    if (t < i1) return (t - i0) / (i1 - i0);
    if (t <= o0) return 1;
    if (t < o1) return 1 - (t - o0) / (o1 - o0);
    return 0;
  };

  var stEl = document.createElement('style');
  stEl.textContent = '#stage *{transition:none!important;animation:none!important}';
  document.head.appendChild(stEl);

  var stage = $('stage');
  function fit() {
    var s = Math.min(window.innerWidth / 1280, window.innerHeight / 720);
    stage.style.transform = 'scale(' + s + ')';
    stage.style.left = ((window.innerWidth - 1280 * s) / 2) + 'px';
    stage.style.top = ((window.innerHeight - 720 * s) / 2) + 'px';
  }
  fit();
  window.addEventListener('resize', fit);

  // ===== 数据（与真实卡片一致）=====
  var MODELS = [
    { name: 'VT3 MAX V2', img: '../images/vt3_max_v2.png' },
    { name: 'VT9 MAX MASTER V2', img: '../images/vt9_max_master_v2.png' },
    { name: 'VT3S MAX V2', img: '../images/vt3s_max_v2.png' },
    { name: 'VT2 ULTRA V2', img: '../images/vt2_ultra_v2.png' }
  ];
  var DPI = [400, 800, 1200, 3200, 6400, 26000];
  var RATE = [125, 250, 500, 1000, 2000, 4000, 8000];
  var PERF = [
    { icon: '🚀', short: '狂暴', full: '🚀 狂暴竞技模式', color: '#f87171' },
    { icon: '⚡', short: '竞技', full: '⚡ 竞技超核模式', color: '#fbbf24' },
    { icon: '🔥', short: '超核', full: '🔥 超核模式', color: '#fbbf24' },
    { icon: '🎮', short: '火力', full: '🎮 火力模式', color: '#6cb2ff' },
    { icon: '⚖️', short: '均衡', full: '⚖️ 均衡模式', color: '#4ade80' },
    { icon: '🍃', short: '节能', full: '🍃 办公节能模式', color: '#34d399' }
  ];
  var CFG = ['CFG1', 'CFG2', 'CFG3', 'CFG4'];
  var ALLOW = { 125: [4, 5], 250: [4, 5], 500: [3, 4, 5], 1000: [0, 1, 2, 3, 4], 2000: [0, 1, 2, 3], 4000: [0, 1, 2], 8000: [0, 1, 2] };

  var SCENES = [
    {
      tag: '01 · 一键 DPI',
      title: '点一下，DPI 立刻切换',
      desc: '底部 DPI 磁贴弹出全部档位，两列网格一屏展示、无需滚动，点选即写入鼠标并自动校准。',
      points: ['弹窗即点即开、即选即关，无需等待', '官方驱动改档位后，最多 20 秒自动同步', '数值按大小自动变色']
    },
    {
      tag: '02 · 性能模式',
      title: '六档性能，随手切换',
      desc: '狂暴、竞技、超核、火力、均衡、节能两列平铺，遵循雷柏官方规则：不同回报率开放的模式不同。',
      points: ['8000 Hz 仅开放超核及以上模式', '125 / 250 Hz 只保留均衡与节能', '不支持当前回报率的模式自动置灰']
    },
    {
      tag: '03 · 回报率',
      title: '8000 Hz 无线，一键切换',
      desc: '125 Hz 到 8000 Hz 全部档位平铺展示，点选立即生效；切到 8000 Hz 后再看性能弹窗，不支持的模式自动置灰。',
      points: ['125 / 250 / 500 / 1000 / 2000 / 4000 / 8000 Hz', '数值随回报率自动变色', '切换后性能模式按官方规则校验']
    },
    {
      tag: '04 · 配置方案',
      title: '配置名称，中文完整显示',
      desc: '按雷柏官方驱动的 UTF-8 编码读取配置名称（兼容旧版 GBK），中文方案名不再乱码，点一下就能切换。',
      points: ['一屏平铺全部配置槽位', '中文 / CFG 编号名称完整显示', '切换后卡片与详情浮层同步刷新']
    },
    {
      tag: '05 · 详情与更新',
      title: '详情入口 + 自动检查更新',
      desc: '点卡片顶部打开详情浮层：型号、DPI / 回报率、配置名称、连接方式一目了然，还能直达雷柏官方网页驱动。',
      points: ['每天自动检查 GitHub 最新 Release 并更新', '「立即检查更新」手动触发，结果显示在版本号旁', '点产品图直达 RAPOO HUB 官方驱动']
    }
  ];

  // ===== 元素 =====
  var introEl = $('intro'), outroEl = $('outro'), wrapEl = $('wrap'), dotsEl = $('dots');
  var cardEl = $('card'), wBanner = $('wBanner'), wInfo = $('wInfo'), wImgWrap = $('wImgWrap'), wImg = $('wImg');
  var modelEl = $('wModel'), connEl = $('wConn'), verEl = $('wVer'), refEl = $('wRef');
  var batTextEl = $('wBat'), batIcoEl = $('wBatIco');
  var tileDpi = $('tDpi'), tileRate = $('tRate'), tilePerf = $('tPerf'), tileCfg = $('tCfg');
  var dpiEl = $('vDpi'), rateEl = $('vRate'), perfEl = $('vPerf'), cfgEl = $('vCfg');
  var dModelEl = $('dModel'), dMetricEl = $('dMetric'), dCfgEl = $('dCfg'), dConnEl = $('dConn');
  var dResultEl = $('dResult'), dCheckEl = $('dCheck');
  var panelEl = $('panel'), pInner = $('pInner'), pTagEl = $('pTag'), pTitleEl = $('pTitle'), pDescEl = $('pDesc'), pPointsEl = $('pPoints');
  var cursorEl = $('cursor'), rippleEl = $('ripple'), toastEl = $('toast');

  panelEl.style.left = '52px';
  panelEl.style.top = '92px';
  panelEl.style.width = '620px';
  panelEl.style.marginTop = '0';
  toastEl.style.left = '56px';
  toastEl.style.top = '612px';

  // ===== 网格内容 =====
  function mk(text) {
    var d = document.createElement('div');
    d.className = 'pop-item';
    d.textContent = text;
    return d;
  }
  DPI.forEach(function (v) { $('gridDpi').appendChild(mk(v + ' DPI')); });
  RATE.forEach(function (v) { $('gridRate').appendChild(mk(v + ' Hz')); });
  PERF.forEach(function (p) { $('gridPerf').appendChild(mk(p.icon + ' ' + p.short)); });
  CFG.forEach(function (c) { $('gridCfg').appendChild(mk(c)); });
  var G = {
    Dpi: qsa('#gridDpi .pop-item'),
    Rate: qsa('#gridRate .pop-item'),
    Perf: qsa('#gridPerf .pop-item'),
    Cfg: qsa('#gridCfg .pop-item')
  };

  // ===== 布局（舞台坐标）=====
  var CARD = { x: 725, y: 438, s: 1.3 };
  var POPS = {
    popDpi: { w: 264, h: 232, s: 1.3 },
    popRate: { w: 264, h: 232, s: 1.3 },
    popPerf: { w: 264, h: 186, s: 1.3 },
    popCfg: { w: 264, h: 232, s: 1.3 },
    popDetail: { w: 320, h: 380, s: 1.1 }
  };
  var POP_IDS = ['popDpi', 'popRate', 'popPerf', 'popCfg', 'popDetail'];
  cardEl.style.left = CARD.x + 'px';
  cardEl.style.top = CARD.y + 'px';
  cardEl.style.transform = 'scale(' + CARD.s + ')';
  var cardCx = CARD.x + 150 * CARD.s;
  POP_IDS.forEach(function (id) {
    var p = POPS[id], el = $(id);
    el.style.left = (cardCx - p.w * p.s / 2) + 'px';
    el.style.top = (CARD.y - 10 - p.h * p.s) + 'px';
    el.style.width = p.w + 'px';
    el.style.height = p.h + 'px';
    el.style.transform = 'scale(' + p.s + ')';
  });

  function center(el) {
    var sr = stage.getBoundingClientRect();
    var r = el.getBoundingClientRect();
    var k = sr.width / 1280 || 1;
    return { x: (r.left - sr.left) / k + r.width / (2 * k), y: (r.top - sr.top) / k + r.height / (2 * k) };
  }

  // ===== 时间轴构建 =====
  var EV = [], MOVES = [], CLICKS = [];
  var SND = { panels: [], opens: [], closes: [], vals: [], toasts: [], models: [], spin: 0, ok: 0, banner: 0 };
  var START = { x: 1216, y: 660 };
  var cur = { x: START.x, y: START.y };

  function at(t, fn) { EV.push({ t: t, fn: fn }); }
  function move(t, el, dur) {
    var p = center(el);
    MOVES.push({ t0: t, t1: t + dur, x0: cur.x, y0: cur.y, x1: p.x, y1: p.y });
    cur = p;
    return t + dur;
  }
  function click(t) { CLICKS.push({ t: t, x: cur.x, y: cur.y }); return t; }
  function setPanel(t, i) { SND.panels.push({ t: t, i: i }); at(t, function (S) { S.panel = i; S.panelAt = t; }); }
  function openPop(t, id) { SND.opens.push({ t: t, id: id }); at(t, function (S) { S.pop = id; S.popAt = t; }); }
  function closePop(t) { SND.closes.push({ t: t }); at(t, function (S) { S.pop = null; }); }
  function setVal(t, o) { SND.vals.push({ t: t, keys: Object.keys(o) }); at(t, function (S) { for (var k in o) { S[k] = o[k]; S.flash[k] = t; } }); }
  function hover(t, v) { at(t, function (S) { S.hover = v; }); }
  function toastAt(t0, t1, txt) { SND.toasts.push({ t0: t0, t1: t1 }); at(t0, function (S) { S.toast = txt; S.toastAt = t0; S.toastUntil = t1; }); }

  // ---- 场景 1：DPI ----
  setPanel(3900, 0);
  move(4400, tileDpi, 620);
  click(5090);
  openPop(5100, 'popDpi');
  move(5580, G.Dpi[5], 620);
  hover(6140, 'Dpi:5');
  click(6220);
  closePop(6240);
  setVal(6240, { dpi: 26000 });
  hover(6250, '');
  toastAt(6300, 7700, '已切换 DPI：26000');

  // ---- 场景 2：性能模式 ----
  setPanel(8500, 1);
  move(8920, tilePerf, 600);
  click(9570);
  openPop(9580, 'popPerf');
  move(10100, G.Perf[0], 600);
  hover(10660, 'Perf:0');
  click(10740);
  closePop(10760);
  setVal(10760, { perf: 0 });
  hover(10770, '');
  toastAt(10820, 12200, '已切换性能模式：🚀 狂暴');

  // ---- 场景 3：回报率 + 置灰演示 ----
  setPanel(12900, 2);
  move(13320, tileRate, 600);
  click(13970);
  openPop(13980, 'popRate');
  move(14500, G.Rate[6], 620);
  hover(15080, 'Rate:6');
  click(15180);
  closePop(15200);
  setVal(15200, { rate: 8000 });
  hover(15210, '');
  toastAt(15260, 16600, '已切换回报率：8000 Hz');
  move(15840, tilePerf, 620);
  click(16520);
  openPop(16530, 'popPerf');
  move(16860, G.Perf[4], 520);
  hover(17340, 'Perf:4');
  move(17540, G.Perf[5], 480);
  hover(18020, 'Perf:5');
  closePop(18600);
  hover(18610, '');

  // ---- 场景 4：配置 ----
  setPanel(18800, 3);
  move(19220, tileCfg, 600);
  click(19870);
  openPop(19880, 'popCfg');
  move(20400, G.Cfg[1], 600);
  hover(20960, 'Cfg:1');
  click(21040);
  closePop(21060);
  setVal(21060, { cfg: 1 });
  hover(21070, '');
  toastAt(21120, 22500, '已切换配置：CFG2');

  // ---- 场景 5：详情与更新 ----
  setPanel(22600, 4);
  move(23020, wInfo, 600);
  click(23680);
  openPop(23690, 'popDetail');
  move(24240, dCheckEl, 560);
  hover(24800, '');
  click(24840);
  SND.spin = 24850; SND.ok = 26450; SND.banner = 27840;
  at(24850, function (S) { S.upd = '正在检查更新…'; S.updOk = false; S.spinUntil = 26450; });
  at(26450, function (S) { S.upd = '已是最新 v1.11.0'; S.updOk = true; });
  move(27160, wImgWrap, 600);
  click(27820);
  at(27840, function (S) { S.bannerAt = 27840; });
  toastAt(27900, 29000, '已在浏览器打开 RAPOO HUB 官方驱动');
  closePop(28500);

  EV.sort(function (a, b) { return a.t - b.t; });
  MOVES.sort(function (a, b) { return a.t0 - b.t0; });
  CLICKS.sort(function (a, b) { return a.t - b.t; });

  var DUR = 30000;

  function posAt(t) {
    var x = START.x, y = START.y;
    for (var i = 0; i < MOVES.length; i++) {
      var m = MOVES[i];
      if (t >= m.t1) { x = m.x1; y = m.y1; continue; }
      if (t >= m.t0) {
        var k = easeOut((t - m.t0) / (m.t1 - m.t0));
        x = m.x0 + (m.x1 - m.x0) * k;
        y = m.y0 + (m.y1 - m.y0) * k;
      }
      break;
    }
    return { x: x, y: y };
  }

  function dpiColor(v) { return v >= 16000 ? '#f87171' : v >= 6400 ? '#fbbf24' : v >= 3200 ? '#4ade80' : '#6cb2ff'; }
  function rateColor(v) { return v >= 8000 ? '#f87171' : v >= 4000 ? '#fbbf24' : v >= 2000 ? '#4ade80' : '#6cb2ff'; }

  function flashTile(el, e) {
    if (e >= 0 && e <= 540) {
      var k = Math.sin(Math.PI * e / 540);
      el.style.transform = 'scale(' + (1 + 0.08 * k) + ')';
      el.style.boxShadow = '0 0 0 ' + (2 * k) + 'px rgba(108,178,255,' + (0.6 * k) + ')';
    } else {
      el.style.transform = 'none';
      el.style.boxShadow = 'none';
    }
  }

  var lastPanel = -2;

  function apply(t) {
    var S = { model: 0, battery: 98, charging: false, dpi: 1200, rate: 1000, perf: 3, cfg: 0,
      pop: null, popAt: -1e9, panel: -1, panelAt: -1e9, flash: {}, hover: '',
      upd: '', updOk: false, spinUntil: -1e9, bannerAt: -1e9, modelAt: -1e9,
      toast: '', toastAt: -1e9, toastUntil: -1e9 };
    for (var i = 0; i < EV.length; i++) {
      if (EV[i].t <= t) EV[i].fn(S, EV[i].t); else break;
    }

    // 开场 / 结尾
    introEl.style.opacity = fade(t, 0, 700, 2500, 3200);
    introEl.style.transform = 'scale(' + (0.94 + 0.06 * easeOut(clamp01(t / 700))) + ')';
    var wIn = clamp01((t - 3100) / 800), wOut = clamp01((t - 29100) / 800);
    wrapEl.style.opacity = wIn * (1 - wOut);
    wrapEl.style.transform = 'translateY(' + ((1 - easeOut(wIn)) * 46 - wOut * 40) + 'px)';
    outroEl.style.opacity = 0;
    dotsEl.style.opacity = clamp01((t - 3900) / 400) * (1 - clamp01((t - 28700) / 400));

    // 光标
    cursorEl.style.opacity = fade(t, 4350, 4650, 29100, 29500);
    var p = posAt(t);
    cursorEl.style.transform = 'translate(' + (p.x - 5) + 'px,' + (p.y - 3) + 'px)';
    var down = 1;
    for (var c = 0; c < CLICKS.length; c++) {
      var dt = t - CLICKS[c].t;
      if (dt >= 0 && dt <= 220) down = 1 - 0.2 * Math.sin(Math.PI * dt / 220);
    }
    cursorEl.firstElementChild.style.transform = 'scale(' + down + ')';
    var ripOn = false;
    for (var c2 = 0; c2 < CLICKS.length; c2++) {
      var d = t - CLICKS[c2].t;
      if (d >= 0 && d <= 560) {
        var k2 = d / 560;
        rippleEl.style.opacity = 0.85 * (1 - k2);
        rippleEl.style.left = CLICKS[c2].x + 'px';
        rippleEl.style.top = CLICKS[c2].y + 'px';
        rippleEl.style.transform = 'scale(' + (1 + 4.2 * k2) + ')';
        ripOn = true;
      }
    }
    if (!ripOn) rippleEl.style.opacity = 0;

    // 卡片
    var m = MODELS[S.model];
    modelEl.textContent = m.name;
    if (wImg.getAttribute('src') !== m.img) wImg.setAttribute('src', m.img);
    wImg.style.opacity = 0.15 + 0.85 * clamp01((t - S.modelAt) / 240);
    batTextEl.textContent = (S.charging ? '⚡' : '') + S.battery + '%';
    batIcoEl.style.color = S.battery > 50 ? '#4ade80' : S.battery > 20 ? '#fbbf24' : '#f87171';
    connEl.textContent = S.charging ? '无线 2.4G · 充电中' : '无线 2.4G';
    verEl.textContent = 'v1.11.0';

    dpiEl.textContent = String(S.dpi);
    dpiEl.style.color = dpiColor(S.dpi);
    rateEl.textContent = String(S.rate);
    rateEl.style.color = rateColor(S.rate);
    perfEl.textContent = PERF[S.perf].icon + PERF[S.perf].short;
    perfEl.style.color = PERF[S.perf].color;
    cfgEl.textContent = CFG[S.cfg];

    flashTile(tileDpi, S.flash.dpi === undefined ? -9e9 : t - S.flash.dpi);
    flashTile(tileRate, S.flash.rate === undefined ? -9e9 : t - S.flash.rate);
    flashTile(tilePerf, S.flash.perf === undefined ? -9e9 : t - S.flash.perf);
    flashTile(tileCfg, S.flash.cfg === undefined ? -9e9 : t - S.flash.cfg);

    // 弹窗
    for (var g = 0; g < POP_IDS.length; g++) {
      var id = POP_IDS[g], el = $(id), on = S.pop === id;
      var e2 = on ? easeOut(clamp01((t - S.popAt) / 200)) : 0;
      el.style.visibility = on ? 'visible' : 'hidden';
      el.style.opacity = e2;
      el.style.transform = 'translateY(' + ((1 - e2) * 14) + 'px) scale(' + POPS[id].s + ')';
    }
    G.Dpi.forEach(function (el, i) { el.classList.toggle('sel', DPI[i] === S.dpi); el.classList.toggle('hover', S.hover === 'Dpi:' + i); });
    G.Rate.forEach(function (el, i) { el.classList.toggle('sel', RATE[i] === S.rate); el.classList.toggle('hover', S.hover === 'Rate:' + i); });
    G.Perf.forEach(function (el, i) {
      el.classList.toggle('sel', i === S.perf);
      el.classList.toggle('dim', ALLOW[S.rate].indexOf(i) < 0);
      el.classList.toggle('hover', S.hover === 'Perf:' + i);
    });
    G.Cfg.forEach(function (el, i) { el.classList.toggle('sel', i === S.cfg); el.classList.toggle('hover', S.hover === 'Cfg:' + i); });

    // 详情
    dModelEl.textContent = m.name;
    dMetricEl.textContent = S.dpi + ' DPI · ' + S.rate + ' Hz · ' + PERF[S.perf].icon + PERF[S.perf].short;
    dCfgEl.textContent = CFG[S.cfg];
    dConnEl.textContent = '无线 2.4G · 电量 ' + S.battery + '%';
    dResultEl.textContent = S.upd;
    dResultEl.classList.toggle('ok', !!S.updOk);
    var checking = t < S.spinUntil;
    dCheckEl.classList.toggle('busy', checking);
    dCheckEl.textContent = checking ? '↻ 正在检查更新…' : '↻ 立即检查更新';
    refEl.firstElementChild.style.transform = checking ? 'rotate(' + ((t - (S.spinUntil - 1600)) / 1600 * 720) + 'deg)' : 'rotate(0deg)';
    refEl.style.color = checking ? '#6cb2ff' : ((S.updOk && t < S.spinUntil + 4200) ? '#4ade80' : '#8a93a6');
    var bEl = t - S.bannerAt;
    var bk = (bEl >= 0 && bEl <= 1300) ? Math.sin(Math.PI * clamp01(bEl / 1300)) : 0;
    wBanner.style.boxShadow = '0 0 0 2px rgba(74,222,128,' + (0.75 * bk) + '), 0 0 26px rgba(74,222,128,' + (0.45 * bk) + ')';
    wBanner.style.background = 'rgba(74,222,128,' + (0.08 * bk) + ')';

    // 提示气泡
    var tOp = 0;
    if (S.toast && t >= S.toastAt && t <= S.toastUntil) {
      tOp = Math.min(clamp01((t - S.toastAt) / 220), clamp01((S.toastUntil - t) / 260));
      toastEl.textContent = S.toast;
    }
    toastEl.style.opacity = tOp;
    toastEl.style.transform = 'translateY(' + ((1 - easeOut(clamp01((t - S.toastAt) / 260))) * 10) + 'px)';

    // 右侧讲解
    if (S.panel !== lastPanel && S.panel >= 0) {
      var sc = SCENES[S.panel];
      pTagEl.textContent = sc.tag;
      pTitleEl.textContent = sc.title;
      pDescEl.textContent = sc.desc;
      pPointsEl.innerHTML = sc.points.map(function (x) { return '<li>' + x + '</li>'; }).join('');
      lastPanel = S.panel;
    }
    var pe = clamp01((t - S.panelAt) / 380);
    pInner.style.opacity = pe;
    pInner.style.transform = 'translateY(' + ((1 - easeOut(pe)) * 14) + 'px)';
    qsa('#dots i').forEach(function (d, i) { d.classList.toggle('on', i === S.panel); });
  }

  var manual = /[?&]manual=1/.test(location.search);
  var t0 = performance.now();
  function loop() {
    apply((performance.now() - t0) % DUR);
    if (!manual) requestAnimationFrame(loop);
  }
  if (manual) { apply(0); } else { requestAnimationFrame(loop); }

  window.PROMO = {
    duration: DUR,
    seek: function (ms) { apply(Math.max(0, Math.min(DUR, ms))); },
    ready: document.fonts ? document.fonts.ready : Promise.resolve(),
    events: function () {
      return {
        duration: DUR,
        panels: SND.panels, opens: SND.opens, closes: SND.closes, vals: SND.vals,
        toasts: SND.toasts, models: SND.models,
        clicks: CLICKS.map(function (c) { return { t: c.t }; }),
        spin: SND.spin, ok: SND.ok, banner: SND.banner
      };
    }
  };
})();
