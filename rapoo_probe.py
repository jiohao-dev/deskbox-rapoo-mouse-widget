"""雷柏鼠标状态读取与参数控制工具（单次 / 常驻监听 / 参数切换）。

用法：
  rapoo-probe.exe                   单次读取，输出一行 JSON 后立即退出（兼容旧版 command 数据源）
  rapoo-probe.exe --watch           后台常驻模式：由 DeskBox 的 command.run(longRunning) 启动，
                                    监听接收器状态广播帧，数值变化时立即输出 JSON 行，并每 2 秒心跳
  rapoo-probe.exe --options         读取可选的 DPI 档位、回报率、已有配置列表（含当前状态 JSON）
  rapoo-probe.exe --set-dpi <档位>    直接切换到指定 DPI 档位序号（0 起），输出新状态 JSON
  rapoo-probe.exe --set-rate <值>     直接切换到指定回报率编码（8/4/2/1/132/130/129），输出新状态 JSON
  rapoo-probe.exe --set-config <槽位> 直接切换到指定配置槽位（0~7），输出新状态 JSON
  rapoo-probe.exe --cycle-dpi       切换到下一个已启用的 DPI 档位（兼容旧版），输出新状态 JSON
  rapoo-probe.exe --cycle-rate      切换到下一个回报率档位（兼容旧版），输出新状态 JSON
  rapoo-probe.exe --cycle-config    切换到下一个已有配置（兼容旧版），输出新状态 JSON
"""
import json
import os
import shutil
import sys
import time

if getattr(sys, "frozen", False):
    BASE_DIR = sys._MEIPASS
    EXE_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    EXE_DIR = BASE_DIR

sys.path.insert(0, os.path.join(BASE_DIR, "backend"))
sys.path.insert(0, BASE_DIR)
if os.path.isfile(os.path.join(BASE_DIR, "rapoo_models.json")):
    os.environ["PERIPHERALHUB_RAPOO_MODELS"] = os.path.join(BASE_DIR, "rapoo_models.json")

VALID_RR = {8: 125, 4: 250, 2: 500, 1: 1000, 132: 2000, 130: 4000, 129: 8000}
RR_ORDER = [8, 4, 2, 1, 132, 130, 129]

# 性能模式（与雷柏官方 A_HUB 一致：0~5 编码）
SENSOR_MODES = [
    (5, "狂暴", "狂暴竞技模式", "🚀", "≥20K 引擎速率 · 疾速扫描", "danger"),
    (4, "竞技", "竞技超核模式", "⚡", "≥13K FPS 引擎扫描 · 全速竞技", "warning"),
    (3, "超核", "超核模式", "🔥", "超核电竞 · 微秒响应", "warning"),
    (2, "火力", "火力模式", "🎮", "High Performance · 电竞游戏", "accent"),
    (1, "均衡", "均衡模式", "⚖️", "Low Power · 游戏娱乐均衡省电", "success"),
    (0, "节能", "办公模式", "🍃", "Office · 最低功耗长效续航", "emerald"),
]

# 官方规定各回报率允许的 sensorMode 值
RR_ALLOWED_MODES = {
    8: [1, 0],
    4: [1, 0],
    2: [2, 1, 0],
    1: [5, 4, 3, 2, 1],
    132: [5, 4, 3, 2],
    130: [5, 4, 3],
    129: [5, 4, 3],
}


def sensor_mode_meta(mode_val):
    for m in SENSOR_MODES:
        if m[0] == mode_val:
            return m
    return SENSOR_MODES[3]


def read_sensor_mode(dev, cfg_idx, rr_val):
    """读取当前回报率槽位对应的性能模式编码（0~5）。"""
    try:
        idx = RR_ORDER.index(rr_val) if rr_val in RR_ORDER else 3
    except ValueError:
        idx = 3
    raw = dev.read_eeprom(dev.slot_addr(cfg_idx, 732 + idx), 1, retries=2, timeout=0.35)
    if raw and 0 <= raw[0] <= 5:
        return int(raw[0])
    return 2
BAT_CACHE = os.path.join(os.environ.get("TEMP") or EXE_DIR, "rapoo_probe_bat.json")
OPTIONS_CACHE = os.path.join(os.environ.get("LOCALAPPDATA") or EXE_DIR, "RapooDeskBoxWidget", "options_cache.json")


def load_options_cache(pid):
    try:
        if os.path.isfile(OPTIONS_CACHE):
            c = json.load(open(OPTIONS_CACHE, encoding="utf-8"))
            if c.get("pid") == pid and time.time() - float(c.get("ts") or 0) < 600:
                return c.get("options")
    except Exception:
        pass
    return None


def build_compact_options_payload(dev, cfg_idx):
    """生成精简选项串（供 stateMap 传输，体积小、解析快）。"""
    cur_gear, count, xs = read_dpi_gears(dev, cfg_idx)
    dpis = [[g, x] for g, x in xs]
    cur_c = cfg_idx & 7
    cfgs = [[i, nm] for i, nm in list_existing_configs(dev, cur_c)]
    return {"c": cur_c, "d": dpis, "k": cfgs}


def save_options_cache(pid, options):
    try:
        os.makedirs(os.path.dirname(OPTIONS_CACHE), exist_ok=True)
        json.dump({"pid": pid, "ts": time.time(), "options": options}, open(OPTIONS_CACHE, "w", encoding="utf-8"), ensure_ascii=True)
    except Exception:
        pass


