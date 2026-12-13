#!/usr/bin/env bash
# Remove the SL101 Foundry activation. Keeps your research state and private data unless --purge-data is given
# (asks for a typed confirmation). Never touches the trading runtime.
set -uo pipefail
BASE="$HOME/.local/lib/sentinuity-foundry"; UNITS="$HOME/.config/systemd/user"
for u in sentinuity-foundry-lattice.service sentinuity-foundry-scouts.timer sentinuity-foundry-scouts.service; do
  systemctl --user disable --now "$u" 2>/dev/null; rm -f "$UNITS/$u"; done
systemctl --user daemon-reload 2>/dev/null
rm -f "$HOME/.local/bin/sentinuity-foundry" "$BASE/current"
echo "Foundry deactivated (releases kept in $BASE/releases; state in ~/.local/state/sentinuity-foundry)."
if [ "${1:-}" = "--purge-data" ]; then
  read -r -p "Type DELETE FOUNDRY DATA to remove ~/.local/share/sentinuity-foundry and the venv: " a
  [ "$a" = "DELETE FOUNDRY DATA" ] && rm -rf "$HOME/.local/share/sentinuity-foundry" "$BASE/venv" && echo "data and venv removed"
fi
