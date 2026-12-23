#!/usr/bin/env python3
from pathlib import Path
from stock import gpt, verify_regions, require, digest
import struct
import json
import zlib

ids = dict(line.split('=',1) for line in Path('configs/ids').read_text().splitlines())
img = Path('output')/(ids['IMAGE']+'.img')
layout = gpt(img, root_start=int(ids['ROOT_START']))
require(layout['disk_guid'] == ids['DISK_GUID'], 'disk GUID')
layout['early'] = verify_regions(img)
with img.open('rb') as f:
    boot = layout['boot']
    f.seek(boot['start']*512)
    bpb = f.read(512)
    sector, cluster, reserved, nfats, entries = struct.unpack_from('<HBHBH', bpb, 11)
    spf = struct.unpack_from('<H', bpb, 22)[0]
    hidden, total = struct.unpack_from('<II', bpb, 28)
    require(bpb[54:62] == b'FAT16   ' and (sector, cluster, nfats, entries) == (512, 4, 2, 512),
            'FAT16 boot geometry')
    require(hidden == boot['start'] and total == boot['end']-boot['start']+1, 'FAT16 GPT extent')
    overhead = reserved + nfats*spf + entries*32//sector
    require(overhead == 2048 and total-overhead == 32768*cluster, 'FAT16 usable capacity')
    boot['data_bytes'] = (total-overhead)//cluster * cluster * sector
    boot['metadata_bytes'] = overhead * sector
    f.seek((boot['start'] + reserved)*sector)
    table = f.read(spf*sector)
    require(f.read(spf*sector) == table, 'FAT16 copies differ')
    free = struct.unpack_from('<32768H', table, 4).count(0)
    boot['free_bytes'] = free * cluster * sector
    boot['used_bytes'] = boot['data_bytes'] - boot['free_bytes']
    print(f"FAT16 /boot: {boot['used_bytes']/1048576:.2f} MiB used, "
          f"{boot['free_bytes']/1048576:.2f} MiB free, {boot['data_bytes']/1048576:g} MiB total")
    for key, path in [('boot','work/boot.fat'), ('rootfs','work/root.ext4')]:
        part = layout[key]
        require(part['partuuid'] == ids['ROOT_PART' if key=='rootfs' else 'BOOT_PART'], 'PARTUUID')
        f.seek(part['start']*512)
        with open(path,'rb') as p:
            for block in iter(lambda:p.read(1048576),b''):
                require(f.read(len(block)) == block, 'partition differs: '+key)
        require(f.tell()==512*(part['end']+1), 'length: '+key)
base = Path('work/check')
script = (base/'boot.scr').read_bytes()
cmd = (base/'boot.cmd').read_bytes()
magic,hcrc,_,length,_,_,crc = struct.unpack_from('>7I', script)
require(magic==0x27051956 and zlib.crc32(script[:4]+bytes(4)+script[8:64])==hcrc, 'script header')
require(len(script)==64+length and zlib.crc32(script[64:])==crc and script[72:72+len(cmd)]==cmd, 'script crc')
require(cmd.decode()==Path('configs/boot.cmd').read_text().replace('@ROOT_PART@',ids['ROOT_PART']), 'boot script')
kernel=(base/'Image').read_bytes()
text_offset, size, flags = struct.unpack_from('<QQQ', kernel, 8)
require(kernel[56:60] == b'ARM\x64' and flags & 8 and not flags & 1 and text_offset==0, 'ARM64 Image flags')
require(0 < len(kernel) <= size <= 64*1024*1024, 'kernel size')
dtbs = list((base/'rockchip').glob('*.dtb'))
require(len(dtbs)==2, 'DTB count')
rdbytes=(base/'initrd.img').stat().st_size
require(0 < rdbytes < 32*1024*1024, 'initramfs budget')
layout['memory'] = []
for name, start, length, maximum in [('Image',0x800000,size,0x5000000),
                                    ('FDT',0x5000000,max(x.stat().st_size for x in dtbs)+65536,0x6000000),
                                    ('initramfs',0x6000000,rdbytes,0x8000000)]:
    require(start+length <= maximum and f'0x{start:08x}' in cmd.decode(),name+' address')
    layout['memory'].append([name,hex(start),hex(start+length)])
layout['kernel_sha256']=digest(kernel)
layout['boot_files']={str(p.relative_to(base)):digest(p.read_bytes()) for p in base.rglob('*') if p.is_file()}
Path('output/reports/layout.json').write_text(json.dumps(layout,indent=2)+'\n')
print(layout['memory'])
