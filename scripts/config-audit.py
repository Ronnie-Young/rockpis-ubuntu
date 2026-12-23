#!/usr/bin/env python3
"""Deterministic audit helper for Linux Kconfig .config files.

No Kconfiglib or kernel source is needed to parse a .config.  The optional
--source-tree argument is only used to print a Kconfig dependency hint when an
assertion fails.

The helper separates semantic symbols from toolchain metadata:

* TOOLCHAIN_NAMES / TOOLCHAIN_PREFIXES cover compiler, assembler, linker,
  Rust and pahole identity/version probes and the capability/workaround symbols
  derived from those probes.  They are reported separately and never make a
  rebuilt baseline fail its semantic comparison.
* Everything else is semantic.  In particular CC_OPTIMIZE_FOR_*,
  GCC_PLUGINS/GCC_PLUGIN_*, RUST_* feature options, LTO_*, CFI_* and
  DEBUG_INFO*/DEBUG_INFO_BTF* stay semantic because they change the built
  kernel; a diff there must not be hidden as "compiler metadata".

A compare can additionally require selected metadata fields (the C compiler
and binutils identity/version baseline) to match.  A patch-level change in
CONFIG_CC_VERSION_TEXT is only a reported metadata difference.

For bool/tristate symbols an omitted entry and an explicit "is not set" both
mean n, so they compare equal; the strict `assert` command still requires
explicit negative fragment lines to be present verbatim in the final .config.
"""

import argparse
import difflib
import hashlib
import re
import sys
from pathlib import Path

CONFIG_RE = re.compile(r"^(CONFIG_[A-Za-z0-9_]+)=(.*)$")
UNSET_RE = re.compile(r"^# (CONFIG_[A-Za-z0-9_]+) is not set$")
KCONFIG_START_RE = re.compile(r"^\s*(?:menu)?config\s+([A-Za-z0-9_]+)\s*$")

TOOLCHAIN_NAMES = frozenset({
    "CC_VERSION_TEXT",
    "CC_IS_GCC",
    "CC_IS_CLANG",
    "CC_ASM_FLAG_OUTPUT_BROKEN",
    "CC_CAN_LINK",
    "CC_IMPLICIT_FALLTHROUGH",
    "CC_NO_ARRAY_BOUNDS",
    "CC_NO_STRINGOP_OVERFLOW",
    "CC_STRINGOP_OVERFLOW",
    "GCC_VERSION",
    "GCC_ASM_GOTO_OUTPUT_BROKEN",
    "GCC_NO_STRINGOP_OVERFLOW",
    "CLANG_VERSION",
    "AS_IS_GNU",
    "AS_IS_LLVM",
    "AS_VERSION",
    "LD_IS_BFD",
    "LD_IS_LLD",
    "LLD_VERSION",
    "LD_VERSION",
    "LD_ORPHAN_WARN",
    "LD_ORPHAN_WARN_LEVEL",
    "HAVE_KCSAN_COMPILER",
    "HAVE_CFI_ICALL_NORMALIZE_INTEGERS",
    "HAVE_CFI_ICALL_NORMALIZE_INTEGERS_RUSTC",
    "RUSTC_VERSION",
    "RUSTC_VERSION_TEXT",
    "RUSTC_LLVM_VERSION",
    "RUST_IS_AVAILABLE",
    "PAHOLE_VERSION",
    "BINDGEN_VERSION_TEXT",
})
TOOLCHAIN_PREFIXES = (
    "CC_HAS_",
    "CC_HAVE_",
    "GCC_SUPPORTS_",
    "CLANG_SUPPORTS_",
    "AS_HAS_",
    "LD_CAN_",
    "RUSTC_HAS_",
    "RUSTC_SUPPORTS_",
    "PAHOLE_HAS_",
    "BINDGEN_HAS_",
    "ARM64_AS_HAS_",
)


class ConfigError(Exception):
    pass


def bare(symbol):
    return symbol[7:] if symbol.startswith("CONFIG_") else symbol


