# ADR 0001 — Identificador é texto

**Status:** aceito · 2026-12

CPF e CNPJ nunca são convertidos para inteiro: o CNPJ pode ter letras desde 2026 e ambos podem
começar com zero. A normalização aceita só o formato cru ou a máscara oficial exata e não remove
caracteres arbitrários, para não esconder erro de origem.
