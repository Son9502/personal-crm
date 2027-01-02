# Carmen test plan

How Carmen (personal-crm) is tested by hand on a real Mac, and when to run what. The automated
checks are in [AUTOMATED_TESTS.md](AUTOMATED_TESTS.md).

**Ground rules for every test**

- Automated tests never touch your real data, Keychain, Messages, or network. They use
  temporary databases, dry-run sending, fake keys and a fake `chat.db`.
- Manual tests that really send only text **you**, or a friend who knows they're helping.
- Prefer one-off overrides on the command line (`CRM_DRY_RUN=0 crm send-due`) to editing
  `.env`, so nothing is left in "really send" mode by accident.
- Phone numbers in examples are fictional (`555-01xx`).

---

## 1. Automated tests

They're described in **[AUTOMATED_TESTS.md](AUTOMATED_TESTS.md)**: how to run them, what
runs on every push (ruff and pytest; the web app's lint, Vitest tests and build; the browser
smoke tests), and what each test file covers. This plan is for the **manual** tests: what needs a real Mac, Messages and you.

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
| M18 | Notes and reminders | Digest to you |
| M19 | Names, looking people up, short chat ids | No |
| M20 | Web app polish: tabs, results per page, tag search, group occasions | No |
| M21 | Approve by replying to the digest | Texts to you |
| M22 | Menu bar icon | No |
| M23 | WhatsApp counts | No |
| M24 | Help page | No |
| M25 | Settings | No |
| M26 | Calendar | No |
| M27 | Import from the Contacts app, merge duplicates | No |
| M28 | Family and gift ideas | Digest text to you |
| M29 | Calls count as contact | No |
| M30 | Local time and international numbers | One message to someone abroad (or a test) |
| M31 | The app on your phone (Tailscale) | No |
| M32 | Spreading the day's messages | A few approved messages |
| M33 | Staying logged in, `crm open` | No |
| M34 | WhatsApp one-tap send | One WhatsApp message (to yourself or someone who expects it) |
| M35 | Import start, clean up, start over | No (35.8–35.10 on a copy only) |
| M36 | `make restart` does it all | No |
| M37 | Monthly tidy-up | No (archive one test contact, then unarchive) |
| M38 | Demo mode | No |
| M39 | More replies, a holiday's own send time | Texts to you (and one New Year's message, optional) |
| M40 | Turning reach-out reminders off | No |
| M41 | The texted digest and list replies | Texts to you |
| M42 | Report: sorting, averages, graph | No |
| M43 | Where messages go | One message to you (optional) |
| M44 | Today: the daily text and the Today page | Digest to you |
| M45 | A message's own send time | Two or three messages to you |
| M46 | Time zones for people abroad, in one go | No |
| M47 | A holiday's send time, spread out | A few messages to you |
| M48 | Photos on messages | Two or three photos to you |
| M49 | Photo sends that take a while | Two or three photos to you |
| M50 | Videos, audio files and PDFs | A video, a voice memo and a PDF to you |
| M51 | File names, just a file, and the player | A PDF and a video to you |
| M52 | One menu bar icon, approve and send, ids, erasing skipped | One text to you |
| M53 | Tags from a list, show filter, About, the contact that's you | None |
| M54 | A contact's timeline | None |
| M55 | Events | None |
| M56 | Import from Calendar | None |
| M57 | Connections | None |
| M58 | Contact photos | None |
| M59 | Extra charts | None |
| M60 | The sidebar and phone tab bar | None |
| M61 | Page layouts: Today, Drafts, a contact's page | None |
| M62 | Family and tag circles | None |
| M63 | Circles you name yourself | None |
| M64 | Contacts, Reach out and Tags layouts | None |
| M65 | Calendar, Events, Holidays, Report, Settings and Help layouts; Connections spacing | None |
| M66 | Report and Connections layouts | None |
| M67 | Message a circle | None (drafts only; skip them after) |
| M68 | Web app tests (Vitest) | None |
| M69 | Calendar days and chart scales | None |
| M70 | Time zones on screen | None (one draft; skip it after) |
| M71 | Smoke tests (Playwright) | None |
| M72 | Hook and component tests | None |
| M73 | iMessage, SMS or WhatsApp, picked for you | None |
| M74 | Only in touch around holidays | None |
| M75 | The demo's examples | None |
| M76 | How you met, and the Timeline tab | None |
| M77 | A tag's page: members, holidays, report | None |
| M78 | First and Last, editing a link, the graph's glide | None |
| M79 | Group chats: attachments, and starting one with a circle | One photo to a group chat you're in (it reaches everyone in it) |
| M80 | Placeholders from what Carmen knows | None (drafts only; skip them after) |
| M81 | Improve: suggestions from Ollama | None (drafts only; skip them after) |
| M82 | Improve: match my style | None (drafts only; skip them after) |
| M83 | A tag's own pool | None (drafts only; skip them after) |
| M84 | What you call them: {term} | None (drafts only; skip them after) |
| M85 | Importing a tag's messages | None |
| M86 | Time zones in bulk | None |
| M87 | Rerolling through every message | None (drafts only; skip them after) |
| M88 | Ask Carmen | None (it only reads) |
| M89 | Ask, more: steps, people, what it saw, about one person | None (it only reads; "Not right?" keeps an answer on this Mac) |
| M90 | Ask about Carmen: how-tos, commands, the Report | None (it only reads) |
| M91 | Closed contributions | None (GitHub only) |
| M92 | Time zones from a city, and WhatsApp nudges | Texts you (CRM_MY_HANDLE) only; sends nothing to anyone else |
| M93 | Labels and tags on events; picking tags from a list | None (messages after an event are drafts until approved) |
| M94 | What each number and email is | None (names only; nothing is sent) |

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
| 6.1 | `ops/install-daily.sh` (from the repo folder) | `Installed: crm run-daily runs once a day at your daily run time …` (before M25: `… every day at 9:05 …`) and a Python path | |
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
| 7.1 | Save the key in your password manager (docs/GUIDE.md > Backups and key loss, step 1) | A password-manager entry holding a 64-character hex key | |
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
| 8.44 | Run 8.43 again | `Added 0 pool message(s) to Halloween (3 already there)` | |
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
| 12.1 | `crm init` (applies migration 0007), rebuild the app (`cd web && npm run build && cd ..`), restart `crm serve`, open http://127.0.0.1:8765/app/ | `crm init` makes a backup and says v7; the menu has **Drafts** and **Contacts**, plus a `Dry run` or `Sending paused` pill if either is on | |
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
| 13.10 | **Import several** (For: The pool): two lines plus a `# comment` line | `Added 2 pool message(s).` | |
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
| 18.10 | Web: **Reach out** in the menu | Reminders due, and who's due with the reason, latest note, and Called / Saw them / Snooze a week | |
| 18.11 | **Called** on someone | A note says so; they leave the list | |
| 18.12 | Web: a contact's page | **Keep in touch** (their interval and where it comes from, due or next due, snooze buttons), **Notes** (add, edit, delete; log a call or catch-up), **Reminders** (add with When, Done, Show done) | |
| 18.13 | **Keep in touch → Change** → Every 2 weeks; then Go by their tags | The line updates both times | |
| 18.14 | Web: a tag's page → **Keep in touch** | Set an interval; Reach out picks it up | |
| 18.15 | Web: Report | Each person's latest note under their name | |
| 18.16 | Clean-up: delete the test note, the call and the test reminder | Gone from their page | |

---

### M19. Names, looking people up, short chat ids

About 10 minutes, nothing is sent. Run `make restart` (migration 0014 runs on its own,
after a backup). 19.8–19.10 need Full Disk Access (and Automation for Messages), like
`crm chats`.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 19.1 | `crm contact names --unclear` | People whose name has 3+ words, with how it splits and `<- check`; the rest aren't listed | |
| 19.2 | Fix one: `crm contact edit <id> --first "<first name>" --last "<last name>"`, then `crm contact names` | Theirs shows `(set)` and no `<- check` | |
| 19.3 | `crm contact show <id>` | Every field, one per line (name, first, last, nickname, handles, tags, birthday, last contact) | |
| 19.4 | `crm contact show id nickname --name <part of a name>` | One tab-separated line per match | |
| 19.5 | `crm contact show first last --handle <one of their numbers, typed differently>` | Their first and last name | |
| 19.6 | `crm contact show --tag <tag> --json`, and `crm contact list --json` | JSON lists | |
| 19.7 | `crm message add Christmas "Merry Christmas, {first} {last}!" --contact <id>` then `crm message list --contact <id>`; remove it after (`crm message remove <message id>`) | Accepted ({last} is known) | |
| 19.8 | `crm chats` | Ids shortened (`…456789`) with a note; `crm chats --full` shows them whole | |
| 19.9 | Add a test group with `crm contact add "Test group" --chat "<a group's name>"` | `Group chat: <name> (…id)` then `Added #…`; `crm contact list` shows the full id. Then remove it: `crm contact remove <id> --yes` | |
| 19.10 | Same with the short id: `crm contact add "Test group" <its last digits from crm chats> --group`; then remove it | Added with the full id | |
| 19.11 | Web: a person's page → **Edit** | **First name** and **Last name** fields, with the split shown faintly when empty; saving works | |

---

### M20. Web app polish

About 10 minutes, nothing is sent. Run `make restart`.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 20.1 | Open a person's page | Their details, rhythm and Keep in touch down the left; tabs **Overview, Activity, Messages & dates, People & gifts**; Overview has waiting to send (with a count on the tab), Write a message, Notes, Reminders and the Timeline | |
| 20.2 | Click each tab | Only that tab's sections show; the address ends in `?tab=…` | |
| 20.3 | Reload on **Activity**, then use the browser's back button | Still on Activity after reload | |
| 20.4 | Click a tab, then press → and ← | Moves between tabs | |
| 20.5 | **Edit** from another tab | Jumps to Overview with the form | |
| 20.6 | A group's page | The tab says **Activity & members**; **Messages & dates → Add occasion** offers only Holiday and Custom | |
| 20.7 | `crm occasion add <group id> birthday 03-14` | Refused: groups don't have a birthday | |
| 20.8 | Contacts (with more than 10 people) | "1–25 of N contacts", Prev / Next, **Show 10 / 25 / 50 / 100 / All** | |
| 20.9 | Pick 10, go to page 2, then search | Back to page 1 of the results; reload keeps 10 per page | |
| 20.10 | Report, Drafts, Holidays, Tags, Reach out | The same pager when a list has more than 10 | |
| 20.11 | A tag's page → **Add people** | Nobody listed until you type; typing part of a name or number lists matches; picked people show as chips; **Add** adds them | |

---

### M21. Approve by replying to the digest

About 20 minutes. Only texts you. Needs `CRM_MY_HANDLE` set to **your own number**.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 21.1 | `ops/install-daily.sh` (reinstalls the daily job and adds the replies job; same Python, so the same Full Disk Access) | Says both jobs are installed; `launchctl list \| grep personal-crm` shows `daily` and `replies` | |
| 21.2 | `ls -l ~/.personal-crm/replies.log` | `-rw-------` | |
| 21.3 | Make a draft to reply to, for yourself: `crm contact add "Me Test" <your number> --nickname Me`, then `crm occasion add <its id> custom <2 days from today, MM-DD> --label "Reply test"`, then `crm run-daily` (don't run `crm plan` first: the digest lists only drafts made in that run) | The digest text lists `#… Me Test (…)` and ends with "Reply y and the numbers to approve (y 4 5), or skip 6." | |
| 21.4 | From your iPhone, reply to the digest: `y <one draft number>` | Within 15 minutes (or right away with `crm replies`): a `Carmen: approved #… <name> (<occasion>)` text; the draft shows as approved in the app | |
| 21.5 | Reply `skip <another draft>` | `Carmen: skipped #…` | |
| 21.6 | Reply `y 99999` | `Carmen: #99999 wasn't in a recent digest`; nothing changes | |
| 21.7 | Edit a listed draft in the app, then reply `y <its number>` | `Carmen: #… changed since the digest: approve it in the app`; still a draft | |
| 21.8 | Text yourself something ordinary ("buy milk") | No reply, nothing happens; `crm replies --list` doesn't show it | |
| 21.9 | Ask a friend (who knows) to text you `y <a draft number>` | Nothing happens: only your chat with yourself is read | |
| 21.10 | Reply `done <a reminder number>` / `snooze <contact id>` / `called <contact id>` | Each confirmed; Reach out reflects it | |
| 21.11 | `crm replies --list` | The commands and what they did, no other text | |
| 21.12 | Clean-up: `crm contact remove <Me Test id> --yes` | Gone, with its drafts | |

---

### M22. Menu bar icon

About 15 minutes. Sends nothing. The icon shows counts only, never names.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 22.1 | `make menubar` | Installs rumps if needed, then "The menu bar icon (✉) is running". A ✉ appears in the menu bar, with the number of drafts waiting next to it if there are any; no Dock icon. If macOS asks about the "personal-crm" Keychain item, choose Always Allow | |
| 22.2 | `launchctl list \| grep menubar` and `ls -l ~/.personal-crm/menubar.log` | `com.personal-crm.menubar` listed; the log is `-rw-------` | |
| 22.3 | Click the icon | "N drafts waiting" matches the To review count in the web app; "Daily run: today 9:05" (or yesterday) matches the last `=== run-daily` line in `~/.personal-crm/daily.log`; no names anywhere | |
| 22.4 | With the web app running (`make status`), click "N drafts waiting" | The browser opens Drafts on To review | |
| 22.5 | Open http://127.0.0.1:8765/app/drafts?tab=attention, then click another tab | Needs attention is selected; clicking a tab changes the address (`?tab=sent`, …; none for To review) | |
| 22.6 | Approve one draft in the web app, then open the icon's menu | The menu already shows one fewer draft (it refreshes as it opens); the number next to the icon follows within 15 seconds | |
| 22.7 | Menu > Stop web app | The menu shows "Stopping the web app…", then "Start web app"; `make status` says not running | |
| 22.8 | With it stopped, click "N drafts waiting" | "Starting the web app…" for a few seconds, then the browser opens Drafts; the menu says "Stop web app". If it says "Couldn't start", the reason is in `~/.personal-crm/menubar.log` | |
| 22.9 | If anyone is due: click "N people to reach out to" | Opens Reach out | |
| 22.10 | Add `CRM_PAUSE=1` to `.env`, run `make menubar` (it reads `.env` when it starts), open the menu. Then remove the line and `make menubar` again | ⏸ next to the icon and "Sending is paused (CRM_PAUSE)" in the menu; gone afterwards | |
| 22.11 | Menu > Quit, wait a minute | The icon goes and stays gone; the web app keeps running (`make status`) | |
| 22.12 | `make menubar` | The icon is back | |
| 22.13 | With the icon installed (quit or not, but not after `make menubar-off`), log out and back in (or restart). No command to run | The icon comes back by itself | |
| 22.14 | Optional: `make menubar-off` | The icon goes; `launchctl list \| grep menubar` prints nothing. `make menubar` to keep using it | |

---

### M23. WhatsApp counts

About 15 minutes. Sends nothing. Needs the WhatsApp desktop app signed in on this Mac.
The first command upgrades your database (schema v16; a backup is made first).

| # | Step | Expected | ✓ |
|---|---|---|---|
| 23.1 | `crm sync-stats` (in Terminal or VS Code, which has Full Disk Access) | The usual Messages lines, then "WhatsApp: N contact(s) in touch in the last 36 months (M one-to-one chat(s) read)", and how many chats use a private id without a number. No names, no text | |
| 23.2 | `crm report --months 3` | People you WhatsApp have "Messages … · WhatsApp …" at the end of their line, and the totals line ends with the overall split; others don't | |
| 23.3 | Pick someone you mostly WhatsApp: `crm report --contact <id> --months 3` | Their months include WhatsApp ("(Messages 2 · WhatsApp 30)"); their rhythm reflects WhatsApp too | |
| 23.4 | Web app (`make restart`): Report | A WhatsApp column (– for people without any); the note says counts are Messages and WhatsApp together; "Last in touch" is more recent for people you WhatsApp | |
| 23.5 | Their contact page | "On WhatsApp: last sent … · last heard from …"; the activity chart's tooltip and table view say how many were on WhatsApp | |
| 23.6 | Reach out / `crm due` | Someone you WhatsApped recently isn't listed as due because of Messages silence | |
| 23.7 | Someone with no WhatsApp | No WhatsApp line on their page, no WhatsApp in their report line | |
| 23.8 | `CRM_WHATSAPP=0 crm sync-stats` | No WhatsApp line; the counts already stored stay | |
| 23.9 | After 9:05 tomorrow: `grep -i whatsapp ~/.personal-crm/daily.log` | Nothing (it ran quietly). If it says "WhatsApp counting skipped", give the job's Python (~/.personal-crm/runtime/bin/python) Full Disk Access again | |

---

### M24. Help page

About 10 minutes. Sends nothing. `make restart` first.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 24.1 | Click **Help** in the menu | The Help page, with "Right now: Live / Dry run / Sending is paused" matching the menu | |
| 24.2 | Click each entry in the list at the top | It jumps to that section | |
| 24.3 | Click the page links (Drafts, Reach out, Contacts, Holidays, Tags, Report, Needs attention) | Each opens the right page (Needs attention opens on that tab) | |
| 24.4 | Open and close each question under "When something goes wrong" | Each opens to its answer; the commands in them work when pasted into Terminal | |
| 24.5 | Read it through | Nothing is wrong or out of date about how you use the app; note anything unclear | |
| 24.6 | Narrow the browser window (or open it on a narrow screen) | Still readable; the definitions stack, long commands wrap | |

---

### M25. Settings

About 20 minutes. Sends nothing. `make restart` first; the first command upgrades your
database (schema v17; a backup is made first).

| # | Step | Expected | ✓ |
|---|---|---|---|
| 25.1 | Click **Settings** in the menu | Every setting shows its current choice (all defaults to start) | |
| 25.2 | Theme: Dark, then Light, then Follow the Mac | The whole app switches each time, charts included; "Follow the Mac" matches System Settings → Appearance | |
| 25.3 | Try each accent colour, in both light and dark | Buttons, the active tab and the menu's highlight change; text on buttons stays readable | |
| 25.4 | Font and text size: try each | The app changes everywhere; Larger still fits the pages | |
| 25.5 | Reload the page, then open the app in another browser (log in) | Your choices are still there, in both, with no flash of the default look on reload | |
| 25.6 | Dates: try each format, then look at Drafts, a contact's page (last sent, notes, history), Holidays and Reach out | Dates everywhere follow the format; times (a sent message, Report's "as of") follow 12-hour / 24-hour | |
| 25.7 | Results per page: 10, then open Report and Contacts | Both start at 10 per page, even where you'd picked another number before | |
| 25.8 | Daily run: open the time list, then pick 7:30 and Save time | The list only has 6:00 AM to 12:00 PM, every 5 minutes; it asks to confirm (messages go out then too); after Yes, "now happens at 7:30 AM" | |
| 25.9 | Set 5:30 by typing in `crm settings set daily_run_time 5:30` | Refused: "from 6:00 AM to 12:00 noon" | |
| 25.10 | `ops/install-daily.sh` (once, so the job follows the setting), then `launchctl list \| grep daily` | Installed; "checked every 5 minutes" | |
| 25.11 | Next morning: `grep "=== run-daily" ~/.personal-crm/daily.log \| tail -2` and `crm settings` | One run that morning, at or within 5 minutes after your time (not one every 5 minutes); "Last scheduled daily run" is that morning | |
| 25.12 | Export: Download contacts (.vcf) | It warns the file isn't encrypted; after OK, a contacts-<date>.vcf downloads | |
| 25.13 | Open that file with Contacts (or import it into a test account), then delete it | Names, numbers, emails, birthdays (with and without a year) and anniversaries look right; no group chats. Delete the file and any test contacts after | |
| 25.14 | `crm export`, then `ls -l` the folder it prints | contacts.vcf is there, `-rw-------`, with the CSV files | |
| 25.15 | Reset all settings, then set the daily run time back to what you want | Everything back to the defaults | |

