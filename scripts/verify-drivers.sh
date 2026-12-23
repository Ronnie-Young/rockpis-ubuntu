#!/usr/bin/env bash
# Read-only GW2 verification of driver configuration, installed modules,
# firmware, userspace tools, packages and default service state.
# Never loads an ARM64 module into the CI host kernel.
set -euo pipefail
cd "$(dirname "$0")/.."
export LC_ALL=C

k=output/kernel
r=work/root
fs=work/root.ext4
out=output/reports
release=6.18.70-rockpis-v13-gw2
v=$(cat "$k/release")
[[ $v == "$release" ]] || { echo "unexpected kernel release: $v (want $release)" >&2; exit 1; }

for path in "$k/config" "$k/expansion.config" "$k/expansion.required" "$k/expansion.modules" \
            "$k/gateway.config" "$k/gateway.required" "$k/gateway.modules" \
            "$fs" "$out/packages.tsv" "$out/gw2-packages.tsv" "$out/enabled.txt" \
            "$out/apt-policy.txt" "$out/driver-test-help.txt"; do
    test -s "$path" || { echo "missing or empty required report/input: $path" >&2; exit 1; }
done
test -d "$r/usr/lib/modules/$v"
mkdir -p work/check

files_match() {
    local f=$1
    test -s "$r/$f" || return 1
    debugfs -R "cat /$f" "$fs" 2>/dev/null | cmp - "$r/$f"
}

# 1. Final kernel config: every expansion.required entry, and every positive
#    and negative line in the two source fragments, must match exactly.
check_fragment() {
    local file=$1 line
    while IFS= read -r line; do
        case "$line" in
            CONFIG_*=*|'# CONFIG_'*' is not set')
                grep -Fxq "$line" "$k/config" ||
                    { echo "config mismatch in $file: '$line' is not an exact line in $k/config" >&2; exit 1; }
                ;;
        esac
    done < "$file"
}
check_fragment configs/expansion.config
check_fragment configs/gateway.config

while IFS= read -r flag; do
    [[ -n $flag ]] || continue
    grep -Fxq "CONFIG_$flag" "$k/config" ||
        { echo "expansion.required missing from final config: CONFIG_$flag" >&2; exit 1; }
done < configs/expansion.required

for name in expansion.config expansion.required expansion.modules gateway.config gateway.required gateway.modules; do
    cmp "configs/$name" "$k/$name" ||
        { echo "output/kernel/$name differs from configs/$name" >&2; exit 1; }
done

for line in \
    'CONFIG_MODULES=y' \
    'CONFIG_FW_LOADER_COMPRESS=y' \
    'CONFIG_FW_LOADER_COMPRESS_XZ=y' \
    'CONFIG_FW_LOADER_COMPRESS_ZSTD=y' \
    'CONFIG_EXFAT_FS=m' \
    'CONFIG_NTFS3_FS=m' \
    'CONFIG_F2FS_FS=m' \
    'CONFIG_FUSE_FS=m' \
    'CONFIG_WIREGUARD=m' \
    'CONFIG_USB_RTL8152=m' \
    'CONFIG_RTL8XXXU=m' \
    'CONFIG_RTL8192CU=m' \
    'CONFIG_RT2800USB=m' \
    'CONFIG_MT7601U=m' \
    'CONFIG_ATH9K_HTC=m' \
    'CONFIG_BT_HCIBTUSB=m' \
    'CONFIG_BT_HCIUART_RTL=y' \
    'CONFIG_USB_VIDEO_CLASS=m' \
    'CONFIG_USB_UAS=m' \
    'CONFIG_USB_STORAGE=m' \
    'CONFIG_USB_STORAGE_REALTEK=m' \
    'CONFIG_NET_SCH_CAKE=m' \
    'CONFIG_IFB=m' \
    'CONFIG_XFRM_USER=m' \
    'CONFIG_NFT_TPROXY=m' \
    'CONFIG_NFT_SOCKET=m' \
    'CONFIG_NFT_REDIR=m' \
    'CONFIG_CFS_BANDWIDTH=y' \
    'CONFIG_BRIDGE_NETFILTER=m' \
    'CONFIG_CIFS=m' \
    'CONFIG_NFS_FS=m'; do
    grep -Fxq "$line" "$k/config" || { echo "important config line missing: $line" >&2; exit 1; }
