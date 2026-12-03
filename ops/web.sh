#!/usr/bin/env bash
# Run the web app (crm serve) in the background, and stop it again. Used by the Makefile:
#   make up        sync from Messages, build the web app, start crm serve
#   (start)        the same without building: what the menu bar icon uses
#   make down      stop crm serve
#   make restart   get the latest from GitHub (when it safely can), then down, up, and
#                  restart the menu bar icon so everything runs the new code
#   make status    is it running, which version, and the menu bar icon and daily job
#   make logs      the last lines of its log
#
# Only ever stops a crm serve and restarts the menu bar icon (if you installed it): never
# touches the Keychain, the database or the daily job (which picks up new code by itself).
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
CRM_HOME="${CRM_HOME:-$HOME/.personal-crm}"
PIDFILE="$CRM_HOME/serve.pid"
LOG="$CRM_HOME/serve.log"
PORT=8765
URL="http://127.0.0.1:$PORT/app/"
CRM="$REPO/.venv/bin/crm"
MENUBAR=com.personal-crm.menubar
MENUBAR_PLIST="$HOME/Library/LaunchAgents/$MENUBAR.plist"
DOMAIN="gui/$(id -u)"
DAILY_PY="$CRM_HOME/runtime/bin/python"

is_crm_serve() {  # pid -> true if it's a crm serve process (".../bin/crm serve")
    local cmd
    cmd="$(ps -p "$1" -o command= 2>/dev/null || true)"
    [[ "$cmd" =~ (/crm|crm\.cli)\ serve$ ]]
}

running_pid() {  # the crm serve we started, or one started by hand on the port
    if [[ -f "$PIDFILE" ]]; then
        local pid
        pid="$(cat "$PIDFILE")"
        if [[ "$pid" =~ ^[0-9]+$ ]] && is_crm_serve "$pid"; then echo "$pid"; return; fi
        rm -f "$PIDFILE"  # left over from a crash or a reboot
    fi
    local pid
    for pid in $(lsof -ti "tcp:$PORT" -sTCP:LISTEN 2>/dev/null || true); do
        if is_crm_serve "$pid"; then echo "$pid"; return; fi
    done
}

port_taken() { lsof -ti "tcp:$PORT" -sTCP:LISTEN >/dev/null 2>&1; }

up() {
    [[ -x "$CRM" ]] || { echo "No $CRM: set the project up first (README > Setup)." >&2; exit 1; }
    if pid="$(running_pid)" && [[ -n "$pid" ]]; then
        echo "Already running (pid $pid): $URL"
        echo "After pulling changes, use: make restart"
        return
    fi
    if port_taken; then
        echo "Port $PORT is in use by something that isn't crm serve:" >&2
        lsof -i "tcp:$PORT" -sTCP:LISTEN >&2 || true
        exit 1
    fi
    mkdir -p "$CRM_HOME"
    chmod 700 "$CRM_HOME"

    echo "1/3 Syncing from Messages…"
    if ! (cd "$REPO" && "$CRM" sync-stats); then
        echo "    Skipped: this terminal needs Full Disk Access to read Messages. The web app"
        echo "    still works, with the counts from the last sync."
    fi

    echo "2/3 Building the web app…"
    if [[ "${1:-}" == "--no-build" ]]; then
        # The menu bar icon starts it this way: no Node needed, just the last build.
        [[ -f "$REPO/web/dist/index.html" ]] || {
            echo "    The web app was never built: run make up once from Terminal." >&2; exit 1; }
        echo "    Skipped: using the last build (make restart rebuilds it)."
    elif command -v npm >/dev/null; then
        [[ -d "$REPO/web/node_modules" ]] || (cd "$REPO/web" && npm ci --silent)
        (cd "$REPO/web" && npm run --silent build >/dev/null)
    elif [[ -f "$REPO/web/dist/index.html" ]]; then
        echo "    npm not found: using the last build."
    else
        echo "    npm not found and the web app was never built (docs/GUIDE.md > Web app)." >&2
        exit 1
    fi

    echo "3/3 Starting crm serve…"
    : > "$LOG"
    chmod 600 "$LOG"  # request lines can include names you searched for
    (cd "$REPO" || exit 1; nohup "$CRM" serve >>"$LOG" 2>&1 & echo $! > "$PIDFILE")
    chmod 600 "$PIDFILE"
    for _ in $(seq 1 30); do
        if curl -s -o /dev/null "$URL"; then
            echo "Running (pid $(cat "$PIDFILE")): $URL"
            echo "Open it logged in: $CRM open"
            echo "Stop it with: make down"
            return
        fi
        if ! is_crm_serve "$(cat "$PIDFILE")"; then break; fi
        sleep 0.5
    done
    echo "crm serve didn't start. Last lines of $LOG:" >&2
    tail -n 20 "$LOG" >&2
    rm -f "$PIDFILE"
    exit 1
}

