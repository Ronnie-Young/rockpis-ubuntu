#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source configs/ids
export LC_ALL=C
img=output/$IMAGE.img
r=work/root
k=output/kernel
v=$(cat "$k/release")
root=work/root.ext4
report=output/reports
mkdir -p "$report"
[[ -f $img && ! -L $img ]]
sgdisk -v "$img" | tee "$report/gpt.txt"
grep -q 'No problems found' "$report/gpt.txt"
e2fsck -fn "$root"
[[ $(blkid -p -s UUID -o value "$root") == "$ROOT_UUID" ]]
rm -rf work/check
mkdir work/check
mkdir work/check/rockchip
for file in Image boot.scr boot.cmd rock.pub rock.pwd initrd.img rockchip/rk3308-rock-pi-s{,-sdnand}.dtb; do
    debugfs -R "cat /boot/$file" "$root" > "work/check/$file"
    cmp "work/check/$file" "$r/boot/$file"
done
if [[ -e $r/boot/sdnand.on ]]; then
    debugfs -R 'cat /boot/sdnand.on' "$root" > work/check/sdnand.on
    cmp work/check/sdnand.on "$r/boot/sdnand.on"
else
    debugfs -R 'stat /boot/sdnand.on' "$root" 2>&1 | grep 'File not found'
fi
python3 scripts/layout.py
python3 tests/personalize.py "$img"
python3 -B tests/test_board_check.py
probe_sha=$(sha256sum scripts/check-rockpis.py | cut -d ' ' -f1)
grep -Fq "$probe_sha" docs/BOARD_CHECK.md
bash tests/grow.sh | tee "$report/grow.txt"
bash tests/zram.sh | tee "$report/zram.txt"
python3 -B tests/test_memory.py
python3 -B tests/test_storage.py
python3 -B tests/test_login_info.py
debugfs -R 'cat /usr/lib/rockpis/boot.sha256' "$root" > work/check/boot.sha256
(cd work/check && sha256sum Image boot.scr initrd.img rockchip/rk3308-rock-pi-s{,-sdnand}.dtb) \
    | cmp - work/check/boot.sha256
