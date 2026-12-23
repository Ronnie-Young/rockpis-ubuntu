#!/usr/bin/env python3
"""Offline unit tests for rockpis-driver-test; no root, netns, or block devices."""
import importlib.util
from importlib.machinery import SourceFileLoader
import io
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT/'scripts/rockpis-driver-test'
spec = importlib.util.spec_from_file_location(
    'rockpis_driver_test', SCRIPT, loader=SourceFileLoader('rockpis_driver_test', str(SCRIPT)))
d = importlib.util.module_from_spec(spec)
spec.loader.exec_module(d)


def report_for():
    stream = io.StringIO()
    return d.Report(stream), stream


class DriverTestCLI(unittest.TestCase):
    def test_help_exits_zero_without_target_or_root(self):
        proc = subprocess.run([sys.executable, '-I', '-B', str(SCRIPT), '--help'],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              text=True, timeout=10)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        for text in ('--network', '--storage', '--all', 'Exit codes',
                     'SKIP/UNVERIFIED', 'wrong system'):
            self.assertIn(text, proc.stdout)
        self.assertNotIn('Traceback', proc.stderr)

    def test_default_and_active_refuse_non_target(self):
        if d.environment_problem() is None:
            self.skipTest('target board: do not launch active suites from tests')
        for arguments in ([], ['--network'], ['--storage'], ['--all']):
            proc = subprocess.run([sys.executable, '-I', '-B', str(SCRIPT), *arguments],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True, timeout=10)
            self.assertEqual(proc.returncode, d.EXIT_ENV,
                             f'{arguments}: {proc.stdout} {proc.stderr}')
            self.assertIn('目标环境', proc.stdout + proc.stderr)

    def test_help_does_not_require_model(self):
        # Even a machine with no /proc/device-tree must be able to print help.
        with patch.object(d, 'environment_problem', return_value='simulated'):
            proc = subprocess.run([sys.executable, '-I', '-B', str(SCRIPT), '--help'],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True, timeout=10)
            self.assertEqual(proc.returncode, 0)


