# Aurelumis Beacon

Governed DevOps intelligence. Beacon ingests GitHub and Azure DevOps pipeline, PR and
deployment events through Kafka, triages failures with a Claude agent grounded in ADRs
and runbooks, and reports DORA metrics by role. It is built on a zero-cost, open-source
DevSecOps toolchain.

> **Status:** early, built in public. KAN-106 (repo, CI and security baseline) is done.
> KAN-121 adds a signed GitHub webhook receiver that normalizes and persists events.
> Kafka / Redpanda and Postgres + pgvector (KAN-122, KAN-123) are next.
>
> Endpoints today: `GET /health`, `POST /webhooks/github`, `GET /events`, `GET /events/{id}`.

## Architecture

```mermaid
flowchart LR
    GH[GitHub events] --> K[(Kafka / Event Hubs)]
    ADO[Azure DevOps events] --> K
    K --> ING[Ingest service]
    ING --> PG[(Postgres + pgvector)]
    PG --> AG[Claude agent + MCP tools]
    AG --> OUT[PR / Jira comments, go/no-go, DORA]
    N8N[n8n routing and digest] --> OUT
```

Detailed diagrams (system, runtime flow, CI/CD and DevSecOps lifecycle, deploy modes) are in [docs/architecture.md](docs/architecture.md). Full reasoning is in [ADR-0001](docs/adr/ADR-0001-stack-and-free-toolchain.md).

## Run modes

| Mode | Where | What runs |
|------|-------|-----------|
| `local` | Docker Compose | Full stack |
| `azure` | Container Apps, Event Hubs, Postgres, Key Vault | Full stack, managed identity |
| `demo` | Netlify (or Azure Static Web Apps) | Sample-data console only |

Select the mode with `BEACON_MODE`. Deploys are on demand, with a `target` input of
`azure`, `netlify` or `both` (story KAN-113).

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest
uvicorn app.main:app --reload
curl http://localhost:8000/health
```

## Ingesting events

Beacon accepts signed GitHub webhooks, normalizes them and stores them. Storage is a
small `EventStore` interface — SQLite for zero-setup local runs, swappable for Postgres
later (KAN-122). See [ADR-0002](docs/adr/ADR-0002-event-ingestion.md).

```bash
export GITHUB_WEBHOOK_SECRET="dev-secret"
export BEACON_DB_PATH="beacon.db"   # omit for an in-memory store
uvicorn app.main:app --reload

# in another shell: sign a sample event and post it
BODY='{"action":"opened","repository":{"full_name":"Aurelumis-Labs/aurelumis-beacon"},"sender":{"login":"avinashpadaki1"}}'
SIG="sha256=$(printf '%s' "$BODY" | openssl dgst -sha256 -hmac "$GITHUB_WEBHOOK_SECRET" | sed 's/^.* //')"
curl -s -X POST http://localhost:8000/webhooks/github \
  -H "X-GitHub-Event: pull_request" \
  -H "X-Hub-Signature-256: $SIG" \
  -H "Content-Type: application/json" \
  -d "$BODY"

curl -s http://localhost:8000/events
```

Point a real GitHub webhook at `/webhooks/github` with the same secret and content type
`application/json`. Requests with a missing or invalid signature are rejected with `401`.

## Layout

```
app/        FastAPI service
tests/      pytest suite
docs/adr/   Architecture decision records
infra/      Bicep (later stories)
.github/    CI, security workflows, Dependabot
```

## Toolchain

Ruff, pytest, pre-commit, Gitleaks, CodeQL, pip-audit, Dependabot and dependency review
in this baseline. Trivy, Syft, Cosign, ZAP and others arrive with later stories.

## Decisions

See the [ADR index](docs/adr/README.md).
