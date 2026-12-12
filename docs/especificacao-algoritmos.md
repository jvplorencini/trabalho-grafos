# Especificação — Algoritmos de Análise (Etapa 2)

Dois algoritmos da literatura, **implementados do zero** sobre a biblioteca da Etapa 1 (sem libs de grafos), usando `getSuccessors` / `getPredecessors` / `getEdgeWeight`.

**Par escolhido: PageRank (ponderado, direcionado) + Label Propagation (ponderado).**
Justificativa: ambos são **lineares** (escalam na rede do scikit-learn), usam os **pesos** de forma nativa (permitem discutir "como a ponderação altera os resultados"), são implementáveis do zero sobre a API, e respondem perguntas **diferentes** — ranking de importância × estrutura de comunidades.

> **Grau × força (atenção):** `getVertexInDegree`/`getVertexOutDegree` retornam **contagem** de arestas. PageRank e modularidade usam a **força** (soma dos pesos incidentes) — grandezas diferentes; não trocar uma pela outra.

> **`getEdgeWeight` lança exceção:** `getEdgeWeight(u,v)` dá `EdgeNotFoundError` se a aresta não existe. Ao somar as duas direções `(u,v)` e `(v,u)`, **proteja cada uma com `hasEdge`**. Helper único, reusado no LPA e na modularidade:
> ```python
> def pesoNaoDirecionado(g, u, v):
>     p = 0.0
>     if g.hasEdge(u, v): p += g.getEdgeWeight(u, v)
>     if g.hasEdge(v, u): p += g.getEdgeWeight(v, u)
>     return p
> ```

---

## 1. PageRank ponderado e direcionado

**O que calcula:** distribuição estacionária de um "surfista aleatório"; `PR(v)` = importância estrutural do usuário.

**Fit com o modelo:** com `(ator → autor)`, concentra em **autores que atraem engajamento**. Rodar também no **grafo reverso** → revela os *gatekeepers* (quem revisa/mescla/fecha).

**Algoritmo (iteração de potência):**
```
d = 0.85 ; PR[v] = 1/N para todo v
Wout[u] = soma de getEdgeWeight(u, x) sobre getSuccessors(u)   # força de saída; pré-calcular
repetir:
    dangling = soma de PR[u] onde Wout[u] == 0
    para cada v:
        entrada = soma, sobre u em getPredecessors(v),
                  de PR[u] * getEdgeWeight(u, v) / Wout[u]
        PRnovo[v] = (1 - d)/N + d * (dangling/N + entrada)
    até ||PRnovo - PR||₁ < 1e-8   (ou 100 iterações)
```
`Wout[u]` é a **força de saída** (soma dos pesos), não `getVertexOutDegree` (contagem). Aqui `getEdgeWeight` é seguro sem `hasEdge`: `x ∈ getSuccessors(u)` e `u ∈ getPredecessors(v)` garantem que a aresta existe.

**API usada:** `getPredecessors(v)` (soma de entrada), `getEdgeWeight`, `getSuccessors` (pré-cálculo de `Wout`), `getVertexCount`.

**Casos de borda:** nós *dangling* (sem saída, `Wout = 0`) — redistribuir a massa, senão "vaza" probabilidade; grafo desconexo é OK; sem laços/peso-zero por construção; conferir que `Σ PR ≈ 1`.

**Complexidade:** O(k·(V+E)), k ≈ dezenas de iterações.

**Parâmetros a documentar:** `d = 0.85`; `epsilon = 1e-8`; tratamento de dangling; rodar versão **ponderada vs não-ponderada** (responde "como a ponderação altera os resultados").

**Decisões da implementação** (`analise/pagerank.py`):
- Iteração de potência a partir de `1/N`; padrões `d = 0.85`, `epsilon = 1e-8`, `maxIteracoes = 100`; parada pela diferença L1.
- As transições `w(u,v)/Wout[u]` são pré-calculadas **uma vez**, percorrendo as arestas com `getSuccessors`. Assim cada iteração custa O(V + E) também na matriz (onde `getPredecessors` é O(V) por chamada).
- *Dangling* (`Wout = 0`, inclusive quando todas as saídas têm peso 0) distribui o PageRank igualmente entre todos os vértices.
- `ponderado=False` trata todo peso como 1. Pesos negativos são rejeitados (`ValueError`).
- `pageRankDetalhado(g, ...)` devolve também quantas iterações foram feitas e se convergiu — reportar no relatório.
- `grafoReverso(g)` devolve um grafo novo, da mesma classe, com as arestas invertidas e os mesmos pesos (arestas e vértices).
- `ranking(valores, k)` dá o top-k em ordem decrescente; empate pelo menor índice (resultado determinístico).
- Grafo sem vértices devolve `[]`.

**Citação:** Page, Brin, Motwani & Winograd, *The PageRank Citation Ranking: Bringing Order to the Web* (1999).

---

## 2. Label Propagation ponderado

**O que calcula:** rótulos de comunidade; cada nó adota o rótulo de maior peso entre os vizinhos.

**Fit com o modelo:** comunidade de colaboração não tem direção → tratar o grafo como **não-direcionado ponderado** (`getSuccessors ∪ getPredecessors`). Como podem existir `(u,v)` e `(v,u)` com pesos diferentes, usar `pesoNaoDirecionado(g, u, v)` (soma das duas direções, com guarda de `hasEdge`).

