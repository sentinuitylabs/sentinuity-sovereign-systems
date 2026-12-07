# Paper trading

Everything in Sentinuity's research is **paper**: simulated positions with no on-chain transaction.
This folder contains no code that can sign, build or submit a transaction, and the release gate fails if
such code is added.

## How a paper position is booked (host engine)

- **Entry:** only if an exact-size executable buy quote exists. Its price is the position's basis.
- **Exit:** booked on an exact-size executable sell quote, multiplied by `(1 - 2.5%)` (the exit haircut),
  minus $0.10 per transaction in fees.
- **Hard stop:** 4% against the executable basis. Exits are always allowed, even after the loss cap.
- **Session loss cap:** after $5 of paper loss in a session, no new entries; open positions can still close.
- **Evidence:** every close writes its evidence intent in the same transaction (see ARCHITECTURE.md).

Booked return for an executable quote move of `q` percent on a position of size `S` dollars:

```
booked % = ((1 + q/100) x 0.975 - 1) x 100  -  2 x 0.10 / S x 100
```

On a $16.65 position a flat quote (`q = 0`) books about **-3.7%**.

## What paper trading cannot tell you

Paper fills do not move the market, do not wait in a queue and do not fail. Real execution would be worse.
See [LIMITATIONS.md](LIMITATIONS.md).
