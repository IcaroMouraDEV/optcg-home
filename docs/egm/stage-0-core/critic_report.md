# Goldfish Review Report — Stage 7 (Critic Review)

**Target:** `docs/egm/stage-0-core/stage-0-core.md` (`FeatureRange: 1..354`)

## Reviewer Status

| Reviewer | Status |
| --- | --- |
| `egm-design` | completed |
| `egm-structural` | completed |
| `egm-style` | completed |

## Prioritized Findings (Blockers -> Major -> Nits)

### 1. Missing Mandatory `Risks & Mitigations` / `Risks & Limits` Section - Severity: Blocker
* **Reviewer Lens:** `egm-structural`, `egm-design`
* **Affected Scope:** Lines 1–354 (around `## Non-Functional Requirements`, lines 269–286)
* **Discrepancy Description:** `feature-spec-standard.md` mandates an explicit `Risks & Mitigations` / `Risks & Limits` section covering failure modes, security boundaries, and scalability ceilings. Lines 1–354 omit it entirely, leaving unaddressed: upstream `buhbbl/punk-records` outage/drift, unauthenticated write API local-binding guardrail (`127.0.0.1`), unbounded `GET /api/v1/decks` pagination, SQLite single-writer lock contention during `sync-cards`, Bandai hotlink breakage, and fragile CR 5-1-2-4 substring heuristic.
* **Rationale & Recommendation:** Add a dedicated H2 `## Risks & Mitigations` section after `## Non-Functional Requirements` detailing each failure mode, impact/limit, and mitigation (including `limit`/`offset` pagination on `GET /api/v1/decks` and `127.0.0.1` local bind warning).

### 2. `card_printings` Partial Unique Index Conflicts with Soft-Deprecation & Base Printing Reassignment - Severity: Blocker
* **Reviewer Lens:** `egm-design`
* **Affected Scope:** Lines 157, 190–191, 234, 246, 249, 253
* **Discrepancy Description:** `UNIQUE(card_id) WHERE is_base = 1` omits `AND is_active = 1`, guaranteeing `IntegrityError` when a base printing is soft-deprecated or superseded unless cleared first; read fallback fails when a card has zero active printings; and `PUT /printings` vs `GET /decks/{id}` handling of inactive `printing_id`s is unspecified.
* **Rationale & Recommendation:** Either drop `is_base` and derive deterministically in Python, or scope the partial index to active rows with two-phase clear-then-set flushes, define the zero-active-printings fallback, reject inactive `printing_id`s on `PUT /printings` (`422`), and render saved inactive printings with `is_active: false` on `GET`.

### 3. Contradiction Between Per-Pack HTTP Sync Design and "1–5 HTTP Requests" Claim - Severity: Major
* **Reviewer Lens:** `egm-design`, `egm-style`
* **Affected Scope:** Lines 181, 277–278
* **Discrepancy Description:** Fetching `packs.json` + per-pack JSON files across `<100 sets` requires 50–80+ HTTP requests per run, directly contradicting line 278's "1–5 HTTP requests per run".
* **Rationale & Recommendation:** Switch default network sync to a single GitHub archive tarball (1–2 HTTP requests with `ETag`) or remove the 1–5 request claim and specify `raw.githubusercontent.com` concurrency/retry limits.

### 4. Contradictory Write Semantics & Missing Read-Time Clamping for `DeckPrintingPreference` - Severity: Major
* **Reviewer Lens:** `egm-design`
* **Affected Scope:** Lines 231–234, 248–249, 252–253
* **Discrepancy Description:** Line 231 says `PUT /printings` clamps excess quantities whereas line 253 says it validates (`422`); reading older `?version_number=N` against `DeckPrintingPreference` sized for `v2` yields negative unallocated remainders without read-time clamping; `POST /versions` `printing_preferences?` merge vs replace semantics and duplicate `printing_id` validation are undefined.
* **Rationale & Recommendation:** Validate strictly (`422`) on `POST /decks` and `PUT /printings` (including duplicate `printing_id`, `quantity <= 0`, absent `card_id`, inactive `printing_id`); apply non-mutating read-time clamping when displaying any `DeckVersion`; clarify or remove `printing_preferences?` on `POST /versions`.

### 5. Missing Concurrency & Serialization Strategy for Version Numbering and Active Ruleset Swaps - Severity: Major
* **Reviewer Lens:** `egm-design`
* **Affected Scope:** Lines 165, 173–176, 196, 252–253
* **Discrepancy Description:** Concurrent `POST /versions` can collide on `MAX(version_number) + 1`, concurrent `POST /versions` + `PUT /printings` can violate allocation invariants, and `sync-formats` inserting a new `is_active = true` row before flushing `is_active = false` triggers a unique violation.
* **Rationale & Recommendation:** Lock parent `decks` row (`BEGIN IMMEDIATE` on SQLite / `SELECT ... FOR UPDATE` on Postgres) during version/printing writes, and eliminate `is_active` via dynamic `effective_from <= as_of` lookup (or flush `is_active = false` before activating the new row).

