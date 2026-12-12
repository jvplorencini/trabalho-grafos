"""Testes do Label Propagation ponderado e da modularidade (Etapa 2).

Rodam contra as DUAS representações da biblioteca. Dependem de
AdjacencyMatrixGraph e AdjacencyListGraph implementadas.

    pytest -q tests/test_label_propagation.py
"""

import random

import pytest

from analise import (
    comunidades,
    labelPropagation,
    labelPropagationDetalhado,
    labelPropagationMelhorDe,
    modularidade,
    pesoNaoDirecionado,
    vizinhancaPonderada,
)
from grafos import AdjacencyListGraph, AdjacencyMatrixGraph

CLASSES = [AdjacencyMatrixGraph, AdjacencyListGraph]
SEEDS = list(range(20))


@pytest.fixture(params=CLASSES, ids=lambda c: c.__name__)
def graph_cls(request):
    return request.param


# ---------------------------------------------------------------------- #
# Construtores de grafos de teste
# ---------------------------------------------------------------------- #
def _aresta(g, u, v, w=1.0):
    g.addEdge(u, v)
    g.setEdgeWeight(u, v, w)


def _duasCliques(cls, tamanho=4, pesoInterno=5.0, pesoPonte=1.0):
    """Duas cliques (arestas nos dois sentidos) ligadas por uma ponte fraca.

    Vértices 0..t-1 na primeira, t..2t-1 na segunda; ponte (t-1) -> t.
    """
    t = tamanho
    g = cls(2 * t)
    for base in (0, t):
        for i in range(base, base + t):
            for j in range(base, base + t):
                if i != j:
                    _aresta(g, i, j, pesoInterno)
    _aresta(g, t - 1, t, pesoPonte)
    return g


def _grafoAleatorio(cls, n, p, seed):
    rng = random.Random(seed)
    g = cls(n)
    for u in range(n):
        for v in range(n):
            if u != v and rng.random() < p:
                _aresta(g, u, v, rng.choice([2.0, 3.0, 4.0, 5.0]))
    return g


def _componentesFracas(g):
    n = g.getVertexCount()
    comp = [-1] * n
    atual = 0
    for s in range(n):
        if comp[s] != -1:
            continue
        pilha = [s]
        comp[s] = atual
        while pilha:
            u = pilha.pop()
            for w in set(g.getSuccessors(u)) | set(g.getPredecessors(u)):
                if comp[w] == -1:
                    comp[w] = atual
                    pilha.append(w)
        atual += 1
    return comp


# ---------------------------------------------------------------------- #
# pesoNaoDirecionado / vizinhancaPonderada
# ---------------------------------------------------------------------- #
def test_peso_nao_direcionado(graph_cls):
    g = graph_cls(4)
    _aresta(g, 0, 1, 2.0)
    _aresta(g, 1, 0, 3.0)
    _aresta(g, 2, 3, 4.0)
    assert pesoNaoDirecionado(g, 0, 1) == 5.0
    assert pesoNaoDirecionado(g, 1, 0) == 5.0
    assert pesoNaoDirecionado(g, 3, 2) == 4.0     # só uma direção existe
    assert pesoNaoDirecionado(g, 0, 3) == 0.0     # nenhuma direção


def test_vizinhanca_sem_repeticao_e_igual_ao_peso_par_a_par(graph_cls):
    g = _grafoAleatorio(graph_cls, 8, 0.3, seed=1)
    viz = vizinhancaPonderada(g)
    for v in range(8):
        esperado = {
            u: pesoNaoDirecionado(g, v, u)
            for u in range(8)
            if pesoNaoDirecionado(g, v, u) > 0
        }
        assert viz[v] == esperado


# ---------------------------------------------------------------------- #
# labelPropagation
# ---------------------------------------------------------------------- #
@pytest.mark.parametrize("seed", SEEDS)
def test_duas_cliques_viram_duas_comunidades(graph_cls, seed):
    g = _duasCliques(graph_cls)
    rotulos = labelPropagation(g, seed=seed)
    assert comunidades(rotulos) == [[0, 1, 2, 3], [4, 5, 6, 7]]


def test_grafo_sem_arestas_tem_singletons(graph_cls):
    g = graph_cls(4)
    assert labelPropagation(g) == [0, 1, 2, 3]


def test_grafo_sem_vertices(graph_cls):
    assert labelPropagation(graph_cls(0)) == []


def test_vertice_isolado_fica_sozinho(graph_cls):
    g = _duasCliques(graph_cls, tamanho=3)   # vértices 0..5
    h = graph_cls(7)                          # mesmo grafo + vértice 6 isolado
    for u in range(6):
        for v in g.getSuccessors(u):
            _aresta(h, u, v, g.getEdgeWeight(u, v))
    rotulos = labelPropagation(h)
    assert rotulos.count(rotulos[6]) == 1


def test_mesma_seed_mesmo_resultado(graph_cls):
    g = _grafoAleatorio(graph_cls, 30, 0.08, seed=7)
    assert labelPropagation(g, seed=3) == labelPropagation(g, seed=3)


