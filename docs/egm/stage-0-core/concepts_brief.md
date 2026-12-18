# Stage 0 — Core (optcg-home)

* **Author:** Icaro Joel Moura
* **Date:** 2026-12-12

## Reviewer Status

| Reviewer | Status |
| --- | --- |
| `egm-design` | completed |
| `egm-codebase-details` | completed |
| `egm-zoom-out` | completed |
| `egm-comprehension` | completed |
| `egm-implementation-readiness` | completed |
| `egm-structural` | completed |
| `egm-inventive-catalyst` | completed |

*(Dispatched directly in parallel across 7 isolated Goldfish contexts because `egm-synthesizer` does not have nested subagent-spawning tools in this runtime.)*

## Overview

Stage 0 builds the foundational monorepo and data core for **optcg-home**, a personal One Piece Card Game (OPTCG) platform (`backend/` in Python 3.12 + `uv`, FastAPI, pure SQLAlchemy 2.0 + Alembic, Pydantic v2, and SQLite with a migration path to Postgres; plus a minimal `frontend/` in Next.js App Router, TypeScript, Tailwind CSS, and `shadcn/ui`).

The target outcome is a working end-to-end core where a player can sync the OPTCG card and printing catalog directly from `buhbbl/punk-records`, paste a decklist in OPTCGSim/Egman text format, view the parsed cards with live format legality (`Standard Regulation` vs. `Extra Regulation`), choose or split card artwork printings (e.g., 2x base art + 2x alt art), save immutable mechanical deck versions (allowing illegal drafts flagged as `not legal` while hard-blocking unknown `card_id`s), and export the decklist back in canonical text format—with deck version history and version diff endpoints exposed on the API.

## Analysis

All seven independent Goldfish lenses (`egm-design`, `egm-codebase-details`, `egm-zoom-out`, `egm-comprehension`, `egm-implementation-readiness`, `egm-structural`, and `egm-inventive-catalyst`) converged on five core blockers and four operational/domain risks. Every contradiction has been resolved as follows:

### 1. Resolved Contradictions & Architectural Decisions

#### A. Extraction of Cosmetic Printings from Mechanical `DeckVersion` (TRIZ — Taking Out)
- **Contradiction:** Keying `DeckCard` by `(deck_version_id, printing_id)` breaks canonical OPTCGSim/Egman text round-trip (`4xOP01-016` has no printing syntax) and forces cosmetic art swaps to fork immutable `DeckVersion` snapshots—polluting version diffs and splitting Stage 3 per-version match sample sizes (`n < 10`) and Stage 2 A/B comparisons.
- **Resolution:** Keep immutable `DeckVersion` strictly mechanical: `DeckCard(deck_version_id, card_id, quantity)` stores canonical `card_id`s (including Leader cards). Store user-chosen artwork allocations—including mixed printings of the same `card_id` such as `2x base + 2x alt art`—in a separate deck-scoped table `DeckPrintingPreference(deck_id, printing_id, quantity)`.
- **Secondary Trade-offs Accepted:** Historical per-version artwork choices are not tracked across old versions, and saving a new `DeckVersion` that lowers a `card_id`'s quantity (or removes it) must reconcile/clamp `DeckPrintingPreference` rows so allocated printing quantities never exceed the latest version's canonical card count.

#### B. Single Source of Truth for Leaders Inside `DeckVersion` (TRIZ — Inversion)
- **Contradiction:** Placing a required `leader` column on mutable `Deck` fails when saving illegal drafts with `0` Leaders or `2+` Leaders, blocks alt-art Leader printing preferences from following the same printing model, and causes split-brain state when a later `DeckVersion` changes the Leader.
- **Resolution:** Store all cards—including Leader(s)—in `DeckCard(deck_version_id, card_id, quantity)` on `DeckVersion`. Remove authoritative `leader` ownership from `Deck` (keep at most a nullable derived cache `current_leader_card_id` populated only when the latest version contains exactly 1 Leader). Alt-art Leader selection uses the exact same `DeckPrintingPreference` table. When Leader count != 1, emit `LEADER_COUNT_INVALID` and skip color-compatibility checks rather than flagging every card.

