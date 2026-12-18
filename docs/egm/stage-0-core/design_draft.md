# Stage 0 — Core (optcg-home)

*   **Author:** Icaro Joel Moura
*   **Status:** Draft
*   **Date:** 2026-12-12

--------------------------------------------------------------------------------

## Overview

Stage 0 establishes the shared monorepo foundation and core domain model for **optcg-home**, a personal One Piece Card Game (OPTCG) platform. It sets up `backend/` (Python 3.12, `uv`, FastAPI, pure SQLAlchemy 2.0, Alembic, Pydantic v2, SQLite with a Postgres migration path) and a minimal `frontend/` (Next.js App Router, TypeScript, Tailwind CSS, `shadcn/ui`), backed by GitHub Actions CI.

This stage delivers four core capabilities that all downstream stages (Deck Analyzer, Goldfish Simulation, Match Logging, Collection & Portfolio, and Meta Tracker) depend on:

1. An idempotent, transactional card and printing catalog synced directly from `buhbbl/punk-records`, separating canonical gameplay cards (`Card`) from printings/artwork variants (`CardPrinting`) and sets (`Set`).
2. Versioned, database-stored format rulesets loaded from git-tracked JSON manifests supporting **Standard Regulation** (`standard`, block rotation active) and **Extra Regulation** (`extra`, all blocks legal), including banlists, copy restrictions, rotation exemptions, pair bans, and card-text unlimited-copy exceptions (CR 5-1-2-4).
3. Immutable mechanical deck snapshots (`Deck` -> `DeckVersion` -> `DeckCard(deck_version_id, card_id, quantity)`, including Leader cards) paired with deck-scoped artwork allocations (`DeckPrintingPreference(deck_id, printing_id, quantity)`) supporting mixed printings of the same card (for example, 2x base art + 2x alt art), three-tier dynamic legality evaluation, OPTCGSim/Egman text import/export, and mechanical version diffs.
4. A single focused frontend workflow to select a format, paste a decklist, inspect parsed cards and live legality (`legal` / `not legal` with structured reasons), choose or split card artwork printings, save the deck/version, and export canonical text back.

## The Problem

OPTCG players iterating on decks across sets, block rotations, and banlist updates currently juggle disconnected text lists (OPTCGSim, Egman), external card viewers, and manual spreadsheets. Without a single canonical data core, downstream tools (hypergeometric calculators, Monte Carlo simulations, match logs, and portfolio trackers) drift on card identifiers, reprint legality, and deck versions.

Building this core cleanly requires solving five concrete engineering problems up front:

1. **Upstream coupling vs. self-contained ingestion:** Reading a sibling repository's SQLite file (`../optcg-knowledge/data/optcg.db`) breaks GitHub Actions CI and future Postgres/cloud deployments, while extracting a shared Python package adds cross-repo release overhead before the first MVP runs.
2. **Card identity vs. printing identity:** Deckbuilding, legality checks, canonical text export, and probability math operate on canonical `card_id`s (`OP01-016`), whereas visual deck display and Standard block-rotation eligibility depend on per-printing attributes (`image_url`, `rarity`, `set_code`, `block_icon`).
3. **Mixed artwork vs. immutable mechanical history:** Putting cosmetic printing swaps inside immutable `DeckVersion` rows breaks canonical OPTCGSim text round-trip (`4xOP01-016` has no printing syntax), clutters version diffs with non-gameplay changes, and fragments per-version match sample sizes in Stage 3.
4. **Permissive draft saving vs. strict downstream math:** Players must be able to save work-in-progress or rotated lists (flagged dynamically as `not legal`), yet Stage 1 probability formulas (`M = 50`) and Stage 2 simulations (`leader.life`) require knowing whether a saved version is structurally valid, and unknown `card_id`s must never enter the database.
5. **Mutable format rules vs. historical snapshots:** Bandai rotates blocks and updates banlists over time; mutating flat banlist rows in place causes historical `DeckVersion` snapshots (linked to Stage 3 match records and Stage 5 meta charts) to lose historical legality context.

Stage 0 resolves these problems by ingesting `buhbbl/punk-records` directly into normalized `Card`/`CardPrinting`/`Set` tables, loading version-controlled format manifests into append-only `FormatRuleset` DB snapshots, separating mechanical `DeckVersion`/`DeckCard` rows from `DeckPrintingPreference`, and exposing a pure-Python three-tier validator behind FastAPI and a minimal Next.js UI.

## Goals

*   Initialize the `optcg-home` monorepo (`backend/` + `frontend/`) with `uv`, `ruff`, `pytest`, `eslint`, `tsc --noEmit`, and offline GitHub Actions CI passing on pull requests.
*   Provide an idempotent, transactional CLI command that bulk-syncs canonical cards, printings, and sets from `buhbbl/punk-records`, logs provenance in `sync_runs`, validates external `https://` `image_url`s (without downloading or mirroring Bandai artwork), and soft-deprecates removed printings without breaking deck foreign keys.
*   Provide an idempotent CLI command that loads version-controlled format manifests (`standard` and `extra`) into append-only `FormatRuleset` DB snapshots with `effective_from`, allowed block icons, rotation exemptions, per-card copy caps, and symmetric pair bans.
*   Parse OPTCGSim/Egman decklist text (`4xOP01-016` and accepted community variations), reject syntax errors and unknown `card_id`s with all 1-based line errors, and guarantee deterministic canonical text export round-trip equivalence on `(leader, card_id -> total_quantity)`.
*   Persist `Deck`, immutable mechanical `DeckVersion`/`DeckCard` (including Leaders), and deck-scoped `DeckPrintingPreference` (supporting mixed printings of the same `card_id` and reconciling allocations when version quantities decrease).
*   Compute three-tier validation dynamically on read/parse (`Parse Validity`, `Structural Integrity` / `is_analysis_ready`, and `Dynamic Format Legality` / `is_legal` with typed violation codes) against the active ruleset for the selected format (or an explicit historical `ruleset_id` / `as_of`).
*   Expose REST API endpoints for decklist parsing/validation, deck CRUD, new version creation, mechanical version diffing, canonical text export, printing preference updates, format listing, `/health`, and `/api/v1/status`.
*   Deliver one minimal Next.js screen adhering to `docs/design-system.md` baselines (dark-first tokens, 6 OPTCG color badges, `tabular-nums`, monospace IDs, plain external `<img>` with `63/88` aspect ratio and fallback tile — never Next.js `/_next/image` proxying) supporting: select format -> paste decklist -> view parsed list and live legality -> choose/split card printings -> save deck/version -> export canonical text back.
*   Update `ROADMAP.md`, `AGENTS.md`, and `docs/domain-rules.md` so repository documentation matches Stage 0 decisions.

## Non-Goals

*   Frontend UI for saved-deck browsing, version history timelines, or side-by-side diff viewing (endpoints exist in Stage 0 API; UI deferred to Stage 1).
*   `CollectionItem` schema and collection/price portfolio tracking (deferred to Stage 4).
*   Deck statistics, cost curves, counter breakdowns, and hypergeometric probability calculator (Stage 1).
*   Vectorized Monte Carlo goldfish simulation (Stage 2).
*   Mobile PWA offline match and tournament logging (Stage 3).
*   Automated Bandai banlist HTML scraping (deferred; Stage 0 loads git-tracked format manifests) and price/tournament scrapers (Stages 4–5).
*   User authentication and multi-user tenancy (Backlog; Stage 0 avoids global `UNIQUE(deck.name)` constraints so adding `owner_id` later is purely additive).
*   Downloading, caching on disk, proxying via Next.js `/_next/image`, or self-hosting Bandai card artwork.

## Open Questions

None. All architectural decisions raised during brainstorming and initial drafting have been resolved:

*   Promo/`NULL` `effective_block_icon` handling in `Standard Regulation`: fail-open as legal unless explicitly banned or restricted (with a sync warning logged in `sync_runs` when non-Promo cards lack `block_number`).
*   Multi-valued `Card` fields (`colors`, `types`, `attributes`): portable SQLAlchemy `JSON` columns directly on `cards`, validated via Pydantic at ingestion.
*   Internal entity PKs (`decks`, `deck_versions`, `card_printings`, `format_rulesets`, `sync_runs`): portable UUIDs via SQLAlchemy `Uuid(as_uuid=True)`.

## Critical User Journeys (CUJs)

### CUJ 1: Initial Catalog & Format Rules Bootstrap

