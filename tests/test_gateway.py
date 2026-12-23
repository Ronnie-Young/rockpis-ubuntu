"""Offline regression tests. Never modify the runner's network or load target modules."""
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
import hashlib
import sqlite3
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch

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

    def test_timeout(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'trial'
            path.write_text('10.4.0.2/24 10.4.0.1\n')
            with patch.object(gw, 'TRIAL', path), patch.object(gw, 'run') as run:
                gw.switch('expire')
                gw.switch('expire')
                run.assert_called_once_with('nmcli', '-w', '35', 'con', 'up', gw.PROFILE, 'ifname', 'end0')
                self.assertFalse(path.exists())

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
