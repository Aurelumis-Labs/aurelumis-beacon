# Aurelumis Beacon: architecture

Jira: KAN-144 · Epic: KAN-105 · Decisions: [ADR-0001](adr/ADR-0001-stack-and-free-toolchain.md)

This document explains how Beacon is put together, how an event becomes an action, and how code gets from a laptop to a running system with security checks at every step. It has four diagrams, and each one is followed by an explanation.

**Reading the status.** Beacon is early. Diagrams show the target design. Where it matters, text and colours say what is **live** today (merged to `main` in KAN-106) and what is **planned**.

| Diagram | Question it answers |
|---|---|
| [1. System architecture](#1-system-architecture) | What are the parts and who talks to whom? |
| [2. Runtime flow](#2-runtime-flow) | What happens between a failed build and a comment on a PR? |
| [3. CI/CD and DevSecOps lifecycle](#3-cicd-and-devsecops-lifecycle) | Which checks run, when, and what blocks a merge? |
| [4. Deploy target and run modes](#4-deploy-target-and-run-modes) | How does one codebase run locally, on Azure and on Netlify? |

---

## 1. System architecture

```mermaid
flowchart LR
    subgraph SRC["Event sources"]
        GH["GitHub<br/>PR, workflow, deployment events"]
        ADO["Azure DevOps<br/>build, PR, release events"]
    end

    subgraph TRN["Transport"]
        K[("Kafka API<br/>Redpanda locally<br/>Event Hubs in Azure")]
    end

    subgraph CORE["Beacon core"]
        ING["Ingest service<br/>FastAPI consumer"]
        PG[("Postgres + pgvector<br/>events, audit log, embeddings")]
        subgraph GOVB["Governance boundary"]
            AG["Claude agent<br/>read-only by default"]
            MCP["MCP tools<br/>GitHub, Azure DevOps, Jira, Confluence"]
        end
        CON["Web console<br/>FastAPI, HTMX, Chart.js, SSE"]
    end

    subgraph ACT["Actions and audiences"]
        N8N["n8n<br/>route, notify, digest"]
        PRJ["PR and Jira comments<br/>Developers, QA"]
        GNG["Release go / no-go<br/>Managers"]
        DORA["DORA metrics<br/>Directors, VPs"]
    end

    subgraph AUTH["Identity"]
        IDP["Entra ID or GitHub OAuth<br/>group to role mapping"]
    end

    subgraph KB["Knowledge"]
        DOCS["ADRs and runbooks<br/>Markdown in the repo"]
    end

    GH -->|"webhook"| K
    ADO -->|"service hook"| K
    K -->|"consume"| ING
    ING -->|"persist"| PG
    DOCS -->|"chunk and embed"| PG
    PG -->|"events and RAG context"| AG
    AG <-->|"tool calls"| MCP
    AG -->|"findings"| N8N
    AG -->|"decisions"| PG
    N8N --> PRJ
    N8N --> GNG
    PG -->|"read"| CON
    CON --> DORA
    IDP -->|"sign in"| CON
```

### Explanation

**Sources and transport.** GitHub and Azure DevOps push events by webhook or service hook. Events land on Kafka before anything else touches them. That decouples receiving from processing, gives a replayable history, and keeps working if the agent is slow or down. Locally the broker is Redpanda, which is small and Kafka-compatible. In Azure it is the Event Hubs Kafka endpoint, so no brokers have to be run. The application only speaks the Kafka API, so the same code runs in both places. Topic layout is settled in KAN-107.

**Ingest and storage.** The ingest service is a FastAPI consumer. It validates each event, normalises GitHub and Azure DevOps payloads into one schema, and writes them to Postgres. Postgres also holds the pgvector embeddings of ADRs and runbooks, and the append-only audit log. One database keeps the footprint and the cost small. Azure AI Search was considered and rejected for that reason.

**Knowledge base.** ADRs and runbooks are Markdown in the repository. A job chunks and embeds them into pgvector, so the agent can cite the exact decision or runbook behind a recommendation.

**Agent and tools.** One Claude agent does the reasoning. It receives a failed event plus retrieved ADR and runbook passages, and it can call MCP tools to fetch more context from GitHub, Azure DevOps, Jira and Confluence. It is read-only by default. Multi-agent frameworks such as CrewAI are deferred, because one agent with good tools is easier to test and to govern.

**Governance boundary.** Everything inside the dashed boundary is constrained. Each write the agent could make (a Jira comment, a PR comment, a notification) maps to an approval tier from L0 to L5. Tiers L2 and above need a human approval. Every decision is written to the audit log with SOC 2 control tags. Build logs, PR text and Confluence pages are untrusted input. They reach the model as data and cannot trigger a tool call on their own. The tier definitions are the subject of ADR-0002, which is planned.

**n8n.** n8n only routes and notifies. It decides who hears about a finding, formats messages, and sends the digest. It makes no judgements, which keeps decision logic in tested Python and out of a visual workflow.

**Console and identity.** The web console reads from Postgres and shows live status over server-sent events, DORA charts and the audit trail. Sign-in uses Entra ID or GitHub OAuth, and group membership maps to a role, so each audience sees what it needs.

**Audiences.**

| Audience | Gets | Where |
|---|---|---|
| Developers, QA | Failure explanation with cited ADR or runbook | PR and Jira comments |
| Managers | Release go or no-go with the signals behind it | Console and digest |
| Directors, VPs | Deployment frequency, lead time, change failure rate, time to restore | Console DORA view |

---

## 2. Runtime flow

```mermaid
sequenceDiagram
    autonumber
    participant SRC as GitHub / Azure DevOps
    participant K as Kafka
    participant ING as Ingest service
    participant PG as Postgres + pgvector
    participant AG as Claude agent
    participant MCP as MCP tools
    participant GOV as Governance
    participant N8N as n8n
    participant H as Human approver
    participant OUT as PR / Jira / Console

    SRC->>K: Pipeline failed (webhook)
    K->>ING: Consume event
    ING->>ING: Verify signature, validate, normalise
    ING->>PG: Store event
    PG-->>AG: New failure to triage
    AG->>PG: Retrieve similar events, ADRs, runbooks (RAG)
    AG->>MCP: Fetch logs, diff, ticket context (read)
    MCP-->>AG: Context (treated as untrusted data)
    AG->>AG: Diagnose and draft recommendation
    AG->>GOV: Proposed action and tier
    alt Tier L0 or L1
        GOV->>PG: Write audit entry
        GOV->>N8N: Release action
    else Tier L2 or above
        GOV->>H: Request approval
        H-->>GOV: Approve or reject
        GOV->>PG: Write audit entry (decision, approver)
        GOV->>N8N: Release action if approved
    end
    N8N->>OUT: Comment, notify, update console
    OUT-->>PG: Delivery result
```

### Explanation

1. **Receive.** The source sends a webhook. The receiver acknowledges quickly and publishes to Kafka, so a slow downstream never makes GitHub retry or time out.
2. **Validate.** The ingest service checks the webhook signature, validates the payload against a schema and normalises it. Anything that fails is rejected and logged, not stored.
3. **Store and trigger.** The event is written to Postgres, which also marks it as needing triage.
4. **Retrieve.** The agent pulls similar past failures and the most relevant ADR and runbook passages from pgvector. This grounds the answer in the project's own decisions instead of general advice.
5. **Gather context.** The agent calls MCP tools for build logs, diffs and ticket details. All of that content is untrusted. It is passed as data, and it cannot grant itself new permissions or trigger actions.
6. **Propose.** The agent produces a diagnosis and a proposed action, and the governance layer assigns the action a tier.
7. **Decide.** Low tiers are released automatically. Tier L2 and above wait for a human. In both cases an audit entry records what was proposed, who approved it and when.
8. **Act.** n8n delivers the comment or notification and the console updates. The delivery result is written back, so the audit trail covers what actually happened.

Failure handling: if the agent or an MCP tool fails, the event stays in Postgres and is retried. Kafka retention allows replay, so nothing is lost while the agent is down.

---

## 3. CI/CD and DevSecOps lifecycle

```mermaid
flowchart TD
    subgraph PLAN["Plan"]
        P1["Jira story first<br/>labels and estimate"]
        P2["ADR for each decision"]
        P3["Threat model<br/>OWASP Threat Dragon"]
    end

    subgraph CODE["Code, on the laptop"]
        C1["Branch feature/KAN-n"]
        C2["pre-commit<br/>Ruff, Gitleaks"]
        C3["Local ruff and pytest"]
    end

    subgraph PR["Pull request gates"]
        direction TB
        G1["CI test<br/>ruff check, ruff format, pytest, 90 percent coverage"]
        G2["CodeQL<br/>python and actions"]
        G3["Gitleaks<br/>full history"]
        G4["pip-audit"]
        G5["Dependency review"]
        G6["Planned SAST and quality<br/>Semgrep, Bandit, SonarQube Cloud"]
        G7["Planned IaC and Dockerfile<br/>Bicep linter, PSRule, Checkov, Hadolint"]
        G8["Planned AI tests<br/>promptfoo prompt-injection suite"]
    end

    RULE{"Ruleset on main<br/>required checks green?"}

    MERGE["Squash merge to main"]

    subgraph BUILD["Build and supply chain, planned"]
        B1["Build container image"]
        B2["Syft SBOM"]
        B3["Trivy image scan"]
        B4["Cosign keyless signature<br/>and build attestation"]
    end

    subgraph DEPLOY["Deploy, planned"]
        D1["Select target<br/>azure, netlify or both"]
        D2["Azure sign-in with OIDC<br/>no stored cloud secrets"]
        D3["Bicep what-if and cost check"]
    end

    subgraph VERIFY["Post-deploy verification, planned"]
        V1["OWASP ZAP baseline and API scan"]
        V2["Nuclei"]
        V3["Schemathesis and Playwright smoke"]
    end

    subgraph OPS["Operate and feed back"]
        O1["OpenTelemetry, Prometheus, Grafana<br/>Azure Monitor"]
        O2["Dependabot weekly<br/>weekly security schedule"]
        O3["OpenSSF Scorecard"]
    end

    P1 --> P2 --> P3 --> C1
    C1 --> C2 --> C3 -->|"git push"| PR
    G1 & G2 & G3 & G4 & G5 & G6 & G7 & G8 --> RULE
    RULE -->|"no"| C1
    RULE -->|"yes"| MERGE
    MERGE -->|"Security workflow reruns on main"| BUILD
    B1 --> B2 --> B3 --> B4 --> D1
    D1 --> D2 --> D3 --> V1
    V1 --> V2 --> V3 --> O1
    O1 --> O2 --> O3 -->|"new findings become stories"| P1

    classDef live fill:#d9f2e6,stroke:#1a7f4b,color:#0b3d25
    classDef planned fill:#f3f3f3,stroke:#8a8a8a,color:#333,stroke-dasharray: 4 3
    class P1,P2,C1,C2,C3,G1,G2,G3,G4,G5,RULE,MERGE,O2 live
    class P3,G6,G7,G8,B1,B2,B3,B4,D1,D2,D3,V1,V2,V3,O1,O3 planned
```

Green boxes are live on `main` today. Grey boxes are planned.

### Explanation

**Plan.** Work starts as a Jira story with labels and an estimate, and each significant decision gets an ADR. Both are live. The threat model, built with OWASP Threat Dragon, is planned and will cover the agent and the prompt-injection paths first.

**Code.** Changes are made on a `feature/KAN-n` branch. The repository ships a pre-commit config that runs Ruff and Gitleaks before a commit is created, which catches secrets before they ever reach GitHub. Developers also run `ruff` and `pytest` locally. Pre-commit is optional per developer. The server-side gates below are what actually enforce the rules.

**Pull request gates.** These run on every pull request in parallel:

| Gate | Tool | What it catches | Status |
|---|---|---|---|
| CI test | Ruff, pytest | Style, lint, bugs, coverage below 90 percent | Live |
| SAST | CodeQL for Python and for GitHub Actions workflows | Injection, unsafe patterns, risky workflow permissions | Live |
| Secrets | Gitleaks over full history | Keys and tokens in any commit | Live |
| Dependencies | pip-audit | Known vulnerabilities in requirements | Live |
| Dependency review | GitHub action | Risky packages introduced by the PR | Live |
| Extra SAST and quality | Semgrep OSS, Bandit, SonarQube Cloud | Additional rule sets and quality gate | Planned |
| IaC and Dockerfile | Bicep linter, PSRule for Azure, Checkov, Hadolint | Misconfigurations before deploy | Planned, with the Dockerfile and Bicep |
| AI safety | promptfoo | Prompt-injection and tool-misuse regressions | Planned, with the triage agent |

GitHub also scans for secrets on push (push protection) and raises Dependabot alerts independently of the workflows.

**The merge gate.** A ruleset on `main` requires a pull request and requires the checks `test`, `codeql (python)`, `codeql (actions)`, `gitleaks` and `pip-audit` to pass. Force pushes are blocked. If a gate fails, the author fixes it on the branch. Merges are squash merges, so history is one commit per story.

**Build and supply chain (planned).** Once a Dockerfile exists, the pipeline builds the image, creates an SBOM with Syft, scans the image with Trivy, and signs it with Cosign using keyless signing tied to the workflow identity. A GitHub build attestation links the image to the commit that produced it. Anyone can then verify that an image came from this repository.

**Deploy (planned).** The deploy workflow takes a `target` of `azure`, `netlify` or `both`. For Azure it signs in with OIDC, so there are no long-lived cloud credentials in GitHub secrets. It runs a Bicep what-if and a cost check before changing anything. See diagram 4.

**Post-deploy verification (planned).** Against the running system the pipeline runs OWASP ZAP (baseline and API scan) and Nuclei for dynamic findings, Schemathesis to fuzz the API from its OpenAPI schema, and a Playwright smoke test of the console. The same smoke test runs against the demo export so demo mode does not rot.

**Operate and feedback.** OpenTelemetry, Prometheus and Grafana show how the system behaves, with Azure Monitor added when deployed. Dependabot opens weekly update PRs, the Security workflow runs weekly on a schedule, and OpenSSF Scorecard grades the repository's supply-chain posture. New findings become Jira stories, which closes the loop.

**Why these tools.** Everything on the critical path is open source or a permanent free tier. Vendor tools such as Snyk stay optional second opinions, so a free-tier change cannot break the pipeline. Burp Suite was rejected because its free edition has no automated scanner. StackHawk was not relied on because sources disagreed about its free tier.

**Cost control.** Workflows use read-only permissions by default. The CodeQL job is the only one with `security-events: write`. Workflows run on pull requests, on `main` and weekly, and Netlify deploys are on demand because its free plan shares one credit pool.

---

## 4. Deploy target and run modes

```mermaid
flowchart TD
    START["Run deploy workflow<br/>workflow_dispatch, input target"] --> T{"target?"}

    T -->|"azure"| A1
    T -->|"netlify"| N1
    T -->|"both"| A1
    T -->|"both"| N1

    subgraph AZ["Azure, mode azure"]
        A1["Sign in with OIDC"] --> A2["Bicep what-if and cost check"]
        A2 --> A3{"Approve cost and changes?"}
        A3 -->|"yes"| A4["Deploy<br/>Container Apps, Event Hubs, Postgres,<br/>Key Vault, managed identity"]
        A4 --> A5["Smoke test and ZAP"]
    end

    subgraph NL["Netlify, mode demo"]
        N1["Export sample-data console<br/>static files"] --> N2["Playwright smoke test"]
        N2 --> N3["Deploy to Netlify"]
    end

    subgraph LOC["Laptop, mode local"]
        L1["docker compose up<br/>Redpanda, Postgres, Beacon"]
    end

    A3 -->|"no"| STOP["Stop, nothing changed"]
```

### Explanation

Beacon reads one environment variable, `BEACON_MODE`, and runs in one of three modes. The `/health` endpoint reports the active mode, and an invalid value stops start-up.

| Mode | Where it runs | What runs | Auth and data |
|---|---|---|---|
| `local` | Docker Compose on a laptop | Full stack: Redpanda, Postgres, ingest, agent, console | Local test data, developer credentials |
| `azure` | Azure Container Apps | Full stack with Event Hubs Kafka endpoint, managed Postgres, Key Vault | Entra ID or GitHub OAuth, managed identity, real events |
| `demo` | Netlify static hosting | Static console with sample data only | No Kafka, Postgres, LLM, sign-in or real data |

**Why `demo` exists.** A public link should not need a running backend, a database or an API budget. The demo is an export of the console with fixed sample data, so it is safe to publish and costs nothing to host. Azure Static Web Apps is the fallback host if Netlify credits run out.

**Deploy rules.**
- The target is an explicit input, never inferred. `both` runs both paths.
- Azure deploys are on demand. A what-if shows the resource changes and a cost check shows the expected spend before anything is created, because a running Azure stack has a real monthly cost.
- Netlify deploys are on demand too. Its free plan has one monthly credit limit shared by every project on the account, so an automatic deploy per commit could pause unrelated sites.
- Azure authentication uses OIDC, and Netlify uses a token stored as a repository secret. That token is the one long-lived secret in the design and is recorded as a risk in ADR-0001.

**Rough Azure cost (Canada Central, retail prices, estimate).** A demo-only session of about 20 hours a month is roughly 5 to 15 USD. Always-on is roughly 40 to 130 USD a month. The Postgres price was not confirmed from the pricing API and two meters need confirming, so treat these as order-of-magnitude figures until the cost check in KAN-113 runs.

---

## Well-Architected mapping

| Pillar | How the design addresses it |
|---|---|
| Reliability | Kafka buffering and replay, retries on agent failure, health endpoint, three independently testable modes |
| Security | OIDC, Key Vault, managed identity, signed images, SBOMs, CodeQL, Gitleaks, ZAP, read-only agent, approval tiers, audit log, untrusted-input handling |
| Cost Optimization | Free and open-source tools, on-demand deploys, demo mode for public access, pre-deploy cost check |
| Operational Excellence | Everything as code (Bicep, workflows), ADRs, Jira-first flow, required checks, OpenTelemetry |
| Performance Efficiency | Event-driven ingest, one database for events and vectors, server-rendered console with live updates over SSE |

Each pillar gets its own ADR as the matching stories land.

## Related

- [ADR-0001: stack and zero-cost toolchain](adr/ADR-0001-stack-and-free-toolchain.md)
- [ADR index](adr/README.md)
- [Contributing](../CONTRIBUTING.md) and [Security policy](../SECURITY.md)
