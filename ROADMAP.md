# OPTCG Home — Roadmap

Plataforma pessoal para One Piece Card Game: análise de decks, simulação, registro de partidas, coleção/preços e meta — tudo sobre um **core compartilhado** (banco de cartas + decks + coleção).

```
                    ┌─────────────────────────────┐
                    │   CORE: Banco de Cartas      │
                    │ sets, cartas, leaders, cores │
                    │ custo, poder, counter, trigger│
                    └──────────────┬──────────────┘
                                   │
                    ┌──────────────┴──────────────┐
                    │   CORE: Decks & Coleção      │
                    │ import/export de decklist,   │
                    │ versões de deck, inventário  │
                    └──────────────┬──────────────┘
        ┌──────────┬───────────────┼───────────────┬──────────┐
        ▼          ▼               ▼               ▼          ▼
   Analisador   Goldfish      Registro de     Coleção &    Meta
   de deck      (simulação)   partidas        preços       Tracker
```

---

## Stack

| Camada | Escolha | Observação |
|---|---|---|
| Linguagem | Python 3.12 + `uv` | Mesmo padrão do `optcg-knowledge` |
| API | FastAPI | |
| Banco | SQLite no MVP → Postgres depois | SQLAlchemy/SQLModel + Alembic para facilitar a migração |
| Cálculo | `scipy` (hipergeométrica), `numpy` (simulação) | |
| Scraping | `httpx` + `selectolax`/`BeautifulSoup` | Respeitar robots.txt e rate limit |
| Jobs | APScheduler (ou cron) | Preços e meta |
| Frontend | Next.js (PWA) | Registro de partidas pelo celular |
| Qualidade | `ruff`, `pytest`, GitHub Actions | |

**Reaproveitar o `optcg-knowledge`** (`../optcg-knowledge`): ele já ingere cartas canônicas do `punk-records` (com `card_id` canônico tipo `OP05-119`) e a banlist oficial. Decidir entre:
- (a) ler o `data/optcg.db` dele como fonte de cartas/legalidade, ou
- (b) extrair o ingestor de cartas para um pacote compartilhado.

> Imagens das cartas: guardar só `image_url` apontando para a fonte; não hospedar a arte (propriedade da Bandai).

---

## Etapa 0 — Core (fundação)

**Objetivo:** ter cartas e decks no banco, com import/export funcionando.

### Setup
- [ ] Criar repo `optcg-home` (git init, `.gitignore`, LICENSE, README)
- [ ] Estrutura monorepo: `backend/` (FastAPI) e `frontend/` (Next.js)
- [ ] `uv init` no backend, `ruff` + `pytest` configurados
- [ ] CI no GitHub Actions (lint + testes)

### Banco de cartas
- [ ] Decidir integração com `optcg-knowledge` (opção a ou b acima)
- [ ] Modelo `Card`: `card_id`, `name`, `set_code`, `category` (Leader/Character/Event/Stage), `colors[]`, `cost`, `power`, `counter`, `life` (leader), `attributes`, `types[]` (ex: Straw Hat Crew), `trigger` (bool + texto), `effect_text`, `rarity`, `image_url`
- [ ] Modelo `Set`: `code`, `name`, `release_date`
- [ ] Comando de sync de cartas (idempotente)
- [ ] Legalidade: banlist/restrições (vindo do `optcg-knowledge`)

### Decks
- [ ] Modelo `Deck` (nome, leader, notas) e `DeckVersion` (snapshot imutável da lista, com data)
- [ ] Modelo `DeckCard`: `deck_version_id`, `card_id`, `quantity`
- [ ] Parser de decklist: formato texto `4xOP01-016` (OPTCGSim/Egman) e variações
- [ ] Validação: 1 leader, 50 cartas, máx. 4 cópias, cores compatíveis com o leader, banlist
- [ ] Export de decklist no mesmo formato
- [ ] Endpoints: CRUD de deck, nova versão, diff entre versões

### Coleção (modelo base, usado na etapa 4)
- [ ] Modelo `CollectionItem`: `card_id`, `quantity`, `condition`, `language`, `purchase_price`, `purchase_date`

**Pronto quando:** consigo colar uma decklist, ela é validada, salva como versão e exportada de volta igual.

---

## Etapa 1 — Analisador de deck & probabilidades (MVP)

**Objetivo:** colar uma lista e entender o deck em segundos.

### Estatísticas
- [ ] Curva de custo (histograma 0–10)
- [ ] Distribuição de counters (0 / +1000 / +2000) e counter total
- [ ] Contagem de triggers
- [ ] Split por categoria (Character/Event/Stage) e por tipo/atributo
- [ ] Distribuição de poder dos characters

### Probabilidades (hipergeométrica)
- [ ] "Chance de ter ≥ N cópias de X na mão inicial (5 cartas)"
- [ ] "Chance de ver X até o turno T" (considerando ir 1º ou 2º)
- [ ] Grupos de cartas (ex: "qualquer searcher") como um único alvo
- [ ] Impacto do mulligan (mão inicial com e sem mulligan)
- [ ] Testes unitários conferindo valores conhecidos

