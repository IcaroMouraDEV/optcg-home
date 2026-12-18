# Goldfish Re-Audit Report — Stage 9 (Implementation Readiness)

**Status:** resolved
**Target:** [stage-0-core.md](./stage-0-core.md) (`DetailedRange: 454..561`, cross-checked against `1..453`)
**Date:** 2026-12-18
**Re-Audit Pass:** 1 of 1 (Convergence Cap)

## Reviewer Status

| Reviewer | Scope | Status |
| --- | --- | --- |
| `egm-implementation-readiness` | `454..561` | completed |
| `egm-codebase-details` | `454..561` | completed |
| `egm-style` | `454..561` | completed |

**Progress vs. First Audit:** All 6 original Blockers (`A-01`–`A-06`) were resolved. The re-audit surfaced **2 remaining runtime/contract Blockers**, **7 concrete Majors**, and **Nits** that can be fixed in one surgical pass before approving the spec.

---

## Remaining Findings (Deduplicated)

### 🔴 Blockers

#### `R-01` `punk_records.py` GitHub Archive Redirect, Tarball Path Stripping & Upstream JSON Types
* **Reviewer Lens:** `egm-codebase-details`, `egm-implementation-readiness`
* **Affected Scope:** Lines 216, 463, 496, 499
* **Finding:**
  1. `https://github.com/buhbbl/punk-records/archive/refs/heads/main.tar.gz` always returns `HTTP 302` redirecting to `codeload.github.com`; `httpx` defaults to `follow_redirects=False`, so live `sync-cards` will fail unless `follow_redirects=True` is specified.
  2. GitHub archive tarballs wrap members under `<top-dir>/english/packs.json` and `<top-dir>/english/cards/{pack_id}.json`, whereas `--source-dir` fixtures place `packs.json` and `cards/*.json` at root. Must strip `<top-dir>/english/` on tar members and support both `<dir>/packs.json` and `<dir>/english/packs.json` on `--source-dir`.
  3. Specify exact top-level JSON shapes (`packs.json` is a JSON array `list[dict]`; `cards/{pack_id}.json` is `list[dict]`) and coerce `block_number: int | str | None` (`""`/`"-"` -> `None`).

#### `R-02` Complete Request/Response DTO Field Lists & Unified FastAPI Exception Handlers
* **Reviewer Lens:** `egm-implementation-readiness`, `egm-codebase-details`
* **Affected Scope:** Lines 291–323, 509–511, 523
* **Finding:**
  1. `PUT /api/v1/decks/{deck_id}/printings` omits its request body shape (pin `{"printing_preferences": [{"printing_id": uuid, "quantity": int}]}`).
  2. Exact field lists for `ValidationReportDTO`, `DeckDetailDTO`, `ParsedCardDTO`, `PrintingDTO`, `DisplayPrintingAllocationDTO`, and `SyncRunDTO` must be enumerated so backend Pydantic models and `frontend/src/types/deck.ts` match identically.
  3. FastAPI's built-in `HTTPException` and `RequestValidationError` nest payloads under `{"detail": ...}`, whereas §5 and `frontend/src/lib/api.ts` expect the top-level `{"error_code", "message", "parse_errors", "details"}` envelope. Specify custom exception handlers in `backend/app/main.py` normalizing domain errors, `RequestValidationError` (`REQUEST_VALIDATION_ERROR`), `404` (`NOT_FOUND`), and `409` (`VERSION_CONFLICT`) into the unified top-level envelope.

---

### 🟡 Majors

#### `R-03` Backend Tooling: PEP 735 `[dependency-groups]` & Ruff `B008` Compatibility
* **Reviewer Lens:** `egm-codebase-details`
* **Affected Scope:** Lines 461, 511, 512, 536
* **Finding:** `uv sync --frozen` installs `[dependency-groups] dev` (not `[project.optional-dependencies]`), and Ruff rule `B` (`B008`) flags default-arg `Depends()`/`typer.Option()`. Pin `[dependency-groups] dev = [...]` in `pyproject.toml` and require Python 3.12 `Annotated[..., Depends(...)]` / `Annotated[..., typer.Option(...)]` across routers and CLI.

