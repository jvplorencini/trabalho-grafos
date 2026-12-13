"""Testes da construção dos 4 grafos (modelagem/construcao.py, issue #9).

Usam o exemplo compartilhado tests/dados/interacoes_exemplo.csv (contrato,
"Dados de exemplo compartilhados"), com os resultados esperados calculados à
mão abaixo, e rodam nas duas representações.

    pytest -q tests/test_construcao.py
"""

import itertools
import os
import xml.etree.ElementTree as ET

import pytest

from coleta.modelo import Interacao, carregarInteracoes
from grafos import AdjacencyListGraph, AdjacencyMatrixGraph
from modelagem import (
    NOMES_GRAFOS,
    PESOS,
    addOrAccumulate,
    construirGrafos,
    construirMapa,
    exportarGrafos,
)

CLASSES = [AdjacencyMatrixGraph, AdjacencyListGraph]
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXEMPLO = os.path.join(RAIZ, "tests", "dados", "interacoes_exemplo.csv")
REAL = os.path.join(RAIZ, "dados", "interacoes.csv")

# ---------------------------------------------------------------------- #
# Resultado esperado para o exemplo (15 interações, 6 usuários)
#
#   comentários (2): bruno->Ana x3 (issue/101 x2, pr/106), carla->Ana,
#                    Ana->bruno, diego->carla
#   fechamentos (3): carla->Ana x2 (issue/101, issue/103), Ana->carla
#   reviews     (4): carla->bruno x2, Ana->diego, elisa->fabio
#   merges      (5): carla->bruno, carla->diego
# ---------------------------------------------------------------------- #
LOGINS = ["Ana", "bruno", "carla", "diego", "elisa", "fabio"]

ESPERADO = {
    "discussoes": {
        ("bruno", "Ana"): 6, ("carla", "Ana"): 2,
        ("Ana", "bruno"): 2, ("diego", "carla"): 2,
    },
    "issues": {("carla", "Ana"): 6, ("Ana", "carla"): 3},
    "revisao": {
        ("carla", "bruno"): 13,  # 4 + 4 + 5
        ("Ana", "diego"): 4, ("carla", "diego"): 5, ("elisa", "fabio"): 4,
    },
    "consolidado": {
        ("bruno", "Ana"): 6, ("carla", "Ana"): 8,  # 2 + 3 + 3
        ("Ana", "bruno"): 2, ("diego", "carla"): 2, ("Ana", "carla"): 3,
        ("carla", "bruno"): 13, ("Ana", "diego"): 4, ("carla", "diego"): 5,
        ("elisa", "fabio"): 4,
    },
}


@pytest.fixture(params=CLASSES, ids=lambda c: c.__name__)
def graph_cls(request):
    return request.param


def _arestas(g, logins):
    n = g.getVertexCount()
    return {
        (logins[u], logins[v]): g.getEdgeWeight(u, v)
        for u in range(n)
        for v in g.getSuccessors(u)
    }


_ids = itertools.count(1)


def _it(tipo, ator, dest):
    n = next(_ids)
    prefixo = "issue" if tipo == "fechamento_issue" else "pr"
    return Interacao(f"e{n}", tipo, ator, dest, f"{prefixo}/{n}", "2026-01-01T00:00:00Z")


# ---------------------------------------------------------------------- #
# Mapa de usuários
# ---------------------------------------------------------------------- #
def test_mapa_do_exemplo():
    mapa = construirMapa(carregarInteracoes(EXEMPLO))
    assert mapa.logins == LOGINS
    assert mapa.indice == {s: i for i, s in enumerate(LOGINS)}
    assert len(mapa) == 6


def test_mapa_ordem_total_sem_diferenciar_maiusculas():
    its = [_it("comentario", "bob", "Alice"), _it("comentario", "alice", "ALICE"),
           _it("comentario", "Bob", "carol")]
    assert construirMapa(its).logins == ["ALICE", "Alice", "alice", "Bob", "bob", "carol"]


def test_mapa_nao_depende_da_ordem_das_interacoes():
    its = carregarInteracoes(EXEMPLO)
    assert construirMapa(its).logins == construirMapa(list(reversed(its))).logins


def test_mapa_vazio():
    mapa = construirMapa([])
    assert mapa.logins == [] and mapa.indice == {} and len(mapa) == 0


# ---------------------------------------------------------------------- #
# Construção
# ---------------------------------------------------------------------- #
def test_exemplo_arestas_e_pesos(graph_cls):
    grafos, mapa = construirGrafos(carregarInteracoes(EXEMPLO), graph_cls)
    assert set(grafos) == set(NOMES_GRAFOS)
    for nome in NOMES_GRAFOS:
        g = grafos[nome]
        assert type(g) is graph_cls
        assert g.getVertexCount() == 6
        assert _arestas(g, mapa.logins) == ESPERADO[nome], nome
        assert g.getEdgeCount() == len(ESPERADO[nome])


def test_padrao_e_lista():
    grafos, _ = construirGrafos(carregarInteracoes(EXEMPLO))
    assert all(type(g) is AdjacencyListGraph for g in grafos.values())


def test_consolidado_e_a_soma_dos_tres(graph_cls):
    grafos, mapa = construirGrafos(carregarInteracoes(EXEMPLO), graph_cls)
    soma = {}
    for nome in ("discussoes", "issues", "revisao"):
        for par, w in _arestas(grafos[nome], mapa.logins).items():
            soma[par] = soma.get(par, 0) + w
    assert _arestas(grafos["consolidado"], mapa.logins) == soma


