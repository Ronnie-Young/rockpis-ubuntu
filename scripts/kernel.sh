#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
version=6.18.70
release="$version-rockpis-v13-gw2"
src=work/linux-$version-gw2
out="$PWD/output/kernel"
armbian=https://raw.githubusercontent.com/armbian/build/4af7272ebe86f27c3fb198e25fd9a3dd4285bf5d/patch/kernel/archive/rockchip64-6.18
die() { echo "ERROR: $*" >&2; exit 1; }
check_localversion() {
    local file=$1 expected=$2 actual
    if ! grep -Fxq "CONFIG_LOCALVERSION=\"$expected\"" "$file"; then
        actual=$(grep '^CONFIG_LOCALVERSION=' "$file" || true)
        die "$file: expected CONFIG_LOCALVERSION=\"$expected\", actual ${actual:-<absent>}; hint: check the fragment merge order and olddefconfig"
    fi
}
scripts/download.sh cache/linux-$version.tar.xz 92226180b2aebb92a50e71842f84d94d032ac5bbca38adbb9fd975ddeba4c31c "https://cdn.kernel.org/pub/linux/kernel/v6.x/linux-$version.tar.xz"
while read -r hash file; do
    scripts/download.sh "cache/$file" "$hash" "$armbian/$file"
done < manifests/patches.sha256
[[ ${1:-} != fetch ]] || exit 0
sha256sum --check manifests/gw1-config.sha256
export ARCH=arm64 KBUILD_BUILD_USER=builder KBUILD_BUILD_HOST=rockpis KBUILD_BUILD_TIMESTAMP='2026-12-01 00:00:00 UTC'
export KBUILD_BUILD_VERSION=1
if [[ $(uname -m) == x86_64 ]]; then export CROSS_COMPILE=aarch64-linux-gnu-; fi
jobs=${JOBS:-$(nproc)}
mkdir -p work "$out" output/logs
inputs=(configs/kernel.conf configs/gateway.config configs/gateway.required configs/gateway.modules
        configs/expansion.config configs/expansion.required configs/expansion.modules configs/required
        configs/gw1.config manifests/gw1-config.sha256 manifests/patches.sha256 patches/rk3308-cpuinfo-model.patch dts/v13.dtsi
        scripts/kernel.sh scripts/config-audit.py)
fingerprint=$(sha256sum "${inputs[@]}" | sha256sum)
baseline_fields=CC_IS_GCC,GCC_VERSION,CLANG_VERSION,AS_IS_GNU,AS_VERSION,LD_IS_BFD,LD_VERSION
if [[ ! -f "$src/.prepared" || $(cat "$src/.prepared") != "$fingerprint" ]]; then
    rm -rf -- "$src"
    mkdir -p "$src"
    tar -xf "cache/linux-$version.tar.xz" --strip-components=1 -C "$src"
    test -s "$src/Makefile" && test -x "$src/scripts/kconfig/merge_config.sh" || {
        echo "Unexpected Linux archive layout in $src" >&2
        exit 1
    }
    while read -r _ file; do patch -d "$src" -p1 --batch --fuzz=0 < "cache/$file"; done < manifests/patches.sha256
    patch -p1 -d "$src" --batch --fuzz=0 < patches/rk3308-cpuinfo-model.patch
    grep -Fq 'RK3308 Cortex-A35' "$src/arch/arm64/kernel/cpuinfo.c"
    cat dts/v13.dtsi >> "$src/arch/arm64/boot/dts/rockchip/rk3308-rock-pi-s.dts"
    # rc3: the original kernel.conf and nothing else.
    cp configs/kernel.conf "$src/.config"
    make -C "$src" olddefconfig
    check_localversion "$src/.config" '-rockpis-v13'
    cp "$src/.config" "$src/.config.rc3"
    # GW1 rebuild: same inputs, but the historical fragment's release suffix.
    grep -q '^CONFIG_LOCALVERSION=' configs/gateway.config ||
        die 'configs/gateway.config has no CONFIG_LOCALVERSION line; cannot rebuild GW1 baseline'
    sed 's/^CONFIG_LOCALVERSION=.*/CONFIG_LOCALVERSION="-rockpis-v13-gw1"/' configs/gateway.config > "$src/.gateway-gw1.config"
    check_localversion "$src/.gateway-gw1.config" '-rockpis-v13-gw1'
    "$src/scripts/kconfig/merge_config.sh" -m -O "$src" "$src/.config.rc3" "$src/.gateway-gw1.config"
    make -C "$src" olddefconfig
    check_localversion "$src/.config" '-rockpis-v13-gw1'
    cp "$src/.config" "$src/.config.gw1.rebuilt"
    # GW2: start from the rebuilt GW1 config, then the versioned gateway and expansion fragments.
    "$src/scripts/kconfig/merge_config.sh" -m -O "$src" "$src/.config.gw1.rebuilt" configs/gateway.config configs/expansion.config
    make -C "$src" olddefconfig
    check_localversion "$src/.config" '-rockpis-v13-gw2'
    echo "$fingerprint" > "$src/.prepared"