def test_rotulos_renumerados(graph_cls):
    g = _grafoAleatorio(graph_cls, 30, 0.08, seed=7)
    rotulos = labelPropagation(g, seed=5)
    assert rotulos[0] == 0
    assert set(rotulos) == set(range(max(rotulos) + 1))


def test_direcao_e_ignorada(graph_cls):
    """Inverter todas as arestas não muda as comunidades."""
    g = _grafoAleatorio(graph_cls, 25, 0.1, seed=11)
    r = graph_cls(25)
    for u in range(25):
        for v in g.getSuccessors(u):
            _aresta(r, v, u, g.getEdgeWeight(u, v))
    assert labelPropagation(g, seed=2) == labelPropagation(r, seed=2)


@pytest.mark.parametrize("seed", SEEDS[:5])
def test_comunidade_nunca_atravessa_componentes(graph_cls, seed):
    g = _grafoAleatorio(graph_cls, 40, 0.03, seed=seed)
    comp = _componentesFracas(g)
    rotulos = labelPropagation(g, seed=seed)
    for u in range(40):
        for v in range(40):
            if rotulos[u] == rotulos[v]:
                assert comp[u] == comp[v]


@pytest.mark.parametrize("seed", SEEDS[:5])
def test_criterio_de_parada_do_artigo(graph_cls, seed):
    """Ao convergir, todo vértice tem um rótulo de peso máximo na vizinhança."""
    g = _grafoAleatorio(graph_cls, 30, 0.1, seed=seed)
    rotulos = labelPropagation(g, seed=seed, maxIteracoes=1000)
    viz = vizinhancaPonderada(g)
    for v in range(30):
        if not viz[v]:
            continue
        votos = {}
        for u, w in viz[v].items():
            votos[rotulos[u]] = votos.get(rotulos[u], 0.0) + w
        assert votos.get(rotulos[v], 0.0) == pytest.approx(max(votos.values()))


def test_peso_decide_a_comunidade(graph_cls):
    """Vértice 2 ligado aos dois grupos: fica com o lado de maior peso."""
    g = graph_cls(5)
    _aresta(g, 0, 1, 5.0)
    _aresta(g, 1, 0, 5.0)
    _aresta(g, 3, 4, 5.0)
    _aresta(g, 4, 3, 5.0)
    _aresta(g, 2, 0, 4.0)      # peso total 4 para o grupo {0, 1}
    _aresta(g, 2, 4, 2.0)      # peso total 2 para o grupo {3, 4}
    for seed in SEEDS:
        assert comunidades(labelPropagation(g, seed=seed)) == [[0, 1, 2], [3, 4]]


@pytest.mark.parametrize("seed", SEEDS)
def test_converge_com_empate(graph_cls, seed):
    """Vértice 2 empata entre os dois grupos (peso 3 para cada lado).

    Com a regra "rótulo atual entre os mais votados é mantido", o algoritmo
    converge cedo e o resultado não depende de maxIteracoes. Sem ela, o
    vértice ficaria trocando de lado a cada rodada até o limite.
    """
    g = graph_cls(5)
    _aresta(g, 0, 1, 5.0)
    _aresta(g, 1, 0, 5.0)
    _aresta(g, 3, 4, 5.0)
    _aresta(g, 4, 3, 5.0)
    _aresta(g, 2, 0, 3.0)
    _aresta(g, 2, 4, 3.0)
    resultados = {tuple(labelPropagation(g, seed=seed, maxIteracoes=k)) for k in (20, 21, 22, 23)}
    assert len(resultados) == 1
    # o vértice 2 fica de um lado ou do outro (comunidades: maior primeiro)
    assert comunidades(list(resultados.pop())) in ([[0, 1, 2], [3, 4]], [[2, 3, 4], [0, 1]])


# ---------------------------------------------------------------------- #
# labelPropagationDetalhado (rodadas e convergência)
# ---------------------------------------------------------------------- #
@pytest.mark.parametrize("seed", SEEDS[:5])
def test_detalhado_tem_os_mesmos_rotulos(graph_cls, seed):
    g = _grafoAleatorio(graph_cls, 30, 0.1, seed=seed)
    r = labelPropagationDetalhado(g, seed=seed)
    assert r.rotulos == labelPropagation(g, seed=seed)


def test_detalhado_sem_arestas_converge_na_primeira_rodada(graph_cls):
    r = labelPropagationDetalhado(graph_cls(4))
    assert r.convergiu
    assert r.rodadas == 1


@pytest.mark.parametrize("seed", SEEDS)
def test_detalhado_duas_cliques_converge(graph_cls, seed):
    r = labelPropagationDetalhado(_duasCliques(graph_cls), seed=seed)
    assert r.convergiu
    assert 2 <= r.rodadas < 100      # ao menos uma rodada que muda + uma que confirma


