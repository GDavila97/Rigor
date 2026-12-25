# Rigor

**Transparent citation verification for theses, papers and other academic documents.**

Rigor checks that every source you cite exists and says what your text claims. It works in Spanish, compares claims with sources in other languages, and shows how the model reached each verdict so you can decide whether to trust it. Your document never leaves your computer.

It reviews three things:

1. **The bibliography:** whether each reference exists, its data is correct and it has not been retracted.
2. **Each sentence with a citation:** whether the source supports it, partially supports it, does not support it or contradicts it, with the exact passage as evidence.
3. **Its own reasoning:** a trace of the process and a view inside the model.

## Status

In development, phase F0: repository and foundations. The features above are not available yet. What exists today is the project structure, a minimal API, a start screen, a one-page site and the quality checks.

## Stack

| Part | Technology |
|---|---|
| App | React, TypeScript, Vite |
| Public site | Next.js, static export |
| API and workers | Python, FastAPI, Pydantic |
| Data, vectors and job queue | PostgreSQL 16, pgvector |
| PDF extraction | GROBID |
| Models (planned) | PyTorch, Transformers, Ollama |

## Architecture

The backend is hexagonal and runs each analysis as a pipeline of resumable stages. Everything runs locally with Docker Compose; the public site is static and never receives documents. Read [the architecture](docs/architecture.md), [the decision records](docs/adr/README.md) and [the privacy commitments](docs/privacy.md) (in Spanish).

```
apps/web        App
apps/site       Public site
packages/ui     Design tokens, typefaces and shared components
backend         API, analysis pipeline and workers
ml              Training, evaluation and interpretability
infra           Docker Compose
docs            Architecture, decisions and privacy
```

## Development

You need Node.js 26.15.1, pnpm, [uv](https://docs.astral.sh/uv/) 0.13.7 or later and, for the services, Docker. uv installs the right Python version and pnpm switches to the pinned release by itself.

```bash
cp .env.example .env    # then fill in SECRET_KEY, DATABASE_URL and POSTGRES_PASSWORD
pnpm install
```

Start PostgreSQL:

```bash
docker compose --env-file .env -f infra/docker-compose.yml --profile dev up -d
```

The `gpu` and `full` profiles add GROBID. Ports are published on `127.0.0.1` only, unless you change `BIND_ADDRESS`.

Start the API at http://127.0.0.1:8000:

```bash
cd backend
uv sync
uv run --env-file ../.env uvicorn rigor.api.main:create_app --factory --reload
```

Start the app at http://127.0.0.1:5173 and the site at http://127.0.0.1:3000:

```bash
pnpm dev
pnpm dev:site
```

### Checks

| Where | Commands |
|---|---|
| Root | `pnpm lint`, `pnpm format:check`, `pnpm typecheck`, `pnpm test`, `pnpm build` |
| `backend`, `ml` | `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy`, `uv run pytest` |

In `backend`, add `--cov` to measure coverage. The integration tests run only when `TEST_DATABASE_URL` is set.

## Environment variables

The API does not start if a required variable is missing or unsafe. [`.env.example`](.env.example) describes every variable.

| Variable | Required | Purpose |
|---|---|---|
| `SECRET_KEY` | Yes | Signs sessions; at least 32 random characters |
| `DATABASE_URL` | Yes | PostgreSQL connection |
| `POSTGRES_PASSWORD` | For Docker Compose | Password of the PostgreSQL container |
| `POSTGRES_USER`, `POSTGRES_DB` | No | User and database of the container |
| `BIND_ADDRESS`, `POSTGRES_PORT`, `GROBID_PORT` | No | Where the containers publish their ports |
| `GROBID_URL`, `OLLAMA_BASE_URL` | No | Addresses of the extraction and LLM services |
| `LOG_LEVEL` | No | Log detail |
| `SENTRY_DSN`, `VITE_SENTRY_DSN` | No | Error reporting, off when blank |
| `TEST_DATABASE_URL` | No | Database for the integration tests |

## License

[Apache-2.0](LICENSE) © 2026 Gustavo de Ávila Herrera
