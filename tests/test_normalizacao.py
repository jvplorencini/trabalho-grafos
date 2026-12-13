"""Testes do modelo e da normalização das interações (issue #8), sem rede.

    pytest -q tests/test_normalizacao.py
"""

import json
import os
from collections import Counter
from pathlib import Path

import pytest

from coleta import coletor
from coleta.modelo import (
    COLUNAS,
    PERIODO,
    Interacao,
    carregarInteracoes,
    noPeriodo,
    salvarInteracoes,
)
from coleta.normalizacao import (
    ErroNormalizacao,
    gerarArquivos,
    main,
    normalizar,
    suspeitosDeBot,
)

EXEMPLO = Path(__file__).parent / "dados" / "interacoes_exemplo.csv"

# O que o arquivo de exemplo contém: (tipo, ator, destinatario) -> quantidade.
# Com os pesos do contrato (2, 3, 4, 5), os grafos esperados são:
#   discussoes : bruno→Ana 6, carla→Ana 2, Ana→bruno 2, diego→carla 2
#   issues     : carla→Ana 6, Ana→carla 3
#   revisao    : carla→bruno 13, Ana→diego 4, carla→diego 5, elisa→fabio 4
#   consolidado: bruno→Ana 6, carla→Ana 8, Ana→bruno 2, diego→carla 2, Ana→carla 3,
#                carla→bruno 13, Ana→diego 4, carla→diego 5, elisa→fabio 4
# Vértices: Ana, bruno, carla, diego, elisa, fabio.
CONTAGEM_EXEMPLO = {
    ("comentario", "bruno", "Ana"): 3,
    ("comentario", "carla", "Ana"): 1,
    ("comentario", "Ana", "bruno"): 1,
    ("comentario", "diego", "carla"): 1,
    ("fechamento_issue", "carla", "Ana"): 2,
    ("fechamento_issue", "Ana", "carla"): 1,
    ("review", "carla", "bruno"): 2,
    ("review", "Ana", "diego"): 1,
    ("review", "elisa", "fabio"): 1,
    ("merge", "carla", "bruno"): 1,
    ("merge", "carla", "diego"): 1,
}


# ---------------------------------------------------------------------- #
# Modelo: leitura e gravação do CSV
# ---------------------------------------------------------------------- #
def _escrever(tmp_path, *linhas, cabecalho=",".join(COLUNAS)):
    caminho = tmp_path / "interacoes.csv"
    caminho.write_text("\n".join((cabecalho,) + linhas) + "\n", encoding="utf-8")
    return str(caminho)


def test_carrega_o_exemplo_compartilhado():
    interacoes = carregarInteracoes(str(EXEMPLO))
    assert interacoes[0] == Interacao(
        "IC_ex01", "comentario", "bruno", "Ana", "issue/101", "2025-12-01T00:00:00Z"
    )
    assert Counter((i.tipo, i.ator, i.destinatario) for i in interacoes) == CONTAGEM_EXEMPLO


def test_salvar_e_carregar_preserva_tudo(tmp_path):
    interacoes = carregarInteracoes(str(EXEMPLO))
    destino = tmp_path / "nova" / "interacoes.csv"
    salvarInteracoes(interacoes, str(destino))
    assert carregarInteracoes(str(destino)) == interacoes
    assert b"\r" not in destino.read_bytes()


def test_aceita_bom_e_crlf(tmp_path):
    caminho = tmp_path / "excel.csv"
    texto = EXEMPLO.read_text(encoding="utf-8")
    caminho.write_bytes(texto.replace("\n", "\r\n").encode("utf-8-sig"))
    assert carregarInteracoes(str(caminho)) == carregarInteracoes(str(EXEMPLO))


VALIDA = "e1,comentario,bob,alice,issue/1,2026-01-01T00:00:00Z"


