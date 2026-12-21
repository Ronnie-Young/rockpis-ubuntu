#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
version=6.18.70
src=work/linux-$version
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
fingerprint=$(sha256sum configs/kernel.conf scripts/kernel.sh dts/v13.dtsi manifests/patches.sha256 | sha256sum)
if [[ ! -f "$src/.prepared" || $(cat "$src/.prepared") != "$fingerprint" ]]; then
    rm -rf -- "$src"
    tar -xf "cache/linux-$version.tar.xz" -C work
    while read -r _ file; do patch -d "$src" -p1 --batch --fuzz=0 < "cache/$file"; done < manifests/patches.sha256
    cat dts/v13.dtsi >> "$src/arch/arm64/boot/dts/rockchip/rk3308-rock-pi-s.dts"
    cp configs/kernel.conf "$src/.config"
    make -C "$src" olddefconfig
    echo "$fingerprint" > "$src/.prepared"
fi
cp "$src/.config" "$out/config"
while read -r flag; do
    grep -Fxq "CONFIG_$flag" "$out/config" || { echo "Missing CONFIG_$flag" >&2; exit 1; }
done < configs/required
target=rockchip/rk3308-rock-pi-s.dtb
make -C "$src" -j"$jobs" DTC_FLAGS=-@ "$target"
cp "$src/arch/arm64/boot/dts/$target" "$out/"
make -C "$src" -j"$jobs" Image modules
make -C "$src" -s kernelrelease > "$out/release"
grep -Fx "$version-rockpis-v13" "$out/release"
rm -rf -- "$out/modules"
make -C "$src" -j"$jobs" INSTALL_MOD_PATH="$out/modules" INSTALL_MOD_STRIP=1 modules_install
mods="$out/modules/lib/modules/$(cat "$out/release")"
rm -f "$mods/build" "$mods/source"
cp "$src/arch/arm64/boot/Image" "$out/"
cp "$src/System.map" "$out/"
# Transfer the matching USB/IP userspace sources to the ARM64 job.
rm -rf -- "$out/usbip"
cp -a "$src/tools/usb/usbip" "$out/"
cp "$src/COPYING" "$out/"
cp -a "$src/LICENSES" "$out/"
"${CROSS_COMPILE:-}gcc" --version > "$out/compiler"
sha256sum configs/kernel.conf dts/v13.dtsi scripts/kernel.sh configs/required manifests/patches.sha256 > "$out/inputs.sha256"
(cd "$out" && find . -type f ! -name files.sha256 -print0 | sort -z | xargs -0 sha256sum >../kernel.sha256)
mv output/kernel.sha256 "$out/files.sha256"
tar -cf output/kernel.tar -C output kernel
