#!/bin/bash
# Batocera Pi 5 Dual-Screen SPI Dashboard — Post-Update & Post-Reboot Health Check
# Run via SSH: bash /userdata/system/backglass/pi5-dashboard/health_check.sh

PASS=0
FAIL=0
WARN=0

ok()   { printf "[PASS] %s\n" "$1"; PASS=$((PASS + 1)); }
bad()  { printf "[FAIL] %s\n" "$1"; FAIL=$((FAIL + 1)); }
warn() { printf "[WARN] %s\n" "$1"; WARN=$((WARN + 1)); }

echo "============================================================"
echo " Batocera Pi 5 SPI Dashboard Health Check"
echo "============================================================"

# 1. Boot config (/boot/config.txt)
CFG="/boot/config.txt"
if [ -f "$CFG" ]; then
    grep -q '^dtparam=spi=on' "$CFG" && ok "/boot/config.txt: dtparam=spi=on" || bad "/boot/config.txt missing dtparam=spi=on"
    grep -q '^dtoverlay=piscreen' "$CFG" && ok "/boot/config.txt: dtoverlay=piscreen" || bad "/boot/config.txt missing dtoverlay=piscreen"
    grep -q '^dtparam=cooling_fan=on' "$CFG" && ok "/boot/config.txt: dtparam=cooling_fan=on" || warn "/boot/config.txt missing dtparam=cooling_fan=on"
else
    bad "/boot/config.txt not found"
fi

# 2. Labwc S00 DRM patch (Batocera 44+)
IS_LABWC=0
if [ -f /usr/bin/labwc ]; then
    IS_LABWC=1
    if [ -f /boot/boot-custom.sh ] && grep -q 'ili9486' /boot/boot-custom.sh; then
        ok "/boot/boot-custom.sh patches labwc-launch at S00"
    else
        bad "/boot/boot-custom.sh missing or does not patch ili9486"
    fi
    if [ -f /usr/bin/labwc-launch ] && grep -q 'ili9486' /usr/bin/labwc-launch; then
        ok "/usr/bin/labwc-launch includes ili9486 in WLR_DRM_DEVICES"
    else
        bad "/usr/bin/labwc-launch does NOT include ili9486 (S00 patch missed or OS updated)"
    fi
    if [ -f /usr/share/batocera/labwc/_global.labwc-rules.yml ] && grep -q 'ToggleFullscreen' /usr/share/batocera/labwc/_global.labwc-rules.yml; then
        ok "labwc emulationstation rule enforces ToggleFullscreen (no (720,380) TV offset)"
    else
        bad "labwc _global.labwc-rules.yml missing ToggleFullscreen for emulationstation"
    fi
fi

# 3. Single user service (no duplicates)
BCONF="/userdata/system/batocera.conf"
if [ "$IS_LABWC" -eq 1 ]; then
    [ -x /userdata/system/services/pi5_dashboard ] && ok "Service /userdata/system/services/pi5_dashboard present & executable" || bad "Missing /userdata/system/services/pi5_dashboard"
    if [ -e /userdata/system/services/custom_service ] || [ -e /userdata/system/custom.sh ]; then
        bad "Duplicate legacy startup file detected (remove custom_service / custom.sh)"
    else
        ok "No duplicate custom_service or custom.sh files"
    fi
    SVCS="$(grep -E '^system\.services=' "$BCONF" 2>/dev/null | head -n 1)"
    if echo "$SVCS" | grep -qw 'pi5_dashboard' && ! echo "$SVCS" | grep -qw 'custom_service'; then
        ok "batocera.conf services clean ($SVCS)"
    else
        bad "batocera.conf system.services misconfigured ($SVCS)"
    fi
fi

# 4. Batocera config invariants
ROT1="$(grep -E '^display\.rotate=' "$BCONF" 2>/dev/null | tail -n 1 | cut -d= -f2)"
ROT2="$(grep -E '^display\.rotate2\.SPI-1=' "$BCONF" 2>/dev/null | tail -n 1 | cut -d= -f2)"
EXIT_ONLY="$(grep -E '^global\.exithotkeyonly=' "$BCONF" 2>/dev/null | tail -n 1 | cut -d= -f2)"

[ "$ROT1" = "0" ] && ok "batocera.conf: display.rotate=0" || warn "batocera.conf: display.rotate is '${ROT1:-unset}' (expected 0)"
if [ "$IS_LABWC" -eq 1 ]; then
    [ "$ROT2" = "3" ] && ok "batocera.conf: display.rotate2.SPI-1=3 (maps to Transform: 90)" || bad "batocera.conf: display.rotate2.SPI-1='${ROT2:-unset}' (expected 3 for Transform: 90)"
else
    [ "$ROT2" = "1" ] && ok "batocera.conf: display.rotate2.SPI-1=1 (Sway)" || warn "batocera.conf: display.rotate2.SPI-1='${ROT2:-unset}'"
fi
[ "$EXIT_ONLY" = "0" ] && ok "batocera.conf: global.exithotkeyonly=0 (HOTKEY+START exit active)" || warn "batocera.conf: global.exithotkeyonly='${EXIT_ONLY:-unset}' (expected 0)"

# 5. Processes (exact counts)
API_CNT="$(ps -ef | grep -c '[a]pi_server.py' || true)"
HUD_CNT="$(ps -ef | grep -c '[p]i5_hud.py' || true)"
BG_CNT="$(ps -ef | grep -c '[b]atocera-backglass-window' || true)"

