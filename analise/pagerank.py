"""PageRank ponderado e direcionado (Etapa 2).

Importância estrutural por "surfista aleatório", implementada do zero sobre a
API da biblioteca da Etapa 1 (sem bibliotecas de grafos). Especificação em
docs/especificacao-algoritmos.md.

Referência: L. Page, S. Brin, R. Motwani e T. Winograd. "The PageRank Citation
Ranking: Bringing Order to the Web". Stanford InfoLab, 1999.

Decisões (documentar no relatório):
- Iteração de potência a partir da distribuição uniforme (1/N para todos).
- Ponderado: de u, o surfista segue a aresta (u, v) com probabilidade
  w(u, v) / Wout[u], em que Wout[u] é a FORÇA de saída (soma dos pesos), e não
  o grau de saída (contagem de arestas).
- Não ponderado (ponderado=False): todo peso conta como 1, para comparar com a
  versão ponderada ("como a ponderação altera os resultados").
- Vértice sem saída (dangling, Wout = 0) distribui seu PageRank igualmente entre
  todos os vértices; sem isso a soma vaza e deixa de ser 1.
- Parada: diferença L1 entre duas iterações < epsilon, ou maxIteracoes.
- Padrões: d = 0.85, epsilon = 1e-8, maxIteracoes = 100.
- Pesos negativos são rejeitados (na Etapa 2 os pesos são 2, 3, 4 ou 5
  acumulados). Aresta de peso 0 não transporta PageRank.
- Gatekeepers: PageRank do grafoReverso(g). Com arestas (ator -> autor), o
  normal destaca quem atrai engajamento; o reverso, quem revisa/fecha/mescla.
"""

from __future__ import annotations

from dataclasses import dataclass

from grafos import AbstractGraph


@dataclass(frozen=True)
class ResultadoPageRank:
    """Resultado completo de uma execução do PageRank.

    valores    -- valores[v] = PageRank de v; sum(valores) ≈ 1.
    iteracoes  -- quantas iterações de potência foram feitas.
    convergiu  -- True se parou porque a diferença L1 ficou abaixo de epsilon;
                  False se parou por atingir maxIteracoes.
    """

    valores: list[float]
    iteracoes: int
    convergiu: bool


def pageRank(
    g: AbstractGraph,
    d: float = 0.85,
    epsilon: float = 1e-8,
    maxIteracoes: int = 100,
    ponderado: bool = True,
) -> list[float]:
    """PageRank de cada vértice: pr[v] = PageRank de v, com sum(pr) ≈ 1.

    ponderado=False trata todo peso como 1. Para saber quantas iterações foram
    feitas e se houve convergência, use pageRankDetalhado.
    """
    return pageRankDetalhado(g, d, epsilon, maxIteracoes, ponderado).valores


def pageRankDetalhado(
    g: AbstractGraph,
    d: float = 0.85,
    epsilon: float = 1e-8,
    maxIteracoes: int = 100,
    ponderado: bool = True,
) -> ResultadoPageRank:
    """Igual a pageRank, mas informa também iterações e convergência."""
    if isinstance(d, bool) or not isinstance(d, (int, float)) or not 0 <= d <= 1:
        raise ValueError(f"d deve estar em [0, 1], recebeu {d!r}")
    if not epsilon > 0:
        raise ValueError(f"epsilon deve ser > 0, recebeu {epsilon!r}")
    if maxIteracoes < 1:
        raise ValueError("maxIteracoes deve ser >= 1")

    n = g.getVertexCount()
    if n == 0:
        return ResultadoPageRank([], 0, True)

    entradas, dangling = _transicoes(g, ponderado)

    pr = [1.0 / n] * n
    iteracoes = 0
    convergiu = False
    while iteracoes < maxIteracoes:
        iteracoes += 1
        massaDangling = sum(pr[u] for u in dangling)
        base = (1.0 - d) / n + d * massaDangling / n
        novo = [
            base + d * sum(pr[u] * p for u, p in entradas[v]) for v in range(n)
        ]
        diferenca = sum(abs(a - b) for a, b in zip(novo, pr))
        pr = novo
        if diferenca < epsilon:
            convergiu = True
            break
    return ResultadoPageRank(pr, iteracoes, convergiu)


def _transicoes(
    g: AbstractGraph, ponderado: bool
) -> tuple[list[list[tuple[int, float]]], list[int]]:
    """Pré-calcula as probabilidades de transição, uma vez só.

    entradas[v] = [(u, w(u,v) / Wout[u]), ...] para cada aresta (u, v) com
    Wout[u] > 0; dangling = vértices com Wout = 0. Percorre cada aresta uma vez
    via getSuccessors (O(V + E) chamadas à API), para cada iteração custar
    O(V + E) mesmo na matriz, em que getPredecessors é O(V) por chamada.
    """
    n = g.getVertexCount()
    saidas: list[list[tuple[int, float]]] = []
    for u in range(n):
        arestas = []
        for v in g.getSuccessors(u):
            w = g.getEdgeWeight(u, v) if ponderado else 1.0
            if w < 0:
                raise ValueError(
                    f"PageRank exige pesos >= 0; aresta ({u}, {v}) tem peso {w!r}"
                )
            arestas.append((v, w))
        saidas.append(arestas)

    entradas: list[list[tuple[int, float]]] = [[] for _ in range(n)]
    dangling: list[int] = []
    for u, arestas in enumerate(saidas):
        wout = sum(w for _, w in arestas)
        if wout == 0:
            dangling.append(u)
            continue
        for v, w in arestas:
            entradas[v].append((u, w / wout))  # peso 0 dá fração 0
    return entradas, dangling


def grafoReverso(g: AbstractGraph) -> AbstractGraph:
    """Novo grafo da mesma classe, com todas as arestas invertidas.

    A aresta (u, v) de peso w vira (v, u) de peso w; os pesos dos vértices são
    copiados. O grafo original não é alterado.
    """
    n = g.getVertexCount()
    r = type(g)(n)
    for v in range(n):
        r.setVertexWeight(v, g.getVertexWeight(v))
    for u in range(n):
        for v in g.getSuccessors(u):
            r.addEdge(v, u)
            r.setEdgeWeight(v, u, g.getEdgeWeight(u, v))
    return r


def ranking(valores: list[float], k: int | None = None) -> list[int]:
    """Vértices do maior para o menor valor; empate pelo menor índice.

    k limita o tamanho (top-k); k=None devolve todos.
    """
    if k is not None and k < 0:
        raise ValueError(f"k deve ser >= 0, recebeu {k!r}")
    ordem = sorted(range(len(valores)), key=lambda v: (-valores[v], v))
    return ordem if k is None else ordem[:k]
