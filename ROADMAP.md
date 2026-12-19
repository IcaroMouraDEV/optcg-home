# OPTCG Home — Roadmap

Plataforma pessoal para One Piece Card Game: análise de decks, simulação, registro de partidas, coleção/preços e meta — tudo sobre um **core compartilhado** (banco de cartas + formatos + decks, com coleção adicionada na Etapa 4).

```
                    ┌─────────────────────────────┐
                    │   CORE: Banco de Cartas      │
                    │ sets, cartas, printings,     │
                    │ formatos e banlists          │
                    └──────────────┬──────────────┘
                                   │
                    ┌──────────────┴──────────────┐
                    │   CORE: Decks & Impressões   │
                    │ import/export canônico,      │
                    │ versões imutáveis, artes     │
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
| API | FastAPI | Contratos tipados com Pydantic v2 |
| Banco | SQLite no MVP → Postgres depois | SQLAlchemy 2.0 puro + Alembic (schema portável com `Uuid`, `JSON` e constraints nomeadas) |
| Cálculo | `scipy` (hipergeométrica), `numpy` (simulação) | Etapas 1 e 2 |
| Ingestão & Scraping | `httpx` + `tarfile` (catálogo) / `selectolax` (preços/meta) | Respeitar robots.txt e rate limit |
| Jobs | APScheduler (ou cron) | Preços e meta |
| Frontend | Next.js 15 (App Router + PWA) + Tailwind CSS v4 + `shadcn/ui` | Registro de partidas pelo celular na Etapa 3 |
| Qualidade | `ruff`, `pytest`, ESLint, TypeScript (`strict`), GitHub Actions | CI 100% offline com golden fixtures |

**Decisão de ingestão (Etapa 0):** o `optcg-home` é autocontido e ingere o catálogo diretamente do tarball único de `buhbbl/punk-records` (`main.tar.gz`) via `optcg-home sync-cards`, sem acoplamento ao arquivo local `../optcg-knowledge/data/optcg.db`. Regras de formato (`Standard Regulation` e `Extra Regulation`) e banlists vivem em manifestos JSON imutáveis versionados em `backend/data/formats/` carregados via `optcg-home sync-formats`.

> Imagens das cartas: guardar só `image_url` apontando para a fonte; não hospedar, baixar ou fazer proxy via `/_next/image` (propriedade da Bandai).

---

## Etapa 0 — Core (fundação)

**Objetivo:** ter cartas (com múltiplas impressões), formatos versionados e decks no banco, com import/export canônico, alocação de artes e validação dinâmica funcionando.

### Setup
- [x] Criar repo `optcg-home` (git init, `.gitignore`, `LICENSE`, `README.md`)
- [x] Estrutura monorepo: `backend/` (FastAPI) e `frontend/` (Next.js 15)
- [x] `uv` no backend, `ruff` + `pytest` (com cobertura por branch) configurados
- [x] CI no GitHub Actions offline (lint + migrações + testes backend; lint + typecheck + build frontend)

### Banco de cartas & Formatos
- [x] Decidir integração de catálogo: ingestão direta autocontida de `buhbbl/punk-records` (tarball único) + manifestos JSON versionados em `backend/data/formats/`
- [x] Schema portável de 10 tabelas (`sets`, `cards`, `card_printings`, `sync_runs`, `formats`, `format_rulesets`, `decks`, `deck_versions`, `deck_cards`, `deck_printing_preferences`)
- [x] Separação `Card` (identidade mecânica canônica, `block_icons`, `max_copies_override` CR 5-1-2-4) + `CardPrinting` (múltiplas artes/raridades/reprints com `is_active` soft-deprecation) + `Set`
- [x] Comandos CLI idempotentes `optcg-home sync-cards` e `optcg-home sync-formats` com auditoria em `sync_runs`
- [x] Legalidade dinâmica por formato (`Standard Regulation` e `Extra Regulation`) com snapshots append-only em `format_rulesets`

### Decks & UI da Etapa 0
- [x] Modelos `Deck`, `DeckVersion` (snapshot mecânico imutável), `DeckCard` (incluindo Leader) e `DeckPrintingPreference` (alocação cosmética de artes mistas projetada em leitura)
- [x] Parser de decklist: formato texto `4xOP01-016` (OPTCGSim/Egman) e variações da comunidade, com erros por linha 1-based e limites de entrada
- [x] Validação dinâmica em 3 camadas: bloqueia salvamento apenas em erros de parse / `card_id` desconhecido / catálogo vazio; permite salvar rascunhos fora das regras (`is_legal = false`, `is_analysis_ready`) sinalizando todas as violações estruturais e de formato (rotação de bloco, banlist, restrições, pair bans)
- [x] Export canônico determinístico (Leader primeiro, ordenado por `card_id`) com round-trip exato
- [x] Endpoints REST: `/health`, `/api/v1/status`, `/api/v1/formats`, `/api/v1/decklists/parse`, CRUD de `/api/v1/decks`, `/versions`, `/printings`, `/export` e `/diff`
- [x] Tela inicial de página única (`/`) para colar lista → ver cartas/legalidade → dividir artes por impressão → salvar → exportar/copiar

> **Nota sobre Coleção:** `CollectionItem` foi adiado para a **Etapa 4** (Coleção & preços) para evitar tabelas sem consumidor na Etapa 0, já aproveitando o split `Card` / `CardPrinting` pronto desde a Etapa 0.

**Pronto quando:** consigo colar uma decklist, ela é validada dinamicamente por formato, posso dividir artes entre impressões, salvar como versão (inclusive rascunhos ilegais) e exportar de volta igual.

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
- [ ] Listagem de decks salvos, histórico de versões e comparação lado a lado (diff visual + deltas de estatísticas)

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

### Modelo de Coleção (base sobre `Card` / `CardPrinting`)
- [ ] Modelo `CollectionItem`: `card_id`, `printing_id`, `quantity`, `condition`, `language`, `purchase_price`, `purchase_date`

### Preços
- [ ] Escolher fonte(s): Liga One Piece (BRL) e/ou TCGplayer/Cardmarket
- [ ] Scraper/cliente com cache e rate limit
- [ ] Tabela `PriceSnapshot`: `card_id`, `printing_id`, `source`, `price`, `currency`, `captured_at` (série temporal)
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
