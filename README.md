# Batocera Pi 5 SPI Touch Dashboard (`pi5-dashboard`)

A custom **480×320 dual-screen supplemental touch dashboard** for **Raspberry Pi 5 running Batocera 42+ (Wayland / Sway)** with an **MHS-3.5inch / GeeekPi 3.5" SPI TFT LCD** (`ILI9486` + `XPT2046`).

Keep **EmulationStation and full-speed gameplay on HDMI (`HDMI-A-1`)**, while your 3.5" GPIO screen (`SPI-1`) acts as an interactive supplemental display!

## Features
- **Live Game Marquee & Artwork (`ART` view):** Automatically updates with the current system logo, game marquee, box art, fanart, or screenshot as you browse and play on HDMI. Tap the artwork to cycle available art types.
- **Live Pi 5 Telemetry (`STATS` view + Top Bar):** Real-time CPU temperature (color-coded), CPU load & GHz, RAM usage, `/userdata` free space, active cooler status, uptime, and IP address.
- **Game Details (`INFO` view):** Thumbnail, developer, publisher, release year, genre, player count, rating, and description.
- **Focus-Safe Direct SPI Touch Controls:**
  - Polls the `XPT2046` touch controller directly via `/dev/spidev0.1` — works even when `GPIO 17` (`TP_IRQ`) is stuck low, and **never steals Wayland window focus** from your game on HDMI.
  - Bottom tactile buttons: `− VOL`, `MUTE`, `+ VOL`, `SNAP` (captures an HDMI screenshot to `/userdata/screenshots/`), and `ART / STATS / INFO` view switcher.
- **Automatic 15 Hz Sway Refresh Fix:** Automatically sets `SPI-1` to a custom `320x480@15Hz` mode in Sway to bypass the `ili9486` DRM driver's `7 mHz` (`0.007 Hz`) refresh quirk that freezes WebKit repaints.
- **Update-Proof Auto-Heal (`/userdata/system/custom.sh`):** On every boot, checks `/boot/config.txt` for `dtparam=spi=on` and `dtoverlay=piscreen`. If a Batocera OS upgrade resets `/boot/config.txt`, it automatically restores both lines and reboots once so the 3.5" screen comes right back with zero manual steps.

## Hardware Tested
- **SBC:** Raspberry Pi 5 Model B + Official Pi 5 Active Cooler
- **Display:** GeeekPi / 52Pi `MHS-3.5inch Display` (`HSD035577B1`, 480×320 SPI TFT, ILI9486 + XPT2046)
- **OS:** Batocera 42 (Linux 6.12 aarch64, Wayland/Sway)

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
```

## Calibration
If your touch axes are rotated or mirrored on a different 3.5" panel, edit `TOUCH_CAL` near the top of `pi5-dashboard/api_server.py`:
```python
TOUCH_CAL = {
    "swap_xy": True,
    "invert_x": False,
    "invert_y": True,
    "min_x": 250,
    "max_x": 3850,
    "min_y": 250,
    "max_y": 3850,
}
```
