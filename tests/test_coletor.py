"""Testes do coletor do GitHub (issue #7), sem acesso à rede.

O ``ClienteGraphQL`` é testado com um transporte falso (respostas HTTP
roteirizadas) e o ``Coletor`` com um cliente falso que responde às consultas
a partir de dados em memória.
"""

import http.client
import json
from datetime import datetime, timedelta, timezone

import pytest

from coleta.coletor import (
    ClienteGraphQL,
    Coletor,
    ErroAutenticacao,
    ErroColeta,
    ErroServidor,
    carregarBrutos,
    lerMetaBrutos,
    lerToken,
    main,
    queryConexao,
    queryPagina,
)

INICIO = "2025-12-01T00:00:00Z"


# ---------------------------------------------------------------------- #
# Token
# ---------------------------------------------------------------------- #
def test_token_do_arquivo_env(tmp_path):
    env = tmp_path / ".env"
    env.write_text('# comentário\nOUTRA=x\nexport GITHUB_TOKEN="ghp_abc"\n', encoding="utf-8")
    assert lerToken(str(env), ambiente={}) == "ghp_abc"


@pytest.mark.parametrize("linha, esperado", [
    ("GITHUB_TOKEN=ghp_abc  # meu token", "ghp_abc"),
    ("GITHUB_TOKEN=ghp_abc\t# meu token", "ghp_abc"),
    ("GITHUB_TOKEN='ghp_abc' # meu token", "ghp_abc"),
    ('GITHUB_TOKEN="ghp_a#b"', "ghp_a#b"),
    ("GITHUB_TOKEN=ghp_a#b", "ghp_a#b"),
])
def test_token_com_comentario_na_linha(tmp_path, linha, esperado):
    env = tmp_path / ".env"
    env.write_text(linha + "\n", encoding="utf-8")
    assert lerToken(str(env), ambiente={}) == esperado


def test_token_do_ambiente_tem_precedencia(tmp_path):
    env = tmp_path / ".env"
    env.write_text("GITHUB_TOKEN=do_arquivo\n", encoding="utf-8")
    assert lerToken(str(env), ambiente={"GITHUB_TOKEN": "do_ambiente"}) == "do_ambiente"


@pytest.mark.parametrize("conteudo", [None, "", "GITHUB_TOKEN=\n", "# GITHUB_TOKEN=x\n"])
def test_token_ausente(tmp_path, conteudo):
    env = tmp_path / ".env"
    if conteudo is not None:
        env.write_text(conteudo, encoding="utf-8")
    with pytest.raises(ErroAutenticacao):
        lerToken(str(env), ambiente={})


# ---------------------------------------------------------------------- #
# Cliente GraphQL
# ---------------------------------------------------------------------- #
def resposta(status=200, corpo=None, cabecalhos=None):
    bruto = corpo if isinstance(corpo, bytes) else json.dumps(corpo or {}).encode()
    return status, cabecalhos or {}, bruto


def ok(data, remaining=5000, reset="2026-12-12T12:00:00Z"):
    data = dict(data, rateLimit={"cost": 1, "remaining": remaining, "resetAt": reset})
    return resposta(200, {"data": data})


class TransporteRoteirizado:
    def __init__(self, respostas):
        self.respostas = list(respostas)
        self.chamadas = []

    def __call__(self, url, corpo, cabecalhos):
        self.chamadas.append((url, json.loads(corpo), cabecalhos))
        r = self.respostas.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def cliente(respostas, relogio=0.0, **kw):
    transporte = TransporteRoteirizado(respostas)
    esperas = []
    c = ClienteGraphQL("tok", transporte=transporte, dormir=esperas.append,
                       relogio=lambda: relogio, **kw)
    return c, transporte, esperas


def test_cliente_envia_token_e_devolve_data():
    c, t, esperas = cliente([ok({"x": 1})])
    assert c.executar("query { x }", {"a": 1})["x"] == 1
    _, corpo, cab = t.chamadas[0]
    assert cab["Authorization"] == "bearer tok"
    assert corpo == {"query": "query { x }", "variables": {"a": 1}}
    assert esperas == [] and c.consultas == 1 and c.custoTotal == 1