@pytest.mark.parametrize("linha, trecho", [
    ("e2,abertura,bob,alice,issue/1,2026-01-01T00:00:00Z", "tipo"),
    ("e2,fechamento_issue,bob,alice,pr/1,2026-01-01T00:00:00Z", "artefato_id"),
    ("e2,review,bob,alice,issue/1,2026-01-01T00:00:00Z", "artefato_id"),
    ("e2,merge,bob,alice,issue/1,2026-01-01T00:00:00Z", "artefato_id"),
    ("e2,comentario,bob,alice,1,2026-01-01T00:00:00Z", "artefato_id"),
    ("e2,comentario,bob,bob,issue/1,2026-01-01T00:00:00Z", "self-interação"),
    ("e1,review,bob,alice,pr/1,2026-01-01T00:00:00Z", "repetido"),
    ("e2,comentario,ghost,alice,issue/1,2026-01-01T00:00:00Z", "excluída"),
    ("e2,comentario,bob,ghost,issue/1,2026-01-01T00:00:00Z", "excluída"),
    ("e2,comentario,bob,alice,issue/1,2025-11-30T23:59:59Z", "fora do período"),
    ("e2,comentario,bob,alice,issue/1,2026-12-01T00:00:00Z", "fora do período"),
    ("e2,comentario,bob,alice,issue/1,2026-01-01", "timestamp"),
    ("e2,comentario,bob,alice,issue/1,2026-01-01T00:00:00+00:00", "timestamp"),
    ("e2,comentario,bob,alice,issue/1,2026-13-01T00:00:00Z", "timestamp"),
    ("e2,comentario,,alice,issue/1,2026-01-01T00:00:00Z", "vazio"),
    ("e2,comentario,bob,alice,issue/1", "colunas"),
])
def test_rejeita_linha_invalida_com_o_numero(tmp_path, linha, trecho):
    with pytest.raises(ValueError, match="linha 3: ") as e:
        carregarInteracoes(_escrever(tmp_path, VALIDA, linha))
    assert trecho in str(e.value)


def test_rejeita_fechamento_repetido_da_mesma_pessoa(tmp_path):
    def linha(i, ator, issue):
        return f"c{i},fechamento_issue,{ator},alice,issue/{issue},2026-01-01T00:00:00Z"

    ok = (linha(1, "bob", 1), linha(2, "bob", 2), linha(3, "carol", 1))
    assert len(carregarInteracoes(_escrever(tmp_path, *ok))) == 3
    with pytest.raises(ValueError, match="linha 5: .*fechamento repetido"):
        carregarInteracoes(_escrever(tmp_path, *ok, linha(4, "bob", 1)))


def test_csv_malformado_vira_valueerror(tmp_path):
    # aspas sem fechar engolem o resto do arquivo até o limite do módulo csv
    linhas = ['"' + VALIDA] + [VALIDA] * 4000
    with pytest.raises(ValueError, match="malformado"):
        carregarInteracoes(_escrever(tmp_path, *linhas))


@pytest.mark.parametrize("cabecalho", ["", "id,tipo", ",".join(COLUNAS) + ",extra"])
def test_rejeita_cabecalho_diferente(tmp_path, cabecalho):
    with pytest.raises(ValueError, match="linha 1: cabeçalho"):
        carregarInteracoes(_escrever(tmp_path, VALIDA, cabecalho=cabecalho))


def test_periodo_semiaberto_e_compartilhado_com_o_coletor():
    assert noPeriodo(PERIODO[0]) and not noPeriodo(PERIODO[1])
    assert (coletor.INICIO, coletor.FIM) == PERIODO


# ---------------------------------------------------------------------- #
# Normalização
# ---------------------------------------------------------------------- #
T = "2026-03-01T12:00:00Z"
ALICE = {"login": "alice", "__typename": "User"}
BOB = {"login": "bob", "__typename": "User"}
CAROL = {"login": "carol", "__typename": "User"}
BOT = {"login": "dependabot", "__typename": "Bot"}
BOT_COMO_USER = {"login": "scikit-learn-bot", "__typename": "User"}
GHOST = {"login": "ghost", "__typename": "User"}


def _con(*nos):
    return {"totalCount": len(nos), "nodes": list(nos)}


def _com(id, autor, t=T):
    return {"id": id, "createdAt": t, "author": autor}


def _fech(id, ator, t=T):
    return {"id": id, "createdAt": t, "actor": ator}


def _rev(id, autor, t=T, state="APPROVED", criado=T):
    return {"id": id, "state": state, "createdAt": criado, "submittedAt": t, "author": autor}


