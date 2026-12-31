"""Exercise the installed policy with private files, no live swap or system writes."""
import importlib.util
import os
import pty
import termios
from importlib.machinery import SourceFileLoader
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch, call

ROOT = Path(__file__).resolve().parents[1]
loader = SourceFileLoader('memory', str(ROOT / 'rootfs/set-memory'))
m = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(m)


class Memory(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = Path(temp.name)
        for key, leaf in dict(PROC='proc', ZRAM='zram', ZSWAP='zswap', CONFIG='memory.json', ACTIVE='active.json', PARTITION='swap-mib',
                              STATE='store', SWAP='store/swapfile').items():
            edit = patch.object(m, key, path / leaf)
            edit.start()
            self.addCleanup(edit.stop)
        self.out = StringIO()
        log = redirect_stdout(self.out)
        log.__enter__()
        self.addCleanup(log.__exit__, None, None, None)
        self.enterContext(patch.object(m.os.path, 'ismount', return_value=True))
        (m.PROC / 'sys/vm').mkdir(parents=True)
        (m.PROC / 'meminfo').write_text('MemTotal: 495616 kB\nMemAvailable: 276480 kB\n')
        (m.PROC / 'swaps').write_text('Filename Type Size Used Priority\n')
        (m.PROC / 'vmstat').write_text('pswpin 1\npswpout 2\noom_kill 0\n')
        m.ZRAM.mkdir()

    def policy(self, ram=484, **changes):
        return m.resolve(dict(m.DEFAULTS, **changes), ram*1024)

    def test_usable_capacity_and_modes(self):
        self.assertEqual(self.policy(230)['zram_mib'], 128)
        self.assertEqual(self.policy(384)['zram_mib'], 256)
        self.assertEqual(self.policy(), dict(zram_mib=256, disk_mib=0, swappiness=100))
        self.assertEqual(self.policy(mode='hybrid', zram='50%'),
                         dict(zram_mib=242, disk_mib=256, swappiness=60))
        for key, bad in [('mode', 'writeback'), ('zram', '0'), ('zram', '101%'), ('swap', '2048'),
                         ('swappiness', '201'), ('swap', '/dev/test'), ('zram', '-100'), ('zram', '1+2')]:
            with self.assertRaises(ValueError):
                self.policy(**{key: bad})

    def test_read_only(self):
        with patch.object(sys, 'argv', ['set-memory', 'plan', '--mode', 'hybrid', '--swap', '128M']):
            m.main()
        self.assertIn('128 MiB disk', self.out.getvalue())
        self.assertFalse(m.CONFIG.exists() or m.STATE.exists())
        m.status()
        self.assertIn('270.0 MiB available', self.out.getvalue())
        with patch.object(m.time, 'sleep'), patch.object(m.time, 'monotonic', side_effect=[0, 2]):
            m.watch(2)
        self.assertIn('Minimum available RAM 270.0', self.out.getvalue())

    def test_stats(self):
        path = m.ZRAM / 'mm_stat'
        path.write_text('104857600 41943040 62914560 0 0 0 0 0')
        self.assertEqual(m.pool(), (100, 40, 60, 40))
        path.write_text('1048576 1048576 2097152 0')
        self.assertEqual(m.pool()[-1], -1)
        (m.ZRAM / 'backing_dev').write_text('/dev/test')
        self.assertIsNone(m.pool()[-1])

    def test_save_does_not_activate(self):
        with patch.object(m.subprocess, 'run') as run:
            m.save(dict(m.DEFAULTS, mode='hybrid'))
            run.assert_not_called()
        self.assertEqual(m.json.loads(m.CONFIG.read_text())['mode'], 'hybrid')
        self.assertFalse(m.ACTIVE.exists() or m.SWAP.exists())
        m.CONFIG.unlink()
        m.CONFIG.symlink_to(m.PROC / 'meminfo')
        with self.assertRaises(ValueError):
            m.load()

    def test_boot_and_priorities(self):
        policy = self.policy(mode='hybrid')
        with patch.object(m.subprocess, 'run') as run, patch.object(m, 'prepare_file') as prepare:
            m.boot(policy)
            prepare.assert_called_once_with(256)
            self.assertEqual(run.call_args_list, [
                call(['/usr/lib/rockpis/zram', '256'], check=True),
                call(['swapon', '-p', '10', m.SWAP], check=True)])
        self.assertEqual(m.json.loads(m.ACTIVE.read_text()), policy)
        self.assertEqual((m.PROC / 'sys/vm/swappiness').read_text(), '60\n')

    def test_invalid_policy_falls_back_without_overwriting_settings(self):
        m.CONFIG.write_text('broken')
        with redirect_stderr(self.out):
            self.assertEqual(m.boot_policy(), self.policy())
        m.status()
        self.assertIn('sudo set-memory reset', self.out.getvalue())
        self.assertEqual(m.CONFIG.read_text(), 'broken')
        self.assertFalse(m.STATE.exists())

    def test_menu_requires_explicit_confirmation(self):
        answers = ['a', '', '', '128M', '']
        with patch('builtins.input', side_effect=answers + ['']):
            m.menu()
        self.assertFalse(m.CONFIG.exists())
        with patch('builtins.input', side_effect=answers + ['yes']):
            m.menu()
        settings = m.json.loads(m.CONFIG.read_text())
        self.assertEqual(settings, dict(m.DEFAULTS, mode='hybrid', swap='128M'))
        self.assertFalse(m.SWAP.exists() or m.ACTIVE.exists())

    def test_default_never_touches_disk(self):
        with patch.object(m.subprocess, 'run') as run, patch.object(m, 'prepare_file') as prepare:
            m.boot(self.policy())
            prepare.assert_not_called()
            run.assert_called_once_with(['/usr/lib/rockpis/zram', '256'], check=True)

    def test_partition_policy(self):
        m.PARTITION.write_text('512\n')
        self.assertEqual(m.boot_policy(), dict(zram_mib=256, disk_mib=512, swappiness=60))
        with patch.object(m.subprocess, 'run') as run, patch.object(m, 'prepare_file') as prepare, \
                patch.object(m.runpy, 'run_path', return_value={'managed_swap': lambda: '/dev/testp2'}):
            m.boot(m.boot_policy())
            self.assertEqual(run.call_args_list, [call(['/usr/lib/rockpis/zram', '256'], check=True),
                                                  call(['swapon', '-p', '10', '/dev/testp2'], check=True)])
            prepare.assert_not_called()
        with patch.object(sys, 'argv', ['set-memory', 'plan', '--mode', 'A', '--swap', '128M']), \
                self.assertRaisesRegex(ValueError, 'fixed'):
            m.main()
        self.assertEqual(self.policy(mode='disk')['zram_mib'], 0)
        with patch.object(m.subprocess, 'run') as run:
            m.boot(self.policy(mode='off'))
            run.assert_not_called()

    def test_invalid_partition_never_uses_file(self):
        m.PARTITION.write_text('256')
        with patch.object(m.subprocess, 'run') as run, patch.object(m, 'prepare_file') as prepare, \
                patch.object(m.runpy, 'run_path', side_effect=ValueError), self.assertRaises(ValueError):
            m.boot(m.boot_policy())
        run.assert_called_once_with(['/usr/lib/rockpis/zram', '256'], check=True)
        prepare.assert_not_called()

    def test_original_settings_and_pool_cap(self):
        m.CONFIG.write_text('{"mode":"zram","zram":"50%","swap":"256MiB","swappiness":"auto"}')
        with patch.object(Path, 'lstat',
                return_value=m.os.stat_result((0o100644,0,0,1,0,0,100,0,0,0))):
            self.assertEqual(m.load()['zram_limit'], 'none')
        self.assertEqual(m.size('1GiB', 484*1024), 1024)
        policy = self.policy(zram_limit='25%')
        with patch.object(m.subprocess, 'run') as run:
            m.boot(policy)
            run.assert_called_once_with(['/usr/lib/rockpis/zram', '256', '121'], check=True)
        for cap in ('15M', '300M', '0', '-5%'):
            with self.assertRaisesRegex(ValueError, 'size|limit'):
                self.policy(zram_limit=cap)

    def test_zswap_on_supported_kernel_only(self):
        m.PARTITION.write_text('512')
        with self.assertRaisesRegex(ValueError, 'unavailable'):
            self.policy(mode='zswap')
        m.ZSWAP.mkdir()
        (m.ZSWAP/'enabled').write_text('N')
        (m.ZSWAP/'max_pool_percent').write_text('20')
        with patch.object(sys, 'argv', ['set-memory', 'plan', '--mode', 'B', '--zswap', '64M']):
            m.main()
        self.assertIn('ZSWAP cache 13%', self.out.getvalue())
        self.assertFalse(m.cache_active())
        for cap in ('0%', '2MiB', '51%'):
            with self.assertRaises(ValueError):
                self.policy(mode='zswap', zswap=cap)
        policy = self.policy(mode='zswap')
        with patch.object(m.subprocess, 'run') as run, patch.object(m.runpy, 'run_path',
                return_value={'managed_swap': lambda: '/dev/testp2'}):
            m.boot(policy)
            run.assert_called_once_with(['swapon', '-p', '10', '/dev/testp2'], check=True)
            self.assertEqual(m.read(m.ZSWAP / 'max_pool_percent'), '10')
            self.assertTrue(m.cache_active())
            with self.assertRaisesRegex(ValueError, 'stack'):
                m.boot(self.policy())
        self.assertEqual(m.active_name([['/dev/testp2']]), 'B / ZSWAP + disk')

    def test_dashboard_and_navigation(self):
        m.PARTITION.write_text('256')
        with patch('builtins.input', side_effect=['s', '', '?', '', 'a', 'bad', '50%', '', '', 'yes']):
            m.menu()
        output = self.out.getvalue()
        for label in ('SET MEMORY', 'RAM', 'SWAP', 'Active', 'Next boot', '* [A] Hybrid',
                      'Saved', 'Proposed', 'PSI', 'whole size'):
            self.assertIn(label, output)
        self.assertNotIn('[B] ZSWAP', output)
        self.assertEqual(m.json.loads(m.CONFIG.read_text()), dict(m.defaults(), zram='50%'))
        m.CONFIG.unlink()
        with patch.object(sys.stdin, 'isatty', return_value=True), patch.object(self.out, 'isatty', return_value=True), \
                patch.dict(m.os.environ, {'TERM':'xterm'}, clear=True), \
                patch.object(m, 'menu_key', side_effect=['up', '\n']), \
                patch('builtins.input', side_effect=['', 'yes']):
            m.menu()
        self.assertEqual(m.json.loads(m.CONFIG.read_text())['mode'], 'disk')
        self.assertFalse(m.ACTIVE.exists() or m.SWAP.exists())

    def test_no_plan_or_setting_for_unsupported_options(self):
        for args in [['--mode','A','--zswap','20%'], ['--mode','disk','--zram-limit','32M'],
                     ['--mode','B'], ['--mode','off','--swap','128']]:
            with patch.object(sys, 'argv', ['set-memory','plan',*args]), self.assertRaises(ValueError):
                m.main()
        self.assertFalse(m.CONFIG.exists())

    def test_real_terminal_keys_and_restore(self):
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        original = termios.tcgetattr(slave)
        cbreak = m.tty.setcbreak

        def feed(fd, when):
            cbreak(fd, when)
            os.write(master, sequence)
            self.assertTrue(m.select.select([slave], [], [], 1)[0])

        with os.fdopen(os.dup(slave), 'r') as terminal, patch.object(sys, 'stdin', terminal):
            for sequence, expected in [(b'\033[A', 'up'), (b'\033[B', 'down'), (b'A', 'a'), (b'q','q'), (b'\n','\n')]:
                with patch.object(m.tty, 'setcbreak', side_effect=feed):
                    self.assertEqual(m.menu_key(), expected)
                flags = termios.ICANON | termios.ECHO | termios.ISIG
                self.assertEqual(termios.tcgetattr(slave)[3] & flags, original[3] & flags)

    def test_narrow_terminal_keeps_mode_hints(self):
        m.PARTITION.write_text('256')
        m.ZSWAP.mkdir()
        (m.ZSWAP/'enabled').write_text('N')
        (m.ZSWAP/'max_pool_percent').write_text('20')
        with patch.dict(os.environ, COLUMNS='48', NO_COLOR='1'), \
                patch('builtins.input', side_effect=['b','','','']):
            m.menu()
        output = self.out.getvalue()
        self.assertIn('ZRAM then TF', output)
        self.assertIn('Cache TF swap', output)
        self.assertIn('Proposed   B / ZSWAP 10% + TF 256 MiB', output)
        self.assertTrue(all(len(line) <= 48 for line in output.splitlines()))
        self.assertFalse(m.CONFIG.exists())

    def test_external_swap_is_left_alone(self):
        (m.PROC / 'swaps').write_text('Filename Type Size Used Priority\n/dev/other partition 500 0 10\n')
        with patch.object(m.subprocess, 'run') as run, self.assertRaises(ValueError):
            m.boot(self.policy())
        run.assert_not_called()

    def test_low_space_keeps_zram_and_old_file(self):
        m.STATE.mkdir(mode=0o700)
        m.SWAP.write_text('old')
        with patch.object(m.subprocess, 'run') as run, patch.object(m, 'check_file', return_value=3), \
                patch.object(m.os, 'statvfs') as statvfs, self.assertRaises(ValueError):
            statvfs.return_value.f_bavail = 0
            statvfs.return_value.f_frsize = 4096
            m.boot(self.policy(mode='hybrid'))
        run.assert_called_once_with(['/usr/lib/rockpis/zram', '256'], check=True)
        self.assertEqual(m.SWAP.read_text(), 'old')
        self.assertFalse(m.ACTIVE.exists())

    def test_failed_creation_keeps_previous_file(self):
        m.STATE.mkdir(mode=0o700)
        m.SWAP.write_text('old')
        with patch.object(m, 'check_file', return_value=3), patch.object(m.os, 'statvfs') as statvfs, \
                patch.object(m.subprocess, 'run', side_effect=subprocess.CalledProcessError(1, 'dd')), \
                self.assertRaises(subprocess.CalledProcessError):
            statvfs.return_value.f_bavail = 1000
            statvfs.return_value.f_frsize = m.MIB
            m.prepare_file(256)
        self.assertEqual(list(m.STATE.iterdir()), [m.SWAP])
        self.assertEqual(m.SWAP.read_text(), 'old')

    def test_reject_foreign_directory(self):
        m.STATE.symlink_to(m.PROC)
        with self.assertRaises(ValueError):
            m.check_file()


if __name__ == '__main__':
    unittest.main()
