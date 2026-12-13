"""Coletor de dados do GitHub via GraphQL, com cache local (issue #7).

Baixa as issues e os PRs do repositório-alvo com tudo o que a modelagem precisa
(comentários, fechamentos de issue, reviews e merges) e grava as respostas
**brutas** em ``dados/brutos/``. A normalização em ``Interacao`` (filtros de bot,
ghost, self-interação, período e dedup) é feita depois, a partir desse cache,
sem nova chamada à API.

Estrutura do cache::

    dados/brutos/
    ├── meta.json              # repositório, período, quando cada parte terminou
    ├── issues/pagina_00001.json, pagina_00002.json, ...
    └── pulls/pagina_00001.json, ...

Cada página guarda os nós já com as conexões internas completas. Se a coleta
parar no meio (rate limit, erro de rede, Ctrl+C), rodar de novo continua da
última página gravada.

Uso::

    python -m coleta.coletor            # coleta tudo (ou continua de onde parou)
    python -m coleta.coletor --help

Decisões:

- **Issues:** ``repository.issues`` não devolve PRs, então o ``closed`` de um PR
  mesclado nunca vira fechamento de issue. ``filterBy.since`` pega as issues
  *atualizadas* desde o início do período: uma issue antiga com atividade no
  período também entra. Ordem por criação (estável durante a coleta).
- **PRs:** ``pullRequests`` não tem ``since``; ordena por ``UPDATED_AT`` desc. e
  para no primeiro PR atualizado antes do início do período. Essa ordem muda
  durante a coleta: um PR ainda não lido que recebe atividade pula para o topo,
  para trás do cursor. Por isso, terminada a passada principal (fase 0), o
  coletor faz **revarreduras** (fases 1, 2, ...) do topo até os PRs atualizados
  antes do começo da fase anterior (menos uma folga de relógio), até uma
  revarredura não achar nenhum PR novo ou com ``updatedAt`` diferente do
  cache (no máximo ``MAX_REVARREDURAS`` por execução; rodar de novo continua).
  Um PR pode então aparecer em mais de uma página: quem consome fica com a
  versão mais recente (a última) de cada ``id``.
- **Conexões internas** (comentários, fechamentos, reviews, merges) são lidas
  de trás para frente (``last``/``before``) e param quando o item mais antigo
  já é anterior ao início do período: issues antigas com centenas de
  comentários não custam uma página por comentário velho. Por isso o cache
  pode não ter os itens anteriores ao período, que a normalização descartaria.
  Exceção: **reviews** são lidos inteiros. Eles vêm em ordem de ``createdAt``,
  mas o que conta é ``submittedAt``, e um review iniciado (pendente) antes do
  período pode ser enviado dentro dele, atrás de reviews mais novos.
- **Comentários inline de review** não aparecem em ``comments`` (são
  ``PullRequestReviewComment``), então não há contagem dupla com os reviews.
- **Dados ausentes:** conta excluída vem como ``author: null`` e é mantida assim
  no bruto; nós ``null`` em listas são descartados. O filtro é da normalização.
- **Respostas parciais** (``errors`` junto com ``data``): erros permanentes
  (``NOT_FOUND``, ``FORBIDDEN``) são aceitos na hora; os demais são repetidos
  como erro transitório, reduzindo a página (que volta a crescer depois de uma
  página bem-sucedida). Se persistirem mesmo com 1 item por página, ou se forem
  permanentes, a página é gravada com a lista ``erros`` preenchida (e a conexão
  interna afetada com ``"incompleta": true``), o problema vai para ``meta.json``
  (``paginas_com_erros``) e para o log: nada some em silêncio.
"""

from __future__ import annotations

import argparse
import http.client
import json
import logging
import os
import re
import shutil
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Callable, Dict, Iterator, List, Optional, Sequence, Tuple

from coleta.modelo import PERIODO

REPOSITORIO = "scikit-learn/scikit-learn"
INICIO, FIM = PERIODO  # INICIO <= timestamp < FIM (FIM exclusivo)

URL_GRAPHQL = "https://api.github.com/graphql"
PASTA_BRUTOS = Path("dados") / "brutos"
TIPOS_ARTEFATO = ("issues", "pulls")
TAMANHO_PAGINA = {"issues": 50, "pulls": 25}
MAX_REVARREDURAS = 5
# Folga contra diferença entre o relógio local e o do GitHub nas revarreduras.
FOLGA_RELOGIO = timedelta(minutes=10)

log = logging.getLogger("coleta")


# ---------------------------------------------------------------------- #
# Erros
# ---------------------------------------------------------------------- #
class ErroColeta(Exception):
    """Falha da coleta que não adianta repetir automaticamente."""


class ErroAutenticacao(ErroColeta):
    """Token ausente ou recusado pela API."""


class ErroServidor(ErroColeta):
    """Falha transitória (rede, HTTP 5xx, timeout, resposta parcial) que
    persistiu após as tentativas."""


