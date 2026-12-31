#!/usr/bin/python3 -I
"""Select validated ROCK Pi S V1.3 peripherals. No bootloader variables are changed."""
import fcntl
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
sys.path.insert(0, '/usr/lib/rockpis/hardware')
import usb
from profiles import profiles, validate, compose, get

DATA = Path('/usr/share/rockpis-hardware')
BOOT = Path('/boot')
TREE = Path('/proc/device-tree')
GROUPS = ('GPIO', 'I2C', 'SPI', 'PWM', 'UART', 'I2S / Audio', 'USB Gadget',
          'USB/IP', '1-Wire', 'Sensors', 'ADC', 'Show status', 'Restore default pin assignments')
HELP = """sudo set-hardware
    status | list | gpio | adc | sensors
    enable PROFILE... | disable PROFILE... | reset    (next boot)
    gadget off|acm|ecm|ncm|rndis|keyboard|mouse|storage|uac1|uac2|midi
    usbip client|server|stop|list                    (current boot)"""


def capture(*args):
    return subprocess.check_output(args, text=True).strip()


def call(*args):
    subprocess.run(args, check=True)


def check_board():
    if not (TREE/'model').read_bytes().startswith(b'Radxa ROCK Pi S V1.3 (early, microSD)'):
        raise ValueError('Not running the ROCK Pi S V1.3 image')


def check_boot():
    check_board()
    root = Path('/sys/dev/block', capture('findmnt', '-nro', 'MAJ:MIN', '-M', '/')).resolve(strict=True)
    ids = dict(line.split('=', 1) for line in (DATA/'ids').read_text().splitlines())
    if ids.get('ROOT_START') == '32768':
        if (not re.search(r'/ff480000\.mmc/.*/block/(mmcblk[0-9]+)/\1p1$', str(root))
                or (root/'start').read_text().strip() != ids['ROOT_START']
                or capture('blkid', '-s', 'PARTUUID', '-o', 'value', '/dev/'+root.name) != ids['ROOT_PART']
                or capture('findmnt', '-nro', 'FSTYPE', '-M', '/') != 'ext4'
                or BOOT.resolve() != BOOT or (BOOT/'rockchip').is_symlink()
                or capture('findmnt', '-nro', 'TARGET', '-T', BOOT/'rockchip') != '/'):
            raise ValueError('Expected /boot on the verified ext4 root')
        return False
    if not re.search(r'/ff480000\.mmc/.*/block/(mmcblk[0-9]+)/\1p2$', str(root)):
        raise ValueError('Root is not on the expected TF controller')
    boot_disk = root.parent.name+'p1'
    if (capture('findmnt', '-nro', 'SOURCE', '-M', BOOT) != '/dev/'+boot_disk or
            capture('findmnt', '-nro', 'FSTYPE', '-M', BOOT) != 'vfat'):
        raise ValueError('Expected the FAT boot partition on the same TF card')
    for name, key in ((root.name, 'ROOT_PART'), (boot_disk, 'BOOT_PART')):
        if capture('blkid', '-s', 'PARTUUID', '-o', 'value', '/dev/'+name) != ids[key]:
            raise ValueError('Unexpected PARTUUID on '+name)
    return 'ro' in capture('findmnt', '-nro', 'OPTIONS', '-M', BOOT).split(',')


def paths():
    sd = (BOOT/'sdnand.on').is_file()
    directory = BOOT/'rockchip'
    return (directory/('rk3308-rock-pi-s'+('-sdnand' if sd else '')+'.dtb'),
            directory/('extrasd.dtb' if sd else 'extra.dtb'))


def pending():
    _, custom = paths()
    if not custom.exists():
        return []
    return validate(get(custom, '/chosen', 'rockpis,profiles').split(','))


def active():
    prop = TREE/'chosen/rockpis,profiles'
    return prop.read_bytes().rstrip(b'\0').decode().split(',') if prop.is_file() else []


