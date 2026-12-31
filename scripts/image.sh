#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
source configs/ids
[[ $EUID == 0 && -d work/root && -s work/initrd.img && ! -L work && ! -L output ]]
[[ -f work/stock/trust.img && -f output/kernel/files.sha256 ]]
sha256sum --check output/kernel/inputs.sha256
(cd output/kernel && sha256sum --check --quiet files.sha256)
boot=work/root/boot
mkdir -p output/reports "$boot/rockchip"
chmod 755 "$boot" work/root
root=work/root.ext4
img="output/$IMAGE.img"
[[ ! -L $img && ( ! -e $img || -f $img ) ]]
install -m644 output/kernel/Image work/initrd.img "$boot/"
dt=$boot/rockchip/rk3308-rock-pi-s
cp output/kernel/rk3308-rock-pi-s.dtb "$dt.dtb"
scripts/sdnand.sh "$dt.dtb" "$dt-sdnand.dtb"
sed "s/@ROOT_PART@/$ROOT_PART/g" configs/boot.cmd >"$boot/boot.cmd"
mkimage -C none -A arm -T script -n 'ROCK Pi S V1.3' -d "$boot/boot.cmd" "$boot/boot.scr"
(cd "$boot" && sha256sum Image boot.scr initrd.img rockchip/rk3308-rock-pi-s{,-sdnand}.dtb) \
    >work/root/usr/lib/rockpis/boot.sha256
for seed in rock.pub rock.pwd; do
    printf '%2047s\n' '' >"$boot/$seed"
    chmod 600 "$boot/$seed"
done
if [[ ${SDNAND:-0} == 1 ]]; then
    echo 'Enable only the optional four-bit onboard device' >"$boot/sdnand.on"
elif [[ -e $boot/sdnand.on ]]; then
    echo 'Stale SD NAND marker. Rebuild rootfs.' >&2
    exit 1
fi
bash scripts/pack-root.sh
sectors=$(( $(stat -c %s "$root") / 512 ))
truncate -s 0 "$img"
truncate -s $(( (ROOT_START+sectors+33)*512 )) "$img"
sgdisk -o -a 1 -U "$DISK_GUID" -n "1:$ROOT_START:0" -c 1:rootfs -t 1:8300 -u "1:$ROOT_PART" -A 1:set:2 "$img"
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
    p=layout['rootfs']
    path=Path('work/root.ext4')
    require(path.stat().st_size==512*(p['end']-p['start']+1),'rootfs size')
    f.seek(p['start']*512)
    with path.open('rb') as src: shutil.copyfileobj(src,f,1048576)
PY
