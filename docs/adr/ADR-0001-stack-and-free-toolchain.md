# ADR-0001: Technology stack and zero-cost DevSecOps toolchain for Aurelumis Beacon

- **Status:** Proposed
- **Date:** 2026-12-02
- **Deciders:** Avinash Padaki
- **Jira:** KAN-106 (story: Repo, CI and security baseline), epic KAN-105
- **Supersedes:** none

## 1. Context

Aurelumis Beacon is a governed DevOps intelligence application. It receives pipeline, pull request and deployment events from GitHub and Azure DevOps, triages failures with an LLM agent grounded in the team's own ADRs and runbooks, and presents the results to different audiences:

| Audience | What they need |
|---|---|
| Developers and QA | Failure cause, suggested fix, flaky-test signal, in the PR or Jira |
| Engineering managers | Release go/no-go, weekly digest, approvals |
| Directors and VPs | DORA metrics (deployment frequency, lead time, change failure rate, time to restore) |

Constraints:

1. **Zero licence cost.** Open-source tools and permanent free tiers only. Anything with a trial or a retired free tier is excluded from the critical path.
2. **Public repository.** `Aurelumis-Labs/aurelumis-beacon` is public. This unlocks free GitHub code scanning and free tiers that are unlimited for public code.
3. **Local-first.** The whole system must run with `docker compose up` at no cost. Azure deployment is a later, budget-capped step.
4. **Governed by design.** The agent is read-only by default. Any write action passes through approval tiers (L0 to L5).
5. **Well-Architected.** The design must be assessable against all five Azure Well-Architected Framework pillars.
6. **Portfolio value.** The project must demonstrate the full DevSecOps loop, not only the application.

## 2. Decision drivers

- Fit with existing skills (Python, Azure DevOps, GitHub Actions, MCP server).
- No cost to build, test, scan and demo.
- Replayable, auditable event history.
- Small enough operating surface for one engineer.
- Every component testable in CI.

## 3. Decision

| Concern | Decision |
|---|---|
| Language | Python 3.12+ |
| API and console | FastAPI, Jinja templates, HTMX, Chart.js, Server-Sent Events for live updates |
| Event backbone | Kafka API. Redpanda (or Apache Kafka) in Docker locally. Azure Event Hubs Kafka endpoint in the cloud |
| Orchestration | n8n for routing, notifications and the weekly digest only. Business logic lives in the Python service |
| Agent | One Claude agent with MCP tools and structured output. No multi-agent framework in v1 |
| Knowledge (RAG) | PostgreSQL with pgvector. Sources: ADRs, runbooks, Confluence exports, past incidents |
| Data store | PostgreSQL |
| Dashboards | Beacon console for role views. Grafana OSS for engineering dashboards |
| Authentication | Microsoft Entra ID or GitHub OAuth. Directory groups map to roles. No local passwords |
| Hosting | Selectable deploy target (see 3.2): local Docker Compose, Azure Container Apps (full stack), or Netlify (static demo mode). Azure scales to zero and has budget alerts |
| Infrastructure as code | Bicep |
| CI/CD | GitHub Actions with OIDC to Azure. No stored cloud secrets |
| Observability | OpenTelemetry, Prometheus, Grafana OSS. Azure Monitor basic tier when deployed |

### 3.1 Free DevSecOps toolchain

| Stage | Tools |
|---|---|
| Plan | Jira free, Confluence free, ADRs, OWASP Threat Dragon |
| Code | pre-commit, Ruff, Gitleaks |
| SAST | CodeQL (free on public repos), Semgrep OSS, Bandit, SonarQube Cloud free plan |
| Dependencies | Dependabot, pip-audit, OSV-Scanner. Snyk free plan optional, second opinion only |
| Secrets | Gitleaks, GitHub secret scanning |
| Container | Hadolint, Trivy, Syft (SBOM), Cosign keyless signing, GitHub build attestations |
| IaC | Bicep linter, PSRule for Azure, Checkov |
| DAST | OWASP ZAP baseline and API scan, Nuclei |
| Test | pytest, Testcontainers, Schemathesis, Playwright (console smoke tests), promptfoo for prompt-injection tests |
| Supply chain posture | OpenSSF Scorecard |

