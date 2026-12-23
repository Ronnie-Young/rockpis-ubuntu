#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source configs/ids
[[ $EUID == 0 && -d work/root && -s work/initrd.img && ! -L work && ! -L output ]]
[[ -f work/stock/trust.img && -f output/kernel/files.sha256 ]]
sha256sum --check output/kernel/inputs.sha256
(cd output/kernel && sha256sum --check --quiet files.sha256)
mkdir -p output/reports work/fat/rockchip
fat=work/boot.fat
root=work/root.ext4
img="output/$IMAGE.img"
for file in "$fat" "$root" "$img"; do
    [[ ! -L $file && ( ! -e $file || -f $file ) ]]
    rm -f -- "$file"
done
cp output/kernel/Image work/fat/
cp work/initrd.img work/fat/
dt=work/fat/rockchip/rk3308-rock-pi-s
cp output/kernel/rk3308-rock-pi-s.dtb "$dt.dtb"
scripts/sdnand.sh "$dt.dtb" "$dt-sdnand.dtb"
sed "s/@ROOT_PART@/$ROOT_PART/g" configs/boot.cmd >work/fat/boot.cmd
mkimage -C none -A arm -T script -n 'ROCK Pi S V1.3' -d work/fat/boot.cmd work/fat/boot.scr
# initrd and boot.scr can vary between builds. Keep their reference on ext4.
(cd work/fat && sha256sum Image boot.scr initrd.img rockchip/rk3308-rock-pi-s{,-sdnand}.dtb) \
    >work/root/usr/lib/rockpis/boot.sha256
# Each optional login seed has a dedicated cluster and is blank in the public image.
for seed in rock.pub rock.pwd; do printf '%2047s\n' '' >"work/fat/$seed"; done
# FAT16 with 64 MiB of usable data, 32768 clusters of 2 KiB.
# One MiB of metadata = 1752 reserved + 2 x 132 FAT + 32 root sectors.
truncate -s $(( (ROOT_START - 32768) * 512 )) "$fat"
mkfs.fat -F 16 -S 512 -s 4 -R 1752 -f 2 -r 512 -g 64/32 -h 32768 -n BOOT -i "${BOOT_UUID/-/}" "$fat"
mcopy -i "$fat" -s work/fat/{boot.scr,boot.cmd,rock.pub,rock.pwd,Image,initrd.img,rockchip} ::/
if [[ ${SDNAND:-0} == 1 ]]; then
    echo 'Enable only the optional four-bit onboard device' >work/sdnand.on
    mcopy -i "$fat" work/sdnand.on ::/
fi
mdir -i "$fat" -/ :: | tee output/reports/boot-list.txt
truncate -s 1536M "$root"
mkfs.ext4 -q -m 1 -F -L rootfs -U "$ROOT_UUID" -b 4096 -E lazy_itable_init=0,lazy_journal_init=0 -d work/root "$root"
truncate -s $(( (ROOT_START+1536*2048+33)*512 )) "$img"
sgdisk -o -a 1 -U "$DISK_GUID" -n "1:32768:$((ROOT_START-1))" -c 1:boot -t 1:ef00 -u "1:$BOOT_PART" \
    -n "2:$ROOT_START:0" -c 2:rootfs -t 2:8300 -u "2:$ROOT_PART" "$img"
python3 - "$img" "$ROOT_START" <<'PY'
import shutil,sys
from pathlib import Path
sys.path.insert(0,'scripts')
from stock import REGIONS, gpt, digest, require
img=Path(sys.argv[1])
layout=gpt(img, root_start=int(sys.argv[2]))
with img.open('r+b') as f:
    for name,(off,size,sha) in REGIONS.items():
        data=(Path('work/stock')/name).read_bytes()
        require(len(data)==size and digest(data)==sha, name)
        f.seek(off)
        f.write(data)
    for name,path in [('boot','work/boot.fat'),('rootfs','work/root.ext4')]:
        p=layout[name]
        require(Path(path).stat().st_size==512*(p['end']-p['start']+1),name)
        f.seek(p['start']*512)
        with open(path,'rb') as src: shutil.copyfileobj(src,f,1048576)
PY
