#!/usr/bin/env python3
"""Read-only stock inspection, GPT and exact payload checks shared by the image verifier."""
import gzip
import hashlib
import json
import shutil
import struct
import subprocess
import sys
import uuid
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path

BASE = 'rockpis_ubuntu_focal_server_arm64_20210924_0418-gpt.img'
CACHE = Path('cache/stock')
EXTRACT = Path('work/stock')
REPORT = Path('output/reports')
VERSION = '4.4.143-65-rockchip-g58431d38f8f3'
REFS = {
    'ddr_589MHz_uart0_m0_v1.26.bin': 'd9f339b8bb6604cc3e2c9f3b7764495954c07bcba55f31d545189a776d579721',
    'miniloader_emmc_port_support_sd_20190717.bin': 'ceaa5d81a652cd71e93ae3e74371744129ed4ed41fab365151b4884317456603',
    'bl31_v2.10.elf': '34fcd1a3fb78362012090feb965b713ad1b0e6cc52ed94d5762372a5a2698417',
    'loader_uart0_m0_emmc_port_support_sd_20190717.bin': '3b9b65f1a9e5811f006384ed2c5631665dd21739697ac1854634596019c8000b',
}
ASSETS = {
    '.md5.txt': (45507835, 'b29be4aeb0aef69e7caab1170390b28af64a96bcd8abeb9fe83c1d5146a48954'),
    '.bmap': (45507799, '5e5961d83f8827884664bbaf73925d2039e36fcf91a11e70030978d8d11272ad'),
    '.gz': (45507800, 'ab59870212fbcbbf9093a6b08a281289eb7b127c74733e63bf1205f14e310128'),
}
REGIONS = {
    'idbloader.img': (32768, 129164, '6434bad39d2ac7f63f3bc7ec44683f1f77d9827bb035741a993b6d1ea5654a2c'),
    'uboot.img': (8388608, 1048576, 'b681e4849504f469b16a75623308ae91fb820fbceb01c07f39d49e2cce898b51'),
    'trust.img': (12582912, 1048576, '57ec54fb61de8c7f844be60229bc25677818abff4f7839bfac0cb4db749cb98f'),
}


def require(value, what):
    if not value:
        raise ValueError(what)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def filehash(path, algorithm='sha256'):
    h = hashlib.new(algorithm)
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1048576), b''):
            h.update(block)
    return h.hexdigest()


def gpt(path, *, root_start=262144):
    # The default is the original Radxa layout. Never infer it from input bytes.
    n = path.stat().st_size // 512
    require(32768 <= root_start <= n-34, 'root partition boundary')
    require(n * 512 == path.stat().st_size, 'sector alignment')
    with path.open('rb') as f:
        mbr = f.read(512)
        require(mbr[510:] == b'\x55\xaa' and mbr[450] == 0xee, 'protective MBR')
        parsed = []
        for at, alt, table in [(1, n-1, 2), (n-1, 1, n-33)]:
            f.seek(512*at)
            b = f.read(512)
            sig, rev, size, crc, _, cur, bak, first, last, disk, start, count, width, chk = struct.unpack_from('<8s4I4Q16sQIII', b)
            require((sig, rev, size, cur, bak, start, count, width) ==
                    (b'EFI PART', 65536, 92, at, alt, table, 128, 128), 'GPT header')
            require(zlib.crc32(b[:16]+bytes(4)+b[20:size]) == crc, 'GPT header CRC')
            require(34 <= first <= 64 and last == n-34, 'GPT usable bounds')
            f.seek(512*start)
            data = f.read(width*count)
            require(zlib.crc32(data) == chk, 'GPT entries CRC')
            parsed.append((disk, first, last, data))
        require(parsed[0] == parsed[1], 'GPT copies differ')
        require(not any(data[256:]), 'unexpected partition')
        if root_start == 32768:
            require(not any(data[128:]) and data[56:128].decode('utf-16le').rstrip('\0') == 'rootfs',
                    'expected only the compact root partition')
            require(str(uuid.UUID(bytes_le=data[:16])) == '0fc63daf-8483-4772-8e79-3d69d8477de4'
                    and struct.unpack_from('<QQQ', data, 32) == (root_start, last, 4),
                    'root extent, type or legacy bootable flag')
            return dict(disk_guid=str(uuid.UUID(bytes_le=disk)), backup=n-1,
                        rootfs=dict(start=root_start, end=last, partuuid=str(uuid.UUID(bytes_le=data[16:32]))))
        parts = {}
        for i, (name, begin, end, typ) in enumerate([
            ('boot', 32768, root_start-1, 'c12a7328-f81f-11d2-ba4b-00a0c93ec93b'),
            ('rootfs', root_start, last, '0fc63daf-8483-4772-8e79-3d69d8477de4')]):
            entry = data[i*128:(i+1)*128]
            require(entry[56:].decode('utf-16le').rstrip('\0') == name, name)
            require(str(uuid.UUID(bytes_le=entry[:16])) == typ, 'GPT type')
            require(struct.unpack_from('<QQ', entry, 32) == (begin, end), 'GPT overlap or extent')
            parts[name] = dict(start=begin, end=end, partuuid=str(uuid.UUID(bytes_le=entry[16:32])))
        require(parts['rootfs']['partuuid'] != parts['boot']['partuuid'], 'duplicate PARTUUID')
        return dict(disk_guid=str(uuid.UUID(bytes_le=disk)), backup=n-1, **parts)


