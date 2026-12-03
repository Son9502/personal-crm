#!/usr/bin/env bash
# Install (or reinstall) the launchd jobs: the daily run at your chosen time (9:05 by
# default, `crm settings`), and `crm replies` every
# 15 minutes (acts on your replies to the digest text, if CRM_MY_HANDLE is set).
#   ops/install-daily.sh              install, or reinstall after moving the repo or
#                                     after a dependency changes
#   ops/install-daily.sh --uninstall  stop them and remove them
#
# The job runs with its own copy of Python in ~/.personal-crm/runtime, not the shared
# one: Full Disk Access is granted per program file, so giving it to a private copy means
# no other Python script on this Mac gets to read your files. Logs go to
# ~/.personal-crm/daily.log (owner-only, last 30 runs kept).
set -euo pipefail

LABEL=com.personal-crm.daily
REPLIES_LABEL=com.personal-crm.replies
REPLIES_DEST="$HOME/Library/LaunchAgents/$REPLIES_LABEL.plist"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
DEST="$HOME/Library/LaunchAgents/$LABEL.plist"
DOMAIN="gui/$(id -u)"
CRM_HOME="$HOME/.personal-crm"
RUNTIME="$CRM_HOME/runtime"

if [[ "${1:-}" == "--uninstall" ]]; then
    launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
    launchctl bootout "$DOMAIN/$REPLIES_LABEL" 2>/dev/null || true
    rm -f "$DEST" "$REPLIES_DEST"
    echo "Removed the daily and replies jobs. (Its Python, $RUNTIME, is left; delete it if you like,"
    echo "and remove it from Full Disk Access.)"
    exit 0
fi

[[ -x "$REPO/.venv/bin/python" ]] || { echo "No $REPO/.venv: set the project up first (README > Setup)." >&2; exit 1; }
command -v uv >/dev/null || { echo "uv not found: it installs the job's packages (README > Setup)." >&2; exit 1; }
mkdir -p "$HOME/Library/LaunchAgents" "$CRM_HOME"
chmod 700 "$CRM_HOME"

# 1. The job's own Python: real copies (--copies), not links to the shared interpreter.
BASE="$("$REPO/.venv/bin/python" -c 'import os, sys; print(os.path.realpath(sys._base_executable))')"
if [[ ! -x "$RUNTIME/bin/python" ]] || ! "$RUNTIME/bin/python" -c 'import sys' 2>/dev/null; then
    rm -rf "$RUNTIME"
    "$BASE" -m venv --copies --without-pip "$RUNTIME"
fi
uv pip install --quiet --python "$RUNTIME/bin/python" -e "$REPO"
# The encryption library: the same one the project uses.
if "$REPO/.venv/bin/python" -c 'import sqlcipher3' 2>/dev/null; then
    WHEEL="$(ls "$HOME"/.local/sqlcipher/wheels/sqlcipher3-*.whl 2>/dev/null | tail -1 || true)"
    if [[ -n "$WHEEL" ]]; then
        uv pip install --quiet --python "$RUNTIME/bin/python" "$WHEEL"
    else
        echo "Couldn't find the sqlcipher3 wheel in ~/.local/sqlcipher/wheels: run" >&2
        echo "ops/build-sqlcipher3.sh, then this script again." >&2
        exit 1
    fi
fi
"$RUNTIME/bin/python" -c 'import crm.cli' || { echo "The job's Python can't run crm." >&2; exit 1; }

# 2. The job itself.
# & and \ would break the sed replacement or the XML; refuse rather than guess.
case "$REPO$HOME" in *'&'* | *'\'* | *'<'*) echo "Path has & \\ or <: edit the plist by hand." >&2; exit 1 ;; esac
for name in "$LABEL" "$REPLIES_LABEL"; do
    sed -e "s#/Users/YOU/code/personal-crm#$REPO#g" -e "s#/Users/YOU#$HOME#g" \
        "$REPO/ops/$name.plist" > "$HOME/Library/LaunchAgents/$name.plist"
    plutil -lint -s "$HOME/Library/LaunchAgents/$name.plist"
done
for log in daily.log replies.log; do
    touch "$CRM_HOME/$log"
    chmod 600 "$CRM_HOME/$log"
done

for name in "$LABEL" "$REPLIES_LABEL"; do
    launchctl bootout "$DOMAIN/$name" 2>/dev/null || true
    # bootout returns before a running job has stopped; loading it again meanwhile fails
    # with "Bootstrap failed: 5". Wait (up to 10 s) until it's gone.
    for _ in $(seq 1 40); do
        launchctl print "$DOMAIN/$name" >/dev/null 2>&1 || break
        sleep 0.25
    done
    launchctl bootstrap "$DOMAIN" "$HOME/Library/LaunchAgents/$name.plist"
done

cat <<MSG
Installed: crm run-daily runs once a day at your daily run time (9:05 unless you changed
it in Settings or with crm settings), checked every 5 minutes (on wake, if the Mac was
asleep), and
crm replies every 15 minutes (your replies to the digest text: y 4 5, skip 6, ...).
  Run it now:  (cd "$REPO" && "$RUNTIME/bin/python" -m crm.cli run-daily)
               (launchctl kickstart $DOMAIN/$LABEL only runs it if it's due and hasn't run today)
  Logs:        ~/.personal-crm/daily.log, ~/.personal-crm/replies.log

One-time permission: give the job's own Python Full Disk Access (System Settings >
Privacy & Security > Full Disk Access > +, then Cmd+Shift+G and paste):
  $RUNTIME/bin/python
Then remove any older entry for the shared Python if you added one before:
  $BASE
Without it, sync-stats, verify and replies are skipped (the logs say so); planning and
sending still work.
MSG
