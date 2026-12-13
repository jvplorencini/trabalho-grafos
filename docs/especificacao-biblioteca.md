# Especificação — Biblioteca de Grafos (Etapa 1)

Grafo **simples e direcionado**: sem laços, sem arestas múltiplas. Vértices `0 .. n-1`, número fixado na criação. Linguagem: Python.

**Convenção de nomes:** `camelCase` nos métodos públicos (nomes literais do enunciado). Os arquivos de módulo seguem a convenção do Python (`snake_case`), que é o que o `import` espera.

## Princípio de design

Concentrar o máximo de comportamento na classe abstrata (critério "abstração e reutilização"). Os **invariantes** (validação, laço, idempotência, contador de arestas) ficam na base via *template method*; as concretas implementam só o **armazenamento**.

```
AbstractGraph (ABC)
├── AdjacencyMatrixGraph
└── AdjacencyListGraph
```

Módulos (pacote chamado `grafos`, **não** `graphlib` — este colide com um módulo da biblioteca padrão do Python):
```
grafos/
├── __init__.py
├── exceptions.py
├── abstract_graph.py
├── adjacency_matrix_graph.py
└── adjacency_list_graph.py
```

## Mapa da API

Métodos em `camelCase` (nomes literais do enunciado). "Camada" indica onde o método é implementado.

| Método | Camada |
|---|---|
| `getVertexCount` | base |
| `getEdgeCount` | base (contador compartilhado) |
| `hasEdge` | **abstrato** |
| `addEdge` | base (template) → `_putEdge` abstrato |
| `removeEdge` | base (template) → `_deleteEdge` abstrato |
| `isSuccessor` | base (= `hasEdge`) |
| `isPredecessor` | base (= `hasEdge`) |
| `isDivergent` | base |
| `isConvergent` | base |
| `isIncident` | base |
| `getVertexInDegree` | **abstrato** |
| `getVertexOutDegree` | **abstrato** |
| `setVertexWeight` | base (vetor compartilhado) |
| `getVertexWeight` | base |
| `setEdgeWeight` | **abstrato** |
| `getEdgeWeight` | **abstrato** |
| `isConnected` | base (BFS não-direcionado) |
| `isEmptyGraph` | base |
| `isCompleteGraph` | base |
| `exportToGEPHI` | base |
| `getSuccessors` (auxiliar) | **abstrato** |
| `getPredecessors` (auxiliar) | **abstrato** |

`getSuccessors` / `getPredecessors` retornam uma `list` de índices dos vizinhos **em ordem crescente** (decisão: as duas representações devolvem exatamente a mesma lista, e a exportação GEXF sai idêntica; na lista de adjacência isso exige `sorted(...)`). Não estão na API obrigatória, mas são necessários para `isConnected`, `exportToGEPHI` e os algoritmos da Etapa 2. Adicionar é permitido; proibido é substituir a biblioteca por uma externa.

## Invariantes (viram testes unitários)

- `addEdge` **idempotente** (não duplica).
- Laço `(u, u)` → `SelfLoopError`.
- Índice inválido (fora de `[0, n-1]` ou não inteiro — inclusive `bool`, que em Python é subclasse de `int`) → `InvalidVertexError`.
- Construtor: `numVertices` não inteiro → `TypeError`; negativo → `ValueError`.
- Consultar/definir peso de aresta inexistente → `EdgeNotFoundError`.
- `removeEdge` de aresta inexistente → **`EdgeNotFoundError`** (decisão: alinhado a "operações inconsistentes lançam exceção"; `addEdge` é idempotente, `removeEdge` não é).
- Contadores consistentes após toda operação; operação que lança exceção não altera o estado.
- `addEdge` repetido não altera o peso já definido; remover e reinserir volta o peso ao default.

## Representações

**`AdjacencyMatrixGraph`** — existência e peso **separados**:
- `_adj[u][v]: bool` (existência) e `_w[u][v]: float` (peso). Unir os dois impede distinguir "sem aresta" de peso 0.
- `getVertexOutDegree(u)` = soma da linha; `getVertexInDegree(u)` = soma da coluna.

**`AdjacencyListGraph`** — dicionário de sucessores + índice reverso:
- `_adj[u] = {v: peso}` (sucessores).
- `_pred[v] = {u, ...}` (predecessores) — **decisão: manter o índice reverso** para `getVertexInDegree` e `getPredecessors` em O(1); senão viram O(V·grau). Custo: manter `_pred` consistente em `_putEdge`/`_deleteEdge`.

