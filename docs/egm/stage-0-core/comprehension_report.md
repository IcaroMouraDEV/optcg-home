# Goldfish Review Report — Stage 6 (Comprehension Test)

**Target:** `docs/egm/stage-0-core/stage-0-core.md` (`FeatureRange: 1..354`, `DetailedRange: 355..517`)

## Reviewer Status

| Reviewer | Status |
| --- | --- |
| `egm-comprehension` | completed |

### What this proposes

The Feature Spec proposes bootstrapping the `optcg-home` monorepo (`backend/` in Python 3.12 + FastAPI + SQLAlchemy 2.0 + Alembic + SQLite, `frontend/` in Next.js App Router + TypeScript + Tailwind CSS, plus offline GitHub Actions CI) with four core capabilities: direct transactional catalog ingestion from `buhbbl/punk-records` separating canonical `Card`s from artwork `CardPrinting`s and `Set`s; versioned, append-only `FormatRuleset` snapshots loaded from git-tracked JSON manifests for `Standard Regulation` and `Extra Regulation`; immutable mechanical deck snapshots (`Deck` -> `DeckVersion` -> `DeckCard`) paired with deck-scoped mixed-artwork allocations (`DeckPrintingPreference`), OPTCGSim/Egman text parsing/export, three-tier dynamic legality validation, and mechanical version diffing; and a single-page frontend workflow to select a format, paste and validate a decklist, split card artwork printings, save the deck, and export canonical text.

The Detailed Implementation Plan maps this design onto 26 file groups: backend configuration and a 12-table SQLAlchemy 2.0 schema with a reversible initial Alembic migration (`0001_initial_stage0_core.py`); a zero-ORM pure-Python domain layer (`models.py`, `parser.py`, `validator.py`, `printing_reconciler.py`, `diff.py`); `punk-records` and format-manifest sync pipelines exposed via a Typer CLI (`optcg-home sync-cards` and `sync-formats`); application services, Pydantic v2 DTOs, and FastAPI routers under `/api/v1`; offline golden JSON fixtures and a pytest suite targeting >=90% domain coverage; a 5-component Next.js workspace rendering non-proxied external `<img>` card thumbnails; GitHub Actions CI; and root/scoped documentation updates.

### How the existing system works, per this document

Per this document, `optcg-home` currently has no implemented backend code, frontend code, database schema, or CI workflow; only repository-level planning and reference documents (`ROADMAP.md`, `AGENTS.md`, `docs/domain-rules.md`, `docs/design-system.md`, and `concepts_brief.md`) exist. Today, OPTCG players track and iterate on decks using disconnected text exports (OPTCGSim, Egman), external card viewers, and manual spreadsheets. A separate sibling repository (`../optcg-knowledge`) already maintains a local SQLite database (`../optcg-knowledge/data/optcg.db`) with `punk-records` card normalization and Bandai restriction parsing, which Stage 0 explicitly rejects reusing directly or via an extracted shared package to avoid cross-repo coupling in CI and future cloud/Postgres deployments.

---

### Findings

#### Blockers

None. Every section of the document can be paraphrased and connects at the architectural level, though several technical contradictions and undefined project/domain concepts require resolution before implementation.

---

#### Major

1. **Severity**: Major
   **Affected Scope**: Technical Plan §3A, Non-Functional Requirements, Detailed Implementation Plan Items 2 & 12 — `sync-cards` HTTP transport, request budget, and `upstream_revision` (Lines 71, 158, 181, 277–278, 367, 418)
   **Discrepancy Description & Rationale**: Section §3A (line 181) specifies fetching `packs.json` and per-pack JSON files via `httpx` from `PUNK_RECORDS_BASE_URL=https://raw.githubusercontent.com/buhbbl/punk-records/main/english/data` (line 367), while Non-Functional Requirements (lines 277–278) state the catalog has `<100 sets` yet claim sync "stays within 1–5 HTTP requests per run (safe under GitHub's 60 req/hr unauthenticated limit)." Fetching per-pack files from `raw.githubusercontent.com`—even with `ETag`/`If-None-Match` conditional GETs—requires `1 + N_packs` HTTP requests per run, not 1–5. Additionally, CUJ 1 (line 71) and `sync_runs` (line 158) require recording `upstream_revision`, but `raw.githubusercontent.com` serves raw files without returning a Git commit SHA, and no GitHub API call or upstream manifest revision field is defined.

