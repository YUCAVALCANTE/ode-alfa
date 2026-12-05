# Changelog

Formato: [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/); versões: [SemVer](https://semver.org/lang/pt-BR/).

## [Não publicado]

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
