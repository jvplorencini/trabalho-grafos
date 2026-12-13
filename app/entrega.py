"""Monta o .zip da entrega final para o Canvas (#16).

Uso, da raiz do repositório:

    python -m app.entrega                      # PDF achado em relatorio/
    python -m app.entrega --pdf caminho/do/relatorio.pdf
    python -m app.entrega --help

O pacote contém, dentro de uma pasta trabalho-grafos/:

- todos os arquivos versionados no git (código, testes, dados normalizados,
  docs, fontes LaTeX e README), lidos da cópia de trabalho;
- os .gexf gerados na hora: saida/<rede>.gexf (aplicação),
  saida/analise/<rede>-{pagerank,comunidades,gephi}.gexf (resultados) e
  saida/demo/demo_*.gexf (demonstração da biblioteca);
- o relatório compilado, como relatorio/relatorio.pdf.

Por segurança, só entra o que o git versiona: o .env com o token, o cache
bruto da coleta (dados/brutos/) e arquivos soltos ficam de fora. O script
também confere que relatorio/gerado/ corresponde aos dados, para que os números
do PDF sejam os que o código reproduz.
"""

from __future__ import annotations

import argparse
import contextlib
import glob
import io
import os
import subprocess
import sys
import tempfile
import zipfile

PASTA_RAIZ_ZIP = "trabalho-grafos"
ZIP_PADRAO = "trabalho-grafos-entrega.zip"
PDF_NO_ZIP = "relatorio/relatorio.pdf"
NOMES_PROIBIDOS = {".env"}


class ErroEntrega(Exception):
    """Algo impede montar uma entrega completa e coerente."""


# ---------------------------------------------------------------------- #
# Arquivos do repositório
# ---------------------------------------------------------------------- #
def arquivosVersionados(raiz: str = ".") -> list[str]:
    """Caminhos (com /) dos arquivos versionados que existem na cópia de trabalho."""
    try:
        saida = subprocess.run(
            ["git", "ls-files", "-z"], cwd=raiz, capture_output=True, check=True
        ).stdout.decode("utf-8")
    except (OSError, subprocess.CalledProcessError) as e:
        raise ErroEntrega(f"não foi possível listar os arquivos do git: {e}") from e
    caminhos = [c for c in saida.split("\0") if c]
    # arquivo apagado e ainda não commitado: não existe para empacotar
    return sorted(c for c in caminhos if os.path.isfile(os.path.join(raiz, c)))


