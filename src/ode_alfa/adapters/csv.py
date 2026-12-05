"""CSV adapter (standard library only).

Reads one column, row by row, as text. A missing or duplicated header, an unknown column and a
row with the wrong number of fields raise :class:`~ode_alfa.errors.InputError` /
:class:`~ode_alfa.errors.ConfigurationError` with the line number only. An empty field is an
empty string (``INVALID_FORMAT``) unless ``blank_as_missing=True`` turns it into ``None``
(``MISSING``).
"""

from __future__ import annotations

import csv
import os
import tempfile
from collections.abc import Iterable, Iterator, Sequence
from pathlib import Path

from ..batch import BatchResult
from ..errors import ConfigurationError, InputError


def iter_columns(
    path: str | os.PathLike[str],
    columns: Sequence[str],
    *,
    delimiter: str = ",",
    encoding: str = "utf-8-sig",
    blank_as_missing: bool = False,
) -> Iterator[tuple[str | None, ...]]:
    """Yield a tuple with the values of ``columns`` for each row, as text.

    ``utf-8-sig`` reads plain UTF-8 and also drops a leading BOM.
    """
    if len(delimiter) != 1:
        raise ConfigurationError("delimiter must be a single character")
    try:
        f = open(path, encoding=encoding, newline="")  # noqa: SIM115
    except OSError as exc:
        raise InputError(f"cannot open input file ({type(exc).__name__})") from None
    with f:
        reader = csv.reader(f, delimiter=delimiter, strict=True)
        try:
            header = next(reader, None)
            if not header or all(not h.strip() for h in header):
                raise InputError("missing header")
            names = [h.strip() for h in header]
            if len(set(names)) != len(names):
                raise InputError("duplicated column names in header")
            for c in columns:
                if c not in names:
                    raise ConfigurationError(f"column {c!r} not found in header")
            pos, width = [names.index(c) for c in columns], len(names)
            for row in reader:
                if not row:
                    continue  # blank line
                if len(row) != width:
                    raise InputError(
                        f"line {reader.line_num}: expected {width} fields, got {len(row)}"
                    )
                yield tuple(
                    None if blank_as_missing and not row[i].strip() else row[i] for i in pos
                )
        except csv.Error as exc:
            raise InputError(f"line {reader.line_num}: malformed CSV ({exc})") from None
        except UnicodeDecodeError:
            raise InputError(f"line {reader.line_num}: not valid {encoding}") from None


def iter_column(
    path: str | os.PathLike[str],
    column: str,
    *,
    delimiter: str = ",",
    encoding: str = "utf-8-sig",
    blank_as_missing: bool = False,
) -> Iterator[str | None]:
    """Yield the values of ``column`` as ``str`` (or ``None`` for blanks, if requested)."""
    for (value,) in iter_columns(
        path, [column], delimiter=delimiter, encoding=encoding, blank_as_missing=blank_as_missing
    ):
        yield value


def write_results(path: str | os.PathLike[str], results: Iterable[BatchResult]) -> int:
    """Write ``index,valid,reason`` per row to a new file, atomically.

    The file is written to a temporary name and renamed only after success, so a failed run
    never leaves a partial file under ``path``. Identifiers are never written. Returns rows.
    """
    target = Path(path)
    fd, tmp = tempfile.mkstemp(prefix=".ode-alfa-", suffix=".csv", dir=target.parent or ".")
    n = 0
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["index", "valid", "reason"])
            for r in results:
                w.writerow([r.index, "true" if r.valid else "false", r.reason])
                n += 1
        os.replace(tmp, target)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return n
