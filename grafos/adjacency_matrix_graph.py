"""Representação por matriz de adjacência.

Existência e peso são armazenados SEPARADAMENTE (ver docs/especificacao-biblioteca.md):
unir os dois impediria distinguir "sem aresta" de uma aresta com peso 0.
"""

from __future__ import annotations

from .abstract_graph import AbstractGraph
from .exceptions import EdgeNotFoundError


class AdjacencyMatrixGraph(AbstractGraph):
    def __init__(self, numVertices: int) -> None:
        super().__init__(numVertices)
        self._adj = [[False] * numVertices for _ in range(numVertices)]  # existência
        self._w = [[0.0] * numVertices for _ in range(numVertices)]      # peso

    def hasEdge(self, u: int, v: int) -> bool:
        self._validateVertex(u, v)
        return self._adj[u][v]

    # ------------------------------------------------------------------ #
    # A IMPLEMENTAR (ver docs/especificacao-biblioteca.md)
    # ------------------------------------------------------------------ #
    def _putEdge(self, u: int, v: int, weight: float) -> None:
        # TODO: _adj[u][v] = True ; _w[u][v] = weight
        raise NotImplementedError

    def _deleteEdge(self, u: int, v: int) -> None:
        # TODO: _adj[u][v] = False ; _w[u][v] = 0.0
        raise NotImplementedError

    def getVertexOutDegree(self, u: int) -> int:
        # TODO: contar True na LINHA u
        raise NotImplementedError

    def getVertexInDegree(self, u: int) -> int:
        # TODO: contar True na COLUNA u
        raise NotImplementedError

    def getSuccessors(self, u: int) -> list[int]:
        # TODO: [v for v in range(n) if _adj[u][v]]
        raise NotImplementedError

    def getPredecessors(self, u: int) -> list[int]:
        # TODO: [w for w in range(n) if _adj[w][u]]
        raise NotImplementedError

    def getEdgeWeight(self, u: int, v: int) -> float:
        # TODO: validar; se não existe -> EdgeNotFoundError; senão _w[u][v]
        raise NotImplementedError

    def setEdgeWeight(self, u: int, v: int, w: float) -> None:
        # TODO: validar; se não existe -> EdgeNotFoundError; senão _w[u][v] = float(w)
        raise NotImplementedError
