"""雷柏鼠标状态读取器（支持单次读取与后台常驻监听两种模式）。

用法：
  rapoo-probe.exe           单次读取，输出一行 JSON 后立即退出（兼容旧版 command 数据源）
  rapoo-probe.exe --watch   后台常驻模式：由 DeskBox 的 command.run(longRunning) 启动，
                            监听接收器状态广播帧，数值变化时立即输出一行 JSON，
                            并每 2 秒输出心跳。进程退出由 DeskBox 管理，无需手动启动。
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
BAT_CACHE = os.path.join(os.environ.get("TEMP") or EXE_DIR, "rapoo_probe_bat.json")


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
    # 去掉尾部填充（0x00 / 0xFF）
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


def read_metrics(dev):
    cfg_b = dev.read_eeprom([12, 1, 0, 0], 1, retries=2, timeout=0.15)
    cfg_idx = cfg_b[0] if cfg_b and 0 <= cfg_b[0] <= 7 else 0
    c1 = dev.read_eeprom(dev.slot_addr(cfg_idx, 640), 16, retries=1, timeout=0.18)
    c2 = dev.read_eeprom(dev.slot_addr(cfg_idx, 656), 16, retries=1, timeout=0.18)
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
    return dpi, VALID_RR[rr_val], name


def load_bat_cache(pid):
    try:
        if os.path.isfile(BAT_CACHE) and time.time() - os.path.getmtime(BAT_CACHE) < 120.0:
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
    out = {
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
    return out


def run_once():
    out = offline_output()
    try:
        from rapoo import detect_rapoo_mouse, RapooDevice, read_battery_frame
        info = detect_rapoo_mouse()
        if info:
            driver = info.get("driver") or "VT_nrf54L"
            pid = info.get("pid")
            bat, charging = None, False
            if driver != "VT_nrf54L":
                cache_bat, cache_chg = load_bat_cache(pid)
                res = read_battery_frame(pid, timeout=0.8)
                if res and res.get("battery") is not None:
                    bat, charging = int(res["battery"]), bool(res.get("charging"))
                    save_bat_cache(pid, bat, charging)
                elif cache_bat is not None:
                    bat, charging = cache_bat, cache_chg
                out = build_output(info, bat=bat, charging=charging)
            else:
                dev = None
                metrics = None
                try:
                    dev = RapooDevice(pid=pid)
                    try:
                        if dev.h_state:
                            dev.h_state.close()
                    except Exception:
                        pass
                    dev.h_state = None
                    dev.conn_type = 0xFF if info.get("wired") else 0xA5
                    metrics = read_metrics(dev)
                except Exception:
                    metrics = None
                finally:
                    if dev:
                        try:
                            dev._reopen()
                        except Exception:
                            pass
                cache_bat, cache_chg = load_bat_cache(pid)
                bat, charging = cache_bat, cache_chg
                if cache_bat is None or time.time() - os.path.getmtime(BAT_CACHE) >= 5.0:
                    try:
                        res = read_battery_frame(pid, timeout=0.8)
                        if res and res.get("battery") is not None:
                            bat, charging = int(res["battery"]), bool(res.get("charging"))
                            save_bat_cache(pid, bat, charging)
                    except Exception:
                        pass
                if metrics:
                    dpi, rr_hz, name = metrics
                    out = build_output(info, dpi=dpi, rr_hz=rr_hz, name=name, bat=bat, charging=charging)
                else:
                    out = build_output(info, bat=bat, charging=charging)
    except Exception as e:
        out["m_summary"] = f"读取异常: {str(e)[:30]}"
    emit(out)


def emit(out):
    try:
        sys.stdout.write(json.dumps(out, ensure_ascii=True) + "\n")
        sys.stdout.flush()
    except Exception:
        pass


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
    from rapoo import detect_rapoo_mouse, RapooDevice
    info = None
    info_checked = 0.0
    dev = None
    listener = None
    listener_pid = None
    listener_cooldown = 0.0
    last_frame_time = 0.0
    last_poll_time = 0.0
    bat = None
    charging = False
    bat_pid = None
    name_cache = {}       # cfg_idx -> (timestamp, name)
    metrics = None        # dict(dpi, rate, name, cfg)
    metrics_time = 0.0
    last_key = None
    last_emit = 0.0
    last_refresh_key = 0.0

    def close_dev():
        nonlocal dev
        if dev:
            try:
                dev._reopen()
            except Exception:
                pass
        dev = None

    def close_listener():
        nonlocal listener, listener_pid
        if listener:
            try:
                listener.close()
            except Exception:
                pass
        listener = None
        listener_pid = None

    def resolve_name(cfg_idx, force=False):
        nonlocal name_cache
        now = time.time()
        c = name_cache.get(cfg_idx)
        if c and not force and now - c[0] < 10.0:
            return c[1]
        name = ""
        if dev is not None:
            name = read_config_name(dev, cfg_idx)
        if not name:
            name = c[1] if c else f"CFG{cfg_idx + 1}"
        name_cache[cfg_idx] = (now, name)
        return name

    while True:
        try:
            now = time.time()
            # 每 2 秒重新探测一次设备（插拔/休眠/切换有线）
            if info is None or now - info_checked >= 2.0:
                info_checked = now
                try:
                    new_info = detect_rapoo_mouse()
                except Exception:
                    new_info = None
                if new_info is None:
                    if info is not None:
                        close_dev()
                        close_listener()
                        metrics = None
                        bat, charging, bat_pid = None, False, None
                        info = None
                    out = offline_output()
                    key = {k: v for k, v in out.items() if k != "m_updated"}
                    if key != last_key or now - last_emit >= 2.0:
                        emit(out)
                        last_key, last_emit = key, now
                    time.sleep(0.25)
                    continue
                if info is None or new_info.get("pid") != info.get("pid"):
                    close_dev()
                    close_listener()
                    metrics = None
                    metrics_time = 0.0
                    name_cache = {}
                    bat, charging = load_bat_cache(new_info.get("pid"))
                    bat_pid = new_info.get("pid") if bat is not None else None
                    last_frame_time = 0.0
                    last_poll_time = 0.0
                    info = new_info
                    # 立即重新读取一次设备信息（包括 model/imageUrl）
                    try:
                        info = detect_rapoo_mouse() or new_info
                    except Exception:
                        info = new_info
                else:
                    info = new_info

            driver = info.get("driver") or "VT_nrf54L"
            pid = info.get("pid")

            if driver == "VT_nrf54L":
                if dev is None:
                    try:
                        dev = RapooDevice(pid=pid)
                        try:
                            if dev.h_state:
                                dev.h_state.close()
                        except Exception:
                            pass
                        dev.h_state = None
                        dev.conn_type = 0xFF if info.get("wired") else 0xA5
                    except Exception:
                        dev = None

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
                            name = resolve_name(cfg, force=(cfg != prev_cfg))
                            metrics = {"dpi": dpi, "rate": VALID_RR[rpt], "name": name, "cfg": cfg}
                            metrics_time = now

                # 没收到有效广播帧时，回退到 EEPROM 轮询
                last_source = max(last_frame_time, last_poll_time)
                need_poll = metrics is None or (now - last_source >= 4.0)
                if need_poll and now - last_poll_time >= 1.5 and dev is not None:
                    last_poll_time = now
                    try:
                        m = read_metrics(dev)
                        if m:
                            dpi, rr_hz, name = m
                            cfg_b = None
                            prev_cfg = metrics.get("cfg") if metrics else None
                            cfg_idx = None
                            # read_metrics 内部已读取当前配置名，这里只需要推断 cfg 索引用于缓存
                            # 从名称/槽位重新推算太麻烦；仅在切换配置时通过名称变化刷新
                            metrics = {"dpi": dpi, "rate": rr_hz, "name": name, "cfg": prev_cfg}
                            metrics_time = now
                    except Exception:
                        pass
            else:
                # 其它协议：仅监听状态帧里的电量
                close_dev()
                if listener is None or listener_pid != pid:
                    close_listener()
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

            key = {k: v for k, v in out.items() if k != "m_updated"}
            if key != last_key or now - last_emit >= 1.5:
                emit(out)
                last_key, last_emit = key, now

            # 帧监听超过 6 秒无数据则关闭重建（避免占用状态通道）
            if driver == "VT_nrf54L" and listener is not None:
                if last_frame_time and now - last_frame_time > 6.0:
                    close_listener()
                    listener_cooldown = now + 8.0

            time.sleep(0.06)
        except KeyboardInterrupt:
            break
        except Exception:
            # 任何异常都保持进程存活，稍后重试
            try:
                close_listener()
                close_dev()
            except Exception:
                pass
            info = None
            time.sleep(0.5)


def main():
    if "--watch" in sys.argv:
        run_watch()
    else:
        run_once()


if __name__ == "__main__":
    main()
