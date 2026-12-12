"""Representação por listas de adjacência (dicionários) + índice reverso.

_adj[u] = {v: peso} guarda os sucessores de u com o peso da aresta.
_pred[v] = {u, ...} é o índice reverso dos predecessores: sem ele, o grau de
entrada e os predecessores exigiriam percorrer as listas de todos os vértices
(ver docs/especificacao-biblioteca.md). _putEdge e _deleteEdge mantêm os dois
consistentes.

Complexidade (n = vértices, m = arestas, d = grau do vértice; dict/set em caso médio):
    memória                                 O(n + m)
    hasEdge, addEdge, removeEdge            O(1)
    getEdgeWeight, setEdgeWeight            O(1)
    getVertexOutDegree, getVertexInDegree   O(1)
    getSuccessors, getPredecessors          O(d log d), pela ordenação
"""

from __future__ import annotations

from .abstract_graph import AbstractGraph
from .exceptions import EdgeNotFoundError


class AdjacencyListGraph(AbstractGraph):
    def __init__(self, numVertices: int) -> None:
        super().__init__(numVertices)
        self._adj: list[dict[int, float]] = [dict() for _ in range(numVertices)]
        self._pred: list[set[int]] = [set() for _ in range(numVertices)]

    # ------------------------------------------------------------------ #
    # Armazenamento
    # ------------------------------------------------------------------ #
    def hasEdge(self, u: int, v: int) -> bool:
        self._validateVertex(u, v)
        return v in self._adj[u]

    def _putEdge(self, u: int, v: int, weight: float) -> None:
        self._adj[u][v] = float(weight)
        self._pred[v].add(u)

    def _deleteEdge(self, u: int, v: int) -> None:
        del self._adj[u][v]
        self._pred[v].remove(u)

    # ------------------------------------------------------------------ #
    # Graus e vizinhança
    # ------------------------------------------------------------------ #
    def getVertexOutDegree(self, u: int) -> int:
        self._validateVertex(u)
        return len(self._adj[u])

    def getVertexInDegree(self, u: int) -> int:
        self._validateVertex(u)
        return len(self._pred[u])

    # Ordem crescente, para coincidir com a matriz: o dict guarda a ordem de
    # inserção e o set não garante ordem.
    def getSuccessors(self, u: int) -> list[int]:
        self._validateVertex(u)
        return sorted(self._adj[u])

    def getPredecessors(self, u: int) -> list[int]:
        self._validateVertex(u)
        return sorted(self._pred[u])

    # ------------------------------------------------------------------ #
    # Pesos de aresta
    # ------------------------------------------------------------------ #
    def getEdgeWeight(self, u: int, v: int) -> float:
        if not self.hasEdge(u, v):  # hasEdge valida os índices
            raise EdgeNotFoundError(f"aresta ({u}, {v}) não existe")
        return self._adj[u][v]

    def setEdgeWeight(self, u: int, v: int, w: float) -> None:
        if not self.hasEdge(u, v):
            raise EdgeNotFoundError(f"aresta ({u}, {v}) não existe")
        self._adj[u][v] = float(w)
