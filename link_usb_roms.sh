#!/bin/bash

ROMS_ROOT="/userdata/roms"

# Remove stale USB symlinks first (never touches real directories or SD ROMs)
for link in "${ROMS_ROOT}"/*/usb "${ROMS_ROOT}"/*/usb_*; do
    [ -L "$link" ] && rm -f "$link"
done

# Detect if mergerfs is already union-mounting /userdata/roms with USB roms
MERGERFS_ACTIVE=0
if grep -q " ${ROMS_ROOT} fuse\.mergerfs " /proc/mounts 2>/dev/null; then
    MERGERFS_ACTIVE=1
fi

# Find mounted USB drives containing a roms/ folder
linked=0
for media_dir in /media/*; do
    base="$(basename "$media_dir")"
    case "$base" in
        BATOCERA|SHARE|"*"|"") continue ;;
    esac
    usb_roms="${media_dir}/roms"
    [ -d "$usb_roms" ] || continue

    for src in "${usb_roms}"/*; do
        [ -d "$src" ] || continue
        name="$(basename "$src")"
        lower="$(echo "$name" | tr '[:upper:]' '[:lower:]')"

        # Skip non-ROM folders
        [ "$lower" = "bios" ] && continue

        target_sys=""
        link_name="usb"

        case "$lower" in
            genesis)          target_sys="megadrive"; link_name="usb_genesis" ;;
            genh)             target_sys="megadrive"; link_name="usb_genh" ;;
            megadrive-japan)  target_sys="megadrive"; link_name="usb_jp" ;;
            famicom)          target_sys="nes";       link_name="usb_famicom" ;;
            nesh)             target_sys="nes";       link_name="usb_nesh" ;;
            snesh)            target_sys="snes";      link_name="usb_snesh" ;;
            cps1)             target_sys="fbneo";     link_name="usb_cps1" ;;
            cps2)             target_sys="fbneo";     link_name="usb_cps2" ;;
            *)
                # When mergerfs is active, same-named folders are already merged directly!
                if [ "$MERGERFS_ACTIVE" -eq 0 ]; then
                    if [ -d "${ROMS_ROOT}/${name}" ]; then
                        target_sys="$name"
                    elif [ -d "${ROMS_ROOT}/${lower}" ]; then
                        target_sys="$lower"
                    fi
                fi
                ;;
        esac

        if [ -n "$target_sys" ] && [ -d "${ROMS_ROOT}/${target_sys}" ]; then
            ln -sfn "$src" "${ROMS_ROOT}/${target_sys}/${link_name}"
            linked=$((linked + 1))
        fi
    done
done

echo "USB ROM symlinks active: ${linked} (mergerfs=${MERGERFS_ACTIVE})"
