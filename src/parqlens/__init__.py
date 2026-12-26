"""Parquet schema and integrity analyzer."""

from parqlens._version import __version__ as __version__
from parqlens.core import (
    Contract,
    Difference,
    Field,
    Manifest,
    Report,
    compare,
    contract,
    load,
    scan,
    validate,
)

__all__ = [
    "Contract",
    "Difference",
    "Field",
    "Manifest",
    "Report",
    "__version__",
    "compare",
    "contract",
    "load",
    "scan",
    "validate",
]
