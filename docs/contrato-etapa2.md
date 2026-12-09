# Contrato entre as partes da Etapa 2

> **Rascunho para discussão do grupo.** Define o que cada parte entrega para a
> seguinte, para que cada um possa trabalhar e testar sem esperar o outro.
> Mudou algo aqui? Avise os outros dois e atualize este arquivo no mesmo PR.

Detalhes de modelagem em `especificacao-modelagem.md`; dos algoritmos em
`especificacao-algoritmos.md`.

## Visão geral do pipeline

```
 André (#7, #8)              Filipe (#9)                  Filipe (#10) / João (#11)      João (#12)
 ──────────────              ───────────                  ─────────────────────────      ──────────
 API do GitHub      ──▶   dados/interacoes.csv   ──▶   4 grafos + mapa de logins   ──▶   pageRank(g)          ──▶  app de terminal
 (cache em dados/brutos/)  (já filtrado e            (biblioteca da Etapa 1)            labelPropagation(g)       (python -m app.analise)
                           deduplicado)
```

| Fronteira | Quem entrega | Quem consome | Artefato |
|---|---|---|---|
| 1 | André | Filipe, João | `dados/interacoes.csv` + `carregarInteracoes()` |
| 2 | Filipe | Filipe, João | `construirGrafos()` → grafos + `MapaUsuarios` |
| 3 | Filipe, João | João | `pageRank()`, `labelPropagation()`, `modularidade()` |

## Organização dos pacotes

```
coleta/                 # André
├── coletor.py          # chamadas GraphQL, paginação, rate limit, cache em dados/brutos/
├── normalizacao.py     # eventos brutos -> Interacao (filtros e dedup)
└── modelo.py           # Interacao, TIPOS, carregarInteracoes(), salvarInteracoes()
modelagem/              # Filipe
└── construcao.py       # PESOS, MapaUsuarios, construirGrafos(), exportarGrafos()
analise/
├── pagerank.py         # Filipe
└── label_propagation.py# João (pronto)
app/
└── analise.py          # João: aplicação de terminal
```

Convenções da Etapa 1 continuam: funções e métodos em `camelCase`, nenhuma
biblioteca de grafos, token do GitHub só em `.env` (variável `GITHUB_TOKEN`).

---

## Fronteira 1 — Interações normalizadas (André → todos)

### Arquivo `dados/interacoes.csv`

UTF-8, separador vírgula, com cabeçalho. **Uma linha = uma interação já válida.**

| Coluna | Tipo | Exemplo | Regra |
|---|---|---|---|
| `evento_id` | texto | `IC_kwDOAAzd1s5...` | id do GitHub (node id) do comentário/review/evento; **único** no arquivo |
| `tipo` | texto | `comentario` | um de: `comentario`, `fechamento_issue`, `review`, `merge` |
| `ator` | texto | `ogrisel` | login de quem fez a ação |
| `destinatario` | texto | `glemaitre` | login do autor da issue/PR |
| `artefato_id` | texto | `issue/31200` ou `pr/31234` | tipo do artefato + número |
| `timestamp` | texto | `2026-03-14T18:22:05Z` | ISO 8601 em UTC |

Exemplo:
```csv
evento_id,tipo,ator,destinatario,artefato_id,timestamp
IC_kwDOAAzd1s5aaa,comentario,ogrisel,glemaitre,issue/31200,2026-03-14T18:22:05Z
PRR_kwDOAAzd1s6bbb,review,glemaitre,lesteve,pr/31234,2026-03-15T09:10:00Z
ME_lADOAAzd1s6ccc,merge,glemaitre,lesteve,pr/31234,2026-03-16T11:00:00Z
CE_lADOAAzd1s6ddd,fechamento_issue,lesteve,thomasjpfan,issue/31100,2026-03-17T08:30:00Z
```

### Garantias de quem gera o arquivo (André)

O arquivo **já sai pronto para virar grafo** — quem consome não filtra nada:

- [ ] só eventos dentro do período **2025-12-01 a 2026-11-30** (pelo `timestamp`);
- [ ] **sem bots** (`__typename == "Bot"`) e **sem contas excluídas** (`ghost`/`null`), nem como ator nem como destinatário;
- [ ] **sem self-interações** (`ator != destinatario` em toda linha);
- [ ] **deduplicado**: `evento_id` único; comentários inline de review não aparecem como `comentario`; `closed` de PR mesclado não aparece como `fechamento_issue`; fechamento repetido da mesma issue conta **uma vez por par** `(ator, destinatario)`;
- [ ] `fechamento_issue` só para issues (`artefato_id` começa com `issue/`); `review` e `merge` só para PRs (`pr/`).

Também gerar **`dados/coleta_meta.json`** (para o relatório):
```json
{
  "repositorio": "scikit-learn/scikit-learn",
  "periodo": ["2025-12-01", "2026-11-30"],
  "coletado_em": "2026-12-15T20:00:00Z",
  "total_por_tipo": {"comentario": 0, "fechamento_issue": 0, "review": 0, "merge": 0},
  "descartados": {"bot": 0, "ghost": 0, "self": 0, "duplicado": 0},
  "bots_encontrados": ["scikit-learn-bot", "..."]
}
```

### Código (`coleta/modelo.py`)

```python
TIPOS = ("comentario", "fechamento_issue", "review", "merge")

@dataclass(frozen=True)
class Interacao:
    eventoId: str
    tipo: str            # um de TIPOS
    ator: str
    destinatario: str
    artefatoId: str
    timestamp: str

def carregarInteracoes(caminho: str = "dados/interacoes.csv") -> list[Interacao]: ...
def salvarInteracoes(interacoes: list[Interacao], caminho: str) -> None: ...
```
`carregarInteracoes` valida as garantias acima e lança `ValueError` (com o número
da linha) se alguma for violada — assim um arquivo ruim falha cedo.

