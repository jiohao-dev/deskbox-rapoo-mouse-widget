"""雷柏 RAPOO VT3 MAX V2（54L 系列，VID 24AE / PID 1B06）原生协议驱动。
协议来源：雷柏官方驱动 A_HUB 2.0（VT_nrf54L 驱动配置），已在真机验证读/写回执。
通信方式：
- 发送：Output Report ID = 6，内容 [connType, cmd, ...]
  connType: 有线 0xFF，无线 0xA5（当前设备 PID 0x1B06 为 2.4G 接收器，使用 0xA5）
- 读取响应：Feature Report ID = 8（33 字节），byte0: 1=成功, 2=忙碌
  byte4 开始为 EEPROM 数据。
"""
import json
import os
import threading
import time
import hid

_RAPOO_MODELS = None


def load_rapoo_models():
    """Load the model/PID map extracted from the official RAPOO HUB web driver."""
    global _RAPOO_MODELS
    if _RAPOO_MODELS is not None:
        return _RAPOO_MODELS
    here = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.environ.get("PERIPHERALHUB_RAPOO_MODELS"),
        os.path.join(here, "rapoo_models.json"),
        os.path.join(os.path.dirname(here), "rapoo_models.json"),
        os.path.join(os.path.dirname(here), "deskbox_widget", "rapoo_models", "models.json"),
        r"C:\PeripheralHub\deskbox_widget\rapoo_models\models.json",
    ]
    data = None
    for p in candidates:
        if p and os.path.isfile(p):
            try:
                with open(p, encoding="utf-8") as f:
                    data = json.load(f)
                break
            except Exception:
                pass
    if not data:
        data = {"models": {}, "pidMap": {}}
    _RAPOO_MODELS = data
    return data


def get_model_info(model):
    return load_rapoo_models().get("models", {}).get(model)


def detect_rapoo_mouse():
    """Return metadata for the connected RAPOO mouse, or None.

    Uses the official web-driver PID map.  Each mouse manifest has two PIDs:
    the first is the USB-cable PID and the second is the 2.4G dongle PID.
    If a RAPOO HID device (VID 0x24AE) is connected but its PID is not in the
    model map, returns an 'Unknown_<hexpid>' record so callers never fall back
    to a fake hardcoded model name.
    """
    meta = load_rapoo_models()
    pid_map = meta.get("pidMap", {})
    present = {}
    try:
        for d in hid.enumerate(0x24AE):
            pid = d.get("product_id")
            if pid is None:
                continue
            rec = present.setdefault(pid, {"has_cmd": False, "has_ff": False, "product_string": d.get("product_string") or ""})
            if d.get("usage_page") == 0xFF00 and d.get("usage") == 0x0E:
                rec["has_cmd"] = True
            if d.get("usage_page") == 0xFF00:
                rec["has_ff"] = True
    except Exception:
        return None
    # Only keep PIDs from model map or PIDs that expose vendor-defined FF00 usage
    known = {p: rec for p, rec in present.items() if str(p) in pid_map}
    if not known:
        # Check whether a Rapoo vendor-defined interface is plugged in (not just a keyboard/mouse generic collection)
        # Check whether a Rapoo mouse command interface (usage_page 0xFF00, usage 0x0E) is present.
        # This avoids mistaking a RAPOO keyboard (same VID 0x24AE) for a mouse.
        cand = [p for p, rec in present.items() if rec.get("has_cmd")]
        if cand:
            pid = sorted(cand, key=lambda p: (not present[p].get("has_cmd"), p))[0]
            return {
                "model": f"雷柏鼠标 ({hex(pid).upper().replace('0X', '0x')})",
                "pid": pid,
                "driver": "Unknown",
                "image": "vt3_max_v2.png",
                "wired": False,
                "wireless": True,
                "unknownPid": True,
            }
        return None
    pid = next((p for p, rec in known.items() if rec.get("has_cmd")), next(iter(known)))
    model = pid_map.get(str(pid))
    info = dict(meta.get("models", {}).get(model, {}))
    info["model"] = model
    info["pid"] = pid
    pids = info.get("productId") or []
    if len(pids) >= 2:
        info["wired"] = (pid == pids[0])
        info["wireless"] = (pid == pids[1])
    else:
        # Legacy/single-PID entries are 2.4G dongles unless marked otherwise.
        info["wired"] = False
        info["wireless"] = True
    return info


def read_battery_frame(pid=None, timeout=4.0):
    """Read one status broadcast frame (report 7 on usage 2) without keeping the handle open.

    The receiver broadcasts a status frame about every 3 seconds; only one handle
    can receive it at a time, so the daemon opens this interface briefly.
    """
    if pid is None:
        info = detect_rapoo_mouse()
        if not info:
            return None
        pid = info.get("pid")
    dv = None
    try:
        for d in hid.enumerate(0x24AE, pid):
            if d.get("usage_page") == 0xFF00 and d.get("usage") == 2:
                dv = hid.device()
                dv.open_path(d["path"])
                dv.set_nonblocking(1)
                break
        if not dv:
            return None
        # Drain stale queued frames first.
        for _ in range(12):
            if not dv.read(64):
                break
        deadline = time.time() + timeout
        while time.time() < deadline:
            b = dv.read(64)
            if b and b[0] == 7 and len(b) >= 9:
                p = b[1:]
                bat = p[7] if len(p) > 7 else None
                status = p[6] if len(p) > 6 else 0
                if bat is not None and not (0 <= bat <= 100):
                    bat = None
                if bat is not None:
                    return {
                        "battery": bat,
                        "batStatus": status,
                        "charging": status == 2,
                    }
            # Legacy Rapoo dongles (e.g. VT9 Pro PID 0x185A) broadcast report 0xBB
            # about every 3 seconds: [0xBB, 0xB0, battery, 0x20, 0x03, status, 0x46].
            if b and b[0] == 0xBB and len(b) >= 3:
                bat = b[2]
                if not (0 <= bat <= 100):
                    bat = None
                if bat is not None:
                    return {
                        "battery": bat,
                        "batStatus": b[5] if len(b) > 5 else 0,
                        "charging": False,
                        "legacy": True,
                    }
            time.sleep(0.008)
    except Exception:
        return None
    finally:
        if dv:
            try:
                dv.close()
            except Exception:
                pass
    return None

