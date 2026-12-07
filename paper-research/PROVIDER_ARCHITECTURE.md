## History

- May 2026: a single paid RPC template.
- By 20 July 2026: discovery polls `getSignaturesForAddress(limit=100)` instead of a websocket subscription, to save
  provider credits. The order is Helius, QuickNode, a configured RPC, then the public RPC.
- 16 August 2026: the resolver gained a multi-provider pool that includes the public RPC as a fallback.
- December 2026, known issues (host):
  - Discovery ran on the public RPC only. It reads its own provider variable names, which were not set for the paper
    unit, while the resolver used a separate dedicated variable that worked (0 rate-limit errors in one 3-hour run).
  - Every discovery poll returned a full page of 100, so the page is too small for the 5 s interval: older signatures
    in each window are skipped and many tokens are first seen late. Median lag from token creation to first sighting was
    36 s, and 14 of 47 tokens were first seen more than 5 minutes after creation.
  - Correction: earlier notes said the public RPC "errors on about half its responses". The counter behind that figure
    counts failed on-chain transactions in the signature list, not RPC errors.
  - Proposed (not made): give discovery the same working provider as the resolver, and fill gaps between polls.
