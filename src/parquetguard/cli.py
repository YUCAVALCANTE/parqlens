"""Command-line interface for CI and pipeline checks."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from parquetguard import __version__, compare, load, scan, validate
from parquetguard.core import Report


def _write(document: object, output: Path | None) -> None:
    data = json.dumps(document, indent=2, ensure_ascii=False) + "\n"
    if output is None:
        print(data, end="")
    else:
        # Exclusive creation avoids overwriting existing data or a prior report.
        with output.open("x", encoding="utf-8") as handle:
            handle.write(data)


def _status(report: Report) -> int:
    return 2 if report["errors"] else (0 if report["ok"] else 1)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="parquetguard", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)
    scan_cmd = sub.add_parser("scan", help="inspect directory and emit manifest JSON")
    scan_cmd.add_argument("directory", type=Path)
    check_cmd = sub.add_parser("check", help="validate manifest against itself or contract")
    check_cmd.add_argument("manifest", type=Path)
    check_cmd.add_argument("--contract", type=Path)
    compare_cmd = sub.add_parser("compare", help="compare baseline and candidate manifests")
    compare_cmd.add_argument("baseline", type=Path)
    compare_cmd.add_argument("candidate", type=Path)
    for cmd in (scan_cmd, check_cmd, compare_cmd):
        cmd.add_argument("-o", "--output", type=Path, help="new JSON file (default: stdout)")
    args = parser.parse_args(argv)
    try:
        if args.command == "scan":
            scanned = scan(args.directory)
            _write(scanned, args.output)
            return _status(validate(scanned))
        if args.command == "check":
            manifest = load(args.manifest)
            if manifest["kind"] != "parquetguard-manifest":
                raise ValueError("check expects a manifest")
            expected = load(args.contract) if args.contract else None
            if expected is not None and expected["kind"] != "parquetguard-contract":
                raise ValueError("--contract expects a contract")
            report = validate(manifest, expected)
        else:
            baseline, candidate = load(args.baseline), load(args.candidate)
            if (
                baseline["kind"] != "parquetguard-manifest"
                or candidate["kind"] != "parquetguard-manifest"
            ):
                raise ValueError("compare expects two manifests")
            report = compare(baseline, candidate)
        _write(report, args.output)
        return _status(report)
    except (OSError, ValueError) as exc:
        print(f"parquetguard: {exc}", file=sys.stderr)
        return 2
