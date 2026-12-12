# Contributing to Sentinuity

Thank you for helping. Contributions are optional and self-directed: there are no required hours, assigned tasks, trials or payment, and you can stop whenever you like. Contributing gives no right to compensation, employment, equity or returns.

## Where to start

| You want to… | Go to |
|---|---|
| Propose or test a trading-rule hypothesis on paper | [`research-commons/`](research-commons/) and [docs/RULESET_RESEARCH.md](docs/RULESET_RESEARCH.md) |
| Publish a negative or inconclusive result | [`research-commons/findings/`](research-commons/findings/) |
| Improve the replay engine, data models or tests | `research-commons/commons/` (tests required) |
| Improve evidence integrity tooling | [`paper-research/`](paper-research/) |
| Fix documentation, accessibility or design | Any `*.md` file or `assets/` |
| Report a security issue | **Not an issue.** See [SECURITY.md](SECURITY.md) |

The historical framework (`core/`, `services/`, `ui/`, `wallets/`, `launch/`, `tools/`) is not accepting feature work; see [LEGACY_SCOPE.md](LEGACY_SCOPE.md). Fixes that make it safer or clearer are welcome.

## Submitting a rule set

1. Fork, then create `research-commons/rulesets/community/<your-handle>/<rule-id>.json`.
2. From `research-commons/`, run:
   ```bash
   python3 -m commons validate rulesets/community/<you>/<rule-id>.json
   python3 -m commons replay rulesets/community/<you>/<rule-id>.json --out results/community/<you>/<rule-id>.result.json
   python3 tests/run_all.py
   ```
3. Add a finding at `research-commons/findings/<you>-<rule-id>.md` from the template.
4. Open a pull request and complete the checklist. CI re-runs your replay; the result must reproduce exactly.

## Rules for every contribution

1. **Paper only.** No code that places, signs or submits orders, handles private keys or seed phrases, connects to wallets or brokers, or reaches the network from the research engine.
2. **No secrets or personal data.** Never commit credentials, keys, wallet exports, databases, raw logs, personal information or anything you don't have the right to share.
3. **Evidence over claims.** Behavioural changes need a test or a reproducible replay. Write-ups must state limitations and how many variants you tried.
4. **No promotion.** No signals, price targets, token promotion, referral links or investment talk in code, docs, issues or discussions.
5. **Licence.** By contributing you agree your contribution is licensed under Apache-2.0 (section 5 of the licence), and that you have the right to contribute it.

## Review

Maintainers review for scope, safety, reproducibility and clarity. A merge means "reproducible and well documented", not "endorsed", "profitable" or "suitable for trading". Maintainers may decline contributions that fall outside the [research boundaries](docs/RESEARCH_BOUNDARIES.md).