#### `R-04` SQLAlchemy / Alembic / SQLite Initialization Traps
* **Reviewer Lens:** `egm-codebase-details`, `egm-implementation-readiness`
* **Affected Scope:** Lines 463, 465–469, 548
* **Finding:**
  1. `alembic/env.py` must resolve `config.get_main_option("sqlalchemy.url") or Settings().database_url` (with `sqlalchemy.url =` empty in `alembic.ini`) so `test_migrations.py` can target temporary SQLite DBs.
  2. Engine creation in `session.py` must be lazy (cached on `get_settings()`, resettable in `conftest.py`) and guard `url.database != ":memory:"` before `mkdir`.
  3. `UTCDateTime` must set `cache_ok = True`; migration `0001` uses `sa.DateTime(timezone=True)` and drops tables in strict reverse FK order under `PRAGMA foreign_keys=ON`.
  4. Resolve relative `FORMATS_DIR` against `backend/` in `Settings` (or comment out `# FORMATS_DIR=` in `.env.example`).

#### `R-05` Exact Frontend npm Dependencies & `next-env.d.ts` Allowlist
* **Reviewer Lens:** `egm-implementation-readiness`, `egm-codebase-details`
* **Affected Scope:** Lines 464, 522–528, 537
* **Finding:** Enumerate the exact runtime and dev npm packages required by `shadcn/ui`, Tailwind v4, TypeScript, and ESLint 9 (`clsx`, `tailwind-merge`, `class-variance-authority`, `@radix-ui/react-slot`, `@radix-ui/react-select`, `tailwindcss`, `postcss`, `@tailwindcss/postcss`, `eslint`, `eslint-config-next`, `@eslint/eslintrc`, `typescript`, `@types/node`, `@types/react`, `@types/react-dom`), and ignore `next-env.d.ts` in `.gitignore` (or list `frontend/next-env.d.ts` in Phase 5).

#### `R-06` `ParseError` Whole-Input Fields, `sync_runs` Count Semantics & ETag Policy
* **Reviewer Lens:** `egm-implementation-readiness`
* **Affected Scope:** Lines 194, 216, 245–252, 478–479, 495–500, 512
* **Finding:** Specify `line_number: int | None` (`None` for `INPUT_TOO_LARGE`/`EMPTY_DECKLIST`, triggering 1-based line number for `LINE_LIMIT_EXCEEDED` and final duplicate line for post-merge `INVALID_QUANTITY`) and `raw_line: str` (`""` for whole-input errors). Pin `ETag` strictly as audit metadata in Stage 0 (no `304` branch) and define `sync_runs.items_upserted` as total processed `card_printings` (for `cards`) or inserted `format_rulesets` (for `formats`, `0` on idempotent no-op).

#### `R-07` CLI Integration Test & `>= 90%` `app/domain/` Coverage Enforcement in CI
* **Reviewer Lens:** `egm-implementation-readiness`, `egm-codebase-details`, `egm-style`
* **Affected Scope:** Lines 485, 512–515, 536, 549
* **Finding:** Add `backend/tests/integration/test_cli.py` (using `typer.testing.CliRunner`) to Phase 4, and add `uv run pytest tests/unit -v --cov=app/domain --cov-branch --cov-fail-under=90` to Phase 4 Checkpoint, `.github/workflows/ci.yml`, and Verification Plan so CI enforces both gates.

#### `R-08` Style & Precision Calibration in Detailed Implementation Plan
* **Reviewer Lens:** `egm-style`, `egm-codebase-details`
* **Affected Scope:** Lines 483, 493–494, 498, 499, 513, 554
* **Finding:** Fix line 483 ("Block 5 reprint" vs active `[2, 3, 4]` and "Exhaustive" hyperbole), line 498 ("hash mismatch for an existing `(format_code, version_label)`"), line 499 (`569301.json` for `PRB-01` instead of `569201.json` which is `EB-01`, plus note synthetic baseline banlist IDs), line 513 ("API integration tests covering backend HTTP flows of CUJs 1–5"), and line 554 (`cd backend && uv run uvicorn ...`).

---

### 🟢 Nits

#### `R-09` Minor Polish & Explicit Edge Cases
* **Reviewer Lens:** `egm-implementation-readiness`, `egm-codebase-details`, `egm-style`
* **Affected Scope:** Lines 207, 261, 314, 317, 333, 456, 461–469, 481, 492–500, 509–510, 522–526, 541, 551–557
* **Summary:** Clarify `DeckSummaryDTO.leader_card_id` (`null` if leader count != 1), `decks.updated_at` bump on `POST /versions` and `PUT /printings`, `PATCH /decks/{id}` blank-name/null-notes behavior, `LEADER_COUNT_INVALID.card_ids`, `DeckWorkspace.tsx` `savedDeckId` reset + `AbortController` + Save button enabled on `is_legal: false`, Tailwind v4 `components.json` / `globals.css` / `geist` `<html>` class specifics, drop unused `backend/data/cache/` from `.gitignore` (or keep only if needed), and tighten minor phrasing nits.
