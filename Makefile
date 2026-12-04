# Shortcuts for running the web app. The work is done by ops/web.sh.
.PHONY: help up down restart status logs menubar menubar-off demo

help:
	@echo "make up           sync from Messages, build the web app, start crm serve in the background"
	@echo "make down         stop crm serve"
	@echo "make restart      pull from GitHub, then down, up and restart the menu bar icon"
	@echo "                  (SKIP_PULL=1 make restart: without pulling)"
	@echo "make status       is it running, which version, the menu bar icon and the daily job"
	@echo "make logs         the last lines of its log"
	@echo "make menubar      show the menu bar icon now and at every login"
	@echo "make menubar-off  remove the menu bar icon"
	@echo "make demo         try the app on made-up people (port 8767; nothing real is touched)"

up:
	@ops/web.sh up

down:
	@ops/web.sh down

restart:
	@ops/web.sh restart

status:
	@ops/web.sh status

logs:
	@ops/web.sh logs

menubar:
	@ops/install-menubar.sh

menubar-off:
	@ops/install-menubar.sh --uninstall

demo:
	@[ -f web/dist/index.html ] || (cd web && ([ -d node_modules ] || npm ci --silent) && npm run --silent build)
	@.venv/bin/crm demo
