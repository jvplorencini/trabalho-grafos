"""Aplicação de demonstração da biblioteca (Etapa 1).

Exercita as DUAS representações e TODAS as operações da API:
criação, inserção/remoção de arestas, sucessores/predecessores, convergência,
divergência, incidência, graus, pesos, conectividade, grafo vazio/completo e
exportação para o Gephi.

Rodar (a partir da raiz do repositório):  python -m app.demo
Os arquivos .gexf são gravados em saida/ (criada se não existir; outra pasta
pode ser passada como argumento: python -m app.demo minha_pasta).
"""

from __future__ import annotations

import os
import sys

from grafos import (
    AbstractGraph,
    AdjacencyListGraph,
    AdjacencyMatrixGraph,
    EdgeNotFoundError,
    InvalidVertexError,
    SelfLoopError,
)


def secao(titulo: str) -> None:
    print(f"\n--- {titulo} ---")


def demonstrar(g: AbstractGraph, pastaSaida: str) -> None:
    """Exercita toda a API sobre o grafo g (5 vértices) e imprime os resultados."""
    nome = type(g).__name__

    secao("Criação")
    print(f"vértices = {g.getVertexCount()}, arestas = {g.getEdgeCount()}")
    print(f"isEmptyGraph() = {g.isEmptyGraph()}")
    print(f"isConnected()  = {g.isConnected()}  (5 vértices isolados)")

    secao("Inserção de arestas")
    arestas = [(0, 1), (0, 2), (1, 2), (3, 2), (2, 3)]
    for u, v in arestas:
        g.addEdge(u, v)
        print(f"addEdge({u}, {v})")
    g.addEdge(0, 1)
    print(f"addEdge(0, 1) de novo (idempotente) -> arestas = {g.getEdgeCount()}")
    print(f"hasEdge(0, 1) = {g.hasEdge(0, 1)}, hasEdge(1, 0) = {g.hasEdge(1, 0)}")

    secao("Sucessores e predecessores")
    print(f"isSuccessor(0, 1)   = {g.isSuccessor(0, 1)}   (1 é sucessor de 0)")
    print(f"isSuccessor(1, 0)   = {g.isSuccessor(1, 0)}")
    print(f"isPredecessor(0, 1) = {g.isPredecessor(0, 1)}   (0 é predecessor de 1)")
    print(f"getSuccessors(0)    = {g.getSuccessors(0)}")
    print(f"getPredecessors(2)  = {g.getPredecessors(2)}")

    secao("Divergência, convergência e incidência")
    print(f"isDivergent(0,1, 0,2)  = {g.isDivergent(0, 1, 0, 2)}  (mesma origem 0)")
    print(f"isDivergent(0,1, 1,2)  = {g.isDivergent(0, 1, 1, 2)}")
    print(f"isConvergent(0,2, 1,2) = {g.isConvergent(0, 2, 1, 2)}  (mesmo destino 2)")
    print(f"isConvergent(0,1, 0,2) = {g.isConvergent(0, 1, 0, 2)}")
    print(f"isIncident(0,1, 1)     = {g.isIncident(0, 1, 1)}")
    print(f"isIncident(0,1, 4)     = {g.isIncident(0, 1, 4)}")

    secao("Graus")
    for u in range(g.getVertexCount()):
        print(
            f"vértice {u}: entrada = {g.getVertexInDegree(u)}, "
            f"saída = {g.getVertexOutDegree(u)}"
        )

    secao("Pesos")
    print(f"getEdgeWeight(0, 1) = {g.getEdgeWeight(0, 1)}  (default)")
    g.setEdgeWeight(0, 1, 2.5)
    g.setEdgeWeight(2, 3, 5.0)
    print(f"setEdgeWeight(0, 1, 2.5) -> {g.getEdgeWeight(0, 1)}")
    print(f"getVertexWeight(3) = {g.getVertexWeight(3)}  (default)")
    g.setVertexWeight(3, 7.0)
    print(f"setVertexWeight(3, 7.0) -> {g.getVertexWeight(3)}")

    secao("Remoção")
    g.removeEdge(1, 2)
    print(f"removeEdge(1, 2) -> hasEdge(1, 2) = {g.hasEdge(1, 2)}, "
          f"arestas = {g.getEdgeCount()}")

    secao("Conectividade (fraca)")
    print(f"isConnected() = {g.isConnected()}  (vértice 4 isolado)")
    g.addEdge(4, 3)
    print(f"addEdge(4, 3) -> isConnected() = {g.isConnected()}")

    secao("Tratamento de exceções")
    tentativas = [
        ("addEdge(1, 1)", lambda: g.addEdge(1, 1)),
        ("addEdge(0, 9)", lambda: g.addEdge(0, 9)),
        ("removeEdge(4, 0)", lambda: g.removeEdge(4, 0)),
        ("getEdgeWeight(4, 0)", lambda: g.getEdgeWeight(4, 0)),
    ]
    for descricao, operacao in tentativas:
        try:
            operacao()
            print(f"{descricao}: nenhuma exceção (inesperado)")
        except (SelfLoopError, InvalidVertexError, EdgeNotFoundError) as e:
            print(f"{descricao}: {type(e).__name__}: {e}")

    secao("Exportação para o Gephi")
    caminho = os.path.join(pastaSaida, f"demo_{nome}.gexf")
    g.exportToGEPHI(caminho, labels=[f"v{i}" for i in range(g.getVertexCount())])
    print(f"exportToGEPHI -> {caminho}")

    secao("Grafo vazio e completo")
    k = type(g)(3)
    print(f"novo grafo com 3 vértices: isEmptyGraph() = {k.isEmptyGraph()}, "
          f"isCompleteGraph() = {k.isCompleteGraph()}")
    for u in range(3):
        for v in range(3):
            if u != v:
                k.addEdge(u, v)
    print(f"após inserir as 6 arestas: isEmptyGraph() = {k.isEmptyGraph()}, "
          f"isCompleteGraph() = {k.isCompleteGraph()}")
    k.removeEdge(2, 0)
    print(f"após removeEdge(2, 0): isCompleteGraph() = {k.isCompleteGraph()}")


def main() -> None:
    pastaSaida = sys.argv[1] if len(sys.argv) > 1 else "saida"
    os.makedirs(pastaSaida, exist_ok=True)
    for cls in (AdjacencyMatrixGraph, AdjacencyListGraph):
        print(f"\n===== {cls.__name__} =====")
        demonstrar(cls(5), pastaSaida)


if __name__ == "__main__":
    main()
