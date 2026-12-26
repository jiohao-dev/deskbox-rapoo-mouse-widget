"""雷柏鼠标 DeskBox 原生卡片 —— 后台实时推送守护进程 v1.4.0（免 Python 单文件 exe 版本）

- 内嵌 77 款雷柏鼠标型号表与全部产品图（打包进 exe），启动时自动把图片复制到已安装的卡片目录。
- 每次复制新图片后强制刷新卡片图片缓存（先推空图片名再推真实文件名），保证图片立即显示。
- 未识别到雷柏鼠标时显示「未检测到雷柏鼠标」，不再显示默认的假型号 VT3 MAX V2。
- 型号库中未收录的雷柏鼠标（VID 0x24AE 命令通道）显示真实 PID，方便用户反馈。
- 低耗事件驱动：监听接收器 report 7 状态广播，值变化才推送；官方 A_HUB 桌面端运行时自动让出通道。
"""
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import traceback

if getattr(sys, "frozen", False):
    BUNDLE_DIR = sys._MEIPASS  # PyInstaller temp extraction dir (contains bundled images/ and rapoo_models.json)
    EXE_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    BUNDLE_DIR = os.path.dirname(os.path.abspath(__file__))
    EXE_DIR = BUNDLE_DIR

sys.path.insert(0, os.path.join(EXE_DIR, "backend"))
sys.path.insert(0, BUNDLE_DIR)
if not os.path.isfile(os.path.join(EXE_DIR, "backend", "rapoo.py")) and os.path.isdir(os.path.join(BUNDLE_DIR, "backend")):
    sys.path.insert(0, os.path.join(BUNDLE_DIR, "backend"))
if os.path.isfile(os.path.join(BUNDLE_DIR, "rapoo_models.json")):
    os.environ["PERIPHERALHUB_RAPOO_MODELS"] = os.path.join(BUNDLE_DIR, "rapoo_models.json")

RUN_DIR = os.path.join(os.path.expandvars(r"%LOCALAPPDATA%"), "RapooDeskBoxWidget")
LOG_FILE = os.path.join(RUN_DIR, "daemon.log")


