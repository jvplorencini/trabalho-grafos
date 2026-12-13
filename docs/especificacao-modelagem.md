# Especificação — Modelagem da Rede de Colaboração (Etapa 2)

Usa **obrigatoriamente** a biblioteca da Etapa 1. Vértice = usuário do GitHub; aresta = interação entre usuários.

## Princípio de direção (semântica única)

> **A aresta vai sempre do ator (quem realiza a ação) para o autor do artefato sobre o qual a ação é feita:** `(ator → autor)`.

Fixado pelo exemplo do enunciado (comentário de `u` numa issue de `v` → `(u,v)`). Interpretação:
- **Grau de entrada / PageRank alto** = usuário cujo trabalho **atrai** engajamento.
- **Grau de saída alto** = usuário **ativo** sobre o trabalho alheio.

## Tabela mestra de eventos → arestas

| Evento | Grafo | Origem `u` | Destino `v` | Peso | Condição |
|---|---|---|---|---|---|
| Comentário em issue/PR (aba conversa) | 1 · Discussões | autor do comentário | autor da issue/PR | 2 | `u ≠ v` |
| Fechamento de issue | 2 · Gerenciamento | quem fechou | autor da issue | 3 | `u ≠ v` |
| Abertura de issue | — | — | — | — | 1 participante → **sem aresta**; só registra autoria |
| Review/aprovação de PR | 3 · Revisão | revisor | autor do PR | 4 | `u ≠ v` |
| Merge de PR | 3 · Revisão | quem fez o merge | autor do PR | 5 | `u ≠ v` (self-merge descartado) |

**Grafo consolidado** = para cada par ordenado `(u,v)`, soma dos pesos de **todos** os eventos de todos os tipos.

Pontos não óbvios:
- **Abertura de issue não gera aresta** — a tabela de pesos do enunciado não tem peso para "abertura". Abrir só registra quem é o autor (o destino `v` dos demais eventos).
- **Abertura de PR também não gera aresta** — registra a autoria do PR (o destino `v` de comentários, reviews e merge daquele PR), igual à abertura de issue.
- **Fechamento/merge de PR ≠ fechamento de issue.** O Grafo 2 é só de **issues**. PR mesclado → Grafo 3 (merge, peso 5). PR fechado sem merge → **não modelado** (fora da lista de eventos do enunciado).

## Fontes de dados por grafo (e dedup)

PR é um tipo de issue no GitHub; os endpoints se sobrepõem. Separe por fonte e conte cada coisa **uma vez**:

- **Grafo 1** ← *issue comments* (issues + aba conversa de PRs). Peso 2.
- **Grafo 2** ← evento de **fechamento de issue** (`ClosedEvent` da timeline; ator = quem fechou). Peso 3. Ao coletar fechamentos, filtrar **só issues verdadeiras** — PR também é "issue" na API, e um PR mesclado dispara um `closed` que deve ir pro Grafo 3 (merge), **não** pro Grafo 2.
- **Grafo 3** ← *review submissions* (objeto review, qualquer estado) peso 4 **e** merges peso 5.
- **Dedup:** comentários inline de um review pertencem ao review (Grafo 3), **não** contam de novo como comentários do Grafo 1. Deduplicar por `id`.
- Issue reaberta/fechada várias vezes: contar **uma vez por `(issue, fechador)`** (decisão). Quem fecha duas issues diferentes do mesmo autor conta duas vezes.
- Review com vários estados do mesmo revisor no mesmo PR: cada review submetido acumula peso 4.

## Casos especiais

- **Self-interaction (`u == v`):** descartar **antes** de chamar `addEdge` (a biblioteca lançaria `SelfLoopError`). Comum: self-merge, comentar/fechar o próprio artefato.
- **Bots:** excluir (nem criar vértice). Critério: `__typename == "Bot"` no GraphQL (não confiar só no sufixo `[bot]`) **ou** login na lista `CONTAS_BOT` de `coleta/normalizacao.py`: o `scikit-learn-bot` é uma conta comum, que a API devolve como `User`. Documentar a lista observada. **No scikit-learn isso é crítico:** `scikit-learn-bot` é um dos maiores autores de issues e PRs — sem o filtro, dominaria o grafo.
- **Contas excluídas (`ghost`):** autor/ator `null` → descartar a interação.
- **Eventos multi-participante:** PR com vários revisores → uma aresta `(revisor → autor)` por revisor. @menções **não** geram aresta no modelo base (extensão possível).