def _issue(n, autor=ALICE, comentarios=(), fechamentos=()):
    return {"id": f"I{n}", "number": n, "author": autor,
            "comentarios": _con(*comentarios), "fechamentos": _con(*fechamentos)}


def _pr(n, autor=ALICE, comentarios=(), reviews=(), mergedBy=None, mergedAt=None):
    return {"id": f"P{n}", "number": n, "author": autor, "mergedBy": mergedBy,
            "mergedAt": mergedAt, "comentarios": _con(*comentarios),
            "reviews": _con(*reviews), "merges": _con()}


def _descartes(r):
    return {motivo: n for motivo, n in r.descartados.items() if n}


def test_converte_cada_tipo_de_evento():
    r = normalizar(
        [_issue(1, comentarios=[_com("c1", BOB, "2026-01-01T00:00:00Z")],
                fechamentos=[_fech("f1", CAROL, "2026-01-02T00:00:00Z")])],
        [_pr(2, BOB, comentarios=[_com("c2", ALICE, "2026-01-03T00:00:00Z")],
             reviews=[_rev("r1", CAROL, "2026-01-04T00:00:00Z")],
             mergedBy=CAROL, mergedAt="2026-01-05T00:00:00Z")],
    )
    assert r.interacoes == [
        Interacao("c1", "comentario", "bob", "alice", "issue/1", "2026-01-01T00:00:00Z"),
        Interacao("f1", "fechamento_issue", "carol", "alice", "issue/1", "2026-01-02T00:00:00Z"),
        Interacao("c2", "comentario", "alice", "bob", "pr/2", "2026-01-03T00:00:00Z"),
        Interacao("r1", "review", "carol", "bob", "pr/2", "2026-01-04T00:00:00Z"),
        Interacao("merge/pr/2", "merge", "carol", "bob", "pr/2", "2026-01-05T00:00:00Z"),
    ]
    assert r.totalPorTipo() == {"comentario": 2, "fechamento_issue": 1, "review": 1, "merge": 1}
    assert _descartes(r) == {} and r.bots == set()


@pytest.mark.parametrize("bot", [BOT, BOT_COMO_USER])
def test_descarta_bot_como_ator_e_como_destinatario(bot):
    r = normalizar(
        [_issue(1, comentarios=[_com("c1", bot), _com("c2", BOB)]),
         _issue(2, bot, comentarios=[_com("c3", BOB)], fechamentos=[_fech("f1", CAROL)])],
        [_pr(3, bot, reviews=[_rev("r1", BOB)], mergedBy=BOB, mergedAt=T),
         _pr(4, mergedBy=bot, mergedAt=T)],
    )
    assert [i.eventoId for i in r.interacoes] == ["c2"]
    assert _descartes(r) == {"bot": 6}
    assert r.bots == {bot["login"]}


@pytest.mark.parametrize("excluida", [None, GHOST])
def test_descarta_conta_excluida(excluida):
    r = normalizar(
        [_issue(1, comentarios=[_com("c1", excluida)], fechamentos=[_fech("f1", excluida)]),
         _issue(2, excluida, comentarios=[_com("c2", BOB)])],
        [_pr(3, mergedBy=excluida, mergedAt=T)],
    )
    assert r.interacoes == []
    assert _descartes(r) == {"ghost": 4}


def test_descarta_self_interacao():
    r = normalizar(
        [_issue(1, comentarios=[_com("c1", ALICE)], fechamentos=[_fech("f1", ALICE)])],
        [_pr(2, reviews=[_rev("r1", ALICE)], mergedBy=ALICE, mergedAt=T)],
    )
    assert r.interacoes == []
    assert _descartes(r) == {"self": 4}


def test_filtra_pelo_timestamp_de_cada_evento():
    r = normalizar([_issue(1, comentarios=[
        _com("antes", BOB, "2025-11-30T23:59:59Z"),
        _com("inicio", BOB, PERIODO[0]),
        _com("ultimo", BOB, "2026-11-30T23:59:59Z"),
        _com("fim", BOB, PERIODO[1]),
        _com("bot", BOT, PERIODO[1]),
    ])], [])
    assert [i.eventoId for i in r.interacoes] == ["inicio", "ultimo"]
    assert _descartes(r) == {"fora_do_periodo": 3}
    assert r.bots == set()  # só bots vistos dentro do período