def log(msg):
    try:
        os.makedirs(RUN_DIR, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")
    except Exception:
        pass


def _find_deskbox_exe():
    candidates = [
        os.path.expandvars(r"%ProgramFiles%\DeskBox\DeskBox.exe"),
        os.path.expandvars(r"%ProgramFiles(x86)%\DeskBox\DeskBox.exe"),
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\DeskBox\DeskBox.exe"),
        shutil.which("DeskBox.exe"),
    ]
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return "DeskBox.exe"


DESKBOX_EXE = _find_deskbox_exe()
WIDGETS_ROOT = os.path.expandvars(r"%LOCALAPPDATA%\DeskBox\data\custom-widgets")
CREATE_NO_WINDOW = 0x08000000


def find_mouse_widget():
    """Find the installed 雷柏鼠标 custom widget instance id."""
    if not os.path.isdir(WIDGETS_ROOT):
        return None
    fallback = None
    for d in os.listdir(WIDGETS_ROOT):
        mp = os.path.join(WIDGETS_ROOT, d, "manifest.json")
        if not os.path.isfile(mp):
            continue
        try:
            with open(mp, encoding="utf-8-sig") as f:
                m = json.load(f)
        except Exception:
            continue
        if m.get("id") == "custom.periph-mouse":
            return d
        if m.get("root") == "m_main" and fallback is None:
            fallback = d
    return fallback


def ensure_widget_images(widget_id):
    """Copy bundled product PNGs into widget dir; returns True if any file was newly copied or updated."""
    img_src_dir = os.path.join(BUNDLE_DIR, "images")
    if not os.path.isdir(img_src_dir) or not widget_id:
        return False
    wdir = os.path.join(WIDGETS_ROOT, widget_id)
    if not os.path.isdir(wdir):
        return False
    changed = False
    try:
        for fn in os.listdir(img_src_dir):
            if not fn.lower().endswith(".png"):
                continue
            src = os.path.join(img_src_dir, fn)
            dst = os.path.join(wdir, fn)
            try:
                if not os.path.isfile(dst) or os.path.getsize(dst) != os.path.getsize(src):
                    shutil.copyfile(src, dst)
                    changed = True
            except Exception as e:
                log(f"copy image {fn} failed: {e}")
    except Exception as e:
        log(f"ensure_widget_images err: {e}")
    return changed


def push_widget(widget_id, kv):
    cmd = [DESKBOX_EXE, "widget", "push", "--id", widget_id]
    for k, v in kv.items():
        cmd += ["--set", f"{k}={v}"]
    try:
        subprocess.run(cmd, capture_output=True, timeout=8, creationflags=CREATE_NO_WINDOW)
    except Exception as e:
        log(f"push_widget err: {e}")


class MousePusher:
    VALID_RR = {8: 125, 4: 250, 2: 500, 1: 1000, 132: 2000, 130: 4000, 129: 8000}

    def __init__(self):
        self.dev = None
        self.info = None
        self.last_values = None
        self.offline_pushed = False
        self.lock = threading.Lock()
        self.bat_battery = None
        self.bat_charging = False
        self.bat_pid = None
        self.listener = None
        self.listener_pid = None
        self.listener_cooldown_until = 0.0
        self.last_frame_time = 0.0
        self.last_poll_time = 0.0
        self.last_seen = 0.0
        self.cfg_names = {}
        self._official_cache = (0.0, False)
        self._bat_thread = threading.Thread(target=self._battery_loop, daemon=True)
        self._bat_thread.start()

    def _official_driver_running(self):
        now = time.time()
        if now - self._official_cache[0] < 2.0:
            return self._official_cache[1]
        running = False
        try:
            import psutil
            for p in psutil.process_iter(["name"]):
                n = (p.info.get("name") or "").lower()
                if "rapoo" in n or "ahub" in n:
                    running = True
                    break
        except Exception:
            pass
        self._official_cache = (now, running)
        return running

    def _battery_loop(self):
        from rapoo import detect_rapoo_mouse, read_battery_frame
        while True:
            try:
                info = detect_rapoo_mouse()
                if info:
                    driver = info.get("driver")
                    if driver in ("Legacy", "Unknown") or self._official_driver_running():
                        res = read_battery_frame(info.get("pid"), timeout=4.0)
                        if res and res.get("battery") is not None:
                            self.bat_battery = int(res["battery"])
                            self.bat_charging = bool(res.get("charging"))
                            self.bat_pid = info.get("pid")
            except Exception:
                pass
            time.sleep(10)

    def _reconnect(self):
        try:
            if self.dev:
                for h in (self.dev.h_cmd, self.dev.h_feat, self.dev.h_state):
                    if h:
                        h.close()
        except Exception:
            pass
        self.dev = None

    def _close_listener(self):
        try:
            if self.listener:
                self.listener.close()
        except Exception:
            pass
        self.listener = None
        self.listener_pid = None

    def _ensure_listener(self, pid):
        if time.time() < self.listener_cooldown_until:
            return None
        if self.listener and self.listener_pid == pid:
            return self.listener
        self._close_listener()
        import hid
        try:
            for d in hid.enumerate(0x24AE, pid):
                if d.get("usage_page") == 0xFF00 and d.get("usage") == 2:
                    h = hid.device()
                    h.open_path(d["path"])
                    h.set_nonblocking(1)
                    self.listener = h
                    self.listener_pid = pid
                    return h
        except Exception:
            pass
        return None

    def _read_listener_frame(self):
        if not self.listener:
            return None
        for _ in range(8):
            try:
                b = self.listener.read(64)
            except Exception:
                self._close_listener()
                return None
            if not b:
                break
            if b[0] == 7 and len(b) >= 13:
                p = b[1:]
                try:
                    return {
                        "dpi": p[2] | (p[3] << 8),
                        "gear": p[1],
                        "battery": p[7],
                        "charging": p[6] == 2,
                        "batStatus": p[6],
                        "rpt": p[10],
                        "cfg": p[11],
                    }
                except Exception:
                    continue
        return None

    def _ensure_vt_dev(self, info):
        from rapoo import RapooDevice
        if self.dev is None or getattr(self.dev, "pid", None) != info.get("pid"):
            self._reconnect()
            self.dev = RapooDevice(pid=info.get("pid"))
            try:
                if self.dev.h_state:
                    self.dev.h_state.close()
            except Exception:
                pass
            self.dev.h_state = None
            self.dev.model = info.get("model") or self.dev.model
            self.dev.model_info = info
            self.dev.conn_type = 0xFF if info.get("wired") else 0xA5
        return self.dev

    @staticmethod
    def _dpi_color(dpi):
        if dpi >= 26000:
            return "danger"
        if dpi >= 8000:
            return "warning"
        if dpi >= 3200:
            return "success"
        if dpi >= 1000:
            return "accent"
        return "muted"

    @staticmethod
    def _rate_color(hz):
        if hz > 8000:
            return "danger"
        if hz >= 8000:
            return "warning"
        if hz >= 2000:
            return "success"
        if hz >= 500:
            return "accent"
        return "muted"

    @staticmethod
    def _battery_color(bat, charging):
        if charging:
            return "warning"
        if bat is None:
            return "muted"
        if bat <= 20:
            return "danger"
        if bat <= 40:
            return "warning"
        return "success"

    def _get_config_name(self, dev, cfg_idx):
        now = time.time()
        cached = self.cfg_names.get(cfg_idx)
        if cached and now - cached[0] < 60.0:
            return cached[1]
        name = ""
        try:
            nb = dev.read_eeprom(dev.slot_addr(cfg_idx, 1004), 16, retries=2, timeout=0.5)
            raw_name = bytes(b for b in nb[:15] if b not in (0, 255)).decode("gbk", errors="ignore")
            name = "".join(ch for ch in raw_name if ch.isprintable()).strip()
        except Exception:
            name = ""
        if not name or len(name) > 20:
            name = "出厂配置" if cfg_idx == 0 else f"配置{cfg_idx + 1}"
        self.cfg_names[cfg_idx] = (now, name)
        return name

    def _poll_vt_metrics(self, dev, info):
        cfg_b = dev.read_eeprom([12, 1, 0, 0], 1, retries=2, timeout=0.4)
        cfg_idx = cfg_b[0] if cfg_b and 0 <= cfg_b[0] <= 7 else 0
        c1 = dev.read_eeprom(dev.slot_addr(cfg_idx, 640), 16, retries=2, timeout=0.5)
        c2 = dev.read_eeprom(dev.slot_addr(cfg_idx, 656), 16, retries=2, timeout=0.5)
        if not c1 or len(c1) < 2 or not c2:
            raise RuntimeError("empty config chunk")
        rr_val = c1[0]
        gear_idx = c2[8] if len(c2) > 8 else 0
        if not (0 <= gear_idx < 7):
            gear_idx = 0
        if gear_idx < 4:
            pos = 8 + gear_idx * 2
            dpi = (c1[pos] | (c1[pos + 1] << 8)) if len(c1) >= pos + 2 else 0
        else:
            pos = (gear_idx - 4) * 2
            dpi = (c2[pos] | (c2[pos + 1] << 8)) if len(c2) >= pos + 2 else 0
        name = self._get_config_name(dev, cfg_idx)
        return {"dpi": dpi, "gear": gear_idx, "rpt": rr_val, "cfg": cfg_idx, "name": name}

    def _push_values(self, widget_id, values, force=False):
        cmp_old = dict(self.last_values or {})
        cmp_old.pop("m_updated", None)
        cmp_new = dict(values)
        cmp_new.pop("m_updated", None)
        now = time.time()
        # Periodic heartbeat push every 15s ensures recovery after DeskBox restarts / reloads its state.
        last_push = getattr(self, "_last_actual_push_time", 0.0)
        if cmp_new != cmp_old or force or (now - last_push >= 15.0):
            push_widget(widget_id, values)
            self.last_values = values
            self._last_actual_push_time = now
            return True
        return False

    def _build_values(self, info, dpi, rr_hz, name, bat, charging, summary=None):
        model = info.get("model") or "雷柏鼠标"
        image = info.get("image") or "vt3_max_v2.png"
        wired = bool(info.get("wired"))
        conn_text = "USB 有线" if wired else "无线 2.4G"
        conn_icon = "link" if wired else "wifi"
        if summary is None:
            summary = f"{dpi} DPI · {rr_hz}Hz · {name}"
        return {
            "m_online": "true",
            "m_model": model,
            "m_img": image,
            "m_conn": "wired" if wired else "wireless",
            "m_connText": conn_text,
            "m_connIcon": conn_icon,
            "m_connTone": "emerald",
            "m_connColor": "success",
            "m_battery": str(bat),
            "m_batColor": self._battery_color(bat if bat else None, charging),
            "m_charging": "true" if charging else "false",
            "m_status": conn_text,
            "m_dpi": str(dpi),
            "m_dpiColor": self._dpi_color(dpi),
            "m_rate": str(rr_hz),
            "m_rateFull": f"{rr_hz}Hz",
            "m_rateColor": self._rate_color(rr_hz),
            "m_config": name,
            "m_mode": name,
            "m_summary": summary,
            "m_updated": time.strftime("%H:%M:%S"),
        }

    def _battery_only_values(self, info, reason="仅显示电量"):
        """For Legacy / non-nrf54L / Unknown protocols: show correct model, image, connection and battery."""
        model = info.get("model") or "雷柏鼠标"
        wired = bool(info.get("wired"))
        conn_text = "USB 有线" if wired else "无线 2.4G"
        conn_icon = "link" if wired else "wifi"
        if self.bat_pid == info.get("pid") and self.bat_battery is not None:
            bat = str(self.bat_battery)
            bat_color = self._battery_color(self.bat_battery, bool(self.bat_charging))
            charging = "true" if self.bat_charging else "false"
            summary = f"{model} · {conn_text}"
        else:
            bat = "--"
            bat_color = "muted"
            charging = "false"
            summary = f"{model} · {conn_text} · {reason}"
        return {
            "m_online": "true",
            "m_model": model,
            "m_img": info.get("image") or "vt3_max_v2.png",
            "m_conn": "wired" if wired else "wireless",
            "m_connText": conn_text,
            "m_connIcon": conn_icon,
            "m_connTone": "emerald",
            "m_connColor": "success",
            "m_battery": bat,
            "m_batColor": bat_color,
            "m_charging": charging,
            "m_status": conn_text,
            "m_dpi": "--",
            "m_dpiColor": "muted",
            "m_rate": "--",
            "m_rateFull": "--",
            "m_rateColor": "muted",
            "m_config": "--",
            "m_mode": "--",
            "m_summary": summary,
            "m_updated": time.strftime("%H:%M:%S"),
        }

    def poll_and_push(self, widget_id, force=False):
        with self.lock:
            try:
                from rapoo import detect_rapoo_mouse
                info = detect_rapoo_mouse()
                if info is None:
                    self._close_listener()
                    self._reconnect()
                    self.info = None
                    # Always push disconnected state on startup or state change so stale default model never lingers.
                    now = time.time()
                    if not self.offline_pushed:
                        push_widget(widget_id, {
                            "m_online": "false", "m_model": "未检测到雷柏鼠标",
                            "m_status": "未连接 / 请运行守护程序或检查接收器",
                            "m_connText": "未连接", "m_connIcon": "wifi", "m_connTone": "default", "m_connColor": "muted",
                            "m_battery": "--", "m_batColor": "muted", "m_charging": "false",
                            "m_dpi": "--", "m_dpiColor": "muted",
                            "m_rate": "--", "m_rateColor": "muted",
                            "m_config": "--", "m_mode": "--",
                            "m_summary": "未检测到雷柏鼠标",
                            "m_updated": time.strftime("%H:%M:%S"),
                        })
                        self.offline_pushed = True
                        self.last_values = None
                    return False

                self.last_seen = time.time()
                self.offline_pushed = False
                self.info = info
                driver = info.get("driver") or "VT_nrf54L"

                # Non-nrf54L or Unknown protocols: do NOT touch nrf54L EEPROM offsets (prevents reconnect loops
                # and false model data). Show correct model, image, connection & battery from broadcast.
                if driver != "VT_nrf54L":
                    self._close_listener()
                    if self.dev is not None:
                        self._reconnect()
                    reason = "新协议设备 · 仅电量" if driver == "Unknown" else (
                        "Legacy 协议 · 仅电量" if driver == "Legacy" else f"{driver} · 仅电量"
                    )
                    vals = self._battery_only_values(info, reason=reason)
                    self._push_values(widget_id, vals, force=force)
                    return True

                dev = self._ensure_vt_dev(info)

                if self._official_driver_running():
                    self._close_listener()
                    now = time.time()
                    if not force and self.last_values is not None and now - self.last_poll_time < 2.0:
                        return True
                    self.last_poll_time = now
                    m = self._poll_vt_metrics(dev, info)
                    rr_val, dpi = m["rpt"], m["dpi"]
                    if rr_val not in self.VALID_RR or dpi < 50:
                        if self.last_values:
                            return True
                        rr_hz = self.VALID_RR.get(rr_val, 1000)
                    else:
                        rr_hz = self.VALID_RR[rr_val]
                    if self.bat_pid == info.get("pid") and self.bat_battery is not None:
                        bat, charging = self.bat_battery, bool(self.bat_charging)
                    else:
                        bat, charging = int((self.last_values or {}).get("m_battery", 100)), False
                    values = self._build_values(info, dpi, rr_hz, m["name"], bat, charging)
                    self._push_values(widget_id, values, force=force)
                    return True

                listener = self._ensure_listener(info.get("pid"))
                if listener is None:
                    now = time.time()
                    if not force and self.last_values is not None and now - self.last_poll_time < 3.0:
                        return True
                    self.last_poll_time = now
                    try:
                        m = self._poll_vt_metrics(dev, info)
                    except Exception:
                        # Fall back to battery-only display instead of crashing loop
                        vals = self._battery_only_values(info, reason="读取参数中")
                        self._push_values(widget_id, vals, force=force)
                        return True
                    rr_val, dpi = m["rpt"], m["dpi"]
                    if rr_val not in self.VALID_RR or dpi < 50:
                        if self.last_values:
                            return True
                        rr_hz = self.VALID_RR.get(rr_val, 1000)
                    else:
                        rr_hz = self.VALID_RR[rr_val]
                    bat = self.bat_battery if self.bat_pid == info.get("pid") and self.bat_battery is not None else int((self.last_values or {}).get("m_battery", 100))
                    charging = bool(self.bat_charging) if self.bat_pid == info.get("pid") else False
                    values = self._build_values(info, dpi, rr_hz, m["name"], bat, charging)
                    self._push_values(widget_id, values, force=force)
                    return True

                frame = self._read_listener_frame()
                if frame:
                    self.last_frame_time = time.time()
                    cfg_idx = frame["cfg"] if 0 <= frame["cfg"] <= 7 else 0
                    dpi, rr_val = frame["dpi"], frame["rpt"]
                    if rr_val not in self.VALID_RR or dpi < 50:
                        if self.last_values:
                            return True
                        m = self._poll_vt_metrics(dev, info)
                        dpi, rr_val = m["dpi"], m["rpt"]
                        cfg_idx = m["cfg"]
                    name = self._get_config_name(dev, cfg_idx)
                    rr_hz = self.VALID_RR.get(rr_val, 1000)
                    bat = frame["battery"] if frame["battery"] is not None and 0 <= frame["battery"] <= 100 else 0
                    charging = bool(frame["charging"])
                    self.bat_battery, self.bat_charging, self.bat_pid = bat, charging, info.get("pid")
                    values = self._build_values(info, dpi, rr_hz, name, bat, charging)
                    self._push_values(widget_id, values, force=force)
                    return True

                now = time.time()
                if self.listener and self.last_frame_time and now - self.last_frame_time > 6.0:
                    self._close_listener()
                    self.listener_cooldown_until = now + 30.0
                need_bootstrap = self.last_values is None
                need_fallback = (now - self.last_frame_time > 6.0) and (now - self.last_poll_time >= 5.0)
                if need_bootstrap or need_fallback:
                    self.last_poll_time = now
                    try:
                        m = self._poll_vt_metrics(dev, info)
                        rr_val, dpi = m["rpt"], m["dpi"]
                        if rr_val in self.VALID_RR and dpi >= 50:
                            rr_hz = self.VALID_RR[rr_val]
                            bat = self.bat_battery if self.bat_pid == info.get("pid") and self.bat_battery is not None else int((self.last_values or {}).get("m_battery", 100))
                            charging = bool(self.bat_charging) if self.bat_pid == info.get("pid") else False
                            values = self._build_values(info, dpi, rr_hz, m["name"], bat, charging)
                            self._push_values(widget_id, values, force=force)
                    except Exception:
                        vals = self._battery_only_values(info, reason="等待同步参数")
                        self._push_values(widget_id, vals, force=force)
                return True
            except Exception as e:
                log(f"poll_and_push err: {e}\n{traceback.format_exc()[-600:]}")
                self._reconnect()
                self._close_listener()
                if self.info:
                    vals = self._battery_only_values(self.info, reason="等待同步参数")
                    self._push_values(widget_id, vals, force=False)
                return False


def install_autostart():
    """Add a Startup shortcut pointing to the running exe (with --background) if user passes --autostart."""
    try:
        startup = os.path.join(os.path.expandvars(r"%APPDATA%"), r"Microsoft\Windows\Start Menu\Programs\Startup")
        os.makedirs(startup, exist_ok=True)
        lnk_path = os.path.join(startup, "RapooDeskBoxWidget.lnk")
        ps = f"""
$ws = New-Object -ComObject WScript.Shell
$sc = $ws.CreateShortcut('{lnk_path}')
$sc.TargetPath = '{sys.executable}'
$sc.Arguments = '--background'
$sc.WorkingDirectory = '{os.path.dirname(sys.executable)}'
$sc.WindowStyle = 7
$sc.Description = '雷柏鼠标 DeskBox 卡片后台守护程序'
$sc.Save()
"""
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=15, creationflags=CREATE_NO_WINDOW)
    except Exception as e:
        log(f"install_autostart err: {e}")