### 6. Historical Legality Gaps: Missing `?as_of=`, Future `effective_from` Bug, and Dual `format_code` Precedence - Severity: Major
* **Reviewer Lens:** `egm-design`, `egm-style`
* **Affected Scope:** Lines 41, 165, 173–174, 196, 245, 249–250
* **Discrepancy Description:** Line 41 claims `as_of` evaluation missing from §5 (line 249); `GET /api/v1/formats` does not expose historical `ruleset_id`s; `sync-formats` activates future-dated manifests prematurely; conflicting `?format_code=` + `?ruleset_id=` is undefined; and `decks.format_code` vs `deck_versions.format_code` precedence after `PATCH /decks/{id}` is unstated.
* **Rationale & Recommendation:** Reconcile `as_of` / historical ruleset discovery between Goals and §5, gate active rulesets on `effective_from <= now(UTC)`, reject mismatched `?format_code=` + `?ruleset_id=` with `422`, and remove redundant `deck_versions.format_code` (or define explicit precedence).

### 7. Parser & Validator Edge Cases Break Canonical Round-Trip and Leave Error Contracts Ambiguous - Severity: Major
* **Reviewer Lens:** `egm-design`, `egm-style`
* **Affected Scope:** Lines 39, 184, 201–210, 221–226, 246–249
* **Discrepancy Description:** Merging duplicate lines (`30xOP01-016` twice = `60`) passes Tier 1, exports as `60xOP01-016`, and fails re-parse (`> 50`), breaking round-trip; per-line `.strip()` is unstated; Leader scope on `BLOCK_ROTATED`/`CARD_BANNED`/`CARD_RESTRICTED` is unstated; `FORMAT_RULESET_MISSING` HTTP contract is unstated; and `etc.` on line 184 leaves suffix stripping imprecise.
* **Rationale & Recommendation:** Enforce `<= 50` on merged per-`card_id` totals, `.strip()` lines before regex matching, state explicitly that `BLOCK_ROTATED`/`CARD_BANNED`/`CARD_RESTRICTED` evaluate Leaders + main deck, define exact HTTP status for `FORMAT_RULESET_MISSING`, and specify splitting on `_` to strip printing suffixes.

### 8. Non-Deterministic `sets.code` Collisions on Multi-Pack Normalization - Severity: Major
* **Reviewer Lens:** `egm-design`
* **Affected Scope:** Lines 155, 185
* **Discrepancy Description:** Multiple Promo packs normalizing to `sets.code = "P"` overwrite scalar `sets.name` and `source_pack_id` depending on iteration order.
* **Rationale & Recommendation:** Store `source_pack_ids: JSON` (sorted) and define deterministic `sets.name` selection (e.g., lowest `pack_id`).

### 9. Structural Heading Hierarchy, Alternatives Rule Attribution, and Dangling `Decision 1` Reference - Severity: Major
* **Reviewer Lens:** `egm-structural`, `egm-style`
* **Affected Scope:** Lines 57–63, 223, 287–353
* **Discrepancy Description:** `### Additional Resources` (line 339) and `### Future Improvements` (line 347) are H3 children under `## Alternatives Considered`; all eight alternatives begin with `Rejected by author:` without a linked issue/PR (`feature-spec-standard.md` Alternatives Rule); and line 223 cites `resolved Decision 1` which does not exist as a numbered label.
* **Rationale & Recommendation:** Promote lines 339 and 347 to H2, strip `Rejected by author:` boilerplate so rationales state concrete technical trade-offs directly, and fix line 223's reference.

### 10. Precision & Terminology Bugs: "51-line", `unoptimized` on `<img>`, Uncalibrated Estimates, Undefined "mechanical" / `(Segmentation)`, and "live" vs "dynamic" - Severity: Major
* **Reviewer Lens:** `egm-style`, `egm-design`
* **Affected Scope:** Lines 16–18, 32, 38, 41, 43, 76, 95, 272, 277–279, 307, 351
* **Discrepancy Description:** Line 76 says "51-line" instead of "51-card"; line 272 lists Next.js prop `unoptimized` as an HTML `<img>` attribute; lines 277/279 present unmeasured storage/latency numbers as observed facts rather than estimates/targets; "mechanical" is undefined and collides with line 351 ("mechanically synchronized"); `(Segmentation)` is unexplained TRIZ jargon; "live legality" / "version-controlled" alternate with "dynamic legality" / "git-tracked".
* **Rationale & Recommendation:** Fix to "51-card", remove `unoptimized` from `<img>` description, qualify estimates/targets, define "mechanical" (or use "gameplay-only"/"canonical") and remove `(Segmentation)`, and standardize on "dynamic legality" and "git-tracked".

### 11. Nits: SQLite `UTCDateTime`, Unsaved Export `canonical_text`, Markdown Formatting, and Style Polish - Severity: Nit
* **Reviewer Lens:** `egm-design`, `egm-structural`, `egm-style`
* **Affected Scope:** Lines 11, 18, 24, 32, 39, 43–44, 71, 77, 149, 180–265, 325–329, 345, 349
* **Discrepancy Description:** Plain `DateTime(timezone=True)` returns naive datetimes on SQLite (needs `UTCDateTime` `TypeDecorator`); `POST /decklists/parse` needs `canonical_text` for pre-save export; Markdown list markers (`*` vs `-`), heading blank lines, and bold-colon formatting are inconsistent; Alternative G bundles 3 unrelated decisions; and prose contains subjective adjectives, pleonasms, and long semicolon-chained sentences.
* **Rationale & Recommendation:** Add `UTCDateTime(TypeDecorator)`, add `canonical_text` to `/parse`, split Alternative G, standardize Markdown formatting, and tighten wording.
