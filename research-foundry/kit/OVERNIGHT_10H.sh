#!/usr/bin/env bash
# SL101 R2 overnight preparation. PAPER EXECUTION PROHIBITED. MARKET OBSERVATION ONLY. NO POSITIONS.
# Does NOT start the market engine: you start Continuous Market Research in the Launch Sentinuity app (approved path).
#   bash OVERNIGHT_10H.sh                combined: bounded Foundry services + read-only prelaunch (exit 0 READY, 5 owner steps, 4 BLOCKED, 1 FAIL)
#   bash OVERNIGHT_10H.sh --foundry-only Foundry services only (lattice + scouts), no engine, no prelaunch
#   bash OVERNIGHT_10H.sh stop           stop the Foundry overnight services started by this script
set -uo pipefail
F="$HOME/.local/bin/sentinuity-foundry"; HRS=10; MAXS=40500        # 45 min wait for your launch + 10 h + 15 min final window + margin
ST="$HOME/.local/state/sentinuity-foundry"
REQ="sentinuity-foundry-lattice-night sentinuity-foundry-evidence-night"; OPT="sentinuity-foundry-scouts-night"; STARTED=""
[ -x "$F" ] || { echo "FAIL: Foundry not installed (run kit/INSTALL_SL101.sh)"; exit 1; }
stop_ours(){ for u in ${1:-$REQ $OPT}; do systemctl --user stop "$u" 2>/dev/null; systemctl --user reset-failed "$u" 2>/dev/null; done; }
start(){ local u=$1; shift; systemctl --user reset-failed "$u" 2>/dev/null
  if systemd-run --user --unit="$u" --collect "$@" >/dev/null 2>&1; then STARTED="$STARTED $u"; return 0; fi; echo "  could not start $u"; return 1; }
if [ "${1:-}" = stop ]; then stop_ours; echo "Foundry overnight services stopped."; exit 0; fi
FONLY=0; [ "${1:-}" = --foundry-only ] && FONLY=1
for u in $REQ $OPT; do systemctl --user is-active --quiet "$u" && { echo "FAIL: $u already running (duplicate prevented). Use: bash $0 stop"; exit 1; }; done

echo "== 1/4 Starting Foundry services (bounded; stop by themselves)"
start sentinuity-foundry-lattice-night -p RuntimeMaxSec=$MAXS -p MemoryMax=300M -p CPUQuota=15% -p Nice=15 -p IOWeight=20 "$F" lattice --port 8792 || { stop_ours "$STARTED"; exit 1; }
if [ $FONLY = 0 ]; then
  start sentinuity-foundry-evidence-night -p RuntimeMaxSec=$MAXS -p MemoryMax=200M -p CPUQuota=10% -p Nice=19 -p IOWeight=10 "$F" overnight --hours $HRS --interval 600 --wait-start 2700 \
    || { stop_ours "$STARTED"; exit 1; }
fi
start sentinuity-foundry-scouts-night -p RuntimeMaxSec=3600 -p MemoryMax=300M -p CPUQuota=20% -p Nice=19 -p IOWeight=10 \
  "$F" scouts --interfaces github,arxiv,codebase --tree "$HOME/Sentinuity-Labs/trading-bot/r3_paper_run_SL67/services" --limit 12 || echo "  (optional scouts not started; continuing)"

echo "== 2/4 Health of what was started"
sleep 5; FAILH=0
systemctl --user is-active --quiet sentinuity-foundry-lattice-night && curl -fsS -m 5 http://127.0.0.1:8792/lattice.json -o /dev/null \
  && echo "  lattice: ONLINE (http://127.0.0.1:8792/)" || { echo "  lattice: NOT HEALTHY"; FAILH=1; }
if [ $FONLY = 0 ]; then
  HB=$(/usr/bin/python3 -I -c 'import json,sys,time; c=json.load(open(sys.argv[1])); print(int(time.time()-c["heartbeat"]), c.get("phase"))' "$ST/jobs/overnight-evidence.json" 2>/dev/null)
  systemctl --user is-active --quiet sentinuity-foundry-evidence-night && [ -n "$HB" ] && [ "${HB%% *}" -lt 60 ] \
    && echo "  evidence recorder: ONLINE (heartbeat ${HB%% *} s, ${HB#* })" || { echo "  evidence recorder: NOT HEALTHY ($HB)"; FAILH=1; }
fi
S=$(systemctl --user is-active sentinuity-foundry-scouts-night 2>/dev/null); echo "  scouts (optional): ${S:-not started}"
for u in $STARTED; do m=$(systemctl --user show -p MemoryCurrent --value "$u" 2>/dev/null); [ -n "$m" ] && [ "$m" != "[not set]" ] && echo "  measured memory $u: $((m/1048576)) MB (configured cap shown in prelaunch)"; done
if [ $FAILH = 1 ]; then echo "FAIL: a required Foundry service is not healthy; stopping only what this script started."; stop_ours "$STARTED"; exit 1; fi
if [ $FONLY = 1 ]; then echo "FOUNDRY-ONLY MODE: research services running; no engine launched, no observation. Stop: bash $0 stop"; exit 0; fi

echo "== 3/4 Read-only prelaunch (runs the app's own observe gates with the Foundry services running)"
"$F" prelaunch; RC=$?
LATEST=$(ls -t "$ST"/prelaunch/*.json 2>/dev/null | head -1)
if [ -n "$LATEST" ] && /usr/bin/python3 -I -c 'import json,sys
r=json.load(open(sys.argv[1])); sys.exit(0 if any(c.get("g10") for c in r["checks"]) else 1)' "$LATEST"; then
  echo "G10 (nothing else running) refused with the Foundry services up: stopping them and re-checking. Observation is not held hostage."
  stop_ours "$STARTED"; STARTED=""; "$F" prelaunch; RC=$?
fi

echo "== 4/4 Result"
case $RC in
  0) echo "READY: open Launch Sentinuity -> Continuous Market Research -> Solana -> 10 hours -> Launch (within 45 min, or the recorder stops waiting)."; exit 0;;
  5) echo "READY_AFTER_OWNER_STEPS: complete the OWNER lines in the app, then: sentinuity-foundry prelaunch ; then launch."; exit 5;;
  *) echo "BLOCKED: do not launch observation. Stopping the evidence recorder (nothing to record)."
     stop_ours "sentinuity-foundry-evidence-night"
     echo "Lattice and scouts left running for inspection (stop: bash $0 stop). Or use: bash $0 --foundry-only"; exit 4;;
esac
