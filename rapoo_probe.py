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


def load_bat_cache(pid):
    try:
        if os.path.isfile(BAT_CACHE) and time.time() - os.path.getmtime(BAT_CACHE) < 3600.0:
            c = json.load(open(BAT_CACHE, encoding="utf-8"))
            if c.get("pid") == pid:
                return int(c["bat"]), bool(c.get("chg"))
    except Exception:
        pass
    return None, False


def save_bat_cache(pid, bat, charging):
    try:
        json.dump({"bat": int(bat), "chg": bool(charging), "pid": pid}, open(BAT_CACHE, "w", encoding="utf-8"))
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
        bat, charging = load_bat_cache(pid)
        # 1. 先非阻塞尝试抓一次广播帧（约 0.2s 内）
        h = None
        try:
            h = open_status_listener(pid)
            frame = None
            if h:
                t_end = time.time() + 0.22
                while time.time() < t_end:
                    f = read_status_frame(h)
                    if f:
                        frame = f
                        if not f.get("legacy"):
                            break
                    time.sleep(0.015)
        finally:
            if h:
                try: h.close()
                except Exception: pass

        if frame and frame.get("battery") is not None:
            bat, charging = int(frame["battery"]), bool(frame.get("charging"))
            save_bat_cache(pid, bat, charging)

        dpi = rr_hz = None
        cfg_idx = 0
        name = None
        if frame and not frame.get("legacy") and frame.get("rpt") in VALID_RR and (frame.get("dpi") or 0) >= 50:
            dpi = frame["dpi"]
            rr_hz = VALID_RR[frame["rpt"]]
            cfg_idx = int(frame.get("cfg") or 0) & 7
            name = read_name_transient(info, cfg_idx) or f"CFG{cfg_idx + 1}"
        else:
            # 无广播帧时轻量读取当前配置参数（3~4 次寄存器读）
            m = read_metrics_transient(info)
            if m:
                dpi, rr_hz, name, cfg_idx = m
        out = build_output(info, dpi=dpi, rr_hz=rr_hz, name=name, bat=bat, charging=charging)
        opts = load_options_cache(pid)
        if opts is None:
            try:
                with hid_bus_lock(pid, timeout_ms=2500):
                    d = open_dev(info)
                    try:
                        opts = build_options(d, read_current_cfg_idx(d))
                    finally:
                        close_dev(d)
                save_options_cache(pid, opts)
            except Exception:
                opts = None
        if opts:
            out["options"] = opts
            out["m_optJson"] = json.dumps(opts, ensure_ascii=True)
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
            bat, charging = cache_bat, cache_chg
            if driver != "VT_nrf54L":
                res = read_battery_frame(pid, timeout=0.8)
                if res and res.get("battery") is not None:
                    bat, charging = int(res["battery"]), bool(res.get("charging"))
                    save_bat_cache(pid, bat, charging)
                out = build_output(info, bat=bat, charging=charging)
            else:
                metrics = read_metrics_transient(info)
                if cache_bat is None or time.time() - os.path.getmtime(BAT_CACHE) >= 5.0:
                    try:
                        res = read_battery_frame(pid, timeout=0.8)
                        if res and res.get("battery") is not None:
                            bat, charging = int(res["battery"]), bool(res.get("charging"))
                            save_bat_cache(pid, bat, charging)
                    except Exception:
                        pass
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