class _Transitorio(Exception):
    """Uso interno: resposta 200 que deve ser repetida (``dados`` se parcial)."""

    def __init__(self, motivo: str, dados: Optional[dict] = None, mensagens: Sequence[str] = ()):
        super().__init__(motivo)
        self.dados = dados
        self.mensagens = list(mensagens)


# ---------------------------------------------------------------------- #
# Token
# ---------------------------------------------------------------------- #
def lerToken(caminhoEnv: str = ".env", ambiente: Optional[Dict[str, str]] = None) -> str:
    """Devolve o ``GITHUB_TOKEN`` da variável de ambiente ou do arquivo ``.env``.

    A variável de ambiente tem precedência. O ``.env`` aceita linhas
    ``CHAVE=valor``, ``export CHAVE=valor``, comentários com ``#`` e aspas.
    """
    ambiente = os.environ if ambiente is None else ambiente
    token = ambiente.get("GITHUB_TOKEN", "").strip()
    caminho = Path(caminhoEnv)
    if not token and caminho.is_file():
        for linha in caminho.read_text(encoding="utf-8-sig").splitlines():
            linha = linha.strip()
            if not linha or linha.startswith("#"):
                continue
            if linha.startswith("export "):
                linha = linha[len("export "):].lstrip()
            chave, sep, valor = linha.partition("=")
            if sep and chave.strip() == "GITHUB_TOKEN":
                token = _valorEnv(valor)
    if not token:
        raise ErroAutenticacao(
            f"GITHUB_TOKEN não encontrado (nem no ambiente, nem em {caminhoEnv}). "
            "Copie .env.exemplo para .env e preencha o token."
        )
    return token


def _valorEnv(valor: str) -> str:
    """Valor de uma linha do ``.env``: entre aspas, ou até um ``#`` precedido de espaço."""
    valor = valor.strip()
    if valor[:1] in ("'", '"'):
        fecha = valor.find(valor[0], 1)
        return (valor[1:fecha] if fecha > 0 else valor[1:]).strip()
    return re.split(r"\s#", valor, maxsplit=1)[0].strip()


# ---------------------------------------------------------------------- #
# Cliente GraphQL
# ---------------------------------------------------------------------- #
Resposta = Tuple[int, Dict[str, str], bytes]
Transporte = Callable[[str, bytes, Dict[str, str]], Resposta]


