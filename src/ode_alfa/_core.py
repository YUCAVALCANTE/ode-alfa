"""Local mathematical validation of Brazilian identifiers (CPF and CNPJ).

Identifiers are always handled as text: CNPJ may contain letters since July 2026 and
both documents may start with zeros. Nothing here touches the network.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from operator import mul
from typing import Literal

Kind = Literal["cpf", "cnpj"]

Reason = Literal[
    "OK",
    "MISSING",
    "EXPECTED_ASCII_TEXT",
    "INVALID_FORMAT",
    "REPEATED_SEQUENCE",
    "DV_MISMATCH",
]

_RAW = {"cpf": re.compile(r"[0-9]{11}"), "cnpj": re.compile(r"[A-Z0-9]{12}[0-9]{2}")}
_MASK = {
    "cpf": re.compile(r"[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}"),
    "cnpj": re.compile(r"[A-Z0-9]{2}\.[A-Z0-9]{3}\.[A-Z0-9]{3}/[A-Z0-9]{4}-[0-9]{2}"),
}
_BASE = {"cpf": re.compile(r"[0-9]{9}"), "cnpj": re.compile(r"[A-Z0-9]{12}")}
_WEIGHTS: dict[Kind, tuple[Sequence[int], Sequence[int]]] = {
    "cpf": ((10, 9, 8, 7, 6, 5, 4, 3, 2), (11, 10, 9, 8, 7, 6, 5, 4, 3, 2)),
    "cnpj": ((5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2), (6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)),
}


@dataclass(frozen=True, slots=True)
class Validation:
    """Structured result of a validation.

    ``normalized`` holds the full identifier. It is left out of ``repr``/``str`` so that logging a
    result does not leak a CPF; read the attribute explicitly when you need it.
    """

    valid: bool
    normalized: str | None = field(repr=False)
    reason: Reason
    expected_dv: str | None = None

    def __bool__(self) -> bool:
        return self.valid


def _text(value: object) -> str:
    if not isinstance(value, str) or not value.isascii():
        raise ValueError("EXPECTED_ASCII_TEXT")
    return value


def normalize(value: object, kind: Kind) -> str:
    """Return the identifier without mask, upper case.

    Accepts raw text or the exact official mask; anything else raises ``ValueError``.
    """
    s = _text(value).strip().upper()
    if _RAW[kind].fullmatch(s):
        return s
    if _MASK[kind].fullmatch(s):
        return s.replace(".", "").replace("/", "").replace("-", "")
    raise ValueError("INVALID_FORMAT")


# CNPJ rule: character value = ASCII - 48 (0-9 keep their value, A-Z become 17-42). Subtracting
# 48 from every character is the same as subtracting 48 * sum(weights) from the weighted sum.
_OFFSETS: dict[Kind, tuple[int, int]] = {
    k: (48 * sum(w1), 48 * sum(w2)) for k, (w1, w2) in _WEIGHTS.items()
}
_DIGIT = "00987654321"  # remainder -> check digit: 0 and 1 give 0, r gives 11 - r


def _dv(base: str, kind: Kind) -> str:
    """Check digits of a base whose format was already verified."""
    w1, w2 = _WEIGHTS[kind]
    o1, o2 = _OFFSETS[kind]
    d1 = _DIGIT[(sum(map(mul, base.encode(), w1)) - o1) % 11]
    return d1 + _DIGIT[(sum(map(mul, (base + d1).encode(), w2)) - o2) % 11]


def calculate_dv(base: object, kind: Kind) -> str:
    """Return the two check digits for a 9-character CPF base or a 12-character CNPJ base."""
    s = _text(base).upper()
    if not _BASE[kind].fullmatch(s):
        raise ValueError("INVALID_BASE")
    return _dv(s, kind)


def check(value: object, kind: Kind) -> tuple[Reason, str | None, str | None]:
    """``(reason, normalized, expected_dv)``: ``validate`` without building an object."""
    if value is None:
        return "MISSING", None, None
    try:
        s = normalize(value, kind)
    except ValueError as exc:
        ascii_error = str(exc) == "EXPECTED_ASCII_TEXT"
        return ("EXPECTED_ASCII_TEXT" if ascii_error else "INVALID_FORMAT"), None, None
    dv = _dv(s[:-2], kind)
    if s == s[0] * len(s):
        return "REPEATED_SEQUENCE", s, dv
    return ("OK" if s[-2:] == dv else "DV_MISMATCH"), s, dv


def validate(value: object, kind: Kind) -> Validation:
    """Validate format and check digits. Never raises for bad input: the reason explains it."""
    reason, normalized, dv = check(value, kind)
    return Validation(reason == "OK", normalized, reason, dv)


def format_id(value: object, kind: Kind) -> str:
    """Apply the official mask. Formatting does not imply validity."""
    s = normalize(value, kind)
    if kind == "cpf":
        return f"{s[:3]}.{s[3:6]}.{s[6:9]}-{s[9:]}"
    return f"{s[:2]}.{s[2:5]}.{s[5:8]}/{s[8:12]}-{s[12:]}"
