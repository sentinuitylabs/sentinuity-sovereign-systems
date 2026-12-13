# Sentinuity Research Foundry (SL101 R3)

Research infrastructure for Sentinuity. Research and observation only; it does no trading and holds no keys.

- **Dataset gate** (`foundry/gate.py`): licence and provenance checks per workflow. Anything unknown fails closed.
- **Canonical evidence schema and sandboxed ingestion.** The seccomp network filter needs no user namespaces.
- **Strategy Arena.** Pre-registered campaigns with Benjamini–Hochberg correction, deflated Sharpe ratio, probability of backtest overfitting (PBO) and reconstructed fills.
- **Research scouts.** External content is treated as untrusted data and is never executed.
- **Deterministic Council** and a deny-by-default **permission policy**.
- **Living Lattice** (`127.0.0.1:8792`). A read-only operations view that moves only on real events.
- **Pre-launch checks and evidence recorder** for an external observation engine. Unknown means BLOCKED.

Install (Ubuntu, user level, no sudo):

```
bash kit/INSTALL_SL101.sh
```

Then verify with `bash ~/.local/lib/sentinuity-foundry/current/kit/VERIFY_SL101.sh`. Exit codes: 0 PASS, 1 FAIL, 2 WAIT.

Tests: `python3 -m unittest discover -s tests -t .`. They use temporary directories only and make no network calls.

No dataset is distributed. DS-001 and DS-002 are on hold. Every dataset needs owner-verified provenance before any use.
