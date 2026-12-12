## What this changes

<!-- One or two sentences. -->

## Type
- [ ] Rule set + result + finding (`research-commons/`)
- [ ] Engine / test change
- [ ] Evidence tooling (`paper-research/`, `paper-evidence/`)
- [ ] Documentation / design
- [ ] Historical framework safety or clarity fix

## Checklist
- [ ] Paper only: no order placement, signing, key handling, wallet or broker connection, or network access from the research engine
- [ ] No secrets, personal data, raw logs, databases or data I lack the right to share
- [ ] `python3 tests/run_all.py` passes in `research-commons/` (and the relevant lab, if changed)
- [ ] For rule sets: `python3 -m commons verify` passes for my result file; the finding states the falsification test, the baseline comparison, limitations and how many variants I tried
- [ ] For engine changes: tests include failure cases; affected result files are regenerated in this PR
- [ ] No signals, price targets, promotion or investment language
- [ ] I license this contribution under Apache-2.0 and have the right to do so

## Evidence
<!-- Command output, result digest, screenshots of reports (synthetic data only). -->
