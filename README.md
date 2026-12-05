# ode-alfa

[![CI](https://github.com/YUCAVALCANTE/ode-alfa/actions/workflows/ci.yml/badge.svg)](https://github.com/YUCAVALCANTE/ode-alfa/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%E2%80%933.14-3776AB?logo=python&logoColor=white)
![Licença](https://img.shields.io/badge/licen%C3%A7a-Apache--2.0-blue)
![Status](https://img.shields.io/badge/status-em%20desenvolvimento-orange)

**Validação matemática offline de CPF e CNPJ, inclusive o CNPJ alfanumérico.**
Primeiro pacote do [Open Data Engineering Toolkit](https://github.com/YUCAVALCANTE/open-data-engineering-toolkit).

> **Status:** em desenvolvimento (ciclo de 07/12 a 20/12/2026). Ainda não publicado no PyPI;
> instale a partir do código. A API pode mudar até a v0.1.0.

## Por que existe

Desde julho de 2026 o CNPJ pode ter letras (a Receita Federal anunciou a primeira inscrição
alfanumérica, `00.000.000/E08G-12`, em 31/07/2026). Códigos que removem tudo que não é dígito ou
guardam o CNPJ como número inteiro passam a destruir dados sem erro. O `ode-alfa` trata CPF e CNPJ
sempre como **texto**, calcula e confere os dígitos verificadores pelo módulo 11 oficial e explica
por que um valor foi rejeitado.

- Sem dependências e sem acesso à rede: a validação é só matemática.
- Não corrige identificadores, não reconstrói zeros perdidos e não diz a quem um número pertence.
- Um DV correto **não** prova que o CPF/CNPJ existe ou está ativo.
- No CNPJ alfanumérico, o módulo 11 não detecta a troca de um caractere por outro cujo valor
  difere em múltiplo de 11 (por exemplo `6`↔`A`, `7`↔`B`, `8`↔`C`, `9`↔`D`, `A`↔`L`). É uma
  propriedade da regra oficial, não do pacote; o teste `test_troca_de_um_caractere` a documenta.

## Instalação

```bash
pip install ode-alfa
```

## Uso

```python
from ode_alfa import cpf, cnpj

cpf.calculate_dv("123456789")  # "09"
cpf.is_valid("123.456.789-09")  # True

cnpj.calculate_dv("00000000E08G")  # "12"
cnpj.is_valid("00.000.000/E08G-12")  # True
cnpj.format("00000000E08G12")  # "00.000.000/E08G-12"
cnpj.normalize("00.000.000/e08g-12")  # "00000000E08G12"

r = cnpj.validate("00.000.000/E08G-13")
r.valid, r.reason, r.expected_dv  # (False, "DV_MISMATCH", "12")
```

`validate` nunca lança exceção para entrada ruim; o motivo vem em `reason`:

| `reason` | Significado |
|---|---|
| `OK` | Formato e dígitos corretos |
| `MISSING` | `None` |
| `EXPECTED_ASCII_TEXT` | Não é texto, ou tem caracteres fora do ASCII (ex.: dígitos de largura total) |
| `INVALID_FORMAT` | Nem o formato cru nem a máscara oficial exata |
| `REPEATED_SEQUENCE` | Todos os caracteres iguais (ex.: `111.111.111-11`) |
| `DV_MISMATCH` | Dígitos verificadores não conferem; `expected_dv` traz os corretos |

`calculate_dv`, `normalize` e `format` lançam `ValueError` para entrada inválida.

## Linha de comando

```bash
ode-alfa validate cnpj 00.000.000/E08G-12     # OK (código de saída 0)
ode-alfa dv cnpj 00000000E08G                 # 12
ode-alfa format cpf 12345678909               # 123.456.789-09
cat cpfs.txt | ode-alfa validate cpf -        # um por linha, sem expor CPF no histórico
```

A CLI imprime só o motivo, nunca o identificador. Saída: 0 válido, 1 inválido, 2 erro de entrada.
Detalhes em [docs/privacidade.md](docs/privacidade.md).

## Como o DV é calculado

Módulo 11: `S = Σ valor × peso`, `r = S mod 11`, DV = 0 se `r < 2`, senão `11 − r`. No CNPJ,
`valor = código ASCII − 48` (0–9 mantêm o valor; A–Z valem 17–42). O DV1 entra na base antes do
cálculo do DV2.

| | Pesos |
|---|---|
| CPF DV1 / DV2 | 10…2 / 11…2 |
| CNPJ DV1 | 5 4 3 2 9 8 7 6 5 4 3 2 |
| CNPJ DV2 | 6 5 4 3 2 9 8 7 6 5 4 3 2 |

O exemplo oficial da Receita Federal (`12.ABC.345/01DE-35`, somas 459 e 424) é verificado passo a
passo em `tests/test_conformidade_rfb.py`.

## Comparação com o validate-docbr

Os dois concordam em todos os dígitos verificadores, inclusive no CNPJ alfanumérico, e têm
desempenho parecido. O `ode-alfa` se diferencia pelo contrato de entrada (motivo estruturado,
máscara estrita, recusa de `int`) e pela CLI que não expõe o identificador. Casos, números e
conclusão em [docs/comparacao-validate-docbr.md](docs/comparacao-validate-docbr.md).

## Roadmap

- **v0.1** (05/12/2026): núcleo, CLI, conformidade com o exemplo oficial da Receita, comparação com o `validate-docbr`, revisão de privacidade, publicação.
- **v0.2:** adaptadores de lote CSV/Parquet, relatório de motivos e benchmark com o cadastro público da Receita.
- **v0.3:** scanner de código (casts numéricos e regex destrutivas) e auditoria de colisões.

Privacidade: não use CPF real em issues, testes ou exemplos. Ver [SECURITY.md](SECURITY.md).

---

*English:* offline check-digit validation for Brazilian CPF and CNPJ, including the alphanumeric
CNPJ introduced in 2026. Pure Python, no dependencies, typed, never treats identifiers as integers.
