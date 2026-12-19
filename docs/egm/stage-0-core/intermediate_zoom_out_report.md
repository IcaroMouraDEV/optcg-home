# Goldfish Review Report — Stage 8 (Intermediate Zoom Out)

**Target:** `docs/egm/stage-0-core/stage-0-core.md` (`1..517`)
**Cross-Checked Reports:** `zoom_out_report.md`, `comprehension_report.md`, `critic_report.md`

## Reviewer Status

| Reviewer | Status |
| --- | --- |
| `egm-zoom-out` | completed |

## Prioritized Findings (Blockers -> Major -> Nits)

### 1. Delete redundant mutable state instead of adding dual-dialect locks, two-phase `is_base` flushes, or hybrid write+read printing reconciliation - Severity: Blocker
* **Reviewer Lens:** `egm-zoom-out`
* **Affected Scope:** Lines 157, 165, 190–191, 196, 230–235, 252–253, 380–381, 406, 418–420
* **Discrepancy Description:** Stage 7 surfaces real constraint and concurrency bugs in `card_printings.is_base`, `format_rulesets.is_active`, and `DeckPrintingPreference`, but patching them with two-phase clear-then-set flushes, dialect-branching `BEGIN IMMEDIATE` / `SELECT ... FOR UPDATE` locks, and hybrid write+read reconciliation adds avoidable machinery to defend redundant mutable state.
* **Rationale & Recommendation:** Drop `card_printings.is_base` (derive default printing deterministically in Python from immutable columns already loaded on read); drop `format_rulesets.is_active` (resolve active ruleset via `effective_from <= :now ORDER BY effective_from DESC LIMIT 1` with `UNIQUE(format_code, effective_from)`); drop write-time reconciliation and `printing_preferences?` from `POST /versions` (keep `POST /versions` strictly mechanical, validate `PUT /printings` strictly with `422`, and project display allocations purely on read); and handle concurrent `POST /versions` collisions by catching `IntegrityError` on `UNIQUE(deck_id, version_number)` -> `409 Conflict`.

### 2. Switch `sync-cards` to a single archive tarball fetch rather than adding per-pack concurrency/retry machinery - Severity: Blocker
* **Reviewer Lens:** `egm-zoom-out`
* **Affected Scope:** Lines 158, 181, 277–278, 367, 418, 440
* **Discrepancy Description:** Per-pack HTTP fetching against `raw.githubusercontent.com` violates the 1–5 HTTP request budget, risks torn reads mid-commit, lacks Git commit provenance, and requires custom per-file cache invalidation. Adding concurrency and retry logic salvages the wrong transport.
* **Rationale & Recommendation:** Fetch the single GitHub archive tarball (`main.tar.gz`) in 1 HTTP request (optional single-URL `ETag`) and read extracted files with stdlib `tarfile` sharing the `--source-dir` reader.

### 3. Cut speculative historical ruleset query APIs (`?as_of=`, `?ruleset_id=`, historical `/formats` discovery) from Stage 0 while keeping append-only manifest persistence - Severity: Blocker
* **Reviewer Lens:** `egm-zoom-out`
* **Affected Scope:** Lines 38, 41, 165, 193–196, 245, 249, 316–317, 411–413, 420, 425
* **Discrepancy Description:** Zero Stage 0 CUJs or UI screens inspect historical rulesets; building out `?as_of=`, `?ruleset_id=`, historical `/formats` discovery, and cross-parameter `422` matrices now is YAGNI.
* **Rationale & Recommendation:** Keep immutable dated manifest files (`backend/data/formats/<format_code>/<version_label>.json`) loaded into append-only `format_rulesets` rows (`UNIQUE(format_code, effective_from)`), but remove `?ruleset_id=`/`?as_of=` query plumbing from Stage 0 API (retaining only `?format_code=` on `GET /decks/{id}` for CUJ 3).

### 4. Trim schema from 12 tables to 10 and remove redundant columns - Severity: Major
* **Reviewer Lens:** `egm-zoom-out`
* **Affected Scope:** Lines 155–158, 165–167, 173–174, 277, 279, 377–387, 425
* **Discrepancy Description:** `format_card_restrictions` and `format_pair_bans` split an immutable `<500`-row JSON-based ruleset snapshot into two extra tables; `decks.current_leader_card_id`, `deck_versions.format_code`, and `sets.source_pack_id` duplicate data already loaded on read; `sync_runs` `'running'`/`'failed'` states clash with single-transaction rollback; and scalar `effective_block_icon` breaks future-block reprints.
* **Rationale & Recommendation:** Fold `card_restrictions` and `pair_bans` into validated `JSON` columns on `format_rulesets` (12 -> 10 tables); drop `decks.current_leader_card_id`, `deck_versions.format_code`, and `sets.source_pack_id`; write completed atomic `sync_runs` rows only; and replace scalar `cards.effective_block_icon` with `cards.block_icons: JSON`.

### 5. Remove YAGNI `punk-records` v1 adapter, align §1 diagram, decouple `/health` from Alembic, and keep frontend/CI proportional - Severity: Major
* **Reviewer Lens:** `egm-zoom-out`
* **Affected Scope:** Lines 119–122, 181, 243, 246–247, 264, 418, 422–426, 444–446, 470, 478–479, 506
* **Discrepancy Description:** Dual v1/v2 adapter adds dead code; §1 diagram lists nonexistent `Repositories`/`CatalogService`/`FormatService`; `/health` couples liveness to `alembic_version`; `/parse` omits `canonical_text`; `PrintingAllocator` enforces `sum == total` instead of backend's `sum <= total`; and `/` save lifecycle is ambiguous.
* **Rationale & Recommendation:** Support only current upstream `punk-records` layout; align §1 diagram to actual modules; keep `/health` to `SELECT 1`; return `canonical_text` from `/parse`; clarify `/` is create-only (`POST /decks`) in Stage 0 with `limit`/`offset` pagination on `GET /decks`; keep `Risks & Mitigations` proportional; and validate production manifests by schema+regex while validating fixture manifests against golden DB fixtures.

### 6. Drop speculative request-ID middleware, premature scoped `AGENTS.md` files, altitude drops, and rename `printing_reconciler.py` - Severity: Nit
* **Reviewer Lens:** `egm-zoom-out`
* **Affected Scope:** Lines 203–204, 375, 403–407, 436, 462, 493–495
* **Discrepancy Description:** Custom request-ID middleware and premature `backend/AGENTS.md`/`frontend/AGENTS.md` add boilerplate before code exists; raw regex/dict literals drop architectural altitude; and `printing_reconciler.py` becomes a small read-only projection module (`printings.py`) once write-time mutation is removed.
* **Rationale & Recommendation:** Defer request-ID middleware and scoped `AGENTS.md` files, raise altitude in §4A and Item 4, commit to Tailwind CSS v4 + used `shadcn/ui` primitives only, and rename `printing_reconciler.py` to `printings.py`.