down() {
    local pid
    pid="$(running_pid || true)"
    if [[ -z "$pid" ]]; then
        echo "Not running."
        rm -f "$PIDFILE"
        return
    fi
    kill "$pid"
    for _ in $(seq 1 20); do
        is_crm_serve "$pid" || break
        sleep 0.25
    done
    if is_crm_serve "$pid"; then
        kill -9 "$pid"
    fi
    rm -f "$PIDFILE"
    echo "Stopped crm serve (pid $pid)."
}

status() {
    local pid
    pid="$(running_pid || true)"
    if [[ -z "$pid" ]]; then
        echo "Not running. Start it with: make up"
        menubar_status
        daily_check
        return
    fi
    echo "Running (pid $pid, up $(ps -p "$pid" -o etime= | tr -d ' ')): $URL"
    if [[ -f "$PIDFILE" ]]; then echo "Log: $LOG"
    else echo "Started by hand, not by make up (make down still stops it)."; fi
    echo "Folder: $(version)"
    menubar_status
    daily_check
}

version() {  # the commit this folder is on, e.g. "3bf481a Merge pull request #29 …"
    git -C "$REPO" log -1 --format='%h %s' 2>/dev/null || echo "unknown (not a git folder)"
}

pull_latest() {  # fast-forward to GitHub's main when that's safe; otherwise say why not
    [[ -d "$REPO/.git" || -f "$REPO/.git" ]] || return 0
    [[ "${SKIP_PULL:-}" == 1 ]] && { echo "Not checking GitHub (SKIP_PULL=1)."; return 0; }
    local branch behind
    branch="$(git -C "$REPO" rev-parse --abbrev-ref HEAD)"
    if ! git -C "$REPO" -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=10 fetch -q origin main 2>/dev/null; then
        echo "Couldn't reach GitHub: restarting with what's here ($(version))."
        return 0
    fi
    behind="$(git -C "$REPO" rev-list --count HEAD..origin/main)"
    if [[ "$behind" == 0 ]]; then
        echo "Up to date with GitHub."
    elif [[ "$branch" != main ]]; then
        echo "! On branch $branch, not main: not pulling. (main on GitHub has $behind commit(s) this doesn't.)"
    elif git -C "$REPO" pull -q --ff-only origin main; then
        echo "Pulled $behind new commit(s) from GitHub."
    else
        echo "! Couldn't pull (local changes?): restarting with what's here. Run git pull and look." >&2
    fi
}

menubar_restart() {  # new code for the icon too, if it's installed
    if [[ ! -f "$MENUBAR_PLIST" ]]; then
        echo "Menu bar icon: not installed (make menubar adds it)."
    elif launchctl kickstart -k "$DOMAIN/$MENUBAR" >/dev/null 2>&1; then
        echo "Menu bar icon: restarted with the new code."
    else
        echo "! Menu bar icon: couldn't restart it; run make menubar." >&2
    fi
}

menubar_status() {
    if [[ ! -f "$MENUBAR_PLIST" ]]; then echo "Menu bar icon: not installed (make menubar)."; return; fi
    local pid
    pid="$(launchctl print "$DOMAIN/$MENUBAR" 2>/dev/null | awk '/^\tpid = / {print $3}')"
    local up=""
    [[ -n "$pid" ]] && up="$(ps -p "$pid" -o etime= 2>/dev/null | tr -d ' ' || true)"
    if [[ -n "$up" ]]; then echo "Menu bar icon: running (up $up)."
    else echo "Menu bar icon: installed but not running (make restart or make menubar starts it)."; fi
}

daily_check() {  # the daily job runs this folder's code on its own Python; is that still true?
    if [[ ! -x "$DAILY_PY" ]]; then echo "Daily job: not installed (ops/install-daily.sh)."; return; fi
    local where
    if ! where="$("$DAILY_PY" -c 'import crm.cli, crm, os; print(os.path.dirname(crm.__file__))' 2>/dev/null)"; then
        echo "! Daily job: its Python can't load the app (a new dependency?): run ops/install-daily.sh." >&2
    elif [[ "$where" != "$REPO/src/crm" ]]; then
        echo "! Daily job: runs code from $where, not this folder: run ops/install-daily.sh here." >&2
    else
        echo "Daily job: uses this folder's code (it picks up changes on its next 5-minute check)."
    fi
}

restart() {
    pull_latest
    down
    up
    menubar_restart
    daily_check
    echo "Now running: $(version)"
}

logs() {
    if [[ -f "$LOG" ]]; then tail -n "${LINES:-40}" "$LOG"; echo "(Follow it with: tail -f $LOG)"
    else echo "No log yet: make up writes $LOG"; fi
}

case "${1:-}" in
    up) up ;;
    start) up --no-build ;;
    down) down ;;
    restart) restart ;;
    status) status ;;
    logs) logs ;;
    *) echo "usage: ops/web.sh up|start|down|restart|status|logs" >&2; exit 2 ;;
esac
