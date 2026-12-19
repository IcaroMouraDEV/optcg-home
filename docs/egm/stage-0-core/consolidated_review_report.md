# Consolidated Goldfish Review Report — Stage 0 Core (`optcg-home`)

**Target Document:** [stage-0-core.md](./stage-0-core.md) (`FeatureRange: 1..354`, `DetailedRange: 355..517`)
**Date:** 2026-12-14
**Execution Mode:** Uninterrupted Full Flow (Stages 5, 6, 7, 8, and 9)

---

## Reviewer Status Summary

| Stage | Reviewer | Scope | Status | Stage Report |
| --- | --- | --- | --- | --- |
| Stage 5 (Initial Zoom Out) | `egm-zoom-out` | `1..517` | completed | [zoom_out_report.md](./zoom_out_report.md) |
| Stage 5 (Initial Zoom Out) | `egm-inventive-catalyst` | `1..517` | completed | [zoom_out_report.md](./zoom_out_report.md) |
| Stage 6 (Comprehension Test) | `egm-comprehension` | `1..517` (isolated, no context) | completed | [comprehension_report.md](./comprehension_report.md) |
| Stage 7 (Critic Review) | `egm-design` | `1..354` | completed | [critic_report.md](./critic_report.md) |
| Stage 7 (Critic Review) | `egm-structural` | `1..354` | completed | [critic_report.md](./critic_report.md) |
| Stage 7 (Critic Review) | `egm-style` | `1..354` | completed | [critic_report.md](./critic_report.md) |
| Stage 8 (Intermediate Zoom Out) | `egm-zoom-out` | `1..517` (cross-stage) | completed | [intermediate_zoom_out_report.md](./intermediate_zoom_out_report.md) |
| Stage 9 (Implementation Readiness) | `egm-implementation-readiness` | `355..517` | completed | [implementation_readiness_report.md](./implementation_readiness_report.md) |
| Stage 9 (Implementation Readiness) | `egm-codebase-details` | `355..517` | completed | [implementation_readiness_report.md](./implementation_readiness_report.md) |
| Stage 9 (Implementation Readiness) | `egm-style` | `355..517` | completed | [implementation_readiness_report.md](./implementation_readiness_report.md) |

**Verdict:** **NOT READY FOR IMPLEMENTATION** until all **🔴 Blocker** action items below are resolved in [stage-0-core.md](./stage-0-core.md) via `egm-resolve`.

---

## Consolidated Action Items (Deduplicated & Prioritized)

### 🔴 Blockers (Must Resolve Before Implementation)

#### `A-01` Fix `punk-records` Transport, URL Bug, Field Map & Archive Sync
* **Affected Scope:** Lines 71, 158, 181–191, 277–278, 367, 418, 440, 444
* **Problem:** `PUNK_RECORDS_BASE_URL=https://raw.githubusercontent.com/buhbbl/punk-records/main/english/data` produces 404 paths (`.../english/data/data/{pack_id}.json`; actual English files sit under `english/`). Per-pack HTTP fetching issues ~70 requests (contradicting the 1–5 HTTP requests budget), risks torn reads mid-commit, yields no Git commit SHA for `upstream_revision`, and adds dead v1 adapter + custom per-file disk cache complexity. Upstream JSON field names (`id`, `pack_id`, `img_full_url`, `effect`, `trigger`, `block_number`, `types`, `attributes`, `colors`, `rarity`, `title_parts.label`) and canonical `cards` column selection across multiple printings are also omitted.
* **Actionable Fix:** Fetch the single GitHub archive tarball (`https://github.com/buhbbl/punk-records/archive/refs/heads/main.tar.gz`) in 1 HTTP request (optional single-URL `ETag` + `--source-dir` local fallback sharing the same reader via stdlib `tarfile`), support only the current upstream layout (drop v1 adapter and per-file disk cache), document the exact upstream-to-DB JSON field map and base-printing canonical attribute selection, and record commit/ETag provenance cleanly in `sync_runs`.

