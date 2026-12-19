# Goldfish Review Report — Stage 9 (Implementation Readiness Test)

**Target:** `docs/egm/stage-0-core/stage-0-core.md` (`DetailedRange: 355..517`)

## Reviewer Status

| Reviewer | Status |
| --- | --- |
| `egm-implementation-readiness` | completed |
| `egm-codebase-details` | completed |
| `egm-style` | completed |

## Prioritized Findings (Blockers -> Major -> Nits)

### 1. Broken `PUNK_RECORDS_BASE_URL` Path, Request-Budget Contradiction & Missing Upstream JSON Field Map - Severity: Blocker
* **Reviewer Lens:** `egm-codebase-details`, `egm-implementation-readiness`
* **Affected Scope:** Lines 367, 418, 444 (cf. lines 181, 278)
* **Discrepancy Description:** `PUNK_RECORDS_BASE_URL=https://raw.githubusercontent.com/buhbbl/punk-records/main/english/data` resolves `data/{pack_id}.json` to `.../english/data/data/{pack_id}.json` (404), and `buhbbl/punk-records` actually serves English files directly under `english/` (`packs.json`, `cards/{pack_id}.json`, `manifest.json`). Per-pack HTTP fetching (~70 requests) also contradicts line 278's 1–5 request budget, and the plan omits exact upstream JSON field mappings (`img_full_url`, `effect`, `trigger`, `block_number`, `id`, `pack_id`, `title_parts.label`) and canonical `cards` column selection across multiple printings.
* **Rationale & Recommendation:** Switch default network sync to the single GitHub archive tarball (or correct exact URLs/paths + update request budget), document the full upstream-to-DB field map, and specify how canonical `cards` attributes are selected from the base printing.

### 2. Unspecified API Request/Response DTOs, HTTP Status Codes, and Error Envelopes - Severity: Blocker
* **Reviewer Lens:** `egm-implementation-readiness`
* **Affected Scope:** Lines 430–436, 468–470 (cf. lines 41, 173, 241–264)
* **Discrepancy Description:** Item 14 summarizes DTOs in one sentence without field names, types, status codes (`201`/`204`/`404`/`409`/`422`/`503`), `422` error envelope shape, `/parse` payload when `parse_errors` or `catalog_empty` is true, `canonical_text` pre-save export field, `decks.name` required vs optional contradiction (line 173 vs 260/479), or `POST /versions` `printing_preferences` semantics.
* **Rationale & Recommendation:** Add explicit request/response schemas, HTTP status codes, and error envelopes for every endpoint, resolve `decks.name` fallback/requirement, and add `canonical_text` to `/parse`.

### 3. Underspecified Initial Format Manifests & Broken Offline CI Manifest Integrity Check - Severity: Blocker
* **Reviewer Lens:** `egm-implementation-readiness`, `egm-codebase-details`, `egm-style`
* **Affected Scope:** Lines 411–413, 444–446, 506 (cf. lines 193–196)
* **Discrepancy Description:** Item 11 leaves initial `standard` and `extra` manifest contents unspecified (Zero-Decision violation), uses time-relative wording ("current official"), and Verification Plan line 506 asserts every `card_id` in production `backend/data/formats/*.json` validates against the minimal offline test fixture catalog (which will fail in CI).
* **Rationale & Recommendation:** Pin exact initial manifest JSON contents (in versioned files under `backend/data/formats/`), and separate offline pytest validation of production manifests (schema + canonical `card_id` regex) from DB FK validation of fixture manifests against golden card fixtures.

### 4. SQLAlchemy `CheckConstraint` Crash, Non-Portable Partial Unique Indexes, Flush Ordering, and SQLite Threading/Migration Pitfalls - Severity: Blocker
* **Reviewer Lens:** `egm-codebase-details`, `egm-implementation-readiness`
* **Affected Scope:** Lines 373–387, 419–420, 425, 456, 486
* **Discrepancy Description:**
  * `MetaData(naming_convention={"ck": "ck_%(table_name)s_%(constraint_name)s"})` raises `KeyError: 'constraint_name'` on unnamed `CheckConstraint`s (lines 381–382).
  * Partial unique indexes `where is_base = 1` / `where is_active = 1` fail on PostgreSQL (`boolean = integer`); require dialect kwargs (`sqlite_where` / `postgresql_where` with `column.is_(True)`).
  * SQLAlchemy flushes `INSERT` before `UPDATE`, causing `IntegrityError` on `is_base` swaps, `format_rulesets.is_active` swaps, and `replace_printing_preferences` unless old rows are flushed/deleted first (or `is_base`/`is_active` columns are eliminated).
  * SQLite engine omits `connect_args={"check_same_thread": False}` (crashes FastAPI threadpool routes), omits parent directory creation for `sqlite:///./data/optcg_home.db`, omits `UTCDateTime` `TypeDecorator`, and `alembic/env.py` omits importing `app.db.models` and enabling `PRAGMA foreign_keys=ON`.
* **Rationale & Recommendation:** Name every `CheckConstraint`, fix dialect-portable partial index predicates (or eliminate `is_base`/`is_active`), specify explicit `flush()` ordering, add `check_same_thread=False` + parent dir creation + `UTCDateTime`, and register models + FK pragma in `alembic/env.py`.

