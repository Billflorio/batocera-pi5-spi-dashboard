#!/usr/bin/env python3
import array
import fcntl
import glob
import json
import os
import shutil
import socket
import struct
import subprocess
import threading
import time
import urllib.request
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOST = "127.0.0.1"
PORT = 2034

_prev_cpu = None
_muted = False

# Direct XPT2046 SPI touch poller (bypasses stuck GPIO 17 IRQ and never steals HDMI focus!)
SPI_IOC_WR_MODE = 0x40016B01
SPI_IOC_WR_BITS_PER_WORD = 0x40016B03
SPI_IOC_WR_MAX_SPEED_HZ = 0x40046B04
SPI_IOC_MESSAGE_1 = 0x40206B00

_touch_lock = threading.Lock()
_touch_events = []
_touch_seq = 0

# Calibration mapping for 480x320 landscape (rotate 90):
# Batocera 44 (Labwc) rotates clockwise vs Batocera 42 (Sway) counterclockwise (180 deg difference).
_IS_LABWC = os.path.exists("/usr/bin/labwc")
TOUCH_CAL = {
    "swap_xy": True,
    "invert_x": True if _IS_LABWC else False,
    "invert_y": False if _IS_LABWC else True,
    "min_x": 250,
    "max_x": 3850,
    "min_y": 250,
    "max_y": 3850,
}


def _spi_xfer(fd, tx_bytes, speed=500000):
    tx = array.array("B", tx_bytes)
    rx = array.array("B", [0] * len(tx_bytes))
    tr = struct.pack(
        "QQIIHBBBBBB",
        tx.buffer_info()[0], rx.buffer_info()[0], len(tx_bytes), speed, 0, 8, 0, 0, 0, 0, 0
    )
    fcntl.ioctl(fd, SPI_IOC_MESSAGE_1, tr)
    return list(rx)


def _read_ch(fd, cmd):
    r = _spi_xfer(fd, [cmd, 0x00, 0x00])
    return ((r[1] << 8) | r[2]) >> 3


def _map_touch(raw_x, raw_y):
    cal = TOUCH_CAL
    if cal["swap_xy"]:
        raw_x, raw_y = raw_y, raw_x
    nx = (raw_x - cal["min_x"]) / max(1, (cal["max_x"] - cal["min_x"]))
    ny = (raw_y - cal["min_y"]) / max(1, (cal["max_y"] - cal["min_y"]))
    nx = max(0.0, min(1.0, nx))
    ny = max(0.0, min(1.0, ny))
    if cal["invert_x"]:
        nx = 1.0 - nx
    if cal["invert_y"]:
        ny = 1.0 - ny
    return int(round(nx * 479)), int(round(ny * 319))


def _ensure_spidev():
    dev = "spi0.1"
    if os.path.exists("/dev/spidev0.1"):
        return True
    try:
        if os.path.exists(f"/sys/bus/spi/drivers/ads7846/{dev}"):
            with open("/sys/bus/spi/drivers/ads7846/unbind", "w") as f:
                f.write(dev)
        with open(f"/sys/bus/spi/devices/{dev}/driver_override", "w") as f:
            f.write("spidev")
        with open("/sys/bus/spi/drivers/spidev/bind", "w") as f:
            f.write(dev)
        time.sleep(0.15)
        return os.path.exists("/dev/spidev0.1")
    except Exception:
        return False


def _touch_poller_loop():
    global _touch_seq
    for _ in range(15):
        if _ensure_spidev():
            break
        time.sleep(1)
    if not os.path.exists("/dev/spidev0.1"):
        return
    try:
        fd = os.open("/dev/spidev0.1", os.O_RDWR)
        fcntl.ioctl(fd, SPI_IOC_WR_MODE, struct.pack("B", 0))
        fcntl.ioctl(fd, SPI_IOC_WR_BITS_PER_WORD, struct.pack("B", 8))
        fcntl.ioctl(fd, SPI_IOC_WR_MAX_SPEED_HZ, struct.pack("I", 500000))
    except Exception:
        return

    was_down = False
    last_emit = 0.0
    while True:
        try:
            z1 = _read_ch(fd, 0xB0)
            if z1 > 60:
                xs = []
                ys = []
                for _ in range(3):
                    xs.append(_read_ch(fd, 0xD0))
                    ys.append(_read_ch(fd, 0x90))
                xs.sort()
                ys.sort()
                rx, ry = xs[1], ys[1]
                now = time.time()
                if (not was_down) and (now - last_emit > 0.25):
                    sx, sy = _map_touch(rx, ry)
                    with _touch_lock:
                        _touch_seq += 1
                        _touch_events.append({
                            "seq": _touch_seq,
                            "x": sx,
                            "y": sy,
                            "raw_x": rx,
                            "raw_y": ry,
                            "z": z1,
                        })
                        if len(_touch_events) > 20:
                            del _touch_events[:-20]
                    last_emit = now
                was_down = True
            else:
                was_down = False
        except Exception:
            time.sleep(0.5)
        time.sleep(0.04)


