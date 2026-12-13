"""Normalização dos dados brutos em interações (issue #8).

Lê o cache de ``coleta/coletor.py`` (``dados/brutos/``) e grava, sem acessar a
rede, ``dados/interacoes.csv`` e ``dados/coleta_meta.json`` no formato de
``docs/contrato-etapa2.md``. A saída já sai filtrada e deduplicada.

Uso::

    python -m coleta.normalizacao
    python -m coleta.normalizacao --help

Decisões:

- **Direção:** sempre do ator para o autor da issue/PR.
- **Descartes:** cada evento conta em um só motivo, o primeiro que se aplicar,
  nesta ordem: ``fora_do_periodo``, ``ghost``, ``bot``, ``self``, ``duplicado``.
  ``fora_do_periodo`` só conta o que está no cache: o coletor para de paginar
  ao sair do período, então não é o total histórico do repositório.
- **Bots:** ``__typename == "Bot"`` **ou** login em ``CONTAS_BOT``. O tipo não
  basta: o ``scikit-learn-bot`` é uma conta comum, e a API o devolve como
  ``User``. Logins restantes que terminam em "bot" são avisados no log para
  conferência manual, mas não são removidos (pode ser uma pessoa).
- **Versões repetidas:** um PR pode aparecer em mais de uma página do cache;
  vale a última. Isso não conta como ``duplicado``. Se a última veio com uma
  conexão ausente ou incompleta (erro da API), ela é completada com os eventos
  das versões anteriores.
- **Fechamentos:** um por ``(issue, ator)``, o mais antigo dentro do período.
- **Reviews** pendentes (não enviados) não são eventos: são ignorados, sem
  entrar nos descartes.
- **Ordem da saída:** ``(timestamp, evento_id)``; o mesmo cache gera sempre o
  mesmo arquivo.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Iterator, Sequence

from coleta.coletor import (
    CONEXOES_POR_TIPO,
    PASTA_BRUTOS,
    TIPOS_ARTEFATO,
    _lerJson,
    _paginas,
    carregarBrutos,
    lerMetaBrutos,
)
from coleta.modelo import (
    GHOST,
    PERIODO,
    TIPOS,
    Interacao,
    carregarInteracoes,
    noPeriodo,
    salvarInteracoes,
)

PASTA_SAIDA = Path("dados")
MOTIVOS = ("bot", "ghost", "self", "duplicado", "fora_do_periodo")

# Contas automatizadas que a API devolve como "User" (conferido em 2026-12).
CONTAS_BOT = frozenset({"scikit-learn-bot"})

log = logging.getLogger("coleta")


class ErroNormalizacao(Exception):
    """O cache bruto não existe, está incompleto ou não cobre o período."""


@dataclass
class Resultado:
    interacoes: list[Interacao] = field(default_factory=list)
    descartados: dict[str, int] = field(default_factory=lambda: dict.fromkeys(MOTIVOS, 0))
    bots: set[str] = field(default_factory=set)

    def totalPorTipo(self) -> dict[str, int]:
        total = dict.fromkeys(TIPOS, 0)
        for it in self.interacoes:
            total[it.tipo] += 1
        return total


@dataclass(frozen=True)
class _Evento:
    """Evento bruto, ainda sem filtro. ``ator``/``autor``: ``{login, __typename}`` ou ``None``."""

    id: str
    tipo: str
    ator: dict | None
    autor: dict | None
    artefatoId: str
    timestamp: str


# ---------------------------------------------------------------------- #
# Transformação (sem arquivos, testável)
# ---------------------------------------------------------------------- #
def normalizar(
    issues: Iterable[dict], pulls: Iterable[dict], periodo: tuple[str, str] = PERIODO
) -> Resultado:
    """Converte os nós brutos em interações válidas, filtradas e deduplicadas."""
    eventos = [e for no in _ultimaVersao(issues, "issues") for e in _eventosIssue(no)]
    eventos += [e for no in _ultimaVersao(pulls, "pulls") for e in _eventosPull(no)]
    # Em ordem cronológica, a deduplicação mantém sempre a ocorrência mais antiga.
    eventos.sort(key=lambda e: (e.timestamp, e.id))

    r = Resultado()
    vistos: set[tuple[str, ...]] = set()
    for e in eventos:
        chaves = {("evento", e.id)}
        if e.tipo == "fechamento_issue" and e.ator:
            chaves.add(("fechamento", e.artefatoId, e.ator["login"]))
        motivo = _motivoDescarte(e, periodo, r.bots)
        if motivo is None and chaves & vistos:
            motivo = "duplicado"
        if motivo is not None:
            r.descartados[motivo] += 1
            continue
        vistos |= chaves
        r.interacoes.append(
            Interacao(e.id, e.tipo, e.ator["login"], e.autor["login"], e.artefatoId, e.timestamp)
        )
    return r


def _motivoDescarte(e: _Evento, periodo: tuple[str, str], bots: set[str]) -> str | None:
    """Motivo do descarte (exceto duplicação); anota em ``bots`` os encontrados."""
    if not noPeriodo(e.timestamp, periodo):
        return "fora_do_periodo"
    encontrados = {c["login"] for c in (e.ator, e.autor) if c and ehBot(c)}
    bots |= encontrados
    if _excluida(e.ator) or _excluida(e.autor):
        return "ghost"
    if encontrados:
        return "bot"
    if e.ator["login"] == e.autor["login"]:
        return "self"
    return None


def ehBot(conta: dict) -> bool:
    return conta.get("__typename") == "Bot" or conta["login"] in CONTAS_BOT


def _excluida(conta: dict | None) -> bool:
    return conta is None or conta["login"] == GHOST


def _ultimaVersao(nos: Iterable[dict], tipo: str) -> Iterable[dict]:
    """Última versão de cada nó, sem perder eventos se ela veio parcial da API."""
    versoes: dict[str, dict] = {}
    for no in nos:
        anterior = versoes.get(no["id"])
        if anterior is not None:
            no = dict(no)
            for conexao in CONEXOES_POR_TIPO[tipo]:
                if no.get(conexao) is None or no[conexao].get("incompleta"):
                    eventos = {x["id"]: x for v in (anterior, no) for x in _itens(v, conexao)}
                    # continua "incompleta": uma 3ª versão parcial também acumula
                    no[conexao] = {"nodes": list(eventos.values()), "incompleta": True}
        versoes[no["id"]] = no
    return versoes.values()


def _itens(no: dict, conexao: str) -> list[dict]:
    """Nós de uma conexão interna; vazia se a API não a devolveu (``null``)."""
    return [x for x in (no.get(conexao) or {}).get("nodes") or [] if x]


def _comentarios(no: dict, artefatoId: str) -> Iterator[_Evento]:
    for c in _itens(no, "comentarios"):
        yield _Evento(c["id"], "comentario", c.get("author"), no.get("author"),
                      artefatoId, c["createdAt"])


def _eventosIssue(no: dict) -> Iterator[_Evento]:
    artefatoId = f"issue/{no['number']}"
    yield from _comentarios(no, artefatoId)
    for f in _itens(no, "fechamentos"):
        yield _Evento(f["id"], "fechamento_issue", f.get("actor"), no.get("author"),
                      artefatoId, f["createdAt"])


def _eventosPull(no: dict) -> Iterator[_Evento]:
    artefatoId = f"pr/{no['number']}"
    yield from _comentarios(no, artefatoId)
    for rev in _itens(no, "reviews"):
        if rev.get("state") == "PENDING" or not rev.get("submittedAt"):
            continue
        yield _Evento(rev["id"], "review", rev.get("author"), no.get("author"),
                      artefatoId, rev["submittedAt"])
    if no.get("mergedAt"):
        yield _Evento(f"merge/{artefatoId}", "merge", no.get("mergedBy"), no.get("author"),
                      artefatoId, no["mergedAt"])


def suspeitosDeBot(interacoes: Iterable[Interacao]) -> list[str]:
    """Logins mantidos que terminam em "bot": conferir à mão e, se for o caso,
    incluir em ``CONTAS_BOT``."""
    logins = {x for it in interacoes for x in (it.ator, it.destinatario)}
    return sorted(x for x in logins if re.search(r"bot$", x, re.IGNORECASE))


# ---------------------------------------------------------------------- #
# Arquivos
# ---------------------------------------------------------------------- #
def _lerMeta(pasta: Path, periodo: tuple[str, str]) -> dict:
    """``meta.json`` do cache, conferindo se a coleta terminou e cobre o período."""
    try:
        meta = lerMetaBrutos(pasta)
    except FileNotFoundError:
        raise ErroNormalizacao(
            f"não há coleta em {pasta}; rode antes: python -m coleta.coletor"
        ) from None
    faltam = [t for t in TIPOS_ARTEFATO if t not in meta.get("concluido_em", {})]
    if faltam:
        raise ErroNormalizacao(
            f"a coleta em {pasta} está incompleta (falta {', '.join(faltam)}); "
            "rode de novo: python -m coleta.coletor"
        )
    # O coletor seleciona só por "atualizado desde o início": um cache que começa
    # antes também serve (ex.: recortar 6 meses de uma coleta de 12).
    if meta["inicio"] > periodo[0]:
        raise ErroNormalizacao(
            f"o cache em {pasta} começa em {meta['inicio']}, depois do início do "
            f"período ({periodo[0]})"
        )
    for tipo in TIPOS_ARTEFATO:
        paginas = _paginas(pasta, tipo)
        esperadas = meta.get("paginas", {}).get(tipo)
        if len(paginas) != esperadas:
            raise ErroNormalizacao(
                f"{pasta} tem {len(paginas)} páginas de {tipo}, mas o meta.json registra "
                f"{esperadas}: cache danificado ou copiado pela metade; recolete com "
                f"python -m coleta.coletor --refazer --tipos {tipo}"
            )
        coletado = meta["concluido_em"][tipo]
        if tipo == "issues":
            # Issues não têm revarredura: numa coleta interrompida e retomada, as
            # primeiras páginas podem ser bem mais antigas que a conclusão.
            coletado = min([coletado] + [_lerJson(p)["coletado_em"] for p in paginas])
        if coletado < periodo[1]:
            log.warning("%s: há dados coletados em %s, antes do fim do período (%s); "
                        "podem faltar eventos", tipo, coletado, periodo[1])
        if meta.get("paginas_com_erros", {}).get(tipo):
            log.warning("%s: páginas gravadas com erros da API, dados possivelmente "
                        "incompletos: %s", tipo, meta["paginas_com_erros"][tipo])
    return meta


def gerarArquivos(
    pasta: Path = PASTA_BRUTOS, saida: Path = PASTA_SAIDA, periodo: tuple[str, str] = PERIODO
) -> Resultado:
    """Lê o cache bruto e grava ``interacoes.csv`` e ``coleta_meta.json`` em ``saida``.

    Os arquivos anteriores só são trocados depois que os dois novos estão
    gravados e conferidos: uma falha no meio não os estraga.
    """
    meta = _lerMeta(Path(pasta), periodo)
    r = normalizar(carregarBrutos("issues", pasta), carregarBrutos("pulls", pasta), periodo)

    resumo = {
        "repositorio": meta["repositorio"],
        "periodo": list(periodo),
        "coletado_em": max(meta["concluido_em"].values()),
        "total_por_tipo": r.totalPorTipo(),
        "descartados": r.descartados,
        "bots_encontrados": sorted(r.bots, key=lambda s: (s.lower(), s)),
    }
    destinos = [Path(saida) / "interacoes.csv", Path(saida) / "coleta_meta.json"]
    csvTmp, metaTmp = temporarios = [d.with_name(d.name + ".tmp") for d in destinos]
    try:
        salvarInteracoes(r.interacoes, str(csvTmp))
        carregarInteracoes(str(csvTmp), periodo)  # confere com as regras do contrato
        with open(metaTmp, "w", encoding="utf-8", newline="\n") as f:
            json.dump(resumo, f, ensure_ascii=False, indent=2)
            f.write("\n")
        for temporario, destino in zip(temporarios, destinos):
            os.replace(temporario, destino)
    finally:
        for temporario in temporarios:
            temporario.unlink(missing_ok=True)
    return r


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m coleta.normalizacao",
        description="Normaliza dados/brutos/ em dados/interacoes.csv e dados/coleta_meta.json.",
    )
    parser.add_argument("--pasta", type=Path, default=PASTA_BRUTOS, help=f"cache do coletor (padrão: {PASTA_BRUTOS})")
    parser.add_argument("--saida", type=Path, default=PASTA_SAIDA, help=f"pasta de saída (padrão: {PASTA_SAIDA})")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        r = gerarArquivos(args.pasta, args.saida)
    except ErroNormalizacao as e:
        log.error("%s", e)
        return 1
    log.info("%d interações gravadas em %s: %s",
             len(r.interacoes), args.saida / "interacoes.csv", r.totalPorTipo())
    log.info("descartados: %s", r.descartados)
    log.info("bots encontrados: %s", ", ".join(sorted(r.bots)) or "nenhum")
    suspeitos = suspeitosDeBot(r.interacoes)
    if suspeitos:
        log.warning("logins mantidos que parecem bots (conferir e, se for o caso, "
                    "incluir em CONTAS_BOT): %s", ", ".join(suspeitos))
    return 0


if __name__ == "__main__":
    sys.exit(main())