class hid_bus_lock:
    """跨进程互斥锁：避免 --watch 后台轮询与 --set-* 写入同时占用 HID 命令/响应通道。"""

    def __init__(self, pid=None, timeout_ms=4000):
        self.name = f"Local\\RapooDeskBoxProbeBus_{int(pid or 0)}"
        self.timeout_ms = timeout_ms
        self.handle = None

    def __enter__(self):
        if os.name == "nt":
            import ctypes
            k32 = ctypes.windll.kernel32
            self.handle = k32.CreateMutexW(None, False, self.name)
            if self.handle:
                r = k32.WaitForSingleObject(self.handle, self.timeout_ms)
                if r not in (0, 0x80):  # WAIT_OBJECT_0 or WAIT_ABANDONED
                    k32.CloseHandle(self.handle)
                    self.handle = None
                    raise RuntimeError("鼠标通信通道繁忙，请稍后重试")
        return self

    def __exit__(self, *exc):
        if self.handle:
            import ctypes
            k32 = ctypes.windll.kernel32
            k32.ReleaseMutex(self.handle)
            k32.CloseHandle(self.handle)
            self.handle = None


def dpi_color(dpi):
    if dpi >= 26000:
        return "danger"
    if dpi >= 8000:
        return "warning"
    if dpi >= 3200:
        return "success"
    if dpi >= 1000:
        return "accent"
    return "muted"


def rate_color(hz):
    if hz >= 8000:
        return "warning"
    if hz >= 2000:
        return "success"
    if hz >= 500:
        return "accent"
    return "muted"


def bat_color(bat, charging):
    if charging:
        return "warning"
    if bat is None:
        return "muted"
    if bat <= 20:
        return "danger"
    if bat <= 40:
        return "warning"
    return "success"


def image_url(info):
    u = (info or {}).get("imageUrl")
    if u:
        return u
    fn = (info or {}).get("image") or "vt3_max_v2.png"
    return f"https://raw.githubusercontent.com/jiohao-dev/deskbox-rapoo-mouse-widget/main/images/{fn}"


def decode_config_name(raw):
    """雷柏驱动把配置名以 UTF-8 写入 EEPROM（旧型号可能是 GBK），优先按 UTF-8 解码。"""
    if not raw:
        return ""
    b = bytes(raw)
    end = len(b)
    for i, v in enumerate(b):
        if v in (0, 255):
            end = i
            break
    b = b[:end]
    if not b:
        return ""
    for enc in ("utf-8", "gbk", "utf-16le"):
        try:
            s = b.decode(enc)
        except Exception:
            continue
        s = "".join(ch for ch in s if ch.isprintable()).strip()
        if s and len(s) <= 20:
            return s
    return ""


def read_config_name(dev, cfg_idx):
    try:
        nb = dev.read_eeprom(dev.slot_addr(cfg_idx, 1004), 16, retries=2, timeout=0.5)
        name = decode_config_name(nb)
        if name:
            return name
    except Exception:
        pass
    return f"CFG{cfg_idx + 1}"


def open_dev(info):
    """打开读写用的 RapooDevice，并关闭状态通道句柄（交给专门的 status listener）。"""
    from rapoo import RapooDevice
    pid = (info or {}).get("pid")
    dev = RapooDevice(pid=pid)
    try:
        if dev.h_state:
            dev.h_state.close()
    except Exception:
        pass
    dev.h_state = None
    dev.conn_type = 0xFF if (info or {}).get("wired") else 0xA5
    return dev


def close_dev(dev):
    if not dev:
        return
    for h in (getattr(dev, "h_cmd", None), getattr(dev, "h_feat", None), getattr(dev, "h_state", None)):
        try:
            if h:
                h.close()
        except Exception:
            pass
    try:
        dev.h_cmd = dev.h_feat = dev.h_state = None
    except Exception:
        pass


def read_current_cfg_idx(dev):
    try:
        cfg_b = dev.read_eeprom([12, 1, 0, 0], 1, retries=3, timeout=0.6)
        if cfg_b and 0 <= cfg_b[0] <= 7:
            return int(cfg_b[0])
    except Exception:
        pass
    return 0


def read_metrics(dev, cfg_idx=None):
    """读取 DPI / 回报率 / 配置名称，返回 (dpi, rr_hz, name, cfg_idx) 或 None。"""
    if cfg_idx is None:
        cfg_idx = read_current_cfg_idx(dev)
    try:
        c1 = dev.read_eeprom(dev.slot_addr(cfg_idx, 640), 16, retries=2, timeout=0.3)
        c2 = dev.read_eeprom(dev.slot_addr(cfg_idx, 656), 16, retries=2, timeout=0.3)
    except Exception:
        return None
    if not c1 or len(c1) < 12 or not c2 or len(c2) < 10:
        return None
    rr_val = c1[0]
    gear_idx = c2[8]
    if not (0 <= gear_idx < 7):
        gear_idx = 0
    if gear_idx < 4:
        pos = 8 + gear_idx * 2
        dpi = (c1[pos] | (c1[pos + 1] << 8)) if pos + 1 < len(c1) else 0
    else:
        pos = (gear_idx - 4) * 2
        dpi = (c2[pos] | (c2[pos + 1] << 8)) if pos + 1 < len(c2) else 0
    if rr_val not in VALID_RR or dpi < 50:
        return None
    name = read_config_name(dev, cfg_idx)
    return dpi, VALID_RR[rr_val], name, cfg_idx


def read_dpi_gears(dev, cfg_idx):
    """返回 (当前档位序号, 启用档位数, [(gear_idx, dpi_x), ...])。"""
    c1 = dev.read_eeprom(dev.slot_addr(cfg_idx, 664), 1, retries=3, timeout=0.5)
    gear = c1[0] if c1 and 0 <= c1[0] < 7 else 0
    en_b = dev.read_eeprom(dev.slot_addr(cfg_idx, 662), 1, retries=3, timeout=0.5)
    enable_idx = en_b[0] if en_b and 0 <= en_b[0] < 7 else 6
    count = max(1, min(7, enable_idx + 1))
    xs = []
    raw = dev.read_eeprom(dev.slot_addr(cfg_idx, 648), 14, retries=3, timeout=0.6)
    for g in range(count):
        pos = g * 2
        x = (raw[pos] | (raw[pos + 1] << 8)) if raw and pos + 1 < len(raw) else 0
        if x < 50:
            x = 400 * (g + 1)
        xs.append((g, x))
    if gear >= count:
        gear = 0
    return gear, count, xs


