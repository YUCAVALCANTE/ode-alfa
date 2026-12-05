"""ode-alfa: offline CPF and CNPJ (numeric and alphanumeric) check-digit validation."""

from . import cnpj, cpf
from ._core import Validation

__version__ = "0.2.0"
__all__ = ["Validation", "__version__", "cnpj", "cpf"]