def kind(symbol):
    name = bare(symbol)
    if name in TOOLCHAIN_NAMES or name.startswith(TOOLCHAIN_PREFIXES):
        return "metadata"
    return "semantic"


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def parse_config(path):
    symbols = {}
    for lineno, raw in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#") and not UNSET_RE.match(line):
            continue
        match = CONFIG_RE.match(line)
        if match:
            name, value = match.groups()
        else:
            match = UNSET_RE.match(line)
            if not match:
                raise ConfigError(f"{path}:{lineno}: not a .config assignment: {raw!r}")
            name, value = match.group(1), "n"
        if name in symbols:
            raise ConfigError(f"{path}:{lineno}: duplicate symbol {name}")
        symbols[name] = value
    return symbols


def render(name, value):
    if value == "n":
        return f"# {name} is not set"
    return f"{name}={value}"


def value_text(name, value):
    return "<absent>" if value is None else render(name, value)


def diff_lines(left, right, only=None):
    """Canonical lines for a diff, with omitted bool/tristate == explicit n."""
    names = sorted(name for name in set(left) | set(right)
                   if only is None or kind(name) == only)
    left_lines, right_lines = [], []
    for name in names:
        old, new = left.get(name), right.get(name)
        if old is None and new == "n":
            old = "n"
        if new is None and old == "n":
            new = "n"
        left_lines.append(render(name, old) if old is not None else f"<absent> {name}")
        right_lines.append(render(name, new) if new is not None else f"<absent> {name}")
    return left_lines, right_lines


def compare_configs(left, right):
    changes = []
    for name in sorted(set(left) | set(right)):
        old = left.get(name)
        new = right.get(name)
        if old == new:
            continue
        # In a Kconfig .config an omitted bool/tristate and an explicit
        # "is not set" both mean n.  Some generators omit invisible n symbols,
        # so do not report that spelling difference as a semantic change.
        if (old is None and new == "n") or (new is None and old == "n"):
            continue
        changes.append((kind(name), name, old, new))
    return changes


def unified_diff(left, right, left_name, right_name, only):
    left_lines, right_lines = diff_lines(left, right, only)
    lines = list(difflib.unified_diff(
        left_lines, right_lines,
        fromfile=left_name, tofile=right_name, lineterm=""))
    return "".join(line + "\n" for line in lines)


def baseline_fields(text):
    fields = []
    for token in re.split(r"[,\s]+", text or ""):
        if not token:
            continue
        name = token if token.startswith("CONFIG_") else "CONFIG_" + token
        if name not in fields:
            fields.append(name)
    return fields


def check_baseline(left, right, fields):
    return [(name, left.get(name), right.get(name))
            for name in fields]


def baseline_entry_matches(old, new):
    return old is not None and new is not None and old == new


def format_changes(label, changes):
    if not changes:
        return [f"{label}: none"]
    lines = [f"{label}: {len(changes)}"]
    for _, name, old, new in changes:
        lines.append(
            f"  {name}: left={value_text(name, old)} right={value_text(name, new)}")
    return lines


def compare_report(left_path, right_path, left, right, changes, baseline):
    lines = [
        "config-audit compare report",
        f"left:  {left_path}",
        f"right: {right_path}",
        f"left sha256:  {sha256_file(left_path)}",
        f"right sha256: {sha256_file(right_path)}",
        "classification: toolchain metadata is excluded from the semantic comparison "
        "(rules in scripts/config-audit.py); all other symbols are semantic",
    ]
    if baseline:
        lines.append("compiler baseline fields: " + ", ".join(name for name, _, _ in baseline))
        mismatches = [(name, old, new) for name, old, new in baseline
                      if not baseline_entry_matches(old, new)]
        lines.append("compiler baseline result: " + ("PASS" if not mismatches else "FAIL"))
        for name, old, new in baseline:
            lines.append(
                f"  {name}: left={value_text(name, old)} right={value_text(name, new)} "
                + ("[match]" if baseline_entry_matches(old, new) else "[MISMATCH]"))
    else:
        lines.append("compiler baseline fields: not checked")
    semantic = [change for change in changes if change[0] == "semantic"]
    metadata = [change for change in changes if change[0] == "metadata"]
    lines.extend(format_changes("semantic differences", semantic))
    lines.extend(format_changes("compiler metadata differences", metadata))
    return "\n".join(lines) + "\n"