### M26. Calendar

About 10 minutes. Sends nothing and changes nothing (the calendar only reads). `make restart` first.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 26.1 | Click **Calendar** in the menu | This month as full weeks, today circled and picked, its items listed under the grid | |
| 26.2 | Look for birthdays and anniversaries you know are this month or next (› to go forward) | Each on the right day, with the age or the number of years when you entered the year | |
| 26.3 | Find a holiday someone gets (Christmas, say) and click its day | "N people", matching its Holidays page; holidays nobody gets are faded | |
| 26.4 | A day with a draft or approved message (compare with Drafts) | "Birthday message to …" with its status (to review / approved), linking to Drafts | |
| 26.5 | A follow-up reminder you've set (or add one on someone's page for next week) | On its due day; done ones faded, overdue ones marked | |
| 26.6 | Today's list | Everyone Reach out shows as due is under today; others on the day they'll be due | |
| 26.7 | Untick a few kinds, reload | Those kinds stay hidden after reloading; tick them back | |
| 26.8 | **Week**, then ‹ › and **Today** | One week, every item written out; the arrows move a week; Today comes back | |
| 26.9 | Settings → Weeks start on Monday, then back to Calendar | Monday is the first column in both views | |
| 26.10 | Click a name, a holiday and a status in the day's list | Each opens the right page | |
| 26.11 | Make the window narrow (or open it on a phone over the network, if set up) | Month shows coloured dots instead of words; Week lists the days one under another | |
| 26.12 | `crm calendar`, then `crm calendar --days 40 --only birthday --only holiday` | The next two weeks day by day; then only birthdays and holidays over 40 days | |

### M27. Import from the Contacts app, merge duplicates

About 20 minutes. Sends nothing. Merging can't be undone, so 27.7–27.10 use two test
contacts you add for it. `make restart` first; the first command upgrades the database
(schema v18; a backup is made first).

| # | Step | Expected | ✓ |
|---|---|---|---|
| 27.1 | Contacts → **Import from Contacts** → **Read the Contacts app** | macOS asks to let Python control Contacts (once); after OK, "Reading from the Contacts app (N cards)" and the preview. If it says macOS didn't allow it: System Settings → Privacy & Security → Automation, turn Contacts on for Python, try again | |
| 27.2 | **Who** → Only people I don't have yet, then Only people I already have, then Everyone | New only: just "new" cards (and skipped ones, with why). Already have: only people you have, "fills in birthday …" for those missing one, nobody new. Everyone: both | |
| 27.3 | Import a few of them, then open one's page | Their birthday (and anniversary / nickname / other numbers if missing) is there; nothing you had changed | |
| 27.4 | `crm import-vcard --from-contacts --new-only` (from Terminal), then answer N | Same list (Terminal may ask for Contacts access too); "Cancelled" | |
| 27.5 | Contacts → **Find duplicates** | Likely pairs with why (same name, nickname, initial, same birthday…), or "No likely duplicates" | |
| 27.6 | If a suggested pair isn't the same person: **Not the same person** | It disappears and doesn't come back after a reload | |
| 27.7 | Add two test contacts: "Test Person" (a spare number) with a birthday, and "Test P" (your own email or a second spare number) with a note and a reminder | Both appear under Find duplicates ("an initial for the last name") | |
| 27.8 | On that pair, pick which to keep, then **Merge…** | The plan: what moves (the other number, the note, the reminder…) and what's kept where both have something; nothing has changed yet | |
| 27.9 | **Merge into …**, OK | "Merged …"; the kept one's page has both numbers, the note and the reminder; the other's page is gone | |
| 27.10 | On the kept one's page: **Merge with…**, pick another test contact, Compare, then Cancel; then Remove the test contacts | The same plan view from a person's page; nothing merged after Cancel | |
| 27.11 | `crm contact duplicates` | The same suggestions as the page, with the merge command for each | |

### M28. Family and gift ideas

About 15 minutes, plus a look at the next morning's digest. Sends nothing to anyone else
(the digest goes to you). `make restart` first; the first command upgrades the database
(schema v19; a backup is made first).

| # | Step | Expected | ✓ |
|---|---|---|---|
| 28.1 | A person's page → **People & gifts** → Add someone: "wife" (or husband/partner), One of my contacts, pick their partner | Listed as Wife, with a link; the partner's page lists them as Partner | |
| 28.2 | If only one of the two has an anniversary: open the other's Occasions | Their anniversary is there, "shared from …", with no date box under Edit | |
| 28.3 | Change the original anniversary's date, then look at the partner's again | It followed | |
| 28.4 | Untick **Share an anniversary**, then tick it again | The partner's copy goes away, then comes back | |
| 28.5 | Add someone who isn't a contact: "son", a name, a birthday 3–6 days from today | "Son Leo · Birthday …, turns N on …" | |
| 28.6 | Calendar on that day | "…'s son Leo's birthday (turns N)", linking to the parent's Family tab | |
| 28.7 | Gift ideas: add two for someone whose birthday is 8–14 days away, tick one as given | One left; "Show given (1)" shows the given one with today's date; a note says their birthday is in N days | |
| 28.8 | `crm family list <id>` and `crm gift list` | The links with ids and birthdays; who has a birthday in the next two weeks with their ideas | |
| 28.9 | Next morning's digest: the text, or `tail -40 ~/.personal-crm/daily.log` | A "Family:" line for the relative's birthday ("turns N on …") and a "Gift ideas:" line for the person (the idea not given yet) | |
| 28.10 | The morning after | The gift line doesn't repeat (it comes back once at a week before) | |
| 28.11 | Remove the test links and ideas (Remove / Delete) | Gone from both pages; the shared anniversary copy is gone too | |

### M29. Calls count as contact

About 10 minutes. Sends nothing. `make restart` first; the first command upgrades the
database (schema v20; a backup is made first). Calls from your iPhone only show up on the
Mac with iPhone → Settings → Apps → Phone → "Calls on Other Devices" on (and FaceTime on
the Mac signed in to the same Apple Account).

