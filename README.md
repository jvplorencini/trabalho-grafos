# Trabalho Prático — Teoria de Grafos e Computabilidade (2026/2)

Biblioteca própria de grafos + análise de rede de colaboração do GitHub
(repositório-alvo: **scikit-learn/scikit-learn**). PUC Minas, Prof. Gabriel Fonseca.

> **Restrição do enunciado:** é proibido usar bibliotecas prontas de grafos
> (NetworkX, JGraphT etc.). HTTP, dados, testes e visualização são permitidos
> desde que não substituam o que foi pedido.

## Integrantes

| Integrante | GitHub | Etapa 1 | Etapa 2 |
|---|---|---|---|
| **André Kirst Lages** | `Aklages` | `AdjacencyMatrixGraph`, `AdjacencyListGraph`, conferência no Gephi | coleta dos dados do GitHub, normalização e filtros |
| **João Vitor Porto Lorencini** | `jvplorencini` | validações da base, demonstração, testes, documentação | construção dos grafos, PageRank, Label Propagation, aplicação de terminal, resultados e figura do Gephi, relatório, empacotamento da entrega |

A apresentação é dos dois. O relatório traz a contribuição individual de cada um.

O andamento de cada tarefa fica nas *issues* do repositório e no quadro do GitHub
Projects **Trabalho Grafos** (colunas Backlog → Ready → In progress → In review → Done).

## Onde está cada entregável

Os oito itens pedidos na seção 6 (Entregáveis) do enunciado:

