#!/bin/bash
# Runs at S00 (before labwc-launch and S31emulationstation) on Batocera 44+
# 1) Adds ili9486 / panel-mipi-dbi to WLR_DRM_DEVICES cleanly with zero restarts.
# 2) Adds ToggleFullscreen to labwc's emulationstation rule so ES always opens at
#    (0,0) full-screen on HDMI-A-1 instead of offset (720,380) when SPI-1 enumerates first.
if [ "$1" = "start" ]; then
    if [ -f /usr/bin/labwc-launch ]; then
        sed -i 's/grep -q "\^drm-rp1-"/grep -qE "^(drm-rp1-|ili9486|panel-mipi-dbi)"/' /usr/bin/labwc-launch
    fi
    RULES="/usr/share/batocera/labwc/_global.labwc-rules.yml"
    if [ -f "$RULES" ] && ! grep -q 'ToggleFullscreen' "$RULES"; then
        sed -i '/- identifier: emulationstation/,/- identifier: batocera-backglass-window/{
            /- name: MoveToOutput/{
                n
                s/output: primary/output: primary\n      - name: ToggleFullscreen/
            }
        }' "$RULES"
    fi
fi