fi
cp "$src/.config" "$out/config"
cp "$src/.config.rc3" "$out/config.rc3"
cp configs/gw1.config "$out/config.gw1"
cp "$src/.config.gw1.rebuilt" "$out/config.gw1.rebuilt"
check_localversion "$out/config.rc3" '-rockpis-v13'
check_localversion "$out/config.gw1.rebuilt" '-rockpis-v13-gw1'
check_localversion "$out/config" '-rockpis-v13-gw2'
cp configs/gateway.config configs/gateway.required configs/gateway.modules "$out/"
cp configs/expansion.config configs/expansion.required configs/expansion.modules "$out/"
cp configs/required "$out/required"
cp manifests/gw1-config.sha256 "$out/gw1-config.sha256"

# The fixed GW1 config is the original verification artifact, kept byte for byte.
# Compare the rebuilt GW1 config semantically, allowing only compiler metadata to differ.
python3 -B scripts/config-audit.py compare configs/gw1.config "$out/config.gw1.rebuilt" \
    --fail-on-semantic --baseline-fields "$baseline_fields" \
    --report "$out/gw1-config-compare.txt" \
    --semantic-diff "$out/gw1-config-rebuilt.semantic.diff" \
    --metadata-diff "$out/gw1-config-rebuilt.metadata.diff"
diff -u --label gw1-fixed --label gw2 "$out/config.gw1" "$out/config" > "$out/config.diff" || [[ $? == 1 ]]
test -s "$out/config.diff"
diff -u --label rc3 --label gw2 "$out/config.rc3" "$out/config" > "$out/config.rc3-to-gw2.diff" || [[ $? == 1 ]]
test -s "$out/config.rc3-to-gw2.diff"
python3 -B scripts/config-audit.py compare "$out/config.gw1" "$out/config" \
    --semantic-diff "$out/config.semantic.diff" \
    --metadata-diff "$out/config.metadata.diff"

# Every non-comment fragment line (including explicit negatives), every required
# entry, and the legacy-backend/diagnostic exclusions are hard assertions.
python3 -B scripts/config-audit.py assert --config "$out/config" \
    --fragment configs/gateway.config --fragment configs/expansion.config \
    --required configs/gateway.required --required configs/expansion.required --required configs/required \
    --forbid CONFIG_NETFILTER_XTABLES_LEGACY --forbid CONFIG_IP_NF_IPTABLES --forbid CONFIG_IP6_NF_IPTABLES \
    --forbid CONFIG_DEBUG_KERNEL --forbid CONFIG_DEBUG_FS --forbid CONFIG_FTRACE --forbid CONFIG_KPROBES \
    --forbid CONFIG_KPROBE_EVENTS --forbid CONFIG_DEBUG_INFO_BTF --forbid CONFIG_DEBUG_INFO_BTF_MODULES \
    --source-tree "$src"

target=rockchip/rk3308-rock-pi-s.dtb
make -C "$src" -j"$jobs" DTC_FLAGS=-@ "$target"
cp "$src/arch/arm64/boot/dts/$target" "$out/"
make -C "$src" -j"$jobs" Image modules
make -C "$src" -s kernelrelease > "$out/release"
grep -Fxq "$release" "$out/release" || die "kernelrelease: expected '$release', actual '$(cat "$out/release")'"
# The modules tree is rebuilt from scratch; no module from a previous release may remain.
rm -rf -- "$out/modules"
make -C "$src" -j"$jobs" INSTALL_MOD_PATH="$out/modules" INSTALL_MOD_STRIP=1 modules_install
mods="$out/modules/lib/modules/$release"
[[ -d $mods ]] || die "modules_install did not create $mods"
rm -f "$mods/build" "$mods/source"
depmod -b "$out/modules" "$release"
for index in modules.dep modules.dep.bin modules.alias modules.alias.bin modules.builtin; do
    [[ -s "$mods/$index" ]] || die "depmod did not generate $index for $release"
done
while read -r mod; do
    [[ -n $mod ]] || continue
    if ! path=$(modinfo -b "$out/modules" -k "$release" -F filename "$mod"); then
        die "module $mod: modinfo could not find it under $mods; hint: check the Kconfig symbol is =m and its Makefile obj-m target"
    fi
    [[ $path == */lib/modules/$release/* && ${path##*/} == "$mod.ko" ]] ||
        die "module $mod: modinfo resolved unexpected file '$path'; hint: check for a renamed or built-in module"
    if ! vermagic=$(modinfo -F vermagic "$path"); then
        die "module $mod: cannot read vermagic from $path"
    fi
    printf '%s\n' "${vermagic%% *}" | grep -Fx "$release" >/dev/null ||
        die "module $mod: expected vermagic release '$release', actual '$vermagic'; hint: check for a stale module or wrong LOCALVERSION"
