# Price truth

![Observational marks versus executable quotes, and the measured cost of one paper round trip](docs/images/price_truth.png)

## Two kinds of price

| Kind | Examples | Used for | Never used for |
| --- | --- | --- | --- |
| Observational | websocket ticks, mark-to-market snapshots, aggregator prices | displays, peak tracking, alerts | booking a fill or realised profit |
| Executable | exact-size route quote, bonding-curve quote at the position's size | paper entries and exits | — |

If no executable quote exists, nothing is booked.

## Why this rule exists

Re-pricing in 2026 showed that sessions previously reported as profitable had booked exits from
observational marks or from peaks that could not be sold at the position's size. Re-priced on executable
quotes, those gains disappeared or turned into losses. The project keeps those findings as evidence rather
than quoting the original figures.

## Measured cost (December 2026 host runs: 237 positions, 7,603 eligible executable quotes)

- Median first executable sell quote after entry: about -3.1% to -3.8% across runs (the round-trip spread).
- Fixed exit haircut: 2.5%.
- Fees: $0.10 per side, about 1.2% of a $16.65 position for the round trip.
- Median best move after the first executable quote: about 0.
- Moving the quote 1–3 seconds later changed the median by about 0.

These host measurements are not reproducible from this folder (the host data is private). They are
reported here to explain the design, not as a performance claim.