def exec_command_on_dev(dev, action, target=None, metrics_hint=None):
    """在给定已打开的 dev 上执行参数切换，返回 (metrics_tuple, cfg_idx)。"""
    cfg = read_current_cfg_idx(dev)
    if action in ("--options", "--cycle-dpi") or action == "--set-dpi":
        cur_gear, count, _xs = read_dpi_gears(dev, cfg)
    else:
        cur_gear, count = 0, 7

    if action == "--options":
        pass
    elif action == "--set-dpi":
        g = int(target)
        if not (0 <= g < count):
            raise ValueError(f"DPI 档位超出范围 (0~{count - 1})")
        if g != cur_gear:
            dev.write_eeprom(dev.slot_addr(cfg, 664), [g])
            time.sleep(0.06)
    elif action == "--set-rate":
        rv = int(target)
        if rv not in VALID_RR:
            raise ValueError("不支持的回报率档位")
        cur_rr_b = dev.read_eeprom(dev.slot_addr(cfg, 640), 1, retries=2, timeout=0.5)
        if rv != (cur_rr_b[0] if cur_rr_b else 1):
            dev.write_eeprom(dev.slot_addr(cfg, 640), [rv])
            time.sleep(0.06)
    elif action == "--set-config":
        idx = int(target)
        if not (0 <= idx < 8):
            raise ValueError("配置槽位超出范围")
        switch_config(dev, idx, cfg)
        cfg = idx
    elif action == "--cycle-dpi":
        dev.write_eeprom(dev.slot_addr(cfg, 664), [(cur_gear + 1) % count])
        time.sleep(0.06)
    elif action == "--cycle-rate":
        c1 = dev.read_eeprom(dev.slot_addr(cfg, 640), 1, retries=3, timeout=0.6)
        rr_val = c1[0] if c1 else 1
        next_rr = RR_ORDER[(RR_ORDER.index(rr_val) + 1) % len(RR_ORDER)] if rr_val in RR_ORDER else 1
        dev.write_eeprom(dev.slot_addr(cfg, 640), [next_rr])
        time.sleep(0.06)
    elif action == "--cycle-config":
        existing = [i for i, _ in list_existing_configs(dev, cfg)]
        next_cfg = existing[(existing.index(cfg) + 1) % len(existing)] if len(existing) > 1 else cfg
        switch_config(dev, next_cfg, cfg)
        cfg = next_cfg

    # 轻量读回：只读必需字节，减少 HID 往返（--options 路径也不需要完整 metrics）
    try:
        cfg = read_current_cfg_idx(dev)
        c1 = dev.read_eeprom(dev.slot_addr(cfg, 640), 1, retries=2, timeout=0.4)
        rr_hz = VALID_RR.get(c1[0] if c1 else 1)
        gear_b = dev.read_eeprom(dev.slot_addr(cfg, 664), 1, retries=2, timeout=0.4)
        gear = gear_b[0] if gear_b else 0
        xs = dev.read_eeprom(dev.slot_addr(cfg, 648), 14, retries=2, timeout=0.5)
        pos = gear * 2
        dpi = (xs[pos] | (xs[pos + 1] << 8)) if xs and pos + 1 < len(xs) else 0
        name = read_config_name(dev, cfg)
        if dpi >= 50 and rr_hz:
            return (dpi, rr_hz, name, cfg), cfg
    except Exception:
        pass
    return read_metrics(dev, cfg), cfg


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
        with hid_bus_lock(pid, timeout_ms=5000):
            dev = open_dev(info)
            try:
                metrics, _cfg = exec_command_on_dev(dev, action, target)
                if metrics:
                    dpi, rr_hz, name, _ = metrics
                    out = build_output(info, dpi=dpi, rr_hz=rr_hz, name=name, bat=bat, charging=charging)
                else:
                    out = build_output(info, bat=bat, charging=charging)
                if action == "--options":
                    try:
                        opts = build_options(dev, read_current_cfg_idx(dev))
                        save_options_cache(pid, opts)
                        out["options"] = opts
                    except Exception:
                        pass
                else:
                    opts = load_options_cache(pid)
                    if opts:
                        out["options"] = opts
                        out["m_optJson"] = json.dumps(opts, ensure_ascii=True)
            finally:
                close_dev(dev)
    except Exception as e:
        out["m_online"] = "true"
        out["m_summary"] = f"操作失败: {str(e)[:36]}"
        out["error"] = str(e)[:80]
    emit(out)


# ---------------- 常驻监听模式（--watch） ----------------

def open_status_listener(pid):
    import hid
    for d in hid.enumerate(0x24AE, pid):
        if d.get("usage_page") == 0xFF00 and d.get("usage") == 2:
            h = hid.device()
            h.open_path(d["path"])
            h.set_nonblocking(1)
            return h
    return None


