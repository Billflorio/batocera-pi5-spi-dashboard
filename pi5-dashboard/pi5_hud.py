#!/usr/bin/env python3
"""Native 480x320 Pygame+Pillow Touch HUD for Batocera 44+ (Labwc) on Raspberry Pi 5 SPI-1."""
import io
import json
import os
import time
import urllib.request
from PIL import Image, ImageDraw, ImageFont

# Must be set before importing pygame so Labwc moves this window straight onto SPI-1
os.environ["SDL_VIDEODRIVER"] = "wayland"
os.environ["SDL_VIDEO_WAYLAND_WMCLASS"] = "batocera-backglass-window"
os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"

import pygame

W, H = 480, 320
API_BASE = "http://127.0.0.1:2034"
VIEWS = ["art", "stats", "info"]
VIEW_LABELS = {"art": "ART", "stats": "STATS", "info": "INFO"}

FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def load_font(size, bold=False):
    path = FONT_BOLD if bold else FONT_REG
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()


F10B = load_font(10, True)
F11 = load_font(11, False)
F11B = load_font(11, True)
F12 = load_font(12, False)
F12B = load_font(12, True)
F14B = load_font(14, True)
F15B = load_font(15, True)
F17B = load_font(17, True)
F18B = load_font(18, True)
F26B = load_font(26, True)