class EnvironmentAndExitCodes(unittest.TestCase):
    def test_release_is_exactly_gw2(self):
        self.assertEqual(d.RELEASE, '6.18.70-rockpis-v13-gw2')

    def test_environment_problem(self):
        def simulated(release=d.RELEASE, machine='aarch64', euid=0, platform='linux',
                      model=d.MODEL, compatible='radxa,rockpis\0rockchip,rk3308\0'):
            values = {
                '/proc/device-tree/model': model,
                '/proc/device-tree/compatible': compatible,
            }
            with patch.object(d.sys, 'platform', platform), \
                 patch.object(d.os, 'uname',
                              return_value=SimpleNamespace(release=release, machine=machine)), \
                 patch.object(d.os, 'geteuid', return_value=euid), \
                 patch.object(d, 'read', side_effect=lambda path: values[path]):
                return d.environment_problem()

        self.assertIn('Linux', simulated(platform='darwin'))
        self.assertIn('6.18.70-rockpis-v13-gw2',
                      simulated(release='6.18.70-rockpis-v13-gw1'))
        self.assertIn('ARM64', simulated(machine='x86_64'))
        self.assertIn('sudo', simulated(euid=1000))
        self.assertIn('设备树', simulated(model='other'))
        self.assertIsNone(simulated())

    def test_report_exit_codes(self):
        report, stream = report_for()
        self.assertEqual(report.code(), 0)
        report.result('PASS', 'ok', 'secret-free')
        self.assertEqual(report.code(), 0)
        report.result('SKIP', 'unverified')
        self.assertEqual(report.code(), 2)
        report.result('FAIL', 'broken')
        self.assertEqual(report.code(), 1)
        self.assertIn('[PASS] ok', stream.getvalue())

    def test_main_environment_error_skips_active_work(self):
        with patch.object(d, 'environment_problem', return_value='wrong system'), \
             patch.object(d, 'run_static') as static, patch.object(d, 'run_network') as network, \
             patch.object(d, 'run_storage') as storage:
            self.assertEqual(d.main(['--all']), d.EXIT_ENV)
        static.assert_not_called()
        network.assert_not_called()
        storage.assert_not_called()

    def test_config_manifest_accepts_lowercase_kconfig_symbols(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'expansion.required'
            path.write_text('EXFAT_FS=m\nI2C_MUX_PCA954x=m\n')
            self.assertEqual(d.read_config_manifest(path),
                             ['EXFAT_FS=m', 'I2C_MUX_PCA954x=m'])

    def test_static_suite_can_pass_without_devices(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root/'expansion.required'
            config.write_text('EXFAT_FS=m\n')
            modules = root/'expansion.modules'
            modules.write_text('exfat\nwireguard\n')
            firmware = root/'firmware'
            for name in d.GW2_FIRMWARE:
                target = firmware/(name+'.zst')
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(b'fw')
            report, _ = report_for()
            flags = set(d.STATIC_CONFIG_REQUIRED) | {'CONFIG_EXFAT_FS=m'}
            with patch.object(d, 'tool_path', return_value='/usr/bin/tool'), \
                 patch.object(d, 'CONFIG_MANIFEST', config), \
                 patch.object(d, 'kernel_flags', return_value=flags), \
                 patch.object(d, 'MODULE_MANIFEST', modules), \
                 patch.object(d, 'run_command', return_value=d.RELEASE+'\n'), \
                 patch.object(d, 'FIRMWARE_ROOTS', (firmware,)):
                d.run_static(report)
            self.assertEqual(report.code(), d.EXIT_PASS)
            self.assertEqual(report.counts['FAIL'], 0)
            self.assertEqual(report.counts['SKIP'], 0)

    def test_static_suite_fails_missing_firmware(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root/'expansion.required'
            config.write_text('EXFAT_FS=m\n')
            modules = root/'expansion.modules'
            modules.write_text('exfat\n')
            firmware = root/'firmware'
            firmware.mkdir()
            report, stream = report_for()
            flags = set(d.STATIC_CONFIG_REQUIRED) | {'CONFIG_EXFAT_FS=m'}
            with patch.object(d, 'tool_path', return_value='/usr/bin/tool'), \
                 patch.object(d, 'CONFIG_MANIFEST', config), \
                 patch.object(d, 'kernel_flags', return_value=flags), \
                 patch.object(d, 'MODULE_MANIFEST', modules), \
                 patch.object(d, 'run_command', return_value=d.RELEASE+'\n'), \
                 patch.object(d, 'FIRMWARE_ROOTS', (firmware,)):
                d.run_static(report)
            self.assertEqual(report.code(), d.EXIT_FAIL)
            self.assertIn('缺少固件', stream.getvalue())


class ResourceNamingAndSafety(unittest.TestCase):
    def test_unique_prefix_and_interface_lengths(self):
        prefix = d.unique_prefix(pid=0x1234, token='abcd')
        self.assertEqual(prefix, 'rp234abcd')
        self.assertRegex(d.unique_prefix(), r'^[a-z0-9]{9}$')
        a = d.NetworkNames(prefix)
        b = d.NetworkNames(d.unique_prefix(pid=0x1234, token='abce'))
        names = a.interface_names + b.interface_names
        self.assertEqual(len(names), len(set(names)))
        self.assertTrue(all(1 < len(name) <= 15 for name in names))
        self.assertNotEqual(a.ns_a, a.ns_b)
        self.assertNotEqual(a.ns_a, a.ns_b[:len(a.ns_a)])
        for interface in a.interface_names:
            self.assertTrue(interface.startswith(prefix))

    def test_loop_sysfs_only_counts_nonempty_backing(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for name, backing in [('loop0', '/tmp/a'), ('loop1', ''), ('loop2', '/tmp/b')]:
                directory = base/name/'loop'
                directory.mkdir(parents=True)
                (directory/'backing_file').write_text(backing)
            self.assertEqual(d.attached_loops(base), {'/dev/loop0', '/dev/loop2'})

    def test_forbidden_devices_and_existing_loops_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            image = Path(tmp)/'image.exfat'
            image.write_bytes(b'x')
            own = lambda device: str(image)
            d.validate_owned_loop('/dev/loop7', image, set(), own)
            for device in ('/dev/mmcblk0', '/dev/mmcblk0p1', '/dev/sda', '/dev/sda1',
                           '/dev/loop-control', '/dev/loop0p1', '/dev/loop0/../sda',
                           '/tmp/loop7', 'loop7'):
                with self.assertRaises(d.SafetyError, msg=device):
                    d.validate_owned_loop(device, image, set(), own)
            with self.assertRaises(d.SafetyError):
                d.validate_owned_loop('/dev/loop7', image, {'/dev/loop7'}, own)
            with self.assertRaises(d.SafetyError):
                d.validate_owned_loop('/dev/loop7', image, set(), lambda device: '/tmp/other')

    def test_remove_temp_tree_only_removes_own_children(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ours = Path(tempfile.mkdtemp(prefix='rpdt-wg-', dir=str(base)))
            (ours/'file').write_text('x')
            keep = base/'keep'
            keep.mkdir()
            self.assertTrue(d.save_remove_tree(ours, base))
            self.assertFalse(ours.exists())
            self.assertTrue(keep.exists())
            self.assertFalse(d.save_remove_tree(keep, base))
            self.assertTrue(keep.exists())
            ours.symlink_to(keep, target_is_directory=True)
            self.assertFalse(d.save_remove_tree(ours, base))
            self.assertTrue(ours.is_symlink())
            self.assertTrue(keep.is_dir())
            outside = Path(tempfile.mkdtemp(prefix='rpdt-outside-', dir=str(Path(tmp).parent)))
            try:
                self.assertFalse(d.save_remove_tree(outside, base))
                self.assertTrue(outside.exists())
            finally:
                outside.rmdir()

    def test_wireguard_config_and_can_frame(self):
        private = 'A'*43+'='
        config = d.wireguard_config(private, 51820, 'B'*43+'=', '10.203.0.2/32', '192.0.2.2:51821')
        self.assertIn('PrivateKey = '+private, config)
        self.assertIn('AllowedIPs = 10.203.0.2/32', config)
        frame = d.can_frame()
        self.assertEqual(len(frame), 16)
        can_id, dlc, payload = struct.unpack('=IB3x8s', frame)
        self.assertEqual((can_id, dlc, payload), (d.CAN_FRAME_ID, 8, d.CAN_PAYLOAD))

    def test_mountinfo_parser_unescapes_and_identifies_fstype(self):
        text = ('36 29 7:0 / /dev/shm/rpdt\\040exfat/mnt rw,relatime - exfat '
                '/dev/loop7 rw,errors=remount-ro\n')
        mounts = d.parse_mountinfo(text)
        self.assertEqual(len(mounts), 1)
        self.assertEqual(mounts[0]['mountpoint'], '/dev/shm/rpdt exfat/mnt')
        self.assertEqual(mounts[0]['fstype'], 'exfat')
        self.assertEqual(mounts[0]['source'], '/dev/loop7')
        self.assertEqual(mounts[0]['options'], 'rw,relatime')

    def test_network_cleanup_only_deletes_created_namespaces(self):
        report, _ = report_for()
        suite = d.NetworkSuite(report)
        names = d.NetworkNames('rp123abcd')
        suite.created_ns = {names.ns_a: (1, 2), names.ns_b: (1, 3)}
        live = {names.ns_a, names.ns_b}
        calls = []

        def exists(name):
            return name in live

        def fake_run(args, timeout=10, input_text=None):
            calls.append(list(args))
            if args[:3] == ['ip', 'netns', 'del']:
                live.discard(args[3])
            return ''

        with patch.object(d, 'namespace_exists', side_effect=exists), \
             patch.object(d, 'namespace_id', side_effect=suite.created_ns.__getitem__), \
             patch.object(d, 'run_command', side_effect=fake_run):
            self.assertTrue(suite.cleanup())
        self.assertEqual(calls, [['ip', 'netns', 'del', names.ns_b],
                                 ['ip', 'netns', 'del', names.ns_a]])
        self.assertFalse(any(call and call[0] == 'ip' and 'link' in call for call in calls))

    def test_partial_network_creation_only_claims_successful_names(self):
        for failure in (d.CommandFailed('ip', 1), KeyboardInterrupt()):
            report, _ = report_for()
            suite = d.NetworkSuite(report)
            names = d.NetworkNames('rp123abcd')
            live = set()
            deleted = []

            def fake_run(args, **kwargs):
                if args[:3] == ['ip', 'netns', 'add']:
                    live.add(args[3])
                    if args[3] == names.ns_b:
                        raise failure  # A competing process owns B.
                elif args[:3] == ['ip', 'netns', 'del']:
                    live.remove(args[3])
                    deleted.append(args[3])
                return ''

            with patch.object(d, 'unique_prefix', return_value=names.prefix), \
                 patch.object(d.os, 'readlink', return_value='net:[1]'), \
                 patch.object(d, 'namespace_exists', side_effect=live.__contains__), \
                 patch.object(d, 'namespace_id', return_value=(1, 2)), \
                 patch.object(suite, 'run_cmd', side_effect=fake_run):
                if isinstance(failure, KeyboardInterrupt):
                    with self.assertRaises(KeyboardInterrupt):
                        suite.run()
                else:
                    suite.run()
                    self.assertEqual(report.code(), d.EXIT_SKIP)
            self.assertEqual(deleted, [names.ns_a])
            self.assertEqual(live, {names.ns_b})

    def test_replaced_namespace_is_not_deleted(self):
        suite = d.NetworkSuite(report_for()[0])
        suite.created_ns = {'rp123abcd-a': (1, 2)}
        with patch.object(d, 'namespace_exists', return_value=True), \
             patch.object(d, 'namespace_id', return_value=(1, 3)), \
             patch.object(suite, 'run_cmd') as command:
            self.assertFalse(suite.cleanup())
            command.assert_not_called()

    def test_vlan_crosses_namespaces_and_ifb_uses_no_default_links(self):
        suite = d.NetworkSuite(report_for()[0])
        n = suite.names = d.NetworkNames('rp123abcd')
        with patch.object(suite, 'run_in', return_value='') as run, \
             patch.object(suite, 'run_cmd') as host:
            suite.test_vlan()
            pings = [(c.args[0], c.args[1][-1]) for c in run.call_args_list
                     if c.args[1][0] == 'ping']
            self.assertEqual(pings, [(n.ns_a, '198.51.100.11'), (n.ns_b, '198.51.100.10')])
            run.assert_any_call(n.ns_a, ['ip', 'link', 'add', n.vlan_veth_a, 'type', 'veth',
                                         'peer', 'name', n.vlan_veth_b, 'netns', n.ns_b])
            run.return_value = 'ingress mirred'
            suite.test_ifb_ingress()
            host.assert_called_once_with(['modprobe', 'ifb', 'numifbs=0'])

    def test_ipv6_route_expiry_does_not_hide_gateway_change(self):
        suite = d.NetworkSuite(report_for()[0])
        with patch.object(suite, 'run_cmd', side_effect=[
                '', 'default via fe80::1 dev end0 expires 25sec pref medium',
                '', 'default via fe80::1 dev end0 expires 15sec pref medium',
                '', 'default via fe80::2 dev end0 expires 15sec pref medium']):
            before = suite.default_routes()
            self.assertEqual(before, suite.default_routes())
            self.assertNotEqual(before, suite.default_routes())

    def test_vcan_unavailable_is_skip_not_pass(self):
        report, _ = report_for()
        suite = d.NetworkSuite(report)
        suite.names = d.NetworkNames('rp123abcd')
        suite.parent_netns = 'net:[1]'
        with patch.object(suite, 'run_in', return_value=''), \
             patch.object(suite, 'delete_links'), \
             patch.object(d, 'run_raw', return_value=SimpleNamespace(returncode=d.EXIT_SKIP)):
            suite.test_vcan()
        self.assertEqual(report.counts, {'PASS': 0, 'FAIL': 0, 'SKIP': 1})

    def test_storage_cleanup_only_touches_own_resources(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = Path(tempfile.mkdtemp(prefix='rpdt-exfat-', dir=str(base)))
            image = root/'image.exfat'
            image.write_bytes(b'x')
            mountpoint = root/'mnt'
            mountpoint.mkdir()
            report, _ = report_for()
            storage = d.StorageTest(report, base_dir=base)
            storage.root = root
            storage.image = image
            storage.mountpoint = mountpoint
            storage.loop = '/dev/loop7'
            storage.mounted = True
            calls = []

            def fake_run(args, timeout=15, input_text=None):
                calls.append(list(args))
                return ''

            mount_values = iter([{'source': storage.loop, 'fstype': 'exfat'}, None])
            backing_values = iter([str(image), str(image), ''])
            with patch.object(storage, 'run', side_effect=fake_run), \
                 patch.object(d, 'mount_info', side_effect=lambda path: next(mount_values)), \
                 patch.object(d, 'loop_backing', side_effect=lambda device: next(backing_values)):
                self.assertTrue(storage.cleanup())
            self.assertEqual(calls, [['umount', str(mountpoint)],
                                     ['losetup', '--detach', '/dev/loop7']])
            self.assertFalse(root.exists())
            self.assertFalse(any('mmcblk' in ' '.join(call) or 'sd' in call[0] for call in calls))

    def test_storage_cleanup_never_detaches_foreign_loop(self):
        with tempfile.TemporaryDirectory() as tmp:
            report, _ = report_for()
            storage = d.StorageTest(report, base_dir=tmp)
            storage.loop = '/dev/loop7'
            storage.image = Path(tmp)/'ours.exfat'
            calls = []
            with patch.object(storage, 'run', side_effect=lambda *a, **k: calls.append(a) or ''), \
                 patch.object(d, 'loop_backing', return_value='/some/other/backing'):
                self.assertFalse(storage.cleanup())
            self.assertEqual(calls, [])
            self.assertEqual(report.counts['FAIL'], 1)

    def test_storage_cleanup_refuses_replaced_mount_and_reused_loop(self):
        storage = d.StorageTest(report_for()[0])
        storage.mountpoint = Path('/dev/shm/rpdt-fixture/mnt')
        storage.image = storage.mountpoint.parent/'image.exfat'
        storage.loop = '/dev/loop7'
        storage.mounted = True
        with patch.object(d, 'mount_info', return_value={'source': '/dev/loop9', 'fstype': 'exfat'}), \
             patch.object(storage, 'run') as command:
            self.assertFalse(storage.cleanup())
            command.assert_not_called()
        with patch.object(d, 'loop_backing', side_effect=[str(storage.image), '/other']), \
             patch.object(d.time, 'sleep'), patch.object(storage, 'run') as command:
            self.assertFalse(storage.detach_owned_loop(storage.loop))
            command.assert_called_once_with(['losetup', '--detach', storage.loop], timeout=15)

    def test_storage_flow_uses_one_new_loop_and_remounts_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            report, _ = report_for()
            storage = d.StorageTest(report, base_dir=base, image_bytes=1024)
            state = {'attached': False, 'mounted': False, 'options': 'rw'}
            commands = []

            def fake_run(args, timeout=15, input_text=None):
                commands.append(list(args))
                if args[0] == 'losetup' and args[1] == '--find':
                    state['attached'] = True
                    return '/dev/loop7\n'
                if args[0] == 'mount':
                    state['mounted'] = True
                    state['options'] = 'ro' if 'ro' in args else 'rw'
                    return ''
                if args[0] == 'umount':
                    state['mounted'] = False
                    return ''
                if args[0] == 'losetup' and args[1] == '--detach':
                    state['attached'] = False
                    return ''
                return ''

            def fake_mount_info(path, text=None):
                if not state['mounted']:
                    return None
                return {'mountpoint': str(path), 'fstype': 'exfat',
                        'source': '/dev/loop7', 'options': state['options']}

            def fake_loop_backing(device):
                return str(storage.image) if state['attached'] else ''

            with patch.object(storage, 'run', side_effect=fake_run), \
                 patch.object(d, 'mount_info', side_effect=fake_mount_info), \
                 patch.object(d, 'loop_backing', side_effect=fake_loop_backing), \
                 patch.object(d, 'attached_loops', return_value=set()), \
                 patch.object(d.os, 'uname',
                              return_value=SimpleNamespace(release=d.RELEASE, machine='aarch64')):
                storage.run_test()
            self.assertEqual(report.counts['FAIL'], 0)
            self.assertFalse(state['attached'])
            self.assertFalse(state['mounted'])
            self.assertEqual(sum(1 for call in commands if call[0] == 'mount'), 2)
            self.assertTrue(any(call[:4] == ['mount', '-t', 'exfat', '-o'] and 'ro' in call
                                for call in commands))
            self.assertEqual(sum(1 for call in commands if call[0] == 'umount'), 2)
            self.assertEqual(sum(1 for call in commands if call[0] == 'losetup'
                                 and call[1] == '--detach'), 1)
            self.assertEqual(list(base.iterdir()), [])

    def test_wireguard_uses_private_tmpfs_files_not_argv(self):
        with tempfile.TemporaryDirectory() as tmp:
            report, stream = report_for()
            suite = d.NetworkSuite(report)
            suite.names = d.NetworkNames('rp123abcd')
            private_a = 'A'*43+'='
            private_b = 'B'*43+'='
            public = 'C'*43+'='
            calls = []
            generated = [private_a, private_b]
            seen_configs = []

            def fake_run(args, timeout=10, input_text=None):
                calls.append((list(args), input_text))
                if args == ['wg', 'genkey']:
                    return generated.pop(0)+'\n'
                if args == ['wg', 'pubkey']:
                    return public+'\n'
                if 'latest-handshakes' in args:
                    return public+'\t1700000000\n'
                if 'transfer' in args:
                    return public+'\t128\t256\n'
                if len(args) >= 8 and args[4:6] == ['wg', 'setconf']:
                    path = Path(args[7])
                    self.assertTrue(path.is_file())
                    self.assertEqual(path.stat().st_mode & 0o077, 0)
                    seen_configs.append(path.read_text())
                return ''

            with patch.object(d, 'run_command', side_effect=fake_run), \
                 patch.object(d, 'tmpfs_directory', return_value=Path(tmp)):
                suite.test_wireguard()
            self.assertEqual(report.counts['FAIL'], 0)
            self.assertEqual(report.counts['PASS'], 1)
            self.assertEqual(len(seen_configs), 2)
            self.assertIn(private_a, seen_configs[0])
            self.assertIn(private_b, seen_configs[1])
            all_argv = [' '.join(args) for args, _ in calls]
            for secret in (private_a, private_b, public):
                self.assertFalse(any(secret in line for line in all_argv))
                self.assertNotIn(secret, stream.getvalue())
            self.assertEqual(list(Path(tmp).iterdir()), [])


if __name__ == '__main__':
    unittest.main()
