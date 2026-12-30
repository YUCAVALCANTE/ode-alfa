# Referência da API / API reference

Módulos `ode_alfa.cpf` e `ode_alfa.cnpj` expõem as mesmas cinco funções. Todas aceitam `object`
e tratam o identificador como **texto ASCII**: nenhum valor é convertido para número.

The `ode_alfa.cpf` and `ode_alfa.cnpj` modules expose the same five functions. All accept `object`
and treat the identifier as **ASCII text**: nothing is ever converted to a number.

| Função | Entrada | Saída | Exceção |
|---|---|---|---|
| `calculate_dv(base)` | Base sem DV: 9 dígitos (CPF) ou 12 caracteres `0-9A-Z` (CNPJ). Aceita minúsculas. | `str` com os 2 DVs | `ValueError("EXPECTED_ASCII_TEXT")`, `ValueError("INVALID_BASE")` |
| `normalize(value)` | Formato cru ou máscara oficial **exata**; espaços nas pontas são removidos. | Identificador cru, em maiúsculas | `ValueError("EXPECTED_ASCII_TEXT")`, `ValueError("INVALID_FORMAT")` |
| `format(value)` | O mesmo que `normalize`. | Identificador com a máscara oficial | As mesmas de `normalize` |
| `validate(value)` | Qualquer objeto. | `Validation` | Nunca lança para entrada ruim |
| `is_valid(value)` | Qualquer objeto. | `bool` (`validate(value).valid`) | Nunca lança para entrada ruim |

`normalize` e `format` **não conferem o DV** / do **not** check the check digits:

```python
from ode_alfa import cnpj

cnpj.format("12ABC34501DE36")  # "12.ABC.345/01DE-36" (DV errado / wrong DV)
cnpj.is_valid("12ABC34501DE36")  # False
```

## `Validation`

Dataclass imutável / immutable dataclass:

| Campo | Tipo | Conteúdo |
|---|---|---|
| `valid` | `bool` | `True` só com formato e DV corretos. `bool(result)` é o mesmo valor. |
| `reason` | `str` | Um dos seis códigos abaixo / one of the six codes below. |
| `normalized` | `str \| None` | Identificador cru, quando o formato foi aceito. **Fora do `repr`.** |
| `expected_dv` | `str \| None` | DVs corretos para a base, quando o formato foi aceito. |

| `reason` | Português | English |
|---|---|---|
| `OK` | Formato e DV corretos | Format and check digits correct |
| `MISSING` | Valor `None` | Value is `None` |
| `EXPECTED_ASCII_TEXT` | Não é `str`, ou tem caracteres fora do ASCII | Not a `str`, or has non-ASCII characters |
| `INVALID_FORMAT` | Nem formato cru nem máscara oficial exata | Neither raw format nor the exact official mask |
| `REPEATED_SEQUENCE` | Todos os caracteres iguais | All characters identical |
| `DV_MISMATCH` | DV não confere; ver `expected_dv` | Check digits do not match; see `expected_dv` |

Os motivos são excludentes e avaliados nessa ordem. / Reasons are mutually exclusive and checked
in this order.

## CLI

```
ode-alfa {validate,dv,format} {cpf,cnpj} VALOR|-
```

| Comando | Imprime | Código de saída |
|---|---|---|
| `validate` | Só o `reason` | 0 válido, 1 inválido, 2 erro de entrada |
| `dv` | Os 2 DVs | 0, ou 2 com base inválida |
| `format` | O identificador com máscara | 0, ou 2 com formato inválido |

Com `-`, lê um valor por linha da entrada padrão / with `-`, reads one value per line from stdin.

## Chave de acesso / Access key (`ode_alfa.nfe_key`, 0.4.0)

Chave de 44 posições dos documentos fiscais eletrônicos (NF-e, NFC-e, CT-e...), com CNPJ
alfanumérico nas posições 7 a 20, conforme a Nota Técnica Conjunta DFe 2025.001.

| Função | Comportamento |
|---|---|
| `validate(value)` | `KeyValidation` com `valid`, `reason`, `expected_dv` e `normalized` (fora do `repr`) |
| `is_valid(value)` | `True` só com formato e DV corretos |
| `calculate_dv(base)` | DV das 43 primeiras posições |
| `normalize(value)` | Aceita texto corrido ou onze grupos de quatro |
| `issuer_cnpj(value)` | CNPJ do emitente, ou `None` se o campo não traz CNPJ válido (ex.: emitente com CPF) |

Uma chave válida não prova que o documento existe.
