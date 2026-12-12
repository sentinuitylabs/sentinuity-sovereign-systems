# Rule-set research protocol

A rule set is a testable software hypothesis about synthetic data. It is not an instruction to buy or sell anything.

## The contract (implemented)

Rule sets follow the format `sentinuity.research-commons.ruleset/1`, enforced by `research-commons/commons/schema.py`. Run `python3 -m commons features` for the available inputs. A rule set declares:

| Field | Meaning |
|---|---|
| `id`, `version`, `author`, `licence` | Identity; licence must be Apache-2.0 |
| `hypothesis`, `falsification` | What you expect, and the result that would prove you wrong, written **before** you run it |
| `dataset` | `synthetic-v1` (more datasets may be added by reviewed PRs) |
| `entry` | Conditions on features, combined with `all` / `any` (up to two levels) |
| `exit` | `take_profit_pct`, `stop_loss_pct`, `max_hold_bars` |
| `costs` | `fee_bps`, `slippage_bps`. Keep them realistic |
| `sizing` | `paper_units_per_trade` (simulated units, not money) |
| `max_open_positions` | 1 in this version |

## Doing it well

1. **Write the falsification first.** Decide what "wrong" looks like before you look at results.
2. **Beat the baseline, out of sample.** Compare with the random-entry baseline, and look at the evaluation sample (bars 1000+), not just the development sample.
3. **Count your attempts.** If you tried twenty variants and kept the best, say so. That is overfitting, and readers need to know.
4. **Keep costs honest.** A rule that only works with zero fees is a finding about fees.
5. **Publish negative results.** "This doesn't work, and here's the reproducible proof" is a contribution.
6. **Respect the data.** Use the committed synthetic fixtures. Proposals for new datasets must state their source and licence; data that cannot legally be redistributed will not be accepted.

## Acceptance

1. Open a **Research proposal** issue if you want early feedback (optional for a single rule set).
2. Open a pull request adding your rule set, its result file and a finding.
3. CI must pass: the rule set validates, every result reproduces, and all tests pass.
4. A maintainer reviews it for clarity, honesty of the write-up and scope. Merging means "reproducible and well documented", not "endorsed" or "profitable".
5. Engine changes (new features, cost models, datasets) need tests, including failure cases, and a note on how they change existing results. Existing result files are regenerated in the same PR.

Merged rule sets are never run by the project against real markets, and must not be used to trade.

## Ideas that would help

Better slippage and liquidity models; intrabar exit simulation; new synthetic regimes (liquidity crunches, quote outages); multiple-testing corrections; walk-forward evaluation; more features (spread, order-book depth proxies); accessibility of reports.