[ "$API_CNT" -eq 1 ] && ok "Exactly 1 api_server.py process running" || bad "Expected 1 api_server.py process, found $API_CNT"
if [ "$IS_LABWC" -eq 1 ]; then
    [ "$HUD_CNT" -eq 1 ] && ok "Exactly 1 pi5_hud.py process running" || bad "Expected 1 pi5_hud.py process, found $HUD_CNT"
    [ "$BG_CNT" -eq 0 ] && ok "Stock batocera-backglass-window disabled (0 running)" || warn "Stock batocera-backglass-window running ($BG_CNT) alongside pi5_hud.py"
fi

# 6. Display geometry & refresh (Labwc / wlr-randr)
if [ "$IS_LABWC" -eq 1 ] && command -v wlr-randr >/dev/null 2>&1; then
    WSOCK="$(ls /var/run/wayland-* 2>/dev/null | grep -v '\.lock$' | head -n 1)"
    if [ -n "$WSOCK" ]; then
        WDISP="$(basename "$WSOCK")"
        RANDR="$(XDG_RUNTIME_DIR=/var/run WAYLAND_DISPLAY="$WDISP" wlr-randr 2>/dev/null)"
        HDMI_BLK="$(echo "$RANDR" | awk '/^HDMI-A-1/{flag=1} /^[A-Za-z0-9-]+ "/ && !/^HDMI-A-1/{flag=0} flag')"
        SPI_BLK="$(echo "$RANDR" | awk '/^SPI-1/{flag=1} /^[A-Za-z0-9-]+ "/ && !/^SPI-1/{flag=0} flag')"

        if echo "$HDMI_BLK" | grep -q '1920x1080.*(current)' && echo "$HDMI_BLK" | grep -q 'Position: 0,0'; then
            ok "HDMI-A-1: 1920x1080 at Position 0,0"
        else
            bad "HDMI-A-1 geometry mismatch (expected 1920x1080 at 0,0)"
        fi

        if echo "$SPI_BLK" | grep -q '320x480.*15\.000000 Hz (current)' && echo "$SPI_BLK" | grep -q 'Position: 1920,0' && echo "$SPI_BLK" | grep -q 'Transform: 90'; then
            ok "SPI-1: 320x480@15Hz, Transform: 90, Position: 1920,0"
        else
            bad "SPI-1 geometry/rotation mismatch (expected 320x480@15Hz, Transform: 90, Position: 1920,0)"
        fi
    else
        bad "No Wayland socket found in /var/run"
    fi
fi

# 7. Touch device, script syntax & local API
[ -e /dev/spidev0.1 ] && ok "Touch SPI device /dev/spidev0.1 bound" || bad "/dev/spidev0.1 missing (touch poller cannot read XPT2046)"
if python3 -m py_compile /userdata/system/backglass/pi5-dashboard/api_server.py /userdata/system/backglass/pi5-dashboard/pi5_hud.py 2>/dev/null; then
    ok "Python syntax valid for api_server.py & pi5_hud.py"
else
    bad "Python syntax error in api_server.py or pi5_hud.py"
fi
grep -q '0x90' /userdata/system/backglass/pi5-dashboard/api_server.py && ok "api_server.py XPT2046 Y-axis cmd (0x90) intact" || bad "api_server.py missing 0x90 XPT2046 command"

STATS_JSON="$(curl -s -m 2 http://127.0.0.1:2034/stats 2>/dev/null || true)"
TOUCH_JSON="$(curl -s -m 2 'http://127.0.0.1:2034/touch?since=0' 2>/dev/null || true)"
echo "$STATS_JSON" | grep -q '"temp_c"' && ok "API /stats responding on 127.0.0.1:2034" || bad "API /stats not responding on 127.0.0.1:2034"
echo "$TOUCH_JSON" | grep -q '"seq"' && ok "API /touch responding on 127.0.0.1:2034" || bad "API /touch not responding on 127.0.0.1:2034"

# 8. Audio (HDMI PipeWire sink)
if command -v pactl >/dev/null 2>&1; then
    DEF_SINK="$(XDG_RUNTIME_DIR=/var/run pactl get-default-sink 2>/dev/null || true)"
    if echo "$DEF_SINK" | grep -qi 'hdmi' && ! echo "$DEF_SINK" | grep -qi 'auto_null'; then
        ok "PipeWire default sink is HDMI ($DEF_SINK)"
    else
        bad "PipeWire default sink is NOT HDMI ('${DEF_SINK:-unknown}')"
    fi
fi

# 9. CPU governor & USB ROM symlinks (informational)
GOV="$(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor 2>/dev/null || echo unknown)"
[ "$GOV" = "schedutil" ] && ok "CPU governor: schedutil" || warn "CPU governor is '$GOV' (expected schedutil for lower idle heat)"

LINK_CNT="$(find /userdata/roms -maxdepth 2 -type l 2>/dev/null | wc -l)"
if [ "$LINK_CNT" -gt 0 ]; then
    ok "USB ROM symlinks active ($LINK_CNT links in /userdata/roms)"
else
    warn "No USB ROM symlinks detected in /userdata/roms (USB stick unplugged?)"
fi

echo "============================================================"
printf " Summary: %d PASS | %d WARN | %d FAIL\n" "$PASS" "$WARN" "$FAIL"
echo "============================================================"
[ "$FAIL" -eq 0 ]
