"""Construção dos 4 grafos de colaboração (Etapa 2, issue #9).

Fronteira 2 de docs/contrato-etapa2.md. Recebe as interações já normalizadas
(coleta/modelo.py) e monta, com a biblioteca da Etapa 1:

    discussoes   comentários em issues e PRs              (peso 2)
    issues       fechamentos de issue                     (peso 3)
    revisao      reviews (peso 4) e merges (peso 5) de PRs
    consolidado  todas as interações acima

A aresta vai do ator para o autor do artefato: (ator -> destinatario). O peso
da aresta (u, v) é a soma dos pesos de todas as interações u -> v daquele grafo.
Especificação em docs/especificacao-modelagem.md.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Iterable

from coleta.modelo import Interacao
from grafos import AbstractGraph, AdjacencyListGraph

PESOS = {"comentario": 2, "fechamento_issue": 3, "review": 4, "merge": 5}

GRAFO_DO_TIPO = {
    "comentario": "discussoes",
    "fechamento_issue": "issues",
    "review": "revisao",
    "merge": "revisao",
}
NOMES_GRAFOS = ("discussoes", "issues", "revisao", "consolidado")


@dataclass
class MapaUsuarios:
    """Correspondência login <-> índice de vértice, a mesma nos 4 grafos.

    logins[i] = login do vértice i; indice[login] = i.
    """

    logins: list[str]
    indice: dict[str, int]

    def __len__(self) -> int:
        return len(self.logins)


def construirMapa(interacoes: Iterable[Interacao]) -> MapaUsuarios:
    """Um vértice por login que aparece como ator ou destinatário.

    Ordem alfabética sem diferenciar maiúsculas, com desempate pela grafia
    exata: é uma ordem total, então a mesma coleta sempre gera os mesmos
    índices. Usuários sem nenhuma interação válida não aparecem no arquivo e,
    portanto, não viram vértices.
    """
    logins = sorted(
        {login for it in interacoes for login in (it.ator, it.destinatario)},
        key=lambda s: (s.lower(), s),
    )
    return MapaUsuarios(logins, {login: i for i, login in enumerate(logins)})


def addOrAccumulate(g: AbstractGraph, u: int, v: int, w: float) -> None:
    """Cria a aresta (u, v) com peso w ou soma w ao peso que ela já tem.

    addEdge põe o peso padrão 1.0, por isso a primeira interação sobrescreve.
    Self-interação (u == v) é ignorada: a biblioteca não aceita laços. O
    arquivo normalizado já vem sem elas; isto é só uma proteção.
    """
    if u == v:
        return
    if g.hasEdge(u, v):
        g.setEdgeWeight(u, v, g.getEdgeWeight(u, v) + w)
    else:
        g.addEdge(u, v)
        g.setEdgeWeight(u, v, w)


def construirGrafos(
    interacoes: Iterable[Interacao], cls: type[AbstractGraph] = AdjacencyListGraph
) -> tuple[dict[str, AbstractGraph], MapaUsuarios]:
    """Monta os 4 grafos e o mapa de usuários.

    Retorna (grafos, mapa), com grafos[nome] para cada nome de NOMES_GRAFOS,
    todos com len(mapa) vértices. Um usuário que só comenta existe no grafo de
    revisão como vértice isolado.

    cls escolhe a representação. Na rede real use a lista (padrão): a matriz
    ocupa memória quadrática no número de usuários.
    """
    interacoes = list(interacoes)
    mapa = construirMapa(interacoes)
    n = len(mapa)
    grafos: dict[str, AbstractGraph] = {nome: cls(n) for nome in NOMES_GRAFOS}
    for it in interacoes:
        if it.tipo not in PESOS:
            raise ValueError(f"tipo de interação desconhecido: {it.tipo!r} ({it.eventoId})")
        u, v = mapa.indice[it.ator], mapa.indice[it.destinatario]
        peso = PESOS[it.tipo]
        addOrAccumulate(grafos[GRAFO_DO_TIPO[it.tipo]], u, v, peso)
        addOrAccumulate(grafos["consolidado"], u, v, peso)
    return grafos, mapa


def exportarGrafos(
    grafos: dict[str, AbstractGraph], mapa: MapaUsuarios, pasta: str = "saida"
) -> list[str]:
    """Grava pasta/<nome>.gexf para cada grafo, com os logins como rótulos.

    Cria a pasta se preciso. Retorna os caminhos gravados, na ordem de
    NOMES_GRAFOS (e depois os demais nomes, em ordem alfabética).
    """
    os.makedirs(pasta, exist_ok=True)
    nomes = [n for n in NOMES_GRAFOS if n in grafos]
    nomes += sorted(n for n in grafos if n not in NOMES_GRAFOS)
    caminhos = []
    for nome in nomes:
        caminho = os.path.join(pasta, f"{nome}.gexf")
        grafos[nome].exportToGEPHI(caminho, labels=mapa.logins)
        caminhos.append(caminho)
    return caminhos
