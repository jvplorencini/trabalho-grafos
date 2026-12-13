"""Interações normalizadas: formato, leitura e gravação (issue #8).

É a Fronteira 1 de ``docs/contrato-etapa2.md``: quem consome só precisa deste
módulo. ``coleta/normalizacao.py`` gera o arquivo; ``carregarInteracoes`` o lê
validando tudo o que dá para conferir sem os dados brutos.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable, Iterator

# Período de análise: PERIODO[0] <= timestamp < PERIODO[1]. Único lugar onde é definido.
PERIODO = ("2025-12-01T00:00:00Z", "2026-12-01T00:00:00Z")
TIPOS = ("comentario", "fechamento_issue", "review", "merge")
COLUNAS = ("evento_id", "tipo", "ator", "destinatario", "artefato_id", "timestamp")
CAMINHO_INTERACOES = "dados/interacoes.csv"

# Login que o GitHub usa no lugar de contas excluídas.
GHOST = "ghost"

# Artefatos em que cada tipo de interação pode ocorrer.
_ARTEFATOS_DO_TIPO = {
    "comentario": ("issue", "pr"),
    "fechamento_issue": ("issue",),
    "review": ("pr",),
    "merge": ("pr",),
}
_ARTEFATO = re.compile(r"(issue|pr)/[0-9]+")
_TIMESTAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")


@dataclass(frozen=True)
class Interacao:
    """Uma ação de ``ator`` sobre um artefato (issue ou PR) de ``destinatario``."""

    eventoId: str
    tipo: str  # um de TIPOS
    ator: str
    destinatario: str
    artefatoId: str  # "issue/<número>" ou "pr/<número>"
    timestamp: str  # ISO 8601 em UTC: AAAA-MM-DDTHH:MM:SSZ


def carregarInteracoes(
    caminho: str = CAMINHO_INTERACOES, periodo: tuple[str, str] = PERIODO
) -> list[Interacao]:
    """Lê o CSV de interações, na ordem do arquivo.

    Lança ``ValueError`` com o número da linha se algo violar o contrato. Bots
    não são detectáveis aqui (o CSV não guarda o tipo da conta): quem os remove
    é a normalização.
    """
    interacoes: list[Interacao] = []
    eventos: set[str] = set()
    fechamentos: set[tuple[str, str]] = set()
    # utf-8-sig: aceita também um arquivo salvo com BOM (Excel).
    with open(caminho, encoding="utf-8-sig", newline="") as f:
        leitor = _linhas(csv.reader(f), caminho)
        _, cabecalho = next(leitor, (1, []))
        if tuple(cabecalho) != COLUNAS:
            raise ValueError(
                f"{caminho}, linha 1: cabeçalho deve ser {','.join(COLUNAS)}, "
                f"recebeu {','.join(cabecalho)!r}"
            )
        for numero, campos in leitor:
            erro = _problema(campos, periodo, eventos, fechamentos)
            if erro:
                raise ValueError(f"{caminho}, linha {numero}: {erro}")
            it = Interacao(*campos)
            eventos.add(it.eventoId)
            if it.tipo == "fechamento_issue":
                fechamentos.add((it.artefatoId, it.ator))
            interacoes.append(it)
    return interacoes


def _linhas(leitor, caminho: str) -> Iterator[tuple[int, list[str]]]:
    """``(número da linha, campos)``; CSV malformado (ex.: aspas sem fechar) vira
    ``ValueError``, porque ``csv.Error`` não é um."""
    try:
        for campos in leitor:
            yield leitor.line_num, campos
    except csv.Error as e:
        raise ValueError(f"{caminho}, linha {leitor.line_num}: CSV malformado: {e}") from e


def _problema(
    campos: list[str],
    periodo: tuple[str, str],
    eventos: set[str],
    fechamentos: set[tuple[str, str]],
) -> str | None:
    """Descrição do primeiro problema da linha, ou ``None`` se ela é válida."""
    if len(campos) != len(COLUNAS):
        return f"esperava {len(COLUNAS)} colunas, recebeu {len(campos)}"
    for coluna, valor in zip(COLUNAS, campos):
        if not valor or valor != valor.strip():
            return f"{coluna} vazio ou com espaços nas pontas: {valor!r}"
    it = Interacao(*campos)
    if it.tipo not in TIPOS:
        return f"tipo {it.tipo!r} não é um de {TIPOS}"
    artefato = _ARTEFATO.fullmatch(it.artefatoId)
    if not artefato or artefato.group(1) not in _ARTEFATOS_DO_TIPO[it.tipo]:
        return f"artefato_id {it.artefatoId!r} incompatível com o tipo {it.tipo}"
    if GHOST in (it.ator, it.destinatario):
        return f"conta excluída ({GHOST}) como ator ou destinatário"
    if it.ator == it.destinatario:
        return f"self-interação de {it.ator!r}"
    if not _timestampValido(it.timestamp):
        return f"timestamp {it.timestamp!r} não está no formato AAAA-MM-DDTHH:MM:SSZ"
    if not noPeriodo(it.timestamp, periodo):
        return f"timestamp {it.timestamp} fora do período [{periodo[0]}, {periodo[1]})"
    if it.eventoId in eventos:
        return f"evento_id repetido: {it.eventoId!r}"
    if it.tipo == "fechamento_issue" and (it.artefatoId, it.ator) in fechamentos:
        return f"fechamento repetido de {it.artefatoId} por {it.ator!r}"
    return None


def _timestampValido(texto: str) -> bool:
    if not _TIMESTAMP.fullmatch(texto):
        return False
    try:
        datetime.strptime(texto, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:  # ex.: mês 13
        return False
    return True


def noPeriodo(timestamp: str, periodo: tuple[str, str] = PERIODO) -> bool:
    """``inicio <= timestamp < fim``. No formato fixo do GitHub, a ordem
    alfabética dos textos é a ordem cronológica."""
    return periodo[0] <= timestamp < periodo[1]


def salvarInteracoes(interacoes: Iterable[Interacao], caminho: str = CAMINHO_INTERACOES) -> None:
    """Grava o CSV no formato do contrato (UTF-8, vírgula, ``\\n``), criando a pasta."""
    Path(caminho).parent.mkdir(parents=True, exist_ok=True)
    with open(caminho, "w", encoding="utf-8", newline="") as f:
        escritor = csv.writer(f, lineterminator="\n")
        escritor.writerow(COLUNAS)
        for it in interacoes:
            escritor.writerow(
                (it.eventoId, it.tipo, it.ator, it.destinatario, it.artefatoId, it.timestamp)
            )
