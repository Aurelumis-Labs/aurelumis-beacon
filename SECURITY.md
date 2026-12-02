# Security Policy

## Reporting a vulnerability

Please do not open a public issue for security problems.

Use GitHub's private vulnerability reporting: go to the **Security** tab of this
repository and choose **Report a vulnerability**. Include the affected version or
commit, reproduction steps and the impact you see.

You can expect an acknowledgement within a few days. This is a personal portfolio
project, so there is no formal SLA or bug bounty.

## Supported versions

Only the latest commit on `main` is supported.

## Our own controls

Secret scanning with push protection, Gitleaks, CodeQL, dependency review,
Dependabot and pip-audit run on this repository. See
[ADR-0001](docs/adr/ADR-0001-stack-and-free-toolchain.md) for the full toolchain.
