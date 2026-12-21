#!/usr/bin/env bash
# Build the exact upstream usbip utilities outside the deployed filesystem.
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD/work/root
src=work/usbip
[[ ! -L work && ! -L $src && -f output/kernel/usbip/configure.ac ]]
rm -rf -- "$src"
cp -a output/kernel/usbip "$src"
cd "$src"
options=(--prefix=/usr --without-tcp-wrappers --disable-shared --enable-static)
ids=$(find "$root/usr/share" -name usb.ids -type f -print -quit)
test -n "$ids"
options+=("--with-usbids-dir=$(dirname "${ids#"$root"}")")
if [[ $(uname -m) == x86_64 ]]; then
    export CC=aarch64-linux-gnu-gcc
    options+=(--host=aarch64-linux-gnu)
    lib=$root/usr/lib/aarch64-linux-gnu
    mkdir cross
    cp /usr/include/libudev.h cross/
    ln -s "$lib/libudev.so.1" cross/libudev.so
    export CPPFLAGS="-I$PWD/cross" LDFLAGS="-L$PWD/cross -Wl,-rpath-link,$lib"
    export ac_cv_func_realloc_0_nonnull=yes
fi
autoreconf -fi
./configure "${options[@]}"
make -j2 AM_CFLAGS='-Wall -Wextra -std=gnu99'
install -m755 src/usbip src/usbipd "$root/usr/sbin/"
install -Dm644 doc/usbip.8 "$root/usr/share/man/man8/usbip.8"
install -Dm644 doc/usbipd.8 "$root/usr/share/man/man8/usbipd.8"
