"""Label Propagation ponderado + modularidade (Etapa 2).

Detecção de comunidades por propagação de rótulos, implementada do zero sobre a
API da biblioteca da Etapa 1 (sem bibliotecas de grafos). Especificação em
docs/especificacao-algoritmos.md.

Referência: U. N. Raghavan, R. Albert e S. Kumara. "Near linear time algorithm
to detect community structures in large-scale networks". Physical Review E 76,
036106 (2007).

Decisões (documentar no relatório):
- Comunidade não tem direção: o grafo é tratado como NÃO-direcionado ponderado.
  O peso entre u e v é a soma das duas direções (pesoNaoDirecionado).
- Atualização ASSÍNCRONA, com nova ordem aleatória dos vértices a cada rodada
  (evita a oscilação da versão síncrona em grafos bipartidos).
- Desempate: se o rótulo atual do vértice está entre os mais votados, ele é
  mantido; senão, sorteia-se um dos mais votados. Isso garante o critério de
  parada do artigo (todo vértice tem um rótulo de peso máximo na vizinhança).
- Reprodutibilidade: todo sorteio usa random.Random(seed).
- Vértice isolado forma uma comunidade sozinho.
- Os pesos devem ser positivos (na Etapa 2 são sempre 2, 3, 4 ou 5 acumulados).
"""

from __future__ import annotations

import random
from collections import defaultdict
from dataclasses import dataclass

from grafos import AbstractGraph

_TOLERANCIA = 1e-9  # empate entre somas de pesos (relativo)


# ---------------------------------------------------------------------- #
# Vizinhança não-direcionada
# ---------------------------------------------------------------------- #
def pesoNaoDirecionado(g: AbstractGraph, u: int, v: int) -> float:
    """Peso entre u e v ignorando a direção: w(u,v) + w(v,u).

    Cada direção é protegida com hasEdge, porque getEdgeWeight lança
    EdgeNotFoundError para aresta inexistente. Retorna 0.0 se não há aresta.
    """
    peso = 0.0
    if g.hasEdge(u, v):
        peso += g.getEdgeWeight(u, v)
    if g.hasEdge(v, u):
        peso += g.getEdgeWeight(v, u)
    return peso


def vizinhancaPonderada(g: AbstractGraph) -> list[dict[int, float]]:
    """viz[v] = {u: pesoNaoDirecionado(g, v, u)} para cada vizinho u de v.

    Montada percorrendo cada aresta uma única vez (O(V + E) chamadas à API),
    em vez de chamar pesoNaoDirecionado para cada par. Um vértice que é
    sucessor e predecessor de v aparece UMA vez, com os dois pesos somados.
    """
    n = g.getVertexCount()
    viz: list[dict[int, float]] = [defaultdict(float) for _ in range(n)]
    for u in range(n):
        for v in g.getSuccessors(u):
            w = g.getEdgeWeight(u, v)
            viz[u][v] += w
            viz[v][u] += w
    return [dict(d) for d in viz]


# ---------------------------------------------------------------------- #
# Label Propagation
# ---------------------------------------------------------------------- #
@dataclass(frozen=True)
class ResultadoLPA:
    """Resultado completo de uma execução do Label Propagation.

    rotulos   -- rotulos[v] = comunidade de v (renumerados para 0..k-1).
    rodadas   -- quantas rodadas (passadas por todos os vértices) foram feitas,
                 incluindo a última, em que nada mudou, se houve convergência.
    convergiu -- True se parou porque uma rodada inteira não mudou nenhum
                 rótulo; False se parou por atingir maxIteracoes.
    """

    rotulos: list[int]
    rodadas: int
    convergiu: bool


def labelPropagation(
    g: AbstractGraph, seed: int = 42, maxIteracoes: int = 100
) -> list[int]:
    """Executa o Label Propagation ponderado e devolve o rótulo de cada vértice.

    Retorno: lista `rotulos` com rotulos[v] = comunidade de v. Os rótulos são
    renumerados para 0..k-1 na ordem em que aparecem (vértice 0 está sempre na
    comunidade 0), para o resultado não depender dos índices internos.

    Para quando uma rodada inteira não muda nenhum rótulo, ou ao atingir
    maxIteracoes rodadas. Para saber qual dos dois aconteceu, use
    labelPropagationDetalhado.
    """
    return labelPropagationDetalhado(g, seed, maxIteracoes).rotulos


