"""Testes do PageRank ponderado e do grafo reverso (Etapa 2).

Rodam contra as DUAS representações da biblioteca. Dependem de
AdjacencyMatrixGraph e AdjacencyListGraph implementadas.

    pytest -q tests/test_pagerank.py
"""

import random

import pytest

from analise import (
    ResultadoPageRank,
    grafoReverso,
    pageRank,
    pageRankDetalhado,
    ranking,
)
from grafos import AdjacencyListGraph, AdjacencyMatrixGraph

CLASSES = [AdjacencyMatrixGraph, AdjacencyListGraph]
SEEDS = list(range(15))
D = 0.85


@pytest.fixture(params=CLASSES, ids=lambda c: c.__name__)
def graph_cls(request):
    return request.param


# ---------------------------------------------------------------------- #
# Auxiliares
# ---------------------------------------------------------------------- #
def _aresta(g, u, v, w=1.0):
    g.addEdge(u, v)
    g.setEdgeWeight(u, v, w)


def _grafo(cls, n, arestas):
    """arestas: lista de (u, v) ou (u, v, w)."""
    g = cls(n)
    for a in arestas:
        _aresta(g, *a)
    return g


def _grafoAleatorio(cls, n, p, seed, pesos=(2, 3, 4, 5)):
    rng = random.Random(seed)
    g = cls(n)
    for u in range(n):
        for v in range(n):
            if u != v and rng.random() < p:
                _aresta(g, u, v, float(rng.choice(pesos)))
    return g


def _arestas(g):
    n = g.getVertexCount()
    return {(u, v, g.getEdgeWeight(u, v)) for u in range(n) for v in g.getSuccessors(u)}


def _proximo(a, b, tol=1e-6):
    return len(a) == len(b) and all(abs(x - y) <= tol for x, y in zip(a, b))


def _referencia(g, d=D, ponderado=True):
    """PageRank por definição, sobre a matriz de transição densa.

    Implementação independente (não usa analise.pagerank): monta a matriz
    P[u][v] com as linhas dangling uniformes e itera até a diferença ser
    desprezível.
    """
    n = g.getVertexCount()
    P = [[0.0] * n for _ in range(n)]
    for u in range(n):
        pesos = {
            v: (g.getEdgeWeight(u, v) if ponderado else 1.0)
            for v in range(n)
            if g.hasEdge(u, v)
        }
        total = sum(pesos.values())
        for v in range(n):
            P[u][v] = pesos.get(v, 0.0) / total if total > 0 else 1.0 / n
    pr = [1.0 / n] * n
    for _ in range(10_000):
        novo = [
            (1 - d) / n + d * sum(pr[u] * P[u][v] for u in range(n))
            for v in range(n)
        ]
        if sum(abs(a - b) for a, b in zip(novo, pr)) < 1e-14:
            return novo
        pr = novo
    return pr


# ---------------------------------------------------------------------- #
# Casos de borda
# ---------------------------------------------------------------------- #
def test_grafo_vazio(graph_cls):
    r = pageRankDetalhado(graph_cls(0))
    assert r == ResultadoPageRank([], 0, True)
    assert pageRank(graph_cls(0)) == []


def test_um_vertice(graph_cls):
    assert pageRank(graph_cls(1)) == [pytest.approx(1.0)]


def test_sem_arestas_e_uniforme(graph_cls):
    # todos dangling: a massa é redistribuída igualmente
    assert _proximo(pageRank(graph_cls(4)), [0.25] * 4, 1e-12)


def test_ciclo_e_uniforme(graph_cls):
    g = _grafo(graph_cls, 3, [(0, 1, 5.0), (1, 2, 2.0), (2, 0, 3.0)])
    assert _proximo(pageRank(g), [1 / 3] * 3)


# ---------------------------------------------------------------------- #
# Valores conhecidos
# ---------------------------------------------------------------------- #
def test_dois_vertices_valor_exato(graph_cls):
    # 0 -> 1, e 1 é dangling. Resolvendo o sistema: pr[0] = 1 / (2 + d).
    g = _grafo(graph_cls, 2, [(0, 1)])
    pr = pageRank(g, epsilon=1e-12)
    assert pr[0] == pytest.approx(1 / (2 + D))
    assert pr[1] == pytest.approx(1 - 1 / (2 + D))


def test_estrela_centro_ganha(graph_cls):
    g = _grafo(graph_cls, 5, [(i, 0) for i in range(1, 5)])
    pr = pageRank(g)
    assert all(pr[0] > pr[i] for i in range(1, 5))
    assert _proximo(pr[1:], [pr[1]] * 4, 1e-12)  # folhas simétricas


@pytest.mark.parametrize("seed", SEEDS)
def test_igual_a_referencia_ponderado(graph_cls, seed):
    g = _grafoAleatorio(graph_cls, 12, 0.2, seed)
    assert _proximo(pageRank(g, epsilon=1e-12), _referencia(g), 1e-9)


