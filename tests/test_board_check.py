#!/usr/bin/env python3
"""No board, root, real SSH, physical devices, or package installation required."""
from contextlib import ExitStack, redirect_stdout
import importlib.util
import io
import os
from pathlib import Path
import struct
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid
import zlib

ROOT = Path(__file__).resolve().parents[1]
PROBE = ROOT/'scripts/check-rockpis.py'
LAUNCH = ROOT/'Check-ROCK-Pi-S.command'
spec = importlib.util.spec_from_file_location('boardcheck', PROBE)
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)


def fake_makedev(major, minor):
    return (major << 8) | minor


def fake_major(device):
    return device >> 8


def fake_minor(device):
    return device & 0xff


def disk_fixture(sectors=4000000, shrink=0, root_start=262144):
    entries = bytearray(16384)
    for i, start, end, ident in [(0, 32768, root_start-1, b.BOOT_ID),
                                 (128, root_start, sectors-34-shrink, b.ROOT_ID)]:
        entries[i+16:i+32] = uuid.UUID(ident).bytes_le
        struct.pack_into('<QQ', entries, i+32, start, end)
    parts = {}
    for now, other, table in [(1, sectors-1, 2), (sectors-1, 1, sectors-33)]:
        sector = bytearray(512)
        struct.pack_into('<8s4I4Q16sQIII', sector, 0, b'EFI PART', 65536, 92, 0, 0,
                         now, other, 34, sectors-34, uuid.UUID(b.DISK_ID).bytes_le,
                         table, 128, 128, zlib.crc32(entries))
        struct.pack_into('<I', sector, 16, zlib.crc32(sector[:92]))
        parts[now*512] = sector
        parts[table*512] = entries.copy()
    return parts


