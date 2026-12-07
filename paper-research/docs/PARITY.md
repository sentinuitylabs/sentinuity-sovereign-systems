# Parity table — public candidate vs the tested host build (7 Dec 2026)

Legend: **PUBLIC** = in this candidate and verified offline from a clean directory ·
**HOST-ONLY** = runs only on the owner's host (private engine, launcher, sudo or real data) ·
**PROTOTYPE** = early, labelled, not a product feature · **MISSING** = not done yet.

| Feature | Public candidate | Where it was verified | Status |
| --- | --- | --- | --- |
| Close booked once while the evidence DB is locked | `services/evidence_outbox.py` | Quickstart 1a-1c (clean dir); R4 suite 42/42 on the host | PUBLIC |
| Evidence pending → delivered, one evidence row per close (idempotent; crash-tested) | same | Quickstart 1d-1e; host R4 suite | PUBLIC |
| Duplicate enqueue / write ignored | same + `exit_quote_gate.py` | Quickstart 2 | PUBLIC |
| Run reconciliation (exit 1 when incomplete) | `tools/evidence_reconcile.py` | Quickstart 1f and 3 | PUBLIC |
| Startup recovery after a kill post-commit, durable spool fallback | code present in `evidence_outbox.py` | Host R4 suite only (needs the engine); not exercised by the quickstart | PUBLIC CODE, HOST-VERIFIED |
| $5 paper session-loss cap reaches the engine; blocks new entries, exits still close | not included (engine + launcher) | Host scratch, 6 Dec 23:34 AEDT: boundary -4.99 open / -5.00 closed, scan + insert blocked, #104 closed | HOST-ONLY |
| Session baseline survives restart for the same run_id | not included (launcher) | Host scratch: SIGKILL + relaunch reused baseline 50; tamper refused | HOST-ONLY |
| Tier-2 drawdown auto-calibration gated off by default | not included (engine) | Host scratch: default unchanged 10.0/5.0 | HOST-ONLY |
| Exit-integrity 25/25, modest replay 10/10, core 31/31 | not included | Host scratch suites | HOST-ONLY |
| Gate 4 (A9 signing-disabled proof, ISS-003 dynamic) | not included | Needs owner sudo on the host; held at time of writing | HOST-ONLY, BLOCKED |
| Launcher preflight (43 checks) | not included | Host: 41/43 before Gate 4 | HOST-ONLY |
| 180-minute paper session | not included | Not launched at time of writing | HOST-ONLY |
| Live dashboard, Strategy Lab, Hive / World Engine / Observer v2 | not included | Private snapshot; R3 suites need private D56R6 source and real evidence | HOST-ONLY / PROTOTYPE |
| Substrate heatmap | `prototypes/substrate_heatmap` | Quickstart 4, **FIXTURE data only**; real-data render and browser screenshot test are private | PROTOTYPE |
| Compatibility scan ("which setup fits this machine") | `prototypes/compat_scan` + installer preflight module | `test_compat_scan.py` (in run_all) and quickstart 5 | PROTOTYPE |
| Public setup register schema | `prototypes/public_setup_register` | `test_schema.py` (in run_all) | PROTOTYPE |
| Idea to map: shared idea → register → frozen replay vs matched benchmark → strategy map | `prototypes/idea_to_map` | `test_idea_to_map.py` 23/23 (in run_all) and quickstart 6; SYNTHETIC SOL/USDC only | PROTOTYPE |
| Full installer and Windows bundle | not included (private installer 0.3.0) | R5 recorded installer suite 87/87 on Python 3.10 and 3.14; not re-run tonight (needs a built payload) | PROTOTYPE, PRIVATE |
| Clean Linux directory test (fresh venv, no network) | yes | 7 Dec: host Python 3.14.4; build box Python 3.10.22 and 3.13.5 | PUBLIC |
| Python 3.11 / 3.12 | yes | 7 Dec (R5.1): clean dir, no network, Python 3.11 and 3.12 on Linux x86_64 | PUBLIC |
| Clean Windows x64 standard-user test (E9) | — | Not run | **MISSING** |
| Reproducible installer build (bundle with `PAYLOAD_SHA256`) | — | The R3 bundle predates payload binding; needs a rebuild | **MISSING** |
| macOS | — | Not tested | **MISSING** |
| Licence | `LICENSE` | Apache-2.0, same as the target repository (owner to confirm) | PUBLIC |