def cmd_compare(args):
    left = parse_config(args.left)
    right = parse_config(args.right)
    changes = compare_configs(left, right)
    semantic = [change for change in changes if change[0] == "semantic"]
    metadata = [change for change in changes if change[0] == "metadata"]
    fields = baseline_fields(args.baseline_fields)
    baseline = check_baseline(left, right, fields)
    baseline_ok = all(baseline_entry_matches(old, new) for _, old, new in baseline)

    report = compare_report(args.left, args.right, left, right, changes, baseline)
    if args.report:
        Path(args.report).write_text(report, encoding="utf-8")
    if args.semantic_diff:
        Path(args.semantic_diff).write_text(
            unified_diff(left, right, args.left, args.right, "semantic"), encoding="utf-8")
    if args.metadata_diff:
        Path(args.metadata_diff).write_text(
            unified_diff(left, right, args.left, args.right, "metadata"), encoding="utf-8")

    if not args.quiet:
        print("compare: {} semantic, {} compiler metadata, compiler baseline {}".format(
            len(semantic), len(metadata), "not checked" if not baseline else
            ("PASS" if baseline_ok else "FAIL")))

    if not baseline_ok:
        print("ERROR: compiler baseline differs between {} and {}".format(
            args.left, args.right), file=sys.stderr)
        for name, old, new in baseline:
            if not baseline_entry_matches(old, new):
                print("  {}: left={} right={}".format(
                    name, value_text(name, old), value_text(name, new)), file=sys.stderr)
        print("  hint: use the same compiler/binutils baseline as the fixed GW1 artifact "
              "or update the baseline comparison deliberately", file=sys.stderr)
        return 2

    if semantic and args.fail_on_semantic:
        print("ERROR: {} semantic config difference(s) between {} and {}".format(
            len(semantic), args.left, args.right), file=sys.stderr)
        for _, name, old, new in semantic:
            print("  {}: left={} right={}".format(
                name, value_text(name, old), value_text(name, new)), file=sys.stderr)
        print("  hint: inspect Kconfig dependencies/selects and the merge order; "
              "see the compare report for the full list", file=sys.stderr)
        return 1
    return 0


def assertion_lines(path):
    entries = []
    for lineno, raw in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        line = raw.rstrip()
        if not line:
            continue
        if line.startswith("#"):
            match = UNSET_RE.match(line)
            if match:
                entries.append((match.group(1), line, lineno))
            continue
        match = CONFIG_RE.match(line)
        if not match:
            raise ConfigError(f"{path}:{lineno}: not a required .config line: {raw!r}")
        entries.append((match.group(1), line, lineno))
    return entries


def find_kconfig_depends(symbol, source_tree):
    """Return (file, depends-on lines) for the first matching Kconfig block."""
    root = Path(source_tree)
    target = bare(symbol)
    for path in sorted(root.rglob("Kconfig*")):
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        lines = text.splitlines()
        for index, line in enumerate(lines):
            match = KCONFIG_START_RE.match(line)
            if not match or match.group(1) != target:
                continue
            depends = []
            for following in lines[index + 1:]:
                if not following.strip():
                    continue
                if following[0] not in " \t":
                    break
                if following.strip().startswith("depends on "):
                    depends.append(following.strip())
            return str(path.relative_to(root)), depends
    return None


def dependency_hint(symbol, source_tree, cache):
    if source_tree and symbol not in cache:
        found = find_kconfig_depends(symbol, source_tree)
        if found:
            path, depends = found
            if depends:
                cache[symbol] = (
                    f"Kconfig {path}: {'; '.join(depends)}. Enable the dependency chain, "
                    "then re-run make olddefconfig.")
            else:
                cache[symbol] = (
                    f"Kconfig {path} declares {symbol} without a direct depends-on line. "
                    "Check enclosing if/choice/select constraints and re-run make olddefconfig.")
        else:
            cache[symbol] = (
                "symbol not found in the Kconfig tree; check spelling/rename and whether "
                "an unmet dependency hid it before make olddefconfig.")
    return cache.get(
        symbol,
        "check the Kconfig depends/select chain and the merge_config/olddefconfig warnings; "
        "the symbol may be misspelled or hidden.")


