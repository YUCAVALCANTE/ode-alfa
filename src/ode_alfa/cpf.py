"""CPF public API."""

from __future__ import annotations

from . import _core
from ._core import Validation

__all__ = ["calculate_dv", "format", "is_valid", "normalize", "validate"]


def calculate_dv(base: object) -> str:
    """Return the two check digits of a CPF base. Raises ``ValueError`` for an invalid base."""
    return _core.calculate_dv(base, "cpf")


def normalize(value: object) -> str:
    """Return the CPF without mask. Raises ``ValueError`` for invalid text or format."""
    return _core.normalize(value, "cpf")


def validate(value: object) -> Validation:
    """Return a structured :class:`Validation` (never raises for bad input)."""
    return _core.validate(value, "cpf")


def is_valid(value: object) -> bool:
    """``True`` only for a well-formed CPF with matching check digits."""
    return _core.check(value, "cpf")[0] == "OK"


def format(value: object) -> str:
    """Apply the official CPF mask. Formatting does not imply validity."""
    return _core.format_id(value, "cpf")
