#!/usr/bin/env bash
# Verify the installed Foundry. Exit status: 0 = PASS, 1 = FAIL, 2 = WAIT (the engine needs the machine; nothing run).
# The test suite runs with a temporary HOME, state and data directory (never production state) and makes no network calls.
set -uo pipefail
BASE="$HOME/.local/lib/sentinuity-foundry"; F="$HOME/.local/bin/sentinuity-foundry"
[ -x "$F" ] && [ -x "$BASE/venv/bin/python" ] || { echo "FAIL: Foundry not installed"; exit 1; }
P=$("$F" pressure) || { echo "FAIL: pressure check could not run"; exit 1; }
if echo "$P" | grep -q '"yield": true'; then echo "WAIT: research must yield right now:"; echo "$P" | grep -A6 '"reasons"'; exit 2; fi
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; mkdir -p "$T/home"
OUT=$(cd "$BASE/current" && env -i PATH=/usr/bin:/bin HOME="$T/home" SENTINUITY_FOUNDRY_STATE="$T/state" SENTINUITY_FOUNDRY_DATA="$T/data" \
      PYTHONPATH="$BASE/current" nice -n 19 "$BASE/venv/bin/python" -s -m unittest discover -s tests -t . 2>&1); RC=$?
echo "$OUT" | grep -E "^Ran |^OK|^FAILED" | tail -3
[ $RC = 0 ] || { echo "$OUT" | grep -E "^(FAIL|ERROR):" | head -10; echo "FAIL: installed test suite rc=$RC"; exit 1; }
CAP=$("$F" capabilities) || { echo "FAIL: capability discovery failed"; exit 1; }
echo "$CAP" | "$BASE/venv/bin/python" -c "import json,sys; [print(f\"  {i['key']:14s} {i['state']:12s} {i['detail'][:90]}\") for i in json.load(sys.stdin)['items']]" || { echo "FAIL: capability output unreadable"; exit 1; }
for d in DS-001 DS-002 DS-003 DS-004 DS-005; do "$F" gate $d experiment_campaign >/dev/null; r=$?; [ $r = 3 ] || [ $r = 0 ] || { echo "FAIL: gate $d rc=$r"; exit 1; }; done
echo "PASS: installed verification complete"; exit 0
