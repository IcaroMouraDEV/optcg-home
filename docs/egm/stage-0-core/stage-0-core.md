# Stage 0 — Core (optcg-home)

*   **Author:** Icaro Joel Moura
*   **Status:** Approved
*   **Date:** 2026-12-17

--------------------------------------------------------------------------------

## Overview

Stage 0 establishes the shared monorepo foundation and core domain model for **optcg-home**, a personal One Piece Card Game (OPTCG) platform. It sets up `backend/` (Python 3.12, `uv`, FastAPI, pure SQLAlchemy 2.0, Alembic, Pydantic v2, SQLite with a Postgres migration path) and a single-page `frontend/` (Next.js 15 App Router, React 19, TypeScript, Tailwind CSS v4, `shadcn/ui`), backed by offline GitHub Actions CI.

This stage delivers four core capabilities that downstream stages (Deck Analyzer, Goldfish Simulation, Match Logging, Collection & Portfolio, and Meta Tracker) build on:

1. An idempotent, transactional card and printing catalog synced directly from [buhbbl/punk-records](https://github.com/buhbbl/punk-records), separating canonical gameplay cards (`Card`) from artwork/reprint printings (`CardPrinting`) and sets (`Set`).
2. Append-only, database-stored format rulesets loaded from git-tracked versioned JSON manifests supporting **Standard Regulation** (`standard`, block rotation active) and **Extra Regulation** (`extra`, all blocks legal), including banlists, copy restrictions, rotation exemptions, symmetric pair bans, and card-text unlimited-copy exceptions (Comprehensive Rules 5-1-2-4).
3. Immutable gameplay-only ("mechanical") deck snapshots (`Deck` -> `DeckVersion` -> `DeckCard(deck_version_id, card_id, quantity)`, including Leader cards) paired with deck-scoped artwork allocations (`DeckPrintingPreference(deck_id, printing_id, quantity)`) supporting mixed printings of the same card (for example, 2x base art and 2x alt art), three-tier dynamic legality evaluation, OPTCGSim/Egman text import/export, and mechanical version diffs.
4. A single frontend workflow at `/` to select a format, paste a decklist, inspect parsed cards and dynamic legality (`legal` / `not legal` with structured reasons), choose or split card artwork printings, save the deck, and export canonical text.

### Domain Terminology

| Term | Definition |
| --- | --- |
| **Canonical `card_id`** | Mechanical gameplay identity formatted as `<SET>-<NUMBER>` uppercase with zero-padded 3-digit number (for example, `OP05-119`, `ST01-001`, `EB01-012`, `PRB01-001`, `P-001`). Reprints and alternate arts share one `card_id`. |
| **Mechanical / gameplay-only** | Deck composition reduced strictly to canonical `(card_id -> quantity)` pairs, excluding cosmetic artwork printing choices. |
| **`buhbbl/punk-records`** | Community GitHub dataset ([github.com/buhbbl/punk-records](https://github.com/buhbbl/punk-records)) publishing English OPTCG pack and card JSON files (`english/packs.json`, `english/cards/{pack_id}.json`). |
| **`block_icon` / `block_number` / `PRB`** | Bandai's per-printing rotation block integer (`1`, `2`, `3`, `4`, ...). Under **Standard Regulation**, if any printing or reprint (such as a `PRB` — Premium Booster reprint) of a `card_id` carries an active block icon, all printings of that `card_id` remain legal. **Extra Regulation** allows all blocks. |
| **CR 5-1-2-4** | Bandai OPTCG Comprehensive Rules §5-1-2-4 exception for cards whose rules text allows more than 4 copies (*"Under the rules of this game, you may have any number of this card in your deck"*), capped at 50 by the 50-card main deck size. |
| **OPTCGSim / Egman** | Community OPTCG decklist text tools using `<qty>x<card_id>` lines (for example, `4xOP01-016`). |
| **`DON!!`** | The 10-card resource deck implicit to every OPTCG match; `category: "Don"` entries appear in upstream pack files and are excluded from the card catalog. |
| **OPTCG 6 Colors** | Official card colors: `Red`, `Green`, `Blue`, `Purple`, `Black`, and `Yellow`. Leaders carry 1 or 2 colors; main-deck cards must have colors contained in the Leader's colors. |
| **Printing suffixes** | Upstream variant suffixes appended to raw IDs in `punk-records` (for example, `_p1` parallel art, `_r1` reprint, `_sp` special art). |
| **Printed Counter vs. Event `[Counter]`** | `Character` cards may carry numeric printed counter values (`0`, `1000`, `2000`) stored in `cards.counter`; `Event` cards can have `[Counter]` effect text but no printed numeric counter (`cards.counter` is `NULL`). |

## The Problem

OPTCG players iterating on decks across sets, block rotations, and banlist updates currently juggle disconnected text lists (OPTCGSim, Egman), external card viewers, and manual spreadsheets. Without a single canonical data core, downstream tools (hypergeometric calculators assuming population size `M = 50`, Monte Carlo simulations, match logs with small-sample `n < 10` warnings, and portfolio trackers) drift on card identifiers, reprint legality, and deck versions.

Stage 0 solves five engineering problems:

1. **Upstream coupling vs. self-contained ingestion:** Reading a sibling repository's SQLite file (`../optcg-knowledge/data/optcg.db`) breaks GitHub Actions CI and future Postgres/cloud deployments, while extracting a shared Python package adds cross-repo release overhead before the first MVP runs.
2. **Card identity vs. printing identity:** Deckbuilding, legality checks, canonical text export, and probability math operate on canonical `card_id`s (`OP01-016`), whereas visual deck display and Standard block-rotation eligibility depend on per-printing attributes (`image_url`, `rarity`, `set_code`, `block_icon`).
3. **Mixed artwork vs. immutable mechanical history:** Putting cosmetic printing swaps inside immutable `DeckVersion` rows breaks canonical OPTCGSim text round-trip (`4xOP01-016` has no printing syntax), includes non-gameplay changes in version diffs, and fragments per-version match sample sizes in Stage 3.
4. **Permissive draft saving vs. strict downstream math:** Players must be able to save work-in-progress or rotated lists (flagged dynamically as `not legal`), yet Stage 1 probability formulas (`M = 50`) and Stage 2 simulations (`leader.life`) require knowing whether a saved version is structurally valid, and unknown `card_id`s must never enter the database.
5. **Mutable format rules vs. historical snapshots:** Bandai rotates blocks and updates banlists over time; mutating flat banlist rows in place causes historical `DeckVersion` snapshots (linked to Stage 3 match records and Stage 5 meta charts) to lose historical legality context.

## Goals

*   Initialize the `optcg-home` monorepo (`backend/` and `frontend/`) with `uv`, `ruff`, `pytest`, `eslint`, `tsc --noEmit`, and offline GitHub Actions CI passing on pull requests.
*   Provide an idempotent, transactional CLI command (`optcg-home sync-cards`) that bulk-syncs canonical cards, printings, and sets from a single [buhbbl/punk-records](https://github.com/buhbbl/punk-records) archive download (or local directory), records completed sync provenance in `sync_runs`, validates external `https://` `image_url`s (without downloading or mirroring Bandai artwork), and soft-deprecates removed printings without breaking deck foreign keys.
*   Provide an idempotent CLI command (`optcg-home sync-formats`) that loads git-tracked immutable versioned format manifests (`standard` and `extra`) into append-only `format_rulesets` snapshots with `effective_from`, allowed block icons, rotation exemptions, per-card copy caps, and symmetric pair bans.
*   Parse OPTCGSim/Egman decklist text (`4xOP01-016` and the spacing/comment/header variations defined in §4A), reject syntax errors and unknown `card_id`s with all 1-based line errors, and guarantee deterministic canonical text export round-trip equivalence on `(leader, card_id -> total_quantity)`.
*   Persist `Deck`, immutable mechanical `DeckVersion`/`DeckCard` (including Leaders), and deck-scoped `DeckPrintingPreference` (supporting mixed printings of the same `card_id` projected dynamically on read without destructive write-time trimming).
*   Compute three-tier validation dynamically on read/parse (`Parse Validity`, `Structural Integrity` / `is_analysis_ready`, and `Dynamic Format Legality` / `is_legal` with typed violation codes) against the active ruleset for the selected format (overridable via `?format_code=` on deck read).
*   Expose REST API endpoints for decklist parsing/validation (including pre-save `canonical_text`), paginated deck CRUD, new version creation, mechanical version diffing, canonical text export, printing preference updates, format listing, `/health`, and `/api/v1/status`.
*   Deliver one single-page Next.js screen at `/` adhering to `docs/design-system.md` baselines (dark-first tokens, 6 OPTCG color badges, `tabular-nums`, monospace IDs, plain external `<img>` with `63/88` aspect ratio and fallback tile — never Next.js `/_next/image` proxying) supporting: select format -> paste decklist -> view parsed list and dynamic legality -> choose/split card printings -> save new deck -> export canonical text.
*   Update `ROADMAP.md`, `AGENTS.md`, and `docs/domain-rules.md` to align prior references (SQLModel, `../optcg-knowledge` coupling, Stage 0 `CollectionItem`, and strict-only `DeckVersion`) with Stage 0 decisions.

## Non-Goals

*   Frontend UI for saved-deck browsing, editing existing decks into new versions, version history timelines, or side-by-side diff viewing (endpoints exist in Stage 0 API; UI deferred to Stage 1).
*   Historical ruleset query APIs (`?ruleset_id=`, `?as_of=`, historical `/formats` discovery) in Stage 0 — append-only `format_rulesets` persistence is built now so Stage 3/5 can pass `as_of` to the same DB query later without speculative Stage 0 endpoints.
*   `CollectionItem` schema and collection/price portfolio tracking (deferred to Stage 4).
*   Deck statistics, cost curves, counter breakdowns, and hypergeometric probability calculator (Stage 1).
*   Vectorized Monte Carlo goldfish simulation (Stage 2).
*   Mobile PWA offline match and tournament logging (Stage 3).
*   Automated Bandai banlist HTML scraping (deferred; Stage 0 loads git-tracked format manifests) and price/tournament scrapers (Stages 4–5).
*   User authentication and multi-user tenancy (Backlog; Stage 0 avoids global `UNIQUE(deck.name)` constraints so adding `owner_id` later is additive).
*   Downloading, caching on disk, proxying via Next.js `/_next/image`, or self-hosting Bandai card artwork.

## Open Questions

None. All architectural decisions raised during brainstorming and technical planning are settled and documented in Technical Plan and Alternatives Considered:

1. **Decision 1 — `NULL` block icons in `Standard Regulation`:** Cards with empty `block_icons` (for example, Promos lacking `block_number` upstream) fail open on block rotation unless explicitly banned or restricted, while `sync-cards` logs a warning in `sync_runs` whenever non-Promo cards arrive without `block_number`.
2. **Decision 2 — Multi-valued `Card` fields (`colors`, `types`, `attributes`, `block_icons`):** Stored as portable SQLAlchemy `JSON` columns directly on `cards`, validated via Pydantic at ingestion.
3. **Decision 3 — Internal entity primary keys:** Surrogate PKs (`decks`, `deck_versions`, `card_printings`, `format_rulesets`, `sync_runs`) use portable UUIDs via SQLAlchemy `Uuid(as_uuid=True)`.

## Critical User Journeys (CUJs)

### CUJ 1: Initial Catalog & Format Rules Bootstrap

*   **Given:** A fresh local checkout of `optcg-home` with an empty SQLite database (migrated via Alembic) and either network access to `buhbbl/punk-records` or a local `--source-dir` snapshot.
*   **When:** The operator runs `uv run optcg-home sync-cards` followed by `uv run optcg-home sync-formats`, then queries `GET /health` and `GET /api/v1/status`.
*   **Then:**
    *   `sets`, `cards`, and `card_printings` are populated inside one atomic transaction, with `DON!!` entries excluded and `cards.block_icons` holding the sorted distinct active printing block icons per card.
    *   `sync_runs` records source reference, upstream revision/ETag, upserted/deactivated counts, warnings, and timestamp.
    *   `Standard Regulation` (`standard`) and `Extra Regulation` (`extra`) rulesets are loaded from `backend/data/formats/standard/*.json` and `backend/data/formats/extra/*.json`.
    *   `GET /health` returns `200` and `GET /api/v1/status` reports non-zero card/printing/set counts plus active ruleset metadata.
    *   Re-running both CLI commands leaves all table counts unchanged (zero duplicate rows).

### CUJ 2: Paste, Validate, Choose Mixed Printings, Save, and Export a Legal Deck

*   **Given:** The catalog and `Standard Regulation` ruleset are synced, and the user opens the Stage 0 frontend at `/`.
*   **When:** The user selects `Standard Regulation`, pastes a valid 51-card OPTCGSim decklist (`1x` Leader + `50` main-deck cards, including `4xOP01-016`), inspects the parsed list, splits `OP01-016` into `2x` base art and `2x` alternate art, clicks Save, and clicks Export.
*   **Then:**
    *   `POST /api/v1/decklists/parse` returns `is_analysis_ready = true`, `is_legal = true`, and deterministic `canonical_text`.
    *   `POST /api/v1/decks` returns `201` and persists one `Deck`, one immutable `DeckVersion` (`version_number = 1`) with canonical `DeckCard` rows (Leader + main deck), and `DeckPrintingPreference` rows reflecting `2x` base + `2x` alt art.
    *   Card thumbnails render via plain external `<img>` tags with zero `/_next/image` requests and fallback tiles on image failure.
    *   Export returns deterministic canonical OPTCGSim text (`1x<LEADER>` first, then main-deck lines sorted by `card_id`, aggregating `OP01-016` to `4xOP01-016`) that parses back to the exact same canonical `(card_id -> quantity)` map.

### CUJ 3: Save a Rule-Breaking Draft & Evaluate Across Standard vs. Extra Regulation

*   **Given:** A synced catalog containing a Block 1 card that has not been reprinted in an active Standard block, plus active `standard` and `extra` rulesets.
*   **When:** The user pastes a decklist of known `card_id`s containing the rotated Block 1 card (or only 48 main-deck cards) under `Standard Regulation`, clicks Save, and evaluates the saved deck under `Extra Regulation` (`?format_code=extra`).
*   **Then:**
    *   `POST /api/v1/decks` returns `201` with `is_legal = false` and typed violations (`BLOCK_ROTATED` listing the rotated `card_id`, and `MAIN_DECK_SIZE_INVALID` with `is_analysis_ready = false` when main-deck count is 48).
    *   The UI renders a `Not Legal` badge and each violation's reason and affected `card_id`s.
    *   Reading a 50-card rotated deck with `?format_code=extra` dynamically returns `is_legal = true` without modifying the immutable `DeckVersion`.

### CUJ 4: Reject Unknown `card_id`s and Syntax Errors on Parse/Save

*   **Given:** A synced catalog (or an unsynced empty catalog).
*   **When:** The user pastes a decklist containing a malformed line (`0xOP01-016` or garbage text) and an unknown card ID (`4xOP99-999`) and calls parse or save.
*   **Then:**
    *   `POST /api/v1/decklists/parse` returns `200` with `validation: null`, `canonical_text: null`, and **all** line-level `parse_errors` (1-based line number, raw text, code, message).
    *   `POST /api/v1/decks` rejects persistence with HTTP `422` and the same full `parse_errors` list without inserting any rows.
    *   If the catalog has zero active cards, `/parse` returns `catalog_empty: true` and `POST /api/v1/decks` rejects with HTTP `422` and `error_code: "CATALOG_EMPTY"`.

### CUJ 5: Create a New Deck Version, Project Printing Preferences on Read, and Diff Versions via API

*   **Given:** An existing saved `Deck` (`v1`) with `4xOP01-016` allocated as `2x` base art + `2x` alt art in `DeckPrintingPreference`.
*   **When:** A client calls `POST /api/v1/decks/{deck_id}/versions` with an updated list reducing `OP01-016` to `2` copies and adding `2xOP05-067`, then reads `GET /api/v1/decks/{deck_id}` (latest `v2`), `GET /api/v1/decks/{deck_id}?version_number=1`, and `GET /api/v1/decks/{deck_id}/diff?from_version=1&to_version=2`.
*   **Then:**
    *   `v1` remains unchanged and `v2` is inserted as a new immutable snapshot (`201`).
    *   Reading `v2` projects `OP01-016` cleanly clamped to `2` copies (preserving the user's explicit `2x` alt-art allocation first without mutating stored preferences), while reading `v1` still projects `2x` base + `2x` alt art (`4` copies).
    *   `GET /api/v1/decks/{deck_id}/diff?from_version=1&to_version=2` returns canonical mechanical deltas (`changed: OP01-016 4->2 (-2)`, `added: OP05-067 (+2)`) unaffected by artwork preference edits.

--------------------------------------------------------------------------------

## Technical Plan (Architecture)

### 1. System Architecture & Layer Boundaries

Stage 0 separates the backend into thin HTTP/CLI entry points, a `DeckService` + `ingest` orchestration layer, and a pure-Python domain layer with zero SQLAlchemy or FastAPI imports—reusable directly by Stage 1 (Deck Analyzer), Stage 2 (Goldfish Simulation), and Stage 5 (Meta Tracker).

```text
+-------------------------------------------------------------------------+
| frontend/ (Next.js 15 App Router, React 19, TypeScript, Tailwind v4)    |
|  - Single Stage 0 flow at /: Format -> Paste -> View/Legality           |
|    -> Split Arts -> Save New Deck -> Export Canonical Text              |
|  - Plain external <img loading="lazy" referrerPolicy="no-referrer">     |
|    (NO Next.js /_next/image server proxying of Bandai artwork)          |
+------------------------------------+------------------------------------+
                                     | HTTP JSON + text/plain (CORS)
                                     v
+-------------------------------------------------------------------------+
| backend/ (Python 3.12 + uv + FastAPI + Pydantic v2)                     |
|                                                                         |
|  [API Routers: health, formats, decks]   [Typer CLI: sync-cards,        |
|           |                                          sync-formats]      |
|           v                                           |                 |
|  [Services & Ingestion]                               |                 |
|   - DeckService (deck CRUD, parse, versions, diff)    |                 |
|   - ingest/ (punk_records, catalog_sync, format_sync) <                 |
|           |                                                             |
|           v                                                             |
|  [Pure Domain Layer] (zero SQLAlchemy / FastAPI imports)                |
|   - models.py (frozen dataclasses, ViolationTier, ViolationCode)        |
|   - parser.py (OPTCGSim/Egman parser, canonical export)                 |
|   - validator.py (3-tier: Parse / Structural / Dynamic Format Legality) |
|   - printings.py (default printing sort, read-time display projection)  |
|   - diff.py (canonical mechanical version delta)                        |
+------------------------------------+------------------------------------+
                                     | SQLAlchemy 2.0 + Alembic
                                     v
+-------------------------------------------------------------------------+
| SQLite MVP (WAL + PRAGMA foreign_keys=ON + busy_timeout=5000)           |
|  -> Portable to PostgreSQL (Uuid, JSON, UTCDateTime, batch migrations)  |
+-------------------------------------------------------------------------+
```

### 2. Relational Data Model (10 Tables — SQLAlchemy 2.0 + Alembic)

All ORM models inherit from a shared `DeclarativeBase` with explicit `MetaData` constraint naming conventions (`pk`, `fk`, `uq`, `ix`, `ck`), and **every `CheckConstraint` carries an explicit `name="..."`** so named constraint generation never raises `KeyError`. Alembic uses `render_as_batch=True` for SQLite compatibility and imports `app.db.models` in `alembic/env.py`.

SQLite database connections automatically ensure the parent directory exists for file-based URLs, pass `connect_args={"check_same_thread": False}` for FastAPI worker threadpools (and `StaticPool` for `:memory:` test engines), and execute via a SQLAlchemy `connect` listener (registered in both `app/db/session.py` and `alembic/env.py`):

```sql
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;
PRAGMA busy_timeout = 5000;
```

All timestamps use a custom `UTCDateTime(TypeDecorator)` wrapping `DateTime(timezone=True)` so SQLite reads always return timezone-aware UTC `datetime` objects matching PostgreSQL behavior. Internal surrogate PKs use SQLAlchemy's portable `Uuid(as_uuid=True)` (UUIDv4 generated at the application layer).

#### A. Catalog Tables

| Table | Columns & Types | Constraints & Notes |
| --- | --- | --- |
| `sets` | `code: String(32)` (PK), `name: String(255)`, `release_date: Date NULL`, `created_at: UTCDateTime`, `updated_at: UTCDateTime` | `release_date` is nullable because `punk-records` `packs.json` omits release dates. Multi-pack Promo normalization maps to `code = "P"` with deterministic `name = "Promos"`; other sets pick the lowest `pack_id` title. |
| `cards` | `card_id: String(32)` (PK), `name: String(255)`, `category: String(32)`, `colors: JSON`, `cost: Integer NULL`, `power: Integer NULL`, `counter: Integer NULL`, `life: Integer NULL`, `attributes: JSON`, `types: JSON`, `trigger_text: Text NULL`, `effect_text: Text NULL`, `block_icons: JSON`, `max_copies_override: Integer NULL`, `is_active: Boolean`, `created_at: UTCDateTime`, `updated_at: UTCDateTime` | Named `CHECK(category IN ('Leader','Character','Event','Stage'))`. `counter` stores `0`/`1000`/`2000` for `Character` (`0` when no printed counter icon) and `NULL` for `Leader`/`Event`/`Stage`. `has_trigger` is a derived Python property (`trigger_text is not None`). `block_icons` stores the sorted distinct integers from active `card_printings.block_icon` (`[]` when none). `max_copies_override` stores `50` for CR 5-1-2-4 cards (`NULL` defaults to `4`). |
| `card_printings` | `id: Uuid` (PK), `card_id: String(32)` (FK -> `cards.card_id`), `set_code: String(32)` (FK -> `sets.code`), `source_printing_key: String(64)` (UNIQUE), `raw_card_id: String(64)`, `pack_id: String(32)`, `rarity: String(32) NULL`, `block_icon: Integer NULL`, `image_url: String(512) NULL`, `is_active: Boolean`, `created_at: UTCDateTime`, `updated_at: UTCDateTime` | `source_printing_key` uses `{pack_id}:{raw_card_id}` so reprints across packs never collide. Index on `(card_id, is_active)`. No mutable `is_base` column or partial unique index; default printing is derived deterministically in `app/domain/printings.py`. |
| `sync_runs` | `id: Uuid` (PK), `sync_type: String(32)`, `source_ref: String(255)`, `upstream_revision: String(128) NULL`, `items_upserted: Integer`, `items_deactivated: Integer`, `warnings: JSON`, `synced_at: UTCDateTime` | Named `CHECK(sync_type IN ('cards','formats'))`. Stores completed atomic sync audit rows only; failed syncs roll back the transaction, print diagnostics to stderr, and exit `1`. For `cards`, `items_upserted` counts processed `card_printings` and `items_deactivated` counts newly soft-deprecated `card_printings`. For `formats`, `items_upserted` counts newly inserted `format_rulesets` (`0` on idempotent no-op) and `items_deactivated` is `0`. |

#### B. Format & Banlist Tables

| Table | Columns & Types | Constraints & Notes |
| --- | --- | --- |
| `formats` | `code: String(32)` (PK), `name: String(128)`, `description: Text NULL` | Seeded in migration `0001_initial_stage0_core.py` with `standard` (`Standard Regulation`) and `extra` (`Extra Regulation`). |
| `format_rulesets` | `id: Uuid` (PK), `format_code: String(32)` (FK -> `formats.code`), `version_label: String(64)`, `effective_from: UTCDateTime`, `allowed_block_icons: JSON NULL`, `rotation_exempt_card_ids: JSON`, `card_restrictions: JSON`, `pair_bans: JSON`, `manifest_sha256: String(64)`, `created_at: UTCDateTime` | Append-only immutable snapshots. `UNIQUE(format_code, version_label)` and `UNIQUE(format_code, effective_from)`. No mutable `is_active` column or partial unique index: active ruleset is resolved at read time via `WHERE format_code = :code AND effective_from <= :now ORDER BY effective_from DESC LIMIT 1`. `allowed_block_icons = NULL` allows all blocks (`extra`); non-null list (for example, `[2, 3, 4]`) enforces rotation (`standard`). `card_restrictions` stores `{card_id: max_copies}` (`0` = banned, `1..N` = restricted); `pair_bans` stores sorted `[card_a_id, card_b_id]` pairs with `card_a_id < card_b_id`. |

#### C. Deck & Printing Preference Tables

| Table | Columns & Types | Constraints & Notes |
| --- | --- | --- |
| `decks` | `id: Uuid` (PK), `name: String(255)`, `format_code: String(32)` (FK -> `formats.code`), `notes: Text NULL`, `created_at: UTCDateTime`, `updated_at: UTCDateTime` | No global `UNIQUE(name)` (multi-user additive). Current leader is derived in the response serializer from the latest `DeckVersion`'s cards. |
| `deck_versions` | `id: Uuid` (PK), `deck_id: Uuid` (FK -> `decks.id` ON DELETE CASCADE), `version_number: Integer`, `notes: Text NULL`, `created_at: UTCDateTime` | Immutable format-agnostic mechanical snapshot. `UNIQUE(deck_id, version_number)` and named `CHECK(version_number >= 1)`. |
| `deck_cards` | `deck_version_id: Uuid` (FK -> `deck_versions.id` ON DELETE CASCADE), `card_id: String(32)` (FK -> `cards.card_id`), `quantity: Integer` | Composite PK `(deck_version_id, card_id)`. Named `CHECK(quantity > 0)`. Stores **all** canonical cards in the snapshot, including Leader(s). |
| `deck_printing_preferences` | `deck_id: Uuid` (FK -> `decks.id` ON DELETE CASCADE), `printing_id: Uuid` (FK -> `card_printings.id`), `quantity: Integer` | Composite PK `(deck_id, printing_id)`. Named `CHECK(quantity > 0)`. Stores mixed artwork allocations per deck (for example, 2x base + 2x alt art); projected safely on read against any `DeckVersion`. |

### 3. Catalog & Format Ingestion Pipelines

#### A. `buhbbl/punk-records` Bulk Catalog Sync (`uv run optcg-home sync-cards`)

1. **Single-Archive Transport:** Downloads the single repository archive tarball (`PUNK_RECORDS_ARCHIVE_URL`, default `https://github.com/buhbbl/punk-records/archive/refs/heads/main.tar.gz`) in **1 HTTP request** via `httpx` with `follow_redirects=True` (required because GitHub archive URLs respond with `302` to `codeload.github.com`) and configurable timeout. Extracts `*/english/packs.json` (`list[dict]`) and `*/english/cards/{pack_id}.json` (`list[dict]`) in memory using Python's stdlib `tarfile` by stripping the leading `<top-dir>/english/` member prefix. Passing `--source-dir PATH` reads the same `packs.json` + `cards/{pack_id}.json` layout from disk (accepting either `<dir>/packs.json` or `<dir>/english/packs.json`). Records the HTTP response `ETag` strictly as audit metadata in `sync_runs.upstream_revision` in Stage 0 (no `If-None-Match`/`304` branch; local runs record `local:<dir>`).
2. **Upstream JSON Field Map (`buhbbl/punk-records` English layout):**

| Upstream Source Key | Target Column | Normalization Rule |
| --- | --- | --- |
| `packs.json`: `{id, raw_title, title_parts.label}` | `sets.code`, `sets.name` | If `pack_id == "569901"` or `"promo"` in `raw_title.lower()`, `code = "P"` and `name = "Promos"`; else strip hyphens and uppercase `title_parts.label` (for example, `OP-05` -> `OP05`, `ST-01` -> `ST01`), falling back to `pack_id`. |
| `card.id` | `card_printings.raw_card_id`, `cards.card_id` | Strip trailing suffix by splitting on `_` and taking segment `0`, uppercase, verify canonical regex `^[A-Z]+[0-9]*-[0-9]{3}$`. |
| `card.pack_id` + `card.id` | `card_printings.source_printing_key` | `{pack_id}:{raw_card_id}`. |
| `card.name`, `card.category` | `cards.name`, `cards.category` | Exclude rows where `category == "Don"`. |
| `card.colors`, `card.attributes`, `card.types` | `cards.colors`, `cards.attributes`, `cards.types` | Stored as sorted/deduplicated `JSON` string arrays; strip `"-"` placeholders. |
| `card.cost` | `cards.life` (Leader) / `cards.cost` (non-Leader) | For `Leader`: map `cost -> life`, set `cost = NULL`. |
| `card.power`, `card.counter` | `cards.power`, `cards.counter` | Normalize `"-"`/empty to `NULL`; for `Character`, normalize missing counter to `0`; for `Leader`/`Event`/`Stage`, set `counter = NULL`. |
| `card.trigger`, `card.effect` | `cards.trigger_text`, `cards.effect_text` | Normalize `"-"`/empty to `NULL`. Detect CR 5-1-2-4 text (`"you may have any number of this card in your deck"`, case-insensitive) and set `max_copies_override = 50`. |
| `card.rarity`, `card.block_number` | `card_printings.rarity`, `card_printings.block_icon` | Coerce `block_number: int \| str \| None` (normalizing `""`/`"-"` to `None` and parsing numeric strings to `int`). Record warning in `sync_runs.warnings` if a non-Promo card (`not card_id.startswith("P-")`) has `block_icon = NULL`. |
| `card.img_full_url` (fallback `img_url`) | `card_printings.image_url` | Validate `https://` scheme and host in `ALLOWED_IMAGE_HOSTS` (default `["en.onepiece-cardgame.com", "asia-en.onepiece-cardgame.com"]`); invalid URL -> `NULL` + warning in `sync_runs.warnings`. |

3. **Canonical Card Attribute Selection & Atomic Upsert:** Validate the full snapshot with Pydantic in memory before opening a single DB transaction. Canonical `cards` fields (`name`, `effect_text`, `trigger_text`, `colors`, `types`, `attributes`, stats) are populated from the card's deterministic base printing (selected by the same priority rule as §4C). Upsert `sets`, `cards`, and `card_printings` by natural keys; mark previously active rows absent from the new snapshot as `is_active = false` (never hard-deleting rows referenced by decks); recompute `cards.block_icons` as the sorted distinct non-null integers across active `card_printings`; and insert the completed `sync_runs` row inside the same transaction.

#### B. Declarative Format Rulesets Sync (`uv run optcg-home sync-formats`)

1. Reads immutable versioned JSON manifests recursively from `backend/data/formats/<format_code>/<version_label>.json` (default resolved relative to `backend/` via `Settings.formats_dir`, independent of CWD; overridable via `--manifests-dir`).
2. Each manifest declares `format_code`, `name`, `description`, `version_label`, `effective_from` (ISO-8601 UTC), `allowed_block_icons` (`list[int] | null`), `rotation_exempt_card_ids` (`list[str]`), `card_restrictions` (`[{card_id, max_copies}]`), and `pair_bans` (`[[card_a_id, card_b_id]]`).
3. Prerequisite: `sync-cards` must populate `cards` before `sync-formats` runs. Validates every referenced `card_id` exists in `cards` (active or soft-deprecated so historical manifests remain replayable), canonicalizes `card_a_id < card_b_id` for pair bans, and computes `manifest_sha256`.
4. Inside one atomic transaction: upserts `formats`; for each manifest, if `(format_code, version_label)` exists with identical `manifest_sha256`, skips it (idempotent no-op); if `(format_code, version_label)` exists with a different hash, rolls back and exits `1` to preserve append-only immutability; otherwise inserts the new `FormatRuleset` row and records the completed `sync_runs` row.

### 4. Pure-Python Domain Layer

#### A. Parser & Canonical Exporter (`backend/app/domain/parser.py`)

*   **Input Limits & Normalization:** Maximum `65,536` bytes and `500` non-empty lines (`INPUT_TOO_LARGE` / `LINE_LIMIT_EXCEEDED`). Strip UTF-8 BOM, normalize `\r\n`/`\r` to `\n`, and `.strip()` leading/trailing whitespace on every line before grammar matching.
*   **Accepted Line Grammar:**
    *   Skip blank lines, lines starting with `#` or `//`, and exact case-insensitive section headers (`Leader`, `Character(s)`, `Event(s)`, `Stage(s)`, `DON!!`, optionally followed by a parenthesized count and/or `:`).
    *   Accept card lines with quantity + canonical `card_id` in OPTCGSim/Egman formats (`4xOP01-016`, `4x OP01-016`, `4 OP01-016`), optionally followed by a trailing card name (`4xOP01-016 Nami`). Normalize `card_id` to uppercase and validate against canonical `<SET>-<3-DIGIT>` format (`OP05-119`, `ST01-001`, `EB01-012`, `PRB01-001`, `P-001`).
    *   Every other non-blank line emits `ParseError(line_number: int | None, raw_line: str, code="INVALID_SYNTAX", message=...)` with 1-based line numbers. Whole-input errors (`INPUT_TOO_LARGE`, `EMPTY_DECKLIST`) set `line_number = None` and `raw_line = ""`; `LINE_LIMIT_EXCEEDED` sets `line_number` to the 501st non-empty line; post-merge `INVALID_QUANTITY` sets `line_number` to the final duplicate line for that `card_id`.
    *   Per-line quantities `<= 0` or `> 50` emit `INVALID_QUANTITY` and are excluded from merging.
    *   Duplicate valid `card_id` lines are summed; if the **merged** sum for any `card_id` exceeds `50`, emit `INVALID_QUANTITY` so no saved version can ever produce unparseable canonical export text (preserving round-trip integrity).
    *   Collect **all** syntax, quantity, and `UNKNOWN_CARD_ID` errors across the entire input in one pass (emitting one error per occurrence line for unknown IDs). Emit `EMPTY_DECKLIST` only when zero valid card lines exist **and** zero syntax/quantity errors occurred.
*   **Canonical Export:** Given canonical `(card_id -> quantity)` and card categories, emit Leaders sorted by `card_id` ascending first, then non-Leaders sorted by `card_id` ascending, formatted as `{quantity}x{card_id}` joined with `\n` (no trailing newline).

#### B. Three-Tier Dynamic Legality Validator (`backend/app/domain/validator.py`)

Evaluates purely in memory (`O(deck_size + ruleset_size)`):

1. **Tier 1 — Parse Validity (`PARSE`):** Enforced before persistence (mapped to HTTP `422` on write endpoints). If active catalog count is `0`, fails with `CATALOG_EMPTY`. Any `ParseError` (`INPUT_TOO_LARGE`, `LINE_LIMIT_EXCEEDED`, `EMPTY_DECKLIST`, `INVALID_SYNTAX`, `INVALID_QUANTITY`) or `UNKNOWN_CARD_ID` (including soft-deprecated `cards.is_active == False` on new parses/writes) blocks saving.
2. **Tier 2 — Structural Integrity (`STRUCTURAL`, determines `is_analysis_ready`):**
    *   `LEADER_COUNT_INVALID`: sum of `quantity` across `category == "Leader"` != `1`. `card_ids` is `[]` when Leader count is `0`, or sorted Leader `card_id`s when `> 1`. `details: {"actual": int, "expected": 1}`.
    *   `MAIN_DECK_SIZE_INVALID`: sum of `quantity` across non-Leader cards != `50`. `details: {"actual": int, "expected": 50}`.
    *   `COPY_LIMIT_EXCEEDED`: emitted once per offending `card_id` where `quantity > (card.max_copies_override or 4)` for non-Leaders, or `quantity > 1` for any Leader. `details: {"actual": int, "limit": int}`.
    *   `is_analysis_ready = True` iff zero Tier 2 violations exist.
3. **Tier 3 — Dynamic Format Legality (`FORMAT`, determines `is_legal`):**
    *   If `ruleset is None` (no active ruleset loaded for `format_code` at `now(UTC)`), emit `FORMAT_RULESET_MISSING` (`details: {"format_code": str}`) and skip remaining Tier 3 rules (`is_legal = False`).
    *   `COLOR_MISMATCH`: evaluated only when Leader count == `1`; emitted once per offending main-deck `card_id` whose `colors` is not a non-empty subset of Leader `colors`. `details: {"card_colors": list[str], "leader_colors": list[str]}`.
    *   `BLOCK_ROTATED`: evaluated on **both Leader and main-deck cards** when `ruleset.allowed_block_icons is not None`; emitted once per offending `card_id` when `card.block_icons` is non-empty, `not any(b in ruleset.allowed_block_icons for b in card.block_icons)`, and `card_id not in ruleset.rotation_exempt_card_ids`. Cards with empty `block_icons` pass (fail-open per Decision 1). `details: {"card_block_icons": list[int], "allowed_block_icons": list[int]}`.
    *   `CARD_BANNED`: evaluated on **both Leader and main-deck cards**; emitted once per offending `card_id` present in `ruleset.card_restrictions` with `max_copies == 0`. `details: {"max_copies": 0}`.
    *   `CARD_RESTRICTED`: evaluated on **both Leader and main-deck cards**; emitted once per offending `card_id` present in `ruleset.card_restrictions` with `max_copies > 0` and `quantity > max_copies`. `details: {"actual": int, "max_copies": int}`.
    *   `PAIR_BANNED`: evaluated across Leader + main deck combined; emitted once per violated pair where both `card_a_id` and `card_b_id` exist in the deck. `details: {"pair": [card_a_id, card_b_id]}`.
    *   `is_legal = is_analysis_ready and (zero Tier 3 violations)`.

**Violation Shape & Ordering:** Every violation serializes as `{code, tier, message, card_ids, details}`, deterministically sorted by `(tier_order, code, tuple(card_ids))`.

#### C. Default Printing & Read-Time Display Projection (`backend/app/domain/printings.py`)

*   **Deterministic Default ("Base") Printing (`select_default_printing`):** Given a card's printings, prefer active printings first (falling back to inactive printings only if zero active printings exist for a historical saved deck; returning `None` if zero printings exist at all). Among candidates, pick the minimum under key `(0 if raw_card_id == card_id and set_code == card_id.split("-")[0] else 1, 0 if raw_card_id == card_id else 1, pack_id, raw_card_id, source_printing_key)`.
*   **Pure Read-Time Projection (`resolve_display_printings`):** Given a `DeckVersion`'s canonical `(card_id -> quantity)` map, the deck's saved `DeckPrintingPreference` rows, and available `CardPrinting`s:
    *   Ignore preferences whose `card_id` is absent from the requested `DeckVersion`.
    *   For each `card_id` in the version, if `SUM(pref.quantity) > version_quantity`, clamp non-mutatingly in memory by trimming the default printing first (then lexicographically descending `source_printing_key`) so explicit alternate-art choices survive cuts first.
    *   If `SUM(pref.quantity) < version_quantity`, add the unallocated remainder to the card's default printing—merging into its existing allocation row if present so no `printing_id` ever appears twice.
    *   Saved inactive printings (`is_active == False`) remain renderable with `is_active: false` on historical deck reads; if all printings of a card are absent, return a card-only fallback entry (`printing: null`).

#### D. Mechanical Version Diff (`backend/app/domain/diff.py`)

Pure function `diff_deck_versions(from_version, to_version, from_cards, to_cards)` comparing two canonical `(card_id -> quantity)` maps and returning `{from_version, to_version, added: [{card_id, quantity}], removed: [{card_id, quantity}], changed: [{card_id, from_quantity, to_quantity, delta}]}` sorted by `card_id` ascending. Cosmetic printing preference edits never appear in mechanical diffs.

### 5. REST API Contract (`/health` & `/api/v1`)

#### Unified Error Envelope & Exception Handling

Custom FastAPI exception handlers in `backend/app/main.py` normalize domain `422` errors, FastAPI `RequestValidationError` (`422`, `error_code: "REQUEST_VALIDATION_ERROR"`), `404` (`error_code: "NOT_FOUND"`), and `409` (`error_code: "VERSION_CONFLICT"`) into a single top-level JSON envelope (never nested under FastAPI's default `{"detail": ...}`):

```json
{
  "error_code": "PARSE_FAILED | CATALOG_EMPTY | UNKNOWN_FORMAT | INVALID_PRINTING_ALLOCATION | REQUEST_VALIDATION_ERROR | NOT_FOUND | VERSION_CONFLICT",
  "message": "Human-readable explanation",
  "parse_errors": [
    {"line_number": 3, "raw_line": "4xOP99-999", "code": "UNKNOWN_CARD_ID", "message": "Card OP99-999 not found in catalog"}
  ],
  "details": {}
}
```

#### Core Response DTO Shapes

*   `PrintingDTO`: `{id: uuid, card_id: str, set_code: str, raw_card_id: str, pack_id: str, rarity: str | null, block_icon: int | null, image_url: str | null, is_active: bool}`.
*   `DisplayPrintingAllocationDTO`: `{printing: PrintingDTO | null, quantity: int}`.
*   `ParsedCardDTO`: `{card_id: str, name: str, category: str, colors: list[str], cost: int | null, power: int | null, counter: int | null, life: int | null, attributes: list[str], types: list[str], trigger_text: str | null, has_trigger: bool, effect_text: str | null, block_icons: list[int], quantity: int, default_printing_id: uuid | null, available_printings: list[PrintingDTO]}`.
*   `DeckVersionCardDTO`: `ParsedCardDTO` fields plus `display_printings: list[DisplayPrintingAllocationDTO]`.
*   `ValidationViolationDTO`: `{code: str, tier: str, message: str, card_ids: list[str], details: dict}`.
*   `ValidationReportDTO`: `{format_code: str, ruleset_id: uuid | null, ruleset_version_label: str | null, is_analysis_ready: bool, is_legal: bool, leader_count: int, main_deck_count: int, violations: list[ValidationViolationDTO]}`.
*   `DeckSummaryDTO`: `{id: uuid, name: str, format_code: str, leader_card_id: str | null, latest_version_number: int, is_analysis_ready: bool, is_legal: bool, updated_at: iso8601}` (`leader_card_id` is populated only when latest version has exactly 1 Leader; otherwise `null`).
*   `DeckDetailDTO`: `{id: uuid, name: str, format_code: str, notes: str | null, created_at: iso8601, updated_at: iso8601, version: {id: uuid, version_number: int, notes: str | null, created_at: iso8601}, cards: list[DeckVersionCardDTO], canonical_text: str, validation: ValidationReportDTO}`.
*   `SyncRunDTO`: `{id: uuid, sync_type: str, source_ref: str, upstream_revision: str | null, items_upserted: int, items_deactivated: int, warnings: list[str], synced_at: iso8601}`.

#### Endpoints

| Endpoint | Status Codes | Request & Response Contract |
| --- | --- | --- |
| `GET /health` | `200`, `503` | Runs `SELECT 1` on DB. Returns `{"status": "ok"}` (`200`) or `{"status": "error"}` (`503`). |
| `GET /api/v1/status` | `200` | Returns `{"counts": {"cards": int, "card_printings": int, "sets": int}, "last_sync": {"cards": SyncRunDTO \| null, "formats": SyncRunDTO \| null}, "active_formats": [{"code": str, "name": str, "active_ruleset": {"id": uuid, "version_label": str, "effective_from": iso8601} \| null}]}`. |
| `GET /api/v1/formats` | `200` | Returns `{"items": [{"code": str, "name": str, "description": str \| null, "active_ruleset": {"id": uuid, "version_label": str, "effective_from": iso8601} \| null}]}`. |
| `POST /api/v1/decklists/parse` | `200`, `422` (`UNKNOWN_FORMAT`) | Accepts `{"raw_text": str, "format_code": str}`. Returns `200` with `{"catalog_empty": bool, "parse_errors": list[ParseError], "canonical_text": str \| null, "parsed_cards": list[ParsedCardDTO], "validation": ValidationReportDTO \| null}`. When `catalog_empty` is `true` or `parse_errors` is non-empty, `canonical_text` and `validation` are `null`. |
| `GET /api/v1/decks` | `200` | Query params `?limit=50&offset=0` (`1 <= limit <= 100`, ordered by `updated_at DESC`). Returns `{"items": list[DeckSummaryDTO], "total": int, "limit": int, "offset": int}`. |
| `POST /api/v1/decks` | `201`, `422` | Accepts `{"name"?: str \| null, "format_code": str, "raw_text": str, "notes"?: str \| null, "printing_preferences"?: [{"printing_id": uuid, "quantity": int}]}`. Blank/omitted `name` defaults to `"Untitled Deck"`. Rejects `422` on `CATALOG_EMPTY`, `UNKNOWN_FORMAT`, parse errors / unknown or inactive `card_id`s, or invalid `printing_preferences` (unknown/inactive/duplicate `printing_id`, `quantity <= 0`, card absent from parsed list, or `SUM > card_quantity`). Allows saving structurally/format-illegal decks (`is_legal = false` / `FORMAT_RULESET_MISSING`) and returns `201` with `DeckDetailDTO`. |
| `GET /api/v1/decks/{deck_id}` | `200`, `404`, `422` | Optional `?version_number=N` (defaults to latest; `404` if missing) and `?format_code=` override (`422` if unknown format). Returns `DeckDetailDTO` with projected `display_printings` from `resolve_display_printings` and dynamic `validation`. |
| `PATCH /api/v1/decks/{deck_id}` | `200`, `404`, `422` | Accepts `{"name"?: str \| null, "format_code"?: str, "notes"?: str \| null}`. Blank `name` defaults to `"Untitled Deck"`; explicit `notes: null` clears notes while omitted `notes` leaves it unchanged; updates `decks.updated_at`. Returns updated `DeckDetailDTO`. |
| `DELETE /api/v1/decks/{deck_id}` | `204`, `404` | Deletes deck and cascades versions, cards, and printing preferences. Individual `DeckVersion` rows cannot be deleted independently. |
| `POST /api/v1/decks/{deck_id}/versions` | `201`, `404`, `409`, `422` | Strictly mechanical: accepts `{"raw_text": str, "notes"?: str \| null}`. Appends immutable `v(N+1)` (catching `IntegrityError` on `UNIQUE(deck_id, version_number)` -> `409 Conflict`) and bumps `decks.updated_at`. Does not mutate `deck_printing_preferences`. Returns `201` with updated `DeckDetailDTO`. |
| `PUT /api/v1/decks/{deck_id}/printings` | `200`, `404`, `422` | Accepts `{"printing_preferences": [{"printing_id": uuid, "quantity": int}]}`. Replaces all `deck_printing_preferences` for the deck without creating a new `DeckVersion` and bumps `decks.updated_at`. Strictly validates (`422` on unknown/inactive/duplicate `printing_id`, `quantity <= 0`, card absent from latest version, or `SUM(quantity) > latest_version.quantity`). Executes `DELETE` + `session.flush()` before inserting replacement rows. Returns updated `DeckDetailDTO`. |
| `GET /api/v1/decks/{deck_id}/versions/{version_number}/export` | `200`, `404` | Returns `text/plain; charset=utf-8` deterministic canonical OPTCGSim decklist (`Leader` first, sorted `card_id`). |
| `GET /api/v1/decks/{deck_id}/diff` | `200`, `404`, `422` | Required query params `from_version` and `to_version` (integers `>= 1`, same deck). Returns `404` if deck or either version does not exist; `from_version == to_version` returns `200` with empty `added`/`removed`/`changed`; `from_version > to_version` returns `200` with the reverse delta. |

### 6. Stage 0 Frontend Architecture (`frontend/`)

*   **Stack:** Next.js 15 (App Router) + React 19 + TypeScript (strict) + Tailwind CSS v4 (`@tailwindcss/postcss`) + `shadcn/ui` primitives (`button`, `badge`, `card`, `input`, `select`, `textarea`) + `lucide-react` + npm `geist` font package (no build-time Google Fonts network requests). `next.config.ts` sets `images: { unoptimized: true }`, and `eslint.config.mjs` disables `@next/next/no-img-element`.
*   **Scope (Single Page at `/` — Create-Only Save):**
    1. Format selector (`Standard Regulation` / `Extra Regulation`) loaded from `GET /api/v1/formats`, plus optional deck name input (falls back to `"Untitled Deck"` on backend when blank).
    2. Monospace decklist paste textarea triggering `POST /api/v1/decklists/parse` on a 300 ms debounce (and on format change, cancelling stale requests via `AbortController`) plus an explicit **Parse** button.
    3. Status and validation banner rendering `CATALOG_EMPTY`, all 1-based `parse_errors`, or dynamic legality badge (`Legal` emerald / `Not Legal` rose) with structured violation reasons and affected `card_id`s.
    4. Parsed card list split into **Leader** and **Main Deck** sections: dark-first `docs/design-system.md` tokens, accessible 6-color OPTCG badges (`1px zinc-400` border on `Black`, dark text `#052E16` on solid `Green` and `#18181B` on solid `Yellow`, 50/50 split dual-color Leaders), `tabular-nums` counts/cost/power/counter, plain `<img src={imageUrl} loading="lazy" referrerPolicy="no-referrer">` inside a fixed `aspect-[63/88]` container with skeleton loader and structured fallback card tile on `onError` or `null` URL.
    5. Inline `PrintingAllocator`: single-printing cards show a static label (`set_code · rarity`); multi-printing cards allow splitting copies across available printings labeled `{set_code} · {rarity} ({raw_card_id})` enforcing `SUM(allocated) <= card_quantity` (unallocated remainder displays the default printing). Editing textarea quantities automatically clamps/prunes local allocation state to prevent stale `422` errors on save.
    6. **Save Deck** button (`POST /api/v1/decks` — create-only in Stage 0, enabled for `is_legal: false` drafts and disabled only on blank input, `catalog_empty`, `parse_errors.length > 0`, or in-flight parse) displaying saved deck ID confirmation, and **Export / Copy Canonical Text** button (copying `canonical_text` from `/parse` before saving, or fetching `GET /api/v1/decks/{id}/versions/1/export` after saving). Editing `raw_text`, changing `format_code`, or modifying printing allocations clears `savedDeckId` so Export reverts to `/parse`'s `canonical_text`.
*   **API Connectivity:** Browser client reads `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`); FastAPI enables `CORSMiddleware` with origins from `CORS_ORIGINS` (default `["http://localhost:3000"]`).

--------------------------------------------------------------------------------

## Non-Functional Requirements

*   **Security & IP Compliance:**
    *   Bandai card artwork is never downloaded, mirrored, cached on disk, or proxied via Next.js `/_next/image`. All card thumbnails use plain external `<img>` tags with `loading="lazy"` and `referrerPolicy="no-referrer"`.
    *   `sync-cards` validates `image_url` uses `https://` and a host in `ALLOWED_IMAGE_HOSTS`, rejecting `javascript:`, `data:`, or unexpected hosts.
    *   Decklist parse/save endpoints cap input at `65,536` bytes and `500` non-empty lines to prevent memory exhaustion and SQLite bind-parameter limit failures (`SQLITE_MAX_VARIABLE_NUMBER`).
    *   No secrets, credentials, or local `.db` files are committed to git (`.gitignore` and `security-gate` `pre-push` hook).
*   **Performance & Latency (Estimates & Targets):**
    *   Expected catalog footprint (~1,500–2,500 canonical cards, ~3,000–5,000 printings, <100 sets, <500 format rules) is estimated at 5–15 MB in SQLite.
    *   Single-archive `punk-records` sync uses 1 HTTP request per run (safe under GitHub's 60 req/hr unauthenticated limit).
    *   Read endpoints eager-load deck cards via `selectinload` and load the active ruleset once per format per request; target in-memory legality latency is <2 ms per 50-card deck.
*   **Rollout, Reliability & Rollback:**
    *   All schema changes ship as reversible Alembic migrations (`upgrade` and `downgrade`) using `render_as_batch=True` and named constraints for SQLite/PostgreSQL parity.
    *   Catalog and format syncs validate full payloads in memory before opening a single DB transaction; failed runs roll back without partial writes.
    *   All backend unit/integration tests and GitHub Actions CI run offline using checked-in golden JSON fixtures.

--------------------------------------------------------------------------------

## Risks & Mitigations

| Risk / Limit | Failure Mode & Impact | Mitigation |
| --- | --- | --- |
| **Upstream `buhbbl/punk-records` drift or outage** | Community repo changes JSON keys, removes printings, or goes offline; sync fails or breaks historical deck FKs. | Validate full snapshot in memory before writing (failed runs roll back, preserving last-known-good catalog); soft-deprecate removed printings (`is_active = false`, never hard-delete); support `--source-dir` local snapshots. |
| **Unauthenticated Stage 0 write APIs** | Exposing `POST`/`PATCH`/`DELETE` endpoints on a public interface before Backlog auth allows unauthorized writes. | Bind `uvicorn` to `127.0.0.1` by default, restrict CORS to `localhost:3000`, and document local-only deployment until authentication lands. |
| **SQLite single-writer lock contention** | Running `sync-cards` (~7,500 upserts in one transaction) while concurrent API writes arrive can hit `SQLITE_BUSY`. | Enable `PRAGMA journal_mode=WAL` and `PRAGMA busy_timeout=5000`; `sync-cards` is an occasional operator CLI run on a personal instance, and schema remains portable to PostgreSQL. |
| **External Bandai image hotlink breakage** | Bandai changes CDN paths or blocks hotlinks, leaving blank thumbnails or layout shifts. | Enforce fixed `aspect-[63/88]` containers, `referrerPolicy="no-referrer"`, `loading="lazy"`, and structured `CardThumbnail` fallback tiles displaying `card_id`, name, color bar, cost, power, and counter. |
| **CR 5-1-2-4 rules-text heuristic fragility** | Future Bandai wording variations or non-50 copy limits (e.g., "up to 8 copies") could miss the substring matcher. | Log matched CR 5-1-2-4 cards in `sync_runs.warnings` for operator visibility and keep `cards.max_copies_override` as an integer column so non-50 caps require no schema change. |
| **Fail-open `NULL` `block_icons` misclassification** | Old rotated promos or malformed cards with missing `block_number` pass `Standard Regulation` rotation checks. | Log warnings in `sync_runs.warnings` for any non-Promo card missing `block_number`; rotated promos can be explicitly capped at `0` in `standard` format manifests if needed. |
| **Unbounded deck list queries** | Evaluating dynamic legality across thousands of saved decks in one `GET /api/v1/decks` call degrades latency. | Enforce `?limit=50&offset=0` (`max limit=100`) pagination and bulk `selectinload` eager loading from Stage 0. |

--------------------------------------------------------------------------------

## Alternatives Considered

### Alternative A: Reuse `../optcg-knowledge/data/optcg.db` Directly or Extract a Shared Ingestor Package

*   **Pros:** Avoids re-implementing `punk-records` normalization and Bandai restriction parsing already present in the sibling `../optcg-knowledge` repository.
*   **Cons:** Reading a sibling local SQLite database couples `optcg-home` to an external relative filesystem path and internal schema, breaking GitHub Actions CI, future Postgres migration, and cloud deployment. Extracting a shared Python package adds cross-repository release and versioning overhead before `optcg-home` has an MVP.
*   **Reason for Rejection:** Self-contained bulk archive ingestion from `buhbbl/punk-records` plus git-tracked format manifests keeps `optcg-home` independently testable in CI and deployable without cross-repo filesystem coupling.

### Alternative B: SQLModel Instead of Pure SQLAlchemy 2.0 + Pydantic v2

*   **Pros:** Reduces boilerplate on simple single-table CRUD models by combining ORM definitions and API schemas in one class hierarchy.
*   **Cons:** Couples database persistence schemas to HTTP DTOs, introduces friction with Alembic `autogenerate` and SQLite batch migrations, and complicates typed `JSON`/`Uuid` portability and explicit read-model projections (three-tier validation results and printing overlays).
*   **Reason for Rejection:** Pure SQLAlchemy 2.0 ORM models paired with Pydantic v2 API schemas provide explicit layer boundaries, predictable Alembic migrations, and direct control over SQLite-to-Postgres portability.

### Alternative C: Single-Printing `Card` Model (Deferring `CardPrinting` to Stage 4)

*   **Pros:** Smaller Stage 0 catalog schema and no printing picker in the Stage 0 UI.
*   **Cons:** Prevents selecting and mixing alternate-art printings in Stage 0, collapses per-printing `block_icon` data needed for Standard reprint rotation, and defers a core schema split required for Stage 4 portfolio pricing.
*   **Reason for Rejection:** Supporting multiple printings per `card_id` and mixed-art deck allocations is a core Stage 0 requirement, and per-printing `block_icon` data is required for accurate Standard rotation on reprints.

### Alternative D: Key Immutable `DeckCard` Directly on `(deck_version_id, printing_id)`

*   **Pros:** Records historical per-version artwork choices directly inside each `DeckVersion` snapshot without a separate preference table.
*   **Cons:** Canonical OPTCGSim/Egman text (`4xOP01-016`) cannot encode printing IDs, so re-importing exported text cannot round-trip printing rows; cosmetic art swaps force new immutable `DeckVersion` rows, adding non-gameplay churn to diffs and fragmenting Stage 3 per-version match sample sizes (`n < 10` warnings) and Stage 2 A/B comparisons.
*   **Reason for Rejection:** Extracting artwork allocations into deck-scoped `DeckPrintingPreference` (projected purely on read) while keeping `DeckVersion`/`DeckCard` strictly mechanical preserves canonical text round-trips, gameplay-only diffs, and unfragmented Stage 3 analytics.

### Alternative E: Flat Mutable Format/Banlist Tables Without `effective_from` or Versioned Manifests

*   **Pros:** One fewer parent table (`format_rulesets`) and in-place updates when Bandai changes the banlist.
*   **Cons:** Overwriting rules in place turns banlist maintenance into manual SQL edits, breaks environment reproducibility, retroactively flips historical Stage 3 match decks to `not legal`, and leaves Stage 5 without dated banlist milestones for meta charts.
*   **Reason for Rejection:** Git-tracked immutable versioned JSON manifests loaded into append-only `format_rulesets` snapshots provide reproducible CI-validated rules and historical legality readiness without extra relational join tables.

### Alternative F: Static `is_legal` Flag Frozen at Save Time / Blocking Illegal Drafts on Save

*   **Pros:** Simpler read queries (no runtime legality check) and guarantees every saved `DeckVersion` satisfies all rules at insert time.
*   **Cons:** Freezes stale legality after rotations or banlist updates, and blocks players from saving work-in-progress or rotated drafts.
*   **Reason for Rejection:** Only parse errors and unknown `card_id`s block saving; computing legality dynamically against active format rules keeps drafts saveable and legality current.

### Alternative G: Normalized Join Tables for `colors`, `types`, and `attributes`

*   **Pros:** Allows dialect-independent SQL filtering and DB-level color vocabulary constraints.
*   **Cons:** Adds three extra join tables, ORM relationships, and sync write paths for a ~2,500-card catalog that fits in memory in milliseconds.
*   **Reason for Rejection:** Portable SQLAlchemy `JSON` columns on `cards` (validated via Pydantic at sync) keep Stage 0 schema and eager loading simpler while remaining SQLite- and Postgres-compatible.

### Alternative H: Fail-Closed `NULL` Promo Blocks in `Standard Regulation`

*   **Pros:** Prevents unmapped old promos without `block_number` from passing Standard checks.
*   **Cons:** Flags newly released valid promos missing `block_number` in `punk-records` as `not legal` until manually whitelisted in format manifests.
*   **Reason for Rejection:** Fail-open handling for empty `block_icons` avoids constant manual promo whitelisting, paired with `sync_runs` warnings on non-Promo cards lacking `block_number`.

### Alternative I: Autoincrement Integer PKs for Internal Entities

*   **Pros:** Shorter URLs and slightly smaller secondary indexes.
*   **Cons:** Complicates offline client-side ID creation for Stage 3 PWA match logging, requires sequence resets during SQLite-to-Postgres migration, and exposes sequential resource counts when multi-user auth lands.
*   **Reason for Rejection:** Portable UUIDv4 PKs via SQLAlchemy `Uuid(as_uuid=True)` support offline PWA sync, clean Postgres migration, and multi-user readiness.

### Alternative J: Multi-Page Stage 0 Frontend (Saved Decks, Version History, and Diff UI)

*   **Pros:** Exposes every Stage 0 backend endpoint in the browser in Stage 0.
*   **Cons:** Adds multiple UI screens that Stage 1 (Deck Analyzer charts, probability calculators, and stat diffs) will immediately replace.
*   **Reason for Rejection:** Scoping Stage 0 UI to a single paste -> validate -> split arts -> save -> export page delivers Stage 0 acceptance criteria without building throwaway Stage 1 views.

--------------------------------------------------------------------------------

## Additional Resources

*   [ROADMAP.md](../../../ROADMAP.md) — Product roadmap and Stage 0–6 acceptance criteria.
*   [AGENTS.md](../../../AGENTS.md) — Repository architecture, domain guardrails, EGM conventions, and security-gate rules.
*   [docs/domain-rules.md](../../domain-rules.md) — Canonical `card_id` format, OPTCG deck legality invariants, and math guardrails.
*   [docs/design-system.md](../../design-system.md) — Dark-first tokens, 6 OPTCG color tokens, and card artwork fallback rules.
*   [docs/egm/stage-0-core/concepts_brief.md](./concepts_brief.md) — Stage 0 concept brief and architectural trade-off summary.
*   [buhbbl/punk-records](https://github.com/buhbbl/punk-records) — Upstream English OPTCG card dataset.
*   [Bandai OPTCG Official Restrictions](https://en.onepiece-cardgame.com/rules/restriction/) — Official banlist and restriction reference.

## Future Improvements

*   **Automated Bandai Restriction Sync:** Add an optional CLI command in a later stage to fetch and diff the [Bandai OPTCG Official Restrictions](https://en.onepiece-cardgame.com/rules/restriction/) page against `backend/data/formats/`, emitting PR-ready dated manifest files instead of manual edits.
*   **Historical Ruleset Query Endpoints (Stage 3/5):** Add `?as_of=` / `?ruleset_id=` evaluation and `GET /api/v1/formats/{code}/rulesets` once Stage 3 match logs and Stage 5 meta timelines consume point-in-time legality.
*   **Printing-Aware Extended Export (Stage 4):** Add an optional JSON or comment-annotated backup export if users need to transfer mixed artwork allocations across instances while keeping canonical OPTCGSim text unchanged.
*   **OpenAPI Type Generation & Frontend Component Tests (Stage 1):** Wire `openapi-typescript` so TypeScript DTOs stay automatically synchronized with FastAPI's OpenAPI schema, and add Vitest component tests for `PrintingAllocator` and analytical UI components.
*   **Directory-Scoped Harness Rules & Structured Request Middleware:** Add `backend/AGENTS.md`, `frontend/AGENTS.md`, and request-ID middleware once codebase size or cloud deployment justifies them.

--------------------------------------------------------------------------------

## Detailed Implementation Plan

Implementation is split into **6 phases**. Each phase leaves the repository buildable and verifiable via its checkpoint command before the next phase begins.

### Phase 1: Backend Scaffold, Portable SQLAlchemy 2.0 Schema & Initial Migration

#### Target Files
1. `backend/pyproject.toml` (Create): Python `>=3.12` project `optcg-home-backend`; `[build-system]` using `hatchling` with `[tool.hatch.build.targets.wheel] packages = ["app"]`; runtime dependencies (`fastapi`, `uvicorn[standard]`, `sqlalchemy>=2.0`, `alembic`, `pydantic>=2.0`, `pydantic-settings`, `httpx`, `typer`); PEP 735 `[dependency-groups] dev = ["pytest", "pytest-cov", "ruff"]` (installed automatically by `uv sync --frozen`); console script `optcg-home = "app.cli:app"`; `ruff` (`line-length = 100`, `target-version = "py312"`, rules `E/F/I/UP/B/SIM`) and `pytest` configuration.
2. `backend/uv.lock` (Create — generated via `uv lock`).
3. `backend/.env.example` (Create): `DATABASE_URL=sqlite:///./data/optcg_home.db`, `CORS_ORIGINS=["http://localhost:3000"]`, `PUNK_RECORDS_ARCHIVE_URL=https://github.com/buhbbl/punk-records/archive/refs/heads/main.tar.gz`, `ALLOWED_IMAGE_HOSTS=["en.onepiece-cardgame.com","asia-en.onepiece-cardgame.com"]`, `# FORMATS_DIR=` (optional override), `LOG_LEVEL=INFO`.
4. `.gitignore` (Modify): Add `frontend/next-env.d.ts` (keeping `backend/data/formats/` tracked).
5. `backend/app/__init__.py`, `backend/app/config.py` (Create): `Settings(BaseSettings)` with `SettingsConfigDict(env_file=".env", extra="ignore")`, CWD-independent `formats_dir` resolving relative paths against `backend/`, and `@lru_cache def get_settings() -> Settings`.
6. `backend/app/db/__init__.py`, `backend/app/db/base.py`, `backend/app/db/session.py` (Create): `Base(DeclarativeBase)` with explicit constraint naming conventions; `UTCDateTime(TypeDecorator)` with `cache_ok = True` normalizing bound datetimes to UTC and re-attaching `timezone.utc` on naive SQLite reads; lazy engine/session factory (cached on `get_settings()`, resettable in tests) creating SQLite parent directories only when `url.database` is non-empty and not `":memory:"`, passing `connect_args={"check_same_thread": False}` (and `StaticPool` for `:memory:`), registering `PRAGMA foreign_keys=ON`, `PRAGMA journal_mode=WAL`, and `PRAGMA busy_timeout=5000`; and `get_db()`.
7. `backend/app/db/models/__init__.py`, `backend/app/db/models/catalog.py`, `backend/app/db/models/format.py`, `backend/app/db/models/deck.py`, `backend/app/db/models/sync.py` (Create): 10 SQLAlchemy 2.0 ORM models (`Set`, `Card`, `CardPrinting`, `SyncRun`, `Format`, `FormatRuleset`, `Deck`, `DeckVersion`, `DeckCard`, `DeckPrintingPreference`) with explicit `name="..."` on every `CheckConstraint` and `Uuid(as_uuid=True)` surrogate PKs.
8. `backend/alembic.ini`, `backend/alembic/script.py.mako`, `backend/alembic/env.py`, `backend/alembic/versions/0001_initial_stage0_core.py` (Create): `alembic.ini` leaves `sqlalchemy.url =` empty; `env.py` imports `app.db.models`, resolves `config.get_main_option("sqlalchemy.url") or Settings().database_url`, ensures SQLite parent directory exists for file DBs, enables `PRAGMA foreign_keys=ON`, and sets `render_as_batch=True`. Migration `0001` uses `sa.DateTime(timezone=True)`, creates all 10 tables, named constraints, and indexes, seeds `formats` (`standard`, `extra`), and implements `downgrade()` dropping tables in strict reverse FK order (`deck_printing_preferences`, `deck_cards`, `deck_versions`, `decks`, `format_rulesets`, `formats`, `card_printings`, `cards`, `sets`, `sync_runs`).
9. `backend/tests/__init__.py`, `backend/tests/conftest.py`, `backend/tests/integration/__init__.py`, `backend/tests/integration/test_migrations.py` (Create): `conftest.py` calls `get_settings.cache_clear()` (and resets lazy DB engine caches) and provides isolated per-test `tmp_path` SQLite DBs; `test_migrations.py` verifies `upgrade head -> downgrade base -> upgrade head`, seeded `formats`, and SQLite FK enforcement.

*   **Phase 1 Checkpoint:** `cd backend && uv run ruff check . && uv run alembic upgrade head && uv run pytest tests/integration/test_migrations.py -v`

---

### Phase 2: Pure-Python Domain Layer & Unit Tests

#### Target Files
10. `backend/app/domain/__init__.py`, `backend/app/domain/models.py` (Create): Frozen dataclasses and enums (`CardCategory`, `ViolationTier`, `ViolationCode` including `INPUT_TOO_LARGE` and `LINE_LIMIT_EXCEEDED`, `ParseError(line_number: int | None, raw_line: str, code, message)`, `ParseResult`, `CardSnapshot`, `PrintingSnapshot`, `FormatRulesetSnapshot`, `ValidationViolation`, `ValidationReport`, `DisplayPrintingAllocation`, `MechanicalDiff`).
11. `backend/app/domain/parser.py` (Create): `parse_decklist(raw_text: str) -> ParseResult` and `export_canonical_decklist(entries: Mapping[str, int], categories: Mapping[str, CardCategory]) -> str` implementing §4A (65,536-byte / 500-line caps, BOM/CRLF/per-line `.strip()`, post-merge `<= 50` cap, `EMPTY_DECKLIST` suppression on parse errors, no trailing newline on export).
12. `backend/app/domain/validator.py` (Create): `validate_deck(card_quantities, cards_by_id, ruleset) -> ValidationReport` implementing §4B (Tier 2 `is_analysis_ready`, Tier 3 `is_legal` with `block_icons` set intersection, fail-open on empty `block_icons`, Leader + main-deck coverage on rotation/bans/restrictions/pair bans, `FORMAT_RULESET_MISSING`, and deterministic violation sort order).
13. `backend/app/domain/printings.py` (Create): `select_default_printing(card_id: str, printings: Sequence[PrintingSnapshot]) -> PrintingSnapshot | None` and `resolve_display_printings(version_cards, preferences, printings_by_card) -> dict[str, list[DisplayPrintingAllocation]]` implementing §4C (non-mutating read-time clamping preserving alt arts first, merging unallocated remainder into default printing without duplicate `printing_id`s, retaining inactive printings with `is_active: false` and returning `printing: null` when all printings are missing).
14. `backend/app/domain/diff.py` (Create): `diff_deck_versions(from_version, to_version, from_cards, to_cards) -> MechanicalDiff`.
15. `backend/tests/unit/__init__.py`, `backend/tests/unit/test_parser.py`, `backend/tests/unit/test_validator.py`, `backend/tests/unit/test_printings.py`, `backend/tests/unit/test_diff.py` (Create): Unit tests covering the §4A parser grammar variations, merged-sum `> 50` round-trip guard, input-cap error codes, every `ViolationCode`, multi-printing `block_icons` set intersection (rotated base printing with an active-block reprint), empty `block_icons` (`block_icon = NULL`) fail-open, CR 5-1-2-4 `> 4` copies, read-time printing clamping/merging, and mechanical diff edge cases.

*   **Phase 2 Checkpoint:** `cd backend && uv run ruff check . && uv run pytest tests/unit -v --cov=app/domain --cov-branch --cov-fail-under=90`

---

### Phase 3: Ingestion Adapters, Versioned Format Manifests, Golden Fixtures & Sync Tests

#### Target Files
16. `backend/data/formats/standard/2026-04-01.json`, `backend/data/formats/extra/2026-04-01.json` (Create): Initial immutable format manifests (synthetic Stage 0 baseline using valid canonical `punk-records` IDs; operators update with dated manifests on each Bandai revision):
    *   `standard/2026-04-01.json`: `format_code: "standard"`, `name: "Standard Regulation"`, `description: "Official rotating format using active Block Icons."`, `version_label: "2026-04-01"`, `effective_from: "2026-04-01T00:00:00Z"`, `allowed_block_icons: [2, 3, 4]`, `rotation_exempt_card_ids: []`, `card_restrictions: [{"card_id": "OP02-117", "max_copies": 0}, {"card_id": "OP05-041", "max_copies": 0}, {"card_id": "OP06-086", "max_copies": 0}, {"card_id": "ST06-015", "max_copies": 0}]`, `pair_bans: []`.
    *   `extra/2026-04-01.json`: `format_code: "extra"`, `name: "Extra Regulation"`, `description: "Non-rotating format where all Block Icons are legal."`, `version_label: "2026-04-01"`, `effective_from: "2026-04-01T00:00:00Z"`, `allowed_block_icons: null`, `rotation_exempt_card_ids: []`, `card_restrictions: [{"card_id": "OP02-117", "max_copies": 0}, {"card_id": "OP05-041", "max_copies": 0}, {"card_id": "OP06-086", "max_copies": 0}, {"card_id": "ST06-015", "max_copies": 0}]`, `pair_bans: []`.
17. `backend/app/ingest/__init__.py`, `backend/app/ingest/punk_records.py`, `backend/app/ingest/catalog_sync.py`, `backend/app/ingest/format_sync.py` (Create):
    *   `punk_records.py`: Pydantic ingestion schemas and `load_punk_records(archive_url | source_dir)` fetching the single archive tarball via `httpx` with `follow_redirects=True` + `tarfile` stripping `<top-dir>/english/` (or reading `--source-dir` from `<dir>/` or `<dir>/english/`), parsing `packs.json` (`list[dict]`) and `cards/{pack_id}.json` (`list[dict]`), coercing `block_number: int | str | None`, applying §3A normalization, filtering `DON!!`, mapping Leader `cost -> life`, CR 5-1-2-4 detection, `https://` allowlist validation, and deterministic Promo/set code mapping.
    *   `catalog_sync.py`: Single-transaction upsert + soft-deprecate (`is_active = false`), `cards.block_icons` recomputation, non-Promo `block_icon = None` warnings, and completed `SyncRun` insert.
    *   `format_sync.py`: Recursive loader for `<manifests_dir>/*/*.json`, `card_id` existence validation against `cards`, `card_a_id < card_b_id` canonicalization, `manifest_sha256` idempotency check (fail on hash mismatch for an existing `(format_code, version_label)`), append-only insert, and completed `SyncRun` insert.
18. `backend/tests/fixtures/punk_records/packs.json`, `backend/tests/fixtures/punk_records/cards/569101.json`, `backend/tests/fixtures/punk_records/cards/569105.json`, `backend/tests/fixtures/punk_records/cards/569301.json`, `backend/tests/fixtures/punk_records/cards/569901.json`, `backend/tests/fixtures/formats/standard/2026-04-01.json`, `backend/tests/fixtures/formats/extra/2026-04-01.json` (Create): Offline golden fixtures covering mono/dual Leaders, Characters (`0`/`1000`/`2000` counter), Events with `[Counter]` text, Stages, multiple printings (`_p1`, `_r1`, `PRB-01` (`569301`) reprint with newer `block_icon`), Promo (`569901`) with `block_number: null`, CR 5-1-2-4 card, `DON!!` entry, invalid non-HTTPS `image_url`, plus bans, restrictions, rotation exemptions, and pair bans.
19. `backend/tests/integration/test_catalog_sync.py`, `backend/tests/integration/test_format_sync.py` (Create): Offline sync idempotency, soft-deprecation FK safety, rollback on malformed JSON, `sync_runs` audit counts and warnings, `manifest_sha256` idempotency and conflict error, unknown `card_id` rejection, and production manifest schema + canonical `card_id` regex validation.

*   **Phase 3 Checkpoint:** `cd backend && uv run ruff check . && uv run pytest tests/integration/test_catalog_sync.py tests/integration/test_format_sync.py -v`

---

### Phase 4: DeckService, FastAPI Routers, Typer CLI & API Integration Tests

#### Target Files
20. `backend/app/schemas/__init__.py`, `backend/app/schemas/deck.py`, `backend/app/schemas/format.py`, `backend/app/schemas/status.py` (Create): Pydantic v2 request/response DTOs matching every JSON contract and error envelope in §5 (rejecting unknown request fields via `extra="forbid"`).
21. `backend/app/services/__init__.py`, `backend/app/services/deck_service.py` (Create): Coordinates `selectinload` queries, dynamic ruleset resolution (`effective_from <= now(UTC)`), `parse_and_validate_decklist`, paginated `list_decks`, `create_deck` (defaulting blank `name` to `"Untitled Deck"`), `get_deck` (optional `version_number` and `format_code` override), `update_deck_metadata`, `delete_deck`, `create_deck_version` (`409 Conflict` on concurrent `version_number` collision, bumping `decks.updated_at`), `replace_printing_preferences` (reject invalid allocations with `422`, flush `DELETE` before `INSERT`, bumping `decks.updated_at`), `export_deck_version`, and `diff_deck_versions`.
22. `backend/app/api/__init__.py`, `backend/app/api/health.py`, `backend/app/api/formats.py`, `backend/app/api/decks.py`, `backend/app/main.py` (Create): FastAPI app with `CORSMiddleware` from `Settings.cors_origins`, custom exception handlers emitting the top-level §5 error envelope (domain `422`, `RequestValidationError`, `404`, `409`), Python 3.12 `Annotated[..., Depends(...)]` dependency injection (Ruff `B008`-compliant), mounting `/health` (`SELECT 1`), `/api/v1/status`, `/api/v1/formats`, and all `/api/v1/decklists/*` + `/api/v1/decks/*` endpoints.
23. `backend/app/cli.py` (Create): Typer CLI using `Annotated[..., typer.Option(...)]` (Ruff `B008`-compliant) exposing `optcg-home sync-cards [--source-dir PATH] [--archive-url URL]` and `optcg-home sync-formats [--manifests-dir PATH]`, exiting `0` on success/no-op and `1` on failure, printing upserted/deactivated counts, warning count, and `SyncRun` ID (or error to stderr).
24. `backend/tests/integration/test_decks_api.py`, `backend/tests/integration/test_cli.py` (Create):
    *   `test_decks_api.py`: API integration tests covering the backend HTTP flows of CUJs 1–5, `CATALOG_EMPTY`, `FORMAT_RULESET_MISSING`, top-level `422`/`404`/`409` error envelopes, `PUT /printings` validation (inactive/unknown/duplicate/absent/over-allocated `printing_id`), historical `?version_number=1` read projection, `diff` edge cases (`from == to`, `from > to`, `404`), pagination, `/health`, and `/api/v1/status`.
    *   `test_cli.py`: Typer `CliRunner` integration tests covering `sync-cards --source-dir` and `sync-formats --manifests-dir` success, idempotent no-op, stdout counts/SyncRun ID, and exit-`1` failure paths.

*   **Phase 4 Checkpoint:** `cd backend && uv run ruff check . && uv run ruff format --check . && uv run pytest tests/unit -v --cov=app/domain --cov-branch --cov-fail-under=90 && uv run pytest -v --cov=app --cov-branch --cov-fail-under=85`

---

### Phase 5: Single-Page Next.js 15 Frontend

#### Target Files
25. `frontend/package.json`, `frontend/package-lock.json`, `frontend/tsconfig.json`, `frontend/next.config.ts`, `frontend/postcss.config.mjs`, `frontend/eslint.config.mjs`, `frontend/components.json`, `frontend/.env.example` (Create):
    *   Runtime npm packages: `next` (15.x), `react` (19.x), `react-dom` (19.x), `lucide-react`, `geist`, `clsx`, `tailwind-merge`, `class-variance-authority`, `@radix-ui/react-slot`, `@radix-ui/react-select`.
    *   Dev npm packages: `tailwindcss` (4.x), `postcss`, `@tailwindcss/postcss`, `typescript`, `@types/node`, `@types/react`, `@types/react-dom`, `eslint` (9.x), `eslint-config-next`, `@eslint/eslintrc`.
    *   Configuration: TypeScript (`strict: true`), `images: { unoptimized: true }` in `next.config.ts`, `@next/next/no-img-element: "off"` in `eslint.config.mjs`, `components.json` with `"tailwind": { "config": "", "css": "src/app/globals.css" }`, and `NEXT_PUBLIC_API_URL=http://localhost:8000` in `.env.example`.
26. `frontend/src/lib/utils.ts`, `frontend/src/lib/api.ts`, `frontend/src/types/deck.ts` (Create): `cn()` utility (`clsx` + `tailwind-merge`), DTO interfaces matching §5, and fetch client for `GET /api/v1/formats`, `POST /api/v1/decklists/parse`, `POST /api/v1/decks`, and `GET /api/v1/decks/{id}/versions/{v}/export` parsing non-2xx responses into typed errors carrying HTTP status, `error_code`, `message`, and `parse_errors`.
27. `frontend/src/components/ui/button.tsx`, `frontend/src/components/ui/badge.tsx`, `frontend/src/components/ui/card.tsx`, `frontend/src/components/ui/input.tsx`, `frontend/src/components/ui/select.tsx`, `frontend/src/components/ui/textarea.tsx` (Create): `shadcn/ui` primitives used by `/`.
28. `frontend/src/app/globals.css`, `frontend/src/app/layout.tsx`, `frontend/src/app/page.tsx` (Create): `@import "tailwindcss";`, `@custom-variant dark (&:is(.dark *));`, `@theme inline` mapping `--font-sans: var(--font-geist-sans)` and `--font-mono: var(--font-geist-mono)`, dark-first CSS variables, 6 OPTCG color tokens (including `1px zinc-400` border on `Black`, `#052E16` text on solid `Green`, `#18181B` text on solid `Yellow`), `tabular-nums` defaults per `docs/design-system.md`, and `className="dark ..."` with `GeistSans.variable` / `GeistMono.variable` on `<html>` in `layout.tsx`.
29. `frontend/src/components/CardThumbnail.tsx`, `frontend/src/components/ColorBadge.tsx`, `frontend/src/components/LegalityBanner.tsx`, `frontend/src/components/PrintingAllocator.tsx`, `frontend/src/components/DeckWorkspace.tsx` (Create): Plain external `<img loading="lazy" referrerPolicy="no-referrer">` in `aspect-[63/88]` container with skeleton and fallback tile; mono/dual-color badges; `CATALOG_EMPTY`/parse-error/legality banner; inline printing splitter (`sum <= card_qty`, clamped on textarea edit); and create-only save + export workspace with `AbortController` and `savedDeckId` reset on edits.

*   **Phase 5 Checkpoint:** `cd frontend && npm run lint && npx tsc --noEmit && npm run build`

---

### Phase 6: CI Pipeline, Root Files & Documentation Alignment

#### Target Files
30. `.github/workflows/ci.yml` (Create): Two parallel jobs on push/PR to `main`:
    *   `backend` (`working-directory: backend`): Set up Python 3.12 and `uv`; run `uv sync --frozen`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run alembic upgrade head`, `uv run pytest tests/unit -v --cov=app/domain --cov-branch --cov-fail-under=90`, and `uv run pytest -v --cov=app --cov-branch --cov-fail-under=85` offline using golden fixtures.
    *   `frontend` (`working-directory: frontend`): Set up Node 22; run `npm ci`, `npm run lint`, `npx tsc --noEmit`, and `npm run build`.
31. `README.md`, `LICENSE` (Create): Document monorepo layout, local-only `127.0.0.1` binding note, and bootstrap commands (`alembic upgrade head`, `optcg-home sync-cards`, `optcg-home sync-formats`, `uvicorn`, `npm run dev`) in `README.md`; add `MIT` license (`Copyright (c) 2026 Icaro Joel Moura`) in `LICENSE`.
32. `ROADMAP.md`, `AGENTS.md`, `docs/domain-rules.md` (Modify): Update references to match Stage 0 decisions (keeping `ROADMAP.md` in Portuguese while `AGENTS.md` and `docs/domain-rules.md` remain English): direct `buhbbl/punk-records` archive sync and versioned format manifests, pure SQLAlchemy 2.0 + Pydantic v2, `CollectionItem` deferred to Stage 4, 10-table `Card`/`CardPrinting`/`DeckPrintingPreference` split, `Standard Regulation` and `Extra Regulation`, and permissive saving of rule-breaking `DeckVersion`s with three-tier dynamic validation.

*   **Phase 6 Checkpoint:** Run all automated checks and manual smoke verification steps in the Verification Plan.

---

### Verification Plan

*   **Backend Lint & Format:** `cd backend && uv run ruff check . && uv run ruff format --check .` (zero errors).
*   **Backend Migrations:** `cd backend && uv run alembic upgrade head && uv run alembic downgrade base && uv run alembic upgrade head` on a clean SQLite file.
*   **Backend Unit & Integration Tests (Offline):** Run `cd backend && uv run pytest tests/unit -v --cov=app/domain --cov-branch --cov-fail-under=90` (**>= 90%** combined statement and branch coverage on `app/domain/`) and `cd backend && uv run pytest -v --cov=app --cov-branch --cov-report=term-missing --cov-fail-under=85` (**>= 85%** overall on `backend/app/`), with zero live network calls.
*   **Format Manifest Integrity Test:** Automated offline `pytest` check verifying that `backend/data/formats/**/*.json` parses against the manifest schema and every referenced `card_id` matches canonical format (`^[A-Z]+[0-9]*-[0-9]{3}$`), and that `backend/tests/fixtures/formats/**/*.json` resolves every `card_id` against the golden fixture catalog. Full referential validation of production manifests runs during `optcg-home sync-formats` against the synced catalog.
*   **Frontend Lint, Typecheck & Build:** `cd frontend && npm run lint && npx tsc --noEmit && npm run build` (zero errors; build completes offline using the bundled `geist` npm package without Google Fonts requests).
*   **Manual End-to-End Smoke Verification (CUJs 1–5):**
    1. Run `cd backend && uv run optcg-home sync-cards` and `cd backend && uv run optcg-home sync-formats`; verify `GET /health` returns `200` and `GET /api/v1/status` reports non-zero card, printing, and set counts plus active `standard` and `extra` rulesets; re-run both commands and verify all counts remain unchanged.
    2. Start backend (`cd backend && uv run uvicorn app.main:app --host 127.0.0.1 --port 8000`) and frontend (`cd frontend && npm run dev`). Paste a valid 51-card OPTCGSim list (`1x` Leader + `50` main-deck cards), split one 4-copy card into `2x` base + `2x` alt art, and confirm plain `<img>` rendering (zero `/_next/image` requests in DevTools). Save the deck, export canonical text, and re-paste the exported text to confirm identical canonical `(card_id -> quantity)` composition.
    3. Paste a deck containing a rotated Block 1 card under `Standard Regulation` and verify save returns `201` with `Not Legal` and `BLOCK_ROTATED`, then query `GET /api/v1/decks/{id}?format_code=extra` and verify `is_legal: true`.
    4. Paste a deck containing `4xOP99-999` and `0xOP01-016` and verify save returns `422` with both 1-based line errors.
    5. Call `POST /api/v1/decks/{id}/versions` reducing the 4-copy card from step 2 to 2 copies, then call `GET /api/v1/decks/{id}` and `GET /api/v1/decks/{id}/diff?from_version=1&to_version=2`; confirm the card's projected display printings clamp to 2 copies (preserving explicit alt-art copies first) and the diff reports only canonical `card_id` quantity deltas.

--------------------------------------------------------------------------------

*Drafted with EGM*
