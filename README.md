# Trabalho Prático — Teoria de Grafos e Computabilidade (2026/2)

Biblioteca própria de grafos + análise de rede de colaboração do GitHub
(repositório-alvo: **scikit-learn/scikit-learn**). PUC Minas, Prof. Gabriel Fonseca.

> **Restrição do enunciado:** é proibido usar bibliotecas prontas de grafos
> (NetworkX, JGraphT etc.). HTTP, dados, testes e visualização são permitidos
> desde que não substituam o que foi pedido.

## Integrantes

- Nome 1 — responsabilidade
- Nome 2 — responsabilidade
- ... (o relatório final deve explicitar a contribuição individual de cada um)

## Estrutura

```
trabalho-grafos/
├── grafos/                       # biblioteca (Etapa 1) — pacote "grafos" (NÃO "graphlib": colide com a stdlib)
│   ├── exceptions.py             # ✅ pronto
│   ├── abstract_graph.py         # ✅ pronto (API comum + invariantes)
│   ├── adjacency_matrix_graph.py # ⬜ stub — implementar métodos marcados com TODO
│   └── adjacency_list_graph.py   # ⬜ stub — implementar métodos marcados com TODO
├── app/
│   └── demo.py                   # ⬜ stub — demonstração de toda a API
├── tests/
│   └── test_graphs.py            # ✅ testes-alvo (TDD) — rodam nas duas representações
├── docs/                         # especificações de design (ler antes de implementar)
│   ├── planejamento.md
│   ├── especificacao-biblioteca.md
│   ├── especificacao-modelagem.md
│   └── especificacao-algoritmos.md
├── requirements.txt
└── .gitignore
```

## Como rodar

Requer **Python 3.9+**.

```bash
# (opcional) ambiente virtual
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate

pip install -r requirements.txt

# testes (da raiz do repositório)
pytest -q

# demonstração (depois de implementada)
python -m app.demo
```

Os testes seguem **TDD**: já descrevem o comportamento esperado e **falham**
enquanto as classes concretas são stubs. A meta é deixar tudo verde
implementando os métodos marcados com `TODO`.

## Convenções

- **Métodos públicos em `camelCase`** (nomes literais do enunciado); arquivos de
  módulo em `snake_case`.
- Grafo **simples e direcionado**: sem laços, sem arestas múltiplas.
- As decisões de design estão em `docs/` — leia antes de codar.

## Tarefas abertas (para dividir)

Etapa 1:
- [ ] `AdjacencyMatrixGraph`: `_putEdge`, `_deleteEdge`, graus, sucessores/predecessores, pesos
- [ ] `AdjacencyListGraph`: idem (manter `_adj` e `_pred` consistentes)
- [ ] `app/demo.py`: exercitar toda a API nas duas representações + exportar GEXF
- [ ] Ampliar testes (casos-limite extras) e deixar a suíte verde

Etapa 2 (depois): coletor do GitHub (GraphQL + cache), construção dos 4 grafos,
PageRank + Label Propagation, análise no Gephi, relatório SBC. Ver `docs/`.

## Git / GitHub Classroom

O histórico é usado para avaliar a contribuição individual — façam commits
**reais e distribuídos** por todos os integrantes (nada de um único "dump").

```bash
git init
git add .
git commit -m "Base do projeto: biblioteca (núcleo) + specs + testes"
git remote add origin <URL-do-repositorio-do-Classroom>
git push -u origin main
```