def test_detalhado_para_no_limite_sem_convergir(graph_cls):
    """Com uma única rodada, há rótulos mudando e não sobra rodada para confirmar."""
    r = labelPropagationDetalhado(_duasCliques(graph_cls), seed=0, maxIteracoes=1)
    assert not r.convergiu
    assert r.rodadas == 1


def test_detalhado_rodadas_nunca_passam_do_limite(graph_cls):
    g = _grafoAleatorio(graph_cls, 30, 0.1, seed=3)
    for limite in (1, 2, 3, 50):
        assert labelPropagationDetalhado(g, seed=1, maxIteracoes=limite).rodadas <= limite


def test_max_iteracoes_invalido(graph_cls):
    with pytest.raises(ValueError):
        labelPropagation(graph_cls(2), maxIteracoes=0)


def test_equivalencia_entre_representacoes():
    gm = _grafoAleatorio(AdjacencyMatrixGraph, 30, 0.1, seed=4)
    gl = _grafoAleatorio(AdjacencyListGraph, 30, 0.1, seed=4)
    for seed in SEEDS[:5]:
        assert labelPropagation(gm, seed=seed) == labelPropagation(gl, seed=seed)


# ---------------------------------------------------------------------- #
# comunidades
# ---------------------------------------------------------------------- #
def test_comunidades_agrupa_e_ordena():
    assert comunidades([0, 1, 0, 2, 1, 0]) == [[0, 2, 5], [1, 4], [3]]
    assert comunidades([]) == []


# ---------------------------------------------------------------------- #
# modularidade (valores calculados à mão)
# ---------------------------------------------------------------------- #
def test_modularidade_duas_arestas_separadas(graph_cls):
    # 0->1 e 2->3, peso 1: m = 2, todas as forças = 1
    g = graph_cls(4)
    _aresta(g, 0, 1)
    _aresta(g, 2, 3)
    # {0,1},{2,3}: 2 * (1/2 - (2/4)^2) = 0.5
    assert modularidade(g, [0, 0, 1, 1]) == pytest.approx(0.5)
    # tudo junto: 2/2 - (4/4)^2 = 0
    assert modularidade(g, [0, 0, 0, 0]) == pytest.approx(0.0)
    # singletons: 4 * (0 - (1/4)^2) = -0.25
    assert modularidade(g, [0, 1, 2, 3]) == pytest.approx(-0.25)


def test_modularidade_ponderada_e_direcoes_somadas(graph_cls):
    # 0<->1 com pesos 2 e 3 (par {0,1} pesa 5); 1->2 com peso 5.
    # m = 10; forças: k0 = 5, k1 = 10, k2 = 5.
    g = graph_cls(3)
    _aresta(g, 0, 1, 2.0)
    _aresta(g, 1, 0, 3.0)
    _aresta(g, 1, 2, 5.0)
    # {0,1},{2}: (5/10 - (15/20)^2) + (0 - (5/20)^2) = 0.5 - 0.5625 - 0.0625
    assert modularidade(g, [0, 0, 1]) == pytest.approx(-0.125)
    # {0},{1,2}: simétrico
    assert modularidade(g, [0, 1, 1]) == pytest.approx(-0.125)


def test_modularidade_duas_cliques(graph_cls):
    g = _duasCliques(graph_cls)
    # cada clique: 12 arestas de peso 5 = 60; ponte = 1; m = 121
    # D_c: clique sem ponte 120, com ponte 121 -> cada lado 121
    esperado = 2 * (60 / 121 - (121 / 242) ** 2)
    assert modularidade(g, [0, 0, 0, 0, 1, 1, 1, 1]) == pytest.approx(esperado)


def test_modularidade_sem_arestas_e_zero(graph_cls):
    assert modularidade(graph_cls(3), [0, 1, 2]) == 0.0


def test_modularidade_rotulos_tamanho_errado(graph_cls):
    with pytest.raises(ValueError):
        modularidade(graph_cls(3), [0, 1])


def test_modularidade_independe_dos_numeros_dos_rotulos(graph_cls):
    g = _grafoAleatorio(graph_cls, 15, 0.2, seed=9)
    rotulos = labelPropagation(g, seed=1)
    trocados = [r + 100 for r in rotulos]
    assert modularidade(g, rotulos) == pytest.approx(modularidade(g, trocados))


# ---------------------------------------------------------------------- #
# labelPropagationMelhorDe
# ---------------------------------------------------------------------- #
def test_melhor_de_varias_execucoes(graph_cls):
    g = _grafoAleatorio(graph_cls, 40, 0.06, seed=13)
    rotulos, q, seed = labelPropagationMelhorDe(g, SEEDS[:10])
    assert seed in SEEDS[:10]
    assert q == pytest.approx(modularidade(g, rotulos))
    assert rotulos == labelPropagation(g, seed=seed)
    for s in SEEDS[:10]:
        assert q >= modularidade(g, labelPropagation(g, seed=s)) - 1e-12


def test_melhor_de_sem_seeds(graph_cls):
    with pytest.raises(ValueError):
        labelPropagationMelhorDe(graph_cls(2), [])
