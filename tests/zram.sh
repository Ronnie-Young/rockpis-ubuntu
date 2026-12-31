#!/usr/bin/env bash
# Exercise the installed algorithm with ordinary fixture files only.
set -euo pipefail
t=$(mktemp -d "$PWD/work/test-zram.XXXXXXXX")
trap 'rm -rf -- "$t"' EXIT
sed -e "s|/proc/|$t/|g" -e "s|/sys/block/zram0/|$t/|g" \
    -e "s|/dev/zram0|$t/device|g" rootfs/zram > "$t/init"
printf '%s\n' '#!/bin/sh' 'exit 1' > "$t/modprobe"
cat > "$t/mkswap" <<'SH'
#!/bin/sh
set -eu
test "$1" = "$fixture/device"
echo mkswap >> "$fixture/trace"
SH
cat > "$t/swapon" <<'SH'
#!/bin/sh
set -eu
test "$*" = "-p 100 $fixture/device"
echo swapon >> "$fixture/trace"
echo "$fixture/device partition 0 0 100" > "$fixture/swaps"
SH
chmod +x "$t/mkswap" "$t/swapon" "$t/modprobe"
export PATH="$t:$PATH" fixture="$t"
for mem in 234496 393215 393216 497050; do
    echo 0 > "$t/disksize"
    echo 'lzo lz4' > "$t/comp_algorithm"
    echo "MemTotal: $mem kB" > "$t/meminfo"
    : > "$t/trace"
    : > "$t/swaps"
    sh "$t/init"
    sh "$t/init"
    printf 'mkswap\nswapon\n' | cmp - "$t/trace"
    expected=128
    if (( mem >= 393216 )); then expected=256; fi
    [[ $(cat "$t/disksize") == $((expected * 1048576 + $(getconf PAGESIZE))) ]]
    [[ $(cat "$t/comp_algorithm") == lz4 ]]
done
echo 0 > "$t/disksize"
: > "$t/swaps"
sh "$t/init" 320 160
[[ $(cat "$t/mem_limit") == $((160 * 1048576)) ]]
[[ $(cat "$t/disksize") == $((320 * 1048576 + $(getconf PAGESIZE))) ]]
: > "$t/swaps"
: > "$t/trace"
if sh "$t/init" 320 2>/dev/null; then exit 1; fi
echo 0 > "$t/disksize"
if sh "$t/init" 900 2>/dev/null; then exit 1; fi
if sh "$t/init" 128 129 2>/dev/null; then exit 1; fi
echo /dev/test > "$t/backing_dev"
if sh "$t/init" 128 2>/dev/null; then exit 1; fi
[[ ! -s $t/trace ]]
echo 'PASS usable zram 128/256 MiB, swap header, LZ4 and idempotent activation'
