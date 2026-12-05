"""Parquet adapter (optional extra: ``pip install "ode-alfa[parquet]"``).

Reads one column in record batches with PyArrow. The column must be a string type; numeric
columns are rejected before any row is read, because the zeros and letters are already lost.
Nulls are preserved as ``None`` (``MISSING``).
"""

from __future__ import annotations

import os
from collections.abc import Iterator, Sequence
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


def iter_columns(
    path: str | os.PathLike[str],
    columns: Sequence[str],
    *,
    batch_size: int = DEFAULT_BATCH_SIZE,
    text_columns: Sequence[str] | None = None,
) -> Iterator[tuple[Any, ...]]:
    """Yield one tuple per row with ``columns``, one record batch at a time.

    Columns in ``text_columns`` (default: all) must be strings; others (e.g. a numeric key) are
    returned as their Python values.
    """
    if batch_size < 1:
        raise ConfigurationError("batch_size must be positive")
    pa, pq = _pyarrow()
    try:
        pf = pq.ParquetFile(path)
    except (OSError, pa.ArrowException) as exc:
        raise InputError(f"cannot open Parquet file ({type(exc).__name__})") from None
    schema = pf.schema_arrow
    for column in columns:
        if column not in schema.names:
            raise ConfigurationError(f"column {column!r} not found in schema")
        if schema.names.count(column) > 1:
            raise InputError("duplicated column names in schema")
    for column in columns if text_columns is None else text_columns:
        tipo = schema.field(column).type
        texto = pa.types.is_string(tipo) or pa.types.is_large_string(tipo)
        if hasattr(pa.types, "is_string_view"):
            texto = texto or pa.types.is_string_view(tipo)
        if not texto:
            raise SchemaError(f"column {column!r} has type {tipo}; identifiers must be strings")
    try:
        for batch in pf.iter_batches(batch_size=batch_size, columns=list(columns)):
            yield from zip(*(batch.column(i).to_pylist() for i in range(len(columns))), strict=True)
    except (OSError, pa.ArrowException) as exc:
        raise InputError(f"cannot read Parquet file ({type(exc).__name__})") from None


def iter_column(
    path: str | os.PathLike[str], column: str, *, batch_size: int = DEFAULT_BATCH_SIZE
) -> Iterator[str | None]:
    """Yield the values of ``column`` (``str`` or ``None``), one record batch at a time."""
    for (value,) in iter_columns(path, [column], batch_size=batch_size):
        yield value