### 5. `FORMAT_RULESET_MISSING` Contract Contradiction, `formats` Seeding Timing, and Validator Edge Cases - Severity: Blocker
* **Reviewer Lens:** `egm-implementation-readiness`
* **Affected Scope:** Lines 381, 391–393, 399–401, 422–425 (cf. lines 164, 212–228)
* **Discrepancy Description:** §4B line 221 raises `FORMAT_RULESET_MISSING` while items 7/9 return it as a `ViolationCode`; `formats` table seeding timing (migration `0001` vs `sync-formats`) risks FK `IntegrityError` on `POST /decks` before `sync-formats`; and violation granularity (per-card vs grouped), `details` dict keys, sort order, inactive-card handling, and Leader rotation scope are unspecified.
* **Rationale & Recommendation:** Unify `FORMAT_RULESET_MISSING` contract across domain and HTTP layers, seed `formats` in migration `0001` (or validate in service layer), and pin violation granularity, `details` schemas, and deterministic ordering.

### 6. Undecided Frontend Tailwind/`shadcn/ui` Toolchain, Missing `shadcn/ui` Files, ESLint `<img>` Rule, and Unspecified `LICENSE` - Severity: Blocker
* **Reviewer Lens:** `egm-codebase-details`, `egm-implementation-readiness`, `egm-style`
* **Affected Scope:** Lines 460–466, 472–475, 487, 489–491
* **Discrepancy Description:** Line 462 hedges `Tailwind CSS v4 (or v3 + shadcn/ui setup)` (Zero-Decision violation); items 19–22 omit `components.json`, `src/lib/utils.ts`, and `src/components/ui/*`; `eslint.config.mjs` does not disable `@next/next/no-img-element` for plain `<img>`; offline font loading (`next/font/google` fails offline) is unspecified; and item 24 omits the exact license type for `LICENSE`.
* **Rationale & Recommendation:** Pin Next.js 15 + React 19 + Tailwind CSS v4 + `shadcn/ui` with exact config/UI files, disable `@next/next/no-img-element` in ESLint, use local/npm fonts (`geist`) or CSS stacks, and specify the exact `LICENSE` (e.g., MIT).

### 7. Missing Incremental Phasing & Checkpoints + Incomplete Target Scope / `.gitignore` Allowlist - Severity: Major
* **Reviewer Lens:** `egm-implementation-readiness`, `egm-codebase-details`
* **Affected Scope:** Lines 355–514
* **Discrepancy Description:** Flat 26-item file list lacks incremental phases and per-phase build/test checkpoints mandated by `implementation-readiness-standard.md`; `.gitignore` is missing `backend/data/cache/`; hand-authored fixtures use globs (`data/*.json`, `formats/`); and required files (`uv.lock`, `package-lock.json`, `alembic/script.py.mako`, `__init__.py` files) plus `pyproject.toml` `[build-system]` (`hatchling` + `packages = ["app"]`) are omitted.
* **Rationale & Recommendation:** Organize work into 6 incremental buildable phases with per-phase verification commands, add `.gitignore` (Modify) for `backend/data/cache/`, list every exact fixture/package file path, and add `[build-system]` in `pyproject.toml`.

### 8. Parser Cap Error Codes, Coverage Command Mismatch, CI Reproducibility, and Smoke-Test Contradiction - Severity: Major
* **Reviewer Lens:** `egm-implementation-readiness`, `egm-codebase-details`, `egm-style`
* **Affected Scope:** Lines 393, 397, 406, 426, 470, 478–479, 483–488, 505, 510
* **Discrepancy Description:** Missing `ViolationCode` for payload-cap overflow; `GET /health` querying `alembic_version` crashes with `500` on unmigrated DB; frontend parse trigger, post-save lifecycle, and stale local `printing_preferences` reset on textarea edits are unstated; CI omits `working-directory`, `uv sync --frozen`, `npm ci`, and `--cov-branch` / `--cov-fail-under`; line 510 contradicts itself with "51-line OPTCGSim list" containing a 4-copy card.
* **Rationale & Recommendation:** Add `INPUT_TOO_LARGE`/`LINE_LIMIT_EXCEEDED`, catch missing `alembic_version` (`503`) or keep `/health` to `SELECT 1`, specify frontend parse/save/reset state transitions, add `--cov-branch` + `--cov-fail-under=85` + pinned CI commands, and fix line 510 to "51-card".

### 9. Nits: CLI Defaults, Diff Edge Cases, Test Isolation, and Style Tightening - Severity: Nit
* **Reviewer Lens:** `egm-implementation-readiness`, `egm-codebase-details`, `egm-style`
* **Affected Scope:** Lines 363, 371, 387, 397, 418, 425, 432, 440, 446, 451, 455, 470, 476, 486–499, 509, 513
* **Discrepancy Description:** Unspecified `diff` edge cases (`from == to`, `from > to`, `404`), `SettingsConfigDict` + `cache_clear()` in `conftest.py`, CWD-independent `formats_dir` default, `409 Conflict` on concurrent version inserts, Promo `set_code` predicate, frontend `PrintingAllocator` unit test deferral note, and minor style nits (unit consistency `65,536 bytes`, concrete CLI exit codes `0`/`1`, `ROADMAP.md` Portuguese note).
* **Rationale & Recommendation:** Specify each minor contract detail cleanly during resolution before implementation.
