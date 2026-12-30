"""Streaming batch validation.

``iter_validate`` consumes any iterable once and yields one small result per item, in order,
without keeping the input or the results in memory. ``summarize`` consumes those results and
returns integer counters. Identifiers are only included in results when explicitly requested.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from typing import get_args

from ._core import Kind, Reason, check

REASONS: tuple[Reason, ...] = get_args(Reason)
_KINDS: tuple[Kind, ...] = get_args(Kind)


@dataclass(frozen=True, slots=True)
class BatchResult:
    """Result for one input item. ``index`` is the 0-based position in the input."""

    index: int
    valid: bool
    reason: Reason
    alphanumeric: bool = False
    normalized: str | None = field(default=None, repr=False)


@dataclass(frozen=True, slots=True)
class BatchSummary:
    """Counters for a batch. ``total == valid + invalid == sum(by_reason.values())``."""

    document_type: Kind
    total: int
    valid: int
    invalid: int
    valid_alphanumeric: int
    by_reason: dict[str, int]

    @property
    def valid_rate(self) -> float | None:
        """``valid / total``, or ``None`` for an empty batch."""
        return self.valid / self.total if self.total else None


def _check_kind(kind: str) -> Kind:
    if kind not in _KINDS:
        from .errors import ConfigurationError

        raise ConfigurationError(f"kind must be one of {_KINDS}")
    return kind


def iter_validate(
    values: Iterable[object], kind: Kind, *, include_normalized: bool = False
) -> Iterator[BatchResult]:
    """Validate each item once, lazily, preserving order and cardinality.

    Exceptions raised by the iterable itself (e.g. an I/O error) propagate unchanged.
    """
    k = _check_kind(kind)
    for i, value in enumerate(values):
        reason, doc, _ = check(value, k)
        ok = reason == "OK"
        alnum = ok and doc is not None and not doc.isdigit()
        yield BatchResult(i, ok, reason, alnum, doc if include_normalized else None)


class Summarizer:
    """Incremental counters; ``summarize`` uses it. Keeps no identifiers."""

    def __init__(self, kind: Kind) -> None:
        self.kind = _check_kind(kind)
        self._reasons: Counter[str] = Counter()
        self._total = self._valid = self._alnum = 0

    def add(self, r: BatchResult) -> None:
        self._total += 1
        self._reasons[r.reason] += 1
        if r.valid:
            self._valid += 1
            self._alnum += r.alphanumeric

    def count(self, values: Iterable[object]) -> None:
        """Validate and count ``values`` without building a result per item (faster).

        If the iterable raises, the items consumed so far are already counted.
        """
        kind, reasons = self.kind, self._reasons
        for value in values:
            reason, doc, _ = check(value, kind)
            self._total += 1
            reasons[reason] += 1
            if reason == "OK":
                self._valid += 1
                self._alnum += doc is not None and not doc.isdigit()

    def summary(self) -> BatchSummary:
        return BatchSummary(
            document_type=self.kind,
            total=self._total,
            valid=self._valid,
            invalid=self._total - self._valid,
            valid_alphanumeric=self._alnum,
            by_reason={reason: self._reasons.get(reason, 0) for reason in REASONS},
        )


def summarize(results: Iterable[BatchResult], kind: Kind) -> BatchSummary:
    """Consume ``results`` (single pass) and count them."""
    acc = Summarizer(kind)
    for r in results:
        acc.add(r)
    return acc.summary()


def validate_many(values: Iterable[object], kind: Kind) -> BatchSummary:
    """Same result as ``summarize(iter_validate(values, kind), kind)``, faster."""
    acc = Summarizer(kind)
    acc.count(values)
    return acc.summary()
