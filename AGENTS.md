# AGENTS.md — optcg-home

This repository contains **optcg-home**, a personal platform for the One Piece Card Game (OPTCG): deck analysis, Monte Carlo goldfish simulation, match/matchup logging, collection & price portfolio tracking, and meta tracking — all built on a shared core (Cards + Decks + Collection).

See `ROADMAP.md` for the full product roadmap and stage acceptance criteria.

## Reference Documents

Consult these project references on demand before working on their respective areas:
- `docs/design-system.md` — UI stack, OPTCG 6-color semantic tokens, analytical desktop vs mobile PWA ergonomics, and card artwork fallback rules.
- `docs/domain-rules.md` — Canonical `card_id` format, deck legality invariants, OPTCG opening hand / mulligan / DON!! rules (Going 1st vs 2nd), and math/simulation guardrails.
- `docs/egm/README.md` — Spec-driven EGM artifact conventions.

---

## Target Architecture & Stack

- **Layout:** Monorepo with `backend/` (API & analytics) and `frontend/` (web / PWA).
- **Backend:** Python 3.12 + `uv`, FastAPI, SQLAlchemy/SQLModel + Alembic (SQLite for MVP, Postgres later).
- **Analytics & Simulation:** `scipy` (hypergeometric probabilities), `numpy` (vectorized Monte Carlo goldfish simulation).
- **Ingestion & Jobs:** `httpx` + `selectolax`/`BeautifulSoup`, APScheduler or cron.
- **Frontend:** Next.js (PWA for quick offline-capable mobile match logging).
- **Quality & CI:** `ruff` (lint & format), `pytest`, GitHub Actions.
- **Upstream Knowledge:** `../optcg-knowledge` already ingests canonical cards from `punk-records` (canonical `card_id` format like `OP05-119`) and the official banlist. Stage 0 must formally decide between reading its `data/optcg.db` directly or extracting a shared ingestor package.

---

## Engineering & Domain Rules

- **English-first codebase:** Write all code, identifiers, types, file/folder names, comments, docstrings, logs, tests, and commit messages in English.
- **Card artwork IP:** Store `image_url` pointing to the upstream source only. Never download, mirror, commit, or self-host Bandai card artwork.
- **Canonical card IDs:** Always normalize card identifiers to canonical format (e.g., `OP05-119`, `ST01-001`, `EB01-012`, `PRB01-001`).
- **Deck validation invariants:** Exactly 1 Leader, 50 main-deck cards, max 4 copies per `card_id`, card colors compatible with Leader colors, and official banlist legality enforced.
- **Deterministic math & simulation:** Verify hypergeometric probability functions with unit tests against known analytical values. Support explicit RNG seeds in Monte Carlo simulations for reproducibility.
- **Responsible scraping:** Respect `robots.txt`, apply local caching, and enforce conservative rate limits for price and tournament scrapers.
- **No secrets or local DBs in git:** Never commit `.env` files, credentials, local SQLite databases, or generated security audit reports.

---

## Spec-Driven Development (Elephant-Goldfish Model / EGM)

EGM artifact directory: docs/egm

This project uses the **Elephant-Goldfish Model (EGM)** for specification-driven design and fresh-eyes peer review.

- **Artifact storage:** All EGM deliverables (`concepts_brief.md`, `design_draft.md`, review reports, and resolution logs) live under `docs/egm/` and are **tracked in git** as architectural history. Organize multi-stage work into feature subfolders (e.g., `docs/egm/stage-0-core/`).
- **Full EGM loop** (`/egm-brainstorm` -> `/egm-draft` -> `/egm-review` -> `/egm-resolve`): Use for new roadmap stages, cross-cutting architectural decisions (such as `optcg-knowledge` integration, core DB schema, simulation engine, and scrapers), and high-risk refactors. Do not start implementation until the human approves the reviewed spec.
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