def alteracoesPendentes(raiz: str = ".") -> list[str]:
    """Arquivos versionados com alterações não commitadas (git status)."""
    try:
        saida = subprocess.run(
            ["git", "status", "--porcelain", "--untracked-files=no"],
            cwd=raiz, capture_output=True, check=True, text=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return []
    return [linha[3:] for linha in saida.splitlines() if linha.strip()]


def conferirSegredos(caminhos: list[str]) -> None:
    proibidos = [c for c in caminhos if os.path.basename(c) in NOMES_PROIBIDOS]
    if proibidos:
        raise ErroEntrega(f"arquivo com segredo versionado no git: {', '.join(proibidos)}")


def acharPdf(pasta: str = "relatorio") -> str:
    """O único .pdf de relatorio/ (o nome depende de onde foi compilado)."""
    pdfs = sorted(glob.glob(os.path.join(pasta, "*.pdf")))
    if len(pdfs) == 1:
        return pdfs[0]
    if not pdfs:
        raise ErroEntrega(
            f"nenhum PDF em {pasta}/: compile o relatório ou indique-o com --pdf"
        )
    raise ErroEntrega(
        f"mais de um PDF em {pasta}/ ({', '.join(os.path.basename(p) for p in pdfs)}): "
        "indique o certo com --pdf"
    )


# ---------------------------------------------------------------------- #
# Arquivos gerados
# ---------------------------------------------------------------------- #
def gerarSaidas(pasta: str, caminhoDados: str | None = None) -> str:
    """Gera os .gexf da entrega em pasta/saida e as tabelas em pasta/gerado.

    Devolve a pasta das tabelas, para comparar com relatorio/gerado/.
    """
    from app import demo, resultados
    from coleta.modelo import CAMINHO_INTERACOES, carregarInteracoes
    from grafos import AdjacencyListGraph, AdjacencyMatrixGraph
    from modelagem import construirGrafos, exportarGrafos

    dados = caminhoDados or CAMINHO_INTERACOES
    saida = os.path.join(pasta, "saida")
    grafos, mapa = construirGrafos(carregarInteracoes(dados))
    exportarGrafos(grafos, mapa, saida)

    pastaTex = os.path.join(pasta, "gerado")
    resultados.gerar(dados, pastaTex, os.path.join(saida, "analise"))

    pastaDemo = os.path.join(saida, "demo")
    os.makedirs(pastaDemo, exist_ok=True)
    with contextlib.redirect_stdout(io.StringIO()):  # a demo imprime muito
        for cls in (AdjacencyMatrixGraph, AdjacencyListGraph):
            demo.demonstrar(cls(5), pastaDemo)
    return pastaTex


def tabelasDesatualizadas(pastaNova: str, pastaRelatorio: str) -> list[str]:
    """Arquivos de pastaRelatorio que diferem dos recém-gerados (ou faltam)."""
    diferentes = []
    for caminho in sorted(glob.glob(os.path.join(pastaNova, "*.tex"))):
        nome = os.path.basename(caminho)
        atual = os.path.join(pastaRelatorio, nome)
        with open(caminho, encoding="utf-8") as f:
            novo = f.read()
        if not os.path.isfile(atual):
            diferentes.append(nome)
            continue
        with open(atual, encoding="utf-8") as f:
            if f.read() != novo:
                diferentes.append(nome)
    return diferentes


# ---------------------------------------------------------------------- #
# Montagem
# ---------------------------------------------------------------------- #
def montar(
    destino: str = ZIP_PADRAO,
    pdf: str | None = None,
    raiz: str = ".",
    caminhoDados: str | None = None,
) -> dict[str, int]:
    """Monta o .zip e devolve quantos arquivos entraram de cada tipo."""
    arquivos = arquivosVersionados(raiz)
    conferirSegredos(arquivos)
    if pdf is None:
        pdf = acharPdf(os.path.join(raiz, "relatorio"))
    elif not os.path.isfile(pdf):
        raise ErroEntrega(f"PDF não encontrado: {pdf}")

    with tempfile.TemporaryDirectory() as tmp:
        pastaTex = gerarSaidas(tmp, caminhoDados)
        if caminhoDados is None:
            velhas = tabelasDesatualizadas(pastaTex, os.path.join(raiz, "relatorio", "gerado"))
            if velhas:
                raise ErroEntrega(
                    "relatorio/gerado/ não corresponde aos dados "
                    f"({', '.join(velhas)}): rode python -m app.resultados, "
                    "recompile o PDF e commite"
                )
        gerados = sorted(
            os.path.relpath(c, tmp).replace(os.sep, "/")
            for c in glob.glob(os.path.join(tmp, "saida", "**", "*.gexf"), recursive=True)
        )

        os.makedirs(os.path.dirname(os.path.abspath(destino)), exist_ok=True)
        provisorio = destino + ".parcial"
        with zipfile.ZipFile(provisorio, "w", zipfile.ZIP_DEFLATED) as z:
            for c in arquivos:
                z.write(os.path.join(raiz, c), f"{PASTA_RAIZ_ZIP}/{c}")
            for c in gerados:
                z.write(os.path.join(tmp, c), f"{PASTA_RAIZ_ZIP}/{c}")
            z.write(pdf, f"{PASTA_RAIZ_ZIP}/{PDF_NO_ZIP}")
        os.replace(provisorio, destino)  # sem .zip pela metade se algo falhar
    return {"versionados": len(arquivos), "gexf": len(gerados), "pdf": 1}


def resumo(destino: str) -> str:
    """Confere o conteúdo do .zip contra a lista da issue #16."""
    with zipfile.ZipFile(destino) as z:
        nomes = [n.split("/", 1)[1] for n in z.namelist()]

    def tem(prefixo: str, sufixo: str = "") -> int:
        return sum(1 for n in nomes if n.startswith(prefixo) and n.endswith(sufixo))

    itens = [
        ("Código da biblioteca e da aplicação", tem("grafos/", ".py") + tem("app/", ".py")),
        ("Coleta e modelagem", tem("coleta/", ".py") + tem("modelagem/", ".py")),
        ("Algoritmos", tem("analise/", ".py")),
        ("Testes", tem("tests/", ".py")),
        ("Dados normalizados", tem("dados/")),
        ("Grafos exportados para o Gephi", tem("saida/", ".gexf")),
        ("Relatório em PDF", tem(PDF_NO_ZIP)),
        ("Fontes LaTeX", tem("relatorio/", ".tex") + tem("relatorio/", ".bib")),
        ("README", tem("README.md")),
    ]
    linhas = [f"{destino} ({os.path.getsize(destino) / 1024:.0f} KiB, {len(nomes)} arquivos)"]
    for nome, n in itens:
        linhas.append(f"  [{'x' if n else ' '}] {nome}: {n}")
    return "\n".join(linhas)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="python -m app.entrega",
        description="Monta o .zip da entrega final (código, dados, .gexf, relatório e README).",
    )
    p.add_argument("--pdf", help="relatório compilado (padrão: o único .pdf em relatorio/)")
    p.add_argument("-o", "--saida", default=ZIP_PADRAO, help=f"arquivo .zip (padrão: {ZIP_PADRAO})")
    args = p.parse_args(argv)

    pendentes = alteracoesPendentes()
    if pendentes:
        print(
            "aviso: há alterações não commitadas, que entram no .zip como estão:\n  "
            + "\n  ".join(pendentes),
            file=sys.stderr,
        )
    try:
        montar(args.saida, args.pdf)
    except (ErroEntrega, ValueError, OSError) as e:
        print(f"erro: {e}", file=sys.stderr)
        return 1
    print(resumo(args.saida))
    return 0


if __name__ == "__main__":
    sys.exit(main())
