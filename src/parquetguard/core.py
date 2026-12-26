"""Read-only Parquet footer inspection and exact schema contracts."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Literal, TypedDict

import pyarrow.parquet as pq  # type: ignore[import-untyped]


class Field(TypedDict):
    name: str
    type: str
    nullable: bool


class Partition(TypedDict):
    path: str
    fields: list[Field]
    rows: int
    row_groups: int


class ScanError(TypedDict):
    path: str
    message: str


class Manifest(TypedDict):
    kind: Literal["parquetguard-manifest"]
    version: Literal[1]
    files: list[Partition]
    errors: list[ScanError]


class Contract(TypedDict):
    kind: Literal["parquetguard-contract"]
    version: Literal[1]
    fields: list[Field]


class Difference(TypedDict):
    path: str
    field: str | None
    kind: str
    expected: str | bool | list[str] | None
    actual: str | bool | list[str] | None


class Report(TypedDict):
    kind: Literal["parquetguard-report"]
    version: Literal[1]
    ok: bool
    checked_files: int
    differences: list[Difference]
    errors: list[ScanError]


def _fields(value: object) -> list[Field]:
    if not isinstance(value, list):
        raise ValueError("fields must be a list")
    fields: list[Field] = []
    names: set[str] = set()
    for item in value:
        if not isinstance(item, dict):
            raise ValueError("each field must be an object")
        name, dtype, nullable = item.get("name"), item.get("type"), item.get("nullable")
        if not isinstance(name, str) or not isinstance(dtype, str) or type(nullable) is not bool:
            raise ValueError("field requires string name/type and boolean nullable")
        if not dtype or name in names:
            raise ValueError(f"empty type or duplicate field: {name!r}")
        names.add(name)
        fields.append({"name": name, "type": dtype, "nullable": nullable})
    return fields


def _count(value: object) -> int:
    if type(value) is not int or value < 0:
        raise ValueError("row and row-group counts must be nonnegative integers")
    return value


def scan(directory: str | Path) -> Manifest:
    """Inspect local .parquet footers recursively, never reading data pages."""
    root = Path(directory)
    if not root.is_dir():
        raise ValueError(f"not a directory: {root}")
    files: list[Partition] = []
    errors: list[ScanError] = []

    def onerror(exc: OSError) -> None:
        errors.append({"path": str(exc.filename or root), "message": str(exc)})

    for folder, dirs, names in os.walk(root, onerror=onerror):
        dirs.sort()
        for name in dirs[:]:
            candidate = Path(folder) / name
            if candidate.is_symlink():
                errors.append(
                    {
                        "path": candidate.relative_to(root).as_posix(),
                        "message": "symbolic-link directory not traversed",
                    }
                )
                dirs.remove(name)
        for name in sorted(names):
            if not name.lower().endswith(".parquet"):
                continue
            path = Path(folder) / name
            relative = path.relative_to(root).as_posix()
            try:
                if path.is_symlink() or not path.is_file():
                    raise ValueError("not a regular, non-symlink file")
                with pq.ParquetFile(path) as parquet:
                    schema = parquet.schema_arrow
                    fields = _fields(
                        [
                            {"name": f.name, "type": str(f.type), "nullable": f.nullable}
                            for f in schema
                        ]
                    )
                    meta = parquet.metadata
                    files.append(
                        {
                            "path": relative,
                            "fields": fields,
                            "rows": _count(meta.num_rows),
                            "row_groups": _count(meta.num_row_groups),
                        }
                    )
            except (OSError, ValueError, TypeError, RuntimeError) as exc:
                errors.append({"path": relative, "message": str(exc)})
    if not files and not errors:
        errors.append({"path": ".", "message": "no .parquet files found"})
    return {
        "kind": "parquetguard-manifest",
        "version": 1,
        "files": sorted(files, key=lambda f: f["path"]),
        "errors": sorted(errors, key=lambda e: e["path"]),
    }


def contract(fields: list[Field]) -> Contract:
    """Make a versioned strict schema contract from field definitions."""
    return {"kind": "parquetguard-contract", "version": 1, "fields": _fields(fields)}


def load(path: str | Path) -> Manifest | Contract:
    """Load and validate a versioned JSON manifest or contract."""
    raw: object = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or type(raw.get("version")) is not int or raw["version"] != 1:
        raise ValueError("unsupported manifest/contract version")
    if raw.get("kind") == "parquetguard-contract":
        return contract(_fields(raw.get("fields")))
    if raw.get("kind") != "parquetguard-manifest":
        raise ValueError("unknown document kind")
    files: list[Partition] = []
    errors: list[ScanError] = []
    if not isinstance(raw.get("files"), list) or not isinstance(raw.get("errors"), list):
        raise ValueError("manifest requires files and errors lists")
    paths: set[str] = set()
    for f in raw["files"]:
        if not isinstance(f, dict) or not isinstance(f.get("path"), str):
            raise ValueError("invalid partition")
        path_value = f["path"]
        if not path_value or path_value in paths:
            raise ValueError("empty or duplicate partition path")
        paths.add(path_value)
        files.append(
            {
                "path": path_value,
                "fields": _fields(f.get("fields")),
                "rows": _count(f.get("rows")),
                "row_groups": _count(f.get("row_groups")),
            }
        )
    for error in raw["errors"]:
        if not isinstance(error, dict) or not all(
            isinstance(error.get(key), str) for key in ("path", "message")
        ):
            raise ValueError("invalid scan error")
        errors.append({"path": error["path"], "message": error["message"]})
    if not files and not errors:
        raise ValueError("empty manifest")
    return {"kind": "parquetguard-manifest", "version": 1, "files": files, "errors": errors}


def _diff(expected: list[Field], actual: list[Field], path: str) -> list[Difference]:
    out: list[Difference] = []
    left = {field["name"]: field for field in expected}
    right = {field["name"]: field for field in actual}
    for name, field in left.items():
        if name not in right:
            out.append(
                {
                    "path": path,
                    "field": name,
                    "kind": "missing",
                    "expected": field["type"],
                    "actual": None,
                }
            )
        else:
            if field["type"] != right[name]["type"]:
                out.append(
                    {
                        "path": path,
                        "field": name,
                        "kind": "type",
                        "expected": field["type"],
                        "actual": right[name]["type"],
                    }
                )
            if field["nullable"] != right[name]["nullable"]:
                out.append(
                    {
                        "path": path,
                        "field": name,
                        "kind": "nullability",
                        "expected": field["nullable"],
                        "actual": right[name]["nullable"],
                    }
                )
    for name in right.keys() - left.keys():
        out.append(
            {
                "path": path,
                "field": name,
                "kind": "extra",
                "expected": None,
                "actual": right[name]["type"],
            }
        )
    # Report order changes among common columns independently of additions/removals.
    left_order = [name for name in left if name in right]
    right_order = [name for name in right if name in left]
    if left_order != right_order:
        out.append(
            {
                "path": path,
                "field": None,
                "kind": "order",
                "expected": left_order,
                "actual": right_order,
            }
        )
    return out


def _report(manifest: Manifest, expected: list[Field] | None) -> Report:
    errors = list(manifest["errors"])
    differences: list[Difference] = []
    files = sorted(manifest["files"], key=lambda f: f["path"])
    if not files and not errors:
        errors.append({"path": ".", "message": "no readable Parquet footers"})
    if expected is None and files:
        expected = files[0]["fields"]
    if expected is not None:
        for file in files:
            differences.extend(_diff(expected, file["fields"], file["path"]))
    return {
        "kind": "parquetguard-report",
        "version": 1,
        "ok": not errors and not differences,
        "checked_files": len(files),
        "differences": sorted(differences, key=lambda d: (d["path"], d["field"] or "", d["kind"])),
        "errors": errors,
    }


def validate(manifest: Manifest, expected: Contract | None = None) -> Report:
    """Compare all partitions with a contract or the lexically first readable file."""
    return _report(manifest, expected["fields"] if expected is not None else None)


def compare(baseline: Manifest, candidate: Manifest) -> Report:
    """Compare candidate partitions against a homogeneous baseline manifest."""
    check = validate(baseline)
    if not check["ok"]:
        errors: list[ScanError] = [
            {"path": "baseline/" + e["path"], "message": e["message"]} for e in check["errors"]
        ]
        errors.extend(
            {
                "path": "baseline/" + d["path"],
                "message": f"inconsistent baseline: {d['kind']} ({d['field']})",
            }
            for d in check["differences"]
        )
        errors.extend(candidate["errors"])
        return {
            "kind": "parquetguard-report",
            "version": 1,
            "ok": False,
            "checked_files": 0,
            "differences": [],
            "errors": errors,
        }
    return _report(candidate, baseline["files"][0]["fields"])