def status():
    print('Active pins      ', ', '.join(active()) or 'board defaults')
    try:
        print('Next boot        ', ', '.join(pending()) or 'board defaults')
    except (ValueError, subprocess.CalledProcessError):
        print('Next boot         invalid profile, use reset')
    print('USB gadget       ', usb.selected(), '(configured)')
    print('USB/IP server    ', subprocess.run(['systemctl', 'is-active', '--quiet',
                                              'rockpis-usbip.service']).returncode == 0)
    for pattern in ['gpiochip*', 'i2c-*', 'spidev*', 'ttyS*', 'iio:device*', 'snd/control*']:
        print(pattern.ljust(17), ' '.join(str(x) for x in sorted(Path('/dev').glob(pattern))) or '-')


def change(op, names):
    ro = check_boot()
    base, custom = paths()
    if op == 'reset':
        future = []
    else:
        if not names or set(names) - profiles.keys():
            raise ValueError('Use set-hardware list to choose a profile')
        before = set(pending())
        future = validate(before | set(names) if op == 'enable' else before - set(names))
        if before == set(future):
            print('No changes')
            return
    with tempfile.TemporaryDirectory(dir='/run') as tmp:
        built = Path(tmp)/'next.dtb'
        if future:
            compose(base, DATA/'overlays', future, built)
        # Only the optional tree changes. Keep both original DTBs and boot.scr intact.
        if ro:
            call('mount', '-o', 'remount,rw', str(BOOT))
        try:
            if future:
                with tempfile.NamedTemporaryFile(dir=custom.parent, prefix='new-', delete=False) as f:
                    temp = Path(f.name)
                    try:
                        f.write(built.read_bytes())
                        f.flush()
                        os.fsync(f.fileno())
                        if temp.read_bytes() != built.read_bytes():
                            raise IOError('TF read-back mismatch')
                        os.replace(temp, custom)
                    finally:
                        temp.unlink(missing_ok=True)
            else:
                custom.unlink(missing_ok=True)
            call('sync', '-f', str(BOOT))
        finally:
            if ro:
                call('mount', '-o', 'remount,ro', str(BOOT))
    print('Saved for the next boot  '+(', '.join(future) or 'board defaults'))
    print('Reboot when ready. Recovery path: /boot/rockchip/'+custom.name)


def spi_bind():
    check_board()
    mark = b'radxa,rockpis-v13-spi-header\0'
    names = active()
    # The SHT3x driver has an I2C ID table but no OF modalias in 6.18.
    if any(name.startswith('sht3x-') for name in names):
        call('modprobe', 'sht3x')
    targets = [f'spi{idx}.0' for idx in (1, 2) if f'spi{idx}' in names]
    if not targets:
        return
    call('modprobe', 'spi-rockchip')
    call('modprobe', 'spidev')
    for target in targets:
        device = Path('/sys/bus/spi/devices')/target
        marker = device/'of_node/compatible'
        for _ in range(40):
            if marker.is_file():
                break
            time.sleep(.1)
        if marker.read_bytes() != mark:
            raise ValueError('Refusing to bind an unknown SPI device')
        driver = device/'driver'
        if driver.exists():
            if driver.resolve().name != 'spidev':
                raise ValueError('SPI device is already claimed by another driver')
            continue
        (device/'driver_override').write_text('spidev\n')
        Path('/sys/bus/spi/drivers/spidev/bind').write_text(target+'\n')


def usbip(action):
    unit = 'rockpis-usbip.service'
    if action == 'client':
        call('modprobe', 'vhci-hcd')
        call('usbip', 'port')
    elif action == 'list':
        call('usbip', 'list', '-l')
    elif action == 'server':
        print('USB/IP listens on TCP 3240 without authentication or encryption.')
        if input('On an isolated, trusted network only. Type SHARE to start > ') == 'SHARE':
            call('systemctl', 'start', unit)
            print('No automatic exports. Use usbip bind only for a device you intend to share.')
    elif action == 'stop':
        call('systemctl', 'stop', unit)
        print('Listener stopped. To release a bound device use usbip unbind -b BUSID.')
    else:
        raise ValueError(HELP)