def test_cliente_repete_erros_transitorios_com_espera_exponencial():
    c, _, esperas = cliente([resposta(502), OSError("reset"), resposta(200, b"<html>"), ok({"x": 1})])
    assert c.executar("q")["x"] == 1
    assert esperas == [2.0, 4.0, 8.0]


def test_cliente_desiste_apos_max_tentativas():
    c, t, _ = cliente([resposta(503)] * 3, maxTentativas=3)
    with pytest.raises(ErroServidor):
        c.executar("q")
    assert len(t.chamadas) == 3


def test_cliente_401_nao_repete():
    c, t, _ = cliente([resposta(401), ok({})])
    with pytest.raises(ErroAutenticacao):
        c.executar("q")
    assert len(t.chamadas) == 1


def test_cliente_403_sem_rate_limit_e_erro():
    c, _, _ = cliente([resposta(403, {"message": "Resource not accessible"})])
    with pytest.raises(ErroColeta):
        c.executar("q")


def test_cliente_retry_after_espera_e_nao_gasta_tentativa():
    c, _, esperas = cliente(
        [resposta(403, {}, {"retry-after": "30"}), resposta(429, {}, {"retry-after": "10"}), ok({"x": 1})],
        maxTentativas=1,
    )
    assert c.executar("q")["x"] == 1
    assert esperas == [31.0, 11.0]


def test_cliente_limite_primario_espera_o_reset():
    c, _, esperas = cliente(
        [resposta(403, {}, {"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1100"}), ok({"x": 1})],
        relogio=1000.0,
    )
    assert c.executar("q")["x"] == 1
    assert esperas == [105.0]


def test_cliente_rate_limited_graphql():
    limitado = resposta(200, {"errors": [{"type": "RATE_LIMITED", "message": "limite"}]},
                        {"x-ratelimit-reset": "1060"})
    c, _, esperas = cliente([limitado, ok({"x": 1})], relogio=1000.0)
    assert c.executar("q")["x"] == 1
    assert esperas == [65.0]


def test_cliente_dorme_quando_restam_poucos_pontos():
    # resetAt = 2026-12-12T12:00:00Z; relógio 100s antes.
    reset = 1797076800.0
    c, _, esperas = cliente([ok({"x": 1}, remaining=10, reset="2026-12-12T12:00:00Z")],
                            relogio=reset - 100)
    assert c.executar("q")["x"] == 1
    assert esperas == [105.0]


def test_cliente_erro_graphql_sem_data():
    c, _, _ = cliente([resposta(200, {"errors": [{"message": "Field 'x' doesn't exist"}]})])
    with pytest.raises(ErroColeta, match="doesn't exist"):
        c.executar("q")


PARCIAL = {"data": {"x": None}, "errors": [{"message": "parcial"}]}


def test_cliente_resposta_parcial_e_repetida():
    c, t, esperas = cliente([resposta(200, PARCIAL), ok({"x": 1})])
    assert c.executar("q")["x"] == 1
    assert len(t.chamadas) == 2 and esperas == [2.0]


def test_cliente_resposta_parcial_persistente():
    c, _, _ = cliente([resposta(200, PARCIAL)] * 2, maxTentativas=2)
    with pytest.raises(ErroServidor, match="parcial"):
        c.executar("q")
    c, _, _ = cliente([resposta(200, PARCIAL)] * 2, maxTentativas=2)
    assert c.executar("q", aceitarParcial=True) == {"x": None, "_erros": ["parcial"]}


@pytest.mark.parametrize("erro", [
    {"message": "Something went wrong while executing your query. This may be the result of a timeout"},
    {"type": "TIMEOUT", "message": "x"},
])
def test_cliente_timeout_graphql_e_transitorio(erro):
    c, _, esperas = cliente([resposta(200, {"data": None, "errors": [erro]}), ok({"x": 1})])
    assert c.executar("q")["x"] == 1
    c, _, _ = cliente([resposta(200, {"data": None, "errors": [erro]})] * 2, maxTentativas=2)
    with pytest.raises(ErroServidor):
        c.executar("q")