done
for line in \
    '# CONFIG_RTL8XXXU_UNTESTED is not set' \
    '# CONFIG_RTLWIFI_DEBUG is not set' \
    '# CONFIG_WIREGUARD_DEBUG is not set' \
    '# CONFIG_CIFS_ALLOW_INSECURE_LEGACY is not set' \
    '# CONFIG_NETFILTER_XTABLES_LEGACY is not set' \
    '# CONFIG_NF_FLOW_TABLE is not set' \
    '# CONFIG_NFT_FWD_NETDEV is not set' \
    '# CONFIG_NFSD is not set' \
    '# CONFIG_USB_CONFIGFS_F_UVC is not set'; do
    grep -Fxq "$line" "$k/config" || { echo "important disabled config line missing: $line" >&2; exit 1; }
done
echo 'PASS GW2 kernel config: exact expansion.required and expansion/gateway config positive and negative lines'

# 2. Installed module tree: no other release, all depmod indexes, key aliases.
d=usr/lib/modules/$v
[[ $(find "$r/usr/lib/modules" -mindepth 1 -maxdepth 1 -printf '%f\n' | sort) == "$v" ]] ||
    { echo "unexpected release directories under /usr/lib/modules: $(find "$r/usr/lib/modules" -mindepth 1 -maxdepth 1 -printf '%f ')" >&2; exit 1; }
debugfs -R 'ls -p /usr/lib/modules' "$fs" 2>/dev/null |
    awk -F/ -v release="$v" 'NF && $6 != "." && $6 != ".." {
        if ($6 == release) found++; else extra = 1
    } END { exit !(found == 1 && !extra) }' ||
    { echo "expected only $v under /usr/lib/modules in ext4" >&2; exit 1; }
for idx in modules.dep modules.dep.bin modules.alias modules.alias.bin modules.builtin \
           modules.builtin.bin modules.symbols modules.symbols.bin; do
    files_match "$d/$idx"
done
for alias in 'alias fs-exfat exfat' 'alias fs-ntfs3 ntfs3' 'alias fs-f2fs f2fs' \
             'alias rtnl-link-wireguard wireguard'; do
    grep -Fxq "$alias" "$r/$d/modules.alias" ||
        { echo "missing module alias: $alias" >&2; exit 1; }
done
for mod in r8152 rtl8xxxu rtl8192cu rt2800usb mt7601u ath9k_htc; do
    grep -Eq "^alias usb:.* $mod\$" "$r/$d/modules.alias" ||
        { echo "missing USB device alias for $mod" >&2; exit 1; }
done

