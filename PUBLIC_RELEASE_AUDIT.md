# Public release audit

## Sources

- Base: `SENTINUITY_CURRENT_CLEAN_GITHUB_RELEASE_28_07_26`
- Runtime overlay: six files from `SENTINUITY_RUNTIME_EDGE_AND_IDENTITY_SIGNOFF_28_07_26`
- Identity source: latest supplied Sentinuity crystalline lockup pack

## Preserved runtime authority

The release retains the signed-off latest execution engine and WebSocket oracle. No thresholds, runner ladders, hard stops, live gates or chain-fill contracts were changed during repository preparation.

## Safe repository-only advancements

- Added brand imagery and source identity components.
- Added README, architecture, setup, safety, contribution and security documentation.
- Added public `.gitignore`, `.env.example`, dependency list and GitHub compile/hygiene workflow.
- Removed only generated/non-source debris: 1 files.
- Normalised UTF-8 BOM in 8 Python files without changing code semantics.

## Removed artefacts

- `services/sovereign_hub.py.before_ax_model_fix_20260716_231811`

## Licence gate

The repository root contains the **Apache License 2.0** in `LICENSE`. Public descriptions of the repository should identify Apache-2.0 consistently and must not claim that no licence has been selected.


## SL100 research preview (12 December 2026)

- Licence unchanged: Apache License 2.0.
- New runnable component `research-commons/` (standard library only, offline, synthetic data, network-guarded, no order or signing code).
- Supported scope: `research-commons/`, `paper-research/`, `paper-evidence/`. The historical framework is labelled unsupported in `LEGACY_SCOPE.md`.
- `tools/public_boundary_check.py` (run in CI) verifies that the live-submission hard stub in `services/live_trading.py` is the final binding of every signing/submission function, and that the supported folders contain no signer, order or network code.
- Full-history scan of all reachable blobs before release: no credentials, keys, tokens or private endpoints found. One public business contact address exists in `baseline-strength/` (unrelated web project, published September 2026).
- Release asset `sentinuity-sl100-research-preview.1.zip` contains only the supported scope.
