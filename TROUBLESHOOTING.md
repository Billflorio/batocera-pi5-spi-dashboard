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

### A. `labwc-launch` ignores `ili9486` & EmulationStation offset at `(720, 380)` (Batocera 44+)
- **Symptom 1:** After upgrading to Batocera 44, `SPI-1` is `connected` in `/sys/class/drm/`, but `labwc` does not see `SPI-1` (`Invalid output - SPI-1` in `/userdata/system/logs/display.log`).
  - **Cause:** `/usr/bin/labwc-launch` only adds `vc4`, `v3d`, and `drm-rp1-*` to `WLR_DRM_DEVICES`, omitting `ili9486` / `panel-mipi-dbi`.
- **Symptom 2:** On reboot, EmulationStation renders shifted down-right into the bottom-right corner of the 1080p TV with black borders on top and left (exact pixel corner `(720, 380)` = `(1920-480)/2, (1080-320)/2`).
  - **Cause:** When `SPI-1` (`480x320`) enumerates ahead of `HDMI-A-1`, `labwc` centers EmulationStation's initial `480x320` surface on `1920x1080` at `(720, 380)`. Batocera's default `emulationstation` rule in `/usr/share/batocera/labwc/_global.labwc-rules.yml` only runs `MoveToOutput` without `ToggleFullscreen`, so the window stays pinned at `(720, 380)` after resizing to `1920x1080`.
- **Permanent Fix:** `/boot/boot-custom.sh` (auto-healed by `ensure_labwc_spi()` in `pi5_dashboard`) runs at **`S00` before `labwc` starts**, patching both:
  1. `/usr/bin/labwc-launch` → `^(drm-rp1-|ili9486|panel-mipi-dbi)`
  2. `/usr/share/batocera/labwc/_global.labwc-rules.yml` → adds `- name: ToggleFullscreen` under `identifier: emulationstation` so `labwc` always locks EmulationStation to exact `(0, 0)` full-screen on `HDMI-A-1` with zero restarts.
- **Never restart `/etc/init.d/S31emulationstation` from `S99userservices`:** Restarting `S31emulationstation` after boot spawns overlapping EmulationStation windows and drops PipeWire HDMI audio to `auto_null`.

### B. `HDMI-A-1` offset/cropped, upside-down `SPI-1`, or duplicate services
- **Symptom:** Main TV shows EmulationStation zoomed or offset, or `SPI-1` boots upside down (`Transform: 270`).
- **Cause & Fixes:**
  - **Batocera 44 (`labwc`) rotation mapping:** `/usr/bin/batocera-resolution` translates clockwise Batocera rotations to counter-clockwise `wlr-randr` transforms (`1` → `270`, `3` → `90`). Use **`display.rotate2.SPI-1=3`** in `batocera.conf` AND **`--transform 90`** in `wlr-randr` so both agree on right-side-up landscape (`Transform: 90`).
  - **Always lock both outputs together** (before and after EmulationStation centers on boot):
    ```sh
    wlr-randr --output HDMI-A-1 --on --mode 1920x1080@60Hz --pos 0,0 \
              --output SPI-1 --on --custom-mode 320x480@15Hz --transform 90 --pos 1920,0
    ```
  - **Single user service only:** On Batocera 44+, run only `/userdata/system/services/pi5_dashboard` (`system.services=syncthing zramswap pi5_dashboard`). Delete any leftover `/userdata/system/custom.sh` or `/userdata/system/services/custom_service` — running two services spawns duplicate `pi5_hud.py` windows and causes port `2034` / `/dev/spidev0.1` contention.
  - **Under Batocera 42 (Sway):** `SPI-1` can enumerate ahead of `HDMI-A-1` as Display 0 (`480x320`). Fix: cycle `swaymsg output SPI-1 disable` → `enable` so `HDMI-A-1` is Display 0 at `pos 0 0` and `SPI-1` is Display 1 at `pos 1920 0`.
  - **Never use `es.customsargs=--monitor 1`:** EmulationStation forwards `-monitor 1` to `emulatorlauncher.py`, which fails to launch all games with `unrecognized arguments: -monitor 1`.

