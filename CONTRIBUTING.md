# Contributing to Aurelumis Beacon

Thanks for your interest in Beacon. Contributions of all sizes are welcome —
documentation fixes, tests, bug reports, and features.

## For external contributors (start here)

1. **Find something to work on.** Browse issues labelled
   [`good first issue`](https://github.com/Aurelumis-Labs/aurelumis-beacon/labels/good%20first%20issue)
   or [`help wanted`](https://github.com/Aurelumis-Labs/aurelumis-beacon/labels/help%20wanted).
   For anything non-trivial, open an issue first (or comment on an existing one) so
   we can agree on the approach before you invest time.
2. **Fork** the repository and create a branch: `feature/short-description`
   (for example `feature/version-endpoint`).
3. **Make your change** with tests, and keep it focused — one logical change per PR.
4. **Run the checks locally** (see below) so CI passes on the first try.
5. **Open a pull request** using the template. Reference the issue it closes
   (`Closes #123`) and describe what changed and why.
6. A maintainer reviews it. CI and security checks must be green before merge.

By contributing, you agree your contributions are licensed under the repository's
[LICENSE](LICENSE) (Apache-2.0).

## Local setup

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
pre-commit install                 # optional: ruff and gitleaks on commit
```

## Checks before pushing

CI runs these on every PR — run them locally first:

```bash
ruff check .
ruff format --check .
pytest                             # coverage must stay >= 90%
```

## Internal workflow (maintainers)

Maintainers track work in Jira (project `KAN`). Internal branches are named
`feature/<JIRA-ID>` (e.g. `feature/KAN-107`) and commits use a conventional prefix
with the key in the subject: `feat(ingest): add webhook receiver (KAN-121)`.
External contributors do **not** need a Jira key — reference the GitHub issue instead.

## Architecture decisions

Significant decisions are recorded as ADRs in [`docs/adr/`](docs/adr/). If your change
involves a design choice, propose a short ADR in the same PR as the change it justifies.

## Security

Never commit secrets. Report vulnerabilities privately — see [SECURITY.md](SECURITY.md).

## Code of conduct

Be respectful and constructive. This project follows the
[Contributor Covenant](CODE_OF_CONDUCT.md).
