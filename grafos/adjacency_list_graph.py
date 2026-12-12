"""Representação por listas de adjacência (dicionários) + índice reverso.

_adj[u] = {v: peso} guarda os sucessores de u com o peso da aresta.
_pred[v] = {u, ...} é o índice reverso dos predecessores — mantido para dar
getVertexInDegree e getPredecessors em O(1) (ver docs/especificacao-biblioteca.md).
Quem implementar _putEdge/_deleteEdge precisa manter os DOIS consistentes.
"""

from __future__ import annotations

from .abstract_graph import AbstractGraph
from .exceptions import EdgeNotFoundError


class AdjacencyListGraph(AbstractGraph):
    def __init__(self, numVertices: int) -> None:
        super().__init__(numVertices)
        self._adj: list[dict[int, float]] = [dict() for _ in range(numVertices)]
        self._pred: list[set[int]] = [set() for _ in range(numVertices)]

    def hasEdge(self, u: int, v: int) -> bool:
        self._validateVertex(u, v)
        return v in self._adj[u]

    # ------------------------------------------------------------------ #
    # A IMPLEMENTAR (ver docs/especificacao-biblioteca.md)
    # ------------------------------------------------------------------ #
    def _putEdge(self, u: int, v: int, weight: float) -> None:
        # TODO: _adj[u][v] = weight ; _pred[v].add(u)
        raise NotImplementedError

    def _deleteEdge(self, u: int, v: int) -> None:
        # TODO: del _adj[u][v] ; _pred[v].discard(u)
        raise NotImplementedError

    def getVertexOutDegree(self, u: int) -> int:
        # TODO: len(_adj[u])
        raise NotImplementedError

    def getVertexInDegree(self, u: int) -> int:
        # TODO: len(_pred[u])
        raise NotImplementedError

    def getSuccessors(self, u: int) -> list[int]:
        # TODO: sorted(_adj[u])  -- ordem crescente (dict guarda ordem de inserção)
        raise NotImplementedError

    def getPredecessors(self, u: int) -> list[int]:
        # TODO: sorted(_pred[u])  -- ordem crescente (set não tem ordem garantida)
        raise NotImplementedError

    def getEdgeWeight(self, u: int, v: int) -> float:
        # TODO: validar; se não existe -> EdgeNotFoundError; senão _adj[u][v]
        raise NotImplementedError

    def setEdgeWeight(self, u: int, v: int, w: float) -> None:
        # TODO: validar; se não existe -> EdgeNotFoundError; senão _adj[u][v] = float(w)
        raise NotImplementedError
