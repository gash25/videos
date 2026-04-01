#!/usr/bin/env bash
# Sets up the nightly Garmin sync cron job.
# Run once after installing dependencies.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON="$(command -v python3)"

# Use venv python if it exists
if [[ -f "$SCRIPT_DIR/venv/bin/python" ]]; then
    PYTHON="$SCRIPT_DIR/venv/bin/python"
fi

# Run nightly at 02:00 and log output
CRON_LINE="0 2 * * * $PYTHON $SCRIPT_DIR/garmin_sync.py >> $SCRIPT_DIR/garmin_sync.log 2>&1"

# Add only if not already present
if crontab -l 2>/dev/null | grep -qF "garmin_sync.py"; then
    echo "Cron job already exists — no changes made."
else
    (crontab -l 2>/dev/null; echo "$CRON_LINE") | crontab -
    echo "✓  Cron job added:"
    echo "   $CRON_LINE"
fi
