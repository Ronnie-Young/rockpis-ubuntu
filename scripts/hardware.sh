#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
r=work/root
test -d "$r/usr/sbin"
scripts/usbip.sh
rm -rf -- work/overlays
python3 scripts/overlays.py
h=$r/usr/share/rockpis-hardware
install -Dm755 hardware/ctl.py "$r/usr/sbin/set-hardware"
install -d "$r/usr/lib/rockpis/hardware" "$h/overlays" "$r/etc/modules-load.d" "$r/var/lib/rockpis"
install -m644 hardware/{profiles,usb}.py "$r/usr/lib/rockpis/hardware/"
install -m644 configs/ids "$h/"
install -m644 work/overlays/*.dtbo "$h/overlays/"
install -m644 hardware/*.service "$r/etc/systemd/system/"
install -m600 hardware/usb.nmconnection "$r/etc/NetworkManager/system-connections/"
echo i2c-dev > "$r/etc/modules-load.d/rockpis-i2c.conf"
# Isolated read-only demo volume. Do not export any existing partition.
share=$r/var/lib/rockpis/usb-share.img
mkfs.fat -C -n ROCKPIS "$share" 2048
printf 'ROCK Pi S V1.3 USB Gadget\r\nRead-only demo volume\r\n' >work/README.TXT
mcopy -i "$share" work/README.TXT ::/README.TXT
chmod 600 "$share"
fsck.fat -n "$share"
