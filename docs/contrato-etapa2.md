# Contrato entre as partes da Etapa 2

> Define o que cada parte entrega para a seguinte, para que cada um possa
> trabalhar e testar sem esperar o outro. Mudou algo aqui? Avise os outros dois
> e atualize este arquivo **no mesmo PR** da mudança.

Detalhes de modelagem em `especificacao-modelagem.md`; dos algoritmos em
`especificacao-algoritmos.md`.

## Visão geral do pipeline

```
 [André: #7, #8]               [João: #9]                 [João: #10, #11]            [João: #12]

 API do GitHub
 (cache em dados/brutos/)
        │
        ▼
 dados/interacoes.csv   ──▶   4 grafos + MapaUsuarios  ──▶  pageRank(g)          ──▶  aplicação de terminal
 (filtrado e                  (biblioteca da Etapa 1)       labelPropagation(g)       (python -m app.etapa2)
  deduplicado)
```

| Fronteira | Quem entrega | Quem consome | Artefato |
|---|---|---|---|
| 1 | André | João | `dados/interacoes.csv` + `carregarInteracoes()` |
| 2 | João | João | `construirMapa()`, `construirGrafos()` → grafos + `MapaUsuarios` |
| 3 | João | João | `pageRank()`, `labelPropagation()`, `modularidade()` |

**Dependência da Etapa 1:** a Fronteira 2 instancia `AdjacencyListGraph` por
padrão, que só funciona depois da #3 (André). Até lá, testar com
`cls=AdjacencyMatrixGraph`.

## Organização dos pacotes

```
coleta/                   # André
├── coletor.py            # chamadas GraphQL, paginação, rate limit, cache em dados/brutos/
├── normalizacao.py       # eventos brutos -> Interacao (filtros e dedup)
└── modelo.py             # PERIODO, TIPOS, Interacao, carregarInteracoes(), salvarInteracoes()
modelagem/                # João
└── construcao.py         # PESOS, MapaUsuarios, construirMapa(), construirGrafos(), exportarGrafos()
analise/
├── pagerank.py           # João
└── label_propagation.py  # João (PR #18)
app/
└── etapa2.py             # João: aplicação de terminal
```

A aplicação se chama `app/etapa2.py`, e não `app/analise.py`: com o mesmo nome do
pacote `analise/`, rodar `python app/analise.py` faria `import analise` carregar
o próprio script.

Convenções da Etapa 1 continuam: funções e métodos em `camelCase`, nenhuma
biblioteca de grafos, token do GitHub só em `.env` (variável `GITHUB_TOKEN`).

---

## Fronteira 1 — Interações normalizadas (André → todos)

### Período de análise

Intervalo **semiaberto**, em UTC:

```
2025-12-01T00:00:00Z  <=  timestamp  <  2026-12-01T00:00:00Z
```

Definido **num único lugar**, a constante `PERIODO` de `coleta/modelo.py`, usada
pelo coletor, pela normalização e pela validação, e gravada no
`coleta_meta.json`. O fallback de 6 meses (`2026-06-01T00:00:00Z` até
`2026-12-01T00:00:00Z`) muda só essa constante.

### Arquivo `dados/interacoes.csv`

UTF-8, separador vírgula, com cabeçalho. **Uma linha = uma interação já válida.**

| Coluna | Tipo | Exemplo | Regra |
|---|---|---|---|
| `evento_id` | texto | `IC_kwDOAAzd1s5...` | **único** no arquivo. Node id do GitHub (comentário, review, `ClosedEvent`); para merge, id sintético `merge/pr/<número>` |
| `tipo` | texto | `comentario` | um de: `comentario`, `fechamento_issue`, `review`, `merge` |
| `ator` | texto | `ogrisel` | login de quem fez a ação |
| `destinatario` | texto | `glemaitre` | login do autor da issue/PR |
| `artefato_id` | texto | `issue/31200` ou `pr/31234` | tipo do artefato + número |
| `timestamp` | texto | `2026-03-14T18:22:05Z` | ISO 8601 em UTC, dentro do `PERIODO` |

Exemplo:
```csv
evento_id,tipo,ator,destinatario,artefato_id,timestamp
IC_kwDOAAzd1s5aaa,comentario,ogrisel,glemaitre,issue/31200,2026-03-14T18:22:05Z
PRR_kwDOAAzd1s6bbb,review,glemaitre,lesteve,pr/31234,2026-03-15T09:10:00Z
merge/pr/31234,merge,glemaitre,lesteve,pr/31234,2026-03-16T11:00:00Z
CE_lADOAAzd1s6ddd,fechamento_issue,lesteve,thomasjpfan,issue/31100,2026-03-17T08:30:00Z
```

### Regras de cada tipo

| Tipo | Origem no GraphQL | `ator` | `timestamp` |
|---|---|---|---|
| `comentario` | `IssueComment` de issues e PRs | autor do comentário | `createdAt` |
| `fechamento_issue` | `ClosedEvent` em `repository.issues` | `actor` | `createdAt` do evento |
| `review` | `PullRequestReview` **submetido** (qualquer estado exceto `PENDING`) | autor do review | `submittedAt` |
| `merge` | campos `mergedBy` / `mergedAt` do PR | `mergedBy` | `mergedAt` |

