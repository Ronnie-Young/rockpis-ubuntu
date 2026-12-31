#!/usr/bin/env bash
# Only sparse regular files. No live block devices, mounts, loop devices or swapon.
set -euo pipefail
cd "$(dirname "$0")/.."
source configs/ids
mkdir -p work
t=$(mktemp -d "$PWD/work/test-grow.XXXXXXXX")
trap 'rm -rf -- "$t"' EXIT
file=$t/sparse.img
truncate -s $((160*1048576+33*512)) "$file"
sgdisk -o -a 1 -U "$DISK_GUID" -n "1:$ROOT_START:0" -c 1:rootfs -t 1:8300 -u "1:$ROOT_PART" -A 1:set:2 "$file"
python3 -IB - "$file" <<'PY'
from pathlib import Path
import os,runpy,sys,subprocess
m=runpy.run_path("rootfs/grow")
ids=dict(line.split("=",1) for line in Path("configs/ids").read_text().splitlines())
path=Path(sys.argv[1])
def check(mib, done):
    size=path.stat().st_size//512
    with path.open('rb') as f:
        read=lambda off,n: os.pread(f.fileno(),n,off)
        blocks,complete=m['read_gpt'](read,size,ids,mib)
        assert complete == done
        assert blocks == (m['bounds'](size,mib)[0]-32768 if done else 144*2048)
    return size
for mib in [64,128,256,512,1024]:
    with path.open("r+b") as f:
        f.truncate((mib+330)*1048576+159*512)
    sectors=check(mib,False)
    subprocess.run(m["partition_command"](path,sectors,ids,mib),check=True)
    check(mib,True)
    subprocess.run(["sgdisk","-v",path],check=True)
    path.unlink()
    if mib!=1024:
        with path.open('wb') as f:
            f.truncate(160*1048576+33*512)
        subprocess.run(['sgdisk','-o','-a','1','-U',ids['DISK_GUID'],'-n','1:32768:0','-c','1:rootfs',
                        '-t','1:8300','-u','1:'+ids['ROOT_PART'],'-A','1:set:2',path],check=True)
PY
echo 'PASS compact GPT grows without changing root start, identity or boot flag. All swap sizes tested.'