@pytest.mark.parametrize("seed", SEEDS)
def test_igual_a_referencia_nao_ponderado(graph_cls, seed):
    g = _grafoAleatorio(graph_cls, 12, 0.2, seed)
    assert _proximo(
        pageRank(g, epsilon=1e-12, ponderado=False),
        _referencia(g, ponderado=False),
        1e-9,
    )


@pytest.mark.parametrize("d", [0.0, 0.5, 1.0])
def test_igual_a_referencia_outros_d(graph_cls, d):
    g = _grafoAleatorio(graph_cls, 10, 0.3, 7)
    pr = pageRank(g, d=d, epsilon=1e-13, maxIteracoes=10_000)
    assert _proximo(pr, _referencia(g, d=d), 1e-8)


def test_d_zero_e_uniforme(graph_cls):
    g = _grafo(graph_cls, 3, [(0, 1), (2, 1)])
    assert _proximo(pageRank(g, d=0.0), [1 / 3] * 3, 1e-12)


# ---------------------------------------------------------------------- #
# Propriedades
# ---------------------------------------------------------------------- #
@pytest.mark.parametrize("seed", SEEDS)
def test_soma_um_e_positivo(graph_cls, seed):
    g = _grafoAleatorio(graph_cls, 15, 0.15, seed)
    for ponderado in (True, False):
        pr = pageRank(g, ponderado=ponderado)
        assert sum(pr) == pytest.approx(1.0)
        assert all(x > 0 for x in pr)
        assert sum(pageRank(grafoReverso(g), ponderado=ponderado)) == pytest.approx(1.0)


def test_peso_altera_resultado(graph_cls):
    # 0 distribui para 1 (peso 3) e 2 (peso 1); 1 e 2 voltam para 0.
    g = _grafo(graph_cls, 3, [(0, 1, 3.0), (0, 2, 1.0), (1, 0, 1.0), (2, 0, 1.0)])
    pond = pageRank(g)
    naoPond = pageRank(g, ponderado=False)
    assert pond[1] > pond[2]
    assert naoPond[1] == pytest.approx(naoPond[2])


def test_nao_ponderado_igual_a_pesos_unitarios(graph_cls):
    g = _grafoAleatorio(graph_cls, 12, 0.25, 3)
    unit = graph_cls(12)
    for u, v, _ in _arestas(g):
        _aresta(unit, u, v, 1.0)
    assert pageRank(g, ponderado=False) == pageRank(unit)


def test_escala_dos_pesos_nao_importa(graph_cls):
    g = _grafoAleatorio(graph_cls, 12, 0.25, 5)
    escalado = graph_cls(12)
    for u, v, w in _arestas(g):
        _aresta(escalado, u, v, 10 * w)
    assert _proximo(pageRank(g), pageRank(escalado), 1e-12)


def test_componentes_simetricas_tem_mesma_massa(graph_cls):
    # dois ciclos idênticos e desconexos: cada um fica com metade
    g = _grafo(graph_cls, 6, [(0, 1), (1, 2), (2, 0), (3, 4), (4, 5), (5, 3)])
    pr = pageRank(g)
    assert sum(pr[:3]) == pytest.approx(0.5)
    assert sum(pr[3:]) == pytest.approx(0.5)


def test_aresta_peso_zero_nao_transporta(graph_cls):
    # 0 -> 1 com peso 0 equivale a 0 sem saída (dangling)
    com = _grafo(graph_cls, 3, [(0, 1, 0.0), (1, 2, 1.0), (2, 1, 1.0)])
    sem = _grafo(graph_cls, 3, [(1, 2, 1.0), (2, 1, 1.0)])
    assert _proximo(pageRank(com), pageRank(sem), 1e-12)


def test_peso_zero_so_numa_das_saidas(graph_cls):
    com = _grafo(graph_cls, 3, [(0, 1, 0.0), (0, 2, 2.0), (2, 0, 1.0)])
    sem = _grafo(graph_cls, 3, [(0, 2, 2.0), (2, 0, 1.0)])
    assert _proximo(pageRank(com), pageRank(sem), 1e-12)


def test_representacoes_dao_o_mesmo_resultado():
    for seed in SEEDS:
        m = _grafoAleatorio(AdjacencyMatrixGraph, 14, 0.2, seed)
        lst = _grafoAleatorio(AdjacencyListGraph, 14, 0.2, seed)
        assert pageRank(m) == pageRank(lst)
        assert pageRank(grafoReverso(m)) == pageRank(grafoReverso(lst))


def test_nao_altera_o_grafo(graph_cls):
    g = _grafoAleatorio(graph_cls, 10, 0.3, 1)
    antes = _arestas(g)
    pageRank(g)
    pageRank(g, ponderado=False)
    assert _arestas(g) == antes