*   **Given**: A fresh local checkout of `optcg-home` with an empty SQLite database (migrated via Alembic) and network access to `buhbbl/punk-records` (or a local cached archive).
*   **When**: The operator runs the catalog sync CLI (`sync-cards`) followed by the format rules sync CLI (`sync-formats`), and queries `GET /api/v1/status`.
*   **Then**: `Set`, `Card`, and `CardPrinting` rows are populated inside a single atomic transaction; `Card.effective_block_icon` reflects the maximum `block_icon` across each card's active printings; `DON!!` entries are excluded; `sync_runs` records source revision, row counts, and `succeeded` status; `Standard Regulation` and `Extra Regulation` rulesets are loaded from `backend/data/formats/`; `/api/v1/status` reports non-zero card/printing/set counts and active ruleset metadata; and re-running both commands produces zero duplicate rows.

### CUJ 2: Paste, Validate, Choose Mixed Printings, Save, and Export a Legal Deck

*   **Given**: The catalog and `Standard Regulation` ruleset are synced, and the user opens the Stage 0 frontend screen.
*   **When**: The user selects `Standard Regulation`, pastes a valid 51-line OPTCGSim decklist (`1x` Leader + `50` main-deck cards, including `4xOP01-016`), inspects the parsed list, splits `OP01-016` into `2x` base art and `2x` alternate art, saves the deck, and clicks Export.
*   **Then**: Parse validation succeeds with `is_analysis_ready = true` and `is_legal = true`; the backend persists one `Deck`, one immutable `DeckVersion` (`version_number = 1`) with canonical `DeckCard` rows (Leader + main deck), and `DeckPrintingPreference` rows reflecting `2x` base + `2x` alt art; card thumbnails render via plain external `<img>` tags with fallback tiles on image failure; and Export returns deterministic canonical OPTCGSim text (`1x<LEADER>` first, then main-deck lines sorted by `card_id`, aggregating `OP01-016` to `4xOP01-016`) that parses back to the exact same canonical `(card_id -> quantity)` map.

### CUJ 3: Save a Rule-Breaking Draft & Evaluate Across Standard vs. Extra Regulation

*   **Given**: A synced catalog containing a Block 1 card that has not been reprinted in an active Standard block, plus active `Standard Regulation` and `Extra Regulation` rulesets.
*   **When**: The user pastes a decklist containing known `card_id`s that includes the rotated Block 1 card (or only 48 main-deck cards) under `Standard Regulation` and clicks Save, then switches or evaluates the deck under `Extra Regulation`.
*   **Then**: The backend allows saving the `DeckVersion` and returns `is_legal = false` with typed violation objects (for example, `BLOCK_ROTATED` listing the rotated `card_id`, and `MAIN_DECK_SIZE_INVALID` with `is_analysis_ready = false` when count is 48); the UI displays a clear `not legal` badge and per-violation reasons; and evaluating a 50-card rotated deck under `Extra Regulation` dynamically flips `is_legal` to `true` without modifying the immutable `DeckVersion`.

### CUJ 4: Hard-Block Unknown `card_id`s and Syntax Errors on Parse/Save

*   **Given**: A synced catalog (or an unsynced empty catalog).
*   **When**: The user pastes a decklist containing a malformed line (`0xOP01-016` or garbage text) and an unknown card ID (`4xOP99-999`) and attempts to parse or save.
*   **Then**: The API rejects the save with HTTP `422` and returns **all** line-level errors in one response (each with 1-based line number, raw text, error code, and message) without creating a `Deck` or `DeckVersion`; if the catalog contains zero cards, the API returns an explicit `CATALOG_EMPTY` error instead of misreporting valid cards as unknown IDs.

### CUJ 5: Create a New Deck Version, Reconcile Printing Preferences, and Diff Versions via API

