# Contributing

Thank you for taking a look. This is a personal research project; issues and small pull requests are welcome.

## Before opening a pull request

```
python quickstart.py --out quickstart_out
python tests/run_all.py
python release_check.py
```

All three must pass. Do not commit `quickstart_out/`, virtual environments, databases or logs.

## Rules

- Paper only. Pull requests that add signing, wallet, order-submission or live-trading code will be closed.
- No secrets, keys, wallet addresses, personal data or private infrastructure details.
- No performance or profit claims without reproducible evidence under executable-quote accounting.
- Prototypes stay labelled PROTOTYPE and use SYNTHETIC or FIXTURE data.

Contributions are accepted under the Apache License 2.0 (see LICENSE).
