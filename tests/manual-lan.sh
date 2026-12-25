#!/usr/bin/env bash
# ARM64 runner only. The workflow creates private mount, PID and network
# namespaces. Do not run on the host or change the published root tree.
set -euo pipefail
[[ $EUID == 0 && $$ == 1 && $(uname -m) == aarch64 ]]
[[ $(readlink /proc/self/ns/net) != "${1:?parent network namespace}" ]]
[[ $(readlink /proc/self/ns/mnt) != "${2:?parent mount namespace}" ]]
[[ $(ip -o link show | wc -l) == 1 && -z $(ip route show default) ]]
deb=${3:?checked upstream arm64 package}
[[ $(dpkg-deb -f "$deb" Package) == v2raya && $(dpkg-deb -f "$deb" Architecture) == arm64 ]]
[[ $(dpkg-deb -f "$deb" Version) == 2.5.18 ]]
[[ -d work/root && ! -L work && ! -L work/root ]]
# tmpfs is discarded when PID 1 exits, including generated credentials.
r=$(mktemp -d "$PWD/work/lan-test.XXXXXXXX")
mount -t tmpfs -o size=2G,mode=755 tmpfs "$r"
cp -a work/root/. "$r/"
for d in dev run; do mount -t tmpfs tmpfs "$r/$d"; done
mount -t proc -o nosuid,nodev,noexec proc "$r/proc"
mount -t sysfs -o ro,nosuid,nodev,noexec sysfs "$r/sys"
for dev in null zero urandom random tty; do
    touch "$r/dev/$dev"
    mount --bind "/dev/$dev" "$r/dev/$dev"
done
ln -s /proc/self/fd "$r/dev/fd"
mkdir -p "$r"/{dev/shm,run/systemd/resolve}
printf 'nameserver 127.0.0.53\n' > "$r/run/systemd/resolve/stub-resolv.conf"
install -m0644 "$deb" "$r/tmp/v2raya.deb"
target=(env -i HOME=/root PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C.UTF-8 SYSTEMD_OFFLINE=1 DEBIAN_FRONTEND=noninteractive)
"${target[@]}" chroot "$r" dpkg -i /tmp/v2raya.deb
"${target[@]}" chroot "$r" dpkg --audit > "$r/tmp/audit"
test ! -s "$r/tmp/audit"
"${target[@]}" chroot "$r" systemd-analyze verify --man=no v2raya.service
unit=$r/usr/lib/systemd/system/v2raya.service
grep -Fx 'ExecStart=/usr/bin/v2raya --log-disable-timestamp' "$unit"
grep -Fx 'Environment=V2RAYA_LOG_FILE=/var/log/v2raya/v2raya.log' "$unit"
test ! -e "$r/etc/systemd/system/v2raya.service.d"
if grep -Eq '^[[:space:]]*[A-Za-z_]+=' "$r/etc/default/v2raya"; then exit 1; fi
test -x "$r/usr/bin/v2raya_core"
for name in geoip geosite; do test -s "$r/usr/share/v2raya/$name.dat"; done

# No physical interface, no uplink, no host firewall changes.
ip link set lo up
unshare --net sleep 180 &
peer=$!
for _ in {1..50}; do
    if [[ $(readlink "/proc/$peer/ns/net") != "$(readlink /proc/self/ns/net)" ]]; then break; fi
    sleep .1
done
[[ -e /proc/$peer/ns/net && $(readlink "/proc/$peer/ns/net") != "$(readlink /proc/self/ns/net)" ]]
ip link add end0 type veth peer name client0
ip link set client0 netns "$peer"
ip addr add 192.0.2.1/24 dev end0
ip link set end0 up
client=(nsenter -t "$peer" -n)
"${client[@]}" ip link set lo up
"${client[@]}" ip addr add 192.0.2.2/24 dev client0
"${client[@]}" ip link set client0 up
# Execute the package's command directly. systemd is not PID 1 in this test.
"${target[@]}" V2RAYA_LOG_FILE=/var/log/v2raya/v2raya.log chroot "$r" \
    /usr/bin/v2raya --log-disable-timestamp > "$r/tmp/startup.log" 2>&1 &
app=$!
for _ in {1..40}; do
    kill -0 "$app" || { echo 'Process exited before readiness'; exit 1; }
    if [[ $("${client[@]}" curl -q --noproxy '*' -s --max-time 2 -o /dev/null -w '%{http_code}' \
           http://192.0.2.1:2017/) == 200 ]]; then
        echo 'PASS stock ARM64 package panel responds via an isolated LAN'
        python3 -I -B tests/manual-lan.py "$peer"
        kill -TERM "$app"
        exit 0
    fi
    sleep .5
done
echo 'Panel did not become ready on the LAN' >&2
ss -lnt
exit 1