# ---------------------------------------------------------------------- #
# Convergência e parâmetros
# ---------------------------------------------------------------------- #
def test_detalhado_converge(graph_cls):
    g = _grafoAleatorio(graph_cls, 15, 0.2, 2)
    r = pageRankDetalhado(g)
    assert r.convergiu
    assert 1 <= r.iteracoes < 100
    assert r.valores == pageRank(g)


def test_para_no_limite_de_iteracoes(graph_cls):
    g = _grafo(graph_cls, 3, [(0, 1), (1, 2)])
    r = pageRankDetalhado(g, maxIteracoes=1)
    assert r.iteracoes == 1
    assert not r.convergiu
    assert sum(r.valores) == pytest.approx(1.0)  # mesmo sem convergir


def test_epsilon_menor_mais_iteracoes(graph_cls):
    g = _grafoAleatorio(graph_cls, 15, 0.2, 4)
    grosso = pageRankDetalhado(g, epsilon=1e-3)
    fino = pageRankDetalhado(g, epsilon=1e-12)
    assert grosso.iteracoes < fino.iteracoes
    assert grosso.convergiu and fino.convergiu


@pytest.mark.parametrize("d", [-0.1, 1.1, True, "0.85"])
def test_d_invalido(graph_cls, d):
    with pytest.raises(ValueError, match="d deve estar"):
        pageRank(graph_cls(2), d=d)


@pytest.mark.parametrize("epsilon", [0, -1e-8])
def test_epsilon_invalido(graph_cls, epsilon):
    with pytest.raises(ValueError, match="epsilon"):
        pageRank(graph_cls(2), epsilon=epsilon)


def test_max_iteracoes_invalido(graph_cls):
    with pytest.raises(ValueError, match="maxIteracoes"):
        pageRank(graph_cls(2), maxIteracoes=0)


def test_peso_negativo_rejeitado(graph_cls):
    g = _grafo(graph_cls, 2, [(0, 1, -1.0)])
    with pytest.raises(ValueError, match="pesos >= 0"):
        pageRank(g)
    # na versão não ponderada o peso é ignorado
    assert sum(pageRank(g, ponderado=False)) == pytest.approx(1.0)


# ---------------------------------------------------------------------- #
# Grafo reverso
# ---------------------------------------------------------------------- #
def test_reverso_inverte_arestas_e_mantem_pesos(graph_cls):
    g = _grafoAleatorio(graph_cls, 10, 0.3, 9)
    r = grafoReverso(g)
    assert type(r) is graph_cls
    assert r.getVertexCount() == g.getVertexCount()
    assert r.getEdgeCount() == g.getEdgeCount()
    assert _arestas(r) == {(v, u, w) for u, v, w in _arestas(g)}


def test_reverso_copia_peso_dos_vertices(graph_cls):
    g = graph_cls(3)
    g.setVertexWeight(1, 7.5)
    r = grafoReverso(g)
    assert [r.getVertexWeight(v) for v in range(3)] == [0.0, 7.5, 0.0]


def test_reverso_nao_altera_original_e_e_independente(graph_cls):
    g = _grafo(graph_cls, 3, [(0, 1, 2.0), (1, 2, 3.0)])
    antes = _arestas(g)
    r = grafoReverso(g)
    r.addEdge(0, 2)
    assert _arestas(g) == antes


def test_reverso_do_reverso_e_o_original(graph_cls):
    g = _grafoAleatorio(graph_cls, 10, 0.3, 11)
    assert _arestas(grafoReverso(grafoReverso(g))) == _arestas(g)


def test_reverso_vazio(graph_cls):
    assert grafoReverso(graph_cls(0)).getVertexCount() == 0


def test_reverso_destaca_quem_age(graph_cls):
    # 1, 2 e 3 comentam (ator -> autor) no PR de 0: no normal 0 lidera;
    # no reverso, 0 vira quem "distribui" e os atores sobem.
    g = _grafo(graph_cls, 4, [(1, 0), (2, 0), (3, 0)])
    assert ranking(pageRank(g))[0] == 0
    rev = pageRank(grafoReverso(g))
    assert all(rev[i] > rev[0] for i in (1, 2, 3))


# ---------------------------------------------------------------------- #
# Ranking
# ---------------------------------------------------------------------- #
def test_ranking_ordem_decrescente():
    assert ranking([0.1, 0.5, 0.2, 0.2]) == [1, 2, 3, 0]


def test_ranking_empate_pelo_menor_indice():
    assert ranking([0.25] * 4) == [0, 1, 2, 3]


def test_ranking_top_k():
    valores = [0.1, 0.4, 0.3, 0.2]
    assert ranking(valores, 2) == [1, 2]
    assert ranking(valores, 0) == []
    assert ranking(valores, 10) == [1, 2, 3, 0]
    assert ranking([], 3) == []


def test_ranking_k_negativo():
    with pytest.raises(ValueError, match="k deve ser"):
        ranking([0.5, 0.5], -1)