def list_existing_configs(dev, cur_cfg):
    """返回已有配置 [(index, name), ...]，至少包含当前配置。"""
    existing = []
    for i in range(8):
        try:
            raw = dev.read_eeprom(dev.slot_addr(i, 1004), 16, retries=1, timeout=0.35)
            if raw and any(b not in (0, 255) for b in raw[:15]):
                existing.append((i, read_config_name(dev, i)))
        except Exception:
            pass
    if cur_cfg not in [i for i, _ in existing]:
        existing.append((cur_cfg, read_config_name(dev, cur_cfg)))
        existing.sort(key=lambda t: t[0])
    return existing


def build_options(dev, cfg_idx):
    """构造卡片弹窗列表数据（附带当前项高亮标记）。"""
    cur_gear, _count, xs = read_dpi_gears(dev, cfg_idx)
    dpis = [
        {
            "value": str(g),
            "label": f"{x} DPI",
            "sub": f"档位 {g + 1}" + (" · 当前" if g == cur_gear else ""),
            "active": "true" if g == cur_gear else "false",
        }
        for g, x in xs
    ]
    c1 = dev.read_eeprom(dev.slot_addr(cfg_idx, 640), 1, retries=2, timeout=0.5)
    rr_cur = c1[0] if c1 else 1
    rates = [
        {
            "value": str(val),
            "label": f"{hz} Hz",
            "sub": "当前回报率" if val == rr_cur else ("有线/无线高刷" if hz >= 2000 else "低功耗回报率"),
            "active": "true" if val == rr_cur else "false",
        }
        for val, hz in [(v, VALID_RR[v]) for v in RR_ORDER]
    ]
    cur_cfg = read_current_cfg_idx(dev)
    cfgs = [
        {
            "value": str(i),
            "label": name,
            "sub": f"配置 {i + 1}" + (" · 当前" if i == cur_cfg else ""),
            "active": "true" if i == cur_cfg else "false",
        }
        for i, name in list_existing_configs(dev, cur_cfg)
    ]
    return {"dpis": dpis, "rates": rates, "cfgs": cfgs}


def read_metrics_transient(info, cfg_idx=None):
    dev = None
    try:
        with hid_bus_lock(info.get("pid") if info else None, timeout_ms=2500):
            dev = open_dev(info)
            return read_metrics(dev, cfg_idx)
    except Exception:
        return None
    finally:
        close_dev(dev)


def read_name_transient(info, cfg_idx):
    dev = None
    try:
        with hid_bus_lock(info.get("pid") if info else None, timeout_ms=2500):
            dev = open_dev(info)
            return read_config_name(dev, cfg_idx)
    except Exception:
        return None
    finally:
        close_dev(dev)


BAT_REFRESH_SEC = 60.0      # 缓存超过 60 秒尝试重新抓取广播帧
BAT_ATTEMPT_GAP_SEC = 12.0  # 两次抓取尝试的最小间隔，避免每次轮询长时间阻塞
BAT_LISTEN_SEC = 3.4        # 状态广播约每 3 秒一次，监听窗口略长于一个周期


def _load_bat_record(pid):
    try:
        if os.path.isfile(BAT_CACHE):
            c = json.load(open(BAT_CACHE, encoding="utf-8"))
            if c.get("pid") == pid:
                return c
    except Exception:
        pass
    return {}


def load_bat_cache(pid):
    """读取最近一次有效电量（保留旧值，不因过期直接显示 --）。"""
    c = _load_bat_record(pid)
    if "bat" in c:
        try:
            return int(c["bat"]), bool(c.get("chg"))
        except Exception:
            pass
    return None, False


def save_bat_cache(pid, bat, charging):
    try:
        prev = _load_bat_record(pid)
        rec = {
            "bat": int(bat) if bat is not None else prev.get("bat"),
            "chg": bool(charging) if bat is not None else bool(prev.get("chg")),
            "pid": pid,
            "ts": time.time() if bat is not None else float(prev.get("ts") or 0),
            "attempt": time.time(),
        }
        if rec["bat"] is None:
            rec.pop("bat", None)
        json.dump(rec, open(BAT_CACHE, "w", encoding="utf-8"))
    except Exception:
        pass


def bat_needs_refresh(pid):
    c = _load_bat_record(pid)
    now = time.time()
    has_bat = "bat" in c
    age = now - float(c.get("ts") or 0)
    last_attempt = float(c.get("attempt") or 0)
    if has_bat and age < BAT_REFRESH_SEC:
        return False
    if last_attempt and now - last_attempt < BAT_ATTEMPT_GAP_SEC:
        return False
    return True


def mark_bat_attempt(pid):
    try:
        c = _load_bat_record(pid)
        c["pid"] = pid
        c["attempt"] = time.time()
        c.setdefault("ts", 0)
        json.dump(c, open(BAT_CACHE, "w", encoding="utf-8"))
    except Exception:
        pass


def offline_output():
    return {
        "m_online": "false", "m_model": "未检测到雷柏鼠标",
        "m_img": "https://hid.rapoo.cn/AHUB_WEB/dist/manifests/VT3%20MAX%20V2/thumb_Raspberry_Pink.png",
        "m_conn": "wireless", "m_connText": "未连接", "m_connIcon": "wifi",
        "m_connTone": "default", "m_connColor": "muted",
        "m_battery": "--", "m_batColor": "muted", "m_charging": "false",
        "m_dpi": "--", "m_dpiColor": "muted", "m_rate": "--", "m_rateColor": "muted",
        "m_config": "--", "m_mode": "--", "m_summary": "未检测到雷柏鼠标",
        "m_updated": time.strftime("%H:%M:%S"),
    }


