# Batocera Pi 5 SPI Touch Dashboard (`pi5-dashboard`)

A custom **480×320 dual-screen supplemental touch dashboard** for **Raspberry Pi 5 running Batocera 42 (Sway) & Batocera 44+ (Labwc)** with an **MHS-3.5inch / GeeekPi 3.5" SPI TFT LCD** (`ILI9486` + `XPT2046`).

Keep **EmulationStation and full-speed gameplay on HDMI (`HDMI-A-1`)**, while your 3.5" GPIO screen (`SPI-1`) acts as an interactive supplemental display!

## Features
- **Live Game Marquee & Artwork (`ART` view):** Automatically updates with the current system logo, game marquee, box art, fanart, or screenshot as you browse and play on HDMI. Tap the artwork to cycle available art types.
- **Live Pi 5 Telemetry (`STATS` view + Top Bar):** Real-time CPU temperature (color-coded), CPU load & GHz, RAM usage, `/userdata` free space, active cooler status, uptime, and IP address.
- **Game Details (`INFO` view):** Thumbnail, developer, publisher, release year, genre, player count, rating, and description.
- **Focus-Safe Direct SPI Touch Controls:**
  - Polls the `XPT2046` touch controller directly via `/dev/spidev0.1` — works even when `GPIO 17` (`TP_IRQ`) is stuck low, and **never steals Wayland window focus** from your game on HDMI.
  - Bottom tactile buttons: `− VOL`, `MUTE`, `+ VOL`, `SNAP` (captures an HDMI screenshot to `/userdata/screenshots/`), `■ EXIT` (cleanly exits any running game), and `ART / STATS / INFO` view switcher.
- **Batocera 44+ Native Python/Pygame HUD (`pi5_hud.py`):** Uses `SDL_VIDEO_WAYLAND_WMCLASS=batocera-backglass-window` so `labwc` places it directly on `SPI-1` without stealing focus from `HDMI-A-1` (<2% CPU total).
- **Automatic 15 Hz Refresh & `S00` `labwc-launch` Fix:** Sets `SPI-1` to `320x480@15Hz` (bypassing the `ili9486` `7 mHz` quirk) and patches `labwc-launch` at `S00` via `/boot/boot-custom.sh` so cold boots and reboots work cleanly without restarting EmulationStation or breaking HDMI audio.
- **Update-Proof Auto-Heal (`/userdata/system/services/pi5_dashboard`):** On every boot, checks `/boot/config.txt` and `/boot/boot-custom.sh` and restores them automatically if a Batocera OS update overwrites them.

## Hardware Tested
- **SBC:** Raspberry Pi 5 Model B + Official Pi 5 Active Cooler
- **Display:** GeeekPi / 52Pi `MHS-3.5inch Display` (`HSD035577B1`, 480×320 SPI TFT, ILI9486 + XPT2046)
- **OS:** Batocera 42 (Sway) & Batocera 44 "Malachite" (Labwc, aarch64)

## Quick Install (on Batocera Pi 5 via SSH)
1. Copy this repository onto your Pi 5 (e.g., `/tmp/batocera-pi5-spi-dashboard`).
2. Run:
   ```sh
   chmod +x /tmp/batocera-pi5-spi-dashboard/install.sh
   /tmp/batocera-pi5-spi-dashboard/install.sh
   ```
3. Reboot your Pi 5 (`reboot`).

## Manual `/boot/config.txt` Lines
```ini
dtparam=spi=on
dtoverlay=piscreen,drm,speed=18000000,rotate=90
dtparam=cooling_fan=on
```

## Calibration
If your touch axes are rotated or mirrored on a different 3.5" panel, edit `TOUCH_CAL` near the top of `pi5-dashboard/api_server.py` (default verified for Batocera 44 `Transform: 90` / `display.rotate2.SPI-1=3`):
```python
TOUCH_CAL = {
    "swap_xy": True,
    "invert_x": True,
    "invert_y": False,
    "min_x": 250,
    "max_x": 3850,
    "min_y": 250,
    "max_y": 3850,
}
```

## Updating Batocera Safely (Best Practices)
1. **Back up before updating:** Copy `/userdata/saves/`, `/userdata/system/batocera.conf`, `/userdata/system/services/pi5_dashboard`, `/userdata/system/backglass/pi5-dashboard/`, `/boot/config.txt`, `/boot/boot-custom.sh`, and `/userdata/system/configs/emulationstation/` to your PC before starting an OS upgrade.
2. **Check major-version release notes:** Minor point releases (e.g., `44.0 → 44.1`) are generally low-risk; major releases (e.g., `44 → 45`) can change the Wayland compositor, `labwc-launch`, or backglass handling.
3. **Allow one auto-heal reboot:** If a Batocera upgrade resets `/boot/config.txt`, `pi5_dashboard` automatically restores the SPI/fan lines and reboots once.
4. **Run the post-update health check:**
   ```sh
   /userdata/system/backglass/pi5-dashboard/health_check.sh
   ```
   This verifies all 24 boot, display geometry, rotation, single-service, touch, API, audio, and ROM symlink invariants in one shot so you can spot any regression immediately.
5. **Avoid inline SSH `sed` edits & verify a cold reboot:** Always edit scripts locally, syntax-check (`python3 -m py_compile` / `bash -n`), upload cleanly (`scp`/`pscp`), run `health_check.sh`, and confirm a full reboot before updating your backup or repo.

See [TROUBLESHOOTING.md](TROUBLESHOOTING.md) for Batocera 44 architecture notes, rotation mapping, idle heat tuning, and controller hotkey tips.
