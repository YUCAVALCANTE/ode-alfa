"""ode-alfa: offline CPF and CNPJ (numeric and alphanumeric) check-digit validation."""

from . import cnpj, cpf, nfe_key
from ._core import Validation

__version__ = "0.4.0"
__all__ = ["Validation", "__version__", "cnpj", "cpf", "nfe_key"]
