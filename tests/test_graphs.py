"""Testes da biblioteca de grafos (Etapa 1).

Rodam contra as DUAS representações (parametrizadas), garantindo comportamento
externo equivalente. Enquanto as concretas não estiverem implementadas, vários
testes falham (abordagem TDD): implemente adjacency_matrix_graph.py e
adjacency_list_graph.py até tudo ficar verde.

    pytest -q
"""

import random
import xml.etree.ElementTree as ET

import pytest

from grafos import (
    AdjacencyListGraph,
    AdjacencyMatrixGraph,
    EdgeNotFoundError,
    GraphError,
    InvalidVertexError,
    SelfLoopError,
)

CLASSES = [AdjacencyMatrixGraph, AdjacencyListGraph]


@pytest.fixture(params=CLASSES, ids=lambda c: c.__name__)
def graph_cls(request):
    return request.param


def test_construcao(graph_cls):
    g = graph_cls(5)
    assert g.getVertexCount() == 5
    assert g.getEdgeCount() == 0
    assert g.isEmptyGraph()


def test_add_e_has_edge(graph_cls):
    g = graph_cls(3)
    g.addEdge(0, 1)
    assert g.hasEdge(0, 1)
    assert not g.hasEdge(1, 0)          # é direcionado
    assert g.getEdgeCount() == 1


def test_add_edge_idempotente(graph_cls):
    g = graph_cls(3)
    g.addEdge(0, 1)
    g.addEdge(0, 1)
    assert g.getEdgeCount() == 1


def test_laco_proibido(graph_cls):
    g = graph_cls(3)
    with pytest.raises(SelfLoopError):
        g.addEdge(1, 1)


def test_indice_invalido(graph_cls):
    g = graph_cls(3)
    with pytest.raises(InvalidVertexError):
        g.addEdge(0, 5)
    with pytest.raises(InvalidVertexError):
        g.hasEdge(-1, 0)


def test_remove_edge(graph_cls):
    g = graph_cls(3)
    g.addEdge(0, 1)
    g.removeEdge(0, 1)
    assert not g.hasEdge(0, 1)
    assert g.getEdgeCount() == 0


def test_remove_edge_inexistente(graph_cls):
    g = graph_cls(3)
    with pytest.raises(EdgeNotFoundError):
        g.removeEdge(0, 1)


def test_graus(graph_cls):
    g = graph_cls(3)
    g.addEdge(0, 1)
    g.addEdge(0, 2)
    g.addEdge(1, 2)
    assert g.getVertexOutDegree(0) == 2
    assert g.getVertexInDegree(2) == 2
    assert g.getVertexInDegree(0) == 0


def test_sucessores_predecessores(graph_cls):
    g = graph_cls(3)
    g.addEdge(0, 1)
    g.addEdge(0, 2)
    assert sorted(g.getSuccessors(0)) == [1, 2]
    assert g.getPredecessors(1) == [0]


def test_pesos_de_aresta(graph_cls):
    g = graph_cls(3)
    g.addEdge(0, 1)
    assert g.getEdgeWeight(0, 1) == 1.0     # default
    g.setEdgeWeight(0, 1, 4.5)
    assert g.getEdgeWeight(0, 1) == 4.5


def test_peso_aresta_inexistente(graph_cls):
    g = graph_cls(3)
    with pytest.raises(EdgeNotFoundError):
        g.getEdgeWeight(0, 1)
    with pytest.raises(EdgeNotFoundError):
        g.setEdgeWeight(0, 1, 2.0)


def test_pesos_de_vertice(graph_cls):
    g = graph_cls(3)
    assert g.getVertexWeight(0) == 0.0
    g.setVertexWeight(0, 2.0)
    assert g.getVertexWeight(0) == 2.0


def test_sucessores_predecessores_ordenados(graph_cls):
    """As duas representações devolvem os vizinhos em ordem crescente de índice."""
    g = graph_cls(5)
    for u, v in [(0, 4), (0, 1), (0, 3), (4, 2), (1, 2), (3, 2)]:  # fora de ordem
        g.addEdge(u, v)
    assert g.getSuccessors(0) == [1, 3, 4]
    assert g.getPredecessors(2) == [1, 3, 4]


def test_relacoes(graph_cls):
    g = graph_cls(4)
    g.addEdge(0, 1)
    g.addEdge(0, 2)   # diverge de (0,1): mesma origem
    g.addEdge(3, 1)   # converge com (0,1): mesmo destino
    assert g.isSuccessor(0, 1)
    assert g.isPredecessor(0, 1)
    assert g.isDivergent(0, 1, 0, 2)
    assert not g.isDivergent(0, 1, 0, 1)      # mesma aresta não diverge
    assert g.isConvergent(0, 1, 3, 1)
    assert g.isIncident(0, 1, 0)
    assert not g.isIncident(0, 1, 2)