### 3.2 Run modes and selectable deploy target

Beacon runs in one of three modes, chosen by configuration (`BEACON_MODE`). The deploy workflow takes a `target` input, so the owner picks where each release goes.

| Mode | What runs | Deploy target | Typical cost |
|---|---|---|---|
| `local` | Full stack with Docker Compose (Redpanda, Postgres, n8n, Grafana, app) | Developer machine | $0 |
| `azure` | Full stack: Container Apps, Event Hubs (Kafka endpoint), Postgres, Key Vault, managed identity | Azure | Pay as you go, budget-capped, torn down after demos |
| `demo` | Console with built-in sample data, exported as a static site. No Kafka, Postgres, LLM, authentication or real data | Netlify (or Azure Static Web Apps) | Free plan |

Rules:

1. **Netlify never hosts the real application.** Netlify serves static sites and serverless functions. Beacon needs a long-running API, a Kafka consumer, Postgres and an SSE stream, so only `demo` mode can go there.
2. **The deploy workflow selects the target.** `workflow_dispatch` input `target` accepts `azure`, `netlify` or `both`. The Azure job uses OIDC and a protected environment with approval. The Netlify job runs only the static export.
3. **Demo mode holds no secrets and no real data.** The build is checked in CI to confirm that it contains no API keys, endpoints or tokens.
4. **The Netlify credential is a secret.** It is a scoped token stored as an environment-protected GitHub secret, rotated on a schedule, and used by the Netlify job only. This is the one place the "no stored secrets" goal does not hold, and it is accepted because the token can only deploy a static demo.
5. **Deploys are on demand, not on every merge.** Netlify's free plan shares one credit pool across all projects in the account, including the portfolio site, so demo deploys must not exhaust it. Azure Static Web Apps is the fallback demo host if credits become a constraint.
6. **Demo mode is tested in CI.** A Playwright smoke test runs against the exported site so the mode does not rot.

## 4. Alternatives considered

### 4.1 DAST and SAST vendors

- **Burp Suite.** The free Community edition is a manual testing toolkit without an automated scanner. The CI-capable Burp Suite DAST is a paid product. Rejected for the pipeline.
- **StackHawk.** Sources disagreed on 2026-12-02 about whether a free tier still exists. Not relied on. OWASP ZAP is used instead and is already proven in the Aurelumis portfolio pipeline.
- **Snyk.** The free plan limits tests on private repositories, and the published limits differed between Snyk pages. Because Beacon is public, usage is not metered, but it is kept optional so the pipeline never depends on a vendor quota.
- **SonarQube Cloud.** The free plan allows private projects up to 50k lines of code and unlimited public code. Accepted as an additional quality gate, not the only SAST engine.

### 4.2 Event backbone

- **Kafka API (chosen)** gives decoupling, replay and an audit trail, and it is a recognised skill for the target roles. Redpanda locally keeps the footprint small. Event Hubs provides the Kafka endpoint in Azure without running brokers.
- **Direct webhooks to the database** is simpler, but loses replay and back-pressure handling.
- **Azure Service Bus** fits queues better than an event log and is less portable.

### 4.3 Orchestration and agents

- **n8n for plumbing only (chosen).** Keeping logic in tested Python code avoids untestable workflow sprawl.
- **n8n as the core** was rejected because workflow JSON is hard to unit test and review.
- **CrewAI or another multi-agent framework** was deferred. A single agent with tools covers failure triage. A multi-agent split (triage, governance reviewer, cost reviewer) is revisited after the first demo, in a new ADR.

### 4.4 Vector store

- **pgvector (chosen)** keeps one database for events and embeddings, runs locally for free, and keeps operations simple.
- **Azure AI Search** has stronger managed retrieval, but it is a paid service and is harder to run locally.