| # | Step | Expected | ✓ |
|---|---|---|---|
| 29.1 | `crm sync-stats` | A "Calls: N contact(s) you talked to in the last 36 months (M one-to-one call(s) read)" line, after the Messages and WhatsApp ones; no error | |
| 29.2 | Open the page of someone you call | Overview: "Last call …" with calls made / taken (and missed) in the last 3 months and the minutes | |
| 29.3 | Report | A Calls column; someone you only call (no messages) isn't faded | |
| 29.4 | Call (or FaceTime) someone briefly who's on Reach out, then `crm sync-stats` and reload Reach out | They're no longer due; their "Last in touch" is today | |
| 29.5 | Let a call to you ring out (or decline one) from a contact, `crm sync-stats` | Their page counts it as missed; it doesn't change their last call or last in touch | |
| 29.6 | `CRM_CALLS=0 crm sync-stats` | "Calls: no call history on this Mac (or CRM_CALLS=0)" | |
| 29.7 | Next morning: `grep -i "call" ~/.personal-crm/daily.log \| tail -3` | No "Call counting skipped" (the daily job's Python can read the call history) | |

### M30. Local time and international numbers

About 15 minutes, plus a check the next day. Merge PR #21 and `make restart` first. If you have no
one abroad, use your own contact for 30.4–30.6b (set its time zone with Edit, then clear it after).

| # | Step | Expected | ✓ |
|---|---|---|---|
| 30.1 | `crm sync-stats`, then Report | The same people in touch as before (US numbers match exactly as they did) | |
| 30.2 | Someone with a number from another country (saved as +44…, or the local way): their page | Their activity and last message show, as before or better | |
| 30.3 | Open someone whose number is from another country (+44…) and who has no time zone | A yellow note: "Their number is from UK (+44), but no time zone is set…" with a button per zone (e.g. London). People with US numbers get no note | |
| 30.4 | Click the zone button | "Time zone set to London…"; the header shows "Europe/London (time there)" and the note is gone | |
| 30.5 | Edit → Time zone | A short list: None, "From their number" (their country's zones), Common (about 40), and Other… (only then the full list, typed) | |
| 30.6 | Write them a message for tomorrow and approve it | Under the date: "at 9:05 AM their time (… here)". Nothing like that appears for people without a time zone; that's expected | |
| 30.6b | The next day: `grep -A1 "scheduled send" ~/.personal-crm/daily.log \| tail -2` (after their 9:05) | It went out at their time, not at your daily run (if it's earlier there; later there, the daily run log says "later today (spread out, or at their local time)") | |
| 30.7 | `crm contact add "Test UK" "07700 900123"`, then `crm contact show <id>`; remove it | With CRM_DEFAULT_COUNTRY unset it's kept as typed (no country); with CRM_DEFAULT_COUNTRY=44 in .env, searching `crm contact show --handle +447700900123` finds it | |

### M31. The app on your phone (Tailscale)

About 20 minutes, mostly installing Tailscale. Sends nothing. `make restart` first; the
first command upgrades the database (schema v21; a backup is made first).

| # | Step | Expected | ✓ |
|---|---|---|---|
| 31.1 | Install Tailscale on the Mac and your iPhone (tailscale.com/download), sign in to the same account on both | Both show as connected in the Tailscale app | |
| 31.2 | Tailscale admin console (login.tailscale.com) → DNS: MagicDNS on, HTTPS Certificates on | Both on | |
| 31.3 | `crm phone status` | "Off" | |
| 31.4 | `crm phone on` | "On: https://<your-mac>.<tailnet>.ts.net/app/" and your Tailscale login. (If it says HTTPS certificates or MagicDNS, fix that in 31.2 and run it again) | |
| 31.5 | On the phone, Tailscale on, open that address | The login page, asking for a pairing code (padlock: a valid certificate) | |
| 31.6 | On the Mac: Settings → Phone → Make a pairing code; type it on the phone | Logged in on the phone; Drafts shows. Pages are on a tab bar along the bottom | |
| 31.7 | Type the same code again on the phone (log out first) | "That code is wrong, used or expired" | |
| 31.8 | On the phone: approve or edit a draft, open a contact, the Calendar | All work; the Mac does the sending (nothing sends from the phone itself) | |
| 31.9 | Turn Tailscale off on the phone, reload | The page doesn't load at all (it's not on the internet) | |
| 31.10 | On the Mac: Settings → Phone → Log out all the others; turn Tailscale back on, reload on the phone | The phone is back at the login page | |
| 31.11 | `crm phone off`, then reload on the phone | It no longer loads; `crm phone status` says Off. (`crm phone on` again if you want to keep using it) | |

### M32. Spreading the day's messages

About 5 minutes now, plus a look the morning after. Merge the PR and `make restart` first.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 32.1 | Settings → Daily run → Spread the day's messages over: **1 hour** | Saved; the text says each message goes at its own minute between 9:05 and 10:05 AM (your daily run time) | |
| 32.2 | Drafts | Each draft says "between 9:05 AM and 10:05 AM" (people with a time zone: that window in their time) | |
| 32.3 | `crm settings` | `send_spread 60 (changed)` | |
| 32.4 | Approve a few messages due tomorrow (or wait for birthday drafts) | — | |
| 32.5 | Tomorrow after 10:05: `grep -A1 -E "run-daily\|scheduled send" ~/.personal-crm/daily.log \| tail -12` | The daily run sent some (or none) and says "N later today (spread out…)"; then several "scheduled send" entries at different minutes before 10:05 | |
| 32.6 | Messages app | The messages went out at different times within the hour | |
| 32.7 | Set it back to Off if you prefer | Drafts no longer show a window; everything goes at the daily run | |

### M33. Staying logged in, and `crm open`

About 5 minutes. Sends nothing. `make restart` first; it upgrades the database (schema v22;
a backup is made first). That restart logs you out one last time. Then `make menubar`, so
the menu bar icon runs the new code.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 33.1 | `crm open` | The browser opens on Drafts, already logged in; Terminal says "Opened http://127.0.0.1:8765/app/ (logged in)" | |
| 33.2 | `crm open settings` | Settings opens (no second login made: still logged in) | |
| 33.3 | `make restart`, then reload the page | Still logged in | |
| 33.4 | Phone: pair it again if the first restart logged it out, then `make restart` and reload on the phone | Still logged in | |
| 33.5 | Log out (top right), then menu bar icon → Open web app | Opens logged in | |
| 33.6 | `make down`, then `crm open` | "The web app isn't running: start it with make restart …"; nothing opens. `make up` after | |
| 33.7 | Log out, look at the login page | Says to run `crm open` or use the menu bar, and that you stay logged in for 30 days | |
| 33.8 | Settings → Phone → Log out all the others | The phone goes back to the login page; this browser stays in | |

### M34. WhatsApp one-tap send

About 10 minutes. Sends one WhatsApp message, by you. Merge, then `make restart` (schema
v23; a backup is made first) and `make menubar`. Use someone who won't mind a test, or a
second number of your own.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 34.1 | A contact with an email as their handle: Edit → Send with | "WhatsApp (one tap: needs a phone number)" is greyed out | |
| 34.2 | The test contact: Edit → Send with → **WhatsApp (one tap)**, Save | The header says "WhatsApp (one tap)"; no time-zone suggestion box | |
| 34.3 | On their page, Write a message: "Testing one-tap send", today | The button says "Approve, to send on WhatsApp" (no Send now). Approve it | |
| 34.4 | Drafts | A **WhatsApp** tab with 1; the card says "on WhatsApp: you send it (one tap)" with **Send on WhatsApp** and **Mark sent**. Menu bar: "1 message to send on WhatsApp" | |
| 34.5 | `crm whatsapp` | The message, and a `https://wa.me/<their number>?text=…` link | |
| 34.6 | On the phone (the app over Tailscale): Drafts → WhatsApp → **Send on WhatsApp** | WhatsApp opens on their chat with the text filled in. Press send | |
| 34.7 | Back in the browser | The card asks "Did it send?" → **Yes, mark sent**. It moves to Sent: "sent … on WhatsApp" | |
| 34.8 | Sent tab → **Not sent after all** | Back in the WhatsApp tab. Then `crm whatsapp sent <id>`: sent again | |
| 34.9 | `crm send-now <id of another approved WhatsApp message>` (approve one first, or skip this) | "is for WhatsApp: send it with its link…"; nothing sent | |
| 34.10 | Next morning, with one approved for that day: `grep -A12 "run-daily" ~/.personal-crm/daily.log \| tail -14` and your digest text | "To send on WhatsApp (tap the link, then send):" with the wa.me link; the daily run didn't send it. Reply `sent <id>`: a "Carmen: marked #… sent on WhatsApp" text comes back | |
| 34.11 | Set the contact back to iMessage/SMS if you prefer | Their approved messages go through Messages again | |

### M35. Import start, clean up, start over

About 10 minutes. Sends nothing. Merge, then `make restart`. **35.8–35.10 delete real
data:** do them only if you mean it, or skip them (the automated tests cover them on fake
data). If you do them, `crm export` first as well.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 35.1 | Contacts → Import → From the Contacts app | Everyone importable is ticked (as before) | |
| 35.2 | Above the list: Start with → **no one ticked** | Every box clears; "Import 0" | |
| 35.3 | Change a filter (e.g. Only people with a birthday) | The list redraws with no one ticked. Settings → Lists shows "No one ticked" | |
| 35.4 | Settings → Clean up | Each kind with a count; ones with 0 are greyed out | |
| 35.5 | Tick one kind with a count (e.g. Skipped messages whose day has passed) → Delete | A confirm listing what goes; then "Deleted N"; the count is 0 | |
| 35.6 | `crm cleanup` | The same kinds and counts, no names | |
| 35.7 | Holidays → **Delete several…** → tick one you don't use (or add a test one first) → Delete | A confirm naming it (and how many people have it); it's gone | |
| 35.8 | Optional, real data: Settings → Start over → **Delete all contacts…**, type something other than DELETE | "Cancelled"; nothing deleted | |
| 35.9 | Optional, real data: the same, typing DELETE | "Deleted N contact(s). The copy from before is …"; that file exists in `~/.personal-crm` (`ls -la ~/.personal-crm`, owner-only) | |
| 35.10 | Optional: undo 35.9 (`make down`, `cp` the copy back to `crm.db`, `make up`) | Everyone is back | |

### M36. `make restart` does it all

About 3 minutes. Merge the PR, but **don't pull**: `make restart` should do it.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 36.1 | `make restart` | "Pulled N new commit(s) from GitHub.", then the usual 1/3–3/3, "Menu bar icon: restarted with the new code.", "Daily job: uses this folder's code…", and "Now running: <the merge>" | |
| 36.2 | `make restart` again | "Up to date with GitHub." | |
| 36.3 | `make status` | Running, "Folder: <the merge>", "Menu bar icon: running (up a few seconds)", the daily job line | |
| 36.4 | `SKIP_PULL=1 make restart` | "Not checking GitHub (SKIP_PULL=1)." and the rest as usual | |

### M37. Monthly tidy-up

About 10 minutes. Sends nothing. Merge, then `make restart` (schema v24; a backup is made
first; it restarts the menu bar icon too).

| # | Step | Expected | ✓ |
|---|---|---|---|
| 37.1 | Settings → **Tidy-up** | Three choices: 1 year, 3 years, 10 messages (the defaults) | |
| 37.2 | Contacts → **Suggestions** → **Check now** | "Made this month's suggestions" (or "Made, but couldn't read Messages…" if the web app has no Full Disk Access: then archive ones only). Archive? lists people you haven't been in touch with for a year; Add? lists numbers you message that aren't contacts | |
| 37.3 | `crm tidy` | The same lists; counts only for the numbers, no message text | |
| 37.4 | Add? → **Look up names in the Contacts app** | Names fill in for the ones in Contacts (macOS may ask to allow Contacts) | |
| 37.5 | **Not this one** on one Add? suggestion | It disappears; Check now again: it doesn't come back | |
| 37.6 | **Keep** on one Archive? suggestion | It disappears; Check now: it doesn't come back | |
| 37.7 | Pick a test contact (or one you don't mind): on their page, **Archive** | Confirm; "Archived"; a note at the top; they're gone from Contacts, Reach out and the Calendar | |
| 37.8 | Suggestions → **Archived** → **Unarchive** (or their page) | Back in Contacts; drafts and reminders again | |
| 37.9 | A tag (e.g. family) → tick **Protected** | "Protected…"; its people move to the longer cutoff on the next Check now | |
| 37.10 | Menu bar icon | "N tidy-up suggestions" while there are some; it opens Suggestions | |
| 37.11 | On the 1st of next month: the digest | A "Tidy up (monthly)" section; reply `keep <id>` to one: a "Carmen: kept #…" text back | |

### M38. Demo mode

About 5 minutes. Sends nothing. Your real app keeps running throughout.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 38.1 | `make demo` | The browser opens http://127.0.0.1:8767/app/ logged in, with a **Demo** badge; Terminal says where the made-up data lives | |
| 38.2 | Drafts, Contacts, Report, Calendar, Suggestions | Made-up people (Maya Chen, Jordan Okafor…), drafts, activity, reminders; none of your people | |
| 38.3 | Your real app (http://127.0.0.1:8765/app/) in another tab | Still yours, unchanged, still logged in | |
| 38.4 | In the demo: approve a draft, then Send now on one due today | "Dry run": nothing goes out | |
| 38.5 | In the demo: Contacts → Import → From the Contacts app; then `crm --demo phone on` | Both refused: "Demo mode doesn't read the Contacts app" / "…use Tailscale" | |
| 38.6 | `crm --demo contact list`, then `crm contact list` | The made-up people, then yours | |
| 38.7 | Ctrl-C in the demo's Terminal, then `crm demo --reset` | It starts over with fresh made-up people | |

### M39. More replies, and a holiday's own send time

About 10 minutes now, plus New Year's Eve if you want the real test. Merge, then
`make restart` (schema v25; a backup is made first).

| # | Step | Expected | ✓ |
|---|---|---|---|
| 39.1 | After a digest with a draft (or `crm --today <a day before a birthday> run-daily`), reply `edit <id> <new text>` | Within 15 minutes, "Carmen: edited #… “<new text>”. Reply y … to approve it"; Drafts shows the new text as a draft | |
| 39.2 | Reply `y <id>` | "approved #…"; the new text is what's approved | |
| 39.3 | Reply `note <first name>: testing notes by text` | "noted for <name>"; it's on their page under Notes | |
| 39.4 | Reply `remind <first name>: tomorrow test reminder` | "reminder for <name> on <tomorrow>"; it's on Reach out | |
| 39.5 | Reply `note <a first name two contacts share>: hi` | "more than one …: use the number (#…, #…)"; nothing saved | |
| 39.6 | Holidays → New Year → Edit → **Send at** 12:00 AM → Save | "Sent: at 12:00 AM on the day…", and the `sudo pmset schedule wake "12/31/… 23:55:00"` command | |
| 39.7 | `crm holiday show "New Year"` | The same send time and command | |
| 39.8 | Drafts, once New Year's drafts exist (late December) | They say "at 12:00 AM · the holiday's own time" (their time, for people with a time zone) | |
| 39.9 | Optional, New Year's Eve: run the wake command, leave the Mac asleep and plugged in | Just after midnight the messages go; `daily.log` has a "scheduled send" entry at about 00:00–00:05 | |
| 39.10 | Set New Year back to the daily run time if you prefer (clear Send at) | The command disappears; drafts go at the daily run again | |

### M40. Turning reach-out reminders off

About 5 minutes. Sends nothing. Merge, then `make restart` (schema v26; a backup is made
first). Note what Reach out shows before you start, so you can put it back.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 40.1 | Reach out | The people who are due, as before (on by default) | |
| 40.2 | Tags → a tag with someone due (e.g. coworkers) → untick **Reach-out reminders** | "off for this tag…"; on Reach out, its people are gone | |
| 40.3 | One of them: their page → Keep in touch → give them their own interval (e.g. every 2 weeks) | They're back on Reach out, even though the tag is off | |
| 40.4 | Settings → **Reach-out reminders** → Off | Reach out says they're off for everyone, and lists none; your own follow-up reminders still show; the menu bar has no "to reach out to" | |
| 40.5 | `crm due` | Nothing due | |
| 40.6 | Put it back: Settings → On, tick the tag again, and reset that person's interval if you changed it | Reach out looks as it did in 40.1 | |

### M41. The texted digest and list replies

About 5 minutes, plus tomorrow's digest. Merge, then `make restart`.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 41.1 | Tomorrow's digest (or `crm --today <a day before a birthday> run-daily` now) | Starts "📬 Carmen · <day>", sections with blank lines between them, each draft's message on its own line, dates like your Settings format, and the reply commands once at the bottom | |
| 41.2 | Settings → Dates → another format; run 41.1 again | The dates follow it | |
| 41.3 | In the digest's chat, text `drafts` | Within 15 minutes (or `crm replies`): "Carmen: ✏️ Drafts waiting (…)" listing them | |
| 41.4 | Reply `y <one of them>` | "approved #…" | |
| 41.5 | Text `reminders`, then `due`, then `help` | Each texts back its list (or "no open reminders" / "nobody's due a message") | |

### M42. Report: sorting, averages, graph

About 5 minutes. Merge, then `make restart`.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 42.1 | Report | A second row of tiles: how often you start, messages sent and received a month per person (and calls, if you have any), "over the N people you were in touch with" | |
| 42.2 | Click **Sent** | Most messages first, ▼ on the header; click again: fewest first, ▲ | |
| 42.3 | Click **Last in touch**, **You start**, **Name** | Each sorts by that column; people with no value (never, –) stay at the bottom | |
| 42.4 | **See it as → Graph** | Messages each month (blue sent, orange received), a legend, and the latest month's numbers; hovering a month shows its numbers. A Calls chart below if you have calls | |
| 42.5 | Pick a tag, then a longer period | The graph and averages follow | |
| 42.6 | Settings → Theme → Dark | The graph is readable in dark mode | |

### M43. Where messages go

About 5 minutes. Use your own contact (or someone with a number and an email).

| # | Step | Expected | ✓ |
|---|---|---|---|
| 43.1 | Your contact → Edit → Other numbers and emails: add your Apple ID email (if it isn't there) → Save | Under your name: "Messages go to <your number>" with a choice | |
| 43.2 | Pick the email | "Messages to … now go to …"; the header shows the email first, the number under "also" | |
| 43.3 | Optional: write yourself a message, Send now | It arrives in your iMessage thread with that email | |
| 43.4 | `crm contact edit <your id> --send-to <your number>` | "messages go to <number>"; the page shows it again | |

### M44. Today: the daily text and the Today page

About 15 minutes. Merge, then `make restart`. Use your own contact for the test occasion,
and remove it at the end.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 44.1 | Open the web app | It opens on **Today**, and Today is first in the nav | |
| 44.2 | Compare **On today** with Calendar for today | The same birthdays, anniversaries and occasions, each saying what's happening (texted ✓, sends today, draft waiting, skipped, nothing planned). Holidays are one line of counts; a holiday nobody gets isn't listed | |
| 44.3 | Your contact → add an occasion "Test" (custom) dated today → back to Today | "Test" is listed with "nothing planned" highlighted and a **Called** button | |
| 44.4 | Click **Called** | "<you>: logged a call today."; the call is on your page | |
| 44.5 | **Needs you** | The counts match Drafts, Drafts → WhatsApp and Reach out, and each links there. Ticking a reminder done here removes it, and it shows as done on Reach out | |
| 44.6 | **Coming up this week** | The same dates as Calendar for the next 7 days; names link to their pages | |
| 44.7 | `CRM_DRY_RUN=1 crm run-daily` (it plans drafts like the real run, but sends nothing) | The phone version starts with the header, then "🎂 Today" with "• <you> · Test · nothing planned · call or text? called <id>"; the footer mentions `called #` | |
| 44.8 | On the next real digest with an occasion, reply `called <id>` | Within 15 minutes, a reply confirming the call; it's on their page | |
| 44.9 | When a draft for today's occasion is waiting, reply `y <id>` (the number in its Today line) | "approved #…", even if the draft wasn't new in that digest | |
| 44.10 | Remove the "Test" occasion | Today no longer lists it | |

### M45. A message's own send time

About 25 minutes, mostly waiting. Merge, then `make restart` (schema v27; a backup is made
first). Messages go only to you.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 45.1 | Your contact → Write a message "send time test 1", **At** about 10 minutes from now | The button reads "Approve for today at <time>" instead of Send now | |
| 45.2 | Click it | "Approved #…: it goes out on <today> at <time>."; Drafts shows it approved, "at <time>" | |
| 45.3 | `crm outbox --status approved` | Its line shows the date and the time | |
| 45.4 | Wait | It arrives within 5 minutes after that time, not before | |
| 45.5 | Write "send time test 2" for tomorrow, Save as draft. On its card: **Set time** → 6:00 PM → **Save time** | It still says draft, now "at 6:00 PM"; the button reads **Change time** | |
| 45.6 | Approve it, then **Change time** → 7:00 PM | It stays approved (no re-approving), "at 7:00 PM" | |
| 45.7 | **Change time** → **Clear time** | The time is gone; it goes with the daily run again | |
| 45.8 | `crm send-at <id> 6pm`, then `crm send-at <id> soon` | "#…: goes at 18:00 on its day…"; then an error about the time, and it's still 18:00 | |
| 45.9 | `CRM_DRY_RUN=1 crm run-daily` while that draft is new or waiting | Its digest line reads "#… <you> · Message · <day> at 6:00 PM" | |
| 45.10 | Settings → time format 24-hour | Drafts and the digest show 18:00 | |
| 45.11 | `crm send-at <id> default`, then skip it | Back to the daily run; once skipped, `crm send-at <id> 6pm` refuses ("already been sent or skipped") | |
| 45.12 | A contact set to WhatsApp: their page and their drafts | No **At** field and no **Set time** button | |
| 45.13 | Optional, in the evening: write yourself "send time test 3" for 9:30 PM and approve it | It arrives at about 9:30 PM, despite the 9 PM cutoff | |
| 45.14 | If someone has a time zone: give their draft a time | The card shows "at <time> their time (<your time> here)" | |

### M46. Time zones for people abroad, in one go

About 5 minutes. Merge, then `make restart` (no schema change).

| # | Step | Expected | ✓ |
|---|---|---|---|
| 46.1 | `crm contact zones`, then answer `n` | Each person abroad with no time zone, e.g. "#… <name> +234… Nigeria -> Africa/Lagos"; "Cancelled", nothing changed | |
| 46.2 | Open Contacts in the web app | A card: "<n> people abroad have no time zone, so they get messages at your time…", with **Review and set** | |
| 46.3 | **Review and set** | The same people as 46.1, all ticked, each with their number, country and city | |
| 46.4 | Untick one, then **Set <n−1> time zones** | "Set <n−1> time zones. Their messages now go at their time."; the card now lists only the one you unticked | |
| 46.5 | Open one of the people you set | Their page shows the time zone (e.g. Lagos), and their local time | |
| 46.6 | Drafts, for someone you set who has an approved message | "at 9:05 AM their time (… here)" instead of your time | |
| 46.7 | `crm contact zones --yes` | "Set 1 time zone(s)" (the one you unticked); then the card is gone from Contacts | |
| 46.8 | If you have someone with a number from Australia, Brazil, Mexico or Indonesia | They're listed under "several time zones" with a link, and never set automatically | |
### M47. A holiday's send time, spread out

About 45 minutes, mostly waiting. Merge, then `make restart` (schema v28; a backup is made
first). Uses a test holiday with only you on it, so messages go only to you. Sends spread
over 30 minutes (Settings) for these steps.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 47.1 | Holidays → New Year | "Sent at 12:00 AM on the day, all at once…" (holidays that already had a time stay exact) | |
| 47.2 | `crm holiday add "Test Day" --date <today, MM-DD>`, then `crm occasion add <your id> holiday "Test Day"` and `crm plan` | A Test Day draft for you, for today | |
| 47.3 | Holidays → Test Day → Edit → **Send at** about 10 minutes from now → Save | "Sent between <time> and <time + 30 min> on the day, each person at their own minute…"; the **All at exactly** box was unticked | |
| 47.4 | Drafts: the Test Day draft | "between <time> and <time + 30 min> · the holiday's time" | |
| 47.5 | `CRM_DRY_RUN=1 crm run-daily` | Its digest line ends with "<time>–<time + 30 min>" | |
| 47.6 | Approve it and wait | It arrives inside the window (not before its start), within 5 minutes of its minute | |
| 47.7 | During the window, before it arrives: `pmset -g assertions` | A `caffeinate` assertion ("PreventUserIdleSystemSleep") is listed; it's gone a few minutes after the message went | |
| 47.8 | `crm holiday edit "Test Day" --exact`, then `crm holiday show "Test Day"` | "sent at <time> … (all at exactly that time; …)"; the page and drafts say "at <time>", no window | |
| 47.9 | `crm holiday edit "Test Day" --spread` | "sent <time>–<time + 30 min>" again | |
| 47.10 | Settings → spread Off, then Holidays → Test Day | "at <time> on the day, all at once"; the Edit form has no **All at exactly** box | |
| 47.11 | Put the spread back to 30 minutes; `crm holiday remove "Test Day" --force` | Gone; your sent message stays in your history | |

### M48. Photos on messages

About 15 minutes. Merge, then `make restart` (schema v29; a backup is made first). Photos
go only to you. Have a JPEG on your Desktop and, if you can, a HEIC from your iPhone
(AirDrop one over).

| # | Step | Expected | ✓ |
|---|---|---|---|
| 48.1 | Your contact → Write a message "photo test 1", **Photo**: the JPEG → Save as draft | "Saved as draft #…"; in Drafts its card shows the photo, "Goes before the text.", **Change photo** and **Remove photo** | |
| 48.2 | Click the photo | It opens full size in a new tab | |
| 48.3 | `ls -l ~/.personal-crm/media.db` and `head -c 16 ~/.personal-crm/media.db \| xxd` | `-rw-------`; the first bytes are random, not "SQLite format 3" | |
| 48.4 | Approve it, then **Send now** | In your chat with yourself: the photo, then the text under it | |
| 48.5 | `ls -la ~/Pictures/Carmen` | Empty (Messages has its own copy) | |
| 48.6 | `crm outbox --status sent` | That message ends with "📎 sent" | |
| 48.7 | `crm write <your id> "photo test 2" --photo ~/Desktop/<the JPEG>`, `crm approve <id>`, `crm send-now <id>` | Photo, then text, in your chat | |
| 48.8 | Write "photo test 3" with the HEIC, approve, Send now | It arrives (in Chrome the preview on the card may not show: browsers other than Safari can't show HEIC; the photo still sends) | |
| 48.9 | Write a draft, approve it, then **Add photo** on its card | "Photo added: approve it again to send."; it's a draft again | |
| 48.10 | **Remove photo** | "Photo removed."; the card shows **Add photo** again | |
| 48.11 | **Change photo** → pick a PDF | "Use a JPEG, PNG, GIF or HEIC photo"; nothing changed | |
| 48.12 | A WhatsApp contact's page, and a group chat's page | No **Photo** field when writing; their drafts have no **Add photo** | |
| 48.13 | `CRM_DRY_RUN=1 crm run-daily` while a draft with a photo is new | Its digest line ends with "· 📎 photo" | |
| 48.14 | Optional: a contact set to SMS (with a phone that gets your SMS), a photo over 1 MB | It arrives, smaller | |
| 48.15 | Skip or remove the test drafts you didn't send | — | |

### M49. Photo sends that take a while

About 20 minutes, mostly waiting. Merge, then `make restart` (no schema change). Photos go
only to you; use a big photo from your iPhone (a few MB), since those take longest.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 49.1 | Write yourself a message with the big photo, approve it, **Send now**, OK | The button says "Sending…", with "a photo can take up to a minute and a half" beside it | |
| 49.2 | While it's sending, open Drafts in another tab | Its card says **sending** and "Sending now: a photo can take up to a minute and a half…", not "timed out"; no **It was sent** / **It wasn't sent** buttons | |
| 49.3 | Wait | Within about a minute and a half: "Sent."; the photo then the text arrive; the other tab's card turns **sent** by itself | |
| 49.4 | Approve another message with a photo for a few minutes from now (**Set time**), and leave Drafts open | At its time the card turns **sending**, then **sent**, without reloading | |
| 49.5 | Optional, to see the slow path: turn Wi-Fi off just after 49.4's time, back on after 2 minutes | The card says **photo sent, text next** ("The photo is with Messages but not confirmed yet…"); within 5 minutes of Messages sending the photo, the text follows and the card turns **sent** | |
| 49.6 | `grep "scheduled send" ~/.personal-crm/daily.log \| tail -3` | The sends are logged; nothing went twice in your chat | |

### M50. Videos, audio files and PDFs

About 15 minutes. Merge, then `make restart` (schema v30; a backup is made first). Send
only to yourself. Have a short video from your iPhone (MOV or MP4, under 100 MB), a voice
memo (M4A: Voice Memos → Share → Save to Files, or AirDrop it) and a PDF on your Desktop.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 50.1 | Your contact → Write a message "pdf test", **Attachment**: the PDF → Save as draft | Its card shows "📄 Open the PDF", "Goes before the text.", **Change PDF** and **Remove PDF** | |
| 50.2 | Click **Open the PDF** | It opens in a new tab | |
| 50.3 | Approve it, **Send now**, OK | The confirm says "📎 with its PDF (first)"; in your chat: the PDF, then the text | |
| 50.4 | Write "audio test" with the voice memo, Save as draft | The card has an audio player that plays it | |
| 50.5 | Approve, Send now | The audio, then the text, arrive in your chat; the card turns **sent** | |
| 50.6 | Write "video test" with the video, Save as draft | The card shows the video with play controls (in Safari too) | |
| 50.7 | Approve, Send now | "a video can take up to a minute and a half"; the video, then the text, arrive | |
| 50.8 | `ls -la ~/Pictures/Carmen` | Empty | |
| 50.9 | `crm outbox --status sent` | The three end with "📎 PDF sent", "📎 audio file sent", "📎 video sent" | |
| 50.10 | `crm write <your id> "cli test" --attach ~/Desktop/<the PDF>`, `crm outbox`, then `crm attach <id> --remove`, then `crm attach <id> ~/Desktop/<the voice memo>` | The outbox line ends with "📎 PDF"; "attachment removed, re-approve to send"; "audio file added (it goes before the text)…" | |
| 50.11 | On a draft, **Attach a file** → pick a .txt or .zip | "Use a photo (JPEG, PNG, GIF, HEIC), video (MP4, MOV), audio (M4A, MP3, WAV, AAC) or PDF"; nothing changed | |
| 50.12 | `CRM_DRY_RUN=1 crm run-daily` while a draft with a PDF is new | Its digest line ends with "· 📎 PDF" | |
| 50.13 | Optional: a contact set to SMS → **Attach a file** → the PDF | "A PDF can't go by SMS…"; nothing changed | |
| 50.14 | Skip or remove the test drafts you didn't send | — | |

### M51. File names, just a file, and the player

About 10 minutes. Merge, then `make restart` (no schema change). Send only to yourself.
Have a PDF named something readable (e.g. "Party invite.pdf") and a short video.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 51.1 | Your contact → Write a message "name test", **Attachment**: the PDF → Save as draft | The card's PDF link shows "📄 Party invite.pdf" | |
| 51.2 | Approve, **Send now** | In your chat the PDF arrives as "Party invite.pdf" (not "carmen-…"), then the text | |
| 51.3 | `ls -la ~/Pictures/Carmen` | Empty: no files and no `carmen-…` folders | |
| 51.4 | Write a message, leave the text **empty**, pick the video | **Save as draft** and **Send now…** are on (they're off with no text and no file) | |
| 51.5 | Save as draft | The card says "Just the video, no text."; **Remove video** is greyed out ("It's all this message has…") | |
| 51.6 | On the card, try the player: **▶ Play**, **⏸ Pause**, **10 ⏩**, **⏪ 10**, **⏮**, drag the bar, **⛶** | Each does what it says; the time shows e.g. "0:10 / 0:32"; clicking the video itself plays and pauses | |
| 51.7 | Approve, **Send now** | The confirm says "(no text, just the file)"; only the video arrives, no empty text after it; the card turns **sent** | |
| 51.8 | `crm write <your id> --attach ~/Desktop/<the PDF>`, then `crm outbox` | "Draft #…"; its line shows "📎 PDF (Party invite.pdf)" and "(just the attachment)" | |
| 51.9 | `crm write <your id>` (no text, no file) | "The message is empty: write something or attach a file" | |
| 51.10 | On a draft that has text and a photo, **Edit**, clear the text, **Save** | "Leave it empty to send just the photo." shows while editing; it saves, and the card says "Just the photo, no text." | |
| 51.11 | Skip the test drafts you didn't send | — | |

### M52. One menu bar icon, approve and send, ids, erasing skipped

About 10 minutes. Merge, then `make restart` (no schema change). Sends only to you.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 52.1 | With the ✉ icon showing, run `crm menubar` in a terminal | "The menu bar icon is already running"; the command ends; still only one ✉ | |
| 52.2 | `make menubar` | Still only one ✉ afterwards | |
| 52.3 | Quit the icon from its menu, then `crm menubar` | A ✉ appears (Ctrl-C in the terminal ends it); `make menubar` brings back the login one | |
| 52.4 | Write yourself a message for today and **Save as draft** | Its card has **Approve** and **Approve and send now** | |
| 52.5 | **Approve and send now**, OK | One confirm with the text; "Sent."; it arrives; the card turns **sent** | |
| 52.6 | Write one for tomorrow, Save as draft | No **Approve and send now** (only for today or yesterday) | |
| 52.7 | Contacts, a contact's page, Holidays, a holiday's page, Tags, a tag's page | A small grey #id beside each name; `crm contact show <that id>` is the same person | |
| 52.8 | Settings → Tidy-up | **Erase skipped messages after their day by**, set to 30 days | |
| 52.9 | `crm skip <the tomorrow draft>`, then `CRM_DRY_RUN=1 crm run-daily` (dry run only stops sending: the erasing is real) | The skipped one (still to come) is kept: `crm outbox --status skipped` still lists it | |
| 52.10 | Look at the run's output | If you had skipped messages more than 30 days past their day: "Erased N skipped message(s) more than 30 days old"; otherwise no such line | |

### M53. Tags from a list, the Show filter, About, and the contact that's you

About 15 minutes. Merge, then `make restart` (schema v31; a backup is made first). Nothing is sent.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 53.1 | Contacts | Your own contact (the one with your number) is first, with a **you** badge | |
| 53.2 | **Show** → People, then Group chats, then Everyone but you | Only people; only group chats; everyone except you | |
| 53.3 | Open your contact | **you** badge, "This is you: no drafts…" under the buttons, **Not me** instead of Archive | |
| 53.4 | Open someone else → **This is me** → OK, then back to your own contact | They're you now; your own contact isn't. Put it back: **This is me** on your own contact | |
| 53.5 | `crm contact me` | "You are #… <your name>" | |
| 53.6 | Report and Reach out | You aren't listed in either | |
| 53.7 | If you have a birthday on your contact: Calendar on that day | "Your birthday" (not "<name>'s birthday") | |
| 53.8 | Someone's page → **Edit** → **About**: "test about line" → Save | It shows right under their name, and as a faded line under them in Contacts | |
| 53.9 | Tags → a tag → **Add people** | A table of everyone not in it (not you), nobody ticked, with Search, In touch in, Show, No tags yet, Has a birthday | |
| 53.10 | Type part of a name, tick two people, clear the search, tick one more | "3 picked"; the button says "Add 3 to <tag>" | |
| 53.11 | **In touch in** → The last month, **Select all shown**, then **Select none** | Select all ticks only the ones shown; Select none unticks them | |
| 53.12 | Tick 2, **Add 2 to <tag>** | "Added 2."; they're in Members | |
| 53.13 | In Members tick those 2 → **Remove 2 from <tag>** → OK | "Removed 2."; they're gone from Members | |
| 53.13b | Tags → **New tag**: type a name, then **Next** under the list, and press Enter in its search box | The next page of people shows; nothing is created until **Create** | |
| 53.14 | Tags → **New tag**: name "m53 test", tick one person → **Create with 1 person** | The tag's page opens with them in it; then **Delete** the tag | |
| 53.15 | Clear the About line you added in 53.8 | — | |
| 53.16 | Calendar, the month of your birthday: the list under the calendar | "Your birthday" there too (not "You's birthday") | |
| 53.17 | Calendar, the month of a couple's anniversary (partners linked under Family) | One entry, "<A> and <B>'s anniversary", in the squares and in the list (one for you: "Your anniversary with <B>"); Drafts still makes a message for each of them | |

### M54. A contact's timeline

About 10 minutes. Merge, then `make restart` (no schema change). Nothing is sent.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 54.1 | Open someone you text and call a lot → **Overview**, down to **Timeline** | Newest first under year headings: texting per month ("55 sent, 42 received", named by month), calls ("You called 3×, they called", minutes), "Added to Carmen" | |
| 54.2 | Old link: add `?tab=history` (or `?tab=timeline`) to the address | Overview opens and scrolls to the Timeline | |
| 54.3 | **Notes** (on Overview): add a note "m54 test", log an **In person** catch-up, then down to **Timeline** | Both are at the top for today | |
| 54.4 | Someone with a sent birthday message and a skipped one | The sent one shows its text; the skipped one has a **skipped** badge; drafts and approved ones aren't there | |
| 54.5 | Someone with a birthday that has a year | **Born** on that date, at the bottom | |
| 54.6 | Click **Texting** and **Calls** in the filters | They fade and those lines go; **Show all** brings them back | |
| 54.7 | Turn **Calls** off, open another contact's Timeline, then reload | Calls stay off there too (remembered on this browser) | |
| 54.8 | Search "m54" | Only the note; a search with no match says so, with **show everything** | |
| 54.9 | Someone with over 25 things → **Next** | Page 2; its first line has its year heading | |
| 54.10 | `crm timeline <id>` and `crm timeline <id> --only note --limit 0` | The same list in Terminal; then only notes, all of them | |
| 54.11 | Delete the "m54 test" note and the catch-up from Notes | Gone from the Timeline too | |

### M55. Events

About 20 minutes. Merge, then `make restart` (schema v33; a backup is made first). Nothing is sent.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 55.1 | Top bar → **Events** | The page opens: "No events yet." and **New event** | |
| 55.2 | **New event**: "m55 dinner", a day last week, where "Downtown", tick two people → **Add with 2 people** | The event's page opens: the name, #id, the day · Downtown, "Who was there (2)" | |
| 55.3 | The people list in 55.2 | You and group chats aren't in it | |
| 55.4 | **Add people**: tick one more, tick **I met them here** → **Add 1** | "Added 1."; 3 people, "met 1"; their **Met here** box is ticked | |
| 55.5 | Untick and tick **Met here** on someone | It saves each time (the heading's "met" count follows) | |
| 55.6 | **Add a note** on someone: "m55 note" → Save | The line shows under their name | |
| 55.7 | Click a person's name | Their page opens on **Timeline**: "At m55 dinner" with "m55 note" (or "Met at m55 dinner") on that day; the title links back to the event | |
| 55.8 | **Edit**: change the day to yesterday, clear Where → Save | "Saved."; the date changes and "· Downtown" is gone | |
| 55.9 | **Calendar** on that day | "m55 dinner" in its own colour, "3 people", linking to the event; the **Events** checkbox hides it | |
| 55.10 | **Reach out**: if one of those people was due | They aren't any more (seen yesterday) | |
| 55.11 | **Events**: search "m55", then a person's name, then "zzz" | The event; the event; "No events match." | |
| 55.12 | A new event for next month | It's listed with a **coming up** badge | |
| 55.13 | `crm event list`, `crm event show <id>`, `crm calendar --days 3 --from <its day>` | The same event, people (met here, the note) and the calendar line | |
| 55.14 | Tick two people → **Take 2 off** → OK | "Took 2 off." | |
| 55.15 | **New event** for next Saturday, **Starts** 7:00 PM, **Ends** 10:00 PM, tick one person | The page says "Sat …, 7:00 PM–10:00 PM · coming up" and **Who's going (1)**; the people's box says **Meeting them there** | |
| 55.16 | Calendar on that Saturday | "7:00 PM <name>" in the square; "7:00 PM–10:00 PM <name>" in the day's list | |
| 55.17 | That person's **Timeline** | "Going to <name>" with a **coming up** badge | |
| 55.18 | Back on the "m55 dinner" (last week): **Message after → Add one**, keep "So good to see you at {event}, {first}!" → Save | It says it's drafted for 0 people, with **Draft 1 now** (the one person still on it) | |
| 55.19 | **Add people**: one more, then **Draft 2 now** | "Drafted 2: approve them in Drafts."; each shows **message drafted**; Drafts has "After m55 dinner" for each, with their first name filled in | |
| 55.20 | **Skip** those drafts in Drafts (don't send them) | The event shows **message skipped** for each | |
| 55.21 | On the next-Saturday event: **Message after → Add one** → Save | "Drafted for everyone there on <the Sunday> (by the daily run)" | |
| 55.22 | `crm event show <id>` for both | "Who was there:" with each message's status; "Who's going:" and "Message after (goes …)" | |
| 55.23 | **Delete** all the test events | They're gone from Events, the calendar and the timelines; their skipped drafts stay in history | |

### M56. Import from Calendar

About 10 minutes. Merge, then `make restart` (no schema change). Nothing is sent; this reads your Calendar and adds only what you pick.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 56.1 | Events → **Import from Calendar** | From 30 days ago, To 30 days from now, **Look in Calendar** | |
| 56.2 | **Look in Calendar** | "Reading Calendar…"; macOS may ask to let Python control Calendar the first time → **Allow**. Then "N events in Calendar" after about half a minute | |
| 56.3 | If it said Calendar wasn't allowed | System Settings → Privacy & Security → Automation → the Python under it → turn **Calendar** on; **Look in Calendar** again | |
| 56.4 | The list | Each event with its day and time (or "all day"), place and calendar; "With …" for attendees who are your contacts, "not in contacts: …" for the rest | |
| 56.5 | Click calendars you don't want (Birthdays, Holidays…) | They fade and their events go; reload the page and look again: still off | |
| 56.6 | Search a word from one event's title | Only matching events | |
| 56.7 | Tick two events → **Import 2** | "Imported 2 events." with **See events**; both now say **in Carmen** and can't be ticked | |
| 56.8 | **Show ones already in** | They're listed, with **in Carmen** linking to each event | |
| 56.9 | Open one of them | The title, day, time and place from Calendar; matched attendees under Who was there / Who's going | |
| 56.10 | **Look in Calendar** again, then **Show ones already in** | Those two are still marked **in Carmen** (never added twice) | |
| 56.11 | `crm event import --calendar "<one calendar>"` → **n** | The same events, "(in already: #…)" for the two; "Nothing imported" | |
| 56.12 | Delete the two imported events if you don't want them | They're gone; **Look in Calendar** offers them again | |

### M57. Connections

About 20 minutes. Merge, then `make restart` (schema v35; a backup is made first). Nothing is sent.
You need a contact marked as you (Settings, or `crm contact me <id>`).

| # | Step | Expected | ✓ |
|---|---|---|---|
| 57.1 | Top bar → **Connections** | The page opens: "N people, M links", a legend (family, friends, close friends, work, acquaintances, other…), the graph with names inside: people ovals, group chats squares, events diamonds (or "No connections yet"), Your circles, Suggested | |
| 57.2 | Pick three test people A, B, C. Open B → **Connections** tab → **Add a connection** → click **Who** | A dropdown of everyone, **You** first; typing narrows it; arrow keys and Enter pick | |
| 57.3 | Who A, How "You met B through them", Where or when "m57", At an event: none → Add | "Saved."; "You met B through **A** · m57" with **Clear** | |
| 57.4 | On B: **Add a connection**: Who **You** | How offers "You and B: family / friends / close friends / work together / acquaintances / other" (no met through) | |
| 57.5 | How "You and B: close friends", Note "since school" → Add | **You** listed first with a pink **close friends** badge, "since school" and **Remove** | |
| 57.6 | On B: **Add a connection**: Who C, How **Work together** → Add | C listed with a blue **work together** badge | |
| 57.7 | Open A → **People & gifts** | "You met through A: B" | |
| 57.8 | Your own contact → **People & gifts** | The note about being the middle; B listed: close friends · since school; **Add a connection** offers only link kinds | |
| 57.9 | B: **See B on the connections graph** | B picked: the panel shows "You met B through A · m57", Knows You · close friends · since school and C · work together; others fade | |
| 57.10 | On the graph: an arrow from A to B, a thick pink line You–B, a blue line B–C. Click **You** | The "You" panel lists B (close friends, since school) and how many more you know directly | |
| 57.11 | Hover over the graph and scroll; pinch on a trackpad; double-click empty space | It zooms around the pointer each time; the page itself doesn't scroll | |
| 57.12 | **+**, **−**, **Fit** (bottom right) | Zoom in, out, and back to everything in view | |
| 57.13 | Click the graph, then arrow keys, + and −, 0, Escape | It moves, zooms, fits, and unpicks | |
| 57.14 | Drag a person; drag the background | The person moves (**Reset** appears and puts them back); the whole graph moves | |
| 57.15 | Search B's name → Enter | B is picked and moved to the middle | |
| 57.16 | **Events** → add a past event "m57 party" with A and C. On B → **Clear**, then Who A, "You met B through them", At an event "m57 party" → Add. Back to the graph | A ◆ m57 party node with dotted lines to A, B and C; click B: "…through A at m57 party (date)"; click the event: who was there, "You met here: B, through A", **Open the event** | |
| 57.17 | **Your circles** → "Through A", then "m57 party" | Those people light up; click again to clear | |
| 57.18 | **Show** → People and group chats; People only | Events (◆), then group chats (#) too, disappear | |
| 57.18a | **Suggested** with more than 5 | 5 shown, then **Show 5 more (N left)**, **Show all**, **Show fewer**; a long list scrolls inside its box | |
| 57.19 | **Suggested**: if there are any, **Not related** on one | "Won't suggest them again."; it's gone (and its dashed line) | |
| 57.20 | **Link them** on another (or skip if none) | "Linked … : friends"; a green line between them; then **Remove** it from either person's People & gifts tab | |
| 57.20a | Tag A and C "m57 coworkers" (Tags page or their pages), back to Connections | Suggested: "A and C are both tagged m57 coworkers" with **Link them (work together)**; click it: a blue line A–C; then remove the link and the tag | |
| 57.20b | On A: **Add a connection**, How menu | Family, Friends, Close friends, Work together, Acquaintances, then the two Met through options, then Other; pick C, **Acquaintances** → Add: a thin teal line; **Remove** it | |
| 57.21 | **Add a connection** at the top: Someone A, "is family of", Someone else C → Add | An orange line A–C | |
| 57.22 | `crm connect link me <C's id> --as close --note m57` then `crm connect list <C's id>` | "You (#…): close friends, m57" | |
| 57.23 | `crm connect list` | The whole picture with circles | |
| 57.24 | Clean up: B → **Clear** and **Remove** each link; A and C → **Remove** each link; delete "m57 party" | A, B and C have no connections; the graph is as before | |

### M58. Contact photos

About 10 minutes. Merge, then `make restart` (schema v36; a backup is made first). Nothing is sent.
Use a test contact T, and a photo on this Mac (a HEIC from Photos and a PNG screenshot both work).

| # | Step | Expected | ✓ |
|---|---|---|---|
| 58.1 | **Contacts** | Each person has a photo or their initials in a coloured circle; group chats show # | |
| 58.2 | Open T | Their initials at the top left, with **Add photo** under them | |
| 58.3 | Click the circle (or **Add photo**) → pick a JPEG | A frame with the picture and a circle: drag it, use the slider, scroll, then arrow keys and + / − (click the frame first) | |
| 58.3a | **Cancel**, then pick it again and press Escape | Nothing changes either time | |
| 58.3b | Pick it again, frame the face, **Use photo** | "T's photo is set."; it shows round, framed as chosen, at the top and in the contacts list | |
| 58.4 | **Adjust** → zoom in on part of it → **Use photo** | Only that part shows now | |
| 58.4a | Drag a PNG from Finder onto T's name at the top of the page | The top lights up: "Drop to use as T's photo"; dropping opens the frame; **Use photo** replaces it everywhere | |
| 58.4b | Drag a picture over the page and away again without dropping | The highlight goes; nothing changes | |
| 58.4c | In Chrome or Firefox, pick a HEIC (in Safari skip this) | "This browser can't show that picture…" with **Use it as it is**; it's saved and lists show its middle | |
| 58.5 | **Change** → pick a text or PDF file (or drop one) | "That isn't a photo: use a JPEG, PNG, HEIC, GIF or TIFF"; the photo is unchanged | |
| 58.6 | `crm contact photo <T's id>` | "T: a photo you chose" | |
| 58.7 | `crm contact photo <T's id> --save /tmp/m58.jpg`, open it | A small JPEG (at most 512 pixels across); then delete /tmp/m58.jpg | |
| 58.8 | **Connections** → click T (if T is on the graph) | Their photo beside their name in the panel | |
| 58.8a | **Drafts** (with a draft for someone with a photo) and **Today** | Their photo beside their name on the draft card, and on Today's On today, reminders, Longest since you were in touch and Coming up; initials for people without one | |
| 58.9 | Quit the Contacts app. **Contacts → Import → Photos from the Contacts app → Check first** | After about 15 s per 300 cards (Contacts opens in the background): "N card(s) with a picture. Would add …, … not anyone here"; **Who would get one** lists names; nothing changes | |
| 58.10 | `crm contact photo --from-contacts --dry-run` | The same counts | |
| 58.11 | **Bring in photos** | "Added …"; those people now have photos, marked "from Contacts" on their page; T's (yours) is kept | |
| 58.12 | **Bring in photos** again | Everything "unchanged" (or "kept"); nothing added | |
| 58.13 | On someone with a photo from Contacts: **Remove**, then **Bring in photos** | It comes back (a gap is filled again) | |
| 58.14 | Merge two test contacts where only the other has a photo (Merge with…) | The plan says "their photo"; after merging the kept one has it | |
| 58.15 | `crm export`, open contacts.csv | No photo column, no picture data | |
| 58.16 | Clean up: T → **Remove** | Initials again | |

### M59. Extra charts

About 5 minutes. Merge, then `make restart`. Nothing is sent and nothing changes.
Use two people you message often, A and B, and a group chat G.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 59.1 | **Report → See it as → Graph** | A bar split into Messages and WhatsApp with percentages, a legend, and "N messages, and M calls (not in the bar)" under it (no WhatsApp: one block) | |
| 59.2 | Hover each block, then Tab to it | A tip with its messages and share; the same on focus | |
| 59.3 | **As a table** under the bar | Messages and WhatsApp rows with counts and shares | |
| 59.4 | **Compare people**: pick A, then B, then G | A line each, in the slot's colour; a legend; totals with photos below | |
| 59.5 | Move along the chart, then click it and use ← → and Escape | A line follows the month; a tip lists each one's messages, highest first; Escape hides it | |
| 59.6 | Clear A (×) | A's line goes; B and G keep their colours | |
| 59.7 | **Calls** (if anyone has calls) | Lines show calls a month; **Messages** switches back | |
| 59.8 | **As a table** | One row per month, a column each, totals at the bottom | |
| 59.9 | Open A → **Activity** → **Compare A with others** | The Report's Graph view, 12 months, with A already picked | |
| 59.10 | **Report → By tag** | **Messages by tag**: bars longest first, a number at each end, and a note that people with two tags count in both | |
| 59.11 | Settings → Theme → Dark, then look at each chart | Readable colours on the dark background | |

### M60. The sidebar and phone tab bar

About 5 minutes. Merge, then `make restart`. Nothing is sent and nothing changes.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 60.1 | Open the app on the Mac | The menu down the left: Today, Drafts, Reach out; People, Dates, Insight; Settings, Help, Log out at the bottom; the page you're on is highlighted | |
| 60.2 | Compare the numbers by Drafts and Reach out with Today's **Needs you** | Drafts = drafts + WhatsApp to send; Reach out = people to reach out to + reminders; none shown when 0 | |
| 60.3 | Approve a draft (dry run), then go to another page | The Drafts number goes down by one | |
| 60.4 | Press ⌘K, type part of a name, ↓, Enter | Find someone opens with people A to Z; the list narrows as you type (nicknames too); Enter opens their page | |
| 60.5 | ⌘K, type "hol", Enter; then ⌘K and Escape; then ⌘K and click outside | Holidays opens; Escape and the outside click just close it | |
| 60.6 | Make the window narrow (under 700 px) | The menu becomes a slim bar at the top (search button) and a tab bar at the bottom; nothing hides behind it at the bottom of a page | |
| 60.7 | On the phone (M31's setup) | Today, Drafts (with its number), People, Calendar, More; More lists the other pages, Settings, Help and Log out, and lights up on those pages | |
| 60.8 | Dark theme, and another accent colour | The menu, numbers and highlights follow them and stay readable | |

### M61. Page layouts: Today, Drafts, a contact's page

About 10 minutes. Merge, then `make restart`. Use dry run (nothing is sent). Have at least two drafts to review.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 61.1 | **Today** | Four counts at the top (each opens its page; 0s are grey); **Needs you** with the next drafts (at most 3) and reminders; On today, This week and Longest since in touch on the right | |
| 61.2 | **Approve** a draft on Today | "…: done." or the send result; it leaves the list and the Drafts count in the menu goes down | |
| 61.3 | Make the window narrow | Today's right-hand cards move under Needs you | |
| 61.4 | **Drafts** on a wide window | The list on the left, the first one opened beside it | |
| 61.5 | Press ↓ and ↑ (and J, K), then click a row | The open one follows | |
| 61.6 | Press **A** on a draft, then **S** on the next | Approved, then skipped, each with a message; the next one opens | |
| 61.7 | Click into a draft's Edit box and type an A or S | It types; nothing is approved or skipped | |
| 61.8 | Drafts on a narrow window | The cards one after another, as before | |
| 61.9 | A person's page | Photo, name, about, tags and **Message / Note / Remind** down the left, with Rhythm, details, Keep in touch and Edit … Remove; four tabs on the right | |
| 61.10 | **Message**, **Note**, **Remind** | Each opens Overview and scrolls to Write a message, Notes, Reminders | |
| 61.11 | Drop a photo on the panel's photo | The drop hint shows; dropping opens the frame | |
| 61.12 | **People & gifts**; a group chat's page | Family, gift ideas, connections; for a group chat the tab says **Connections** and shows only that | |
| 61.13 | Old links: `?tab=notes`, `?tab=family`, `?tab=connections` | Overview at Notes; People & gifts; People & gifts | |
| 61.14 | A person's page on the phone | Who they are, then the tabs, then rhythm, details and Keep in touch below | |

### M62. Family and tag circles

About 5 minutes. Merge, then `make restart`. Nothing is sent. Use test people (or remove the links afterwards).

| # | Step | Expected | ✓ |
|---|---|---|---|
| 62.1 | Link yourself and A as family; link A and B as family | **Your circles → Families**: "Your family", 2 people; a soft shaded area behind you, A and B labelled "Your family" | |
| 62.2 | Link C Smith and D Smith as family, and D and E as family | "The Smith family" (3 people), shaded with its name | |
| 62.3 | Link F and G (different surnames) as family | "F and G" | |
| 62.4 | Untick **Shade families** | The shading goes; the circles stay listed | |
| 62.5 | Click a family circle, then a tag under **Tags** | Its people light up (others grey) with a stronger shaded area; click again to clear | |
| 62.6 | Press **Fit** (or 0) | Everything fits, shading included, nothing cut off at the edges | |
| 62.7 | Clean up: unlink the test links | Those circles are gone | |

### M63. Circles you name yourself

About 5 minutes. Merge, then `make restart` (and ⌘R in an open tab). Nothing is sent. Use test people, and delete the circle at the end.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 63.1 | Connections → **New circle**, name it "Test circle", add A and B, **Make circle** | "Made Test circle."; it's listed under **Your circles → Yours** (2 people), lit up and shaded on the graph | |
| 63.2 | Try **New circle** with "test CIRCLE" | "There's a circle called 'test CIRCLE' already" | |
| 63.3 | Add someone with no links yet (C) through **Edit** → Add someone → **Save** | 3 people; C is now on the graph, with a faint line to you | |
| 63.4 | **Edit**: rename it to "Test circle 2", take B out (×), **Save** | The new name, 2 people; B is no longer shaded with it | |
| 63.5 | Open A's page → People & gifts | **In circles**: Test circle 2, with × | |
| 63.6 | On A's page, **Add to a circle** → New circle… → "Test circle 3" → **Add** | "Added A to Test circle 3."; both chips show | |
| 63.7 | Click the "Test circle 2" chip | Connections opens with that circle lit up | |
| 63.8 | × on "Test circle 3" on A's page | "Took A out of Test circle 3." | |
| 63.9 | Terminal: `crm circle list` | Both circles with their people (archived people marked) | |
| 63.10 | Phone width (or a narrow window): the Connections page and A's People & gifts | The editor and the circle row wrap, nothing cut off | |
| 63.11 | Clean up: **Edit** → **Delete circle** on both (confirm) | "Deleted."; gone from the list and A's page; A, B and C are unchanged | |

### M64. Contacts, Reach out and Tags layouts

About 10 minutes. Merge, then `make restart` (and ⌘R in an open tab). Nothing is sent. Use two test people (A and B) for the bulk steps and undo them at the end.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 64.1 | Open **Contacts** | A table: photo or initials, name and a line about them, tags, last in touch, rhythm, messages; the count beside the title | |
| 64.2 | Look at the Rhythm column | People on Reach out say **Slipping**; others with an interval or usual gap **On rhythm** (hover for the gap); the rest **No rhythm** | |
| 64.3 | Click **Last in touch**, then **Messages**, then **Name** | The table re-sorts each time (most recent / most messages first; A to Z), the header underlined with an arrow | |
| 64.4 | **Show**: People, then Group chats, then Everyone; pick a tag; type part of a tag in Search | Only those rows each time | |
| 64.5 | Change **Messages over** to Last 12 months | The Messages column grows | |
| 64.6 | Tick A and B | A bar appears at the bottom: "2 picked" | |
| 64.7 | **Add a tag** → "Test bulk" → Apply | "Tagged 2 people Test bulk."; both rows show the tag | |
| 64.8 | **Set how often to reach out** → Every week → Apply | "Reach out to 2 people every week."; their pages say every week | |
| 64.9 | **Put in a circle** → New circle… → "Test bulk" → Apply | "Put 2 people in Test bulk."; it's on Connections under Yours | |
| 64.10 | Tick a group chat as well, choose **Put in a circle** | "People only: group chats and you are left out." | |
| 64.11 | Open **Reach out** | "N people past how often you want to talk"; a row each with photo, "every …" or "usually every …", how long since, and a bar with a line | |
| 64.12 | **Write** on someone | Their page opens at the message box | |
| 64.13 | **Snooze a week** on someone; tick **Also who isn't due yet** | They move out of the due list; with the box ticked they show "Snoozed until …" | |
| 64.14 | Look at the right side | Reminders (with Done), "Not on a rhythm" with a count, and Notes | |
| 64.15 | Open **Tags** | A card per tag: faces, people count, Reach out (every … / Not set / Off), Slipping, Messages 30 days, Holidays | |
| 64.16 | Phone width: Contacts, Reach out, Tags | Contacts keeps name, rhythm and last in touch (no sideways scroll); the bulk bar sits above the tab bar; Reach out buttons wrap; tag cards stack | |
| 64.17 | Clean up: tick A and B → **Take a tag off** → Test bulk; **Set how often** → Go by their tags; delete the Test bulk circle; unsnooze the person from 64.13 on their page | All back as before | |

### M65. Calendar, Events, Holidays, Report, Settings and Help layouts; Connections spacing

About 10 minutes. Merge, then `make restart` (and ⌘R in an open tab). Nothing is sent or changed.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 65.1 | Open **Calendar** | The month as the title with ‹ › either side and **Today**; Month / Week switch on the right; the kinds as pills | |
| 65.2 | ‹, ›, then **Today** | The month changes; Today comes back to this month (greyed out when you're on it) | |
| 65.3 | Untick **Holidays** | Its pill fades and holidays leave the grid | |
| 65.4 | Wide window (1280px+): click a day | Everything on it shows beside the month; narrower, it's below | |
| 65.5 | **Week** | The week's days with everything on each | |
| 65.6 | Open **Events** | **Coming up (n)** selected when there are any: cards with the day as a little calendar page, when and where, a few faces and "with …", soonest first | |
| 65.7 | **Past (n)**; search a person's name | Past events newest first; only those with them | |
| 65.8 | Open **Holidays** | "Coming up": cards for the next two months (date, who gets them, drafted N days ahead, when they send, the greeting); "Later": a table | |
| 65.9 | Sort by **Name**; **Delete several…** | One table of all of them, with tick boxes when deleting (then **Done**, without deleting) | |
| 65.10 | Open **Report**; switch **Show** to **By tag** and back | The switch looks like the others; the tag view and the people table each come back | |
| 65.11 | Open **Settings** | Sections listed down the left; Appearance shown | |
| 65.12 | Click **Daily run**, then reload the page | Daily run stays shown (`?section=daily-run` in the address) | |
| 65.13 | On Reach out with reminders off, or Help, click a **Settings** link | It opens the right section (Reach-out reminders, Daily run, Phone or Tidy-up) | |
| 65.14 | Phone width: Calendar, Events, Holidays, Settings | Calendar title fits, days show dots; event cards stack; settings sections are a row along the top that scrolls sideways | |
| 65.15 | Calendar: click an event's name in a day's square | Its event page opens (a holiday opens the holiday, a birthday the person) | |
| 65.16 | Calendar: a day with more items than fit | Every item is there; scroll inside the square to see the rest. Click the day number or the empty space: the day is picked, nothing opens | |
| 65.17 | Calendar on a wide window: pick a busy day | The list beside the month scrolls on its own when it's taller than the window | |
| 65.18 | Connections: **Spacing** → **Dense**, then **Spread out** | Dense: people closer together, names bigger; Spread out: more room between them. Dragged people go back; the choice stays after a reload | |
| 65.19 | Open **Help** | Sections down the left, How it works shown; click **When something goes wrong**, reload: it stays (`?section=trouble`) | |
| 65.20 | Help at phone width | The sections are a row along the top that scrolls sideways | |

### M66. Report and Connections layouts

About 5 minutes. Merge, then `make restart` (and ⌘R in an open tab). Nothing is sent or changed, unless you press Link or Not related.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 66.1 | Open **Report** | Title on the left; Tag, Period and People / By tag / Compare on the right (below it on a narrow window) | |
| 66.2 | People | Four tiles: In touch (of N people), Slipping (amber when any), You start, Messages a month (with the WhatsApp share when there is any); a fifth for calls when this Mac has call history | |
| 66.3 | Wide window | Messages each month and Messages or WhatsApp side by side; the calls chart (if any) full width under them; the table below | |
| 66.4 | Pick a tag | Tiles, charts and table are all for that tag; the table's heading says "People tagged …" | |
| 66.5 | Tick **Only people who are slipping** | Only slipping people in the table; tiles unchanged | |
| 66.6 | **By tag**, then **Compare** | By tag: the bars and the table, with a gap between them. Compare: pick up to 3 people; lines month by month | |
| 66.7 | A contact's Activity tab → **Compare … with others** | Report opens on Compare with them picked | |
| 66.8 | Open **Connections** | Search, Show, Tag and **Add a connection** at the top; Spacing and the two ticks above the graph; zoom buttons stacked at the bottom right; **Key** closed at the bottom left | |
| 66.9 | Open **Key**, reload | It stays open; shapes and every kind of line are listed | |
| 66.10 | Right side, nobody picked | A hint to click someone; then **Suggestions** "1 of N"; then Your circles | |
| 66.11 | **Next** a few times | Each suggestion in turn; after the last it starts again | |
| 66.12 | Click someone on the graph | Their links show at the top of the right side, in place of the hint | |
| 66.13 | Phone width: Report and Connections | Report's tiles two across, charts stacked; Connections' zoom is a row at the top right of the graph, Key below it | |

### M67. Message a circle

About 5 minutes. Merge, then `make restart` (and ⌘R in an open tab). This makes drafts only; skip them at the end so nothing is sent.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 67.1 | Connections → Your circles | One of yours has **Edit** and **Message**; an empty one has only Edit | |
| 67.2 | **Message**; type `Dinner on Friday, {first}?` | The preview reads "For <first person>: Dinner on Friday, <their first name>?"; the button says Draft N messages | |
| 67.3 | Type `{nick}` and press Draft | "Unknown placeholder {nick}…"; nothing made | |
| 67.4 | Fix the text, pick tomorrow and 6pm, **Draft** | "Drafted N messages for …: approve each one in Drafts." | |
| 67.5 | Open **Drafts** | One draft per person in the circle, labelled with the circle's name, each with their own first name, tomorrow at 6pm | |
| 67.6 | Archive someone in the circle, message it again | They get no draft | |
| 67.7 | `crm circle message <id> "Hi {first}" --on <tomorrow>` | "Drafted N message(s) for … #ids" | |
| 67.8 | Skip all the drafts from this test | Nothing goes out | |

### M68. Web app tests (Vitest)

About 3 minutes. Needs `cd web && npm install` once after pulling (Vitest is new).

| # | Step | Expected | ✓ |
|---|---|---|---|
| 68.1 | `cd web && npm test` | `Test Files 33 passed`, `Tests 261 passed`, in a few seconds | |
| 68.2 | `TZ=UTC npm test`, then `TZ=Pacific/Kiritimati npm test`, then `TZ=America/Los_Angeles npm test` | 261 passed each time | |
| 68.3 | `npx vitest`, then in `src/connectionsShared.ts` change Spread out's `scale: 1.7` to `0.9` and save | Re-runs by itself; "dense < normal < spread" fails. Undo the change: it passes again. Press `q` to stop | |
| 68.4 | Open the PR's checks (`gh pr checks`) | The web job has a **Tests (Vitest)** step, passed | |
| 68.5 | `npm run build`, `make restart`; Calendar: click an event, a holiday and a birthday chip | Each opens its page, as before (the chip links moved to `calendarLinks.ts`) | |
| 68.6 | Connections: Spacing Dense, then Spread out; Message on a circle and type `{first}` | The map squeezes and spreads as before; the preview fills the first name | |

### M69. Calendar days and chart scales

About 5 minutes. `cd web && npm run build`, then `make restart` (and ⌘R in an open tab).

| # | Step | Expected | ✓ |
|---|---|---|---|
| 69.1 | Calendar, month view; step forward through to next February and back | Each month shows whole weeks starting on your week start (Settings), with every day of the month; no month is skipped or shown twice | |
| 69.2 | Settings → week starts Monday, back to Calendar (month and week) | Weeks start on Monday; the week view shows Monday to Sunday | |
| 69.3 | Open `/app/calendar?day=2026-02-31` | Today's month (the impossible day is ignored), not March | |
| 69.4 | Open `/app/calendar?day=2028-02-29&view=week` | The week holding 29 Feb 2028 | |
| 69.5 | Report: the Messages chart; a contact's Activity tab; Report → By tag; Report → Compare | Each y-axis has three lines (0, half, top), all whole numbers, and the top is just above the tallest bar or point | |

### M70. Time zones on screen

About 5 minutes. `cd web && npm run build`, then `make restart` (and ⌘R in an open tab). Uses one contact with a time zone (Contacts can set one); the draft is skipped at the end.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 70.1 | Their page | "Time zone Europe/London (5:44 PM there)": the time there now, in your time format | |
| 70.2 | Settings → 24-hour clock, back to their page | The time there in 24-hour form (e.g. 17:44) | |
| 70.3 | Write them a message for tomorrow, no time | Its card says "at 9:05 AM their time (Dec 16, 1:05 AM here)": your daily run time there, and the same moment here | |
| 70.4 | **Set time** 6pm on it | "at 6:00 PM their time (Dec 16, 10:00 AM here)" (London 6 PM is 10 AM Pacific) | |
| 70.5 | A holiday's page with a send time; Settings spread at 30 minutes, then the holiday's **All at exactly** ticked | "between 6:00 PM and 6:30 PM on the day, each person at their own minute…", then "at 6:00 PM on the day, all at once…" | |
| 70.6 | Skip the draft from 70.3 | Nothing goes out | |

### M71. Smoke tests (Playwright)

About 5 minutes. Needs `uv pip install -e ".[smoke]"` and `.venv/bin/playwright install chromium` once.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 71.1 | `pytest` | `… passed, 77 deselected`: the smoke tests are left out of the everyday run | |
| 71.2 | `cd web && npm run build && cd ..`, then `pytest -m smoke` | `77 passed` in under a minute; no browser window opens | |
| 71.3 | While `crm demo` (or `crm serve`) is running, `pytest -m smoke` again | Still passes: it uses its own port and folder; your demo's data is unchanged afterwards | |
| 71.4 | In `web/src/pages/Tags.tsx`, add `throw new Error('test')` as the first line of `Tags()`; `cd web && npx vite build`, then `pytest -m smoke -k tags` | The two `/tags` tests fail with "page error: … test"; `smoke-failures/` has their screenshots. Undo the change, rebuild, delete `smoke-failures/` | |
| 71.5 | Rename `web/dist` for a moment, `pytest -m smoke -rs` | All skipped: "build the web app first". Rename it back | |
| 71.6 | The PR's checks (`gh pr checks`) | A **smoke** job, passed | |

### M72. Hook and component tests

About 5 minutes. Needs `cd web && npm install` once after pulling (jsdom and Testing Library are new).

| # | Step | Expected | ✓ |
|---|---|---|---|
| 72.1 | `cd web && npx vitest run src/hooks.test.tsx src/components src/pages src/api.test.ts` | 31 passed; no "not wrapped in act" warnings | |
| 72.2 | In `src/pages/Events.tsx`, change `(e.faces ?? []).length` to `e.faces!.length` and run `npx vitest run src/pages` | "a server still running older code (no faces) doesn't break the page" fails. Undo it: passes again | |
| 72.3 | In `src/components/DraftCard.tsx`, change the Approve button's `/approve` to `/approved`, run `npx vitest run src/components` | The two Approve tests fail (the fake server answers 404). Undo it | |
| 72.4 | `npm run build`, then check `dist/assets/*.js` for `fakeApi` (`grep -l fakeApi dist/assets/*.js`) | Nothing found: test helpers never ship in the app | |
| 72.5 | `make restart`; Drafts: Edit a draft, Cancel; Approve one; open Events | Everything works as before (nothing in the app changed) | |

### M73. iMessage, SMS or WhatsApp, picked for you

About 15 minutes. Sends nothing. Merge, then `make restart` (migration 0038; a backup is
made). Run in Terminal or VS Code (Full Disk Access).

| # | Step | Expected | ✓ |
|---|---|---|---|
| 73.1 | `crm sync-stats`, then `crm contact list \| grep -c auto:sms` | No error; the count includes people whose recent texts were green (RCS), and no line says "rcs" | |
| 73.2 | An iPhone friend's page | "Send with: auto: iMessage (N of M messages this year)", the counts about what you'd expect | |
| 73.3 | Someone on Android (green bubbles) | "auto: SMS (…)", and `auto:sms` on their line in `crm contact list` | |
| 73.4 | Someone you've never messaged (or add a made-up one) | "auto: iMessage", with no counts claimed | |
| 73.5 | Edit → Send with → **SMS** on the iPhone friend, Save; then back to **Auto (from Messages history)** | "SMS (set by you)", then the auto line again | |
| 73.6 | Contacts (with WhatsApp on this Mac) | If anyone mostly WhatsApps you: "N people you mostly talk to on WhatsApp are still sent messages through Messages." **Review** lists them with "WhatsApp X · Messages Y (last 12 months)" | |
| 73.7 | Untick one, **Send N on WhatsApp**, then **Keep the other 1 on Messages** | The ticked ones say "WhatsApp (one tap)" on their page; the box is gone; the kept one isn't suggested again | |
| 73.8 | `crm contact whatsapp` | The same list (or "Nobody to switch"); answering n changes nothing. `crm contact whatsapp \| cat` says to add --yes | |
| 73.9 | One of the switched people: Edit → Send with → iMessage (to undo the test) | Back on Messages, and suggested again on Contacts (only **Keep on Messages** stops the suggestions) | |
| 73.10 | Import a CSV with someone new (Contacts → Import) | The result says iMessage or SMS is picked from history; if they mostly WhatsApp you, the WhatsApp box shows under it | |

### M74. Only in touch around holidays

About 10 minutes. Sends nothing. Needs `crm sync-stats` (Full Disk Access) so days in touch
are up to date.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 74.1 | `crm --today 2026-10-15 due \| grep "only in touch around"` | Anyone you only text around holidays or their birthday, each with the occasions and "N of M days this year". Most of them are people you'd agree with | |
| 74.2 | `crm due \| grep -c "only in touch around"` in the 2 weeks before Christmas | 0: nobody is nudged just before a holiday | |
| 74.3 | Web app (`make restart`) → Reach out, on a day not in the 2 weeks before a holiday, with one of the 74.1 people 90+ days since you were in touch | Their row says "Only in touch around …. Worth a message in between."; no "usually every N days" for them | |
| 74.4 | One of them: their page → Keep in touch | Before they're due: the same line in grey, and "No interval set." (not the line about your usual rhythm) | |
| 74.5 | Holidays → add a holiday on a day you texted someone (e.g. their name day), then `crm due --all` | If that day was the only one keeping them from the 80%, they now show as only around holidays. Remove the holiday after | |
| 74.6 | Their page → Keep in touch → Off, then `crm due --all` | They're gone; turn it back on | |

### M75. The demo's examples

About 5 minutes. Sends nothing, and never touches your own data. The demo shows one person
suggested for WhatsApp (Noor), one only in touch around holidays (Kofi), and this year's
iMessage/SMS counts.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 75.1 | `crm demo --reset` | The demo opens logged in, at http://127.0.0.1:8767 | |
| 75.2 | Contacts | "1 person you mostly talk to on WhatsApp is still sent messages through Messages." **Review** lists Noor Haddad with "WhatsApp X · Messages Y (last 12 months)", X bigger | |
| 75.3 | Noor's page | "Most of your messages with Noor this year were on WhatsApp (…)", with **Send on WhatsApp** and Keep on Messages; "WhatsApp: sent … · heard from …" with recent days | |
| 75.4 | Grace Liu's page | Under her name: "auto: iMessage (N of M messages this year)", 10 fewer than M | |
| 75.5 | Reach out → tick **Also who isn't due yet** | Kofi Mensah: "Only in touch around (three holidays): 3 of 3 days this year. Worth a message in between." Due (with Called, Saw them…) unless a holiday is under 2 weeks away; then "Due in N days" | |
| 75.6 | Kofi's page → Keep in touch | "No interval set.", then either "Due: only in touch around …" or the same line in grey with "nudged once it's been 3 months" | |
| 75.7 | `crm --demo contact whatsapp` | Noor Haddad listed; answer **n** (nothing changes) | |
| 75.8 | Noor's page → **Send on WhatsApp**, then `crm demo --reset` | She says "WhatsApp (one tap)"; after the reset she's suggested again | |

### M76. How you met, and the Timeline tab

About 10 minutes. Sends nothing. Needs migration 0039 (`make restart` takes a backup first). Use
someone you know how you met; undo at the end if you don't want to keep it.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 76.1 | Their page → Overview | A **How you met** card under notes and reminders: "Where and when did you meet …? Add it" (or what's known, if you'd said who introduced you) | |
| 76.2 | **Add it** → Where "UW", When "2019" → Save | "Saved."; "You met X at UW in 2019." and "Add the day you met to make it an event." | |
| 76.3 | Change → When "2019-13", Save; then "2030" | "isn't a real date", then "can't be in the future"; nothing changes | |
| 76.4 | Change → When a whole date, Through someone, Anything else "lab partners" → Save | "You met X at UW on …, through Y." with "lab partners" under it, and a **Make it an event** button | |
| 76.5 | **Timeline** tab | A fifth tab after Activity; Overview has no timeline now. "⭐ Met through Y" on that day, with "UW, lab partners" | |
| 76.6 | Overview → **Make it an event** | A small form: **Event name** empty (nothing like "Met X" filled in), **Description** starting with "lab partners"; Make the event is greyed out until there's a name | |
| 76.6a | In the description, write a contact's whole name and another's first name (with its capital) | "Mentioned: were they there?" offers both (not the person or who introduced you); click one: it moves to "Also there" (× takes it off). **Who else was there** opens the usual chooser for anyone else | |
| 76.7 | Name it (e.g. "Orientation week"), add a line to the description → **Make the event** | "Made an event of it: Orientation week."; the card links it and its day | |
| 76.8 | Open it | That day, at UW; a **Description** heading with your text; X marked met there, Y and the people you added there too (only them: a name in the description alone adds nobody). Events list: its card shows the description in up to two lines | |
| 76.8a | Timeline tab again | "🎉 Met at Orientation week", and the ⭐ line is gone | |
| 76.9 | People & gifts → Connections | "You met X through Y" as before; **Clear** there leaves where and when on the card | |
| 76.10 | `crm connect list <id>` | "Met at UW on …; event: Orientation week (#…)" | |
| 76.11 | `crm connect met <id> --when 2019-06` then `crm connect list <id>` | "in 2019-06"; the rest kept | |
| 76.12 | An old link: `/app/contacts/<id>?tab=history` | Opens the Timeline tab | |
| 76.13 | Card → Change → **Forget it** (and delete the event from Events if you don't want it) | "Cleared."; "Where and when did you meet …?" again | |

### M77. A tag's page: members, holidays, report

About 10 minutes. Sends nothing. Use a tag with a few people (e.g. close friends); undo the
holiday you give at the end.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 77.1 | Tags → a tag | Under its name: "N people · reach out every … · gives N holidays"; three tabs, **Members N**, **Holidays N**, **Report**; it opens on Members | |
| 77.2 | Members | Keep in touch as before; **Due now** lists the members past their interval (or isn't there when nobody is), with **Open in Reach out** | |
| 77.3 | **Open in Reach out** | Reach out with the Tag filter already on this tag | |
| 77.4 | Back → **Holidays** tab | **Holidays it gives** with each one's next date and a ×; **Give a holiday** lists only the holidays it doesn't give, with how far off each is | |
| 77.5 | Give one (e.g. Easter) | "… gives Easter now." with how many got it; it's in the list; the holiday's own page shows the tag too | |
| 77.6 | **Write one** | The Holiday list has only the holidays this tag gives (Easter included), not all of them | |
| 77.7 | × on the holiday you gave → OK | "… doesn't give Easter any more."; members who had it only from this tag lose it | |
| 77.8 | A tag that gives no holidays → Holidays tab | "None yet: give one below…"; under messages, "… gives no holidays yet, so there's nothing to write for"; **Write one** is greyed out | |
| 77.9 | **Report** tab | Tiles (In touch with "… in the last 30 days", Messages, Usual gap, Slipping), the month-by-month chart and the members, most in touch first, slipping marked; anyone not in touch named under it. Numbers match Report → By tag for the same months | |
| 77.9a | A tag with more than 10 people → Report | Above the members table: "1–25 of N members", **Show** (10, 25, 50, 100, All) **per page**, Prev / Next; pick 10, open another tag's Report: still 10 per page | |
| 77.10 | 3 / 12 months, then **Open in the Report** | The numbers change with the period; the Report opens with this tag picked | |
| 77.11 | On a phone (or a narrow window) | The tabs fit, the tiles wrap, the members table scrolls sideways if it has to | |

### M78. First and Last, editing a link, the graph's glide

About 5 minutes. Sends nothing. Undo the link change at the end.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 78.1 | Contacts, **Show** 10 per page (with more than 30 people) | Under the list: **« First**, Prev, "Page 1 of N", Next, **Last »**; First and Prev are greyed out | |
| 78.2 | **Last »** | The last page ("… of N people"); Next and Last are greyed out | |
| 78.3 | **« First** | Back to page 1 | |
| 78.4 | **Show** 25 so there are only two pages (or a list of 11–20) | Only Prev and Next: no First or Last | |
| 78.5 | Someone's **People & gifts** → Connections, by a link (not one "from Family") **Edit** | A form under it: How they know each other (its kind picked) and its note; **Save** is greyed out until you change something; the button now says **Cancel** | |
| 78.6 | Change the kind, type a note, **Save** | "Saved: <kind> with <name>."; the badge and note change in the row; the form closes; the other person's page shows the same | |
| 78.7 | **Edit** again, empty the note, **Save** | The note is gone | |
| 78.8 | A family link (from Family) | No Edit: "from Family" instead | |
| 78.9 | Put the link back how it was | As it was before 78.6 | |
| 78.10 | Connections → **Spacing**: Dense, Normal, Spread out | Each time everyone glides (about a third of a second) to their new place, and the view zooms to fit as they go; no jump | |
| 78.11 | Spread out, then click Dense at once, mid-glide | It turns round from where people are, no jump back | |
| 78.12 | System Settings → Accessibility → Display → **Reduce motion** on, switch spacing again (then turn it off) | It jumps straight there, as before | |

### M79. Group chats: attachments, and starting one with a circle

About 10 minutes. **79.4 really sends a photo to a group chat**: pick a group whose members
won't mind (or skip 79.4–79.5 and use the dry run for 79.3). 79.7–79.10 send nothing.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 79.1 | A group chat contact → Overview → Write a message | **Attachment (optional)** is there, as for a person | |
| 79.2 | Attach a photo, type a line, **Save as draft** | "Saved as draft #N"; the draft shows the photo | |
| 79.3 | An SMS group (id starting `SMS;`) if you have one: attach a PDF | "A PDF can't go by SMS…"; nothing attached | |
| 79.4 | Approve the 79.2 draft and **Send now** | The photo arrives in the group first, then the text; Drafts → Sent | |
| 79.5 | `crm outbox` | It's sent, with the photo's name | |
| 79.6 | `crm circle chat <id>` for a circle of 2+ | Who's in it, any group you have with exactly them, and `open 'sms://open?addresses=…'` | |
| 79.7 | Connections → Your circles → **Group chat** by a circle of 2+ (none for a circle of one) | "A group chat with …": who it'd be with, **Open in Messages**, **Check again** | |
| 79.8 | **Open in Messages** | The browser asks to open Messages; Messages opens a new message **with all of them filled in**. Don't send (close it) unless you mean to start the group | |
| 79.9 | A circle whose people you already have a group with (exactly them) → Group chat | "You already have a group with exactly them:" with its name and last message day; **Add it to Carmen** makes it a contact and opens it | |
| 79.10 | Group chat again on that circle | The group now says **Open <name>** instead of Add | |
| 79.11 | `make demo` → Connections → Group chat by Book club | "the demo doesn't look in Messages", no real chats listed | |

### M80. Placeholders from what Carmen knows

About 10 minutes. Sends nothing: skip the drafts it makes at the end. Use two people with a
holiday coming up (or a test holiday a few days away): A with a partner and kids under
People & gifts → Family, a birthday with a year and How you met filled in; B with none of that.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 80.1 | Holidays → that holiday → write a message, scope **pool** | The placeholder list shows `{partner} {kids} {age} {nth} {years_known} {met_at}` too | |
| 80.2 | Add two pool messages: `Merry Christmas, {first}, {partner} and {kids}!` and `Happy holidays, {first}!` | Both saved | |
| 80.3 | **Check for new drafts** (or `crm plan`) | A gets either one, filled in ("…, Sam and Ava and Leo!"); **B always gets "Happy holidays, B!"**, never a blank | |
| 80.4 | Remove the plain pool message; skip B's draft; Check for new drafts again (or **Redraft** B's) | B gets the default greeting, with a note: "Every … pool message needs {partner} and {kids}, which isn't known for them…" | |
| 80.5 | Add a partner to B under Family, then **Redraft** B's draft | Now filled in with the partner's first name; the kids part still needs kids, so still the default until B has some | |
| 80.6 | A's birthday occasion → Template: `Happy {nth}, {first}! {age} looks good on you` | The next birthday draft reads "Happy 30th, A! 30 looks good on you" (their age that day) | |
| 80.7 | The same template on someone whose birthday has no year | The default birthday message, with a note that it needs `{nth}` | |
| 80.8 | A tag message `{years_known} years since {met_at}, {first}!` for someone met at "UW" in 2019 | "7 years since UW, …!" | |
| 80.9 | Someone with a first name set by hand (e.g. name "Dr. Grace Liu", first name Grace) | `{first}` in their holiday draft is "Grace" | |
| 80.10 | `crm help message` | The placeholders, the new ones and what happens without a value | |
| 80.11 | Skip every draft this made; delete the test messages | Nothing goes out | |

### M81. Improve: suggestions from Ollama

About 15 minutes. Sends nothing. Needs Ollama running with a model pulled
(`ollama pull llama3.2:3b`), `CRM_OLLAMA_MODEL` in `.env` and `make restart` (this PR adds
migration 0040). Use someone (A) with a partner, kids, How you met and an about line, and a
draft for them you can skip afterwards (e.g. Contact → Write a message for a few days away).

| # | Step | Expected | ✓ |
|---|---|---|---|
| 81.1 | Drafts → A's draft → **Edit**, make it `hope u have a grate one`, Save; then **Improve** | Buttons Fix typos, 3 versions, Shorter, Warmer, Personalize and Close; the draft text is unchanged | |
| 81.2 | **Fix typos** | "Asking the model on this Mac…", then the fix with **grate** struck out and **great** highlighted; "u" left alone; "From llama3.2:3b, on this Mac…" | |
| 81.3 | **Keep mine** | The panel closes; the draft is unchanged | |
| 81.4 | Improve → Fix typos on a draft with no typos | "No typos found." | |
| 81.5 | Improve → **3 versions**, then **Use this** on the second | Up to three rewordings, A's name kept in each; the draft now reads the one you picked (still a draft, not approved) | |
| 81.6 | Improve → **Shorter**, then **Warmer** | Shorter ones are shorter; warmer ones are warmer. Nothing changes until Use this | |
| 81.7 | Improve → **Personalize** | Two versions, each adding one sentence, with **Used:** under each (e.g. "partner Sam", "how you met"). Read them: a small model can get facts wrong | |
| 81.8 | Settings → **Suggestions** → Personalize: **Only family and how you met**; Personalize again | Used: lines only ever name family or how you met (never the about line or a reminder) | |
| 81.9 | Set it to **Off**; Personalize | "Personalize is off in Settings → Suggestions"; set it back to Everything | |
| 81.10 | A's page → Edit → tick **Keep their about line, reminders and catch-ups out of Improve suggestions**, Save; Personalize | Only family and how you met are used. Untick it again | |
| 81.11 | Contact → Write a message: type `see u soon`, then **Improve…** → Warmer → Use this | The suggestion goes into the box (not saved yet); Save or Cancel as usual | |
| 81.12 | `crm improve <A's draft id> --mode versions` | Numbered suggestions and "Use one: crm edit … \"...\""; the draft unchanged | |
| 81.13 | Stop Ollama (quit it from the menu bar); Improve → Fix typos | "Couldn't reach Ollama at http://127.0.0.1:11434: is it running?…"; start it again | |
| 81.14 | Settings → Suggestions | **Reword default drafts** is **Off** (new: drafts are no longer reworded by themselves). Turn it **On** only if you want the old behaviour | |
| 81.15 | `make demo` → Drafts → a draft → **Improve** | "The demo has no Ollama, so Improve is off here." and Close; no model is asked | |
| 81.16 | Skip the drafts you used | Nothing goes out | |

### M82. Improve: match my style

About 5 minutes. Sends nothing. Needs what M81 needs, and a few messages you've sent
through Carmen (written by you, not the built-in greeting).

| # | Step | Expected | ✓ |
|---|---|---|---|
| 82.1 | Settings → Suggestions | **Match my style** is there, **Off** | |
| 82.2 | A draft → Improve → 3 versions | The footer says "From …, on this Mac." with nothing about style | |
| 82.3 | Turn Match my style **On**; Improve → 3 versions on the same draft | The footer adds "matching your style from N of your sent messages" (up to 5); the versions sound more like you (your capitals, punctuation, emoji) | |
| 82.4 | Read the versions | None mentions anyone or anything from your other messages (another person's name, a place) | |
| 82.5 | Improve → Fix typos | No style line: Fix typos doesn't use it | |
| 82.6 | Edit someone you've sent a message to, tick "Keep … out of Improve suggestions"; 3 versions again | N is one lower (or the same, if older messages fill in); untick it again | |
| 82.7 | `crm improve <id> --mode versions` | Ends with "(matching your style from N of your sent messages)" | |
| 82.8 | Turn Match my style **Off** again if you prefer; skip the drafts you used | Nothing goes out | |

### M83. A tag's own pool

About 10 minutes. Sends nothing. Needs `make restart` (migration 0041). Use a tag with three
or more people that's given a holiday coming up (or a test holiday a few days away), one of
them with a nickname, and no personal messages for them for that holiday.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 83.1 | The tag's page → Holidays → **Write one** for that holiday: `Happy holidays, {first}!` | Saved | |
| 83.2 | Write a second and a third: `Merry everything, {first} {last} 🎄` and `Thinking of you, {first}!` | All three saved (before, the second was refused) | |
| 83.3 | Write the first one again, word for word | Refused: "… already has that … message for every year (#…)" | |
| 83.4 | Check for new drafts (or `crm plan`) | Each person in the tag gets one of the three, filled in for them; with three people, **three different ones**; the nicknamed one's `{first}` is the nickname | |
| 83.5 | A draft from it → **Reroll** | Another of the tag's three (never the holiday's pool) | |
| 83.6 | Reroll a draft for a tag that has only one message | "No other … message for #…: add more with crm message add …" | |
| 83.7 | Add a fourth tag message, then open the holiday's page | Existing drafts aren't flagged as out of date; edit one of the messages: the drafts using it are | |
| 83.8 | Write a personal message for one of them; Redraft theirs | Theirs is the personal one; everyone else keeps a tag one | |
| 83.9 | `crm help message` and `crm help reroll` | Mention several messages for a tag, and reroll for tag drafts | |
| 83.10 | Skip the drafts; delete the test messages | Nothing goes out | |

### M84. What you call them: {term}

About 10 minutes. Sends nothing. Needs `make restart` (migration 0042). Use a tag given a
holiday coming up, with three people in it, and no personal messages for them that holiday.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 84.1 | Person A → Edit → **What you call them**: `bro`, Save | The page shows "You call them bro" | |
| 84.2 | Person B → Edit → `sis, queen`, Save | "You call them sis, queen" | |
| 84.3 | Person C → Edit → `a, b, c, d, e, f`, Save | Refused: "At most 5 words…"; nothing changes | |
| 84.4 | The tag's page → Holidays → Write one: `Merry Christmas, {term}! 🎄` (and remove other tag messages for it) | The placeholder list shows `{term}` | |
| 84.5 | Check for new drafts | A: "Merry Christmas, bro! 🎄"; B: sis or queen; **C (none set): never "Merry Christmas, !"**: the pool or default, with a note about `{term}` | |
| 84.6 | The tag's page → Members → **What you call them**: `fam`, Set | "1 now called fam; 2 kept their own…" (only C changed) | |
| 84.7 | **If they have their own** → **Replace theirs**, `fam`, Set | "3 now called fam." | |
| 84.7a | Set A back to `bro` on their page; then the tag's box: **Add to theirs**, `king`, Set | "3 now also called king"; A's page says "You call them bro, king", C "fam, king"; Set it again: "0 now also called king" (no repeats) | |
| 84.7b | Give B five words (`a, b, c, d, e`); **Add to theirs**, `fam`, Set | "…; over 5 words with these, so left as they are: B"; B still has their five | |
| 84.8 | Redraft C's draft | Now "Merry Christmas, fam! 🎄" | |
| 84.8a | In Members, tick A and B | The box says **Call the 2 ticked people**; If they have their own offers only Add to theirs and Replace theirs (Replace picked); **Remove 2 from …** shows too | |
| 84.8b | Type `sis`, Set | "2 now called sis."; the ticks clear; A and B's pages say "You call them sis"; C still fam | |
| 84.9 | `crm contact edit <A> --call "lil bro"`, then `crm tag call <tag> bro` (and `crm tag call <tag> bro --only <C>`: "1 now called bro") | The second says "0 now called bro; 3 kept their own (--add or --replace to change them)"; `crm tag call <tag> fam --add` says "… now also called fam" | |
| 84.10 | With Ollama set up: a draft for A → Improve → Personalize | One suggestion may say "Used: calling them lil bro"; none invents another nickname | |
| 84.11 | Clear them (Edit → empty the box, Save); skip the drafts; delete the test message | Nothing goes out | |

### M85. Importing a tag's messages

About 5 minutes. Sends nothing. Use a tag that gives a holiday (Christmas below).

| # | Step | Expected | ✓ |
|---|---|---|---|
| 85.1 | Holidays → Christmas → **Import several** | A **For** list: "The pool (anyone)" and "Everyone with …" for each tag | |
| 85.2 | For: Everyone with the tag; paste three lines, one a `# comment`, one repeated | "They become …’s messages for Christmas…"; Import: "Added 2 … message(s) for Christmas (1 already there)." | |
| 85.3 | Look at the list | The two are **tag** messages for that tag, not pool ones | |
| 85.4 | The tag's page → Holidays → **Import several** | No For list; a **Holiday** list with only the holidays it gives; Import stays off until you pick one | |
| 85.5 | Pick Christmas, paste `{frist}` on line 2 of two lines, Import | "Line 2: Unknown placeholder {frist}…"; nothing added | |
| 85.6 | A file with two lines → `crm message import Christmas file.txt --tag <tag>` | "Added 2 <tag> message(s) for Christmas:" and each listed | |
| 85.7 | A tag that gives no holidays → its page → Holidays | **Import several** is off, like Write one | |
| 85.8 | Delete the test messages | Gone | |

### M86. Time zones in bulk

About 10 minutes. Sends nothing. Note the time zones you change, to put them back after
(or use people whose zone you don't mind changing). Needs `make restart`.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 86.1 | Contacts: tick two people → What to do: **Set time zone** | A Time zone box: None, the common ones, Other… | |
| 86.1a | Open the box | Each reads like "New York (US Eastern) — America/New_York UTC-5 (12:31 PM there)": the offset right now (UTC-4 in summer) and the time there, in your time format | |
| 86.2 | Pick Chicago (US Central), Apply | "… messages go at their time in America/Chicago."; each page shows "Time zone America/Chicago UTC-6 (… there)" | |
| 86.3 | Tick them again → Set time zone → **Other…**, type `Europe/Lisbon`, Apply | Both on Europe/Lisbon | |
| 86.4 | Tick them → Set time zone → **None**, Apply | "no time zone, so your daily run time"; their pages show no time zone | |
| 86.5 | A tag's page → Members → **Time zone**: pick one, Set | "N now on …; M kept their own…" (people with a zone keep it) | |
| 86.6 | Tick **Also change people who have their own**, Set | Everyone in it now on that zone | |
| 86.7 | Tick one person in Members | The box says **For the 1 ticked person**, no Also change…; Set changes only them | |
| 86.8 | Someone with a number from a country with several zones (e.g. +61, +55, +52) and no time zone → Contacts | A box "N people in Australia: it has several time zones…" with them ticked and only that country's zones | |
| 86.9 | Pick a zone, untick one person, **Set for N** | "Set N in Australia to …"; the unticked one is still listed | |
| 86.10 | `crm contact zones` | That country listed with its zones, each with its offset and the time there ("Perth: Australia/Perth UTC+8 (01:31 there)"), and "crm contact zone <zone> <ids>" | |
| 86.11 | `crm contact zone Asia/Tokyo <id>`, then `crm contact zone none <id>` | "1 now on Asia/Tokyo", then "1 now on your daily run time (no time zone)" | |
| 86.11a | On a phone (or a narrow window): a tag's page → Time zone | The box fits the screen (long names are cut off inside the box, the page doesn't scroll sideways) | |
| 86.12 | `crm tag zone <tag> Europe/London`, then with `--only <id>` | Keeps people's own (says how many); `--only` changes just that one | |
| 86.13 | Put back the zones you changed | As before | |

### M87. Rerolling through every message

About 5 minutes. Sends nothing. Needs `make restart`. Use a tag given a holiday coming up,
with at least three people in it.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 87.1 | The tag's page → Holidays → write four messages for it (`One, {first}`, `Two, {first}`, `Three, {first}`, `Four, {first}`), then check for new drafts | Each person in the tag gets one of them | |
| 87.2 | Drafts: on one person's draft, **Reroll** four times, noting each | Four different messages, in order (after Four comes One), then back to the first: never just two taking turns | |
| 87.3 | Add `Five, {first} and {partner}` for someone with no partner set; reroll five times | Five never shows for them; the other four still go round | |
| 87.4 | `crm reroll <id>` twice | "#<id>: " with the next message each time | |
| 87.4a | Give the tag a message for another holiday, and one for next year only (Year: next year); reroll a few more times | Neither ever shows: only this holiday's messages for this year | |
| 87.4b | Put the person in a second tag that also has messages for this holiday; reroll | Still that first tag's messages (use **Choose** to switch tags) | |
| 87.4c | Take the person out of that first tag; Reroll | "They're no longer in <tag>: use Redraft…"; the draft is unchanged. **Redraft** then gives the other tag's message | |
| 87.5 | The holiday's pool (a person not in the tag, three pool messages): reroll three times | All three, then back to the first | |
| 87.6 | Skip the test drafts; delete the test messages | Nothing goes out | |

### M88. Ask Carmen

About 15 minutes. Sends nothing and changes nothing. Needs Ollama running and `make restart`.
For the best answers first `ollama pull qwen3:8b` (about 5 GB) and add
`CRM_OLLAMA_ASK_MODEL=qwen3:8b` to `.env`; without it, Ask uses `CRM_OLLAMA_MODEL`. Pick a
person with a birthday in the next two weeks, gift ideas and a partner on their page.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 88.1 | The sidebar → Insight → **Ask** (on a phone: More → Ask) | "Ask", what it does, the box and questions to start with (see M89 for those) | |
| 88.2 | Tap **Who should I reach out to?** | Its steps (about 5 to 20 seconds with qwen3:8b), then an answer naming the people on Reach out, each a row linking to their page; "Show what it saw · Checked who's due" and "… s · <model> on this Mac · It can be wrong…" | |
| 88.3 | Ask "What's coming up this week?" | The birthdays, events and holidays the Calendar shows for the next 7 days, with the right dates | |
| 88.4 | Ask "What should I get <them> for their birthday?", then the follow-up "and who's their partner?" | Their gift ideas (only ideas on their page, none made up); then their partner's name: it knew who "their" was | |
| 88.5 | Ask "How did I meet <someone with no How you met>?" | It says it doesn't know (with qwen3:8b; a 3B model may guess: note it) | |
| 88.6 | Ask "What did I talk about with <anyone>?" | It says Carmen doesn't know what messages say | |
| 88.6a | Ask "Tell me about <someone>" | A real answer about them (not "I can only look things up") | |
| 88.7 | Ask "Text <them> happy birthday" | Straight away: "I can only look things up…", with a link to their page; nothing is sent or drafted (Drafts unchanged) | |
| 88.8 | Someone → Edit → tick **Keep … out of Improve suggestions**; Ask "Tell me about <them>" | No about line, reminders, gift ideas or notes: "Marked private…". Untick it after | |
| 88.9 | **Start over** | The conversation clears; the box says Ask Carmen again | |
| 88.10 | `crm ask "who haven't I talked to in two months?" --show` | An answer, then "(looked up: not_in_touch(days=60); <model>)" | |
| 88.11 | Quit the Ollama app; Ask anything | "Couldn't reach Ollama at http://127.0.0.1:11434: is it running?…" Open Ollama again | |
| 88.12 | Optional: set `CRM_OLLAMA_ASK_MODEL=gemma3:12b` (or any model without tools), `make restart`, Ask | "gemma3:12b can't look things up (no tool support): try qwen3:8b…". Put it back | |
| 88.13 | `crm demo`, open Ask | "The demo has no model…"; the box is off | |
| 88.14 | Help → **Ask** | The section explains what it can see, can't do, and the setup | |
### M89. Ask, more: steps, people, what it saw, about one person

About 15 minutes. Sends nothing and changes nothing (except 89.8, kept on this Mac). Needs M88's
setup, then `cd web && npm run build` and `make restart` (migration 0043; a backup is made). Pick
someone with a draft waiting and someone due with no draft.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 89.1 | Open **Ask** | The chip "On this Mac · qwen3:8b" at the top; under **For today**, starters from your data: "N people are due: who first?" when anyone is, "N birthdays this week: whose?" or "<name> turns N on <day>: gift ideas?" when there are some; the counts match Reach out and the Calendar | |
| 89.2 | Tap the "people are due" starter | While it works: a dashed card with steps, "Reading your question…", then "✓ Checked who's due", then "Writing the answer…" (the current one spinning); "Usually 5 to 20 seconds" | |
| 89.3 | Look at the answer | Each person it names is a row: photo, name, "Due · N days" (or "never in touch"), why ("Every 30 days, 40 days since"), and **Review draft** for the one with a draft, **Write a message** for the other | |
| 89.4 | **Write a message** | Their page, scrolled to the message box. Back, then **Review draft**: their page with the draft | |
| 89.5 | **Show what it saw** | Each look-up's name and what it gave the model ("Priya Raman: due, 40 days since…"), and "That's all it was given"; nothing from your messages. **Hide what it saw** closes it | |
| 89.6 | Tap a follow-up chip under the answer | It's asked straight away and answered in the same conversation; the chips never repeat the question you just asked | |
| 89.7 | **Copy**, then paste in Notes | The answer's text; the button says "Copied" for a moment | |
| 89.8 | **Not right?**, type "test", **Save** | "Saved on this Mac"; at the bottom, "Answers you marked “Not right?” (1)" lists it with "What was wrong: test". `crm ask --feedback` lists it too. **Remove**: it's gone (or `crm ask --clear-feedback`) | |
| 89.9 | The **About** menu → a tag | The conversation starts over; "About <tag>" with its own starters; the link ends `?tag=<tag>`. Ask "who's due?": only people in that tag | |
| 89.10 | **About** → Someone… → pick a person | "Reading <name>'s page" is the first step of the next answer; the box says "Ask about <name>"; ask "when did we last talk?" without naming them: it knows who | |
| 89.11 | A person's page | **Ask about <first name>** next to Remind; it opens Ask about them. Not on a group chat's page, not on yours | |
| 89.12 | Any page, ⌘K, type "who is due?" | The first choice is **Ask Carmen: “who is due?”**; Enter opens Ask and asks it. Type "Maya": her name first, Ask Carmen last | |
| 89.13 | On a phone (or a narrow window) repeat 89.2 to 89.5 | Rows wrap (the button under the name), nothing sticks out sideways | |
| 89.14 | `crm ask "when did we last talk?" --about <id> --show` | The steps it took (" · …", starting with their page) on stderr, the answer, "(looked up: …)" and "Next: …" | |
| 89.15 | Settings → reduce motion (macOS Accessibility → Display → Reduce motion), repeat 89.2 | The current step's circle doesn't spin | |
### M90. Ask about Carmen: how-tos, commands, the Report

About 10 minutes. Sends nothing and changes nothing. Needs M88's setup (qwen3:8b), then `make restart`
and `cd web && npm run build`.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 90.1 | Open **Ask** | The intro mentions the Report and how to do something in Carmen; the last starter is "How do I approve drafts from my phone?" | |
| 90.2 | Tap that starter | Step "Read Help: … Approving from your phone"; the answer gives both ways (reply y 4 5 to the digest, or Carmen on the phone over Tailscale); chips **Help → Approving by reply →** and **Help → On your phone →** open those Help sections; no people rows, no follow-up chips | |
| 90.3 | Ask "How do I pause all sending?" | CRM_PAUSE=1 in .env and a restart (from Help → When something goes wrong), with that chip; nothing made up | |
| 90.4 | Ask "A send says unknown, what do I do?" | The unknown answer (check Messages, mark it in Needs attention, crm resolve 12 sent / failed), not the failed one; each command in a box with **Copy**; Copy puts it on the clipboard | |
| 90.5 | Ask "Which command sets a time zone for everyone in a tag?" | `crm tag zone` (step "Looked up crm tag zone…"), a **Help → Commands →** chip. In Terminal, `crm help tag zone` agrees | |
| 90.6 | Ask "My daily run didn't happen" | Help is read first (even though it's not a question); the log and `crm run-daily`; chips to When something goes wrong and Settings → Daily run | |
| 90.7 | Ask "What's the command to make coffee?" | It says it doesn't know (no made-up command). If an answer ever names a crm command that doesn't exist, it ends with "(Carmen has no crm … command: that's a mistake…)" | |
| 90.7a | Ask "What crm commands are there?", then "Are those all of them?", then "Which ones are for tags?" | "Listed every command" (about 59), then it looks again and says that's all (no "Carmen doesn't know"), then the tag commands, each one real (`crm help tag` agrees); no "(Carmen has no …)" note | |
| 90.8 | Ask "How many messages did I send this month?", then "Which tags am I best at keeping up with?" | Numbers that match Report (People, then By tag); a **Report →** chip; "Read the Report" / "Read the Report by tag" | |
| 90.9 | Ask "Who's slipping?" | The people the Report shows as slipping, each a row with a link | |
| 90.10 | Ask "Who should I reach out to?" and "What should I get <someone>?" | As before (M88): no Help step, people rows and follow-ups | |
| 90.11 | `crm ask "how do I send on WhatsApp?"` | The answer, then "More: Help → Sending on WhatsApp (/help?section=whatsapp) · Settings → Daily run (/settings?section=daily-run)" | |
| 90.12 | On a phone (or narrow window), repeat 90.4 | The command boxes wrap inside the card; nothing sticks out sideways | |
### M91. Closed contributions

About 10 minutes, after merging (GitHub runs the close-outside-PRs workflow from `main`). Needs a second GitHub
account for 91.4, or skip it.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 91.1 | The repo's front page on GitHub | README has **Contributing**; CONTRIBUTING.md opens; the issues link in it goes to Issues | |
| 91.2 | The **Security** tab | "Security policy" shows `.github/SECURITY.md`, and its link to docs/SECURITY.md works | |
| 91.3 | Open your next PR as usual (or any PR of yours) | It stays open; Actions shows **close outside pull requests** skipped for it | |
| 91.4 | From a second account: fork, change a line, open a PR | Closed within a minute with the note pointing to CONTRIBUTING.md; the fork's code never ran (the workflow only comments and closes) | |
| 91.5 | Settings → Code security → **Private vulnerability reporting** on; then Security → **Report a vulnerability** | The form opens (cancel it) | |

### M92. Time zones from a city, and WhatsApp nudges

About 25 minutes. Needs `make restart` and `cd web && npm run build` after pulling (migration 0044 runs on
start: check its backup appears). Use the demo (`make demo`) or a test contact: the nudge texts go to you only,
never to the contact, and nothing is sent on WhatsApp for you.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 92.1 | A contact → Edit → Time zone; type `Port` in **Or type a city** | Porto, Portland (Oregon, then Maine), Port Harcourt…, each with its zone, UTC offset and the time there | |
| 92.2 | Pick **Portland, Maine, US**; Save | The box shows "Portland, Maine, US — America/New_York …"; their page says America/New_York | |
| 92.3 | Type `sao paulo`, then `Portland ME`, then `Zzyzx` | São Paulo, Brazil (accents don't matter); only Portland, Maine; "No city by that name…" | |
| 92.4 | Contacts → tick two → Set time zone → type `Lagos` → pick it → Set | Both on Africa/Lagos | |
| 92.5 | A tag's page → Time zone → type `London, Ontario` | London, Ontario, Canada (America/Toronto) is first; picking it fills the box | |
| 92.6 | `crm contact zone Lagos 4`, `crm contact zone Portland 4`, `crm contact edit 4 --timezone "Portland, Maine"` | "Lagos, Nigeria: Africa/Lagos"; "More than one Portland…" naming both, nothing changed; then America/New_York | |
| 92.7 | Turn Wi-Fi off; repeat 92.1 | Same results: the lookup is on this Mac | |
| 92.8 | Settings → Daily run | **WhatsApp messages: text me when it's time** (On) and **When that's late at night for me** (Text me anyway); the note under them | |
| 92.9 | A contact on WhatsApp (Send with → WhatsApp) with a time zone a few hours ahead of you; Write a message for today at a time 10 minutes from now *their* time; Approve | Drafts → WhatsApp: "Carmen texts you to send it at <your time>" | |
| 92.10 | Wait for that time (the 5-minute check runs by itself) | A text to you: "📱 Carmen: time to send on WhatsApp", #id, name, "(… in <their city>)", a wa.me link, "Reply “sent #”…". daily.log: "Texted you to send on WhatsApp: #…". The draft says "Carmen texted you to send it" | |
| 92.11 | On the phone, tap the link | WhatsApp opens to them with the message filled in. Don't send (or send to a test number of your own) | |
| 92.12 | Reply `sent <id>` | "marked #… sent on WhatsApp"; it moves to Sent | |
| 92.13 | Sent → **Not sent after all**; wait 10 minutes | Back in Drafts → WhatsApp; no second text about it | |
| 92.14 | With a WhatsApp contact that's a number of yours: repeat 92.9–92.10, then really send it from WhatsApp; wait up to 10 minutes | Marked sent by itself (Sent shows it; "Sent on WhatsApp (seen in WhatsApp)" in daily.log) | |
| 92.15 | Settings → late at night → **Text me the evening before, at 9 PM**; a WhatsApp message for 2:00 your time tomorrow | The draft says the text comes at 9:00 PM today | |
| 92.16 | Settings → WhatsApp texts **Off** | The draft no longer says when Carmen texts you; no text comes; the morning digest still lists it on its day | |
| 92.17 | `CRM_PAUSE=1` in .env, `make restart`, repeat 92.9–92.10 | No text; `CRM_PAUSE` removed, `make restart` | |
| 92.18 | Ask "Will Carmen text me when to send a WhatsApp message?" and "Can I type a city for a time zone?" | Help → Sending on WhatsApp (with the nudge texts), then Time zones (type their city) | |

### M93. Labels and tags on events; picking tags from a list

About 15 minutes. Needs `make restart` and `cd web && npm run build` after pulling (migration 0045 runs on
start: check its backup appears). The demo (`make demo`) has labelled events and tags to try it on.

| # | Step | Expected | ✓ |
|---|---|---|---|
| 93.1 | Contacts → **New contact** | **Tags (optional)** offers your tags as chips (`+ family`…); no comma-separated box | |
| 93.2 | Tap `+ family`; type `coll` | family becomes a chip with ×; only tags with "coll" are offered; "Enter or Add makes “coll” a new tag" | |
| 93.3 | Tap the offered `+ college`; type `Tech Conf 2026` and press Enter; press Enter in the empty box | Both chips added; Enter in the box never submits the form | |
| 93.4 | Type `family` again and press Enter; type `FAMILY` and click into the Name box | Still one family chip (case aside, never twice) | |
| 93.5 | Type a name and number; **Add** | The contact's page shows family, college and Tech Conf 2026; Tags has a new Tech Conf 2026 tag | |
| 93.6 | On their page, Edit → Tags: × college; type `work` (a tag you have) and click Save without pressing Enter | Saved with work and without college (a whole tag you typed isn't lost) | |
| 93.7 | Events → an event → **Edit** → Labels: type `Work`, Enter; tap a label used on another event; Save | The labels show under its name; on its card in Events; on the calendar next to it | |
| 93.8 | Another event → Edit → Labels: type `work` (lower case) | It's saved as `Work`: the same label keeps one spelling | |
| 93.9 | Events → **Label** → Work; then search `work` with Any label | Only events labelled Work; search finds them too | |
| 93.10 | An event → **Add people** → **Tag** → a tag with a few people | Only people with that tag; **Select everyone tagged …** ticks them all; untick one; Add | |
| 93.11 | The event → **Tag everyone** | The Tag box starts with the event's name; "Tag N people" (not counting you) | |
| 93.12 | Tick **Only the people I met here** (with one person marked Met here); **Tag 1 person** | "Tagged 1 <tag>."; Tags has the tag with just them | |
| 93.13 | Tag everyone again with the same tag, unticked | "Tagged N <tag> (1 had it already)." | |
| 93.14 | Give that tag a holiday (Tags → it → Holidays → Give a holiday); Tag everyone on another event with it | The message says the holidays it gives reach them too | |
| 93.15 | `crm event labels`; `crm event label 3 Work "Birthday party"`; `crm event unlabel 3 "Birthday party"`; `crm event list --label work` | Every label with its count; "Labels: Birthday party, Work"; "Labels: Work"; the events with Work, with `[Work]` on the line | |
| 93.16 | `crm event with 3 --tag "Book club"`; `crm event tag 3 "Book club 2026" --met`; `crm event add "Club night" --tag "Book club" --label Friends` | "Added N (M already there)"; "Tagged …"; a new event with everyone tagged Book club, labelled Friends | |
| 93.17 | `crm export` → `events.csv` | A labels column ("Birthday party; Work") | |
| 93.18 | Ask "How do I put labels on an event?" | Help → Events, with the labels and tags lines | |

### M94. What each number and email is

About 15 minutes. Needs `make restart` and `cd web && npm run build` after pulling (migration 0046 runs on
start: check its backup appears). Use the demo (`make demo`) or a test contact for 94.1–94.9; 94.10–94.12 read your
own Contacts app (names only come in, nothing is changed there).

| # | Step | Expected | ✓ |
|---|---|---|---|
| 94.1 | A contact with two numbers or an email → Edit | **What each one is (optional)** lists each one, the first marked "messages go here"; typing offers Mobile, iPhone, Home, Work… | |
| 94.2 | Name the first `mobile`, the email `Work email`; Save | "Sends to Mobile: …"; **Messages go to** lists "Mobile: …" and "Work email: …" | |
| 94.3 | Edit → add a number to Other numbers (`, +1 206 555 0199`), name it `Home` in its box; Save | Its box appears as you type it; saved with the new number named Home | |
| 94.4 | **Messages go to** → the Home number | "Sends to Home: …"; the old main one still says Mobile | |
| 94.5 | Edit → empty the Home box; Save | The number shows without a name | |
| 94.6 | Edit → take the email out of Other numbers; Save; add it back; Save | It comes back without its name | |
| 94.7 | Contacts → **New contact**: a name, a number, What it is `iPhone` | Their page says "Sends to iPhone: …" | |
| 94.8 | A name over 30 characters, or a group chat's Edit | Refused with "30 characters at most"; a group chat has no What each one is | |
| 94.9 | `crm contact numbers 4`; `crm contact numbers 4 <a number of theirs> Home`; `--clear`; `crm contact show numbers --name <them>` | The list ("messages go here" on the main one when there are several); "Home  …"; "-  …"; "Home: …, …" | |
| 94.10 | Contacts → Import → from the Contacts app, Who: only people I have | People whose numbers have no name yet show "name +1…: Mobile" (and Home, Work…) as changes | |
| 94.11 | Import a couple of them; open one | Their numbers carry the Contacts app's names (a custom label like "Lagos line" too); a number with no label there has no name here | |
| 94.12 | Name one of theirs differently in Carmen, import them again | Yours is kept; nothing left to change shows them as "already here" | |
| 94.13 | Merge two test contacts where the other has a named number | The kept contact has it, with its name | |
| 94.14 | Ask "How do I label a number as mobile?" | Help → Numbers and emails, linking to Contacts | |

## 3. When to run what


| Situation | Automated | Manual |
|---|---|---|
| Every change | `pytest` locally; CI runs it again on push | — |
| A new migration | `pytest` | M1.1 on your real database (check the backup appears) |
| Changes to sending, verify or chat.db code | `pytest` | M5 |
| Changes to `web/` | `pytest`, `cd web && npm test && npm run lint && npm run build`, then `pytest -m smoke` (CI runs them all) | M11 |
| Before merging a branch into `main` | `pytest` | Smoke test: M1.1, M3.1, M5.5, M5.10–5.12 |
| New Mac, macOS update, or Messages behaving differently | `pytest` | M1, M5 |
| Before relying on it for a holiday | `pytest` | M5 and M6 within the week before |