def test_cliente_resposta_cortada_e_repetida():
    c, _, esperas = cliente([http.client.IncompleteRead(b"{\"da"), ok({"x": 1})])
    assert c.executar("q")["x"] == 1
    assert esperas == [2.0]


@pytest.mark.parametrize("valor, espera", [
    ("Thu, 01 Jan 1970 00:01:40 GMT", 101.0),  # data HTTP: 100s depois do relógio (0)
    ("amanhã", 61.0),                           # ilegível: 60s
])
def test_cliente_retry_after_como_data(valor, espera):
    c, _, esperas = cliente([resposta(429, {}, {"retry-after": valor}), ok({"x": 1})])
    assert c.executar("q")["x"] == 1
    assert esperas == [espera]


# ---------------------------------------------------------------------- #
# Consultas
# ---------------------------------------------------------------------- #
def test_queries_declaram_so_variaveis_usadas():
    q = queryPagina("issues")
    assert "$inicio" in q and "filterBy: { since: $inicio }" in q
    assert "CLOSED_EVENT" in q and "reviews" not in q
    q = queryPagina("pulls")
    assert "$inicio" not in q and "UPDATED_AT" in q
    assert "MERGED_EVENT" in q and "mergedBy" in q and "CLOSED_EVENT" not in q
    q = queryConexao("pulls", "reviews")
    assert "last: $m, before: $before" in q and "$m: Int!" in q and "... on PullRequest" in q
    for q in (queryPagina("issues"), queryPagina("pulls"), queryConexao("issues", "comentarios")):
        assert q.count("{") == q.count("}")
        assert "__typename" in q and "rateLimit" in q


# ---------------------------------------------------------------------- #
# Coletor (cliente falso)
# ---------------------------------------------------------------------- #
def ator(login, tipo="User"):
    return {"login": login, "__typename": tipo}


def conexao(nos, anterior=None):
    return {
        "totalCount": len(nos),
        "pageInfo": {"hasPreviousPage": anterior is not None, "startCursor": anterior},
        "nodes": nos,
    }


def comentario(i, quando, login="ana"):
    return {"id": f"IC_{i}", "createdAt": quando, "author": ator(login)}


def issue(numero, atualizada="2026-03-01T00:00:00Z", comentarios=None, anterior=None):
    return {
        "id": f"I_{numero}", "number": numero, "createdAt": "2026-01-01T00:00:00Z",
        "updatedAt": atualizada, "closedAt": None, "state": "OPEN", "author": ator("bob"),
        "comentarios": conexao(comentarios or [], anterior),
        "fechamentos": conexao([]),
    }


def pr(numero, atualizado):
    return {
        "id": f"PR_{numero}", "number": numero, "createdAt": "2025-06-01T00:00:00Z",
        "updatedAt": atualizado, "closedAt": None, "mergedAt": None, "state": "OPEN",
        "author": ator("bob"), "mergedBy": None,
        "comentarios": conexao([]), "reviews": conexao([]), "merges": conexao([]),
    }


class ClienteFalso:
    """Serve páginas pré-montadas.

    ``paginas[tipo]`` é uma lista de ``(nos, hasNextPage)`` indexada pelo cursor,
    ou uma função ``after -> (nos, hasNextPage)`` (para dados que mudam entre
    chamadas). ``falharEm`` simula erro na n-ésima consulta; ``parcial`` faz toda
    página responder como parcial (só aceita com ``aceitarParcial``).
    """

    def __init__(self, paginas, anteriores=None, falharEm=None, erro=ErroServidor, parcial=False):
        self.paginas = paginas
        self.anteriores = anteriores or {}  # (id, alias, cursor) -> conexão
        self.falharEm = set(falharEm or ())
        self.erro = erro
        self.parcial = parcial
        self.chamadas = []
        self.consultas = 0
        self.custoTotal = 0

    def executar(self, query, variaveis, aceitarParcial=False):
        self.chamadas.append(dict(variaveis, aceitarParcial=aceitarParcial))
        if len(self.chamadas) in self.falharEm:
            raise self.erro("falha simulada")
        if "node(id" in query:
            alias = next(a for a in ("comentarios", "fechamentos", "reviews", "merges")
                         if f"{a}:" in query)
            return {"node": {alias: self.anteriores[(variaveis["id"], alias, variaveis["before"])]}}
        tipo = "issues" if "issues(" in query else "pulls"
        fonte = self.paginas[tipo]
        if callable(fonte):
            nos, temMais = fonte(variaveis["after"])
        else:
            nos, temMais = fonte[int(variaveis["after"] or 0)]
        dados = {"repository": {"lista": {
            "pageInfo": {"hasNextPage": temMais, "endCursor": str(int(variaveis["after"] or 0) + 1)},
            "nodes": nos,
        }}}
        if self.parcial:
            if not aceitarParcial:
                raise ErroServidor("resposta parcial")
            dados["_erros"] = ["Could not resolve node"]
        return dados


