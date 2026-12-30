# Auditoria: scanner de código e comparação de migração / Audit: code scanner and migration comparison

Disponível a partir da 0.3.0 / available since 0.3.0. As duas ferramentas são de **revisão**: não
corrigem código nem dados, e um relatório sem achados não é prova de ausência de problema.

## Scanner de código Python (`ode-alfa scan`)

```bash
ode-alfa scan ./src --output achados.json
ode-alfa scan ./src --exclude "tests/*" --ignore ODE005
```

O código é lido com `ast.parse`: **nunca é importado nem executado**. Um achado exige uma operação
destrutiva **e** um operando que parece identificador: nome de variável, atributo, chave de coluna
ou de `dtype` contendo `cpf` ou `cnpj` (confiança `high`) ou uma pista mais fraca, como
`documento`, `doc`, `inscricao` ou `tax_id` (confiança `review`). Nomes são indícios, não prova de
semântica.

| Regra | Detecta | Exemplo | Recomendação |
|---|---|---|---|
| ODE001 | Conversão numérica | `int(cnpj)`, `pd.to_numeric(df["CPF"])`, `int(cnpj[:8])` | Manter como texto; corrigir o schema de origem |
| ODE002 | Remoção de todo não dígito | `re.sub(r"\D", "", cnpj)`, `re.compile(r"\D").sub("", cnpj)`, `"".join(c for c in cnpj if c.isdigit())`, `filter(str.isdigit, cnpj)` | Remover só `.`, `/` e `-` após validar o formato |
| ODE003 | `dtype`/`astype` numérico | `read_csv(..., dtype={"CNPJ": int})`, `.astype("int64")` | Ler e guardar como `string` |
| ODE004 | `.str.replace` que remove todo não dígito | `df["cnpj"].str.replace(r"\D", "", regex=True)` | Remover só a máscara |
| ODE005 | Preenchimento com zeros | `cnpj.zfill(14)`, `.str.pad(14, fillchar="0")` | Não reconstruir zeros sem fonte autoritativa |
| ODE006 | Identificador passado a uma função do projeto analisado, mesmo importada de outro arquivo, ou lambda, que remove todo não dígito | `limpa(cnpj)`, `df["CNPJ"].apply(limpa)` | Trocar por uma função que remova só a máscara |
| ODE007 | Padrão ou teste só de dígitos em CNPJ (sempre `review`) | `re.fullmatch(r"\d{14}", cnpj)`, `df["CNPJ"].str.extract(r"(\d+)")`, `cnpj.isdigit()` | Validar com `cnpj.validate` |
| ODE008 | `0001` como prova de matriz (sempre `review`) | `cnpj[8:12] == "0001"` | Uma filial com outro número pode virar matriz: usar o campo do cadastro |

Converter **um caractere** (`int(doc[i])`) é o cálculo normal do DV e só é achado quando o
operando é CNPJ: com letras, `int("A")` lança `ValueError` desde 2026.

- Ignorados por padrão: `.git`, `.venv`, `venv`, `env`, `build`, `dist`, `__pycache__`,
  `node_modules`, `.tox`, `.nox`, caches e `site-packages`. Links simbólicos não são seguidos.
- Arquivo com erro de sintaxe, ilegível (não UTF-8), grande demais (`--max-bytes`, padrão 2 MB)
  ou link simbólico entra em `files_skipped` e o relatório sai com `"complete": false`.
- Supressão por linha: `# ode-alfa: ignore` ou `# ode-alfa: ignore[ODE001]`.
- O relatório traz regra, arquivo relativo, linha, coluna, confiança e recomendação; **nunca** o
  trecho de código, que pode conter segredos ou identificadores.
- Saída: 0 sem achados e varredura completa; 1 com achados; 2 varredura incompleta ou erro.

### Evidência

| Base | Arquivos | Achados | Revisão |
|---|---:|---:|---|
| Fixtures do repositório (`tests/test_scanner.py`) | — | 9 positivos, 0 em 9 negativos | Todos conferidos |
| Cinco repositórios de dados do autor (sem CPF/CNPJ) | 60 | 0 | Sem falsos positivos |
| Código-fonte do `validate-docbr` 2.0.1 | 12 | 6 → 0 | Os 6 eram `int(doc[i])` em CPF/CNH/PIS (cálculo do DV): falsos positivos eliminados pela regra de caractere único |

Ainda não cobertos: notebooks, SQL dentro de strings Python, métodos de classe, funções de pacotes instalados e aliases
(`x = cnpj; int(x)`).

ODE002, ODE004, ODE006 e ODE007 não acusam operandos que só mencionam CPF: ele não tem letras.

Teste em código público (dezembro de 2026): oito projetos brasileiros, cerca de 2 mil arquivos
Python, todos lidos sem erro. Os achados são pontos a revisar, não defeitos confirmados.

### SQL e SARIF (0.4.0)