: > "$out/expansion-module-deps.txt"
module_paths=()
while IFS= read -r mod; do
    [[ -n $mod ]] || continue
    if ! path=$(modinfo -b "$PWD/$r" -k "$v" -F filename "$mod" 2>/dev/null); then
        echo "module not found in target rootfs: $mod" >&2
        exit 1
    fi
    case "$path" in
        */modules/"$v"/*) ;;
        *) echo "module not in the target release: $mod -> $path" >&2; exit 1 ;;
    esac
    rel=${path#*/modules/"$v"/}
    [[ -n $rel && -f "$r/$d/$rel" ]] || { echo "module file missing under rootfs: $rel" >&2; exit 1; }
    file "$path" | grep -Fq 'ARM aarch64' || { echo "module is not ARM aarch64: $mod" >&2; exit 1; }
    files_match "$d/$rel" || { echo "module contents differ in ext4: $mod" >&2; exit 1; }
    [[ $(modinfo -F vermagic "$path") == "$v "* ]] ||
        { echo "wrong vermagic for $mod: $(modinfo -F vermagic "$path")" >&2; exit 1; }
    grep -Fq "$rel:" "$r/$d/modules.dep" ||
        { echo "modules.dep has no entry for $rel" >&2; exit 1; }
    if ! deps=$(modprobe -d "$PWD/$r" -S "$v" --show-depends "$mod" 2>/dev/null); then
        echo "modprobe dependency resolution failed: $mod" >&2
        exit 1
    fi
    grep -Fq "/modules/$v/" <<<"$deps" ||
        { echo "dependencies resolved outside $v: $mod" >&2; exit 1; }
    while read -r action dep _; do
        [[ $action == insmod ]] || continue
        dep_rel=${dep#*"/lib/modules/$v/"}
        [[ $dep_rel != "$dep" && -f "$r/lib/modules/$v/$dep_rel" ]] ||
            { echo "missing dependency file $dep for $mod" >&2; exit 1; }
    done <<<"$deps"
    printf '[%s]\n%s\n' "$mod" "$deps" >> "$out/expansion-module-deps.txt"
    module_paths+=("$d/$rel")
done < configs/expansion.modules
( cd "$r" && sha256sum "${module_paths[@]}" ) | sort -k2 > "$out/expansion-modules.sha256"

echo "PASS GW2 modules: ${#module_paths[@]} expansion modules checked for ARM64, vermagic, depmod, dependencies and ext4 contents in $v"

# 3. Firmware: every required/optional row in configs/firmware.map, plus the
#    key files named by the driver audit, must exist in rootfs and final ext4.
declare -A checked_fw=()
check_fw() {
    local name=$1 path link
    [[ -n ${checked_fw[$name]:-} ]] && return 0
    if test -s "$r/usr/lib/firmware/$name"; then
        path=$name
    elif test -s "$r/usr/lib/firmware/$name.zst"; then
        path=$name.zst
    else
        echo "missing firmware in rootfs: $name(.zst)" >&2
        exit 1
    fi
    # The MediaTek package ships a relative link plus a regular compressed
    # payload. debugfs cat reads the link inode, unlike cat on a mounted root.
    if [[ -L $r/usr/lib/firmware/$path ]]; then
        link=$(readlink "$r/usr/lib/firmware/$path")
        [[ $path == mt7601u.bin.zst && $link == mediatek/mt7601u.bin.zst ]] ||
            { echo "unexpected firmware link: $path -> $link" >&2; exit 1; }
        debugfs -R "stat /usr/lib/firmware/$path" "$fs" > work/check/fw-link 2>/dev/null
        grep -Fq 'Type: symlink' work/check/fw-link
        grep -Fq "Fast link dest: \"$link\"" work/check/fw-link
        path=$link
        [[ ! -L $r/usr/lib/firmware/$path ]]
    fi
    files_match "usr/lib/firmware/$path"
    checked_fw[$name]=1
}
while IFS=$'\t' read -r driver config firmware package need _note; do
    case "$driver" in ''|\#*) continue ;; esac
    [[ -n $config && -n $firmware && -n $package && -n $need ]] ||
        { echo "malformed firmware.map row for driver: $driver" >&2; exit 1; }
    case "$need" in
        required|optional|none)
            grep -Eq "^CONFIG_${config}=[ym]$" "$k/config" ||
                { echo "firmware.map expects enabled CONFIG_$config ($driver)" >&2; exit 1; }
            ;;
        unknown)
            continue
            ;;
        *)
            echo "bad firmware.map need value: $need" >&2
            exit 1
            ;;
    esac
    [[ $need == required || $need == optional ]] || continue
    for fw in $firmware; do
        [[ $fw == '-' ]] && continue
        check_fw "$fw"
    done
    case "$package" in
        n/a|artifact:*|NOT-INSTALLED:*) ;;
        *)
            for p in $package; do
                awk -F'\t' -v n="$p" '$1 == n { found = 1 } END { exit !found }' "$out/packages.tsv" ||
                    { echo "firmware.map package missing: $p" >&2; exit 1; }
            done
            ;;
    esac
done < configs/firmware.map

for fw in \
    rtl_nic/rtl8153a-2.fw rtl_nic/rtl8153a-3.fw rtl_nic/rtl8153a-4.fw \
    rtl_nic/rtl8153b-2.fw rtl_nic/rtl8153c-1.fw rtl_nic/rtl8156a-2.fw rtl_nic/rtl8156b-2.fw \
    rtlwifi/rtl8192cufw.bin rtlwifi/rtl8192cufw_A.bin rtlwifi/rtl8192cufw_B.bin \
    rtlwifi/rtl8192cufw_TMSC.bin rtlwifi/rtl8188eufw.bin rtlwifi/rtl8192eu_nic.bin \
    rtlwifi/rtl8723bu_nic.bin rtw88/rtw8723d_fw.bin rtl_bt/rtl8723ds_fw.bin \
    rtl_bt/rtl8723ds_config.bin rt2870.bin mt7601u.bin mediatek/mt7601u.bin \
    ath9k_htc/htc_7010-1.4.0.fw ath9k_htc/htc_9271-1.4.0.fw; do
    check_fw "$fw"
done
echo "PASS GW2 firmware: firmware.map paths and key r8152/rtl8xxxu/rtl8192cu/rtw88/rt2800usb/mt7601u/ath9k_htc/bt files match rootfs and final ext4"