echo 'PASS five /boot files match the build manifest on the ext4 root'
dt=work/check/rockchip/rk3308-rock-pi-s.dtb
cmp "$dt" "$k/rk3308-rock-pi-s.dtb"
cmp work/check/Image "$k/Image"
grep -aFq 'armv8_cortex_a35' work/check/Image
grep -aFq 'RK3308 Cortex-A35' work/check/Image
cmp work/check/initrd.img work/initrd.img
if [[ ${SDNAND:-0} = 1 ]]; then test -f work/check/sdnand.on; else test ! -f work/check/sdnand.on; fi
dtc -q -I dtb -O dts "$dt" >"$report/board.dts"
for d in work/check/rockchip/*.dtb; do
    [[ $(fdtget "$d" / compatible) == 'radxa,rockpis rockchip,rk3308' ]]
    [[ $(fdtget -t s "$d" /arm-pmu compatible) == arm,cortex-a35-pmu ]]
    [[ $(fdtget -t u "$d" /arm-pmu interrupts) == '0 83 4 0 84 4 0 85 4 0 86 4' ]]
    [[ $(fdtget -d okay "$d" /arm-pmu status) == okay ]]
    [[ $(fdtget "$d" /chosen stdout-path) == 'serial0:1500000n8' ]]
    [[ $(fdtget "$d" /aliases serial0) == /serial@ff0a0000 ]]
    [[ $(fdtget "$d" /aliases mmc1) == /mmc@ff480000 ]]
    [[ $(fdtget "$d" /ethernet@ff4e0000 phy-mode) == rmii ]]
    [[ $(fdtget "$d" /ethernet@ff4e0000/mdio/ethernet-phy@1 reset-assert-us) == 50000 ]]
    for node in serial@ff0a0000 mmc@ff480000 mmc@ff4a0000 ethernet@ff4e0000 tsadc@ff1f0000 watchdog@ff080000; do
        [[ $(fdtget "$d" "/$node" status) == okay ]]
    done
    [[ $(fdtget "$d" /leds/blue-led label) == rockpis:blue:user ]]
    [[ $(fdtget "$d" /leds/green-led label) == rockpis:green:power ]]
    [[ $(fdtget "$d" /leds/blue-led gpios) == *' 5 0' ]]
    [[ $(fdtget "$d" /leds/green-led gpios) == *' 6 0' ]]
    if [[ $d == *-sdnand.dtb ]]; then
        [[ $(fdtget "$d" /mmc@ff490000 status) == okay ]]
        [[ $(fdtget "$d" /mmc@ff490000 bus-width) == 4 ]]
        [[ $(fdtget "$d" /mmc@ff490000 pinctrl-0) == "$(fdtget "$d" /pinctrl/emmc/emmc-bus4 phandle) "* ]]
    else
        [[ $(fdtget "$d" /mmc@ff490000 status) == disabled ]]
    fi
done
while read -r flag; do grep -qxF "CONFIG_$flag" "$k/config"; done <configs/required
(cd "$k" && sha256sum --check --quiet files.sha256)
[[ -d "$r/usr/lib/modules/$v" ]]
find "$r/usr/lib/modules/$v" -name '*.ko' -print0 | sort -z | xargs -0 -r modinfo -F vermagic > "$report/vermagic.txt"
awk -v v="$v" '$1!=v {exit 1} END {if (!NR) exit 1}' "$report/vermagic.txt"
find "$r/usr/lib/modules/$v" -name rtw88_8723ds.ko | grep -q .
test -f "$r/usr/lib/firmware/rtw88/rtw8723d_fw.bin.zst"
modinfo -b "$PWD/$r" -k "$v" -F firmware btrtl > "$report/btrtl-firmware.txt"
for name in rtl_bt/rtl8723ds_{fw,config}.bin; do
    grep -Fx "$name" "$report/btrtl-firmware.txt"
    test -s "$r/usr/lib/firmware/$name"
done
while read -r hash name; do
    case "$name" in
        rtl_bt/*) installed=usr/lib/firmware/$name ;;
        LICENSES/*) installed=usr/share/doc/rockpis-rtl8723ds/${name#*/} ;;
        *) exit 1 ;;
    esac
    debugfs -R "cat /$installed" "$root" > work/check/firmware-file
    printf '%s  %s\n' "$hash" work/check/firmware-file | sha256sum --check --status
done < manifests/rtl8723ds.sha256
echo 'PASS RTL8723DS UART firmware, config and licence in ext4'
find "$r/usr/lib/firmware" -type f -exec sha256sum {} + >"$report/firmware.sha256"
lsinitramfs work/initrd.img >"$report/initramfs.txt"
for pat in '^(\./)?init$' 'scripts/local$' 'systemd-udevd$|/udevd$|/udevadm$' 'wait-for-root$' '/fsck$' '/fsck[.]ext4$' '/e2fsck$' '/logsave$' "modules/$v/modules.builtin"; do
    grep -Eq "$pat" "$report/initramfs.txt" || { echo "initramfs missing: $pat"; exit 1; }