def diagnostics(kind):
    if kind == 'gpio':
        call('gpioinfo')
    elif kind == 'adc':
        for device in sorted(Path('/sys/bus/iio/devices').glob('iio:device*')):
            print(device, (device/'name').read_text().strip())
            for p in sorted(device.glob('in_voltage*_raw')):
                try:
                    print('  ', p.name, p.read_text().strip())
                except OSError as e:
                    print('  ', e)
    elif kind == 'sensors':
        for pattern in ['class/hwmon/hwmon*/name', 'bus/iio/devices/iio:device*/name',
                        'bus/w1/devices/28-*/temperature', 'class/thermal/thermal_zone*/temp']:
            for p in sorted(Path('/sys').glob(pattern)):
                print(p, p.read_text().strip())
        call('i2cdetect', '-l')


def choose(items):
    for n, title in enumerate(items, 1):
        print(f'{n:2}. {title}')
    reply = input('Select a number or press Enter to cancel > ').strip()
    if not reply:
        return None
    if not reply.isdecimal() or not 1 <= int(reply) <= len(items):
        raise ValueError('Invalid selection')
    return int(reply)-1


def menu():
    print('ROCK Pi S V1.3 hardware settings')
    choice = choose(GROUPS)
    if choice is None:
        return
    group = GROUPS[choice]
    if group == 'Show status':
        return status()
    if group == 'Restore default pin assignments':
        if input('Reset optional pins for the next boot? [y/N] ').lower() == 'y':
            change('reset', [])
        return
    if group == 'USB Gadget':
        idx = choose([n+' - '+label for n, label in usb.MODES.items()])
        if idx is not None:
            check_board()
            usb.set_mode(list(usb.MODES)[idx])
        return
    if group == 'USB/IP':
        idx = choose(['Load client', 'List local USB devices', 'Start server', 'Stop server'])
        if idx is not None:
            check_board()
            usbip(('client', 'list', 'server', 'stop')[idx])
        return
    if group == 'ADC':
        return diagnostics('adc')
    if group == 'GPIO':
        print('Use gpioinfo, gpioget and gpioset for unused lines. See set-hardware gpio.')
    if group == 'I2C':
        print('I2C1 on H1 3/5 is enabled unless gpio35 is selected.')
    if group == 'Sensors':
        print('Select only a connected device at its actual address. No automatic scan.')
    selected = pending()
    entries = [name for name, p in profiles.items() if p.group == group]
    print('[x] selected for the next boot. Header pins are numbered 1-52.')
    idx = choose([('[x] ' if n in selected else '[ ] ')+profiles[n].title for n in entries])
    if idx is not None:
        name = entries[idx]
        op = 'disable' if name in selected else 'enable'
        if input(f'{op.capitalize()} {name} for the next boot? [y/N] ').lower() == 'y':
            change(op, [name])


def main(args):
    if args in (['--help'], ['help']):
        print(HELP)
        return
    if args == ['list']:
        for name, profile in profiles.items():
            print(f'{name:16} {profile.title}')
        return
    if os.geteuid():
        raise ValueError('Run sudo set-hardware')
    if args == ['--stop-gadget']:
        return usb.stop()
    if args == ['--start-gadget']:
        check_board()
        return usb.start()
    if args == ['--bind-spi']:
        return spi_bind()
    with open('/run/rockpis-hardware.lock', 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if not args:
            return menu()
        if args == ['status']:
            return status()
        if len(args) == 1 and args[0] in ('gpio', 'adc', 'sensors'):
            return diagnostics(args[0])
        if args[0] in ('enable', 'disable') or args == ['reset']:
            return change(args[0], args[1:])
        if len(args) == 2 and args[0] in ('gadget', 'usbip'):
            check_board()
            return usb.set_mode(args[1]) if args[0] == 'gadget' else usbip(args[1])
        raise ValueError(HELP)


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except (ValueError, OSError, subprocess.CalledProcessError, EOFError, KeyboardInterrupt) as exc:
        sys.exit('set-hardware failed. '+str(exc))