def test_vazio_e_completo(graph_cls):
    g = graph_cls(3)
    assert g.isEmptyGraph()
    assert not g.isCompleteGraph()
    for u in range(3):
        for v in range(3):
            if u != v:
                g.addEdge(u, v)
    assert g.isCompleteGraph()
    assert not g.isEmptyGraph()


def test_conectividade_fraca(graph_cls):
    g = graph_cls(3)
    g.addEdge(0, 1)
    assert not g.isConnected()      # vértice 2 isolado
    g.addEdge(2, 1)                 # fraca ignora a direção
    assert g.isConnected()


def test_equivalencia_entre_representacoes():
    """Mesma sequência de operações -> mesmo resultado externo nas duas classes."""
    ops = [(0, 1), (0, 2), (1, 2), (2, 3), (3, 0)]
    gm = AdjacencyMatrixGraph(4)
    gl = AdjacencyListGraph(4)
    for u, v in ops:
        gm.addEdge(u, v)
        gl.addEdge(u, v)
    assert gm.getEdgeCount() == gl.getEdgeCount()
    for u in range(4):
        assert gm.getVertexOutDegree(u) == gl.getVertexOutDegree(u)
        assert gm.getVertexInDegree(u) == gl.getVertexInDegree(u)
        assert sorted(gm.getSuccessors(u)) == sorted(gl.getSuccessors(u))
        assert sorted(gm.getPredecessors(u)) == sorted(gl.getPredecessors(u))
    assert gm.isConnected() == gl.isConnected()


# ====================================================================== #
# Casos-limite, exceções e consistência dos contadores
# ====================================================================== #

def test_construtor_invalido(graph_cls):
    with pytest.raises(ValueError):
        graph_cls(-1)
    with pytest.raises(TypeError):
        graph_cls(2.5)


def test_grafo_sem_vertices(graph_cls):
    g = graph_cls(0)
    assert g.getVertexCount() == 0
    assert g.isEmptyGraph()
    assert g.isConnected()          # convenção documentada
    assert g.isCompleteGraph()      # vacuidade
    with pytest.raises(InvalidVertexError):
        g.hasEdge(0, 0)


def test_grafo_um_vertice(graph_cls):
    g = graph_cls(1)
    assert g.isConnected()
    assert g.isCompleteGraph()
    assert g.getVertexInDegree(0) == 0
    with pytest.raises(SelfLoopError):
        g.addEdge(0, 0)


OPERACOES_COM_INDICE_INVALIDO = [
        lambda g: g.hasEdge(0, 3),
        lambda g: g.addEdge(3, 0),
        lambda g: g.removeEdge(0, -1),
        lambda g: g.isSuccessor(0, 3),
        lambda g: g.isPredecessor(3, 0),
        lambda g: g.isDivergent(0, 1, 0, 3),
        lambda g: g.isConvergent(3, 1, 0, 1),
        lambda g: g.isIncident(0, 1, 3),
        lambda g: g.getVertexInDegree(3),
        lambda g: g.getVertexOutDegree(-1),
        lambda g: g.setVertexWeight(3, 1.0),
        lambda g: g.getVertexWeight(-1),
        lambda g: g.setEdgeWeight(0, 3, 1.0),
        lambda g: g.getEdgeWeight(3, 0),
        lambda g: g.getSuccessors(3),
        lambda g: g.getPredecessors(-1),
        lambda g: g.addEdge(True, 2),   # bool não é índice válido
        lambda g: g.hasEdge(0, 1.0),    # float não é índice válido
]


@pytest.mark.parametrize(
    "operacao",
    OPERACOES_COM_INDICE_INVALIDO,
    ids=[f"op{i}" for i in range(len(OPERACOES_COM_INDICE_INVALIDO))],
)
def test_indice_invalido_em_toda_a_api(graph_cls, operacao):
    g = graph_cls(3)
    g.addEdge(0, 1)
    with pytest.raises(InvalidVertexError):
        operacao(g)


def test_mensagens_de_indice_invalido(graph_cls):
    """Erro de tipo e erro de intervalo têm mensagens diferentes."""
    g = graph_cls(3)
    with pytest.raises(InvalidVertexError, match="deve ser int"):
        g.addEdge(True, 2)          # True == 1 está no intervalo, mas é bool
    with pytest.raises(InvalidVertexError, match="deve ser int"):
        g.hasEdge(0, 1.0)
    with pytest.raises(InvalidVertexError, match=r"fora de \[0, 2\]"):
        g.addEdge(0, 3)
    with pytest.raises(InvalidVertexError, match="não tem vértices"):
        graph_cls(0).getVertexWeight(0)


