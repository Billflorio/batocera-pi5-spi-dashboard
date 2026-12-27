# Troubleshooting & Architecture Notes (Batocera 42 & Batocera 44+)

This document records every hardware and compositor quirk solved for the **Raspberry Pi 5 + MHS-3.5inch (`ILI9486` + `XPT2046`) + Batocera** dual-screen setup so nothing regresses across OS updates.

---

## 1. `/boot/config.txt` (Auto-healed by `custom.sh`)
Required lines:
```ini
dtparam=spi=on
dtoverlay=piscreen,drm,speed=18000000,rotate=90
dtparam=cooling_fan=on
```
- **Why:** Batocera OS upgrades overwrite `/boot/config.txt`. `/userdata/system/custom.sh` checks for these lines on every boot and restores them automatically.
- **Note:** On Pi 5, `dtoverlay=piscreen,drm` loads the mainline `ili9486` tinyDRM driver (creates `SPI-1`) and `ads7846` (`spi0.1`). Legacy `fbcp` / `LCD-show` scripts do not work on Pi 5.

---

## 2. Batocera 44 (`labwc`) vs Batocera 42 (`sway`)

### A. `labwc-launch` ignores `ili9486` in `WLR_DRM_DEVICES` (Batocera 44+)
- **Symptom:** After upgrading to Batocera 44, `SPI-1` is `connected` in `/sys/class/drm/`, but `labwc` does not see `SPI-1` (`Invalid output - SPI-1` in `/userdata/system/logs/display.log`).
- **Cause:** `/usr/bin/labwc-launch` only adds `vc4`, `v3d`, and `drm-rp1-*` to `WLR_DRM_DEVICES`, omitting `ili9486` / `panel-mipi-dbi`.
- **Fix:** `ensure_labwc_spi()` in `custom.sh` patches `/usr/bin/labwc-launch` to match `^(drm-rp1-|ili9486|panel-mipi-dbi)` and restarts `S31emulationstation`.

### B. `HDMI-A-1` offset/cropped or EmulationStation rendering at `480x320`
- **Symptom:** Main TV shows EmulationStation zoomed 4× or shifted into the bottom-right corner.
- **Cause:**
  - Under **Batocera 42 (Sway):** `SPI-1` can enumerate ahead of `HDMI-A-1` as Display 0 (`480x320`), causing SDL2/EmulationStation to render at `480x320`. Fix: cycle `swaymsg output SPI-1 disable` → `enable` so `HDMI-A-1` is Display 0 at `pos 0 0` and `SPI-1` is Display 1 at `pos 1920 0`.
  - Under **Batocera 44 (Labwc):** Calling `wlr-randr` on `SPI-1` alone can shift `HDMI-A-1`'s position off `0,0` (e.g. `4320,0`). Fix: always set both outputs together:
    ```sh
    wlr-randr --output HDMI-A-1 --on --pos 0,0 --output SPI-1 --on --custom-mode 320x480@15Hz --transform 90 --pos 1920,0
    ```
- **Never use `es.customsargs=--monitor 1`:** EmulationStation forwards `-monitor 1` to `emulatorlauncher.py`, which fails to launch all games with `unrecognized arguments: -monitor 1`.

### C. `ili9486` `7 mHz` (`0.007 Hz`) Refresh Rate Bug
- **Symptom:** Secondary `SPI-1` screen renders once and appears frozen.
- **Cause:** `drm_mipi_dbi` reports `0.007 Hz` (`7 mHz`) to wlroots, throttling Wayland frame callbacks.
- **Fix:** `api_server.py` automatically applies a custom `320x480@15Hz` mode (`wlr-randr --custom-mode 320x480@15Hz` on Labwc, or `swaymsg -- output SPI-1 mode --custom 320x480@15Hz` on Sway).

