"""Check the SSH login summary without logging into a board."""
import os
from pathlib import Path
import pty
import select
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1] / 'rootfs'


class LoginInfo(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)

    def snapshot(self, files):
        # Use a working path relative to the fixture so neither shell nor awk
        # needs to interpolate a path with spaces.
        for path, value in files.items():
            dest = self.work / path.lstrip('/')
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(value)
        script = (ROOT / 'login-info').read_text()
        script = script.replace('/sys/', './sys/').replace('/proc/', './proc/')
        script = script.replace('df -Pk / ', 'cat disk ').replace('ip -o -4 addr show scope global ', 'cat links ')
        return subprocess.check_output(['sh', '-c', script], cwd=self.work, text=True)

    def test_summary(self):
        text = self.snapshot({
            'disk': 'Device Blocks Used Avail Use% Mounted\n/dev/test 2097152 1048576 1048576 50% /\n',
            'links': '2: end0 inet 192.0.2.8/24\n3: docker0 inet 192.0.2.7/24\n',
            'proc/meminfo': 'MemTotal: 495616 kB\nMemAvailable: 276480 kB\n',
            'proc/swaps': 'Filename Type Size Used Priority\n/dev/zram0 partition 262144 8192 100\n'
                          '/var/lib/rockpis-memory/swapfile file 262140 4096 10\n',
            'proc/uptime': '90061.2 0\n', 'proc/loadavg': '0.11 0.22 0.33 1/65 222\n',
            'sys/block/zram0/mm_stat': '8388608 2048000 3145728 0 0\n',
            'sys/devices/system/cpu/cpufreq/policy0/scaling_cur_freq': '408000\n',
            'sys/class/thermal/thermal_zone0/temp': '34000\n', 'sys/class/net/end0/speed': '100\n'})
        for field in ('ROCK Pi S V1.3', 'RK3308', '408 MHz', '34.0 C', '1d 01:01', '0.11 0.22 0.33',
                      '270/484 MiB available', '8.0/256 MiB used', 'pool 3.0 MiB', 'other swap 4.0/256 MiB',
                      '1.0/2.0 GiB free', '192.0.2.8', '100 Mb/s', 'set-memory status'):
            self.assertIn(field, text)
        self.assertNotIn('192.0.2.7', text)
        self.assertTrue(all(len(line) <= 80 for line in text.splitlines()))

    def test_missing_optional_data(self):
        text = self.snapshot({})
        self.assertIn('inactive', text)
        self.assertNotIn('MHz', text)
        self.assertNotIn('Mb/s', text)

    def test_login_guard(self):
        hook = (ROOT / '90-rockpis.sh').read_text().replace('/usr/lib/rockpis/login-info', 'echo summary')
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        for interactive, ssh, hush, expected in [(False, True, False, False), (True, False, False, False),
                                                 (True, True, False, True), (True, True, True, False)]:
            if hush:
                (self.work / '.hushlogin').touch()
            env = {'PATH': '/usr/bin:/bin', 'HOME': str(self.work), 'SSH_TTY': '/dev/pts/1' if ssh else ''}
            cmd = ['bash', '--noprofile', '--norc', '-ic' if interactive else '-c', hook + '\necho done']
            subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           stdout=slave, check=True, timeout=5)
            captured = b''
            while b'done' not in captured:
                self.assertTrue(select.select([master], [], [], 2)[0], 'Missing interactive shell output')
                captured += os.read(master, 1024)
            self.assertEqual(b'summary' in captured, expected)


if __name__ == '__main__':
    unittest.main()