class BoardCheck(unittest.TestCase):
    def setUp(self):
        self.log = io.StringIO()
        resources = ExitStack()
        self.addCleanup(resources.close)
        resources.enter_context(redirect_stdout(self.log))
        b.EVENTS.clear()

    def test_baseline(self):
        self.assertEqual(b.REQUIRED, (ROOT/'configs/required').read_text().splitlines())
        ids = dict(row.split('=', 1) for row in (ROOT/'configs/ids').read_text().splitlines())
        self.assertEqual([b.COMPACT_ID, b.SWAP_ID, b.COMPACT_DISK, b.COMPACT_UUID],
                         [ids[k] for k in ['ROOT_PART', 'SWAP_PART', 'DISK_GUID', 'ROOT_UUID']])
        self.assertEqual(b.COMPACT_START, int(ids['ROOT_START']))
        self.assertTrue(all(len(v) == 64 for v in b.BOOT_FILES.values()))

    def test_boot_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'boot.sha256'
            self.assertEqual(b.boot_reference(path), ('公开 rc2', b.BOOT_FILES))
            current = dict(b.BOOT_FILES, **{'initrd.img': 'e'*64})
            lines = [f'{digest}  {name}\n' for name, digest in current.items()]
            path.write_text(''.join(lines))
            self.assertEqual(b.boot_reference(path), ('本次镜像', current))
            for invalid in [lines[:-1], lines+[lines[0]], ['f'*64+'  ../Image\n']+lines[1:],
                            ['malformed  Image\n']+lines[1:]]:
                path.write_text(''.join(invalid))
                with self.assertRaises(b.CheckError):
                    b.boot_reference(path)

    def test_minimal_userspace(self):
        with patch.object(b, 'command', return_value='en_US.utf8') as command, \
             patch.object(b.Path, 'resolve', return_value=Path('/usr/share/zoneinfo/Asia/Shanghai')), \
             patch.object(b, 'read', side_effect=['resolute resolute-security universe archive.ubuntu.com',
                                                  'Pin-Priority: -1 flash-kernel u-boot-* linux-image-*']):
            b.packages()
        command.assert_called_once_with('locale', '-a')
        self.assertEqual(b.EVENTS['PASS'], 2)

    def test_device_filter(self):
        root = '/sys/devices/platform/ff480000.mmc/mmc_host/mmc1/mmc1:0001/block/'
        for n in ['mmcblk0', 'mmcblk1', 'mmcblk10']:
            self.assertEqual(b.disk_name(root+n+'/'+n+'p2'), n)
            self.assertEqual(b.disk_name(root+n+'/'+n+'p1', True), n)
        for name in [root+'mmcblk0/mmcblk1p2', root+'mmcblk0/mmcblk0p1', '/dev/sda',
                     '/sys/devices/virtual/block/dm-0', root.replace('ff48', 'ff49')+'mmcblk0/mmcblk0p2']:
            with self.assertRaises(b.CheckError):
                b.disk_name(name)

    def test_gpt_and_growth(self):
        n = 4000000
        parts = disk_fixture(n)
        self.assertEqual(b.gpt(lambda off, length: bytes(parts[off][:length]), n), n-33-262144)
        for start in (b.ROOT_START, b.ROOT_START-1):
            parts = disk_fixture(n, root_start=start)

            def read_at(off, length):
                return bytes(parts[off][:length])

            with self.assertRaises(b.CheckError):
                b.gpt(read_at, n)
            if start == b.ROOT_START:
                self.assertEqual(b.gpt(read_at, n, start), n-33-start)
            else:
                with self.assertRaises(b.CheckError):
                    b.gpt(read_at, n, start)
                with self.assertRaises(b.CheckError):
                    b.gpt(read_at, n, b.ROOT_START)
        for sector in [1, 2, n-33, n-1]:
            parts = disk_fixture(n)
            parts[sector*512][18] ^= 1
            with self.assertRaises(b.CheckError):
                b.gpt(lambda off, length: bytes(parts[off][:length]), n)
        parts = disk_fixture(n, 99999)
        with self.assertRaises(b.CheckError):
            b.gpt(lambda off, length: bytes(parts[off][:length]), n)

    def test_nominal_capacities(self):
        sizes = {'/tmp': 128, '/boot': 64}

        def statvfs(mount):
            return SimpleNamespace(f_frsize=4096, f_blocks=sizes[mount]*256, f_bavail=1000)

        for mem_kib, mib in ((234496, 128), (393215, 128), (393216, 256), (497050, 256)):
            with patch.object(b, 'read', return_value=str(mib*b.MIB+4096)), \
                 patch.object(b.os, 'sysconf', return_value=4096), \
                 patch.object(b, 'command', return_value='tmpfs'), \
                 patch.object(b.os, 'statvfs', side_effect=statvfs):
                b.capacities(mem_kib, mib*1024)
                with self.assertRaises(b.CheckError):
                    b.capacities(mem_kib, mib*1024-4)
                for mount in sizes:
                    sizes[mount] -= 1
                    with self.assertRaisesRegex(b.CheckError, mount):
                        b.capacities(mem_kib, mib*1024)
                    sizes[mount] += 1

    def test_active_hybrid_swap_not_pending_config(self):
        files = {
            '/proc/meminfo': 'MemTotal: 495616 kB\nMemAvailable: 276480 kB',
            '/proc/uptime': '3600 200', '/proc/loadavg': '0.5 0.2 0.1',
            '/proc/swaps': ('Filename Type Size Used Priority\n/dev/zram0 partition 327680 0 100\n'
                            '/var/lib/rockpis-memory/swapfile file 262140 0 10'),
            '/run/rockpis-memory.json': '{"zram_mib":320,"disk_mib":256,"swappiness":60}',
        }
        with patch.object(Path, 'exists', return_value=True), patch.object(b.os, 'sysconf', return_value=4096), \
                patch.object(b, 'read', side_effect=lambda path: files[str(path)]):
            self.assertEqual(b.memory(), (495616, 327680, 320))
            files['/proc/swaps'] = files['/proc/swaps'].removesuffix(' 10') + ' 9'
            with self.assertRaises(b.CheckError):
                b.memory()

    def test_zswap_partition_not_zram(self):
        files = {
            '/proc/meminfo': 'MemTotal: 495616 kB\nMemAvailable: 276480 kB',
            '/proc/uptime': '3600 200', '/proc/loadavg': '0.5 0.2 0.1',
            '/proc/swaps': 'Filename Type Size Used Priority\n/dev/testp2 partition 262140 0 10',
            '/run/rockpis-memory.json': '{"zram_mib":0,"disk_mib":256,"zswap_pct":10}',
            '/sys/module/zswap/parameters/enabled':'Y', '/sys/module/zswap/parameters/max_pool_percent':'10',
            str(b.SWAP_MIB):'256',
        }
        with patch.object(Path, 'exists', return_value=True), patch.object(Path, 'is_file', return_value=True), \
                patch.object(Path, 'resolve', return_value=Path('/dev/testp2')), \
                patch.object(b.os, 'sysconf', return_value=4096), \
                patch.object(b, 'read', side_effect=lambda path: files[str(path)]):
            self.assertEqual(b.memory(), (495616, 0, 0))
            files['/sys/module/zswap/parameters/enabled'] = 'N'
            with self.assertRaisesRegex(b.CheckError, 'ZSWAP'):
                b.memory()

    def test_cpu_name_requires_all_native_cores(self):
        model = 'model name\t: RK3308 Cortex-A35\n'
        for count in (0, 3, 4):
            with patch.object(b, 'read', side_effect=['0-3', model * count]), \
                 patch.object(b, 'result') as result, patch.object(Path, 'exists', return_value=False):
                b.cpu()
                found = [item for item in result.call_args_list if item.args[:2] == ('PASS', 'CPU 型号')]
                self.assertEqual(len(found), int(count == 4))

    def test_pmu_registration(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bus = root/'bus/event_source/devices'
            bus.mkdir(parents=True)
            b.arm_pmu(bus)
            self.assertEqual(b.EVENTS['WARN'], 1)
            pmu = root/'devices/platform/arm-pmu/armv8_cortex_a35'
            pmu.mkdir(parents=True)
            (bus/pmu.name).symlink_to('../../../devices/platform/arm-pmu/armv8_cortex_a35')
            b.arm_pmu(bus)
            self.assertEqual(b.EVENTS['WARN'], 2)
            (pmu/'type').write_text('4\n')
            b.arm_pmu(bus)
            self.assertEqual(b.EVENTS['PASS'], 1)
            self.assertEqual(b.EVENTS['WARN'], 2)
            self.assertIn(str(pmu.resolve()), self.log.getvalue())
            (pmu/'type').write_text('invalid\n')
            b.arm_pmu(bus)
            self.assertEqual(b.EVENTS['WARN'], 3)

    def test_ext4_after_online_growth(self):
        # rc3 first boot. Whole-card reads can still show the original
        # 393216 blocks after the mounted partition has grown to 3856763.
        node = Path('/sys/class/block/mmcblk1p2')
        sectors = 30854111
        dev = fake_makedev(179, 10)
        sb = bytearray(1024)
        sb[56:58] = b'\x53\xef'
        # ext4 stores the UUID in canonical byte order. Only the GPT fixture
        # above uses bytes_le. os.pread returns a new immutable bytes object.
        fsid = uuid.UUID(b.ROOT_UUID)
        sb[104:120] = fsid.bytes
        struct.pack_into('<I', sb, 24, 2)
        struct.pack_into('<I', sb, 4, 3856763)
        with patch.object(b, 'os', O_RDONLY=os.O_RDONLY, O_NOFOLLOW=os.O_NOFOLLOW,
                          O_CLOEXEC=os.O_CLOEXEC, major=fake_major, minor=fake_minor) as device, \
             patch.object(b, 'read', return_value='179:10'):
            device.stat.return_value.st_dev = dev
            device.open.return_value = 81
            device.fstat.return_value.st_mode = b.stat.S_IFBLK
            device.fstat.return_value.st_rdev = dev
            device.pread.return_value = bytes(sb)
            self.assertEqual(b.root_blocks(node, sectors), 3856763)
            device.stat.assert_called_once_with('/')
            device.open.assert_called_once_with('/dev/mmcblk1p2', os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
            device.pread.assert_called_once_with(81, 1024, 1024)
            device.close.assert_called_once_with(81)
            sb[104:120] = fsid.bytes_le
            device.pread.return_value = bytes(sb)
            with self.assertRaisesRegex(b.CheckError, 'ext4 超级块不匹配'):
                b.root_blocks(node, sectors)
            sb[104:120] = fsid.bytes
            for count in (393216, 3856764):
                struct.pack_into('<I', sb, 4, count)
                device.pread.return_value = bytes(sb)
                with self.assertRaisesRegex(b.CheckError, str(count)):
                    b.root_blocks(node, sectors)
            device.pread.return_value = bytes(sb[:500])
            with self.assertRaisesRegex(b.CheckError, '短读'):
                b.root_blocks(node, sectors)
            device.fstat.return_value.st_rdev = fake_makedev(179, 8)
            device.pread.reset_mock()
            with self.assertRaisesRegex(b.CheckError, '设备号'):
                b.root_blocks(node, sectors)
            device.pread.assert_not_called()
            self.assertEqual(device.open.call_count, device.close.call_count)

    def test_wrong_board_early_exit(self):
        with patch.object(b.sys, 'platform', 'darwin'), patch.object(b, 'tf') as tf, \
             patch.object(b, 'run') as run:
            self.assertEqual(b.main(True), 3)
            tf.assert_not_called()
            run.assert_not_called()

    def test_release_families_and_current_message(self):
        files = {
            '/etc/os-release': 'ID=ubuntu\nVERSION_ID="26.04"\nVERSION_CODENAME=resolute\n',
            '/proc/device-tree/model': b.MODEL,
            '/proc/device-tree/compatible': 'radxa,rockpis\0rockchip,rk3308\0',
        }
        for release in b.RELEASES:
            with patch.object(b, 'KERNEL', release), \
                 patch.object(b.sys, 'platform', 'linux'), \
                 patch.object(b.os, 'uname', return_value=SimpleNamespace(machine='aarch64')), \
                 patch.object(b.os, 'geteuid', return_value=0), \
                 patch.object(b, 'read', side_effect=lambda path: files[path]):
                self.assertTrue(b.identity())
        for release in ('6.18.70-rockpis-v13-gw3', '6.18.70-rockpis-v13-gw',
                        '6.18.70-rockpis-v13-gw1-extra', '6.18.70-rockpis-v13 '):
            with patch.object(b, 'KERNEL', release), \
                 patch.object(b.sys, 'platform', 'linux'), \
                 patch.object(b.os, 'uname', return_value=SimpleNamespace(machine='aarch64')), \
                 patch.object(b.os, 'geteuid', return_value=0), \
                 patch.object(b, 'read', side_effect=lambda path: files[path]):
                with self.assertRaises(b.CheckError) as caught:
                    b.identity()
                self.assertIn(release, str(caught.exception))

    def test_config_requirements_are_version_aware(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'expansion.required'
            path.write_text('EXFAT_FS=m\nWIREGUARD=m\nI2C_MUX_PCA954x=m\n')
            with patch.object(b, 'EXPANSION_REQUIRED', path):
                for release in (b.BASELINE, b.GW1):
                    with patch.object(b, 'read', side_effect=AssertionError('manifest must not be read')):
                        self.assertEqual(b.config_requirements(release),
                                         ['CONFIG_'+name for name in b.REQUIRED])
                required = b.config_requirements(b.GW2)
                self.assertEqual(required[:len(b.REQUIRED)],
                                 ['CONFIG_'+name for name in b.REQUIRED])
                self.assertEqual(required[-3:], ['CONFIG_EXFAT_FS=m', 'CONFIG_WIREGUARD=m', 'CONFIG_I2C_MUX_PCA954x=m'])
            path.write_text('NOT A CONFIG LINE\n')
            with patch.object(b, 'EXPANSION_REQUIRED', path), self.assertRaises(b.CheckError):
                b.config_requirements(b.GW2)
            with patch.object(b, 'EXPANSION_REQUIRED', Path(tmp)/'missing'), self.assertRaises(b.CheckError):
                b.config_requirements(b.GW2)

    def test_gw2_drivers_check_every_expansion_module(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            required = root/'expansion.required'
            modules = root/'expansion.modules'
            required.write_text('EXFAT_FS=m\nWIREGUARD=m\n')
            names = ['exfat', 'wireguard', 'can-raw', 'uvcvideo']
            modules.write_text('\n'.join(names)+'\n')
            flags = {'CONFIG_'+name for name in b.REQUIRED}
            flags.update({'CONFIG_EXFAT_FS=m', 'CONFIG_WIREGUARD=m'})
            calls = []

            def fake_command(*args):
                calls.append(args)
                return b.GW2

            with patch.object(b, 'KERNEL', b.GW2), \
                 patch.object(b, 'EXPANSION_REQUIRED', required), \
                 patch.object(b, 'EXPANSION_MODULES', modules), \
                 patch.object(b, 'kernel_flags', return_value=flags), \
                 patch.object(b, 'command', side_effect=fake_command):
                b.drivers()
            checked = {args[-1] for args in calls}
            self.assertTrue(set(names) <= checked)
            self.assertTrue({'rtw88_8723ds', 'spidev', 'usbip-host'} <= checked)
            self.assertEqual(len(calls), len(checked))

            def wrong_version(*args):
                return b.GW1 if args[-1] == 'wireguard' else b.GW2

            with patch.object(b, 'KERNEL', b.GW2), \
                 patch.object(b, 'EXPANSION_REQUIRED', required), \
                 patch.object(b, 'EXPANSION_MODULES', modules), \
                 patch.object(b, 'kernel_flags', return_value=flags), \
                 patch.object(b, 'command', side_effect=wrong_version):
                with self.assertRaisesRegex(b.CheckError, 'wireguard'):
                    b.drivers()

            def missing_module(*args):
                if args[-1] == 'exfat':
                    raise subprocess.CalledProcessError(1, 'modinfo')
                return b.GW2

            with patch.object(b, 'KERNEL', b.GW2), \
                 patch.object(b, 'EXPANSION_REQUIRED', required), \
                 patch.object(b, 'EXPANSION_MODULES', modules), \
                 patch.object(b, 'kernel_flags', return_value=flags), \
                 patch.object(b, 'command', side_effect=missing_module):
                with self.assertRaisesRegex(b.CheckError, 'exfat'):
                    b.drivers()

    def test_gw2_feature_checks_allow_zstd_firmware(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for index, name in enumerate(b.GW2_FIRMWARE):
                target = root/(name+'.zst' if index % 2 else name)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(b'firmware')
            with patch.object(b, 'KERNEL', b.GW2), \
                 patch.object(b, 'FIRMWARE_ROOTS', (root,)), \
                 patch.object(b, 'tool_path', return_value='/usr/bin/tool'), \
                 patch.object(b, 'command', return_value=b.GW2):
                b.gw2_features()
            self.assertEqual(b.EVENTS['PASS'], 3)
            self.assertGreater(b.EVENTS['MANUAL'], 0)

    def test_gw2_feature_checks_fail_missing_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in b.GW2_FIRMWARE:
                if name == b.GW2_FIRMWARE[0]:
                    continue
                target = root/name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(b'firmware')
            with patch.object(b, 'KERNEL', b.GW2), \
                 patch.object(b, 'FIRMWARE_ROOTS', (root,)), \
                 patch.object(b, 'tool_path', return_value='/usr/bin/tool'), \
                 patch.object(b, 'command', return_value=b.GW2):
                with self.assertRaisesRegex(b.CheckError, b.GW2_FIRMWARE[0].split('/')[-1]):
                    b.gw2_features()
            with patch.object(b, 'KERNEL', b.GW2), \
                 patch.object(b, 'FIRMWARE_ROOTS', (root,)), \
                 patch.object(b, 'tool_path', lambda name: None if name == 'wg' else '/usr/bin/tool'), \
                 patch.object(b, 'command', return_value=b.GW2):
                with self.assertRaisesRegex(b.CheckError, 'wg'):
                    b.gw2_features()

    def test_selection_and_safety(self):
        checks = ['identity', 'tf', 'layout', 'boot_files', 'cpu', 'memory', 'thermal', 'services', 'ssh',
                  'ethernet', 'wireless', 'packages', 'leds', 'drivers', 'headers', 'online', 'io_test', 'logs']
        for full, failed in [(False, None), (True, None), (True, 'tf'), (True, 'layout'), (True, 'boot_files')]:
            with ExitStack() as resources:
                mocks = {k: resources.enter_context(patch.object(b, k, return_value=True)) for k in checks}
                if failed:
                    mocks[failed].side_effect = b.CheckError('simulated error')
                self.assertEqual(b.main(full), int(bool(failed)))
                self.assertEqual(mocks['io_test'].called, full and not failed)
                self.assertEqual(mocks['online'].called, full)
                if failed == 'tf':
                    mocks['layout'].assert_not_called()
                    mocks['boot_files'].assert_not_called()

    def test_gw2_features_are_selected_only_for_gw2(self):
        checks = ['identity', 'tf', 'layout', 'boot_files', 'cpu', 'memory', 'thermal', 'services',
                  'ssh', 'ethernet', 'wireless', 'packages', 'leds', 'drivers', 'headers',
                  'gw2_features', 'online', 'io_test', 'logs']
        for release, expected in [(b.GW1, False), (b.GW2, True)]:
            with ExitStack() as resources:
                mocks = {name: resources.enter_context(patch.object(b, name, return_value=True))
                         for name in checks}
                resources.enter_context(patch.object(b, 'KERNEL', release))
                self.assertEqual(b.main(False), 0)
                self.assertEqual(mocks['gw2_features'].called, expected)

    def test_service_detection(self):
        text = '\n\n'.join('Id='+name+'.service\nActiveState=active\nUnitFileState=enabled\nNRestarts=0'
                           for name in ['ssh', 'NetworkManager', 'rockpis-provision', 'rockpis-leds',
                                        'rockpis-zram', 'systemd-resolved'])
        with patch.object(b, 'command', side_effect=[text, '']):
            b.services()
        self.assertEqual(b.EVENTS['PASS'], 7)
        with patch.object(b, 'command', side_effect=[text.replace('active', 'failed', 1), 'test.service']):
            b.services()
        self.assertEqual(b.EVENTS['FAIL'], 1)
        self.assertEqual(b.EVENTS['WARN'], 1)

    def test_faults_and_privacy(self):
        with patch.object(b, 'command', return_value='mmcblk1: I/O error login-secret\nFirmware failed secret2'):
            b.logs()
        self.assertEqual(b.EVENTS['FAIL'], 1)
        self.assertEqual(b.EVENTS['WARN'], 1)
        self.assertNotIn('secret', self.log.getvalue())

    def test_rc2_wireless_warnings(self):
        raw = ('bluetooth hci0: Direct firmware load for rtl_bt/rtl8723ds_fw.bin failed with error -2\n'
               'Bluetooth: hci0: RTL: firmware file rtl_bt/rtl8723ds_fw not found\n'
               'rtw88_8723ds mmc2:0001:1: efuse MAC invalid, using random')
        with patch.object(b, 'command', return_value=raw):
            b.logs()
        self.assertEqual(b.EVENTS['WARN'], 2)
        self.assertIn('RTL8723DS 蓝牙', self.log.getvalue())
        self.assertIn('Wi-Fi 硬件 MAC', self.log.getvalue())
        self.assertNotIn('其他固件', self.log.getvalue())

    def test_direct_io_sequence(self):
        for corrupt in [False, True]:
            memory = {}

            def write(fd, buf, pos):
                memory[pos] = bytes(buf)
                return len(buf)

            def read(fd, buffers, pos):
                buf = buffers[0]
                buf[:] = bytes(len(buf)) if corrupt else memory[pos]
                return len(buf)

            with patch.object(b.os, 'pwrite', write), patch.object(b.os, 'preadv', read, create=True), \
                 patch.object(b.os, 'fdatasync', create=True), patch.object(b.time, 'sleep'), \
                 patch.object(b, 'counters', side_effect=[(0, 0), (0, 1024), (0, 1024), (1024, 1024),
                                                         (1024, 1024), (2048, 2048)]):
                if corrupt:
                    with self.assertRaises(b.CheckError):
                        b.exercise(-1, None, True)
                else:
                    b.exercise(-1, None, True)
                    self.assertEqual(sum(map(len, memory.values())), 1048576)
                    self.assertEqual(b.EVENTS['PASS'], 4)

    def test_network_timeout_is_warning(self):
        with patch.object(b, 'run', side_effect=subprocess.TimeoutExpired('curl', 10)):
            b.check('archive', b.online, severity='WARN')
        self.assertEqual(b.EVENTS['WARN'], 1)

    def test_mac_launcher(self):
        # Replace the entire SSH invocation in a temporary copy. Never call a network command.
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            (tmp/'scripts').mkdir()
            (tmp/'scripts'/PROBE.name).write_bytes(PROBE.read_bytes())
            source = LAUNCH.read_text()
            start = source.index('ssh -tt ')
            end = source.index('    tee "$pipe"', start)
            source = source[:start]+'''fake_ssh() {
    printf '%s' "$payload" > "$HOME/encoded"
    printf '%s' "$full" > "$HOME/flag"
    printf 'simulated prompt\\r\\n=== ROCKPIS CHECK BEGIN ===\\r\\n[PASS] test\\r\\n'
    if [ "${CUT:-}" != 1 ]; then printf '=== ROCKPIS CHECK END ===\\r\\n'; fi
    printf 'excluded line\\r\\n'
    return 2
}
fake_ssh |
'''+source[end:]
            self.assertNotIn('ssh -tt ', source)
            launcher = tmp/LAUNCH.name
            launcher.write_text(source)
            env = dict(os.environ, HOME=str(tmp), CUT='0')

            def launch(*args, reply=''):
                return subprocess.run(['/bin/bash', str(launcher), *args], env=env, input=reply, text=True,
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10)

            for invalid in ['127.0.0.1', '10.0.0.256', 'host;uname', '-oProxyCommand=uname', '192.168.00.1']:
                self.assertEqual(launch(invalid).returncode, 3)
            self.assertFalse((tmp/'encoded').exists())
            result = launch(reply='192.168.1.22\n2\n\n')
            self.assertEqual(result.returncode, 2, result.stderr)
            import base64
            import gzip
            self.assertEqual(gzip.decompress(base64.b64decode((tmp/'encoded').read_bytes())), PROBE.read_bytes())
            self.assertEqual((tmp/'flag').read_text(), '--full')
            report, = tmp.glob('Downloads/rockpi/reports/*/report.txt')
            self.assertEqual(report.stat().st_mode & 0o077, 0)
            self.assertEqual(report.read_text(), '=== ROCKPIS CHECK BEGIN ===\n[PASS] test\n=== ROCKPIS CHECK END ===\n')
            env['CUT'] = '1'
            self.assertEqual(launch('10.0.0.4').returncode, 3)
            self.assertEqual((tmp/'flag').read_text(), '')


if __name__ == '__main__':
    unittest.main()