def test_review_vale_pelo_envio_e_pendente_nao_conta():
    r = normalizar([], [_pr(1, reviews=[
        _rev("r1", BOB, t="2025-12-02T00:00:00Z", criado="2025-11-01T00:00:00Z"),
        _rev("r2", BOB, t=None, state="PENDING"),
        _rev("r3", BOB, state="COMMENTED"),
        _rev("r4", BOB, state="DISMISSED"),
    ])])
    assert [i.eventoId for i in r.interacoes] == ["r1", "r3", "r4"]
    assert _descartes(r) == {}


def test_fechamento_conta_uma_vez_por_issue_e_ator():
    t1, t2, t3 = ("2026-01-0%dT00:00:00Z" % d for d in (1, 2, 3))
    r = normalizar([
        _issue(1, fechamentos=[
            _fech("f0", BOB, "2025-11-01T00:00:00Z"),  # fora do período: não ocupa a vaga
            _fech("f2", BOB, t2), _fech("f1", BOB, t1), _fech("f3", CAROL, t3),
        ]),
        _issue(2, fechamentos=[_fech("f4", BOB, t3)]),
    ], [])
    assert [i.eventoId for i in r.interacoes] == ["f1", "f3", "f4"]
    assert _descartes(r) == {"duplicado": 1, "fora_do_periodo": 1}


def test_evento_repetido_conta_uma_vez():
    r = normalizar([_issue(1, comentarios=[_com("c1", BOB), _com("c1", BOB)])], [])
    assert len(r.interacoes) == 1
    assert _descartes(r) == {"duplicado": 1}


def test_usa_a_ultima_versao_de_um_pr():
    antigo = _pr(1, comentarios=[_com("c1", BOB)])
    novo = _pr(1, comentarios=[_com("c1", BOB), _com("c2", CAROL)], mergedBy=BOB, mergedAt=T)
    r = normalizar([], [antigo, _pr(2), novo])
    assert [i.eventoId for i in r.interacoes] == ["c1", "c2", "merge/pr/1"]
    assert _descartes(r) == {}


@pytest.mark.parametrize("parcial", [None, dict(_con(_com("c3", BOB)), incompleta=True)])
def test_versao_parcial_nao_perde_eventos_da_anterior(parcial):
    antigo = _pr(1, comentarios=[_com("c1", BOB), _com("c2", CAROL)])
    novo = dict(_pr(1, reviews=[_rev("r1", BOB)]), comentarios=parcial)
    esperado = {"c1", "c2", "r1"} | ({"c3"} if parcial else set())
    for versoes in ([antigo, novo], [antigo, novo, novo]):
        r = normalizar([], versoes)
        assert {i.eventoId for i in r.interacoes} == esperado
        assert _descartes(r) == {}


def test_tolera_conexao_ausente():
    no = _issue(1, comentarios=[None, _com("c1", BOB)])
    no["fechamentos"] = None
    assert len(normalizar([no], []).interacoes) == 1


def test_suspeitos_de_bot_sao_so_avisados():
    r = normalizar([_issue(1, comentarios=[
        _com("c1", {"login": "outro-Bot", "__typename": "User"}),
        _com("c2", {"login": "botelho", "__typename": "User"}),
    ])], [])
    assert len(r.interacoes) == 2
    assert suspeitosDeBot(r.interacoes) == ["outro-Bot"]


# ---------------------------------------------------------------------- #
# Arquivos: do cache bruto à saída
# ---------------------------------------------------------------------- #
def _cache(tmp_path, issues=(), pulls=(), coletadoEm="2026-12-15T09:00:00Z", **meta):
    pasta = tmp_path / "brutos"
    for tipo, nos in (("issues", issues), ("pulls", pulls)):
        (pasta / tipo).mkdir(parents=True)
        (pasta / tipo / "pagina_00001.json").write_text(
            json.dumps({"nos": list(nos), "coletado_em": coletadoEm,
                        "fase_iniciada_em": coletadoEm, "erros": []}), encoding="utf-8")
    conteudo = {
        "repositorio": "dono/nome", "inicio": PERIODO[0], "fim": PERIODO[1],
        "concluido_em": {"issues": "2026-12-15T10:00:00Z", "pulls": "2026-12-15T20:00:00Z"},
        "paginas": {"issues": 1, "pulls": 1},
        "paginas_com_erros": {"issues": [], "pulls": []},
    }
    conteudo.update(meta)
    (pasta / "meta.json").write_text(json.dumps(conteudo), encoding="utf-8")
    return pasta


