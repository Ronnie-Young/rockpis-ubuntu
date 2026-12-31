#!/usr/bin/env bash
# Measure the populated ext4, including its journal, inode tables and block rounding.
set -euo pipefail
export LC_ALL=C
source configs/ids
tree=work/root
root=work/root.ext4
[[ -d $tree && ! -L $tree && ! -L $root && ( ! -e $root || -f $root ) ]]
bytes=$(du --apparent-size --block-size=1 -s "$tree" | cut -f1)
nodes=$(find "$tree" -printf . | wc -c)
# Only the temporary sparse workspace uses this estimate.
mib=$(( (bytes + bytes/4 + nodes*8192 + 1048575)/1048576 + 64 ))
for pass in {1..8}; do
    truncate -s 0 "$root"
    truncate -s "${mib}M" "$root"
    # Keep inode density stable across mke2fs size classes. Allow first-boot files.
    inodes=$((mib * 64))
    if (( inodes < nodes + 512 )); then inodes=$((nodes + 512)); fi
    # Legacy-width descriptors for the 2021 loader. Keep extents and journal.
    mkfs.ext4 -q -m 1 -F -L rootfs -U "$ROOT_UUID" -b 4096 -I 256 -N "$inodes" \
        -O '^64bit,^metadata_csum_seed,^orphan_file' \
        -E lazy_itable_init=0,lazy_journal_init=0 -d "$tree" "$root"
    header=$(dumpe2fs -h "$root" 2>/dev/null)
    blocks=$(awk '/^Block count:/ {print $3}' <<<"$header")
    free=$(awk '/^Free blocks:/ {print $3}' <<<"$header")
    [[ $blocks =~ ^[1-9][0-9]*$ && $free =~ ^[0-9]+$ ]]
    (( blocks <= mib * 256 && blocks > free ))
    used=$((blocks-free))
    # Root needs space for machine-id and the durable grow-pending marker before resizing.
    # Repacking also shrinks the metadata. resize2fs -M alone can retain entire free groups.
    target=$(( (used+255)/256 + 1 ))
    printf 'ext4 pass %d: %d allocated blocks, %d free, target %d MiB\n' "$pass" "$used" "$free" "$target"
    if (( target == mib && free >= 256 )); then
        [[ $(stat -c %s "$root") == $((mib*1048576)) ]]
        e2fsck -fn "$root"
        printf 'Root tree %s bytes, packed root %s MiB\n' "$bytes" "$mib"
        exit 0
    fi
    # A last group too small for its own metadata can be omitted by mke2fs.
    if (( target == mib )); then target=$((target+1)); fi
    mib=$target
done
echo 'ext4 packing did not converge, refusing to ship a padded or full filesystem' >&2
exit 1
