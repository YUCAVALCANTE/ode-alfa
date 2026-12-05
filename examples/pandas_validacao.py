"""Validação de uma coluna de CNPJ com pandas (exemplo; pandas não é dependência do ode-alfa).

Uso: pip install pandas ode-alfa && python examples/pandas_validacao.py clientes.csv CNPJ
"""

from __future__ import annotations

import sys

import pandas as pd

from ode_alfa import cnpj

arquivo, coluna = sys.argv[1], sys.argv[2]
df = pd.read_csv(arquivo, dtype={coluna: "string"})  # nunca deixar o pandas inferir número
resultados = df[coluna].map(lambda x: cnpj.validate(None if pd.isna(x) else x))
df[f"{coluna}_valido"] = resultados.map(lambda r: r.valid)
df[f"{coluna}_motivo"] = resultados.map(lambda r: r.reason)
print(df[f"{coluna}_motivo"].value_counts().to_string())
