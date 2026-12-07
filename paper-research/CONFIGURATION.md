# Configuration

**This folder needs no configuration, no API keys and no environment file.** The quickstart and tests use
only command-line arguments and create their own synthetic databases.

| Setting | Where | Default |
| --- | --- | --- |
| Output folder | `python quickstart.py --out <folder>` | `quickstart_out` |
| Evidence and ledger paths | `tools/evidence_reconcile.py --matrix <db> --evidence <db> --run-id <id>` | none (required) |

## Example host configuration (placeholders only)

`examples/paper_config.example.json` documents the paper-mode settings the private host engine reads, with
placeholder values. It is reference material: nothing in this folder reads it. Every provider field is a
placeholder of the form `<YOUR_...>`; never commit a real key, endpoint token or wallet address.

Key paper-mode rules shown there:

- `TRADING_MODE` is `paper`. There is no live mode in this folder.
- `PAPER_REQUIRE_EXECUTABLE_ENTRY_TRUTH` is `1`: no paper entry without an exact-size executable buy quote.
- `PAPER_SLIPPAGE_EXIT_PCT` is `2.5`: a fixed haircut applied to every paper exit.
- `PAPER_SESSION_LOSS_CAP_USD` is `5`: new entries stop once the session's paper loss reaches $5.
- `TIER2_AUTO_APPLY` is `0`: automatic stop or size changes after drawdown stay off.

A placeholder `.env.example` is deliberately not shipped, because the release gate forbids any `.env*` file
name; the JSON example serves the same purpose.
