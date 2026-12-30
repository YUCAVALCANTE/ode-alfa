# Changelog

Formato: [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/); versões: [SemVer](https://semver.org/lang/pt-BR/).

## [Não publicado]

## [0.4.0] - 2026-12-29
### Corrigido
- `ode-alfa audit`: dois documentos válidos distintos que convergem para o mesmo valor **inválido**
  (o caso típico de remover as letras do CNPJ) agora contam como `collision`. Antes apareciam só
  como `valid_to_invalid`. Os totais de colisão podem aumentar em relação à 0.3.0. Caso levantado
  a partir de um comentário no LinkedIn.

### Adicionado
- `ode-alfa simulate` e `ode_alfa.audit.simulate`: aplica em memória uma limpeza legada e conta
  quantos documentos distintos ela fundiria ou invalidaria, com CNPJs sintéticos opcionais.
- `ode-alfa scan --sql [--dialect]`: arquivos `.sql`, inclusive modelos dbt (extra `sql`, sqlglot).
- `ode-alfa scan --format sarif`: saída SARIF 2.1.0 para o code scanning do GitHub.
- `ode_alfa.nfe_key` e `ode-alfa {validate,dv} chave`: chave de acesso de 44 posições, com CNPJ
  alfanumérico. O scanner reconhece nomes como `chave_nfe` e `chNFe`.
- ODE008: comparação de parte do CNPJ com `0001` para decidir matriz ou filial, sempre `review`.
- `ode-alfa scan`, ODE002: regex compilada, `"".join(c for c in x if c.isdigit())` e
  `filter(str.isdigit, x)`.
- ODE006: identificador passado a uma função do projeto analisado, mesmo de outro arquivo, ou lambda, que remove todo não
  dígito, inclusive em `.apply` e `.map`.
- ODE007: padrão ou teste só de dígitos em CNPJ (`\d{14}`, `(\d+)`, `isdigit()`), sempre `review`.

### Alterado
- `scan`: remover não dígitos de um CPF deixa de ser achado (CPF não tem letras), assim como nomes
  como `valor_documento` e `inscricao_municipal` e o teste `len(x) == 11 and x.isdigit()`.
- Validação e lote mais rápidos, com os mesmos resultados. `Summarizer.count` conta sem criar um
  objeto por linha.
- `ode-alfa --help` menciona os comandos `batch`, `scan` e `audit`.

## [0.3.0] - 2026-12-05
### Adicionado
- `ode_alfa.audit.scanner` e CLI `ode-alfa scan`: varredura estática (AST, sem executar) de
  código Python com as regras ODE001–ODE005, confiança `high`/`review`, supressão por linha,
  exclusões e relatório JSON sem trecho de código; arquivos não analisados tornam a varredura
  incompleta.
- `ode_alfa.audit.migration` e CLI `ode-alfa audit`: comparação antes/depois por chave estável,
  com categorias excludentes, sinais de perda de validade e colisão, diagnósticos de chave e
  limite explícito de linhas.
- Adaptadores com várias colunas: `adapters.csv.iter_columns` e `adapters.parquet.iter_columns`.
- `docs/auditoria.md`.

## [0.2.0] - 2026-12-05
### Adicionado
- `ode_alfa.batch`: `iter_validate` (streaming, ordem preservada, `normalized` só por opção),
  `summarize`, `validate_many`, `Summarizer`, `BatchResult` e `BatchSummary`.
- Adaptadores `ode_alfa.adapters.csv` (biblioteca padrão; erros com número de linha, sem valores;
  saída por linha atômica) e `ode_alfa.adapters.parquet` (extra `parquet`, PyArrow; rejeita colunas
  numéricas antes da leitura).
- `ode_alfa.profiling`: relatório JSON versionado (`schema_version` "1"), sem identificadores,
  com `complete`/`error` para execuções interrompidas.
- `ode_alfa.errors`: `BatchError` e subclasses com `code` estável.
- CLI `ode-alfa batch {cpf,cnpj} ARQUIVO --column ...` com códigos de saída 0/1/2.
- `docs/batch.md` e `benchmarks/lote.py` (CSV e Parquet, 100 mil e 1 milhão de linhas).

### Alterado
- CI testa o extra Parquet no job de qualidade e a instalação mínima (sem PyArrow) no smoke test.
- API da 0.1 inalterada.

## [0.1.2] - 2026-12-05
### Adicionado
- `docs/api.md` (referência bilíngue das cinco funções, `Validation` e CLI) e
  `docs/migracao-cnpj.md` (checklist de migração para o CNPJ alfanumérico, exemplo com pandas).
- `examples/pandas_validacao.py`.
- Testes de propriedade (Hypothesis), de privacidade da CLI e das exceções; cobertura mínima de
  90% e `pip-audit` no CI.

### Alterado
- README com paridade entre inglês e português: contrato, ETL/pandas, privacidade, referências e
  roadmap separando implementado de planejado. Nenhuma mudança de API.

## [0.1.1] - 2026-12-05
### Alterado
- README bilíngue (inglês e português) e descrição do pacote deixando claro que é para CPF e
  CNPJ brasileiros; status atualizado (a página do PyPI da 0.1.0 ainda dizia "não publicado").
- Classificadores de idioma e palavras-chave em inglês. Nenhuma mudança de código.

## [0.1.0] - 2026-12-05
### Adicionado
- Cálculo e validação de DV para CPF e CNPJ numérico e alfanumérico (módulo 11, ASCII − 48).
- `normalize`, `format`, `is_valid` e `validate` com motivo estruturado (`Validation`).
- CLI `ode-alfa` (`validate`, `dv`, `format`), com leitura de stdin e sem ecoar identificadores.
- Testes de conformidade com o exemplo oficial da Receita Federal (`12.ABC.345/01DE-35`), passo a passo.
- Comparação com o `validate-docbr` 2.0.1 e benchmark sintético (`docs/`, `comparacao/`, `benchmarks/`).
- Revisão de privacidade (`docs/privacidade.md`).

### Alterado
- `Validation.normalized` não aparece mais no `repr`/`str`, para não vazar CPF em logs.

## [0.1.0.dev0] - 2026-12-05
- Pré-lançamento de teste do pipeline de publicação.
