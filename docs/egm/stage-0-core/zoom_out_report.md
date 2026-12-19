# Goldfish Review Report — Stage 5 (Initial Zoom Out)

**Target:** `docs/egm/stage-0-core/stage-0-core.md` (`1..517`)

## Reviewer Status

| Reviewer | Status |
| --- | --- |
| `egm-zoom-out` | completed |
| `egm-inventive-catalyst` | completed |

## Prioritized Findings (Blockers -> Major -> Nits)

### 1. Single-file format manifests contradict append-only historical rulesets, paired with orphaned historical query plumbing - Severity: Blocker
* **Reviewer Lens:** `egm-zoom-out`, `egm-inventive-catalyst`
* **Affected Scope:** Lines 30, 38, 41, 165, 193–196, 245, 249, 316–317, 411–413, 420
* **Discrepancy Description:** Append-only `format_rulesets` snapshots are designed to preserve historical legality across fresh bootstraps and Postgres migrations, yet storing one file per format (`standard.json`, `extra.json`) overwrites prior rulesets on banlist updates. Meanwhile, mutable `is_active` breaks pre-staging future `effective_from` dates, `as_of` is missing from the API despite Goals line 41, and `GET /api/v1/formats` exposes no historical `ruleset_id` discovery.
* **Rationale & Recommendation:** Store manifests as immutable dated/versioned files (e.g., `backend/data/formats/standard/<version_label>.json`). Either remove mutable `is_active` and resolve active rulesets dynamically via `WHERE format_code = :code AND effective_from <= :as_of ORDER BY effective_from DESC LIMIT 1` (`UNIQUE(format_code, effective_from)`), or drop speculative historical `?ruleset_id=`/`as_of` API plumbing until Stages 3–5 consume it.

