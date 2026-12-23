#!/usr/bin/env bash
# Invoked by scripts/verify.sh after the assembled image has been compared to its two filesystems.
set -euo pipefail
export LC_ALL=C
k=output/kernel
r=work/root
v=$(cat "$k/release")
fs=work/root.ext4
out=output/reports
[[ $v == 6.18.70-rockpis-v13-gw2 ]]
cp "$k"/{config.rc3,config.gw1,config.gw1.rebuilt,config.diff,config.rc3-to-gw2.diff,baseline.txt,gateway.required} "$out/"
cp "$k"/{config.semantic.diff,config.metadata.diff,gw1-config-compare.txt,gw1-config-rebuilt.*.diff} "$out/"
cp configs/gateway.{config,modules} configs/expansion.{config,required,modules} configs/firmware.map \
    manifests/{patches,v2raya}.sha256 "$out/"
cp docs/GATEWAY.md scripts/check-rockpis.py gateway/{rockpis-gateway,rockpis-gateway-check,rockpis-gateway-test,guard.nft} "$out/"
cp tests/gateway-https.sh "$out/"
while read -r _ patch; do cp "$k/patches/$patch" "$out/"; done < manifests/patches.sha256
(cd "$out" && sha256sum --check patches.sha256)
cp gateway/extract-backup "$out/"
cp "$k/rk3308-rock-pi-s.dtb" "$out/"
sha256sum "$k/Image" "$k/rk3308-rock-pi-s.dtb" work/initrd.img > "$out/gateway-boot.sha256"
(cd cache && sha256sum -c ../manifests/v2raya.sha256)
while read -r flag; do
    case "$flag" in CONFIG_*) ;; *) flag="CONFIG_$flag" ;; esac
    grep -Fxq "$flag" "$k/config"
done < "$k/gateway.required"
manifest="$r/usr/lib/rockpis/gateway/gateway.required"
{ grep '^CONFIG_' configs/gateway.config; sed 's/^/CONFIG_/' configs/gateway.required; } | cmp - "$manifest"
cp "$manifest" "$out/gateway.runtime.required"
files_match() {
    local f=$1
    test -s "$r/$f"
    debugfs -R "cat /$f" "$fs" 2>/dev/null | cmp - "$r/$f"
}
for f in usr/bin/{v2raya,v2raya_core} usr/share/v2raya/{geoip,geosite}.dat \
         usr/sbin/{rockpis-check,rockpis-gateway,rockpis-gateway-check,rockpis-gateway-test,nft} \
         usr/lib/rockpis/gateway/{gateway.required,gateway.modules,guard.nft,forwarding,v2raya-start,dns-start,https,extract-backup} \
         usr/lib/systemd/system/{v2raya,rockpis-gateway,rockpis-dns}.service \
         etc/systemd/system/v2raya.service.d/50-rockpis.conf etc/NetworkManager/dispatcher.d/90-rockpis-gateway \
         etc/NetworkManager/system-connections/ethernet.nmconnection; do
    files_match "$f"
done
(cd "$r" && sha256sum usr/bin/{v2raya,v2raya_core} usr/share/v2raya/{geoip,geosite}.dat) > "$out/v2raya-files.sha256"
for f in v2raya v2raya_core; do file "$r/usr/bin/$f" | grep -F 'ARM aarch64'; done
cmp rootfs/ethernet.nmconnection "$r/etc/NetworkManager/system-connections/ethernet.nmconnection"
[[ $(readlink "$r/etc/resolv.conf") == /run/systemd/resolve/stub-resolv.conf ]]
[[ ! -e $r/etc/rockpis-gateway/lan && -z $(ls -A "$r/etc/v2raya") ]]
if grep -Eq '^(rockpis-gateway|rockpis-dns|v2raya|nftables|dnsmasq)[.]service[[:space:]]' "$out/enabled.txt"; then exit 1; fi
for pkg in v2raya nftables iptables iproute2 kmod procps curl ca-certificates bind9-dnsutils tcpdump conntrack \
           iputils-arping dnsmasq-base systemd-timesyncd systemd-resolved; do
    awk -F'\t' -v name="$pkg" '$1==name {found=1; print} END {exit !found}' "$out/packages.tsv"
done
d=usr/lib/modules/$v
for idx in modules.dep modules.dep.bin modules.alias modules.alias.bin modules.builtin; do
    files_match "$d/$idx"
done
(cd "$r" && find "$d" -type f -name '*.ko' -print0 | sort -z | xargs -0 sha256sum) > "$out/modules.sha256"
: > "$out/dependencies.txt"
while read -r mod; do
    path=$(modinfo -b "$PWD/$r" -k "$v" -F filename "$mod")
    [[ $path == */modules/"$v"/* && $(modinfo -F vermagic "$path") == "$v "* ]]
    files_match "$d/${path#*/modules/"$v"/}"
    deps=$(modprobe -d "$PWD/$r" -S "$v" --show-depends "$mod")
    grep -Fq "/modules/$v/" <<<"$deps"
    printf '[%s]\n%s\n' "$mod" "$deps" >> "$out/dependencies.txt"
done < configs/gateway.modules
# The kernel uses different, version-dependent aliases for the nf_tables expressions.
for expr in tproxy socket redir fib; do
    grep -E "^alias nft-expr-([0-9]+-)?$expr " "$r/$d/modules.alias" >> "$out/dependencies.txt"
done
python3 -B tests/test_gateway.py
echo 'PASS gateway config, dependency indexes, nft aliases, ARM64 executables, service defaults and ext4 contents'