SLOTS = [1536, 2560, 3584, 4608, 5632, 6656, 7680, 8704]
KEY_OFFSETS = [0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56]

# 回报率字节值 -> Hz
REPORT_RATE_VALUES = [8, 4, 2, 1, 132, 130, 129]
REPORT_RATE_HZ = [125, 250, 500, 1000, 2000, 4000, 8000]
REPORT_RATE_LABEL = dict(zip(REPORT_RATE_VALUES, ["125Hz", "250Hz", "500Hz", "1000Hz", "2000Hz", "4000Hz", "8000Hz"]))

# 按键扫描率值 -> Hz 标签
SCAN_RATE_LABEL = {3: "1000Hz", 4: "2000Hz", 5: "4000Hz", 6: "8000Hz", 1: "125Hz", 2: "250Hz"}

# 性能模式（6 档）
SENSOR_MODES = [
    {"value": 5, "preset": "frenzy", "title": "狂暴竞技模式", "sub": "Corded Gaming", "e1": "≥20K引擎速率", "e2": "疾速扫描至强性能"},
    {"value": 4, "preset": "competitive", "title": "竞技超核模式", "sub": "Corded Gaming", "e1": "≥13KFPS引擎扫描帧速率", "e2": "全速竞技，性能全开"},
    {"value": 3, "preset": "hyperCore", "title": "超核模式", "sub": "Corded Gaming", "e1": "超核电竞，微秒响应", "e2": ""},
    {"value": 2, "preset": "firepower", "title": "火力模式", "sub": "High Performance", "e1": "电竞游戏，轻松拿捏", "e2": ""},
    {"value": 1, "preset": "balanced", "title": "均衡模式", "sub": "Low Power", "e1": "游戏娱乐，开心无虑", "e2": ""},
    {"value": 0, "preset": "office", "title": "办公模式", "sub": "Office", "e1": "日常游戏，兼顾办公", "e2": ""},
]
# 回报率可用的性能模式列表（retail）
REPORT_RATE_MODES = {
    8: [1, 0],
    4: [1, 0],
    2: [2, 1, 0],
    1: [5, 4, 3, 2, 1],
    132: [5, 4, 3, 2],
    130: [5, 4, 3],
    129: [5, 4, 3],
}

# 按键槽位显示（对应官方 layout.keys 及 keyAttr 索引）
# keyOffset 表中的索引: 0左击,1中键,2右击,3DPI+,4DPI-,5前进,6后退,9上滚,10下滚,13 DIY 等
KEY_LABELS = [
    (0, "左击"), (1, "中键"), (2, "右击"), (3, "DPI+"), (4, "DPI-"),
    (5, "前进键"), (6, "后退键"), (7, "滚轮上"), (8, "滚轮下"),
]

# 按键类型与协议编码
# disposeRead(type):
# 0: 键盘 HID 键 (code at byte 6)
# 2: 组合键 (code1, modifyBits, code2)
# 3: 鼠标键 (mask bits byte 6, double click byte 7)
# 4: 多媒体/自定义键 (uint16 BE at 6..7)
# 5: 宏 (macro index at byte 6)
# 8: DPI 功能 (byte 6: 1~6)
# 9: 狙击/火力 (byte 6 type, byte 7 fireType)
# 11/12: 滚轮 (byte2 dir, byte3 type)
# 255: 禁用


