#!/usr/bin/env python3
"""Exercise real overlays on both kernel DTBs, without accessing a host device."""
from itertools import combinations
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch
import subprocess
sys.path.insert(0, 'hardware')
import ctl
import usb
from profiles import profiles, validate, compose, get


# Compare the selected DT pinctrl phandles with the V1.3 schematic and SoC mux.
# Each tuple is (physical header number, GPIO bank, bank offset, mux).
PINS = {
    'gpio35': [('i2c1_xfer', [(3, 0, 11, 1), (5, 0, 12, 1)])],
    'i2c0': [('i2c0_xfer', [(23, 1, 24, 2), (24, 1, 25, 2)])],
    'i2c3': [('i2c3m0_xfer', [(11, 0, 15, 2), (13, 0, 16, 2)])],
    'pwm2': [('pwm2_pin', [(11, 0, 15, 1)])],
    'pwm3': [('pwm3_pin', [(13, 0, 16, 1)])],
    'uart1': [('uart1_xfer', [(24, 1, 25, 1), (23, 1, 24, 1)])],
    'uart2': [('uart2m0_xfer', [(19, 1, 23, 2), (21, 1, 22, 2)])],
    'uart3': [('uart3_xfer', [(39, 3, 13, 4), (40, 3, 12, 4)])],
    'spi1': [('spi1_clk', [(41, 3, 11, 3)]), ('spi1_csn0', [(39, 3, 13, 3)]),
             ('spi1_miso', [(42, 3, 10, 3)]), ('spi1_mosi', [(40, 3, 12, 3)])],
    'spi2': [('spi2_clk', [(23, 1, 24, 3)]), ('spi2_csn0', [(24, 1, 25, 3)]),
             ('spi2_miso', [(21, 1, 22, 3)]), ('spi2_mosi', [(19, 1, 23, 3)])],
}
for name, label, signal in [('i2s-in', 'sdi0', (28, 2, 13, 1)), ('i2s-out', 'sdo0', (18, 2, 9, 1))]:
    PINS[name] = [('i2s_8ch_0_sclktx', [(12, 2, 5, 1)]), ('i2s_8ch_0_lrcktx', [(22, 2, 7, 1)]),
                  ('i2s_8ch_0_'+label, [signal])]


def cells(tree, node, prop):
    data = subprocess.check_output(['fdtget', '-t', 'u', tree, node, prop], text=True)
    return [int(x) for x in data.split()]


def check_mux(tree, name):
    profile = profiles[name]
    if name in PINS:
        refs, reserved = [], set()
        for label, rows in PINS[name]:
            path = get(tree, '/__symbols__', label)
            refs += cells(tree, path, 'phandle')
            pins = cells(tree, path, 'rockchip,pins')
            assert len(pins) == 4*len(rows), label
            for i, (number, bank, offset, mux) in enumerate(rows):
                assert pins[4*i:4*i+3] == [bank, offset, mux], (label, pins)
                reserved.add(('H1.' if number <= 26 else 'H2.')+str(number))
        assert cells(tree, profile.node, 'pinctrl-0') == refs, name
        assert set(profile.resources) == reserved, name
    elif name in ('dht11', 'w1'):
        ref = cells(tree, get(tree, '/__symbols__', 'gpio0'), 'phandle')
        assert cells(tree, profile.node, 'gpios') == ref + [17, 0]
        assert profile.resources == ('H1.15',)
    elif profile.group == 'Sensors':
        address = int(name.split('-')[-1], 16)
        assert cells(tree, profile.node, 'reg') == [address]
        assert profile.resources == (f'i2c1@{address:02x}',)
        assert get(tree, '/i2c@ff050000', 'status') == 'okay'
    else:
        assert name == 'codec'
        assert get(tree, '/i2s@ff320000', 'status') == 'okay'


