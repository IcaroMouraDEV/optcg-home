# optcg-home

Personal platform for the One Piece Card Game (OPTCG): card catalog sync, multi-printing deck workbench, dynamic regulation legality validation (`Standard Regulation` and `Extra Regulation`), immutable deck versioning, and upcoming probability analysis, Monte Carlo goldfish simulation, match logging, portfolio tracking, and meta tracking.

## Monorepo Layout

```text
optcg-home/
├── backend/              # Python 3.12 + uv, FastAPI, SQLAlchemy 2.0 + Pydantic v2, Alembic, Typer CLI
│   ├── alembic/          # Reversible SQLite/PostgreSQL-portable schema migrations
│   ├── app/              # Pure domain logic, punk-records ingestion, format sync, services, REST API, CLI
│   ├── data/formats/     # Git-tracked immutable versioned format ruleset manifests (standard/, extra/)
│   └── tests/            # Offline unit & integration tests with golden JSON fixtures
├── frontend/             # Next.js 15 (App Router), React 19, TypeScript (strict), Tailwind CSS v4, shadcn/ui
├── docs/                 # Design system, OPTCG domain rules, and EGM architectural specs
└── .github/workflows/    # Offline CI pipeline (backend lint/migrations/pytest + frontend lint/tsc/build)
```

> **Local-only Stage 0 deployment:** Stage 0 write endpoints (`POST`/`PATCH`/`PUT`/`DELETE`) are unauthenticated. Bind `uvicorn` to `127.0.0.1` only and keep CORS restricted to `http://localhost:3000` until authentication is implemented.

> **Card artwork IP:** `optcg-home` stores external `image_url` links only and renders cards via plain `<img loading="lazy" referrerPolicy="no-referrer">` tags with structured fallback tiles. Bandai card artwork is never downloaded, mirrored, committed, or proxied via Next.js `/_next/image`.

---

## Quick Start (Local Development)

### Prerequisites

- Python 3.12+ and [`uv`](https://docs.astral.sh/uv/)
- Node.js 22+ and `npm`

### 1. Backend Bootstrap

```bash
cd backend
cp .env.example .env
uv sync --frozen
uv run alembic upgrade head
uv run optcg-home sync-cards
uv run optcg-home sync-formats
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Verify the backend is healthy and synced:

- Health check: `GET http://127.0.0.1:8000/health`
- Catalog & format status: `GET http://127.0.0.1:8000/api/v1/status`
- Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`

### 2. Frontend Bootstrap

```bash
cd frontend
cp .env.example .env.local
npm ci
npm run dev
```

Open `http://localhost:3000` to paste an OPTCGSim/Egman decklist, inspect dynamic legality across `Standard Regulation` and `Extra Regulation`, split copies across multiple card printings, save decks (including work-in-progress illegal drafts), and export canonical OPTCGSim text.

---

## Testing & Quality Checks

### Backend (Runs Offline)

```bash
cd backend
uv run ruff check .
uv run ruff format --check .
uv run pytest tests/unit -v --cov=app/domain --cov-branch --cov-fail-under=90
uv run pytest -v --cov=app --cov-branch --cov-fail-under=85
```

### Frontend (Runs Offline)

```bash
cd frontend
npm run lint
npx tsc --noEmit
npm run build
```

---

## Documentation

- [ROADMAP.md](./ROADMAP.md) — Full product roadmap and stage acceptance criteria.
- [docs/egm/stage-0-core/stage-0-core.md](./docs/egm/stage-0-core/stage-0-core.md) — Approved Stage 0 architectural specification.
- [docs/domain-rules.md](./docs/domain-rules.md) — Canonical `card_id` format, three-tier deck legality invariants, and OPTCG math guardrails.
- [docs/design-system.md](./docs/design-system.md) — Dark-first tokens, OPTCG 6-color palette, and card artwork fallback rules.

## License

MIT — see [LICENSE](./LICENSE).
