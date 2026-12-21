#!/usr/bin/env python3
"""Read-only comparison for Armbian 26.11.3 Resolute on ROCK Pi S."""
import argparse
import hashlib
import lzma
import struct
from pathlib import Path
from urllib.request import urlopen

HEAD_SIZE = 17 * 1024 * 1024
XZ_SHA = '057c4d1ee77088192401c270ea7f5f576ef0afd1702a56a9a0fa23d167a833f4'
HEAD_SHA = '8cd7db470e4bd8c1092a166a9ca231c1ac6e440f73d25d8b8f2be479a9ead3ef'
RKBIN = 'https://raw.githubusercontent.com/armbian/rkbin/4c487a6693403c13d852281edd6a4b883185bebc/rk33/rk3308_'
CACHE = Path('cache/ref')


def check(ok, label):
    if not ok:
        raise ValueError(label)


def verify(data, checksum, name):
    check(hashlib.sha256(data).hexdigest() == checksum, name)
    print('SHA256 OK', name, checksum)
    return data


def read_head(path):
    check(path.is_file(), 'expected a regular .img.xz file')
    h = hashlib.sha256()
    header = bytearray()
    xz = lzma.LZMADecompressor(memlimit=256*1024*1024)
    with path.open('rb') as src:
        for block in iter(lambda: src.read(262144), b''):
            h.update(block)
            if len(header) < HEAD_SIZE:
                header.extend(xz.decompress(block, max_length=HEAD_SIZE-len(header)))
    check(h.hexdigest() == XZ_SHA, 'wrong compressed image')
    print('SHA256 OK', path, XZ_SHA)
    return header


def main():
    p = argparse.ArgumentParser(description=__doc__)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument('--cached', action='store_true', help='only recheck the saved 17 MiB header and two references')
    g.add_argument('--image', type=Path, help='verify the original compressed file and compare with rkbin')
    args = p.parse_args()

    def reference(name, short, checksum):
        if args.cached:
            data = (CACHE/short).read_bytes()
        else:
            with urlopen(RKBIN+name, timeout=45) as f:
                data = f.read(1048576)
        return verify(data, checksum, name)

    header = (CACHE/'armbian-head').read_bytes() if args.cached else read_head(args.image)
    b = verify(header, HEAD_SHA, 'head')
    check(b[510:512] == b'\x55\xaa' and b[450] == 0x83 and
          struct.unpack_from('<II', b, 454) == (32768, 0x386000), 'MBR')
    check(b[0x1000438:0x100043a] == b'\x53\xef', 'ext superblock')
    ddr = reference('ddr_589MHz_uart0_m0_v2.07.bin', 'armbian-ddr',
                    '8a1a42df23cccb86a2dabc14a5c0e9227d64a51b9b83e9968ef5af3b30787f7d')
    check(b[0x8800:0x8800+len(ddr)] == ddr, 'DDR')
    for offset, prefix in [(0xbdcb, b'RK3308A is not supported'), (0xbdfe, b'RK3308A requires'),
                           (0xbff5, b'DDR V2.07'), (0x1fed0, b'U-Boot SPL 2026.07')]:
        check(b.startswith(prefix, offset), prefix)
        print(hex(offset), b[offset:offset+140].split(b'\0')[0].decode().rstrip())
    fit = b[0x800000:0x800800]
    check(struct.unpack_from('>II', fit) == (0xd00dfeed, 0x800), 'FIT')
    parts = []
    for name, off, size in [('u-boot', 0, 0xbd828), ('atf-1', 0xbda00, 0xc048),
                            ('atf-2', 0xc9c00, 0x2000), ('fdt-1', 0xcbc00, 0xe658)]:
        pos = 0x800800 + off
        part = b[pos:pos+size]
        h = hashlib.sha256(part)
        check(name.encode()+b'\0' in fit and h.digest() in fit, name)
        print(name, hex(pos), len(part), h.hexdigest())
        parts.append(part)
    elf = reference('bl31_v2.26.elf', 'armbian-trust',
                    'ae2241f1387f03abc4d7ec6423af126e56029e73183dfd984e5d5ce55d9950f7')
    for i, addr in enumerate([0x40000, 0xfff82000]):
        typ, _, off, _, phys, size, _, _ = struct.unpack_from('<II6Q', elf, 64+56*i)
        check((typ, phys) == (1, addr) and elf[off:off+size] == parts[1+i], 'BL31 PT_LOAD')
    check(not any(b[0xc00000:0x1000000]), 'separate trust slot')
    print('PASS MBR, ext magic, DDR, SPL signature, FIT hashes, both BL31 segments')


if __name__ == '__main__':
    main()
