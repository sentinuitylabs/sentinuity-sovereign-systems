# Sentinuity Genesis (DEVELOPMENT PREVIEW)

- `genesis_core/` is the shared, UI-independent installer core:
  - twelve-stage state machine; install starts only from Review;
  - save and resume without secrets;
  - canonical configuration registry, blank `.env.example` and private 0600 env file;
  - privacy-scoped discovery with consent;
  - platform adapter interface. Windows and macOS raise `Unsupported`.
- `Sentinuity_Genesis_Preview.html` is the interactive prototype. It installs nothing and sends no requests. Simulated steps are labelled.

There are **no Windows, macOS or Ubuntu installers yet**. See ../docs/SL103_GENESIS_ARCHITECTURE.md for the plan and acceptance matrix.

Tests: `python3 -m unittest discover -s tests`.

## SL104 offline lifecycle preview

Run `python3 -B -m genesis_core.ecosystem_preview --out /tmp/sl104-preview` from this directory. This models the guided launch and evidence handover with synthetic events only; it installs nothing. See [SL104 release notes](../docs/SL104_RELEASE_NOTES.md).