- `IssueComment` nunca inclui comentários inline de review (esses são
  `PullRequestReviewComment`), então eles não viram `comentario`.
- `repository.issues` não devolve PRs, então o `closed` de PR mesclado nunca vira
  `fechamento_issue`.
- Seleção das issues/PRs pela **atualização** (`filterBy: {since}` /
  `updated:>=`), não pela criação: há atividade no período em issues antigas.
  Cada evento é então filtrado pelo próprio `timestamp`.

### Garantias de quem gera o arquivo (André)

O arquivo **já sai pronto para virar grafo**: quem consome não filtra nada.

- [ ] só eventos dentro do `PERIODO`;
- [ ] **sem bots** (`author.__typename == "Bot"` ou login em `CONTAS_BOT`, de
  `coleta/normalizacao.py`: a API devolve o `scikit-learn-bot` como `User`), nem como ator nem como destinatário;
- [ ] **sem contas excluídas** (`author: null`, que aparecem como `ghost`), nem como ator nem como destinatário;
- [ ] **sem self-interações** (`ator != destinatario` em toda linha);
- [ ] **deduplicado**:
  - `evento_id` único;
  - `fechamento_issue`: **uma linha por `(artefato_id, ator)`**. Se a mesma pessoa
    fecha a mesma issue várias vezes (reabertura), conta uma vez; se fecha duas
    issues diferentes do mesmo autor, conta duas;
  - `review`: cada review submetido conta (o mesmo revisor pode ter vários no mesmo PR);
- [ ] `fechamento_issue` só para issues (`artefato_id` começa com `issue/`);
  `review` e `merge` só para PRs (`pr/`).

### O que `carregarInteracoes` valida

Ela lança `ValueError` com o número da linha se encontrar:

- cabeçalho diferente das 6 colunas acima;
- `tipo` fora de `TIPOS`;
- `artefato_id` sem o prefixo compatível com o tipo (`issue/` ou `pr/`);
- `ator == destinatario`;
- `evento_id` repetido;
- `timestamp` fora do `PERIODO` ou fora do formato ISO 8601 UTC;
- login literal `ghost` como ator ou destinatário;
- `fechamento_issue` repetido para o mesmo `(artefato_id, ator)`.

