#!/usr/bin/env python3
"""Enroll a password, an SSH key, or both in a new local image. Never modify a card."""
import argparse
import getpass
import hashlib
import lzma
import os
from pathlib import Path
import re
import secrets
import shutil
import struct
import subprocess
import tempfile
import uuid

OFFSET = 16777216
SEEDS = {'rock.pub': b'ROCK    PUB', 'rock.pwd': b'ROCK    PWD'}


def ext4_seed_offset(f, name):
    """Read only the known compact layout. No mounts or external ext4 driver needed."""
    def read(offset, length):
        f.seek(OFFSET + offset)
        data = f.read(length)
        if len(data) != length:
            raise ValueError('Truncated root filesystem')
        return data

    sb = read(1024, 1024)
    if (sb[56:58] != b'\x53\xef' or struct.unpack_from('<I', sb, 24)[0] != 2
            or str(uuid.UUID(bytes=sb[104:120])) != '3bb8c0a3-d826-4a67-b3f1-0915317fa2a8'
            or struct.unpack_from('<I', sb, 96)[0] & 0x80):
        raise ValueError('Expected the compact ROCK Pi S ext4 filesystem')
    count, blocks = struct.unpack_from('<II', sb)
    group_size = struct.unpack_from('<I', sb, 40)[0]
    stride = struct.unpack_from('<H', sb, 88)[0]
    if not group_size or stride != 256 or name not in SEEDS:
        raise ValueError('Unsupported inode geometry or seed')

    def locate(number, directory):
        if not 1 <= number <= count:
            raise ValueError('Invalid inode')
        group, index = divmod(number-1, group_size)
        table = struct.unpack('<I', read(4096 + 32*group + 8, 4))[0]
        pos = table*4096 + index*stride
        if not 0 < table or pos + stride > blocks*4096:
            raise ValueError('Invalid inode table')
        node = read(pos, stride)
        mode, _, length = struct.unpack_from('<HHI', node)
        flags = struct.unpack_from('<I', node, 32)[0]
        magic, entries, _, depth = struct.unpack_from('<4H', node, 40)
        logical, size, high, block = struct.unpack_from('<IHHI', node, 52)
        if (mode != (0o40755 if directory else 0o100600) or not flags & 0x80000
                or (magic, entries, depth, logical, size, high) != (0xf30a, 1, 0, 0, 1, 0)
                or not 0 < block < blocks or length != (4096 if directory else 2048)):
            raise ValueError('Unsupported seed inode, extent or permissions')
        return block*4096

    def child(directory, filename):
        data = read(locate(directory, True), 4096)
        pos = 0
        while pos+8 <= len(data):
            number, length, n = struct.unpack_from('<IHB', data, pos)
            if length < 8+n or length % 4 or pos+length > len(data):
                raise ValueError('Invalid directory entry')
            if number and data[pos+8:pos+8+n] == filename:
                return number
            pos += length
        raise ValueError('Missing seed path')

    offset = locate(child(child(2, b'boot'), name.encode('ascii')), False)
    if read(offset, 2048) != b' '*2047 + b'\n':
        raise ValueError('Refusing to replace a nonblank '+name)
    return OFFSET + offset


def seed_offset(f, name='rock.pub'):
    f.seek(OFFSET)
    b = f.read(512)
    if b[54:62] != b'FAT16   ' or b[510:] != b'\x55\xaa':
        return ext4_seed_offset(f, name)
    sector, cluster, reserved, nfats, count = struct.unpack_from('<HBHBH', b, 11)
    spf = struct.unpack_from('<H', b, 22)[0]
    total = struct.unpack_from('<I', b, 32)[0]
    # Use the FAT volume's own end, including on legacy 112 MiB images.
    if ((sector, cluster, nfats, count) != (512, 4, 2, 512) or not 0 < total <= 112*2048
            or not reserved or not spf or reserved + spf*nfats + 32 >= total):
        raise ValueError('Unsupported FAT geometry')
    start = OFFSET + (reserved + spf*nfats)*sector
    f.seek(start)
    root = f.read(count*32)
    for i in range(0, len(root), 32):
        if root[i:i+11] == SEEDS[name]:
            first, size = struct.unpack_from('<HI', root, i+26)
            pos = start + len(root) + (first-2)*2048
            if first < 2 or size != 2048 or pos + 2048 > OFFSET + total*sector:
                raise ValueError('Unsafe seed location')
            f.seek(pos)
            if f.read(2048) != b' '*2047+b'\n':
                raise ValueError('Refusing to replace a nonblank '+name)
            return pos
    raise ValueError('Missing '+name+' in this image')


def public_key(path):
    if not path.is_file() or path.stat().st_size > 8192:
        raise ValueError('Expected one OpenSSH public key')
    data = path.read_bytes().strip()
    fields = data.split()
    if len(data.splitlines()) != 1 or len(fields)<2 or fields[0] not in (
            b'ssh-ed25519', b'ssh-rsa', b'ecdsa-sha2-nistp256', b'ecdsa-sha2-nistp384', b'ecdsa-sha2-nistp521'):
        raise ValueError('Expected one OpenSSH public key without options')
    subprocess.run(['ssh-keygen', '-lf', path.resolve()], check=True, stdout=subprocess.DEVNULL)
    value = b' '.join(fields[:2])+b'\n'
    if len(value)>2048:
        raise ValueError('Public key too long')
    return value