done
debugfs -R 'cat /etc/fstab' "$root" > "$report/fstab"
grep -F "UUID=$ROOT_UUID / ext4" "$report/fstab"
[[ $(grep -vcE '^($|#)' "$report/fstab") == 1 ]]
debugfs -R 'stat /etc/systemd/system/tmp.mount' "$root" | grep -F '/dev/null'
debugfs -R 'stat /tmp' "$root" | grep -E 'Type: directory.*Mode: +0?1777'
debugfs -R 'cat /usr/lib/rockpis/swap-mib' "$root" | grep -Fx "${SWAP_MIB:-256}"
debugfs -R 'cat /usr/lib/rockpis/grow' "$root" >work/check/grow
cmp rootfs/grow work/check/grow
debugfs -R 'cat /usr/lib/rockpis/zram' "$root" | cmp - rootfs/zram
debugfs -R 'cat /usr/sbin/set-memory' "$root" | cmp - rootfs/set-memory
debugfs -R 'cat /usr/lib/rockpis/login-info' "$root" | cmp - rootfs/login-info
debugfs -R 'cat /etc/profile.d/90-rockpis.sh' "$root" | cmp - rootfs/90-rockpis.sh
debugfs -R 'cat /etc/systemd/system/rockpis-zram.service' "$root" | cmp - rootfs/rockpis-zram.service
test ! -e "$r/etc/rockpis-memory.json"
test ! -e "$r/var/lib/rockpis-memory/swapfile"
debugfs -R 'cat /usr/lib/os-release' "$root" | grep -E '^VERSION_ID="?26[.]04"?$'
debugfs -R 'cat /var/lib/dpkg/status' "$root" > work/check/dpkg-status
debugfs -R 'ls -p /usr/bin' "$root" > work/check/bin-list
grep -Fq '/lsblk/' work/check/bin-list
grep -Fq '/getconf/' work/check/bin-list
cmp "$r/var/lib/dpkg/status" work/check/dpkg-status
if grep -Eq '^Package: (btop|v2raya|v2ray|v2ray-core|xray-core|v2ray-geo(ip|site))$' work/check/dpkg-status ||
   grep -Eq '/(btop|v2raya|v2raya_core|v2ray|xray)/' work/check/bin-list; then
    echo 'Unexpected proxy software or btop in the public image' >&2
    exit 1
fi
echo 'PASS public image excludes btop and proxy applications'
for file in usr/sbin/sshd usr/sbin/NetworkManager usr/lib/rockpis-leds/monitor usr/lib/systemd/systemd usr/sbin/usbip usr/sbin/usbipd; do
    debugfs -R "dump /$file work/elf" "$root"
    cmp "work/elf" "$r/$file"
    readelf -h work/elf | grep -F AArch64
    rm -f work/elf
done
[[ ! -s $r/etc/machine-id && ! -f $r/home/rock/.ssh/authorized_keys ]]
if compgen -G "$r/etc/ssh/ssh_host_*" >/dev/null; then exit 1; fi
test "$(stat -c %a "$r/etc/NetworkManager/system-connections/ethernet.nmconnection")" = 600
grep -q 'autoconnect=true' "$r/etc/NetworkManager/system-connections/ethernet.nmconnection"
grep -q 'method=auto' "$r/etc/NetworkManager/system-connections/ethernet.nmconnection"
[[ $(readlink "$r/etc/systemd/system/ssh.socket") == /dev/null ]]
test ! -L "$r/etc/systemd/system/ssh.service.requires/ssh.socket"
test ! -e "$r/var/lib/rockpis/ssh-seeded"
test ! -e "$r/run/rockpis-builder-ca.pem"
test -s "$r/etc/ssl/certs/ca-certificates.crt"
grep -q '^passwordauthentication yes$' "$report/sshd-effective.txt"
grep -q '^permitemptypasswords no$' "$report/sshd-effective.txt"
grep -q '^permitrootlogin no$' "$report/sshd-effective.txt"
grep -q '^PASS factory SSH password change' "$report/ssh-tests.txt"
grep -q '^PASS password-only SSH login' "$report/ssh-tests.txt"
grep -q '^PASS public-key SSH login' "$report/ssh-tests.txt"
grep -q '^PASS interactive SSH board summary' "$report/ssh-tests.txt"
debugfs -R 'cat /etc/shadow' "$root" | awk -F: '$1=="rock" && $2=="*" {ok=1} END {exit !ok}'
grep -q 'PASS MMC' "$report/led-tests.txt"
grep -q '^PASS preset routing' "$report/led-tests.txt"
grep -q '^PASS preset CLI' "$report/led-tests.txt"
grep -Fx $'rockpis-leds\t4.1.1\tarm64' "$report/packages.tsv"
debugfs -R 'cat /etc/default/rockpis-leds' "$root" >"$report/led-config.txt"
cmp "$report/led-config.txt" "$r/etc/default/rockpis-leds"
grep -Fx "MODE=${LED_MODE:-io}" "$report/led-config.txt"
grep -Fx 'AUTOSTART=1' "$report/led-config.txt"
grep -q '^PASS sudo set-leds' "$report/ssh-tests.txt"
grep -q '^PASS sudo set-hardware' "$report/ssh-tests.txt"
python3 tests/hardware.py | tee "$report/hardware-tests.txt"
test ! -e "$r/etc/rockpis-gadget"
test ! -e "$r/etc/systemd/system/multi-user.target.wants/rockpis-usbip.service"
test ! -e work/check/rockchip/extra.dtb
for name in extra extrasd; do
    debugfs -R "stat /boot/rockchip/$name.dtb" "$root" 2>&1 | grep 'File not found'
