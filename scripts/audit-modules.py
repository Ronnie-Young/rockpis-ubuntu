#!/usr/bin/env python3
"""Validate the GW2 module/package audit CSVs and print a short summary.

The validator reads the committed audit tables only.  It does not open the
reference ZIP, /tmp, the kernel source tree or any network resource, so it can
run unchanged in a clean CI checkout from the repository root.

Usage:
    python3 scripts/audit-modules.py
    python3 scripts/audit-modules.py --module-csv docs/module-review.csv
    python3 scripts/audit-modules.py --json

Exit status is 0 only when row counts, CSV structure, required cells and the
declared decision vocabulary are all valid.  This is a documentation/data
check, not a kernel build or a hardware test.
"""

from __future__ import annotations

import argparse
import collections
import csv
import json
import sys
from pathlib import Path

MODULE_COUNT = 776
PACKAGE_COUNT = 104
MODULE_COLUMNS = [
    "radxa_ko",
    "gw1_basename_candidates",
    "decision",
    "gw2_symbols",
    "gw2_driver_or_module",
    "test_id",
    "reason",
]
PACKAGE_COLUMNS = [
    "radxa_name_without_gw1_name_match",
    "modern_equivalent",
    "decision",
    "reason",
]
MODULE_DECISIONS = {
    "保留",
    "已内建",
    "已模块化",
    "本轮新增",
    "改名或合并",
    "明确暂缓",
    "不适配",
    "移除且无替代",
    "证据不足",
}
# Only the columns added by this audit are required to be non-empty.  The
# original gw1_basename_candidates column legitimately has 709 blanks.
MODULE_REQUIRED = ["decision", "gw2_symbols", "gw2_driver_or_module", "test_id", "reason"]
PACKAGE_DECISIONS = {"已有现代替代", "不加入", "仅旧BSP"}
PACKAGE_REQUIRED = ["decision", "reason"]
TEST_IDS = {
    "static:rockpis-check",
    "active:gateway-test",
    "active:driver-test --network",
    "active:driver-test --storage",
    "manual:usb-net",
    "manual:usb-wlan",
    "manual:onboard-wlan",
    "manual:usb-serial",
    "manual:usb-storage",
    "manual:usb-audio",
    "manual:usb-video",
    "manual:storage",
    "manual:peripherals",
    "manual:display",
    "manual:other",
    "none",
}


class AuditError(Exception):
    pass


def read_csv(path: Path, expected_columns: list[str]) -> list[dict[str, str]]:
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        raise AuditError(f"{path}: UTF-8 BOM is not expected")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise AuditError(f"{path}: not valid UTF-8: {exc}") from exc
    if "\r\n" in text or "\r" in text:
        raise AuditError(f"{path}: expected LF line endings")
    reader = csv.DictReader(text.splitlines())
    if reader.fieldnames != expected_columns:
        raise AuditError(
            f"{path}: columns are {reader.fieldnames!r}, expected {expected_columns!r}"
        )
    rows = list(reader)
    for index, row in enumerate(rows, start=2):
        if None in row or any(row[c] is None for c in expected_columns):
            raise AuditError(f"{path}:{index}: malformed CSV row")
    return rows


def validate_module(path: Path) -> tuple[list[dict[str, str]], collections.Counter[str], collections.Counter[str]]:
    rows = read_csv(path, MODULE_COLUMNS)
    if len(rows) != MODULE_COUNT:
        raise AuditError(f"{path}: {len(rows)} data rows, expected {MODULE_COUNT}")
    seen: set[str] = set()
    for index, row in enumerate(rows, start=2):
        if not row["radxa_ko"].strip():
            raise AuditError(f"{path}:{index}: empty radxa_ko")
        if row["radxa_ko"] in seen:
            raise AuditError(f"{path}:{index}: duplicate radxa_ko {row['radxa_ko']!r}")
        seen.add(row["radxa_ko"])
        for column in MODULE_REQUIRED:
            if not row[column].strip():
                raise AuditError(f"{path}:{index}: empty {column}")
        if row["decision"] not in MODULE_DECISIONS:
            raise AuditError(f"{path}:{index}: unknown decision {row['decision']!r}")
        if row["test_id"] not in TEST_IDS:
            raise AuditError(f"{path}:{index}: unknown test_id {row['test_id']!r}")
    decisions = collections.Counter(row["decision"] for row in rows)
    tests = collections.Counter(row["test_id"] for row in rows)
    return rows, decisions, tests


def validate_package(path: Path) -> tuple[list[dict[str, str]], collections.Counter[str]]:
    rows = read_csv(path, PACKAGE_COLUMNS)
    if len(rows) != PACKAGE_COUNT:
        raise AuditError(f"{path}: {len(rows)} data rows, expected {PACKAGE_COUNT}")
    seen: set[str] = set()
    for index, row in enumerate(rows, start=2):
        name = row["radxa_name_without_gw1_name_match"]
        if not name.strip():
            raise AuditError(f"{path}:{index}: empty package name")
        if name in seen:
            raise AuditError(f"{path}:{index}: duplicate package {name!r}")
        seen.add(name)
        for column in PACKAGE_REQUIRED:
            if not row[column].strip():
                raise AuditError(f"{path}:{index}: empty {column}")
        if row["decision"] not in PACKAGE_DECISIONS:
            raise AuditError(f"{path}:{index}: unknown decision {row['decision']!r}")
    return rows, collections.Counter(row["decision"] for row in rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--module-csv", default="docs/module-review.csv", type=Path)
    parser.add_argument("--package-csv", default="docs/package-review.csv", type=Path)
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    args = parser.parse_args()
    try:
        module_rows, module_decisions, test_ids = validate_module(args.module_csv)
        package_rows, package_decisions = validate_package(args.package_csv)
    except (AuditError, OSError) as exc:
        print(f"audit validation failed: {exc}", file=sys.stderr)
        return 1

    summary = {
        "module_rows": len(module_rows),
        "module_blank_candidate_rows": sum(
            1 for row in module_rows if not row["gw1_basename_candidates"].strip()
        ),
        "module_decisions": dict(sorted(module_decisions.items())),
        "test_ids": dict(sorted(test_ids.items())),
        "package_rows": len(package_rows),
        "package_decisions": dict(sorted(package_decisions.items())),
        "package_blank_modern_equivalent": sum(
            1 for row in package_rows if not row["modern_equivalent"].strip()
        ),
    }
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        print(f"module rows: {len(module_rows)} (+1 header), required columns filled")
        print(f"module decisions: {dict(sorted(module_decisions.items()))}")
        print(f"test ids: {dict(sorted(test_ids.items()))}")
        print(f"package rows: {len(package_rows)} (+1 header), decision/reason filled")
        print(f"package decisions: {dict(sorted(package_decisions.items()))}")
        print(
            "intentional blanks: "
            f"gw1_basename_candidates={summary['module_blank_candidate_rows']}, "
            f"modern_equivalent={summary['package_blank_modern_equivalent']}"
        )
        print("OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
