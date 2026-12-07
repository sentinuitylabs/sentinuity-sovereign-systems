# Strategy research

This page reports what the project currently believes about its strategy, and how each belief could be
proved wrong. **No profitable strategy is claimed.**

## What the December 2026 evidence says

In 237 host paper positions with executable quote paths:

- The first executable sell quote after entry was typically 3–4% below the buy quote.
- The best move after that first quote was typically about zero, and the median best move over the whole
  hold was negative.
- Even a perfect-foresight exit (selling at the single best executable quote) lost money on average in
  3 of 5 runs.
- Replaying the exit rules used in May, July and December on the same quote paths changed results by a few
  percentage points; none turned a run positive. A "lock in a modest gain" rule did slightly better in 4 of 5
  runs and was still negative.

So the problem is **which tokens are entered and how late**, not how they are exited.

## How old is a candidate when it is entered? (7 Dec 2026 host session, measured from logs)

| Stage | Median | Notes |
| --- | --- | --- |
| Token creation to first sighting by discovery | 36 s | p90 about 1,000 s; 14 of 47 tokens first seen more than 5 min after creation |
| First sighting to qualification | 138 s | never under 60 s: a minimum-age rule waits 60 s from first sighting |
| Token age when entry was attempted | 117 s | n = 11; up to 24 min |
| Time since first sighting when entry was attempted | 80 s | n = 13 (an earlier "65 s median" mixed two different clocks and is withdrawn) |

Several host components measure age from processing timestamps (price refresh, qualification, latch), so an older
candidate can look seconds old. Twelve regression scenarios document this; a fix that measures every age from first
sighting is proposed for review, not installed. Because of the 60 s minimum-age rule, an "under 15 s" entry cohort
cannot exist without changing the strategy itself.

## Hypotheses, ranked, each with the test that would disprove it

| # | Hypothesis | Disproof |
| --- | --- | --- |
| H1 | Entries are late because discovery misses token creations (clipped polling on the public RPC) and the 60 s minimum-age rule then adds more wait | Discovery with full coverage (no clipped pages) shows the same first-quote loss and best move |
| H2 | The fixed 2.5% exit haircut double-counts a cost already in the exact-size quote | A record-only second quote at exit shows real slippage near 2.5% (note: with no haircut at all, every December run is still negative) |
| H3 | Small position size makes fees dominate | Fees fall below 0.5% at larger paper size, yet results do not improve |
| H4 | Confidence does not separate good from bad entries | In 50 positions, higher confidence went with slightly worse results (rank correlation -0.22, 95% interval -0.52 to 0.00) and about half the scores were one repeated value; a later sample with independent scores showing positive separation would disprove it |
| H5 | Peak corroboration delays exits on genuine runners | Runner exits with and without corroboration book the same |
| H6 | Too many concurrent positions dilute selection | Results by concurrency level do not differ |

## Method rules

- Paper only. No in-sample promotion: a rule is chosen on one period and judged on a later one.
- Intent-to-treat: an idea that never fills counts as zero, not as missing.
- Results are reported with sample size and bootstrap intervals, and data classes (executable,
  observational, summary-only, owner-reported) are never mixed in one figure.
- Hard-stop protection is never weakened to make a backtest look better.

## Next experiments (proposed, not built)

1. Measure discovery coverage with the working provider and gap-filling (H1), record-only, before any entry change.
2. Record-only re-quote at exit (H2), changing nothing that is booked.
3. Move discovery off the public RPC (a reliability fix, separate from strategy).