**Não dá para validar bots**: o CSV não tem a coluna `__typename`. O filtro de
bots é garantido **só por quem gera o arquivo** (a normalização, #8), e precisa
de teste lá.

### `dados/coleta_meta.json` (para o relatório)

```json
{
  "repositorio": "scikit-learn/scikit-learn",
  "periodo": ["2025-12-01T00:00:00Z", "2026-12-01T00:00:00Z"],
  "coletado_em": "2026-12-15T20:00:00Z",
  "total_por_tipo": {"comentario": 0, "fechamento_issue": 0, "review": 0, "merge": 0},
  "descartados": {"bot": 0, "ghost": 0, "self": 0, "duplicado": 0, "fora_do_periodo": 0},
  "bots_encontrados": ["scikit-learn-bot", "..."]
}
```

### Código (`coleta/modelo.py`)

```python
PERIODO = ("2025-12-01T00:00:00Z", "2026-12-01T00:00:00Z")  # [início, fim)
TIPOS = ("comentario", "fechamento_issue", "review", "merge")

@dataclass(frozen=True)
class Interacao:
    eventoId: str
    tipo: str            # um de TIPOS
    ator: str
    destinatario: str
    artefatoId: str
    timestamp: str

def carregarInteracoes(
    caminho: str = "dados/interacoes.csv", periodo: tuple[str, str] = PERIODO
) -> list[Interacao]: ...
def salvarInteracoes(
    interacoes: Iterable[Interacao], caminho: str = "dados/interacoes.csv"
) -> None: ...
```

---

## Fronteira 2 — Grafos (João → João)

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

### Mapa de usuários (dono: João, #9)

```python
@dataclass
class MapaUsuarios:
    logins: list[str]          # logins[i] = login do vértice i
    indice: dict[str, int]     # indice[login] = i

def construirMapa(interacoes: list[Interacao]) -> MapaUsuarios: ...
```
- Vértices = todos os logins que aparecem como `ator` ou `destinatario` em
  **alguma interação válida**. Autores de issue/PR sem nenhuma interação válida
  (por exemplo, uma issue que ninguém comentou nem fechou no período) **não
  viram vértices**. Isso define a contagem de vértices no relatório.
- Ordem **alfabética sem diferenciar maiúsculas, com desempate pela grafia
  exata**: `sorted(logins, key=lambda s: (s.lower(), s))`. É uma ordem total e
  determinística: a mesma coleta sempre gera os mesmos índices.
- Logins mantidos como o GitHub devolve (ele usa sempre a mesma grafia para a
  mesma conta).
- **O mesmo mapa vale para os 4 grafos** (mesmo `numVertices`). Um usuário que só
  comenta existe no grafo de revisão como vértice isolado; isso é esperado.

### Construção

```python
def construirGrafos(
    interacoes: list[Interacao], cls=AdjacencyListGraph
) -> tuple[dict[str, AbstractGraph], MapaUsuarios]: ...
```
- Retorna `grafos` com as chaves de `NOMES_GRAFOS`.
- Peso da aresta `(u, v)` = soma de `PESOS[tipo]` de todas as interações `u → v`
  daquele grafo (`addOrAccumulate` de `especificacao-modelagem.md`).
- Peso de vértice: **0.0** (default da biblioteca); não é usado.
- `cls` permite testar com as duas representações; na rede real usar a **lista**
  (a matriz de alguns milhares de vértices ocupa memória quadrática).

### Exportação

```python
def exportarGrafos(grafos, mapa, pasta: str = "saida") -> list[str]:
    """Grava pasta/<nome>.gexf para cada grafo, com labels=mapa.logins."""
```

---

## Fronteira 3 — Algoritmos (João → João)

Todos recebem um `AbstractGraph` e devolvem **listas indexadas pelo vértice**;
quem converte índice → login é a aplicação, com o `MapaUsuarios`.

### PageRank (João, `analise/pagerank.py`)

```python
def pageRank(
    g: AbstractGraph,
    d: float = 0.85,
    epsilon: float = 1e-8,
    maxIteracoes: int = 100,
    ponderado: bool = True,
) -> list[float]:
    """pr[v] = PageRank de v; sum(pr) ≈ 1. ponderado=False trata todo peso como 1."""

def pageRankDetalhado(g, d=0.85, epsilon=1e-8, maxIteracoes=100, ponderado=True) -> ResultadoPageRank
    # ResultadoPageRank(valores: list[float], iteracoes: int, convergiu: bool)

def grafoReverso(g: AbstractGraph) -> AbstractGraph:
    """Mesma classe e pesos, com todas as arestas invertidas (para os gatekeepers)."""

def ranking(valores: list[float], k: int | None = None) -> list[int]:
    """Vértices do maior para o menor valor (top-k); empate pelo menor índice."""
```

### Label Propagation (João, `analise/label_propagation.py`, PR #18)

```python
def labelPropagation(g, seed: int = 42, maxIteracoes: int = 100) -> list[int]
def labelPropagationDetalhado(g, seed: int = 42, maxIteracoes: int = 100) -> ResultadoLPA
    # ResultadoLPA(rotulos: list[int], rodadas: int, convergiu: bool)
def labelPropagationMelhorDe(g, seeds: list[int], maxIteracoes: int = 100) -> tuple[list[int], float, int]
def modularidade(g, rotulos: list[int]) -> float
def comunidades(rotulos: list[int]) -> list[list[int]]
def pesoNaoDirecionado(g, u: int, v: int) -> float
```

---

## Aplicação de terminal (João, `app/etapa2.py`)

`python -m app.etapa2`: usa **só** as funções acima. Menu previsto (seção 3.7
do enunciado):

1. Carregar dados (`carregarInteracoes`)
2. Construir grafos e mostrar vértices/arestas de cada um (`construirGrafos`)
3. PageRank: top-k por grafo, normal/reverso, ponderado/não ponderado
4. Label Propagation: comunidades, tamanhos e modularidade por grafo
5. Consultar um usuário: índice, graus, PageRank e comunidade
6. Exportar grafos para o Gephi (`exportarGrafos`)

---

## Dados de exemplo compartilhados (André, junto com #8)

Para ninguém depender da coleta real para testar:
**`tests/dados/interacoes_exemplo.csv`**, umas 15 linhas escritas à mão, com
pelo menos um caso de cada tipo e um par com interações repetidas (para testar
o acúmulo de peso). Os resultados esperados (arestas e pesos de cada grafo)
ficam anotados no próprio teste. Cada parte usa esse arquivo nos seus testes:

- André: `carregarInteracoes` lê o exemplo sem erro e rejeita versões quebradas.
- João: `construirGrafos` gera exatamente as arestas e pesos esperados, e a
  aplicação roda de ponta a ponta sobre o exemplo.

## Decisões tomadas

Discutidas na revisão do PR #17:

- **Formato:** CSV. Todos os campos são texto simples sem vírgulas; JSON Lines
  não acrescentaria nada.
- **Versionamento:** `dados/interacoes.csv` e `dados/coleta_meta.json` **entram no
  repositório**, para reproduzir os resultados sem token. Os brutos
  (`dados/brutos/`) continuam fora. O `.gitignore` usa `dados/*` com exceções,
  porque o git não consegue "des-ignorar" arquivos dentro de uma pasta ignorada.
- **Arquivo de exemplo:** André cria, junto com a #8.
- **Logins:** mantidos como o GitHub devolve.
- **Mapa login ↔ índice:** fica com a #9, em `modelagem/construcao.py`.
- **Redistribuição:** as tarefas do Filipe foram repartidas: #3 (lista) e #6
  (conferência no Gephi) com o André; #9 (construção) e #10 (PageRank) com o João.