## Exceções (`exceptions.py`)

`GraphError` (base) → `InvalidVertexError`, `EdgeNotFoundError`, `SelfLoopError`.

## Pesos default (documentados)

- Peso de vértice inicial: `0.0`.
- Peso de aresta ao inserir sem valor explícito: `1.0`.
- Na Etapa 2 o peso é sempre definido explicitamente (ver especificação de modelagem).

## Semântica resolvida

- `isSuccessor(u,v)` e `isPredecessor(u,v)` → ambos retornam `hasEdge(u,v)`.
- `isDivergent` / `isConvergent`: duas arestas **existentes e distintas** com mesma origem / mesmo destino (decisão: exigir `(u1,v1) != (u2,v2)`).
- `isIncident(u,v,x)`: aresta `(u,v)` existe e `x ∈ {u, v}`.
- `isCompleteGraph`: para todo par distinto, exige `(u,v)` **e** `(v,u)` — equivalente a `getEdgeCount == n*(n-1)` (grafo simples, sem laços).
- Grafos com 0 ou 1 vértice: `isConnected()` e `isCompleteGraph()` retornam `True` (vacuidade); com 0 vértices o grafo é ao mesmo tempo vazio e completo.
- `isConnected`: conectividade **fraca** — BFS/DFS a partir de 0 tratando vizinhança como `getSuccessors(u) ∪ getPredecessors(u)`; conexo sse alcança os `n` vértices.

## Exportação para Gephi (GEXF)

Formato: **GEXF** (XML, um arquivo). O Gephi lê quatro coisas:
1. `defaultedgetype="directed"` → direção.
2. `weight="..."` na `<edge>` → coluna *Weight* (usada em métricas/espessura).
3. `label` no `<node>` → índice (Etapa 1) ou login do GitHub (Etapa 2).
4. Peso de vértice → **atributo customizado** `type="double"` (o Gephi não tem peso de nó nativo).

Assinatura (default opcional preserva a assinatura obrigatória):
```python
def exportToGEPHI(self, path: str, labels: list[str] | None = None) -> None:
    # labels[i] = rótulo do vértice i; se None, usa o índice.
    # len(labels) != numVertices -> ValueError.
```
Gerar com `xml.etree.ElementTree` (stdlib — escape de XML grátis). Namespace: `http://www.gexf.net/1.2draft`, `version="1.2"`.

**Versão (decisão): 1.2draft.** O importador do Gephi (`ImporterGEXF.java`) reconhece as versões 1.0 a 1.3 no 0.9.2, no 0.10.1 e no 0.11.4 (a mais recente em dez/2026). Nada do que exportamos (direção, rótulo, peso de aresta e um atributo de vértice) depende da 1.3, então a 1.2 serve sem mudar o código.

**Conferência (dez/2026):** o `.gexf` da demo foi aberto no Gephi Lite (versão web). Os 5 nós, os rótulos, a direção e o peso das 5 arestas e o peso dos vértices (`v3` = 7, demais 0) saíram como esperado. No Gephi desktop, a compatibilidade foi verificada só pela leitura do código do importador.

**Aresta com peso 0:** a biblioteca aceita, mas o Gephi 0.11.4 **descarta** essas arestas ao importar (`ImportContainerImpl.verify()`) e registra um erro no relatório de importação. Não afeta a Etapa 2, em que todo peso é ≥ 2.

Plano B (CSV): `nodes.csv` (`Id,Label,Weight`) + `edges.csv` (`Source,Target,Type,Weight` com `Type=Directed`).

## Entregáveis da Etapa 1

- Biblioteca (`AbstractGraph` + duas concretas).
- Aplicação de demonstração: exercita as duas representações e **todas** as operações.
- Testes unitários: resultados esperados, casos-limite, exceções, **equivalência entre as duas representações** (mesma sequência de operações → mesmo resultado externo nas duas classes).
- README: execução + decisões de implementação.

Ferramentas: `abc.ABC`/`abstractmethod`, `pytest`, `numpy` opcional para a matriz (permitido).

## Decisões a confirmar

Nenhuma pendente (versão do GEXF decidida acima: 1.2draft).
