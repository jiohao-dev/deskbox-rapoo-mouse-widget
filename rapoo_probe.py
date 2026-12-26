"""雷柏鼠标一次性状态读取器（配合 DeskBox command 数据源使用，执行完立即退出，不常驻后台）。

输出单行 JSON 到 stdout，供 DeskBox stateMap 直接映射到卡片状态字段：
  model, img, connText, connIcon, connTone, connColor, battery, batColor, charging,
  dpi, dpiColor, rate, rateColor, config, summary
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
if not os.path.isfile(os.path.join(BASE_DIR, "backend", "rapoo.py")):
    # Extract bundled rapoo.py location
    pass
if os.path.isfile(os.path.join(BASE_DIR, "rapoo_models.json")):
    os.environ["PERIPHERALHUB_RAPOO_MODELS"] = os.path.join(BASE_DIR, "rapoo_models.json")

VALID_RR = {8: 125, 4: 250, 2: 500, 1: 1000, 132: 2000, 130: 4000, 129: 8000}


def dpi_color(dpi):
    if dpi >= 26000: return "danger"
    if dpi >= 8000: return "warning"
    if dpi >= 3200: return "success"
    if dpi >= 1000: return "accent"
    return "muted"


def rate_color(hz):
    if hz >= 8000: return "warning"
    if hz >= 2000: return "success"
    if hz >= 500: return "accent"
    return "muted"


def bat_color(bat, charging):
    if charging: return "warning"
    if bat is None: return "muted"
    if bat <= 20: return "danger"
    if bat <= 40: return "warning"
    return "success"


def image_url(info):
    u = (info or {}).get("imageUrl")
    if u:
        return u
    fn = (info or {}).get("image") or "vt3_max_v2.png"
    return f"https://raw.githubusercontent.com/jiohao-dev/deskbox-rapoo-mouse-widget/main/images/{fn}"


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
    name = f"CFG{cfg_idx + 1}"
    # Config custom name rarely changes; read once and cache per config index on disk
    cache_file = os.path.join(os.path.expandvars(r"%TEMP%"), "rapoo_probe_cfg.json")
    names = {}
    try:
        if os.path.isfile(cache_file):
            names = json.load(open(cache_file, encoding="utf-8"))
    except Exception:
        names = {}
    if str(cfg_idx) in names:
        name = names[str(cfg_idx)]
    else:
        try:
            nb = dev.read_eeprom(dev.slot_addr(cfg_idx, 1004), 16, retries=1, timeout=0.2)
            raw = bytes(b for b in nb[:15] if b not in (0, 255)).decode("gbk", errors="ignore")
            nm = "".join(ch for ch in raw if ch.isprintable()).strip()
            if nm and len(nm) <= 20:
                name = nm
            names[str(cfg_idx)] = name
            json.dump(names, open(cache_file, "w", encoding="utf-8"))
        except Exception:
            pass
    if rr_val not in VALID_RR or dpi < 50:
        return None
    return dpi, VALID_RR[rr_val], name


def main():
    out = {
        "m_online": "false", "m_model": "未检测到雷柏鼠标", "m_img": "https://hid.rapoo.cn/AHUB_WEB/dist/manifests/VT3%20MAX%20V2/thumb_Raspberry_Pink.png",
        "m_conn": "wireless", "m_connText": "未连接", "m_connIcon": "wifi", "m_connTone": "default", "m_connColor": "muted",
        "m_battery": "--", "m_batColor": "muted", "m_charging": "false",
        "m_dpi": "--", "m_dpiColor": "muted", "m_rate": "--", "m_rateColor": "muted",
        "m_config": "--", "m_mode": "--", "m_summary": "未检测到雷柏鼠标",
        "m_updated": time.strftime("%H:%M:%S"),
    }
    try:
        from rapoo import detect_rapoo_mouse, RapooDevice, read_battery_frame
        info = detect_rapoo_mouse()
        if info:
            driver = info.get("driver") or "VT_nrf54L"
            wired = bool(info.get("wired"))
            conn_text = "USB 有线" if wired else "无线 2.4G"
            conn_icon = "link" if wired else "wifi"
            bat = None
            charging = False
            if driver != "VT_nrf54L":
                # Battery-only protocols: brief 3s listen on status broadcast
                res = read_battery_frame(info.get("pid"), timeout=3.0)
                if res:
                    bat = res.get("battery")
                    charging = bool(res.get("charging"))
            else:
                dev = None
                try:
                    dev = RapooDevice(pid=info.get("pid"))
                    # Close state handle immediately to avoid blocking status receiver
                    try:
                        if dev.h_state:
                            dev.h_state.close()
                    except Exception:
                        pass
                    dev.h_state = None
                    dev.conn_type = 0xFF if wired else 0xA5
                    metrics = read_metrics(dev)
                except Exception:
                    metrics = None
                finally:
                    if dev:
                        try:
                            dev._reopen()
                        except Exception:
                            pass
                # Battery from a short listen (or fallback default last known via cache file)
                cache_path = os.path.join(os.path.expandvars(r"%TEMP%"), "rapoo_probe_bat.json")
                bat, charging = None, False
                # Check cache first; only listen briefly on status channel if cache is stale (>20s)
                cache_path = os.path.join(os.path.expandvars(r"%TEMP%"), "rapoo_probe_bat.json")
                if os.path.isfile(cache_path) and time.time() - os.path.getmtime(cache_path) < 20.0:
                    try:
                        c = json.load(open(cache_path))
                        if c.get("pid") == info.get("pid"):
                            bat, charging = int(c["bat"]), bool(c.get("chg"))
                    except Exception:
                        pass
                if bat is None:
                    try:
                        res = read_battery_frame(info.get("pid"), timeout=0.8)
                        if res and res.get("battery") is not None:
                            bat, charging = int(res["battery"]), bool(res.get("charging"))
                            json.dump({"bat": bat, "chg": charging, "pid": info.get("pid")}, open(cache_path, "w"))
                    except Exception:
                        pass
                if bat is None and os.path.isfile(cache_path):
                    try:
                        c = json.load(open(cache_path))
                        if c.get("pid") == info.get("pid") and time.time() - os.path.getmtime(cache_path) < 120:
                            bat, charging = int(c["bat"]), bool(c.get("chg"))
                    except Exception:
                        pass

                if metrics:
                    dpi, rr_hz, name = metrics
                    out.update({
                        "m_online": "true",
                        "m_model": info.get("model") or "雷柏鼠标",
                        "m_img": image_url(info),
                        "m_conn": "wired" if wired else "wireless",
                        "m_connText": conn_text, "m_connIcon": conn_icon, "m_connTone": "emerald", "m_connColor": "success",
                        "m_battery": str(bat) if bat is not None else "--",
                        "m_batColor": bat_color(bat, charging),
                        "m_charging": "true" if charging else "false",
                        "m_dpi": str(dpi), "m_dpiColor": dpi_color(dpi),
                        "m_rate": str(rr_hz), "m_rateColor": rate_color(rr_hz),
                        "m_config": name, "m_mode": name,
                        "m_summary": f"{dpi} DPI · {rr_hz}Hz · {name}",
                    })
                else:
                    out.update({
                        "m_online": "true",
                        "m_model": info.get("model") or "雷柏鼠标",
                        "m_img": image_url(info),
                        "m_conn": "wired" if wired else "wireless",
                        "m_connText": conn_text, "m_connIcon": conn_icon, "m_connTone": "emerald", "m_connColor": "success",
                        "m_battery": str(bat) if bat is not None else "--",
                        "m_batColor": bat_color(bat, charging),
                        "m_charging": "true" if charging else "false",
                        "m_summary": f"{info.get('model')} · {conn_text}",
                    })
    except Exception as e:
        out["m_summary"] = f"读取异常: {str(e)[:30]}"

    print(json.dumps(out, ensure_ascii=True))


if __name__ == "__main__":
    main()