`--sql` inclui arquivos `.sql` e exige `pip install "ode-alfa[sql]"`; sem a opção, nada muda.
Informe o dialeto (`--dialect tsql`, `postgres`, `bigquery`, `oracle`, `snowflake`...), porque o
mesmo texto pode ter leituras diferentes. As regras são as mesmas: `CAST(cnpj AS BIGINT)`,
`REGEXP_REPLACE(cnpj, '[^0-9]', '')`, `cnpj BIGINT` em `CREATE`/`ALTER TABLE`,
`LPAD(cnpj, 14, '0')`, `cnpj ~ '^[0-9]{14}$'`. Marcações Jinja (dbt) são neutralizadas antes da
leitura. Script que o sqlglot não lê entra em `files_skipped` (`SYNTAX_ERROR` ou
`UNSUPPORTED_SQL`). Supressão: `-- ode-alfa: ignore[ODE001]`.

`--format sarif` gera SARIF 2.1.0. Rode a partir da raiz do repositório, para que os caminhos
apareçam certos no GitHub:

```yaml
- run: ode-alfa scan src --format sarif --output ode-alfa.sarif || test $? -eq 1
- uses: github/codeql-action/upload-sarif@v4
  with: { sarif_file: ode-alfa.sarif }
```

## Ensaio de limpeza (`ode-alfa simulate`)

Responde, **antes** de migrar, quantos documentos distintos uma limpeza legada fundiria:

```bash
ode-alfa simulate cnpj clientes.csv --column CNPJ --transform digits
ode-alfa simulate cnpj --synthetic 10000 --seed 1
```

```python
from ode_alfa.audit.simulate import simulate

r = simulate(["1A2345670B0020", "1B2345670A0020"], "cnpj", "digits")
r.merged_documents, r.merged_groups, r.safe  # (2, 1, False)
simulate(valores, "cnpj", minha_funcao_de_limpeza)  # também aceita a sua função
```

| `--transform` | Limpeza |
|---|---|
| `digits` | remove tudo que não é dígito |
| `digits-zfill` | idem, e completa com zeros à esquerda |
| `digits-int` | idem, e converte para inteiro |

As contagens são de documentos válidos distintos, não de linhas. Como ainda há poucos CNPJs com
letras, `--synthetic N` acrescenta CNPJs gerados. Eles são sorteios uniformes: servem para mostrar
que a limpeza é insegura, **não** para prever a taxa real de colisão. Um número gerado pode coincidir
com uma inscrição real. Saída: 0 segura para estes dados, 1 com perdas, 2 erro.

## Auditoria de migração (`ode-alfa audit`)

```bash
ode-alfa audit cnpj antes.csv depois.csv --key ID_CLIENTE --column CNPJ --summary migracao.json
ode-alfa audit cnpj antes.parquet depois.parquet --key id --column cnpj --details chaves.csv
```

```python
from ode_alfa.audit.migration import compare

antes = [("1", "00.000.000/E08G-12"), ("2", "00000000000191")]
depois = [("1", "00000000000191"), ("2", "00000000000191")]  # letras perdidas na migração
r = compare(antes, depois, "cnpj")
r.by_category["CHANGED"], r.collision_keys  # (1, 2)
```

Os dois lados são pareados por uma **chave estável independente do documento** (por exemplo, o ID
interno do cliente). Sem chave confiável não há comparação: o pacote não tenta parear por
semelhança.

| Categoria (uma por chave) | Critério |
|---|---|
| `UNCHANGED` | Mesmo valor, mesmo tipo |
| `FORMAT_ONLY` | Máscara ou caixa mudou; o valor canônico é o mesmo |
| `CHANGED` | Valor canônico diferente, ou deixou de ser interpretável (ex.: virou número) |
| `MISSING_AFTER` / `NEW` | Chave só antes / só depois |
| `UNCOMPARABLE` | Chave duplicada em algum lado (sem join cartesiano) |

| Sinal (contado à parte) | Critério |
|---|---|
| `valid_to_invalid` | Era válido antes e não é depois |
| `collision` | Dois ou mais documentos válidos **distintos** antes convergem para o mesmo valor depois, **mesmo que esse valor não seja mais um documento válido** |

Exemplo: `1A2345670B0020` e `1B2345670A0020` são CNPJs válidos e distintos; sem as letras, os dois
viram `123456700020`. Até a 0.3.0 esse caso contava só como `valid_to_invalid`; desde a 0.4.0 conta
também como `collision`. Quando o valor final é inválido, ele só conta se for o que sobrou do
original: vazios e marcadores (`N/A`, `00000000000000`) não são colisão.

Os totais das categorias somam o número de chaves distintas; chaves vazias e duplicadas aparecem
em `diagnostics`. O relatório também compara o número de documentos válidos únicos antes e
depois. `clean` é `true` só quando não há `CHANGED`, `MISSING_AFTER`, `UNCOMPARABLE` nem sinais.
Nada é corrigido automaticamente.

- `--details` grava `key,category,valid_to_invalid,collision`: as chaves, nunca os documentos.
  Trate o arquivo conforme a política da empresa, porque as chaves internas também são dados.
- Escala: o MVP mantém uma entrada por chave em memória e recusa entradas acima de `--max-rows`
  (padrão 2 milhões). Para volumes maiores, divida a base (por exemplo, por faixa de chave).
- Saída: 0 sem perdas (`clean`), 1 com mudanças, perdas ou colisões, 2 erro (relatório com
  `"complete": false`).
