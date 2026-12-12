"""Classe abstrata da biblioteca de grafos.

Concentra o comportamento independente da representação: invariantes de
inserção/remoção (template method), relações entre vértices, pesos de vértice,
conectividade, completude e exportação. As subclasses concretas implementam
apenas o armazenamento (ver métodos abstratos no fim do arquivo).
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from abc import ABC, abstractmethod
from collections import deque

from .exceptions import EdgeNotFoundError, InvalidVertexError, SelfLoopError

# Pesos default (documentados na especificação).
DEFAULT_VERTEX_WEIGHT = 0.0
DEFAULT_EDGE_WEIGHT = 1.0


class AbstractGraph(ABC):
    """Grafo simples e direcionado. Vértices são inteiros em [0, numVertices - 1]."""

    def __init__(self, numVertices: int) -> None:
        if isinstance(numVertices, bool) or not isinstance(numVertices, int):
            raise TypeError("numVertices deve ser um inteiro")
        if numVertices < 0:
            raise ValueError("numVertices deve ser >= 0")
        self._numVertices = numVertices
        self._edgeCount = 0
        self._vertexWeights = [DEFAULT_VERTEX_WEIGHT] * numVertices

    # ------------------------------------------------------------------ #
    # Helpers internos
    # ------------------------------------------------------------------ #
    def _validateVertex(self, *vertices: int) -> None:
        """Garante que todos os índices estão em [0, numVertices - 1]."""
        for v in vertices:
            # bool é subclasse de int em Python: rejeitar explicitamente True/False.
            if isinstance(v, bool) or not isinstance(v, int):
                raise InvalidVertexError(
                    f"vértice deve ser int (não bool), recebeu {v!r}"
                )
            if not (0 <= v < self._numVertices):
                if self._numVertices == 0:
                    raise InvalidVertexError(
                        f"vértice {v!r} inválido: o grafo não tem vértices"
                    )
                raise InvalidVertexError(
                    f"vértice {v!r} fora de [0, {self._numVertices - 1}]"
                )

    # ------------------------------------------------------------------ #
    # Contadores (estado compartilhado)
    # ------------------------------------------------------------------ #
    def getVertexCount(self) -> int:
        return self._numVertices

    def getEdgeCount(self) -> int:
        return self._edgeCount

    # ------------------------------------------------------------------ #
    # Inserção / remoção — invariantes na base (template method)
    # ------------------------------------------------------------------ #
    def addEdge(self, u: int, v: int) -> None:
        """Insere a aresta (u, v). Idempotente; proíbe laço."""
        self._validateVertex(u, v)
        if u == v:
            raise SelfLoopError(f"laço ({u}, {u}) não é permitido em grafo simples")
        if self.hasEdge(u, v):
            return  # idempotente: não duplica nem altera o peso existente
        self._putEdge(u, v, DEFAULT_EDGE_WEIGHT)
        self._edgeCount += 1

    def removeEdge(self, u: int, v: int) -> None:
        """Remove a aresta (u, v). Lança EdgeNotFoundError se não existir."""
        self._validateVertex(u, v)
        if not self.hasEdge(u, v):
            raise EdgeNotFoundError(f"aresta ({u}, {v}) não existe")
        self._deleteEdge(u, v)
        self._edgeCount -= 1

    # ------------------------------------------------------------------ #
    # Relações entre vértices (derivadas de hasEdge)
    # ------------------------------------------------------------------ #
    def isSuccessor(self, u: int, v: int) -> bool:
        """v é sucessor de u sse existe a aresta (u, v)."""
        self._validateVertex(u, v)
        return self.hasEdge(u, v)

    def isPredecessor(self, u: int, v: int) -> bool:
        """u é predecessor de v sse existe a aresta (u, v)."""
        self._validateVertex(u, v)
        return self.hasEdge(u, v)

    def isDivergent(self, u1: int, v1: int, u2: int, v2: int) -> bool:
        """Duas arestas existentes e distintas com a mesma origem."""
        self._validateVertex(u1, v1, u2, v2)
        if (u1, v1) == (u2, v2):
            return False
        return u1 == u2 and self.hasEdge(u1, v1) and self.hasEdge(u2, v2)

    def isConvergent(self, u1: int, v1: int, u2: int, v2: int) -> bool:
        """Duas arestas existentes e distintas com o mesmo destino."""
        self._validateVertex(u1, v1, u2, v2)
        if (u1, v1) == (u2, v2):
            return False
        return v1 == v2 and self.hasEdge(u1, v1) and self.hasEdge(u2, v2)

    def isIncident(self, u: int, v: int, x: int) -> bool:
        """x é extremidade da aresta (u, v) (que deve existir)."""
        self._validateVertex(u, v, x)
        return self.hasEdge(u, v) and (x == u or x == v)

    # ------------------------------------------------------------------ #
    # Pesos de vértice (vetor compartilhado)
    # ------------------------------------------------------------------ #
    def setVertexWeight(self, v: int, w: float) -> None:
        self._validateVertex(v)
        self._vertexWeights[v] = float(w)

    def getVertexWeight(self, v: int) -> float:
        self._validateVertex(v)
        return self._vertexWeights[v]

    # ------------------------------------------------------------------ #
    # Propriedades globais
    # ------------------------------------------------------------------ #
    def isEmptyGraph(self) -> bool:
        """Verdadeiro quando não há arestas."""
        return self._edgeCount == 0

    def isCompleteGraph(self) -> bool:
        """Exige (u, v) e (v, u) para todo par distinto.

        Como o grafo é simples (sem laços nem arestas múltiplas), o número
        máximo de arestas é n*(n-1); atingi-lo equivale a estar completo.
        Por vacuidade, grafos com 0 ou 1 vértice são completos (e também vazios).
        """
        n = self._numVertices
        return self._edgeCount == n * (n - 1)

    def isConnected(self) -> bool:
        """Conectividade fraca: BFS ignorando a direção das arestas.

        Por convenção, grafos com 0 ou 1 vértice são considerados conexos.
        """
        n = self._numVertices
        if n <= 1:
            return True
        visited = [False] * n
        visited[0] = True
        reached = 1
        queue = deque([0])
        while queue:
            u = queue.popleft()
            for w in self._undirectedNeighbors(u):
                if not visited[w]:
                    visited[w] = True
                    reached += 1
                    queue.append(w)
        return reached == n

    def _undirectedNeighbors(self, u: int):
        """União (sem repetição) de sucessores e predecessores de u."""
        return set(self.getSuccessors(u)) | set(self.getPredecessors(u))

    # ------------------------------------------------------------------ #
    # Exportação para o Gephi (GEXF 1.2draft)
    # ------------------------------------------------------------------ #
    def exportToGEPHI(self, path: str, labels: list[str] | None = None) -> None:
        """Exporta em GEXF (direcionado, com pesos de aresta e de vértice).

        labels[i] é o rótulo do vértice i (ex.: login do GitHub na Etapa 2);
        se None, usa o próprio índice.
        """
        n = self._numVertices
        if labels is None:
            labels = [str(i) for i in range(n)]
        elif len(labels) != n:
            raise ValueError(
                f"labels deve ter {n} elementos (um por vértice), recebeu {len(labels)}"
            )

        gexf = ET.Element(
            "gexf",
            {"xmlns": "http://www.gexf.net/1.2draft", "version": "1.2"},
        )
        graph = ET.SubElement(
            gexf, "graph", {"mode": "static", "defaultedgetype": "directed"}
        )

        # Declaração do atributo de peso de vértice (o Gephi não tem peso de nó nativo).
        attributes = ET.SubElement(graph, "attributes", {"class": "node"})
        ET.SubElement(
            attributes, "attribute", {"id": "0", "title": "weight", "type": "double"}
        )

        nodes = ET.SubElement(graph, "nodes")
        for i in range(n):
            node = ET.SubElement(nodes, "node", {"id": str(i), "label": str(labels[i])})
            attvalues = ET.SubElement(node, "attvalues")
            ET.SubElement(
                attvalues,
                "attvalue",
                {"for": "0", "value": str(self.getVertexWeight(i))},
            )

        edges = ET.SubElement(graph, "edges")
        edgeId = 0
        for u in range(n):
            for v in self.getSuccessors(u):
                ET.SubElement(
                    edges,
                    "edge",
                    {
                        "id": str(edgeId),
                        "source": str(u),
                        "target": str(v),
                        "weight": str(self.getEdgeWeight(u, v)),
                    },
                )
                edgeId += 1

        ET.ElementTree(gexf).write(path, encoding="UTF-8", xml_declaration=True)

    # ================================================================== #
    # Métodos abstratos — cada representação implementa só o armazenamento
    # ================================================================== #
    @abstractmethod
    def hasEdge(self, u: int, v: int) -> bool:
        """Existência da aresta (u, v)."""

    @abstractmethod
    def _putEdge(self, u: int, v: int, weight: float) -> None:
        """Armazena a aresta (já validada e sabidamente nova)."""

    @abstractmethod
    def _deleteEdge(self, u: int, v: int) -> None:
        """Remove a aresta (sabidamente existente)."""

    @abstractmethod
    def getVertexOutDegree(self, u: int) -> int:
        """Grau de saída (contagem de arestas que partem de u)."""

    @abstractmethod
    def getVertexInDegree(self, u: int) -> int:
        """Grau de entrada (contagem de arestas que chegam a u)."""

    @abstractmethod
    def getSuccessors(self, u: int) -> list[int]:
        """Lista de índices v tais que existe a aresta (u, v), em ordem crescente.

        A ordem faz parte do contrato: as duas representações devolvem
        exatamente a mesma lista, e por isso a exportação GEXF sai idêntica.
        """

    @abstractmethod
    def getPredecessors(self, u: int) -> list[int]:
        """Lista de índices w tais que existe a aresta (w, u), em ordem crescente.

        A ordem faz parte do contrato (ver getSuccessors).
        """

    @abstractmethod
    def getEdgeWeight(self, u: int, v: int) -> float:
        """Peso da aresta (u, v). Lança EdgeNotFoundError se não existir."""

    @abstractmethod
    def setEdgeWeight(self, u: int, v: int, w: float) -> None:
        """Define o peso da aresta (u, v). Lança EdgeNotFoundError se não existir."""