def build_output(info, dpi=None, rr_hz=None, name=None, bat=None, charging=False):
    model = (info or {}).get("model") or "雷柏鼠标"
    wired = bool((info or {}).get("wired"))
    conn_text = "USB 有线" if wired else "无线 2.4G"
    conn_icon = "link" if wired else "wifi"
    return {
        "m_online": "true",
        "m_model": model,
        "m_img": image_url(info),
        "m_conn": "wired" if wired else "wireless",
        "m_connText": conn_text, "m_connIcon": conn_icon,
        "m_connTone": "emerald", "m_connColor": "success",
        "m_battery": str(bat) if bat is not None else "--",
        "m_batColor": bat_color(bat, charging),
        "m_charging": "true" if charging else "false",
        "m_dpi": str(dpi) if dpi else "--",
        "m_dpiColor": dpi_color(dpi) if dpi else "muted",
        "m_rate": str(rr_hz) if rr_hz else "--",
        "m_rateColor": rate_color(rr_hz) if rr_hz else "muted",
        "m_config": name or "--",
        "m_mode": name or "--",
        "m_sensorMode": "--",
        "m_sensorModeVal": "2",
        "m_sensorModeColor": "accent",
        "m_summary": f"{dpi} DPI · {rr_hz}Hz · {name}" if (dpi and rr_hz and name) else f"{model} · {conn_text}",
        "m_updated": time.strftime("%H:%M:%S"),
    }


def emit(out):
    try:
        sys.stdout.write(json.dumps(out, ensure_ascii=True) + "\n")
        sys.stdout.flush()
    except Exception:
        pass


# ---------------- 单次读取 ----------------

def run_poll():
    """极速单次轮询（供 DeskBox command source 调用）：优先读广播帧，必要时快速读寄存器。"""
    out = offline_output()
    try:
        from rapoo import detect_rapoo_mouse
        info = detect_rapoo_mouse()
        if not info:
            emit(out)
            return
        pid = info.get("pid")
        driver = info.get("driver") or "VT_nrf54L"
        if driver != "VT_nrf54L":
            run_once()
            return
        wired = bool(info.get("wired"))
        bat, charging = load_bat_cache(pid)
        frame = None
        if wired:
            # 有线模式没有电池状态广播，按满电/有线显示，避免出现 --%
            bat, charging = 100, False
        else:
            need_bat = bat_needs_refresh(pid)
            if need_bat:
                mark_bat_attempt(pid)
            # 电量缓存缺失/过期时监听略长于一个广播周期（抓到即止），平时只做 0.22s 快速尝试
            frame = poll_status_frame(pid, BAT_LISTEN_SEC if need_bat else 0.22)
            if frame and frame.get("battery") is not None:
                bat, charging = int(frame["battery"]), bool(frame.get("charging"))
                save_bat_cache(pid, bat, charging)

        dpi = rr_hz = None
        cfg_idx = 0
        name = None
        sensor_mode_val = None
        if frame and not frame.get("legacy") and frame.get("rpt") in VALID_RR and (frame.get("dpi") or 0) >= 50:
            dpi = frame["dpi"]
            rr_hz = VALID_RR[frame["rpt"]]
            cfg_idx = int(frame.get("cfg") or 0) & 7
            name = read_name_transient(info, cfg_idx) or f"CFG{cfg_idx + 1}"
            # 广播帧不含性能模式，额外读 1 字节寄存器获取当前性能模式（很快）
            try:
                with hid_bus_lock(pid, timeout_ms=800):
                    d = open_dev(info)
                    try:
                        sensor_mode_val = read_sensor_mode(d, cfg_idx, frame["rpt"])
                    finally:
                        close_dev(d)
            except Exception:
                sensor_mode_val = None
        else:
            # 无广播帧时轻量读取当前配置参数
            m = read_metrics_transient(info)
            if m:
                dpi, rr_hz, name, cfg_idx = m
            try:
                with hid_bus_lock(pid, timeout_ms=800):
                    d = open_dev(info)
                    try:
                        rr_b = d.read_eeprom(d.slot_addr(cfg_idx, 640), 1, retries=2, timeout=0.3)
                        sensor_mode_val = read_sensor_mode(d, cfg_idx, rr_b[0] if rr_b else 1)
                    finally:
                        close_dev(d)
            except Exception:
                pass
        out = build_output(info, dpi=dpi, rr_hz=rr_hz, name=name, bat=bat, charging=charging)
        if sensor_mode_val is not None:
            _val, short, _full, icon, _desc, col = sensor_mode_meta(sensor_mode_val)
            out["m_sensorMode"] = f"{icon}{short}"
            out["m_sensorModeVal"] = str(sensor_mode_val)
            out["m_sensorModeColor"] = col
            out["m_mode"] = f"{icon}{short}"
        # 附带精简选项串（通过本地缓存按 cfg 存储，避免每次轮询读 EEPROM；切换配置后首次读一次）
        cfg_cur = int(cfg_idx or 0) & 7
        out["m_cfgIdx"] = str(cfg_cur)
        opts_payload = None
        cache_file = os.path.join(os.path.dirname(OPTIONS_CACHE), f"opts_compact_{pid}_{cfg_cur}.json")
        try:
            if os.path.isfile(cache_file) and time.time() - os.path.getmtime(cache_file) < 20:
                opts_payload = json.load(open(cache_file, encoding="utf-8"))
        except Exception:
            opts_payload = None
        if opts_payload is None:
            try:
                with hid_bus_lock(pid, timeout_ms=1500):
                    d = open_dev(info)
                    try:
                        opts_payload = build_compact_options_payload(d, cfg_cur)
                    finally:
                        close_dev(d)
                json.dump(opts_payload, open(cache_file, "w", encoding="utf-8"))
            except Exception:
                opts_payload = None
        if opts_payload:
            out["m_optPayload"] = json.dumps(opts_payload, ensure_ascii=True, separators=(",", ":"))
    except Exception as e:
        out["m_summary"] = f"读取异常: {str(e)[:30]}"
    emit(out)