def test_operacao_invalida_nao_altera_estado(graph_cls):
    g = graph_cls(3)
    g.addEdge(0, 1)
    g.setEdgeWeight(0, 1, 7.0)
    for operacao, erro in (
        (lambda: g.addEdge(1, 1), SelfLoopError),
        (lambda: g.removeEdge(1, 0), EdgeNotFoundError),
        (lambda: g.addEdge(0, 5), InvalidVertexError),
    ):
        with pytest.raises(erro):
            operacao()
    assert g.getEdgeCount() == 1
    assert g.hasEdge(0, 1)
    assert g.getEdgeWeight(0, 1) == 7.0


def test_idempotencia_preserva_peso(graph_cls):
    g = graph_cls(3)
    g.addEdge(0, 1)
    g.setEdgeWeight(0, 1, 9.0)
    g.addEdge(0, 1)
    assert g.getEdgeWeight(0, 1) == 9.0
    assert g.getEdgeCount() == 1


def test_remover_e_reinserir_reseta_peso(graph_cls):
    g = graph_cls(3)
    g.addEdge(0, 1)
    g.setEdgeWeight(0, 1, 9.0)
    g.removeEdge(0, 1)
    with pytest.raises(EdgeNotFoundError):
        g.getEdgeWeight(0, 1)
    g.addEdge(0, 1)
    assert g.getEdgeWeight(0, 1) == 1.0


def test_peso_zero_e_negativo(graph_cls):
    """Peso 0 não pode ser confundido com ausência de aresta."""
    g = graph_cls(3)
    g.addEdge(0, 1)
    g.setEdgeWeight(0, 1, 0.0)
    assert g.hasEdge(0, 1)
    assert g.getEdgeWeight(0, 1) == 0.0
    g.setEdgeWeight(0, 1, -2.5)
    assert g.getEdgeWeight(0, 1) == -2.5
    g.setVertexWeight(2, -1.0)
    assert g.getVertexWeight(2) == -1.0


def test_contadores_consistentes(graph_cls):
    g = graph_cls(4)
    for u in range(4):
        for v in range(4):
            if u != v:
                g.addEdge(u, v)
    assert g.getEdgeCount() == 12
    g.removeEdge(0, 1)
    g.removeEdge(2, 1)
    assert g.getEdgeCount() == 10
    assert g.getVertexOutDegree(0) == 2
    assert g.getVertexInDegree(1) == 1
    assert sum(g.getVertexOutDegree(u) for u in range(4)) == g.getEdgeCount()
    assert sum(g.getVertexInDegree(u) for u in range(4)) == g.getEdgeCount()
    for u in range(4):
        assert g.getVertexOutDegree(u) == len(g.getSuccessors(u))
        assert g.getVertexInDegree(u) == len(g.getPredecessors(u))


def test_remover_todas_volta_a_vazio(graph_cls):
    g = graph_cls(3)
    g.addEdge(0, 1)
    g.addEdge(1, 2)
    g.removeEdge(0, 1)
    g.removeEdge(1, 2)
    assert g.isEmptyGraph()
    assert g.getSuccessors(0) == []
    assert g.getPredecessors(2) == []


def test_relacoes_negativas(graph_cls):
    g = graph_cls(4)
    g.addEdge(0, 1)
    g.addEdge(2, 3)
    assert not g.isSuccessor(1, 0)
    assert not g.isPredecessor(1, 0)
    assert not g.isDivergent(0, 1, 2, 3)      # origens diferentes
    assert not g.isDivergent(0, 1, 0, 2)      # (0,2) não existe
    assert not g.isConvergent(0, 1, 2, 3)     # destinos diferentes
    assert not g.isConvergent(0, 1, 0, 1)     # mesma aresta
    assert not g.isIncident(1, 0, 0)          # (1,0) não existe
    assert g.isIncident(0, 1, 1)


def test_completo_falha_sem_uma_direcao(graph_cls):
    g = graph_cls(3)
    for u, v in [(0, 1), (1, 0), (0, 2), (2, 0), (1, 2)]:
        g.addEdge(u, v)
    assert not g.isCompleteGraph()            # falta (2, 1)
    g.addEdge(2, 1)
    assert g.isCompleteGraph()


def test_conectividade_dois_componentes(graph_cls):
    g = graph_cls(4)
    g.addEdge(0, 1)
    g.addEdge(3, 2)
    assert not g.isConnected()
    g.addEdge(2, 1)                           # liga os componentes pela direção "errada"
    assert g.isConnected()
    g.removeEdge(2, 1)
    assert not g.isConnected()


# ====================================================================== #
# Exportação para o Gephi (GEXF)
# ====================================================================== #