### 4.5 Dashboards and front end

- **Grafana OSS (chosen)** over Power BI: open source, runs locally, no licence.
- **HTMX with Jinja (chosen)** over React: one language, no Node build chain, simpler to scan. React remains an option if the console outgrows it.

### 4.6 Language

- **Python (chosen).** Same language as the existing MCP server, with mature FastAPI, Kafka, MCP and Anthropic SDKs.
- **TypeScript or Go** were rejected because they add a second language without a clear benefit.

## 5. Well-Architected Framework mapping

| Pillar | How this decision supports it | Open items |
|---|---|---|
| Security | OIDC, Key Vault, managed identity, signed images, SBOMs, CodeQL, Gitleaks, ZAP, read-only agent with approval tiers, audit log | Threat model for prompt injection, private endpoints in Azure |
| Reliability | Kafka replay, idempotent consumers, dead-letter topic, LLM fallback and retry | RTO and RPO targets, health probes |
| Cost optimization | Free toolchain, local-first, scale to zero, per-run token and log-size budgets | Azure budget alerts, cost-per-triage metric |
| Operational excellence | Jira-first workflow, ADRs, Bicep, GitHub Actions, runbook for Beacon itself | Rollback path, structured logging |
| Performance efficiency | Event-driven consumers that scale on lag, caching of repeated log patterns | Latency targets, retrieval quality evaluation |

Each pillar gets its own ADR as the matching story is built.

## 6. Security considerations

- Build logs, pull request text and Confluence content are **untrusted input**. They are passed to the model as data, never as instructions, and cannot trigger tool calls on their own.
- The agent is read-only by default. Every write action (Jira, PR comment, notification) is mapped to an approval tier, and tiers L2 and above require a human approval.
- Secrets live in Key Vault (cloud) or an ignored `.env` file (local). No secrets are committed, and Gitleaks runs in CI and as a pre-commit hook.
- Every agent decision is written to an append-only audit log with SOC 2 control tags.
- Container images are signed and ship with an SBOM and build provenance.

## 7. Consequences

**Positive**
- The whole loop (build, scan, test, sign, deploy, observe) is demonstrable at no licence cost.
- The same repository doubles as a worked Well-Architected example.
- Kafka replay lets triage and DORA metrics be recomputed from history.

**Negative**
- Running Kafka (even Redpanda) locally adds operational weight. Mitigated by Docker Compose and a documented minimal profile.
- Free-tier terms can change. Mitigated by keeping every vendor tool optional and by using open-source scanners as the gate.
- HTMX and Jinja limit rich front-end interactions. Acceptable for v1.
- Azure hosting is not free. Mitigated by local-first delivery, scale to zero and a budget alert before any deployment.
- Three run modes add build and test surface. Mitigated by testing each mode in CI and keeping `demo` mode a thin layer over the same templates.
- The Netlify deploy token is a stored secret. Mitigated by scoping it to the demo site, protecting the environment and rotating it.

## 8. Risks

| Risk | Mitigation |
|---|---|
| Prompt injection through logs or PR text | Treat as data, structured output, no autonomous writes, injection tests in CI |
| LLM cost growth | Token budgets per run, log truncation, cost-per-triage metric |
| Scope creep from the toolchain | Seven phased stories, each with a demo and acceptance criteria |
| Free-tier changes | Open-source tools gate the pipeline, vendor tools stay optional |

## 9. Validation

This decision is validated when:

1. `docker compose up` brings up the full stack locally.
2. The CI pipeline runs lint, tests, CodeQL, Gitleaks, Trivy, IaC checks and ZAP against the running app, and all pass.
3. The first triage demo posts a cited explanation for a failed build.
4. A Well-Architected review run against the finished design finds no unresolved high-severity items.

## 10. Review

Revisit this ADR after the first working demo (story 3), and whenever a free-tier term changes.