#### C. `buhbbl/punk-records` Schema Alignment & Per-Printing `block_icon`
- **Upstream Schema Facts:** In `buhbbl/punk-records`, `packs.json` uses Bandai numeric pack IDs (e.g., `"569105"` for OP-05, `"569901"` for Promos) and does **not** supply `release_date`. Raw card IDs can repeat across original and reprint packs (`PRB`, starter reprints). Leader `life` is stored in the `cost` JSON field (`cost` is `NULL` for Leaders); block is `block_number`; `trigger` is a nullable string (often `"-"`); `category: "Don"` (`DON!!`) entries appear in pack files; and v2.0 uses `packs.json` dict + `data/{pack_id}.json`.
- **Rotation Legality Rule:** Under Bandai's Standard Regulation, `block_icon` is a per-printing attribute, and if **any** printing/reprint of a canonical `card_id` carries an active Block Icon, **all** printings of that `card_id` remain Standard-legal. Promo cards may have `block_number: null`.
- **Resolution:** Store `block_icon`, `set_code`, `rarity`, and `image_url` on `CardPrinting`, derive canonical `Card.effective_block_icon = MAX(block_icon)` across active printings (with explicit promo/`NULL` handling in format rules), make `Set.release_date` nullable, assign each `CardPrinting` a deterministic natural unique key scoped to pack/variant plus an enforced single `is_base` boolean per `card_id`, filter `DON!!` entries on ingest, normalize `"-"` to `NULL` (`trigger_text`, with `has_trigger` derived), and enforce **upsert-only / soft-deprecate (`is_active = false`)** sync semantics so upstream removals never break foreign keys.

#### D. Versioned Format Rulesets (`Standard Regulation` & `Extra Regulation`)
- **Gap & Naming Fix:** `punk-records` contains no banlist, restriction, pair-ban, or block-rotation rules. Official Bandai regulation names (effective April 1, 2026) are **Standard Regulation** (`standard`, block rotation active) and **Extra Regulation** (`extra`, all blocks legal); "Extra Grand Battle" is an event series rather than the regulation name. Official rules also include **unlimited-copy card text exceptions** (CR 5-1-2-4) and symmetric **pair bans** evaluated across Leader + main deck combined.
- **Temporal Contradiction:** Mutating banlist rows in place retroactively alters historical legality for Stage 3 match records and prevents Stage 5 from plotting banlist dates on meta timelines.
- **Resolution:** Store Standard and Extra Regulation rules as git-tracked declarative JSON manifests under `backend/data/formats/` (containing `format_code`, `version_label`, `effective_from`, allowed `block_icons`, card rotation exemptions, per-card `max_copies` where `0` = banned, and canonical `card_a_id < card_b_id` pair bans) loaded idempotently into append-only `FormatRuleset` DB snapshots via CLI, validated in CI against canonical `card_id`s. Default reads evaluate live legality dynamically against the latest active ruleset for the deck's format; historical queries can evaluate against any `ruleset_id` or `as_of` date. Add nullable `Card.max_copies_override` for CR 5-1-2-4 cards.

#### E. Three-Tier Pure-Python Validation Boundary
- **Risk:** Persisting structurally broken drafts (e.g., 47 cards, 0 Leaders) breaks Stage 1 (`M = 50` hypergeometric) and Stage 2 (`50-card library` + single `leader.life`) assumptions if structural errors and format errors are conflated.
- **Resolution:** Implement parsing, validation, and diffing in a pure Python domain layer (zero SQLAlchemy/FastAPI imports) split into three machine-readable tiers:
  1. **Parse Validity** — hard-blocks save on syntax errors, `quantity <= 0`, empty paste, or unknown `card_id`s (reporting all 1-based line errors at once, with an explicit empty-catalog guard when zero cards are synced).
  2. **Structural Integrity (`is_analysis_ready`)** — verifies 1 Leader, 50 main-deck cards, and copy-limit rules; saveable as WIP, but gates Stages 1–2 analytics.
  3. **Dynamic Format Legality (`is_legal`)** — evaluates color compatibility, block rotation + exemptions, bans, restrictions, and pair bans live against the format ruleset, emitting typed violation objects (`code`, `message`, `card_ids`, `details`).

### 2. Operational, Portability, IP & UI Guardrails

