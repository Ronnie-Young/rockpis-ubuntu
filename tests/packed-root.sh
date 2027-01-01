#!/usr/bin/env bash
# Run only in the ARM64 job's private mount, PID and network namespaces.
set -euo pipefail
[[ $EUID == 0 && $$ == 1 && $(uname -m) == aarch64 ]]
[[ $(readlink /proc/self/ns/net) != "${1:?parent network namespace}" ]]
[[ $(readlink /proc/self/ns/mnt) != "${2:?parent mount namespace}" ]]
[[ $(ip -o link show | wc -l) == 1 && -d /sys/class/net/lo ]]
[[ ! -L work && -d work/check && ! -L work/check && -f work/root.ext4 && ! -L work/root.ext4 ]]

# layout.py already compared this file byte for byte with the IMG partition.
# Keep the loop backing file and all first-boot writes in this namespace.
mount -t tmpfs -o size=1G,mode=700 tmpfs work/check
r=$PWD/work/check/root
mkdir "$r"
cp --sparse=always work/root.ext4 work/check/test.ext4
mount -t ext4 -o loop,nosuid,nodev,noatime work/check/test.ext4 "$r"
mount -t tmpfs tmpfs "$r/run"
mount -t tmpfs tmpfs "$r/dev"
mount -t proc -o nosuid,nodev,noexec proc "$r/proc"
for dev in null zero random urandom tty; do
    touch "$r/dev/$dev"
    mount --bind "/dev/$dev" "$r/dev/$dev"
done
ln -s /proc/self/fd "$r/dev/fd"
ip link set lo up
env -i HOME=/root PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C SYSTEMD_OFFLINE=1 \
    chroot "$r" /usr/bin/python3 -IB - <<'PY'
import os
from pathlib import Path
import runpy
import socket
import subprocess
import time

fs = os.statvfs('/')
available = fs.f_bavail * fs.f_frsize
print(f'Packed ext4 before growth: {available // 1024} KiB available', flush=True)
if available < 8 * 1024 * 1024:
    raise SystemExit('Insufficient writable space before first-boot growth')

grow = runpy.run_path('/usr/lib/rockpis/grow')
state = grow['STATE']
if any((state / name).exists() for name in ('grown', 'grow-pending', 'ssh-seeded')):
    raise SystemExit('Unexpected first-boot state in the factory image')
grow['commit']('grow-pending', 'test')
if (state / 'grow-pending').read_text() != 'test':
    raise SystemExit('Failed to persist the growth marker')
subprocess.run(['/usr/lib/rockpis/provision'], check=True)
if not (state / 'ssh-seeded').is_file():
    raise SystemExit('SSH provisioning did not finish')
Path('/run/sshd').mkdir(mode=0o755, exist_ok=True)
subprocess.run(['/usr/sbin/sshd', '-t'], check=True)
server = subprocess.Popen(['/usr/sbin/sshd', '-D', '-e', '-o', 'ListenAddress=127.0.0.1'])
try:
    for _ in range(50):
        if server.poll() is not None:
            raise SystemExit('sshd exited before accepting connections')
        try:
            with socket.create_connection(('127.0.0.1', 22), timeout=2) as conn:
                if not conn.makefile('rb').readline(256).startswith(b'SSH-2.0-OpenSSH'):
                    raise SystemExit('Unexpected SSH greeting')
            break
        except ConnectionRefusedError:
            time.sleep(0.1)
    else:
        raise SystemExit('No SSH listener on port 22')
finally:
    server.terminate()
    server.wait(timeout=5)
print('PASS packed ext4 before growth: growth marker, SSH provisioning and port 22')
PY
umount -R "$r"
umount work/check
