#!/usr/bin/env bash
# Install the SL101 Research Foundry into its own folders. PAPER ONLY. Touches nothing in the protected runtime:
# not the engine tree, launcher stage, SL100 app/research folders, signed policies, /etc/sentinuity, campaigns or budgets.
# Services are installed DISABLED; nothing starts automatically.
set -euo pipefail
[ "$(id -u)" != 0 ] || { echo "Run as your normal user, not root."; exit 1; }
KIT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"; VER="sl101-r3-0.4.0"
BASE="$HOME/.local/lib/sentinuity-foundry"; REL="$BASE/releases/$VER"; VENV="$BASE/venv"
STATE="$HOME/.local/state/sentinuity-foundry"; DATA="$HOME/.local/share/sentinuity-foundry/data"; UNITS="$HOME/.config/systemd/user"
cd "$KIT"; sha256sum --quiet -c SHA256SUMS || { echo "STOP: kit checksum mismatch"; exit 1; }
python3 - <<'PY' || { echo "STOP: needs Python 3.10+"; exit 1; }
import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)
PY
avail=$(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo); [ "$avail" -ge 1500 ] || { echo "STOP: only ${avail} MB free; install later (engine has priority)"; exit 1; }
for p in "$REL" "$VENV" "$STATE" "$DATA"; do case "$p" in *r3_paper_run_SL67*|*hive_stage_sl67*|*sentinuity-research*|*sentinuity-app*|/etc/*) echo "STOP: protected path $p"; exit 1;; esac; done
mkdir -p "$REL" "$UNITS" "$HOME/.local/bin"; install -d -m 700 "$STATE" "$DATA"
cp -a foundry registry campaigns dashboard audit tests kit docs SHA256SUMS README.md LICENSE NOTICE "$REL"/
[ -x "$VENV/bin/python" ] || python3 -m venv "$VENV"
nice -n 15 "$VENV/bin/pip" install -q --require-hashes --no-deps -r kit/requirements.lock
ln -sfn "$REL" "$BASE/current"
cat > "$HOME/.local/bin/sentinuity-foundry" <<W
#!/usr/bin/env bash
cd "$BASE/current" && PYTHONPATH="$BASE/current" exec nice -n 15 "$VENV/bin/python" -s -m foundry "\$@"
W
chmod 755 "$HOME/.local/bin/sentinuity-foundry"
for u in kit/systemd/*.service kit/systemd/*.timer; do sed "s#@BIN@#$HOME/.local/bin/sentinuity-foundry#g; s#@HOME@#$HOME#g" "$u" > "$UNITS/$(basename "$u")"; done
systemctl --user daemon-reload || true
{ echo "installed $(date -Iseconds) $VER"; sha256sum SHA256SUMS; "$VENV/bin/python" -c "import pyarrow; print('pyarrow', pyarrow.__version__)"; } > "$STATE/INSTALL_RECORD.txt"
echo "INSTALLED $VER (services installed but NOT enabled). Next: bash $REL/kit/VERIFY_SL101.sh"
