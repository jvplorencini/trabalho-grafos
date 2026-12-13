"""Gera as tabelas e o gráfico da seção de resultados do relatório (#13).

Lê as interações, constrói as 4 redes, roda PageRank e Label Propagation e
grava, prontos para o LaTeX:

    relatorio/gerado/tab-pagerank.tex      top-k do consolidado (normal e reverso)
    relatorio/gerado/tab-redes.tex         métricas de cada rede (volume x importância)
    relatorio/gerado/tab-comunidades.tex   comunidades e modularidade de cada rede
    relatorio/gerado/fig-volume.tex        gráfico PageRank x força de entrada (pgfplots)

e, para as visualizações no Gephi, com a biblioteca da Etapa 1:

    saida/analise/<rede>-pagerank.gexf     peso do vértice = PageRank
    saida/analise/<rede>-comunidades.gexf  peso do vértice = comunidade (0 = a maior)
    saida/analise/<rede>-gephi.gexf        atributos "pagerank" e "comunidade" (figura do relatório)

Uso, da raiz do repositório:

    python -m app.resultados
    python -m app.resultados --help

Assim os números do relatório saem sempre dos dados versionados, sem cópia à mão.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections import deque
from dataclasses import dataclass

from analise import comunidades, grafoReverso, pageRank, ranking
from app.etapa2 import SEEDS_PADRAO, formatarSeeds, lerSeeds, lpaMelhorDe
from coleta.modelo import CAMINHO_INTERACOES, carregarInteracoes
from grafos import AbstractGraph
from modelagem import NOMES_GRAFOS, construirGrafos

PASTA_TEX = os.path.join("relatorio", "gerado")
PASTA_GEXF = os.path.join("saida", "analise")
K_PADRAO = 10

NOMES_LEGIVEIS = {
    "discussoes": "Discussões",
    "issues": "Gerenciamento de issues",
    "revisao": "Revisão e integração",
    "consolidado": "Consolidada",
}


# ---------------------------------------------------------------------- #
# Medidas auxiliares (sobre a API da biblioteca)
# ---------------------------------------------------------------------- #
def forcaEntrada(g: AbstractGraph, v: int) -> float:
    return sum(g.getEdgeWeight(u, v) for u in g.getPredecessors(v))


def forcaSaida(g: AbstractGraph, v: int) -> float:
    return sum(g.getEdgeWeight(v, x) for x in g.getSuccessors(v))


def ativos(g: AbstractGraph) -> list[int]:
    """Vértices com pelo menos uma aresta nesta rede."""
    return [
        v for v in range(g.getVertexCount())
        if g.getVertexInDegree(v) + g.getVertexOutDegree(v) > 0
    ]


def componentesFracas(g: AbstractGraph) -> list[int]:
    """Tamanhos das componentes fracamente conexas, sem os vértices isolados,
    do maior para o menor (busca em largura ignorando a direção)."""
    visto = [False] * g.getVertexCount()
    tamanhos = []
    for s in ativos(g):
        if visto[s]:
            continue
        visto[s] = True
        fila = deque([s])
        tamanho = 0
        while fila:
            u = fila.popleft()
            tamanho += 1
            for w in set(g.getSuccessors(u)) | set(g.getPredecessors(u)):
                if not visto[w]:
                    visto[w] = True
                    fila.append(w)
        tamanhos.append(tamanho)
    return sorted(tamanhos, reverse=True)


def postos(valores: list[float]) -> list[float]:
    """Posto de cada valor (1 = menor); empates recebem a média dos postos."""
    ordem = sorted(range(len(valores)), key=lambda i: valores[i])
    r = [0.0] * len(valores)
    i = 0
    while i < len(ordem):
        j = i
        while j + 1 < len(ordem) and valores[ordem[j + 1]] == valores[ordem[i]]:
            j += 1
        for k in range(i, j + 1):
            r[ordem[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def spearman(a: list[float], b: list[float]) -> float:
    """Correlação de postos de Spearman (Pearson sobre os postos)."""
    if len(a) != len(b) or len(a) < 2:
        raise ValueError("spearman precisa de duas listas do mesmo tamanho (>= 2)")
    ra, rb = postos(a), postos(b)
    ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    va = sum((x - ma) ** 2 for x in ra) ** 0.5
    vb = sum((y - mb) ** 2 for y in rb) ** 0.5
    if va == 0 or vb == 0:
        return float("nan")
    return cov / (va * vb)


def concentracao(valores: list[float], fracao: float) -> float:
    """Fração do total detida pelos `fracao` maiores (ex.: 0.01 = top 1%)."""
    total = sum(valores)
    if total == 0:
        return 0.0
    k = max(1, round(len(valores) * fracao))
    return sum(sorted(valores, reverse=True)[:k]) / total


# ---------------------------------------------------------------------- #
# Análise de uma rede
# ---------------------------------------------------------------------- #
@dataclass
class AnaliseRede:
    nome: str
    ativos: list[int]
    componentes: list[int]
    pr: list[float]
    prNaoPonderado: list[float]
    prReverso: list[float]
    forcaEnt: list[float]
    forcaSai: list[float]
    lpa: object  # ComunidadesDaRede de app.etapa2
    grupos: list[list[int]]  # comunidades sem os isolados, da maior para a menor

    def rhoVolume(self) -> float:
        a = self.ativos
        return spearman([self.pr[v] for v in a], [self.forcaEnt[v] for v in a])

    def rhoPonderacao(self) -> float:
        a = self.ativos
        return spearman([self.pr[v] for v in a], [self.prNaoPonderado[v] for v in a])

    def topEmComum(self, k: int) -> int:
        return len(set(ranking(self.pr, k)) & set(ranking(self.prNaoPonderado, k)))

    def concentracaoEntrada(self, fracao: float) -> float:
        return concentracao([self.forcaEnt[v] for v in self.ativos], fracao)


def analisarRede(nome: str, g: AbstractGraph, seeds: tuple[int, ...]) -> AnaliseRede:
    n = g.getVertexCount()
    ativ = ativos(g)
    conjAtivos = set(ativ)
    lpa = lpaMelhorDe(g, seeds)
    grupos = [c for c in comunidades(lpa.resultado.rotulos) if c[0] in conjAtivos or len(c) > 1]
    return AnaliseRede(
        nome=nome,
        ativos=ativ,
        componentes=componentesFracas(g),
        pr=pageRank(g),
        prNaoPonderado=pageRank(g, ponderado=False),
        prReverso=pageRank(grafoReverso(g)),
        forcaEnt=[forcaEntrada(g, v) for v in range(n)],
        forcaSai=[forcaSaida(g, v) for v in range(n)],
        lpa=lpa,
        grupos=grupos,
    )


# ---------------------------------------------------------------------- #
# Saída LaTeX
# ---------------------------------------------------------------------- #
def _tex(texto: str) -> str:
    """Escapa os caracteres especiais do LaTeX (logins do GitHub usam só
    letras, dígitos e hífen, mas não custa garantir)."""
    trocas = {"\\": r"\textbackslash{}", "_": r"\_", "&": r"\&", "%": r"\%",
              "$": r"\$", "#": r"\#", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}",
              "^": r"\textasciicircum{}"}
    return "".join(trocas.get(c, c) for c in texto)


def _num(x: float, casas: int = 2) -> str:
    """Número no padrão brasileiro: vírgula decimal, sem separador de milhar."""
    return f"{x:.{casas}f}".replace(".", "{,}")


def _pct(x: float) -> str:
    return f"{_num(100 * x, 1)}\\%"


def _cabecalhoGerado() -> str:
    return "% Gerado por: python -m app.resultados. Não editar à mão.\n"


def tabelaPageRank(a: AnaliseRede, logins: list[str], k: int) -> str:
    posEnt = {v: i + 1 for i, v in enumerate(ranking(a.forcaEnt))}
    posSai = {v: i + 1 for i, v in enumerate(ranking(a.forcaSai))}
    linhas = [
        _cabecalhoGerado(),
        r"\begin{tabular}{|r|l|r|r||l|r|r|}",
        r"\hline",
        r" & \multicolumn{3}{c||}{\textbf{Normal} (atrai interações)} & "
        r"\multicolumn{3}{c|}{\textbf{Reverso} (age sobre o trabalho alheio)} \\ \hline",
        r"\textbf{\#} & \textbf{Usuário} & \textbf{PR} & \textbf{Vol.} & "
        r"\textbf{Usuário} & \textbf{PR} & \textbf{Vol.} \\ \hline",
    ]
    normal, reverso = ranking(a.pr, k), ranking(a.prReverso, k)
    for i, (u, w) in enumerate(zip(normal, reverso), start=1):
        linhas.append(
            f"{i} & {_tex(logins[u])} & {_num(a.pr[u], 4)} & {posEnt[u]} & "
            f"{_tex(logins[w])} & {_num(a.prReverso[w], 4)} & {posSai[w]} \\\\"
        )
    linhas += [r"\hline", r"\end{tabular}", ""]
    return "\n".join(linhas)


def tabelaRedes(analises: list[AnaliseRede]) -> str:
    linhas = [
        _cabecalhoGerado(),
        r"\begin{tabular}{|l|r|r|r|r|r|r|}",
        r"\hline",
        r"\textbf{Rede} & \textbf{Ativos} & \textbf{Comp.} & \textbf{Maior} & "
        r"\textbf{Top 1\%} & $\rho_{\mathrm{vol}}$ & $\rho_{\mathrm{pond}}$ \\ \hline",
    ]
    for a in analises:
        linhas.append(
            f"{NOMES_LEGIVEIS.get(a.nome, a.nome)} & {len(a.ativos)} & {len(a.componentes)} & "
            f"{_pct(a.componentes[0] / len(a.ativos))} & {_pct(a.concentracaoEntrada(0.01))} & "
            f"{_num(a.rhoVolume())} & {_num(a.rhoPonderacao())} \\\\"
        )
    linhas += [r"\hline", r"\end{tabular}", ""]
    return "\n".join(linhas)


def tabelaComunidades(analises: list[AnaliseRede]) -> str:
    linhas = [
        _cabecalhoGerado(),
        r"\begin{tabular}{|l|r|r|r|c|c|}",
        r"\hline",
        r"\textbf{Rede} & \textbf{Comunidades} & \textbf{Maior} & \textbf{Segunda} & "
        r"$Q$ & \textbf{Faixa de} $Q$ \\ \hline",
    ]
    for a in analises:
        tam = [len(c) for c in a.grupos]
        segunda = _pct(tam[1] / len(a.ativos)) if len(tam) > 1 else "--"
        linhas.append(
            f"{NOMES_LEGIVEIS.get(a.nome, a.nome)} & {len(tam)} & "
            f"{_pct(tam[0] / len(a.ativos))} & {segunda} & {_num(a.lpa.q)} & "
            f"{_num(a.lpa.qMin)}--{_num(a.lpa.qMax)} \\\\"
        )
    linhas += [r"\hline", r"\end{tabular}", ""]
    return "\n".join(linhas)


def figuraVolume(a: AnaliseRede) -> str:
    """Dispersão log-log de PageRank x força de entrada (pgfplots)."""
    # pontos repetidos (muitos usuários com o mesmo volume e PageRank) saem uma vez
    pontos = sorted({(a.forcaEnt[v], round(a.pr[v], 7)) for v in a.ativos if a.forcaEnt[v] > 0})
    coords = "\n".join(f"{x:g} {y:.6g} \\\\" for x, y in pontos)
    return (
        _cabecalhoGerado()
        + "\\begin{tikzpicture}\n"
        "\\begin{loglogaxis}[width=0.8\\linewidth, height=5.5cm,\n"
        "  xlabel={Força de entrada (volume recebido)}, ylabel={PageRank},\n"
        "  grid=major, grid style={gray!20}, tick label style={font=\\footnotesize},\n"
        "  label style={font=\\small}]\n"
        "\\addplot[only marks, mark=*, mark size=0.8pt, black, opacity=0.5]\n"
        "  table[row sep=\\\\, x=x, y=y] {\nx y \\\\\n" + coords + "\n};\n"
        "\\end{loglogaxis}\n"
        "\\end{tikzpicture}\n"
    )


# ---------------------------------------------------------------------- #
# Exportação para o Gephi (com a biblioteca)
# ---------------------------------------------------------------------- #
def exportarAnalise(nome: str, g: AbstractGraph, a: AnaliseRede, logins: list[str], pasta: str) -> list[str]:
    """Dois .gexf por rede: peso do vértice = PageRank, e = comunidade.

    O GEXF da biblioteca grava o peso do vértice como atributo numérico; no
    Gephi ele serve para dimensionar (PageRank) ou colorir (comunidade) os nós.
    """
    os.makedirs(pasta, exist_ok=True)
    comunidadeDe = {v: i for i, c in enumerate(a.grupos) for v in c}
    caminhos = []
    for sufixo, peso in (
        ("pagerank", a.pr),
        ("comunidades", [comunidadeDe.get(v, -1) for v in range(g.getVertexCount())]),
    ):
        copia = type(g)(g.getVertexCount())
        for u in range(g.getVertexCount()):
            copia.setVertexWeight(u, float(peso[u]))
            for v in g.getSuccessors(u):
                copia.addEdge(u, v)
                copia.setEdgeWeight(u, v, g.getEdgeWeight(u, v))
        caminho = os.path.join(pasta, f"{nome}-{sufixo}.gexf")
        copia.exportToGEPHI(caminho, labels=logins)
        caminhos.append(caminho)
    caminhos.append(exportarParaFigura(nome, g, a, logins, pasta))
    return caminhos


def exportarParaFigura(nome: str, g: AbstractGraph, a: AnaliseRede, logins: list[str], pasta: str) -> str:
    """Grava <rede>-gephi.gexf, pronto para a figura do relatório.

    O GEXF da biblioteca tem um só atributo numérico por vértice. A figura
    precisa de dois: o tamanho pelo PageRank e a cor pela comunidade. Por isso
    este arquivo tem os atributos "pagerank" (double) e "comunidade" (string,
    para o Gephi tratá-la como categoria). Os vértices isolados nesta rede
    ficam de fora, porque não aparecem na figura.
    """
    import xml.etree.ElementTree as ET

    os.makedirs(pasta, exist_ok=True)
    comunidadeDe = {v: i for i, c in enumerate(a.grupos) for v in c}
    raiz = ET.Element("gexf", xmlns="http://www.gexf.net/1.2draft", version="1.2")
    grafo = ET.SubElement(raiz, "graph", mode="static", defaultedgetype="directed")
    atributos = ET.SubElement(grafo, "attributes", {"class": "node"})
    ET.SubElement(atributos, "attribute", id="pagerank", title="pagerank", type="double")
    ET.SubElement(atributos, "attribute", id="comunidade", title="comunidade", type="string")
    nos = ET.SubElement(grafo, "nodes")
    for v in a.ativos:
        no = ET.SubElement(nos, "node", id=str(v), label=logins[v])
        valores = ET.SubElement(no, "attvalues")
        ET.SubElement(valores, "attvalue", {"for": "pagerank", "value": repr(a.pr[v])})
        ET.SubElement(valores, "attvalue", {"for": "comunidade", "value": f"C{comunidadeDe[v]}"})
    arestas = ET.SubElement(grafo, "edges")
    eid = 0
    for u in a.ativos:
        for v in g.getSuccessors(u):
            ET.SubElement(arestas, "edge", id=str(eid), source=str(u), target=str(v),
                          weight=repr(g.getEdgeWeight(u, v)))
            eid += 1
    caminho = os.path.join(pasta, f"{nome}-gephi.gexf")
    ET.ElementTree(raiz).write(caminho, encoding="UTF-8", xml_declaration=True)
    return caminho


# ---------------------------------------------------------------------- #
# Programa
# ---------------------------------------------------------------------- #
def gerar(
    caminhoDados: str = CAMINHO_INTERACOES,
    pastaTex: str = PASTA_TEX,
    pastaGexf: str = PASTA_GEXF,
    seeds: tuple[int, ...] = SEEDS_PADRAO,
    k: int = K_PADRAO,
) -> dict[str, AnaliseRede]:
    """Roda toda a análise e grava os arquivos. Devolve as análises por rede."""
    grafos, mapa = construirGrafos(carregarInteracoes(caminhoDados))
    analises = {nome: analisarRede(nome, grafos[nome], seeds) for nome in NOMES_GRAFOS}
    lista = [analises[n] for n in NOMES_GRAFOS]

    os.makedirs(pastaTex, exist_ok=True)
    arquivos = {
        "tab-pagerank.tex": tabelaPageRank(analises["consolidado"], mapa.logins, k),
        "tab-redes.tex": tabelaRedes(lista),
        "tab-comunidades.tex": tabelaComunidades(lista),
        "fig-volume.tex": figuraVolume(analises["consolidado"]),
    }
    for nome, conteudo in arquivos.items():
        with open(os.path.join(pastaTex, nome), "w", encoding="utf-8") as f:
            f.write(conteudo)
    for nome in NOMES_GRAFOS:
        exportarAnalise(nome, grafos[nome], analises[nome], mapa.logins, pastaGexf)
    return analises


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="python -m app.resultados",
        description="Gera as tabelas, o gráfico e os .gexf da análise (relatório, seção 6).",
    )
    p.add_argument("--dados", default=CAMINHO_INTERACOES)
    p.add_argument("--tex", default=PASTA_TEX, help=f"pasta dos .tex (padrão: {PASTA_TEX})")
    p.add_argument("--gexf", default=PASTA_GEXF, help=f"pasta dos .gexf (padrão: {PASTA_GEXF})")
    p.add_argument("--seeds", default=formatarSeeds(SEEDS_PADRAO), help="seeds do LPA (padrão: 0-9)")
    p.add_argument("-k", type=int, default=K_PADRAO, help="tamanho do top-k (padrão: 10)")
    args = p.parse_args(argv)
    try:
        analises = gerar(args.dados, args.tex, args.gexf, lerSeeds(args.seeds), args.k)
    except (ValueError, OSError) as e:
        print(f"erro: {e}", file=sys.stderr)
        return 1
    for a in analises.values():
        print(
            f"{a.nome:<12} ativos {len(a.ativos):>5}  componentes {len(a.componentes):>3}  "
            f"ρ vol {a.rhoVolume():.2f}  ρ pond {a.rhoPonderacao():.2f}  "
            f"comunidades {len(a.grupos):>3}  Q {a.lpa.q:.3f} [{a.lpa.qMin:.3f}, {a.lpa.qMax:.3f}]"
        )
    print(f"arquivos em {args.tex}/ e {args.gexf}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