| # | Entregável | Onde está |
|---|---|---|
| 1 | Código-fonte da biblioteca de grafos | [`grafos/`](grafos/): `AbstractGraph`, `AdjacencyMatrixGraph`, `AdjacencyListGraph` e exceções |
| 2 | Código-fonte da coleta e da análise do GitHub | coleta em [`coleta/`](coleta/), construção dos grafos em [`modelagem/`](modelagem/), aplicação de terminal em [`app/etapa2.py`](app/etapa2.py) e resultados do relatório em [`app/resultados.py`](app/resultados.py) |
| 3 | Implementações dos dois algoritmos | [`analise/pagerank.py`](analise/pagerank.py) (PageRank ponderado) e [`analise/label_propagation.py`](analise/label_propagation.py) (Label Propagation e modularidade) |
| 4 | Testes unitários | [`tests/`](tests/): 659 testes, rodados com `pytest -q` na raiz do repositório |
| 5 | Dados coletados e scripts para obtê-los | dados normalizados em [`dados/interacoes.csv`](dados/interacoes.csv) e metadados da coleta em [`dados/coleta_meta.json`](dados/coleta_meta.json); para refazer a coleta, veja [Coleta dos dados do GitHub](#coleta-dos-dados-do-github-etapa-2) |
| 6 | Grafos exportados para o Gephi | `saida/*.gexf` (as quatro redes), `saida/analise/*.gexf` (com PageRank e comunidades; `*-gephi.gexf` é o arquivo pronto para o Gephi) e `saida/demo/*.gexf` (demonstração da Etapa 1). São gerados por `python -m app.etapa2`, `python -m app.resultados` e `python -m app.demo`, e já vêm prontos no .zip da entrega |
| 7 | Relatório final em PDF e fontes LaTeX | PDF em `relatorio/relatorio.pdf` no .zip da entrega; fontes em [`relatorio/`](relatorio/) (`main.tex`, `secoes/`, `referencias.bib`, template SBC, `gerado/` e `figuras/`) |
| 8 | README com instalação, execução e reprodução | este arquivo: [Como rodar](#como-rodar) e [Reprodução completa](#reprodução-completa) |

## Estrutura

```
trabalho-grafos/
├── grafos/                       # biblioteca (Etapa 1) — pacote "grafos" (NÃO "graphlib": colide com a stdlib)
│   ├── exceptions.py             # hierarquia de exceções
│   ├── abstract_graph.py         # API comum + invariantes (template method) + export GEXF
│   ├── adjacency_matrix_graph.py # representação por matriz
│   └── adjacency_list_graph.py   # representação por listas (dict) + índice reverso
├── coleta/                       # Etapa 2 — dados do GitHub
│   ├── coletor.py                # cliente GraphQL, paginação, rate limit, cache em dados/brutos/
│   ├── modelo.py                 # PERIODO, Interacao, leitura validada e gravação do CSV
│   └── normalizacao.py           # dados brutos → dados/interacoes.csv (filtros e dedup)
├── modelagem/                    # Etapa 2 — interações → 4 grafos
│   └── construcao.py             # mapa login ↔ índice, construção (addOrAccumulate), exportação
├── analise/                      # Etapa 2 — algoritmos (sem bibliotecas de grafos)
│   ├── pagerank.py               # PageRank ponderado, grafo reverso, ranking top-k
│   └── label_propagation.py      # Label Propagation ponderado + modularidade Q
├── app/
│   ├── demo.py                   # demonstração de toda a API nas duas representações
│   ├── etapa2.py                 # aplicação de terminal da Etapa 2
│   ├── resultados.py             # tabelas e gráfico do relatório + .gexf da análise
│   └── entrega.py                # monta o .zip da entrega final
├── tests/
│   ├── test_graphs.py            # testes unitários (rodam nas duas representações)
│   ├── test_coletor.py           # testes do coletor (sem rede)
│   ├── test_normalizacao.py      # testes do modelo, dos filtros e da deduplicação
│   ├── dados/interacoes_exemplo.csv # interações de exemplo, compartilhadas pelos testes
│   ├── test_construcao.py        # testes da construção dos 4 grafos (exemplo + dados reais)
│   ├── test_app_etapa2.py        # testes da aplicação (isolada e de ponta a ponta)
│   ├── test_pagerank.py          # testes do PageRank
│   ├── test_label_propagation.py # testes do Label Propagation e da modularidade
│   ├── test_resultados.py        # testes do gerador de resultados
│   └── test_entrega.py           # testes do empacotamento
├── dados/
│   ├── interacoes.csv            # interações normalizadas usadas na análise (versionado)
│   ├── coleta_meta.json          # período, data e totais da coleta
│   └── brutos/                   # cache da coleta (não versionado, fica fora da entrega)
├── saida/                        # .gexf gerados (não versionados; vêm prontos no .zip)
│   ├── <rede>.gexf               # as 4 redes: discussoes, issues, revisao, consolidado
│   ├── analise/                  # <rede>-pagerank, <rede>-comunidades e <rede>-gephi.gexf
│   └── demo/                     # grafos da demonstração da Etapa 1
├── relatorio/                    # relatório no modelo da SBC
│   ├── main.tex                  # documento principal
│   ├── secoes/                   # uma seção por arquivo (01-introducao … 10-contribuicoes)
│   ├── referencias.bib
│   ├── sbc-template.sty, sbc.bst # template da SBC
│   ├── gerado/                   # tabelas e gráfico gerados por app.resultados (não editar)
│   ├── figuras/                  # figura do Gephi e o programa que a gera
│   └── relatorio.pdf             # PDF compilado (no .zip da entrega)
├── docs/                         # especificações de design (ler antes de implementar)
│   ├── planejamento.md
│   ├── especificacao-biblioteca.md
│   ├── especificacao-modelagem.md
│   ├── especificacao-algoritmos.md
│   └── contrato-etapa2.md        # interfaces entre as partes da Etapa 2
├── conftest.py                   # faz o pytest achar o pacote "grafos" a partir da raiz
├── requirements.txt
├── .env.exemplo                  # modelo do .env com o GITHUB_TOKEN
└── .gitignore
```

## Como rodar

Requer **Python 3.9+**.

```bash
# (opcional) ambiente virtual
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate

pip install -r requirements.txt

# testes (da raiz do repositório)
pytest -q

# demonstração (grava os .gexf em saida/)
python -m app.demo
```

### Coleta dos dados do GitHub (Etapa 2)

Repositório **scikit-learn/scikit-learn**, período **2025-12-01 a 2026-11-30**
(`2025-12-01T00:00:00Z <= timestamp < 2026-12-01T00:00:00Z`). Só biblioteca padrão.

1. Crie um token em <https://github.com/settings/tokens>: um token clássico sem
   nenhum escopo marcado ou um fine-grained somente leitura bastam (os dados são públicos).
2. `cp .env.exemplo .env` e preencha `GITHUB_TOKEN=...`. O `.env` está no
   `.gitignore`: **nunca** commite o token. A variável de ambiente `GITHUB_TOKEN`,
   se definida, tem precedência sobre o `.env`.
3. Rode da raiz do repositório:

```bash
python -m coleta.coletor                 # issues e PRs → dados/brutos/
python -m coleta.coletor --tipos issues  # só uma parte
python -m coleta.coletor --refazer       # apaga o cache (dos --tipos pedidos) e coleta do zero
python -m coleta.coletor --help          # demais opções (período, pasta, tamanho da página)
```

- **Cache e retomada:** cada página é gravada em `dados/brutos/{issues,pulls}/pagina_NNNNN.json`
  assim que fica completa. Se a coleta parar (rate limit, rede, Ctrl+C), rodar de
  novo continua da última página. Com tudo coletado, rodar de novo não baixa nada
  (o token continua obrigatório; nos PRs, se a última execução parou no limite de
  revarreduras, ela faz novas revarreduras). `dados/brutos/meta.json` guarda
  repositório, período e quando cada parte terminou; páginas sem `meta.json` são recusadas
  (use `--refazer`).
- **Rate limit:** espera sozinha o reset quando restam menos de 100 pontos, e respeita
  `Retry-After` / limites secundários. Erros de rede, HTTP 5xx, timeouts do GraphQL e
  respostas parciais são repetidos com espera exponencial; se persistem, a página é
  reduzida até 1 item (e volta a crescer na página seguinte). Respostas parciais com
  erro permanente (`NOT_FOUND`, `FORBIDDEN`) são aceitas sem repetir. Um erro que resiste até isso fica registrado no campo `erros`
  da página e em `paginas_com_erros` do `meta.json` (e no log), nunca some em silêncio.
- **PRs atualizados durante a coleta:** depois da passada principal, o coletor faz
  revarreduras rápidas do topo da lista até não achar PR novo/alterado. Um PR pode
  então aparecer em mais de uma página: fique com a **última** ocorrência de cada `id`.
- **O que é coletado:** issues (comentários + eventos de fechamento) e PRs
  (comentários da conversa + reviews + evento de merge), com `login` e
  `__typename` de cada ator (para filtrar bots). O bruto **não é filtrado**: bots,
  contas excluídas (`author: null`), self-interações e o recorte exato do período
  ficam para a normalização (#8). Detalhes das escolhas na docstring de `coleta/coletor.py`.
- Para ler o cache em Python: `coleta.coletor.carregarBrutos("issues")` / `("pulls")`.

### Normalização das interações (Etapa 2)

Com a coleta terminada, gera os dois arquivos versionados no repositório (sem rede e sem token):

```bash
python -m coleta.normalizacao   # dados/brutos/ → dados/interacoes.csv + dados/coleta_meta.json
```

- **Filtros:** só eventos dentro do período, sem contas excluídas, sem bots e sem
  self-interações, tanto no ator quanto no destinatário. Cada descarte é contado por
  motivo no `coleta_meta.json`.
- **Bots:** `__typename == "Bot"` ou login em `CONTAS_BOT` (`coleta/normalizacao.py`). A
  lista existe porque a API devolve o `scikit-learn-bot` como usuário comum. Outros logins
  terminados em "bot" são mantidos e avisados no log: confira e, se for o caso, inclua na lista.
- **Deduplicação:** `evento_id` único; fechamento conta uma vez por issue e pessoa.
- Uma coleta incompleta é recusada; uma terminada antes do fim do período gera aviso.
- Para ler em Python: `coleta.modelo.carregarInteracoes()`, que valida o arquivo.

### Aplicação de terminal (Etapa 2)

Depois da coleta (ou com o `dados/interacoes.csv` versionado no repositório):

```bash
python -m app.etapa2                 # menu interativo
python -m app.etapa2 --tudo          # roda tudo sem menu e imprime (resultados do relatório)
python -m app.etapa2 --dados tests/dados/interacoes_exemplo.csv --saida saida_exemplo
python -m app.etapa2 --tudo --seeds 42   # Label Propagation com uma seed só
python -m app.etapa2 --help          # --seeds, -k dos rankings
```

Menu: **1** carregar dados · **2** construir os 4 grafos e mostrar vértices, arestas e
isolados · **3** PageRank top-k (normal ou reverso, ponderado ou não) · **4** Label
Propagation (comunidades, modularidade Q, rodadas; pergunta as seeds) · **5** consultar um usuário (graus,
PageRank e posição em cada grafo, comunidade) · **6** exportar os `.gexf` com os logins.

Com os dados versionados (`dados/interacoes.csv`), `--tudo` roda em menos de um
segundo: 10.625 interações, 1.477 usuários; o consolidado tem 2.674 arestas.

O resultado do Label Propagation depende da seed (ordem de visita e desempates).
Por isso a aplicação roda as seeds `0-9` (padrão de `--seeds`) e fica com a execução
de maior modularidade, mostrando a faixa de Q obtida. Nas redes de revisão e
consolidada, Q varia de cerca de 0,02 a 0,24 entre as seeds.

### Algoritmos (Etapa 2)

Implementados do zero sobre a API da biblioteca; recebem qualquer `AbstractGraph` e
devolvem listas indexadas pelo vértice. Decisões em
[`docs/especificacao-algoritmos.md`](docs/especificacao-algoritmos.md).

```python
from analise import pageRank, grafoReverso, ranking, labelPropagation, modularidade, comunidades

pr = pageRank(g)                       # ponderado; ponderado=False para comparar
top10 = ranking(pr, 10)                # índices dos 10 maiores
gatekeepers = ranking(pageRank(grafoReverso(g)), 10)
rotulos = labelPropagation(g, seed=42)
q = modularidade(g, rotulos)
grupos = comunidades(rotulos)          # listas de vértices, da maior para a menor
```

### Resultados do relatório (Etapa 2)

As tabelas e o gráfico da seção 6 saem direto dos dados, sem cópia à mão:

```bash
python -m app.resultados   # relatorio/gerado/*.tex + saida/analise/<rede>-{pagerank,comunidades,gephi}.gexf
```

Nos `.gexf` de `saida/analise/`, o peso do vértice é o PageRank (`-pagerank`) ou o
índice da comunidade (`-comunidades`, 0 = a maior; −1 = sem aresta naquela rede).
No Gephi, use-o para dimensionar ou colorir os vértices. Para a figura do relatório,
use `<rede>-gephi.gexf`: ele tem os atributos `pagerank` (tamanho) e `comunidade`
(cor, como categoria `C0`, `C1`…) e não inclui os vértices isolados.

A Figura 2 (`relatorio/figuras/consolidado-gephi.png`) é gerada com os módulos do
próprio Gephi, sem abrir a interface: `relatorio/figuras/gerar-figura.sh` (precisa do
Gephi 0.11 descompactado em `~/gephi-0.11.4` ou em `GEPHI_HOME` e de um JDK 17+ com
`javac`). O layout tem posições iniciais e semente fixas, então a figura sai igual a
cada execução.

Para compilar o relatório: `relatorio/` já tem o `sbc-template.sty` e o `sbc.bst`.
Envie a pasta ao Overleaf (pdfLaTeX) ou rode `cd relatorio && latexmk -pdf main.tex`.

### Reprodução completa

Sem token e sem rede, a partir dos dados versionados:

```bash
pip install -r requirements.txt
pytest -q                       # todos os testes
python -m app.etapa2 --tudo     # constrói as redes, roda os algoritmos, grava saida/*.gexf
python -m app.resultados        # gera as tabelas do relatório e os .gexf da análise
```

Para refazer também a coleta: configure o `.env` e rode `python -m coleta.coletor` e
`python -m coleta.normalizacao` (seções acima). A coleta usada no relatório foi feita
em 13/12/2026; uma nova coleta pode diferir um pouco, porque o GitHub muda
(contas excluídas, comentários apagados).

### Entrega (#16)

```bash
python -m app.entrega                    # usa o único .pdf em relatorio/
python -m app.entrega --pdf caminho.pdf  # ou indique o PDF
```

Gera `trabalho-grafos-entrega.zip` com uma pasta `trabalho-grafos/` contendo:
os arquivos versionados no git (código, testes, dados normalizados, docs, fontes LaTeX
e este README), os `.gexf` gerados na hora (`saida/`, `saida/analise/`, `saida/demo/`)
e o PDF como `relatorio/relatorio.pdf`. O `.env` e os dados brutos ficam de fora.
O script recusa montar o pacote se `relatorio/gerado/` não corresponder aos dados
e avisa se houver alterações não commitadas. Ao final, mostra a lista da issue #16
conferida.

## Decisões de implementação (Etapa 1)

Detalhes em [`docs/especificacao-biblioteca.md`](docs/especificacao-biblioteca.md). Resumo:

- **Pesos iniciais:** vértice `0.0`; aresta `1.0` ao ser inserida.
- **Exceções** (`grafos/exceptions.py`, base `GraphError`):
  - índice fora de `[0, n-1]` ou não inteiro (inclusive `bool`) → `InvalidVertexError`;
  - laço `(u, u)` → `SelfLoopError`;
  - remover / consultar ou definir peso de aresta inexistente → `EdgeNotFoundError`.
  - fora da hierarquia: `numVertices` inválido no construtor → `TypeError`/`ValueError`;
    `labels` com tamanho diferente de `numVertices` em `exportToGEPHI` → `ValueError`.
- **`addEdge` idempotente:** repetir não duplica nem altera o peso já definido.
  Remover e reinserir volta o peso para `1.0`.
- **`isDivergent` / `isConvergent`:** exigem duas arestas **existentes e distintas**.
- **Convenções para grafos triviais:** com 0 ou 1 vértice, `isConnected()` e
  `isCompleteGraph()` retornam `True` (vacuidade).
- **Matriz:** existência (`bool`) e peso (`float`) em matrizes separadas, para
  distinguir "sem aresta" de "aresta com peso 0".
- **Lista:** `dict` de sucessores com peso + `set` de predecessores (índice reverso),
  deixando graus em O(1).
- **Auxiliares fora da API obrigatória:** `getSuccessors(u)` e `getPredecessors(u)`
  (listas ordenadas — mesma saída nas duas representações).
- **Gephi:** GEXF 1.2draft, `defaultedgetype="directed"`, peso de aresta em `weight`,
  peso de vértice como atributo `weight` (double). `exportToGEPHI(path, labels=None)`
  aceita rótulos opcionais (logins do GitHub na Etapa 2).

## Convenções

- **Métodos públicos em `camelCase`** (nomes literais do enunciado); arquivos de
  módulo em `snake_case`.
- Grafo **simples e direcionado**: sem laços, sem arestas múltiplas.
- As decisões de design estão em `docs/` — leia antes de codar.

## Tarefas

Legenda: ⬜ a fazer · 🔧 em andamento · ✅ concluído.

### Etapa 1

| Issue | Entrega | Responsável | Arquivos | Status |
|---|---|---|---|---|
| #2 | Matriz de adjacência | André | `grafos/adjacency_matrix_graph.py` | ✅ PR #19 |
| #3 | Lista de adjacência | André | `grafos/adjacency_list_graph.py` | ✅ PR #25 |
| #4 | Validações na base, demonstração, testes e README | João Vitor | `grafos/abstract_graph.py`, `app/demo.py`, `tests/test_graphs.py`, `README.md` | ✅ PR #1 |
| #5 | Revisar e mergear os PRs; `pytest` todo verde | todos | — | ✅ |
| #6 | Conferir os `.gexf` no Gephi e a versão do GEXF | André | `.gitignore`, `docs/especificacao-biblioteca.md` | ✅ |

Com a matriz e a lista implementadas, os testes passam nas duas representações.

**André — `AdjacencyListGraph`** (substituir cada `raise NotImplementedError`):
- [x] `_putEdge` / `_deleteEdge`: manter `_adj` **e** `_pred` consistentes.
- [x] `getVertexOutDegree` / `getVertexInDegree` em O(1) (`len`).
- [x] `getSuccessors` / `getPredecessors`: devolver **ordenado** (`sorted(...)`), para
  coincidir com a matriz. Sem `sorted` falham `test_sucessores_predecessores_ordenados`
  e `test_equivalencia_export` (que compara os dois `.gexf` byte a byte).
- [x] `getEdgeWeight` / `setEdgeWeight`: `EdgeNotFoundError` se a aresta não existe;
  guardar o peso como `float`.
- [x] Métodos públicos validam índices (`self._validateVertex`) → `InvalidVertexError`.

**Fechamento da Etapa 1 (todos):**
- [x] `pytest -q` todo verde e `python -m app.demo` rodando sem erro.
- [x] Abrir o `.gexf` da demo no Gephi Lite e conferir direção e pesos (o da matriz e o
  da lista são idênticos).
- [x] Versão do GEXF: fica a 1.2draft (motivo em `docs/especificacao-biblioteca.md`).
- [x] `saida/` está no `.gitignore`: os `.gexf` são gerados de novo pela demo e pela
  aplicação. Na entrega (#16), gerar e incluir no `.zip`.

### Etapa 2

Especificações: `docs/especificacao-modelagem.md` e `docs/especificacao-algoritmos.md`.
Interfaces entre as partes: `docs/contrato-etapa2.md` (aprovado no PR #17).

| Issue | Tarefa | Responsável | Status |
|---|---|---|---|
| #7 | Coletor do GitHub (GraphQL + token em `.env`): paginação, rate limit, erros, cache em `dados/` | André | ✅ PR #20 |
| #8 | Normalização em `Interacao`, filtros (bots, `ghost`, self-interações), deduplicação + testes | André | ✅ PR #29 |
| #9 | Construção dos 4 grafos (`addOrAccumulate`) + mapa login ↔ índice + exportação para o Gephi com os logins | João Vitor | ✅ PR #31 |
| #10 | PageRank ponderado (normal e reverso; ponderado × não ponderado) + testes | João Vitor | ✅ PR #21/#23 |
| #11 | Label Propagation ponderado + modularidade `Q` + testes | João Vitor | ✅ PR #18 |
| #12 | Aplicação de terminal: carregar dados, construir grafos, V/E, algoritmos, consultas, exportação | João Vitor | ✅ PR #28/#31/#33 |
| #13 | Análise: tabelas, gráficos e visualizações no Gephi | João Vitor | ✅ PR #35/#38 |
| #14 | Relatório SBC (7–15 páginas) com contribuições individuais + PDF e fontes LaTeX | João Vitor | ✅ PR #32–#36/#38 |
| #26 | Relatório: descrição da biblioteca (seção 3) | João Vitor | ✅ PR #32 |
| #27 | Relatório: coleta e modelagem (seção 4) | João Vitor | ✅ PR #32 |
| #15 | Apresentação e demonstração | André e João Vitor | ⬜ |
| #16 | Empacotar a entrega (`.zip`): código, testes, dados/scripts, `.gexf`, relatório, README | João Vitor | ✅ PR #37 (`python -m app.entrega`) |

## Git / GitHub Classroom

O histórico é usado para avaliar a contribuição individual — façam commits
**reais e distribuídos** por todos os integrantes (nada de um único "dump").
Fluxo combinado: uma branch e um PR por tarefa, **sempre com base no `main`**. Para
adiantar o projeto, os PRs são mergeados sem revisão individual; haverá uma revisão
geral no fim.

```bash
git switch main && git pull
git switch -c etapa2/<tarefa>
git add <arquivos-da-tarefa>
git commit -m "..."
git push -u origin etapa2/<tarefa>
gh pr create --base main --fill
gh pr merge --merge --delete-branch   # apaga a branch no GitHub e na máquina
```
