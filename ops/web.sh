#!/usr/bin/env bash
# Run the web app (crm serve) in the background, and stop it again. Used by the Makefile:
#   make up        sync from Messages, build the web app, start crm serve
#   (start)        the same without building: what the menu bar icon uses
#   make down      stop crm serve
#   make restart   down, then up (after pulling changes)
#   make status    is it running, and where
#   make logs      the last lines of its log
#
# Only ever stops a crm serve: never touches the Keychain, the database or the daily job.
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
CRM_HOME="${CRM_HOME:-$HOME/.personal-crm}"
PIDFILE="$CRM_HOME/serve.pid"
LOG="$CRM_HOME/serve.log"
PORT=8765
URL="http://127.0.0.1:$PORT/app/"
CRM="$REPO/.venv/bin/crm"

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
            echo "Log in with the token from: $CRM api-token"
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
        return
    fi
    echo "Running (pid $pid, up $(ps -p "$pid" -o etime= | tr -d ' ')): $URL"
    if [[ -f "$PIDFILE" ]]; then echo "Log: $LOG"
    else echo "Started by hand, not by make up (make down still stops it)."; fi
}

logs() {
    if [[ -f "$LOG" ]]; then tail -n "${LINES:-40}" "$LOG"; echo "(Follow it with: tail -f $LOG)"
    else echo "No log yet: make up writes $LOG"; fi
}

case "${1:-}" in
    up) up ;;
    start) up --no-build ;;
    down) down ;;
    restart) down; up ;;
    status) status ;;
    logs) logs ;;
    *) echo "usage: ops/web.sh up|start|down|restart|status|logs" >&2; exit 2 ;;
esac
