"""Aplicação de terminal da Etapa 2 (seção 3.7 do enunciado).

Carrega as interações coletadas, constrói os 4 grafos, mostra vértices e
arestas, executa PageRank e Label Propagation, consulta resultados e exporta
os grafos para o Gephi. Usa só as funções do contrato (docs/contrato-etapa2.md).

Uso, da raiz do repositório:

    python -m app.etapa2                      # menu interativo
    python -m app.etapa2 --tudo               # roda tudo e imprime (para o relatório)
    python -m app.etapa2 --dados tests/dados/interacoes_exemplo.csv
    python -m app.etapa2 --tudo --seeds 42    # uma seed só
    python -m app.etapa2 --help

Organização: as funções de formatação (resumoGrafos, tabelaPageRank,
resumoComunidades, consultaUsuario) recebem grafos e logins e devolvem texto,
sem ler o teclado; o menu só pergunta e imprime. Assim tudo é testável sem
terminal. A Sessao guarda o estado e os resultados já calculados.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass, field
from typing import Callable

from analise import (
    ResultadoLPA,
    comunidades,
    grafoReverso,
    labelPropagationDetalhado,
    modularidade,
    pageRank,
    ranking,
)
from grafos import AbstractGraph

DADOS_PADRAO = "dados/interacoes.csv"
SAIDA_PADRAO = "saida"
K_PADRAO = 10
SEEDS_PADRAO = tuple(range(10))  # o LPA depende da seed: roda 0..9 e fica com o maior Q
ORDEM_GRAFOS = ("discussoes", "issues", "revisao", "consolidado")


class Indisponivel(RuntimeError):
    """Etapa que depende de um módulo de outra tarefa ainda não entregue."""


# ---------------------------------------------------------------------- #
# Dependências das outras partes (importadas só quando usadas)
# ---------------------------------------------------------------------- #
def _importar(modulo: str, issue: str):
    try:
        return __import__(modulo, fromlist=["_"])
    except ModuleNotFoundError as e:
        # só trata como "ainda não existe" se o que falta é o próprio módulo;
        # um import quebrado dentro dele deve aparecer como erro normal
        if e.name is not None and modulo.startswith(e.name):
            raise Indisponivel(
                f"{modulo.replace('.', '/')}.py ainda não existe ({issue})"
            ) from e
        raise


def _carregarPadrao(caminho: str) -> list:
    return _importar("coleta.modelo", "#8").carregarInteracoes(caminho)


def _construirPadrao(interacoes: list) -> tuple[dict[str, AbstractGraph], object]:
    return _importar("modelagem.construcao", "#9").construirGrafos(interacoes)


def _exportarPadrao(grafos, mapa, pasta: str) -> list[str]:
    return _importar("modelagem.construcao", "#9").exportarGrafos(grafos, mapa, pasta)


# ---------------------------------------------------------------------- #
# Estado
# ---------------------------------------------------------------------- #
@dataclass
class Sessao:
    """Estado da aplicação e cache dos resultados.

    mapa é o MapaUsuarios do contrato (só usamos .logins e .indice).
    As funções carregar/construir/exportar podem ser trocadas nos testes.
    """

    caminhoDados: str = DADOS_PADRAO
    pastaSaida: str = SAIDA_PADRAO
    seeds: tuple[int, ...] = SEEDS_PADRAO
    carregar: Callable = _carregarPadrao
    construir: Callable = _construirPadrao
    exportar: Callable = _exportarPadrao

    interacoes: list | None = None
    grafos: dict[str, AbstractGraph] | None = None
    mapa: object | None = None
    _pr: dict = field(default_factory=dict)
    _lpa: dict = field(default_factory=dict)

    # -- etapas ----------------------------------------------------------
    def carregarDados(self) -> str:
        self.interacoes = self.carregar(self.caminhoDados)
        self.grafos = self.mapa = None
        self._pr.clear()
        self._lpa.clear()
        return resumoInteracoes(self.interacoes, self.caminhoDados)

    def construirGrafos(self) -> str:
        if self.interacoes is None:
            self.carregarDados()
        self.grafos, self.mapa = self.construir(self.interacoes)
        self._pr.clear()
        self._lpa.clear()
        return resumoGrafos(self.grafos)

    def exigirGrafos(self) -> None:
        if self.grafos is None:
            raise Indisponivel("construa os grafos primeiro (opção 2)")

    # -- resultados (calculados uma vez) ---------------------------------
    def pagerank(self, nome: str, reverso: bool = False, ponderado: bool = True) -> list[float]:
        chave = (nome, reverso, ponderado)
        if chave not in self._pr:
            g = self.grafos[nome]
            self._pr[chave] = pageRank(grafoReverso(g) if reverso else g, ponderado=ponderado)
        return self._pr[chave]

    def lpa(self, nome: str) -> ComunidadesDaRede:
        """Melhor execução do LPA entre as seeds da sessão."""
        if nome not in self._lpa:
            self._lpa[nome] = lpaMelhorDe(self.grafos[nome], self.seeds)
        return self._lpa[nome]

    def trocarSeeds(self, seeds: tuple[int, ...]) -> None:
        if seeds != self.seeds:
            self.seeds = seeds
            self._lpa.clear()


# ---------------------------------------------------------------------- #
# Label Propagation com várias seeds
# ---------------------------------------------------------------------- #
@dataclass(frozen=True)
class ComunidadesDaRede:
    """Execução do LPA escolhida entre várias seeds, com a faixa de Q obtida.

    resultado  -- a execução de maior modularidade (empate: a primeira seed).
    q, seed    -- a modularidade e a seed dessa execução.
    qMin, qMax -- menor e maior modularidade entre todas as seeds.
    seeds      -- as seeds executadas.
    """

    resultado: ResultadoLPA
    q: float
    seed: int
    qMin: float
    qMax: float
    seeds: tuple[int, ...]


def lpaMelhorDe(g: AbstractGraph, seeds: tuple[int, ...]) -> ComunidadesDaRede:
    """Roda o LPA com cada seed e fica com a execução de maior modularidade.

    Mesmo critério de analise.labelPropagationMelhorDe (incluindo o
    desempate pela primeira seed), mas guarda também rodadas, convergência e a
    faixa de Q, que entram no relatório.
    """
    if not seeds:
        raise ValueError("informe ao menos uma seed")
    melhor = None
    qs = []
    for s in seeds:
        r = labelPropagationDetalhado(g, seed=s)
        q = modularidade(g, r.rotulos)
        qs.append(q)
        if melhor is None or q > melhor[1]:
            melhor = (r, q, s)
    return ComunidadesDaRede(melhor[0], melhor[1], melhor[2], min(qs), max(qs), tuple(seeds))


def lerSeeds(texto: str) -> tuple[int, ...]:
    """Converte "0-9", "1,5,7", "0-4,42" ou "42" em uma tupla de seeds.

    Intervalos incluem as duas pontas; repetições são ignoradas (fica a
    primeira ocorrência). Lança ValueError se o texto for inválido.
    """
    seeds: list[int] = []
    for parte in texto.split(","):
        parte = parte.strip()
        inicio, sep, fim = (x.strip() for x in parte.partition("-"))
        if not inicio.isdigit() or (sep and not fim.isdigit()):
            raise ValueError(f"seeds inválidas: {texto!r} (use, por exemplo, 0-9 ou 1,5,7)")
        a, b = int(inicio), int(fim) if sep else int(inicio)
        if a > b:
            raise ValueError(f"intervalo de seeds invertido: {parte!r}")
        seeds.extend(s for s in range(a, b + 1) if s not in seeds)
    return tuple(seeds)


def formatarSeeds(seeds: tuple[int, ...]) -> str:
    """Forma curta: (0, 1, ..., 9) -> "0-9"; senão, lista separada por vírgula."""
    if len(seeds) > 2 and seeds == tuple(range(seeds[0], seeds[-1] + 1)):
        return f"{seeds[0]}-{seeds[-1]}"
    return ",".join(map(str, seeds))


# ---------------------------------------------------------------------- #
# Formatação (texto puro, testável)
# ---------------------------------------------------------------------- #
def resumoInteracoes(interacoes: list, caminho: str) -> str:
    porTipo: dict[str, int] = {}
    for it in interacoes:
        porTipo[it.tipo] = porTipo.get(it.tipo, 0) + 1
    linhas = [f"{len(interacoes)} interações carregadas de {caminho}"]
    linhas += [f"  {tipo:<17} {n:>8}" for tipo, n in sorted(porTipo.items())]
    return "\n".join(linhas)


def _nomesOrdenados(grafos: dict) -> list[str]:
    conhecidos = [n for n in ORDEM_GRAFOS if n in grafos]
    return conhecidos + sorted(n for n in grafos if n not in ORDEM_GRAFOS)


def _isolados(g: AbstractGraph) -> int:
    return sum(
        1
        for v in range(g.getVertexCount())
        if g.getVertexInDegree(v) == 0 and g.getVertexOutDegree(v) == 0
    )


def resumoGrafos(grafos: dict[str, AbstractGraph]) -> str:
    linhas = [f"{'grafo':<12} {'vértices':>9} {'arestas':>9} {'isolados':>9}"]
    for nome in _nomesOrdenados(grafos):
        g = grafos[nome]
        linhas.append(
            f"{nome:<12} {g.getVertexCount():>9} {g.getEdgeCount():>9} {_isolados(g):>9}"
        )
    linhas.append("(todos os grafos têm os mesmos vértices; 'isolados' = sem aresta naquele grafo)")
    return "\n".join(linhas)


def _forcaEntrada(g: AbstractGraph, v: int) -> float:
    return sum(g.getEdgeWeight(u, v) for u in g.getPredecessors(v))


def _forcaSaida(g: AbstractGraph, v: int) -> float:
    return sum(g.getEdgeWeight(v, x) for x in g.getSuccessors(v))


def tabelaPageRank(
    g: AbstractGraph,
    logins: list[str],
    valores: list[float],
    k: int = K_PADRAO,
    titulo: str = "",
    reverso: bool = False,
) -> str:
    """Top-k por PageRank, com grau e força para comparar volume de
    interações com importância estrutural.

    g é sempre o grafo ORIGINAL. No normal, mostra o que o vértice recebe
    (entrada); no reverso (gatekeepers), o que ele faz (saída).
    """
    if reverso:
        rotulo, grau, forca = "saída", g.getVertexOutDegree, _forcaSaida
    else:
        rotulo, grau, forca = "ent.", g.getVertexInDegree, _forcaEntrada
    linhas = [titulo] if titulo else []
    linhas.append(
        f"{'#':>3}  {'login':<24} {'PageRank':>10} {'grau ' + rotulo:>10} {'força ' + rotulo:>11}"
    )
    for pos, v in enumerate(ranking(valores, k), start=1):
        linhas.append(
            f"{pos:>3}  {logins[v]:<24} {valores[v]:>10.6f} "
            f"{grau(v):>10} {forca(g, v):>11g}"
        )
    return "\n".join(linhas)


def resumoComunidades(
    g: AbstractGraph,
    logins: list[str],
    com: ComunidadesDaRede,
    pr: list[float],
    maxComunidades: int = 10,
    maxMembros: int = 5,
    titulo: str = "",
) -> str:
    """Comunidades do LPA: contagem, modularidade e as maiores, cada uma
    representada pelos membros de maior PageRank."""
    resultado = com.resultado
    grupos = comunidades(resultado.rotulos)
    isolados = {
        v for v in range(g.getVertexCount())
        if g.getVertexInDegree(v) == 0 and g.getVertexOutDegree(v) == 0
    }
    reais = [c for c in grupos if not (len(c) == 1 and c[0] in isolados)]
    linhas = [titulo] if titulo else []
    linhas.append(
        f"{len(reais)} comunidades (sem contar {len(isolados)} vértices isolados) · "
        f"Q = {com.q:.4f} · {resultado.rodadas} rodadas · "
        f"{'convergiu' if resultado.convergiu else 'NÃO convergiu (parou no limite)'}"
    )
    if len(com.seeds) == 1:
        linhas.append(f"seed {com.seed}")
    else:
        linhas.append(
            f"seed {com.seed}: a de maior Q entre {len(com.seeds)} seeds "
            f"({formatarSeeds(com.seeds)}); Q variou de {com.qMin:.4f} a {com.qMax:.4f}"
        )
    for i, c in enumerate(reais[:maxComunidades], start=1):
        destaque = sorted(c, key=lambda v: (-pr[v], v))[:maxMembros]
        nomes = ", ".join(logins[v] for v in destaque)
        resto = f", … (+{len(c) - maxMembros})" if len(c) > maxMembros else ""
        linhas.append(f"{i:>3}. {len(c):>6} membros: {nomes}{resto}")
    if len(reais) > maxComunidades:
        linhas.append(f"     … e mais {len(reais) - maxComunidades} comunidades")
    return "\n".join(linhas)


def buscarLogin(mapa, texto: str) -> int | None:
    """Índice do login; aceita diferença de maiúsculas se não houver ambiguidade."""
    if texto in mapa.indice:
        return mapa.indice[texto]
    candidatos = [i for i, s in enumerate(mapa.logins) if s.lower() == texto.lower()]
    return candidatos[0] if len(candidatos) == 1 else None


def consultaUsuario(sessao: Sessao, login: str) -> str:
    sessao.exigirGrafos()
    v = buscarLogin(sessao.mapa, login)
    if v is None:
        return f"usuário {login!r} não está na rede (sem interação válida no período)"
    linhas = [f"{sessao.mapa.logins[v]} (vértice {v})"]
    linhas.append(
        f"  {'grafo':<12} {'ent.':>5} {'saída':>5} {'PageRank':>10} {'posição':>8} "
        f"{'PR reverso':>10} {'posição':>8} {'comunidade':>11}"
    )
    for nome in _nomesOrdenados(sessao.grafos):
        g = sessao.grafos[nome]
        pr = sessao.pagerank(nome)
        prRev = sessao.pagerank(nome, reverso=True)
        resultado = sessao.lpa(nome).resultado
        tamanho = resultado.rotulos.count(resultado.rotulos[v])
        linhas.append(
            f"  {nome:<12} {g.getVertexInDegree(v):>5} {g.getVertexOutDegree(v):>5} "
            f"{pr[v]:>10.6f} {ranking(pr).index(v) + 1:>8} "
            f"{prRev[v]:>10.6f} {ranking(prRev).index(v) + 1:>8} "
            f"{'#' + str(resultado.rotulos[v]) + f' ({tamanho})':>11}"
        )
    return "\n".join(linhas)


# ---------------------------------------------------------------------- #
# Menu
# ---------------------------------------------------------------------- #
MENU = """
=== Rede de colaboração — scikit-learn/scikit-learn ===
1) Carregar dados
2) Construir grafos (vértices e arestas)
3) PageRank (top-k)
4) Label Propagation (comunidades e modularidade)
5) Consultar usuário
6) Exportar grafos para o Gephi
0) Sair"""


def _perguntar(entrada: Callable[[str], str], texto: str, padrao: str = "") -> str:
    sufixo = f" [{padrao}]" if padrao else ""
    resposta = entrada(f"{texto}{sufixo}: ").strip()
    return resposta or padrao


def _simNao(entrada, texto: str, padrao: bool) -> bool:
    r = _perguntar(entrada, texto + " (s/n)", "s" if padrao else "n").lower()
    return r.startswith("s")


def _escolherGrafo(sessao: Sessao, entrada) -> str:
    nomes = _nomesOrdenados(sessao.grafos)
    opcoes = " ".join(f"{i}={n}" for i, n in enumerate(nomes, start=1))
    r = _perguntar(entrada, f"Grafo ({opcoes})", str(len(nomes)))
    if r.isdigit() and 1 <= int(r) <= len(nomes):
        return nomes[int(r) - 1]
    if r in sessao.grafos:
        return r
    raise ValueError(f"grafo inválido: {r!r}")


def _opcaoPageRank(sessao: Sessao, entrada) -> str:
    sessao.exigirGrafos()
    nome = _escolherGrafo(sessao, entrada)
    reverso = _simNao(entrada, "Grafo reverso (gatekeepers)?", False)
    ponderado = _simNao(entrada, "Ponderado?", True)
    k = int(_perguntar(entrada, "Quantos (k)", str(K_PADRAO)))
    return tabelaPageRank(
        sessao.grafos[nome],
        sessao.mapa.logins,
        sessao.pagerank(nome, reverso, ponderado),
        k,
        _tituloPR(nome, reverso, ponderado, k),
        reverso,
    )


def _tituloPR(nome: str, reverso: bool, ponderado: bool, k: int) -> str:
    return (
        f"PageRank — {nome} ({'reverso' if reverso else 'normal'}, "
        f"{'ponderado' if ponderado else 'não ponderado'}) — top {k}"
    )


def _opcaoLPA(sessao: Sessao, entrada) -> str:
    sessao.exigirGrafos()
    nome = _escolherGrafo(sessao, entrada)
    sessao.trocarSeeds(lerSeeds(_perguntar(entrada, "Seeds", formatarSeeds(sessao.seeds))))
    return _textoLPA(sessao, nome)


def _textoLPA(sessao: Sessao, nome: str) -> str:
    return resumoComunidades(
        sessao.grafos[nome],
        sessao.mapa.logins,
        sessao.lpa(nome),
        sessao.pagerank(nome),
        titulo=f"Label Propagation — {nome}",
    )


def _opcaoConsulta(sessao: Sessao, entrada) -> str:
    sessao.exigirGrafos()
    return consultaUsuario(sessao, _perguntar(entrada, "Login"))


def _opcaoExportar(sessao: Sessao, entrada) -> str:
    sessao.exigirGrafos()
    pasta = _perguntar(entrada, "Pasta", sessao.pastaSaida)
    arquivos = sessao.exportar(sessao.grafos, sessao.mapa, pasta)
    return "Gravados:\n" + "\n".join(f"  {a}" for a in arquivos)


def _opcaoCarregar(sessao: Sessao, entrada) -> str:
    sessao.caminhoDados = _perguntar(entrada, "Arquivo", sessao.caminhoDados)
    return sessao.carregarDados()


OPCOES = {
    "1": _opcaoCarregar,
    "2": lambda sessao, entrada: sessao.construirGrafos(),
    "3": _opcaoPageRank,
    "4": _opcaoLPA,
    "5": _opcaoConsulta,
    "6": _opcaoExportar,
}


def menu(sessao: Sessao, entrada: Callable[[str], str] = input, saida: Callable = print) -> None:
    """Laço do menu. Erros de uma opção são mostrados e o menu continua."""
    while True:
        saida(MENU)
        try:
            escolha = entrada("Opção: ").strip()
        except EOFError:
            return
        if escolha == "0":
            return
        acao = OPCOES.get(escolha)
        if acao is None:
            saida(f"opção inválida: {escolha!r}")
            continue
        try:
            saida(acao(sessao, entrada))
        except EOFError:
            return
        except (Indisponivel, ValueError, OSError) as e:
            saida(f"erro: {e}")


def executarTudo(sessao: Sessao, k: int = K_PADRAO, saida: Callable = print) -> None:
    """Modo não interativo: todas as etapas, na ordem, para o relatório."""
    saida(sessao.carregarDados())
    saida("")
    saida(sessao.construirGrafos())
    for nome in _nomesOrdenados(sessao.grafos):
        for reverso in (False, True):
            for ponderado in (True, False):
                saida("")
                saida(
                    tabelaPageRank(
                        sessao.grafos[nome],
                        sessao.mapa.logins,
                        sessao.pagerank(nome, reverso, ponderado),
                        k,
                        _tituloPR(nome, reverso, ponderado, k),
                        reverso,
                    )
                )
        saida("")
        saida(_textoLPA(sessao, nome))
    saida("")
    arquivos = sessao.exportar(sessao.grafos, sessao.mapa, sessao.pastaSaida)
    saida("Gravados:\n" + "\n".join(f"  {a}" for a in arquivos))


def _seedsArgparse(texto: str) -> tuple[int, ...]:
    try:
        return lerSeeds(texto)
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e)) from e


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="python -m app.etapa2",
        description="Análise da rede de colaboração (Etapa 2).",
    )
    p.add_argument("--dados", default=DADOS_PADRAO, help=f"CSV de interações (padrão: {DADOS_PADRAO})")
    p.add_argument("--saida", default=SAIDA_PADRAO, help=f"pasta dos .gexf (padrão: {SAIDA_PADRAO})")
    p.add_argument(
        "--seeds",
        type=_seedsArgparse,
        default=SEEDS_PADRAO,
        help="seeds do Label Propagation, como 0-9, 1,5,7 ou 42; fica a execução de "
        f"maior modularidade (padrão: {formatarSeeds(SEEDS_PADRAO)})",
    )
    p.add_argument("-k", type=int, default=K_PADRAO, help=f"tamanho dos rankings no --tudo (padrão: {K_PADRAO})")
    p.add_argument("--tudo", action="store_true", help="roda todas as etapas sem menu e imprime os resultados")
    args = p.parse_args(argv)

    sessao = Sessao(caminhoDados=args.dados, pastaSaida=args.saida, seeds=args.seeds)
    if not args.tudo:
        menu(sessao)
        return 0
    try:
        executarTudo(sessao, args.k)
    except (Indisponivel, ValueError, OSError) as e:
        print(f"erro: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
