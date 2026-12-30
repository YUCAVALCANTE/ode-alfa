"""Access key (*chave de acesso*) of Brazilian electronic fiscal documents: NF-e, NFC-e, CT-e...

The 44-character key embeds the issuer's CNPJ in positions 7 to 20, so since 2026 it may contain
letters there (``[0-9]{6}[A-Z0-9]{12}[0-9]{26}``, joint technical note DFe 2025.001). The check
digit is modulo 11 with weights 2 to 9 from right to left; characters are worth ASCII - 48.

Only format and check digit are verified: a valid key does not prove that the document exists.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import _core
from ._core import Reason

__all__ = ["KeyValidation", "calculate_dv", "is_valid", "issuer_cnpj", "normalize", "validate"]

_RAW = re.compile(r"[0-9]{6}[A-Z0-9]{12}[0-9]{26}")
_BASE = re.compile(r"[0-9]{6}[A-Z0-9]{12}[0-9]{25}")
_GROUPED = re.compile(r"[A-Z0-9]{4}(?: [A-Z0-9]{4}){10}")  # as printed on the DANFE


@dataclass(frozen=True, slots=True)
class KeyValidation:
    """``reason`` uses the same codes as CPF and CNPJ. ``normalized`` stays out of ``repr``."""

    valid: bool
    normalized: str | None = field(repr=False)
    reason: Reason
    expected_dv: str | None = None

    def __bool__(self) -> bool:
        return self.valid


def normalize(value: object) -> str:
    """Return the 44 characters, upper case. Accepts raw text or eleven groups of four."""
    s = _core._text(value).strip().upper()
    if _GROUPED.fullmatch(s):
        s = s.replace(" ", "")
    if not _RAW.fullmatch(s):
        raise ValueError("INVALID_FORMAT")
    return s


def calculate_dv(base: object) -> str:
    """Return the check digit of the first 43 characters. Raises ``ValueError`` if malformed."""
    s = _core._text(base).upper()
    if not _BASE.fullmatch(s):
        raise ValueError("INVALID_BASE")
    r = sum((ord(c) - 48) * (2 + i % 8) for i, c in enumerate(reversed(s))) % 11
    return str(0 if r < 2 else 11 - r)


def validate(value: object) -> KeyValidation:
    """Validate format and check digit. Never raises for bad input."""
    if value is None:
        return KeyValidation(False, None, "MISSING")
    try:
        s = normalize(value)
    except ValueError as exc:
        reason: Reason = (
            "EXPECTED_ASCII_TEXT" if str(exc) == "EXPECTED_ASCII_TEXT" else "INVALID_FORMAT"
        )
        return KeyValidation(False, None, reason)
    dv = calculate_dv(s[:-1])
    ok = s[-1] == dv
    return KeyValidation(ok, s, "OK" if ok else "DV_MISMATCH", dv)


def is_valid(value: object) -> bool:
    """``True`` only for a well-formed key with a matching check digit."""
    return validate(value).valid


def issuer_cnpj(value: object) -> str | None:
    """CNPJ in positions 7 to 20, or ``None`` when that field is not a valid CNPJ.

    ``None`` is not an error: some keys carry the CPF of an individual issuer in that field.
    Raises ``ValueError`` for a malformed key.
    """
    r = _core.validate(normalize(value)[6:20], "cnpj")
    return r.normalized if r.valid else None