### C. `ili9486` `7 mHz` (`0.007 Hz`) Refresh Rate Bug
- **Symptom:** Secondary `SPI-1` screen renders once and appears frozen.
- **Cause:** `drm_mipi_dbi` reports `0.007 Hz` (`7 mHz`) to wlroots, throttling Wayland frame callbacks.
- **Fix:** Both `pi5_dashboard` and `api_server.py` apply a custom `320x480@15Hz` mode (`wlr-randr --custom-mode 320x480@15Hz` on Labwc, or `swaymsg -- output SPI-1 mode --custom 320x480@15Hz` on Sway).

### D. Batocera 44 Native C++ `batocera-backglass-window` & `pi5_hud.py`
- **Change in Batocera 44:** Batocera 44 replaced the Python/WebKit HTML `batocera-backglass-window` with a native C++ `stb_image` viewer supporting only built-in static image themes (`backglass-default`, `backglass-marquee`, `backglass-boxart`, `backglass-fanart`, `backglass-image`).
- **Fix:** On Batocera 44+, `pi5_dashboard` disables stock `batocera-backglass` and launches `pi5-dashboard/pi5_hud.py` (a lightweight native Python + Pygame + Pillow `480x320` HUD using `SDL_VIDEO_WAYLAND_WMCLASS=batocera-backglass-window`). `labwc`'s built-in `batocera-backglass-window` window rule automatically places it on `SPI-1` without stealing focus or disturbing `HDMI-A-1`.

---

## 3. Touch Screen (`XPT2046` on `MHS-3.5inch`)
- **Symptom:** Kernel `ads7846` driver logs 0 interrupts (`GPIO 17` / `TP_IRQ` stuck LOW).
- **Fix:** `api_server.py` retries `_ensure_spidev()` up to 15 times on boot (in case `spi0.1` binds slightly late), unbinds `ads7846`, binds `spidev`, and polls `X/Y/Z1` (`0xD0` / `0x90` / `0xB0`) directly over `/dev/spidev0.1`. This also prevents touch taps from stealing Wayland focus from games on HDMI.
- **Touch sequence resync:** `pi5_hud.py` automatically resets `last_touch_seq` if `api_server.py` restarts so touches never stop responding.
- **Verified calibration for `MHS-3.5inch` on Batocera 44 (`Transform: 90` / `display.rotate2.SPI-1=3`):** `swap_xy=True, invert_x=True, invert_y=False`.

---

## 4. Controller Exit & Mapping Consistency (Batocera 44)
- **Unified mapping:** `/userdata/system/configs/emulationstation/es_input.cfg` maps both the Xbox Wireless Controller (`050000005e0400008e02000030110000`) and 8BitDo Ultimate (`050000007e0500000920000001800000`) to identical physical button positions with **Guide / Home** as `hotkey`.
- **Consistent exit across all consoles:** Keep `global.exithotkeyonly=0` in `batocera.conf` so Batocera 44's `evmapy` (`/usr/share/evmapy/hotkeys.keys`) and RetroArch both exit cleanly via **`HOTKEY + START`** (`Xbox Guide + Menu` or `8BitDo Home + Plus`). Setting `global.exithotkeyonly=1` strips `input_exit_emulator_btn` from RetroArch on Batocera 44.
- **Universal fallback:** The red **`■ EXIT`** touch button on `SPI-1` runs `batocera-es-swissknife --emukill` to exit any running emulator with one tap.

---

## 5. Idle Heat & Background Services
- **Root cause of high idle temps:** Stock Batocera enables `dmd_simulator` (~17% continuous CPU) and locks the CPU governor to `performance` (`2.4 GHz`).
- **Fix:**
  - Trim `system.services` to only what you use (e.g., `system.services=syncthing zramswap pi5_dashboard`).
  - Set `system.cpu.governor=schedutil` in `batocera.conf` (and `pi5_dashboard`).
  - Keep `dtparam=cooling_fan=on` in `/boot/config.txt` for Pi 5 PWM fan control.
