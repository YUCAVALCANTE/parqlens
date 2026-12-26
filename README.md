# ParquetGuard

**Parquet Schema & Integrity Analyzer** — part of the [Open Data Engineering Toolkit](https://github.com/YUCAVALCANTE/open-data-engineering-toolkit).

Detect schema drift across local Parquet partitions before a pipeline consumes them. ParquetGuard reads file footers only, inspects Arrow schemas, row counts and row groups, records unreadable files, and produces deterministic JSON manifests and reports. It never rewrites source files.

## Installation

```sh
pip install parquetguard
```

Python 3.11+; requires PyArrow. For a source checkout: `pip install -e .`.

## Quickstart (Python)

```python
from parquetguard import scan, validate, compare

baseline = scan("data/previous")
candidate = scan("data/current")
report = compare(baseline, candidate)
if not report["ok"]:
    print(report["differences"], report["errors"])

# Check internal consistency of a single directory.
print(validate(candidate))
```

## CLI

```sh
parquetguard scan data/previous -o previous.json
parquetguard scan data/current -o current.json
parquetguard check current.json -o check.json
parquetguard compare previous.json current.json -o drift.json
parquetguard check current.json --contract schema.json -o contract-report.json
```

Omit `-o` to write JSON to stdout. Output files are created exclusively (existing files are never overwritten). Exit codes: **0** consistent, **1** schema differences, **2** invalid input, unreadable footer or other operational error. Scan emits a manifest even if checks fail.

Example contract (`schema.json`):

```json
{
  "kind": "parquetguard-contract",
  "version": 1,
  "fields": [
    {"name": "id", "type": "int64", "nullable": true},
    {"name": "name", "type": "string", "nullable": true}
  ]
}
```

A manifest has `kind`, `version`, `files` (relative path, ordered fields, rows, row_groups), and `errors`. A report has `ok`, `checked_files`, `differences` and `errors`. Differences identify the candidate file, field, kind, expected and actual.

### Compatibility policy

Version 1 is intentionally strict: differences in field names, logical Arrow type representations, top-level nullability and relative column order fail validation. Nested logical types are represented by their Arrow type strings; arbitrary schema metadata is not compared. No automatic type widening/coercion. Without a contract, the lexically first readable file defines the expected schema, never a majority vote. Comparing manifests requires a homogeneous, readable baseline; candidate paths need not match baseline paths.

### Limitations

Local directories only. Does not infer Hive partition columns from paths, validate actual data pages/checksums, or compare row values. A readable footer is not proof of total file integrity. Symbolic-link directories and files are not followed. Empty datasets fail closed. Tests generate synthetic Parquet data using PyArrow; no real external datasets or personal data are included. No performance advantage is claimed.

## Development

```sh
pip install -e ".[dev]"
ruff check .
ruff format --check .
mypy src
pytest
```

License: Apache-2.0. Author: Yury Cavalcante.

**PT-BR:** detecta incompatibilidades de schema entre partições Parquet por footer. O relatório diferencia ausência, inclusão, tipo, nulabilidade e ordem de campos, além de arquivos ilegíveis. Não altera os dados de origem.
