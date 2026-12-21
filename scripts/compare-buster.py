#!/usr/bin/env python3
"""Optional comparison of the second working official image against the Focal baseline."""
import gzip
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from stock import REPORT, digest, filehash, gpt, verify_regions, check_bmap, require

BASE = 'rockpis_debian_buster_server_arm64_20210924_0412-gpt.img'
REF = Path('cache/ref')
URL = 'https://api.github.com/repos/radxa/rock-pi-s-images-released/releases/assets/'
ASSETS = {
    'buster.bmap': (45507775, '0d8ae8655a818f66dd5780cb01af9adae01f36b0ae4ab1d2bbe2ece7cbc0821e'),
    'buster.md5.txt': (45507798, 'b69614817824e935ba7af66719f668630a75d814b8d05f4accbf68c5d8975814'),
    'buster.img.gz': (45507778, 'ab37feb23634ce62ddac34c6b68d3e4a384348fef2d92c8ac5b95a1cd5145050'),
}


def check(directory):
    for name, (asset, expected) in ASSETS.items():
        path = REF/name
        if not path.is_file():
            subprocess.run(['scripts/download.sh', path, expected, URL+str(asset)], check=True)
        require(filehash(path) == expected, name)
    raw = directory/'buster.img'
    with gzip.open(REF/'buster.img.gz') as src, raw.open('xb') as dst:
        shutil.copyfileobj(src, dst, 1048576)
    md5, name = (REF/'buster.md5.txt').read_text().split()
    require(name == BASE and filehash(raw, 'md5') == md5, 'official raw MD5')
    report = dict(raw_sha256=filehash(raw), md5=md5, layout=gpt(raw),
                  bmap_blocks=check_bmap(raw, (REF/'buster.bmap').read_bytes()),
                  components=verify_regions(raw), boot={})
    # Compare bytes when a local extraction is available, in addition to pinned hashes.
    with raw.open('rb') as f:
        for name, info in report['components'].items():
            old = Path('work/stock')/name
            if old.is_file():
                f.seek(info['offset'])
                require(f.read(info['length']) == old.read_bytes(), 'Focal differs: '+name)
    fat = directory/'boot.img'
    with raw.open('rb') as src, fat.open('xb') as dst:
        src.seek(16*1048576)
        for _ in range(112):
            dst.write(src.read(1048576))
    for line in Path('manifests/stock-boot.sha256').read_text().splitlines():
        expected, name = line.split()
        if shutil.which('mcopy'):
            cmd = ['mcopy', '-i', str(fat), '::/'+name, '-']
        else:
            cmd = ['7z','e','-so',str(fat),name]
        data = subprocess.check_output(cmd)
        require(len(data), name)
        report['boot'][name] = dict(sha256=digest(data), same_as_focal=digest(data)==expected)
        if name == 'uEnv.txt':
            report['uEnv'] = data.decode().splitlines()
    REPORT.mkdir(parents=True, exist_ok=True)
    data = json.dumps(report, indent=2)+'\n'
    (REPORT/'buster.json').write_text(data)
    baseline = json.loads(Path('manifests/buster.json').read_text())
    require(report == baseline, 'Buster baseline differs')
    print('PASS official MD5, bmap, GPT, all three boot regions and FAT component list')


if __name__ == '__main__':
    REF.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=REF) as tmp:
        check(Path(tmp))