def relogioFalso(inicio="2026-12-12T00:00:00Z"):
    """``agora`` que avança 1 hora a cada chamada."""
    atual = [datetime.fromisoformat(inicio.replace("Z", "+00:00"))]

    def agora():
        valor = atual[0].strftime("%Y-%m-%dT%H:%M:%SZ")
        atual[0] += timedelta(hours=1)
        return valor
    return agora


def coletor(cliente, pasta, **kw):
    return Coletor(cliente, pasta, agora=relogioFalso(), **kw)


def test_coleta_issues_paginas_e_conexoes_internas(tmp_path):
    antigos = [comentario(1, "2025-10-01T00:00:00Z"), comentario(2, "2025-12-05T00:00:00Z")]
    meio = [comentario(3, "2026-01-01T00:00:00Z")]
    fim = [comentario(4, "2026-02-01T00:00:00Z")]
    paginas = {"issues": [([issue(1, comentarios=fim, anterior="c2"), None], True), ([issue(2)], False)]}
    anteriores = {
        ("I_1", "comentarios", "c2"): conexao(meio, anterior="c1"),
        ("I_1", "comentarios", "c1"): conexao(antigos, anterior="c0"),  # já cobre o início: para
    }
    c = ClienteFalso(paginas, anteriores)
    coletor(c, tmp_path).coletar(["issues"])

    nos = list(carregarBrutos("issues", tmp_path))
    assert [n["number"] for n in nos] == [1, 2]  # nó None descartado
    assert [x["id"] for x in nos[0]["comentarios"]["nodes"]] == ["IC_1", "IC_2", "IC_3", "IC_4"]
    assert c.chamadas[0]["inicio"] == INICIO and c.chamadas[0]["after"] is None
    assert len(c.chamadas) == 4  # 2 páginas + 2 paginações internas (não busca "c0")
    meta = lerMetaBrutos(tmp_path)
    assert meta["repositorio"] == "scikit-learn/scikit-learn"
    assert meta["total_nos"]["issues"] == 2 and "issues" in meta["concluido_em"]


def test_coleta_pulls_para_no_primeiro_pr_anterior_ao_periodo(tmp_path):
    paginas = {"pulls": [
        ([pr(3, "2026-05-01T00:00:00Z"), pr(2, "2025-12-01T00:00:00Z")], True),
        ([pr(1, "2025-11-30T23:59:59Z"), pr(0, "2025-01-01T00:00:00Z")], True),
        ([pr(-1, "2024-01-01T00:00:00Z")], False),
    ]}
    c = ClienteFalso(paginas)
    coletor(c, tmp_path).coletar(["pulls"])
    assert [n["number"] for n in carregarBrutos("pulls", tmp_path)] == [3, 2]
    # 2 páginas da passada principal (não pede a terceira) + 1 revarredura vazia.
    assert [v["after"] for v in c.chamadas] == [None, "1", None]
    assert "inicio" not in c.chamadas[0]


def test_coleta_retoma_da_ultima_pagina_gravada(tmp_path):
    paginas = {"issues": [([issue(1)], True), ([issue(2)], True), ([issue(3)], False)]}
    c = ClienteFalso(paginas, falharEm={2}, erro=ErroColeta)
    with pytest.raises(ErroColeta):
        coletor(c, tmp_path).coletar(["issues"])
    assert [n["number"] for n in carregarBrutos("issues", tmp_path)] == [1]

    c2 = ClienteFalso(paginas)
    coletor(c2, tmp_path).coletar(["issues"])
    assert [v["after"] for v in c2.chamadas] == ["1", "2"]  # não repete a página 1
    assert [n["number"] for n in carregarBrutos("issues", tmp_path)] == [1, 2, 3]

    c3 = ClienteFalso(paginas)
    coletor(c3, tmp_path).coletar(["issues"])
    assert c3.chamadas == []  # já concluído: nenhuma consulta


