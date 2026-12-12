# Research Commons: open rule-set research on paper

Write a trading-rule hypothesis as a small JSON file, replay it offline against deterministic synthetic markets, and publish the result so that anyone (and CI) can reproduce it exactly.

**Paper only, synthetic data only.** The engine imports nothing that can reach the network and runs every replay inside a guard that blocks network connections. It contains no order, signing or wallet code. A rule set is data, never code, so a contribution cannot run arbitrary programs. Results describe made-up markets. They are not evidence about any real asset and are not recommendations.

## Run it

Python 3.10 or newer, standard library only. From this folder:

```bash
python3 -m commons quickstart          # verify fixtures, replay the examples, confirm results reproduce
python3 tests/run_all.py               # 28 tests
python3 -m commons features            # what a rule set can look at
```

## Write a rule set

Copy an example from [`rulesets/examples/`](rulesets/examples/) into `rulesets/community/<your-handle>/<rule-id>.json` and edit it:

```json
{
  "schema": "sentinuity.research-commons.ruleset/1",
  "id": "momentum-fresh-quotes",
  "version": "1.0.0",
  "author": "your-github-handle",
  "licence": "Apache-2.0",
  "hypothesis": "What you expect and why.",
  "falsification": "The result that would show you are wrong, decided before you run it.",
  "dataset": "synthetic-v1",
  "entry": {"all": [
    {"feature": "momentum_5", "op": ">", "value": 0.03},
    {"feature": "quote_age_s", "op": "<=", "value": 5}
  ]},
  "exit": {"take_profit_pct": 8, "stop_loss_pct": 4, "max_hold_bars": 24},
  "costs": {"fee_bps": 30, "slippage_bps": 50},
  "sizing": {"paper_units_per_trade": 100},
  "max_open_positions": 1
}
```

Then:

```bash
python3 -m commons validate rulesets/community/<you>/<rule-id>.json
python3 -m commons replay   rulesets/community/<you>/<rule-id>.json --out results/community/<you>/<rule-id>.result.json
python3 -m commons verify   results/community/<you>/<rule-id>.result.json
```

Commit both files with a short finding written from [`findings/TEMPLATE.md`](findings/TEMPLATE.md), and open a pull request. CI re-runs every committed result. If your result doesn't reproduce, the check fails.

## How the simulation works

| Rule | Why |
|---|---|
| Signals use a bar's close; entry fills at the **next** bar's price plus slippage | No look-ahead |
| If any input in the 21-bar window is missing, conditions are false and the abstention is counted | Missing data never produces a trade (fail closed) |
| Take-profit and stop-loss checked on later closes, minus slippage; time exit after `max_hold_bars` | Simple, explicit, comparable |
| Fees on entry and exit; one simulated position per market | Costs are where most rules die |
| Bars 0–999 = development sample, 1000–1499 = evaluation sample, both reported | So you can see if a rule only fits the data it was tuned on |
| A random-entry baseline with the same number of trades, exits and costs | "Better than random" is the minimum bar |
| Fixtures are checked against a SHA-256 manifest before every replay | Tampered or partial data is refused |
| Results carry a digest; `verify` re-runs the replay and compares | Published numbers must reproduce exactly |

Simplifications to keep in mind: exits are checked on closes, not intrabar; slippage is a flat cost; the six synthetic markets (`SYN-A` to `SYN-F`) include trends, jumps, stale quotes, missing bars and thin liquidity, but they are not real markets. Improving these models is a welcome contribution.

## The examples (all three lose money, after costs)

| Rule set | Simulated trades | Mean return per trade | Random-entry baseline |
|---|---|---|---|
| `momentum-fresh-quotes` | 151 | −1.17% | −1.32% |
| `momentum-ignore-staleness` (control) | 159 | −1.00% | −0.29% |
| `dip-reversion-calm` | 147 | −3.20% | −0.31% |

That is the point of the examples: on synthetic data with honest costs, simple rules do not make money, and a rule that looks clever often does worse than random entries. Run `python3 -m commons replay` yourself to see the development and evaluation split and the abstention counts.

## Layout

```
commons/      engine: schema.py (format), replay.py (simulation), fixtures.py (data), guard.py (network block)
fixtures/     synthetic-v1 market data and its SHA-256 manifest
rulesets/     examples/ and community/ rule sets (JSON)
results/      committed replay results (CI re-runs every one)
findings/     write-ups, including negative results
tests/        standard-library unit tests
```

Licensed under Apache-2.0 with the rest of the repository.