### Interface
- [ ] Tela: colar lista → painel com gráficos + calculadora de probabilidade
- [ ] Comparar duas versões do deck lado a lado

**Pronto quando:** uso nos meus próprios decks antes de um torneio.

---

## Etapa 2 — Goldfish (simulação)

**Objetivo:** medir consistência simulando milhares de partidas sem oponente.

- [ ] Engine mínima de simulação: embaralhar, mão inicial, mulligan, compra por turno, DON!! por turno (1º turno: 1 DON se for primeiro, depois +2)
- [ ] Heurística simples de jogada: gastar DON!! na curva (sem resolver efeitos de cartas)
- [ ] Métricas configuráveis: "turno médio em que X está na mão", "% de jogos com curva perfeita até o T4", "% de mãos sem jogada no T2"
- [ ] Monte Carlo vetorizado com `numpy` (≥ 10.000 iterações)
- [ ] Comparação A/B entre duas versões do deck, com intervalo de confiança
- [ ] Seed reproduzível para testes

> Escopo: estatística de consistência, não um simulador do jogo. Efeitos de cartas ficam fora (no máximo, marcar searchers manualmente).

**Pronto quando:** consigo responder "trocar 1 X por 1 Y melhora o deck?" com números.

---

## Etapa 3 — Registro de partidas & matchups

**Objetivo:** dados reais do meu desempenho.

- [ ] Modelo `Match`: data, `deck_version_id`, leader do oponente, 1º/2º, resultado, vidas restantes, evento (casual/loja/regional), rodada, notas, motivo da derrota (tags)
- [ ] Modelo `Event` (torneio): nome, data, local, colocação final
- [ ] Registro rápido pelo celular (PWA, poucos toques, funciona offline e sincroniza)
- [ ] Painel: winrate geral, por matchup (leader adversário), por 1º/2º, por versão do deck
- [ ] Evolução do winrate no tempo
- [ ] Alerta de amostra pequena (ex: < 10 partidas no matchup)

**Pronto quando:** registro um torneio inteiro pelo celular e vejo o resultado no painel.

---

## Etapa 4 — Coleção & preços (portfólio)

**Objetivo:** tratar a coleção como portfólio e controlar o gasto no hobby.

### Preços
- [ ] Escolher fonte(s): Liga One Piece (BRL) e/ou TCGplayer/Cardmarket
- [ ] Scraper/cliente com cache e rate limit
- [ ] Tabela `PriceSnapshot`: `card_id`, `source`, `price`, `currency`, `captured_at` (série temporal)
- [ ] Job diário de atualização

### Coleção
- [ ] CRUD de coleção + import em lote (CSV)
- [ ] Valor total da coleção, custo pago vs valor atual, P&L por carta
- [ ] Histórico do valor da coleção (gráfico)
- [ ] Maiores altas/quedas da semana

### Integração com decks
- [ ] "Custo para completar este deck" com base no que já tenho
- [ ] Lista de compras consolidada (wishlist)

### Finanças do hobby
- [ ] Registro de gastos (boosters, singles, torneios) e vendas
- [ ] Orçamento mensal com alerta ao estourar o teto
- [ ] Gasto acumulado por mês/ano

**Pronto quando:** sei quanto vale minha coleção, quanto gastei no mês e quanto falta para montar um deck.

---

## Etapa 5 — Meta tracker

**Objetivo:** entender o meta e conectar com todo o resto.

- [ ] Mapear fontes de resultados de torneios (sites de decklists da comunidade, resultados oficiais)
- [ ] Scraper + normalização das listas para `card_id` canônico
- [ ] Modelos `Tournament`, `TournamentResult` (colocação, leader, decklist)
- [ ] Meta share por leader, filtrável por período/set/região
- [ ] Tendências: leaders subindo/caindo
- [ ] "Lista média" por arquétipo (frequência de cada carta)
- [ ] Ligar banlist/novos sets aos eventos do gráfico

### Integrações (o valor da HOME)
- [ ] **Meta → Deck:** importar decklist de top 8 com um clique para o analisador
- [ ] **Deck → Coleção:** ordenar decks do meta por "custo para montar com o que já tenho"
- [ ] **Partidas → Meta:** cruzar meu winrate por matchup com o meta share → "matchup que mais preciso treinar"

---

## Etapa 6 — HOME (dashboard)

- [ ] Tela inicial agregando: deck principal + winrate recente, meta da semana, variação do valor da coleção, gasto do mês vs orçamento, wishlist com preços
- [ ] Layout responsivo (desktop e celular)

---

## Backlog / ideias futuras

- [ ] Autenticação e multiusuário (compartilhar com amigos do grupo)
- [ ] Alertas de preço (carta da wishlist abaixo de R$ X)
- [ ] Integração com o `optcg-knowledge` via MCP para tirar dúvidas de regras sobre cartas do deck
- [ ] Export de relatórios (CSV/PDF)
- [ ] Deploy (Fly.io / Railway / VPS) quando sair do uso local
