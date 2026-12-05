# Lote, CSV, Parquet e relatório JSON / Batch, CSV, Parquet and JSON report

Disponível a partir da 0.2.0 / available since 0.2.0.

## API Python

```python
from ode_alfa import batch

valores = ["12.ABC.345/01DE-35", "12ABC34501DE36", None]
resumo = batch.validate_many(valores, "cnpj")
resumo.total, resumo.valid, resumo.valid_rate  # (3, 1, 0.333...)
resumo.by_reason["DV_MISMATCH"]  # 1

for r in batch.iter_validate(valores, "cnpj"):
    r.index, r.valid, r.reason  # posição a partir de 0, sem o identificador
```

| Função | Comportamento |
|---|---|
| `iter_validate(values, kind, *, include_normalized=False)` | Iterador preguiçoso; um `BatchResult` por item, na ordem. Consome o iterável uma vez e não guarda nada. `normalized` só com `include_normalized=True` (e fora do `repr`). Erros do iterável (E/S) propagam sem alteração. |
| `summarize(results, kind)` | Consome os resultados (passagem única) e devolve `BatchSummary`. |
| `validate_many(values, kind)` | Atalho para os dois acima. |
| `Summarizer(kind)` | Contador incremental (`add`, `summary`), para quem já itera os resultados. |

`BatchSummary`: `total == valid + invalid == sum(by_reason.values())`; `by_reason` sempre traz os
seis motivos (zeros incluídos); `valid_alphanumeric` conta válidos com ao menos uma letra na base
(subconjunto de `valid`); `valid_rate` é `None` para lote vazio.

## Adaptadores

| Adaptador | Instalação | Garantias |
|---|---|---|
| `ode_alfa.adapters.csv.iter_column(path, column, *, delimiter=",", encoding="utf-8-sig", blank_as_missing=False)` | incluído | Lê como texto, linha a linha; aceita BOM; cabeçalho ausente ou duplicado, coluna inexistente e linha com número errado de campos geram erro com o número da linha, nunca com o valor. Campo vazio é `""` (`INVALID_FORMAT`) ou, com `blank_as_missing`, `None` (`MISSING`). |
| `ode_alfa.adapters.parquet.iter_column(path, column, *, batch_size=65536)` | `pip install "ode-alfa[parquet]"` | Lê só a coluna pedida, em lotes. Exige tipo `string`/`large_string`; coluna numérica falha **antes** de ler qualquer linha (`SchemaError`), sem conversão silenciosa. Nulos viram `None`. |
| `ode_alfa.adapters.csv.write_results(path, results)` | incluído | Grava `index,valid,reason` num arquivo temporário e renomeia só no sucesso; nunca grava identificadores e nunca sobrescreve a origem. |

Erros de execução (`ode_alfa.errors`): `ConfigurationError`, `InputError`, `SchemaError`,
`MissingDependencyError`, todos subclasses de `BatchError`, com `code` estável. Identificador
inválido **não** é erro: é um resultado com `reason`.

## CLI

```bash
ode-alfa batch cnpj clientes.csv --column CNPJ --summary resumo.json
ode-alfa batch cnpj clientes.parquet --column CNPJ --summary resumo.json
ode-alfa batch cpf base.csv --column CPF --delimiter ";" --blank-as-missing --output linhas.csv
```

| Código de saída | Significado |
|---|---|
| 0 | Execução completa, nenhuma rejeição |
| 1 | Execução completa, com rejeições |
| 2 | Execução **incompleta** (configuração, schema, E/S ou dependência); o relatório traz `"complete": false` e o código do erro, e `--output` não é criado |

Sem `--summary`, o relatório vai para a saída padrão. Mensagens de erro vão para a saída de erro,
sem valores.

## Relatório JSON (`schema_version` "1")

```json
{
  "schema_version": "1",
  "package": "ode-alfa",
  "package_version": "0.2.0",
  "document_type": "cnpj",
  "complete": true,
  "error": null,
  "total": 1000,
  "valid": 968,
  "invalid": 32,
  "valid_rate": 0.968,
  "valid_alphanumeric": 42,
  "by_reason": {"OK": 968, "MISSING": 4, "EXPECTED_ASCII_TEXT": 0,
                "INVALID_FORMAT": 8, "REPEATED_SEQUENCE": 1, "DV_MISMATCH": 19},
  "execution": {"input_format": "csv", "duration_seconds": 0.021, "rows_per_second": 47619.0}
}
```

Exemplo ilustrativo. O relatório não contém identificadores, é determinístico na ordem das
chaves e recusa `NaN`/`Infinity`. "Válido" é validade matemática, não situação cadastral.

## Desempenho medido

`benchmarks/lote.py`, dados sintéticos com semente fixa (90% válidos, metade alfanuméricos),
tempo total de leitura + validação + resumo, mediana de 3 execuções após aquecimento.
Windows 11, Intel Core de 8ª geração (8 CPUs lógicas), Python 3.13.5, PyArrow 26.0.1, ode-alfa 0.1.2
(código da 0.2.0), 05/12/2026.

| Formato | Linhas | Tamanho (MB) | Mediana (s) | Linhas/s | Pico Python (KB) |
|---|---:|---:|---:|---:|---:|
| CSV | 100 000 | 2,3 | 2,24 | 44 605 | 43 |
| Parquet | 100 000 | 2,3 | 2,35 | 42 538 | 4 225 |
| CSV | 1 000 000 | 23,9 | 21,25 | 47 061 | 43 |
| Parquet | 1 000 000 | 20,5 | 20,18 | 49 546 | 4 230 |

- A memória do resumo em streaming **não cresce** com o volume: 43 KB no CSV e cerca de 4 MB no
  Parquet (um lote de 65 536 linhas), tanto com 100 mil quanto com 1 milhão de linhas. É o pico
  alocado pelo Python (`tracemalloc`), não o RSS do processo.
- O gargalo é a validação em Python puro, não a leitura: CSV e Parquet ficam próximos. Numa
  segunda rodada na mesma máquina os tempos variaram cerca de 20%; trate os números como ordem de
  grandeza.
- Ainda não medido: o cadastro público de estabelecimentos da Receita (issue #8).

## Integração em pipelines

Bronze preserva a origem e o tipo; Silver chama o lote, grava o relatório e separa a quarentena
(`--output` com `index,valid,reason` permite o join pela posição); Gold recebe só as chaves aprovadas
pela política da empresa. Limiares de bloqueio (por exemplo, `valid_rate < 0.95`) ficam com o
operador, a partir do JSON.
