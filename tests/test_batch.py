"""API de lote: ordem, cardinalidade, contagem, streaming e privacidade (B01 a B06)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from ode_alfa import batch, cnpj
from ode_alfa.errors import ConfigurationError

MISTO: list[object] = [
    "12.ABC.345/01DE-35",  # OK, alfanumérico
    "11.222.333/0001-81",  # OK, numérico
    "12ABC34501DE36",  # DV_MISMATCH
    None,  # MISSING
    11222333000181,  # EXPECTED_ASCII_TEXT
    "11.222.333/000181",  # INVALID_FORMAT
    "00000000000000",  # REPEATED_SEQUENCE
    "12abc34501de35",  # OK, minúsculas
]


def test_identico_ao_nucleo_e_preserva_ordem() -> None:
    resultados = list(batch.iter_validate(MISTO, "cnpj"))
    assert [r.index for r in resultados] == list(range(len(MISTO)))
    assert [(r.valid, r.reason) for r in resultados] == [
        (cnpj.validate(v).valid, cnpj.validate(v).reason) for v in MISTO
    ]


def test_contagens_fecham() -> None:
    s = batch.validate_many(MISTO, "cnpj")
    assert s.total == len(MISTO) == s.valid + s.invalid == sum(s.by_reason.values())
    assert (s.valid, s.valid_alphanumeric) == (3, 2)
    assert s.by_reason == {
        "OK": 3,
        "MISSING": 1,
        "EXPECTED_ASCII_TEXT": 1,
        "INVALID_FORMAT": 1,
        "REPEATED_SEQUENCE": 1,
        "DV_MISMATCH": 1,
    }
    assert s.valid_rate == pytest.approx(3 / 8)


def test_vazio() -> None:
    s = batch.validate_many([], "cpf")
    assert s.total == 0 and s.valid_rate is None
    assert set(s.by_reason.values()) == {0}


def test_gerador_de_passagem_unica() -> None:
    gen = (v for v in ["123.456.789-09", "123.456.789-00"])
    assert batch.validate_many(gen, "cpf").total == 2
    assert batch.validate_many(gen, "cpf").total == 0  # já consumido


def test_preguicoso_e_propaga_erro_do_iteravel() -> None:
    def fonte() -> Iterator[str]:
        yield "123.456.789-09"
        raise OSError("disco")

    it = batch.iter_validate(fonte(), "cpf")
    assert next(it).valid
    with pytest.raises(OSError):
        next(it)


def test_normalized_so_por_opcao() -> None:
    padrao = next(batch.iter_validate(["123.456.789-09"], "cpf"))
    assert padrao.normalized is None
    opt = next(batch.iter_validate(["123.456.789-09"], "cpf", include_normalized=True))
    assert opt.normalized == "12345678909"
    assert "12345678909" not in repr(opt)


def test_kind_invalido() -> None:
    with pytest.raises(ConfigurationError):
        batch.validate_many(["x"], "rg")  # type: ignore[arg-type]


def test_memoria_constante_no_resumo() -> None:
    import tracemalloc

    def n(k: int) -> Iterator[str]:
        return ("123.456.789-09" for _ in range(k))

    picos = []
    for k in (10_000, 100_000):
        tracemalloc.start()
        batch.validate_many(n(k), "cpf")
        picos.append(tracemalloc.get_traced_memory()[1])
        tracemalloc.stop()
    assert picos[1] < picos[0] * 2  # 10x mais itens, pico praticamente igual
