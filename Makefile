# Shortcuts for running the web app. The work is done by ops/web.sh.
.PHONY: help up down restart status logs menubar menubar-off

help:
	@echo "make up           sync from Messages, build the web app, start crm serve in the background"
	@echo "make down         stop crm serve"
	@echo "make restart      down, then up (after pulling changes)"
	@echo "make status       is it running, and where"
	@echo "make logs         the last lines of its log"
	@echo "make menubar      show the menu bar icon now and at every login"
	@echo "make menubar-off  remove the menu bar icon"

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
