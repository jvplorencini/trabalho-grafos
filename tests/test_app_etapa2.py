"""Testes da aplicação de terminal da Etapa 2 (app/etapa2.py).

A maior parte troca o carregamento e a construção por versões simples no
formato do contrato (docs/contrato-etapa2.md), para testar a aplicação
isolada. Os testes de ponta a ponta usam os módulos reais sobre o exemplo
compartilhado tests/dados/interacoes_exemplo.csv.

    pytest -q tests/test_app_etapa2.py
"""

import contextlib
import io
import os
from collections import namedtuple
from types import SimpleNamespace

import pytest

from app import etapa2
from app.etapa2 import (
    Indisponivel,
    Sessao,
    buscarLogin,
    consultaUsuario,
    executarTudo,
    formatarSeeds,
    lerSeeds,
    lpaMelhorDe,
    menu,
    resumoGrafos,
    tabelaPageRank,
)
from grafos import AdjacencyMatrixGraph

CSV_EXEMPLO = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "dados", "interacoes_exemplo.csv"
)

Interacao = namedtuple("Interacao", "eventoId tipo ator destinatario artefatoId timestamp")

PESOS = {"comentario": 2, "fechamento_issue": 3, "review": 4, "merge": 5}
GRAFO_DO_TIPO = {
    "comentario": "discussoes",
    "fechamento_issue": "issues",
    "review": "revisao",
    "merge": "revisao",
}

# (tipo, ator, destinatario)
EXEMPLO = [
    ("comentario", "bob", "Alice"),
    ("comentario", "carol", "Alice"),
    ("comentario", "bob", "Alice"),
    ("comentario", "alice2", "bob"),
    ("fechamento_issue", "carol", "bob"),
    ("review", "carol", "Alice"),
    ("merge", "carol", "Alice"),
    ("review", "dave", "erin"),
]


def _interacoes(linhas=EXEMPLO):
    return [
        Interacao(f"e{i}", tipo, a, d, f"x/{i}", "2026-01-01T00:00:00Z")
        for i, (tipo, a, d) in enumerate(linhas)
    ]


def _construir(interacoes):
    """Construção mínima conforme o contrato (substitui modelagem.construcao)."""
    logins = sorted(
        {x for it in interacoes for x in (it.ator, it.destinatario)},
        key=lambda s: (s.lower(), s),
    )
    indice = {s: i for i, s in enumerate(logins)}
    grafos = {n: AdjacencyMatrixGraph(len(logins)) for n in etapa2.ORDEM_GRAFOS}
    for it in interacoes:
        u, v = indice[it.ator], indice[it.destinatario]
        for nome in (GRAFO_DO_TIPO[it.tipo], "consolidado"):
            g = grafos[nome]
            if g.hasEdge(u, v):
                g.setEdgeWeight(u, v, g.getEdgeWeight(u, v) + PESOS[it.tipo])
            else:
                g.addEdge(u, v)
                g.setEdgeWeight(u, v, PESOS[it.tipo])
    return grafos, SimpleNamespace(logins=logins, indice=indice)


def _sessao(**kw):
    exportados = []

    def exportar(grafos, mapa, pasta):
        exportados.append(pasta)
        return [f"{pasta}/{n}.gexf" for n in grafos]

    s = Sessao(
        carregar=lambda caminho: _interacoes(),
        construir=_construir,
        exportar=exportar,
        **kw,
    )
    s.exportados = exportados
    return s


def _rodarMenu(sessao, respostas):
    respostas = iter(respostas)
    saida = []

    def entrada(prompt):
        try:
            return next(respostas)
        except StopIteration:
            raise EOFError

    menu(sessao, entrada, lambda *a: saida.append(" ".join(map(str, a))))
    return "\n".join(saida)


# ---------------------------------------------------------------------- #
# Etapas da sessão
# ---------------------------------------------------------------------- #
def test_carregar_resume_por_tipo():
    texto = _sessao().carregarDados()
    assert "8 interações carregadas" in texto
    assert "comentario" in texto and "4" in texto


