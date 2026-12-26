import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from parquetguard import compare, contract, load, scan, validate
from parquetguard.cli import main


def part(path: Path, schema: pa.Schema | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    table = pa.table({"id": [1], "name": ["abc"]}, schema=schema)
    pq.write_table(table, path)


def test_scan_footer_and_determinism(tmp_path: Path) -> None:
    part(tmp_path / "year=2027" / "b.PARQUET")
    part(tmp_path / "a.parquet")
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    manifest = scan(tmp_path)
    assert [f["path"] for f in manifest["files"]] == ["a.parquet", "year=2027/b.PARQUET"]
    assert manifest["files"][0]["rows"] == 1
    assert manifest["files"][0]["row_groups"] == 1
    assert validate(manifest)["ok"]
    assert scan(tmp_path) == manifest
    assert before == {p: p.read_bytes() for p in before}


def test_drift(tmp_path: Path) -> None:
    part(tmp_path / "a.parquet")
    pq.write_table(pa.table({"other": [1], "id": ["x"]}), tmp_path / "b.parquet")
    result = validate(scan(tmp_path))
    assert not result["ok"]
    assert {d["kind"] for d in result["differences"]} == {"type", "missing", "extra"}
    assert {d["path"] for d in result["differences"]} == {"b.parquet"}


def test_order_and_nullability(tmp_path: Path) -> None:
    part(tmp_path / "a.parquet")
    schema = pa.schema(
        [
            pa.field("name", pa.string()),
            pa.field("id", pa.int64(), nullable=False),
        ]
    )
    pq.write_table(pa.table({"name": ["abc"], "id": [1]}, schema=schema), tmp_path / "b.parquet")
    assert {d["kind"] for d in validate(scan(tmp_path))["differences"]} == {
        "nullability",
        "order",
    }


def test_compare_and_contract(tmp_path: Path) -> None:
    part(tmp_path / "old" / "a.parquet")
    part(tmp_path / "new" / "different_name.parquet")
    base, new = scan(tmp_path / "old"), scan(tmp_path / "new")
    assert compare(base, new)["ok"]
    expected = contract([{"name": "id", "type": "int64", "nullable": True}])
    assert validate(new, expected)["differences"][0]["kind"] == "extra"


def test_corrupt_and_empty(tmp_path: Path) -> None:
    assert not validate(scan(tmp_path))["ok"]
    (tmp_path / "broken.parquet").write_bytes(b"not parquet")
    part(tmp_path / "good.parquet")
    manifest = scan(tmp_path)
    assert len(manifest["files"]) == 1
    assert manifest["errors"][0]["path"] == "broken.parquet"
    assert not validate(manifest)["ok"]
    assert compare(manifest, manifest)["checked_files"] == 0


def test_manifest_roundtrip_and_bad_version(tmp_path: Path) -> None:
    part(tmp_path / "a.parquet")
    manifest = scan(tmp_path)
    target = tmp_path / "manifest.json"
    target.write_text(json.dumps(manifest), encoding="utf-8")
    assert load(target) == manifest
    target.write_text('{"version": 2}', encoding="utf-8")
    with pytest.raises(ValueError, match="version"):
        load(target)


def test_cli_output_and_exit_codes(tmp_path: Path) -> None:
    part(tmp_path / "a.parquet")
    path = tmp_path / "manifest.json"
    assert main(["scan", str(tmp_path), "-o", str(path)]) == 0
    assert main(["check", str(path)]) == 0
    assert main(["compare", str(path), str(path)]) == 0
    assert main(["scan", str(tmp_path), "-o", str(path)]) == 2
    other = tmp_path / "contract.json"
    other.write_text(json.dumps(contract([])), encoding="utf-8")
    assert main(["check", str(path), "--contract", str(other)]) == 1
    (tmp_path / "corrupt.parquet").write_bytes(b"corrupt")
    assert main(["scan", str(tmp_path)]) == 2


def test_duplicate_contract_field() -> None:
    field = {"name": "id", "type": "int64", "nullable": False}
    with pytest.raises(ValueError, match="duplicate"):
        contract([field, field])


def test_nested_and_decimal(tmp_path: Path) -> None:
    import decimal

    for name, precision in [("a", 10), ("b", 12)]:
        dtype = pa.struct([pa.field("value", pa.decimal128(precision, 2))])
        table = pa.table({"data": pa.array([{"value": decimal.Decimal("1.00")}], type=dtype)})
        pq.write_table(table, tmp_path / f"{name}.parquet")
    assert validate(scan(tmp_path))["differences"][0]["kind"] == "type"