def test_peso_total_bate_com_as_interacoes(graph_cls):
    its = carregarInteracoes(EXEMPLO)
    grafos, mapa = construirGrafos(its, graph_cls)
    total = sum(PESOS[it.tipo] for it in its)
    assert total == 47
    assert sum(_arestas(grafos["consolidado"], mapa.logins).values()) == total


def test_vertices_isolados_por_grafo(graph_cls):
    # o mesmo mapa vale para os 4 grafos: quem não age num grafo fica isolado nele
    grafos, mapa = construirGrafos(carregarInteracoes(EXEMPLO), graph_cls)
    g = grafos["issues"]
    isolados = [
        mapa.logins[v] for v in range(g.getVertexCount())
        if g.getVertexInDegree(v) == 0 and g.getVertexOutDegree(v) == 0
    ]
    assert isolados == ["bruno", "diego", "elisa", "fabio"]


def test_sem_interacoes(graph_cls):
    grafos, mapa = construirGrafos([], graph_cls)
    assert len(mapa) == 0
    assert all(g.getVertexCount() == 0 for g in grafos.values())


def test_aceita_iterador(graph_cls):
    grafos, mapa = construirGrafos(iter(carregarInteracoes(EXEMPLO)), graph_cls)
    assert _arestas(grafos["consolidado"], mapa.logins) == ESPERADO["consolidado"]


def test_tipo_desconhecido(graph_cls):
    its = [Interacao("x1", "curtida", "a", "b", "pr/1", "2026-01-01T00:00:00Z")]
    with pytest.raises(ValueError, match="tipo de interação desconhecido: 'curtida'"):
        construirGrafos(its, graph_cls)


def test_add_or_accumulate(graph_cls):
    g = graph_cls(3)
    addOrAccumulate(g, 0, 1, 2)
    assert g.getEdgeWeight(0, 1) == 2.0  # sobrescreve o 1.0 padrão
    addOrAccumulate(g, 0, 1, 5)
    assert g.getEdgeWeight(0, 1) == 7.0
    addOrAccumulate(g, 2, 2, 4)  # self-interação: ignorada, sem SelfLoopError
    assert g.getEdgeCount() == 1


def test_direcao_ator_para_autor(graph_cls):
    grafos, mapa = construirGrafos([_it("merge", "maint", "autor")], graph_cls)
    g, i = grafos["revisao"], mapa.indice
    assert g.hasEdge(i["maint"], i["autor"])
    assert not g.hasEdge(i["autor"], i["maint"])


# ---------------------------------------------------------------------- #
# Exportação
# ---------------------------------------------------------------------- #
def test_exportar(graph_cls, tmp_path):
    grafos, mapa = construirGrafos(carregarInteracoes(EXEMPLO), graph_cls)
    pasta = os.path.join(str(tmp_path), "nova", "saida")  # cria a pasta
    caminhos = exportarGrafos(grafos, mapa, pasta)
    assert caminhos == [os.path.join(pasta, f"{n}.gexf") for n in NOMES_GRAFOS]

    ns = {"g": "http://www.gexf.net/1.2draft"}
    raiz = ET.parse(os.path.join(pasta, "revisao.gexf")).getroot()
    rotulos = {n.get("id"): n.get("label") for n in raiz.iter(f"{{{ns['g']}}}node")}
    assert sorted(rotulos.values()) == sorted(LOGINS)
    arestas = {
        (rotulos[e.get("source")], rotulos[e.get("target")]): float(e.get("weight"))
        for e in raiz.iter(f"{{{ns['g']}}}edge")
    }
    assert arestas == ESPERADO["revisao"]


def test_exportar_representacoes_iguais(tmp_path):
    its = carregarInteracoes(EXEMPLO)
    pastas = []
    for cls in CLASSES:
        grafos, mapa = construirGrafos(its, cls)
        pastas.append(os.path.join(str(tmp_path), cls.__name__))
        exportarGrafos(grafos, mapa, pastas[-1])
    for nome in NOMES_GRAFOS:
        with open(os.path.join(pastas[0], f"{nome}.gexf"), "rb") as a, \
             open(os.path.join(pastas[1], f"{nome}.gexf"), "rb") as b:
            assert a.read() == b.read(), nome


# ---------------------------------------------------------------------- #
# Dados reais (dados/interacoes.csv, versionado no repositório)
# ---------------------------------------------------------------------- #
def test_dados_reais_constroem():
    if not os.path.exists(REAL):
        pytest.skip("dados/interacoes.csv não existe")
    its = carregarInteracoes(REAL)
    grafos, mapa = construirGrafos(its)  # lista: a rede real é grande para a matriz
    assert len(mapa) == len({s for it in its for s in (it.ator, it.destinatario)})
    total = sum(PESOS[it.tipo] for it in its)
    g = grafos["consolidado"]
    pesoConsolidado = sum(
        g.getEdgeWeight(u, v) for u in range(len(mapa)) for v in g.getSuccessors(u)
    )
    assert pesoConsolidado == total
    # nenhum vértice fica isolado no consolidado: todo usuário tem alguma interação
    assert all(
        g.getVertexInDegree(v) + g.getVertexOutDegree(v) > 0 for v in range(len(mapa))
    )
