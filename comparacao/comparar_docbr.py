"""Compara ode-alfa e validate-docbr nos mesmos casos (issue #7).

Uso: pip install validate-docbr ode-alfa && python comparacao/comparar_docbr.py
Imprime uma tabela Markdown. Os CPFs são sintéticos (gerados para teste), nunca reais.
"""

from __future__ import annotations

from importlib.metadata import version

from validate_docbr import CNPJ, CPF

from ode_alfa import cnpj, cpf

# "11144477735" com dígitos de largura total (U+FF10...).
LARGURA_TOTAL = "".join(chr(0xFF10 + int(c)) for c in "11144477735")

CASOS: list[tuple[str, str, object, str]] = [
    # (documento, descrição, entrada, resultado esperado pela regra oficial)
    ("cpf", "válido, sem máscara", "11144477735", "válido"),
    ("cpf", "válido, com máscara", "111.444.777-35", "válido"),
    ("cpf", "válido, começa com zero", "01234567890", "válido"),
    ("cpf", "DV errado", "11144477736", "inválido"),
    ("cpf", "sequência repetida", "11111111111", "inválido"),
    ("cpf", "máscara fora do padrão", "111.444.77735", "inválido"),
    ("cpf", "espaços nas pontas", " 11144477735 ", "válido"),
    ("cpf", "como int (zero perdido)", 1234567890, "inválido"),
    ("cpf", "dígitos de largura total", LARGURA_TOTAL, "inválido"),
    ("cpf", "10 dígitos", "1114447773", "inválido"),
    ("cnpj", "numérico válido", "11222333000181", "válido"),
    ("cnpj", "numérico com máscara", "11.222.333/0001-81", "válido"),
    ("cnpj", "alfanumérico oficial (RFB)", "12ABC34501DE35", "válido"),
    ("cnpj", "alfanumérico com máscara", "12.ABC.345/01DE-35", "válido"),
    ("cnpj", "alfanumérico minúsculo", "12abc34501de35", "válido"),
    ("cnpj", "alfanumérico DV errado", "12ABC34501DE36", "inválido"),
    ("cnpj", "letra na posição do DV", "12ABC34501DE3A", "inválido"),
    ("cnpj", "sequência repetida", "00000000000000", "inválido"),
    ("cnpj", "13 caracteres", "1222333000181", "inválido"),
    ("cnpj", "caractere fora de A-Z (Ç)", "12ÇBC34501DE35", "inválido"),
]


def docbr(doc: str, valor: object) -> str:
    v = CPF() if doc == "cpf" else CNPJ()
    try:
        return "válido" if v.validate(valor) else "inválido"  # type: ignore[arg-type]
    except Exception as exc:
        return f"exceção ({type(exc).__name__})"


def alfa(doc: str, valor: object) -> str:
    r = (cpf if doc == "cpf" else cnpj).validate(valor)
    return "válido" if r.valid else f"inválido ({r.reason})"


print(f"ode-alfa {version('ode-alfa')} x validate-docbr {version('validate-docbr')}\n")
print("| Documento | Caso | Esperado | ode-alfa | validate-docbr |")
print("|---|---|---|---|---|")
for doc, desc, valor, esperado in CASOS:
    a, b = alfa(doc, valor), docbr(doc, valor)
    a, b = (r if r.split()[0] == esperado else f"**{r}**" for r in (a, b))
    print(f"| {doc.upper()} | {desc} | {esperado} | {a} | {b} |")
