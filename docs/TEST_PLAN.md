# personal-crm test plan

How personal-crm is tested: what the automated suite covers, what has to be checked by
hand on a real Mac, and when to run each.

**Ground rules for every test**

- Automated tests never touch your real data, Keychain, Messages, or network. They use
  temporary databases, dry-run sending, fake keys and a fake `chat.db`.
- Manual tests that really send only text **you**, or a friend who knows they're helping.
- Prefer one-off overrides on the command line (`CRM_DRY_RUN=0 crm send-due`) to editing
  `.env`, so nothing is left in "really send" mode by accident.
- Phone numbers in examples are fictional (`555-01xx`).

---

## 1. Automated tests

### Running them

```bash
cd ~/Dev\ Projects/Full-Stack\ Projects/personal-crm
source .venv/bin/activate
pytest                 # everything, ~1 second
pytest tests/test_reliability.py -v    # one area, with test names
```

`test_encrypted_database` needs the sqlcipher3 module (see README > Setup) and is
skipped where it isn't installed, such as in CI.

**CI:** GitHub Actions runs the suite on every push and pull request, on Python 3.11 and
3.12 (`.github/workflows/tests.yml`). Results are on the repo's Actions tab, and
`gh run list` shows them in the terminal.

### What they cover (505 tests)

