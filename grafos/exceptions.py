"""Exceções da biblioteca de grafos."""


class GraphError(Exception):
    """Erro base da biblioteca de grafos."""


class InvalidVertexError(GraphError):
    """Índice de vértice fora de [0, numVertices - 1]."""


class EdgeNotFoundError(GraphError):
    """Operação sobre uma aresta inexistente (consultar/definir peso, remover)."""


class SelfLoopError(GraphError):
    """Tentativa de criar laço (u, u): proibido em grafo simples."""
