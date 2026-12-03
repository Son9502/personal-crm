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
```

`crm init` is also how you upgrade: it applies any pending schema migrations, after
backing the database up to `crm.db.backup-v<N>`. Every other command does the same.

Just want to poke around first? Set `CRM_INSECURE_DEV=1` in `.env` and skip the
sqlcipher steps. That uses a separate, unencrypted `crm-dev.db`.

Then open the folder in VS Code: `code .`. Accept the recommended extensions and select
the `.venv` interpreter. Tests and debug configs (dry-run) are already wired up.

## Daily use

```bash
crm help                                    # all commands, grouped by task
crm help occasion add                       # details and examples for one command

cp contacts.example.csv data/contacts.csv   # edit with real people (git-ignored)
crm chats                                   # your group chats: name, members, last active, id
crm chats --name family                     # only chats whose name, members or id contain it
crm chats --number 2065550101 --number 2065550102   # chats with all of these people (any format)
crm chats --months 3                        # only chats active in the last 3 months
crm chats --since 2026-06-01 --name trip    # filters combine
crm chats --all --name +1206                # include one-to-one chats
crm contact add "Family" "any;+;chat123..." --group   # paste the id crm chats shows
crm import data/contacts.csv
crm import-vcard --from-contacts --new-only        # people from the Contacts app you don't have yet
crm import-vcard --from-contacts --existing-only   # just fill in birthdays etc. for people you have
crm import-vcard ~/Desktop/Contacts.vcf     # from Apple / Google Contacts: shows, then asks
crm import-vcard Contacts.vcf --months 6    # only people you've messaged in the last 6 months
crm import-vcard Contacts.vcf --with-birthday --tag imported
crm export                                  # readable CSV backup (unencrypted; see Backups)

# or manage people directly (no CSV needed)
crm contact add "Sam Rivera" +12065550199 --notes "Gym buddy"
crm contact add "Sam Rivera" +12065550199 --also sam@icloud.com   # other numbers / emails they use
crm contact edit 4 --also +12065550188 --drop old@example.com
crm occasion add 1 birthday 1990-06-02     # or MM-DD; add --lead-days 7 for more notice
crm occasion add 1 holiday Christmas       # any name from crm holiday list
crm occasion add 1 custom 06-01 --label Graduation --template "Congrats, {first}!"
crm contact list / crm occasion list --contact 1
crm contact edit 1 --handle +12065550100   # same contact, history kept
crm contact edit 1 --nickname Rob           # {first} in messages becomes "Rob"
crm occasion edit 2 --date 06-03           # pending messages for the old date are skipped
crm contact remove 1                        # asks first; deletes their messages too

# tags: give a holiday to everyone with a tag, including people tagged later
crm tag add family 1 4 7                    # tags are made the first time you use them
crm holiday assign Christmas --tag family
crm holiday exclude Christmas 7             # everyone in family except #7
crm holiday show Christmas                  # who gets it, directly or via a tag
crm contact list --tag family              # --sort name (default), id, or recent

# holiday messages: personal > tag > pool > default template (first match wins)
# zsh tip: a ! right before a closing " eats the quote (you get a dquote> prompt).
# Use single quotes ('Happy Valentine’s, {first}!') or add `setopt no_bang_hist` to ~/.zshrc.
crm message add Christmas "Merry Christmas Mom, love you!" --contact 1
crm message add Christmas "Happy holidays, {first}!" --tag coworkers
crm message add Christmas "Merry Christmas, {first}! 🎄" --pool   # add several for variety
crm message import Christmas christmas.txt # a pool from a file, one message per line
crm reroll 12                              # swap a pool draft for a different pool message
crm message list --holiday Christmas
crm contact edit 4 --wants-personal        # flag their drafts until a personal one is written
crm redraft 12                             # re-pick after adding or editing messages
crm message choose 12 friends              # someone in two tags: pick which tag's message

# holidays: same day every year, nth weekday of a month, or a date listed per year
crm holiday list                            # soonest first; --sort name or --sort id
crm holiday add "Labor Day" --rule "1st mon sep"
crm holiday add Diwali --listed 2026-11-08 2027-10-29
crm holiday edit Easter --add-date 2036-04-13   # crm plan warns when dates run out
crm holiday edit Christmas --greeting "Happy holidays"
crm holiday edit Christmas --lead-days 7    # default for everyone who gets it