def test_construir_carrega_se_preciso():
    s = _sessao()
    texto = s.construirGrafos()
    assert s.interacoes is not None
    for nome in etapa2.ORDEM_GRAFOS:
        assert nome in texto


def test_resumo_grafos_conta_vertices_arestas_isolados():
    grafos, _ = _construir(_interacoes())
    linhas = resumoGrafos(grafos).splitlines()
    # 6 usuários; consolidado: bob->Alice, carol->Alice, alice2->bob,
    # carol->bob, dave->erin = 5 arestas, ninguém isolado
    consolidado = next(l for l in linhas if l.startswith("consolidado")).split()
    assert consolidado[1:] == ["6", "5", "0"]
    # issues: só carol->bob; 4 isolados
    issues = next(l for l in linhas if l.startswith("issues")).split()
    assert issues[1:] == ["6", "1", "4"]


def test_recarregar_limpa_resultados():
    s = _sessao()
    s.construirGrafos()
    s.pagerank("consolidado")
    s.carregarDados()
    assert s.grafos is None and s._pr == {}


def test_pagerank_em_cache():
    s = _sessao()
    s.construirGrafos()
    assert s.pagerank("consolidado") is s.pagerank("consolidado")
    assert s.pagerank("consolidado") != s.pagerank("consolidado", reverso=True)


def test_sem_grafos_avisa():
    with pytest.raises(Indisponivel, match="construa os grafos"):
        consultaUsuario(_sessao(), "bob")


def test_modulo_ausente_vira_indisponivel():
    with pytest.raises(Indisponivel, match="naoexiste/modulo.py ainda não existe"):
        etapa2._importar("naoexiste.modulo", "#0")


# ---------------------------------------------------------------------- #
# Formatação
# ---------------------------------------------------------------------- #
def test_tabela_pagerank_ordem_e_colunas():
    grafos, mapa = _construir(_interacoes())
    g = grafos["consolidado"]
    from analise import pageRank, ranking

    pr = pageRank(g)
    linhas = tabelaPageRank(g, mapa.logins, pr, k=2, titulo="T").splitlines()
    assert linhas[0] == "T"
    assert len(linhas) == 4  # título + cabeçalho + 2
    primeiro = linhas[2].split()
    assert primeiro[1] == mapa.logins[ranking(pr)[0]] == "Alice"
    # Alice: 2 arestas de entrada (bob, carol); força 2+2 (bob) + 2+4+5 (carol) = 15
    assert primeiro[3:] == ["2", "15"]


def test_tabela_pagerank_reverso_mostra_saida():
    grafos, mapa = _construir(_interacoes())
    g = grafos["consolidado"]
    from analise import grafoReverso, pageRank, ranking

    pr = pageRank(grafoReverso(g))
    linhas = tabelaPageRank(g, mapa.logins, pr, k=1, reverso=True).splitlines()
    assert "grau saída" in linhas[0] and "força saída" in linhas[0]
    v = ranking(pr)[0]
    assert linhas[1].split()[3:] == [str(g.getVertexOutDegree(v)), f"{sum(g.getEdgeWeight(v, x) for x in g.getSuccessors(v)):g}"]
    # carol age em 2 arestas (Alice e bob): 2+4+5 + 3 = 14
    assert linhas[1].split()[1] == "carol" and linhas[1].split()[3:] == ["2", "14"]


def test_buscar_login_ignora_maiusculas_sem_ambiguidade():
    _, mapa = _construir(_interacoes())
    assert buscarLogin(mapa, "Alice") == mapa.indice["Alice"]
    assert buscarLogin(mapa, "alice") == mapa.indice["Alice"]
    assert buscarLogin(mapa, "ninguem") is None
    ambiguo = SimpleNamespace(logins=["Ana", "ana"], indice={"Ana": 0, "ana": 1})
    assert buscarLogin(ambiguo, "ANA") is None
    assert buscarLogin(ambiguo, "ana") == 1


