#!/usr/bin/env python3
"""Offline tests for scripts/config-audit.py.  No kernel build or Kconfiglib."""
from contextlib import redirect_stderr, redirect_stdout
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('config_audit', ROOT/'scripts/config-audit.py')
ca = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ca)


def run(*args):
    stdout, stderr = io.StringIO(), io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        code = ca.main([str(arg) for arg in args])
    return code, stdout.getvalue(), stderr.getvalue()


class ConfigAudit(unittest.TestCase):
    def test_parse_and_render(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root/'config'
            config.write_text(
                '# comment\n\nCONFIG_A=y\n# CONFIG_B is not set\n'
                'CONFIG_C="value with spaces"\nCONFIG_D=130300\n')
            parsed = ca.parse_config(config)
            self.assertEqual(parsed, {'CONFIG_A': 'y', 'CONFIG_B': 'n',
                                      'CONFIG_C': '"value with spaces"',
                                      'CONFIG_D': '130300'})
            self.assertEqual(ca.render('CONFIG_B', 'n'), '# CONFIG_B is not set')
            self.assertEqual(ca.value_text('CONFIG_MISSING', None), '<absent>')
            config.write_text('CONFIG_A=y\nCONFIG_A=m\n')
            with self.assertRaises(ca.ConfigError):
                ca.parse_config(config)
            config.write_text('CONFIG_A is y\n')
            with self.assertRaises(ca.ConfigError):
                ca.parse_config(config)

    def test_classification_keeps_build_options_semantic(self):
        for name in ['CONFIG_CC_VERSION_TEXT', 'CONFIG_CC_IS_GCC', 'CONFIG_GCC_VERSION',
                     'CONFIG_CC_HAS_ASM_INLINE', 'CONFIG_AS_VERSION', 'CONFIG_AS_HAS_MOPS',
                     'CONFIG_LD_VERSION', 'CONFIG_LD_CAN_USE_KEEP_IN_OVERLAY',
                     'CONFIG_RUSTC_HAS_FILE_WITH_NUL', 'CONFIG_PAHOLE_VERSION',
                     'CONFIG_RUST_IS_AVAILABLE', 'CONFIG_CC_IMPLICIT_FALLTHROUGH',
                     'CONFIG_ARM64_AS_HAS_MTE', 'CONFIG_HAVE_KCSAN_COMPILER',
                     'CONFIG_HAVE_CFI_ICALL_NORMALIZE_INTEGERS']:
            self.assertEqual(ca.kind(name), 'metadata', name)
        for name in ['CONFIG_LOCALVERSION', 'CONFIG_EXFAT_FS',
                     'CONFIG_CC_OPTIMIZE_FOR_PERFORMANCE', 'CONFIG_CC_OPTIMIZE_FOR_SIZE',
                     'CONFIG_GCC_PLUGINS', 'CONFIG_RUST_OVERFLOW_CHECKS',
                     'CONFIG_CFI_CLANG', 'CONFIG_DEBUG_INFO_BTF',
                     'CONFIG_DEBUG_INFO_BTF_MODULES', 'CONFIG_LTO_NONE']:
            self.assertEqual(ca.kind(name), 'semantic', name)

    def test_compare_metadata_only_passes_and_writes_split_diff(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            left = root/'left.config'
            right = root/'right.config'
            left.write_text('CONFIG_CC_VERSION_TEXT="gcc rev 2"\nCONFIG_GCC_VERSION=130300\n'
                            'CONFIG_FOO=y\n# CONFIG_BAR is not set\n')
            right.write_text('CONFIG_CC_VERSION_TEXT="gcc rev 9"\nCONFIG_GCC_VERSION=130300\n'
                             'CONFIG_FOO=y\n# CONFIG_BAR is not set\n')
            report, sem, meta = root/'report', root/'semantic.diff', root/'metadata.diff'
            code, out, err = run('compare', left, right,
                                 '--fail-on-semantic', '--baseline-fields', 'GCC_VERSION',
                                 '--report', report, '--semantic-diff', sem,
                                 '--metadata-diff', meta)
            self.assertEqual(code, 0, err)
            self.assertIn('0 semantic, 1 compiler metadata', out)
            self.assertIn('compiler baseline result: PASS', report.read_text())
            self.assertEqual(sem.read_text(), '')
            self.assertIn('CC_VERSION_TEXT', meta.read_text())

    def test_compare_semantic_failure_is_readable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            left, right = root/'left', root/'right'
            left.write_text('CONFIG_FOO=y\nCONFIG_GCC_VERSION=130300\n')
            right.write_text('CONFIG_FOO=m\nCONFIG_GCC_VERSION=130300\n')
            report, sem = root/'report', root/'semantic.diff'
            code, _, err = run('compare', left, right, '--fail-on-semantic',
                               '--report', report, '--semantic-diff', sem)
            self.assertEqual(code, 1)
            self.assertIn('CONFIG_FOO', err)
            self.assertIn('left=CONFIG_FOO=y right=CONFIG_FOO=m', err)
            self.assertIn('CONFIG_FOO', sem.read_text())
            self.assertIn('semantic differences: 1', report.read_text())

    def test_compare_baseline_mismatch_fails_even_without_semantic_diff(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            left, right = root/'left', root/'right'
            left.write_text('CONFIG_GCC_VERSION=130300\nCONFIG_FOO=y\n')
            right.write_text('CONFIG_GCC_VERSION=140000\nCONFIG_FOO=y\n')
            code, _, err = run('compare', left, right,
                               '--baseline-fields', 'CC_IS_GCC,GCC_VERSION')
            self.assertEqual(code, 2)
            self.assertIn('compiler baseline differs', err)
            self.assertIn('CONFIG_GCC_VERSION', err)
            self.assertIn('left=CONFIG_GCC_VERSION=130300', err)

    def test_compare_report_is_deterministic(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            left, right = root/'left', root/'right'
            left.write_text('CONFIG_FOO=y\nCONFIG_CC_VERSION_TEXT="a"\n')
            right.write_text('CONFIG_FOO=m\nCONFIG_CC_VERSION_TEXT="b"\n')
            first, second = root/'one', root/'two'
            for report in (first, second):
                self.assertEqual(run('compare', left, right, '--report', report,
                                     '--quiet')[0], 0)
            self.assertEqual(first.read_bytes(), second.read_bytes())

    def test_compare_treats_omitted_and_explicit_n_alike(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            left, right = root/'left', root/'right'
            left.write_text('CONFIG_FOO=y\n')
            right.write_text('CONFIG_FOO=y\n# CONFIG_HIDDEN_N is not set\n')
            report, sem = root/'report', root/'semantic.diff'
            code, out, err = run('compare', left, right, '--fail-on-semantic',
                                 '--report', report, '--semantic-diff', sem)
            self.assertEqual(code, 0, err)
            self.assertIn('0 semantic', out)
            self.assertIn('semantic differences: none', report.read_text())
            self.assertEqual(sem.read_text(), '')

    def test_assert_fragments_required_and_hints(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tree = root/'linux'
            (tree/'drivers').mkdir(parents=True)
            (tree/'drivers'/'Kconfig').write_text(
                'config EXFAT_FS\n\ttristate "exFAT"\n\tdepends on BLOCK && NLS\n')
            final = root/'config'
            final.write_text('CONFIG_EXFAT_FS=y\n# CONFIG_NEG is not set\n'
                             'CONFIG_REQ=y\nCONFIG_LEGACY=y\nCONFIG_GOOD=y\n')
            fragment = root/'fragment.config'
            fragment.write_text('# comment\nCONFIG_GOOD=y\n# CONFIG_NEG is not set\n'
                                'CONFIG_EXFAT_FS=m\n')
            required = root/'required'
            required.write_text('REQ=y\nWRONG=m\n')
            code, _, err = run('assert', '--config', final, '--fragment', fragment,
                               '--required', required,
                               '--forbid', 'CONFIG_LEGACY', '--source-tree', tree)
            self.assertEqual(code, 1)
            self.assertIn("CONFIG_EXFAT_FS: expected 'CONFIG_EXFAT_FS=m'", err)
            self.assertIn("actual 'CONFIG_EXFAT_FS=y'", err)
            self.assertIn('depends on BLOCK && NLS', err)
            self.assertIn('CONFIG_WRONG', err)
            self.assertIn("expected 'CONFIG_WRONG=m'", err)
            self.assertIn('CONFIG_LEGACY', err)
            self.assertIn('forbidden', err.lower())
            # A passing configuration covers positives, negatives and required entries.
            final.write_text('CONFIG_GOOD=y\n# CONFIG_NEG is not set\n'
                             'CONFIG_EXFAT_FS=m\nCONFIG_REQ=y\n')
            required.write_text('REQ=y\n')
            code, out, err = run('assert', '--config', final, '--fragment', fragment,
                                 '--required', required)
            self.assertEqual(code, 0, err)
            self.assertIn('assert: PASS', out)

    def test_assert_missing_negative_reports_actual_value(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            final = root/'config'
            final.write_text('CONFIG_NEG=y\n')
            fragment = root/'fragment'
            fragment.write_text('# CONFIG_NEG is not set\n')
            code, _, err = run('assert', '--config', final, '--fragment', fragment)
            self.assertEqual(code, 1)
            self.assertIn("CONFIG_NEG: expected '# CONFIG_NEG is not set'", err)
            self.assertIn("actual 'CONFIG_NEG=y'", err)
            self.assertIn('hint:', err)


if __name__ == '__main__':
    unittest.main()
