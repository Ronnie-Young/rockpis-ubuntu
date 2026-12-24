"""Offline regression tests. Never modify the runner's network or load target modules."""
from contextlib import contextmanager
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
import configparser
import hashlib
import sqlite3
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import call, patch

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = spec_from_loader(name, SourceFileLoader(name, str(ROOT / 'gateway' / name)))
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gw = load('rockpis-gateway')
check = load('rockpis-gateway-check')
probe = load('rockpis-gateway-test')
backup = load('extract-backup')


class Gateway(unittest.TestCase):
    def check_profiles(self, extras=(), overrides=None, *, primary=None, mac='stable', cli=False):
        # Derive the USB settings from the shipped keyfile, including nmcli's
        # yes/no spelling. Reject any command beyond the read-only queries.
        usb = configparser.ConfigParser(interpolation=None)
        usb.read(ROOT / 'hardware/usb.nmconnection')
        values = {}
        for section in ('connection', 'ipv4', 'ipv6'):
            for key, value in usb[section].items():
                if key == 'never-default':
                    value = 'yes' if usb.getboolean(section, key) else 'no'
                values[section + '.' + key] = value
        values.update(overrides or {})
        gadget = '00000000-0000-4000-8000-000000000001'
        rows = [f'{gadget}:{usb["connection"]["type"]}:{device}' for device in extras]
        kind = 'ethernet' if cli else '802-3-ethernet'
        rows.extend(['lo-id:loopback:lo', 'wifi-id:wifi:', f'{gw.PROFILE}:{kind}:end0'])

        def query(*args):
            if args == ('nmcli', '-g', 'GENERAL.CON-UUID', 'device', 'show', 'end0'):
                return primary or gw.PROFILE
            if args == ('nmcli', '-t', '-f', 'UUID,TYPE,DEVICE', 'connection', 'show'):
                return '\n'.join(rows)
            if args[:2] == ('nmcli', '-g') and args[3:] == ('connection', 'show', 'uuid', gadget):
                return '\n'.join(values[key] for key in args[2].split(','))
            if args == ('nmcli', '-g', '802-3-ethernet.cloned-mac-address', 'con', 'show', gw.PROFILE):
                return mac
            self.fail(f'unexpected command {args}')

        with patch.object(gw, 'run', side_effect=query) as commands:
            if not cli:
                return gw.profile()
            with patch.object(gw.sys, 'argv', ['rockpis-gateway', 'check-profile']), \
                 patch.object(gw.os, 'geteuid', return_value=0), patch.object(gw.os, 'umask'), \
                 patch.object(gw.os, 'uname') as uname, patch.object(gw, 'open', create=True) as opened:
                uname.return_value.release = '6.18.70-rockpis-v13-gw2'
                gw.main()
                commands.assert_any_call('nmcli', '-t', '-f', 'UUID,TYPE,DEVICE', 'connection', 'show')
                opened.assert_not_called()

    def test_factory_wired_profiles(self):
        self.check_profiles()
        self.check_profiles([''], cli=True)
        self.check_profiles(['--'])

    def test_other_wired_profiles_still_block_changes(self):
        for field, value in [('connection.id', 'other'), ('connection.interface-name', 'end0'),
                             ('connection.interface-name', ''), ('ipv4.method', 'auto'),
                             ('ipv6.method', 'auto'), ('ipv4.never-default', 'no'),
                             ('ipv6.never-default', 'no')]:
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                self.check_profiles([''], {field: value})
        for devices in (['usb0'], ['eth1'], ['', '']):
            with self.subTest(devices=devices), self.assertRaises(ValueError):
                self.check_profiles(devices)
        with self.assertRaises(ValueError):
            self.check_profiles([''], primary='wrong-uuid')
        with self.assertRaises(ValueError):
            self.check_profiles([''], mac='random')

    def test_udp_original_destination_and_isolated_socket_counter(self):
        family = probe.socket.AF_INET.to_bytes(2, probe.sys.byteorder)
        addr = family + b'\x01\xbb' + probe.socket.inet_aton('198.51.100.9') + bytes(8)
        record = (probe.socket.IPPROTO_IP, probe.ORIGDST, addr)
        self.assertEqual(probe.udp_destination([record]), ('198.51.100.9', 443))
        self.assertIsNone(probe.udp_destination([(0, probe.ORIGDST, addr[:7])]))
        self.assertIsNone(probe.udp_destination([(0, 999, addr)]))
        self.assertIn('ip daddr 198.51.100.20 udp dport 52346 socket transparent 1 counter',
                      probe.PROBE)

    def test_gateway_runtime_contract(self):
        fragment = (ROOT / 'configs/gateway.config').read_text()
        required = (ROOT / 'configs/gateway.required').read_text()
        flags = check.required_config(fragment + '\n' + required)
        for line in ('CONFIG_NFT_TPROXY=m', 'CONFIG_NFT_SOCKET=m', 'CONFIG_NFT_REDIR=m',
                     'CONFIG_NF_SOCKET_IPV4=m', 'CONFIG_NF_TPROXY_IPV6=m',
                     'CONFIG_LOCALVERSION="-rockpis-v13-gw2"'):
            self.assertIn(line, flags)

    def test_private_restore(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(Path, 'home', return_value=Path(tmp)):
            root = Path(tmp)
            archive = root / 'local.tar.gz'
            with sqlite3.connect(root / 'state.db') as handle:
                handle.execute('PRAGMA journal_mode=WAL')
                handle.execute('CREATE TABLE fixture (val TEXT)')
                handle.execute("INSERT INTO fixture VALUES ('ok')")
                handle.commit()
                (root / 'path.txt').write_text('/etc/v2raya')
                with tarfile.open(archive, 'w:gz') as data:
                    data.add(root / 'state.db', 'data/v2raya.db')
                    data.add(root / 'state.db-wal', 'data/v2raya.db-wal')
                    data.add(root / 'path.txt', 'inventory/config-path.txt')
                    data.add(root / 'path.txt', 'boot/Image')
            with self.assertRaises(SystemExit):
                backup.extract(archive, '0' * 64, 'data/v2raya.db')
            stage = backup.extract(archive, hashlib.sha256(archive.read_bytes()).hexdigest(), 'data/v2raya.db')
            self.assertFalse((stage / 'boot').exists())
            with sqlite3.connect(stage / 'candidate.db') as copy:
                self.assertEqual(copy.execute('SELECT val FROM fixture').fetchone(), ('ok',))

    def test_profiles(self):
        for a, g in [('10.4.0.0/24', '10.4.0.1'), ('10.4.0.2/24', '10.4.0.2'),
                     ('10.4.0.2/24', '10.4.1.1'), ('10.4.0.2/24', '10.4.0.255'),
                     ('10.4.0.1/24;bad', '10.4.0.2'), ('127.0.0.2/8', '127.0.0.1'),
                     ('2001:db8::1/64', '::1'), ('203.0.113.2/24', '203.0.113.1')]:
            with self.assertRaises(ValueError):
                gw.network(a, g)
        lan, router = gw.network('10.4.0.2/24', '10.4.0.1')
        self.assertEqual(gw.manual(lan, router)[3], '10.4.0.2/24')
        self.assertIn('uuid=' + gw.PROFILE, (ROOT / 'rootfs/ethernet.nmconnection').read_text())
        # A USB Ethernet driver must never inherit the onboard DHCP profile.
        self.assertIn('interface-name=end0', (ROOT / 'rootfs/ethernet.nmconnection').read_text())
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'lan'
            gw.save(path, lan, router)
            self.assertEqual(gw.read(path), (lan, router))
            with patch.object(gw, 'LAN', path), patch.object(gw, 'current'), patch.object(gw, 'run') as run:
                gw.prepare(lan, router)
                run.assert_not_called()

    @contextmanager
    def trial_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            files = {name: Path(tmp)/name for name in ('LAN', 'TRIAL', 'APPLIED', 'TRIAL_ERROR')}
            with patch.multiple(gw, **files), patch.multiple(check, **files):
                data = gw.network('10.4.0.2/24', '10.4.0.1')
                gw.save(gw.TRIAL, *data)
                yield data

    def test_address_snapshot_during_reapply(self):
        with patch.object(gw, 'run', side_effect=[
                '[{"ifname":"end0"}]', '[{"addr_info":[]}]',
                '[{"addr_info":[{"local":"10.4.0.2","prefixlen":24}]}]']):
            self.assertEqual(gw.addresses(), [])
            self.assertEqual(gw.addresses(), [])
            self.assertEqual(gw.addresses(), ['10.4.0.2/24'])

    def test_trial_waits_for_address_then_route_before_confirming(self):
        with self.trial_files() as (lan, router), patch.object(gw, 'run') as run, \
             patch.object(gw, 'profile'), patch.object(gw.time, 'sleep') as sleep, \
             patch.object(gw, 'addresses', side_effect=[[], ['10.4.0.20/24'], [str(lan)], [str(lan)], [str(lan)]]), \
             patch.object(gw, 'route', side_effect=[ValueError('no route'), str(router), str(router)]), \
             patch.object(gw.subprocess, 'run') as timer:
            gw.switch('apply-trial')
            run.assert_called_once_with('nmcli', 'device', 'modify', 'end0', *gw.manual(lan, router))
            self.assertEqual(sleep.call_count, 3)
            self.assertTrue(gw.APPLIED.is_file())
            self.assertFalse(gw.LAN.exists())
            timer.assert_not_called()
            self.assertTrue(gw.switch('confirm'))
            self.assertEqual(gw.read(gw.LAN), (lan, router))
            self.assertFalse(gw.TRIAL.exists() or gw.APPLIED.exists())
            self.assertEqual(run.call_args_list[1:], [
                call('arping', '-I', 'end0', '-c', '1', '-w', '3', str(router)),
                call('nmcli', 'con', 'modify', gw.PROFILE, *gw.manual(lan, router))])
            timer.assert_called_once_with(['systemctl', 'stop', gw.TIMER+'.timer'], check=False)

    def test_trial_stuck_or_unverified_cannot_persist(self):
        with self.trial_files(), patch.object(gw, 'run') as run, patch.object(gw, 'profile'), \
             patch.object(gw, 'addresses', return_value=[]), patch.object(gw.time, 'sleep'), \
             patch.object(gw.time, 'monotonic', side_effect=[0, 0, 15]):
            with self.assertRaisesRegex(ValueError, '成功标记'):
                gw.switch('confirm')
            with self.assertRaisesRegex(ValueError, 'IPv4'):
                gw.switch('apply-trial')
            self.assertIn('IPv4', gw.TRIAL_ERROR.read_text())
            with self.assertRaisesRegex(ValueError, '自动回退'):
                gw.switch('confirm')
            self.assertEqual(run.call_count, 1)
            self.assertFalse(gw.APPLIED.exists() or gw.LAN.exists())
            self.assertTrue(gw.TRIAL.exists())
            gw.switch('expire')
            run.assert_called_with('nmcli', '-w', '35', 'con', 'up', gw.PROFILE, 'ifname', 'end0')

    def test_confirm_rechecks_current_address(self):
        with self.trial_files(), patch.object(gw, 'run') as run, \
             patch.object(gw, 'addresses', return_value=['10.4.0.20/24']):
            gw.APPLIED.touch()
            with self.assertRaisesRegex(ValueError, 'IPv4'):
                gw.switch('confirm')
            run.assert_not_called()
            self.assertFalse(gw.LAN.exists())
            self.assertTrue(gw.TRIAL.exists())

    def test_nmcli_failure_stays_unconfirmed(self):
        error = subprocess.CalledProcessError(10, ['nmcli', 'device', 'modify'], stderr='private')
        with self.trial_files(), patch.object(gw, 'profile'), \
             patch.object(gw, 'run', side_effect=error) as run:
            with self.assertRaises(subprocess.CalledProcessError):
                gw.switch('apply-trial')
            self.assertIn('nmcli 退出码 10', gw.TRIAL_ERROR.read_text())
            self.assertNotIn('private', gw.TRIAL_ERROR.read_text())
            self.assertFalse(gw.APPLIED.exists() or gw.LAN.exists())
            with self.assertRaisesRegex(ValueError, '自动回退'):
                gw.switch('confirm')
            self.assertEqual(run.call_count, 1)

    def test_timeout(self):
        with self.trial_files(), patch.object(gw, 'run') as run:
            gw.APPLIED.touch()
            gw.switch('expire')
            gw.switch('expire')
            run.assert_called_once_with('nmcli', '-w', '35', 'con', 'up', gw.PROFILE, 'ifname', 'end0')
            self.assertFalse(gw.TRIAL.exists() or gw.APPLIED.exists())
            with self.assertRaisesRegex(ValueError, '没有待确认'):
                gw.switch('confirm')

    def test_ready_requires_saved_gateway_and_guard(self):
        routes = '[{"dst":"default","dev":"end0","gateway":"10.4.0.1"}]'
        replies = {'ip rule': '[]', 'nft': '', 'ss': '', 'saved': 'manual\n10.4.0.2/24\n10.4.0.1'}

        def query(*args, **kwargs):
            if args[0] == 'ip':
                if 'addr' in args:
                    return 'inet 10.4.0.2/24'
                return replies['ip rule'] if 'rule' in args else routes
            if args[0] == 'systemctl':
                return 'inactive' if args[-1] == 'v2raya' else 'active'
            if args[0] == 'nmcli':
                return gw.PROFILE if 'device' in args else replies['saved']
            if args[0] == 'sysctl':
                return '0' if len(args) == 3 else '1 1 0 0 0 0'
            return replies[args[0]]

        def probe_state(mode):
            with patch.object(check, 'ERRORS', []) as errors:
                check.inspect(mode)
                return errors

        with self.trial_files() as pair, patch.object(check, 'base'), \
             patch.object(check, 'run', side_effect=query), patch('builtins.print'), \
             patch.object(check, 'Path', return_value=gw.TRIAL.parent):
            self.assertTrue(probe_state('stopped'))  # trial still pending
            gw.TRIAL.unlink()
            self.assertFalse(probe_state('stopped'))
            self.assertTrue(probe_state('ready'))  # DHCP, no saved gateway
            gw.save(gw.LAN, *pair)
            self.assertTrue(probe_state('ready'))  # guard missing
            replies['nft'] = 'table inet rockpis_guard {\n hook forward\n}'
            self.assertFalse(probe_state('ready'))
            replies['saved'] = 'auto'
            self.assertTrue(probe_state('ready'))

    def test_guard(self):
        lan, _ = gw.network('10.4.0.2/24', '10.4.0.1')
        nft = gw.render(lan, (ROOT / 'gateway/guard.nft').read_text())
        for expected in ('10.4.0.0/24', '10.4.0.2', 'tcp dport 22', 'udp dport 53',
                         'tcp dport 53', 'ct original proto-dst 53', 'hook forward priority filter; policy drop'):
            self.assertIn(expected, nft)
        for bad in ('@', 'masquerade', 'flush ', 'table inet v2raya', 'mark set'):
            self.assertNotIn(bad, nft)
        settings = (ROOT / 'gateway/forwarding').read_text()
        for iface in ('all', 'default', 'end0'):
            self.assertLess(settings.index('ip_forward=1'), settings.index(iface + '.send_redirects=0'))
        self.assertNotIn('rp_filter=', settings)

    def test_policy(self):
        rule = {'fwmark': '0x40', 'fwmask': '0xc0', 'table': '900'}
        route = {'type': 'local', 'dev': 'lo', 'table': 900, 'dst': 'default'}
        self.assertTrue(check.paths([rule], [route])[2])
        self.assertFalse(check.paths([rule] * 2, [route])[2])
        self.assertFalse(check.paths([rule], [route] * 2)[2])
        self.assertFalse(check.paths([dict(rule, table=40)], [route])[2])
        self.assertFalse(check.paths([dict(rule, fwmask=255)], [route])[2])

    def test_units(self):
        for name in ('install', 'forwarding', 'v2raya-start', 'dns-start', 'dispatcher'):
            subprocess.run(['bash', '-n', ROOT / 'gateway' / name], check=True)
        unit = (ROOT / 'gateway/v2raya.conf').read_text()
        self.assertIn('unshare --mount --propagation private', unit)
        self.assertIn('ConditionPathExists=/etc/rockpis-gateway/lan', unit)
        wrapper = (ROOT / 'gateway/v2raya-start').read_text()
        self.assertIn('--address=127.0.0.1:2017', wrapper)
        self.assertIn('--nftables-support=on', wrapper)
        self.assertIn('--ipv6-support=off', wrapper)


if __name__ == '__main__':
    unittest.main()