def run_once():
    out = offline_output()
    try:
        from rapoo import detect_rapoo_mouse, read_battery_frame
        info = detect_rapoo_mouse()
        if info:
            driver = info.get("driver") or "VT_nrf54L"
            pid = info.get("pid")
            cache_bat, cache_chg = load_bat_cache(pid)
            wired = bool(info.get("wired"))
            bat, charging = (100, False) if wired else (cache_bat, cache_chg)
            if not wired and bat_needs_refresh(pid):
                mark_bat_attempt(pid)
                try:
                    res = read_battery_frame(pid, timeout=BAT_LISTEN_SEC)
                    if res and res.get("battery") is not None:
                        bat, charging = int(res["battery"]), bool(res.get("charging"))
                        save_bat_cache(pid, bat, charging)
                except Exception:
                    pass
            if driver != "VT_nrf54L":
                out = build_output(info, bat=bat, charging=charging)
            else:
                metrics = read_metrics_transient(info)
                if metrics:
                    dpi, rr_hz, name, _cfg = metrics
                    out = build_output(info, dpi=dpi, rr_hz=rr_hz, name=name, bat=bat, charging=charging)
                else:
                    out = build_output(info, bat=bat, charging=charging)
    except Exception as e:
        out["m_summary"] = f"读取异常: {str(e)[:30]}"
    emit(out)


# ---------------- 点击修改参数 ----------------

IPC_DIR = os.path.join(os.environ.get("LOCALAPPDATA") or EXE_DIR, "RapooDeskBoxWidget", "ipc")
IPC_CMD_FILE = os.path.join(IPC_DIR, "command.json")


def switch_config(dev, next_cfg, cur_cfg):
    if next_cfg != cur_cfg:
        dev.write_eeprom([12, 1, 0, 0], [next_cfg, next_cfg])
        time.sleep(0.06)
        if read_current_cfg_idx(dev) != next_cfg:
            dev.write_eeprom([12, 1, 0, 0], [next_cfg, next_cfg])
            time.sleep(0.06)


def fast_read_core(dev, cfg_idx):
    """仅用 2 次合并读取拿到 (dpi, rr_val, gear, name, sm_val, sm_raw_slot_val)。"""
    c1 = dev.read_eeprom(dev.slot_addr(cfg_idx, 640), 24, retries=2, timeout=0.4)
    g_b = dev.read_eeprom(dev.slot_addr(cfg_idx, 664), 1, retries=2, timeout=0.35)
    rr_val = c1[0] if c1 else 1
    enable_idx = c1[22] if len(c1) > 22 and 0 <= c1[22] < 7 else 6
    count = max(1, min(7, enable_idx + 1))
    gear = g_b[0] if g_b and 0 <= g_b[0] < 7 else 0
    if gear >= count:
        gear = 0
    pos = 8 + gear * 2
    dpi = (c1[pos] | (c1[pos + 1] << 8)) if len(c1) > pos + 1 else 0
    name = read_config_name(dev, cfg_idx)
    sm_idx = RR_ORDER.index(rr_val) if rr_val in RR_ORDER else 3
    sm_b = dev.read_eeprom(dev.slot_addr(cfg_idx, 732 + sm_idx), 1, retries=1, timeout=0.25)
    sm_val = sm_b[0] if sm_b and 0 <= sm_b[0] <= 5 else 2
    return dpi, rr_val, gear, count, name, sm_val