GEXF_NS = {"g": "http://www.gexf.net/1.2draft"}


def _ler_gexf(path):
    raiz = ET.parse(path).getroot()
    assert raiz.get("version") == "1.2"      # versão decidida na #6
    grafo = raiz.find("g:graph", GEXF_NS)
    nos = grafo.findall("g:nodes/g:node", GEXF_NS)
    arestas = grafo.findall("g:edges/g:edge", GEXF_NS)
    return grafo, nos, arestas


def test_export_gephi(graph_cls, tmp_path):
    g = graph_cls(3)
    g.addEdge(0, 1)
    g.addEdge(2, 0)
    g.setEdgeWeight(0, 1, 4.0)
    g.setVertexWeight(2, 3.5)
    caminho = tmp_path / "g.gexf"
    g.exportToGEPHI(str(caminho), labels=["ana", "bia", "caio"])

    grafo, nos, arestas = _ler_gexf(caminho)
    assert grafo.get("defaultedgetype") == "directed"
    assert [n.get("label") for n in nos] == ["ana", "bia", "caio"]
    pesoVertice = nos[2].find("g:attvalues/g:attvalue", GEXF_NS).get("value")
    assert float(pesoVertice) == 3.5
    lidas = {(a.get("source"), a.get("target")): float(a.get("weight")) for a in arestas}
    assert lidas == {("0", "1"): 4.0, ("2", "0"): 1.0}
    assert len({a.get("id") for a in arestas}) == len(arestas)   # ids únicos


def test_export_gephi_sem_labels_usa_indices(graph_cls, tmp_path):
    g = graph_cls(2)
    caminho = tmp_path / "g.gexf"
    g.exportToGEPHI(str(caminho))
    _, nos, arestas = _ler_gexf(caminho)
    assert [n.get("label") for n in nos] == ["0", "1"]
    assert arestas == []


def test_export_gephi_labels_tamanho_errado(graph_cls, tmp_path):
    g = graph_cls(3)
    with pytest.raises(ValueError):
        g.exportToGEPHI(str(tmp_path / "g.gexf"), labels=["a", "b"])


# ====================================================================== #
# Equivalência entre representações (sequência mista de operações)
# ====================================================================== #

def _estado(g):
    """Tudo que é observável pela API pública."""
    n = g.getVertexCount()
    return {
        "arestas": g.getEdgeCount(),
        "vazio": g.isEmptyGraph(),
        "completo": g.isCompleteGraph(),
        "conexo": g.isConnected(),
        "graus": [(g.getVertexInDegree(u), g.getVertexOutDegree(u)) for u in range(n)],
        "sucessores": [sorted(g.getSuccessors(u)) for u in range(n)],
        "predecessores": [sorted(g.getPredecessors(u)) for u in range(n)],
        "pesosVertice": [g.getVertexWeight(u) for u in range(n)],
        "pesosAresta": {
            (u, v): g.getEdgeWeight(u, v)
            for u in range(n)
            for v in range(n)
            if g.hasEdge(u, v)
        },
    }


def test_equivalencia_sequencia_mista():
    rng = random.Random(42)
    n = 6
    gm, gl = AdjacencyMatrixGraph(n), AdjacencyListGraph(n)
    for _ in range(300):
        u, v = rng.randrange(n), rng.randrange(n)
        op = rng.choice(["add", "remove", "peso", "pesoVertice"])
        resultados = []
        for g in (gm, gl):
            try:
                if op == "add":
                    g.addEdge(u, v)
                elif op == "remove":
                    g.removeEdge(u, v)
                elif op == "peso":
                    g.setEdgeWeight(u, v, u * 10 + v)
                else:
                    g.setVertexWeight(u, v / 2)
                resultados.append(None)
            except GraphError as e:
                # erro esperado da API (laço, aresta inexistente...): as duas
                # classes devem falhar do mesmo jeito. Qualquer outra exceção
                # é bug e não é capturada, para derrubar o teste.
                resultados.append(type(e))
        assert resultados[0] == resultados[1], (op, u, v)
        assert _estado(gm) == _estado(gl)


def test_equivalencia_export(tmp_path):
    arquivos = []
    for cls in CLASSES:
        g = cls(4)
        # inserção fora de ordem e vértices com vários sucessores: o arquivo
        # só sai idêntico se as duas classes listarem sucessores na mesma ordem
        for u, v in [(0, 3), (0, 1), (2, 1), (2, 0), (3, 1), (0, 2)]:
            g.addEdge(u, v)
        g.setEdgeWeight(3, 1, 2.0)
        caminho = tmp_path / f"{cls.__name__}.gexf"
        g.exportToGEPHI(str(caminho))
        arquivos.append(caminho.read_bytes())
    assert arquivos[0] == arquivos[1]
