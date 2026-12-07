# Sentinuity Paper Evidence Lab

An offline research demo you can run on synthetic data. Follow one simulated close through a locked database, a retry and a reconciliation check. Then open the Substrate heatmap to see how the prototype distinguishes usable data, missing observations and thin samples.

<p align="center"><img src="docs/images/sentinuity-labs.png" alt="Sentinuity Labs gold SL mark with a violet and teal lattice" width="380"></p>

## Start here

From this folder, run the following with Python 3.10–3.14. The demo uses the standard library and requires no account, API key, wallet or assistant.

```bash
python3 quickstart.py --out quickstart_out
python3 tests/run_all.py
python3 release_check.py
```

Open `quickstart_out/heatmap_FIXTURE/substrate_heatmap_FIXTURE.html` in your browser. The generated `QUICKSTART_RESULT.json` contains the check results. Use a fresh output folder for each run. Linux was verified. Windows without an IANA timezone database may need `tzdata`. The clean Windows installation test is still pending.

## What to look for

1. **One close and one evidence row.** The expected `database is locked` messages come from the intentional lock. The close books once, evidence waits, then the retry delivers it once. A separate incomplete fixture correctly fails reconciliation.
2. **Substrate research map.** The prototype plots observations, fresh-mark coverage, strategy signals and resolved outcomes by local hour. Sample counts and stale marks help explain what the colour can support.
3. **Compatibility prototype.** The suite probes setup requirements and tests synthetic machine profiles. It demonstrates preflight checks. A deployable installer and a connected paper engine are outside this package.

![Substrate fixture showing hourly usable coverage, strategy signals and resolved outcomes](docs/images/substrate-fixture.png)

*Captured from the R5 Substrate prototype on a 28-day synthetic fixture. Counts and colours illustrate how to read the view. They describe simulated data.*

## Explore the source

- [What changed since the public baseline](RELEASE_NOTES.md)
- [Walkthrough and verification scope](docs/PARITY.md)
- [Source provenance](docs/PROVENANCE.md)
- [Optional assistant-assisted code walkthrough](docs/ASSISTED_SETUP.md)
- [Licence status](LICENCE.md)

This package is an educational paper simulation. Its scope is evidence recovery and fixture-based research. The owner-host runtime, live dashboard and R5.1 Idea-to-Map prototype were outside the supplied source for this package.