def cmd_assert(args):
    final = parse_config(args.config)
    final_lines = set(Path(args.config).read_text(encoding="utf-8").splitlines())
    failures = []
    checked = {"fragment": 0, "required": 0, "forbidden": 0}
    hints = {}

    def missing_entry(name, expected, source):
        actual = value_text(name, final.get(name))
        failures.append(
            f"{name}: expected {expected!r}, actual {actual!r}\n"
            f"  source: {source}\n"
            f"  hint: {dependency_hint(name, args.source_tree, hints)}")

    for fragment in args.fragment:
        for name, line, lineno in assertion_lines(fragment):
            checked["fragment"] += 1
            if line not in final_lines:
                missing_entry(name, line, f"{fragment}:{lineno}")

    for required in args.required:
        for lineno, raw in enumerate(
                Path(required).read_text(encoding="utf-8").splitlines(), 1):
            line = raw.strip()
            if not line:
                continue
            if line.startswith("#"):
                match = UNSET_RE.match(line)
                if not match:
                    continue
                expected, name = line, match.group(1)
            else:
                expected = line if line.startswith("CONFIG_") else "CONFIG_" + line
                match = CONFIG_RE.match(expected)
                if not match:
                    raise ConfigError(
                        f"{required}:{lineno}: malformed required entry: {line!r}")
                name = match.group(1)
            checked["required"] += 1
            if expected not in final_lines:
                missing_entry(name, expected, f"{required}:{lineno}")

    for symbol in args.forbid:
        name = symbol if symbol.startswith("CONFIG_") else "CONFIG_" + symbol
        checked["forbidden"] += 1
        value = final.get(name)
        if value in ("y", "m"):
            failures.append(
                f"forbidden {name}: expected disabled (absent or n), "
                f"actual {value_text(name, value)!r}\n"
                "  hint: remove the enabling fragment/select, or keep diagnostic-only options "
                "out of this configuration.")

    if failures:
        print(f"ERROR: {len(failures)} config assertion failure(s) in {args.config}",
              file=sys.stderr)
        for failure in failures:
            print(failure, file=sys.stderr)
        return 1
    if not args.quiet:
        print("assert: PASS ({fragment} fragment lines, {required} required entries, "
              "{forbidden} forbidden symbols checked)".format(**checked))
    return 0


def cmd_classify(args):
    for symbol in args.symbols:
        name = symbol if symbol.startswith("CONFIG_") else "CONFIG_" + symbol
        print(f"{kind(name)} {name}")
    return 0


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    subparsers = parser.add_subparsers(dest="command", required=True)

    compare = subparsers.add_parser("compare", help="compare two .config files")
    compare.add_argument("left")
    compare.add_argument("right")
    compare.add_argument("--report", help="write a readable comparison report")
    compare.add_argument("--semantic-diff", help="write a unified diff of semantic symbols")
    compare.add_argument("--metadata-diff", help="write a unified diff of compiler metadata")
    compare.add_argument("--fail-on-semantic", action="store_true",
                         help="exit 1 when semantic symbols differ")
    compare.add_argument("--baseline-fields", default="",
                         help="comma-separated metadata symbols that must match exactly")
    compare.add_argument("--quiet", action="store_true")
    compare.set_defaults(func=cmd_compare)

    check = subparsers.add_parser("assert", help="check a final .config against inputs")
    check.add_argument("--config", required=True)
    check.add_argument("--fragment", action="append", default=[])
    check.add_argument("--required", action="append", default=[])
    check.add_argument("--forbid", action="append", default=[])
    check.add_argument("--source-tree", help="kernel tree for Kconfig dependency hints")
    check.add_argument("--quiet", action="store_true")
    check.set_defaults(func=cmd_assert)

    classify = subparsers.add_parser("classify", help="show semantic/metadata classification")
    classify.add_argument("symbols", nargs="+")
    classify.set_defaults(func=cmd_classify)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except ConfigError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
