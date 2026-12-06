# Backend — FYP Agentic SME Loan Analysis

FastAPI + LangGraph service powering document ingestion, multi-step ReAct agent reasoning, and explainable risk summarisation.

## Quickstart

```bash
# install uv: https://docs.astral.sh/uv/
uv sync
uv run uvicorn app.main:app --reload
```

## Folder layout

```
app/
├── api/             # HTTP routes (auth, documents, analysis)
├── core/            # config, security, db sessions, logging
├── ingestion/       # PyMuPDF + Tesseract OCR + chunking → Qdrant
├── agent/           # LangGraph ReAct graph + tools + prompts
├── extraction/      # financial figure extraction
├── validation/      # cross-document consistency checks
├── ratios/          # DSR, D/E, current ratio, 5C scoring
├── explainability/  # source-traced citations, FEATERS-aligned output
├── models/          # SQLAlchemy ORM models
├── schemas/         # Pydantic request/response schemas
└── main.py          # FastAPI app entry
```

Each domain folder maps directly to a step in the proposal's 6-step agent workflow.

For Groq, keep `GROQ_API_KEY` as the primary credential and optionally set
`GROQ_API_KEY_SECONDARY` in the untracked `.env`. The secondary key is tried
after a rate-limit response, not for invalid requests. Keys belonging to the
same Groq organisation share token limits, so a second key does not increase
that organisation's quota.

## Reviewer verification (local)

For Docker, recreate the backend container once to mount the account script: `docker compose up -d --no-deps --force-recreate backend`. Then provision each reviewer with `docker compose exec backend /app/.venv/bin/python scripts/create_reviewer.py USERNAME` and enter a unique password (minimum 6 characters) at the prompts. For non-Docker local development, run `python scripts/create_reviewer.py USERNAME` from the backend directory with a working `DATABASE_URL`.

Accounts are stored in PostgreSQL; the password is salted and hashed, and changing it revokes prior sessions. Review updates require a short-lived bearer session obtained from `/api/reviewer-auth/login`. The username comes from that session, not from the review request. The browser stores the session only in session storage and offers sign-out. This is a local-prototype account system, not an organisation-wide identity provider. Do not expose it publicly without HTTPS, account administration, rate limiting, and access controls for read-only analysis/document endpoints.
