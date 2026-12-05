# Revisão de privacidade (v0.1)

Issue #9. O que o pacote faz com o identificador e onde ele pode aparecer.

| Superfície | Expõe o identificador? | Como |
|---|---|---|
| Rede, disco, telemetria | Não | Nada sai do processo; sem dependências. |
| `Validation` (`repr`/`str`) | Não | `normalized` fica fora do `repr` desde a 0.1.0; leia o atributo quando precisar. |
| `Validation.normalized` | Sim, por design | É o resultado pedido. Não grave em log quando for CPF. |
| Exceções (`ValueError`) | Não | A mensagem é só o código (`INVALID_FORMAT`, `INVALID_BASE`...). |
| CLI `validate` | Não | Imprime só o motivo. |
| CLI `format` e `dv` | Sim / parcial | Imprimir o identificador formatado (ou o DV) é a função do comando. |
| Histórico do shell | Depende | Passar o valor como argumento grava no histórico; use `-` e a entrada padrão. |
| Lista de processos | Depende | Argumentos aparecem em `ps`; o modo `-` evita isso. |

Limitação conhecida: se o identificador for digitado no lugar errado da CLI (por exemplo como
operação), o `argparse` o repete na mensagem de erro. Preferir o modo `-` em scripts.

Testes e exemplos usam só CPFs didáticos ou sintéticos e CNPJs públicos.
