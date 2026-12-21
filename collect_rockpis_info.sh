#!/bin/bash
# Ubuntu 20.04+, Bash. All temporary and output files live in tmpfs.
set -euo pipefail
export LC_ALL=C
umask 077
[[ $(findmnt -no FSTYPE --target /dev/shm) = tmpfs ]] || exit 1
tmp=$(mktemp -d /dev/shm/rockpis.XXXXXXXX)
trap 'rm -rf -- "$tmp"' EXIT
dev=
if (( $# )); then
    if [[ $# -ne 2 || $1 != --boot-device || ! $2 =~ ^/dev/mmcblk[0-9]+$ ]]; then
        echo 'Usage: collect_rockpis_info.sh [--boot-device /dev/mmcblkN]' >&2; exit 2
    fi
    dev=$2
    id=$(findmnt -nro MAJ:MIN --target /)
    p=$(readlink -e "/sys/dev/block/$id")
    [[ -e $p/partition && ${p%/*} == */block/"${dev##*/}" && -b $dev && -r $dev ]]
    [[ $(readlink -e "/sys/class/block/${dev##*/}") == "${p%/*}" ]]
    [[ $(lsblk -dnr -o MAJ:MIN "$dev") == "$(cat "${p%/*}/dev")" ]]
fi
redact() {
    sed -E 's~([^[:space:]]*(password|passwd|passphrase|psk|token|secret|credential|private[_-]?key|cryptkey|kaslr[_-]seed|rng[_-]seed|https?://[^/ ]+@)[^[:space:]]*).*~[redacted]~Ig'
}
record() {
    local name=$1
    shift
    { timeout 15 "$@" 2>&1 || echo 'unavailable'; } | redact > "$tmp/$name.txt"
}
record uname uname -a
for name in cpuinfo meminfo cmdline iomem modules partitions; do record "$name" cat "/proc/$name"; done
record dmesg dmesg
record lsblk lsblk -o NAME,PATH,MAJ:MIN,PKNAME,SIZE,FSTYPE,LABEL,UUID,PARTUUID,MOUNTPOINT
record mounts findmnt -o TARGET,SOURCE,FSTYPE
record blkid blkid -c /dev/null
record drivers lsmod
record firmware find /lib/firmware/ -maxdepth 4 -type f -printf '%P %s\n'
record services systemctl list-units --type=service --all --no-pager
record enabled systemctl list-unit-files --state=enabled --no-pager
record interfaces ip -br link
record nm nmcli -f DEVICE,TYPE,STATE device
record rfkill rfkill list
record gpio cat /sys/kernel/debug/gpio
record clocks cat /sys/kernel/debug/clk/clk_summary
record regulators cat /sys/kernel/debug/regulator/regulator_summary
for n in /sys/class/net/*; do
    name=${n##*/}
    record "net-$name" ethtool -i "$name"
    record "bus-$name" readlink -e "$n/device/driver"
done
record sdio cat /sys/bus/sdio/devices/*/uevent
record storage cat /sys/bus/mmc/devices/*/{name,type,manfid,ocr}
if [[ -r /proc/config.gz ]]; then
    gzip -dc /proc/config.gz > "$tmp/kernel.config"
elif [[ -r /boot/config-$(uname -r) ]]; then
    cat "/boot/config-$(uname -r)" > "$tmp/kernel.config"
fi
if [[ -d /proc/device-tree ]]; then
    for name in model compatible; do tr '\0' '\n' < "/proc/device-tree/$name" > "$tmp/$name.txt"; done
    # Preserve binary properties and exclude seed or credential-bearing nodes.
    (cd /proc/device-tree && find . -type f -print0) | while IFS= read -r -d '' file; do
        case "${file,,}" in
            *seed*|*secret*|*private*|*passw*|*passphrase*|*credential*|*token*|*psk*|*key-material*|*bootargs*|*nvmem-data*) continue ;;
        esac
        mkdir -p "$tmp/dt/${file%/*}"
        cat "/proc/device-tree/$file" > "$tmp/dt/$file" 2>/dev/null || :
    done
    if command -v dtc >/dev/null; then
        dtc -q -I fs -O dtb -o "$tmp/live-sanitized.dtb" "$tmp/dt" || :
    fi
fi
record boot-files find /boot -maxdepth 5 -type f -printf '%P %s\n'
for file in /boot/{boot.cmd,uEnv.txt,extlinux/extlinux.conf,armbianEnv.txt}; do
    if [[ -r $file ]]; then
        grep -Ei '^[[:blank:]]*(label|kernel|linux|fdt|append|initrd|devicetree|console|root|overlay|verbosity|booti|load |setenv (bootargs|.*_addr))' "$file" |
            redact >"$tmp/${file##*/}.txt" || :
    fi
done
{
    for f in /sys/class/leds/*/{trigger,brightness,max_brightness,delay_on,delay_off} \
        /sys/devices/system/cpu/cpufreq/policy*/{scaling_cur_freq,scaling_available_frequencies,scaling_governor} \
        /sys/class/thermal/thermal_zone*/{temp,type} /sys/firmware/devicetree/base/chosen/u-boot,version; do
        if [[ -r $f ]]; then printf '%s ' "$f"; tr '\0' '\n' < "$f"; fi
    done
} >"$tmp/board.txt"
if [[ -n $dev ]]; then
    record table sfdisk --dump "$dev"
    # Only the three fixed, publicly documented extents. Never save raw card data.
    python3 - "$dev" > "$tmp/boot-hashes.txt" <<'PY'
import hashlib,re,sys
with open(sys.argv[1],"rb") as f:
    for pos,size in [(32768,129164),(8388608,1048576),(12582912,1048576)]:
        f.seek(pos)
        b=f.read(size)
        if len(b)!=size: raise IOError("short read")
        print(pos,size,hashlib.sha256(b).hexdigest())
        for match in re.findall(rb"(?:DDR Version V|U-Boot 20|v1\.3\(release\):)[a-zA-Z0-9._()+ :\-]{2,78}",b):
            print(match.decode())
PY
fi
out=$(mktemp /dev/shm/rockpis-info.XXXXXXXX.tar.gz)
tar -czf "$out" -C "$tmp" .
echo "$out"