def api_get(path, timeout=1.5):
    try:
        with urllib.request.urlopen(API_BASE + path, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:
        return None


def api_post(path, timeout=3.0):
    try:
        req = urllib.request.Request(API_BASE + path, method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:
        return None


def fetch_image(url, max_w, max_h):
    if not url:
        return None
    try:
        with urllib.request.urlopen(url, timeout=2.5) as r:
            raw = r.read()
        im = Image.open(io.BytesIO(raw)).convert("RGBA")
        im.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)
        return im
    except Exception:
        return None


def trunc(draw, text, font, max_w):
    if not text:
        return ""
    if draw.textlength(text, font=font) <= max_w:
        return text
    while len(text) > 1 and draw.textlength(text + "...", font=font) > max_w:
        text = text[:-1]
    return text + "..."


def wrap_text(draw, text, font, max_w, max_lines=6):
    if not text:
        return []
    words = text.replace("\r", " ").replace("\n", " ").split()
    lines = []
    cur = ""
    for w in words:
        cand = (cur + " " + w).strip()
        if draw.textlength(cand, font=font) <= max_w:
            cur = cand
        else:
            if cur:
                lines.append(cur)
            cur = w
            if len(lines) >= max_lines - 1:
                break
    if cur and len(lines) < max_lines:
        lines.append(trunc(draw, cur, font, max_w))
    return lines


def temp_colors(t):
    if t >= 72:
        return (255, 107, 107), (51, 17, 17), (110, 32, 32)
    if t >= 60:
        return (255, 203, 87), (45, 35, 11), (102, 77, 20)
    return (92, 230, 150), (16, 41, 28), (33, 87, 59)


# Bottom 6 button rectangles: (id, icon, label, x1, y1, x2, y2, fill, border)
BUTTONS = [
    ("voldown", "-",  "VOL",   6, 267,  80, 315, (25, 34, 52), (45, 59, 87)),
    ("mute",    "x",  "MUTE", 85, 267, 159, 315, (25, 34, 52), (45, 59, 87)),
    ("volup",   "+",  "VOL", 164, 267, 238, 315, (25, 34, 52), (45, 59, 87)),
    ("snap",    "O",  "SNAP",243, 267, 317, 315, (21, 43, 40), (37, 87, 79)),
    ("exit",    "■",  "EXIT",322, 267, 396, 315, (56, 22, 26), (125, 41, 51)),
    ("view",    "◫",  "ART", 401, 267, 474, 315, (28, 36, 66), (57, 77, 140)),
]


class Pi5Hud:
    def __init__(self):
        self.view_idx = 0
        self.stats = {}
        self.game = None
        self.art_list = []
        self.art_idx = 0
        self.art_img_cache = {}
        self.last_game_key = None
        self.last_touch_seq = -1
        self.toast_msg = ""
        self.toast_until = 0.0
        self.tap_dot = None
        self.dirty = True

    def show_toast(self, msg, secs=1.8):
        self.toast_msg = msg
        self.toast_until = time.time() + secs
        self.dirty = True

    def update_game(self, g):
        if not g:
            return
        key = (g.get("id") or g.get("path") or g.get("name") or "") + "|" + (g.get("marquee") or g.get("image") or g.get("systemLogo") or "")
        if key == self.last_game_key:
            return
        self.last_game_key = key
        self.game = g
        self.art_list = []
        self.art_idx = 0
        seen = set()
        for k, lbl in [
            ("marquee", "MARQUEE"),
            ("wheel", "WHEEL"),
            ("image", "IMAGE"),
            ("boxart", "BOXART"),
            ("fanart", "FANART"),
            ("titleshot", "TITLE"),
            ("thumbnail", "THUMB"),
            ("systemLogo", "SYSTEM"),
            ("logo", "SYSTEM"),
        ]:
            url = g.get(k)
            if url and url not in seen:
                seen.add(url)
                self.art_list.append((lbl, url))
        self.dirty = True

    def get_art_image(self, url, max_w, max_h):
        ck = (url, max_w, max_h)
        if ck not in self.art_img_cache:
            if len(self.art_img_cache) > 16:
                self.art_img_cache.clear()
            self.art_img_cache[ck] = fetch_image(url, max_w, max_h)
        return self.art_img_cache[ck]

    def handle_tap(self, x, y):
        self.tap_dot = (x, y, time.time() + 0.7)
        self.dirty = True
        for bid, _, _, x1, y1, x2, y2, _, _ in BUTTONS:
            if x1 <= x <= x2 and y1 <= y <= y2:
                if bid == "voldown":
                    r = api_post("/action/vol_down")
                    if r:
                        self.stats["volume"] = r.get("volume", self.stats.get("volume", 0))
                        self.stats["muted"] = r.get("muted", False)
                        self.show_toast(f"Volume {self.stats['volume']}%")
                elif bid == "volup":
                    r = api_post("/action/vol_up")
                    if r:
                        self.stats["volume"] = r.get("volume", self.stats.get("volume", 0))
                        self.stats["muted"] = r.get("muted", False)
                        self.show_toast(f"Volume {self.stats['volume']}%")
                elif bid == "mute":
                    r = api_post("/action/mute")
                    if r:
                        self.stats["volume"] = r.get("volume", self.stats.get("volume", 0))
                        self.stats["muted"] = r.get("muted", False)
                        self.show_toast("Audio Muted" if self.stats["muted"] else f"Volume {self.stats['volume']}%")
                elif bid == "snap":
                    self.show_toast("Capturing HDMI...")
                    r = api_post("/action/screenshot")
                    if r and r.get("ok"):
                        self.show_toast("Saved screenshot!")
                    else:
                        self.show_toast("Screenshot failed")
                elif bid == "exit":
                    self.show_toast("Exiting game...")
                    r = api_post("/action/exit_game")
                    if r and r.get("code") == 21:
                        self.show_toast("No game running")
                    elif r and r.get("ok"):
                        self.show_toast("Returned to menu")
                    else:
                        self.show_toast("Exit error")
                elif bid == "view":
                    self.view_idx = (self.view_idx + 1) % len(VIEWS)
                    self.dirty = True
                return

        # Tap on art box cycles artwork
        if VIEWS[self.view_idx] == "art" and 8 <= x <= 472 and 40 <= y <= 216:
            if len(self.art_list) > 1:
                self.art_idx = (self.art_idx + 1) % len(self.art_list)
                self.show_toast("Art: " + self.art_list[self.art_idx][0])

    def render(self):
        img = Image.new("RGB", (W, H), (11, 14, 20))
        d = ImageDraw.Draw(img)

        # Top bar
        d.rectangle([0, 0, W, 34], fill=(17, 22, 34))
        d.line([0, 34, W, 34], fill=(36, 46, 66))

        s = self.stats
        temp = float(s.get("temp_c", 0.0))
        cpu = int(round(float(s.get("cpu_pct", 0.0))))
        ram = int(round(float(s.get("ram_pct", 0.0))))
        vol = int(s.get("volume", 0))
        muted = bool(s.get("muted", False))
        clk = s.get("time", "--:--")

        # Temp pill
        tc, tbg, tbd = temp_colors(temp)
        d.rounded_rectangle([8, 6, 68, 28], radius=5, fill=tbg, outline=tbd)
        d.text((14, 10), f"{temp:.1f}°C", font=F11B, fill=tc)

        # CPU pill
        d.rounded_rectangle([74, 6, 144, 28], radius=5, fill=(28, 36, 54), outline=(43, 55, 80))
        d.text((81, 10), f"CPU {cpu}%", font=F11B, fill=(207, 217, 236))

        # RAM pill
        d.rounded_rectangle([150, 6, 222, 28], radius=5, fill=(28, 36, 54), outline=(43, 55, 80))
        d.text((157, 10), f"RAM {ram}%", font=F11B, fill=(207, 217, 236))

        # Vol pill
        if muted:
            d.rounded_rectangle([355, 6, 424, 28], radius=5, fill=(51, 17, 17), outline=(110, 32, 32))
            d.text((370, 10), "MUTE", font=F11B, fill=(255, 123, 123))
        else:
            d.rounded_rectangle([355, 6, 424, 28], radius=5, fill=(28, 36, 54), outline=(43, 55, 80))
            d.text((363, 10), f"VOL {vol}%", font=F11B, fill=(207, 217, 236))

        # Clock
        d.text((432, 10), clk, font=F12B, fill=(142, 164, 204))

        view = VIEWS[self.view_idx]

        if view == "art":
            d.rounded_rectangle([8, 40, 472, 214], radius=8, fill=(13, 18, 28), outline=(31, 42, 64))
            if self.art_list:
                lbl, url = self.art_list[self.art_idx % len(self.art_list)]
                art_im = self.get_art_image(url, 444, 158)
                if art_im:
                    ax = 8 + (464 - art_im.width) // 2
                    ay = 40 + (174 - art_im.height) // 2
                    img.paste(art_im, (ax, ay), art_im)
                badge = f"{lbl} {(self.art_idx % len(self.art_list)) + 1}/{len(self.art_list)}" if len(self.art_list) > 1 else lbl
                bw = int(d.textlength(badge, font=F10B)) + 10
                d.rounded_rectangle([466 - bw, 46, 466, 62], radius=4, fill=(11, 14, 20), outline=(48, 65, 99))
                d.text((471 - bw, 48), badge, font=F10B, fill=(143, 199, 255))
            else:
                d.text((155, 84), "BATOCERA", font=F26B, fill=(76, 201, 240))
                d.text((126, 120), "RASPBERRY PI 5 • DUAL DISPLAY", font=F11B, fill=(155, 176, 212))
                ip = s.get("ip", "Offline")
                d.text((135, 146), f"IP: {ip} • Browse games on HDMI", font=F11, fill=(103, 123, 158))

            # Caption
            g = self.game or {}
            title = g.get("name") or g.get("fullname") or "Ready"
            meta_parts = []
            if g.get("systemFullname") or g.get("systemName"):
                meta_parts.append(g.get("systemFullname") or str(g.get("systemName")).upper())
            rd = str(g.get("releasedate") or "")
            if len(rd) >= 4 and rd[:4].isdigit() and rd[:4] != "0000":
                meta_parts.append(rd[:4])
            if g.get("genre"):
                meta_parts.append(str(g["genre"]))
            if g.get("players"):
                meta_parts.append(f"{g['players']}P")
            meta = " • ".join(meta_parts) if meta_parts else "Tap artwork to cycle • Tap EXIT to quit game"
            d.text((10, 220), trunc(d, title, F15B, 460), font=F15B, fill=(255, 255, 255))
            d.text((10, 240), trunc(d, meta, F11, 460), font=F11, fill=(142, 164, 204))

        elif view == "stats":
            cards = [
                ("CPU TEMP", f"{temp:.1f}°C", min(1.0, max(0.05, temp / 85.0)), tc, None),
                ("CPU LOAD", f"{cpu}%  {float(s.get('cpu_ghz', 0)):.2f} GHz", min(1.0, cpu / 100.0), (76, 201, 240), None),
                ("MEMORY", f"{s.get('ram_used_mb',0)/1024:.1f} / {s.get('ram_total_mb',0)/1024:.1f} GB", min(1.0, ram / 100.0), (76, 201, 240), None),
                ("USERDATA FREE", f"{s.get('disk_free_gb',0)} GB free", min(1.0, float(s.get("disk_pct", 0)) / 100.0), (76, 201, 240), None),
                ("COOLER / FAN", f"{s['fan_rpm']} RPM" if s.get("fan_rpm") else (f"Level {s['fan_state']}" if s.get("fan_state") is not None else "Auto PWM"), None, None, f"Uptime: {s.get('uptime','--')}"),
                ("NETWORK IP", s.get("ip", "Offline"), None, None, "SSH: root@IP"),
            ]
            for idx, (lbl, val, pct, bar_col, sub) in enumerate(cards):
                col = idx % 2
                row = idx // 2
                x1 = 8 + col * 235
                y1 = 41 + row * 73
                x2 = x1 + 228
                y2 = y1 + 66
                d.rounded_rectangle([x1, y1, x2, y2], radius=8, fill=(18, 24, 38), outline=(36, 48, 74))
                d.text((x1 + 10, y1 + 7), lbl, font=F10B, fill=(125, 147, 186))
                d.text((x1 + 10, y1 + 23), trunc(d, val, F17B, 208), font=F17B, fill=(107, 212, 255) if lbl == "NETWORK IP" else (243, 247, 255))
                if pct is not None:
                    d.rounded_rectangle([x1 + 10, y2 - 13, x2 - 10, y2 - 7], radius=3, fill=(30, 40, 61))
                    fw = max(6, int((x2 - x1 - 20) * pct))
                    d.rounded_rectangle([x1 + 10, y2 - 13, x1 + 10 + fw, y2 - 7], radius=3, fill=bar_col)
                elif sub:
                    d.text((x1 + 10, y2 - 18), sub, font=F10B, fill=(125, 147, 186))

        elif view == "info":
            g = self.game or {}
            thumb_url = g.get("thumbnail") or g.get("boxart") or g.get("image") or g.get("marquee") or g.get("systemLogo")
            tx = 10
            if thumb_url:
                th = self.get_art_image(thumb_url, 78, 78)
                if th:
                    d.rounded_rectangle([10, 42, 92, 124], radius=6, fill=(13, 18, 28), outline=(36, 48, 74))
                    img.paste(th, (10 + (82 - th.width) // 2, 42 + (82 - th.height) // 2), th)
                    tx = 102
            d.text((tx, 46), trunc(d, g.get("name") or "No Game Selected", F15B, 470 - tx), font=F15B, fill=(255, 255, 255))
            sub = " • ".join([str(x) for x in [g.get("developer"), g.get("publisher")] if x]) or "Game Details"
            d.text((tx, 68), trunc(d, sub, F11, 470 - tx), font=F11, fill=(155, 176, 212))
            d.rounded_rectangle([10, 130, 470, 254], radius=7, fill=(17, 23, 36), outline=(33, 44, 68))
            desc = g.get("desc") or "Browse or launch a game on your HDMI TV to see details here."
            for i, line in enumerate(wrap_text(d, desc, F12, 442, max_lines=6)):
                d.text((18, 138 + i * 18), line, font=F12, fill=(210, 220, 240))

        # Bottom control bar
        d.rectangle([0, 262, W, H], fill=(16, 21, 33))
        d.line([0, 262, W, 262], fill=(36, 46, 66))
        for bid, icon, lbl, x1, y1, x2, y2, fill, border in BUTTONS:
            if bid == "mute" and muted:
                fill, border = (71, 24, 28), (217, 76, 87)
            if bid == "view":
                lbl = VIEW_LABELS[view]
            d.rounded_rectangle([x1, y1, x2, y2], radius=8, fill=fill, outline=border)
            iw = d.textlength(icon, font=F18B)
            lw = d.textlength(lbl, font=F10B)
            d.text((x1 + (x2 - x1 - iw) / 2, y1 + 5), icon, font=F18B, fill=(238, 243, 252))
            d.text((x1 + (x2 - x1 - lw) / 2, y1 + 30), lbl, font=F10B, fill=(184, 200, 230))

        # Toast
        now = time.time()
        if self.toast_msg and now < self.toast_until:
            tw = int(d.textlength(self.toast_msg, font=F12B)) + 24
            tx1 = (W - tw) // 2
            d.rounded_rectangle([tx1, 42, tx1 + tw, 68], radius=6, fill=(20, 32, 54), outline=(76, 201, 240))
            d.text((tx1 + 12, 48), self.toast_msg, font=F12B, fill=(255, 255, 255))

        # Tap dot
        if self.tap_dot and now < self.tap_dot[2]:
            cx, cy = self.tap_dot[0], self.tap_dot[1]
            d.ellipse([cx - 9, cy - 9, cx + 9, cy + 9], outline=(76, 201, 240), width=2)

        return img


def main():
    pygame.init()
    screen = pygame.display.set_mode((W, H), pygame.NOFRAME)
    pygame.display.set_caption("backglass")
    pygame.mouse.set_visible(False)

    hud = Pi5Hud()
    last_stats = 0.0
    last_game = 0.0
    last_touch = 0.0

    while True:
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                return

        now = time.time()
        if now - last_stats >= 2.0:
            st = api_get("/stats")
            if st:
                hud.stats = st
                hud.dirty = True
            last_stats = now

        if now - last_game >= 2.0:
            rg = api_get("/running_game")
            if rg and rg.get("game"):
                hud.update_game(rg["game"])
            last_game = now

        if now - last_touch >= 0.12:
            td = api_get(f"/touch?since={max(0, hud.last_touch_seq)}")
            if td:
                cur_seq = int(td.get("seq", 0))
                if hud.last_touch_seq < 0 or cur_seq < hud.last_touch_seq:
                    hud.last_touch_seq = cur_seq
                else:
                    for tev in td.get("events", []):
                        hud.last_touch_seq = max(hud.last_touch_seq, int(tev["seq"]))
                        hud.handle_tap(int(tev["x"]), int(tev["y"]))
            last_touch = now

        if hud.toast_msg and now >= hud.toast_until:
            hud.toast_msg = ""
            hud.dirty = True
        if hud.tap_dot and now >= hud.tap_dot[2]:
            hud.tap_dot = None
            hud.dirty = True

        if hud.dirty:
            pil_im = hud.render()
            surf = pygame.image.frombytes(pil_im.tobytes(), (W, H), "RGB")
            screen.blit(surf, (0, 0))
            pygame.display.flip()
            hud.dirty = False

        time.sleep(0.05)


if __name__ == "__main__":
    main()
