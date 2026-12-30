# ode-alfa

[![PyPI](https://img.shields.io/pypi/v/ode-alfa)](https://pypi.org/project/ode-alfa/)
[![CI](https://github.com/YUCAVALCANTE/ode-alfa/actions/workflows/ci.yml/badge.svg)](https://github.com/YUCAVALCANTE/ode-alfa/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%E2%80%933.14-3776AB?logo=python&logoColor=white)
![License](https://img.shields.io/badge/license-Apache--2.0-blue)

**Offline validation of Brazilian CPF and CNPJ numbers, including the new alphanumeric CNPJ.**
**Validação offline de CPF e CNPJ brasileiros, inclusive o novo CNPJ alfanumérico.**

[English](#english) · [Português](#português)

First package of the [Open Data Engineering Toolkit](https://github.com/YUCAVALCANTE/open-data-engineering-toolkit).

```bash
pip install ode-alfa
```

## English

**CPF** (individual taxpayer ID) and **CNPJ** (company ID) are Brazil's federal tax identifiers.
Since July 2026 the Brazilian Federal Revenue Service (Receita Federal) issues CNPJs with letters
in the first 12 positions (e.g. `00.000.000/E08G-12`); the two check digits remain numeric. Code
that strips non-digits or stores the CNPJ as an integer now destroys data silently. `ode-alfa`
treats CPF and CNPJ as **text**, computes and checks the official modulo-11 check digits, and
tells you *why* a value was rejected.

- Pure Python, no required dependencies, no network access, fully typed.
- Does not fix identifiers, restore lost leading zeros, or say who a number belongs to.
- A correct check digit does **not** prove the CPF/CNPJ exists or is active.
- Verified step by step against the [official Receita Federal example](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/cnpj/cnpj-alfanumerico.pdf) (`12.ABC.345/01DE-35`).

### Quickstart

```python
from ode_alfa import cnpj, cpf

result = cnpj.validate("12.ABC.345/01DE-35")
assert result.valid
assert result.reason == "OK"

cpf.is_valid("123.456.789-09")  # True
cnpj.calculate_dv("00000000E08G")  # "12"

r = cnpj.validate("00.000.000/E08G-13")
r.valid, r.reason, r.expected_dv  # (False, "DV_MISMATCH", "12")

# Formatting is not validation.
cnpj.format("12ABC34501DE36")  # "12.ABC.345/01DE-36", even with a wrong check digit
```

### Contract

`validate` and `is_valid` never raise on bad input. `reason` is one of:

| `reason` | Meaning |
|---|---|
| `OK` | Format and check digits correct |
| `MISSING` | Value is `None` |
| `EXPECTED_ASCII_TEXT` | Not a `str`, or has non-ASCII characters (e.g. full-width digits) |
| `INVALID_FORMAT` | Neither the raw format nor the exact official mask |
| `REPEATED_SEQUENCE` | All characters identical (e.g. `111.111.111-11`) |
| `DV_MISMATCH` | Check digits do not match; `expected_dv` holds the correct ones |

`calculate_dv`, `normalize` and `format` raise `ValueError` (message = code only) on invalid
input; `normalize` and `format` do **not** check the digits. Full reference:
[docs/api.md](https://github.com/YUCAVALCANTE/ode-alfa/blob/main/docs/api.md).

### ETL and pandas

Read identifier columns as text (`dtype={"CNPJ": "string"}`), keep the raw column, treat
missing values explicitly and route rejected rows to quarantine. Do not call `astype(str)` after a
numeric read: the zeros and letters are already gone. See the
[CNPJ migration guide](https://github.com/YUCAVALCANTE/ode-alfa/blob/main/docs/migracao-cnpj.md) (Portuguese) and
[examples/pandas_validacao.py](https://github.com/YUCAVALCANTE/ode-alfa/blob/main/examples/pandas_validacao.py).

### Command line and privacy

```bash
ode-alfa validate cnpj 00.000.000/E08G-12   # prints only the reason: OK (exit code 0)
ode-alfa dv cnpj 00000000E08G               # 12
ode-alfa format cpf 12345678909             # prints the formatted identifier
cat ids.txt | ode-alfa validate cpf -       # one per line, keeps CPFs out of shell history
```

Exit codes: 0 valid, 1 invalid, 2 input error. `validate` never echoes the identifier; `format`
and `dv` print what you asked for. `Validation.normalized` is kept out of `repr`, so logging a
result does not leak a CPF. Details: [privacy review](https://github.com/YUCAVALCANTE/ode-alfa/blob/main/docs/privacidade.md) (Portuguese).

### Batch, CSV and Parquet

```bash
ode-alfa batch cnpj clients.csv --column CNPJ --summary report.json
pip install "ode-alfa[parquet]"  # optional extra for Parquet
ode-alfa batch cnpj clients.parquet --column CNPJ --summary report.json
```

```python
from ode_alfa import batch

summary = batch.validate_many(["12.ABC.345/01DE-35", None], "cnpj")
summary.total, summary.valid, summary.by_reason["MISSING"]  # (2, 1, 1)
```

Streaming (constant memory), columns read as text, numeric Parquet columns rejected before
reading, a versioned JSON report with no identifiers, and exit codes 0/1/2 (2 = incomplete run).
About 45–50k rows/s on a laptop. Details: [docs/batch.md](https://github.com/YUCAVALCANTE/ode-alfa/blob/main/docs/batch.md).

### Audit: legacy code and migrations

```bash
ode-alfa scan ./src --output findings.json  # int(cnpj), re.sub(r"\D", "", cnpj), zfill...
ode-alfa audit cnpj before.csv after.csv --key CLIENT_ID --column CNPJ --summary migration.json
```

`scan` parses Python with `ast` (never imports or runs it) and reports destructive handling of
identifiers (rules ODE001–ODE008) with file, line and confidence, never source text. `audit`
pairs two versions of a table by a stable key and counts unchanged, format-only and changed
values, lost validity and collisions, without printing documents. Both are review tools: they
do not fix code or data. Details: [docs/auditoria.md](https://github.com/YUCAVALCANTE/ode-alfa/blob/main/docs/auditoria.md).

### Dry run, SQL and access keys (0.4)

```bash
ode-alfa simulate cnpj clients.csv --column CNPJ   # how many companies would \D cleaning merge?
ode-alfa simulate cnpj --synthetic 10000           # same question, with generated CNPJs
pip install "ode-alfa[sql]"
ode-alfa scan . --sql --dialect tsql --format sarif --output ode-alfa.sarif
ode-alfa validate chave 52060433009911002506550120000007800267301615  # NF-e access key
```

Synthetic CNPJs are uniform random draws: they show that a clean-up is unsafe, not the real rate.

### Known limitation

With alphanumeric CNPJs, modulo 11 cannot detect swapping a character for another whose value
differs by a multiple of 11 (e.g. `6`↔`A`, `A`↔`L`). This is a property of the official rule.

### References

[Receita Federal FAQ](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/cnpj/cnpj-alfanumerico.pdf) · [conformance tests](https://github.com/YUCAVALCANTE/ode-alfa/blob/main/tests/test_conformidade_rfb.py) ·
[ADRs](https://github.com/YUCAVALCANTE/ode-alfa/blob/main/docs/adr) · [comparison with validate-docbr](https://github.com/YUCAVALCANTE/ode-alfa/blob/main/docs/comparacao-validate-docbr.md) ·
[changelog](https://github.com/YUCAVALCANTE/ode-alfa/blob/main/CHANGELOG.md)

### Roadmap

- **Implemented (0.1):** core validation, CLI, official-example conformance, property tests.
- **Implemented (0.2):** streaming batch API, CSV and optional Parquet adapters, JSON quality report.
- **Implemented (0.3):** static scanner for destructive casts/regexes and before/after migration audit.
- **Implemented (0.4):** clean-up dry run, collisions between invalid values, SQL scanning, SARIF, access keys.
- **Next:** notebook scanning, larger-than-memory audit, benchmark on the public Receita registry.

## Português

**CPF** e **CNPJ** são os identificadores federais de pessoas físicas e jurídicas. Desde julho de
2026 a Receita Federal emite CNPJs com letras nas 12 primeiras posições (ex.:
`00.000.000/E08G-12`); os dois dígitos verificadores continuam numéricos. Códigos que removem
tudo que não é dígito ou guardam o CNPJ como número inteiro passam a destruir dados sem erro. O
`ode-alfa` trata CPF e CNPJ como **texto**, calcula e confere os dígitos verificadores pelo
módulo 11 oficial e explica *por que* um valor foi rejeitado.

- Python puro, sem dependências obrigatórias, sem acesso à rede, com tipagem completa.
- Não corrige identificadores, não reconstrói zeros perdidos e não diz a quem um número pertence.
- Um DV correto **não** prova que o CPF/CNPJ existe ou está ativo.
- Conferido passo a passo com o [exemplo oficial da Receita Federal](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/cnpj/cnpj-alfanumerico.pdf) (`12.ABC.345/01DE-35`).

### Início rápido

```python
from ode_alfa import cnpj, cpf

resultado = cnpj.validate("12.ABC.345/01DE-35")
assert resultado.valid
assert resultado.reason == "OK"

cpf.is_valid("123.456.789-09")  # True
cnpj.calculate_dv("00000000E08G")  # "12"

r = cnpj.validate("00.000.000/E08G-13")
r.valid, r.reason, r.expected_dv  # (False, "DV_MISMATCH", "12")

# Formatação não é validação.
cnpj.format("12ABC34501DE36")  # "12.ABC.345/01DE-36", mesmo com DV incorreto
```

### Contrato

`validate` e `is_valid` nunca lançam exceção para entrada ruim. `reason` é um destes:

| `reason` | Significado |
|---|---|
| `OK` | Formato e dígitos corretos |
| `MISSING` | Valor `None` |
| `EXPECTED_ASCII_TEXT` | Não é `str`, ou tem caracteres fora do ASCII (ex.: dígitos de largura total) |
| `INVALID_FORMAT` | Nem o formato cru nem a máscara oficial exata |
| `REPEATED_SEQUENCE` | Todos os caracteres iguais (ex.: `111.111.111-11`) |
| `DV_MISMATCH` | DV não confere; `expected_dv` traz os corretos |

`calculate_dv`, `normalize` e `format` lançam `ValueError` (mensagem = só o código) para entrada
inválida; `normalize` e `format` **não** conferem o DV. Referência completa:
[docs/api.md](https://github.com/YUCAVALCANTE/ode-alfa/blob/main/docs/api.md).

### ETL e pandas

Leia colunas de identificador como texto (`dtype={"CNPJ": "string"}`), preserve a coluna bruta,
trate ausentes explicitamente e separe os rejeitados em quarentena. Não use `astype(str)` depois
de uma leitura numérica: zeros e letras já foram perdidos. Ver o
[guia de migração do CNPJ](https://github.com/YUCAVALCANTE/ode-alfa/blob/main/docs/migracao-cnpj.md) e
[examples/pandas_validacao.py](https://github.com/YUCAVALCANTE/ode-alfa/blob/main/examples/pandas_validacao.py).

### Linha de comando e privacidade

```bash
ode-alfa validate cnpj 00.000.000/E08G-12   # imprime só o motivo: OK (código de saída 0)
ode-alfa dv cnpj 00000000E08G               # 12
ode-alfa format cpf 12345678909             # imprime o identificador formatado
cat cpfs.txt | ode-alfa validate cpf -      # um por linha, sem CPF no histórico do shell
```

Saída: 0 válido, 1 inválido, 2 erro de entrada. `validate` nunca ecoa o identificador; `format` e
`dv` imprimem o que foi pedido. `Validation.normalized` fica fora do `repr`, então registrar um
resultado em log não vaza CPF. Detalhes em [docs/privacidade.md](https://github.com/YUCAVALCANTE/ode-alfa/blob/main/docs/privacidade.md).

### Lote, CSV e Parquet

```bash
ode-alfa batch cnpj clientes.csv --column CNPJ --summary relatorio.json
pip install "ode-alfa[parquet]"  # extra opcional para Parquet
ode-alfa batch cnpj clientes.parquet --column CNPJ --summary relatorio.json
```

```python
from ode_alfa import batch

resumo = batch.validate_many(["12.ABC.345/01DE-35", None], "cnpj")
resumo.total, resumo.valid, resumo.by_reason["MISSING"]  # (2, 1, 1)
```

Streaming (memória constante), colunas lidas como texto, coluna Parquet numérica rejeitada antes
da leitura, relatório JSON versionado sem identificadores e códigos de saída 0/1/2 (2 = execução
incompleta). Cerca de 45–50 mil linhas/s num notebook. Detalhes em [docs/batch.md](https://github.com/YUCAVALCANTE/ode-alfa/blob/main/docs/batch.md).

### Auditoria: código legado e migrações

```bash
ode-alfa scan ./src --output achados.json  # int(cnpj), re.sub(r"\D", "", cnpj), zfill...
ode-alfa audit cnpj antes.csv depois.csv --key ID_CLIENTE --column CNPJ --summary migracao.json
```

`scan` lê o código Python com `ast` (sem importar nem executar) e aponta tratamentos destrutivos
de identificadores (regras ODE001–ODE008) com arquivo, linha e confiança, nunca o trecho de
código. `audit` pareia duas versões de uma tabela por uma chave estável e conta valores
inalterados, só de formatação e alterados, perdas de validade e colisões, sem imprimir
documentos. As duas são ferramentas de revisão: não corrigem código nem dados. Detalhes em
[docs/auditoria.md](https://github.com/YUCAVALCANTE/ode-alfa/blob/main/docs/auditoria.md).

### Como o DV é calculado

Módulo 11: `S = Σ valor × peso`, `r = S mod 11`, DV = 0 se `r < 2`, senão `11 − r`. No CNPJ,
`valor = código ASCII − 48` (0–9 mantêm o valor; A–Z valem 17–42). O DV1 entra na base antes do
cálculo do DV2.

| | Pesos |
|---|---|
| CPF DV1 / DV2 | 10…2 / 11…2 |
| CNPJ DV1 | 5 4 3 2 9 8 7 6 5 4 3 2 |
| CNPJ DV2 | 6 5 4 3 2 9 8 7 6 5 4 3 2 |

### Ensaio, SQL e chave de acesso (0.4)

```bash
ode-alfa simulate cnpj clientes.csv --column CNPJ  # quantas empresas a limpeza com \D fundiria?
ode-alfa simulate cnpj --synthetic 10000           # a mesma pergunta, com CNPJs gerados
pip install "ode-alfa[sql]"
ode-alfa scan . --sql --dialect tsql --format sarif --output ode-alfa.sarif
ode-alfa validate chave 52060433009911002506550120000007800267301615  # chave da NF-e
```

Os CNPJs sintéticos são sorteios uniformes: mostram que a limpeza é insegura, não a taxa real.

### Limitação conhecida

No CNPJ alfanumérico, o módulo 11 não detecta a troca de um caractere por outro cujo valor
difere em múltiplo de 11 (por exemplo `6`↔`A`, `7`↔`B`, `A`↔`L`). É uma propriedade da regra
oficial, não do pacote, e está coberta por teste de propriedade.

### Referências

[Perguntas e respostas da Receita Federal](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/cnpj/cnpj-alfanumerico.pdf) ·
[testes de conformidade](https://github.com/YUCAVALCANTE/ode-alfa/blob/main/tests/test_conformidade_rfb.py) · [ADRs](https://github.com/YUCAVALCANTE/ode-alfa/blob/main/docs/adr) ·
[comparação com o validate-docbr](https://github.com/YUCAVALCANTE/ode-alfa/blob/main/docs/comparacao-validate-docbr.md) ·
[changelog](https://github.com/YUCAVALCANTE/ode-alfa/blob/main/CHANGELOG.md)

### Roadmap

- **Implementado (0.1):** validação, CLI, conformidade com o exemplo oficial, testes de propriedade.
- **Implementado (0.2):** API de lote em streaming, adaptadores CSV e Parquet (opcional), relatório JSON.
- **Implementado (0.3):** scanner estático de conversões e regex destrutivas e auditoria de migração.
- **Implementado (0.4):** ensaio de limpeza, colisão entre valores inválidos, SQL, SARIF, chave de acesso.
- **Próximos:** scanner de notebooks, auditoria além da memória, benchmark com o cadastro público da Receita.

Privacidade: não use CPF real em issues, testes ou exemplos. Ver [SECURITY.md](https://github.com/YUCAVALCANTE/ode-alfa/blob/main/SECURITY.md).
Licença Apache-2.0 · Autor: [Yury Cavalcante](https://yucavalcante.com).