def test_gera_csv_e_meta(tmp_path):
    pasta = _cache(
        tmp_path,
        issues=[_issue(1, comentarios=[_com("c1", BOB), _com("c2", BOT), _com("c3", None)])],
        pulls=[_pr(2, BOB, mergedBy=ALICE, mergedAt=T)],
    )
    saida = tmp_path / "dados"
    assert main(["--pasta", str(pasta), "--saida", str(saida)]) == 0
    assert [i.eventoId for i in carregarInteracoes(str(saida / "interacoes.csv"))] == [
        "c1", "merge/pr/2",
    ]
    assert json.loads((saida / "coleta_meta.json").read_text(encoding="utf-8")) == {
        "repositorio": "dono/nome",
        "periodo": list(PERIODO),
        "coletado_em": "2026-12-15T20:00:00Z",
        "total_por_tipo": {"comentario": 1, "fechamento_issue": 0, "review": 0, "merge": 1},
        "descartados": {"bot": 1, "ghost": 1, "self": 0, "duplicado": 0, "fora_do_periodo": 0},
        "bots_encontrados": ["dependabot"],
    }


def test_recusa_cache_ausente_incompleto_ou_curto(tmp_path):
    with pytest.raises(ErroNormalizacao, match="não há coleta"):
        gerarArquivos(tmp_path / "nada", tmp_path / "dados")
    incompleto = _cache(tmp_path / "a", concluido_em={"issues": "2026-12-15T10:00:00Z"})
    with pytest.raises(ErroNormalizacao, match="falta pulls"):
        gerarArquivos(incompleto, tmp_path / "dados")
    curto = _cache(tmp_path / "b", inicio="2026-06-01T00:00:00Z")
    with pytest.raises(ErroNormalizacao, match="depois do início"):
        gerarArquivos(curto, tmp_path / "dados")
    assert not (tmp_path / "dados").exists()


def test_recorta_periodo_menor_do_mesmo_cache(tmp_path):
    pasta = _cache(tmp_path, issues=[_issue(1, comentarios=[
        _com("c1", BOB, "2026-01-01T00:00:00Z"), _com("c2", BOB, "2026-07-01T00:00:00Z"),
    ])])
    periodo = ("2026-06-01T00:00:00Z", PERIODO[1])
    r = gerarArquivos(pasta, tmp_path / "dados", periodo)
    assert [i.eventoId for i in r.interacoes] == ["c2"]


def _avisos(caplog):
    return [x.getMessage() for x in caplog.records if x.levelname == "WARNING"]


def test_avisa_paginas_com_erros(tmp_path, caplog):
    pasta = _cache(tmp_path, paginas_com_erros={"issues": [], "pulls": [3]})
    gerarArquivos(pasta, tmp_path / "dados")
    assert len(_avisos(caplog)) == 1 and "[3]" in _avisos(caplog)[0]


def _pagina(pasta, tipo, numero, nos=(), **campos):
    dados = {"nos": list(nos), "coletado_em": "2026-12-15T09:00:00Z",
             "fase_iniciada_em": "2026-12-15T09:00:00Z", "erros": []}
    dados.update(campos)
    (pasta / tipo / f"pagina_{numero:05d}.json").write_text(json.dumps(dados), encoding="utf-8")


def test_avisa_dados_coletados_antes_do_fim_mesmo_se_concluidos_depois(tmp_path, caplog):
    # concluido_em é posterior ao fim do período, mas as páginas não são
    pasta = _cache(tmp_path, coletadoEm="2026-11-20T00:00:00Z")
    gerarArquivos(pasta, tmp_path / "dados")
    avisos = _avisos(caplog)
    assert [a.split(":")[0] for a in avisos] == ["issues", "pulls"]
    assert all("2026-11-20" in a for a in avisos)