### 2. Per-pack HTTP fetching + custom `ETag` disk cache contradicts the 1–5 request budget, snapshot atomicity, and `upstream_revision` provenance - Severity: Blocker
* **Reviewer Lens:** `egm-zoom-out`, `egm-inventive-catalyst`
* **Affected Scope:** Lines 158, 181, 278, 367, 418, 440
* **Discrepancy Description:** Fetching `packs.json` plus 50–80 individual pack JSON files from `raw.githubusercontent.com` makes 50–80+ HTTP requests on both cold and warm runs (contradicting line 278's 1–5 HTTP requests budget), risks reading a torn snapshot if upstream commits mid-sync, receives no Git commit SHA for `upstream_revision`, and requires custom per-file cache invalidation.
* **Rationale & Recommendation:** Download a single repository archive tarball (`https://github.com/buhbbl/punk-records/archive/refs/heads/main.tar.gz`) in 1 HTTP request with optional single-URL `ETag` caching, and read extracted files through Python's stdlib `tarfile` using the same directory reader as `--source-dir`.

### 3. Scalar `Card.effective_block_icon = MAX(block_icon)` breaks historical ruleset evaluation and future block reprints - Severity: Major
* **Reviewer Lens:** `egm-inventive-catalyst`
* **Affected Scope:** Lines 71, 156, 191, 223, 419
* **Discrepancy Description:** Storing only `MAX(block_icon)` on `cards` overwrites a Block 2 card's block with `5` when reprinted in Block 5. Evaluating against a 2026 ruleset (`allowed_block_icons = [2, 3, 4]`) or before `standard.json` adds Block 5 falsely flags the card as `BLOCK_ROTATED`.
* **Rationale & Recommendation:** Replace scalar `effective_block_icon: Integer` with a sorted JSON array of distinct active printing block icons (`block_icons: JSON`, e.g., `[1, 3, 5]`) and evaluate `BLOCK_ROTATED` via set intersection (`any(b in allowed for b in card.block_icons)`, preserving fail-open when empty).

### 4. `sync_runs` lifecycle states contradict single-transaction atomicity - Severity: Major
* **Reviewer Lens:** `egm-zoom-out`, `egm-inventive-catalyst`
* **Affected Scope:** Lines 158, 191, 282, 383, 419–420
* **Discrepancy Description:** `sync_runs.status` includes `'running'` and `'failed'`, while sync claims single-transaction rollback on failure. Rolling back the single transaction erases the `'failed'` audit row and makes `'running'` invisible.
* **Rationale & Recommendation:** Either commit `'running'` and post-rollback `'failed'` records in separate short audit transactions, or remove `'running'`/`'failed'` DB states and write only completed `'succeeded'` audit rows on commit (printing CLI errors to stderr).

### 5. `card_printings.is_base` column and partial unique index create unnecessary state and a soft-deprecation trap - Severity: Major
* **Reviewer Lens:** `egm-zoom-out`
* **Affected Scope:** Lines 157, 190–191, 380
* **Discrepancy Description:** Base printing selection is deterministic from immutable fields already loaded on every read (`raw_card_id`, `set_code`, `pack_id`, `source_printing_key`). Persisting `is_base` under `UNIQUE(card_id) WHERE is_base = 1` (without `AND is_active = 1`) causes unique constraint violations when soft-deprecating or swapping the base printing unless two-phase clear-then-set flushes are performed.
* **Rationale & Recommendation:** Drop `is_base` and the partial unique index and compute the default printing via one pure-Python sort helper over active printings (or scope the partial unique index to active rows and clear `is_base` before promoting a replacement).

### 6. Destructive write-time printing reconciliation erases alt-art choices first and still cannot avoid read-time clamping - Severity: Major
* **Reviewer Lens:** `egm-inventive-catalyst`
* **Affected Scope:** Lines 176, 230–235, 249, 252, 406
* **Discrepancy Description:** Trimming non-base printings first on `POST /versions` deletes explicit alt-art choices while keeping default `is_base` copies, destroys preferences if a card is cut in `v2` and restored in `v3`, and still fails when reading an older `?version_number=1` with fewer copies than `v2` (causing negative unallocated remainders).
* **Rationale & Recommendation:** Invert clamping into a pure read-time projection `resolve_display_printings` (trimming `is_base` first so explicit alt-art choices survive cuts, filling shortfalls with `is_base`), and keep `PUT /printings` strictly validated against the latest version.

### 7. Inconsistent ruleset storage: two extra relational tables for an immutable <500-row snapshot already using `JSON` - Severity: Major
* **Reviewer Lens:** `egm-zoom-out`
* **Affected Scope:** Lines 165–167, 277, 279, 381
* **Discrepancy Description:** `format_rulesets` already stores `allowed_block_icons` and `rotation_exempt_card_ids` as `JSON`, yet splits `format_card_restrictions` and `format_pair_bans` into two extra tables/ORM models even though snapshots are immutable, `<500` rows total, validated on ingest, and loaded wholesale into memory.
* **Rationale & Recommendation:** Consider folding validated `card_restrictions` and `pair_bans` into `JSON` columns on `format_rulesets`, eliminating 2 tables, 2 ORM models, and 2 join queries.

### 8. Redundant columns (`decks.current_leader_card_id`, `deck_versions.format_code`) create split-brain state - Severity: Major
* **Reviewer Lens:** `egm-zoom-out`, `egm-inventive-catalyst`
* **Affected Scope:** Lines 173–174, 247, 249–252, 382, 425
* **Discrepancy Description:** `GET /api/v1/decks` already eager-loads the latest version's cards to evaluate legality, making `decks.current_leader_card_id` unnecessary denormalization. Storing immutable `deck_versions.format_code` alongside mutable `decks.format_code` causes split-brain ambiguity after `PATCH /api/v1/decks/{id}` changes a deck's format.
* **Rationale & Recommendation:** Remove `decks.current_leader_card_id` (derive in read serializer) and `deck_versions.format_code` (keep `format_code` solely on `decks`, overridable via `?format_code=` on read).

### 9. YAGNI dual-layout adapter for deprecated `punk-records` v1 - Severity: Major
* **Reviewer Lens:** `egm-zoom-out`
* **Affected Scope:** Lines 181, 418
* **Discrepancy Description:** Supporting both v1 and v2 `punk-records` layouts in a greenfield Stage 0 codebase adds dead code paths.
* **Rationale & Recommendation:** Support only the single current upstream `buhbbl/punk-records` layout.

### 10. Overlapping printing-preference mutation paths on `POST /versions` vs `PUT /printings` - Severity: Major
* **Reviewer Lens:** `egm-zoom-out`
* **Affected Scope:** Lines 231, 252–253
* **Discrepancy Description:** `POST /decks/{id}/versions` accepts optional `printing_preferences?` while also reconciling existing rows, duplicating `PUT /decks/{id}/printings` and re-coupling cosmetic art updates with mechanical version creation.
* **Rationale & Recommendation:** Keep `POST /decks/{id}/versions` strictly mechanical (`{raw_text, notes?}`) and use `PUT /decks/{id}/printings` as the single preference update path on existing decks.

### 11. Architecture diagram mismatches implementation plan and implies phantom layers - Severity: Major
* **Reviewer Lens:** `egm-zoom-out`
* **Affected Scope:** Lines 119–122, 243, 415–426, 436
* **Discrepancy Description:** §1 diagram lists `Repositories`, `CatalogService`, and `FormatService` that do not exist in the Detailed Implementation Plan; `GET /health` couples liveness to Alembic's internal `alembic_version` table.
* **Rationale & Recommendation:** Align §1 diagram to the real modules, remove phantom service/repository labels, and keep `GET /health` to a plain DB connectivity check.

### 12. Pre-save frontend canonical export duplicates Python serialization logic - Severity: Nit
* **Reviewer Lens:** `egm-inventive-catalyst`
* **Affected Scope:** Lines 210, 246, 264, 470
* **Discrepancy Description:** Exporting before saving requires frontend canonical formatting because `POST /api/v1/decklists/parse` does not return `canonical_text`.
* **Rationale & Recommendation:** Return `canonical_text: str | null` directly from `POST /api/v1/decklists/parse`.

### 13. Speculative observability middleware, premature scoped `AGENTS.md` files, altitude drops, and undecided Tailwind major version - Severity: Nit
* **Reviewer Lens:** `egm-zoom-out`
* **Affected Scope:** Lines 203–204, 363, 375, 393–407, 436, 462, 472–479, 493–495
* **Discrepancy Description:** Custom request-ID middleware and premature `backend/AGENTS.md` / `frontend/AGENTS.md` add maintenance overhead before code exists; raw regex/dict literals drop altitude in architectural sections; line 462 leaves Tailwind v4 vs v3 undecided.
* **Rationale & Recommendation:** Defer request-ID middleware and directory `AGENTS.md` files until warranted, raise altitude in §4A, and commit to Tailwind CSS v4 + `shadcn/ui`.
