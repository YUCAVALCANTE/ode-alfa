# Migração para o CNPJ alfanumérico

Desde julho de 2026 a Receita Federal emite CNPJs com letras nas 12 primeiras posições; os dois
dígitos verificadores continuam numéricos. CNPJs já existentes não mudam. O risco não está no
cálculo do DV, e sim em código e esquemas que tratam o CNPJ como número.

## Checklist

| Onde | Problema típico | O que fazer |
|---|---|---|
| Tipo da coluna | `BIGINT`, `NUMERIC`, `int64` | `CHAR(14)`/`VARCHAR(18)` ou `string`; migrar antes de receber CNPJs novos. |
| Leitura de arquivos | `pd.read_csv` infere número e perde zeros/letras | `dtype={"CNPJ": "string"}`; no Parquet, conferir o schema (`string`). |
| Limpeza | `re.sub(r"\D", "", cnpj)` apaga as letras | Remover só `.`, `/` e `-`; ou `cnpj.normalize`, que exige a máscara exata. |
| Conversões | `int(cnpj)`, `.astype(int)`, `CAST(... AS BIGINT)` | Remover. Identificador é texto (ADR 0001). |
| Zeros | `.zfill(14)` para "consertar" | Não reconstruir sem fonte autoritativa (ADR 0002). Rejeitar e investigar. |
| Validação | Regex `^\d{14}$` | `^[0-9A-Z]{12}[0-9]{2}$` (cru) ou `ode_alfa.cnpj.validate`. |
| Joins e chaves | Comparar versões com e sem máscara, maiúsculas e minúsculas | Comparar sempre a forma normalizada (crua, maiúscula). |
| Ordenação | Ordem numérica | A ordem passa a ser textual; não depender dela. |
| Interfaces | Campos de 14 dígitos com teclado numérico | Aceitar letras A–Z; normalizar caixa. |

## Exemplo com pandas

O núcleo do `ode-alfa` não depende de pandas. Ver [`examples/pandas_validacao.py`](../examples/pandas_validacao.py):

```python
import pandas as pd

from ode_alfa import cnpj

df = pd.read_csv("clientes.csv", dtype={"CNPJ": "string"})
resultados = df["CNPJ"].map(lambda x: cnpj.validate(None if pd.isna(x) else x))
df["cnpj_valido"] = resultados.map(lambda r: r.valid)
df["cnpj_motivo"] = resultados.map(lambda r: r.reason)
rejeitados = df[~df["cnpj_valido"]]
```

Preserve a coluna original (camada bronze), valide numa etapa seguinte e separe os rejeitados
em quarentena. Não use `astype(str)` depois de uma leitura numérica: o dado já foi perdido.

## Limites

- DV válido não prova que o CNPJ existe ou está ativo; isso exige consulta à Receita.
- O módulo 11 não detecta trocas de caracteres cujos valores diferem em múltiplo de 11
  (ex.: `6`↔`A`). Ver o README.

Fonte: [Perguntas e respostas sobre o CNPJ alfanumérico, Receita Federal](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/cnpj/cnpj-alfanumerico.pdf).
