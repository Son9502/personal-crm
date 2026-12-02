#!/usr/bin/env bash
# Start the menu bar icon now and at every login (make menubar), or remove it.
#   ops/install-menubar.sh              install, or reinstall after moving the repo
#   ops/install-menubar.sh --uninstall  quit it and stop it starting at login
#
# Only touches com.personal-crm.menubar: never the daily or replies jobs, the Keychain or
# the database.
set -euo pipefail

LABEL=com.personal-crm.menubar
REPO="$(cd "$(dirname "$0")/.." && pwd)"
DEST="$HOME/Library/LaunchAgents/$LABEL.plist"
DOMAIN="gui/$(id -u)"
CRM_HOME="$HOME/.personal-crm"
PY="$REPO/.venv/bin/python"

if [[ "${1:-}" == "--uninstall" ]]; then
    launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
    rm -f "$DEST"
    echo "Removed the menu bar icon (it won't start at login). make menubar brings it back."
    exit 0
fi

[[ -x "$PY" ]] || { echo "No $REPO/.venv: set the project up first (README > Setup)." >&2; exit 1; }
if ! "$PY" -c 'import rumps' 2>/dev/null; then
    command -v uv >/dev/null || { echo "uv not found: it installs rumps (README > Setup)." >&2; exit 1; }
    echo "Installing rumps (the menu bar library)…"
    uv pip install --quiet --python "$PY" -e "$REPO[menubar]"
fi
"$PY" -c 'import crm.menubar_app' || { echo "The project's Python can't load the menu bar app." >&2; exit 1; }

mkdir -p "$HOME/Library/LaunchAgents" "$CRM_HOME"
chmod 700 "$CRM_HOME"
# & and \ would break the sed replacement or the XML; refuse rather than guess.
case "$REPO$HOME" in *'&'* | *'\'* | *'<'*) echo "Path has & \\ or <: edit the plist by hand." >&2; exit 1 ;; esac
sed -e "s#/Users/YOU/code/personal-crm#$REPO#g" -e "s#/Users/YOU#$HOME#g" \
    "$REPO/ops/$LABEL.plist" > "$DEST"
plutil -lint -s "$DEST"
touch "$CRM_HOME/menubar.log"
chmod 600 "$CRM_HOME/menubar.log"

launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
# bootout returns before a running icon has quit; loading it again meanwhile fails with
# "Bootstrap failed: 5: Input/output error". Wait (up to 10 s) until it's gone.
for _ in $(seq 1 40); do
    launchctl print "$DOMAIN/$LABEL" >/dev/null 2>&1 || break
    sleep 0.25
done
launchctl bootstrap "$DOMAIN" "$DEST"

cat <<MSG
The menu bar icon (✉) is running, and starts at every login.
  Quit it:        its menu > Quit (it comes back at the next login)
  Remove it:      make menubar-off
  Errors:         ~/.personal-crm/menubar.log
The first time, macOS may ask to let python use the "personal-crm" Keychain item:
choose Always Allow, as you did for the crm command.
MSG