def transporteUrllib(url: str, corpo: bytes, cabecalhos: Dict[str, str]) -> Resposta:
    """POST HTTP com a biblioteca padrão. Erros HTTP viram resposta normal."""
    req = urllib.request.Request(url, data=corpo, headers=cabecalhos, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
    except urllib.error.HTTPError as e:
        cab = {k.lower(): v for k, v in e.headers.items()} if e.headers else {}
        return e.code, cab, e.read()


def _instante(iso: str) -> float:
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp()


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _agoraIso() -> str:
    return _iso(datetime.now(timezone.utc))


_TIPOS_ERRO_TRANSITORIO = {"TIMEOUT", "INTERNAL", "SERVICE_UNAVAILABLE"}
_MENSAGENS_ERRO_TRANSITORIO = ("timeout", "timed out", "something went wrong")
# Erros de resposta parcial que não mudam ao repetir: aceitos na hora.
_TIPOS_ERRO_PERMANENTE = {"NOT_FOUND", "FORBIDDEN"}


def _saoErrosPermanentes(erros: list) -> bool:
    """Erros de uma resposta parcial que repetir não resolve (todos de tipo conhecido)."""
    return bool(erros) and all(
        str(e.get("type", "")).upper() in _TIPOS_ERRO_PERMANENTE for e in erros
    )


def _ehErroTransitorio(erros: list) -> bool:
    """Erros GraphQL sem ``data`` que valem nova tentativa (consulta pesada demais)."""
    for e in erros:
        if str(e.get("type", "")).upper() in _TIPOS_ERRO_TRANSITORIO:
            return True
        if any(m in str(e.get("message", "")).lower() for m in _MENSAGENS_ERRO_TRANSITORIO):
            return True
    return False


class ClienteGraphQL:
    """Executa consultas tratando rate limit, erros transitórios e erros GraphQL.

    - HTTP 401 → ``ErroAutenticacao`` (sem nova tentativa).
    - Limite primário/secundário (403/429, ``RATE_LIMITED``) → espera o reset
      ou o ``Retry-After`` e repete, sem gastar tentativa.
    - Rede (inclusive resposta cortada), HTTP 5xx, timeout GraphQL (HTTP 200
      com ``errors`` e sem ``data``) e resposta parcial (``errors`` com
      ``data``) → repete com espera exponencial; esgotadas as tentativas,
      ``ErroServidor``. Com ``aceitarParcial=True``, uma resposta parcial que
      persistiu é devolvida com a chave ``_erros`` (lista de mensagens).
    - Resposta parcial só com erros permanentes (``NOT_FOUND``, ``FORBIDDEN``)
      → devolvida na hora com ``_erros``, sem nova tentativa.
    - Outros ``errors`` sem ``data`` (consulta inválida etc.) → ``ErroColeta``.
    - Depois de cada resposta, se ``rateLimit.remaining`` ficar abaixo da
      margem, dorme até ``rateLimit.resetAt`` antes de devolver.
    """

    def __init__(
        self,
        token: str,
        transporte: Optional[Transporte] = None,
        dormir: Callable[[float], None] = time.sleep,
        relogio: Callable[[], float] = time.time,
        maxTentativas: int = 5,
        margemRateLimit: int = 100,
        esperaInicial: float = 2.0,
    ) -> None:
        self._cabecalhos = {
            "Authorization": f"bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "trabalho-grafos-coletor",
        }
        self._transporte = transporte or transporteUrllib
        self._dormir = dormir
        self._relogio = relogio
        self.maxTentativas = maxTentativas
        self.margemRateLimit = margemRateLimit
        self.esperaInicial = esperaInicial
        self.consultas = 0
        self.custoTotal = 0

    def executar(
        self, query: str, variaveis: Optional[dict] = None, aceitarParcial: bool = False,
    ) -> dict:
        corpo = json.dumps({"query": query, "variables": variaveis or {}}).encode()
        falhas = 0
        espera = self.esperaInicial
        parcial: Optional[_Transitorio] = None
        while True:
            try:
                status, cab, bruto = self._transporte(URL_GRAPHQL, corpo, self._cabecalhos)
            # OSError: URLError, timeout, conexão recusada/resetada.
            # HTTPException: resposta cortada no meio (IncompleteRead) etc.
            except (OSError, http.client.HTTPException) as e:
                motivo = f"falha de rede: {e!r}"
            else:
                if status == 401:
                    raise ErroAutenticacao("token recusado pela API do GitHub (HTTP 401)")
                if status in (403, 429):
                    if self._esperarLimiteHttp(cab, bruto):
                        continue
                    raise ErroColeta(f"HTTP {status}: {bruto[:300]!r}")
                if status >= 500:
                    motivo = f"HTTP {status}"
                elif status != 200:
                    raise ErroColeta(f"HTTP {status}: {bruto[:300]!r}")
                else:
                    try:
                        resposta = json.loads(bruto)
                    except ValueError:
                        motivo = "resposta não é JSON"
                    else:
                        try:
                            dados = self._tratarResposta(resposta, cab)
                        except _Transitorio as t:
                            motivo = str(t)
                            if t.dados is not None:
                                parcial = t
                        else:
                            if dados is not None:
                                return dados
                            continue  # esperou o rate limit; repete
            falhas += 1
            if falhas >= self.maxTentativas:
                if aceitarParcial and parcial is not None:
                    log.warning("aceitando resposta parcial após %d tentativas: %s",
                                falhas, "; ".join(parcial.mensagens))
                    return dict(parcial.dados, _erros=parcial.mensagens)
                raise ErroServidor(f"{motivo} (após {falhas} tentativas)")
            log.warning("%s; nova tentativa em %.0fs (%d/%d)", motivo, espera, falhas, self.maxTentativas)
            self._dormir(espera)
            espera *= 2

    def _tratarResposta(self, resposta: dict, cab: Dict[str, str]) -> Optional[dict]:
        erros = resposta.get("errors") or []
        if any(e.get("type") == "RATE_LIMITED" for e in erros):
            self._dormirAteReset(cab.get("x-ratelimit-reset"), "limite de pontos GraphQL")
            return None
        dados = resposta.get("data")
        mensagens = [str(e.get("message")) for e in erros]
        texto = "; ".join(mensagens)
        if dados is None:
            if _ehErroTransitorio(erros):
                raise _Transitorio(f"erro GraphQL transitório: {texto}")
            raise ErroColeta(f"erro GraphQL: {texto or 'resposta sem data'}")
        self.consultas += 1
        rl = dados.get("rateLimit")
        if rl:
            self.custoTotal += rl.get("cost") or 0
            if rl.get("remaining") is not None and rl["remaining"] < self.margemRateLimit:
                self._dormirAte(_instante(rl["resetAt"]), f"restam {rl['remaining']} pontos")
        if erros:
            if _saoErrosPermanentes(erros):
                log.warning("resposta parcial com erro permanente, aceita: %s", texto)
                return dict(dados, _erros=mensagens)
            raise _Transitorio(f"resposta parcial: {texto}", dados, mensagens)
        return dados

    def _esperarLimiteHttp(self, cab: Dict[str, str], bruto: bytes) -> bool:
        """Espera se a resposta 403/429 é de rate limit. Devolve se esperou."""
        if "retry-after" in cab:
            segundos = self._segundosRetryAfter(cab["retry-after"]) + 1
            log.warning("limite secundário; aguardando %.0fs", segundos)
            self._dormir(segundos)
            return True
        if cab.get("x-ratelimit-remaining") == "0":
            self._dormirAteReset(cab.get("x-ratelimit-reset"), "limite primário esgotado")
            return True
        if b"rate limit" in bruto.lower():
            log.warning("limite secundário sem Retry-After; aguardando 60s")
            self._dormir(60)
            return True
        return False

    def _segundosRetryAfter(self, valor: str) -> float:
        """``Retry-After`` em segundos ou como data HTTP; ilegível → 60s."""
        try:
            return max(0.0, float(valor))
        except ValueError:
            pass
        try:
            return max(0.0, parsedate_to_datetime(valor).timestamp() - self._relogio())
        except (TypeError, ValueError, IndexError):
            return 60.0

    def _dormirAteReset(self, reset: Optional[str], motivo: str) -> None:
        if reset:
            self._dormirAte(float(reset), motivo)
        else:
            log.warning("%s; aguardando 60s", motivo)
            self._dormir(60)

    def _dormirAte(self, instante: float, motivo: str) -> None:
        segundos = max(0.0, instante - self._relogio()) + 5
        log.warning("%s; aguardando o reset (%.0fs)", motivo, segundos)
        self._dormir(segundos)


# ---------------------------------------------------------------------- #
# Consultas
# ---------------------------------------------------------------------- #
FRAGMENTO_ATOR = "fragment Ator on Actor { login __typename }"
RATE_LIMIT = "rateLimit { cost remaining resetAt }"

# alias -> (campo, argumentos fixos, seleção de cada nó, itens por página)
CONEXOES = {
    "comentarios": ("comments", "", "id createdAt author { ...Ator }", 100),
    "fechamentos": (
        "timelineItems", "itemTypes: [CLOSED_EVENT]",
        "... on ClosedEvent { id createdAt actor { ...Ator } }", 100,
    ),
    "reviews": (
        "reviews", "", "id state createdAt submittedAt author { ...Ator }", 100,
    ),
    "merges": (
        "timelineItems", "itemTypes: [MERGED_EVENT]",
        "... on MergedEvent { id createdAt actor { ...Ator } }", 10,
    ),
}
CONEXOES_POR_TIPO = {
    "issues": ("comentarios", "fechamentos"),
    "pulls": ("comentarios", "reviews", "merges"),
}
TIPO_NO = {"issues": "Issue", "pulls": "PullRequest"}
CAMPOS_ARTEFATO = {
    "issues": "id number createdAt updatedAt closedAt state author { ...Ator }",
    "pulls": (
        "id number createdAt updatedAt closedAt mergedAt state "
        "author { ...Ator } mergedBy { ...Ator }"
    ),
}


def _conexao(alias: str, paginar: bool = False) -> str:
    campo, fixos, selecao, n = CONEXOES[alias]
    tamanho = "last: $m, before: $before" if paginar else f"last: {n}"
    args = [a for a in (fixos, tamanho) if a]
    return (
        f"{alias}: {campo}({', '.join(args)}) {{ totalCount "
        f"pageInfo {{ hasPreviousPage startCursor }} nodes {{ {selecao} }} }}"
    )


def queryPagina(tipo: str) -> str:
    """Consulta de uma página de issues ou PRs, com as conexões internas."""
    internas = " ".join(_conexao(a) for a in CONEXOES_POR_TIPO[tipo])
    if tipo == "issues":
        params = "$owner: String!, $name: String!, $n: Int!, $after: String, $inicio: DateTime!"
        lista = (
            "issues(first: $n, after: $after, filterBy: { since: $inicio }, "
            "orderBy: { field: CREATED_AT, direction: ASC })"
        )
    else:
        params = "$owner: String!, $name: String!, $n: Int!, $after: String"
        lista = (
            "pullRequests(first: $n, after: $after, "
            "orderBy: { field: UPDATED_AT, direction: DESC })"
        )
    return (
        f"query({params}) {{ {RATE_LIMIT} repository(owner: $owner, name: $name) {{ "
        f"lista: {lista} {{ pageInfo {{ hasNextPage endCursor }} "
        f"nodes {{ {CAMPOS_ARTEFATO[tipo]} {internas} }} }} }} }} {FRAGMENTO_ATOR}"
    )


def queryConexao(tipo: str, alias: str) -> str:
    """Consulta das páginas anteriores de uma conexão interna de um nó
    (``$m`` itens antes do cursor ``$before``)."""
    return (
        f"query($id: ID!, $before: String, $m: Int!) {{ {RATE_LIMIT} node(id: $id) {{ "
        f"... on {TIPO_NO[tipo]} {{ {_conexao(alias, paginar=True)} }} }} }} {FRAGMENTO_ATOR}"
    )


# ---------------------------------------------------------------------- #
# Cache
# ---------------------------------------------------------------------- #
def _lerJson(caminho: Path) -> dict:
    with open(caminho, encoding="utf-8") as f:
        return json.load(f)


def _gravarJson(caminho: Path, dados: dict) -> None:
    """Grava de forma atômica: um arquivo nunca fica pela metade."""
    temporario = caminho.with_suffix(caminho.suffix + ".tmp")
    with open(temporario, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
    os.replace(temporario, caminho)


def _paginas(pasta: Path, tipo: str) -> List[Path]:
    return sorted((Path(pasta) / tipo).glob("pagina_*.json"))


def carregarBrutos(tipo: str, pasta: Path = PASTA_BRUTOS) -> Iterator[dict]:
    """Percorre os nós (issues ou PRs) gravados no cache, página a página.

    Na coleta de PRs, um PR atualizado durante a coleta aparece de novo numa
    revarredura (página posterior, mais recente): quem consome deduplica pelo
    ``id`` ficando com a **última** ocorrência.
    """
    if tipo not in TIPOS_ARTEFATO:
        raise ValueError(f"tipo deve ser um de {TIPOS_ARTEFATO}, recebeu {tipo!r}")
    for caminho in _paginas(pasta, tipo):
        yield from _lerJson(caminho)["nos"]


def lerMetaBrutos(pasta: Path = PASTA_BRUTOS) -> dict:
    """Metadados da coleta bruta (repositório, período, partes concluídas)."""
    return _lerJson(Path(pasta) / "meta.json")


# ---------------------------------------------------------------------- #
# Coletor
# ---------------------------------------------------------------------- #
class Coletor:
    """Percorre issues e PRs e grava cada página completa no cache.

    Cada página gravada registra a ``fase`` (0 = passada principal; 1, 2, ... =
    revarreduras de PRs) e quando a fase começou, para que a retomada saiba
    exatamente onde continuar.
    """

    def __init__(
        self,
        cliente: ClienteGraphQL,
        pasta: Path = PASTA_BRUTOS,
        repositorio: str = REPOSITORIO,
        inicio: str = INICIO,
        fim: str = FIM,
        tamanhoPagina: Optional[Dict[str, int]] = None,
        agora: Callable[[], str] = _agoraIso,
    ) -> None:
        dono, sep, nome = repositorio.partition("/")
        if not (sep and dono and nome):
            raise ValueError(f"repositório deve ser 'dono/nome', recebeu {repositorio!r}")
        self.cliente = cliente
        self.pasta = Path(pasta)
        self.repositorio = repositorio
        self.dono, self.nome = dono, nome
        self.inicio = inicio
        self.fim = fim
        self.tamanhoPagina = dict(TAMANHO_PAGINA, **(tamanhoPagina or {}))
        self.agora = agora
        self._cacheVistos: Dict[str, Dict[str, Optional[str]]] = {}

    # -- API pública ----------------------------------------------------- #
    def coletar(self, tipos: Sequence[str] = TIPOS_ARTEFATO, refazer: bool = False) -> None:
        tipos = list(dict.fromkeys(tipos))
        for tipo in tipos:
            if tipo not in TIPOS_ARTEFATO:
                raise ValueError(f"tipo deve ser um de {TIPOS_ARTEFATO}, recebeu {tipo!r}")
        self._prepararPasta(tipos, refazer)
        for tipo in tipos:
            self._coletarTipo(tipo)

    # -- cache ------------------------------------------------------------ #
    def _prepararPasta(self, tipos: Sequence[str], refazer: bool) -> None:
        """Valida o cache existente; com ``refazer``, apaga só os ``tipos`` pedidos."""
        caminhoMeta = self.pasta / "meta.json"
        meta = _lerJson(caminhoMeta) if caminhoMeta.exists() else None
        if meta is None:
            # Páginas sem meta.json: não dá para saber de que coleta são.
            orfaos = [t for t in TIPOS_ARTEFATO if _paginas(self.pasta, t)]
            outros = [t for t in orfaos if t not in tipos]
            if orfaos and (not refazer or outros):
                dica = (
                    f"use --refazer sem --tipos (há páginas de {', '.join(outros)})"
                    if refazer else "use --refazer para apagá-lo"
                )
                raise ErroColeta(
                    f"{self.pasta} tem páginas de {', '.join(orfaos)} mas não tem meta.json: "
                    f"não dá para saber de que coleta são; {dica} ou --pasta para outra pasta"
                )
        elif (meta.get("repositorio"), meta.get("inicio"), meta.get("fim")) != (
            self.repositorio, self.inicio, self.fim,
        ):
            outros = [t for t in TIPOS_ARTEFATO if t not in tipos and _paginas(self.pasta, t)]
            if not refazer or outros:
                dica = (
                    f"use --refazer sem --tipos (o cache de {', '.join(outros)} também é dela)"
                    if refazer else "use --refazer para apagá-lo"
                )
                raise ErroColeta(
                    f"o cache em {self.pasta} é de outra coleta "
                    f"({meta.get('repositorio')}, {meta.get('inicio')} a {meta.get('fim')}); "
                    f"{dica} ou --pasta para outra pasta"
                )
            meta = None

        # Só apaga depois de validar: uma recusa acima não perde nada.
        if refazer:
            for tipo in tipos:
                shutil.rmtree(self.pasta / tipo, ignore_errors=True)
                self._cacheVistos.pop(tipo, None)
        self.pasta.mkdir(parents=True, exist_ok=True)
        if meta is None:
            meta = {
                "repositorio": self.repositorio,
                "inicio": self.inicio,
                "fim": self.fim,
                "iniciado_em": self.agora(),
                "concluido_em": {},
            }
        elif refazer:
            for chave in ("concluido_em", "paginas", "total_nos", "paginas_com_erros"):
                for tipo in tipos:
                    meta.get(chave, {}).pop(tipo, None)
        _gravarJson(caminhoMeta, meta)

    def _desmarcarConcluido(self, tipo: str) -> None:
        """Vai gravar mais páginas: se parar no meio, o cache não passa por completo."""
        caminhoMeta = self.pasta / "meta.json"
        meta = _lerJson(caminhoMeta)
        if meta.get("concluido_em", {}).pop(tipo, None) is not None:
            _gravarJson(caminhoMeta, meta)

    def _marcarConcluido(self, tipo: str) -> None:
        paginas = 0
        ids = set()
        comErros = []
        for caminho in _paginas(self.pasta, tipo):
            pagina = _lerJson(caminho)
            paginas += 1
            ids.update(no["id"] for no in pagina["nos"])
            if pagina.get("erros"):
                comErros.append(pagina["pagina"])
        caminhoMeta = self.pasta / "meta.json"
        meta = _lerJson(caminhoMeta)
        meta.setdefault("concluido_em", {})[tipo] = self.agora()
        meta.setdefault("paginas", {})[tipo] = paginas
        meta.setdefault("total_nos", {})[tipo] = len(ids)
        meta.setdefault("paginas_com_erros", {})[tipo] = comErros
        _gravarJson(caminhoMeta, meta)
        log.info("%s: concluído (%d páginas, %d itens distintos)", tipo, paginas, len(ids))
        if comErros:
            log.warning("%s: %d página(s) gravadas com erros da API, ver o campo 'erros': %s",
                        tipo, len(comErros), comErros)

    def _infoFase(self, tipo: str, fase: int) -> Tuple[Optional[str], int]:
        """(quando a fase começou, quantos nós ela gravou), lendo o cache do fim."""
        iniciada, nos = None, 0
        for caminho in reversed(_paginas(self.pasta, tipo)):
            pagina = _lerJson(caminho)
            f = pagina.get("fase", 0)
            if f < fase:
                break
            if f == fase:
                iniciada = pagina.get("fase_iniciada_em")
                nos += len(pagina["nos"])
        return iniciada, nos

    def _proximaFase(self, tipo: str, fase: int, revarredurasFeitas: int) -> Optional[int]:
        """Fase seguinte a uma fase concluída, ou ``None`` se o tipo terminou.

        O limite ``MAX_REVARREDURAS`` vale por execução: rodar de novo depois
        faz mais revarreduras, até uma não achar nada novo.
        """
        if tipo != "pulls":
            return None
        if fase > 0 and self._infoFase(tipo, fase)[1] == 0:
            return None  # revarredura sem nada novo: estável
        if revarredurasFeitas >= MAX_REVARREDURAS:
            log.warning("pulls: %d revarreduras seguidas ainda acharam PRs atualizados; "
                        "parando. Rode de novo mais tarde para continuar.", revarredurasFeitas)
            return None
        return fase + 1

    def _vistos(self, tipo: str) -> Dict[str, Optional[str]]:
        """``id -> updatedAt`` da versão mais recente de cada nó já gravado."""
        if tipo not in self._cacheVistos:
            vistos: Dict[str, Optional[str]] = {}
            for caminho in _paginas(self.pasta, tipo):
                for no in _lerJson(caminho)["nos"]:
                    vistos[no["id"]] = no.get("updatedAt")
            self._cacheVistos[tipo] = vistos
        return self._cacheVistos[tipo]

    def _limitePulls(self, fase: int) -> str:
        """Menor ``updatedAt`` que a fase ainda coleta (para no primeiro abaixo dele)."""
        if fase == 0:
            return self.inicio
        iniciada, _ = self._infoFase("pulls", fase - 1)
        if iniciada is None:
            return self.inicio
        marco = _iso(datetime.fromisoformat(iniciada.replace("Z", "+00:00")) - FOLGA_RELOGIO)
        return max(marco, self.inicio)

    # -- coleta ----------------------------------------------------------- #
    def _coletarTipo(self, tipo: str) -> None:
        (self.pasta / tipo).mkdir(parents=True, exist_ok=True)
        existentes = _paginas(self.pasta, tipo)
        numero, fase, after, iniciada = 1, 0, None, None
        if existentes:
            ultima = _lerJson(existentes[-1])
            numero = ultima["pagina"] + 1
            fase = ultima.get("fase", 0)
            if ultima["fim"]:
                fase = self._proximaFase(tipo, fase, 0)
                if fase is None:
                    log.info("%s: já coletado (%d páginas no cache)", tipo, len(existentes))
                    meta = lerMetaBrutos(self.pasta)
                    if (tipo not in meta.get("concluido_em", {})
                            or meta.get("paginas", {}).get(tipo) != len(existentes)):
                        self._marcarConcluido(tipo)
                    return
            else:
                after = ultima["pageInfo"]["endCursor"]
                iniciada = ultima.get("fase_iniciada_em")
                log.info("%s: retomando da página %d", tipo, numero)

        self._desmarcarConcluido(tipo)
        revarreduras = 0
        while fase is not None:
            numero = self._percorrerFase(tipo, fase, iniciada or self.agora(), after, numero)
            revarreduras += fase > 0
            fase, after, iniciada = self._proximaFase(tipo, fase, revarreduras), None, None
        self._marcarConcluido(tipo)

    def _percorrerFase(
        self, tipo: str, fase: int, iniciada: str, after: Optional[str], numero: int,
    ) -> int:
        """Pagina uma fase até o fim, gravando cada página. Devolve o próximo número."""
        limite = self._limitePulls(fase) if tipo == "pulls" else None
        if fase > 0:
            log.info("%s: revarredura %d (atualizados desde %s)", tipo, fase, limite)
        n = self.tamanhoPagina[tipo]
        query = queryPagina(tipo)
        while True:
            variaveis = {"owner": self.dono, "name": self.nome, "n": n, "after": after}
            if tipo == "issues":
                variaveis["inicio"] = self.inicio
            try:
                dados = self.cliente.executar(query, variaveis, aceitarParcial=(n == 1))
            except ErroServidor:
                # Consultas grandes estouram o tempo do GitHub: reduz a página.
                if n == 1:
                    raise
                n = max(1, n // 2)
                log.warning("%s: reduzindo a página para %d itens", tipo, n)
                continue

            erros = [f"{tipo} página: {m}" for m in dados.get("_erros", [])]
            repositorio = dados.get("repository")
            if repositorio is None or repositorio.get("lista") is None:
                if dados.get("_erros"):
                    raise ErroColeta(
                        f"{tipo}: a API não devolveu a lista de {self.repositorio} "
                        f"(cursor {after!r}): {'; '.join(dados['_erros'])}"
                    )
                raise ErroColeta(f"repositório {self.repositorio} não encontrado ou inacessível")
            lista = repositorio["lista"]
            nos = [no for no in lista.get("nodes") or [] if no]
            fim = not lista["pageInfo"]["hasNextPage"]
            if limite is not None:
                # Ordem decrescente de atualização: o primeiro PR abaixo do
                # limite marca o fim (todos os seguintes também estão abaixo).
                dentro = [no for no in nos if (no.get("updatedAt") or "") >= limite]
                fim = fim or len(dentro) < len(nos)
                nos = dentro
            if fase > 0:
                # Revarredura: só o que é novo ou mudou desde a versão no cache.
                # Sem isso, um PR inalterado dentro da folga de relógio seria
                # "novo" em toda revarredura e elas nunca estabilizariam.
                vistos = self._vistos(tipo)
                nos = [no for no in nos if vistos.get(no["id"]) != no.get("updatedAt")]
            for no in nos:
                for alias in CONEXOES_POR_TIPO[tipo]:
                    self._completarConexao(no, tipo, alias, erros)

            _gravarJson(self.pasta / tipo / f"pagina_{numero:05d}.json", {
                "pagina": numero,
                "fase": fase,
                "fase_iniciada_em": iniciada,
                "after": after,
                "pageInfo": lista["pageInfo"],
                "fim": fim,
                "coletado_em": self.agora(),
                "erros": erros,
                "nos": nos,
            })
            log.info("%s: página %d gravada (%d itens; %d consultas, custo %d)",
                     tipo, numero, len(nos), self.cliente.consultas, self.cliente.custoTotal)
            for erro in erros:
                log.warning("dado possivelmente incompleto: %s", erro)
            if tipo in self._cacheVistos:
                self._cacheVistos[tipo].update((no["id"], no.get("updatedAt")) for no in nos)
            numero += 1
            if fim:
                return numero
            after = lista["pageInfo"]["endCursor"]
            if n < self.tamanhoPagina[tipo]:
                # A página pesada passou: volta a crescer aos poucos.
                n = min(self.tamanhoPagina[tipo], n * 2)

    def _completarConexao(self, no: dict, tipo: str, alias: str, erros: List[str]) -> None:
        """Busca as páginas anteriores de uma conexão até cobrir o período.

        Problemas que persistem viram entradas em ``erros`` (gravadas na página)
        e marcam a conexão com ``"incompleta": true``.
        """
        rotulo = f"{tipo} #{no.get('number')} {alias}"
        conexao = no.get(alias)
        if conexao is None:
            erros.append(f"{rotulo}: conexão ausente na resposta")
            return
        conexao["nodes"] = [x for x in conexao.get("nodes") or [] if x]
        m = CONEXOES[alias][3]
        while conexao["pageInfo"]["hasPreviousPage"] and not self._chegouAntesDoInicio(conexao, alias):
            cursor = conexao["pageInfo"].get("startCursor")
            if not cursor:
                # Sem cursor, "before: null" devolveria o fim de novo: laço infinito.
                erros.append(f"{rotulo}: paginação interrompida (hasPreviousPage sem startCursor)")
                conexao["incompleta"] = True
                break
            try:
                dados = self.cliente.executar(
                    queryConexao(tipo, alias),
                    {"id": no["id"], "before": cursor, "m": m},
                    aceitarParcial=(m == 1),
                )
            except ErroServidor:
                if m == 1:
                    raise
                m = max(1, m // 2)
                log.warning("%s: reduzindo a página interna para %d itens", rotulo, m)
                continue
            if dados.get("_erros"):
                erros.extend(f"{rotulo}: {msg}" for msg in dados["_erros"])
                conexao["incompleta"] = True
            anterior = (dados.get("node") or {}).get(alias)
            if anterior is None:
                erros.append(f"{rotulo}: paginação interrompida (nó ausente na resposta)")
                conexao["incompleta"] = True
                break
            conexao["nodes"] = [x for x in anterior.get("nodes") or [] if x] + conexao["nodes"]
            if anterior["pageInfo"].get("startCursor") == cursor:
                erros.append(f"{rotulo}: paginação interrompida (cursor não avançou)")
                conexao["incompleta"] = True
                conexao["pageInfo"] = anterior["pageInfo"]
                break
            conexao["pageInfo"] = anterior["pageInfo"]

    def _chegouAntesDoInicio(self, conexao: dict, alias: str) -> bool:
        if alias == "reviews":
            # Ordem por createdAt, mas vale submittedAt: um review pendente
            # criado antes do período pode ter sido enviado dentro dele.
            return False
        nos = conexao["nodes"]
        return bool(nos) and (nos[0].get("createdAt") or "") < self.inicio


# ---------------------------------------------------------------------- #
# Linha de comando
# ---------------------------------------------------------------------- #
def _dataIso(texto: str) -> str:
    """Aceita ``AAAA-MM-DD`` ou ISO 8601 completo; devolve ``AAAA-MM-DDTHH:MM:SSZ``."""
    try:
        if len(texto) == 10:
            dt = datetime.strptime(texto, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        else:
            dt = datetime.fromisoformat(texto.replace("Z", "+00:00"))
            dt = dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        raise argparse.ArgumentTypeError(f"data inválida: {texto!r}")
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m coleta.coletor",
        description="Coleta issues e PRs do GitHub (GraphQL) para dados/brutos/.",
    )
    parser.add_argument("--repositorio", default=REPOSITORIO, help=f"dono/nome (padrão: {REPOSITORIO})")
    parser.add_argument("--inicio", type=_dataIso, default=INICIO, help=f"início do período, inclusivo (padrão: {INICIO[:10]})")
    parser.add_argument("--fim", type=_dataIso, default=FIM, help=f"fim do período, exclusivo (padrão: {FIM[:10]})")
    parser.add_argument("--pasta", type=Path, default=PASTA_BRUTOS, help=f"pasta do cache (padrão: {PASTA_BRUTOS})")
    parser.add_argument("--tipos", nargs="+", choices=TIPOS_ARTEFATO, default=list(TIPOS_ARTEFATO))
    parser.add_argument("--refazer", action="store_true", help="apaga o cache dos --tipos pedidos e os coleta do zero")
    parser.add_argument("--tamanho-pagina", type=int, help="itens por página (padrão: 50 issues, 25 PRs)")
    parser.add_argument("--env", default=".env", help="arquivo com GITHUB_TOKEN (padrão: .env)")
    parser.add_argument("-v", "--verboso", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verboso else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%H:%M:%S",
    )
    if args.inicio >= args.fim:
        parser.error("--inicio deve ser anterior a --fim")
    tamanho = None
    if args.tamanho_pagina is not None:
        if not 1 <= args.tamanho_pagina <= 100:
            parser.error("--tamanho-pagina deve estar entre 1 e 100")
        tamanho = {t: args.tamanho_pagina for t in TIPOS_ARTEFATO}

    try:
        cliente = ClienteGraphQL(lerToken(args.env))
        Coletor(cliente, args.pasta, args.repositorio, args.inicio, args.fim, tamanho).coletar(
            args.tipos, refazer=args.refazer,
        )
    except ErroColeta as e:
        log.error("%s", e)
        if isinstance(e, ErroServidor):
            log.error("as páginas já gravadas ficam no cache; rode de novo para continuar")
        return 1
    except KeyboardInterrupt:
        log.warning("interrompido; rode de novo para continuar da última página gravada")
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
