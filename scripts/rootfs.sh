#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=configs/ids
source configs/ids
base=ubuntu-base-26.04.1-base-arm64.tar.gz
scripts/download.sh "cache/$base" 5a1906794ced63a71a8119c3f211ef5f0bbe0a243001b4bbd41fdf80c5b219fd \
    "https://cdimage.ubuntu.com/ubuntu-base/releases/26.04/release/$base"
# The Ubuntu snapshot lacks the H5 (UART) firmware requested by btrtl.
fw_rev=8731ca921dd587957ab9bf262b74a45e30c119ba
fw_cache=cache/rtl8723ds
while read -r hash name; do
    scripts/download.sh "$fw_cache/$name" "$hash" \
        "https://raw.githubusercontent.com/kernelorg-mirror/linux_kernel_git_firmware_linux-firmware/$fw_rev/$name" ||
    scripts/download.sh "$fw_cache/$name" "$hash" \
        "https://raw.githubusercontent.com/balena-os/linux-firmware/$fw_rev/$name"
done < manifests/rtl8723ds.sha256
deb=installer_debian_arm64_2.5.18.deb
while read -r hash name; do
    scripts/download.sh "cache/$name" "$hash" "https://github.com/v2rayA/v2rayA/releases/download/v2.5.18/$name"
done < manifests/v2raya.sha256
[[ $(tr -d '[:space:]' < "cache/$deb.sha256.txt") == "$(sha256sum "cache/$deb" | cut -d' ' -f1)" ]]
[[ $(dpkg-deb -f "cache/$deb" Package) == v2raya ]]
[[ $(dpkg-deb -f "cache/$deb" Architecture) == arm64 ]]
[[ $(dpkg-deb -f "cache/$deb" Version) == 2.5.18 ]]
[[ ${1:-} != fetch ]] || exit 0
led_pkg=output/rockpis-leds_4.1.1_arm64.deb
[[ $EUID == 0 && -d output/kernel/modules && -f $led_pkg ]]
r=$PWD/work/root
[[ ! -L work && ! -L $r ]]
if findmnt -rn -o TARGET | grep -F "$r/" >/dev/null; then echo 'Unexpected mounts' >&2; exit 1; fi
[[ ! -d $r ]] || ! mountpoint -q "$r" || exit 1
rm -rf --one-file-system "$r"
mkdir -p "$r" output/reports
tar --numeric-owner -xzf "cache/$base" -C "$r"
depot=$r/tmp/rockpis-build
mkdir -p "$depot" "$r"/{dev,proc,sys,run,boot}
cp -r rootfs/. "$depot/"
cp "$led_pkg" "$depot/"
cp "cache/$deb" "$depot/"
cp -r gateway "$depot/"
cp scripts/check-rockpis.py configs/gateway.modules "$depot/"
# Keep the full GW1 runtime contract, including nft expressions and the ABI.
{
    grep '^CONFIG_' output/kernel/gateway.config
    sed 's/^/CONFIG_/' output/kernel/gateway.required
} > "$depot/gateway.required"
cp scripts/rockpis-driver-test configs/expansion.required configs/expansion.modules "$depot/"
cp tests/gateway-https.sh "$depot/"
touch "$depot/target"
sed -i "s/@ROOT_PART@/$ROOT_PART/g;s/@ROOT_UUID@/$ROOT_UUID/g;s/@BOOT_PART@/$BOOT_PART/g;s/@ROOT_START@/$ROOT_START/g" "$depot/grow"
cat >"$r/etc/fstab" <<EOF
UUID=$ROOT_UUID / ext4 defaults,noatime,errors=remount-ro 0 1
UUID=$BOOT_UUID /boot vfat ro,nofail,noexec,nodev,nosuid,umask=0077,x-systemd.device-timeout=10s 0 0
EOF
rm -f "$r/etc/resolv.conf"
cp -L /etc/resolv.conf "$r/etc/resolv.conf"
if [[ $(uname -m) = x86_64 ]]; then
    test -e /proc/sys/fs/binfmt_misc/qemu-aarch64
    grep -q 'flags:.*F' /proc/sys/fs/binfmt_misc/qemu-aarch64