def test_consulta_usuario():
    s = _sessao()
    s.construirGrafos()
    texto = consultaUsuario(s, "carol")
    assert texto.startswith("carol (vértice")
    for nome in etapa2.ORDEM_GRAFOS:
        assert nome in texto
    assert "não está na rede" in consultaUsuario(s, "zzz")


# ---------------------------------------------------------------------- #
# Menu
# ---------------------------------------------------------------------- #
def test_menu_fluxo_completo():
    s = _sessao()
    saida = _rodarMenu(
        s,
        [
            "1", "",                     # carregar (caminho padrão)
            "2",                         # construir
            "3", "4", "n", "s", "3",     # PageRank consolidado, normal, ponderado, top 3
            "3", "consolidado", "s", "n", "2",  # reverso, não ponderado, top 2
            "4", "1", "",                # LPA em discussoes, seeds padrão
            "5", "alice",                # consulta
            "6", "minha_saida",          # exportar
            "0",
        ],
    )
    assert "8 interações carregadas" in saida
    assert "PageRank — consolidado (normal, ponderado) — top 3" in saida
    assert "PageRank — consolidado (reverso, não ponderado) — top 2" in saida
    assert "Label Propagation — discussoes" in saida
    assert "Alice (vértice" in saida
    assert "minha_saida/consolidado.gexf" in saida
    assert s.exportados == ["minha_saida"]
    assert "erro" not in saida


def test_menu_erros_nao_derrubam():
    saida = _rodarMenu(
        _sessao(),
        ["9", "3", "2", "3", "99", "3", "4", "n", "s", "abc", "0"],
    )
    assert "opção inválida: '9'" in saida
    assert "erro: construa os grafos primeiro" in saida
    assert "erro: grafo inválido: '99'" in saida
    assert "erro: invalid literal" in saida  # k não numérico


def test_menu_termina_com_eof():
    assert "Rede de colaboração" in _rodarMenu(_sessao(), [])


def test_menu_dependencia_ausente():
    def carregar(caminho):
        raise Indisponivel("coleta/modelo.py ainda não existe (#8)")

    s = Sessao(carregar=carregar)
    assert "erro: coleta/modelo.py ainda não existe (#8)" in _rodarMenu(s, ["1", "", "0"])


def test_executar_tudo():
    s = _sessao(pastaSaida="out")
    linhas = []
    executarTudo(s, k=3, saida=linhas.append)
    texto = "\n".join(linhas)
    for nome in etapa2.ORDEM_GRAFOS:
        assert f"Label Propagation — {nome}" in texto
        assert f"PageRank — {nome} (reverso, não ponderado) — top 3" in texto
    assert s.exportados == ["out"]


def _rodarMain(args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        codigo = etapa2.main(args)
    return codigo, out.getvalue(), err.getvalue()


def test_ponta_a_ponta_no_exemplo(tmp_path):
    # contrato: "a aplicação roda de ponta a ponta sobre o exemplo"
    pasta = os.path.join(str(tmp_path), "gexf")
    codigo, out, err = _rodarMain(["--tudo", "--dados", CSV_EXEMPLO, "--saida", pasta, "-k", "3"])
    assert codigo == 0, err
    assert "15 interações carregadas" in out
    linhas = out.splitlines()
    consolidado = next(l for l in linhas if l.startswith("consolidado")).split()
    assert consolidado[1:] == ["6", "9", "0"]  # vértices, arestas, isolados
    for nome in etapa2.ORDEM_GRAFOS:
        assert f"Label Propagation — {nome}" in out
        assert os.path.exists(os.path.join(pasta, f"{nome}.gexf"))


def test_main_arquivo_inexistente_retorna_erro(tmp_path):
    codigo, _, err = _rodarMain(["--tudo", "--dados", os.path.join(str(tmp_path), "nao.csv")])
    assert codigo == 1
    assert "erro:" in err


def test_menu_com_modulos_reais():
    s = Sessao(caminhoDados=CSV_EXEMPLO)
    saida = _rodarMenu(s, ["2", "5", "carla", "0"])
    assert "erro" not in saida
    assert "carla (vértice 2)" in saida


# ---------------------------------------------------------------------- #
# Várias seeds no Label Propagation
# ---------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("42", (42,)),
        ("0-9", tuple(range(10))),
        ("1,5,7", (1, 5, 7)),
        ("0-2, 7", (0, 1, 2, 7)),
        ("3 - 5", (3, 4, 5)),
        ("2,0-3", (2, 0, 1, 3)),  # repetição ignorada, fica a primeira
    ],
)
def test_ler_seeds(texto, esperado):
    assert lerSeeds(texto) == esperado