# 4. Tools and runtime manifests in rootfs and ext4.
for file in usr/sbin/mkfs.exfat usr/sbin/fsck.exfat usr/bin/wg; do
    test -x "$r/$file"
    files_match "$file"
    debugfs -R "stat /$file" "$fs" > work/check/gw2-stat 2>/dev/null
    grep -Eq 'Type: regular' work/check/gw2-stat || { echo "not a regular file in ext4: $file" >&2; exit 1; }
    grep -Eq 'Mode:[[:space:]]+0?755' work/check/gw2-stat || { echo "not mode 0755 in ext4: $file" >&2; exit 1; }
    rm -f work/check/gw2-tool
    debugfs -R "dump /$file work/check/gw2-tool" "$fs" >/dev/null 2>&1
    file work/check/gw2-tool | grep -Fq 'ARM aarch64' || { echo "tool is not ARM aarch64 in ext4: $file" >&2; exit 1; }
done
files_match usr/sbin/rockpis-driver-test
cmp "$r/usr/sbin/rockpis-driver-test" scripts/rockpis-driver-test
debugfs -R 'stat /usr/sbin/rockpis-driver-test' "$fs" > work/check/gw2-stat 2>/dev/null
grep -Eq 'Mode:[[:space:]]+0?755' work/check/gw2-stat ||
    { echo 'rockpis-driver-test is not mode 0755 in ext4' >&2; exit 1; }
test -s "$out/driver-test-help.txt"
grep -q 'GW2' "$out/driver-test-help.txt"
for f in expansion.required expansion.modules; do
    cmp "$r/usr/lib/rockpis/$f" "configs/$f"
    files_match "usr/lib/rockpis/$f"
done
echo 'PASS GW2 tools: ARM64 mkfs.exfat, fsck.exfat, wg and executable Python driver test with manifests in rootfs and ext4'

# 5. The package's private directory must be empty, including hidden files.
[[ -d $r/etc/wireguard && ! -L $r/etc/wireguard ]]
[[ $(stat -c '%u:%g:%a' "$r/etc/wireguard") == 0:0:700 ]]
[[ -z $(find "$r/etc/wireguard" -mindepth 1 -print -quit) ]]
test ! -e "$r/etc/systemd/system/wg-quick@wg0.service"
test ! -e "$r/etc/systemd/system/multi-user.target.wants/wg-quick@wg0.service"
test ! -e "$r/etc/systemd/system/wg-quick.target.wants"
if grep -Eq '^(wg-quick(@[^[:space:]]+)?|wireguard|ModemManager)[.]service[[:space:]]|^wg-quick[.]target[[:space:]]' "$out/enabled.txt"; then
    echo 'WireGuard or ModemManager unit is enabled' >&2
    exit 1
fi
debugfs -R 'ls -p /etc/wireguard' "$fs" 2>/dev/null |
    awk -F/ '$6 == "." && $3 ~ /^0?40700$/ && $4 == 0 && $5 == 0 { private = 1 }
             NF && $6 != "." && $6 != ".." { extra = 1 }
             END { exit !(private && !extra) }' ||
    { echo 'Missing, non-private or non-empty /etc/wireguard in ext4' >&2; exit 1; }
if debugfs -R 'ls -p /etc/systemd/system/multi-user.target.wants' "$fs" 2>/dev/null |
        grep -Eq '/(wg-quick(@[^/]+)?|wireguard)[.]service/|/wg-quick[.]target/'; then
    echo 'WireGuard unit is enabled in ext4' >&2
    exit 1
fi

# 6. No ModemManager, no auto-created qdisc or interface config.
if grep -Eiq '^modemmanager[[:space:]]' "$out/packages.tsv" ||
        grep -Eiq '^ModemManager[.]service[[:space:]]' "$out/enabled.txt"; then
    echo 'ModemManager package or unit is present' >&2
    exit 1
fi
test ! -e "$r/usr/sbin/ModemManager"
test ! -e "$r/usr/lib/systemd/system/ModemManager.service"
if debugfs -R 'ls -p /usr/sbin' "$fs" 2>/dev/null | grep -Fq '/ModemManager/'; then
    echo '/usr/sbin/ModemManager exists in ext4' >&2
    exit 1
fi
connections=$(find "$r/etc/NetworkManager/system-connections" -mindepth 1 -maxdepth 1 -type f -printf '%f\n' | sort)
[[ $connections == $'ethernet.nmconnection\nusb.nmconnection' ]] ||
    { echo "unexpected NetworkManager connection files: $(tr '\n' ' ' <<<"$connections")" >&2; exit 1; }
