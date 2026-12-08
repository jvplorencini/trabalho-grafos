# Trabalho Prático — Teoria de Grafos e Computabilidade (2026/2)

Biblioteca própria de grafos + análise de rede de colaboração do GitHub
(repositório-alvo: **scikit-learn/scikit-learn**). PUC Minas, Prof. Gabriel Fonseca.

> **Restrição do enunciado:** é proibido usar bibliotecas prontas de grafos
> (NetworkX, JGraphT etc.). HTTP, dados, testes e visualização são permitidos
> desde que não substituam o que foi pedido.

## Integrantes

- **André** — `AdjacencyMatrixGraph` (Etapa 1)
- **Filipe** — `AdjacencyListGraph` (Etapa 1)
- **João Vitor** — validações da classe base, aplicação de demonstração, testes
  unitários e documentação (Etapa 1)

Responsabilidades da Etapa 2 a definir. O relatório final deve explicitar a
contribuição individual de cada um.

## Estrutura

```
trabalho-grafos/
├── grafos/                       # biblioteca (Etapa 1) — pacote "grafos" (NÃO "graphlib": colide com a stdlib)
│   ├── exceptions.py             # hierarquia de exceções
│   ├── abstract_graph.py         # API comum + invariantes (template method) + export GEXF
│   ├── adjacency_matrix_graph.py # representação por matriz
│   └── adjacency_list_graph.py   # representação por listas (dict) + índice reverso
├── app/
│   └── demo.py                   # demonstração de toda a API nas duas representações
├── tests/
│   └── test_graphs.py            # testes unitários (rodam nas duas representações)
├── docs/                         # especificações de design (ler antes de implementar)
│   ├── planejamento.md
│   ├── especificacao-biblioteca.md
│   ├── especificacao-modelagem.md
│   └── especificacao-algoritmos.md
├── conftest.py                   # faz o pytest achar o pacote "grafos" a partir da raiz
├── requirements.txt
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

### Etapa 1

| Integrante | Entrega | Arquivos | Status |
|---|---|---|---|
| André | Matriz de adjacência | `grafos/adjacency_matrix_graph.py` | ⬜ pendente |
| Filipe | Lista de adjacência | `grafos/adjacency_list_graph.py` | ⬜ pendente |
| João Vitor | Validações na base, demonstração, testes e README | `grafos/abstract_graph.py`, `app/demo.py`, `tests/test_graphs.py`, `README.md` | ✅ pronto |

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
  coincidir com a matriz. Atenção: a dica no `TODO` do arquivo (`list(_adj[u].keys())`)
  está desatualizada — sem `sorted` falham `test_sucessores_predecessores_ordenados` e
  `test_equivalencia_export` (que compara os dois `.gexf` byte a byte).
- [ ] `getEdgeWeight` / `setEdgeWeight`: `EdgeNotFoundError` se a aresta não existe;
  guardar o peso como `float`.
- [ ] Métodos públicos validam índices (`self._validateVertex`) → `InvalidVertexError`.

**Fechamento da Etapa 1 (todos):**
- [ ] `pytest -q` todo verde e `python -m app.demo` rodando sem erro.
- [ ] Abrir os `.gexf` de `saida/` no Gephi e conferir direção e pesos; decidir a
  versão do GEXF (1.2draft vs 1.3) conforme o Gephi usado.
- [ ] Decidir se `saida/` vai para o `.gitignore`.

### Etapa 2 (responsáveis a definir)

Especificação em `docs/especificacao-modelagem.md` e `docs/especificacao-algoritmos.md`.

- [ ] Coletor do GitHub (GraphQL + token em `.env`): comentários, abertura/fechamento
  de issues, abertura de PRs, reviews/aprovações, merges — tratar paginação, rate
  limit, erros e dados ausentes; cache local em `dados/`.
- [ ] Normalização para `Interacao` + filtros (bots, `ghost`, self-interações) e mapa
  `login ↔ índice`.
- [ ] Construção dos 4 grafos (discussões, gerenciamento de issues, revisão, consolidado)
  com `addOrAccumulate` + exportação para o Gephi com os logins como rótulos.
- [ ] PageRank ponderado (normal e reverso; ponderado × não-ponderado).
- [ ] Label Propagation ponderado (seed fixa) + modularidade `Q`.
- [ ] Testes da transformação dos dados e dos dois algoritmos.
- [ ] Aplicação de terminal: carregar dados, construir grafos, mostrar V/E, rodar os
  algoritmos, consultar resultados e exportar.
- [ ] Análise: tabelas, gráficos e visualizações no Gephi.
- [ ] Relatório SBC (7–15 páginas) com contribuições individuais + PDF e fontes LaTeX.
- [ ] Empacotar a entrega (`.zip`): código, testes, dados/scripts, `.gexf`, relatório, README.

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