class RapooDevice:
    id = "rapoo_vt3_max_v2"

    def __init__(self, pid=None):
        self.lock = threading.RLock()
        self.h_cmd = None      # FF00 usage 0x0E (out 33, in 33)
        self.h_feat = None     # FF00 usage 0x0F (feature 33)
        self.h_state = None    # FF00 usage 2 (实时状态上报 input report 7)
        self.conn_type = 0xA5
        self.cur_cfg = 0
        self.battery = None
        self.charging = False
        self._cache_fw = None
        self._cache_names = None
        self.pid = pid
        self.model = "VT3 MAX V2"
        self.model_info = None
        if self.pid is None:
            info = detect_rapoo_mouse()
            if info:
                self.pid = info.get("pid")
                self.model = info.get("model") or self.model
                self.model_info = info
        if self.model_info is None and self.model:
            self.model_info = get_model_info(self.model)
        if self.model_info and self.model_info.get("wired"):
            self.conn_type = 0xFF
        self._open()

    def _open(self):
        with self.lock:
            if self.h_cmd:
                return
            if self.pid is None:
                info = detect_rapoo_mouse()
                if info:
                    self.pid = info.get("pid")
                    self.model = info.get("model") or self.model
                    self.model_info = info
                    if info.get("wired"):
                        self.conn_type = 0xFF
            pid = self.pid if self.pid is not None else 0x1B06
            infos = hid.enumerate(0x24AE, pid)
            for d in infos:
                try:
                    if d["usage_page"] == 0xFF00 and d["usage"] == 0x0E and not self.h_cmd:
                        dv = hid.device(); dv.open_path(d["path"]); dv.set_nonblocking(1)
                        self.h_cmd = dv
                    elif d["usage_page"] == 0xFF00 and d["usage"] == 0x0F and not self.h_feat:
                        dv = hid.device(); dv.open_path(d["path"]); dv.set_nonblocking(1)
                        self.h_feat = dv
                    elif d["usage_page"] == 0xFF00 and d["usage"] == 2 and not self.h_state:
                        dv = hid.device(); dv.open_path(d["path"]); dv.set_nonblocking(1)
                        self.h_state = dv
                except Exception:
                    pass

    def _reopen(self):
        with self.lock:
            for dv in (self.h_cmd, self.h_feat, self.h_state):
                try:
                    if dv:
                        dv.close()
                except Exception:
                    pass
            self.h_cmd = self.h_feat = self.h_state = None
            self._open()

    def is_present(self):
        return detect_rapoo_mouse() is not None

    def _drain_state(self):
        """非阻塞读取实时上报帧（report ID 7），更新电量等状态。
        帧格式（不含 report id 字节时）：[0]=协议, [1]=DPI档位, [2:4]=X DPI, [4:6]=Y DPI, [6]=充电状态, [7]=电量%,
        [9]=扫描率, [10]=回报率, [11]=配置档位索引"""
        got = False
        if not self.h_state:
            return False
        for _ in range(8):
            try:
                b = self.h_state.read(64)
            except Exception:
                break
            if not b:
                break
            if b[0] == 7 and len(b) >= 8:
                payload = b[1:]  # hidapi read includes report id at [0]
                got = self._apply_state_frame(payload) or got
        return got

    def _apply_state_frame(self, p):
        try:
            if len(p) < 8:
                return False
            bat = p[7]
            bat_status = p[6]
            if 0 <= bat <= 100:
                self.battery = bat
                # Official: batStatus 1=battery discharging, 2=charging, 3=full
                self.charging = (bat_status == 2)
            if len(p) > 11 and 0 <= p[11] <= 7:
                self.cur_cfg = p[11]
            return True
        except Exception:
            return False

    def _open_state_temp(self):
        """Open the status input interface just for a battery poll; returns True if we opened it."""
        if self.h_state:
            return False
        pid = self.pid if self.pid is not None else 0x1B06
        try:
            for d in hid.enumerate(0x24AE, pid):
                if d.get("usage_page") == 0xFF00 and d.get("usage") == 2:
                    dv = hid.device()
                    dv.open_path(d["path"])
                    dv.set_nonblocking(1)
                    self.h_state = dv
                    return True
        except Exception:
            pass
        return False

    def poll_battery(self):
        """主动触发一次状态上报以刷新电量：发送只读命令让固件推送用户状态帧。"""
        with self.lock:
            self._open()
            temp_state = self._open_state_temp()
            try:
                self._drain_state()
                # 发送只读查询（不修改任何设置），触发实时状态报告
                for target in (2, 0):
                    try:
                        if self.h_state:
                            self.h_state.write(bytes([6, self.conn_type, 163, target, 0]).ljust(19, b"\x00"))
                    except Exception:
                        pass
                    deadline = time.time() + 0.12
                    while time.time() < deadline:
                        if self._drain_state():
                            break
                        time.sleep(0.008)
                if self.battery is None and self.h_feat:
                    # 兜底尝试从 feature report 8 查询
                    pass
                return self.battery
            finally:
                if temp_state and self.h_state:
                    try:
                        self.h_state.close()
                    except Exception:
                        pass
                    self.h_state = None

    def _drain_reply(self):
        """清掉 feature report 中残留的上一包状态，避免读到过期 ACK。"""
        try:
            for _ in range(4):
                r = self.h_feat.get_feature_report(8, 33)
                if not r or r[0] == 0:
                    break
        except Exception:
            pass

    def read_eeprom(self, addr_bytes, length, retries=6, timeout=1.0):
        with self.lock:
            self._open()
            if not self.h_cmd or not self.h_feat:
                raise RuntimeError("鼠标通信接口未连接")
            a = list(addr_bytes)[:4]
            while len(a) < 4:
                a.append(0)
            # Official q8 format: payload=[connType, 0xA4, length, ...addr] with report id 6
            req = bytes([6, self.conn_type, 0xA4, length] + a).ljust(33, b"\x00")
            last_status = None
            for attempt in range(retries):
                self.h_cmd.write(req)
                time.sleep(0.015)
                t_end = time.time() + max(0.2, timeout / max(1, retries))
                while time.time() < t_end:
                    try:
                        r = self.h_feat.get_feature_report(8, 33)
                    except Exception:
                        r = None
                    if r and len(r) >= 4 and r[0] != 0:
                        last_status = r[0]
                        if r[0] == 1:
                            return list(r[4:4 + length])
                        if r[0] == 2:
                            break  # busy -> resend request
                    time.sleep(0.012)
                time.sleep(0.025)
            raise RuntimeError(f"读取寄存器失败 (status={last_status})")

    def write_eeprom(self, addr_bytes, data):
        with self.lock:
            self._open()
            if not self.h_cmd or not self.h_feat:
                raise RuntimeError("鼠标通信接口未连接")
            a = list(addr_bytes)[:4]
            while len(a) < 4:
                a.append(0)
            d = list(data)
            if len(d) < 4:
                d = d + [0] * (4 - len(d))
            req = bytes([6, self.conn_type, 0xA5, len(data)] + a + d).ljust(33, b"\x00")
            deadline = time.time() + 1.6
            last = None
            attempt = 0
            while time.time() < deadline:
                self.h_cmd.write(req)
                time.sleep(0.06 if attempt == 0 else 0.04)
                for _ in range(10):
                    try:
                        r = self.h_feat.get_feature_report(8, 33)
                    except Exception:
                        r = None
                    if r and len(r) >= 1 and r[0] != 0:
                        last = r[0]
                        if r[0] == 1:
                            return True
                        if r[0] == 2:
                            break  # busy -> 重发
                    self._drain_state()
                    time.sleep(0.035)
                    if time.time() > deadline:
                        break
                attempt += 1
                time.sleep(0.04)
            raise RuntimeError(f"写入寄存器未确认 (status={last})")

    def slot_addr(self, slot_idx, offset):
        base = SLOTS[slot_idx % len(SLOTS)]
        a = base + offset
        return [a & 0xFF, (a >> 8) & 0xFF, (a >> 16) & 0xFF, (a >> 24) & 0xFF]

    def get_firmware(self):
        with self.lock:
            self._open()
            out = {}
            for target, key in ((0, "usb"), (1, "master")):
                try:
                    payload = bytes([6, self.conn_type, 163, target, 0]).ljust(33, b"\x00")
                    self.h_cmd.write(payload)
                    time.sleep(0.05)
                    r = self.h_feat.get_feature_report(8, 33)
                    if r and len(r) >= 10 and r[0] == 1:
                        # version uint32 little-endian at offset 1..4 -> bytes r[1..4], chipId r[7]
                        vbytes = r[1:5]
                        version = "".join(str(x) for x in vbytes if x != 0) or "0"
                        # official: uint32 at offset1 -> e.g. [0x13,0x74]? earlier r=[1,19,0,0,0,6,75,20,4,1] -> uint32 at1 = 19 -> '19'
                        import struct as _st
                        raw_u32 = _st.unpack("<I", bytes(r[1:5]))[0]
                        out[key] = f"{raw_u32:04d}" if raw_u32 < 10000 else str(raw_u32)
                    else:
                        out[key] = "-"
                except Exception:
                    out[key] = "-"
            # state drain to capture battery
            self.poll_battery()
            return out

    def probe(self):
        """快速探测鼠标本体是否响应（避免休眠时逐项超时）。"""
        try:
            r = self.read_eeprom([12, 1, 0, 0], 1, retries=2, timeout=0.35)
            return r is not None and len(r) >= 1
        except Exception:
            return False

    def get_all(self, full=True):
        """full=True: 首次完整读取（含固件与8槽位名）；full=False: 增量读取（复用缓存）。"""
        if not self.probe():
            raise RuntimeError("鼠标未响应：请移动或点击鼠标唤醒后重试")
        if full or self._cache_fw is None:
            fw = self.get_firmware()
            self._cache_fw = fw
        if full or self._cache_names is None:
            names = []
            for i in range(8):
                try:
                    raw = self.read_eeprom(self.slot_addr(i, 1004), 16)
                    name_bytes = bytearray()
                    for b in raw[:16]:
                        if b in (0, 255):
                            break
                        name_bytes.append(b)
                    names.append(self._decode_name(list(name_bytes)))
                except Exception:
                    names.append("")
            self._cache_names = names
        cfg_idx = self.cur_cfg
        try:
            r = self.read_eeprom([12, 1, 0, 0], 1)
            if r and len(r) >= 1 and r[0] <= 7:
                cfg_idx = r[0]
                self.cur_cfg = cfg_idx
        except Exception:
            pass

        names = self._cache_names
        fw = self._cache_fw

        try:
            xs_raw = self.read_eeprom(self.slot_addr(cfg_idx, 648), 14)
            xs = [int(xs_raw[i] | (xs_raw[i + 1] << 8)) for i in range(0, 14, 2)]
        except Exception:
            xs = [400, 800, 1200, 1600, 3200, 6400, 40000]
        try:
            ys_raw = self.read_eeprom(self.slot_addr(cfg_idx, 712), 14)
            ys = [int(ys_raw[i] | (ys_raw[i + 1] << 8)) for i in range(0, 14, 2)]
        except Exception:
            ys = list(xs)
        try:
            enable_idx = self.read_eeprom(self.slot_addr(cfg_idx, 662), 1)[0]
        except Exception:
            enable_idx = 6
        try:
            cur_gear = self.read_eeprom(self.slot_addr(cfg_idx, 664), 1)[0]
        except Exception:
            cur_gear = 0

        gears = []
        for g in range(7):
            gears.append({
                "index": g, "x": xs[g] if g < len(xs) else 0, "y": ys[g] if g < len(ys) else 0,
                "independentXY": (xs[g] if g < len(xs) else 0) != (ys[g] if g < len(ys) else 0),
                "enable": g <= enable_idx,
            })

        perf = self.get_all_perf_small(cfg_idx)
        try:
            perf["rfPacketType"] = self.read_eeprom([96, 0, 0, 0], 1)[0]
        except Exception:
            perf["rfPacketType"] = 0

        rr = perf.get("reportRate", 132)
        try:
            slot_idx = REPORT_RATE_VALUES.index(rr)
        except ValueError:
            slot_idx = 0
        slist = perf.get("sensorModeList", [0, 0, 1, 2, 2, 3, 3])
        cur_mode = slist[slot_idx] if slot_idx < len(slist) else 0
        perf["sensorMode"] = cur_mode

        raw_keys = []
        for off in (0, 16, 32, 48):
            try:
                raw_keys.extend(self.read_eeprom(self.slot_addr(cfg_idx, off), 16))
            except Exception:
                raw_keys.extend([0] * 16)
        keys = []
        for idx in range(14):
            pos = idx * 4
            chunk = raw_keys[pos:pos + 4]
            keys.append({"index": idx, "raw": chunk, **self._decode_key(chunk)})

        win_pointer_speed, win_wheel_speed, win_wheel_mode = self._get_windows_mouse()
        bat = self.poll_battery()

        rr_list = [{"value": rv, "hz": hz, "label": lbl, "modes": REPORT_RATE_MODES[rv]}
                   for rv, hz, lbl in zip(REPORT_RATE_VALUES, REPORT_RATE_HZ, REPORT_RATE_LABEL.values())]
        key_labels = [
            {"index": 0, "label": "左键"}, {"index": 1, "label": "中键"}, {"index": 2, "label": "右键"},
            {"index": 3, "label": "DPI+"}, {"index": 4, "label": "DPI-"}, {"index": 5, "label": "后退"},
            {"index": 6, "label": "前进"}, {"index": 7, "label": "滚轮上"}, {"index": 8, "label": "滚轮下"},
            {"index": 9, "label": "侧滚上"}, {"index": 10, "label": "侧滚下"}, {"index": 11, "label": "自定义 11"},
            {"index": 12, "label": "自定义 12"}, {"index": 13, "label": "DIY 键"},
        ]

        return {
            "id": self.id, "present": True, "brand": "RAPOO", "model": self.model,
            "image": (self.model_info or {}).get("image", "vt3_max_v2.png"),
            "wired": self.conn_type == 0xFF,
            "connType": "USB 有线" if self.conn_type == 0xFF else "无线 2.4G",
            "battery": bat if bat is not None else 100, "charging": self.charging,
            "firmwareUsb": fw.get("usb", ""), "firmwareMaster": fw.get("master", ""),
            "sensor": "PAW3955U", "dpiMax": 45000,
            "configs": [{"index": i, "name": names[i] or f"配置 {i+1}", "exists": bool(names[i])} for i in range(8)],
            "allConfigNames": names, "currentConfig": cfg_idx,
            "gears": gears, "currentGear": cur_gear if cur_gear < 7 else 0,
            "perf": perf, "reportRateOptions": rr_list,
            "scanRateOptions": [{"value": k, "label": v} for k, v in SCAN_RATE_LABEL.items() if k in (3, 4, 5, 6)],
            "sensorModes": SENSOR_MODES, "sensorMode": cur_mode,
            "keys": keys, "keyLabels": key_labels,
            "windows": {"pointerSpeed": win_pointer_speed, "wheelSpeed": win_wheel_speed, "wheelMode": win_wheel_mode},
        }

    def _decode_name(self, hex_bytes):
        if not hex_bytes:
            return ""
        b = bytes(hex_bytes)
        # Official driver stores Chinese config names as UTF-8; fall back to GBK for legacy firmware.
        for enc in ("utf-8", "gbk", "latin1"):
            try:
                s = b.decode(enc).strip()
                if s and all(ch.isprintable() for ch in s):
                    return s
            except Exception:
                pass
        return ""

    def _encode_name(self, name):
        b = name.encode("utf-8", errors="ignore")[:15]
        raw = list(b) + [0]
        return raw

    def get_keys(self, cfg_idx):
        offsets = KEY_OFFSETS
        raw = []
        for off in range(0, 56, 16):
            raw.extend(self.read_eeprom(self.slot_addr(cfg_idx, offsets[0] + off), min(16, 56 - off)))
        out = []
        for idx in range(14):
            pos = idx * 4
            chunk = raw[pos:pos + 4] if pos + 4 <= len(raw) else [0, 0, 0, 0]
            out.append({"index": idx, "raw": chunk, **self._decode_key(chunk)})
        return out

    def _decode_key(self, b):
        t = b[0]
        if t == 0:
            return {"type": 0, "kindLabel": "键盘按键", "code": b[2], "label": self._hid_key_name(b[2])}
        if t == 1:
            return {"type": 1, "kindLabel": "默认/系统", "label": "默认"}
        if t == 2:
            mod = b[2]
            codes = []
            if b[1]: codes.append(b[1])
            if b[3]: codes.append(b[3])
            mod_names = []
            for bit, name in enumerate(["Ctrl", "Shift", "Alt", "Win", "R-Ctrl", "R-Shift", "R-Alt", "R-Win"]):
                if mod & (1 << bit):
                    mod_names.append(name)
            lbl = "+".join(mod_names + [self._hid_key_name(c) for c in codes]) if (mod_names or codes) else "组合键"
            return {"type": 2, "kindLabel": "组合键", "mods": mod_names, "codes": codes, "label": lbl}
        if t == 3:
            mask = b[2]
            names = []
            for bit, nm in enumerate(["左键", "右键", "中键", "前进", "后退"]):
                if mask & (1 << bit):
                    names.append(nm)
            if b[1]:
                names = [nm + "(双击)" for nm in names] if names else ["双击"]
            return {"type": 3, "kindLabel": "鼠标功能", "mouseMask": mask, "doubleClick": bool(b[1]), "label": "+".join(names) or "鼠标键"}
        if t == 4:
            code = (b[2] << 8) | b[3]
            return {"type": 4, "kindLabel": "多媒体", "code": code, "label": self._consumer_name(code)}
        if t == 5:
            return {"type": 5, "kindLabel": "宏", "macroIndex": b[2], "label": f"宏 #{b[2]}"}
        if t == 8:
            dmap = {1: "DPI+", 2: "DPI-", 3: "DPI 循环", 4: "切换档位", 5: "DPI 循环+", 6: "DPI 循环-"}
            return {"type": 8, "kindLabel": "DPI 功能", "dpiType": b[2], "label": dmap.get(b[2], f"DPI 功能 {b[2]}")}
        if t == 9:
            return {"type": 9, "kindLabel": "狙击/火力", "fireType": b[2], "label": "狙击键" if b[1] else "火力键"}
        if t in (11, 12):
            return {"type": t, "kindLabel": "滚轮", "label": "滚轮向上" if b[2] == 0 else "滚轮向下"}
        if t == 255 or t == 13:
            return {"type": t, "kindLabel": "禁用", "label": "禁用按键"}
        return {"type": t, "kindLabel": "特殊", "rawCode": b[2], "label": f"功能 ({t})"}

    def _encode_key(self, spec):
        t = int(spec.get("type", 255))
        if t == 0:
            return [0, 0, int(spec.get("code", 0)) & 0xFF, 0]
        if t == 2:
            mods = int(spec.get("modBits", 0)) & 0xFF
            codes = [int(c) & 0xFF for c in spec.get("codes", [])[:2]]
            c1 = codes[0] if codes else 0
            c2 = codes[1] if len(codes) > 1 else 0
            # H7/N7: code1 at byte1, modifyBits at byte2, code2 at byte3
            return [2, c1, mods, c2]
        if t == 3:
            return [3, 1 if spec.get("doubleClick") else 0, int(spec.get("mouseMask", 0)) & 0x1F, 0]
        if t == 4:
            code = int(spec.get("code", 0)) & 0xFFFF
            return [4, 0, (code >> 8) & 0xFF, code & 0xFF]
        if t == 5:
            return [5, 0, int(spec.get("macroIndex", 0)) & 0xFF, 0]
        if t == 8:
            return [8, 0, int(spec.get("dpiType", 1)) & 0xFF, 0]
        if t == 9:
            return [9, 1 if spec.get("sniper") else 0, int(spec.get("fireType", 1)), 0]
        if t in (11, 12):
            return [t, 0, int(spec.get("direction", 0)) & 0xFF, int(spec.get("wheelType", 0))]
        return [255, 255, 255, 255]

    def set_key(self, index, spec):
        if not (0 <= int(index) < 15):
            raise ValueError("按键索引超出范围")
        cfg = int(spec.get("configIndex", self.cur_cfg))
        addr = self.slot_addr(cfg, KEY_OFFSETS[int(index)])
        data = self._encode_key(spec)
        self.write_eeprom(addr, data)
        time.sleep(0.05)
        return True

    def set_dpi_gear(self, gear_index, x, y=None):
        cfg = self.cur_cfg
        x = max(50, min(45000, int(x)))
        y = x if y is None else max(50, min(45000, int(y)))
        self.write_eeprom(self.slot_addr(cfg, 648 + gear_index * 2), [x & 0xFF, (x >> 8) & 0xFF])
        self.write_eeprom(self.slot_addr(cfg, 712 + gear_index * 2), [y & 0xFF, (y >> 8) & 0xFF])
        return True

    def set_dpi_state(self, current_gear=None, enable_gears=None):
        cfg = self.cur_cfg
        if enable_gears is not None:
            # enable_gears: list of bools length 7
            cnt = sum(1 for b in enable_gears if b)
            if cnt < 1:
                cnt = 1
            self.write_eeprom(self.slot_addr(cfg, 662), [cnt - 1])
        if current_gear is not None:
            self.write_eeprom(self.slot_addr(cfg, 664), [max(0, min(6, int(current_gear)))])
        return True

    def set_perf(self, patch):
        cfg = self.cur_cfg
        cur = self.get_all_perf_small(cfg)
        merged = {**cur, **patch}

        # RF 协议（全局地址）
        if "rfPacketType" in patch:
            self.write_eeprom([96, 0, 0, 0], [int(patch["rfPacketType"]) & 0xFF])

        # 逐字段写入（与官方 setAllPerfCfg 一致，避免整块覆盖误伤保留字节）
        if "reportRate" in patch:
            self.write_eeprom(self.slot_addr(cfg, 640), [int(patch["reportRate"]) & 0xFF])
        if "keyScanRate" in patch:
            self.write_eeprom(self.slot_addr(cfg, 641), [int(patch["keyScanRate"]) & 0xFF])
        if "silentHeight" in patch:
            self.write_eeprom(self.slot_addr(cfg, 644), [int(patch["silentHeight"]) & 0xFF])
        if "motionSync" in patch:
            self.write_eeprom(self.slot_addr(cfg, 645), [int(patch["motionSync"]) & 0xFF])
        if "keyDebounce" in patch:
            self.write_eeprom(self.slot_addr(cfg, 704), [max(0, min(255, int(patch["keyDebounce"])))])
        if "keyReleaseDebounce" in patch:
            self.write_eeprom(self.slot_addr(cfg, 705), [max(0, min(255, int(patch["keyReleaseDebounce"])))])
        if "sleepTime" in patch:
            self.write_eeprom(self.slot_addr(cfg, 706), [max(0, min(255, int(patch["sleepTime"])))])
        if "linearCorrection" in patch or "rippleCorrection" in patch:
            corr = (1 if merged.get("linearCorrection") else 0) | ((2 if merged.get("rippleCorrection") else 0))
            self.write_eeprom(self.slot_addr(cfg, 707), [corr & 0xFF])
        if "sensorAngle" in patch:
            self.write_eeprom(self.slot_addr(cfg, 708), [int(patch["sensorAngle"]) & 0xFF])
        if "glassTracking" in patch:
            self.write_eeprom(self.slot_addr(cfg, 709), [1 if patch["glassTracking"] else 0])
        if "rfBoost" in patch:
            self.write_eeprom(self.slot_addr(cfg, 728), [1 if patch["rfBoost"] else 0])
        if "lowBatteryLight" in patch:
            self.write_eeprom(self.slot_addr(cfg, 729), [1 if patch["lowBatteryLight"] else 0])
        if "dcSwitch" in patch:
            self.write_eeprom(self.slot_addr(cfg, 730), [int(patch["dcSwitch"]) & 0xFF])

        # 每档回报率对应的性能模式（单字节写当前槽）
        if "sensorMode" in patch or "reportRate" in patch:
            rr = merged["reportRate"]
            try:
                s_idx = REPORT_RATE_VALUES.index(rr)
            except ValueError:
                s_idx = 0
            if "sensorMode" in patch:
                self.write_eeprom(self.slot_addr(cfg, 732 + s_idx), [int(patch["sensorMode"]) & 0xFF])
        return True

    def get_quick_summary(self, read_battery=False):
        """极速读取卡片核心参数（DPI / 回报率 / 配置名称），单次约 0.2s。
        合并地址段减少 HID 往返次数：
          [cfg, 640..665] 一次读回 reportRate(640)、currentGear(664)
          [cfg, 648..661] 读回当前档 X DPI
          [cfg, 1004..1019] 读回当前配置名称（槽位未变时缓存）
        """
        cfg_raw = self.read_eeprom([12, 1, 0, 0], 1, retries=2, timeout=0.5)
        cfg_idx = cfg_raw[0] if cfg_raw and 0 <= cfg_raw[0] <= 7 else 0
        perf_chunk = self.read_eeprom(self.slot_addr(cfg_idx, 640), 26, retries=3, timeout=0.8)
        rr_val = perf_chunk[0]
        hz_map = {8: 125, 4: 250, 2: 500, 1: 1000, 132: 2000, 130: 4000, 129: 8000}
        rr_hz = hz_map.get(rr_val, rr_val)
        gear_idx = perf_chunk[24] if len(perf_chunk) > 24 else 0
        if not (0 <= gear_idx < 7):
            gear_idx = 0
        xs_raw = self.read_eeprom(self.slot_addr(cfg_idx, 648), 14, retries=3, timeout=0.8)
        dpi_x = xs_raw[gear_idx * 2] | (xs_raw[gear_idx * 2 + 1] << 8) if len(xs_raw) >= gear_idx * 2 + 2 else 0

        # 配置名每次重读（0.07s），防止切换槽位或官方重命名后显示旧名称
        name = ""
        try:
            nb = self.read_eeprom(self.slot_addr(cfg_idx, 1004), 16, retries=3, timeout=0.6)
            raw_name = bytes(b for b in nb[:15] if b not in (0, 255)).decode("utf-8", errors="ignore")
            name = ''.join(ch for ch in raw_name if ch.isprintable()).strip()
        except Exception:
            name = ""
        if not name or len(name) > 20:
            name = "出厂配置" if cfg_idx == 0 else f"配置{cfg_idx + 1}"

        if read_battery or self.battery is None:
            self.poll_battery()

        return {
            "battery": self.battery,
            # Official: batStatus=1 battery power, 2 charging, 3 full
            "charging": bool(self.charging),
            "model": self.model,
            "image": (self.model_info or {}).get("image", "vt3_max_v2.png"),
            "wired": self.conn_type == 0xFF,
            "connType": "USB 有线" if self.conn_type == 0xFF else "无线 2.4G",
            "dpi": dpi_x,
            "dpiGearIndex": gear_idx,
            "reportRate": rr_val,
            "reportRateHz": rr_hz,
            "rateLabel": f"{rr_hz}Hz",
            "rateShort": f"{rr_hz // 1000}KHz" if rr_hz >= 1000 and rr_hz % 1000 == 0 else f"{rr_hz}Hz",
            "configIndex": cfg_idx,
            "configName": name,
        }

    def get_all_perf_small(self, cfg):
        raw1 = self.read_eeprom(self.slot_addr(cfg, 640), 8)
        raw2 = self.read_eeprom(self.slot_addr(cfg, 704), 6)
        raw3 = self.read_eeprom(self.slot_addr(cfg, 728), 4)
        sl = self.read_eeprom(self.slot_addr(cfg, 732), 7)[:7]
        ang = raw2[4] - 256 if raw2[4] > 127 else raw2[4]
        return {
            "reportRate": raw1[0], "keyScanRate": raw1[1], "silentHeight": raw1[4], "motionSync": raw1[5],
            "keyDebounce": raw2[0], "keyReleaseDebounce": raw2[1], "sleepTime": raw2[2],
            "linearCorrection": raw2[3] & 1, "rippleCorrection": (raw2[3] >> 1) & 1,
            "sensorAngle": ang, "glassTracking": raw2[5],
            "rfBoost": raw3[0], "lowBatteryLight": raw3[1], "dcSwitch": raw3[2],
            "sensorModeList": sl,
        }

    def set_config(self, action, index=None, name=None):
        cfg = self.cur_cfg
        if action == "select" and index is not None:
            self.write_eeprom([12, 1, 0, 0], [int(index) & 0xFF, int(index) & 0xFF])
            self.cur_cfg = int(index)
        elif action == "rename" and index is not None and name is not None:
            # write 16 bytes null-padded UTF-8 string (official writes via CONFIG_NAME 16 bytes)
            b = name.encode("utf-8", errors="ignore")[:15]
            arr = list(b) + [0] * (16 - len(b))
            self.write_eeprom(self.slot_addr(int(index), 1004), arr)
            self._cache_names = None
            time.sleep(0.12)
        return True

    def _get_windows_mouse(self):
        import ctypes
        # SystemParametersInfo SPI_GETMOUSESPEED = 0x0070, SPI_GETWHEELSCROLLLINES = 0x0068
        speed = ctypes.c_int(10)
        ctypes.windll.user32.SystemParametersInfoW(0x0070, 0, ctypes.byref(speed), 0)
        wheel = ctypes.c_int(3)
        ctypes.windll.user32.SystemParametersInfoW(0x0068, 0, ctypes.byref(wheel), 0)
        return speed.value, wheel.value, "line"

    def set_windows_mouse(self, pointer_speed=None, wheel_speed=None):
        import ctypes
        ok1 = ok2 = True
        if pointer_speed is not None:
            p = max(1, min(20, int(pointer_speed)))
            ok1 = bool(ctypes.windll.user32.SystemParametersInfoW(0x0071, 0, ctypes.c_void_p(p), 0x01))
        if wheel_speed is not None:
            wv = max(1, min(20, int(wheel_speed)))
            ok2 = bool(ctypes.windll.user32.SystemParametersInfoW(0x0069, 0, ctypes.c_void_p(wv), 0x01))
        return {"ok": ok1 and ok2, "pointerSpeed": ok1, "wheelSpeed": ok2}

    def apply_patch(self, patch):
        out = {}
        if "configIndex" in patch:
            out["config"] = self.set_config("select", int(patch["configIndex"]))
        if "renameConfig" in patch:
            rc = patch["renameConfig"]
            out["rename"] = self.set_config("rename", int(rc["index"]), rc["name"])
        if "dpiGear" in patch:
            g = patch["dpiGear"]
            out["dpiGear"] = self.set_dpi_gear(int(g["index"]), g["x"], g.get("y"))
        if "dpiState" in patch:
            s = patch["dpiState"]
            out["dpiState"] = self.set_dpi_state(s.get("currentGear"), s.get("enableGears"))
        if "perf" in patch:
            out["perf"] = self.set_perf(patch["perf"])
        if "key" in patch:
            k = patch["key"]
            out["key"] = self.set_key(int(k["index"]), k)
        if "windows" in patch:
            w = patch["windows"]
            out["windows"] = self.set_windows_mouse(w.get("pointerSpeed"), w.get("wheelSpeed"))
        return {"ok": True, "results": out}

    @staticmethod
    def _hid_key_name(code):
        table = {
            0: "无", 4: "A", 5: "B", 6: "C", 7: "D", 8: "E", 9: "F", 10: "G", 11: "H", 12: "I", 13: "J",
            14: "K", 15: "L", 16: "M", 17: "N", 18: "O", 19: "P", 20: "Q", 21: "R", 22: "S", 23: "T", 24: "U",
            25: "V", 26: "W", 27: "X", 28: "Y", 29: "Z", 30: "1", 31: "2", 32: "3", 33: "4", 34: "5", 35: "6",
            36: "7", 37: "8", 38: "9", 39: "0", 40: "Enter", 41: "Esc", 42: "Backspace", 43: "Tab", 44: "Space",
            45: "-", 46: "=", 47: "[", 48: "]", 49: "\\", 50: "#", 51: ";", 52: "'", 53: "`", 54: ",", 55: ".",
            56: "/", 57: "CapsLock", 58: "F1", 59: "F2", 60: "F3", 61: "F4", 62: "F5", 63: "F6", 64: "F7",
            65: "F8", 66: "F9", 67: "F10", 68: "F11", 69: "F12", 70: "PrintScreen", 71: "ScrollLock", 72: "Pause",
            73: "Insert", 74: "Home", 75: "PageUp", 76: "Delete", 77: "End", 78: "PageDown", 79: "→", 80: "↓",
            81: "←", 82: "↑", 224: "L-Ctrl", 225: "L-Shift", 226: "L-Alt", 227: "L-Win",
            228: "R-Ctrl", 229: "R-Shift", 230: "R-Alt", 231: "R-Win",
        }
        return table.get(int(code), f"HID 0x{int(code):02X}")

    @staticmethod
    def _consumer_name(code):
        m = {0xE9: "音量+", 0xEA: "音量-", 0xE2: "静音", 0xCD: "播放/暂停", 0xB5: "下一曲", 0xB6: "上一曲", 0xB7: "停止"}
        return m.get(int(code), f"多媒体 0x{int(code):04X}")