#### `A-02` Eliminate Mutable State Traps (`is_base`, `is_active`, Write-Time Printing Mutation) & Fix SQLAlchemy/SQLite Crashers
* **Affected Scope:** Lines 149, 157, 165, 190–191, 196, 230–235, 249, 252–253, 373–387, 406, 418–420, 425, 456, 486
* **Problem:**
  1. `MetaData(naming_convention={"ck": "ck_%(table_name)s_%(constraint_name)s"})` crashes at import time (`KeyError: 'constraint_name'`) on unnamed `CheckConstraint`s.
  2. Partial unique indexes `WHERE is_base = 1` / `WHERE is_active = 1` fail on PostgreSQL (`boolean = integer`) and trigger `IntegrityError` during soft-deprecation, base-printing reassignment, and SQLAlchemy's insert-before-update flush ordering.
  3. SQLite engine omits `connect_args={"check_same_thread": False}` (crashes FastAPI sync threadpools), omits automatic parent directory creation for `sqlite:///./data/optcg_home.db`, returns naive datetimes from `DateTime(timezone=True)` (`TypeError` on UTC comparison), and `alembic/env.py` omits importing `app.db.models` and enabling `PRAGMA foreign_keys=ON`.
  4. `PUT /printings` contradicts itself (§4C clamps vs §5 rejects `422`), write-time reconciliation erases alt-art choices first and breaks older `?version_number=N` reads, and `POST /versions` `printing_preferences?` overlaps `PUT /printings`.
* **Actionable Fix:**
  * Drop `card_printings.is_base` (and its partial unique index); derive default printing deterministically in Python (`printings.py`) from immutable fields already loaded on read.
  * Drop `format_rulesets.is_active` (and its partial unique index); resolve the active ruleset dynamically via `WHERE format_code = :code AND effective_from <= :now ORDER BY effective_from DESC LIMIT 1` with `UNIQUE(format_code, effective_from)` (eliminating both flush races and future-dated premature activation).
  * Move printing clamping strictly to pure read-time projection (`resolve_display_printings`, preserving explicit alt-art choices first and merging unallocated remainders into the default printing without duplicate `printing_id`s); keep `POST /versions` strictly mechanical (`{raw_text, notes?}`, returning `409 Conflict` on concurrent version collision); and keep `PUT /printings` strictly validated (`422` on duplicate `printing_id`, `quantity <= 0`, unknown/inactive `printing_id`, absent `card_id`, or `SUM > latest_version.quantity`, flushing `DELETE` before `INSERT`).
  * Name every `CheckConstraint` explicitly; add `connect_args={"check_same_thread": False}` + `StaticPool` for `:memory:` tests + automatic SQLite parent dir creation + `UTCDateTime(TypeDecorator)`; and register `app.db.models` + `PRAGMA foreign_keys=ON` in `alembic/env.py`.

#### `A-03` Fix Format Manifest Versioning, Pin Initial Manifest Values, Align Historical API Scope, and Fix Offline CI Integrity Test
* **Affected Scope:** Lines 30, 38, 41, 164–167, 193–196, 245, 249, 316–317, 411–413, 420, 444–446, 506
* **Problem:**
  1. Single-file `standard.json` / `extra.json` overwrites history on future banlist updates, breaking fresh-DB replay of append-only `format_rulesets`.
  2. Initial manifest values (block window, exemptions, bans, restrictions, pair bans, `effective_from`, `version_label`) are unspecified (Zero-Decision violation), and time-relative wording ("current official") drifts.
  3. Line 506's offline pytest check asserts every `card_id` in production `backend/data/formats/*.json` validates against the minimal fixture catalog—which fails in offline CI.
  4. Goals line 41 claims `?ruleset_id` / `?as_of` evaluation that §5 omits or leaves undiscoverable (and no Stage 0 CUJ consumes historical rulesets).
* **Actionable Fix:** Store immutable dated manifest files (`backend/data/formats/standard/<version_label>.json`, `extra/<version_label>.json`) and pin exact initial JSON contents in the spec. Seed `formats` (`standard`, `extra`) in migration `0001` (or validate cleanly before FK insert). Cut speculative `?ruleset_id=`/`?as_of=` query params from Stage 0 API (retain `?format_code=` only for CUJ 3; Stage 3 passes `as_of` to the same DB query later). Split offline CI validation cleanly: validate production manifests by schema + canonical `card_id` regex, and validate fixture manifests (`backend/tests/fixtures/formats/*.json`) against golden card fixtures in DB.