> **Vizinhança = união sem repetição.** Um nó que é sucessor **e** predecessor de `v` deve aparecer **uma vez** só; `pesoNaoDirecionado` já soma as duas direções. Montar `vizinhos(v) = set(getSuccessors(v)) | set(getPredecessors(v))` antes de iterar — iterar as duas listas separadas contaria esse nó em dobro.

**Algoritmo (atualização assíncrona):**
```
label[v] = v para todo v                 # cada um começa sozinho
repetir (ordem aleatória dos nós):
    para cada v:
        para cada u em vizinhos(v):      # união sem repetição
            votos[label[u]] += pesoNaoDirecionado(g, v, u)
        se label[v] está entre os mais votados: mantém
        senão: label[v] = sorteio entre os mais votados
até nenhum nó mudar   (ou máx. de iterações)
comunidades = grupos de nós com o mesmo label
```

**API usada:** `getSuccessors` + `getPredecessors` (vizinhança); `hasEdge` + `getEdgeWeight` (via `pesoNaoDirecionado`).

**Casos de borda / cuidados:** não-determinístico (ordem + empate) → **fixar seed** para reprodutibilidade e rodar várias vezes; atualização **assíncrona** evita oscilação; pode colapsar em uma comunidade gigante ou em muitos singletons — reportar e discutir.

**Complexidade:** O(k·E), quase linear → aguenta a rede grande.

**Parâmetros a documentar:** vizinhança não-direcionada (pesos somados, sem repetição); update assíncrono; seed; critério de desempate.

**Decisões da implementação** (`analise/label_propagation.py`):
- Desempate: o rótulo atual é **mantido** se estiver entre os mais votados; senão sorteia-se um dos mais votados. Sem essa regra, um vértice empatado troca de lado a cada rodada e o algoritmo nunca para antes do limite. Garante o critério de parada do artigo (todo vértice tem um rótulo de peso máximo na vizinhança).
- Nova ordem aleatória dos vértices a cada rodada; todos os sorteios usam `random.Random(seed)`. Padrão: `seed=42`, `maxIteracoes=100`.
- Rótulos devolvidos renumerados para `0..k-1` na ordem de aparição (vértice 0 → comunidade 0).
- `labelPropagationMelhorDe(g, seeds)` roda uma vez por seed e fica com a execução de maior modularidade. É uma escolha nossa: Raghavan et al. propõem *agregar* as execuções (vértices na mesma comunidade em todas), não escolher pela modularidade.
- `labelPropagationDetalhado(g, ...)` devolve também quantas rodadas foram feitas e se convergiu (ou parou em `maxIteracoes`) — reportar no relatório.
- Modularidade de grafo sem arestas (`m = 0`) é indefinida; por convenção retorna `0.0`.

**Citação:** Raghavan, Albert & Kumara, *Near linear time algorithm to detect community structures in large-scale networks*, Phys. Rev. E 76, 036106 (2007).

---

## Avaliação: modularidade Q

Para **quantificar** a qualidade das comunidades do LPA (e comparar runs/seeds) — é só uma fórmula, não um terceiro algoritmo. Forma geral (sobre pares ordenados):

`Q = (1/2m) · Σ_ij [ A_ij − k_i·k_j/(2m) ] · δ(c_i, c_j)`

Usar o **mesmo grafo não-direcionado do LPA**: `A_ij = pesoNaoDirecionado(g, i, j)`; `k_i` = **força** do nó `i` = soma dos pesos incidentes (**entrada + saída**), **não** `getVertex*Degree`; `m` = ½·Σ_i k_i.

> **Forma por comunidade (recomendada na implementação).** A forma geral mistura pares ordenados e não-direcionados — fácil errar o fator 2. Equivalente e sem essa armadilha:
> `Q = Σ_c [ L_c / m − (D_c / 2m)² ]`
> - `L_c` = soma dos pesos **não-direcionados** das arestas **internas** à comunidade `c` (cada par `{i,j}` **uma vez**, via `pesoNaoDirecionado`).
> - `D_c` = Σ_{i ∈ c} k_i (soma das forças dos nós de `c`).
> - `m` = soma dos pesos sobre pares únicos = ½·Σ_i k_i.
>
> Somar `L_c` só sobre **arestas existentes** (não todos os pares) → evita O(V²).

Dá um número objetivo para sustentar "as comunidades são coesas". Variante direcionada: Leicht–Newman (se optar por manter a direção).

## Como cada pergunta do enunciado é respondida

- **Quem é estruturalmente importante?** → PageRank top-k (grafo normal = autores que atraem; grafo reverso = gatekeepers).
- **Existem comunidades isoladas?** → comunidades do LPA + modularidade `Q`.
- **Quem conecta grupos?** → nós cujos vizinhos caem em comunidades diferentes (ponte entre labels do LPA). *Ponto mais fraco do par* — betweenness responderia de forma mais direta.
- **Como a ponderação altera os resultados?** → comparar PageRank ponderado vs não-ponderado.
- **Como varia entre as redes?** → rodar os dois algoritmos nos Grafos 1, 2, 3 e no consolidado e comparar.

## Distinção que o enunciado cobra

Volume de participação (grau bruto / nº de interações) **≠** importância estrutural (PageRank, posição de ponte). Mostrar casos em que diferem é material central da discussão.
