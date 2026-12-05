"""Parquet adapter (optional extra: ``pip install "ode-alfa[parquet]"``).

Reads one column in record batches with PyArrow. The column must be a string type; numeric
columns are rejected before any row is read, because the zeros and letters are already lost.
Nulls are preserved as ``None`` (``MISSING``).
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from typing import Any

from ..errors import ConfigurationError, InputError, MissingDependencyError, SchemaError

DEFAULT_BATCH_SIZE = 65_536


def _pyarrow() -> tuple[Any, Any]:
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError:
        raise MissingDependencyError(
            'Parquet support needs PyArrow: pip install "ode-alfa[parquet]"'
        ) from None
    return pa, pq


def iter_column(
    path: str | os.PathLike[str], column: str, *, batch_size: int = DEFAULT_BATCH_SIZE
) -> Iterator[str | None]:
    """Yield the values of ``column`` (``str`` or ``None``), one record batch at a time."""
    if batch_size < 1:
        raise ConfigurationError("batch_size must be positive")
    pa, pq = _pyarrow()
    try:
        pf = pq.ParquetFile(path)
    except (OSError, pa.ArrowException) as exc:
        raise InputError(f"cannot open Parquet file ({type(exc).__name__})") from None
    schema = pf.schema_arrow
    if column not in schema.names:
        raise ConfigurationError(f"column {column!r} not found in schema")
    if schema.names.count(column) > 1:
        raise InputError("duplicated column names in schema")
    tipo = schema.field(column).type
    texto = pa.types.is_string(tipo) or pa.types.is_large_string(tipo)
    if hasattr(pa.types, "is_string_view"):
        texto = texto or pa.types.is_string_view(tipo)
    if not texto:
        raise SchemaError(f"column {column!r} has type {tipo}; identifiers must be strings")
    try:
        for batch in pf.iter_batches(batch_size=batch_size, columns=[column]):
            yield from batch.column(0).to_pylist()
    except (OSError, pa.ArrowException) as exc:
        raise InputError(f"cannot read Parquet file ({type(exc).__name__})") from None
