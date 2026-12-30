"""Before/after migration audit, paired by a stable key.

Each side is an iterable of ``(key, identifier)`` pairs. The key must be independent of the
identifier (e.g. an internal client ID); rows are never matched by similarity. Every key gets
exactly one primary category, so the category totals add up to the number of distinct keys;
loss of validity and collisions are counted as separate flags.

Categories: ``UNCHANGED`` (same text) · ``FORMAT_ONLY`` (mask/case changed, same canonical
value) · ``CHANGED`` (different canonical value, or no longer parseable) · ``MISSING_AFTER`` ·
``NEW`` · ``UNCOMPARABLE`` (blank or duplicated key).

Flags: ``valid_to_invalid`` (valid before, invalid after) and ``collision`` (two or more distinct
valid identifiers before converge to the same value after). The value after does not have to be a
valid identifier: stripping letters usually leaves a shorter, invalid number. In that case it only
counts when it is what is left of the original, so blanks and placeholders such as ``N/A`` or
``00000000000000`` are not reported as collisions.

The MVP keeps one entry per key in memory and refuses inputs above ``max_rows``.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from typing import Literal

from .._core import Kind, validate
from ..batch import _check_kind
from ..errors import ConfigurationError, InputError

Category = Literal["UNCHANGED", "FORMAT_ONLY", "CHANGED", "MISSING_AFTER", "NEW", "UNCOMPARABLE"]
CATEGORIES: tuple[Category, ...] = (
    "UNCHANGED",
    "FORMAT_ONLY",
    "CHANGED",
    "MISSING_AFTER",
    "NEW",
    "UNCOMPARABLE",
)
DEFAULT_MAX_ROWS = 2_000_000


@dataclass(frozen=True, slots=True)
class KeyResult:
    key: str
    category: Category
    valid_to_invalid: bool = False
    collision: bool = False


@dataclass(slots=True)
class MigrationReport:
    document_type: Kind
    rows_before: int = 0
    rows_after: int = 0
    by_category: dict[str, int] = field(default_factory=dict)
    valid_to_invalid: int = 0
    collision_keys: int = 0
    collision_groups: int = 0
    unique_valid_before: int = 0
    unique_valid_after: int = 0
    duplicate_keys_before: int = 0
    duplicate_keys_after: int = 0
    blank_keys_before: int = 0
    blank_keys_after: int = 0
    details: list[KeyResult] = field(default_factory=list, repr=False)

    @property
    def keys(self) -> int:
        return sum(self.by_category.values())

    @property
    def clean(self) -> bool:
        """``True`` when nothing was lost: only UNCHANGED, FORMAT_ONLY and NEW, no flags."""
        bad = ("CHANGED", "MISSING_AFTER", "UNCOMPARABLE")
        return not any(self.by_category.get(c) for c in bad) and not (
            self.valid_to_invalid or self.collision_keys
        )

    def to_dict(self) -> dict[str, object]:
        from .. import __version__

        return {
            "schema_version": "1",
            "package_version": __version__,
            "document_type": self.document_type,
            "complete": True,
            "clean": self.clean,
            "rows_before": self.rows_before,
            "rows_after": self.rows_after,
            "keys": self.keys,
            "by_category": {c: self.by_category.get(c, 0) for c in CATEGORIES},
            "flags": {
                "valid_to_invalid": self.valid_to_invalid,
                "collision_keys": self.collision_keys,
                "collision_groups": self.collision_groups,
            },
            "unique_valid_documents": {
                "before": self.unique_valid_before,
                "after": self.unique_valid_after,
            },
            "diagnostics": {
                "duplicate_keys_before": self.duplicate_keys_before,
                "duplicate_keys_after": self.duplicate_keys_after,
                "blank_keys_before": self.blank_keys_before,
                "blank_keys_after": self.blank_keys_after,
            },
        }


_DUP = object()


def _load(
    pairs: Iterable[tuple[object, object]], max_rows: int
) -> tuple[dict[str, object], int, int, int]:
    index: dict[str, object] = {}
    dups: set[str] = set()
    rows = blanks = 0
    for key, value in pairs:
        rows += 1
        if rows > max_rows:
            raise InputError(f"more than {max_rows} rows; raise max_rows or split the input")
        k = "" if key is None else str(key).strip()
        if not k:
            blanks += 1
            continue
        if k in index:
            dups.add(k)
            index[k] = _DUP
        else:
            index[k] = value
    return index, rows, len(dups), blanks


def _canonical(value: object, kind: Kind) -> tuple[str | None, bool]:
    r = validate(value, kind)
    return r.normalized, r.valid


def _residue(value: object, before: str, kind: Kind) -> str | None:
    """What is left of ``before`` in an invalid ``value``; ``None`` if it is not derived from it."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, float):
        if not value.is_integer():  # also covers NaN and infinities
            return None
        value = int(value)
    text = _canonical(value, kind)[0] or "".join(c for c in str(value) if c.isalnum()).upper()
    core = text.lstrip("0")  # zeros may have been lost or padded back
    if len(core) < 2:
        return None
    rest = iter(before)
    return text if all(c in rest for c in core) else None  # core is a subsequence of before


