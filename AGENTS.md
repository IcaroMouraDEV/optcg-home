# AGENTS.md — optcg-home

This repository contains **optcg-home**, a personal platform for the One Piece Card Game (OPTCG): deck analysis, Monte Carlo goldfish simulation, match/matchup logging, collection & price portfolio tracking, and meta tracking — all built on a shared core (Cards + Formats + Decks, with Collection added in Stage 4).

See `ROADMAP.md` for the full product roadmap and stage acceptance criteria.

## Reference Documents

Consult these project references on demand before working on their respective areas:
- `docs/design-system.md` — UI stack, OPTCG 6-color semantic tokens, analytical desktop vs mobile PWA ergonomics, and card artwork fallback rules.
- `docs/domain-rules.md` — Canonical `card_id` format, three-tier deck legality invariants, OPTCG opening hand / mulligan / DON!! rules (Going 1st vs 2nd), and math/simulation guardrails.
- `docs/egm/README.md` — Spec-driven EGM artifact conventions.
- `docs/egm/stage-0-core/stage-0-core.md` — Approved Stage 0 Core architectural specification.

---

## Target Architecture & Stack

- **Layout:** Monorepo with `backend/` (API, CLI & analytics) and `frontend/` (web / PWA).
- **Backend:** Python 3.12 + `uv`, FastAPI, pure SQLAlchemy 2.0 + Pydantic v2 + Alembic (SQLite for MVP, portable to PostgreSQL via `Uuid(as_uuid=True)`, `JSON`, `UTCDateTime`, and named constraints).
- **Core Schema (Stage 0):** 10-table portable schema (`sets`, `cards`, `card_printings`, `sync_runs`, `formats`, `format_rulesets`, `decks`, `deck_versions`, `deck_cards`, `deck_printing_preferences`). `CollectionItem` is deferred to Stage 4.
- **Catalog & Format Ingestion:** Self-contained single-archive tarball sync from `buhbbl/punk-records` (`optcg-home sync-cards`) and git-tracked immutable JSON format manifests under `backend/data/formats/` (`optcg-home sync-formats` for `Standard Regulation` and `Extra Regulation`), with no coupling to `../optcg-knowledge/data/optcg.db`.
- **Analytics & Simulation:** `scipy` (hypergeometric probabilities, Stage 1), `numpy` (vectorized Monte Carlo goldfish simulation, Stage 2).
- **Scraping & Jobs:** `httpx` + `selectolax`/`BeautifulSoup`, APScheduler or cron (Stages 4–5).
- **Frontend:** Next.js 15 (App Router) + React 19 + TypeScript (strict) + Tailwind CSS v4 + `shadcn/ui` + `lucide-react` + bundled `geist` font package (offline builds; PWA added in Stage 3).
- **Quality & CI:** `ruff` (lint & format), `pytest` (with branch coverage thresholds), ESLint, `tsc --noEmit`, offline GitHub Actions CI.

---

## Engineering & Domain Rules

- **English-first codebase:** Write all code, identifiers, types, file/folder names, comments, docstrings, logs, tests, and commit messages in English.
- **Card artwork IP:** Store external `image_url` (validated `https://` allowlisted hosts) only. Never download, mirror, commit, self-host, or proxy Bandai card artwork via Next.js `/_next/image`. Always render plain `<img loading="lazy" referrerPolicy="no-referrer">` tags inside `aspect-[63/88]` containers with structured fallback tiles (`images: { unoptimized: true }`).
- **Canonical card IDs:** Always normalize card identifiers to canonical format (e.g., `OP05-119`, `ST01-001`, `EB01-012`, `PRB01-001`, `P-001`).
- **Three-tier dynamic deck validation & permissive saving:** Only Tier 1 parse errors, unknown/inactive `card_id`s, or an empty catalog block saving (`422`). Structurally incomplete or format-illegal drafts (Tier 2 `is_analysis_ready` / Tier 3 `is_legal` violations across `Standard Regulation` and `Extra Regulation`) are saveable and flagged dynamically on every parse and read against the active `FormatRuleset` snapshot.
- **Mechanical versions vs. cosmetic printings:** `DeckVersion`/`DeckCard` snapshots are strictly mechanical (including Leader cards) and canonical-text round-trippable. Mixed artwork allocations live in deck-scoped `DeckPrintingPreference` and are projected non-mutatingly on read.
- **Deterministic math & simulation:** Verify hypergeometric probability functions with unit tests against known analytical values. Support explicit RNG seeds in Monte Carlo simulations for reproducibility.
- **Responsible scraping:** Respect `robots.txt`, apply local caching, and enforce conservative rate limits for price and tournament scrapers.
- **No secrets or local DBs in git:** Never commit `.env` files, credentials, local SQLite databases, or generated security audit reports.

---

## Spec-Driven Development (Elephant-Goldfish Model / EGM)

EGM artifact directory: docs/egm

This project uses the **Elephant-Goldfish Model (EGM)** for specification-driven design and fresh-eyes peer review.

- **Artifact storage:** All EGM deliverables (`concepts_brief.md`, `design_draft.md`, review reports, and resolution logs) live under `docs/egm/` and are **tracked in git** as architectural history. Organize multi-stage work into feature subfolders (e.g., `docs/egm/stage-0-core/`).
- **Full EGM loop** (`/egm-brainstorm` -> `/egm-draft` -> `/egm-review` -> `/egm-resolve`): Use for new roadmap stages, cross-cutting architectural decisions (such as core DB schema, simulation engine, and scrapers), and high-risk refactors. Do not start implementation until the human approves the reviewed spec.
- **EGM-Lite** (`/egm-lite`): Use for smaller, well-scoped repository-backed engineering tasks.

---

## Codebase Navigation (Graphify)

- Whenever `graphify-out/GRAPH_REPORT.md` or `graphify-out/graph.json` exists, consult the graph before broad greps or reading multiple source files (`graphify query "<question>" --budget 1500`, `graphify path`, `graphify explain`).
- Git `post-commit` and `post-checkout` hooks (managed by `graphify hook install`) keep `graphify-out/` updated automatically via zero-token AST extraction.

---

## Git & Security Harness

- **Branching & PRs:** Never commit directly to `main` unless explicitly asked. Before starting any new roadmap stage, feature, fix, or refactor, always sync `main` first (`git checkout main && git pull --ff-only origin main`) and create a fresh descriptive branch directly from updated `main` (`feat/...`, `fix/...`, `refactor/...`, `chore/...`) — never branch off a previous or unmerged feature branch unless explicitly requested. Use English Conventional Commits and merge via Pull Request.
- **Pre-push security gate:** `.git/hooks/pre-push` runs `security-gate` before every push. Never bypass it with `--no-verify` or `-n`, and never set `SECURITY_GATE_SKIP=1` without explicit user instruction.
- **Handling blocks:** If `security-gate` blocks a push, read `security-reports/report.md`, fix every `CRITICAL` and `HIGH` finding at its root cause (or ask the user before adding a time-bounded `[[exceptions]]` entry to `.security-gate.toml`), commit the fixes, and retry.
