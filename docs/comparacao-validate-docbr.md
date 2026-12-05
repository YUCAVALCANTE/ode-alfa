# Comparação com o validate-docbr

Issue #7. Mesmos casos rodados no `ode-alfa` 0.1.0 e no
[`validate-docbr`](https://pypi.org/project/validate-docbr/) 2.0.1 em 05/12/2026, com
`comparacao/comparar_docbr.py`. Os CPFs são sintéticos.

| Documento | Caso | Esperado | ode-alfa | validate-docbr |
|---|---|---|---|---|
| CPF | válido, sem máscara | válido | válido | válido |
| CPF | válido, com máscara | válido | válido | válido |
| CPF | válido, começa com zero | válido | válido | válido |
| CPF | DV errado | inválido | inválido (DV_MISMATCH) | inválido |
| CPF | sequência repetida | inválido | inválido (REPEATED_SEQUENCE) | inválido |
| CPF | máscara fora do padrão¹ | inválido | inválido (INVALID_FORMAT) | **válido** |
| CPF | espaços nas pontas¹ | válido | válido | **inválido** |
| CPF | como `int` (zero perdido) | inválido | inválido (EXPECTED_ASCII_TEXT) | **exceção (TypeError)** |
| CPF | dígitos de largura total | inválido | inválido (EXPECTED_ASCII_TEXT) | inválido |
| CPF | 10 dígitos | inválido | inválido (INVALID_FORMAT) | inválido |
| CNPJ | numérico válido | válido | válido | válido |
| CNPJ | numérico com máscara | válido | válido | válido |
| CNPJ | alfanumérico oficial (RFB) | válido | válido | válido |
| CNPJ | alfanumérico com máscara | válido | válido | válido |
| CNPJ | alfanumérico minúsculo | válido | válido | válido |
| CNPJ | alfanumérico DV errado | inválido | inválido (DV_MISMATCH) | inválido |
| CNPJ | letra na posição do DV | inválido | inválido (INVALID_FORMAT) | inválido |
| CNPJ | sequência repetida | inválido | inválido (REPEATED_SEQUENCE) | inválido |
| CNPJ | 13 caracteres | inválido | inválido (INVALID_FORMAT) | inválido |
| CNPJ | caractere fora de A–Z (Ç) | inválido | inválido (EXPECTED_ASCII_TEXT) | inválido |

¹ Política de entrada, não regra oficial: o `ode-alfa` aceita só o formato cru ou a máscara
exata (ADR 0001) e tolera espaços nas pontas; o `validate-docbr` remove a pontuação e não remove
espaços. As duas escolhas são defensáveis.

## Desempenho

`benchmarks/sintetico.py`, 200 000 identificadores válidos gerados com semente fixa, só cálculo
(sem I/O). Windows 11, Intel Core de 8ª geração (família 6, modelo 142), Python 3.13.5.

| Biblioteca | Documento | ids/s | p95 por lote de 1 000 (ms) |
|---|---|---:|---:|
| ode-alfa | CPF | 135 680 | 8,03 |
| ode-alfa | CNPJ | 115 903 | 10,54 |
| validate-docbr | CPF | 122 773 | 9,40 |
| validate-docbr | CNPJ | 90 232 | 11,89 |

A diferença é pequena e não é argumento para escolher uma ou outra. O benchmark com o
cadastro público de estabelecimentos da Receita (100 mil e 1 milhão de linhas, com I/O e memória)
fica para a v0.2.

## Conclusão

- **Nos dígitos verificadores as duas concordam em todos os casos**, inclusive no CNPJ
  alfanumérico. O `validate-docbr` 2.0.1 já suporta o novo formato; o `ode-alfa` não alega
  ser mais correto no cálculo.
- O que o `ode-alfa` acrescenta é o **contrato de entrada**: motivo estruturado da falha
  (`Validation.reason` e `expected_dv`), máscara estrita, recusa explícita de números (`int`) que
  já perderam zeros à esquerda, tipagem estrita e uma CLI que não ecoa o identificador.
- Quem só precisa de "válido ou não" e já usa o `validate-docbr` não tem motivo para trocar. Por
  isso o escopo das próximas versões vai para o que ele não cobre (lote em CSV/Parquet com
  relatório de motivos e scanner de código que trata CNPJ como número), não para duplicar o
  cálculo.
