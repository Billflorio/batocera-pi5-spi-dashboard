#!/bin/bash

ensure_spi_display_config() {
    local cfg="/boot/config.txt"
    [ -f "$cfg" ] || return 0

    local needs_patch=0
    grep -q '^dtparam=spi=on' "$cfg" || needs_patch=1
    grep -q '^dtoverlay=piscreen' "$cfg" || needs_patch=1
    grep -q '^dtparam=cooling_fan=on' "$cfg" || needs_patch=1

    if [ "$needs_patch" -eq 1 ]; then
        mount -o remount,rw /boot || return 1
        [ ! -f /boot/config.txt.bak ] && cp "$cfg" /boot/config.txt.bak
        if grep -q '^#dtparam=spi=on' "$cfg"; then
            sed -i 's/^#dtparam=spi=on/dtparam=spi=on/' "$cfg"
        elif ! grep -q '^dtparam=spi=on' "$cfg"; then
            printf '\ndtparam=spi=on\n' >> "$cfg"
        fi
        if ! grep -q '^dtoverlay=piscreen' "$cfg"; then
            printf '\ndtoverlay=piscreen,drm,speed=18000000,rotate=90\n' >> "$cfg"
        fi
        if ! grep -q '^dtparam=cooling_fan=on' "$cfg"; then
            printf '\ndtparam=cooling_fan=on\n' >> "$cfg"
        fi
        sync
        mount -o remount,ro /boot || true

        # Re-verify before rebooting to guarantee no reboot loop
        if grep -q '^dtparam=spi=on' "$cfg" && grep -q '^dtoverlay=piscreen' "$cfg" && grep -q '^dtparam=cooling_fan=on' "$cfg"; then
            reboot
        fi
    fi
}

ensure_labwc_spi() {
    # Ensure /boot/boot-custom.sh (runs at S00 before labwc starts) exists so we NEVER restart S31emulationstation
    local bc="/boot/boot-custom.sh"
    if [ ! -f "$bc" ] || ! grep -q 'ili9486' "$bc"; then
        mount -o remount,rw /boot || return 1
        cat <<'EOF' > "$bc"
#!/bin/bash
if [ "$1" = "start" ] && [ -f /usr/bin/labwc-launch ]; then
    sed -i 's/grep -q "\^drm-rp1-"/grep -qE "^(drm-rp1-|ili9486|panel-mipi-dbi)"/' /usr/bin/labwc-launch
fi
EOF
        sync
        mount -o remount,ro /boot || true
    fi
}

case "$1" in
    start)
        ensure_spi_display_config
        ensure_labwc_spi
        iw dev wlan0 set power_save off 2>/dev/null || true
        for gov in /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor; do
            [ -w "$gov" ] && echo schedutil > "$gov" 2>/dev/null || true
        done
        # Prefer mainline hid-nintendo + kernel HIDP for 8BitDo Ultimate Switch-mode Bluetooth
        rmmod hid_nx 2>/dev/null || true
        modprobe hid-nintendo 2>/dev/null || true
        if [ -f /etc/bluetooth/input.conf ] && ! grep -q '^UserspaceHID=false' /etc/bluetooth/input.conf; then
            echo 'UserspaceHID=false' >> /etc/bluetooth/input.conf
            /etc/init.d/S32bluetooth stop >/dev/null 2>&1 || true
            sleep 1
            /etc/init.d/S32bluetooth start >/dev/null 2>&1 || true
        fi
        [ -x /userdata/system/link_usb_roms.sh ] && /userdata/system/link_usb_roms.sh >/var/log/usb-roms-link.log 2>&1
        if ! pgrep -f "/userdata/system/backglass/pi5-dashboard/api_server.py" >/dev/null 2>&1; then
            nohup python3 /userdata/system/backglass/pi5-dashboard/api_server.py >/var/log/pi5-dashboard-api.log 2>&1 &
        fi
        # On Batocera 44+ (Labwc + native C++ backglass), launch our native 480x320 Python/Pygame touch HUD on SPI-1
        if [ -f /usr/bin/labwc ] && [ -f /userdata/system/backglass/pi5-dashboard/pi5_hud.py ]; then
            if ! pgrep -f "/userdata/system/backglass/pi5-dashboard/pi5_hud.py" >/dev/null 2>&1; then
                (
                    # Wait for labwc Wayland socket + SPI-1 to be ready
                    for _ in $(seq 1 30); do
                        WSOCK="$(ls /var/run/wayland-* 2>/dev/null | grep -v '\.lock$' | head -n 1)"
                        if [ -n "$WSOCK" ]; then
                            WDISP="$(basename "$WSOCK")"
                            if XDG_RUNTIME_DIR=/var/run WAYLAND_DISPLAY="$WDISP" wlr-randr 2>/dev/null | grep -q "SPI-1"; then
                                break
                            fi
                        fi
                        sleep 1
                    done
                    sleep 2
                    batocera-backglass disable >/dev/null 2>&1 || true
                    WSOCK="$(ls /var/run/wayland-* 2>/dev/null | grep -v '\.lock$' | head -n 1)"
                    WDISP="$(basename "${WSOCK:-/var/run/wayland-0}")"
                    # Guarantee HDMI-A-1 is at 0,0 (1920x1080) and SPI-1 is at 1920,0 (15Hz, Transform 90)
                    XDG_RUNTIME_DIR=/var/run WAYLAND_DISPLAY="$WDISP" wlr-randr \
                        --output HDMI-A-1 --on --mode 1920x1080@60Hz --pos 0,0 \
                        --output SPI-1 --on --custom-mode 320x480@15Hz --transform 90 --pos 1920,0 2>/dev/null || true
                    # Relaunch EmulationStation once so it centers cleanly on HDMI-A-1 (0,0)
                    ESPID="$(pidof emulationstation 2>/dev/null || true)"
                    if [ -n "$ESPID" ]; then
                        kill -9 $ESPID 2>/dev/null || true
                        sleep 10
                        batocera-backglass disable >/dev/null 2>&1 || true
                        XDG_RUNTIME_DIR=/var/run WAYLAND_DISPLAY="$WDISP" wlr-randr \
                            --output HDMI-A-1 --on --mode 1920x1080@60Hz --pos 0,0 \
                            --output SPI-1 --on --custom-mode 320x480@15Hz --transform 90 --pos 1920,0 2>/dev/null || true
                    fi
                    XDG_RUNTIME_DIR=/var/run WAYLAND_DISPLAY="$WDISP" python3 /userdata/system/backglass/pi5-dashboard/pi5_hud.py >/var/log/pi5-hud.log 2>&1
                ) &
            fi
        fi
        ;;
    stop)
        pkill -f "/userdata/system/backglass/pi5-dashboard/api_server.py" 2>/dev/null || true
        pkill -f "/userdata/system/backglass/pi5-dashboard/pi5_hud.py" 2>/dev/null || true
        ;;
esac
