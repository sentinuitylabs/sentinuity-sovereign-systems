# Finding: <rule-id> <version>

**Author:** @handle · **Date:** YYYY-MM-DD · **Result file:** `results/community/<handle>/<rule-id>.result.json` (digest `…`)

## Hypothesis
What you expected, and why.

## Falsification test (written before running)
The result that would show the hypothesis is wrong.

## Result
- Simulated trades (development / evaluation):
- Mean return per trade (development / evaluation):
- Random-entry baseline:
- Abstentions and what they tell you:

## Verdict
Supported / not supported / inconclusive. A negative result is a valid finding.

## Limitations
Synthetic data, close-only exits, flat slippage, sample size, number of variants you tried before this one (be honest: trying many variants and reporting the best is overfitting).

## Reproduce
```bash
cd research-commons
python3 -m commons verify results/community/<handle>/<rule-id>.result.json
```

*Synthetic-data paper simulation for software research. Not a recommendation and not evidence about any real market.*
