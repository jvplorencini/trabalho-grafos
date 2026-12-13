"""Testes do gerador de resultados do relatório (app/resultados.py).

    pytest -q tests/test_resultados.py
"""

import os
import xml.etree.ElementTree as ET

import pytest

from app import resultados
from app.resultados import componentesFracas, concentracao, gerar, postos, spearman
from grafos import AdjacencyListGraph, AdjacencyMatrixGraph

EXEMPLO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dados", "interacoes_exemplo.csv")
NS = "{http://www.gexf.net/1.2draft}"


@pytest.fixture(params=[AdjacencyMatrixGraph, AdjacencyListGraph], ids=lambda c: c.__name__)
def graph_cls(request):
    return request.param


# ---------------------------------------------------------------------- #
# Medidas auxiliares
# ---------------------------------------------------------------------- #
def test_postos_com_empates():
    assert postos([10, 30, 20, 30]) == [1.0, 3.5, 2.0, 3.5]


def test_spearman_valores_conhecidos():
    assert spearman([1, 2, 3, 4], [10, 20, 30, 40]) == pytest.approx(1.0)
    assert spearman([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1.0)
    # monotônica mas não linear: Spearman continua 1
    assert spearman([1, 2, 3, 4], [1, 8, 27, 64]) == pytest.approx(1.0)
    # exemplo calculado à mão: d = (0, -2, 1, 1), 1 - 6*6/(4*15) = 0,4
    assert spearman([1, 2, 3, 4], [1, 4, 2, 3]) == pytest.approx(0.4)


def test_spearman_entrada_invalida():
    with pytest.raises(ValueError):
        spearman([1], [2])
    with pytest.raises(ValueError):
        spearman([1, 2], [1, 2, 3])


def test_concentracao():
    assert concentracao([50, 30, 10, 10], 0.25) == pytest.approx(0.5)
    assert concentracao([50, 30, 10, 10], 0.5) == pytest.approx(0.8)
    assert concentracao([0, 0], 0.5) == 0.0
    assert concentracao([5, 5], 0.01) == pytest.approx(0.5)  # ao menos 1 elemento


def test_componentes_fracas_ignoram_direcao_e_isolados(graph_cls):
    g = graph_cls(7)
    for u, v in [(0, 1), (2, 1), (3, 4)]:
        g.addEdge(u, v)
    # {0,1,2} pela direção ignorada, {3,4}; 5 e 6 isolados ficam de fora
    assert componentesFracas(g) == [3, 2]


# ---------------------------------------------------------------------- #
# Geração dos arquivos
# ---------------------------------------------------------------------- #
@pytest.fixture
def gerado(tmp_path):
    tex = os.path.join(str(tmp_path), "tex")
    gexf = os.path.join(str(tmp_path), "gexf")
    analises = gerar(EXEMPLO, tex, gexf, seeds=(0, 1, 2), k=3)
    return analises, tex, gexf


def test_gera_os_arquivos(gerado):
    _, tex, gexf = gerado
    assert sorted(os.listdir(tex)) == [
        "fig-volume.tex", "tab-comunidades.tex", "tab-pagerank.tex", "tab-redes.tex"
    ]
    assert len(os.listdir(gexf)) == 12  # 4 redes x (pagerank, comunidades, gephi)


def test_tabelas_tem_uma_linha_por_rede(gerado):
    _, tex, _ = gerado
    for nome in ("tab-redes.tex", "tab-comunidades.tex"):
        texto = open(os.path.join(tex, nome), encoding="utf-8").read()
        for legivel in resultados.NOMES_LEGIVEIS.values():
            assert texto.count(f"\n{legivel} &") == 1, (nome, legivel)
        assert texto.count(r"\begin{tabular}") == texto.count(r"\end{tabular}") == 1


def test_tabela_pagerank_top_k(gerado):
    analises, tex, _ = gerado
    texto = open(os.path.join(tex, "tab-pagerank.tex"), encoding="utf-8").read()
    linhas = [l for l in texto.splitlines() if l[:1].isdigit()]
    assert len(linhas) == 3
    # no exemplo, Ana recebe mais peso (bruno 6 + carla 8): é a 1ª no PageRank normal
    assert linhas[0].split(" & ")[1] == "Ana"


def test_numeros_no_padrao_brasileiro(gerado):
    _, tex, _ = gerado
    texto = open(os.path.join(tex, "tab-redes.tex"), encoding="utf-8").read()
    assert "{,}" in texto
    assert not any(c.isdigit() and n == "." for c, n in zip(texto, texto[1:]))


def test_metricas_do_exemplo(gerado):
    analises, _, _ = gerado
    c = analises["consolidado"]
    assert len(c.ativos) == 6
    assert c.componentes == [4, 2]  # {Ana, bruno, carla, diego} e {elisa, fabio}
    assert sum(len(g) for g in c.grupos) == 6
    assert c.lpa.qMin <= c.lpa.q <= c.lpa.qMax


def test_figura_pgfplots(gerado):
    _, tex, _ = gerado
    texto = open(os.path.join(tex, "fig-volume.tex"), encoding="utf-8").read()
    assert r"\begin{loglogaxis}" in texto and r"\end{loglogaxis}" in texto
    pontos = [l for l in texto.splitlines() if l[:1].isdigit()]
    # só quem recebe peso (> 0) entra no eixo logarítmico
    assert len(pontos) >= 1 and all(float(l.split()[0]) > 0 for l in pontos)


def test_gexf_pagerank_e_comunidades(gerado):
    analises, _, gexf = gerado
    c = analises["consolidado"]

    def pesos(arquivo):
        raiz = ET.parse(os.path.join(gexf, arquivo)).getroot()
        return {
            no.get("label"): float(no.find(f"{NS}attvalues/{NS}attvalue").get("value"))
            for no in raiz.iter(f"{NS}node")
        }

    pr = pesos("consolidado-pagerank.gexf")
    assert sum(pr.values()) == pytest.approx(1.0)
    assert pr["Ana"] == pytest.approx(c.pr[0])
    com = pesos("consolidado-comunidades.gexf")
    assert set(com.values()) == set(float(i) for i in range(len(c.grupos)))


def test_main_seeds_invalidas():
    assert resultados.main(["--dados", EXEMPLO, "--seeds", "x"]) == 1


def test_gexf_da_figura_tem_pagerank_e_comunidade(gerado):
    analises, _, gexf = gerado
    c = analises["consolidado"]
    raiz = ET.parse(os.path.join(gexf, "consolidado-gephi.gexf")).getroot()
    nos = {}
    for no in raiz.iter(f"{NS}node"):
        valores = {av.get("for"): av.get("value") for av in no.iter(f"{NS}attvalue")}
        nos[no.get("label")] = valores
    assert len(nos) == len(c.ativos)  # sem os isolados
    assert sum(float(v["pagerank"]) for v in nos.values()) == pytest.approx(sum(c.pr[u] for u in c.ativos))
    assert nos["Ana"]["pagerank"] == repr(c.pr[0])
    assert {v["comunidade"] for v in nos.values()} == {f"C{i}" for i in range(len(c.grupos))}
    pesos = [float(e.get("weight")) for e in raiz.iter(f"{NS}edge")]
    assert len(pesos) == c_arestas(gexf) and all(p > 0 for p in pesos)


def c_arestas(gexf):
    """Arestas do .gexf da biblioteca (o mesmo grafo), para comparar."""
    raiz = ET.parse(os.path.join(gexf, "consolidado-pagerank.gexf")).getroot()
    return sum(1 for _ in raiz.iter(f"{NS}edge"))
