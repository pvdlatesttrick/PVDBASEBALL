#!/bin/bash
# Install (or reinstall) the hourly PropLine total bases logger as a launchd job.
#   bash odds/install_mac_job.sh            install / update
#   bash odds/install_mac_job.sh --remove   uninstall
# Runs at :05 past every hour from 8 AM to 11 PM local time. A Mac that was
# asleep runs the missed slot once on wake. Logs: ~/Library/Logs/propline-odds.log
set -euo pipefail

LABEL="com.pvdbaseball.propline-odds"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
LOG="$HOME/Library/Logs/propline-odds.log"

if [[ "${1:-}" == "--remove" ]]; then
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
  rm -f "$PLIST"
  echo "Removed $LABEL"
  exit 0
fi

PY="${PYTHON:-$(command -v python3)}"
if ! "$PY" -c "import pandas" 2>/dev/null; then
  echo "$PY has no pandas. Run: $PY -m pip install pandas   (or set PYTHON=/path/to/python3)" >&2
  exit 1
fi
if ! grep -Eqs '^ *(export )?PROPLINE_API_KEY=.+' "$REPO/.env"; then
  echo "Add PROPLINE_API_KEY=your_key to $REPO/.env first (free key: https://prop-line.com)." >&2
  exit 1
fi
HIST="${ODDS_HISTORY_DIR:-$HOME/Coding/baseball-model/odds_history/propline}"
mkdir -p "$HIST" "$(dirname "$PLIST")" "$(dirname "$LOG")"

HOURS=""
for h in $(seq 8 23); do
  HOURS+="    <dict><key>Hour</key><integer>$h</integer><key>Minute</key><integer>5</integer></dict>"$'\n'
done

cat > "$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array><string>$PY</string><string>-m</string><string>odds.daily</string></array>
  <key>WorkingDirectory</key><string>$REPO</string>
  <key>EnvironmentVariables</key>
  <dict><key>ODDS_HISTORY_DIR</key><string>$HIST</string></dict>
  <key>StartCalendarInterval</key>
  <array>
$HOURS  </array>
  <key>StandardOutPath</key><string>$LOG</string>
  <key>StandardErrorPath</key><string>$LOG</string>
</dict>
</plist>
PL

launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "Installed $LABEL"
echo "  repo:    $REPO"
echo "  python:  $PY"
echo "  history: $HIST"
echo "  log:     $LOG"
echo "Test now: cd \"$REPO\" && ODDS_HISTORY_DIR=\"$HIST\" $PY -m odds.daily --dry-run"