fi
# This script runs in a private mount namespace. No host block devices are passed in.
cleanup() {
    for path in boot dev/pts dev/shm dev/null dev/urandom dev/random dev/zero dev/tty dev proc sys run; do
        if mountpoint -q "$r/$path"; then umount "$r/$path"; fi
    done
}
trap cleanup EXIT
mount_target() {
    mount -t tmpfs tmpfs "$r/dev"
    mount -t tmpfs tmpfs "$r/run"
    mount -t proc -o nosuid,nodev,noexec proc "$r/proc"
    mount -t sysfs -o ro,nosuid,nodev,noexec sysfs "$r/sys"
    for dev in null zero urandom random tty; do
        touch "$r/dev/$dev"
        mount --bind "/dev/$dev" "$r/dev/$dev"
    done
    mkdir -p "$r/dev"/{pts,shm}
    mount -t devpts devpts -o newinstance,ptmxmode=0666,mode=0620,gid=5 "$r/dev/pts"
    ln -s pts/ptmx "$r/dev/ptmx"
    ln -s /proc/self/fd "$r/dev/fd"
    mount -t tmpfs tmpfs "$r/dev/shm"
}
mount_target
# Keep the runner's CA bundle out of the finished filesystem.
install -m0644 /etc/ssl/certs/ca-certificates.crt "$r/run/rockpis-builder-ca.pem"
test -s "$r/run/rockpis-builder-ca.pem"
target() {
    env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME=/root LC_ALL=C.UTF-8 \
        SYSTEMD_OFFLINE=1 chroot "$r" "$@"
}
# These two UART Bluetooth files are not in the snapshot firmware package.
# Install them before configure so its firmware assertions cover the final set.
for name in rtl8723ds_fw.bin rtl8723ds_config.bin; do
    install -Dm644 "$fw_cache/rtl_bt/$name" "$r/usr/lib/firmware/rtl_bt/$name"
done
install -Dm644 "$fw_cache/LICENSES/LICENCE.rtlwifi-firmware.txt" \
    "$r/usr/share/doc/rockpis-rtl8723ds/LICENCE.rtlwifi-firmware.txt"
target /bin/bash /tmp/rockpis-build/configure
target systemd-analyze verify --man=no rockpis-gateway.service rockpis-dns.service v2raya.service
target /usr/sbin/rockpis-gateway --help
target /usr/sbin/rockpis-gateway-check --help
target /usr/sbin/rockpis-check --help
target /usr/sbin/rockpis-gateway-test --help
target /usr/sbin/rockpis-driver-test --help
# Disposable host-kernel probe. The runner may lack netfilter modules. Never
# report this as a target test, and do not ignore syntax errors in the guard.
probe=output/reports/runner-netns.txt
if unshare --net chroot "$r" /usr/sbin/rockpis-gateway-test --builder >"$probe" 2>&1; then
    echo 'PASS isolated probe on the CI host kernel only' >>"$probe"
elif grep -Eqi 'syntax error|unexpected |conflicting protocols|datatype mismatch|No symbol type information' "$probe"; then
    cat "$probe"; exit 1
else
    echo 'UNVERIFIED runner probe failed. Retest with sudo rockpis-gateway-test on GW2.' >>"$probe"
fi
cat "$probe"
# Run version probes in a private network namespace without touching the board or runner rules.
unshare --net chroot "$r" /usr/bin/v2raya --version >output/reports/v2raya-version.txt 2>&1
unshare --net chroot "$r" /usr/bin/v2raya_core version >>output/reports/v2raya-version.txt 2>&1
cat output/reports/v2raya-version.txt
grep -Eq '^V2RAYA_CORE v?2[.]5[.]18( |$)' output/reports/v2raya-version.txt
grep -v '^V2RAYA_CORE ' output/reports/v2raya-version.txt | grep -E '(^|[^[:digit:]])2[.]5[.]18([^[:digit:]]|$)'
# Check the actual target option parser without giving it a physical device.
target lsblk -nr -o TYPE --version
scripts/hardware.sh
target systemctl enable rockpis-gadget.service rockpis-spi.service
target systemctl list-unit-files --state=enabled > "$depot/enabled.txt"
if grep -Eq '^(wg-quick(@[^[:space:]]+)?|wireguard|ModemManager)[.]service[[:space:]]|^wg-quick[.]target[[:space:]]' "$depot/enabled.txt"; then
    echo 'Unexpected enabled WireGuard or modem unit' >&2
    exit 1
