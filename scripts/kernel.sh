#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
version=6.18.70
src=work/linux-$version-gw1
out="$PWD/output/kernel"
armbian=https://raw.githubusercontent.com/armbian/build/4af7272ebe86f27c3fb198e25fd9a3dd4285bf5d/patch/kernel/archive/rockchip64-6.18
scripts/download.sh cache/linux-$version.tar.xz 92226180b2aebb92a50e71842f84d94d032ac5bbca38adbb9fd975ddeba4c31c "https://cdn.kernel.org/pub/linux/kernel/v6.x/linux-$version.tar.xz"
while read -r hash file; do
    scripts/download.sh "cache/$file" "$hash" "$armbian/$file"
done < manifests/patches.sha256
[[ ${1:-} != fetch ]] || exit 0
export ARCH=arm64 KBUILD_BUILD_USER=builder KBUILD_BUILD_HOST=rockpis KBUILD_BUILD_TIMESTAMP='2026-12-01 00:00:00 UTC'
export KBUILD_BUILD_VERSION=1
if [[ $(uname -m) == x86_64 ]]; then export CROSS_COMPILE=aarch64-linux-gnu-; fi
jobs=${JOBS:-$(nproc)}
mkdir -p work "$out" output/logs
inputs=(configs/kernel.conf configs/gateway.{config,required,modules} scripts/kernel.sh configs/required dts/v13.dtsi manifests/patches.sha256)
fingerprint=$(sha256sum "${inputs[@]}" | sha256sum)
if [[ ! -f "$src/.prepared" || $(cat "$src/.prepared") != "$fingerprint" ]]; then
    rm -rf -- "$src"
    mkdir -p "$src"
    tar -xf "cache/linux-$version.tar.xz" --strip-components=1 -C "$src"
    test -s "$src/Makefile" && test -x "$src/scripts/kconfig/merge_config.sh" || {
        echo "Unexpected Linux archive layout in $src" >&2
        exit 1
    }
    while read -r _ file; do patch -d "$src" -p1 --batch --fuzz=0 < "cache/$file"; done < manifests/patches.sha256
    cat dts/v13.dtsi >> "$src/arch/arm64/boot/dts/rockchip/rk3308-rock-pi-s.dts"
    cp configs/kernel.conf "$src/.config"
    make -C "$src" olddefconfig
    cp "$src/.config" "$src/.config.rc3"
    "$src/scripts/kconfig/merge_config.sh" -m -O "$src" "$src/.config.rc3" configs/gateway.config
    make -C "$src" olddefconfig
    echo "$fingerprint" > "$src/.prepared"
fi
cp "$src/.config" "$out/config"
cp "$src/.config.rc3" "$out/config.rc3"
echo 'rc3 regenerated with the same source, patches and compiler' > "$out/baseline.txt"
if [[ -s work/rc3.config ]]; then
    grep -Fxq 'CONFIG_LOCALVERSION="-rockpis-v13"' work/rc3.config
    cp work/rc3.config "$out/config.rc3"
    echo 'rc3 config from the kernel cache used in Actions 50792868945' > "$out/baseline.txt"
fi
diff -u --label rc3 --label gw1 "$out/config.rc3" "$out/config" > "$out/config.diff" || [[ $? == 1 ]]
test -s "$out/config.diff"
cat "$out/baseline.txt" "$out/config.diff"
{ grep '^CONFIG_' configs/gateway.config; sed 's/^/CONFIG_/' configs/gateway.required; } > "$out/gateway.required"
while read -r flag; do
    grep -Fxq "$flag" "$out/config" || { echo "Missing $flag" >&2; exit 1; }
done < "$out/gateway.required"
if grep -Eq '^CONFIG_(NETFILTER_XTABLES_LEGACY|IP_NF_IPTABLES|IP6_NF_IPTABLES)=[ym]' "$out/config"; then
    echo 'Unexpected legacy backend' >&2; exit 1
fi
while read -r flag; do
    grep -Fxq "CONFIG_$flag" "$out/config" || { echo "Missing CONFIG_$flag" >&2; exit 1; }
done < configs/required
target=rockchip/rk3308-rock-pi-s.dtb
make -C "$src" -j"$jobs" DTC_FLAGS=-@ "$target"
cp "$src/arch/arm64/boot/dts/$target" "$out/"
make -C "$src" -j"$jobs" Image modules
make -C "$src" -s kernelrelease > "$out/release"
grep -Fx "$version-rockpis-v13-gw1" "$out/release"
rm -rf -- "$out/modules"
make -C "$src" -j"$jobs" INSTALL_MOD_PATH="$out/modules" INSTALL_MOD_STRIP=1 modules_install
mods="$out/modules/lib/modules/$(cat "$out/release")"
rm -f "$mods/build" "$mods/source"
depmod -b "$out/modules" "$(cat "$out/release")"
while read -r mod; do
    modinfo -b "$out/modules" -k "$(cat "$out/release")" -F filename "$mod"
done < configs/gateway.modules
cp "$src/arch/arm64/boot/Image" "$out/"
cp "$src/System.map" "$out/"
# Transfer the matching USB/IP userspace sources to the ARM64 job.
rm -rf -- "$out/usbip"
cp -a "$src/tools/usb/usbip" "$out/"
cp "$src/COPYING" "$out/"
cp -a "$src/LICENSES" "$out/"
# The ARM64 assembly runner has only this tarball, never the compiler's cache.
mkdir -p "$out/patches"
while read -r _ file; do
    cp "cache/$file" "$out/patches/$file"
done < manifests/patches.sha256
(cd "$out/patches" && sha256sum --check -) < manifests/patches.sha256
"${CROSS_COMPILE:-}gcc" --version > "$out/compiler"
sha256sum "${inputs[@]}" > "$out/inputs.sha256"
(cd "$out" && find . -type f ! -name files.sha256 -print0 | sort -z | xargs -0 sha256sum >../kernel.sha256)
mv output/kernel.sha256 "$out/files.sha256"
tar -cf output/kernel.tar -C output kernel