def password_record(password):
    data = password.encode('utf-8')
    if not password.isprintable() or len(password)<12 or len(data)>120:
        raise ValueError('Use at least 12 printable characters, at most 120 UTF-8 bytes')
    value = subprocess.run(['openssl', 'passwd', '-6', '-stdin'], input=data+b'\n',
                           stdout=subprocess.PIPE, check=True).stdout.strip()
    if not re.fullmatch(rb'\$6\$[a-zA-Z0-9./]{1,16}\$[a-zA-Z0-9./]{86}', value):
        raise ValueError('OpenSSL did not produce a SHA-512 crypt record')
    return value+b'\n'


def sha256(path):
    with path.open('rb') as f:
        h=hashlib.sha256()
        for block in iter(lambda:f.read(1048576),b''):
            h.update(block)
    return h.hexdigest()


def write_image(src, dst, seeds):
    with lzma.open(src,'rb') as f, lzma.open(dst,'wb',preset=2) as out:
        entries = sorted((seed_offset(f, name), value) for name, value in seeds.items())
        f.seek(0)
        for pos, value in entries:
            if pos < f.tell() or len(value)>2048:
                raise ValueError('Overlapping seed data')
            while f.tell()<pos:
                chunk=f.read(min(1048576,pos-f.tell()))
                if not chunk:
                    raise EOFError()
                out.write(chunk)
            if f.read(2048) != b' '*2047+b'\n':
                raise ValueError('Seed changed during processing')
            out.write(value.ljust(2048,b' '))
        shutil.copyfileobj(f,out,1048576)
    with lzma.open(dst,'rb') as f:
        for pos, value in entries:
            f.seek(pos)
            if f.read(2048)!=value.ljust(2048,b' '):
                raise ValueError('Seed readback failed')


def main():
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('image', type=Path)
    p.add_argument('public_key', type=Path, nargs='?')
    p.add_argument('--sha256', help='SHA256 of the XZ from the GitHub Actions summary')
    group = p.add_mutually_exclusive_group()
    group.add_argument('--password', action='store_true', help='prompt twice, with no echo')
    group.add_argument('--generate-password', action='store_true', help='save a unique password locally in a 0600 file')
    args = p.parse_args()
    src = args.image
    if not src.is_file() or not src.name.endswith('.img.xz'):
        p.error('Supply the downloaded .img.xz')
    if not (args.public_key or args.password or args.generate_password):
        p.error('Provide a public key, --password, or --generate-password')
    expected = args.sha256
    if expected is None:
        sidecar = Path(str(src)+'.sha256')
        if not sidecar.is_file():
            p.error('Pass --sha256 with the digest shown in the Actions summary')
        fields = sidecar.read_text().split(maxsplit=1)
        expected = fields[0] if fields else ''
    if not re.fullmatch('[0-9a-fA-F]{64}', expected) or sha256(src)!=expected.lower():
        p.error('SHA256 mismatch')
    base=src.name[:-7]+'-local'
    out=src.with_name(base+'.img.xz')
    sums=src.with_name(out.name+'.sha256')
    note=src.with_name(base+'.ssh.txt')
    for item in (out,sums,note):
        if item.exists() or item.is_symlink():
            p.error('Refusing to overwrite '+item.name)
    seeds = {}
    if args.public_key:
        seeds['rock.pub'] = public_key(args.public_key)
    if args.password:
        if not os.isatty(0):
            p.error('Use an interactive terminal for --password')
        password=getpass.getpass('rock 的新密码（至少 12 个字符） ')
        if password!=getpass.getpass('再次输入密码 '):
            p.error('Passwords do not match')
        seeds['rock.pwd']=password_record(password)
    elif args.generate_password:
        password=secrets.token_urlsafe(18)
        seeds['rock.pwd']=password_record(password)
    with tempfile.TemporaryDirectory(dir=src.parent) as directory:
        path=Path(directory)/'personal.img.xz'
        write_image(src,path,seeds)
        digest=sha256(path)
        if args.generate_password:
            with note.open('x',encoding='utf-8') as f:
                f.write(f'对应镜像  {out.name}\n用户名  rock\n密码  {password}\n\n'
                        '在路由器中查看 rockpis 的 IP。运行 ssh rock@实际IP，在 Password: 后粘贴密码并回车。\n'
                        '输入时屏幕不会显示字符。sudo 也用同一密码。可用 passwd 修改密码。\n'
                        '仅供这张卡使用，请保密。修改密码后不要再使用本文件中的旧密码。\n')
            print('本地登录信息',note)
        with sums.open('x') as f:
            f.write(f'{digest}  {out.name}\n')
        # The temporary file and the destination share a filesystem. Never replace an existing file.
        os.link(path,out)
    print('Etcher',out)


if __name__=='__main__':
    main()
