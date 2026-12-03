# Aurelumis Beacon

Governed DevOps intelligence. Beacon ingests GitHub and Azure DevOps pipeline, PR and
deployment events through Kafka, triages failures with a Claude agent grounded in ADRs
and runbooks, and reports DORA metrics by role. It is built on a zero-cost, open-source
DevSecOps toolchain.

> **Status:** early. Story KAN-106 (repo, CI and security baseline) is in progress.
> The service currently exposes only `/health`.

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
