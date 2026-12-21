#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
[[ $(uname -s) == Linux ]] || { echo '请在 GitHub Actions 或隔离 Linux 中执行。' >&2; exit 2; }
[[ ! -L output && ! -L work && ! -L cache ]] || exit 2
mkdir -p output/{logs,reports} work cache
stage=${1:-all}
[[ $stage =~ ^[a-z-]+$ ]] || exit 2
exec > >(tee -a "output/logs/$stage.log") 2>&1
run_target() {
    echo "=== $(date -u +%FT%TZ) $1 ==="
    case "$1" in
        prepare) scripts/prepare.sh ;;
        fetch) python3 scripts/stock.py fetch; scripts/kernel.sh fetch; scripts/rootfs.sh fetch ;;
        analyze-stock|bootloader) scripts/analyze-stock.sh ;;
        kernel|leds|image|verify) "scripts/$1.sh" ;;
        rootfs) unshare --mount --propagation private scripts/rootfs.sh ;;
        assemble|all)
            [[ $EUID = 0 ]] || { echo 'Run in a disposable Linux environment as root.' >&2; exit 2; }
            if [[ $1 = all ]]; then run_target prepare; run_target kernel; fi
            for component in bootloader leds rootfs image verify; do run_target "$component"; done
            ;;
        *) echo 'prepare | fetch | analyze-stock | bootloader | kernel | leds | rootfs | image | verify | all' >&2; exit 2 ;;
    esac
}
run_target "$stage"
