#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
pkg=work/led-package
dir=packages/rockpis-leds
testdir=work/led-test
rm -rf -- "$pkg" "$testdir"
mkdir -p "$pkg/DEBIAN" "$testdir" output/reports
opts=(-O2 -std=c11 -Wall -Wextra -Werror -D_FORTIFY_SOURCE=2 -fstack-protector-strong -fPIE -pie "-Wl,-z,relro,-z,now")
gcc "${opts[@]}" -o "$testdir/test" tests/leds.c
gcc "${opts[@]}" '-DSYS="./sys"' '-DCONF="./config"' -o "$testdir/mock" "$dir/monitor.c"
cp "$dir/default" "$testdir/config"
(
  cd "$testdir"
  mkdir -p sys/{class/leds/rockpis:{blue:user,green:power},class/block/mmcblk1,dev/block,devices/block/{mmcblk0/mmcblk0p{1,2},mmcblk1/mmcblk1p2,dm-0}}
  for d in 0:1 0:2 1:2; do
    disk=mmcblk${d%:*}
    n=${d#*:}
    p=devices/block/$disk/${disk}p$n
    touch "sys/$p/partition"
    ln -s "../../$p" "sys/dev/block/179:$(("${d%:*}"*8+n))"
  done
  ln -s ../../devices/block/dm-0 sys/dev/block/253:0
  echo '4 5 123 8 7 1 456 99 100 2 8' >sys/class/block/mmcblk1/stat
  ./test
  bash ../../tests/led-modes.sh
) | tee output/reports/led-tests.txt
cc=gcc
if [[ $(uname -m) == x86_64 ]]; then cc=aarch64-linux-gnu-gcc; fi
mkdir -p "$pkg/usr/lib/rockpis-leds"
"$cc" "${opts[@]}" -s -o "$pkg/usr/lib/rockpis-leds/monitor" "$dir/monitor.c"
install -Dm755 "$dir/rockpis-leds" "$pkg/usr/sbin/set-leds"
ln -s set-leds "$pkg/usr/sbin/rockpis-leds"
install -Dm644 "$dir/default" "$pkg/etc/default/rockpis-leds"
install -Dm644 "$dir/rockpis-leds.service" "$pkg/usr/lib/systemd/system/rockpis-leds.service"
install -m755 "$dir/postinst" "$dir/prerm" "$pkg/DEBIAN/"
echo /etc/default/rockpis-leds > "$pkg/DEBIAN/conffiles"
cat > "$pkg/DEBIAN/control" <<'CONTROL'
Package: rockpis-leds
Version: 4.1.1
Architecture: arm64
Section: utils
Priority: optional
Maintainer: ROCK Pi S Ubuntu project <50387055+Ronnie-Young@users.noreply.github.com>
Depends: libc6 (>= 2.34), systemd, kmod
Description: Configurable LED presets and microSD activity for Radxa ROCK Pi S
CONTROL
dpkg-deb --root-owner-group --build "$pkg" output/
(cd output && sha256sum ./rockpis-leds_*_arm64.deb >leds.sha256)
