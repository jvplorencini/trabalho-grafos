"""Aplicação de demonstração da biblioteca (Etapa 1).

Deve exercitar as DUAS representações e TODAS as operações da API:
criação, inserção/remoção de arestas, sucessores/predecessores, convergência,
divergência, incidência, graus, pesos, conectividade, grafo vazio/completo e
exportação para o Gephi.

Rodar (a partir da raiz do repositório):  python -m app.demo
"""

from grafos import AdjacencyListGraph, AdjacencyMatrixGraph


def demonstrar(g) -> None:
    """Exercita toda a API sobre o grafo g e imprime os resultados."""
    # TODO: implementar a demonstração completa da API.
    raise NotImplementedError


def main() -> None:
    print("== Matriz de adjacência ==")
    demonstrar(AdjacencyMatrixGraph(5))
    print("== Lista de adjacência ==")
    demonstrar(AdjacencyListGraph(5))


if __name__ == "__main__":
    main()