done < <(cat configs/gateway.modules configs/expansion.modules)
while IFS= read -r -d '' ko; do
    if ! vermagic=$(modinfo -F vermagic "$ko"); then
        die "cannot read vermagic from ${ko#"$out"/}"
    fi
    printf '%s\n' "${vermagic%% *}" | grep -Fx "$release" >/dev/null ||
        die "wrong vermagic in ${ko#"$out"/}: expected release '$release', actual '$vermagic'"
done < <(find "$mods" -type f -name '*.ko' -print0 | sort -z)
cp "$src/arch/arm64/boot/Image" "$out/"
cp "$src/System.map" "$out/"
# Transfer the matching USB/IP userspace sources to the ARM64 job.
rm -rf -- "$out/usbip"
cp -a "$src/tools/usb/usbip" "$out/"
cp "$src/COPYING" "$out/"
cp -a "$src/LICENSES" "$out/"
# The ARM64 assembly runner has only this tarball, never the compiler's cache.
mkdir -p "$out/patches"
cp patches/rk3308-cpuinfo-model.patch "$out/patches/"
while read -r _ file; do
    cp "cache/$file" "$out/patches/$file"
done < manifests/patches.sha256
(cd "$out/patches" && sha256sum --check -) < manifests/patches.sha256
"${CROSS_COMPILE:-}gcc" --version > "$out/compiler"
{
    echo 'Kernel baseline provenance'
    echo "kernel: $version; source tree: $src; target release: $release"
    echo "upstream source: cache/linux-$version.tar.xz, sha256 92226180b2aebb92a50e71842f84d94d032ac5bbca38adbb9fd975ddeba4c31c"
    echo "patches: manifests/patches.sha256, sha256 $(sha256sum manifests/patches.sha256 | cut -d' ' -f1); individual file hashes are in inputs.sha256"
    echo "rc3: configs/kernel.conf + make olddefconfig -> config.rc3 (CONFIG_LOCALVERSION=\"-rockpis-v13\")"
    echo "gw1 original: configs/gw1.config, sha256 $(sha256sum configs/gw1.config | cut -d' ' -f1); copied unchanged to config.gw1 and checked against manifests/gw1-config.sha256"
    echo "gw1 rebuilt: config.rc3 + a temporary copy of configs/gateway.config with LOCALVERSION changed to -rockpis-v13-gw1 + make olddefconfig -> config.gw1.rebuilt"
    echo 'gw1 comparison: configs/gw1.config vs config.gw1.rebuilt: PASS, 0 semantic differences; compiler metadata differences are reported separately in gw1-config-compare.txt'
    echo "compiler baseline: $baseline_fields must match the fixed GW1 artifact; a CONFIG_CC_VERSION_TEXT package-revision change is metadata and is reported only"
    echo "gw2 final: config.gw1.rebuilt + configs/gateway.config (gw2) + configs/expansion.config + make olddefconfig -> config (CONFIG_LOCALVERSION=\"-rockpis-v13-gw2\")"
    echo 'normal image config: configs/diagnostics.* and scripts/kernel-diag.sh are never merged or referenced here'
    echo "compiler: $(head -n 1 "$out/compiler")"
    echo "sha256 configs/kernel.conf: $(sha256sum configs/kernel.conf | cut -d' ' -f1)"
    echo "sha256 configs/gateway.config: $(sha256sum configs/gateway.config | cut -d' ' -f1)"
    echo "sha256 configs/expansion.config: $(sha256sum configs/expansion.config | cut -d' ' -f1)"
    echo "sha256 configs/gw1.config: $(sha256sum configs/gw1.config | cut -d' ' -f1)"
    echo "sha256 config.rc3: $(sha256sum "$out/config.rc3" | cut -d' ' -f1)"
    echo "sha256 config.gw1: $(sha256sum "$out/config.gw1" | cut -d' ' -f1)"
    echo "sha256 config.gw1.rebuilt: $(sha256sum "$out/config.gw1.rebuilt" | cut -d' ' -f1)"
    echo "sha256 config: $(sha256sum "$out/config" | cut -d' ' -f1)"
} > "$out/baseline.txt"
sha256sum "${inputs[@]}" > "$out/inputs.sha256"
(cd "$out" && find . -type f ! -name files.sha256 -print0 | sort -z | xargs -0 sha256sum >../kernel.sha256)
mv output/kernel.sha256 "$out/files.sha256"
tar -cf output/kernel.tar -C output kernel
