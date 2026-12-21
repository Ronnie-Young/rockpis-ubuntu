#!/usr/bin/env bash
set -euo pipefail
source configs/ids
# Test exact grow script with controlled fake sysfs and stub disk commands.
# The real partitioner is tested separately on a sparse regular file below.
t=$PWD/work/test-grow
rm -rf -- "$t"
p=$t/ff480000.mmc/mmc_host/mmc1/block/mmcblk1/mmcblk1p2
mkdir -p "$p" "$t/bin"
echo 2 > "$p/partition"
echo 262144 > "$p/start"
echo 500000 > "$p/size"
sed -e "s|^state=.*|state=$t/state|" -e "s|^p=.*|p=$p|" -e "s|/run/rockpis-grow.log|$t/grow.log|" \
    -e "s/@ROOT_PART@/$ROOT_PART/g;s/@BOOT_PART@/$BOOT_PART/g;s/@ROOT_UUID@/$ROOT_UUID/g" rootfs/grow > "$t/test"
cat >"$t/bin/stub" <<'SH'
#!/bin/bash
set -eu
case ${0##*/} in
    findmnt) echo 179:10 ;;
    lsblk)
        [[ $# == 4 && $1 == -nr && $2 == -o && $3 == TYPE && $4 == /dev/mmcblk1 ]] || exit 2
        printf 'disk\npart\npart\n'
        if [[ ${EXTRA_PART:-0} == 1 ]]; then echo part; fi
        if [[ ${FAIL_LIST:-0} == 1 ]]; then exit 1; fi ;;
    blkid)
        case "$2:$5" in
            UUID:/dev/mmcblk1p2) echo "$ROOT_UUID";;
            PARTUUID:/dev/mmcblk1p2) echo "$ROOT_PART";;
            PARTUUID:/dev/mmcblk1p1) echo "$BOOT_PART";;
            *) exit 1;;
        esac ;;
    blockdev) if [[ $1 == --getsz ]]; then echo 1062177; else echo 512; fi ;;
    growpart) echo 800000 > "$fixture/size"; echo grow >> "$trace";;
    sgdisk) echo relocate >> "$trace";;
    partx|udevadm|sync) : ;;
    resize2fs) echo resize >> "$trace";;
    *) exit 1;;
esac
SH
chmod 755 "$t/bin/stub"
for tool in findmnt lsblk blkid blockdev growpart sgdisk partx udevadm sync resize2fs; do
    ln -s stub "$t/bin/$tool"
done
(
    export PATH="$t/bin:$PATH" ROOT_UUID ROOT_PART BOOT_PART fixture="$p" trace="$t/trace"
    sed 's|ff480000.mmc/mmc_host|ff490000.mmc/mmc_host|' "$t/test" > "$t/reject"
    if bash "$t/reject"; then exit 1; fi
    if EXTRA_PART=1 bash "$t/test"; then exit 1; fi
    if FAIL_LIST=1 bash "$t/test"; then exit 1; fi
    test ! -e "$trace"
    test ! -e "$t/state/grown"
    bash "$t/test"
    bash "$t/test"
    printf 'relocate\ngrow\nresize\n' | cmp - "$trace"
    # Simulate loss of power after partition expansion, before marker.
    rm -f "$t/state/grown"
    bash "$t/test"
    printf 'relocate\ngrow\nresize\nresize\n' | cmp - "$trace"
)
file="$t/sparse.img"
truncate -s 192M "$file"
sgdisk -o -a 1 -U "$DISK_GUID" -n 1:32768:262143 -c 1:boot -t 1:ef00 -u "1:$BOOT_PART" \
    -n 2:262144:0 -c 2:rootfs -t 2:8300 -u "2:$ROOT_PART" "$file"
truncate -s 256M "$file"
sgdisk -e "$file"
growpart --fudge 0 --update=off "$file" 2
PYTHONPATH=scripts python3 - "$file" "$ROOT_PART" <<'PY'
import sys
from pathlib import Path
from stock import gpt,require
layout=gpt(Path(sys.argv[1]))
require(layout['rootfs']['partuuid']==sys.argv[2], 'growth changed UUID')
PY
echo 'PASS lsblk arguments, reject SD NAND, extra partition and partial listing, retry growth, interrupted resize, sparse GPT growth'