def labelPropagationDetalhado(
    g: AbstractGraph, seed: int = 42, maxIteracoes: int = 100
) -> ResultadoLPA:
    """Igual a labelPropagation, mas informa também rodadas e convergência."""
    if maxIteracoes < 1:
        raise ValueError("maxIteracoes deve ser >= 1")
    n = g.getVertexCount()
    rng = random.Random(seed)
    viz = vizinhancaPonderada(g)
    rotulo = list(range(n))  # cada vértice começa na própria comunidade
    ordem = list(range(n))

    rodadas = 0
    convergiu = False
    while rodadas < maxIteracoes:
        rodadas += 1
        rng.shuffle(ordem)
        mudou = False
        for v in ordem:
            if not viz[v]:
                continue  # isolado: mantém o próprio rótulo
            votos: dict[int, float] = defaultdict(float)
            for u, w in viz[v].items():
                votos[rotulo[u]] += w
            maior = max(votos.values())
            # tolerância: somas de float iguais podem diferir no último bit
            limite = maior - _TOLERANCIA * max(1.0, abs(maior))
            melhores = sorted(r for r, p in votos.items() if p >= limite)
            if rotulo[v] in melhores:
                continue
            rotulo[v] = rng.choice(melhores)
            mudou = True
        if not mudou:
            convergiu = True
            break

    return ResultadoLPA(_renumerar(rotulo), rodadas, convergiu)


def labelPropagationMelhorDe(
    g: AbstractGraph, seeds: list[int], maxIteracoes: int = 100
) -> tuple[list[int], float, int]:
    """Roda o LPA para cada seed e devolve (rotulos, modularidade, seed) da
    execução de maior modularidade. Em empate, fica a primeira seed da lista.

    O LPA dá soluções diferentes conforme a seed. Raghavan et al. (2007)
    propõem agregar várias execuções (juntar os vértices que ficam na mesma
    comunidade em todas); aqui optamos por ficar com a execução de maior
    modularidade, critério usado na literatura para comparar partições.
    """
    if not seeds:
        raise ValueError("informe ao menos uma seed")
    melhor = None
    for s in seeds:
        rotulos = labelPropagation(g, seed=s, maxIteracoes=maxIteracoes)
        q = modularidade(g, rotulos)
        if melhor is None or q > melhor[1]:
            melhor = (rotulos, q, s)
    return melhor


def _renumerar(rotulo: list[int]) -> list[int]:
    novo: dict[int, int] = {}
    return [novo.setdefault(r, len(novo)) for r in rotulo]


# ---------------------------------------------------------------------- #
# Utilidades sobre o resultado
# ---------------------------------------------------------------------- #
def comunidades(rotulos: list[int]) -> list[list[int]]:
    """Agrupa os vértices por rótulo.

    Retorna as comunidades em ordem decrescente de tamanho (empate: menor
    vértice primeiro), cada uma com os vértices em ordem crescente.
    """
    grupos: dict[int, list[int]] = defaultdict(list)
    for v, r in enumerate(rotulos):
        grupos[r].append(v)
    return sorted(grupos.values(), key=lambda c: (-len(c), c[0]))


def modularidade(g: AbstractGraph, rotulos: list[int]) -> float:
    """Modularidade Q de Newman sobre o grafo não-direcionado ponderado do LPA.

    Forma por comunidade (sem a armadilha do fator 2 da forma por pares):
        Q = soma_c [ L_c / m  -  (D_c / 2m)^2 ]
    - m   = soma dos pesos não-direcionados = soma dos pesos de todas as arestas
            direcionadas (cada aresta entra uma vez no par {u, v});
    - k_i = força de i = soma dos pesos de entrada + saída (NÃO o grau);
    - L_c = soma dos pesos das arestas com as duas pontas em c;
    - D_c = soma de k_i para i em c.

    Grafo sem arestas (m = 0): Q é indefinida; por convenção retorna 0.0.
    Referência: M. E. J. Newman, "Analysis of weighted networks",
    Physical Review E 70, 056131 (2004).
    """
    n = g.getVertexCount()
    if len(rotulos) != n:
        raise ValueError(
            f"rotulos deve ter {n} elementos (um por vértice), recebeu {len(rotulos)}"
        )
    m = 0.0
    forca = [0.0] * n
    interno: dict[int, float] = defaultdict(float)  # L_c
    for u in range(n):
        for v in g.getSuccessors(u):
            w = g.getEdgeWeight(u, v)
            m += w
            forca[u] += w
            forca[v] += w
            if rotulos[u] == rotulos[v]:
                interno[rotulos[u]] += w
    if m == 0:
        return 0.0

    somaForca: dict[int, float] = defaultdict(float)  # D_c
    for v, r in enumerate(rotulos):
        somaForca[r] += forca[v]

    return sum(
        interno[c] / m - (somaForca[c] / (2 * m)) ** 2 for c in somaForca
    )