def test_revarredura_depois_do_fim_atualiza_os_prs_mas_nao_as_issues(tmp_path, caplog):
    pasta = _cache(tmp_path, coletadoEm="2026-11-20T00:00:00Z", paginas={"issues": 2, "pulls": 2})
    _pagina(pasta, "issues", 2)
    _pagina(pasta, "pulls", 2)
    gerarArquivos(pasta, tmp_path / "dados")
    assert [a.split(":")[0] for a in _avisos(caplog)] == ["issues"]


def test_pagina_com_erros_nao_apaga_dados_da_versao_anterior(tmp_path):
    completo = _pr(1, comentarios=[_com("c1", BOB)], mergedBy=BOB, mergedAt=T)
    pasta = _cache(tmp_path, pulls=[completo], paginas={"issues": 1, "pulls": 2})
    _pagina(pasta, "pulls", 2, [_pr(1, autor=None, comentarios=[_com("c2", CAROL)])],
            erros=["pulls página: FORBIDDEN"])
    r = gerarArquivos(pasta, tmp_path / "dados")
    assert {i.eventoId for i in r.interacoes} == {"c1", "c2", "merge/pr/1"}
    assert _descartes(r) == {}


def test_mais_paginas_que_o_registrado_pede_para_continuar_a_coleta(tmp_path):
    pasta = _cache(tmp_path)
    _pagina(pasta, "pulls", 2)
    with pytest.raises(ErroNormalizacao, match="não concluída") as e:
        gerarArquivos(pasta, tmp_path / "dados")
    assert "--refazer" not in str(e.value)


def test_falha_na_segunda_troca_desfaz_a_primeira(tmp_path, monkeypatch, caplog):
    pasta = _cache(tmp_path, issues=[_issue(1, comentarios=[_com("c1", BOB)])])
    saida = tmp_path / "dados"
    trocar = os.replace

    def falha(origem, destino):
        if Path(destino).name == "coleta_meta.json":
            raise PermissionError(13, "em uso")
        trocar(origem, destino)

    args = ["--pasta", str(pasta), "--saida", str(saida)]
    with monkeypatch.context() as m:
        m.setattr("coleta.normalizacao.os.replace", falha)
        assert main(args) == 1
    assert "aberto em outro programa" in caplog.text
    assert list(saida.iterdir()) == []

    assert main(args) == 0
    antes = {p.name: p.read_bytes() for p in saida.iterdir()}
    _pagina(pasta, "issues", 1, [_issue(1, comentarios=[_com("c2", BOB)])])
    with monkeypatch.context() as m:
        m.setattr("coleta.normalizacao.os.replace", falha)
        assert main(args) == 1
    assert {p.name: p.read_bytes() for p in saida.iterdir()} == antes


def test_json_invalido_vira_mensagem_com_o_arquivo(tmp_path, caplog):
    pasta = _cache(tmp_path)
    (pasta / "pulls" / "pagina_00001.json").write_text("{", encoding="utf-8")
    assert main(["--pasta", str(pasta), "--saida", str(tmp_path / "dados")]) == 1
    assert "pagina_00001.json não é um JSON válido" in caplog.text


def test_recusa_cache_com_paginas_faltando(tmp_path):
    pasta = _cache(tmp_path, paginas={"issues": 3, "pulls": 1})
    with pytest.raises(ErroNormalizacao, match="1 páginas de issues.*registra 3"):
        gerarArquivos(pasta, tmp_path / "dados")
    assert not (tmp_path / "dados").exists()


def test_falha_na_conferencia_preserva_os_arquivos_anteriores(tmp_path, monkeypatch):
    pasta = _cache(tmp_path, issues=[_issue(1, comentarios=[_com("c1", BOB)])])
    saida = tmp_path / "dados"
    gerarArquivos(pasta, saida)
    antes = {p.name: p.read_bytes() for p in saida.iterdir()}
    assert set(antes) == {"interacoes.csv", "coleta_meta.json"}

    def falha(*args):
        raise ValueError("linha inválida")

    monkeypatch.setattr("coleta.normalizacao.carregarInteracoes", falha)
    with pytest.raises(ValueError):
        gerarArquivos(pasta, saida)
    assert {p.name: p.read_bytes() for p in saida.iterdir()} == antes
