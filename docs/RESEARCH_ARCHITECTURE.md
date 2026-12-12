# Research architecture

## The public research preview

```
 rule set (JSON) ──► schema.validate ──► replay (inside no_network) ──► result + digest ──► CI verify-all
        ▲                 fail closed          ▲            │                                    │
        │                                      │            ▼                                    ▼
   hypothesis +                       fixtures (synthetic-v1,      random-entry baseline,   reproduced exactly
   falsification                      SHA-256 manifest)            dev / evaluation split    or the check fails
```

- **Data is data, code is reviewed.** Contributors change behaviour by submitting JSON rule sets. The engine that interprets them is small, standard-library only, and changes only through reviewed pull requests.
- **Fail closed.** Unknown keys, unknown features, missing inputs, tampered fixtures and non-reproducible results are refused, never silently tolerated.
- **Isolation.** The engine imports no networking or process modules, and every replay runs inside a guard that makes socket connections and DNS lookups raise an error. A test enforces both.
- **Reproducibility.** Fixtures are committed with hashes. Results are canonical JSON with a SHA-256 digest. CI re-runs every committed result.

The `paper-research/` and `paper-evidence/` folders follow the same principles for evidence integrity: one evidence record per simulated close, reconciliation that passes only when every close has evidence, and release checks with a planted-file negative control.

## The maintainer's internal runtime (not published)

For context only. Internally, SL100 wraps a frozen, reviewed paper engine in:
- launch gates checked before every research segment (not root, paper-only environment, no live-trading marker, reviewed engine version, protected records unchanged, resource limits);
- owner-signed research policies and launch tokens;
- a watcher that pauses new simulated entries under memory or provider strain while exits continue;
- a plain-English capability map that says what is and is not ready.

Monitoring agents have read-only observation roles and cannot sign, trade or change budgets. None of this is in the public repository. The public kit shares its principles, not its code.

## Historical framework

`core/`, `services/`, `ui/`, `wallets/`, `launch/` are the earlier framework, documented in [ARCHITECTURE.md](ARCHITECTURE.md) and scoped in [LEGACY_SCOPE.md](../LEGACY_SCOPE.md).
