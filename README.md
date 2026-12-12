# Trabalho Prático — Teoria de Grafos e Computabilidade (2026/2)

Biblioteca própria de grafos + análise de rede de colaboração do GitHub
(repositório-alvo: **scikit-learn/scikit-learn**). PUC Minas, Prof. Gabriel Fonseca.

> **Restrição do enunciado:** é proibido usar bibliotecas prontas de grafos
> (NetworkX, JGraphT etc.). HTTP, dados, testes e visualização são permitidos
> desde que não substituam o que foi pedido.

## Integrantes

| Integrante | GitHub | Etapa 1 | Etapa 2 |
|---|---|---|---|
| **André** | `Aklages` | `AdjacencyMatrixGraph` | coleta dos dados do GitHub, normalização e filtros |
| **Filipe** | `fillmello` | `AdjacencyListGraph` | construção dos grafos, PageRank, conferência no Gephi |
| **João Vitor** | `jvplorencini` | validações da base, demonstração, testes, documentação | Label Propagation, aplicação de terminal, empacotamento da entrega |

Análise dos resultados, relatório e apresentação são de todos. O relatório final
deve explicitar a contribuição individual de cada um.

O andamento de cada tarefa fica nas *issues* do repositório e no quadro do GitHub
Projects **Trabalho Grafos** (colunas Backlog → Ready → In progress → In review → Done).

## Estrutura

```
trabalho-grafos/
├── grafos/                       # biblioteca (Etapa 1) — pacote "grafos" (NÃO "graphlib": colide com a stdlib)
│   ├── exceptions.py             # hierarquia de exceções
│   ├── abstract_graph.py         # API comum + invariantes (template method) + export GEXF
│   ├── adjacency_matrix_graph.py # representação por matriz
│   └── adjacency_list_graph.py   # representação por listas (dict) + índice reverso
├── coleta/                       # Etapa 2 — dados do GitHub
│   └── coletor.py                # cliente GraphQL, paginação, rate limit, cache em dados/brutos/
├── app/
│   └── demo.py                   # demonstração de toda a API nas duas representações
├── tests/
│   ├── test_graphs.py            # testes unitários (rodam nas duas representações)
│   └── test_coletor.py           # testes do coletor (sem rede)
├── docs/                         # especificações de design (ler antes de implementar)
│   ├── planejamento.md
│   ├── especificacao-biblioteca.md
│   ├── especificacao-modelagem.md
│   └── especificacao-algoritmos.md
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

Legenda: ⬜ a fazer · 🔎 em revisão · ✅ concluído.

### Etapa 1

| Issue | Entrega | Responsável | Arquivos | Status |
|---|---|---|---|---|
| #2 | Matriz de adjacência | André | `grafos/adjacency_matrix_graph.py` | ⬜ |
| #3 | Lista de adjacência | Filipe | `grafos/adjacency_list_graph.py` | ⬜ |
| #4 | Validações na base, demonstração, testes e README | João Vitor | `grafos/abstract_graph.py`, `app/demo.py`, `tests/test_graphs.py`, `README.md` | 🔎 PR #1 |
| #5 | Revisar e mergear os PRs; `pytest` todo verde | todos | — | ⬜ |
| #6 | Conferir os `.gexf` no Gephi e a versão do GEXF | Filipe | — | ⬜ |

A demonstração e boa parte dos testes **só passam depois que as duas classes
concretas forem implementadas** (os testes já descrevem o comportamento esperado).

**André — `AdjacencyMatrixGraph`** (substituir cada `raise NotImplementedError`):
- [ ] `_putEdge` / `_deleteEdge`: atualizar `_adj` (existência) e `_w` (peso) juntos;
  ao remover, zerar o peso.
- [ ] `getVertexOutDegree` (linha `u`) e `getVertexInDegree` (coluna `u`).
- [ ] `getSuccessors` / `getPredecessors`: listas em ordem crescente de índice.
- [ ] `getEdgeWeight` / `setEdgeWeight`: `EdgeNotFoundError` se a aresta não existe;
  guardar o peso como `float`.
- [ ] Métodos públicos validam índices (`self._validateVertex`) → `InvalidVertexError`.

**Filipe — `AdjacencyListGraph`** (substituir cada `raise NotImplementedError`):
- [ ] `_putEdge` / `_deleteEdge`: manter `_adj` **e** `_pred` consistentes.
- [ ] `getVertexOutDegree` / `getVertexInDegree` em O(1) (`len`).
- [ ] `getSuccessors` / `getPredecessors`: devolver **ordenado** (`sorted(...)`), para
  coincidir com a matriz. Sem `sorted` falham `test_sucessores_predecessores_ordenados`
  e `test_equivalencia_export` (que compara os dois `.gexf` byte a byte).
- [ ] `getEdgeWeight` / `setEdgeWeight`: `EdgeNotFoundError` se a aresta não existe;
  guardar o peso como `float`.
- [ ] Métodos públicos validam índices (`self._validateVertex`) → `InvalidVertexError`.

**Fechamento da Etapa 1 (todos):**
- [ ] `pytest -q` todo verde e `python -m app.demo` rodando sem erro.
- [ ] Abrir os `.gexf` de `saida/` no Gephi e conferir direção e pesos; decidir a
  versão do GEXF (1.2draft vs 1.3) conforme o Gephi usado.
- [ ] Decidir se `saida/` vai para o `.gitignore`.

### Etapa 2

Especificações: `docs/especificacao-modelagem.md` e `docs/especificacao-algoritmos.md`.
Interfaces entre as partes: `docs/contrato-etapa2.md` (proposta em discussão no PR #17).

| Issue | Tarefa | Responsável | Status |
|---|---|---|---|
| #7 | Coletor do GitHub (GraphQL + token em `.env`): paginação, rate limit, erros, cache em `dados/` | André | ⬜ |
| #8 | Normalização em `Interacao`, filtros (bots, `ghost`, self-interações), deduplicação + testes | André | ⬜ |
| #9 | Construção dos 4 grafos (`addOrAccumulate`) + exportação para o Gephi com os logins | Filipe | ⬜ |
| #10 | PageRank ponderado (normal e reverso; ponderado × não ponderado) + testes | Filipe | ⬜ |
| #11 | Label Propagation ponderado + modularidade `Q` + testes | João Vitor | 🔎 PR #18 |
| #12 | Aplicação de terminal: carregar dados, construir grafos, V/E, algoritmos, consultas, exportação | João Vitor | ⬜ |
| #13 | Análise: tabelas, gráficos e visualizações no Gephi | todos | ⬜ |
| #14 | Relatório SBC (7–15 páginas) com contribuições individuais + PDF e fontes LaTeX | todos | ⬜ |
| #15 | Apresentação e demonstração | todos | ⬜ |
| #16 | Empacotar a entrega (`.zip`): código, testes, dados/scripts, `.gexf`, relatório, README | João Vitor | ⬜ |

## Git / GitHub Classroom

O histórico é usado para avaliar a contribuição individual — façam commits
**reais e distribuídos** por todos os integrantes (nada de um único "dump").
Fluxo sugerido: uma branch e um PR por tarefa, revisado por outro integrante.

```bash
git switch -c etapa1/<tarefa>
git add <arquivos-da-tarefa>
git commit -m "..."
git push -u origin etapa1/<tarefa>
```
