# Security policy

## Reporting a vulnerability

Please report security problems **privately** using GitHub's private vulnerability reporting:

**https://github.com/sentinuitylabs/sentinuity-sovereign-systems/security/advisories/new**

Include what you found, how to reproduce it, and its impact. Please do not open a public issue or discussion for security problems, and do not include real secrets in your report. Describe them, or redact them.

We aim to acknowledge reports within 7 days. This is a small, volunteer-run research project: there is no bug bounty and no payment for reports.

## In scope

- `research-commons/`, `paper-research/`, `paper-evidence/` (the supported research preview), including ways to escape the network guard, bypass validation or forge a reproducible result.
- The live-submission stub in `services/live_trading.py` and the CI check that protects it.
- Secrets, personal data or private infrastructure details accidentally present in the repository or its history.

## Out of scope

- The historical framework's behaviour when someone deliberately removes the stub or configures their own credentials. It is unsupported ([LEGACY_SCOPE.md](LEGACY_SCOPE.md)).
- Third-party services, exchanges and data providers.

## If you find a secret

Tell us privately. Rotate it if it is yours. We will remove it from the current tree and coordinate any history remediation with you. History is never force-rewritten without coordination.
