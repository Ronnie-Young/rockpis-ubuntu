#!/usr/bin/env python3
"""Personalize a verified compressed image without mounting it or touching a card."""
import argparse
import hashlib
import lzma
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

OFFSET = 16777216


def seed_offset(f):
    f.seek(OFFSET)
    b = f.read(512)
    if b[54:62] != b'FAT16   ' or b[510:] != b'\x55\xaa':
        raise ValueError('Expected ROCK Pi S FAT16 boot volume')
    sector, cluster, reserved, nfats, count = struct.unpack_from('<HBHBH', b, 11)
    spf = struct.unpack_from('<H', b, 22)[0]
    if (sector, cluster, nfats, count) != (512, 4, 2, 512):
        raise ValueError('Unsupported FAT geometry')
    start = OFFSET + (reserved + spf*nfats)*sector
    f.seek(start)
    root = f.read(count*32)
    for i in range(0, len(root), 32):
        if root[i:i+11] == b'ROCK    PUB':
            first, size = struct.unpack_from('<HI', root, i+26)
            pos = start + len(root) + (first-2)*2048
            if first < 2 or size != 2048 or pos + 2048 > 128*1024*1024:
                raise ValueError('Unsafe seed location')
            f.seek(pos)
            if f.read(2048).strip():
                raise ValueError('Refusing to replace an existing public key')
            return pos
    raise ValueError('Missing rock.pub')


def main():
    p = argparse.ArgumentParser()
    p.add_argument('image', type=Path)
    p.add_argument('public_key', type=Path)
    args = p.parse_args()
    src = args.image
    if not src.is_file() or not src.name.endswith('.img.xz') or not args.public_key.is_file():
        p.error('Supply the downloaded .img.xz and one OpenSSH public key')
    data = args.public_key.read_bytes().strip()
    fields = data.split()
    if len(data.splitlines()) != 1 or len(fields)<2 or fields[0] not in (
            b'ssh-ed25519', b'ssh-rsa', b'ecdsa-sha2-nistp256', b'ecdsa-sha2-nistp384', b'ecdsa-sha2-nistp521'):
        p.error('Expected a single OpenSSH public key without options')
    subprocess.run(['ssh-keygen','-lf',args.public_key],check=True)
    seed = b' '.join(fields[:2])+b'\n'
    if len(seed)>2048:
        p.error('Public key too long')
    expected = Path(str(src)+'.sha256').read_text().split()[0]
    h = hashlib.sha256()
    with src.open('rb') as f:
        for block in iter(lambda:f.read(1048576),b''):
            h.update(block)
    if h.hexdigest()!=expected:
        raise ValueError('SHA256 mismatch')
    out = src.with_name(src.name[:-7]+'-local.img.xz')
    if out.exists() or out.is_symlink():
        p.error('Destination already exists')
    with tempfile.TemporaryDirectory(dir=src.parent) as directory:
        path = Path(directory)/'personal.img.xz'
        with lzma.open(src,'rb') as f, lzma.open(path,'wb',preset=2) as dst:
            pos = seed_offset(f)
            f.seek(0)
            remaining = pos
            while remaining:
                chunk=f.read(min(1048576,remaining))
                if not chunk:
                    raise EOFError()
                dst.write(chunk)
                remaining-=len(chunk)
            f.read(2048)
            dst.write(seed.ljust(2048,b' '))
            shutil.copyfileobj(f,dst,1048576)
        with path.open('rb') as f:
            h=hashlib.sha256()
            for block in iter(lambda:f.read(1048576),b''):
                h.update(block)
        with Path(str(out)+'.sha256').open('x') as sums:
            sums.write(f'{h.hexdigest()}  {out.name}\n')
        path.rename(out)
    print('Etcher:',out)


if __name__=='__main__':
    main()
