"""Testes da biblioteca de grafos (Etapa 1).

Rodam contra as DUAS representações (parametrizadas), garantindo comportamento
externo equivalente. Enquanto as concretas não estiverem implementadas, vários
testes falham (abordagem TDD): implemente adjacency_matrix_graph.py e
adjacency_list_graph.py até tudo ficar verde.

    pytest -q
"""

import pytest

from grafos import (
    AdjacencyListGraph,
    AdjacencyMatrixGraph,
    EdgeNotFoundError,
    InvalidVertexError,
    SelfLoopError,
)

CLASSES = [AdjacencyMatrixGraph, AdjacencyListGraph]


@pytest.fixture(params=CLASSES, ids=lambda c: c.__name__)
def graph_cls(request):
    return request.param


def test_construcao(graph_cls):
    g = graph_cls(5)
    assert g.getVertexCount() == 5
    assert g.getEdgeCount() == 0
    assert g.isEmptyGraph()


def test_add_e_has_edge(graph_cls):
    g = graph_cls(3)
    g.addEdge(0, 1)
    assert g.hasEdge(0, 1)
    assert not g.hasEdge(1, 0)          # é direcionado
    assert g.getEdgeCount() == 1


def test_add_edge_idempotente(graph_cls):
    g = graph_cls(3)
    g.addEdge(0, 1)
    g.addEdge(0, 1)
    assert g.getEdgeCount() == 1


def test_laco_proibido(graph_cls):
    g = graph_cls(3)
    with pytest.raises(SelfLoopError):
        g.addEdge(1, 1)


def test_indice_invalido(graph_cls):
    g = graph_cls(3)
    with pytest.raises(InvalidVertexError):
        g.addEdge(0, 5)
    with pytest.raises(InvalidVertexError):
        g.hasEdge(-1, 0)


def test_remove_edge(graph_cls):
    g = graph_cls(3)
    g.addEdge(0, 1)
    g.removeEdge(0, 1)
    assert not g.hasEdge(0, 1)
    assert g.getEdgeCount() == 0


def test_remove_edge_inexistente(graph_cls):
    g = graph_cls(3)
    with pytest.raises(EdgeNotFoundError):
        g.removeEdge(0, 1)


def test_graus(graph_cls):
    g = graph_cls(3)
    g.addEdge(0, 1)
    g.addEdge(0, 2)
    g.addEdge(1, 2)
    assert g.getVertexOutDegree(0) == 2
    assert g.getVertexInDegree(2) == 2
    assert g.getVertexInDegree(0) == 0


def test_sucessores_predecessores(graph_cls):
    g = graph_cls(3)
    g.addEdge(0, 1)
    g.addEdge(0, 2)
    assert sorted(g.getSuccessors(0)) == [1, 2]
    assert g.getPredecessors(1) == [0]


def test_pesos_de_aresta(graph_cls):
    g = graph_cls(3)
    g.addEdge(0, 1)
    assert g.getEdgeWeight(0, 1) == 1.0     # default
    g.setEdgeWeight(0, 1, 4.5)
    assert g.getEdgeWeight(0, 1) == 4.5


def test_peso_aresta_inexistente(graph_cls):
    g = graph_cls(3)
    with pytest.raises(EdgeNotFoundError):
        g.getEdgeWeight(0, 1)
    with pytest.raises(EdgeNotFoundError):
        g.setEdgeWeight(0, 1, 2.0)


def test_pesos_de_vertice(graph_cls):
    g = graph_cls(3)
    assert g.getVertexWeight(0) == 0.0
    g.setVertexWeight(0, 2.0)
    assert g.getVertexWeight(0) == 2.0


def test_relacoes(graph_cls):
    g = graph_cls(4)
    g.addEdge(0, 1)
    g.addEdge(0, 2)   # diverge de (0,1): mesma origem
    g.addEdge(3, 1)   # converge com (0,1): mesmo destino
    assert g.isSuccessor(0, 1)
    assert g.isPredecessor(0, 1)
    assert g.isDivergent(0, 1, 0, 2)
    assert not g.isDivergent(0, 1, 0, 1)      # mesma aresta não diverge
    assert g.isConvergent(0, 1, 3, 1)
    assert g.isIncident(0, 1, 0)
    assert not g.isIncident(0, 1, 2)


def test_vazio_e_completo(graph_cls):
    g = graph_cls(3)
    assert g.isEmptyGraph()
    assert not g.isCompleteGraph()
    for u in range(3):
        for v in range(3):
            if u != v:
                g.addEdge(u, v)
    assert g.isCompleteGraph()
    assert not g.isEmptyGraph()


def test_conectividade_fraca(graph_cls):
    g = graph_cls(3)
    g.addEdge(0, 1)
    assert not g.isConnected()      # vértice 2 isolado
    g.addEdge(2, 1)                 # fraca ignora a direção
    assert g.isConnected()


def test_equivalencia_entre_representacoes():
    """Mesma sequência de operações -> mesmo resultado externo nas duas classes."""
    ops = [(0, 1), (0, 2), (1, 2), (2, 3), (3, 0)]
    gm = AdjacencyMatrixGraph(4)
    gl = AdjacencyListGraph(4)
    for u, v in ops:
        gm.addEdge(u, v)
        gl.addEdge(u, v)
    assert gm.getEdgeCount() == gl.getEdgeCount()
    for u in range(4):
        assert gm.getVertexOutDegree(u) == gl.getVertexOutDegree(u)
        assert gm.getVertexInDegree(u) == gl.getVertexInDegree(u)
        assert sorted(gm.getSuccessors(u)) == sorted(gl.getSuccessors(u))
        assert sorted(gm.getPredecessors(u)) == sorted(gl.getPredecessors(u))
    assert gm.isConnected() == gl.isConnected()