| Area | File | Tests | What's checked |
|---|---|---|---|
| Date logic | `test_occasions.py` | 13 | Next occurrence this year / next year / today; Feb 29 in non-leap years; the lead-day window; parsing `YYYY-MM-DD` and `MM-DD`; impossible dates (`04-31`, month 13, Feb 29 in a non-leap year) rejected. |
| End-to-end flow | `test_flow.py` | 5 | CSV import -> plan -> approve -> send (dry run); planning twice creates no duplicates; nothing sends without approval; editing an approved message requires re-approval; birthday template uses the first name; a greeting more than a day late is not sent, one day late still is. |
| Database | `test_db.py` | 7 | New database gets the latest schema; reconnecting applies nothing; a pre-migration database is adopted and backed up (owner-only); a failing migration rolls back completely; a database newer than the code is refused; migration numbering has no gaps; **encrypted database** has no readable text and refuses a wrong key. |
| Holidays | `test_holidays.py` | 47 | Weekday rules (Thanksgiving, Mother's Day, last Monday of May, months starting or ending mid-week); rule parsing and bad rules; listed holidays have no date in unlisted years; next date wraps into next year; **seeded Easter dates match the Easter algorithm**; migration 0003 links existing holiday occasions and turns unknown names into fixed holidays; add fixed / rule / listed holidays and every validation error; lookup by name ignores case and curly apostrophes; weekday holiday drafted on its date; **a listed holiday with no date isn't drafted and `plan` warns**; greetings; **changing a holiday's date skips pending messages for the old date and redrafts**, edits that keep the date leave them alone; rename carries to contacts; remove needs `--force` when in use and keeps sent history; CSV import by any holiday name; CLI commands, `--sort` on `holiday list` and `occasion list`, and `plan` warnings. |
| Tags | `test_tags.py` | 19 | Tag and untag (names case-insensitive, no duplicates); name validation; unknown contact creates nothing; rename and delete; **a holiday given to a tag reaches everyone with it, including people tagged later**, drafted with the holiday's greeting; someone in two tags gets it once; **untagging takes it back and skips pending messages, sent history kept**; direct holidays never touched by tags; adding a tag-given holiday directly keeps it after the tag goes; **exclusions** hold even when another tag gives the holiday, and `include` undoes them; removing a tag-given occasion excludes instead of coming back; holiday default lead days, per-person overrides survive a default change; CSV `tags` column, re-import removes nothing; CLI round trip; `contact list --sort` by name, id or most recently in touch. |
| Holiday messages | `test_messages.py` | 32 | Default when nothing is written; **priority personal > tag > pool**; an occasion's own template counts as personal; a year-specific message wins that year only, other years' messages ignored; messages reused every year; **editing a message flags drafts made from the older wording** (tag and pool; approving doesn't settle it, redrafting or a hand edit does; new drafts record the version); pool picks stay within the holiday; **only default drafts are reworded by the LLM**; birthdays unchanged; **tag tie uses the alphabetical first and flags it; `choose` switches the draft and is remembered next year**, with its validation; **wants-personal flag** until a personal message is written, then redraft clears it; redraft rules; stale-draft detection (pool picks still in the pool aren't stale); write validation (who it's for, empty, unknown placeholder, stray brace, unknown tag/contact, year); one personal/tag message per holiday and year; literal braces; deleting a tag or contact removes its messages; CLI round trip. |
| Smarter pools | `test_pools.py` | 12 | **No repeats until the pool runs out, then the oldest comes back**; skipped and failed messages don't count as received; new pool messages go first; **people sharing a tag get different messages** whatever the random tie-break, and share evenly when the tag outnumbers the pool; only shared tags, this holiday and this year count; **reroll** swaps for a different pool message (back to draft) and refuses non-pool drafts or a pool of one; import skips comments, blanks and duplicates, and is all-or-nothing on a bad line; CLI import from a file and from pasted text, reroll. |
| Bulk approval | `test_bulk.py` | 8 | Holiday, tag and source filters combine; **bulk approve leaves flagged drafts out** unless `--include-flagged`; only drafts are bulk-approved (failed ones stay for `retry`); bulk skip also covers approved and failed; **confirmation required** (refused when not a terminal, `n` cancels, `y` applies); ids and filters can't be mixed, unknown tag, nothing matching; approve by id unchanged. |
| Export | `test_export.py` | 5 | All five files written, **folder 700 and files 600**; contents (nicknames, dates with and without year, direct vs tag-given holidays, tags, notes with commas, templates, listed dates, holiday tags and exclusions, messages with quotes and commas, outbox); **exported contacts.csv imports into a fresh database** with occasions and tags; a non-empty folder is refused and left alone; CLI default folder and the unencrypted warning. |
| API for v1 features | `test_api_v1.py` | 7 | Every new route needs the token; holidays list/add/edit (by name and id)/rename/delete; **CLI error messages come through, 404 for unknown names and ids, 400 for bad input**; tag, assign, exclude, include, show, rename, delete; contacts include tags; written messages add/edit/delete return the drafts to redraft; redraft, pool import, reroll, choose; **bulk preview changes nothing**, then applies and leaves flagged drafts out. |
| API for the web app (v2) | `test_api_v2.py` | 11 | Every new route needs the token; **add a contact with tags, nickname and wants-personal, and the tags' holidays arrive**; a bad tag name adds nobody; duplicate handle 400; edit fields and **replace the whole tag list**, empty edit 400; unknown contact 404 on every route; **removing a contact needs `confirm=true`**; occasions add (birthday with year, holiday by name), list with real `next` dates, edit (holiday date refused), delete; mixed fields refused; **removing a tag-given occasion excludes the person**; `POST /plan` drafts once and the contact page shows the draft. |
| Web app | `test_web.py` | 18 | **Login sets a random HttpOnly, SameSite=Strict cookie (never the token itself)**; wrong token sets nothing; cookie works like the token; a wrong header isn't rescued by the cookie; made-up, logged-out and expired sessions refused; **sessions don't survive a restart**; login from another site rejected; `/` goes to `/app/`; app pages get `index.html` with CSP, `nosniff`, `no-store`; built files served; **files outside the build never served**; app loads without a token but data doesn't; unbuilt app says how to build; app routes stay out of `/docs`; outbox has contact id, filled-in notes and tag choices (none once skipped); unskip and resolve only from the right states. |
| One-off messages and Send now | `test_one_off.py` | 19 | `write` makes a draft with no occasion (label, source personal, trimmed text); later date and custom label; empty text, past date and unknown contact refused; can't be redrafted but can be edited; `plan` leaves them alone; the daily send sends them; export shows the label. **Send now**: sends one; **never twice** (and the daily run then sends nothing); needs approval; **respects pause**; dry run only prints and stays approved; won't send early or more than a day late; failure and timeout recorded (timeout stays unknown); **claims the message before sending, so a second sender finds nothing**. API write/send/status; CLI `write` and `send-now`. |
| Activity and reports | `test_activity.py` | 46 | Against a fake chat.db: daily and monthly sent/received per contact (months are the days summed); **group contacts match either chat id style** (`any;+;chat…` or `iMessage;+;chat…`, for activity and send checks); **group chats count for the group, never the person** (activity and last sent / heard from; group chats get their own dates); a person's SMS and iMessage chats merge; non-contacts ignored; only the sync window is refilled (older months kept) and re-syncing doesn't double; **the query never selects message text**; removing a contact removes their activity. Months across a year boundary; report totals and trend, **longest silence first by default; sort by most / least messages or name**, unknown sort refused, one tag, unknown tag; tag report (in touch, last 30 days, quiet); quiet months filled with zeros; CLI views; `contact list --sort frequent` and **`--days` / `--months` timeframes** (a timeframe alone sorts by frequency, an explicit sort wins, both together refused, a note until daily counts are synced); window totals at day boundaries; **usual rhythm**: median gap (one long break doesn't skew it), not enough history under 4 days, older than a year ignored, **slipping at twice the gap but never under a week**, `--slipping` most overdue first, tag median gap and slipping, the rhythm sentence, API; API endpoints need the token, `/report?sort=`, `/contacts?days=|months=` carries `recent_messages` for that timeframe. **Ollama stays on this Mac**: cloud models and remote URLs refused unless allowed, and a refused model is never called. |
| Importing from vCard | `test_vcard.py` | 23 | **Apple export** (folded lines, item groups, anniversary as `X-ABDATE`, birthday without a year as 1604, company cards, photos), Google / vCard 4.0 and old vCard 2.1 quoted-printable; date and phone formats; preview marks new / fills gaps / already here / skipped (company, no number, duplicate in the file), matched on any number or email; filters by name, birthday and **last messaged**; not a vCard refused; **import only fills gaps, never overwrites**, never imports notes, tags and groups-as-tags, only the chosen cards, repeatable; a bad tag stops before anything is added; CLI preview, confirm and `--yes`; API needs the token. |
| More numbers per person, syncing new people | `test_handles.py` | 11 | Extra numbers / emails per person: blank and main dropped, promoted to main, **one person per number or email in any format** (nothing half-added), none for groups; **activity and last contact count every handle** (a friend who iMessages from their email); adding someone (CLI, API, vCard import) **syncs their Messages history right away**, or says why it couldn't; the report **warns about contacts added since the last sync**; `--also` / `--drop`; imports keep every handle and match on them; tests never read this Mac's real Messages history (shared `conftest.py`). |
| Conversation patterns | `test_patterns.py` | 17 | Against a fake chat.db with reactions, attachments, links, voice notes, stickers and system events: **message kinds** (reactions taken back and system events left out); **the query never selects message text**; who starts (a new conversation after 12 hours), **reply times each way** (reactions aren't replies), hours and weekdays, kinds and balance; group chats have no reply speed; **group members**: who's in it now, who left, conversations each started and messages each sent (reactions counted, not starts), linked to contacts, the "starts most often" sentence (left out of what Ollama gets); **a group's numbers and the one-to-one numbers with its members stay apart**; every handle counted, messages older than a year left out; **older Messages databases** without the newer columns still work; the plain summary (most / equal / too few, durations, balance); **Ollama summary off by default, refused for cloud models, and given only the numbers** (never text); CLI, report column, API, `/status` says whether Ollama is set up. |
| Notes and reminders | `test_reminders.py` | 35 | Intervals (`30d`, `3w`, `2m`, off; out of range refused), calendar months for `--in 1m`, how intervals read; **the most frequent tag wins and a person's own setting beats tags**; **who's due** by interval and by usual rhythm, most overdue first, never-in-touch at the top, due-in for the rest; **a logged call counts as being in touch**; snooze (and it running out), never; nobody listed without an interval or rhythm; the notes timeline with touches, latest note, editing, no future notes; removing a contact removes their notes and reminders; follow-ups (soonest first, due only, done / undo, edit, no past days); the digest's Reminders and Reach out sections (top 5, then a count); run-daily includes them; CLI and API end to end, the latest note in `/report`. |
| Finding chats | `test_chats.py` | 29 | Messages faked, fake chat.db: group chats most recent first, with members as contact names, the id sending uses, last activity, and the contact a chat already is (matched although the id prefix differs); one-to-one only with `--all`; **filter by chat name, member name, number or id, any case**; **filter by phone numbers or emails in any format (chats with all of them)**, one-to-one included with `--all`, blank refused; **filter by timeframe** (`--months` counts this month as 1, `--since`), not possible without Full Disk Access (says so), filters combine; without Automation permission the database's ids are used, with a note; without Full Disk Access it still lists from Messages; **never selects message text**; CLI output; API needs the token. |
| Daily run | `test_run_daily.py` | 4 | Each run starts with a dated header (dry run / live, paused); **a missing or unreadable chat.db is skipped, not fatal** (e.g. no Full Disk Access); the digest is texted to `CRM_MY_HANDLE`; paused runs text nothing; no digest when there's nothing new. |
| Contacts and occasions | `test_manage.py` | 26 | Add/edit/remove contacts and occasions; duplicate handles and occasions refused; changing a handle keeps the same contact and history; removing a contact cascades; holidays by name, with fixed date/label; custom occasions with templates; validation errors; **changing an occasion's date skips its approved message and redrafts**; removing an occasion keeps sent history; CLI round trip, short error messages, `remove` needs `--yes` when not interactive; **nicknames** fill `{first}` (two-word nicknames, groups too), clear with `""`, CSV column (blank clears, missing keeps). |
| Local API | `test_api.py` | 9 | Token required (missing / wrong -> 401); right token works; approve through the API; **DNS-rebinding Host rejected**; **cross-origin request rejected before it changes anything**; same-origin allowed; token from `CRM_API_TOKEN` or else the Keychain. |
| Sending safety and reliability | `test_reliability.py` | 24 | Send cap defers the rest to the next run; pause sends and changes nothing; settings read from env; **timeout -> `unknown`, never re-sent, approve/retry refused**; crash mid-send leaves `unknown`; resolve; errors recorded, retry clears them; unskip; send times recorded; service choice (manual > detected > iMessage); groups take no service; time zone validation; SMS uses the SMS account and passes text as an argument (no injection); timeout and RCS errors; migration 0002 keeps existing messages; **verify** against a fake chat.db: unknown -> sent, "Not Delivered" -> failed, delivery confirmed once, no evidence -> left alone, groups matched by chat id and never to a person, two sends claim different chat.db rows; service detection picks the most recent. CLI shows errors and explains `unknown`. |
| CLI help | `test_cli_help.py` | 57 | `crm help` lists every command; bare `crm` shows help; every command and sub-action has a description and examples (new commands fail this test until documented). |

### What they can't cover

These depend on the real Mac and are covered by the manual tests below:

- Messages and AppleScript actually sending (iMessage and SMS)
- The real `chat.db` layout matching what the code expects
- The Keychain (real key creation and lookup)
- Full Disk Access, Text Message Forwarding, launchd scheduling
- How the commands and wording feel to use

---

## 2. Manual tests

| Suite | What | Sends for real? |
|---|---|---|
| M1 | Setup and encryption | No |
| M2 | Contacts and occasions | No |
| M3 | Drafting and approval | No |
| M4 | Local API | No |
| M5 | Sending safety and reliability | **Yes, to you** |
| M6 | Daily automation (launchd) | Digest to you |
| M7 | Backup, restore and key loss | No |
| M8 | v1 holidays, tags and message pools | No |
| M9 | Bulk approval | No |
| M10 | v2 API: contacts, occasions, plan | No |
| M11 | Web app: login and drafts | No |
| M12 | Web app: contacts and one-off messages | **Yes, to you** |
| M13 | Web app: holidays, tags and written messages | No |
| M14 | Activity history, reports and finding chats | No |
| M15 | Usual rhythm and importing contacts | No |
| M16 | Daily job on its own Python, private log | Digest to you |
| M17 | Conversation patterns | No |

### M1. Setup and encryption

| # | Step | Expected |
|---|---|---|
| 1.1 | `crm init` | `encrypted database at ~/.personal-crm/crm.db, schema v2` |
| 1.2 | `xxd -l 16 ~/.personal-crm/crm.db` | Random bytes, not `SQLite format 3` |
| 1.3 | Keychain Access -> search `personal-crm` | `db-key` (and `api-token` after M4) present |
| 1.4 | `ls -la ~/.personal-crm` | Folder `drwx------`, files `-rw-------` |
| 1.5 | `crm help` from another folder (e.g. `cd /tmp`) | Help shows; `crm init` there still reports the encrypted database |

### M2. Contacts and occasions (dry run)

| # | Step | Expected |
|---|---|---|
| 2.1 | `crm contact add "Test Person" +12065550199 --notes "test"` | `Added #N` with a next-step hint |
| 2.2 | `crm occasion add N birthday 1990-06-02`, then `... holiday Christmas` | `Added occasion #…` each time |
| 2.3 | `crm occasion add N birthday 06-03` | `Error: This contact already has a birthday …` |
| 2.4 | `crm occasion add N birthday 04-31` | `Error: Bad date …` |
| 2.5 | `crm contact edit N --handle +12065550198`, then `crm contact list` | Same id, new handle, occasions still counted |
| 2.6 | `crm contact remove N` and answer `n`, then again with `y` | Cancelled the first time; removed with counts the second |

### M3. Drafting and approval (dry run)

| # | Step | Expected |
|---|---|---|
| 3.1 | `crm --today 2026-12-22 plan` | Christmas drafts listed with ids |
| 3.2 | Run 3.1 again | `No new drafts.` |
| 3.3 | `crm edit <id> "Merry Christmas!!"`, `crm approve <id>` | Updated, then approved |
| 3.4 | Approve a draft, then `crm occasion edit <occ> --date <new date>` for its occasion (non-holiday) | `1 pending message(s) skipped`; outbox shows it `skipped` with `! occasion date changed` |
| 3.5 | `crm --today 2026-12-25 run-daily` | Digest printed; `[dry-run]` lines; `(dry run)` in the summary |

### M4. Local API

| # | Step | Expected |
|---|---|---|
| 4.1 | `crm serve`, open http://127.0.0.1:8765/docs | Docs page loads |
| 4.2 | Try `GET /outbox` without a token | 401 |
| 4.3 | Click **Authorize** (top right), paste the `crm api-token` output, then run `GET /outbox` again | 200 with your messages |
| 4.4 | `curl -H "X-CRM-Token: $(crm api-token)" -H "Host: evil.example:8765" http://127.0.0.1:8765/outbox` | 403 |
| 4.5 | In `/docs`, click **Authorize**, paste the token, then `GET /holidays` → Try it out → Execute | Your holidays with `when`, `next`, `tags`, `contacts` |
| 4.6 | `GET /holidays/Christmas` | Who gets it (direct / tag), tags, exclusions |
| 4.7 | `GET /holidays/Festivus` | 404 with `No holiday 'Festivus' …` |
| 4.8 | `POST /outbox/bulk` with `{"action": "approve", "holiday": "Christmas", "preview": true}` | Lists matching drafts and flagged ones; `changed: 0`; `crm outbox` shows nothing approved |
| 4.9 | `GET /tags` and `GET /messages` | Your tags (with holidays) and written messages |

### M5. Sending safety and reliability

**Tests the change in commit `1badacc`.** About 20 minutes. Every real message goes
to you.

**Before you start**

- [ ] Full Disk Access for the app you run `crm` in: System Settings -> Privacy &
      Security -> Full Disk Access -> add Terminal (or Visual Studio Code). Restart it.
- [ ] `CRM_MY_HANDLE=+1…` (your own number) in `.env`. Leave `CRM_DRY_RUN=1`.
- [ ] For the SMS steps: iPhone -> Settings -> Messages -> Text Message Forwarding ->
      turn on this Mac.
- [ ] `crm outbox --status approved` shows **nothing due today or earlier**, so real
      sends below can only reach you. Skip anything that is.

**Set up a test contact that is you** (note the ids it prints):

```bash
crm contact add "Me (test)" <your number>                     # -> #ME
crm occasion add ME custom $(date +%m-%d) --label "Test one" --lead-days 0
crm occasion add ME custom $(date +%m-%d) --label "Test two" --lead-days 0
crm plan                                                      # -> two drafts: #A and #B
crm approve A B
```

| # | Step | Expected | ✓ |
|---|---|---|---|
| **Database and help** | | | |
| 5.1 | `crm init`; `ls ~/.personal-crm` | `schema v2`; `crm.db.backup-v1` exists | |
| 5.2 | `crm help` | New group "When sending goes wrong": verify, resolve, retry, send-test; `unskip` under Messages | |
| **Messages history access (also checks the real chat.db layout)** | | | |
| 5.3 | `crm sync-stats` | `Updated stats for N contacts`, no error. An error mentioning a missing column means the chat.db layout differs: report it. | |
| 5.4 | `crm contact list` | Service column shows `auto:imessage` for iPhone friends, `auto:sms` for Android friends you've texted | |
| **Send test** | | | |
| 5.5 | `crm send-test` | `Handed to Messages`; a blue test message arrives on your phone | |
| 5.6 | `crm send-test --service sms` | A green test message arrives. If it fails: the error mentions Text Message Forwarding | |
| 5.7 | `CRM_MY_HANDLE= crm send-test` (blanks your handle for this one command) | `Error: set CRM_MY_HANDLE in .env or pass --to`; nothing sent | |
| **Pause and cap (dry run, nothing sends)** | | | |
| 5.8 | `CRM_PAUSE=1 crm send-due` | `Paused (CRM_PAUSE=1): 2 due message(s) not sent` | |
| 5.9 | `CRM_MAX_SENDS=1 crm send-due` | `Sent 1, failed 0, waiting 1 (over CRM_MAX_SENDS, next run) (dry run)` and one `[dry-run]` line | |
| **First real send** | | | |
| 5.10 | `CRM_DRY_RUN=0 CRM_MAX_SENDS=1 crm send-due` | `Sent 1, failed 0, waiting 1`; "Test one" arrives on your phone | |
| 5.11 | `crm outbox` | #A `sent`, #B still `approved` | |
| 5.12 | Wait 30 seconds, `crm verify` | `… delivery verified 1, still unknown 0` | |
| 5.13 | `crm verify` again | `delivery verified 0` (each message is checked once) | |
| **Wrong-state protection** | | | |
| 5.14 | `crm retry A` | `#A: unchanged (it's sent; retry doesn't apply)` | |
| 5.15 | `crm skip B`, `crm unskip B`, `crm outbox` | #B `skipped`, then `draft` | |
| **Not Delivered -> failed -> retry (optional; behavior depends on Messages)** | | | |
| 5.16 | `crm approve B`. Turn the Mac's Wi-Fi **off**. `CRM_DRY_RUN=0 crm send-due` | `Sent 1` (Messages accepted it) | |
| 5.17 | Wait until Messages shows red "Not Delivered" on "Test two" (a few minutes), then `crm verify` | `marked failed 1`; `crm outbox` shows `! Not Delivered (Messages error …)` | |
| 5.18 | Wi-Fi back **on**. `crm retry B`, then `CRM_DRY_RUN=0 crm send-due` | `#B: approved`, then `Sent 1`; "Test two" arrives | |
| **Contact settings** | | | |
| 5.19 | `crm contact edit ME --service sms`, `crm contact list`, then `--service auto` | `sms`, then back to `auto:…` | |
| 5.20 | `crm contact edit ME --timezone Asia/Tokyo`, then `--timezone Mars/Olympus` | Updated; then `Error: Unknown time zone …` | |
| **Clean up** | | | |
| 5.21 | `crm contact remove ME` -> `y` | Removed, with its occasions and messages | |
| 5.22 | `grep CRM_DRY_RUN .env` | Still `CRM_DRY_RUN=1` | |

**Not practical by hand:** forcing a timeout so a message becomes `unknown`, and then
`crm resolve`. Covered by `test_timeout_marks_unknown_and_is_never_resent`,
`test_crash_mid_send_leaves_unknown` and `test_resolve_unknown`. If a real `unknown`
ever happens, check Messages and run `crm resolve <id> sent` or `failed`.

### M6. Daily automation (launchd)

About 15 minutes, plus a check the next morning. Step 6.6 turns on real sending
(`CRM_DRY_RUN=0`): from then on the daily job really sends approved messages on
their date. Do it at the Mac, since macOS asks for permission the first time.

**Before you start**

- [ ] `crm outbox --status approved` shows **nothing dated today or yesterday** (those
      would really send in 6.7). Skip or leave them if any do.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 6.1 | `ops/install-daily.sh` (from the repo folder) | `Installed: crm run-daily runs every day at 9:05 …` and a Python path | |
| 6.2 | System Settings > Privacy & Security > Full Disk Access > **+**, press Cmd+Shift+G, paste the Python path from 6.1, Open, make sure it's switched on | Python listed and on | |
| 6.3 | `launchctl kickstart gui/$(id -u)/com.personal-crm.daily`, wait 10 seconds, `tail -20 ~/.personal-crm/daily.log` | `=== run-daily <today> <time> (dry run) ===`, **no** `chat.db sync/verify skipped` line, then the summary | |
| 6.4 | `launchctl print gui/$(id -u)/com.personal-crm.daily` | Near the bottom: `last exit code = 0` | |
| 6.5 | Add a throwaway draft due today: `crm contact add "Digest Test" +12065550140`, then `crm occasion add <id> custom $(date +%m-%d) --label "Digest test" --lead-days 0` | `Added occasion …` | |
| 6.6 | Set `CRM_DRY_RUN=0` in `.env` (going live) | Saved | |
| 6.7 | Kickstart again (6.3). If macOS asks whether **python3.12** may control **Messages**, click **OK** | A text on your phone: `New drafts to review: #… Digest Test …`. The log header says `(live)`. The draft itself is **not** sent (not approved) | |
| 6.8 | Clean up: `crm skip <draft id>`, `crm contact remove <id> --yes` | Gone | |
| 6.9 | Next morning after 9:05 (leave the Mac asleep overnight, then wake it): `grep "=== run-daily" ~/.personal-crm/daily.log` | The last line is a run dated that morning, at 9:05 or when the Mac woke | |

To stop the job: `ops/install-daily.sh --uninstall`. To stop sending but keep planning
and digests: `CRM_PAUSE=1` in `.env`.

### M7. Backup, restore and key loss

About 15 minutes. Nothing is sent. **Never delete the `personal-crm` / `db-key` Keychain
item to test key loss:** there is one key for every `CRM_HOME`, so that would lock you
out of your real database.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 7.1 | Save the key in your password manager (README > Backups and key loss, step 1) | A password-manager entry holding a 64-character hex key | |
| 7.2 | `sqlite3 ~/.personal-crm/crm.db .tables` (plain SQLite, no key) | `Error: file is not a database`: unreadable without the key | |
| 7.3 | `crm export` | `Exported to ~/.personal-crm/exports/<date-time>:` with five files and row counts, then the NOT encrypted warning | |
| 7.4 | `ls -la ~/.personal-crm/exports/<date-time>` | Folder `drwx------`, files `-rw-------` | |
| 7.5 | Open `contacts.csv` and `holidays.csv` in Numbers or VS Code | Readable: your contacts, nicknames, tags; holidays with rules and tags | |
| 7.6 | `crm export ~/.personal-crm/exports/<same date-time>` | `Error: … isn't empty …`; nothing changed | |
| 7.7 | Restore test into a throwaway home: `CRM_HOME=/tmp/crm-restore crm import ~/.personal-crm/exports/<date-time>/contacts.csv`, then `CRM_HOME=/tmp/crm-restore crm contact list` and `… occasion list` | Same contacts, nicknames, birthdays, anniversaries and tags as your real data (tag-given holidays come back once holidays are assigned to tags again) | |
| 7.8 | `rm -rf /tmp/crm-restore` | Throwaway copy gone | |
| 7.9 | Copy `crm.db` somewhere, add a test contact, copy the saved file back | The test contact is gone; everything else works | |

### M8. v1 holidays, tags and message pools

**M8a. Holidays.** About 10 minutes, dry run. The first
command upgrades your database to schema v3; a backup `crm.db.backup-v2` is made first.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 8.1 | `crm init` | `encrypted database at …, schema v3` | |
| 8.2 | `crm holiday list`, then `crm holiday list --sort name` | Soonest first (Christmas Eve at the top in late November), then alphabetical. 12 holidays, including Thanksgiving (`4th Thursday of November`), Mother's Day, Easter (`listed for 2026-2035`); your existing Christmas / New Year contacts counted | |
| 8.3 | `crm occasion list` | Existing holiday occasions show `next <date>` instead of MM-DD | |
| 8.4 | `crm holiday add "Labor Day" --rule "1st mon sep"` | `… 1st Monday of September, next 2027-09-06` | |
| 8.5 | `crm holiday add Diwali --listed 2026-11-08` | `… listed for 2026, no upcoming date yet` | |
| 8.6 | Add Diwali to a test contact (`crm occasion add N holiday diwali`), then `crm plan` | `! Diwali has no date listed …` warning | |
| 8.7 | `crm holiday edit Diwali --add-date 2027-10-29`, then `crm plan` | No warning | |
| 8.8 | `crm --today 2027-10-27 plan`, then `crm outbox --status draft` | A Diwali draft dated 2027-10-29: `Happy Diwali, …` | |
| 8.9 | Approve it, then `crm holiday edit Diwali --remove-year 2027` | `1 pending message(s) skipped` | |
| 8.10 | `crm holiday remove Diwali` | Refused: `1 contact(s) have Diwali. Add --force …` | |
| 8.11 | `crm holiday remove Diwali --force` and `crm holiday remove "Labor Day"` | Removed; Diwali also from the contact | |
| 8.12 | `crm holiday add X --rule "5th mon may"` | `Error: Can't read rule …` | |

**M8b. Tags.** About 10 minutes, dry run. The first command upgrades your database to
schema v4 (backup `crm.db.backup-v3` first). Uses two throwaway contacts; step 8.25
removes them.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 8.13 | `crm init` | `…, schema v4` | |
| 8.14 | `crm contact add "Tag Test A" +12065550181 --tag crmtest` and `crm contact add "Tag Test B" +12065550182` | `Added #A …`, `Added #B …` | |
| 8.15 | `crm tag add crmtest B`, then `crm contact list --tag crmtest` | Both listed with `[crmtest]` | |
| 8.16 | `crm holiday assign "Valentine's Day" --tag crmtest` | `Valentine's Day: given to 2 contact(s)` | |
| 8.17 | `crm occasion list --sort date` | Both have Valentine's Day marked `(via tag)` | |
| 8.18 | `crm holiday exclude "Valentine's Day" B`, then `crm holiday show "Valentine's Day"` | `… excluded for Valentine's Day: taken from 1`; show lists A `via tag` and B `excluded` | |
| 8.19 | `crm holiday include "Valentine's Day" B` | `given to 1 contact(s)` | |
| 8.20 | `crm holiday edit "Valentine's Day" --lead-days 5`, then `crm occasion list --contact A` | `lead 5d` | |
| 8.21 | `crm --today 2027-02-10 plan` | Drafts for Valentine's Day for A and B (`Happy Valentine's Day, Tag!`) | |
| 8.22 | `crm tag remove crmtest B` | `holidays taken from 1 (1 pending message(s) skipped)` | |
| 8.23 | `crm tag list` | `crmtest  1 contact(s)  holidays: Valentine's Day` | |
| 8.24 | `crm tag delete crmtest`, then `crm holiday show "Valentine's Day"` | No tags, nobody listed (unless real contacts have it) | |
| 8.25 | `crm contact remove A --yes` and `crm contact remove B --yes` | Removed | |

**M8c. Which message someone gets.** About 15 minutes, dry run. Upgrades your database
to schema v6 (backup `crm.db.backup-v4` first). Uses three throwaway contacts on
Valentine's Day, removed in 8.40.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 8.26 | `crm init` | `…, schema v6` | |
| 8.27 | `crm contact add "Msg Test A" +12065550191 --tag crmfam`, `crm contact add "Msg Test B" +12065550192 --tag crmfam --tag crmpals`, `crm contact add "Msg Test C" +12065550193` | Three ids: A, B, C | |
| 8.28 | `crm holiday assign "Valentine's Day" --tag crmfam`, then `crm occasion add C holiday "Valentine's Day"` | Given to 2; added | |
| 8.29 | `crm message add "Valentine's Day" "Love you, {first}!" --contact A` | `Added message #…` | |
| 8.30 | `crm message add "Valentine's Day" "Happy V-Day from the fam, {first}" --tag crmfam` and the same with `"Pals forever, {first}"` `--tag crmpals` | Added twice | |
| 8.31 | `crm message add "Valentine's Day" "Happy Valentine's, {first}!" --pool` | Added | |
| 8.32 | `crm message add "Valentine's Day" "Hi {frist}" --pool` | `Error: Unknown placeholder {frist} …` | |
| 8.33 | `crm contact edit C --wants-personal` | Updated; `crm contact list` shows `wants personal` | |
| 8.34 | `crm --today 2027-02-11 plan` | A `[personal]` "Love you, Msg!"; B `[tag]` "Happy V-Day from the fam, Msg" with `* several tags have a message (crmfam, crmpals) …`; C `[pool]` with `* wants a personal message …` | |
| 8.35 | `crm message choose <B's draft id> crmpals` | `Pals forever, Msg` | |
| 8.36 | `crm message add "Valentine's Day" "Just for you, C" --contact C` | Added, then `… To update them: crm redraft <C's draft id>` | |
| 8.37 | `crm redraft <C's draft id>`, then `crm outbox --status draft` | C now `(personal)`, no `*` note; B `(tag)` with no note | |
| 8.38 | `crm message list --holiday "Valentine's Day"` | Personal ones first, then tags, then pool | |
| 8.39 | `crm --today 2028-02-11 plan` | B gets "Pals forever" again with no note (choice remembered) | |
| 8.40 | `crm skip` the test drafts, `crm tag delete crmfam`, `crm tag delete crmpals`, `crm contact remove A --yes` (and B, C), `crm message list` | Test messages gone with their contacts and tags; pool message left: `crm message remove <id>` | |
| 8.41 | `crm contact add "Nick Test" +12065550194 --nickname Nicky`, give them `crm occasion add <id> birthday <today's MM-DD>`, `crm plan` | List shows `Nick Test (Nicky)`; draft says `Happy birthday, Nicky!`. Then `crm skip` it and remove the contact | |

**M8d. Smarter pools.** About 10 minutes, dry run. No schema change. Uses Halloween,
three throwaway contacts and the tag `crmpool`.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 8.42 | Make `~/halloween.txt` with these 4 lines (the first is a comment): `# test pool` / `Happy Halloween, {first}! 🎃` / `Spooky greetings, {first}!` / `Have a hauntingly good night, {first}` | File saved | |
| 8.43 | `crm message import Halloween ~/halloween.txt` | `Added 3 pool message(s) to Halloween:` and each one listed with its id | |
| 8.44 | Run 8.43 again | `Added 0 pool message(s) to Halloween (3 already in the pool)` | |
| 8.45 | `crm message import Halloween -`, paste `Boo, {frist}!`, Ctrl+D | `Error: Line 1: Unknown placeholder {frist} …`; nothing added | |
| 8.46 | Three contacts tagged `crmpool` (`crm contact add "Pool Test A" +12065550171 --tag crmpool`, B `…172`, C `…173`), then `crm holiday assign Halloween --tag crmpool` | `given to 3 contact(s)` | |
| 8.47 | `crm --today 2027-10-29 plan` | Three `[pool]` drafts, **each a different message** | |
| 8.48 | `crm reroll <A's draft id>` | A gets a different message from before | |
| 8.49 | `crm reroll <id>` on a draft that isn't from the pool (skip if you have none) | `Error: … isn't from the pool …` | |
| 8.50 | `crm --today 2028-10-29 plan` | Each person's 2028 message is different from their 2027 one (unsent drafts count as received; skipped ones don't) | |
| 8.51 | Clean up: `crm skip` the test drafts, `crm tag delete crmpool`, `crm contact remove <A/B/C> --yes`, `crm message list --holiday Halloween --pool`, `crm message remove <id>` for each | Test data gone | |

### M9. Bulk approval

About 5 minutes, dry run. No schema change. Uses New Year's Eve and three throwaway
contacts.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 9.1 | `crm contact add "Bulk Test A" +12065550161 --tag crmbulk`, B `…162` also `--tag crmbulk`, C `…163` with `--tag crmother` | Three ids | |
| 9.2 | `crm holiday assign "New Year's Eve" --tag crmbulk --tag crmother`, `crm message add "New Year's Eve" "Cheers, {first}!" --pool`, `crm contact edit <B> --wants-personal` | Given to 3; added; updated | |
| 9.3 | `crm --today 2027-12-29 plan` | Three `[pool]` drafts; B's has a `*` wants-personal note | |
| 9.4 | `crm approve --holiday "New Year's Eve"` and answer `n` | Lists A and C, says B was left out as flagged, then `Cancelled`; nothing approved | |
| 9.5 | Same, answer `y` | `Approved 2 message(s)` | |
| 9.6 | `crm approve --holiday "New Year's Eve" --include-flagged` and `y` | Lists only B; `Approved 1 message(s)` | |
| 9.7 | `crm skip --tag crmbulk` and `y` | Lists A and B (approved); `Skipped 2 message(s)` | |
| 9.8 | `crm approve 1 --holiday "New Year's Eve"` | `Error: Give message ids or filters …, not both` | |
| 9.9 | Clean up: `crm skip --holiday "New Year's Eve" --tag crmother --yes`, delete both tags, remove the three contacts, remove the pool message | Test data gone | |

### M10. v2 API: contacts, occasions and plan

About 10 minutes, dry run (or `CRM_PAUSE=1`). No schema change. Run `crm serve` in one
terminal (restart it if it was already running: it doesn't pick up new code on its own), open http://127.0.0.1:8765/docs, click **Authorize** and paste `crm api-token`.
Every step is **Try it out → Execute** in `/docs`.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 10.1 | `POST /holidays/{key}/tags` with key `Halloween` and `{"tags": ["crmweb"]}` | `{"holiday": "Halloween", "added": 0, …}` (nobody has the tag yet) | |
| 10.2 | `POST /contacts` with `{"name": "Web Test", "handle": "+12065550181", "nickname": "Webby", "wants_personal": true, "tags": ["crmweb"]}` | 201; `tags: ["crmweb"]`, `wants_personal: 1`, and a Halloween occasion with `source: "tag"` and a `next` date. Note the `id` | |
| 10.3 | `POST /contacts` again with the same body | 400, `+12065550181 already belongs to Web Test (#…)` | |
| 10.4 | `POST /contacts/{id}/occasions` with `{"kind": "birthday", "date": "12-10"}` | 201, `date: "12-10"`, `next` this or next December 10. Note its `id` | |
| 10.5 | Same with `{"kind": "holiday", "holiday": "Christmas", "date": "12-25"}` | 400, holiday dates come from the holiday | |
| 10.6 | `PATCH /occasions/{birthday id}` with `{"date": "12-11", "lead_days": 5}` | `date: "12-11"`, `lead_days: 5` | |
| 10.7 | `PATCH /contacts/{id}` with `{"nickname": "", "tags": []}` | `nickname: null`, `tags: []`, and the Halloween occasion is gone (the tag no longer gives it) | |
| 10.8 | `POST /plan` with `{"today": "2026-12-09"}` (2 days before the Dec 11 birthday; if it's already past Dec 9, use the year after: `2027-12-09`) | `created` has one Birthday draft for Web Test, status `draft` (no note: the wants-personal note is only for holidays, where written messages exist) | |
| 10.9 | `GET /contacts/{id}` | Occasions sorted by next date, and the draft in `outbox` | |
| 10.10 | `DELETE /contacts/{id}` without `confirm` | 400 asking for `confirm=true` | |
| 10.11 | Clean up: `DELETE /contacts/{id}` with `confirm` = true, then `crm tag delete crmweb` | Removed; `crm contact list` has no Web Test | |

### M11. Web app: login and drafts

About 15 minutes. Set `CRM_PAUSE=1` in `.env` first so nothing can send while you test,
and remove it at the end. Uses Christmas, two throwaway contacts and the tags `crmweb1`
and `crmweb2`.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 11.1 | `cd web && npm install && npm run build && cd ..`, then restart `crm serve` (Ctrl+C, `crm serve`) | Build ends with `✓ built`; serve prints `Web app: http://127.0.0.1:8765/app/` | |
| 11.2 | Open http://127.0.0.1:8765/ | Goes to `/app/` and shows the login | |
| 11.3 | Log in with `wrong` | `That isn't the token…`; still on the login | |
| 11.4 | Log in with the output of `crm api-token` | The Drafts page, with your real drafts (if any) under To review | |
| 11.5 | Set up test data: `crm contact add "Web A" +12065550191 --tag crmweb1 --tag crmweb2`, `crm contact add "Web B" +12065550192 --tag crmweb1`, `crm holiday assign Christmas --tag crmweb1`, `crm message add Christmas "Merry Christmas from the crew, {first}!" --tag crmweb1`, `crm message add Christmas "Merry Christmas, {first}, from team 2!" --tag crmweb2` | Added; given to 2 | |
| 11.6 | Click **Check for new drafts** | `No new drafts…` (unless something of yours is due within its lead days): the button plans for today, and Christmas is more than 3 days away | |
| 11.6b | In Terminal: `crm --today 2026-12-22 plan`, then reload the page | Web A and Web B appear under To review, dated Dec 25 | |
| 11.7 | Web A's draft | Uses crmweb1's message, with a ⚑ note that several tags have a message, ending “Pick another with “Use tag…”” | |
| 11.8 | Web A: **Use tag… → crmweb2** | Text switches to the team 2 message; the ⚑ note goes away | |
| 11.9 | Web B: **Edit**, change the text, **Save** | New text shows | |
| 11.10 | **Bulk approve / skip** → Tag `crmweb1` → **Preview** | Lists Web A and Web B (and any of your own drafts for people tagged crmweb1: none) | |
| 11.11 | Change the Tag filter | The preview disappears and the Approve button is disabled until you preview again | |
| 11.12 | Preview again, then **Approve 2 message(s)** | `Approved 2 message(s).`; the Approved tab count goes up | |
| 11.13 | Approved tab: Web A → **Edit**, change a word, **Save** | Note says saving sends it back to draft; after saving it's under To review again | |
| 11.14 | Web A: **Skip**, then Skipped tab → **Unskip** | Moves to Skipped, then back to To review | |
| 11.15 | Reload the page (Cmd+R), then open http://127.0.0.1:8765/app/drafts directly | Still logged in, same page | |
| 11.16 | `crm outbox --status draft` in Terminal | Matches what the web app shows | |
| 11.17 | **Log out**, then reload | Back to the login | |
| 11.18 | Clean up: `crm skip --tag crmweb1 --yes`, `crm tag delete crmweb1`, `crm tag delete crmweb2`, remove both contacts (`crm contact remove <id> --yes`), `crm message list --holiday Christmas`, then `crm message remove <id>` for the two test messages. Remove `CRM_PAUSE=1` from `.env` | Test data gone; sending back on | |

### M12. Web app: contacts and one-off messages

About 15 minutes. **12.9 really texts you** (to `CRM_MY_HANDLE`), so make sure that's
your own number and that `CRM_PAUSE` is not set for that step. Uses one throwaway
contact that is you.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 12.1 | `crm init` (applies migration 0007), rebuild the app (`cd web && npm run build && cd ..`), restart `crm serve`, open http://127.0.0.1:8765/app/ | `crm init` makes a backup and says v7; the top bar has **Drafts** and **Contacts**, plus a `Dry run` or `Sending paused` pill if either is on | |
| 12.2 | **Contacts** | Everyone, with tags, occasion counts and last in touch | |
| 12.3 | Type part of a name in Search; pick a Tag; Sort by Last in touch | The list narrows; most recently in touch first | |
| 12.4 | **Add contact**: name `Me Test`, your own number (as in `CRM_MY_HANDLE`), tags `crmme` | Opens Me Test's page with the tag | |
| 12.5 | **Edit**: nickname `Me`, Save | Page shows “Me”; the composer placeholder says `Hey Me…` | |
| 12.6 | **Add occasion**: Custom, date 2 days from today (MM-DD), label `Test day`, Add | Listed with “next … in 2 days” | |
| 12.7 | That occasion → **Edit**, Days ahead `5`, Save; then **Remove** and confirm | `drafted 5 day(s) ahead`; then removed | |
| 12.8 | Write a message: `M12 draft test`, **Save as draft** | `Saved as draft #…`; it appears under Waiting to send with a `written` badge and no Redraft button | |
| 12.9 | Write `M12 send test from the web app`, **Send now…**, check the confirm text, OK | `Sent.` (or `Dry run…` if dry run is on); your phone gets the text | |
| 12.10 | Write `M12 later test`, set Send on to a date next week, **Approve for …** | `Approved #…: it goes out on … with the morning run`; under Waiting to send as approved, with no Send now button | |
| 12.11 | **Drafts** → Approved tab | The later test is there with a `written` badge | |
| 12.12 | In Terminal: `crm write <Me Test id> "M12 CLI test"`, `crm approve <id>`, `crm send-now <id>` | `#…: sent`; your phone gets it | |
| 12.13 | In `.env` set `CRM_PAUSE=1`, restart `crm serve`, reload Me Test's page | `Sending paused` pill; Send now buttons are disabled with a note | |
| 12.14 | Clean up: remove `CRM_PAUSE=1` and restart `crm serve`; on Me Test's page **Remove** and confirm; `crm tag delete crmme` | Back on Contacts without Me Test | |

### M13. Web app: holidays, tags and written messages

About 15 minutes, nothing is sent. Uses a throwaway holiday `Test Fest`, a tag
`crmtest13` and one existing contact of yours (call them P). Run `crm init` first
(migration 0008 makes a backup), rebuild the app (`cd web && npm run build && cd ..`)
and restart `crm serve`.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 13.1 | **Holidays** | Every holiday with its rule, contact count, tags and next date; Sort switches between next date and name | |
| 13.2 | **Add holiday**: `Test Fest`, “Different date each year”, dates `2027-03-03, 2028-03-08`, Add | Opens Test Fest: “listed for 2027-2028”, next Wed, Mar 3 | |
| 13.3 | **Edit**: greeting `Happy Test Fest 🎉`, days ahead `5`, add date `2029-03-07`, tick `2027-03-03` under Remove years, Save | `Saved.`; listed dates `2028-03-08, 2029-03-07`; greeting and days ahead updated | |
| 13.4 | Given to tags → or a new tag `crmtest13` → Give | `Given to crmtest13.` (nobody has it yet) | |
| 13.5 | **Tags** → crmtest13 → **Add people** → tick P → Add | `Added 1. Gave 1 holiday occasion(s).`; Holidays it gives lists Test Fest | |
| 13.6 | Back to Test Fest | Who gets it: P through a tag | |
| 13.7 | P's **×** (Exclude), confirm | `P no longer gets Test Fest`; P listed under Excluded | |
| 13.8 | **Include** | P is back under Through a tag | |
| 13.9 | Written messages → **Write one**: pool, `Happy Test Fest, {first}!` | `Added message #…` | |
| 13.10 | **Import pool**: two lines plus a `# comment` line | `Added 2 pool message(s).` | |
| 13.11 | Write one with `Hi {frist}` | Error about the unknown placeholder; nothing added | |
| 13.12 | In Terminal: `crm --today 2028-03-03 plan` | A Test Fest draft for P | |
| 13.13 | On Test Fest's page, edit the pool message whose wording matches P's draft (the draft is in **Drafts → To review**), Save | `1 unsent draft(s) were made before this change` with **Redraft them** | |
| 13.14 | **Redraft them** | `Redrafted 1 draft(s)`; `crm outbox --status draft` shows the new wording | |
| 13.15 | crmtest13's page → Write one: Holiday Test Fest, `Test Fest from the crew, {first}!` | Listed under Holiday messages for crmtest13 | |
| 13.16 | P's contact page → Personal holiday messages → Write one: Test Fest, `Just for you` | Listed there, and on Test Fest's page as personal | |
| 13.17 | crmtest13 → **Rename** to `crmtest13b` | Page and address change; Test Fest's tags show the new name | |
| 13.18 | Clean up: skip P's Test Fest draft (`crm skip <id>`), crmtest13b → **Delete** and confirm, Test Fest → **Remove** and confirm | Gone from Tags and Holidays; P's personal Test Fest message is deleted with the holiday | |

### M14. Activity history, reports and finding chats

About 10 minutes, nothing is sent, nothing is changed in Messages. Uses your real
Messages history (counts only). Run `crm init` first (migration 0009 makes a backup).

| # | Step | Expected | ✓ |
|---|---|---|---|
| 14.1 | `crm report` before syncing | The table (all zeros) and `No Messages history synced yet: run crm sync-stats` | |
| 14.2 | `crm sync-stats` | `Updated stats for N contacts` and `Monthly activity: N contact(s) in touch in the last 36 months` | |
| 14.3 | `crm report` | Everyone, **longest silence first** (never-in-touch at the top), with last in touch, sent, received, months and a trend | |
| 14.4 | Pick someone you text a lot: does their trend look right? Open Messages and compare roughly with this month | Busy months tall, quiet months low; this month (the last bar) plausible | |
| 14.5 | `crm report --contact <their id>` | 12 months, one bar each, `sent / received` | |
| 14.6 | `crm report --by-tag` | One line per tag: in touch x/y, last 30 days x/y, sent, received, who you weren't in touch with | |
| 14.7 | `crm report --quiet --months 12` | Only people with nothing in 12 months | |
| 14.8 | If you have a group-chat contact: `crm report --contact <group id>` | The group's own counts; a friend in that group isn't credited with them | |
| 14.9 | Rebuild the app, restart `crm serve`, open **Report** | Summary figures, the people table (longest silence first), trends, `From Messages as of …` | |
| 14.10 | Period → Last 12 months; Tag → one of yours; tick "Only people I wasn't in touch with" | Table narrows each time | |
| 14.11 | Show → Tags | Per-tag table with Last 30 days and Not in touch | |
| 14.12 | Open a busy contact's page | **Activity, last 12 months** chart: received (orange) under sent (blue), busiest month labelled; hovering or tabbing to a month shows its numbers | |
| 14.13 | **Show as table** | The same numbers as a table; Show chart brings it back | |
| 14.14 | Optional, Ollama guard: in `.env` set `CRM_OLLAMA_MODEL=gpt-oss:120b-cloud`, run `crm run-daily` with `CRM_DRY_RUN=1 CRM_PAUSE=1` in front | The digest says it's a cloud model and drafts aren't reworded. Then set `CRM_OLLAMA_MODEL=` back to empty | |
| 14.15 | `crm chats` (allow Terminal to control Messages if asked) | Your group chats, most recent first: name (or who's in it, marked unnamed), last active, people, `id: …`, and `already contact #…` for ones you've added | |
| 14.16 | `crm chats --name <part of a group's name>`, then `--name <a friend's first name>` | Only matching chats; the second finds groups that friend is in | |
| 14.17 | `crm chats --all --name <a friend's number>` | Includes your one-to-one chat with them | |
| 14.17b | `crm chats --number <a friend's number, typed with spaces or dashes>`, then add a second `--number` for someone else in one of those groups | First: every group that friend is in. Second: only groups with both of them | |
| 14.17c | `crm chats --months 1`, then `--months 6`, then `--since <a date>` | Only chats with a message this month, then in the last 6 months, then since that day; the first line says `active since …` | |
| 14.17d | `crm chats --since 11/21` | `Error: Bad date '11/21': use YYYY-MM-DD` | |
| 14.18 | Web app: Contacts → Add contact → Kind: Group chat; type in **Find the group chat**; click one (don't press Add) | The list narrows as you type; clicking fills Chat id (and Name, for named groups); chats already added are greyed out. Cancel | |
| 14.18b | In **Find the group chat**, type a friend's number with dashes, e.g. `555-0101`; then set **Active in** to Last 3 months | Groups that friend is in, matched on digits; then only those active in the last 3 months | |
| 14.19 | `crm report --sort most --months 12`, then `--sort least` | Most messages first, then fewest first (people you weren't in touch with at the top) | |
| 14.20 | `crm contact list --sort frequent` | Most messages in the last 3 months first, each line ending `N message(s) in 3 months` | |
| 14.21 | Rebuild the app, restart `crm serve`. Report → Sort: Most messages; Contacts → Sort: Most in touch (3 months) | The table caption says `Most messages first`; contacts show their 3-month counts, busiest first | |
| 14.22 | `crm init` (migration 0010 makes a backup), `crm sync-stats`, then `crm contact list --days 7` | Most messages in the last 7 days first, each line ending `N message(s) in the last 7 days` | |
| 14.23 | `crm contact list --days 30`, then `--months 12` | The order changes with the timeframe; someone you texted a lot this week but not before moves down over 12 months | |
| 14.24 | Web: Contacts → Sort: Most in touch → **Over**: Last 7 days, then Last 30 days, then Last 12 months | The counts and order change; each row says `in the last 7 days` / `30 days` / `12 months` | |

### M15. Usual rhythm and importing contacts

About 15 minutes, nothing is sent. Run `crm sync-stats` first, rebuild the app
(`cd web && npm run build && cd ..`) and restart `crm serve`. For import, export a few
contacts from Contacts: select 3 to 5 people (include one you already have in the CRM and
one you don't), File → Export → Export vCard, save as `~/Desktop/test.vcf`.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 15.1 | `crm report` | A `usually` column (`every 3d`, `every day`, or `–` without enough history) and `slipping` after anyone it's been at least twice their gap with | |
| 15.2 | `crm report --contact <someone you text often>` | A line like `Usually every 2 days; it's been 1 day` | |
| 15.3 | `crm report --slipping` | Only people who are slipping, most overdue first, each with `(N days past)`, or `Nobody's slipping.` Does the list feel right? | |
| 15.4 | `crm report --by-tag` | Each tag adds `median gap every Nd` and `slipping: …` | |
| 15.5 | Web: Report | A **Usually** column, `slipping` badges, and **Only people who are slipping** narrows the table; Show → Tags has Median gap and Slipping | |
| 15.6 | Web: a contact's page | Above the chart: `Usually every N days; it's been M days.` (highlighted, with a nudge, if slipping) | |
| 15.7 | `crm import-vcard ~/Desktop/test.vcf`, answer `n` | Each card with `+` new, `~` adds …, `=` already here or `-` skipped (and why); `Cancelled`; nothing added | |
| 15.8 | `crm import-vcard ~/Desktop/test.vcf --months 1` | Only the people you've messaged this month | |
| 15.9 | Web: Contacts → **Import from Contacts (.vcf)** → choose `test.vcf` | The same preview; the person you already have says `already here` or `fills in …`; new people are ticked | |
| 15.10 | Type part of a name; set Messaged in → The last 3 months; tick Only people with a birthday | The table narrows each time | |
| 15.11 | Clear the filters, untick one new person, tag `crmtest15`, **Import** and confirm | `Added N, filled in M`; links to the new people; the unticked one isn't added | |
| 15.12 | Open an imported person | Their birthday (if the card had one) under Occasions, tag `crmtest15`; nothing about the person you already had was overwritten | |
| 15.13 | Clean up: Tags → crmtest15 → note the members, remove the ones you don't want to keep (their pages → Remove), then Delete the tag; delete `~/Desktop/test.vcf` | Test data gone | |
| 15.14 | Delete the three test `.vcf` files in the repo folder (`reject.vcf`, `test.vcf`, `test_contacts.vcf`); `git status` | They're gone; `*.vcf` is ignored from now on | |
| 15.15 | Add someone you text often: `crm contact add "Test Person" <their number>` (or import them) | `Added #…`; no note (or a note saying Messages history couldn't be read). `crm report --contact <id>` shows their months right away, not zeros | |
| 15.16 | If a friend also iMessages from an email: `crm contact edit <id> --also <their email>`, then `crm report --contact <id>` | The counts go up to include the email conversation; the contact list shows `+1` after their number | |
| 15.17 | Web: their page → Edit → Other numbers / emails; Report | The other handles show under their name; Report has no "added since the last sync" note after a sync. Remove Test Person afterwards | |

### M16. Daily job on its own Python, private log

About 10 minutes. Sends nothing new unless something is due (the job runs as usual).

| # | Step | Expected | ✓ |
|---|---|---|---|
| 16.1 | `ops/install-daily.sh` | `Installed …`, then the job's Python path (`~/.personal-crm/runtime/bin/python`) and the shared one to remove | |
| 16.2 | System Settings → Privacy & Security → Full Disk Access: **+**, Cmd+Shift+G, paste the job's path, Open; switch it on | It's listed and on | |
| 16.3 | In the same list, find the older entry (`python3.12`, from the shared uv Python) and remove it (select, **−**) | Gone. (Keep Terminal or VS Code if you run `crm sync-stats` from them) | |
| 16.4 | `launchctl kickstart gui/$(id -u)/com.personal-crm.daily`, wait a few seconds, then `tail -20 ~/.personal-crm/daily.log` | A new `=== run-daily …` header and **no** `chat.db sync/verify skipped` line | |
| 16.5 | `ls -l ~/.personal-crm/daily.log` | `-rw-------` (owner only) | |
| 16.6 | `grep -c "=== run-daily" ~/.personal-crm/daily.log` | 30 or fewer, once it's been running a while | |
| 16.7 | `crm report --months 1` | Recent activity counted (the job's sync worked) | |

### M17. Conversation patterns

About 10 minutes, nothing is sent. Run `crm init` (migration 0012), `crm sync-stats`
(it now prints `Conversation patterns: N contact(s)`), rebuild the app
(`cd web && npm run build && cd ..`) and restart `crm serve`.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 17.1 | `crm patterns <someone you text a lot>` | A summary (who starts, replies, when, kinds, balance), then the details: started by, replies, by hour (a bar per hour), by weekday, kinds sent/received | |
| 17.2 | Does it ring true? Who usually texts first, roughly when you talk, whether you send lots of photos or links | Matches your sense of it | |
| 17.3 | `crm patterns <a group chat contact>` | Started by `you` / `them`, no reply line | |
| 17.4 | `crm report --months 3` | A `you start` column (`–` for people with fewer than 3 conversations) | |
| 17.5 | Web: that person's page → **Conversation patterns** | The summary, the who-starts bar with its legend, typical replies, hour and weekday charts (hover a bar for its number), kinds table | |
| 17.6 | **Show as table** | The same numbers in tables | |
| 17.7 | Web: Report | A **You start** column | |
| 17.8 | Optional, with Ollama running and `CRM_OLLAMA_MODEL` set to a local model (restart `crm serve`): **Describe with Ollama** on the contact page, and `crm patterns <id> --ai` | A one- or two-sentence summary; it only restates the numbers | |
| 17.9 | `crm sync-stats`, then `crm patterns <a group chat contact>` | A **Members** table: You, then each member (contact name and `#id` if you have them, otherwise the number; `(left)` for people no longer in it), conversations started with a %, messages sent there, and an **Overall** row. The summary adds "Of the others, X starts most often" | |
| 17.10 | Web: that group's page | A **Members** card above Conversation patterns: the same table with a bar per person (blue for you, orange for others); names you have are links to their pages | |
| 17.11 | Click a member's link, look at their **Conversation patterns** and **Last sent / last heard from** | Only your one-to-one chats with them: their messages in the group aren't in these numbers (compare with the group's Messages column) | |
| 17.12 | Web: Contacts, sorted by **Last in touch** | The group chat has a real last-in-touch date now, not "never" | |

---

### M18. Notes and reminders

About 15 minutes. Nothing goes to your contacts; 18.8 texts the digest to you. Run `make restart` (migration 0013 runs on its own,
after a backup).

| # | Step | Expected | ✓ |
|---|---|---|---|
| 18.1 | `crm tag edit <a tag of close friends> --every 30d`, then `crm due` | Members you haven't been in touch with for 30+ days, most overdue first, with why ("every month, from close-friends") | |
| 18.2 | `crm due --all` | Also people not due yet ("due in 12 days"), and anyone whose usual rhythm has slipped even without a tag interval | |
| 18.3 | `crm note add <id> "<something new with them>"`, then `crm note list <id>` | The note, dated today; `crm due` shows it as their latest note | |
| 18.4 | `crm touched <someone due> --call`, then `crm due` | They're no longer due; `crm note list <id>` shows `[Call]` | |
| 18.5 | `crm snooze <someone due> --days 7`; `crm due`; `crm due --all` | Gone from `crm due`; `--all` says "snoozed until …". `crm snooze <id> --off` brings them back | |
| 18.6 | Pick someone with a tag that has an interval (from 18.1). (a) `crm contact edit <id> --every 1w`, then `crm due` and their web page | Due with "every week" (no "from <tag>"); the page says "Reach out every week" | |
| 18.6b | (b) `crm contact edit <id> --every never`, then `crm due --all` | They're not listed at all; the page says "No reach-out reminders for them." | |
| 18.6c | (c) `crm contact edit <id> --every tags`, then `crm due --all` and their page | Back on the tag's interval: the page says "Reach out every month (from <tag>)", and `crm due --all` shows them as due or "due in N days" as before (a) | |
| 18.7 | `crm remind add <id> "test reminder" --on <today>`; `crm remind list` | Listed as `(today)` | |
| 18.8 | `crm run-daily` (live: texts you the digest) | The digest has **Reminders** (the test one) and **Reach out** (up to 5, each with its latest note) | |
| 18.9 | `crm remind done <its id>`; `crm remind list --all` | Shown as done | |
| 18.10 | Web: **Reach out** in the top bar | Reminders due, and who's due with the reason, latest note, and Called / Saw them / Snooze a week | |
| 18.11 | **Called** on someone | A note says so; they leave the list | |
| 18.12 | Web: a contact's page | **Keep in touch** (their interval and where it comes from, due or next due, snooze buttons), **Notes** (add, edit, delete; log a call or catch-up), **Reminders** (add with When, Done, Show done) | |
| 18.13 | **Keep in touch → Change** → Every 2 weeks; then Go by their tags | The line updates both times | |
| 18.14 | Web: a tag's page → **Keep in touch** | Set an interval; Reach out picks it up | |
| 18.15 | Web: Report | Each person's latest note under their name | |
| 18.16 | Clean-up: delete the test note, the call and the test reminder | Gone from their page | |

---

## 3. When to run what

| Situation | Automated | Manual |
|---|---|---|
| Every change | `pytest` locally; CI runs it again on push | — |
| A new migration | `pytest` | M1.1 on your real database (check the backup appears) |
| Changes to sending, verify or chat.db code | `pytest` | M5 |
| Changes to `web/` | `pytest`, `cd web && npm run lint && npm run build` (CI runs both) | M11 |
| Before merging a branch into `main` | `pytest` | Smoke test: M1.1, M3.1, M5.5, M5.10–5.12 |
| New Mac, macOS update, or Messages behaving differently | `pytest` | M1, M5 |
| Before relying on it for a holiday | `pytest` | M5 and M6 within the week before |
