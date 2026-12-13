"""Testes do empacotamento da entrega (app/entrega.py).

    pytest -q tests/test_entrega.py
"""

import os
import shutil
import subprocess
import zipfile

import pytest

from app import entrega
from app.entrega import (
    ErroEntrega,
    acharPdf,
    arquivosVersionados,
    conferirSegredos,
    montar,
    tabelasDesatualizadas,
)

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXEMPLO = os.path.join(RAIZ, "tests", "dados", "interacoes_exemplo.csv")

precisaGit = pytest.mark.skipif(shutil.which("git") is None, reason="git não instalado")


def _escrever(caminho, texto="x"):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, "w", encoding="utf-8") as f:
        f.write(texto)
    return caminho


# ---------------------------------------------------------------------- #
# Partes
# ---------------------------------------------------------------------- #
def test_acha_o_unico_pdf(tmp_path):
    pasta = str(tmp_path)
    with pytest.raises(ErroEntrega):
        acharPdf(pasta)
    pdf = _escrever(os.path.join(pasta, "Relatorio Final.pdf"))
    assert acharPdf(pasta) == pdf
    _escrever(os.path.join(pasta, "outro.pdf"))
    with pytest.raises(ErroEntrega):  # ambíguo: pede --pdf
        acharPdf(pasta)


def test_recusa_env_versionado():
    conferirSegredos(["README.md", ".env.exemplo", "app/etapa2.py"])
    with pytest.raises(ErroEntrega):
        conferirSegredos(["README.md", ".env"])
    with pytest.raises(ErroEntrega):
        conferirSegredos(["coleta/.env"])


def test_tabelas_desatualizadas(tmp_path):
    nova = os.path.join(str(tmp_path), "nova")
    atual = os.path.join(str(tmp_path), "atual")
    for nome in ("a.tex", "b.tex", "c.tex"):
        _escrever(os.path.join(nova, nome), nome)
    _escrever(os.path.join(atual, "a.tex"), "a.tex")
    _escrever(os.path.join(atual, "b.tex"), "mudou")
    assert tabelasDesatualizadas(nova, atual) == ["b.tex", "c.tex"]


@precisaGit
def test_so_entram_arquivos_versionados(tmp_path):
    repo = str(tmp_path)
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    _escrever(os.path.join(repo, "a.py"))
    _escrever(os.path.join(repo, "pasta", "b.py"))
    _escrever(os.path.join(repo, ".env"), "GITHUB_TOKEN=segredo")
    _escrever(os.path.join(repo, "solto.txt"))
    subprocess.run(["git", "add", "a.py", "pasta/b.py"], cwd=repo, check=True)
    assert arquivosVersionados(repo) == ["a.py", "pasta/b.py"]


def test_fora_de_um_repositorio_git_falha(tmp_path, monkeypatch):
    def semGit(*args, **kwargs):
        raise OSError("git não encontrado")

    monkeypatch.setattr(entrega.subprocess, "run", semGit)
    with pytest.raises(ErroEntrega):
        arquivosVersionados(str(tmp_path))


# ---------------------------------------------------------------------- #
# Pacote completo (sobre o repositório, com os dados de exemplo)
# ---------------------------------------------------------------------- #
@pytest.fixture
def pacote(tmp_path):
    if shutil.which("git") is None or not os.path.isdir(os.path.join(RAIZ, ".git")):
        pytest.skip("precisa do repositório git")
    pdf = _escrever(os.path.join(str(tmp_path), "relatorio.pdf"), "%PDF-1.5 teste")
    destino = os.path.join(str(tmp_path), "saida", "entrega.zip")
    contagem = montar(destino, pdf=pdf, raiz=RAIZ, caminhoDados=EXEMPLO)
    with zipfile.ZipFile(destino) as z:
        nomes = z.namelist()
        pdfNoZip = z.read(f"{entrega.PASTA_RAIZ_ZIP}/{entrega.PDF_NO_ZIP}")
    return destino, contagem, nomes, pdfNoZip


def test_pacote_tem_tudo_dentro_de_uma_pasta(pacote):
    destino, contagem, nomes, pdfNoZip = pacote
    assert all(n.startswith(entrega.PASTA_RAIZ_ZIP + "/") for n in nomes)
    relativos = {n.split("/", 1)[1] for n in nomes}
    for esperado in (
        "README.md",
        "requirements.txt",
        "grafos/abstract_graph.py",
        "analise/pagerank.py",
        "analise/label_propagation.py",
        "coleta/coletor.py",
        "dados/interacoes.csv",
        "relatorio/main.tex",
        "relatorio/relatorio.pdf",
        "saida/consolidado.gexf",
        "saida/analise/consolidado-comunidades.gexf",
        "saida/demo/demo_AdjacencyListGraph.gexf",
    ):
        assert esperado in relativos, esperado
    assert pdfNoZip == b"%PDF-1.5 teste"
    assert contagem["gexf"] == 4 + 12 + 2  # redes + análise + demo
    assert len(nomes) == len(set(nomes))
    assert not os.path.exists(destino + ".parcial")


def test_pacote_sem_segredos_nem_brutos(pacote):
    _, _, nomes, _ = pacote
    relativos = [n.split("/", 1)[1] for n in nomes]
    assert ".env" not in [os.path.basename(n) for n in relativos]
    assert not any(n.startswith("dados/brutos/") for n in relativos)
    assert not any("__pycache__" in n or n.endswith(".pyc") for n in relativos)


def test_gexf_do_pacote_sao_validos(pacote):
    destino, _, nomes, _ = pacote
    with zipfile.ZipFile(destino) as z:
        for n in nomes:
            if n.endswith(".gexf"):
                assert b"<gexf" in z.read(n), n


def test_pdf_inexistente_nao_gera_zip(tmp_path):
    destino = os.path.join(str(tmp_path), "entrega.zip")
    with pytest.raises(ErroEntrega):
        montar(destino, pdf=os.path.join(str(tmp_path), "nao-existe.pdf"), raiz=RAIZ)
    assert not os.path.exists(destino)


def test_main_com_pdf_inexistente_retorna_erro(tmp_path):
    destino = os.path.join(str(tmp_path), "entrega.zip")
    assert entrega.main(["--pdf", os.path.join(str(tmp_path), "x.pdf"), "-o", destino]) == 1