*   **Given**: An existing saved `Deck` (`v1`) with `4xOP01-016` allocated as `2x` base art + `2x` alt art in `DeckPrintingPreference`.
*   **When**: A client calls `POST /api/v1/decks/{deck_id}/versions` with an updated list reducing `OP01-016` to `2` copies and adding `2xOP05-067`, then calls `GET /api/v1/decks/{deck_id}/diff?from_version=1&to_version=2`.
*   **Then**: `v1` remains completely unchanged; `v2` is stored as a new immutable snapshot; `DeckPrintingPreference` for `OP01-016` is automatically reconciled so total allocated printings equal `2` (never exceeding `v2`'s mechanical quantity); and the diff endpoint returns deterministic canonical deltas (`removed/changed: OP01-016 -2`, `added: OP05-067 +2`) unaffected by art-only edits.

## Technical Plan (Architecture)

### 1. System Architecture & Layer Boundaries

Stage 0 uses a clean three-layer backend architecture so decklist parsing, three-tier legality evaluation, printing reconciliation, and version diffing remain pure Python modules with zero SQLAlchemy or FastAPI imports—reusable directly by Stage 1 (Deck Analyzer), Stage 2 (Goldfish Simulation), and Stage 5 (Meta Tracker).

```text
+-------------------------------------------------------------------------+
| frontend/ (Next.js App Router, TypeScript, Tailwind CSS, shadcn/ui)     |
|  - Single Stage 0 flow: Format -> Paste -> View/Legality -> Split Arts  |
|    -> Save Deck/Version -> Export Canonical Text                        |
|  - Plain external <img loading="lazy" referrerPolicy="no-referrer">     |
|    (NO Next.js /_next/image server proxying of Bandai artwork)          |
+------------------------------------+------------------------------------+
                                     | HTTP JSON + text/plain (CORS)
                                     v
+-------------------------------------------------------------------------+
| backend/ (Python 3.12 + uv + FastAPI + Pydantic v2)                     |
|                                                                         |
|  [API Routers /api/v1/*]  <----+                                        |
|           |                    |                                        |
|           v                    |                                        |
|  [Services & Repositories]     |       [CLI Commands]                   |
|   - CatalogService             |        - sync-cards (buhbbl/punk-rec.) |
|   - DeckService                |        - sync-formats (data/formats/)  |
|   - FormatService              |                                        |
|           |                    |                                        |
|           v                    |                                        |
|  [Pure Domain Layer] (no ORM/HTTP imports)                              |
|   - parser.py (OPTCGSim/Egman grammar, canonical export)                |
|   - validator.py (3-tier: Parse / Structural / Dynamic Format Legality) |
|   - diff.py (canonical mechanical version delta)                        |
|   - printing_reconciler.py (clamp preferences on version quantity drop) |
+------------------------------------+------------------------------------+
                                     | SQLAlchemy 2.0 + Alembic
                                     v
+-------------------------------------------------------------------------+
| SQLite MVP (WAL + PRAGMA foreign_keys=ON + busy_timeout=5000)           |
|  -> Portable to PostgreSQL (Uuid, JSON, UTC DateTime, batch migrations) |
+-------------------------------------------------------------------------+
```

### 2. Relational Data Model (SQLAlchemy 2.0 + Alembic)

All ORM models inherit from a shared `DeclarativeBase` with an explicit `MetaData(naming_convention=...)` (named `pk`, `fk`, `uq`, `ix`, `ck` constraints) and Alembic configured with `render_as_batch=True` so SQLite table alterations work without migration breakage. On SQLite connections, a SQLAlchemy `connect` event listener enforces:

```sql
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;
PRAGMA busy_timeout = 5000;
```

All timestamps use UTC `DateTime(timezone=True)`. Internal surrogate keys use SQLAlchemy's portable `Uuid(as_uuid=True)` (UUIDv4 generated at the application layer).

#### Catalog Tables

| Table | Columns & Types | Constraints & Notes |
| --- | --- | --- |
| `sets` | `code: String(32)` (PK), `name: String(255)`, `release_date: Date NULL`, `source_pack_id: String(32) NULL`, `created_at`, `updated_at` | `release_date` is nullable because `punk-records` `packs.json` does not supply release dates. |
| `cards` | `card_id: String(32)` (PK), `name: String(255)`, `category: String(32)`, `colors: JSON`, `cost: Integer NULL`, `power: Integer NULL`, `counter: Integer NULL`, `life: Integer NULL`, `attributes: JSON`, `types: JSON`, `trigger_text: Text NULL`, `effect_text: Text NULL`, `effective_block_icon: Integer NULL`, `max_copies_override: Integer NULL`, `is_active: Boolean`, `created_at`, `updated_at` | `category` in `('Leader','Character','Event','Stage')`. `counter` stores `0`/`1000`/`2000` for `Character` (`0` when a Character has no printed counter icon) and `NULL` for `Leader`/`Event`/`Stage`. `has_trigger` is derived (`trigger_text is not None`). `effective_block_icon` is derived on sync as `MAX(block_icon)` across active printings. `max_copies_override` stores `50` for Bandai CR 5-1-2-4 unlimited-copy cards (`NULL` defaults to `4`). |
| `card_printings` | `id: Uuid` (PK), `card_id: String(32)` (FK -> `cards.card_id`), `set_code: String(32)` (FK -> `sets.code`), `source_printing_key: String(64)` (UNIQUE), `raw_card_id: String(64)`, `pack_id: String(32)`, `rarity: String(32) NULL`, `block_icon: Integer NULL`, `image_url: String(512) NULL`, `is_base: Boolean`, `is_active: Boolean`, `created_at`, `updated_at` | `source_printing_key` uses `{pack_id}:{raw_card_id}` to prevent collisions when reprints repeat raw IDs across packs. Partial unique index: `UNIQUE(card_id) WHERE is_base = 1` (supported by SQLite and Postgres). Index on `(card_id, is_active)`. |
| `sync_runs` | `id: Uuid` (PK), `sync_type: String(32)`, `source_ref: String(255)`, `upstream_revision: String(128) NULL`, `status: String(32)`, `items_upserted: Integer`, `items_deactivated: Integer`, `warnings: JSON`, `error_message: Text NULL`, `started_at`, `finished_at: DateTime NULL` | `sync_type` in `('cards','formats')`; `status` in `('running','succeeded','failed')`. |

#### Format & Banlist Tables

| Table | Columns & Types | Constraints & Notes |
| --- | --- | --- |
| `formats` | `code: String(32)` (PK), `name: String(128)`, `description: Text NULL` | Seeded with `standard` (`Standard Regulation`) and `extra` (`Extra Regulation`). |
| `format_rulesets` | `id: Uuid` (PK), `format_code: String(32)` (FK -> `formats.code`), `version_label: String(64)`, `effective_from: DateTime`, `allowed_block_icons: JSON NULL`, `rotation_exempt_card_ids: JSON`, `is_active: Boolean`, `manifest_sha256: String(64)`, `created_at` | `UNIQUE(format_code, version_label)`. Partial unique index: `UNIQUE(format_code) WHERE is_active = 1`. `allowed_block_icons = NULL` allows all blocks (`extra`); non-null list (e.g., `[2, 3, 4]`) enforces block rotation (`standard`). |
| `format_card_restrictions` | `ruleset_id: Uuid` (FK -> `format_rulesets.id` ON DELETE CASCADE), `card_id: String(32)` (FK -> `cards.card_id`), `max_copies: Integer` | Composite PK `(ruleset_id, card_id)`. `CHECK(max_copies >= 0)` (`0` = banned, `1..N` = restricted). |
| `format_pair_bans` | `ruleset_id: Uuid` (FK -> `format_rulesets.id` ON DELETE CASCADE), `card_a_id: String(32)` (FK -> `cards.card_id`), `card_b_id: String(32)` (FK -> `cards.card_id`) | Composite PK `(ruleset_id, card_a_id, card_b_id)`. `CHECK(card_a_id < card_b_id)` enforces canonical symmetric ordering. |

#### Deck & Printing Preference Tables

| Table | Columns & Types | Constraints & Notes |
| --- | --- | --- |
| `decks` | `id: Uuid` (PK), `name: String(255)`, `format_code: String(32)` (FK -> `formats.code`), `current_leader_card_id: String(32) NULL` (FK -> `cards.card_id`), `notes: Text NULL`, `created_at`, `updated_at` | No global `UNIQUE(name)` (multi-user additive). `current_leader_card_id` is strictly a nullable derived summary populated when the latest version has exactly 1 Leader (`NULL` otherwise). |
| `deck_versions` | `id: Uuid` (PK), `deck_id: Uuid` (FK -> `decks.id` ON DELETE CASCADE), `version_number: Integer`, `format_code: String(32)` (FK -> `formats.code`), `notes: Text NULL`, `created_at` | Immutable once inserted. `UNIQUE(deck_id, version_number)`. Snapshots the deck's target `format_code` at creation time. |
| `deck_cards` | `deck_version_id: Uuid` (FK -> `deck_versions.id` ON DELETE CASCADE), `card_id: String(32)` (FK -> `cards.card_id`), `quantity: Integer` | Composite PK `(deck_version_id, card_id)`. `CHECK(quantity > 0)`. Stores **all** canonical cards in the snapshot, including Leader(s). |
| `deck_printing_preferences` | `deck_id: Uuid` (FK -> `decks.id` ON DELETE CASCADE), `printing_id: Uuid` (FK -> `card_printings.id`), `quantity: Integer` | Composite PK `(deck_id, printing_id)`. `CHECK(quantity > 0)`. Stores mixed artwork allocations per deck (e.g., 2x base + 2x alt art); reconciled whenever a new `DeckVersion` reduces or removes a `card_id`. |

### 3. Catalog & Format Ingestion Pipelines

#### A. `buhbbl/punk-records` Bulk Catalog Sync (`uv run optcg-home sync-cards`)
1. **Transport & Caching:** Fetches `packs.json` and per-pack JSON files via `httpx` (with configurable timeouts, `ETag`/`If-None-Match` conditional headers, and local disk cache directory configured via `PUNK_RECORDS_CACHE_DIR`), or reads directly from a local directory/fixture path (`--source-dir`) for offline runs and CI tests. Supports both v2 (`packs.json` dict + `data/{pack_id}.json`) and v1 (`packs.json` list + `cards/{pack_id}.json`) upstream layouts behind a dedicated adapter module.
2. **Normalization & Field Mapping:**
   - Filters out `category == "Don"` (`DON!!`) entries.
   - Extracts canonical `card_id` by stripping printing suffixes (`_p1`, `_r1`, `_sp`, etc.) and uppercasing; verifies against `^[A-Z]+[0-9]*-[0-9]{3}$`.
   - Maps Bandai numeric `pack_id` (e.g., `"569105"`) to canonical `set_code` using pack `title_parts.label` normalized to uppercase without hyphens (e.g., `OP-05` -> `OP05`, `ST-01` -> `ST01`, Promos -> `P`), falling back to `pack_id` if unmapped.
   - Maps Leader `cost` -> `life` (setting `cost = NULL`); normalizes `"-"` / empty strings to `NULL` for `trigger_text`, `effect_text`, and optional stats; normalizes `Character` missing counter to `0` (`NULL` for non-Characters).
   - Detects Bandai CR 5-1-2-4 unlimited-copy text (`"you may have any number of this card in your deck"`, case-insensitive) and sets `max_copies_override = 50`.
   - Validates `image_url` strictly as `https://` against an allowlist of expected upstream hosts (`en.onepiece-cardgame.com`, `asia-en.onepiece-cardgame.com`, configurable via `ALLOWED_IMAGE_HOSTS`); invalid URLs are set to `NULL` with a warning recorded in `sync_runs`.
   - Records a warning in `sync_runs.warnings` whenever any non-Promo card (`not card_id.startswith("P-")`) arrives with `block_number = null`.
3. **Deterministic Base Printing Rule:** For each canonical `card_id`, exactly one active `CardPrinting` receives `is_base = true`, chosen deterministically by priority: (1) `raw_card_id == card_id` and `set_code == card_id.split("-")[0]`, (2) `raw_card_id == card_id` with lowest `pack_id`, (3) lowest `(pack_id, raw_card_id)` lexicographically.
4. **Atomic Upsert & Soft-Deprecation:** Validates the full dataset with Pydantic models in memory before writing. Inside a single DB transaction: upserts `sets`, `cards`, and `card_printings` by natural keys, marks previously active printings/cards absent from the new snapshot as `is_active = false` (never hard-deleting rows that may be referenced by `deck_cards` or `deck_printing_preferences`), recomputes `cards.effective_block_icon = MAX(block_icon)` across active printings, and writes the completed `sync_runs` row.

#### B. Declarative Format Rulesets Sync (`uv run optcg-home sync-formats`)
1. Reads JSON manifests from `backend/data/formats/*.json` (initially `standard.json` and `extra.json`). Each manifest declares `format_code`, `name`, `description`, `version_label`, `effective_from` (ISO-8601 UTC), `allowed_block_icons` (`list[int] | null`), `rotation_exempt_card_ids` (`list[str]`), `card_restrictions` (`[{card_id, max_copies}]`), and `pair_bans` (`[[card_a_id, card_b_id]]`).
2. Validates every referenced `card_id` exists in `cards` (failing loudly with an error if any ID is unknown), normalizes pair bans so `card_a_id < card_b_id`, and computes `manifest_sha256`.
3. Inside a single transaction: upserts `formats`; if `(format_code, version_label)` already exists with identical `manifest_sha256`, exits idempotently as no-op (if `version_label` exists with a different hash, fails loudly to preserve append-only immutability); otherwise inserts the new `FormatRuleset` + child restriction/pair-ban rows, marks prior rulesets for that `format_code` `is_active = false`, sets the latest `effective_from` ruleset `is_active = true`, and logs a `sync_runs` record.

### 4. Pure-Python Domain Layer

#### A. Parser & Canonical Exporter (`backend/app/domain/parser.py`)
- **Input Caps:** Maximum `65,536` bytes and `500` non-empty lines; strips UTF-8 BOM and normalizes `\r\n` / `\r` to `\n`.
- **Line Grammar:**
  - Blank lines, comment lines starting with `#` or `//`, and exact section headers matching `^(Leader|Characters?|Events?|Stages?|DON!!)(\s*\(\d+\))?:?$` (case-insensitive) are skipped.
  - Card lines match `^(?P<qty>-?\d+)\s*[xX]?\s+(?P<id>[A-Za-z]+[0-9]*-[0-9]{3})(?:\s+.*)?$` OR `^(?P<qty>-?\d+)[xX](?P<id>[A-Za-z]+[0-9]*-[0-9]{3})(?:\s+.*)?$`.
  - Every other non-blank line produces a structured `ParseError(line_number, raw_line, code="INVALID_SYNTAX", message=...)`.
  - Quantities `<= 0` or `> 50` emit `INVALID_QUANTITY`.
  - Duplicate `card_id` lines in the same paste are merged by summing quantities (preserving all source line numbers for unknown-card error reporting).
  - All parse errors and unknown-`card_id` errors (`UNKNOWN_CARD_ID`) are collected across the entire input and returned together (never fail-fast on line 1).
  - Empty decklist (zero parsed card lines) emits `EMPTY_DECKLIST`.
- **Canonical Export:** Given canonical `(card_id -> quantity)` plus card categories, emits Leaders sorted by `card_id` ascending first, followed by non-Leaders sorted by `card_id` ascending, formatted strictly as `{quantity}x{card_id}` separated by `\n`. Re-parsing the exported text guarantees identical `(card_id -> quantity)` output.

#### B. Three-Tier Dynamic Legality Validator (`backend/app/domain/validator.py`)
Runs purely in memory (`O(deck_size + ruleset_size)`):
1. **Tier 1 — Parse Validity:** Enforced prior to save. If `catalog_card_count == 0`, fails with `CATALOG_EMPTY`. Any `ParseError` or `UNKNOWN_CARD_ID` blocks persistence (`HTTP 422`).
2. **Tier 2 — Structural Integrity (`is_analysis_ready`):**
   - `LEADER_COUNT_INVALID`: sum of `quantity` across `category == "Leader"` cards != `1`.
   - `MAIN_DECK_SIZE_INVALID`: sum of `quantity` across non-Leader cards != `50`.
   - `COPY_LIMIT_EXCEEDED`: for any non-Leader card, `quantity > (card.max_copies_override or 4)` (or for any Leader card, `quantity > 1`).
   - `is_analysis_ready = True` iff zero Tier 2 violations exist.
3. **Tier 3 — Dynamic Format Legality (`is_legal`):**
   - Requires a loaded `FormatRuleset` (if missing for the requested format, raises an explicit `FORMAT_RULESET_MISSING` error—never silently reports legal).
   - `COLOR_MISMATCH`: evaluated only when Leader count == `1`; every main-deck card's `colors` must be a non-empty subset of the Leader's `colors`.
   - `BLOCK_ROTATED`: evaluated when `ruleset.allowed_block_icons is not None`; triggers if `card.effective_block_icon is not None`, `card.effective_block_icon not in ruleset.allowed_block_icons`, and `card.card_id not in ruleset.rotation_exempt_card_ids`. Cards with `effective_block_icon is None` pass this check (fail-open per resolved Decision 1).
   - `CARD_BANNED`: card appears in `format_card_restrictions` with `max_copies == 0`.
   - `CARD_RESTRICTED`: card appears in `format_card_restrictions` with `max_copies > 0` and `quantity > max_copies`.
   - `PAIR_BANNED`: both `card_a_id` and `card_b_id` exist anywhere in the deck's combined card set (Leader + main deck).
   - `is_legal = is_analysis_ready and (zero Tier 3 violations)`.
- Every violation is returned as `{code, tier, message, card_ids, details}`.

#### C. Printing Preference Reconciliation (`backend/app/domain/printing_reconciler.py`)
When a new `DeckVersion` is saved on an existing `Deck` (or `PUT /api/v1/decks/{id}/printings` is called):
- Any `DeckPrintingPreference` referencing a `card_id` absent from the latest version is deleted.
- For each `card_id` where `SUM(pref.quantity) > version_card.quantity`, preference quantities are reduced deterministically (trimming non-base printings in descending `source_printing_key` order first, then base printing if needed, deleting rows reduced to `0`) until `SUM(pref.quantity) == version_card.quantity`.
- When reading a deck's visual printing breakdown, any unallocated copies (`version_card.quantity - SUM(pref.quantity)`) are automatically represented using the card's `is_base` printing.

#### D. Mechanical Version Diff (`backend/app/domain/diff.py`)
Pure function comparing two canonical `(card_id -> quantity)` maps and returning `{from_version, to_version, added, removed, changed}` sorted by `card_id` ascending. Cosmetic printing preference edits never appear as mechanical diffs.

### 5. REST API Contract (`/api/v1`)

| Endpoint | Purpose & Contract |
| --- | --- |
| `GET /health` | Verifies DB connectivity (`SELECT 1`) and returns current Alembic revision (`200` / `503`). |
| `GET /api/v1/status` | Returns counts of active `cards`, `card_printings`, `sets`, latest `sync_runs` per type, and active `format_rulesets` (with `version_label` and `effective_from`). |
| `GET /api/v1/formats` | Lists available formats (`standard`, `extra`) and their active ruleset summary. |
| `POST /api/v1/decklists/parse` | Stateless preview endpoint. Accepts `{raw_text, format_code}`. Returns `200` with `parse_errors[]`, `catalog_empty: bool`, canonical `parsed_cards[]` (each hydrated with card metadata + all active `CardPrinting` options), and `validation` (`is_analysis_ready`, `is_legal`, `ruleset`, `violations[]`). |
| `GET /api/v1/decks` | Lists decks with derived `current_leader_card_id`, latest `version_number`, `format_code`, and live `is_legal` / `is_analysis_ready` (eager-loaded with `selectinload`, ruleset loaded once per format). |
| `POST /api/v1/decks` | Creates a `Deck`, immutable `DeckVersion` (`v1`), `DeckCard` rows, and optional validated `printing_preferences[]` (`[{printing_id, quantity}]`). Accepts `{name, format_code, raw_text, notes?, printing_preferences?}`. Hard-fails `422` on parse errors, unknown `card_id`s, or invalid printing allocations (sum exceeding parsed card quantity or unknown `printing_id`); allows saving structurally/format-illegal decks with live `validation` returned. |
| `GET /api/v1/decks/{deck_id}` | Returns deck metadata, latest `DeckVersion` (or optional `?version_number=N`), resolved printing allocations, available printings per card, and live `validation` (with optional `?format_code=` and `?ruleset_id=` overrides). |
| `PATCH /api/v1/decks/{deck_id}` | Updates mutable deck metadata (`name`, `format_code`, `notes`). |
| `DELETE /api/v1/decks/{deck_id}` | Deletes a deck and cascades its versions, cards, and printing preferences (Stage 3 will add FK guard when matches reference versions). Individual `DeckVersion` rows cannot be deleted independently. |
| `POST /api/v1/decks/{deck_id}/versions` | Appends immutable `v(N+1)` from `{raw_text, notes?, printing_preferences?}`, reconciles existing `DeckPrintingPreference` rows, updates `current_leader_card_id`, and returns the new version + live `validation`. |
| `PUT /api/v1/decks/{deck_id}/printings` | Replaces `DeckPrintingPreference` allocations for the deck without creating a new mechanical `DeckVersion`. Validates each `printing_id` exists and `SUM(quantity)` per `card_id <= latest_version.quantity`. |
| `GET /api/v1/decks/{deck_id}/versions/{version_number}/export` | Returns `text/plain; charset=utf-8` deterministic canonical OPTCGSim decklist (`Leader` first, sorted `card_id`). |
| `GET /api/v1/decks/{deck_id}/diff` | Query params `from_version` and `to_version` (same deck). Returns mechanical `added`, `removed`, and `changed` deltas by canonical `card_id`. |

### 6. Minimal Frontend Architecture (`frontend/`)

- **Scope:** Single focused page at `/` implementing the agreed Stage 0 workflow:
  1. Format selector (`Standard Regulation` / `Extra Regulation`) loaded from `GET /api/v1/formats`, plus optional deck name input.
  2. Monospace decklist paste textarea (supports pasting OPTCGSim/Egman text) triggering `POST /api/v1/decklists/parse`.
  3. Status & validation banner: surfaces `CATALOG_EMPTY`, line-level parse errors (with 1-based line numbers), or live three-tier legality badge (`Legal` in emerald / `Not Legal` in rose + structured violation list with offending `card_id`s).
  4. Parsed deck view split into **Leader** and **Main Deck** sections: each card row displays dark-first `docs/design-system.md` tokens, accessible 6-color OPTCG badges (with crisp light border on `Black` and dark text on `Yellow`), `tabular-nums` counts/cost/power/counter, plain `<img src={imageUrl} loading="lazy" referrerPolicy="no-referrer">` inside a fixed `aspect-[63/88]` container with skeleton + structured fallback tile on error/null, and an inline printing picker / split-art control allowing the user to allocate copies across available `CardPrinting`s (for example, splitting `4x OP01-016` into `2x` base + `2x` alt art).
  5. Save button (`POST /api/v1/decks` with the chosen `printing_preferences`) returning confirmation + saved deck ID, and Export / Copy Canonical Text button (fetching `GET /api/v1/decks/{id}/versions/1/export` once saved, or exporting the parsed canonical list directly).
- **API Connectivity:** Browser client reads `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`); FastAPI enables `CORSMiddleware` with origins from `CORS_ORIGINS` (default `["http://localhost:3000"]`).

