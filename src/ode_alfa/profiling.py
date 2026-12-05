"""Versioned JSON quality report (``schema_version`` "1").

The report holds counters and execution metadata only: no identifiers, no file contents.
``complete`` is ``False`` when the run stopped early; such a report must not be read as a
final result.
"""

from __future__ import annotations

import json
import math
from typing import Any

from . import __version__
from .batch import BatchSummary

SCHEMA_VERSION = "1"


def build_report(
    summary: BatchSummary,
    *,
    complete: bool = True,
    error: str | None = None,
    input_format: str | None = None,
    duration_seconds: float | None = None,
) -> dict[str, Any]:
    """Return the report as a plain ``dict`` (deterministic key order)."""
    rate = summary.valid_rate
    duration = round(duration_seconds, 6) if duration_seconds is not None else None
    throughput = None
    if duration and summary.total:
        throughput = round(summary.total / duration, 1)
    report: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "package": "ode-alfa",
        "package_version": __version__,
        "document_type": summary.document_type,
        "complete": complete,
        "error": error,
        "total": summary.total,
        "valid": summary.valid,
        "invalid": summary.invalid,
        "valid_rate": round(rate, 6) if rate is not None else None,
        "valid_alphanumeric": summary.valid_alphanumeric,
        "by_reason": dict(summary.by_reason),
        "execution": {
            "input_format": input_format,
            "duration_seconds": duration,
            "rows_per_second": throughput,
        },
    }
    return report


def to_json(report: dict[str, Any]) -> str:
    """Serialize without NaN/Infinity (``allow_nan=False``)."""
    for value in (report.get("valid_rate"), *report["execution"].values()):
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError("NON_FINITE_VALUE")
    return json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