2. **Severity**: Major
   **Affected Scope**: Technical Plan §4B & §5, Detailed Implementation Plan Items 7 & 9 — `FORMAT_RULESET_MISSING` contract contradiction (Lines 221, 246–252, 393, 401)
   **Discrepancy Description & Rationale**: Technical Plan §4B (line 221) says Tier 3 validation "raises an explicit `FORMAT_RULESET_MISSING` error" when no ruleset is loaded for the requested format. In contrast, Detailed Implementation Plan Items 7 and 9 (lines 393, 401) define `FORMAT_RULESET_MISSING` as a `ViolationCode` returned inside `ValidationReport` by `validate_deck(..., ruleset: FormatRulesetSnapshot | None)`. The REST API contract (lines 246–252) never specifies whether a missing ruleset yields HTTP `200` with `is_legal: false` and a violation object, or an HTTP error (`422` / `503`), nor what HTTP status `POST /api/v1/decks` returns for `CATALOG_EMPTY` vs. `FORMAT_RULESET_MISSING`.

3. **Severity**: Major
   **Affected Scope**: Technical Plan §2, §3A, §4B, Detailed Implementation Plan Items 5 & 12 — `is_base` unique constraint and `effective_block_icon` under soft-deprecation (Lines 156–157, 190–191, 223, 380, 419)
   **Discrepancy Description & Rationale**: `card_printings` defines a partial unique index `UNIQUE(card_id) WHERE is_base = 1` (lines 157, 380) without filtering by `is_active = 1`. Meanwhile, §3A states that "exactly one active `CardPrinting` receives `is_base = true`" (line 190) and that absent printings are soft-deprecated via `is_active = false` (line 191). The spec does not explain whether `is_base` is cleared on deactivated printings before promoting a replacement active printing, nor what happens when all printings of a card are deactivated (`MAX(block_icon)` becomes `NULL`, which under fail-open line 223 would pass `BLOCK_ROTATED`, and it is unstated whether `cards.is_active = false` blocks new parses/saves as `UNKNOWN_CARD_ID`).

4. **Severity**: Major
   **Affected Scope**: Technical Plan §4C & §5 — Contradictory `PUT /api/v1/decks/{deck_id}/printings` behavior and unspecified `POST /versions` preference merge semantics (Lines 231–233, 252–253)
   **Discrepancy Description & Rationale**: Section §4C (lines 231–233) states that `printing_reconciler.py` drops removed cards and deterministically trims excess `DeckPrintingPreference` quantities when a new `DeckVersion` is saved "(or `PUT /api/v1/decks/{id}/printings` is called)". However, §5 (line 253) states that `PUT /api/v1/decks/{deck_id}/printings` "Validates each `printing_id` exists and `SUM(quantity)` per `card_id <= latest_version.quantity`." It is contradictory whether over-allocated `PUT /printings` requests are rejected (`422`) or silently clamped. Similarly, `POST /api/v1/decks/{deck_id}/versions` (line 252) does not define whether providing `printing_preferences` replaces all existing deck preferences or merges with them.