def test_coleta_reduz_a_pagina_em_erro_de_servidor(tmp_path):
    c = ClienteFalso({"issues": [([issue(1)], False)]}, falharEm={1, 2})
    coletor(c, tmp_path).coletar(["issues"])
    assert [v["n"] for v in c.chamadas] == [50, 25, 12]


def test_coleta_recusa_cache_de_outra_coleta(tmp_path):
    paginas = {"issues": [([issue(1)], False)]}
    coletor(ClienteFalso(paginas), tmp_path).coletar(["issues"])
    with pytest.raises(ErroColeta, match="outra coleta"):
        coletor(ClienteFalso(paginas), tmp_path, inicio="2026-06-01T00:00:00Z").coletar(["issues"])
    c = ClienteFalso(paginas)
    Coletor(c, tmp_path, inicio="2026-06-01T00:00:00Z").coletar(["issues"], refazer=True)
    assert len(c.chamadas) == 1
    assert lerMetaBrutos(tmp_path)["inicio"] == "2026-06-01T00:00:00Z"


def test_coleta_repositorio_inexistente(tmp_path):
    class SemRepo(ClienteFalso):
        def executar(self, query, variaveis, aceitarParcial=False):
            return {"repository": None}
    with pytest.raises(ErroColeta, match="não encontrado"):
        coletor(SemRepo({}), tmp_path).coletar(["issues"])


