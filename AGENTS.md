# Codebase Rules — AI-Powered Support & Incident Investigation Platform

## 1. Repository & Tech Stack
- **Structure**: Monorepo with `/backend` and `/frontend` directories, plus a root `docker-compose.yml` for local PostgreSQL + `pgvector` (`pgvector/pgvector:pg16`).
- **Backend**: Python 3.11+, FastAPI, Pydantic v2 + `pydantic-settings`, SQLAlchemy 2.0 (`psycopg[binary]`) + `pgvector` + Alembic, `sentence-transformers` (`all-MiniLM-L6-v2`, 384-dim L2-normalized embeddings), `groq` Python SDK (`llama-3.1-8b-instant` for triage/classification, `llama-3.3-70b-versatile` for final structured JSON diagnosis), Pytest.
- **Frontend**: React (Vite, modern JS/JSX), Tailwind CSS v3, React Router v6, Axios.

## 2. Folder Conventions
- **`/backend/app/`** (layered architecture):
  - `core/` — configuration (`config.py`) and database engine/session (`database.py`).
  - `models/` — SQLAlchemy 2.0 ORM models (`ticket.py`, `log.py`, `knowledge_base.py`, `investigation.py`).
  - `schemas/` — Pydantic v2 request/response and LLM structured output DTOs.
  - `api/v1/` — thin FastAPI routers mounted under `/api/v1`.
  - `services/` — business logic (`embeddings.py`, `groq_client.py`, `retrieval.py`, `investigation_pipeline.py`).
  - `alembic/` — database migrations (`0001_initial_schema.py`, etc.).
  - `scripts/` — CLI/seed utilities (`seed_data.py`).
  - `tests/` — Pytest suite mirroring APIs and services.
- **`/frontend/src/`** (feature & layer organization):
  - `api/` — shared Axios client (`client.js`) and resource modules (`tickets.js`, `logs.js`, `knowledgeBase.js`, `investigations.js`).
  - `pages/` — route-level views (`TicketListPage.jsx`, `TicketDetailPage.jsx`).
  - `components/` — reusable UI grouped by domain: `common/`, `tickets/`, `logs/`, `investigation/`.
  - `hooks/` & `utils/` — custom React hooks and pure formatting helpers.

## 3. Log Scope Constraint (Strict)
- Support **standard JSON application logs only** with these exact payload fields:
  - `timestamp` (ISO-8601 UTC datetime)
  - `level` (`DEBUG` | `INFO` | `WARN` | `ERROR` | `FATAL`)
  - `service` (non-empty string)
  - `error_code` (nullable string)
  - `message` (non-empty string)
  - `stack_trace` (nullable string)
- Do **not** add syslog, metrics, OpenTelemetry traces, or unstructured raw log line parsers.

## 4. Secrets & Environment Rules
- Load `DATABASE_URL` and `GROQ_API_KEY` (plus model/CORS settings) from `backend/.env` using `pydantic-settings` in `backend/app/core/config.py`.
- Commit `backend/.env.example` (and `frontend/.env.example`) with safe placeholder values.
- Never commit `.env` files. Root `.gitignore` must ignore `.env`, `backend/.env`, `frontend/.env`, and `.env.*` (except `*.example`).
- Never hardcode API keys, database passwords, or tokens in source code, tests, or logs.

## 5. Backend Coding Standards
- Add type annotations to all functions, methods, and route handlers.
- Use **Pydantic v2** APIs exclusively (`model_validate`, `model_dump`, `ConfigDict(from_attributes=True)`); never use v1 `.dict()` or `.from_orm()`.
- Keep FastAPI route handlers thin: validate inputs, delegate business logic to `services/`, and return typed Pydantic response models.
- Use SQLAlchemy 2.0 `select()` statements and parameterized queries; never build raw SQL string interpolations.
- Load `all-MiniLM-L6-v2` once at application startup/singleton in `services/embeddings.py` — never instantiate per request.
- Enforce JSON mode (`response_format={"type": "json_object"}`) on all Groq calls and validate parsed responses with Pydantic v2 schemas. Validate every cited `log_id` and `kb_id` against the actual retrieved records before persisting.
- Write Pytest tests for all endpoints and pipeline stages using mocked `EmbeddingService` and `GroqClient` so tests run offline and deterministically.

## 6. Frontend Coding Standards
- Use functional React components and hooks; centralize all API calls in `frontend/src/api/` using a single Axios instance (`VITE_API_BASE_URL` defaulting to `http://localhost:8000/api/v1`).
- Style exclusively with Tailwind CSS utility classes; avoid custom CSS or inline `style` attributes unless computing dynamic values.
- Every data-fetching view and panel must handle loading, empty, and error states explicitly.