5. **Severity**: Major
   **Affected Scope**: Goals, Technical Plan §2 & §5, Detailed Implementation Plan Item 13 — Missing `as_of` support and ambiguous `decks.format_code` vs. `deck_versions.format_code` precedence (Lines 41, 173–174, 249–250, 425)
   **Discrepancy Description & Rationale**: Goals (line 41) state legality can be evaluated against "an explicit historical `ruleset_id` / `as_of`," yet `as_of` is omitted from `GET /api/v1/decks/{deck_id}` (line 249), `deck_service.py` (line 425), schemas (line 430), and integration tests (line 455). Additionally, both `decks` and `deck_versions` store `format_code`, and the spec never states which governs live validation when reading `GET /api/v1/decks/{deck_id}`, nor how conflicting `?format_code=` and `?ruleset_id=` query parameters are handled.

6. **Severity**: Major
   **Affected Scope**: Overview, Goals, Technical Plan §5 & §6, Detailed Implementation Plan Items 21 & 22 — Unsaved canonical export source and frontend versioning ambiguity (Lines 18, 43, 246, 264, 470, 478–479)
   **Discrepancy Description & Rationale**: Technical Plan §6 (line 264) says the Export button either fetches `GET /api/v1/decks/{id}/versions/1/export` once saved "or exporting the parsed canonical list directly," but `POST /api/v1/decklists/parse` (line 246) does not include `canonical_text`. In addition, `frontend/src/lib/api.ts` (line 470) only implements `POST /api/v1/decks` (omitting `POST /versions` and `PUT /printings`) and line 264 hardcodes `versions/1/export`, making it unclear whether editing and saving again on `/` creates a new `Deck` or appends `v2`.

7. **Severity**: Major
   **Affected Scope**: Technical Plan §3B, Non-Functional Requirements, Detailed Implementation Plan Items 11 & 17, Verification Plan — Unstated `sync-cards` prerequisite and offline CI manifest integrity contradiction (Lines 193–196, 283, 413, 446, 486, 506)
   **Discrepancy Description & Rationale**: Section §3B (line 195) requires `sync-formats` to fail if any manifest `card_id` is absent from `cards` (unstated prerequisite that `sync-cards` runs first). Line 506 mandates an offline pytest check verifying every `card_id` in production `backend/data/formats/*.json` validates against the test/synced catalog, yet offline CI only loads the minimal fixture subset in `backend/tests/fixtures/punk_records/`.

8. **Severity**: Major
   **Affected Scope**: Document-wide — Undefined OPTCG domain concepts and unlinked upstream/community references (Lines 15–17, 22, 27, 29, 43, 61, 71, 81, 156, 180–187, 263, 310, 446, 466)
   **Discrepancy Description & Rationale**: Several domain- and project-specific terms are neither defined inline nor linked: `buhbbl/punk-records`, `block_icon`/`block_number`/"Block 1"/"PRB reprint", `CR 5-1-2-4` (and why unlimited maps to `50`), `OPTCGSim` and `Egman`, `DON!!`, printing suffixes `_p1`/`_r1`/`_sp`, Event `[Counter]` text vs `cards.counter = NULL`, the 6 OPTCG colors, and shorthand metrics `M = 50` / `n < 10`.

---

#### Nits

1. **Many-to-one `pack_id` -> `set_code` collision on `sets`** (Lines 155, 185): Unstated which pack's `name`/`source_pack_id` wins if multiple promo packs map to `code = "P"`.
2. **Service-layer naming mismatch** (Lines 119–122, 422–426): §1 diagram shows `CatalogService`/`FormatService`, whereas Item 13 defines `deck_service.py` and `status_service.py`.
3. **Parser edge cases** (Lines 89, 201, 205–208, 274, 397): Unstated behavior for duplicate lines summing `> 50`, duplicate `UNKNOWN_CARD_ID` multiplicity, and HTTP status on payload-cap overflow.
4. **Future `effective_from` activation and manifest file lifecycle** (Lines 194, 196, 420): Unstated whether future `effective_from` activates immediately and whether new revisions overwrite `standard.json`/`extra.json` vs add versioned files.
5. **Undecided Tailwind/`shadcn/ui` setup, unspecified `LICENSE`, and dangling "Decision 1" reference** (Lines 11, 59–63, 223, 462, 489–491).