def exec_command_on_dev(dev, action, target=None, metrics_hint=None):
    """在给定已打开的 dev 上极速执行参数切换（避免多余读回，减少 HID 往返）。"""
    cfg = read_current_cfg_idx(dev)
    dpi = rr_val = sm_val = None
    name = None

    if action in ("--set-dpi", "--cycle-dpi"):
        # 1 次合并读取拿到启用档位数和当前值
        c1 = dev.read_eeprom(dev.slot_addr(cfg, 640), 24, retries=2, timeout=0.4)
        g_b = dev.read_eeprom(dev.slot_addr(cfg, 664), 1, retries=2, timeout=0.35)
        enable_idx = c1[22] if len(c1) > 22 and 0 <= c1[22] < 7 else 6
        count = max(1, min(7, enable_idx + 1))
        cur_gear = g_b[0] if g_b and 0 <= g_b[0] < 7 else 0
        rr_val = c1[0] if c1 else 1
        if action == "--set-dpi":
            next_gear = int(target)
            if not (0 <= next_gear < count):
                raise ValueError(f"DPI 档位超出范围 (0~{count - 1})")
        else:
            next_gear = (cur_gear + 1) % count
        if next_gear != cur_gear:
            dev.write_eeprom(dev.slot_addr(cfg, 664), [next_gear])
            time.sleep(0.04)
        pos = 8 + next_gear * 2
        dpi = (c1[pos] | (c1[pos + 1] << 8)) if len(c1) > pos + 1 else 0
        name = read_config_name(dev, cfg)

    elif action in ("--set-rate", "--cycle-rate"):
        rr_b = dev.read_eeprom(dev.slot_addr(cfg, 640), 1, retries=2, timeout=0.35)
        cur_rr = rr_b[0] if rr_b else 1
        if action == "--set-rate":
            next_rr = int(target)
            if next_rr not in VALID_RR:
                raise ValueError("不支持的回报率档位")
        else:
            next_rr = RR_ORDER[(RR_ORDER.index(cur_rr) + 1) % len(RR_ORDER)] if cur_rr in RR_ORDER else 1
        if next_rr != cur_rr:
            dev.write_eeprom(dev.slot_addr(cfg, 640), [next_rr])
            time.sleep(0.04)
        rr_val = next_rr
        # 新回报率对应的性能模式可能不同，读 1 字节获取真实性能模式
        sm_idx = RR_ORDER.index(rr_val)
        sm_b = dev.read_eeprom(dev.slot_addr(cfg, 732 + sm_idx), 1, retries=1, timeout=0.3)
        sm_val = sm_b[0] if sm_b and 0 <= sm_b[0] <= 5 else 2
        # 读一次当前 DPI（8 字节小读足够当前前 4 档）
        g_b = dev.read_eeprom(dev.slot_addr(cfg, 664), 1, retries=1, timeout=0.3)
        gear = g_b[0] if g_b and 0 <= g_b[0] < 7 else 0
        xs = dev.read_eeprom(dev.slot_addr(cfg, 648), 14, retries=1, timeout=0.3)
        pos = gear * 2
        dpi = (xs[pos] | (xs[pos + 1] << 8)) if xs and pos + 1 < len(xs) else 0
        name = read_config_name(dev, cfg)

    elif action == "--set-sensor-mode":
        sm = int(target)
        if not (0 <= sm <= 5):
            raise ValueError("不支持的性能模式")
        rr_b = dev.read_eeprom(dev.slot_addr(cfg, 640), 1, retries=2, timeout=0.35)
        rr_val = rr_b[0] if rr_b else 1
        if sm not in RR_ALLOWED_MODES.get(rr_val, [2, 1]):
            raise ValueError("当前回报率不支持该性能模式")
        idx = RR_ORDER.index(rr_val)
        dev.write_eeprom(dev.slot_addr(cfg, 732 + idx), [sm])
        time.sleep(0.04)
        sm_val = sm
        dpi = int(metrics_hint) if metrics_hint else 0
        if dpi < 50:
            g_b = dev.read_eeprom(dev.slot_addr(cfg, 664), 1, retries=1, timeout=0.3)
            gear = g_b[0] if g_b and 0 <= g_b[0] < 7 else 0
            xs = dev.read_eeprom(dev.slot_addr(cfg, 648), 14, retries=1, timeout=0.3)
            pos = gear * 2
            dpi = (xs[pos] | (xs[pos + 1] << 8)) if xs and pos + 1 < len(xs) else 1200
        name = read_config_name(dev, cfg)

    elif action in ("--set-config", "--cycle-config"):
        if action == "--set-config":
            next_cfg = int(target)
            if not (0 <= next_cfg < 8):
                raise ValueError("配置槽位超出范围")
        else:
            existing = [i for i, _ in list_existing_configs(dev, cfg)]
            next_cfg = existing[(existing.index(cfg) + 1) % len(existing)] if len(existing) > 1 else cfg
        if next_cfg != cfg:
            dev.write_eeprom([12, 1, 0, 0], [next_cfg, next_cfg])
            time.sleep(0.08)
            chk = dev.read_eeprom([12, 1, 0, 0], 1, retries=2, timeout=0.3)
            if not (chk and chk[0] == next_cfg):
                dev.write_eeprom([12, 1, 0, 0], [next_cfg, next_cfg])
                time.sleep(0.08)
        cfg = next_cfg
        dpi, rr_val, _g, _cnt, name, sm_val = fast_read_core(dev, cfg)

    else:
        # --options
        pass

    rr_hz = VALID_RR.get(rr_val or 1, 1000)
    return (dpi or 0, rr_hz, name or f"CFG{cfg + 1}", cfg, sm_val, rr_val), cfg


def run_action(action, target=None, with_options=False):
    out = offline_output()
    try:
        from rapoo import detect_rapoo_mouse
        info = detect_rapoo_mouse()
        if not info:
            emit(out)
            return
        pid = info.get("pid")
        bat, charging = load_bat_cache(pid)
        if info.get("wired"):
            bat, charging = 100, False
        with hid_bus_lock(pid, timeout_ms=5000):
            dev = open_dev(info)
            try:
                metrics, _cfg = exec_command_on_dev(dev, action, target)
                if metrics:
                    dpi, rr_hz, name = metrics[0], metrics[1], metrics[2]
                    out = build_output(info, dpi=dpi, rr_hz=rr_hz, name=name, bat=bat, charging=charging)
                    sm_val = metrics[4] if len(metrics) > 4 and metrics[4] is not None else read_sensor_mode(dev, _cfg, rr_val if (rr_val := metrics[5]) else 1)
                    _val, short, _full, icon, _desc, col = sensor_mode_meta(sm_val)
                    out["m_sensorMode"] = f"{icon}{short}"
                    out["m_sensorModeVal"] = str(sm_val)
                    out["m_sensorModeColor"] = col
                    out["m_mode"] = f"{icon}{short}"
                else:
                    out = build_output(info, bat=bat, charging=charging)
                if action == "--options":
                    try:
                        opts = build_options(dev, read_current_cfg_idx(dev))
                        out["options"] = opts
                    except Exception:
                        pass
            finally:
                close_dev(dev)
    except Exception as e:
        out["m_online"] = "true"
        out["m_summary"] = f"操作失败: {str(e)[:36]}"
        out["error"] = str(e)[:80]
    emit(out)


# ---------------- 状态广播帧辅助（供 --poll 使用） ----------------

def open_status_listener(pid):
    import hid
    for d in hid.enumerate(0x24AE, pid):
        if d.get("usage_page") == 0xFF00 and d.get("usage") == 2:
            h = hid.device()
            h.open_path(d["path"])
            h.set_nonblocking(1)
            return h
    return None


