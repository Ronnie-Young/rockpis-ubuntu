#!/usr/bin/env python3
"""GW2 configuration and audit manifests can be reviewed without a build."""
import csv
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]


def config_lines(relative):
    return [line.rstrip() for line in (ROOT / relative).read_text().splitlines()
            if line.startswith('CONFIG_') or line.startswith('# CONFIG_')]


class GW2Manifest(unittest.TestCase):
    def test_expansion_required_matches_positive_lines(self):
        lines = config_lines('configs/expansion.config')
        positive = [line[len('CONFIG_'):] for line in lines if line.startswith('CONFIG_')]
        required = [line.strip() for line in (ROOT / 'configs/expansion.required').read_text().splitlines()
                    if line.strip() and not line.startswith('#')]
        self.assertTrue(positive)
        self.assertEqual(required, positive)

    def test_config_fragments_are_well_formed(self):
        for relative in ('configs/gateway.config', 'configs/expansion.config'):
            seen = set()
            for line in config_lines(relative):
                if line.startswith('# CONFIG_'):
                    match = re.fullmatch(r'# (CONFIG_[A-Za-z0-9_]+) is not set', line)
                else:
                    match = re.fullmatch(r'(CONFIG_[A-Za-z0-9_]+)=("[^"]*"|[ymn]|-?[0-9]+|[A-Za-z0-9_.+-]+)', line)
                self.assertIsNotNone(match, f'{relative}: malformed line {line!r}')
                symbol = match.group(1)
                self.assertNotIn(symbol, seen, f'{relative}: duplicate {symbol}')
                seen.add(symbol)

    def test_gw2_names_and_forbidden_options(self):
        self.assertIn('CONFIG_LOCALVERSION="-rockpis-v13-gw2"',
                      (ROOT / 'configs/gateway.config').read_text().splitlines())
        ids = dict(line.split('=', 1) for line in (ROOT / 'configs/ids').read_text().splitlines())
        self.assertEqual(ids['IMAGE'], 'rockpis-v13-ubuntu-26.04.1-arm64-minimal')
        fragment = '\n'.join(config_lines('configs/expansion.config'))
        for forbidden in ('CONFIG_IP_NF_IPTABLES=y', 'CONFIG_IP6_NF_IPTABLES=y',
                          'CONFIG_NETFILTER_XTABLES_LEGACY=y', 'CONFIG_NF_FLOW_TABLE=y',
                          'CONFIG_CIFS_ALLOW_INSECURE_LEGACY=y', 'CONFIG_USB_CONFIGFS_F_UVC=y'):
            self.assertNotIn(forbidden, fragment)
        self.assertIn('CONFIG_EXFAT_FS=m', fragment)
        self.assertIn('CONFIG_WIREGUARD=m', fragment)
        self.assertIn('CONFIG_ZSWAP=y', fragment.splitlines())
        self.assertIn('# CONFIG_ZSWAP_DEFAULT_ON is not set', fragment.splitlines())
        self.assertIn('CONFIG_ZSWAP_COMPRESSOR_DEFAULT_LZ4=y', fragment.splitlines())
        self.assertIn('CONFIG_INPUT_EVDEV=y', fragment.splitlines())
        for flag in ('PERF_EVENTS', 'ARM_PMU', 'HW_PERF_EVENTS', 'ARM_PMUV3'):
            self.assertIn(f'CONFIG_{flag}=y', fragment.splitlines())

    def test_usb_nics_are_not_auto_connected(self):
        self.assertIn('interface-name=end0', (ROOT / 'rootfs/ethernet.nmconnection').read_text())
        network_manager = (ROOT / 'rootfs/configure').read_text()
        self.assertIn('no-auto-default=*', network_manager)

    def test_workflow_contract_for_manual_gw2_release(self):
        workflow = (ROOT / '.github/workflows/build.yml').read_text()
        self.assertIn('workflow_dispatch:', workflow)
        for forbidden in ('\n  push:', '\n  pull_request:', '\n  schedule:'):
            self.assertNotIn(forbidden, workflow)
        self.assertIn("default: ''", workflow)
        self.assertIn("if: inputs.release_tag != ''", workflow)
        self.assertIn('archive: false', workflow)
        self.assertIn('name: minimal-verification', workflow)
        self.assertIn('rockpis-v13-ubuntu-26.04.1-arm64-minimal.img.xz', workflow)
        self.assertIn('prefix=arm64-cross-gw2-v1', workflow)
        self.assertIn('prefix="arm64-fresh-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"', workflow)
        self.assertIn('key: ${{ needs.kernel.outputs.key }}', workflow)
        self.assertIn('REUSE: ${{ inputs.reuse_kernel }}', workflow)
        self.assertIn('if: inputs.reuse_kernel', workflow)
        self.assertIn('arm64-cross-gw2-diag-v1-', workflow)
        self.assertIn('options: [image, kernel, image+diagnostic, kernel+diagnostic]', workflow)
        self.assertIn('default: image', workflow)
        self.assertIn("default: '256'", workflow)
        self.assertIn("options: ['64', '128', '256', '512', '1024']", workflow)
        self.assertIn('SWAP_MIB="$SWAP_MIB"', workflow)
        self.assertIn('minimum_card_mib', workflow)
        self.assertNotIn('inputs.kernel_only', workflow)
        self.assertNotIn('inputs.diagnostic_kernel', workflow)
        self.assertIn('kernel-diag:', workflow)
        self.assertIn("if: inputs.target == 'image+diagnostic' || inputs.target == 'kernel+diagnostic'", workflow)
        self.assertIn("if: inputs.target == 'image' || inputs.target == 'image+diagnostic'", workflow)
        self.assertIn("if: inputs.target == 'kernel' || inputs.target == 'kernel+diagnostic' || failure()", workflow)
        self.assertIn("if: github.ref == 'refs/heads/main' && (inputs.target == 'image' || "
                      "inputs.target == 'image+diagnostic') && inputs.release_tag != ''", workflow)
        self.assertIn('python3 -B tests/test_memory.py', workflow)
        self.assertIn('python3 -B tests/test_login_info.py', workflow)
        self.assertIn('python3 -B tests/test_storage.py', workflow)
        image, release = workflow.split('\n  release:\n', 1)
        self.assertEqual(image.split('\n  image:\n', 1)[1].count('archive: false'), 1)
        self.assertIn('path: output/rockpis-v13-ubuntu-26.04.1-arm64-minimal.img.xz', image)
        self.assertIn('(.workflow_run.id | tostring) == $run and .workflow_run.head_sha == $sha', release)
        self.assertIn('xz -t "$FILE"', release)
        self.assertIn('--notes-file notes.md "$FILE"\n', release)
        self.assertIn('(.assets | length) == 1', release)
        self.assertIn('.assets[0].name == $file and .assets[0].digest == $digest', release)
        self.assertIn('test ! -s output/kernel/gw1-config-rebuilt.semantic.diff', workflow)
        self.assertEqual(workflow.count('contents: write'), 1)
        self.assertIn('permissions:\n  contents: read', workflow)

        self.assertIn('tests/manual-lan.sh', workflow)
        self.assertLess(workflow.index('./build.sh assemble'), workflow.index('sudo unshare --net --mount'))

    def test_general_purpose_image(self):
        for path in ('scripts/rootfs.sh', 'rootfs/configure', 'rootfs/packages', 'gateway/install'):
            body = (ROOT / path).read_text().lower()
            for item in ('v2ray', 'installer_debian_arm64', 'btop', 'guard.nft'):
                self.assertNotIn(item, body)

    def test_fixed_gw1_baseline(self):
        import hashlib
        line = (ROOT / 'manifests/gw1-config.sha256').read_text().strip()
        digest, name = line.split(None, 1)
        self.assertEqual(name, 'configs/gw1.config')
        self.assertEqual(hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), digest)
        self.assertIn('CONFIG_LOCALVERSION="-rockpis-v13-gw1"',
                      (ROOT / 'configs/gw1.config').read_text().splitlines())

    def test_module_list(self):
        modules = [line.strip() for line in
                   (ROOT / 'configs/expansion.modules').read_text().splitlines() if line.strip()]
        self.assertGreater(len(modules), 200)
        self.assertEqual(len(modules), len(set(modules)))
        for name in modules:
            self.assertRegex(name, r'^[A-Za-z0-9_.-]+$')
            self.assertFalse(name.endswith('.ko'))
        for required in ('exfat', 'ntfs3', 'wireguard', 'r8152', 'asix', 'uvcvideo',
                         'rtc-pcf8563', 'ssd130x', 'sch_cake', 'can-raw', 'vcan'):
            self.assertIn(required, modules)

    def test_driver_review_rows_close(self):
        with (ROOT / 'docs/module-review.csv').open(newline='') as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), 776)
        allowed = {'保留', '已内建', '已模块化', '本轮新增', '改名或合并', '移除且无替代',
                   '不适配', '明确暂缓', '证据不足'}
        for index, row in enumerate(rows, 2):
            for column in ('decision', 'gw2_symbols', 'gw2_driver_or_module', 'test_id', 'reason'):
                self.assertTrue(row.get(column, '').strip(), f'row {index}: empty {column}')
            self.assertIn(row['decision'], allowed, f'row {index}: unknown decision')

    def test_package_review_rows_close(self):
        with (ROOT / 'docs/package-review.csv').open(newline='') as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), 104)
        for index, row in enumerate(rows, 2):
            self.assertTrue(row.get('decision', '').strip(), f'row {index}: empty decision')
            self.assertTrue(row.get('reason', '').strip(), f'row {index}: empty reason')


if __name__ == '__main__':
    unittest.main()