def read_file(path, default=""):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read().strip()
    except Exception:
        return default


def get_cpu_pct():
    global _prev_cpu
    try:
        line = read_file("/proc/stat").splitlines()[0]
        parts = [int(x) for x in line.split()[1:]]
        idle = parts[3] + (parts[4] if len(parts) > 4 else 0)
        total = sum(parts)
        if _prev_cpu is None:
            _prev_cpu = (idle, total)
            return 0.0
        prev_idle, prev_total = _prev_cpu
        _prev_cpu = (idle, total)
        dt = total - prev_total
        di = idle - prev_idle
        if dt <= 0:
            return 0.0
        return round(100.0 * (dt - di) / dt, 1)
    except Exception:
        return 0.0


def get_temp_c():
    raw = read_file("/sys/class/thermal/thermal_zone0/temp")
    try:
        return round(int(raw) / 1000.0, 1)
    except Exception:
        return 0.0


def get_cpu_ghz():
    raw = read_file("/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq")
    try:
        return round(int(raw) / 1_000_000.0, 2)
    except Exception:
        return 0.0


def get_mem():
    info = {}
    try:
        for line in read_file("/proc/meminfo").splitlines():
            parts = line.split()
            if len(parts) >= 2:
                info[parts[0].rstrip(":")] = int(parts[1])
        total_mb = info.get("MemTotal", 0) // 1024
        avail_mb = info.get("MemAvailable", info.get("MemFree", 0)) // 1024
        used_mb = max(0, total_mb - avail_mb)
        pct = round(100.0 * used_mb / total_mb, 1) if total_mb else 0.0
        return used_mb, total_mb, pct
    except Exception:
        return 0, 0, 0.0


def get_disk():
    try:
        u = shutil.disk_usage("/userdata")
        free_gb = round(u.free / (1024 ** 3), 1)
        total_gb = round(u.total / (1024 ** 3), 1)
        pct = round(100.0 * u.used / u.total, 1) if u.total else 0.0
        return free_gb, total_gb, pct
    except Exception:
        return 0.0, 0.0, 0.0


def get_fan():
    rpm = None
    for p in glob.glob("/sys/devices/platform/cooling_fan/hwmon/*/fan1_input") + glob.glob("/sys/class/hwmon/hwmon*/fan1_input"):
        val = read_file(p)
        if val.isdigit():
            rpm = int(val)
            break
    state = None
    for p in glob.glob("/sys/class/thermal/cooling_device*/cur_state"):
        ctype = read_file(os.path.join(os.path.dirname(p), "type"))
        if "fan" in ctype.lower():
            val = read_file(p)
            if val.isdigit():
                state = int(val)
                break
    return rpm, state


def get_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "Offline"


def get_uptime():
    try:
        secs = int(float(read_file("/proc/uptime").split()[0]))
        h = secs // 3600
        m = (secs % 3600) // 60
        return f"{h}h {m:02d}m" if h else f"{m}m"
    except Exception:
        return "--"


def get_volume():
    env = os.environ.copy()
    env["XDG_RUNTIME_DIR"] = "/var/run"
    vol = 0
    muted = _muted
    try:
        out = subprocess.check_output(["/usr/bin/batocera-audio", "getSystemVolume"], env=env, timeout=2).decode().strip()
        if out.isdigit():
            vol = int(out)
    except Exception:
        pass
    try:
        sink_out = subprocess.check_output(["pactl", "get-sink-mute", "@DEFAULT_SINK@"], env=env, timeout=2).decode().lower()
        muted = "yes" in sink_out
    except Exception:
        pass
    return vol, muted


