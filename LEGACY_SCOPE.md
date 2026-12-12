# Historical framework: scope and status

The folders `core/`, `services/`, `ui/`, `wallets/`, `launch/` and `tools/` (and the root-level release notes from 2026) are the **historical Sentinuity framework**: a Windows-era trading-research system released as v2.0.0–v2.2.0.

## Status

- **Unsupported for new users** and not part of the SL100 research preview.
- Kept public for transparency, history and code review.
- No new features. Safety and clarity fixes are welcome.

## Live-trading code

The framework was written to support live operation as well as paper mode, and it contains code for reading a private key and building and submitting Solana transactions.

- **In this checkout** (since 2 October 2026), `services/live_trading.py` ends with a hard stub that replaces every signing and submission function with one that refuses ("public_github_paper_only_live_submission_stubbed"). CI (`tools/public_boundary_check.py`) fails if the stub is removed, weakened or overridden.
- **Older tags and commits** (v2.0.0 to v2.2.0) are still reachable in Git history **and do not all contain the stub**. Their code should be treated as capable of live trading if someone configures it.
- The stub is a safeguard, not a guarantee. Someone who edits the code can remove it.

## Please don't

- Configure `.env` with real credentials or a private key for this framework.
- Use the Windows launchers in `launch/` as a way to get started. Use the [research preview](docs/SL100_SETUP.md) instead.
- Treat anything in this framework as production-ready, profitable or safe for real funds.
