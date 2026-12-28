#!/bin/bash
# Runs at S00 (before labwc-launch and S31emulationstation) on Batocera 44+
# Adds ili9486 / panel-mipi-dbi to WLR_DRM_DEVICES cleanly with zero restarts.
if [ "$1" = "start" ] && [ -f /usr/bin/labwc-launch ]; then
    sed -i 's/grep -q "\^drm-rp1-"/grep -qE "^(drm-rp1-|ili9486|panel-mipi-dbi)"/' /usr/bin/labwc-launch
fi
