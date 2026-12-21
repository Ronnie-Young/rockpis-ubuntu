#!/usr/bin/env bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
tools=(build-essential autoconf automake libtool pkg-config libudev-dev python3 curl ca-certificates xz-utils gzip bison flex bc libssl-dev libelf-dev kmod
       device-tree-compiler u-boot-tools gdisk mtools dosfstools e2fsprogs util-linux fdisk
       initramfs-tools-core cpio zstd file openssh-client cloud-guest-utils)
if [[ $(uname -m) == x86_64 ]]; then
    tools+=(gcc-aarch64-linux-gnu libc6-dev-arm64-cross qemu-user-static binfmt-support)
fi
apt-get update -q
apt-get install -y --no-install-recommends "${tools[@]}"
mkdir -p output/reports
dpkg-query -W -f='${Package}\t${Version}\n' "${tools[@]}" >output/reports/builder.tsv