fi
[[ -d $r/etc/wireguard && ! -L $r/etc/wireguard ]]
[[ -z $(find "$r/etc/wireguard" -mindepth 1 -print -quit) ]]
target usbip version
target usbipd --version
target python3 -B -c 'import gpiod, spidev, smbus'
target /usr/sbin/set-hardware list | tee output/reports/hardware-menu.txt
for cmd in gpioinfo gpioget gpioset i2cdetect spi-config spi-pipe sensors iio_info arecord aplay fdtoverlay fdtget fdtput; do
    # $1 is a positional parameter inside the target chroot.
    # shellcheck disable=SC2016
    target /bin/sh -c 'command -v "$1"' sh "$cmd"
done
for cmd in mkfs.exfat fsck.exfat wg; do
    # $1 is a positional parameter inside the target chroot.
    # shellcheck disable=SC2016
    target /bin/sh -c 'command -v "$1"' sh "$cmd"
done
target wg --version
# Only use a canonical name returned by the installed monitor in the image.
mode=$(target /usr/lib/rockpis-leds/monitor resolve "${LED_MODE:-io}")
[[ $mode == "${LED_MODE:-io}" ]]
sed -i "s/^MODE=.*/MODE=$mode/" "$r/etc/default/rockpis-leds"
target /usr/sbin/set-leds modes
[[ $(target /usr/sbin/set-leds mode) == "$mode" ]]
[[ $(target /usr/local/sbin/rockpis-leds mode) == "$mode" ]]
cp "$depot"/{apt-policy.txt,packages.tsv,gw2-packages.tsv,sshd-effective.txt,enabled.txt,driver-test-help.txt} output/reports/
release=$(cat output/kernel/release)
cp -a output/kernel/modules/lib/modules "$r/usr/lib/"
mkdir -p "$r/etc/initramfs-tools/conf.d"
install -m644 output/kernel/config "$r/boot/config-$release"
install -m644 output/kernel/System.map "$r/boot/System.map-$release"
target depmod -a "$release"
# The UUID in fstab does not exist on the runner. Tell the Ubuntu fsck hook
# which checker to pack instead of probing the builder for a root device.
printf '%s\n' MODULES=list COMPRESS=gzip BUSYBOX=y FSTYPE=ext4 >"$r/etc/initramfs-tools/conf.d/rockpis"
echo RESUME=none > "$r/etc/initramfs-tools/conf.d/resume"
target mkinitramfs -o /boot/initrd.img "$release"
cp "$r/boot/initrd.img" work/initrd.img
rm -f "$r/boot/initrd.img" "$r/boot/config-$release" "$r/boot/System.map-$release"
target systemd-analyze verify --man=no ssh.service NetworkManager.service rockpis-leds.service rockpis-grow.service rockpis-provision.service rockpis-zram.service rockpis-gadget.service rockpis-spi.service rockpis-usbip.service
# Login tests modify shadow and SSH credentials only in a throwaway copy.
cleanup
real=$r
r=$(mktemp -d "$PWD/work/provision-check.XXXXXXXX")
cp -a --reflink=auto "$real/." "$r/"
chmod 755 "$r"
mount_target
touch "$r/run/test-copy"
mount -t tmpfs tmpfs "$r/boot"
env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME=/root LC_ALL=C.UTF-8 SYSTEMD_OFFLINE=1 \
    unshare --net chroot "$r" /bin/bash /tmp/rockpis-build/test-provision | tee output/reports/ssh-tests.txt
cleanup
trap - EXIT
rm -rf --one-file-system -- "$r"
r=$real
rm -rf -- "$depot"
test ! -s "$r/etc/machine-id"
! compgen -G "$r/etc/ssh/ssh_host_*" >/dev/null || exit 1
test ! -e "$r/home/rock/.ssh/authorized_keys"
du -sh "$r"
