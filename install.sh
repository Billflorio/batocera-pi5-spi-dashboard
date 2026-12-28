#!/bin/sh
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
TARGET_DIR="/userdata/system/backglass/pi5-dashboard"

echo "Installing pi5-dashboard to ${TARGET_DIR}..."
mkdir -p "${TARGET_DIR}"
cp "${SCRIPT_DIR}/pi5-dashboard/api_server.py" "${TARGET_DIR}/"
cp "${SCRIPT_DIR}/pi5-dashboard/pi5_hud.py" "${TARGET_DIR}/"
cp "${SCRIPT_DIR}/pi5-dashboard/health_check.sh" "${TARGET_DIR}/"
cp "${SCRIPT_DIR}/pi5-dashboard/index.htm" "${TARGET_DIR}/"
cp "${SCRIPT_DIR}/pi5-dashboard/dashboard.css" "${TARGET_DIR}/"
cp "${SCRIPT_DIR}/pi5-dashboard/dashboard.js" "${TARGET_DIR}/"
chmod +x "${TARGET_DIR}/api_server.py" "${TARGET_DIR}/pi5_hud.py" "${TARGET_DIR}/health_check.sh"

echo "Installing boot startup hook..."
if [ -d /userdata/system/services ] || command -v batocera-services >/dev/null 2>&1; then
    # Batocera 44+: use a single user service (avoid duplicate custom.sh / custom_service instances)
    mkdir -p /userdata/system/services
    cp "${SCRIPT_DIR}/custom.sh" /userdata/system/services/pi5_dashboard
    chmod +x /userdata/system/services/pi5_dashboard
    batocera-services disable custom_service 2>/dev/null || true
    rm -f /userdata/system/services/custom_service /userdata/system/custom.sh
    batocera-services enable pi5_dashboard 2>/dev/null || true
else
    cp "${SCRIPT_DIR}/custom.sh" /userdata/system/custom.sh
    chmod +x /userdata/system/custom.sh
fi

echo "Configuring /boot/config.txt and /boot/boot-custom.sh..."
mount -o remount,rw /boot
[ ! -f /boot/config.txt.bak ] && cp /boot/config.txt /boot/config.txt.bak
sed -i 's/^#dtparam=spi=on/dtparam=spi=on/' /boot/config.txt
if ! grep -q '^dtoverlay=piscreen' /boot/config.txt; then
    printf '\ndtoverlay=piscreen,drm,speed=18000000,rotate=90\n' >> /boot/config.txt
fi
if ! grep -q '^dtparam=cooling_fan=on' /boot/config.txt; then
    printf '\ndtparam=cooling_fan=on\n' >> /boot/config.txt
fi
if [ -f "${SCRIPT_DIR}/boot-custom.sh" ]; then
    cp "${SCRIPT_DIR}/boot-custom.sh" /boot/boot-custom.sh
    chmod +x /boot/boot-custom.sh
fi
sync
mount -o remount,ro /boot

echo "Configuring Batocera dual-screen backglass settings..."
batocera-settings-set global.videooutput HDMI-A-1
batocera-settings-set global.videooutput2 SPI-1
batocera-settings-set display.rotate 0
if [ -f /usr/bin/labwc ]; then
    # Batocera 44 (Labwc): batocera-resolution maps 3 -> wlr-randr --transform 90
    batocera-settings-set display.rotate2.SPI-1 3
else
    batocera-settings-set display.rotate2.SPI-1 1
fi
batocera-settings-set backglass.theme pi5-dashboard

echo "Done! Reboot your Raspberry Pi 5 to activate."