def poll_status_frame(pid, listen_sec):
    """打开状态通道监听最多 listen_sec 秒，抓到有效电量帧立即返回。"""
    h = None
    frame = None
    try:
        h = open_status_listener(pid)
        if h:
            t_end = time.time() + listen_sec
            while time.time() < t_end:
                f = read_status_frame(h)
                if f:
                    if frame is None or f.get("battery") is not None:
                        frame = f
                    if f.get("battery") is not None:
                        break
                time.sleep(0.01)
    finally:
        if h:
            try: h.close()
            except Exception: pass
    return frame


def read_status_frame(h):
    """非阻塞读取状态通道中的所有可用帧，返回最后一帧解析结果。"""
    frame = None
    for _ in range(16):
        b = h.read(64)
        if not b:
            break
        if b[0] == 7 and len(b) >= 9:
            p = b[1:]
            bat = p[7] if len(p) > 7 else None
            if bat is not None and bat > 100:
                bat = None
            status = p[6] if len(p) > 6 else 0
            f = {
                "dpi": (p[2] | (p[3] << 8)) if len(p) > 3 else 0,
                "gear": p[1] if len(p) > 1 else 0,
                "battery": bat,
                "charging": status == 2,
                "batStatus": status,
                "rpt": p[10] if len(p) > 10 else 0,
                "cfg": p[11] if len(p) > 11 else 0,
                "legacy": False,
            }
            if frame is None or f.get("battery") is not None:
                frame = f
        elif b[0] == 0xBB and len(b) >= 3:
            bat = b[2]
            f = {
                "battery": bat if 0 <= bat <= 100 else None,
                "charging": False,
                "batStatus": b[5] if len(b) > 5 else 0,
                "legacy": True,
            }
            if frame is None or f.get("battery") is not None:
                frame = f
    return frame


# ---------------- 自动更新（GitHub Release） ----------------

APP_VERSION = "1.11.1"
AUTOUPDATE_TEST_RELEASE = False
GITHUB_REPO = "jiohao-dev/deskbox-rapoo-mouse-widget"
UPDATE_DIR = os.path.join(os.environ.get("LOCALAPPDATA") or EXE_DIR, "RapooDeskBoxWidget")
UPDATE_CACHE = os.path.join(UPDATE_DIR, "update_cache.json")


def _version_tuple(s):
    s = str(s or "").lstrip("vV")
    parts = []
    for x in s.split("."):
        digits = "".join(ch for ch in x if ch.isdigit())
        parts.append(int(digits or 0))
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3])


