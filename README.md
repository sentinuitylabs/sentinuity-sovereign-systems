<p align="center"><img src="assets/release/sl100/social-preview.png" alt="Sentinuity Labs SL100 research preview: the gold SL mark with a violet-to-teal lattice. One foundation. Many minds. Paper only, no live trading, no signals." width="860"></p>

# Sentinuity | Sovereign Systems

**Build locally. Research collectively. Validate with evidence.**

Sentinuity is an experimental, local-first framework for market-research software. It studies how to observe markets, simulate execution on paper, handle bad data and make research decisions that other people can check. It is a software research project. It is not a trading service, a signal feed, a fund, an investment opportunity or a source of recommendations.

> **Paper and research only.** This repository's supported releases contain no real-money execution, no custody, no pooled funds and no trade signals. No profitability is claimed. See [research boundaries](docs/RESEARCH_BOUNDARIES.md).

## SL104 — Unified Research Ecosystem (offline developer preview)

Explore the new Gold Path lifecycle model: select components, plan a zero-spend observation illustration, simulate a scout schedule and generate a deterministic report. [Try the offline preview and read what changed](docs/SL104_RELEASE_NOTES.md) · [Architecture](docs/SL104_UNIFIED_ARCHITECTURE.md). The installed private HP runtime is not distributed; the public preview generates synthetic events only. No operational qualification or unattended readiness is claimed.

## SL103 — Connected Architecture (developer preview)

The 13 December 2026 source update adds experimental [Research Foundry R3](research-foundry/), [Hive Ops R1.1](hive-ops/) and the [Genesis development prototype](genesis/), alongside paid-provider opt-in safeguards in the historical framework. Read the [SL103 release notes](docs/SL103_RELEASE_NOTES.md) and [third-party notices](docs/SL103_THIRD_PARTY.md). Genesis installation steps are simulated; no cross-platform installer is available. The maintainer’s private launcher/dashboard integration and Multi-Market Terminal are not distributed here. No claim of unattended reliability or financial performance is made.

## SL100 research preview: start here

The SL100 research preview is the supported, runnable part of this repository. It is three self-contained folders that need only Python 3.10 or newer: no installer, account, API key, wallet or network connection.

| Folder | What you can do with it |
|---|---|
| [`research-commons/`](research-commons/) | **New.** Write a paper-trading rule set as JSON, replay it offline against deterministic synthetic markets, compare it with a random-entry baseline, and submit it. CI re-runs your replay and checks that your published result reproduces exactly |
| [`paper-research/`](paper-research/) | Evidence integrity for paper runs: one evidence record per simulated close, reconciliation, crash-recovery tests, idea-to-map prototype (synthetic data) |
| [`paper-evidence/`](paper-evidence/) | The original offline evidence lab and Substrate fixture heatmap |

### Quickstart (about one minute)

```bash
git clone https://github.com/sentinuitylabs/sentinuity-sovereign-systems.git
cd sentinuity-sovereign-systems/research-commons
python3 -m commons quickstart      # verifies fixtures, replays the example rule sets, checks the results reproduce
python3 tests/run_all.py           # 28 tests: validation, fail-closed data handling, network isolation, reproducibility
```

Expected last line of the quickstart: `QUICKSTART PASS`. On Windows, use `py` instead of `python3`. The commands use only the standard library; they were run on Linux with Python 3.11, 3.12 and 3.13, and CI runs them on every pull request. Windows and macOS have not been tested by us yet. If you try them, please report what happens.

The other two folders have their own quickstarts: [`paper-research/QUICKSTART.md`](paper-research/QUICKSTART.md) and [`paper-evidence/README.md`](paper-evidence/README.md). Full instructions: [docs/SL100_SETUP.md](docs/SL100_SETUP.md).

## What SL100 is

SL100 is the project's 12 December 2026 milestone. On the maintainer's own Ubuntu machine it added a guided desktop launcher, continuous Solana market observation (with no positions) and an installation verifier. **That internal runtime is not published here.** It depends on the maintainer's private, owner-signed configuration, and it has not been tested as a public install. What is public, and what is internal only, is set out in [docs/SL100_STATUS.md](docs/SL100_STATUS.md).

| | Internal (maintainer's machine) | In this repository |
|---|---|---|
| Guided launcher and readiness checks | Working on one machine; installation check 60 pass, 3 warnings, 0 fail (an install check, not a trading qualification) | Not published |
| Solana market observation | Ran continuously on 12 Dec with zero positions | Not published |
| Simulated (paper) execution | Qualification still outstanding | Synthetic replays only (`research-commons/`, `paper-research/`) |
| Wallet intelligence, Substrate, equities | Not implemented or not configured | Roadmap only |
| Rule-set research and reproducibility | — | **Runnable and tested** |

## Research together

Developers, quantitative researchers, data engineers, security reviewers, designers and writers are welcome. You can:

- **propose a rule set**: a hypothesis, a falsification test and a JSON rule set, with the replay result committed next to it. See [docs/RULESET_RESEARCH.md](docs/RULESET_RESEARCH.md);
- **publish a negative result**: a rule that fails its own test is a useful finding;
- **improve the engine**: better cost and slippage models, new synthetic regimes, new features, tests;
- **review the code**, challenge an assumption or reproduce a result.

**Don't take our word for it.** Examine the source, question the assumptions, reproduce the evidence. Reading the code, or asking an AI assistant to review it, does not by itself make software safe; testing and independent review are part of the work.

Participation is optional and self-directed. There is no payment, employment, ownership interest or return of any kind, and you never need a broker account, a wallet, real funds or access to our private systems. Read [CONTRIBUTING.md](CONTRIBUTING.md) and the [code of conduct](CODE_OF_CONDUCT.md) first.

![The Research Commons loop: hypothesis, rule set, validate, replay, verify, review](assets/release/sl100/research-loop.png)

## The rest of this repository (historical framework)

The `core/`, `services/`, `ui/`, `wallets/`, `launch/` and `tools/` folders are the earlier Windows-era trading-research framework (releases v2.0.0 to v2.2.0). They are kept for transparency and history. **They are not part of the SL100 research preview and are not supported for new users.** The framework contains code written for live operation. In this checkout real transaction signing and submission are replaced by a hard stub, and CI checks that the stub stays in place. Older tags do not have that protection. Do not configure credentials or private keys for it. See [LEGACY_SCOPE.md](LEGACY_SCOPE.md).

`baseline-strength/` is an unrelated web project that shares this repository and is not part of the research preview.

## Security, licence and limitations

- Report vulnerabilities privately: see [SECURITY.md](SECURITY.md). Never post secrets, keys or wallet details in an issue.
- This repository is licensed under the **Apache License 2.0** ([LICENSE](LICENSE)). Paper-only is the scope of what this project releases and supports. It is not an extra restriction on the rights the licence grants. The licence does not grant rights to the Sentinuity Labs name or marks beyond what it states.
- This is experimental software and may contain defects or produce inaccurate results. Simulated results are hypothetical, depend on their assumptions, use synthetic data and do not show what would happen in a real market. Nothing in this repository is financial product advice or a recommendation to buy, sell or hold anything. The project does not arrange or execute transactions for anyone.
- Independent project, not affiliated with or endorsed by the Solana Foundation, Jupiter, Canonical, GitHub, Anthropic, OpenAI or Google.