def read_status_frame(h):
    """非阻塞读取状态通道中的所有可用帧，返回最后一帧解析结果。"""
    frame = None
    for _ in range(16):
        b = h.read(64)
        if not b:
            break
        if b[0] == 7 and len(b) >= 13:
            p = b[1:]
            bat = p[7]
            if bat > 100:
                bat = None
            frame = {
                "dpi": p[2] | (p[3] << 8),
                "gear": p[1],
                "battery": bat,
                "charging": p[6] == 2,
                "batStatus": p[6],
                "rpt": p[10],
                "cfg": p[11],
                "legacy": False,
            }
        elif b[0] == 0xBB and len(b) >= 3:
            bat = b[2]
            frame = {
                "battery": bat if 0 <= bat <= 100 else None,
                "charging": False,
                "batStatus": b[5] if len(b) > 5 else 0,
                "legacy": True,
            }
    return frame


def run_watch():
    from rapoo import detect_rapoo_mouse
    try:
        os.makedirs(IPC_DIR, exist_ok=True)
        # 清理旧的指令文件，避免重启后执行过期指令
        if os.path.isfile(IPC_CMD_FILE):
            os.remove(IPC_CMD_FILE)
    except Exception:
        pass

    info = None
    info_checked = 0.0
    listener = None
    listener_pid = None
    listener_cooldown = 0.0
    cmd_dev = None          # 常驻写通道句柄，避免每次重新打开
    cmd_dev_pid = None
    last_frame_time = 0.0
    last_poll_time = 0.0
    bat = None
    charging = False
    bat_pid = None
    name_cache = {}         # cfg_idx -> (timestamp, name)
    metrics = None          # dict(dpi, rate, name, cfg)
    options_cache = None
    options_time = 0.0
    last_ipc_check = 0.0
    last_key = None
    last_emit = 0.0

    def close_listener():
        nonlocal listener, listener_pid
        if listener:
            try:
                listener.close()
            except Exception:
                pass
        listener = None
        listener_pid = None

    def close_cmd_dev():
        nonlocal cmd_dev, cmd_dev_pid
        close_dev(cmd_dev)
        cmd_dev = None
        cmd_dev_pid = None

    def resolve_name(cfg_idx, force=False):
        now = time.time()
        c = name_cache.get(cfg_idx)
        if c and not force and now - c[0] < 30.0:
            return c[1]
        if cfg_idx in name_cache:
            return c[1]
        name = c[1] if c else f"CFG{cfg_idx + 1}"
        # 初次没有缓存时再轻量读取一次
        if not c:
            try:
                if cmd_dev is None and info:
                    with hid_bus_lock(info.get("pid"), timeout_ms=1500):
                        d = open_dev(info)
                        try:
                            name = read_config_name(d, cfg_idx) or name
                        finally:
                            close_dev(d)
                elif cmd_dev is not None:
                    name = read_config_name(cmd_dev, cfg_idx) or name
            except Exception:
                pass
        name_cache[cfg_idx] = (now, name)
        return name

    def mark_all_offline():
        nonlocal metrics, options_cache, last_key, last_emit, bat, charging, bat_pid, info
        close_listener()
        close_cmd_dev()
        metrics = None
        options_cache = None
        bat, charging, bat_pid = None, False, None
        info = None
        out = offline_output()
        key = {k: v for k, v in out.items() if k != "m_updated"}
        if key != last_key or time.time() - last_emit >= 2.0:
            emit(out)
            last_key, last_emit = key, time.time()

    while True:
        try:
            now = time.time()
            if info is None or now - info_checked >= 2.0:
                info_checked = now
                try:
                    new_info = detect_rapoo_mouse()
                except Exception:
                    new_info = None
                if new_info is None:
                    if info is not None:
                        mark_all_offline()
                    out = offline_output()
                    key = {k: v for k, v in out.items() if k != "m_updated"}
                    if key != last_key or now - last_emit >= 2.0:
                        emit(out)
                        last_key, last_emit = key, now
                    time.sleep(0.25)
                    continue
                if info is None or new_info.get("pid") != info.get("pid"):
                    close_listener()
                    close_cmd_dev()
                    metrics = None
                    options_cache = None
                    name_cache = {}
                    bat, charging = load_bat_cache(new_info.get("pid"))
                    bat_pid = new_info.get("pid") if bat is not None else None
                    last_frame_time = 0.0
                    last_poll_time = 0.0
                info = new_info

            driver = info.get("driver") or "VT_nrf54L"
            pid = info.get("pid")

            # ---- 1. 处理卡片下发的 IPC 指令（零进程启动开销） ----
            if now - last_ipc_check >= 0.05 and os.path.isfile(IPC_CMD_FILE):
                last_ipc_check = now
                raw_cmd = None
                try:
                    with open(IPC_CMD_FILE, "r", encoding="utf-8") as f:
                        raw_cmd = f.read()
                    os.remove(IPC_CMD_FILE)
                except Exception:
                    raw_cmd = None
                if raw_cmd and driver == "VT_nrf54L":
                    cmd_obj = None
                    try:
                        cmd_obj = json.loads(raw_cmd)
                    except Exception:
                        cmd_obj = None
                    if isinstance(cmd_obj, dict):
                        act = str(cmd_obj.get("action") or "")
                        tgt = cmd_obj.get("target")
                        force_opts = bool(cmd_obj.get("refreshOptions"))
                        if act in ("--set-dpi", "--set-rate", "--set-config", "--cycle-dpi", "--cycle-rate", "--cycle-config", "--options"):
                            m_tuple = None
                            with hid_bus_lock(pid, timeout_ms=3000):
                                try:
                                    if cmd_dev is None or cmd_dev_pid != pid:
                                        close_cmd_dev()
                                        cmd_dev = open_dev(info)
                                        cmd_dev_pid = pid
                                    m_tuple, _c = exec_command_on_dev(cmd_dev, act, tgt)
                                    opts = build_options(cmd_dev, _c)
                                    options_cache = opts
                                    options_time = now
                                except Exception:
                                    close_cmd_dev()
                                    m_tuple = None
                                    opts = None
                            if m_tuple:
                                dpi, rr_hz, name, cfg = m_tuple
                                name_cache[cfg] = (now, name)
                                metrics = {"dpi": dpi, "rate": rr_hz, "name": name, "cfg": cfg}
                                last_poll_time = now
                            out = build_output(info, dpi=metrics.get("dpi") if metrics else None,
                                               rr_hz=metrics.get("rate") if metrics else None,
                                               name=metrics.get("name") if metrics else None,
                                               bat=bat if bat_pid == pid else None,
                                               charging=charging if bat_pid == pid else False)
                            out["options"] = options_cache if options_cache else (opts if opts else None)
                            if act != "--options":
                                out["actionResult"] = {"ok": m_tuple is not None, "action": act, "target": str(tgt)}
                            emit(out)
                            last_key = {k: v for k, v in out.items() if k != "m_updated"}
                            last_emit = now
                            time.sleep(0.04)
                            continue

            # ---- 2. 监听状态广播帧 ----
            if driver == "VT_nrf54L":
                if listener is None and now >= listener_cooldown:
                    try:
                        listener = open_status_listener(pid)
                        if listener is not None:
                            listener_pid = pid
                    except Exception:
                        listener = None
                        listener_pid = None
                        listener_cooldown = now + 10.0

                frame = None
                if listener is not None:
                    try:
                        frame = read_status_frame(listener)
                    except Exception:
                        close_listener()
                        listener_cooldown = now + 10.0
                        frame = None

                if frame:
                    last_frame_time = now
                    if frame.get("battery") is not None:
                        new_bat = int(frame["battery"])
                        new_chg = bool(frame.get("charging"))
                        if new_bat != bat or new_chg != charging or bat_pid != pid:
                            bat, charging, bat_pid = new_bat, new_chg, pid
                            save_bat_cache(pid, bat, charging)
                    if not frame.get("legacy"):
                        rpt = frame.get("rpt")
                        dpi = frame.get("dpi") or 0
                        cfg = frame.get("cfg")
                        if rpt in VALID_RR and dpi >= 50:
                            if not (0 <= cfg <= 7):
                                cfg = 0
                            prev_cfg = metrics.get("cfg") if metrics else None
                            if cfg != prev_cfg or not metrics:
                                # 从缓存取名称（切换前已缓存全部配置名，无需重新读 EEPROM）
                                name = name_cache.get(cfg, (0, None))[1] or (metrics.get("name") if prev_cfg == cfg and metrics else None)
                                if not name:
                                    name = resolve_name(cfg, force=False)
                            else:
                                name = metrics.get("name")
                            metrics = {"dpi": dpi, "rate": VALID_RR[rpt], "name": name, "cfg": cfg}

                # 没收到广播帧时低频兜底 EEPROM 轮询
                last_source = max(last_frame_time, last_poll_time)
                need_poll = metrics is None or (now - last_source >= 5.0)
                if need_poll and now - last_poll_time >= 2.0 and cmd_dev is None:
                    last_poll_time = now
                    try:
                        m = read_metrics_transient(info)
                        if m:
                            dpi, rr_hz, name, cfg = m
                            name_cache[cfg] = (now, name)
                            metrics = {"dpi": dpi, "rate": rr_hz, "name": name, "cfg": cfg}
                    except Exception:
                        pass

                # 预读选项列表与所有配置名称（后台静默完成，点击时直接秒开）
                if options_cache is None or now - options_time > 45.0:
                    try:
                        with hid_bus_lock(pid, timeout_ms=2000):
                            if cmd_dev is None or cmd_dev_pid != pid:
                                close_cmd_dev()
                                cmd_dev = open_dev(info)
                                cmd_dev_pid = pid
                            cur_c = read_current_cfg_idx(cmd_dev)
                            for i, nm in list_existing_configs(cmd_dev, cur_c):
                                name_cache[i] = (now, nm)
                            if metrics and metrics.get("cfg") in name_cache:
                                metrics["name"] = name_cache[metrics["cfg"]][1]
                            options_cache = build_options(cmd_dev, cur_c)
                            options_time = now
                            last_poll_time = now
                    except Exception:
                        options_time = now - 30.0  # 30 秒后重试
            else:
                close_cmd_dev()
                if listener is None or listener_pid != pid:
                    if now >= listener_cooldown:
                        try:
                            listener = open_status_listener(pid)
                            if listener is not None:
                                listener_pid = pid
                        except Exception:
                            listener = None
                            listener_cooldown = now + 10.0
                frame = None
                if listener is not None:
                    try:
                        frame = read_status_frame(listener)
                    except Exception:
                        close_listener()
                        listener_cooldown = now + 10.0
                if frame and frame.get("battery") is not None:
                    last_frame_time = now
                    bat = int(frame["battery"])
                    charging = bool(frame.get("charging"))
                    bat_pid = pid
                    save_bat_cache(pid, bat, charging)

            if metrics:
                out = build_output(info, dpi=metrics.get("dpi"), rr_hz=metrics.get("rate"),
                                   name=metrics.get("name"),
                                   bat=bat if bat_pid == pid else None,
                                   charging=charging if bat_pid == pid else False)
            else:
                out = build_output(info, bat=bat if bat_pid == pid else None,
                                   charging=charging if bat_pid == pid else False)
            if options_cache is not None:
                out["options"] = options_cache
            out["m_ipcFile"] = IPC_CMD_FILE

            key = {k: v for k, v in out.items() if k != "m_updated"}
            if key != last_key or now - last_emit >= 1.5:
                emit(out)
                last_key, last_emit = key, now

            if driver == "VT_nrf54L" and listener is not None:
                if last_frame_time and now - last_frame_time > 6.0:
                    close_listener()
                    listener_cooldown = now + 8.0

            time.sleep(0.05)
        except KeyboardInterrupt:
            break
        except Exception:
            try:
                close_listener()
                close_cmd_dev()
            except Exception:
                pass
            info = None
            time.sleep(0.5)


def main():
    args = sys.argv[1:]
    if "--poll" in args:
        run_poll()
    elif "--watch" in args:
        run_watch()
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
