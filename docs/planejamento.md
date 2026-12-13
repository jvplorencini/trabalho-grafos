# Planejamento — Trabalho Prático de Grafos (2026/2)

**Disciplina:** Teoria de Grafos e Computabilidade — Prof. Gabriel Fonseca
**Tema:** Biblioteca de Grafos + Análise de Redes de Colaboração no GitHub
**Linguagem:** Python (única para as duas etapas — a biblioteca da Etapa 1 é reusada na Etapa 2)
**Relatório:** artigo no template SBC (Overleaf), 7–15 páginas

> Roadmap e índice. O detalhe de design está em três documentos:
> - **`especificacao-biblioteca.md`** — Etapa 1 (classes, API, representações, GEXF).
> - **`especificacao-modelagem.md`** — Etapa 2 (direção/peso das arestas, dedup, casos especiais, pipeline, repositório-alvo, período).
> - **`especificacao-algoritmos.md`** — Etapa 2 (PageRank + Label Propagation, modularidade).

## Ordem de ataque

1. ✔ Design e documentação da biblioteca (Etapa 1)
2. ✔ Design e documentação da modelagem (Etapa 2)
3. ✔ Repositório escolhido (scikit-learn) + período definido (12 meses)
4. ✔ Design e documentação dos dois algoritmos
5. ⬜ Implementar a biblioteca + demo + testes ← **em andamento**
6. ⬜ Implementar coletor (GraphQL + cache local)
7. ⬜ Construir os 4 grafos + exportar para Gephi
8. ⬜ Implementar e aplicar os algoritmos + análise no Gephi
9. ⬜ Relatório (escrever em paralelo desde o início)

> Regra de ouro: toda decisão de modelagem/implementação é anotada no relatório **no momento em que é tomada**.

## Decisões fixadas

- Linguagem: Python; métodos públicos em `camelCase` (nomes literais do enunciado); arquivos de módulo em `snake_case` (convenção de import do Python).
- Biblioteca: invariantes na base (*template method*); matriz com existência+peso separados; lista com índice reverso `_pred`; `removeEdge` inexistente lança exceção; auxiliares `getSuccessors`/`getPredecessors`. Pacote chamado `grafos` (não `graphlib`, que colide com a stdlib).
- Exportação: GEXF 1.2draft, com `labels` opcionais (= mapa índice↔login na Etapa 2).
- Direção das arestas: `(ator → autor)`. Pesos 2/3/4/5 acumulados por frequência. Abertura de issue/PR não gera aresta. Bots e `ghost` excluídos; self-interações descartadas.
- Repositório-alvo: scikit-learn/scikit-learn (justificativa em `especificacao-modelagem.md`).
- Período de análise: 12 meses, 2025-12-01 a 2026-11-30 (fixo; fallback 6 meses se a coleta pesar).
- Algoritmos: PageRank (ponderado, direcionado) + Label Propagation (ponderado); avaliação por modularidade `Q`.

## A confirmar (grupo/professor)

- Nada pendente (GEXF 1.2draft confirmado; ver `especificacao-biblioteca.md`).

## Processo de equipe e entrega

- Grupos de até 5; todos contribuem; responsabilidades individuais explicitadas.
- Versionamento no **GitHub Classroom** (histórico usado p/ avaliar contribuição individual) → commits reais e distribuídos.
- Entrega: `.zip`/`.rar` no Canvas até 23h59 (código da biblioteca, código de coleta/análise, 2 algoritmos, testes, dados/scripts, grafos Gephi, PDF + fontes LaTeX, README). Dois prazos (Etapa 1 e Etapa 2) no Canvas.
- Apresentação: todos participam e sabem explicar qualquer parte.

## Restrição-chave

Proibido usar bibliotecas prontas de grafos (NetworkX, JGraphT…). Permitidas: HTTP, tratamento de dados, testes, visualização — desde que **não substituam** o que foi pedido.
