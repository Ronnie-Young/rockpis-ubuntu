"""One optional USB device function at a time, owned by this board only."""
import hashlib
import os
from pathlib import Path
import stat
import subprocess
import time

MODES = {
    'off': 'Disconnected',
    'acm': 'Serial port (no login shell)',
    'ecm': 'Ethernet, CDC ECM',
    'ncm': 'Ethernet, CDC NCM',
    'rndis': 'Ethernet, RNDIS',
    'keyboard': 'HID keyboard (no automatic input)',
    'mouse': 'HID mouse (no automatic input)',
    'storage': 'Read-only FAT image',
    'uac1': 'USB Audio Class 1',
    'uac2': 'USB Audio Class 2',
    'midi': 'USB MIDI',
}
CONFIG = Path('/etc/rockpis-gadget')
G = Path('/sys/kernel/config/usb_gadget/rockpis-v13')
SHARE = Path('/var/lib/rockpis/usb-share.img')
UNIT = 'rockpis-gadget.service'

# Standard boot keyboard (eight byte report) and mouse (three byte report).
# Descriptors only. Nothing here writes to /dev/hidg*.
HID = {
    'keyboard': (1, 8, bytes.fromhex(
        '05 01 09 06 a1 01 05 07 19 e0 29 e7 15 00 25 01 75 01 95 08 81 02 '
        '95 01 75 08 81 01 95 05 75 01 05 08 19 01 29 05 91 02 95 01 75 03 '
        '91 01 95 06 75 08 15 00 25 65 05 07 19 00 29 65 81 00 c0')),
    'mouse': (2, 3, bytes.fromhex(
        '05 01 09 02 a1 01 09 01 a1 00 05 09 19 01 29 03 15 00 25 01 95 03 '
        '75 01 81 02 95 01 75 05 81 01 05 01 09 30 09 31 15 81 25 7f 75 08 '
        '95 02 81 06 c0 c0')),
}


def selected():
    return CONFIG.read_text().strip() if CONFIG.exists() else 'off'


def backing(path=SHARE):
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_nlink != 1
            or info.st_mode & 0o022 or info.st_size < 512 or info.st_size % 512):
        raise ValueError('Storage requires a dedicated root-owned, non-writable-by-others image')
    return path


def serial(mode):
    identity = Path('/etc/machine-id').read_text().strip()
    if len(identity) != 32:
        raise ValueError('Missing machine ID')
    return hashlib.sha256((identity+mode).encode()).hexdigest()[:16]


def mac(identity, side):
    b = hashlib.sha256((identity+side).encode()).digest()[:5]
    return '02:' + b.hex(':')


def put(path, value):
    path.write_text(str(value)+'\n', encoding='ascii')


def stop():
    if not G.is_dir():
        return
    if (G/'UDC').read_text().strip():
        put(G/'UDC', '')
    cfg = G/'configs/c.1'
    for link in [G/'os_desc/c.1', cfg/'function']:
        if link.is_symlink():
            link.unlink()
    for directory in [cfg/'strings/0x409', cfg, *(G/'functions').glob('*.rockpis'),
                      G/'strings/0x409']:
        if directory.is_dir():
            directory.rmdir()
    G.rmdir()


def start():
    mode = selected()
    if mode == 'off':
        return
    if mode not in MODES:
        raise ValueError('Invalid gadget profile')
    identity = serial(mode)
    if mode == 'storage':
        backing()
    subprocess.run(['modprobe', 'libcomposite'], check=True)
    if not G.parent.is_dir():
        raise ValueError('configfs is unavailable')
    udc = Path('/sys/class/udc/ff400000.usb')
    for _ in range(50):
        if udc.exists():
            break
        time.sleep(.1)
    if not udc.exists():
        raise ValueError('No RK3308 USB device controller')
    if G.exists():
        stop()
    G.mkdir()
    try:
        # Linux composite gadget development IDs. Do not use as a product VID/PID.
        put(G/'idVendor', '0x1d6b')
        put(G/'idProduct', '0x0104')
        put(G/'bcdDevice', '0x0100')
        strings = G/'strings/0x409'
        strings.mkdir()
        put(strings/'serialnumber', identity)
        put(strings/'manufacturer', 'ROCK Pi S community')
        put(strings/'product', 'ROCK Pi S '+mode)
        cfg = G/'configs/c.1'
        cfg.mkdir()
        (cfg/'strings/0x409').mkdir()
        put(cfg/'strings/0x409/configuration', mode)
        func = 'hid' if mode in HID else 'mass_storage' if mode == 'storage' else mode
        function = G/'functions'/(func+'.rockpis')
        function.mkdir()
        if mode in HID:
            protocol, size, desc = HID[mode]
            put(function/'protocol', protocol)
            put(function/'subclass', 1)
            put(function/'report_length', size)
            (function/'report_desc').write_bytes(desc)
        if mode == 'storage':
            put(function/'lun.0/ro', 1)
            put(function/'lun.0/file', backing())
        if mode in ('ecm', 'ncm', 'rndis'):
            put(function/'dev_addr', mac(identity, 'device'))
            put(function/'host_addr', mac(identity, 'host'))
        if mode == 'rndis':
            put(G/'os_desc/use', 1)
            put(G/'os_desc/b_vendor_code', '0xcd')
            put(G/'os_desc/qw_sign', 'MSFT100')
            interface = function/'os_desc/interface.rndis'
            put(interface/'compatible_id', 'RNDIS')
            put(interface/'sub_compatible_id', '5162001')
            (G/'os_desc/c.1').symlink_to(cfg)
        (cfg/'function').symlink_to(function)
        put(G/'UDC', udc.name)
    except BaseException:
        stop()
        raise


def save(mode):
    if mode == 'off':
        CONFIG.unlink(missing_ok=True)
    else:
        import tempfile
        with tempfile.NamedTemporaryFile(mode='w', dir=CONFIG.parent, delete=False) as f:
            f.write(mode+'\n')
            f.flush()
            os.fsync(f.fileno())
        os.replace(f.name, CONFIG)


def set_mode(mode):
    if mode not in MODES:
        raise ValueError('Choose one of '+', '.join(MODES))
    if mode == 'storage':
        backing()
    previous = selected()
    subprocess.run(['systemctl', 'stop', UNIT], check=True)
    try:
        save(mode)
        if mode != 'off':
            subprocess.run(['systemctl', 'start', UNIT], check=True)
    except (OSError, subprocess.CalledProcessError):
        save(previous)
        if previous != 'off':
            subprocess.run(['systemctl', 'start', UNIT], check=False)
        raise
    print('USB gadget profile  '+mode)