- **Our HUD overhead:** `pi5_hud.py` (~1.2% CPU) + `api_server.py` (~0.5% CPU) combined use <2% CPU.

---

## 6. Shutdown Backlight Stay-On (Pi 5 EEPROM)
- **Symptom:** 3.5" screen backlight stays lit white after `poweroff`.
- **Cause:** Pi 5 default EEPROM keeps 3.3V GPIO rails powered (`POWER_OFF_ON_HALT=0`), and the Pi 5 hardware 5V GPIO rail remains live whenever USB-C power is connected.
- **Fix:** Stage Pi 5 bootloader EEPROM with `POWER_OFF_ON_HALT=1` and `WAKE_ON_GPIO=0` (cuts 3.3V rail cleanly on halt). Because this HAT powers its LED backlight from the 5V pin, a switched USB-C power cable or smart plug is needed to turn the backlight completely off after shutdown.

---

## 7. Other Hardware Notes
- **Wi-Fi vs USB 3.0 & Bluetooth:** Plugging USB 3.0 drives into the blue ports causes 2.4 GHz Wi-Fi dropouts. Use the black USB 2.0 ports, or use Ethernet and turn Wi-Fi OFF so the 2.4 GHz radio is dedicated to Bluetooth controllers.
- **8BitDo Ultimate Bluetooth:** Update controller firmware, use mainline `hid-nintendo` (unload `hid_nx`), and set `UserspaceHID=false` in `/etc/bluetooth/input.conf` (persisted in `custom.sh`).
- **USB ROMs + `mergerfs` duplicate mirrors:** When `mergerfs.roms` is active on `/userdata/roms`, same-named USB folders are already union-mounted directly. `link_usb_roms.sh` detects `fuse.mergerfs` in `/proc/mounts` and only creates symlinks for renamed subfolders (`genesis`, `genh`, `megadrive-japan`, `famicom`, `nesh`, `snesh`, `cps1`, `cps2`), preventing duplicate `./usb/` mirror listings in EmulationStation.

---

## 8. Batocera Update Checklist & Best Practices (Preventing Regressions)
Follow this repeatable workflow whenever updating Batocera to avoid circular troubleshooting:

1. **Pre-Update Backup First:** Back up `/userdata/saves/`, `/userdata/system/batocera.conf`, `/userdata/system/services/pi5_dashboard`, `/userdata/system/backglass/pi5-dashboard/`, `/boot/config.txt`, `/boot/boot-custom.sh`, `/boot/batocera-boot.conf`, and `/userdata/system/configs/emulationstation/` before clicking Update.
2. **Distinguish Minor vs. Major Updates:**
   - **Minor updates** (same major version): usually preserve compositor and backglass behavior; `/boot/config.txt` and `/boot/boot-custom.sh` auto-heal on first boot.
   - **Major updates** (e.g., `v44 → v45`): check Batocera release notes for Wayland compositor, `/usr/bin/labwc-launch`, `batocera-resolution`, or `batocera-backglass` changes before upgrading.
3. **Run `health_check.sh` Immediately After Reboot:**
   ```sh
   /userdata/system/backglass/pi5-dashboard/health_check.sh
   ```
   Confirm `0 FAIL` across boot config, `S00` `labwc-launch` patch, single `pi5_dashboard` service (no duplicate `custom_service` or `custom.sh`), `HDMI-A-1` (`1920x1080 @ 0,0`), `SPI-1` (`320x480@15Hz, Transform: 90, pos 1920,0`), `display.rotate2.SPI-1=3`, `/dev/spidev0.1` + API `/stats` & `/touch`, HDMI PipeWire audio sink, and `global.exithotkeyonly=0`.
4. **Never Patch Live Files with Inline `sed` over SSH:** Always edit files locally, run `python3 -m py_compile` / `bash -n`, upload cleanly via `scp`/`pscp` with Unix LF line endings, and re-run `health_check.sh`.
5. **Confirm a Full Cold Reboot Before Committing or Refreshing Backups:** A live fix that conflicts with `batocera.conf` or a duplicate service will revert on reboot. Always test a full reboot, verify `health_check.sh` passes, and only then commit to Git and update your PC backup.
