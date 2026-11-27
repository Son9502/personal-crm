#!/usr/bin/env bash
# Install (or reinstall) the daily launchd job that runs `crm run-daily` at 9:05.
#   ops/install-daily.sh              install, or reinstall after moving the repo
#   ops/install-daily.sh --uninstall  stop it and remove it
# Fills your repo path into ops/com.personal-crm.daily.plist (spaces are fine) and
# loads it for your user. Logs go to ~/.personal-crm/daily.log.
set -euo pipefail

LABEL=com.personal-crm.daily
REPO="$(cd "$(dirname "$0")/.." && pwd)"
DEST="$HOME/Library/LaunchAgents/$LABEL.plist"
DOMAIN="gui/$(id -u)"

if [[ "${1:-}" == "--uninstall" ]]; then
    launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
    rm -f "$DEST"
    echo "Removed the daily job."
    exit 0
fi

CRM="$REPO/.venv/bin/crm"
[[ -x "$CRM" ]] || { echo "No $CRM: set the project up first (README > Setup)." >&2; exit 1; }
mkdir -p "$HOME/Library/LaunchAgents" "$HOME/.personal-crm"

# & and \ would break the sed replacement or the XML; refuse rather than guess.
case "$REPO$HOME" in *'&'* | *'\'* | *'<'*) echo "Path has & \\ or <: edit the plist by hand." >&2; exit 1 ;; esac
sed -e "s#/Users/YOU/code/personal-crm#$REPO#g" -e "s#/Users/YOU#$HOME#g" \
    "$REPO/ops/$LABEL.plist" > "$DEST"
plutil -lint -s "$DEST"

launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
launchctl bootstrap "$DOMAIN" "$DEST"

PYTHON="$("$REPO/.venv/bin/python" -c 'import os, sys; print(os.path.realpath(sys.executable))')"
cat <<MSG
Installed: crm run-daily runs every day at 9:05 (on wake, if the Mac was asleep).
  Run it now:  launchctl kickstart $DOMAIN/$LABEL
  Log:         ~/.personal-crm/daily.log

One-time permission: the job runs Python directly, not through Terminal, so give it
Full Disk Access (System Settings > Privacy & Security > Full Disk Access > +,
then Cmd+Shift+G and paste):
  $PYTHON
Without it, sync-stats and verify are skipped (the log says so); planning and
sending still work.
MSG