grep -Fq 'interface-name=end0' "$r/etc/NetworkManager/system-connections/ethernet.nmconnection" ||
    { echo 'onboard Ethernet profile is not bound to end0' >&2; exit 1; }
grep -Fq 'no-auto-default=*' "$r/etc/NetworkManager/NetworkManager.conf" ||
    { echo 'NetworkManager auto-default connections are not disabled' >&2; exit 1; }
for f in etc/NetworkManager/NetworkManager.conf etc/NetworkManager/system-connections/ethernet.nmconnection; do
    files_match "$f"
done
if grep -rIlE -- '(tc qdisc|qdisc add)' "$r/etc" >/dev/null 2>&1; then
    echo 'unexpected tc/qdisc configuration under /etc' >&2
    exit 1
fi
# Some kmod packages provide an empty compatibility file for /etc/modules.
# Check active entries, never follow an absolute link into the CI host.
files_match etc/modules-load.d/rockpis-i2c.conf
for conf in "$r"/etc/modules-load.d/*.conf; do
    if [[ -L $conf ]]; then
        [[ ${conf##*/} == modules.conf && $(readlink "$conf") =~ ^(/etc/|\.\./)modules$ ]] || exit 1
        conf="$r/etc/modules"
        [[ ! -L $conf ]] || exit 1
        [[ -e $conf ]] || continue
    fi
    entries=$(awk 'NF && $1 !~ /^[#;]/ {print $0}' "$conf")
    if [[ ${conf##*/} == rockpis-i2c.conf ]]; then
        [[ $entries == i2c-dev ]]
    elif [[ -n $entries ]]; then
        echo "unexpected module autoload in $conf" >&2; exit 1
    fi
done
echo 'PASS GW2 defaults: empty private WireGuard directory, no enabled WireGuard/ModemManager unit, no qdisc/interface auto-config, only i2c-dev requested'

# 7. Package manifest: the four new packages with expected architectures and
#    non-zero installed size, without metapackages or extra firmware suites.
for spec in exfatprogs:arm64 wireguard-tools:arm64 linux-firmware-mediatek:all firmware-ath9k-htc:all; do
    pkg=${spec%%:*}
    arch=${spec#*:}
    awk -F'\t' -v n="$pkg" -v a="$arch" \
        '$1 == n { count++; if ($3 == a) ok = 1 }
         END { exit !(count == 1 && ok) }' "$out/packages.tsv" ||
        { echo "package missing or wrong architecture: $spec" >&2; exit 1; }
    awk -F'\t' -v n="$pkg" '$1 == n && $4 + 0 > 0 { ok = 1 } END { exit !ok }' "$out/gw2-packages.tsv" ||
        { echo "installed size missing for $pkg" >&2; exit 1; }
done
if grep -Eq '^(wireguard|wireguard-dkms|wireguard-modules|modemmanager|btop)[[:space:]]' "$out/packages.tsv"; then
    echo 'forbidden metapackage, manager or btop is installed' >&2
    exit 1
fi
firmware_pkgs=$(awk -F'\t' '$1 ~ /^(linux-firmware|firmware-)/ { print $1 }' "$out/packages.tsv" | sort)
[[ $firmware_pkgs == $'firmware-ath9k-htc\nlinux-firmware-mediatek\nlinux-firmware-realtek' ]] ||
    { echo "unexpected firmware package set: $(tr '\n' ' ' <<<"$firmware_pkgs")" >&2; exit 1; }
for pkg in exfatprogs wireguard-tools linux-firmware-mediatek firmware-ath9k-htc; do
    awk -v p="$pkg:" '$1 == p { found = 1 }
        found && /Candidate:/ { ok = ($2 != "(none)"); exit }
        END { exit !ok }' "$out/apt-policy.txt" ||
        { echo "apt-policy.txt lacks an installed candidate for $pkg" >&2; exit 1; }
done
cat "$out/gw2-packages.tsv"
echo 'PASS GW2 packages: exfatprogs, wireguard-tools, linux-firmware-mediatek and firmware-ath9k-htc have expected architectures, installed sizes and apt candidates'

cp configs/expansion.config configs/expansion.required configs/expansion.modules configs/firmware.map "$out/"
cp scripts/verify-drivers.sh scripts/rockpis-driver-test "$out/"
