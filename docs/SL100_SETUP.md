# Setting up the SL100 research preview

## Requirements

- Python 3.10 or newer. Nothing to install with pip: everything uses the standard library.
- Git, or the release ZIP.
- No account, API key, wallet, broker, browser extension or network connection is needed to run anything below.

**Tested by the maintainers:** Linux, Python 3.11, 3.12 and 3.13 (clean clone, empty environment). **Tested by CI:** Ubuntu, Python 3.10–3.13, on every pull request. **Not yet tested:** Windows and macOS. They should work because only the standard library is used; on Windows use `py` in place of `python3`.

## Option A: clone

```bash
git clone https://github.com/sentinuitylabs/sentinuity-sovereign-systems.git
cd sentinuity-sovereign-systems
```

## Option B: release ZIP

Download `sentinuity-sl100-research-preview.1.zip` and `SHA256SUMS.txt` from the release page, then:

```bash
sha256sum -c SHA256SUMS.txt          # macOS: shasum -a 256 -c SHA256SUMS.txt
unzip sentinuity-sl100-research-preview.1.zip
cd sentinuity-sl100-research-preview.1
```

## Run

```bash
cd research-commons
python3 -m commons quickstart        # expect: QUICKSTART PASS
python3 tests/run_all.py             # expect: RUN_ALL PASS 28/28
cd ../paper-research
python3 quickstart.py --out "$(mktemp -d)/qs"   # expect: QUICKSTART PASS  12 passed, 0 failed
python3 tests/run_all.py                        # expect: RUN_ALL PASS 8/8
cd ../paper-evidence
python3 quickstart.py --out "$(mktemp -d)/qs"   # expect: QUICKSTART PASS  11 passed, 0 failed
python3 tests/run_all.py                        # expect: RUN_ALL PASS 6/6
```

Use a fresh output folder each time you run a quickstart.

## Stop and uninstall

Nothing runs in the background and nothing is installed system-wide. To uninstall, delete the folder.

## If something fails

Open an issue with your operating system, Python version, the command and its full output. Leave out anything personal. Do not work around a failing check by editing fixtures or results; that is exactly what the checks exist to catch.

## The historical framework

Do not follow the older Windows instructions in `docs/SETUP.md` or `launch/` to get started. They belong to the unsupported historical framework ([LEGACY_SCOPE.md](../LEGACY_SCOPE.md)).