def verify_regions(path, save=False):
    pos = 34*512
    results = {}
    with path.open('rb') as f:
        f.seek(pos)
        for name, (offset, size, expected) in REGIONS.items():
            require(offset >= pos and not any(f.read(offset-pos)), 'unknown bytes before '+name)
            payload = f.read(size)
            require(digest(payload) == expected, name)
            if save:
                (EXTRACT/name).write_bytes(payload)
            results[name] = dict(offset=offset, length=size, sha256=expected)
            pos = offset + size
        require(not any(f.read(16777216-pos)), 'unexpected bytes before boot')
    return results


def fetch():
    for suffix, (asset, checksum) in ASSETS.items():
        url = 'https://api.github.com/repos/radxa/rock-pi-s-images-released/releases/assets/'
        subprocess.run(['scripts/download.sh', CACHE/(BASE+suffix), checksum, url+str(asset)], check=True)
    for file, checksum in REFS.items():
        url = 'https://raw.githubusercontent.com/radxa/rkbin/00ea6c4a8ec03d28865fc525138bb6be1f2e8240/bin/rk33/rk3308_'
        subprocess.run(['scripts/download.sh', Path('cache/ref')/file, checksum, url+file], check=True)


def check_bmap(raw, xml):
    doc = ET.fromstring(xml)
    check = doc.findtext('BmapFileChecksum').strip()
    require(digest(xml.replace(check.encode(), b'0'*64)) == check, 'bmap checksum')
    require(int(doc.findtext('ImageSize')) == raw.stat().st_size, 'bmap size')
    bs = int(doc.findtext('BlockSize'))
    count = 0
    with raw.open('rb') as f:
        for span in doc.findall('./BlockMap/Range'):
            blocks = [int(v) for v in span.text.split('-')]
            f.seek(blocks[0]*bs)
            length = 1+blocks[-1]-blocks[0]
            count += length
            require(digest(f.read(length*bs)) == span.attrib['chksum'], 'bmap '+span.text)
    require(count == int(doc.findtext('MappedBlocksCount')), 'bmap count')
    return count


def analyze():
    EXTRACT.mkdir(parents=True, exist_ok=True)
    REPORT.mkdir(parents=True, exist_ok=True)
    for suffix, (_, expected) in ASSETS.items():
        require(filehash(CACHE/(BASE+suffix)) == expected, suffix)
    raw = CACHE/'raw.img'
    if not raw.exists():
        with gzip.open(CACHE/(BASE+'.gz')) as src, raw.with_suffix('.tmp').open('wb') as dst:
            shutil.copyfileobj(src, dst, 1048576)
        raw.with_suffix('.tmp').replace(raw)
    md5, name = (CACHE/(BASE+'.md5.txt')).read_text().split()
    require(name == BASE and filehash(raw, 'md5') == md5, 'official raw MD5')
    sha = filehash(raw)
    require(sha == 'a485f5c4f94dca099ae825a87a772c592df105757c13bbda45cfcc4e3119d782', 'raw sha256')
    count = check_bmap(raw, (CACHE/(BASE+'.bmap')).read_bytes())
    report = dict(raw_sha256=sha, md5=md5, bmap_blocks=count, layout=gpt(raw), components=verify_regions(raw, True))
    with raw.open('rb') as f:
        head = f.read(16777216)
    refs = [(Path('cache/ref')/file).read_bytes() for file in REFS]
    for data, sha in zip(refs, REFS.values()):
        require(digest(data) == sha, 'rkbin reference')
    ddr, mini, elf, usb = refs
    require(usb not in head, 'USB-only loader')
    components = {'ddr.bin': (34816, ddr), 'miniloader.bin': (47104, mini)}
    require(elf[:6] == b'\x7fELF\x02\x01', 'BL31 ELF64')
    for i, (addr, expected_len, off) in enumerate([(0x10000, 49224, 0xc00800), (0xfff82000, 8192, 0xc0d000)]):
        typ, _, offset, _, phys, size, _, _ = struct.unpack_from('<IIQQQQQQ', elf, 64+56*i)
        require((typ, phys, size) == (1, addr, expected_len), 'BL31 PHDR')
        components[f'bl31-{i}.bin'] = (off, elf[offset:offset+size])
    require(head[0xc00000:0xc00004] == b'BL3X', 'trust header')
    require(head[0x800000:0x800008] == b'LOADER  ', 'U-Boot header')
    addr, size = struct.unpack_from('<II', head, 0x800010)
    require((addr, size) == (0x600000, 651376), 'U-Boot address/length')
    u = head[0x800800:0x800800+size]
    require(b'U-Boot 2017.09-02389-gc93a0fc709' in u and b'run scan_dev_for_scripts; run scan_dev_for_extlinux' in u, 'U-Boot')
    components['u-boot-dtb.bin'] = (0x800800, u)
    components['u-boot.dtb'] = (9022800, head[9022800:9022800+19230])
    for name, (offset, data) in components.items():
        require(head[offset:offset+len(data)] == data, name)
        (EXTRACT/name).write_bytes(data)
        report['components'][name] = dict(offset=offset, length=len(data), sha256=digest(data))
    (REPORT/'stock.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    if sys.argv[1:] != ['offline']:
        fetch()
    if sys.argv[1:] != ['fetch']:
        analyze()