crm plan                     # draft anything coming up within each occasion's lead_days
crm outbox --status draft    # review
crm edit 4 "Merry Christmas, Alex! Miss you"
crm approve 4 5 6            # nothing sends until approved
crm approve --holiday Christmas --source pool   # in bulk: shows them, asks first
crm skip --holiday Halloween --tag coworkers     # bulk skip works the same way
crm send-due                 # sends approved messages whose date has arrived

# a one-off message, not for an occasion (still needs approval)
crm write 4 "Congrats on the new job!"            # draft for today; prints its id
crm write 4 "Good luck tomorrow" --on 2026-12-03 --label Interview
crm approve 12
crm send-now 12              # send it now instead of at the next run
crm send-test                # really texts you (CRM_MY_HANDLE) to check Messages works

# when sending goes wrong
crm outbox --status failed   # errors are shown under each message
crm retry 4                  # try a failed message again
crm unskip 4                 # bring back a skipped message as a draft
crm verify                   # check Messages for what really happened (needs Full Disk Access)
crm resolve 4 sent           # settle an 'unknown' message yourself
crm contact edit 4 --service sms   # Android contact: send as SMS via your iPhone

crm sync-stats               # last-contacted dates and monthly activity (needs Full Disk Access)
crm stale --days 90          # who you haven't talked to in a while
crm report                   # last 6 months per person, longest silence first, with a trend
crm report --tag family --months 12
crm report --by-tag          # per tag: in touch, last 30 days, who you weren't in touch with
crm report --sort most       # or least / name; the default is longest silence first
crm contact list --sort frequent   # most messages in the last 3 months first
crm contact list --days 30          # most in touch over the last 30 days (or --months 12)
crm patterns 4               # who starts, reply speed, when you talk, kinds of messages
crm patterns 4 --ai          # plus a plain-words summary from your local Ollama model
crm report --slipping        # people it's been at least twice their usual gap with
crm report --contact 4       # also says "usually every 9 days; it's been 30 days"
crm report --contact 4       # one person, month by month
crm report --quiet           # only people you weren't in touch with at all
crm serve                    # local API at http://127.0.0.1:8765/docs
```

Keeping in touch: notes, follow-ups and who's due a message (also on the web app's
**Reach out** page):

```bash
crm contact show first last --name Sam              # look someone up (--handle, --tag, --json)
crm note add 4 "Started a new job at the library"     # a dated note (--on YYYY-MM-DD)
crm note list 4                                       # notes, calls and catch-ups, newest first
crm remind add 4 "ask how the interview went" --in 2w # or --on 2027-01-15
crm remind list                                       # open reminders; crm remind done 3
crm tag edit close-friends --every 30d                # reach out to them at least monthly
crm contact edit 4 --every 3w                         # their own interval (never / tags)
crm contact duplicates                                # likely duplicates; crm contact merge 4 9
crm family add 4 son --name Leo --birthday 2021-12-04   # family; crm family list 4
crm gift add 4 "the new Le Guin book"                 # in the digest before their birthday
crm settings set send_spread 60                       # spread the day's messages over an hour
crm due                                               # who's due, with their latest note
crm calendar --days 30                                # what's coming up, day by day
crm touched 4 --call                                  # a call counts as being in touch
crm snooze 4 --days 14                                # not now
```

**Replying to the digest.** When the digest is texted to you (`CRM_MY_HANDLE`), reply to
it from your phone, one command per line:

| Reply | Does |
|---|---|
| `y 4 5` (or `yes`, `ok`) | approve drafts #4 and #5 |
| `y all` | approve every draft the latest digest listed |
| `skip 6` (or `n`) | skip draft #6 |
| `done 3` | mark reminder 3 done |
| `snooze 4` / `snooze 4 2w` | no reach-out reminder for #4 for a week / two weeks |
| `called 4` / `saw 4` | log a call / a catch-up in person |

Within 15 minutes you get a `crm: ...` text saying what was done (`crm replies` applies
them right away; `crm replies --list` shows what replies did). A draft is only approved
if a digest in the last week showed it and its text hasn't changed since; edited drafts
need the app. Messages that aren't commands are ignored.

`crm run-daily` does sync -> verify -> plan -> send -> digest. The digest lists new drafts,
reminders due, who to reach out to, relatives' birthdays this week ("Sam Lee's son Leo
turns 5 on Fri Dec 4") and gift ideas two weeks and one week before a birthday; if
`CRM_MY_HANDLE` is set, it's texted to you (notes and gift ideas included, so they travel
through Messages to your own number). To run it every morning (at
9:05, or the time you choose in Settings or with `crm settings set daily_run_time 8:30`):

```bash
ops/install-daily.sh                 # fills in your paths and loads the launchd jobs
ops/install-daily.sh --uninstall     # stops and removes them
```

The job runs with **its own copy of Python** in `~/.personal-crm/runtime`. Give that
copy **Full Disk Access** (the script prints its path; the job runs Python directly, not
through Terminal, so Terminal's access doesn't count). Because macOS grants the
permission per program file, no other Python script on this Mac gets it. Rerun the script
after a dependency changes. Each run is logged with a dated header in
`~/.personal-crm/daily.log`, which is owner-only and keeps the last 30 runs (it holds names
and message text). The job checks every 5 minutes and runs once a day at or after your
daily run time (`crm run-daily --if-due`), so changing the time needs no reinstall; if
you installed the job before that setting existed, run `ops/install-daily.sh` once. A Mac
asleep at that time runs the job when it wakes;
one that's shut down skips that day (and messages more than a day late aren't sent).
While `CRM_DRY_RUN=1` the job only prints; set `CRM_DRY_RUN=0` in `.env` to go live.

### CSV format

| column | example | notes |
|---|---|---|
| name | Alex Kim | |
| nickname | Jo | optional; `{first}` uses it instead of the first word of the name |
| kind | person / group | |
| handle | +12065550101, email, or chat id | groups use the id from `crm chats` |
| birthday | 1995-03-14 or 03-14 | year enables `{years}` in templates |
| anniversary | 2021-09-18 | |
| holidays | Christmas;New Year | any names from `crm holiday list` (case doesn't matter) |
| tags | family;close-friends | made if new; they also get holidays given to those tags |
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
- **Never sends twice:** a real send is marked `unknown` before Messages is asked to send
  it. If Messages times out or the app crashes, the message stays `unknown` and is never
  retried automatically; `crm verify` (or you, with `crm resolve`) settles it.
- **Limits:** at most `CRM_MAX_SENDS` (default 25) messages per run, and `CRM_PAUSE=1`
  stops all sending, including the local-time sends between daily runs.
- **Spread out, if you like:** with "Spread the day's messages over" (Settings, or
  `crm settings set send_spread 60`), each message goes at its own random minute in that
  window after your daily run time (theirs, with a time zone), so people don't all get
  theirs at the same moment. Each message's minute never changes; late ones don't wait.
  Between daily runs nothing goes out before your daily run time or after 9 PM.
- **Never late at night where they are:** a message to someone with a time zone waits
  for your daily run time there, and isn't sent after 9 PM there.
- **No injection into AppleScript:** message text is passed as an argument, never
  spliced into the script.
- **On your phone, only over Tailscale and only for you** (`crm phone on`): crm serve
  still listens on 127.0.0.1; Tailscale (`tailscale serve`, HTTPS) passes requests from
  your own devices through. Requests that come through Tailscale must be for this Mac's
  Tailscale address and carry your Tailscale login, or they're refused; Funnel (public
  sharing) is refused. Pairing codes work once for 10 minutes, only their hash is
  stored, and 10 wrong tries cancel the current code. The phone's cookie is Secure, and
  responses there carry HSTS. `crm phone off` stops it; "Log out all the others" ends
  every other session.
- **API is localhost-only and always needs `X-CRM-Token`** (random, kept in the Keychain;
  `crm api-token` prints it). Requests from other websites (`Origin`) or via DNS rebinding
  (`Host`) are rejected.
- **Web app login** swaps the token for a random session cookie that page scripts can't
  read (HttpOnly) and that other sites never send (SameSite=Strict). It lasts 30 days and
  survives restarts; the database keeps only its hash. `crm open` and the menu bar log in
  with a one-time link (works once, for a minute, only on this Mac, never through
  Tailscale); the token never goes in a URL. `crm phone off` logs every phone out. The app's pages may only load their own files and talk only to
  this server (Content-Security-Policy), and can't be framed by another site.
- **LLM is opt-in and local** (Ollama). Only first name, occasion and notes are sent, and
  only to Ollama on this Mac: an Ollama cloud model (`…-cloud`) or a `CRM_OLLAMA_URL` on
  another machine is refused (drafts keep their text, and the daily digest says why)
  unless you set `CRM_OLLAMA_ALLOW_REMOTE=1`.
- **Activity is counts only:** `sync-stats` stores how many messages you sent and received
  per contact per day and per month. Message text is never read, with one exception
  below. A person's activity
  counts all their numbers and emails (`--also`), and people you add are synced straight
  away (when Messages history can be read).
- **The one exception: your replies to the digest.** To approve by replying (`y 4 5`),
  the app reads the text of messages in **your chat with yourself** (`CRM_MY_HANDLE`),
  only those sent after a digest from the last week. Which chat that is comes from
  metadata first; the text query is limited to that chat, so no other conversation's
  text is read (tests check this). Only replies that are commands act; the rest are
  ignored, and only the parsed command (`approve 4 5`) is stored, never the text. A
  draft is approved only if a recent digest showed it to you and its text hasn't changed.
- **WhatsApp is counts only too, and read-only:** if the WhatsApp desktop app is on this
  Mac, `sync-stats` and the daily run open its database read-only and read, per one-to-one
  chat, only its id and each message's time and direction. Never text, never names, never
  group chats (a test makes SQLite refuse any read of those columns). Private-id ("LID")
  chats are turned into phone numbers from WhatsApp's own id/number columns only.
  `CRM_WHATSAPP=0` turns it off.
- **Call history is counts and times only, read-only:** `sync-stats`, the daily run and
  adding someone open macOS's `CallHistory.storedata` read-only and read, per call, the
  other person's number or email, when, which way and how long. A SQLite authorizer
  refuses every other column (the name and place macOS keeps with a call) and the
  participants table, so a mistake fails instead of reading more. Group FaceTime calls
  are left out. `CRM_CALLS=0` turns it off; tests never open the real file.
- **The Contacts app is read only when you ask** (Import → Read the Contacts app, or
  `crm import-vcard --from-contacts`), over Apple events, so macOS asks you once. Only
  names, nickname, numbers, emails, birthday, other dates and group names are asked for;
  never notes, addresses or photos. Nothing is saved until you import, and then only the
  people you pick. Tests can't reach the real Contacts app (`conftest.py` blocks it).
- **Full Disk Access goes to a private Python** (`~/.personal-crm/runtime`), not the shared
  one, so other scripts can't read your files through it. The daily log is owner-only and
  trimmed to the last 30 runs.
- **Backups:** see below. Turn on FileVault.

## Web app

A browser screen for the drafts, served by `crm serve` at **http://127.0.0.1:8765/app/**.
React + TypeScript, built with Vite into `web/dist/` (not committed). Build it once, and
again after pulling changes to `web/`:

```bash
cd web
npm install        # first time, or when package.json changes
npm run build
cd ..
crm serve          # restart it if it was already running
```

Or let `make` run those steps and keep the server in the background, from the repo folder:

```bash
make up        # sync from Messages, build the web app, start crm serve in the background
make down      # stop it
make restart   # down, then up: after pulling changes
make status    # is it running, and where
make logs      # the last lines of its log (~/.personal-crm/serve.log, owner-only)
```

How it behaves:
- **Messages sync:** `make up` skips it with a note if the terminal has no Full Disk Access.
  The web app still starts, with the counts from the last sync.
- **Already running:** `make up` says so instead of starting a second copy. If another
  program holds port 8765, it refuses to start.
- **What `make down` stops:** only `crm serve`, including one you started by hand. It
  never touches the database, the Keychain or the daily job.
- **The log:** it starts fresh on every `make up`.

Run `crm open` (or click the menu bar icon) and the app opens already logged in. You can
also open http://127.0.0.1:8765/app/ and paste `crm api-token`. Either way you stay logged
in for 30 days, through restarts. So far it has:

- **Drafts:** tabs for To review, Approved, Needs attention (failed / unknown), Sent and
  Skipped. Each draft can be approved, edited, redrafted, rerolled (pool), switched to
  another tag's message, skipped or unskipped; an unknown send can be marked sent or not.
  Approved messages due today have **Send now**.
- **Bulk approve / skip** by holiday, tag and source, always with a preview first.
- **Check for new drafts** (the same as `crm plan`).
- **Contacts:** search, filter by tag, sort by last in touch or most in touch over the last
  7 or 30 days or 3, 6 or 12 months, add a contact. Adding a
  group chat lists your Messages group chats (searchable by name, member or number);
  pick one and its id and name are filled in.
- **A contact's page:** edit their details and tags, add, edit and remove occasions, see
  what's waiting to send and their history, and **Write a message**: save it as a draft,
  approve it for a later date, or send it now. Every send shows the exact text and asks
  first, and the top bar says when sending is paused or in dry run.
  Their personal holiday messages are listed and written there too.
- **Holidays:** every holiday with its next date; add one (same date every year, a weekday
  rule, or a date per year); on its page, edit the name, greeting, days ahead and date
  rule, add or remove listed dates, give it to tags, exclude or include people, see who
  gets it, and write its messages (personal, tag, pool) or import a pool.
- **Tags:** create one with its first members, add and remove people, rename, delete, see
  the holidays it gives, and write its holiday messages.
- **Editing a written message** lists the unsent drafts that still use the old wording,
  with a **Redraft them** button (the terminal prints the matching `crm redraft` ids).
- **Report:** everyone (or one tag) over the last 3 to 24 months, longest silence first
  (or most / fewest messages, or name):
  messages sent and received, months in touch, a monthly trend, each person's usual
  rhythm, last in touch with a **slipping** marker; summary figures; a per-tag view with
  the median gap and who's slipping. Each contact's page says their rhythm ("usually every
  9 days; it's been 30 days") above a 12-month activity chart (with a table view).
- **Conversation patterns** on each contact's page: who starts conversations, typical
  reply time each way, messages by hour and weekday, kinds of messages (photos, links,
  reactions, ...), sent vs received, a plain summary, and **Describe with Ollama** when a
  local model is set up. Report has a **You start** column.
- **Import contacts:** Contacts → Import from Contacts (.vcf): choose an exported vCard
  file, narrow it (name, birthday, messaged recently), untick anyone, add tags, import.
- **Settings** (top bar): theme, accent colour, font, text size, date and time format,
  results per page, when the daily run happens, and downloading your contacts as a .vcf.
- **Help** (top bar): how a message goes from draft to sent, each page, approving by
  reply, the menu bar icon, privacy, what to do when something goes wrong, and the
  commands used most.

Working on the UI: run `crm serve`, then `cd web && npm run dev` and open
http://127.0.0.1:5173/app/ for hot reload. `npm run lint` checks the code.

### Menu bar icon

```bash
make menubar       # show it now and at every login (installs rumps the first time)
make menubar-off   # remove it
```

A ✉ in the menu bar with the number of drafts waiting next to it (`✉ 3`). A `!` means a
send failed or needs checking in Messages; ⏸ means sending is paused. Its menu lists, with
counts only (never names, since the menu bar is on screen for anyone to see):

- drafts waiting, sends to check and failed sends (each opens Drafts on the right tab)
- reminders due and people to reach out to (open Reach out)
- paused or dry run, and when the daily job last ran (flagged as late after 26 hours)
- Open web app, Start / Stop web app (`make up` without rebuilding, and `make down`), Refresh, Quit

Clicking an item when the web app isn't running starts it first, from the last build (run
`make restart` after pulling changes to rebuild). The counts refresh every 15 seconds and
whenever you open the menu. Quit keeps it closed until the next login or `make menubar`. It reads `.env` when it
starts, so run `make menubar` again after changing it.

How it runs: `crm menubar`, as a launchd login item (`com.personal-crm.menubar`) using the
project's own Python. It never reads Messages, so it isn't given Full Disk Access, and it
never sends anything. Errors, including why the web app didn't start, go to
`~/.personal-crm/menubar.log` (owner-only).

## Local API

`crm serve` runs it at http://127.0.0.1:8765 (interactive docs at `/docs`). Every request
needs the `X-CRM-Token` header (`crm api-token`). It does what the CLI does, with the same
rules and error messages; errors come back as `{"detail": "..."}` with 400, or 404 for
an unknown id or name.

| Area | Endpoints |
|---|---|
| Outbox | `GET /outbox` (with `tag_choices` and notes), `PATCH /outbox/{id}`, `POST /outbox/{id}/approve` · `skip` · `unskip` · `redraft` · `reroll` · `choose` · `resolve` · `send` (approved and due: sends now), `POST /outbox/bulk` (`preview: true` lists without changing), `GET /status` (paused, dry run) |
| Web login | `GET` / `POST` / `DELETE /session` (the web app's cookie; scripts use the header) |
| Contacts | `GET /contacts` (with tags), `GET /contacts/stale`, `GET /contacts/{id}` (tags, occasions with next dates, last contact, recent messages), `POST /contacts` (can take `tags`, `nickname`, `wants_personal`), `PATCH /contacts/{id}` (`tags` replaces the list), `DELETE /contacts/{id}?confirm=true` |
| Occasions | `GET /occasions` (`?contact_id=`), `GET` / `PATCH` / `DELETE /occasions/{id}`, `POST /contacts/{id}/occasions` (`{"kind": "holiday", "holiday": "Christmas"}` or `{"kind": "birthday", "date": "MM-DD"}`) |
| One-off messages | `POST /contacts/{id}/messages` (`{"body": "...", "send_on": "YYYY-MM-DD", "label": "..."}`; a draft) |
| Planning | `POST /plan` (optional `{"today": "YYYY-MM-DD"}`): the new drafts and holiday warnings |
| Holidays | `GET /holidays`, `GET /holidays/{name or id}`, `POST /holidays`, `PATCH` / `DELETE /holidays/{name or id}`, `POST /holidays/{h}/tags`, `DELETE /holidays/{h}/tags/{tag}`, `POST /holidays/{h}/exclusions`, `DELETE /holidays/{h}/exclusions/{contact id}` |
| Tags | `GET /tags`, `GET` / `POST /tags/{tag}/contacts`, `DELETE /tags/{tag}/contacts/{contact id}`, `PATCH` / `DELETE /tags/{tag}` |
| Messages | `GET /messages`, `POST /messages`, `POST /messages/import`, `PATCH` / `DELETE /messages/{id}`; changes return `stale_drafts` to redraft |

## Backups and key loss

**Losing the key means losing the database.** `crm.db` (and every `crm.db.backup-v<N>`)
is encrypted with a random key that exists in one place: your Mac's login keychain,
item `personal-crm` / `db-key`. It is **not** synced to iCloud. There is no recovery
without it: no password reset, no back door. A new Mac, a wiped Mac, or a deleted
Keychain item all mean the database can't be opened.

Do both of these, once now and again after big changes:

1. **Save the key in your password manager.** One command at a time:
   - Copy it to the clipboard (macOS asks you to allow access):
     `security find-generic-password -s personal-crm -a db-key -w | pbcopy`
   - Paste it into a new password-manager entry and save it (64 characters, 0-9 and a-f).
   - Clear the clipboard: `pbcopy < /dev/null`
2. **Keep a readable export** with `crm export`: plain CSV files that need no key (see
   below). They're unencrypted, so store them like any private document.

**Restoring on a new Mac:** copy `~/.personal-crm/crm.db` over (Time Machine, or by
hand), set up the project, put the key back in the Keychain, then run `crm init`:
Run these one at a time. The first asks for a "password": paste the key from your
password manager.
```bash
security add-generic-password -s personal-crm -a db-key -U -w
crm init
```
Do this before any other `crm` command. Otherwise `crm` makes a new key, and the
database fails with "file is not a database". If that happens, run the same
`security add-generic-password ... -U -w` with the old key; `-U` replaces the new one.

**If the key is gone for good:** start a fresh database (move the old `crm.db` aside),
then `crm import <export>/contacts.csv` to bring back contacts, nicknames, birthdays,
anniversaries, directly given holidays and tags. The other export files (holidays,
messages, occasions, outbox) are for reference: re-create those by hand, or ask for an
import of them to be built.

### What `crm export` writes

`crm export` (default folder `~/.personal-crm/exports/<date-time>/`, owner-only) writes:

| File | Contents |
|---|---|
| `contacts.csv` | Same columns as `crm import`, so it can be imported again, plus service, time zone and the wants-personal flag |
| `occasions.csv` | Every occasion: date, lead days, template, and whether it came from a tag |
| `holidays.csv` | Each holiday's rule, listed dates, greeting, lead days, tags and exclusions |
| `messages.csv` | Written personal, tag and pool messages |
| `outbox.csv` | Every draft and sent message, with status and errors |

## Development

```bash
pytest                       # uses a temp, unencrypted DB and dry-run sending
ruff check src tests         # Python lint (uv pip install -e ".[dev]" installs it)
cd web && npm run lint && npm run build   # web app: lint, type-check, build
```

What the automated checks cover: [docs/AUTOMATED_TESTS.md](docs/AUTOMATED_TESTS.md).
The manual tests to run on a real Mac: [docs/TEST_PLAN.md](docs/TEST_PLAN.md).