@pytest.mark.parametrize("texto", ["", "a", "1-", "-3", "5-2", "1,,2", "1.5"])
def test_ler_seeds_invalidas(texto):
    with pytest.raises(ValueError):
        lerSeeds(texto)


def test_formatar_seeds():
    assert formatarSeeds(tuple(range(10))) == "0-9"
    assert formatarSeeds((42,)) == "42"
    assert formatarSeeds((1, 5, 7)) == "1,5,7"
    assert formatarSeeds((3, 4)) == "3,4"


def test_lpa_melhor_de_igual_a_analise():
    from analise import labelPropagationMelhorDe

    grafos, _ = _construir(_interacoes())
    for nome, g in grafos.items():
        com = lpaMelhorDe(g, tuple(range(10)))
        rotulos, q, seed = labelPropagationMelhorDe(g, list(range(10)))
        assert (com.resultado.rotulos, com.q, com.seed) == (rotulos, q, seed), nome
        assert com.qMin <= com.q == com.qMax
        assert com.seeds == tuple(range(10))


def test_lpa_melhor_de_sem_seeds():
    grafos, _ = _construir(_interacoes())
    with pytest.raises(ValueError, match="ao menos uma seed"):
        lpaMelhorDe(grafos["consolidado"], ())


def test_resumo_mostra_faixa_de_q():
    s = _sessao()
    s.construirGrafos()
    texto = etapa2._textoLPA(s, "consolidado")
    assert "a de maior Q entre 10 seeds (0-9); Q variou de" in texto
    s.trocarSeeds((42,))
    texto = etapa2._textoLPA(s, "consolidado")
    assert "seed 42" in texto and "variou" not in texto


def test_trocar_seeds_limpa_so_o_lpa():
    s = _sessao()
    s.construirGrafos()
    s.lpa("consolidado")
    pr = s.pagerank("consolidado")
    s.trocarSeeds(s.seeds)  # mesmas seeds: mantém o cache
    assert s._lpa
    s.trocarSeeds((1, 2))
    assert s._lpa == {} and s.pagerank("consolidado") is pr
    assert s.lpa("consolidado").seeds == (1, 2)


def test_menu_troca_seeds_e_rejeita_invalidas():
    s = _sessao()
    saida = _rodarMenu(s, ["2", "4", "4", "42", "4", "4", "x", "0"])
    assert "seed 42" in saida
    assert "erro: seeds inválidas: 'x'" in saida
    assert s.seeds == (42,)


def test_main_seeds(tmp_path):
    pasta = os.path.join(str(tmp_path), "gexf")
    codigo, out, err = _rodarMain(
        ["--tudo", "--dados", CSV_EXEMPLO, "--saida", pasta, "--seeds", "3"]
    )
    assert codigo == 0, err
    assert out.count("seed 3") == 4  # uma por rede


def test_main_seeds_invalidas():
    with pytest.raises(SystemExit) as e:
        _rodarMain(["--tudo", "--seeds", "9-1"])
    assert e.value.code == 2  # erro de argumento do argparse
