# Carmen

[![tests](https://github.com/Son9502/personal-crm/actions/workflows/tests.yml/badge.svg)](https://github.com/Son9502/personal-crm/actions/workflows/tests.yml)
![license: MIT](https://img.shields.io/badge/license-MIT-blue)
![macOS](https://img.shields.io/badge/platform-macOS-lightgrey)

**Carmen** (**C**a**RM**en) is a local-first personal CRM for macOS. It
tracks birthdays, anniversaries and holidays, drafts messages a few days ahead, reminds you,
and sends them through Messages (iMessage or SMS) **only after you approve them**.

Everything stays on your Mac: an encrypted SQLite database, a key in the Keychain,
and no server.

![A short tour: Today, reviewing and approving a draft, the calendar, a contact, connections, the report](docs/images/tour.gif)

<sub>All screenshots are from `make demo`: made-up people, nothing real.</sub>

```
launchd (daily) ─┐
local UI/API ────┼──> core service ──> encrypted DB (SQLCipher + Keychain)
                 │         │  ├──────> sender (AppleScript -> Messages)
                 │         │  └──────> chat.db reader (read-only, metadata only)
                 │         └─────────> LLM drafts (optional, Ollama on localhost)
```

<sub>Carmen is the app's name. The repo, the `crm` command, the `~/.personal-crm` folder and the
Keychain item keep the name personal-crm.</sub>

## What it does

- **Drafts messages ahead of time** for birthdays, anniversaries, holidays and one-offs,
  from your own written messages, a pool, or a local LLM (optional), with their partner's
  and kids' names, their age, how long you've known them or what you call them ("bro",
  "sis") filled in where you ask for it.
  **Improve** asks Ollama on your Mac to fix typos, shorten, warm up or personalize a draft;
  nothing changes until you pick a suggestion. Nothing sends until you approve it, in the web app, the CLI, or by replying to the daily digest.
- **Sends through Messages** each morning at your daily run time, at a time you set, at
  each person's local time if they live abroad, or spread over a window. iMessage or SMS
  is picked from your history with each person; photos, videos and PDFs can go with the
  text, to people and group chats. For people on WhatsApp (suggested from how much you talk there): one tap opens
  WhatsApp with the message filled in.
- **Keeps you in touch:** who you haven't talked to in a while (and who you only text at
  the holidays), notes, follow-up
  reminders, family and gift ideas, and how often you talk (Messages, WhatsApp and call
  counts; never message text). Once a month it suggests who to archive and who to add.
- **Remembers who knows whom:** who introduced you, family, friends and coworkers as a
  graph, with circles (families, group chats, events, tags, and your own like "Book club")
  and suggestions for who might know each other. **Message a circle**: the same note to
  everyone in it, a draft each. **Events** keep who was there, and can draft a thank-you to
  everyone the day after.
- **A web app** on the Mac (a sidebar, and a tab bar on your phone over Tailscale); a menu
  bar icon; a CLI.

## Screenshots

| | |
|---|---|
| ![Today: what needs you, this week, who's been longest](docs/images/today.png) | ![Drafts waiting for approval](docs/images/drafts.png) |
| **Today:** drafts to review, reminders, who to reach out to, this week's dates | **Drafts:** review, edit, approve or skip; nothing sends without you |
| ![A contact: notes, messages waiting, writing a one-off message](docs/images/contact.png) | ![The calendar: birthdays, holidays, events, messages, reminders](docs/images/calendar.png) |
| **A contact:** what's waiting, rhythm, notes, family, gift ideas, history | **Calendar:** dates, holidays, events, messages going out, reminders, who's due |
| ![Connections: who knows whom, as a graph, with circles](docs/images/connections.png) | ![The report: how often you're in touch with each person](docs/images/report.png) |
| **Connections:** how you met (where, when, through whom), who knows whom, circles and suggestions | **Report:** messages each way, usual rhythm, who's slipping (counts only) |
| ![Monthly suggestions: archive or add](docs/images/suggestions.png) | <img src="docs/images/phone.png" alt="The web app on a phone" width="260"> |
| **Tidy-up:** who to archive, who to add, once a month | **On your phone**, over Tailscale (your devices only) |

## Built with

Python 3.12 · FastAPI · SQLCipher (SQLite, encrypted; key in the macOS Keychain) ·
React + TypeScript (Vite) · AppleScript for Messages · launchd · rumps (menu bar) ·
Tailscale (phone access) · Ollama (optional, local). About 1,490 automated tests for the
Python (pytest), 261 for the web app (Vitest) and 77 browser smoke tests (Playwright), plus
a written manual test plan; 46 schema migrations, each with an automatic backup.

## Privacy at a glance

- Everything stays on your Mac: an encrypted database (SQLCipher, key in the Keychain), no
  cloud service, no account.
- It never reads message text from Messages or WhatsApp, or names from call history:
  counts and dates only. (The one exception: your own replies to the digest, to approve
  drafts.)
- Improve sends the model only the draft and, for Personalize, a few facts you allow in
  Settings, and, if you turn on Match my style, a few messages you sent through Carmen with
  every name hidden; never anything from Messages, gift ideas or notes about the person. A
  contact can be marked private.
- The web app only answers on this Mac, or your own devices over Tailscale.

Details: [docs/SECURITY.md](docs/SECURITY.md).

## Setup

Requires macOS, Xcode Command Line Tools (`xcode-select --install`) and
[uv](https://docs.astral.sh/uv/) (`python3 -m pip install --user uv`). No Homebrew or
admin rights needed.

```bash
uv python install 3.12
uv venv --python 3.12 .venv && source .venv/bin/activate
uv pip install -e ".[dev]"

# Encryption: build sqlcipher3 against Apple's CommonCrypto (one-time, ~1 min).
# PyPI has no macOS build, and the default build needs OpenSSL.
ops/build-sqlcipher3.sh
uv pip install ~/.local/sqlcipher/wheels/sqlcipher3-*.whl

cp .env.example .env          # sending stays in dry-run mode until CRM_DRY_RUN=0
crm init                      # creates ~/.personal-crm/crm.db, key goes into the Keychain
make up                       # builds the web app (needs Node.js) and starts it in the background
```

`crm init` is also how you upgrade: it applies any pending schema migrations, after
backing the database up to `crm.db.backup-v<N>`. Every other command does the same.

Just want to poke around first? Set `CRM_INSECURE_DEV=1` in `.env` and skip the
sqlcipher steps. That uses a separate, unencrypted `crm-dev.db`.

Then open the folder in VS Code: `code .`. Accept the recommended extensions and select
the `.venv` interpreter. Tests and debug configs (dry-run) are already wired up.

## Try it first

`make demo` (or `crm demo`) runs the whole app on made-up people at
http://127.0.0.1:8767, logged in. It needs only the Python setup above (not the sqlcipher
steps) and builds the web app if needed (Node.js). It has
its own folder, database and token, never sends anything, and never reads your Messages,
WhatsApp, calls or contacts, so it needs no permissions. `crm --demo <command>` runs any
command on the same made-up data; `crm demo --reset` starts it over.

## First steps

```bash
crm help                        # every command, grouped by task
crm import data/contacts.csv    # or crm import-vcard --from-contacts, or add people one by one
crm plan                        # draft messages for what's coming up
crm open                        # the web app, already logged in: review and approve
ops/install-daily.sh            # run every morning (see the Guide: The daily run)
```

## Documentation

| Page | What's in it |
|---|---|
| [Commands](docs/COMMANDS.md) | Every command with examples, and the CSV import format |
| [Guide](docs/GUIDE.md) | The daily run and replying to its digest, the web app, your phone, the menu bar icon, the local API, backups and key loss |
| [Security](docs/SECURITY.md) | What it reads and stores, and how it's locked down |
| [Changelog](CHANGELOG.md) | What each version added |
| [Test plan](docs/TEST_PLAN.md) · [Automated tests](docs/AUTOMATED_TESTS.md) | The manual checks on a real Mac, and what the test suite covers |

## Development

```bash
pytest                         # Python tests: a temp, unencrypted DB and dry-run sending
ruff check src tests           # Python lint (uv pip install -e ".[dev]" installs it)
cd web && npm test             # web app tests (Vitest): logic, hooks and components
cd web && npm run lint         # web app lint (oxlint)
cd web && npm run build        # web app type-check and build
pytest -m smoke                # every page in headless Chromium against a fresh demo (below)
ops/screenshots.sh             # regenerate docs/images from a fresh demo (below)
```

The smoke tests and screenshots need Playwright once: `uv pip install -e ".[smoke]" pillow`
and `.venv/bin/playwright install chromium`. `make help` lists the shortcuts for running
the app (`make up`, `make restart`, `make demo`, …).

What the automated checks cover: [docs/AUTOMATED_TESTS.md](docs/AUTOMATED_TESTS.md).
The manual tests to run on a real Mac: [docs/TEST_PLAN.md](docs/TEST_PLAN.md).

## Contributing

Carmen is a personal project: open source, but not taking pull requests (one from outside is
closed automatically). Bug reports and ideas are welcome as issues, and forks are welcome under
the license. Details: [CONTRIBUTING.md](CONTRIBUTING.md). Security problems: report them
privately ([.github/SECURITY.md](.github/SECURITY.md)).

## Credits

The city list behind "type a city" time zones is from [GeoNames](https://www.geonames.org),
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) (rebuilt by
`ops/build-cities.py`).

## License

MIT: see [LICENSE](LICENSE).
