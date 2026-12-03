# Contributing

## Workflow

1. Start from a Jira story (project KAN). Every change maps to a Jira key.
2. Branch from `main` as `feature/<JIRA-ID>`, for example `feature/KAN-107`.
3. Commit with a conventional prefix and the key in the subject:
   `feat(ingest): add webhook receiver (KAN-121)`.
4. Open a pull request using the template. Use a clear title and description.
5. Merge only when CI and security checks are green.

## Local setup

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
pre-commit install                 # optional: ruff and gitleaks on commit
```

## Checks before pushing

```bash
ruff check .
ruff format --check .
pytest
```

## Decisions

Architectural decisions are recorded as ADRs in `docs/adr/` (ADR-0001, ADR-0002, ...).
Propose a new ADR in the same PR as the change it justifies.

## Security

Never commit secrets. Report vulnerabilities privately, see [SECURITY.md](SECURITY.md).