def rejected(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError(args)


def conflicts(a, b):
    return bool(set(profiles[a].resources) & set(profiles[b].resources)) or (
        'gpio35' in (a, b) and any(r.startswith('i2c1@') for r in
                                   profiles[a].resources + profiles[b].resources))


def fatal(*args, **kwargs):
    raise AssertionError('Unexpected device access '+str(args))


assert not sys.flags.optimize
for a, b in combinations(profiles, 2):
    if conflicts(a, b):
        rejected(validate, [a, b])
    else:
        assert len(validate([a, b])) == 2
for pair in ['uart1 i2c0', 'spi2 uart2', 'spi1 uart3', 'pwm2 i2c3', 'pwm3 i2c3',
             'w1 dht11', 'i2s-in i2s-out', 'gpio35 bme280-76', 'bmp280-76 bme280-76',
             'lm75-48 ads1115-48', 'sht4x-44 sht3x-44', 'ina219-40 ina226-40']:
    rejected(validate, pair.split())
for invalid in ['../tty', 'mmc', 'uart0', 'uart4', 'pwm0', 'spi0', 'bme280-00', '']:
    rejected(validate, [invalid])
print('PASS profile conflicts, duplicate addresses, invalid names and protected interfaces')

folder = Path('work/root/usr/share/rockpis-hardware/overlays')
assert {p.stem for p in folder.glob('*.dtbo')} == set(profiles)
trees = sorted(Path('work/check/rockchip').glob('*.dtb'))
assert len(trees) == 2
with tempfile.TemporaryDirectory(dir='work') as tmp:
    tmp = Path(tmp)
    out = tmp/'result.dtb'
    for base in trees:
        for n in profiles:
            compose(base, folder, [n], out)
            check_mux(out, n)
        for names in ['spi2 spi1 codec pwm2 pwm3 i2s-out w1 bme280-76 ina219-40',
                      'uart1 uart2 uart3 i2c3 i2s-in dht11 sht3x-44 ads1115-48',
                      'gpio35 i2c0 uart2 spi1']:
            compose(base, folder, names.split(), out)
            assert get(out, '/chosen', 'stdout-path') == 'serial0:1500000n8'
            assert get(out, '/usb@ff400000', 'dr_mode') == 'peripheral'
            assert get(out, '/mmc@ff490000', 'status') == ('okay' if '-sdnand' in base.name else 'disabled')
        print('PASS', base.name, len(profiles), 'individual overlays, pin mux, addresses and three combined configurations')

    # The runtime manager must never invoke mount here. Use only temporary files.
    boot = tmp/'boot'
    (boot/'rockchip').mkdir(parents=True)
    for base in trees:
        (boot/'rockchip'/base.name).write_bytes(base.read_bytes())
    with patch.object(ctl, 'BOOT', boot), patch.object(ctl, 'DATA', folder.parent), \
         patch.object(ctl, 'check_boot', return_value=False), patch.object(ctl, 'call') as actions:
        ctl.change('enable', ['spi2'])
        assert ctl.pending() == ['spi2']
        rejected(ctl.change, 'enable', ['uart2'])
        assert ctl.pending() == ['spi2']
        ctl.change('disable', ['spi2'])
        assert not ctl.pending()
        (boot/'sdnand.on').touch()
        ctl.change('enable', ['pwm2'])
        assert (boot/'rockchip/extrasd.dtb').is_file()
        ctl.change('reset', [])
        assert not ctl.pending()
        assert all(args.args[0] == 'sync' for args in actions.call_args_list)
    for base in trees:
        assert base.read_bytes() == (boot/'rockchip'/base.name).read_bytes()
    print('PASS optional boot files, rollback and preservation of both original DTBs')

    for mode in usb.HID:
        proto, length, desc = usb.HID[mode]
        assert proto in (1, 2) and length in (3, 8) and desc[-1] == 0xc0
    assert usb.mac('test', 'device') != usb.mac('test', 'host')
    assert usb.mac('test', 'device').startswith('02:')
    share = Path('work/root/var/lib/rockpis/usb-share.img')
    assert usb.backing(share) == share
    (tmp/'link').symlink_to(share.resolve())
    rejected(usb.backing, tmp/'link')
    rejected(usb.backing, tmp)
    rejected(usb.set_mode, '../storage')
    with patch.object(usb, 'CONFIG', tmp/'mode'), patch.object(subprocess, 'run', side_effect=fatal):
        assert usb.selected() == 'off'
        usb.start()
        for mode in usb.MODES:
            usb.save(mode)
            assert usb.selected() == mode
        usb.save('off')
        assert not usb.CONFIG.exists()
    with patch.object(ctl, 'call', side_effect=fatal), patch('builtins.input', return_value='no'):
        ctl.usbip('server')
    print('PASS default-off, gadget choices, HID descriptors, storage guards and USB/IP refusal')