#### `A-04` Define Exact REST API DTOs, HTTP Status Codes, Error Envelopes & `FORMAT_RULESET_MISSING` Contract
* **Affected Scope:** Lines 173, 221, 241–264, 391–393, 401, 422–425, 430–436, 468–470, 478–479
* **Problem:** Item 14 omits concrete request/response schemas, HTTP status codes (`201`/`204`/`404`/`409`/`422`/`503`), `422` error envelope shape, `/parse` behavior when `parse_errors` or `catalog_empty` is true, and `canonical_text` pre-save export field. §4B line 221 raises `FORMAT_RULESET_MISSING` while items 7/9 return it as a `ViolationCode`. `decks.name` is non-null in §2 but called "optional" in §6/Item 22. Violation granularity (per-card vs grouped), `details` keys, and sort order are undefined.
* **Actionable Fix:** Specify exact JSON DTOs, HTTP status codes, and error envelopes for all endpoints; add `canonical_text: str | null` to `POST /api/v1/decklists/parse`; unify `FORMAT_RULESET_MISSING` as a Tier 3 `ViolationCode` (`is_legal = false`, `200` on parse/read/save) vs `422` on unknown `format_code`; define `decks.name` default fallback (e.g., `"Untitled Deck"` or Leader name) when blank/omitted; specify exact `ValidationViolation` granularity (one violation per offending card/pair), `details` keys, and deterministic sort order; and add `limit`/`offset` pagination to `GET /api/v1/decks`.

#### `A-05` Add Mandatory `## Risks & Mitigations` Section (`feature-spec-standard.md`)
* **Affected Scope:** Lines 1–354 (insert after `## Non-Functional Requirements`, line 284)
* **Problem:** `feature-spec-standard.md` mandates an explicit `Risks & Mitigations` / `Risks & Limits` section covering failure modes, security boundaries, and scalability ceilings. Lines 1–354 omit it entirely.
* **Actionable Fix:** Add H2 `## Risks & Mitigations` covering: `buhbbl/punk-records` upstream outage/drift (mitigated by atomic rollback + `--source-dir`), unauthenticated Stage 0 write APIs (bind `127.0.0.1` only until auth), SQLite write-lock contention during sync (`busy_timeout=5000` + WAL), external Bandai image URL breakage/hotlinking (structured fallback tile + `referrerPolicy="no-referrer"`), CR 5-1-2-4 rules-text heuristic fragility (logged matches in `sync_runs`), fail-open `NULL` `block_icons` misclassification (non-Promo warning in `sync_runs`), and `GET /decks` pagination ceiling.

#### `A-06` Resolve Frontend Toolchain, `shadcn/ui` Files, ESLint `<img>` Rule, Offline Fonts & Repository `LICENSE`
* **Affected Scope:** Lines 460–466, 472–479, 487, 489–491
* **Problem:** Line 462 leaves Tailwind v4 vs v3 undecided; `shadcn/ui` files (`components.json`, `src/lib/utils.ts`, exact `src/components/ui/*.tsx`) and pinned Next.js/React/Tailwind major versions are omitted; `eslint.config.mjs` fails to disable `@next/next/no-img-element` for plain `<img>`; `next/font/google` breaks offline builds; and `LICENSE` omits the license type.
* **Actionable Fix:** Pin Next.js 15 + React 19 + Tailwind CSS v4 (`@tailwindcss/postcss`) + `shadcn/ui` (listing exact config and minimal UI primitive files used by `/`), disable `@next/next/no-img-element` in `eslint.config.mjs`, use local npm fonts (`geist`) or CSS stacks (never network-fetched Google Fonts at build time), clarify Stage 0 `/` is create-only (`POST /decks`) with `PrintingAllocator` matching `sum <= card_qty` and resetting/clamping stale local preferences on textarea edits, and specify the exact `LICENSE` type (e.g., MIT, Copyright Icaro Joel Moura).

---

### 🟡 Majors (Should Resolve Before Implementation)

#### `A-07` Simplify Schema from 12 Tables to 10 & Replace Scalar `effective_block_icon` with `block_icons: JSON`
* **Affected Scope:** Lines 71, 155–158, 165–167, 173–174, 191, 223, 247, 250–252, 377–387, 419–420, 425
* **Problem:**
  * Scalar `cards.effective_block_icon = MAX(block_icon)` breaks historical rulesets and pre-manifest Block 5 reprints (`5 not in [2,3,4]` falsely flags legal Block 2 cards as `BLOCK_ROTATED`).
  * `format_card_restrictions` and `format_pair_bans` add 2 tables/ORM models/joins for an immutable `<500`-row JSON-based ruleset snapshot.
  * `decks.current_leader_card_id`, `deck_versions.format_code`, and `sets.source_pack_id` create redundant/split-brain state (including multi-pack Promo collisions on `sets.code = "P"`).
  * `sync_runs` `'running'`/`'failed'` states contradict single-transaction rollback.