done
for file in usr/sbin/set-hardware usr/lib/rockpis/hardware/{profiles,usb}.py etc/systemd/system/rockpis-{gadget,spi,usbip}.service; do
    debugfs -R "cat /$file" "$root" | cmp - "$r/$file"
done
for dtbo in work/overlays/*.dtbo; do
    debugfs -R "cat /usr/share/rockpis-hardware/overlays/${dtbo##*/}" "$root" | cmp - "$dtbo"
done
for mod in i2c-dev spi-rockchip spidev usb_f_acm usb_f_ecm usb_f_hid usb_f_rndis usb_f_ncm usb_f_mass_storage usb_f_midi usb_f_uac1 usb_f_uac2 usbip-core vhci-hcd usbip-host ch341 cp210x ftdi_sio cdc-acm w1-gpio w1_therm; do
    modinfo -b "$PWD/$r" -k "$v" -F filename "$mod"
done
echo 'PASS installed hardware command, overlays, modules, USB/IP binaries and opt-in services'
debugfs -R 'stat /usr/sbin/rockpis-leds' "$root" | grep -F 'Type: symlink'
for file in usr/sbin/set-leds usr/lib/systemd/system/rockpis-leds.service; do
    debugfs -R "cat /$file" "$root" | cmp - "$r/$file"
done
debugfs -R 'stat /etc/systemd/system/multi-user.target.wants/rockpis-leds.service' "$root" |
    grep -F 'Type: symlink'
echo 'PASS installed ARM64 LED package, CLI, preset, unit and boot enablement in ext4'
grep -q 'Pin-Priority: -1' "$r/etc/apt/preferences.d/rockpis-boot"
if grep -Eq '^(linux-u-boot-|u-boot-|flash-kernel|linux-image-|armbian-)' "$report/packages.tsv"; then exit 1; fi
for service in NetworkManager ssh rockpis-leds rockpis-provision rockpis-grow rockpis-zram rockpis-gadget rockpis-spi; do
    test -L "$r/etc/systemd/system/multi-user.target.wants/$service.service"
done
cp "$k"/{config,inputs.sha256,compiler,release,files.sha256} "$report/"
bash scripts/verify-gateway.sh | tee "$report/gateway-tests.txt"
bash scripts/verify-drivers.sh | tee "$report/driver-tests.txt"
sha256sum "$img" >"$report/raw.sha256"
xz -T2 -5 --check=crc64 --stdout "$img" > "$img.xz.tmp"
xz --format=xz -t "$img.xz.tmp"
xz --format=xz -dc "$img.xz.tmp" | cmp - "$img"
mv "$img.xz.tmp" "$img.xz"
(cd output && sha256sum "$IMAGE.img.xz" >"$IMAGE.img.xz.sha256" && sha256sum -c "$IMAGE.img.xz.sha256" && sha256sum ./*.deb >leds.sha256)
cat "$img.xz.sha256" output/leds.sha256 | tee "$report/downloads.sha256"
cp "$img.xz.sha256" "$report/"
echo '已完成构建。已完成静态验证。等待实机测试。' | tee "$report/RESULT.txt"
