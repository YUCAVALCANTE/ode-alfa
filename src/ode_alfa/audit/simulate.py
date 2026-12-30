"""Dry run of a legacy clean-up: how many distinct documents would it merge or invalidate?

The legacy transformation runs in memory over the distinct valid identifiers of a column and the
result is compared with :func:`ode_alfa.audit.migration.compare`. Nothing is written back and the
report carries no identifiers.

Few alphanumeric CNPJs have been issued so far, so a real column may show no problem today.
``synthetic`` adds random valid ones to exercise the clean-up. They are uniform draws, NOT an
estimate of how Receita Federal assigns numbers: use the result to see that a clean-up is unsafe,
not to forecast a collision rate.
"""

from __future__ import annotations

import random
import re
import string
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass

from .. import cnpj
from .._core import Kind, validate
from ..batch import _check_kind
from ..errors import ConfigurationError, InputError
from .migration import DEFAULT_MAX_ROWS, compare

Transform = Callable[[str], object]
_WIDTH: dict[Kind, int] = {"cpf": 11, "cnpj": 14}


def _digits(value: str) -> str:
    return re.sub(r"[^0-9]", "", value)


def _transforms(kind: Kind) -> dict[str, Transform]:
    return {
        "digits": _digits,
        "digits-zfill": lambda v: _digits(v).zfill(_WIDTH[kind]),
        "digits-int": lambda v: int(_digits(v)),
    }


TRANSFORMS = tuple(_transforms("cnpj"))


@dataclass(frozen=True, slots=True)
class SimulationReport:
    """Counts of *distinct valid documents*, not of rows."""

    document_type: Kind
    transform: str
    rows: int
    rows_ignored: int  # missing or invalid before the clean-up
    documents: int
    synthetic: int  # how many of ``documents`` were generated
    changed: int
    invalidated: int
    merged_documents: int
    merged_groups: int
    errors: int  # the transformation raised ValueError

    @property
    def safe(self) -> bool:
        return not (self.changed or self.invalidated or self.merged_documents or self.errors)

    def to_dict(self) -> dict[str, object]:
        from .. import __version__

        return {
            "schema_version": "1",
            "package_version": __version__,
            "document_type": self.document_type,
            "transform": self.transform,
            "complete": True,
            "safe": self.safe,
            "rows": self.rows,
            "rows_ignored": self.rows_ignored,
            "documents": self.documents,
            "synthetic": self.synthetic,
            "changed": self.changed,
            "invalidated": self.invalidated,
            "merged_documents": self.merged_documents,
            "merged_groups": self.merged_groups,
            "errors": self.errors,
        }


def synthetic_cnpjs(n: int, *, seed: int = 0) -> Iterator[str]:
    """``n`` distinct, random, mathematically valid CNPJs with at least one letter.

    Test data: a generated number may coincide with a real registration.
    """
    rng = random.Random(seed)
    alphabet = string.digits + string.ascii_uppercase
    seen: set[str] = set()
    while len(seen) < n:
        base = "".join(rng.choices(alphabet, k=12))
        if base.isdigit() or base in seen:
            continue
        seen.add(base)
        yield base + cnpj.calculate_dv(base)


def simulate(
    values: Iterable[object],
    kind: Kind,
    transform: str | Transform = "digits",
    *,
    synthetic: int = 0,
    seed: int = 0,
    max_rows: int = DEFAULT_MAX_ROWS,
) -> SimulationReport:
    """Apply ``transform`` (a name in ``TRANSFORMS`` or your own function) to each document.

    Your function receives the identifier without mask, upper case. ``ValueError`` is counted in
    ``errors``; any other exception propagates.
    """
    k = _check_kind(kind)
    if synthetic < 0 or max_rows < 1:
        raise ConfigurationError("synthetic must be >= 0 and max_rows must be positive")
    if synthetic and k != "cnpj":
        raise ConfigurationError("synthetic is only available for cnpj")
    if callable(transform):
        fn, name = transform, "custom"
    else:
        named = _transforms(k)
        if transform not in named:
            raise ConfigurationError(f"transform must be one of {TRANSFORMS}")
        fn, name = named[transform], transform

    rows = ignored = 0
    documents: dict[str, None] = {}  # ordered set
    for value in values:
        rows += 1
        r = validate(value, k)
        if r.valid and r.normalized:
            documents[r.normalized] = None
        else:
            ignored += 1
        if len(documents) > max_rows:
            raise InputError(f"more than {max_rows} distinct documents; raise max_rows")
    real = len(documents)
    for value in synthetic_cnpjs(synthetic, seed=seed):
        documents[value] = None
    if len(documents) > max_rows:
        raise InputError(f"more than {max_rows} distinct documents; raise max_rows")

    errors = 0
    after: list[tuple[object, object]] = []
    for i, doc in enumerate(documents):
        try:
            after.append((i, fn(doc)))
        except ValueError:
            errors += 1
            after.append((i, None))
    rep = compare(enumerate(documents), after, k, max_rows=max_rows)
    return SimulationReport(
        document_type=k,
        transform=name,
        rows=rows,
        rows_ignored=ignored,
        documents=len(documents),
        synthetic=len(documents) - real,
        changed=rep.by_category["CHANGED"],
        invalidated=rep.valid_to_invalid,
        merged_documents=rep.collision_keys,
        merged_groups=rep.collision_groups,
        errors=errors,
    )