* **Actionable Fix:** Replace `cards.effective_block_icon` with `cards.block_icons: JSON` (sorted distinct active printing blocks; evaluate `BLOCK_ROTATED` via set intersection, fail-open when empty); fold validated `card_restrictions` and `pair_bans` into `JSON` columns on `format_rulesets` (12 -> 10 tables); drop `decks.current_leader_card_id`, `deck_versions.format_code`, and `sets.source_pack_id` (pick `sets.name` deterministically); and record completed atomic `sync_runs` rows only (printing CLI errors to stderr with exit code `1`).

#### `A-08` Partition Detailed Implementation Plan into Incremental Phases & Complete Target File Allowlist
* **Affected Scope:** Lines 119–122, 243, 355–514
* **Problem:** Flat 26-item file list lacks incremental phases and per-phase build/test checkpoints mandated by `implementation-readiness-standard.md`. Target Files omits `.gitignore` (to ignore local cache/data if needed), `backend/pyproject.toml` `[build-system]` (`hatchling` + `packages = ["app"]`), lockfiles (`uv.lock`, `package-lock.json`), `alembic/script.py.mako`, `__init__.py` files, and uses globs (`data/*.json`, `formats/`) on hand-authored fixtures. §1 diagram lists nonexistent `Repositories`/`CatalogService`/`FormatService`, and `/health` couples liveness to `alembic_version` (crashing `500` on unmigrated DB).
* **Actionable Fix:** Group implementation into 6 buildable/testable phases with per-phase verification commands; list every exact file path (no globs on hand-authored fixtures); add `[build-system]` in `pyproject.toml`; align §1 diagram to real modules (`API Routers` + `CLI` -> `DeckService` / `Ingest` -> `Pure Domain` + SQLAlchemy `Session`); and simplify `GET /health` to a plain `SELECT 1` DB check (folding `/api/v1/status` queries cleanly into `api/health.py`).

#### `A-09` Close Parser, Validator & Inactive-Card Edge Cases
* **Affected Scope:** Lines 39, 184, 201–228, 393, 397, 401, 419, 425
* **Problem:**
  * Merging duplicate lines (`30xOP01-016` twice = `60`) passes per-line `<= 50`, saves, exports `60xOP01-016`, and fails re-parse—breaking round-trip.
  * Missing `.strip()` per line before regex matching; missing `ViolationCode` for `65,536`-byte / `500`-line payload caps; missing `EMPTY_DECKLIST` suppression rule when all lines had syntax errors; unstated suffix-splitting rule (`etc.` on line 184); unstated Leader scope on `BLOCK_ROTATED`/`CARD_BANNED`/`CARD_RESTRICTED`; unstated soft-deprecated (`is_active = False`) card/printing behavior on parse vs read.
* **Actionable Fix:** Apply `<= 50` cap to merged per-`card_id` sums; `.strip()` each line before matching; add `INPUT_TOO_LARGE` / `LINE_LIMIT_EXCEEDED` codes; suppress `EMPTY_DECKLIST` when syntax/quantity errors exist; specify splitting on `_` to strip printing suffixes; confirm `BLOCK_ROTATED`/`CARD_BANNED`/`CARD_RESTRICTED` evaluate Leaders + main deck; reject soft-deprecated `card_id`/`printing_id` on new parses/writes while rendering saved historical decks safely (falling back to most recent inactive printing or card-only tile if all printings are inactive).

#### `A-10` Fix Document Structure, Standards Compliance, Domain Definitions & CI/Verification Accuracy
* **Affected Scope:** Lines 11–77, 180–353, 462, 483–513
* **Problem:**
  * `### Additional Resources` (line 339) and `### Future Improvements` (line 347) are H3 children under `## Alternatives Considered`.
  * All 8 alternatives use `Rejected by author:` without linked issue/PR (`feature-spec-standard.md` Alternatives Rule), and Alternative G bundles 3 unrelated decisions.
  * Broken internal reference `resolved Decision 1` (line 223); factual typos `"51-line"` (lines 76, 510 -> `"51-card"`) and `unoptimized` on HTML `<img>` (line 272); uncalibrated present-tense storage/latency claims (lines 277–279); missing `--cov-branch`, `--cov-fail-under=85`, `working-directory`, `uv sync --frozen`, and `npm ci` in CI/Verification Plan; undefined OPTCG terms (`buhbbl/punk-records`, `block_icon`/`PRB`, `CR 5-1-2-4`, `OPTCGSim`/`Egman`, `DON!!`, 6 official colors, "mechanical", `(Segmentation)`).
