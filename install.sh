#!/bin/sh
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
TARGET_DIR="/userdata/system/backglass/pi5-dashboard"

echo "Installing pi5-dashboard to ${TARGET_DIR}..."
mkdir -p "${TARGET_DIR}"
cp "${SCRIPT_DIR}/pi5-dashboard/api_server.py" "${TARGET_DIR}/"
cp "${SCRIPT_DIR}/pi5-dashboard/index.htm" "${TARGET_DIR}/"
cp "${SCRIPT_DIR}/pi5-dashboard/dashboard.css" "${TARGET_DIR}/"
cp "${SCRIPT_DIR}/pi5-dashboard/dashboard.js" "${TARGET_DIR}/"
chmod +x "${TARGET_DIR}/api_server.py"

echo "Installing boot startup hook..."
cp "${SCRIPT_DIR}/custom.sh" /userdata/system/custom.sh
chmod +x /userdata/system/custom.sh
if [ -d /userdata/system/services ] || command -v batocera-services >/dev/null 2>&1; then
    mkdir -p /userdata/system/services
    cp "${SCRIPT_DIR}/custom.sh" /userdata/system/services/pi5_dashboard
    chmod +x /userdata/system/services/pi5_dashboard
    batocera-services enable pi5_dashboard 2>/dev/null || true
fi

echo "Configuring /boot/config.txt for SPI + piscreen DRM..."
mount -o remount,rw /boot
[ ! -f /boot/config.txt.bak ] && cp /boot/config.txt /boot/config.txt.bak
sed -i 's/^#dtparam=spi=on/dtparam=spi=on/' /boot/config.txt
if ! grep -q '^dtoverlay=piscreen' /boot/config.txt; then
    printf '\ndtoverlay=piscreen,drm,speed=18000000,rotate=90\n' >> /boot/config.txt
fi
sync
mount -o remount,ro /boot

echo "Configuring Batocera dual-screen backglass settings..."
batocera-settings-set global.videooutput HDMI-A-1
batocera-settings-set global.videooutput2 SPI-1
batocera-settings-set display.rotate 0
batocera-settings-set display.rotate2.SPI-1 1
batocera-settings-set backglass.theme pi5-dashboard

echo "Done! Reboot your Raspberry Pi 5 to activate."