--------------------------------------------------------------------------------

## Non-Functional Requirements

*   **Security & IP Compliance:**
    *   Bandai card artwork is never downloaded, mirrored, cached on disk, or proxied via Next.js `/_next/image`. All card thumbnails use plain external `<img>` tags (`unoptimized`, `referrerPolicy="no-referrer"`).
    *   `sync-cards` enforces `https://` and an explicit host allowlist on `image_url`, rejecting `javascript:`, `data:`, or unexpected hosts.
    *   Decklist parse/save endpoints enforce hard payload limits (`64 KB`, `500` lines) to prevent memory exhaustion and SQLite bind-parameter limit failures (`SQLITE_MAX_VARIABLE_NUMBER`).
    *   No secrets, credentials, or local `.db` files are committed to git (`.gitignore` + `security-gate` `pre-push` hook).
*   **Performance & Latency:**
    *   Catalog footprint (~1,500–2,500 canonical cards, ~3,000–5,000 printings, <100 sets, <500 format restriction rows) fits in ~5–15 MB SQLite.
    *   Bulk `punk-records` sync with `ETag` caching stays within 1–5 HTTP requests per run (safe under GitHub's 60 req/hr unauthenticated limit).
    *   Read endpoints eager-load deck cards via `selectinload` and load active format rulesets once per request so live legality evaluation runs in memory in <2 ms per 50-card deck.
*   **Rollout, Reliability & Rollback:**
    *   All schema changes ship as reversible Alembic migrations (`upgrade` + `downgrade`) using `render_as_batch=True` and named constraints so SQLite and Postgres stay aligned.
    *   Catalog and format syncs validate full payloads before starting a single DB transaction and record provenance in `sync_runs`; failed runs roll back completely without leaving partial data.
    *   All backend unit/integration tests and GitHub Actions CI run 100% offline using checked-in golden `punk-records` JSON fixtures.

--------------------------------------------------------------------------------

## Alternatives Considered

### Alternative A: Reuse `../optcg-knowledge/data/optcg.db` Directly or Extract a Shared Ingestor Package

*   **Pros**: Avoids re-implementing `punk-records` normalization and Bandai restriction parsing already built in the sibling `../optcg-knowledge` repository.
*   **Cons**: Reading a sibling local SQLite database ties `optcg-home` to an external relative filesystem path and internal schema—breaking GitHub Actions CI, future Postgres migration, and cloud deployment. Extracting a shared Python package adds cross-repository release and versioning overhead before `optcg-home` has a working MVP.
*   **Reason for Rejection**: Rejected by author: self-contained bulk ingestion from `buhbbl/punk-records` plus version-controlled format manifests keeps `optcg-home` independently testable in CI and deployable without cross-repo filesystem coupling.

### Alternative B: SQLModel Instead of Pure SQLAlchemy 2.0 + Pydantic v2

*   **Pros**: Reduces boilerplate on trivial single-table CRUD models by combining ORM table definitions and API schemas in one class hierarchy.
*   **Cons**: Couples database persistence schemas to HTTP DTOs, introduces friction with Alembic `autogenerate` / SQLite batch migrations, and complicates typed `JSON` / `Uuid` portability and explicit read-model projections (such as three-tier validation results and printing preference overlays).
*   **Reason for Rejection**: Rejected by author: pure SQLAlchemy 2.0 ORM models paired with Pydantic v2 API schemas provide stricter boundaries, predictable Alembic migrations, and direct control over SQLite-to-Postgres portability.

### Alternative C: Single-Printing `Card` Model (Deferring `CardPrinting` to Stage 4)

*   **Pros**: Smaller Stage 0 catalog schema, no `is_base` uniqueness logic, and no printing picker in the Stage 0 UI.
*   **Cons**: Prevents players from selecting and mixing alternate-art printings in Stage 0, forces `Card.block_icon` to be collapsed into a single base-card column (risking false rotation errors on reprinted cards), and defers a core schema split that Stage 4 portfolio pricing requires anyway.
*   **Reason for Rejection**: Rejected by author: multiple printings per canonical `card_id` and user-selected mixed artwork (for example, 2x base + 2x alt art) are explicit Stage 0 requirements.

### Alternative D: Key Immutable `DeckCard` Directly on `(deck_version_id, printing_id)` (Segmentation)

*   **Pros**: Records historical per-version artwork choices directly inside each `DeckVersion` snapshot without needing a separate preference table or reconciliation logic.
*   **Cons**: Canonical OPTCGSim/Egman text (`4xOP01-016`) cannot carry printing IDs, so re-importing exported text cannot round-trip printing rows; cosmetic art swaps force new immutable `DeckVersion` rows, polluting mechanical diffs and fragmenting per-version match sample sizes (`n < 10` warnings in Stage 3) and Stage 2 A/B comparisons.
*   **Reason for Rejection**: Rejected by author: extracting artwork allocations into deck-scoped `DeckPrintingPreference` while keeping `DeckVersion`/`DeckCard` strictly mechanical preserves lossless canonical text round-trips, clean mechanical diffs, and unfragmented Stage 3 analytics.

### Alternative E: Flat Mutable Format/Banlist Tables Without `effective_from` or Versioned Manifests

*   **Pros**: One fewer parent table (`format_rulesets`) and simpler in-place updates when Bandai changes the banlist.
*   **Cons**: Updating rules in place turns banlist maintenance into manual SQL edits, destroys reproducibility across environments, retroactively flips historical Stage 3 match decks to `not legal`, and leaves Stage 5 without dated banlist milestones for meta charts.
*   **Reason for Rejection**: Rejected by author: git-tracked JSON manifests loaded idempotently into append-only `FormatRuleset` DB snapshots add minimal schema overhead while giving reproducible CI-validated rules and historical legality support.

### Alternative F: Static `is_legal` Flag Frozen at Save Time / Blocking Illegal Drafts on Save

*   **Pros**: Simpler read queries (no runtime legality check) and guarantees every row in `deck_versions` satisfies every legality rule at insert time.
*   **Cons**: Freezes stale legality after rotations or banlist updates, and prevents players from saving work-in-progress drafts (e.g., 48-card or rotated lists) to iterate on later.
*   **Reason for Rejection**: Rejected by author: only parse errors and unknown `card_id`s block saving; legal status and violation reasons must be computed dynamically against format rules so drafts save cleanly and legality never goes stale.

### Alternative G: Normalized Join Tables for `colors`/`types`/`attributes`, Fail-Closed `NULL` Promo Blocks, and Autoincrement Integer PKs

*   **Pros**: Normalized join tables allow dialect-independent SQL filtering on traits; fail-closed `NULL` blocks prevent unmapped old promos from passing Standard checks; integer PKs yield shorter URLs.
*   **Cons**: Three extra join tables add sync/ORM complexity for a ~2,500-card catalog; fail-closed `NULL` blocks flag new valid promos missing upstream `block_number` until manually whitelisted; integer PKs complicate Stage 3 offline PWA creation and multi-user ID isolation.
*   **Reason for Rejection**: Rejected by author during Technical Plan alignment in favor of portable `JSON` columns on `cards`, fail-open handling for `NULL` `effective_block_icon` (with non-Promo warnings logged in `sync_runs`), and portable UUID PKs via SQLAlchemy `Uuid`.

### Alternative H: Multi-Page Stage 0 Frontend (Saved Decks, Version History, and Diff UI)

*   **Pros**: Exposes every Stage 0 backend endpoint directly in the browser on day one.
*   **Cons**: Roughly doubles Stage 0 frontend effort on screens that will be immediately reshaped when Stage 1 introduces Deck Analyzer charts, probability calculators, and side-by-side stat diffs.
*   **Reason for Rejection**: Rejected by author: Stage 0 UI is scoped strictly to one paste -> view/validate -> choose/split printings -> save -> export flow, leaving saved-deck browsing, version history, and diff views as API endpoints until Stage 1.

--------------------------------------------------------------------------------

### Additional Resources

*   [ROADMAP.md](../../../ROADMAP.md) — Product roadmap and Stage 0–6 acceptance criteria.
*   [AGENTS.md](../../../AGENTS.md) — Repository architecture, domain guardrails, EGM conventions, and security-gate rules.
*   [docs/domain-rules.md](../../domain-rules.md) — Canonical `card_id` format, OPTCG deck legality invariants, and math guardrails.
*   [docs/design-system.md](../../design-system.md) — Dark-first tokens, 6 OPTCG color tokens, and card artwork fallback rules.
*   [docs/egm/stage-0-core/concepts_brief.md](./concepts_brief.md) — Brainstorm brief synthesized across 7 Goldfish reviewers.

### Future Improvements

*   **Automated Bandai Restriction Sync**: Add an optional CLI command in a later stage to fetch and diff Bandai's official restriction page (`https://en.onepiece-cardgame.com/rules/restriction/`) against `backend/data/formats/*.json`, emitting PR-ready manifest updates instead of manual edits.
*   **Printing-Aware Extended Export**: Add an optional JSON or comment-annotated export format in Stage 4 if users need to back up or transfer mixed artwork allocations across instances while keeping canonical OPTCGSim text unchanged.
*   **OpenAPI Type Generation**: Wire `openapi-typescript` in Stage 1 as the frontend grows to multiple analytical pages so TypeScript DTOs stay mechanically synchronized with FastAPI's OpenAPI schema.

--------------------------------------------------------------------------------

## Detailed Implementation Plan

### Target Files to Create/Modify

#### Backend Configuration, Database & Migrations

##### 1. `backend/pyproject.toml` (Create)
*   **Type / Scope**: Python Packaging & Tooling (`uv`)
*   **Proposed Changes**: Initialize Python `>=3.12` project `optcg-home-backend` with runtime dependencies (`fastapi`, `uvicorn[standard]`, `sqlalchemy>=2.0`, `alembic`, `pydantic>=2.0`, `pydantic-settings`, `httpx`, `typer`), dev dependencies (`pytest`, `pytest-cov`, `ruff`), CLI script entry point `optcg-home = "app.cli:app"`, and strict `ruff` (`line-length = 100`, `target-version = "py312"`, `E/F/I/UP/B/SIM`) + `pytest` configuration.

##### 2. `backend/.env.example` (Create)
*   **Type / Scope**: Environment Configuration Template
*   **Proposed Changes**: Document default local variables: `DATABASE_URL=sqlite:///./data/optcg_home.db`, `CORS_ORIGINS=["http://localhost:3000"]`, `PUNK_RECORDS_BASE_URL=https://raw.githubusercontent.com/buhbbl/punk-records/main/english/data`, `PUNK_RECORDS_CACHE_DIR=./data/cache/punk-records`, `ALLOWED_IMAGE_HOSTS=["en.onepiece-cardgame.com","asia-en.onepiece-cardgame.com"]`, `LOG_LEVEL=INFO`.

##### 3. `backend/app/__init__.py` & `backend/app/config.py` (Create)
*   **Type / Scope**: Backend Configuration Module
*   **Proposed Changes**: Define `Settings(BaseSettings)` loading all environment variables in `.env.example` with typed defaults and `get_settings()` cached factory.

##### 4. `backend/app/db/base.py` & `backend/app/db/session.py` (Create)
*   **Type / Scope**: SQLAlchemy 2.0 Engine, Session & Portability Setup
*   **Proposed Changes**: Define `Base(DeclarativeBase)` with explicit `MetaData(naming_convention={"ix": "ix_%(column_0_label)s", "uq": "uq_%(table_name)s_%(column_0_name)s", "ck": "ck_%(table_name)s_%(constraint_name)s", "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s", "pk": "pk_%(table_name)s"})`. Configure engine factory registering a SQLite `connect` listener executing `PRAGMA foreign_keys=ON`, `PRAGMA journal_mode=WAL`, and `PRAGMA busy_timeout=5000`. Provide `SessionLocal` and FastAPI dependency `get_db()`.

##### 5. `backend/app/db/models/` (`__init__.py`, `catalog.py`, `format.py`, `deck.py`, `sync.py`) (Create)
*   **Type / Scope**: SQLAlchemy 2.0 ORM Models
*   **Proposed Changes**:
    *   `catalog.py`: `Set`, `Card` (with `has_trigger` derived property, portable `JSON` for `colors`/`types`/`attributes`, `effective_block_icon`, `max_copies_override`, `is_active`), and `CardPrinting` (`Uuid` PK, `source_printing_key` unique, partial unique index `uq_card_printings_one_base_per_card` on `card_id` where `is_base = 1`, index on `(card_id, is_active)`).
    *   `format.py`: `Format`, `FormatRuleset` (`Uuid` PK, partial unique index `uq_format_rulesets_one_active_per_format` on `format_code` where `is_active = 1`, `UNIQUE(format_code, version_label)`), `FormatCardRestriction` (`CHECK(max_copies >= 0)`), and `FormatPairBan` (`CHECK(card_a_id < card_b_id)`).
    *   `deck.py`: `Deck` (`Uuid` PK, nullable `current_leader_card_id`, no global unique on `name`), `DeckVersion` (`Uuid` PK, `UNIQUE(deck_id, version_number)`), `DeckCard` (`CHECK(quantity > 0)`), and `DeckPrintingPreference` (`CHECK(quantity > 0)`).
    *   `sync.py`: `SyncRun` (`Uuid` PK, provenance, counts, `warnings` JSON, status, error summary).

##### 6. `backend/alembic.ini`, `backend/alembic/env.py`, `backend/alembic/versions/0001_initial_stage0_core.py` (Create)
*   **Type / Scope**: Database Migrations
*   **Proposed Changes**: Configure Alembic reading `Settings().database_url`, targeting `Base.metadata`, with `render_as_batch=True` enabled for SQLite compatibility. Author reversible initial migration `0001_initial_stage0_core.py` creating all 12 tables, check constraints, and partial unique indexes, plus verified `downgrade()` dropping them cleanly.

#### Pure-Python Domain Layer (Zero SQLAlchemy / FastAPI Imports)

##### 7. `backend/app/domain/__init__.py` & `backend/app/domain/models.py` (Create)
*   **Type / Scope**: Domain Dataclasses & Enums
*   **Proposed Changes**: Define frozen dataclasses and string enums: `CardCategory`, `ViolationTier` (`PARSE`, `STRUCTURAL`, `FORMAT`), `ViolationCode` (`CATALOG_EMPTY`, `EMPTY_DECKLIST`, `INVALID_SYNTAX`, `INVALID_QUANTITY`, `UNKNOWN_CARD_ID`, `LEADER_COUNT_INVALID`, `MAIN_DECK_SIZE_INVALID`, `COPY_LIMIT_EXCEEDED`, `COLOR_MISMATCH`, `BLOCK_ROTATED`, `CARD_BANNED`, `CARD_RESTRICTED`, `PAIR_BANNED`, `FORMAT_RULESET_MISSING`), `ParseError`, `ParsedDeckLine`, `ParseResult`, `CardSnapshot`, `FormatRulesetSnapshot`, `ValidationViolation`, `ValidationReport`, `MechanicalDiff`, and `PrintingAllocation`.

##### 8. `backend/app/domain/parser.py` (Create)
*   **Type / Scope**: OPTCGSim / Egman Decklist Parser & Canonical Exporter
*   **Proposed Changes**: Implement `parse_decklist(raw_text: str) -> ParseResult` enforcing `65,536` bytes / `500` non-empty lines cap, BOM/CRLF normalization, strict allowlisted section-header and `#`/`//` comment skipping, canonical `card_id` regex (`^[A-Z]+[0-9]*-[0-9]{3}$`), duplicate `card_id` quantity summation, `1 <= qty <= 50` validation, and full-pass collection of 1-based line errors. Implement `export_canonical_decklist(entries: Mapping[str, int], categories: Mapping[str, CardCategory]) -> str` emitting Leaders sorted by `card_id` ascending first, then non-Leaders sorted by `card_id` ascending as `{qty}x{card_id}`.

##### 9. `backend/app/domain/validator.py` (Create)
*   **Type / Scope**: Three-Tier Dynamic Legality Engine
*   **Proposed Changes**: Implement `validate_deck(card_quantities: Mapping[str, int], cards_by_id: Mapping[str, CardSnapshot], ruleset: FormatRulesetSnapshot | None) -> ValidationReport`. Enforces Tier 2 (`LEADER_COUNT_INVALID`, `MAIN_DECK_SIZE_INVALID`, `COPY_LIMIT_EXCEEDED` respecting `max_copies_override`) to compute `is_analysis_ready`, and Tier 3 (`COLOR_MISMATCH` only when leader count == 1, `BLOCK_ROTATED` with fail-open on `effective_block_icon is None`, `CARD_BANNED`, `CARD_RESTRICTED`, `PAIR_BANNED` across Leader + main deck, or `FORMAT_RULESET_MISSING` when `ruleset is None`) to compute `is_legal`.

##### 10. `backend/app/domain/printing_reconciler.py` & `backend/app/domain/diff.py` (Create)
*   **Type / Scope**: Pure-Python Preference Reconciliation & Mechanical Version Diff
*   **Proposed Changes**:
    *   `printing_reconciler.py`: Implement `reconcile_printing_preferences(new_card_quantities, existing_preferences, printings_by_id)` dropping allocations for removed cards and deterministically trimming excess allocations (non-base printings in descending `source_printing_key` order first, then base printing) so `SUM(pref.quantity) <= new_quantity`; plus `resolve_display_printings(...)` filling unallocated remainders with each card's `is_base` printing.
    *   `diff.py`: Implement `diff_deck_versions(from_version, to_version, from_cards, to_cards) -> MechanicalDiff` returning sorted `added`, `removed`, and `changed` canonical `card_id` deltas.

#### Ingestion, Format Manifests & Services

##### 11. `backend/data/formats/standard.json` & `backend/data/formats/extra.json` (Create)
*   **Type / Scope**: Declarative Format & Banlist Manifests
*   **Proposed Changes**: Define initial versioned manifests for `standard` (`Standard Regulation`, with active block window, rotation exemptions, current official Bandai bans/restrictions/pair bans, `effective_from`, and `version_label`) and `extra` (`Extra Regulation`, `allowed_block_icons: null`, sharing current official bans/restrictions/pair bans unless overridden).

##### 12. `backend/app/ingest/punk_records.py`, `backend/app/ingest/catalog_sync.py`, `backend/app/ingest/format_sync.py` (Create)
*   **Type / Scope**: Upstream Adapters & Idempotent Transactional Sync Jobs
*   **Proposed Changes**:
    *   `punk_records.py`: Pydantic ingestion schemas and `PunkRecordsClient` supporting `httpx` fetch with timeouts + `ETag`/local disk cache as well as `--source-dir` offline loading; handles both v2 (`packs.json` dict + `data/{pack_id}.json`) and v1 (`packs.json` list + `cards/{pack_id}.json`) layouts, filters `category == "Don"`, normalizes Leader `cost -> life`, `"-"` -> `NULL`, `pack_id -> set_code`, CR 5-1-2-4 unlimited-copy detection, deterministic `is_base` selection, and `https://` host allowlist validation on `image_url`.
    *   `catalog_sync.py`: `sync_catalog(session, source, ...)` validating full snapshot before single-transaction upsert + soft-deprecate (`is_active = false`), recomputing `Card.effective_block_icon = MAX(block_icon)` across active printings, recording non-Promo `block_icon is None` warnings, and persisting `SyncRun`.
    *   `format_sync.py`: `sync_formats(session, manifests_dir)` validating every manifest `card_id` against `cards`, canonicalizing `card_a_id < card_b_id`, checking `manifest_sha256` for idempotent no-op vs. conflict error on mutated `version_label`, appending new `FormatRuleset` snapshot, toggling `is_active`, and recording `SyncRun`.

##### 13. `backend/app/services/deck_service.py` & `backend/app/services/status_service.py` (Create)
*   **Type / Scope**: Application Service Layer
*   **Proposed Changes**:
    *   `deck_service.py`: Coordinates DB lookups (`selectinload` for cards/printings, single ruleset query per format), stateless `parse_and_validate_decklist`, `create_deck`, `list_decks`, `get_deck` (supporting `?version_number=`, `?format_code=`, `?ruleset_id=`), `update_deck_metadata`, `delete_deck`, `create_deck_version` (incrementing `version_number`, reconciling `DeckPrintingPreference`, updating derived `current_leader_card_id`), `replace_printing_preferences`, `export_deck_version`, and `diff_deck_versions`.
    *   `status_service.py`: Queries DB ping, Alembic revision, catalog counts, latest `SyncRun` per type, and active `FormatRuleset` metadata.

#### FastAPI API Layer & CLI

##### 14. `backend/app/schemas/` (`__init__.py`, `deck.py`, `format.py`, `status.py`) (Create)
*   **Type / Scope**: Pydantic v2 Request/Response DTOs
*   **Proposed Changes**: Define strict request/response models for parse preview, deck CRUD, version creation, printing preference updates, version diffs, format listings, `/health`, and `/api/v1/status`.

##### 15. `backend/app/api/` (`__init__.py`, `health.py`, `formats.py`, `decks.py`) & `backend/app/main.py` (Create)
*   **Type / Scope**: FastAPI Application & Routers
*   **Proposed Changes**: Register `CORSMiddleware` from `Settings.cors_origins`, structured request logging with request IDs, and mount all endpoints defined in Technical Plan §5 (`GET /health`, `GET /api/v1/status`, `GET /api/v1/formats`, `POST /api/v1/decklists/parse`, `GET/POST /api/v1/decks`, `GET/PATCH/DELETE /api/v1/decks/{deck_id}`, `POST /api/v1/decks/{deck_id}/versions`, `PUT /api/v1/decks/{deck_id}/printings`, `GET /api/v1/decks/{deck_id}/versions/{version_number}/export`, `GET /api/v1/decks/{deck_id}/diff`).

##### 16. `backend/app/cli.py` (Create)
*   **Type / Scope**: Typer Operator CLI
*   **Proposed Changes**: Expose `optcg-home sync-cards [--source-dir PATH] [--force-refresh]` and `optcg-home sync-formats [--manifests-dir PATH]` with clear exit codes and human-readable summary logs.

#### Backend Golden Fixtures & Automated Test Suite

##### 17. `backend/tests/fixtures/punk_records/` (`packs.json`, `data/*.json`) & `backend/tests/fixtures/formats/` (Create)
*   **Type / Scope**: Offline Golden Test Fixtures
*   **Proposed Changes**: Curated minimal subset covering: mono-color and dual-color Leaders, Characters with `0`/`1000`/`2000` counter, Events with `[Counter]` text, Stages, multiple printings (`_p1`, `_r1`, PRB reprint carrying a newer `block_icon` than base printing), a Promo card with `block_number: null`, a CR 5-1-2-4 unlimited-copy card, a `category: "Don"` entry, and an invalid non-HTTPS `image_url` case—plus test `standard` and `extra` manifests covering bans, restrictions, rotation exemptions, and pair bans.

##### 18. `backend/tests/` (`conftest.py`, `unit/test_parser.py`, `unit/test_validator.py`, `unit/test_printing_reconciler.py`, `unit/test_diff.py`, `integration/test_catalog_sync.py`, `integration/test_format_sync.py`, `integration/test_decks_api.py`, `integration/test_migrations.py`) (Create)
*   **Type / Scope**: Unit & Integration Test Suite (`pytest`)
*   **Proposed Changes**:
    *   `test_parser.py`: OPTCGSim variations, duplicate line merging, section headers vs. syntax typos, `qty <= 0` / `> 50`, `64 KB` / `500` line caps, BOM/CRLF, deterministic export round-trip equivalence.
    *   `test_validator.py`: All 3 tiers, every `ViolationCode`, Leader count 0/1/2 skipping color mismatch when != 1, Standard block rotation + reprint `effective_block_icon` + `NULL` fail-open + `rotation_exempt_card_ids`, `Extra Regulation` allowing rotated blocks, pair bans (Leader+Card and Card+Card), and CR 5-1-2-4 >4 copies.
    *   `test_printing_reconciler.py` & `test_diff.py`: Quantity drop clamping order, removed-card cleanup, default base-printing fill, mechanical diff stability under art swaps.
    *   `test_catalog_sync.py` & `test_format_sync.py`: Idempotency across repeated runs, `DON!!` filtering, Leader `cost -> life`, single `is_base` enforcement, soft-deprecation without breaking `DeckPrintingPreference` FKs, rollback on malformed JSON, `sync_runs` logging, non-Promo `block_icon=None` warning, manifest SHA idempotency and conflict rejection, and unknown `card_id` rejection in manifests.
    *   `test_decks_api.py`: End-to-end CUJs 1–5 over FastAPI `TestClient`, `CATALOG_EMPTY` guard, `422` on unknown `card_id`s, saving `not legal` drafts, dynamic format override (`?format_code=extra`), mixed-art `printing_preferences` save + `PUT /printings` + version creation reconciliation, `/export` text round-trip, `/diff`, `/health`, and `/api/v1/status`.
    *   `test_migrations.py`: Alembic `upgrade head` -> `downgrade base` -> `upgrade head` on fresh SQLite DB verifying SQLite `PRAGMA foreign_keys=ON`.

#### Minimal Frontend (`frontend/`)

##### 19. `frontend/package.json`, `frontend/tsconfig.json`, `frontend/next.config.ts`, `frontend/eslint.config.mjs`, `frontend/postcss.config.mjs`, `frontend/.env.example` (Create)
*   **Type / Scope**: Next.js App Router + TypeScript + Tailwind CSS Configuration
*   **Proposed Changes**: Configure strict TypeScript, Tailwind CSS v4 (or v3 + `shadcn/ui` setup), ESLint, `NEXT_PUBLIC_API_URL=http://localhost:8000`, and `images: { unoptimized: true }` in `next.config.ts` as an extra safeguard against Bandai artwork server proxying.

##### 20. `frontend/src/app/globals.css` & `frontend/src/app/layout.tsx` (Create)
*   **Type / Scope**: Design System Tokens & Root Shell
*   **Proposed Changes**: Implement dark-first CSS variables (`--background`, `--surface`, `--surface-elevated`, `--border`, `--foreground`, `--muted-foreground`), OPTCG 6-color semantic tokens (including light border on `Black` and dark text on `Yellow`), sans + monospace fonts, and `tabular-nums` utility defaults per `docs/design-system.md`.

##### 21. `frontend/src/lib/api.ts` & `frontend/src/types/deck.ts` (Create)
*   **Type / Scope**: Typed Backend API Client & DTO Types
*   **Proposed Changes**: Implement typed fetch helpers for `GET /api/v1/formats`, `POST /api/v1/decklists/parse`, `POST /api/v1/decks`, and `GET /api/v1/decks/{id}/versions/{v}/export` with structured error handling.

##### 22. `frontend/src/components/` (`CardThumbnail.tsx`, `ColorBadge.tsx`, `LegalityBanner.tsx`, `PrintingAllocator.tsx`, `DeckWorkspace.tsx`) & `frontend/src/app/page.tsx` (Create)
*   **Type / Scope**: Minimal Stage 0 UI Components & Main Page
*   **Proposed Changes**:
    *   `CardThumbnail.tsx`: Plain `<img src={imageUrl} loading="lazy" referrerPolicy="no-referrer">` in fixed `aspect-[63/88]` container with skeleton loader and `onError`/null fallback tile showing color accent bar, canonical `card_id`, name, cost, power, and counter.
    *   `ColorBadge.tsx`: Accessible 6-color OPTCG badge supporting mono and 50/50 split dual-color Leaders.
    *   `LegalityBanner.tsx`: Renders `CATALOG_EMPTY`, line-level parse errors, or emerald `Legal` / rose `Not Legal` badge with structured violation descriptions and affected `card_id`s.
    *   `PrintingAllocator.tsx`: Inline per-card artwork selector and split-quantity control allowing a card's total copies (e.g., `4x`) to be split across multiple `CardPrinting` rows (e.g., `2x` base + `2x` alt art) while enforcing sum == card total.
    *   `DeckWorkspace.tsx` & `page.tsx`: Combines format selector, deck name input, monospace paste textarea, Leader/Main Deck parsed list, Save action (`POST /api/v1/decks`), and Export/Copy canonical text action.

#### CI, Root Repo & Documentation Alignment

##### 23. `.github/workflows/ci.yml` (Create)
*   **Type / Scope**: GitHub Actions CI Pipeline
*   **Proposed Changes**: Two parallel jobs on push/PR to `main`:
    *   `backend`: Setup Python 3.12 + `uv`, run `uv run ruff check .`, `uv run ruff format --check .`, `uv run alembic upgrade head`, and `uv run pytest --cov=app` (100% offline using golden fixtures).
    *   `frontend`: Setup Node 22, install dependencies, run `npm run lint`, `npx tsc --noEmit`, and `npm run build`.

##### 24. `README.md` & `LICENSE` (Create)
*   **Type / Scope**: Repository Root Documentation & License
*   **Proposed Changes**: Document monorepo overview, local bootstrap commands (`alembic upgrade head`, `optcg-home sync-cards`, `optcg-home sync-formats`, `uvicorn`, `npm run dev`), and add repository license per `ROADMAP.md` Stage 0 checklist.

##### 25. `backend/AGENTS.md` & `frontend/AGENTS.md` (Create)
*   **Type / Scope**: Scoped Directory Agent Harness Rules
*   **Proposed Changes**: Concise directory-scoped instructions covering SQLAlchemy 2.0/Alembic/pure-domain conventions in `backend/` and `docs/design-system.md` + non-proxied `<img>` rules in `frontend/`.

##### 26. `ROADMAP.md`, `AGENTS.md`, & `docs/domain-rules.md` (Modify)
*   **Type / Scope**: Documentation Alignment
*   **Proposed Changes**: Update stale references to reflect finalized Stage 0 decisions: direct `buhbbl/punk-records` sync + versioned format manifests (replacing `../optcg-knowledge` coupling), pure SQLAlchemy 2.0 + Pydantic v2 (removing SQLModel), `CollectionItem` deferred to Stage 4, `Card` + `CardPrinting` + `DeckPrintingPreference` split, Standard vs. Extra Regulation formats, and permissive saving of rule-breaking `DeckVersion`s with three-tier dynamic validation.

### Verification Plan

*   **Backend Static Analysis & Formatting**: `cd backend && uv run ruff check . && uv run ruff format --check .` (zero errors).
*   **Backend Migrations**: `cd backend && uv run alembic upgrade head && uv run alembic downgrade base && uv run alembic upgrade head` on a clean SQLite file.
*   **Backend Unit & Integration Tests (Offline)**: `cd backend && uv run pytest -v --cov=app --cov-report=term-missing` — target **>= 90% branch/line coverage** on `app/domain/` (`parser.py`, `validator.py`, `printing_reconciler.py`, `diff.py`) and **>= 85% overall** on `backend/app/`, with zero live network calls.
*   **Format Manifest Integrity Test**: Automated pytest check verifying every `card_id` referenced in `backend/data/formats/*.json` matches canonical format and validates cleanly against the test/synced catalog.
*   **Frontend Typecheck, Lint & Build**: `cd frontend && npm run lint && npx tsc --noEmit && npm run build` (zero errors).
*   **Manual End-to-End Smoke Verification (CUJs 1–5)**:
    1. Run `uv run optcg-home sync-cards` and `uv run optcg-home sync-formats`; verify `GET /health` returns `200` and `GET /api/v1/status` reports populated counts and active `standard`/`extra` rulesets; re-run both commands and verify zero duplicates.
    2. Start backend (`uvicorn`) and frontend (`next dev`); paste a valid 51-line OPTCGSim list, split one 4-copy card into `2x` base + `2x` alt art, confirm plain `<img>` rendering (no `/_next/image` network requests in DevTools), save deck, export canonical text, and re-paste exported text to confirm identical canonical composition.
    3. Paste a deck containing a rotated Block 1 card under `Standard Regulation`, verify save succeeds with `Not Legal` + `BLOCK_ROTATED`, then switch to `Extra Regulation` and verify `Legal`.
    4. Paste a deck containing `4xOP99-999` and `0xOP01-016`, verify save is blocked (`422`) with both 1-based line errors shown.
    5. Call `POST /api/v1/decks/{id}/versions` and `GET /api/v1/decks/{id}/diff?from_version=1&to_version=2` via `/docs` or `curl` and confirm `DeckPrintingPreference` reconciliation and mechanical-only diff output.

--------------------------------------------------------------------------------

*Drafted with EGM*