## Registro canônico (desacopla coleta de modelagem)

```
Interacao(ator_login, destinatario_login, tipo, artefato_id, timestamp)
tipo ∈ {comentario, fechamento_issue, review, merge}
```
A modelagem = mapear `tipo → (grafo, peso)` e agregar. É o que os "testes de interpretação/transformação dos dados" exercitam.

## Mapa `índice ↔ login`

Atribuir um índice inteiro por usuário humano distinto (sem bots/ghost), consistente entre os 4 grafos. Guardar a correspondência nos dois sentidos (requisito da seção 3.4 do enunciado). O vetor `labels` do `exportToGEPHI` é exatamente esse mapa.

## Ordem obrigatória do pipeline

`AdjacencyMatrixGraph(numVertices)` **fixa o número de vértices na construção** — não dá para criar vértices sob demanda. Ordem:

1. Coletar e salvar eventos brutos (cache local, reprodutível).
2. Normalizar cada evento em `Interacao`.
3. Varrer tudo → conjunto de usuários distintos (já filtrando bots/ghost) → mapa `login ↔ índice`.
4. Instanciar os 4 grafos com `numVertices` = tamanho do mapa.
5. Percorrer os eventos aplicando a tabela mestra com `addOrAccumulate`.

## Ponte com a biblioteca: acumular peso

`addEdge` é idempotente e usa peso default `1.0` — sobrescreva na 1ª interação, some nas seguintes:

```python
def addOrAccumulate(g, u, v, w):
    if u == v:
        return
    if not g.hasEdge(u, v):
        g.addEdge(u, v)
        g.setEdgeWeight(u, v, w)              # sobrescreve o 1.0 default
    else:
        g.setEdgeWeight(u, v, g.getEdgeWeight(u, v) + w)
```

## Gancho para o relatório

`(ator → autor)` faz o PageRank destacar **autores que atraem engajamento**, não os *gatekeepers* (quem revisa/mescla/fecha). Rodar também no **grafo reverso** (ou olhar grau de saída) revela os mantenedores. Comparar os dois serve a "quem são os colaboradores estruturalmente importantes?" e a "distinguir volume de participação de importância estrutural".

## Repositório-alvo: scikit-learn/scikit-learn

**Escolhido.** `https://github.com/scikit-learn/scikit-learn`

Justificativa (satisfaz os critérios da seção 3.1 do enunciado):
- **Relevância:** ~62–63 mil estrelas (muito acima do mínimo de 5.000) e ~26 mil forks; projeto iniciado em 2007, no GitHub desde 2010 — referência de ML em Python.
- **Comunidade diversa:** milhares de autores de issues/PRs, com parcela grande de contribuidores externos (não-membros) → rede rica de interações.
- **Volume de interação:** média de ~5,8 comentários por issue e ~3,9 por PR; milhares de PRs mesclados; review de PR é parte central do fluxo (ótimo para o Grafo 3).
- **Disponibilidade de dados:** tudo público via API do GitHub.

**Período de análise:** **12 meses, de 2025-12-01 a 2026-11-30** (intervalo fixo → reprodutível, diferente de "últimos 12 meses"). O enunciado **não impõe** período, só exige declará-lo (seção 3.1). Um ciclo anual dá volume robusto sem o histórico completo (inviável). **Fallback:** se a coleta/rate-limit pesar, cortar para 6 meses (2026-06-01 a 2026-11-30).

Implicações práticas:
- A escala reforça a escolha de algoritmos **lineares** (PageRank + Label Propagation) sobre Girvan–Newman.
- **Bots são protagonistas** (ver Casos especiais): filtro de bots é obrigatório aqui.
- **Coleta:** token + GraphQL; filtrar eventos pela janela; tratar rate limit e paginação pesada; cache local para reprodutibilidade.

(Números aproximados, fim de 2026, de agregadores públicos — reconfirmar no próprio GitHub ao escrever o relatório.)

## Decisões fechadas desta etapa

- **Período:** 12 meses, 2025-12-01 a 2026-11-30 (fixo; fallback 6 meses se necessário).
- **Algoritmos:** PageRank + Label Propagation — ver `especificacao-algoritmos.md`.