def set_volume(arg):
    global _muted
    env = os.environ.copy()
    env["XDG_RUNTIME_DIR"] = "/var/run"
    try:
        subprocess.run(["/usr/bin/batocera-audio", "setSystemVolume", arg], env=env, timeout=3, check=False)
        if arg == "mute-toggle":
            _muted = not _muted
    except Exception:
        pass
    return get_volume()


def take_screenshot():
    env = os.environ.copy()
    env["XDG_RUNTIME_DIR"] = "/var/run"
    # Find Wayland display & Sway socket
    for sock in glob.glob("/var/run/wayland-*") + glob.glob("/run/user/*/wayland-*"):
        if not sock.endswith(".lock"):
            env["WAYLAND_DISPLAY"] = os.path.basename(sock)
            env["XDG_RUNTIME_DIR"] = os.path.dirname(sock)
            break
    for sw in glob.glob("/var/run/sway-ipc.*.sock") + glob.glob("/run/user/*/sway-ipc.*.sock"):
        env["SWAYSOCK"] = sw
        break
    os.makedirs("/userdata/screenshots", exist_ok=True)
    fname = f"/userdata/screenshots/screenshot-{datetime.now().strftime('%Y.%m.%d-%Hh%M.%S')}.png"
    try:
        res = subprocess.run(["/usr/bin/batocera-screenshot", fname], env=env, timeout=5, capture_output=True)
        return res.returncode == 0, os.path.basename(fname)
    except Exception as e:
        return False, str(e)


def get_running_game():
    try:
        with urllib.request.urlopen("http://127.0.0.1:1234/runningGame", timeout=2) as r:
            raw = r.read().decode("utf-8").strip()
            if not raw or raw == "null" or raw == "{}":
                return None
            data = json.loads(raw)
            if not isinstance(data, dict) or not data.get("name"):
                return None
            for k in ["image", "marquee", "thumbnail", "fanart", "boxart", "wheel", "mix", "titleshot"]:
                if k in data and isinstance(data[k], str) and data[k].startswith("/"):
                    data[k] = "http://127.0.0.1:1234" + data[k]
            sys_name = data.get("systemName")
            if sys_name:
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:1234/systems/{sys_name}", timeout=2) as sr:
                        sdata = json.loads(sr.read().decode("utf-8"))
                        if sdata.get("fullname"):
                            data["systemFullname"] = sdata["fullname"]
                        if sdata.get("logo") and isinstance(sdata["logo"], str) and sdata["logo"].startswith("/"):
                            data["systemLogo"] = "http://127.0.0.1:1234" + sdata["logo"]
                except Exception:
                    pass
            return data
    except Exception:
        return None


def exit_running_game():
    try:
        res = subprocess.run(
            ["/usr/bin/batocera-es-swissknife", "--emukill"],
            timeout=5, capture_output=True, text=True
        )
        return res.returncode in (0, 20, 21, 22), res.returncode
    except Exception as e:
        return False, str(e)


class DashboardHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send_json(self, code, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()

    def do_GET(self):
        if self.path == "/stats":
            used_mb, total_mb, ram_pct = get_mem()
            free_gb, total_gb, disk_pct = get_disk()
            fan_rpm, fan_state = get_fan()
            vol, muted = get_volume()
            self._send_json(200, {
                "temp_c": get_temp_c(),
                "cpu_pct": get_cpu_pct(),
                "cpu_ghz": get_cpu_ghz(),
                "ram_used_mb": used_mb,
                "ram_total_mb": total_mb,
                "ram_pct": ram_pct,
                "disk_free_gb": free_gb,
                "disk_total_gb": total_gb,
                "disk_pct": disk_pct,
                "fan_rpm": fan_rpm,
                "fan_state": fan_state,
                "ip": get_ip(),
                "uptime": get_uptime(),
                "volume": vol,
                "muted": muted,
                "time": datetime.now().strftime("%H:%M"),
            })
        elif self.path == "/running_game":
            self._send_json(200, {"game": get_running_game()})
        elif self.path.startswith("/touch"):
            since = 0
            if "since=" in self.path:
                try:
                    since = int(self.path.split("since=")[1].split("&")[0])
                except Exception:
                    since = 0
            with _touch_lock:
                evs = [e for e in _touch_events if e["seq"] > since]
                seq = _touch_seq
            self._send_json(200, {"seq": seq, "events": evs})
        else:
            self._send_json(404, {"error": "not found"})

    def do_POST(self):
        if self.path == "/action/vol_up":
            vol, muted = set_volume("+5")
            self._send_json(200, {"volume": vol, "muted": muted})
        elif self.path == "/action/vol_down":
            vol, muted = set_volume("-5")
            self._send_json(200, {"volume": vol, "muted": muted})
        elif self.path == "/action/mute":
            vol, muted = set_volume("mute-toggle")
            self._send_json(200, {"volume": vol, "muted": muted})
        elif self.path == "/action/screenshot":
            ok, info = take_screenshot()
            self._send_json(200, {"ok": ok, "file": info})
        elif self.path == "/action/exit_game":
            ok, code = exit_running_game()
            self._send_json(200, {"ok": ok, "code": code})
        else:
            self._send_json(404, {"error": "not found"})


def _fix_spi_refresh_rate():
    # ili9486 DRM reports 7 mHz refresh to wlroots (throttling WebKit repaints).
    # Supports both Batocera 42 (Sway) and Batocera 44+ (Labwc / wlr-randr).
    for _ in range(30):
        # 1) Batocera 44+ (Labwc via wlr-randr)
        if os.path.exists("/usr/bin/wlr-randr"):
            w_socks = [s for s in (glob.glob("/var/run/wayland-*") + glob.glob("/run/user/*/wayland-*")) if not s.endswith(".lock")]
            if w_socks:
                env = os.environ.copy()
                env["WAYLAND_DISPLAY"] = os.path.basename(w_socks[0])
                env["XDG_RUNTIME_DIR"] = os.path.dirname(w_socks[0])
                try:
                    out = subprocess.check_output(["wlr-randr"], env=env, timeout=2).decode()
                    if "SPI-1" in out:
                        subprocess.run(
                            [
                                "wlr-randr",
                                "--output", "HDMI-A-1", "--on", "--pos", "0,0",
                                "--output", "SPI-1", "--on", "--custom-mode", "320x480@15Hz", "--transform", "90", "--pos", "1920,0",
                            ],
                            env=env, timeout=2, check=False,
                        )
                        return
                except Exception:
                    pass
        # 2) Batocera 42 (Sway via swaymsg)
        socks = glob.glob("/var/run/sway-ipc.*.sock") + glob.glob("/run/user/*/sway-ipc.*.sock")
        if socks:
            env = os.environ.copy()
            env["SWAYSOCK"] = socks[0]
            try:
                out = subprocess.check_output(["swaymsg", "-t", "get_outputs"], env=env, timeout=2).decode()
                outputs = json.loads(out)
                names = [o.get("name") for o in outputs]
                if "SPI-1" in names and "HDMI-A-1" in names:
                    spi_first = names.index("SPI-1") < names.index("HDMI-A-1")
                    spi_refresh = next((o.get("current_mode", {}).get("refresh") for o in outputs if o.get("name") == "SPI-1"), None)
                    hdmi_w = 1920
                    for o in outputs:
                        if o.get("name") == "HDMI-A-1" and isinstance(o.get("rect"), dict):
                            hdmi_w = int(o["rect"].get("width") or 1920)
                    if spi_first or spi_refresh == 7:
                        if spi_first:
                            subprocess.run(["swaymsg", "output", "SPI-1", "disable"], env=env, timeout=2, check=False)
                            time.sleep(0.5)
                            subprocess.run(["swaymsg", "output", "SPI-1", "enable"], env=env, timeout=2, check=False)
                        subprocess.run(["swaymsg", "--", "output", "SPI-1", "mode", "--custom", "320x480@15Hz"], env=env, timeout=2, check=False)
                        subprocess.run(["swaymsg", "output", "SPI-1", "transform", "90"], env=env, timeout=2, check=False)
                        subprocess.run(["swaymsg", "output", "HDMI-A-1", "pos", "0", "0"], env=env, timeout=2, check=False)
                        subprocess.run(["swaymsg", "output", "SPI-1", "pos", str(hdmi_w), "0"], env=env, timeout=2, check=False)
                        subprocess.run(["swaymsg", "focus", "output", "HDMI-A-1"], env=env, timeout=2, check=False)
                    return
            except Exception:
                pass
        time.sleep(2)


if __name__ == "__main__":
    get_cpu_pct()
    time.sleep(0.1)
    threading.Thread(target=_touch_poller_loop, daemon=True).start()
    threading.Thread(target=_fix_spi_refresh_rate, daemon=True).start()
    server = ThreadingHTTPServer((HOST, PORT), DashboardHandler)
    server.serve_forever()