def test_main_sem_token_falha_sem_chamar_a_api(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    codigo = main(["--env", str(tmp_path / "nao_existe.env"), "--pasta", str(tmp_path / "b")])
    assert codigo == 1


# ---------------------------------------------------------------------- #
# Correções da revisão
# ---------------------------------------------------------------------- #
def test_revarredura_pega_pr_atualizado_durante_a_coleta(tmp_path):
    # Relógio falso: meta 00:00, fase 0 começa 01:00, páginas 02:00 e 03:00,
    # fase 1 começa 04:00. O PR 7 recebe atividade às 01:30, depois que a
    # passada principal leu a página 1 e antes de ler a página 2: ele pula para
    # o topo, para trás do cursor, e a passada principal não o vê.
    pr7Atualizado = pr(7, "2026-12-12T01:30:00Z")
    chamadas = {"topo": 0}

    def pulls(after):
        if after is None:
            chamadas["topo"] += 1
            if chamadas["topo"] == 1:
                return [pr(10, "2026-11-01T00:00:00Z"), pr(9, "2026-10-01T00:00:00Z")], True
            return [pr7Atualizado, pr(10, "2026-11-01T00:00:00Z")], True
        return [pr(8, "2025-11-01T00:00:00Z")], True  # já antes do período: fim

    c = ClienteFalso({"pulls": pulls})
    coletor(c, tmp_path).coletar(["pulls"])
    numeros = [n["number"] for n in carregarBrutos("pulls", tmp_path)]
    assert numeros == [10, 9, 7]
    # fase 0 (2 páginas) + fase 1 (acha o PR 7) + fase 2 (nada novo: para).
    assert [v["after"] for v in c.chamadas] == [None, "1", None, None]
    meta = lerMetaBrutos(tmp_path)
    assert meta["total_nos"]["pulls"] == 3 and meta["paginas"]["pulls"] == 4


def test_revarredura_retomada_e_meta_concluida(tmp_path):
    paginas = {"pulls": [([pr(3, "2026-05-01T00:00:00Z")], False)]}
    # Falha na revarredura (2ª consulta): a fase 0 fica gravada.
    with pytest.raises(ErroColeta):
        coletor(ClienteFalso(paginas, falharEm={2}, erro=ErroColeta), tmp_path).coletar(["pulls"])
    assert "pulls" not in lerMetaBrutos(tmp_path)["concluido_em"]
    c = ClienteFalso(paginas)
    coletor(c, tmp_path).coletar(["pulls"])
    assert [v["after"] for v in c.chamadas] == [None]  # só a revarredura
    assert "pulls" in lerMetaBrutos(tmp_path)["concluido_em"]

    # Parou entre gravar a última página e atualizar o meta: a nova rodada só
    # completa o meta, sem consultar a API.
    meta = lerMetaBrutos(tmp_path)
    del meta["concluido_em"]["pulls"]
    (tmp_path / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    c = ClienteFalso(paginas)
    coletor(c, tmp_path).coletar(["pulls"])
    assert c.chamadas == []
    assert "pulls" in lerMetaBrutos(tmp_path)["concluido_em"]


def test_pagina_parcial_persistente_e_gravada_com_erros(tmp_path):
    c = ClienteFalso({"issues": [([issue(1)], False)]}, parcial=True)
    coletor(c, tmp_path).coletar(["issues"])
    assert [v["n"] for v in c.chamadas] == [50, 25, 12, 6, 3, 1]
    assert [v["aceitarParcial"] for v in c.chamadas] == [False] * 5 + [True]
    pagina = json.loads((tmp_path / "issues" / "pagina_00001.json").read_text(encoding="utf-8"))
    assert pagina["erros"] == ["issues página: Could not resolve node"]
    assert lerMetaBrutos(tmp_path)["paginas_com_erros"]["issues"] == [1]


def test_conexao_interna_reduz_a_pagina_em_erro_de_servidor(tmp_path):
    paginas = {"issues": [([issue(1, comentarios=[comentario(2, "2026-02-01T00:00:00Z")],
                                   anterior="c1")], False)]}
    anteriores = {("I_1", "comentarios", "c1"): conexao([comentario(1, "2025-01-01T00:00:00Z")])}
    c = ClienteFalso(paginas, anteriores, falharEm={2, 3})
    coletor(c, tmp_path).coletar(["issues"])
    assert [v.get("m") for v in c.chamadas[1:]] == [100, 50, 25]
    no = next(carregarBrutos("issues", tmp_path))
    assert [x["id"] for x in no["comentarios"]["nodes"]] == ["IC_1", "IC_2"]


def test_conexao_interna_ausente_vira_erro_na_pagina(tmp_path):
    no = issue(1)
    del no["fechamentos"]
    coletor(ClienteFalso({"issues": [([no], False)]}), tmp_path).coletar(["issues"])
    assert lerMetaBrutos(tmp_path)["paginas_com_erros"]["issues"] == [1]


def test_refazer_so_apaga_os_tipos_pedidos(tmp_path):
    paginas = {"issues": [([issue(1)], False)], "pulls": [([pr(1, "2026-05-01T00:00:00Z")], False)]}
    coletor(ClienteFalso(paginas), tmp_path).coletar()
    c = ClienteFalso(paginas)
    coletor(c, tmp_path).coletar(["issues"], refazer=True)
    assert len(c.chamadas) == 1
    assert len(list(carregarBrutos("pulls", tmp_path))) == 1  # PRs intactos
    meta = lerMetaBrutos(tmp_path)
    assert set(meta["concluido_em"]) == {"issues", "pulls"}

    # Outro período só para issues deixaria os PRs de um período diferente: recusa.
    with pytest.raises(ErroColeta, match="sem --tipos"):
        coletor(ClienteFalso(paginas), tmp_path, inicio="2026-06-01T00:00:00Z").coletar(
            ["issues"], refazer=True)
    assert len(list(carregarBrutos("pulls", tmp_path))) == 1
    assert len(list(carregarBrutos("issues", tmp_path))) == 1  # recusa não apaga nada


def test_revarredura_ignora_pr_inalterado_na_folga_do_relogio(tmp_path):
    # Fase 0 começa 01:00; o PR 5 foi atualizado às 00:55, dentro da folga de
    # 10 min: a revarredura o vê de novo, mas inalterado, e estabiliza.
    paginas = {"pulls": [([pr(5, "2026-12-12T00:55:00Z"), pr(4, "2026-05-01T00:00:00Z")], False)]}
    c = ClienteFalso(paginas)
    coletor(c, tmp_path).coletar(["pulls"])
    assert [v["after"] for v in c.chamadas] == [None, None]  # fase 0 + 1 revarredura
    assert [n["number"] for n in carregarBrutos("pulls", tmp_path)] == [5, 4]


def test_revarreduras_limitadas_por_execucao(tmp_path, monkeypatch):
    import coleta.coletor as mod
    monkeypatch.setattr(mod, "MAX_REVARREDURAS", 2)
    # A cada consulta o PR 1 tem um updatedAt novo (repositório muito ativo).
    contador = {"n": 0}

    def pulls(after):
        contador["n"] += 1
        return [pr(1, f"2026-12-13T{contador['n']:02d}:00:00Z")], False

    c = ClienteFalso({"pulls": pulls})
    coletor(c, tmp_path).coletar(["pulls"])
    assert len(c.chamadas) == 3  # fase 0 + 2 revarreduras, e para
    c = ClienteFalso({"pulls": pulls})
    coletor(c, tmp_path).coletar(["pulls"])
    assert len(c.chamadas) == 2  # nova execução: mais 2 revarreduras


# ---------------------------------------------------------------------- #
# Correções da segunda revisão
# ---------------------------------------------------------------------- #
def test_cliente_parcial_com_erro_permanente_aceita_na_hora():
    corpo = {"data": {"x": None}, "errors": [{"type": "NOT_FOUND", "message": "sumiu"}]}
    c, t, esperas = cliente([resposta(200, corpo)])
    assert c.executar("q") == {"x": None, "_erros": ["sumiu"]}
    assert len(t.chamadas) == 1 and esperas == []


def test_pagina_volta_a_crescer_depois_de_reduzir(tmp_path):
    paginas = {"issues": [([issue(1)], True), ([issue(2)], True), ([issue(3)], False)]}
    c = ClienteFalso(paginas, falharEm={1, 2})
    coletor(c, tmp_path).coletar(["issues"])
    assert [v["n"] for v in c.chamadas] == [50, 25, 12, 24, 48]


def test_reviews_sao_lidos_inteiros(tmp_path):
    # O review R1 foi criado antes do período, mas enviado dentro dele: não
    # pode parar só porque o R2 (o mais antigo carregado) é anterior ao início.
    r1 = {"id": "R1", "state": "APPROVED", "createdAt": "2025-11-10T00:00:00Z",
          "submittedAt": "2025-12-05T00:00:00Z", "author": ator("ana")}
    r2 = {"id": "R2", "state": "COMMENTED", "createdAt": "2025-11-20T00:00:00Z",
          "submittedAt": "2025-11-20T00:00:00Z", "author": ator("ana")}
    p = pr(1, "2026-05-01T00:00:00Z")
    p["reviews"] = conexao([r2], anterior="c1")
    c = ClienteFalso({"pulls": [([p], False)]}, {("PR_1", "reviews", "c1"): conexao([r1])})
    coletor(c, tmp_path).coletar(["pulls"])
    no = next(carregarBrutos("pulls", tmp_path))
    assert [r["id"] for r in no["reviews"]["nodes"]] == ["R1", "R2"]


def test_conexao_parcial_marca_incompleta(tmp_path):
    paginas = {"issues": [([issue(1, comentarios=[comentario(2, "2026-02-01T00:00:00Z")],
                                   anterior="c1")], False)]}

    class Parcial(ClienteFalso):
        def executar(self, query, variaveis, aceitarParcial=False):
            dados = super().executar(query, variaveis, aceitarParcial)
            if "node(id" in query:
                dados["_erros"] = ["algo faltou"]
            return dados
    anteriores = {("I_1", "comentarios", "c1"): conexao([comentario(1, "2025-01-01T00:00:00Z")])}
    coletor(Parcial(paginas, anteriores), tmp_path).coletar(["issues"])
    no = next(carregarBrutos("issues", tmp_path))
    assert no["comentarios"]["incompleta"] is True
    assert lerMetaBrutos(tmp_path)["paginas_com_erros"]["issues"] == [1]


def test_conexao_sem_cursor_nao_entra_em_laco(tmp_path):
    no = issue(1, comentarios=[comentario(1, "2026-02-01T00:00:00Z")])
    no["comentarios"]["pageInfo"] = {"hasPreviousPage": True, "startCursor": None}
    c = ClienteFalso({"issues": [([no], False)]})
    coletor(c, tmp_path).coletar(["issues"])
    assert len(c.chamadas) == 1
    assert next(carregarBrutos("issues", tmp_path))["comentarios"]["incompleta"] is True


def test_conexao_com_cursor_que_nao_avanca_para(tmp_path):
    paginas = {"issues": [([issue(1, comentarios=[comentario(2, "2026-02-01T00:00:00Z")],
                                   anterior="c1")], False)]}
    anteriores = {("I_1", "comentarios", "c1"): conexao([comentario(1, "2026-01-15T00:00:00Z")],
                                                        anterior="c1")}
    c = ClienteFalso(paginas, anteriores)
    coletor(c, tmp_path).coletar(["issues"])
    assert len(c.chamadas) == 2
    assert next(carregarBrutos("issues", tmp_path))["comentarios"]["incompleta"] is True


def test_paginas_sem_meta_sao_recusadas(tmp_path):
    paginas = {"issues": [([issue(1)], False)]}
    coletor(ClienteFalso(paginas), tmp_path).coletar(["issues"])
    (tmp_path / "meta.json").unlink()
    with pytest.raises(ErroColeta, match="meta.json"):
        coletor(ClienteFalso(paginas), tmp_path, repositorio="outro/repo").coletar(["issues"])
    c = ClienteFalso(paginas)
    coletor(c, tmp_path, repositorio="outro/repo").coletar(["issues"], refazer=True)
    assert len(c.chamadas) == 1
    assert lerMetaBrutos(tmp_path)["repositorio"] == "outro/repo"


def test_refazer_limpa_o_cache_de_vistos(tmp_path):
    paginas = {"pulls": [([pr(5, "2026-12-12T00:55:00Z")], False)]}
    col = coletor(ClienteFalso(paginas), tmp_path)
    col.coletar(["pulls"])
    assert "pulls" in col._cacheVistos
    col.cliente = ClienteFalso(paginas)
    col.coletar(["pulls"], refazer=True)
    assert [n["number"] for n in carregarBrutos("pulls", tmp_path)] == [5]


def test_repositorio_nulo_com_erros_mostra_os_erros(tmp_path):
    class Nulo(ClienteFalso):
        def executar(self, query, variaveis, aceitarParcial=False):
            return {"repository": None, "_erros": ["limite de recursos"]}
    with pytest.raises(ErroColeta, match="limite de recursos"):
        coletor(Nulo({}), tmp_path).coletar(["issues"])


def test_retomada_interrompida_desmarca_a_conclusao(tmp_path, monkeypatch):
    import coleta.coletor as mod
    monkeypatch.setattr(mod, "MAX_REVARREDURAS", 1)
    contador = {"n": 0}

    def pulls(after):
        contador["n"] += 1
        return [pr(1, f"2026-12-13T{contador['n']:02d}:00:00Z")], False

    coletor(ClienteFalso({"pulls": pulls}), tmp_path).coletar(["pulls"])
    assert "pulls" in lerMetaBrutos(tmp_path)["concluido_em"]
    # Nova execução faz mais revarreduras e para no meio.
    with pytest.raises(ErroColeta):
        c = ClienteFalso({"pulls": pulls}, falharEm={1}, erro=ErroColeta)
        coletor(c, tmp_path).coletar(["pulls"])
    assert "pulls" not in lerMetaBrutos(tmp_path)["concluido_em"]


def test_corrige_contagem_de_paginas_desatualizada(tmp_path):
    paginas = {"issues": [([issue(1)], True), ([issue(2)], False)]}
    coletor(ClienteFalso(paginas), tmp_path).coletar(["issues"])
    meta = lerMetaBrutos(tmp_path)
    meta["paginas"]["issues"] = 1
    (tmp_path / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    c = ClienteFalso(paginas)
    coletor(c, tmp_path).coletar(["issues"])
    assert c.chamadas == []
    assert lerMetaBrutos(tmp_path)["paginas"]["issues"] == 2
