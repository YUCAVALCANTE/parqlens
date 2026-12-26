# ADR 0001 — Strict footer-only compatibility

Status: accepted for v0.1.0.

Read local Parquet footers through PyArrow. Keep file records and read errors separate; never treat an incomplete scan as success. Use the lexically first readable partition as default baseline. Reject inconsistent baseline manifests rather than guessing a schema. Compare ordered field names, logical type strings and nullability. Exclude arbitrary schema metadata and inferred partition values. Never read data pages, repair files, or claim full-file integrity.

Schema contract and manifest document version 1 is independent of the package version. No real dataset is included; tests construct synthetic fixtures reproducibly. Future compatibility policies must be opt-in and versioned.
