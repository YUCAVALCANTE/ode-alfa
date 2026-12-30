"""CNPJ public API."""

from __future__ import annotations

from . import _core
from ._core import Validation

__all__ = ["calculate_dv", "format", "is_valid", "normalize", "validate"]


def calculate_dv(base: object) -> str:
    """Return the two check digits of a CNPJ base. Raises ``ValueError`` for an invalid base."""
    return _core.calculate_dv(base, "cnpj")


def normalize(value: object) -> str:
    """Return the CNPJ without mask. Raises ``ValueError`` for invalid text or format."""
    return _core.normalize(value, "cnpj")


def validate(value: object) -> Validation:
    """Return a structured :class:`Validation` (never raises for bad input)."""
    return _core.validate(value, "cnpj")


def is_valid(value: object) -> bool:
    """``True`` only for a well-formed CNPJ with matching check digits."""
    return _core.check(value, "cnpj")[0] == "OK"


def format(value: object) -> str:
    """Apply the official CNPJ mask. Formatting does not imply validity."""
    return _core.format_id(value, "cnpj")
