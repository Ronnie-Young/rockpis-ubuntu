"""Compact TF layout guards. All devices and kernel transitions here are simulated."""
from importlib.machinery import SourceFileLoader
import importlib.util
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import uuid
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import root_space

loader = SourceFileLoader('grow', str(ROOT / 'rootfs/grow'))
g = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(g)
IDS = dict(line.split('=', 1) for line in (ROOT/'configs/ids').read_text().splitlines())
SECTORS = 2000000


def fixture(done=False, extra=False, wrong=False):
    sectors = SECTORS if done else 512 * 2048 + 33
    start, limit = g.bounds(SECTORS, 256)
    entries = bytearray(16384)

    def part(i, kind, ident, first, last, flag, name):
        struct.pack_into('<16s16sQQQ72s', entries, i, uuid.UUID(kind).bytes_le,
                         uuid.UUID(ident).bytes_le, first, last, flag, name.encode('utf-16le'))

    part(0, g.ROOT_TYPE, IDS['ROOT_PART'], g.START, start - 1 if done else sectors - 34, 4, 'rootfs')
    if done:
        part(128, g.SWAP_TYPE, IDS['SWAP_PART'], start + int(wrong), limit - 1, 0, 'swap')
    if extra:
        entries[256] = 1
    data = {}
    for now, other, pos in [(1, sectors - 1, 2), (sectors - 1, 1, sectors - 33)]:
        h = bytearray(512)
        struct.pack_into('<8s4I4Q16sQIII', h, 0, b'EFI PART', 65536, 92, 0, 0, now, other,
                         34, sectors-34, uuid.UUID(IDS['DISK_GUID']).bytes_le, pos, 128, 128, zlib.crc32(entries))
        struct.pack_into('<I', h, 16, zlib.crc32(h[:92]))
        data[now*512] = h
        data[pos*512] = entries.copy()
    return data


class RootSpace(unittest.TestCase):
    @staticmethod
    def superblock(blocks, reserved, free):
        sb = bytearray(1024)
        struct.pack_into('<III', sb, 4, blocks, reserved, free)
        struct.pack_into('<II', sb, 24, 2, 2)
        struct.pack_into('<H', sb, 56, 0xef53)
        struct.pack_into('<II', sb, 96, 0x242, 0x46b)
        return sb

    def test_run_20_cannot_create_growth_record_or_ssh_keys(self):
        # From the ext4 superblock in the failed 473 MiB image.
        sb = self.superblock(121088, 1210, 418)
        target, stats = root_space.measure(sb, 473 << 20)
        self.assertEqual(stats['kernel_reserved_bytes'], 2421 * 4096)
        self.assertEqual(stats['first_boot_available_bytes'], 0)
        self.assertGreater(target, 473)
        with self.assertRaisesRegex(ValueError, 'Insufficient writable space'):
            root_space.verify(sb, 473 << 20)

    def test_usable_space_after_both_reserves_and_mib_rounding(self):
        for blocks, reserve in [(126720, 2534), (262144, 4096)]:
            size = blocks * 4096
            r = blocks // 100
            minimum = r + reserve + 2048
            for extra in (0, 255):
                stats = root_space.verify(self.superblock(blocks, r, minimum + extra), size)
                self.assertEqual(stats['first_boot_available_bytes'], (2048 + extra) * 4096)
            for extra in (-1, 256):
                with self.assertRaises(ValueError):
                    root_space.verify(self.superblock(blocks, r, minimum + extra), size)

    def test_reject_unsupported_geometry(self):
        sb = self.superblock(121088, 1210, 7000)
        with self.assertRaises(ValueError):
            root_space.measure(sb, 474 << 20)
        struct.pack_into('<I', sb, 28, 3)
        with self.assertRaises(ValueError):
            root_space.measure(sb, 473 << 20)


class Storage(unittest.TestCase):
    def probe(self, data, sectors=SECTORS, ids=IDS, size=256):
        return g.read_gpt(lambda off, n: bytes(data[off][:n]), sectors, ids, size)

    def test_sizes_and_boundaries(self):
        self.assertEqual(self.probe(fixture()), (496 * 2048, False))
        start, _ = g.bounds(SECTORS, 256)
        self.assertEqual(self.probe(fixture(done=True)), (start - g.START, True))
        for size in [0, -1, 127, 2048]:
            with self.assertRaises(ValueError):
                self.probe(fixture(), size=size)
        # A card one sector short must not silently steal space from the root.
        minimum = (512+256)*2048 + 33
        self.assertFalse(self.probe(fixture(), sectors=minimum)[1])
        with self.assertRaisesRegex(ValueError, 'Insufficient'):
            self.probe(fixture(), sectors=minimum-1)

    def test_reject_damage_and_foreign_partitions(self):
        for offset in (512, 1024, (SECTORS-1)*512, (SECTORS-33)*512):
            data = fixture(done=True)
            data[offset][17] ^= 1
            with self.assertRaises(ValueError):
                self.probe(data)
        with self.assertRaises(ValueError):
            self.probe(fixture(extra=True))
        with self.assertRaises(ValueError):
            self.probe(fixture(done=True, wrong=True))
        for name in ('DISK_GUID','ROOT_PART','SWAP_PART'):
            with self.assertRaises(ValueError):
                self.probe(fixture(done=True), ids=dict(IDS, **{name: str(uuid.uuid4())}))

    def test_never_reinitialize_unrecognized_storage(self):
        valid = 'TYPE=swap\nLABEL=rockpis-swap\nUUID=' + IDS['SWAP_UUID']
        for code, output, expected in [(0, valid, True), (2, '', False), (0, 'TYPE=ext4', None),
                                       (0, valid+'1', None), (8, '', None), (0, 'PART_ENTRY_UUID=other', None),
                                       (0, 'PTTYPE=gpt', None)]:
            with patch.object(subprocess, 'run', return_value=subprocess.CompletedProcess([], code, output)) as run:
                if expected is None:
                    with self.assertRaises(ValueError):
                        g.signature('fixture', IDS)
                else:
                    self.assertEqual(g.signature('fixture', IDS), expected)
                self.assertEqual(run.call_args.args[0][0], 'blkid')

    def test_already_partitioned_requires_matching_pending_record(self):
        with tempfile.TemporaryDirectory() as t:
            state = Path(t)
            info = IDS, 256, SECTORS, state/'disk', state/'p1', True
            with patch.object(g, 'STATE', state), patch.object(sys, 'argv', ['grow']), \
                    patch.object(os, 'geteuid', return_value=0), patch.object(g, 'inspect', return_value=info), \
                    patch.object(subprocess, 'run') as run:
                for marker in [None, 'wrong']:
                    if marker:
                        (state/'grow-pending').write_text(marker)
                    with self.assertRaisesRegex(ValueError, 'pending'):
                        g.main()
                run.assert_not_called()
                plan = f"{IDS['DISK_GUID']} {IDS['ROOT_PART']} {IDS['SWAP_PART']} {SECTORS} 256"
                (state/'grow-pending').write_text(plan)
                with patch.object(g, 'swap_node', return_value=state/'p2'), \
                        patch.object(g, 'node_device', return_value=state/'p1'), \
                        patch.object(g, 'signature', return_value=True):
                    g.main()
                    g.main()
                    self.assertEqual(g.managed_swap(), state/'p2')
                self.assertEqual((state/'grown').read_text(), plan)
                self.assertEqual([c.args[0][0] for c in run.call_args_list], ['resize2fs','sync'])


if __name__ == '__main__':
    unittest.main()