- **Bandai Artwork IP Compliance:** Never proxy Bandai artwork through Next.js server image optimization (`/_next/image`). Use plain `<img loading="lazy" referrerPolicy="no-referrer">` (or `unoptimized`) with fixed `63/88` aspect ratio and the structured fallback tile from `docs/design-system.md`. Validate `image_url` against an `https://` allowlist during sync.
- **SQLite & Postgres Portability:** Configure SQLAlchemy SQLite `connect` listeners for `PRAGMA foreign_keys=ON`, `PRAGMA journal_mode=WAL`, and `PRAGMA busy_timeout=5000`. Configure Alembic with `render_as_batch=True` and explicit `MetaData(naming_convention=...)` from migration #1. Use portable column types (no Postgres-specific `ARRAY`; use portable `JSON` or normalized lookup tables for `colors`, `types`, `attributes`, and UTC `DateTime(timezone=True)`).
- **Sync Quota, Atomicity & Observability:** Bulk-fetch `punk-records` (release archive or per-set JSON with `ETag` + local cache, avoiding GitHub's 60 req/hr per-file limit). Validate full payloads with Pydantic before committing inside a single transaction, record provenance in `sync_runs`, expose `/health` and `/api/v1/status`, and keep `pytest` + GitHub Actions CI 100% offline via golden fixtures.
- **Minimal Frontend & Design System Baseline:** Stage 0 frontend covers strictly one focused workflow: select format -> paste decklist -> view parsed list + live legality (`legal` / `not legal` + reasons) -> choose/split card art printings -> save deck/version -> export canonical text back. Apply `docs/design-system.md` baselines (dark-first tokens, 6 OPTCG color badges with accessible Black/Yellow contrast, monospace IDs/editor, `tabular-nums`, `63/88` lazy thumbnails with fallback tile). Keep saved deck browsing, version history UI, and diff viewer UI out of Stage 0 (exposed as API endpoints only).
- **Documentation Alignment:** Update `ROADMAP.md`, `AGENTS.md`, and `docs/domain-rules.md` in Stage 0 to remove stale references to SQLModel, `../optcg-knowledge` coupling, Stage 0 `CollectionItem`, and strict-only `DeckVersion`.

### 3. Ideal Final Result (IFR)

Every `DeckVersion` is an immutable, strictly mechanical snapshot that round-trips identically through canonical OPTCGSim text (`Leader` first, sorted `card_id`) without art swaps forking version history or splitting Stage 3 match stats; mixed card printings are persisted cleanly per deck via `DeckPrintingPreference`; catalog and versioned format-ruleset syncs are atomic, auditable, and never break historical foreign keys; and Stages 1–5 build directly on clean mechanical and printing abstractions with zero schema rewrites.

## Goals vs. Non-Goals

* **In-Scope Goals:**
  - Monorepo scaffold (`backend/`: Python 3.12, `uv`, FastAPI, pure SQLAlchemy 2.0, Alembic, Pydantic v2, SQLite, `ruff`, `pytest`; `frontend/`: Next.js App Router, TypeScript, Tailwind CSS, `shadcn/ui`) plus GitHub Actions CI for both backend and frontend.
  - Idempotent, transactional `buhbbl/punk-records` bulk sync CLI (with `sync_runs` audit trail and offline CI golden fixtures) populating `Card`, `CardPrinting`, and `Set`.
  - Version-controlled declarative format/banlist manifests (`backend/data/formats/`) loaded via idempotent CLI into append-only `FormatRuleset` DB snapshots supporting `standard` (`Standard Regulation`) and `extra` (`Extra Regulation`), block rotation + exemptions, bans, restrictions, pair bans, and CR 5-1-2-4 copy-limit overrides.
  - `Deck`, immutable mechanical `DeckVersion` -> `DeckCard(deck_version_id, card_id, quantity)` (including Leaders), and `DeckPrintingPreference(deck_id, printing_id, quantity)` (allowing mixed arts such as 2x base + 2x alt art, reconciled on version saves).
  - Pure-Python OPTCGSim/Egman parser, canonical exporter, three-tier dynamic validator, and mechanical version diff engine exposed via FastAPI endpoints (parse/validate, deck CRUD, new version, version diff, canonical export, printing preference updates, formats, `/health`, `/api/v1/status`).
  - Minimal Stage 0 frontend screen: paste decklist -> view parsed list & dynamic legality -> choose/split card printings -> save -> export canonical text back (using `docs/design-system.md` baselines and plain external `<img>` without Next.js proxy).
  - Alignment updates to `ROADMAP.md`, `AGENTS.md`, and `docs/domain-rules.md`.
* **Out-of-Scope Non-Goals:**
  - Frontend UI for saved-deck browsing, version history switcher, and side-by-side diff viewer (API endpoints exist in Stage 0; UI deferred to Stage 1).
  - `CollectionItem` model and collection/price portfolio tracking (deferred to Stage 4).
  - Deck statistics, cost curves, and hypergeometric probability calculator (Stage 1).
  - Vectorized Monte Carlo goldfish simulation (Stage 2).
  - Mobile PWA offline match & tournament logging (Stage 3).
  - Automated Bandai banlist HTML scraping (deferred; Stage 0 uses version-controlled manifests) and price/tournament scrapers (Stages 4–5).
  - User authentication and multi-user tenancy (Backlog; avoid global `UNIQUE(deck.name)` so adding `owner_id` later is additive).

## Alternatives Weighed

- **SQLModel vs. Pure SQLAlchemy 2.0 + Pydantic v2:** *Rejected by author* — Pure SQLAlchemy 2.0 + Pydantic v2 avoids Alembic autogenerate/batch-migration friction, maintains strict separation between ORM models and API DTOs, and keeps SQLite-to-Postgres portability explicit.
- **Reading `../optcg-knowledge/data/optcg.db` directly or extracting a shared ingestor package:** *Rejected by author* — Reading a sibling SQLite file breaks CI and cloud/Postgres deployments, while extracting a shared package adds cross-repo release overhead before MVP. Direct bulk ingestion from `buhbbl/punk-records` keeps `optcg-home` self-contained.
- **Single-printing `Card` without `CardPrinting`:** *Rejected by author* — Author requires multiple printings/arts per `card_id` and mixed-art allocation (e.g., 2x base + 2x alt art) in Stage 0.
- **Keying immutable `DeckCard` directly on `(deck_version_id, printing_id)` (Segmentation) vs. `DeckPrintingPreference` (Extraction):** *Rejected by author* — Storing cosmetic printing selections inside immutable `DeckVersion` rows breaks canonical OPTCGSim text round-trip, pollutes mechanical diffs, and splits Stage 3 match sample sizes on art-only swaps. Extraction (`DeckCard` keyed by `card_id` + deck-scoped `DeckPrintingPreference`) preserves both clean mechanical versions and mixed-art selection.
- **Flat mutable current-state banlist tables without `effective_from` or manifests:** *Rejected by author* — Overwriting rules in place turns updates into manual SQL and corrupts historical legality for Stage 3 match logs and Stage 5 meta timelines. Version-controlled JSON manifests loaded into append-only `FormatRuleset` DB snapshots preserve reproducibility and historical accuracy at minimal extra schema cost.
- **Static `is_legal` boolean frozen at save time:** *Rejected by author* — Legality changes whenever Bandai rotates blocks or updates the banlist; dynamic evaluation against active rulesets prevents stale legality badges.
- **Rejecting illegal decklists on save:** *Rejected by author* — Users need to save drafts and rotated lists flagged dynamically as `not legal`; only parse errors and unknown `card_id`s block saving.
- **Full multi-page Stage 0 frontend (saved deck list, version history, diff UI):** *Rejected by author* — Kept minimal in Stage 0 (paste -> view parsed list/legality -> choose/split arts -> save -> export); version history and diff stay API-only until Stage 1's Deck Analyzer UI.

## Key Decisions & Staging for Next Steps

1. **Architecture & Stack:** Monorepo (`backend/` Python 3.12 + `uv` + FastAPI + SQLAlchemy 2.0 + Alembic + Pydantic v2 + SQLite; `frontend/` Next.js App Router + TypeScript + Tailwind + `shadcn/ui`) + GitHub Actions CI (backend + frontend).
2. **Catalog & Sync:** Direct bulk sync from `buhbbl/punk-records` with `ETag`/cache, `sync_runs` log, `Card` + `CardPrinting` (holding per-printing `block_icon`, `set_code`, `rarity`, `image_url`, deterministic natural key, enforced single `is_base`) + `Set` (nullable `release_date`), derived `Card.effective_block_icon = MAX(block_icon)`, upsert-only / soft-deprecate (`is_active`), and offline golden fixtures in CI.
3. **Format Rulesets:** Official regulation codes `standard` (`Standard Regulation`) and `extra` (`Extra Regulation`), stored as git-tracked JSON manifests (`backend/data/formats/`) loaded idempotently into append-only `FormatRuleset` DB snapshots (`effective_from`, allowed blocks, rotation exemptions, per-card `max_copies`, symmetric `card_a_id < card_b_id` pair bans) plus `Card.max_copies_override` for CR 5-1-2-4 cards.
4. **Decks & Mixed Printings:** `Deck` (no required `leader` column) -> immutable mechanical `DeckVersion` -> `DeckCard(deck_version_id, card_id, quantity)` (including Leaders) + deck-scoped `DeckPrintingPreference(deck_id, printing_id, quantity)` reconciled when version counts drop.
5. **Validation & Export:** Pure-Python three-tier validator (Parse Validity hard-blocks unknown `card_id`s/syntax errors -> Structural Integrity `is_analysis_ready` -> Dynamic Format Legality `is_legal` + typed violation codes) and deterministic canonical OPTCGSim/Egman text round-trip export (`Leader` first, sorted `card_id`).
6. **Minimal Frontend & IP:** Single focused Stage 0 UI flow (paste -> view list & legality -> choose/split arts -> save -> export) following `docs/design-system.md` with plain `<img>` / `unoptimized` external artwork only (never Next.js image proxy). Version browsing and diffs remain API-only in Stage 0.
7. **Housekeeping:** Update `ROADMAP.md`, `AGENTS.md`, and `docs/domain-rules.md` to match the finalized Stage 0 decisions.