---

## Fronteira 2 — Grafos (Filipe → Filipe, João)

### Pesos e grafo de destino (`modelagem/construcao.py`)

```python
PESOS = {"comentario": 2, "fechamento_issue": 3, "review": 4, "merge": 5}

GRAFO_DO_TIPO = {
    "comentario": "discussoes",
    "fechamento_issue": "issues",
    "review": "revisao",
    "merge": "revisao",
}
NOMES_GRAFOS = ("discussoes", "issues", "revisao", "consolidado")
```
Toda interação entra no seu grafo **e** no `consolidado`.

### Mapa de usuários

```python
@dataclass
class MapaUsuarios:
    logins: list[str]          # logins[i] = login do vértice i
    indice: dict[str, int]     # indice[login] = i

def construirMapa(interacoes: list[Interacao]) -> MapaUsuarios: ...
```
- Vértices = todos os logins que aparecem como `ator` ou `destinatario`.
- Ordem **alfabética, sem diferenciar maiúsculas** (`sorted(..., key=str.lower)`):
  determinística, então a mesma coleta sempre gera os mesmos índices.
- **O mesmo mapa vale para os 4 grafos** (mesmo `numVertices`). Um usuário que só
  comenta existe no grafo de revisão como vértice isolado — isso é esperado.

### Construção

```python
def construirGrafos(
    interacoes: list[Interacao], cls=AdjacencyListGraph
) -> tuple[dict[str, AbstractGraph], MapaUsuarios]: ...
```
- Retorna `grafos` com as chaves de `NOMES_GRAFOS`.
- Peso da aresta `(u, v)` = soma de `PESOS[tipo]` de todas as interações `u → v`
  daquele grafo (`addOrAccumulate` de `especificacao-modelagem.md`).
- Peso de vértice: **0.0** (default da biblioteca) — não é usado.
- `cls` permite testar com as duas representações; na rede real usar a **lista**
  (a matriz de alguns milhares de vértices ocupa memória quadrática).

### Exportação

```python
def exportarGrafos(grafos, mapa, pasta: str = "saida") -> list[str]:
    """Grava pasta/<nome>.gexf para cada grafo, com labels=mapa.logins."""
```

---

## Fronteira 3 — Algoritmos (Filipe, João → João)

Todos recebem um `AbstractGraph` e devolvem **listas indexadas pelo vértice**;
quem converte índice → login é a aplicação, com o `MapaUsuarios`.

### PageRank (Filipe, `analise/pagerank.py`)

```python
def pageRank(
    g: AbstractGraph,
    d: float = 0.85,
    epsilon: float = 1e-8,
    maxIteracoes: int = 100,
    ponderado: bool = True,
) -> list[float]:
    """pr[v] = PageRank de v; sum(pr) ≈ 1. ponderado=False trata todo peso como 1."""

def grafoReverso(g: AbstractGraph) -> AbstractGraph:
    """Mesma classe e pesos, com todas as arestas invertidas (para os gatekeepers)."""
```

### Label Propagation (João, `analise/label_propagation.py`) — **pronto**

```python
def labelPropagation(g, seed: int = 42, maxIteracoes: int = 100) -> list[int]
def labelPropagationMelhorDe(g, seeds: list[int], maxIteracoes: int = 100) -> tuple[list[int], float, int]
def modularidade(g, rotulos: list[int]) -> float
def comunidades(rotulos: list[int]) -> list[list[int]]
def pesoNaoDirecionado(g, u: int, v: int) -> float
```

---

## Aplicação de terminal (João, `app/analise.py`)

`python -m app.analise` — usa **só** as funções acima. Menu previsto (seção 3.7
do enunciado):

1. Carregar dados (`carregarInteracoes`)
2. Construir grafos e mostrar vértices/arestas de cada um (`construirGrafos`)
3. PageRank: top-k por grafo, normal/reverso, ponderado/não ponderado
4. Label Propagation: comunidades, tamanhos e modularidade por grafo
5. Consultar um usuário: índice, graus, PageRank e comunidade
6. Exportar grafos para o Gephi (`exportarGrafos`)

---

## Dados de exemplo compartilhados

Para ninguém depender da coleta real para testar, criar
**`tests/dados/interacoes_exemplo.csv`**: umas 15 linhas escritas à mão, com
pelo menos um caso de cada tipo e um par com interações repetidas (para testar
o acúmulo de peso). Os resultados esperados (arestas e pesos de cada grafo)
ficam anotados no próprio teste. Cada parte usa esse arquivo nos seus testes:

- André: `carregarInteracoes` lê o exemplo sem erro e rejeita versões quebradas.
- Filipe: `construirGrafos` gera exatamente as arestas e pesos esperados.
- João: a aplicação roda de ponta a ponta sobre o exemplo.

## Pontos a decidir no grupo

- [ ] CSV (proposto) ou JSON Lines para `dados/interacoes.csv`?
- [ ] `dados/` está no `.gitignore`. Versionar ao menos `interacoes.csv` e
      `coleta_meta.json` (para reproduzir sem token)? O enunciado aceita "dados
      coletados **ou** scripts e instruções".
- [ ] Quem cria `tests/dados/interacoes_exemplo.csv`? (sugestão: André, junto com #8)
- [ ] Logins: manter como o GitHub devolve (proposto) ou normalizar para minúsculas?
