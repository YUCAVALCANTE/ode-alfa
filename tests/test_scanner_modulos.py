"""Função de limpeza definida num arquivo e usada em outro."""

from __future__ import annotations

from pathlib import Path

import pytest

from ode_alfa.audit.scanner import scan_path, scan_source

LIMPA = 'def so_numeros(texto):\n    return "".join(filter(str.isdigit, str(texto)))\n'


def projeto(raiz: Path, arquivos: dict[str, str]) -> list[tuple[str, str, int]]:
    for nome, texto in arquivos.items():
        p = raiz / nome
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(texto, encoding="utf-8")
    return [(f.path, f.rule_id, f.line) for f in scan_path(raiz).findings]


@pytest.mark.parametrize(
    "uso",
    [
        "from app.utils import so_numeros\nx = so_numeros(e.cnpj)\n",
        "from app.utils import so_numeros as n\nx = n(e.cnpj)\n",
        "from .utils import so_numeros\nx = so_numeros(e.cnpj)\n",
        "from . import utils\nx = utils.so_numeros(e.cnpj)\n",
        "from app import utils as u\nx = df['CNPJ'].map(u.so_numeros)\n",
        "import app.utils\nx = app.utils.so_numeros(e.cnpj)\n",
        "import app.utils as u\nx = u.so_numeros(e.cnpj)\n",
    ],
)
@pytest.mark.parametrize("pasta", ["", "src/"])
def test_importada(tmp_path: Path, uso: str, pasta: str) -> None:
    achados = projeto(tmp_path, {f"{pasta}app/utils.py": LIMPA, f"{pasta}app/nota.py": uso})
    assert achados == [(f"{pasta}app/nota.py", "ODE006", 2)]


def test_reexportada_e_relativa(tmp_path: Path) -> None:
    achados = projeto(
        tmp_path,
        {
            "app/utils/__init__.py": "from .texto import so_numeros\n",
            "app/utils/texto.py": LIMPA,
            "app/a/b.py": "from ..utils import so_numeros\nx = so_numeros(cnpj)\n",
        },
    )
    assert achados == [("app/a/b.py", "ODE006", 2)]


def test_sem_achado(tmp_path: Path) -> None:
    achados = projeto(
        tmp_path,
        {
            "app/utils.py": LIMPA,
            "app/fora.py": "from outro.pacote import so_numeros\nx = so_numeros(cnpj)\n",
            "app/cpf.py": "from app.utils import so_numeros\nx = so_numeros(cpf)\n",
            "app/local.py": "from app.utils import so_numeros\n"
            "def so_numeros(v):\n    return v\nx = so_numeros(cnpj)\n",
            "app/quebrado.py": "def (\n",
        },
    )
    assert achados == []


def test_nome_ambiguo(tmp_path: Path) -> None:
    outra = "def so_numeros(v):\n    return v\n"
    uso = "from utils import so_numeros\nx = so_numeros(cnpj)\n"
    assert projeto(tmp_path, {"a/utils.py": LIMPA, "b/utils.py": outra, "c.py": uso}) == []


def test_menos_alarme_falso() -> None:
    src = (
        'a = re.sub(r"\\D", "", cpf)\n'
        "b = Decimal(self.valor_documento)\n"
        "c = inscricao_municipal.zfill(8)\n"
        "d = len(cnpj_cpf) == 11 and cnpj_cpf.isdigit()\n"
        'e = re.sub(r"\\D", "", cnpj_cpf)\n'
        "f = len(cnpj_cpf) == 14 and cnpj_cpf.isdigit()\n"
        "g = int(cpf)\n"
    )
    achados = [(f.rule_id, f.line) for f in scan_source(src)]
    assert achados == [("ODE002", 5), ("ODE007", 6), ("ODE001", 7)]
