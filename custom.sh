#!/bin/bash

case "$1" in
    start)
        if ! pgrep -f "/userdata/system/backglass/pi5-dashboard/api_server.py" >/dev/null 2>&1; then
            nohup python3 /userdata/system/backglass/pi5-dashboard/api_server.py >/var/log/pi5-dashboard-api.log 2>&1 &
        fi
        ;;
    stop)
        pkill -f "/userdata/system/backglass/pi5-dashboard/api_server.py" 2>/dev/null || true
        ;;
esac
