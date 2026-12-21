#!/usr/bin/env bash
set -euo pipefail
python3 scripts/stock.py
dir=work/stock
report=output/reports
raw=cache/stock/raw.img
v=4.4.143-65-rockchip-g58431d38f8f3
sgdisk -v "$raw" | tee "$report/stock-gpt.txt"
dd if="$raw" of="$dir/boot.fat" bs=1M skip=16 count=112 status=none
dd if="$raw" of="$dir/root.ext4" bs=1M skip=128 iflag=count_bytes count=815765504 status=none
mdir -i "$dir/boot.fat" -/ :: > "$report/stock-boot.txt"
while read -r sha file; do
    mcopy -o -i "$dir/boot.fat" "::/$file" "$dir/${file##*/}"
    printf '%s  %s\n' "$sha" "$dir/${file##*/}" | sha256sum -c -
done <manifests/stock-boot.sha256
dtc -q -I dtb -O dts "$dir/rk3308-uart0.dtbo" -o "$dir/rk3308-uart0.dts"
cmp "$report/stock.json" manifests/stock.json
tail -c +73 "$dir/boot.scr" | cmp - "$dir/boot.cmd"
for dt in rk3308-rock-pi-s u-boot; do dtc -q -I dtb -O dts "$dir/$dt.dtb" -o "$dir/$dt.dts"; done
(cd "$dir" && sha256sum config-* vmlinuz-* initrd.img-* rk3308-rock-pi-s.dtb rk3308-uart0.dtbo extlinux.conf boot.cmd boot.scr uEnv.txt) > "$report/stock-boot.sha256"
grep -F 'root=UUID=d99ac41e-e8cc-4c73-a420-e71f15e42042' "$dir/extlinux.conf"
grep -F 'CONFIG_RTL8723DS=m' "$dir/config-$v"
grep -F 'rockpis:blue:user' "$dir/rk3308-rock-pi-s.dts"
{
    blkid -p "$dir/root.ext4"
    for f in etc/fstab etc/default/extlinux etc/NetworkManager/NetworkManager.conf usr/lib/NetworkManager/conf.d/20-rock.conf var/lib/dpkg/info/rtl8723ds-firmware.list; do
        debugfs -R "cat /$f" "$dir/root.ext4"
    done
    debugfs -R "ls -l /usr/lib/firmware" "$dir/root.ext4"
    debugfs -R "cat /usr/lib/modules/$v/modules.dep" "$dir/root.ext4"
} >"$report/stock-network-modules.txt"
grep -q 'rtl8723ds.ko' "$report/stock-network-modules.txt"