def run_auto_update(force=False):
    """检查 GitHub 最新 Release，自动更新模板包并在需要时自替换 rapoo-probe.exe。"""
    import urllib.request
    import zipfile
    import io
    import subprocess

    status = {"ok": True, "current": APP_VERSION, "latest": APP_VERSION, "updated": False, "message": "已是最新版", "exeUpdated": False}
    try:
        os.makedirs(UPDATE_DIR, exist_ok=True)
        # 每天最多检查一次（除非 --force-update）
        if not force and os.path.isfile(UPDATE_CACHE):
            c = json.load(open(UPDATE_CACHE, encoding="utf-8"))
            if time.time() - float(c.get("ts") or 0) < 86400:
                emit({"updateStatus": "skipped", "cachedLatest": c.get("latest", APP_VERSION)})
                return

        # 加时间戳参数与 no-cache 头，避免 GitHub CDN 缓存导致刚发的新版本检测不到
        api_url = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest?_t={int(time.time())}"
        req = urllib.request.Request(api_url, headers={
            "User-Agent": "RapooDeskBoxWidget-Updater",
            "Accept": "application/vnd.github+json",
            "Cache-Control": "no-cache",
        })
        rel = json.loads(urllib.request.urlopen(req, timeout=15).read().decode("utf-8"))
        tag = rel.get("tag_name") or ""
        status["latest"] = tag.lstrip("vV")
        assets = {a.get("name"): a.get("browser_download_url") for a in (rel.get("assets") or [])}

        json.dump({"ts": time.time(), "latest": status["latest"]}, open(UPDATE_CACHE, "w", encoding="utf-8"))

        if _version_tuple(status["latest"]) <= _version_tuple(APP_VERSION):
            emit(status)
            return

        # 下载新版卡片模板到本地更新目录（以及 exe 同目录，方便用户找到）
        new_pkg_url = assets.get("rapoo-mouse.dbxwidget")
        new_exe_url = assets.get("rapoo-probe.exe")
        pkg_local = os.path.join(UPDATE_DIR, "rapoo-mouse.dbxwidget")
        if new_pkg_url:
            pkg_data = urllib.request.urlopen(urllib.request.Request(new_pkg_url, headers={"User-Agent": "RapooDeskBoxWidget-Updater"}), timeout=60).read()
            # 校验 zip 完整且含 manifest.json
            zf = zipfile.ZipFile(io.BytesIO(pkg_data))
            assert "manifest.json" in zf.namelist()
            with open(pkg_local, "wb") as f:
                f.write(pkg_data)
            status["pkgPath"] = pkg_local

        exe_updated = False
        if new_exe_url and getattr(sys, "frozen", False):
            exe_path = os.path.abspath(sys.executable)
            new_exe_tmp = os.path.join(UPDATE_DIR, f"rapoo-probe-{status['latest']}.exe")
            data = urllib.request.urlopen(urllib.request.Request(new_exe_url, headers={"User-Agent": "RapooDeskBoxWidget-Updater"}), timeout=120).read()
            if len(data) > 100000 and data[:2] == b"MZ":
                with open(new_exe_tmp, "wb") as f:
                    f.write(data)
                # 生成独立 PowerShell 更新脚本（脱离本进程生命周期），
                # 关闭 DeskBox -> 替换 exe 与所有已安装本卡片的模板文件 -> 重启 DeskBox
                ps1_path = os.path.join(UPDATE_DIR, "apply_update.ps1")
                pkg_zip = os.path.join(UPDATE_DIR, "update_pkg.zip")
                # Expand-Archive 要求 .zip 扩展名，先复制为 .zip
                shutil.copyfile(pkg_local, pkg_zip)
                data_root = os.path.join(os.environ.get("LOCALAPPDATA") or "", "DeskBox", "data", "custom-widgets")
                log_path = os.path.join(UPDATE_DIR, "update_last.log")
                extract_dir = os.path.join(UPDATE_DIR, 'pkg_extracted')
                ps1_content = f'''$ErrorActionPreference = "Continue"
"[start] $(Get-Date -Format o)" | Out-File -FilePath "{log_path}" -Encoding UTF8
Start-Sleep -Seconds 2
Get-Process -Name "rapoo-probe" -ErrorAction SilentlyContinue | Stop-Process -Force
Get-Process -Name "DeskBox" -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Seconds 3
try {{
  Copy-Item "{new_exe_tmp}" "{exe_path}" -Force
  "[copied exe]" | Out-File -Append -FilePath "{log_path}" -Encoding UTF8
  if (Test-Path "{extract_dir}") {{ Remove-Item "{extract_dir}" -Recurse -Force }}
  Expand-Archive -Path "{pkg_zip}" -DestinationPath "{extract_dir}" -Force
  $cwRoot = "{data_root}"
  $extraExes = @()
  if (Test-Path $cwRoot) {{
    Get-ChildItem $cwRoot -Directory | ForEach-Object {{
      $mp = Join-Path $_.FullName "manifest.json"
      $sp = Join-Path $_.FullName "store.json"
      if (Test-Path $mp) {{
        try {{ $mm = Get-Content $mp -Raw -Encoding UTF8 | ConvertFrom-Json }} catch {{ $mm = $null }}
        if ($mm -and $mm.id -eq "custom.periph-mouse") {{
          Copy-Item "{os.path.join(extract_dir, 'manifest.json')}" (Join-Path $_.FullName "manifest.json") -Force
          Copy-Item "{os.path.join(extract_dir, 'logic.js')}" (Join-Path $_.FullName "logic.js") -Force
          if (Test-Path $sp) {{
            try {{ $st = Get-Content $sp -Raw -Encoding UTF8 | ConvertFrom-Json }} catch {{ $st = $null }}
            if ($st -and $st.settings -and $st.settings.probePath) {{ $extraExes += $st.settings.probePath }}
          }}
          "[updated widget dir] $($_.FullName)" | Out-File -Append -FilePath "{log_path}" -Encoding UTF8
        }}
      }}
    }}
  }}
  foreach ($ex in $extraExes) {{
    if ($ex -and (Test-Path $ex) -and $ex -ne "{exe_path}") {{
      try {{ Copy-Item "{new_exe_tmp}" $ex -Force }} catch {{}}
    }}
  }}
  "[done]" | Out-File -Append -FilePath "{log_path}" -Encoding UTF8
}} catch {{
  $_.Exception.Message | Out-File -Append -FilePath "{log_path}" -Encoding UTF8
}}
Start-Process "C:\\Program Files\\DeskBox\\DeskBox.exe"
Remove-Item "{ps1_path}" -Force -ErrorAction SilentlyContinue
'''
                with open(ps1_path, "w", encoding="utf-8-sig") as f:
                    f.write(ps1_content)
                # 注意：Windows 下不要使用 DETACHED_PROCESS(0x8) 启动 PowerShell（会导致其静默退出）。
                # 使用 CREATE_NO_WINDOW(0x08000000) + CREATE_NEW_PROCESS_GROUP(0x200) + BREAKAWAY_FROM_JOB(0x1000000)
                # 既无窗口弹出，又能脱离 DeskBox 的 Job Object 独立存活至更新完成。
                spawned = False
                for flags in (0x08000000 | 0x00000200 | 0x01000000, 0x08000000):
                    try:
                        subprocess.Popen(
                            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps1_path],
                            creationflags=flags
                        )
                        spawned = True
                        break
                    except Exception:
                        continue
                if not spawned:
                    raise RuntimeError("无法启动独立更新脚本")
                exe_updated = True
        status["exeUpdated"] = exe_updated
        status["updated"] = True
        status["message"] = f"已更新到 {status['latest']}" + ("，正在重启 DeskBox…" if exe_updated else "，请导入新模板")
        emit(status)
        if exe_updated:
            sys.stdout.flush()
            os._exit(0)
    except Exception as e:
        status["ok"] = False
        status["message"] = f"检查更新失败: {str(e)[:50]}"
        emit(status)


def main():
    args = sys.argv[1:]
    if "--auto-update" in args:
        run_auto_update(force=("--force-update" in args))
    elif "--poll" in args:
        run_poll()
    elif "--options" in args:
        run_action("--options")
    elif "--set-dpi" in args:
        i = args.index("--set-dpi")
        run_action("--set-dpi", args[i + 1] if i + 1 < len(args) else None, with_options=False)
    elif "--set-rate" in args:
        i = args.index("--set-rate")
        run_action("--set-rate", args[i + 1] if i + 1 < len(args) else None, with_options=False)
    elif "--set-config" in args:
        i = args.index("--set-config")
        run_action("--set-config", args[i + 1] if i + 1 < len(args) else None, with_options=False)
    elif "--set-sensor-mode" in args:
        i = args.index("--set-sensor-mode")
        run_action("--set-sensor-mode", args[i + 1] if i + 1 < len(args) else None, with_options=False)
    elif "--cycle-dpi" in args:
        run_action("--cycle-dpi", with_options=False)
    elif "--cycle-rate" in args:
        run_action("--cycle-rate", with_options=False)
    elif "--cycle-config" in args:
        run_action("--cycle-config", with_options=False)
    else:
        run_once()


if __name__ == "__main__":
    main()
