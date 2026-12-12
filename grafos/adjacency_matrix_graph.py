"""Representação por matriz de adjacência.

Existência e peso são armazenados SEPARADAMENTE (ver docs/especificacao-biblioteca.md):
unir os dois impediria distinguir "sem aresta" de uma aresta com peso 0.

Complexidade (n = número de vértices):
    memória                                 O(n²)
    hasEdge, addEdge, removeEdge            O(1)
    getEdgeWeight, setEdgeWeight            O(1)
    getVertexOutDegree, getVertexInDegree   O(n)
    getSuccessors, getPredecessors          O(n)
"""

from __future__ import annotations

from .abstract_graph import AbstractGraph
from .exceptions import EdgeNotFoundError


class AdjacencyMatrixGraph(AbstractGraph):
    def __init__(self, numVertices: int) -> None:
        super().__init__(numVertices)
        self._adj = [[False] * numVertices for _ in range(numVertices)]  # existência
        self._w = [[0.0] * numVertices for _ in range(numVertices)]      # peso

    # ------------------------------------------------------------------ #
    # Armazenamento
    # ------------------------------------------------------------------ #
    def hasEdge(self, u: int, v: int) -> bool:
        self._validateVertex(u, v)
        return self._adj[u][v]

    def _putEdge(self, u: int, v: int, weight: float) -> None:
        self._adj[u][v] = True
        self._w[u][v] = float(weight)

    def _deleteEdge(self, u: int, v: int) -> None:
        self._adj[u][v] = False
        self._w[u][v] = 0.0

    # ------------------------------------------------------------------ #
    # Graus e vizinhança
    # ------------------------------------------------------------------ #
    def getVertexOutDegree(self, u: int) -> int:
        self._validateVertex(u)
        return sum(self._adj[u])  # linha u

    def getVertexInDegree(self, u: int) -> int:
        self._validateVertex(u)
        return sum(1 for row in self._adj if row[u])  # coluna u

    def getSuccessors(self, u: int) -> list[int]:
        self._validateVertex(u)
        row = self._adj[u]
        return [v for v in range(self._numVertices) if row[v]]

    def getPredecessors(self, u: int) -> list[int]:
        self._validateVertex(u)
        return [w for w in range(self._numVertices) if self._adj[w][u]]

    # ------------------------------------------------------------------ #
    # Pesos de aresta
    # ------------------------------------------------------------------ #
    def getEdgeWeight(self, u: int, v: int) -> float:
        if not self.hasEdge(u, v):  # hasEdge valida os índices
            raise EdgeNotFoundError(f"aresta ({u}, {v}) não existe")
        return self._w[u][v]

    def setEdgeWeight(self, u: int, v: int, w: float) -> None:
        if not self.hasEdge(u, v):  # hasEdge valida os índices
            raise EdgeNotFoundError(f"aresta ({u}, {v}) não existe")
        self._w[u][v] = float(w)
