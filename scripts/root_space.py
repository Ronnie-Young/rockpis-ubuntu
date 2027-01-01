"""Size the 4 KiB ext4 root for writes before the first resize."""
import struct
import sys

BLOCK = 4096
BLOCKS_PER_MIB = 1048576 // BLOCK
FIRST_BOOT = 8 * BLOCKS_PER_MIB


def measure(sb, size):
    blocks, reserved, free = struct.unpack_from('<III', sb, 4)
    block_log, cluster_log = struct.unpack_from('<II', sb, 24)
    incompat, ro_compat = struct.unpack_from('<II', sb, 96)
    if (sb[56:58] != b'\x53\xef' or (block_log, cluster_log) != (2, 2)
            or not incompat & 0x40 or incompat & 0x80 or ro_compat & 0x200
            or not 0 <= free < blocks or reserved >= blocks or blocks * BLOCK != size):
        raise ValueError('Expected 4 KiB ext4 with extents, no bigalloc or 64bit')
    # Linux ext4_set_resv_clusters() withholds these even from ordinary root
    # writes. They are separate from the superblock reserve set by mkfs -m.
    internal = min(blocks // 50, 4096)
    available = free - internal - reserved
    required = blocks - available + FIRST_BOOT
    target = (required + BLOCKS_PER_MIB - 1) // BLOCKS_PER_MIB
    return target, dict(allocated_bytes=(blocks - free) * BLOCK,
                        reserved_bytes=reserved * BLOCK,
                        kernel_reserved_bytes=internal * BLOCK,
                        first_boot_available_bytes=max(0, available) * BLOCK)


def verify(sb, size):
    target, stats = measure(sb, size)
    if stats['first_boot_available_bytes'] < FIRST_BOOT * BLOCK:
        raise ValueError('Insufficient writable space before first-boot growth')
    if size != target * 1048576:
        raise ValueError('Unexpected padding in the packed root')
    return stats


if __name__ == '__main__':
    with open(sys.argv[1], 'rb') as root:
        size = root.seek(0, 2)
        root.seek(1024)
        sb = root.read(1024)
    target, stats = measure(sb, size)
    print(f"ext4 {size // 1048576} MiB, available before growth "
          f"{stats['first_boot_available_bytes'] // 1024} KiB, target {target} MiB", file=sys.stderr)
    print(target)