def main():
    import ctypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
    k32.CreateMutexW.restype = ctypes.c_void_p
    ctypes.set_last_error(0)
    _mutex = k32.CreateMutexW(None, False, "RapooDeskBoxWidget_Daemon_Mutex_v14")
    if ctypes.get_last_error() == 183:
        return

    if "--autostart" in sys.argv:
        install_autostart()
        # Move a copy into %LOCALAPPDATA%\RapooDeskBoxWidget so startup path survives user deleting download folder
        target_dir = RUN_DIR
        os.makedirs(target_dir, exist_ok=True)
        dst_exe = os.path.join(target_dir, os.path.basename(sys.executable))
        src_exe = os.path.abspath(sys.executable)
        try:
            if os.path.normcase(dst_exe) != os.path.normcase(src_exe):
                shutil.copyfile(src_exe, dst_exe)
            install_autostart()
        except Exception:
            pass

    log("daemon started (v1.4.0)")
    pusher = MousePusher()
    widget_id = None
    last_lookup = 0.0
    last_pushed_wid = None
    last_img_sync = 0.0
    synced_wids = set()
    while True:
        try:
            t0 = time.time()
            if widget_id is None or t0 - last_lookup >= 10.0:
                widget_id = find_mouse_widget()
                last_lookup = t0
            if widget_id:
                force_img_refresh = False
                if widget_id not in synced_wids or t0 - last_img_sync >= 30.0:
                    changed = ensure_widget_images(widget_id)
                    last_img_sync = t0
                    first_sync = widget_id not in synced_wids
                    synced_wids.add(widget_id)
                    if changed or first_sync:
                        force_img_refresh = True
                if force_img_refresh:
                    # Force Image reload by clearing m_img first
                    push_widget(widget_id, {"m_img": ""})
                    time.sleep(0.2)
                    pusher.last_values = None
                force = (widget_id != last_pushed_wid) or force_img_refresh
                pusher.poll_and_push(widget_id, force=force)
                last_pushed_wid = widget_id
            time.sleep(max(0.05, 0.2 - (time.time() - t0)))
        except Exception as e:
            log(f"main loop err: {e}")
            time.sleep(1.0)


if __name__ == "__main__":
    main()