* **Actionable Fix:** Promote lines 339 & 347 to H2; strip `Rejected by author:` prefixes and split Alternative G; fix `Decision 1` reference, `"51-card"`, `<img>` phrasing, and qualify estimates/targets; add a concise inline Glossary/Terminology note (or define terms on first use); align CI/Verification commands with `--cov-branch` (or line-only) + `uv sync --frozen` + `npm ci` + `working-directory`; and standardize terminology (`dynamic legality`, `git-tracked`).

---

### 🟢 Nits (Optional Polish During Resolution)

#### `A-11` Trim Speculative Boilerplate & Polish Minor Implementation Details
* **Affected Scope:** Lines 18–95, 180–265, 363, 371, 403–407, 425, 436, 440, 478, 493–499, 509, 513
* **Actionable Fix:**
  * Defer custom request-ID logging middleware and premature `backend/AGENTS.md` / `frontend/AGENTS.md` files until code complexity warrants them.
  * Rename `printing_reconciler.py` -> `printings.py` (reflecting read-only projection); raise altitude in §4A and Item 4 (avoid raw regex/dict literals in prose).
  * Specify `diff` edge cases (`from == to` -> empty diff `200`, `from > to` -> reverse diff or `422`, missing version -> `404`), `SettingsConfigDict(env_file=".env", extra="ignore")` + `get_settings.cache_clear()` in `conftest.py`, CWD-independent `formats_dir` default, concrete CLI exit codes (`0`/`1`), Promo `set_code` mapping predicate, frontend unit-test deferral note, and `ROADMAP.md` Portuguese-prose preservation note.
  * Standardize Markdown list markers (`*` vs `-`), heading/list blank lines (MD022/MD032), bold-colon style, and trim filler adjectives/pleonasms/long semicolon-chained sentences.

---

## Traceability Matrix

| Action Item | Priority | Raw Stage Findings Mapped |
| --- | --- | --- |
| `A-01` | 🔴 Blocker | Stage 5 (`#2`, `#9`), Stage 6 (`Major #1`), Stage 7 (`#3`), Stage 8 (`#2`, `#5`), Stage 9 (`#1`) |
| `A-02` | 🔴 Blocker | Stage 5 (`#5`, `#6`, `#10`), Stage 6 (`Major #3`, `Major #4`), Stage 7 (`#2`, `#4`, `#5`, `Nit #11`), Stage 8 (`#1`), Stage 9 (`#4`) |
| `A-03` | 🔴 Blocker | Stage 5 (`#1`), Stage 6 (`Major #5`, `Major #7`, `Nit #4`), Stage 7 (`#6`), Stage 8 (`#3`, `#7`), Stage 9 (`#3`, `#5`) |
| `A-04` | 🔴 Blocker | Stage 5 (`#12`), Stage 6 (`Major #2`, `Major #6`), Stage 7 (`#7`, `Nit #11`), Stage 8 (`#7`, `#8`), Stage 9 (`#2`, `#5`) |
| `A-05` | 🔴 Blocker | Stage 7 (`#1`), Stage 8 (`#7`) |
| `A-06` | 🔴 Blocker | Stage 5 (`#13`), Stage 6 (`Nit #5`), Stage 8 (`#8`, `#10`), Stage 9 (`#6`, `#8`) |
| `A-07` | 🟡 Major | Stage 5 (`#3`, `#4`, `#7`, `#8`), Stage 6 (`Major #5`, `Nit #1`), Stage 7 (`#6`, `#8`), Stage 8 (`#4`) |
| `A-08` | 🟡 Major | Stage 5 (`#11`), Stage 6 (`Nit #2`), Stage 8 (`#6`), Stage 9 (`#7`, `#8`) |
| `A-09` | 🟡 Major | Stage 6 (`Major #3`, `Nit #3`), Stage 7 (`#7`), Stage 9 (`#5`, `#8`) |
| `A-10` | 🟡 Major | Stage 6 (`Major #8`, `Nit #5`), Stage 7 (`#9`, `#10`, `Nit #12`), Stage 9 (`#3`, `#8`) |
| `A-11` | 🟢 Nit | Stage 5 (`#13`), Stage 7 (`#11`), Stage 8 (`#9`, `#10`, `#11`), Stage 9 (`#9`) |
