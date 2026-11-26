# personal-crm

A local-first personal CRM for macOS. It tracks birthdays, anniversaries and holidays,
drafts messages a few days ahead, reminds you, and sends iMessages **only after you approve them**.

Everything stays on your Mac: an encrypted SQLite database, a key in the Keychain,
and no server.

```
launchd (daily) ─┐
local UI/API ────┼──> core service ──> encrypted DB (SQLCipher + Keychain)
                 │         │  ├──────> sender (AppleScript -> Messages)
                 │         │  └──────> chat.db reader (read-only, metadata only)
                 │         └─────────> LLM drafts (optional, Ollama on localhost)
```

## Setup

Requires macOS, Python 3.11+, and Homebrew.

```bash
brew install sqlcipher
python3 -m venv .venv && source .venv/bin/activate

# sqlcipher3 compiles against Homebrew's sqlcipher
export C_INCLUDE_PATH="$(brew --prefix sqlcipher)/include"
export LIBRARY_PATH="$(brew --prefix sqlcipher)/lib"
pip install -e ".[secure,dev]"

cp .env.example .env          # sending stays in dry-run mode until CRM_DRY_RUN=0
crm init                      # creates ~/.personal-crm/crm.db, key goes into the Keychain
```

Just want to poke around first? Set `CRM_INSECURE_DEV=1` in `.env` and skip the
sqlcipher steps (`pip install -e ".[dev]"`). That uses a separate, unencrypted `crm-dev.db`.

Then open the folder in VS Code: `code .`. Accept the recommended extensions and select
the `.venv` interpreter. Tests and debug configs (dry-run) are already wired up.

## Daily use

```bash
cp contacts.example.csv data/contacts.csv   # edit with real people (git-ignored)
crm chats                                   # find group chat ids for the CSV
crm import data/contacts.csv

crm plan                     # draft anything coming up within each occasion's lead_days
crm outbox --status draft    # review
crm edit 4 "Merry Christmas, Alex! Miss you"
crm approve 4 5 6            # nothing sends until approved
crm send-due                 # sends approved messages whose date has arrived

crm sync-stats               # last-contacted dates from chat.db (needs Full Disk Access)
crm stale --days 90          # who you haven't talked to in a while
crm serve                    # local API at http://127.0.0.1:8765/docs
```

`crm run-daily` does sync -> plan -> send -> digest. If `CRM_MY_HANDLE` is set, the
digest of new drafts gets texted to you. To run it every morning, edit the paths in
`ops/com.personal-crm.daily.plist` and load it with `launchctl` (instructions in the file).

### CSV format

| column | example | notes |
|---|---|---|
| name | Alex Kim | |
| kind | person / group | |
| handle | +12065550101, email, or chat id | groups use the id from `crm chats` |
| birthday | 1995-03-14 or 03-14 | year enables `{years}` in templates |
| anniversary | 2021-09-18 | |
| holidays | Christmas;New Year | names from `FIXED_HOLIDAYS` in `occasions.py` |
| notes | College roommate | private, encrypted, sent to the LLM only if enabled |

## Security model

- **Encrypted at rest:** SQLCipher with a random 256-bit key stored in the macOS Keychain
  (`personal-crm` / `db-key`). The DB file is `chmod 600` and its folder `700`.
- **Stores less:** dates, notes and last-contacted timestamps only. Message text from
  chat.db is never selected, let alone stored.
- **chat.db is opened read-only** (`mode=ro`), so bugs can't touch your Messages history.
- **Approval gate:** only `approved` outbox rows are sent, and editing an approved
  message drops it back to `draft`.
- **No late greetings:** an approved message more than a day past its date is marked
  `failed` ("missed") instead of being sent.
- **Dry run by default:** `CRM_DRY_RUN=1` until you deliberately turn it off.
- **No injection into AppleScript:** message text is passed as an argument, never
  spliced into the script.
- **API is localhost-only,** with an optional `X-CRM-Token`.
- **LLM is opt-in and local** (Ollama). Only first name, occasion and notes are sent.
- **Backups:** copy `~/.personal-crm/crm.db`. It's useless without the Keychain key, so
  back that up too (iCloud Keychain does this for you). Turn on FileVault.

## Development

```bash
pytest           # uses a temp, unencrypted DB and dry-run sending
```