def compare(
    before: Iterable[tuple[object, object]],
    after: Iterable[tuple[object, object]],
    kind: Kind,
    *,
    max_rows: int = DEFAULT_MAX_ROWS,
    keep_details: bool = False,
) -> MigrationReport:
    """Compare two sides paired by key. ``details`` (keys only, no identifiers) is opt-in."""
    k = _check_kind(kind)
    if max_rows < 1:
        raise ConfigurationError("max_rows must be positive")
    b, rows_b, dup_b, blank_b = _load(before, max_rows)
    a, rows_a, dup_a, blank_a = _load(after, max_rows)
    rep = MigrationReport(document_type=k, rows_before=rows_b, rows_after=rows_a)
    rep.duplicate_keys_before, rep.duplicate_keys_after = dup_b, dup_a
    rep.blank_keys_before, rep.blank_keys_after = blank_b, blank_a

    counts: Counter[str] = Counter()
    results: dict[str, KeyResult] = {}
    converge: defaultdict[str, set[str]] = defaultdict(set)  # value after -> canonicals before
    members: defaultdict[str, list[str]] = defaultdict(list)
    valid_b: set[str] = set()
    valid_a: set[str] = set()

    for key in sorted(b.keys() | a.keys()):
        vb, va = b.get(key, None), a.get(key, None)
        if vb is _DUP or va is _DUP:
            cat: Category = "UNCOMPARABLE"
            lost = False
        elif key not in a:
            cat, lost = "MISSING_AFTER", False
        elif key not in b:
            cat, lost = "NEW", False
        else:
            cb, okb = _canonical(vb, k)
            ca, oka = _canonical(va, k)
            if okb and cb:
                valid_b.add(cb)
            if oka and ca:
                valid_a.add(ca)
            if type(vb) is type(va) and vb == va:
                cat = "UNCHANGED"
            elif cb is not None and cb == ca:
                cat = "FORMAT_ONLY"
            else:
                cat = "CHANGED"
            lost = okb and not oka
            if okb and cb:
                target = ca if oka else _residue(va, cb, k)
                if target:
                    converge[target].add(cb)
                    members[target].append(key)
        counts[cat] += 1
        results[key] = KeyResult(key, cat, valid_to_invalid=lost)

    for key, value in b.items():
        if value is not _DUP and key not in a:
            cb, okb = _canonical(value, k)
            if okb and cb:
                valid_b.add(cb)
    for key, value in a.items():
        if value is not _DUP and key not in b:
            ca, oka = _canonical(value, k)
            if oka and ca:
                valid_a.add(ca)

    for canon, origins in converge.items():
        if len(origins) > 1:
            rep.collision_groups += 1
            for key in members[canon]:
                r = results[key]
                results[key] = KeyResult(r.key, r.category, r.valid_to_invalid, collision=True)

    rep.by_category = {c: counts.get(c, 0) for c in CATEGORIES}
    rep.valid_to_invalid = sum(r.valid_to_invalid for r in results.values())
    rep.collision_keys = sum(r.collision for r in results.values())
    rep.unique_valid_before, rep.unique_valid_after = len(valid_b), len(valid_a)
    if keep_details:
        rep.details = [results[key] for key in sorted(results)]
    return rep


def iter_pairs(rows: Iterable[tuple[object, ...]]) -> Iterator[tuple[object, object]]:
    """Adapt ``(key, value)`` tuples from the file adapters."""
    for row in rows:
        yield row[0], row[1]
