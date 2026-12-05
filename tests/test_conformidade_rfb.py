"""Conformidade com o exemplo oficial da Receita Federal (issue #6).

Fonte: Receita Federal, "CNPJ Alfanumérico — Perguntas e Respostas", seção "Exemplo de Cálculo
de Dígito Verificador de um CNPJ alfanumérico"
(https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/cnpj/cnpj-alfanumerico.pdf),
e Serpro, "Cálculo dos dígitos verificadores de CNPJ alfanumérico"
(https://serpro.gov.br/menu/noticias/videos/calculodvcnpjalfanaumerico.pdf). Consultados em
05/12/2026. Os valores intermediários abaixo são os publicados nos dois documentos.
"""

from ode_alfa import cnpj
from ode_alfa._core import _WEIGHTS

BASE = "12ABC34501DE"
VALORES = [1, 2, 17, 18, 19, 3, 4, 5, 0, 1, 20, 21]  # ASCII - 48
PESOS_1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
PRODUTOS_1 = [5, 8, 51, 36, 171, 24, 28, 30, 0, 4, 60, 42]
SOMA_1, RESTO_1, DV_1 = 459, 8, "3"
PESOS_2 = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
SOMA_2, RESTO_2, DV_2 = 424, 6, "5"


def test_valores_ascii_menos_48() -> None:
    assert [ord(c) - 48 for c in BASE] == VALORES


def test_pesos_oficiais() -> None:
    w1, w2 = _WEIGHTS["cnpj"]
    assert list(w1) == PESOS_1
    assert list(w2) == PESOS_2


def test_primeiro_dv_passo_a_passo() -> None:
    produtos = [v * p for v, p in zip(VALORES, PESOS_1, strict=True)]
    assert produtos == PRODUTOS_1
    assert sum(produtos) == SOMA_1
    assert SOMA_1 % 11 == RESTO_1
    assert str(11 - RESTO_1) == DV_1


def test_segundo_dv_passo_a_passo() -> None:
    valores = [*VALORES, int(DV_1)]
    assert sum(v * p for v, p in zip(valores, PESOS_2, strict=True)) == SOMA_2
    assert SOMA_2 % 11 == RESTO_2
    assert str(11 - RESTO_2) == DV_2


def test_resultado_oficial() -> None:
    assert cnpj.calculate_dv(BASE) == DV_1 + DV_2
    assert cnpj.is_valid("12.ABC.345/01DE-35")
    assert cnpj.format("12ABC34501DE35") == "12.ABC.345/01DE-35"