### D. Batocera 44 Native C++ `batocera-backglass-window` & `pi5_hud.py`
- **Change in Batocera 44:** Batocera 44 replaced the Python/WebKit HTML `batocera-backglass-window` with a native C++ `stb_image` viewer supporting only built-in static image themes (`backglass-default`, `backglass-marquee`, `backglass-boxart`, `backglass-fanart`, `backglass-image`).
- **Fix:** On Batocera 44+, `custom.sh` launches `pi5-dashboard/pi5_hud.py` (a lightweight native Python + Pygame + Pillow `480x320` HUD using `SDL_VIDEO_WAYLAND_WMCLASS=batocera-backglass-window`). `labwc`'s built-in `batocera-backglass-window` window rule automatically places it on `SPI-1` without stealing focus or disturbing `HDMI-A-1`.

---

## 3. Touch Screen (`XPT2046` on `MHS-3.5inch`)
- **Symptom:** Kernel `ads7846` driver logs 0 interrupts (`GPIO 17` / `TP_IRQ` stuck LOW).
- **Fix:** `api_server.py` unbinds `ads7846` from `spi0.1`, binds `spidev`, and polls `X/Y/Z1` directly over `/dev/spidev0.1`. This also prevents touch taps from stealing Wayland focus from games on HDMI.
- **Calibration for `MHS-3.5inch` (90° landscape):** `swap_xy=True, invert_x=False, invert_y=True`.

---

## 4. Controller Exit & Mapping Consistency (Batocera 44)
- **Unified mapping:** `/userdata/system/configs/emulationstation/es_input.cfg` maps both the Xbox Wireless Controller (`050000005e0400008e02000030110000`) and 8BitDo Ultimate (`050000007e0500000920000001800000`) to identical physical button positions with **Guide / Home** as `hotkey`.
- **Consistent exit across all consoles:** Keep `global.exithotkeyonly=0` in `batocera.conf` so Batocera 44's `evmapy` (`/usr/share/evmapy/hotkeys.keys`) and RetroArch both exit cleanly via **`HOTKEY + START`** (`Xbox Guide + Menu` or `8BitDo Home + Plus`). Setting `global.exithotkeyonly=1` strips `input_exit_emulator_btn` from RetroArch on Batocera 44.
- **Universal fallback:** The red **`■ EXIT`** touch button on `SPI-1` runs `batocera-es-swissknife --emukill` to exit any running emulator with one tap.

---

## 5. Idle Heat & Background Services
- **Root cause of high idle temps:** Stock Batocera enables `dmd_simulator` (~17% continuous CPU) and locks the CPU governor to `performance` (`2.4 GHz`).
- **Fix:**
  - Trim `system.services` to only what you use (e.g., `system.services=syncthing zramswap`).
  - Set `system.cpu.governor=schedutil` in `batocera.conf` (and `custom.sh`).
  - Keep `dtparam=cooling_fan=on` in `/boot/config.txt` for Pi 5 PWM fan control.
- **Our HUD overhead:** `pi5_hud.py` (~1.2% CPU) + `api_server.py` (~0.5% CPU) combined use <2% CPU.

---

## 6. Shutdown Backlight Stay-On (Pi 5 EEPROM)
- **Symptom:** 3.5" screen backlight stays lit white after `poweroff`.
- **Cause:** Pi 5 default EEPROM keeps 5V/3.3V GPIO rails powered (`POWER_OFF_ON_HALT=0`).
- **Fix:** Stage Pi 5 bootloader EEPROM with `POWER_OFF_ON_HALT=1` and `WAKE_ON_GPIO=0` (using `/lib/firmware/raspberrypi/bootloader-2712/default/pieeprom-*.bin` + `rpi-eeprom-config` + `rpi-eeprom-digest`).

---

## 7. Other Hardware Notes
- **Wi-Fi vs USB 3.0 & Bluetooth:** Plugging USB 3.0 drives into the blue ports causes 2.4 GHz Wi-Fi dropouts. Use the black USB 2.0 ports, or use Ethernet and turn Wi-Fi OFF so the 2.4 GHz radio is dedicated to Bluetooth controllers.
- **8BitDo Ultimate Bluetooth:** Update controller firmware, use mainline `hid-nintendo` (unload `hid_nx`), and set `UserspaceHID=false` in `/etc/bluetooth/input.conf` (persisted in `custom.sh`).
