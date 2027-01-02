# Guide

[README](../README.md) · [Commands](COMMANDS.md) · [Guide](GUIDE.md) · [Security](SECURITY.md) · [Changelog](../CHANGELOG.md)

How the app runs day to day: the daily run and replying to its digest, the web app, the menu
bar icon, the local API, and backups.

## The daily run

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

### Turning reach-out reminders off

Reach-out reminders ("it's been a while with …": past someone's interval, or well past your
usual rhythm with them) are on by default. To have fewer of them:

- **Everyone:** Settings → Reach-out reminders → Off (`crm settings set reach_out off`).
- **A tag's people,** e.g. coworkers: untick "Reach-out reminders" on the tag's page
  (`crm tag edit coworkers --no-reach-out`). If someone has that tag and another one, off wins.
- **One person:** their page → Keep in touch → Off (`crm contact edit 4 --every never`).

Giving someone **their own interval** keeps their reminders on even when their tag is off:
that's how you say "this one matters". Your own follow-up reminders (`remind`) are never
affected.

### A holiday's own send time

Most messages go at your daily run time. A holiday can have its own time instead, for the
ones where the moment matters: New Year's at midnight, say. On the holiday's page, Edit →
**Send at** (or `crm holiday edit "New Year" --send-at midnight`). Its messages then go at
that time on the day, in each person's time zone if they have one, even late at night.

Your Mac has to be awake then. If it might be asleep, the holiday's page (and `crm holiday
show`) gives a one-off command that wakes it 5 minutes before: `sudo pmset schedule wake
"12/31/2026 23:55:00"`. You run it yourself, once, with your password; Carmen never
runs `sudo`, and waking doesn't unlock the Mac. A laptop with its lid closed may not wake.
If the time is missed by more than 3 hours, the message goes at the next daily run instead.

### What the texted digest looks like

Spaced out for a phone, with dates in your date format (Settings), and the reply commands
once at the bottom (only the ones that fit what's in it):

```
📬 Carmen · Fri, Dec 4

✏️ New drafts to review (2)

#12 Maya Chen · Birthday · Sun, Dec 6
“Happy birthday, Maya! Hope it's a great one 🎉”

#13 Jordan Lee · Christmas · Fri, Dec 25
“Merry Christmas, Jordan!”

⏰ Reminders
• Maya Chen: ask about the job (today) · reminder 3

Reply in this chat:
y # to approve · edit # <text> to change · skip # to skip
done # when a reminder's done · snooze # to push it back a week · called #
note Name: … · remind Name: 2w …
For lists, text: drafts · reminders · due · help
```

`crm run-daily` in Terminal still prints the denser version.

### Replying to the digest

When the digest is texted to you (`CRM_MY_HANDLE`), reply to
it from your phone **in the same conversation the digest arrived in**: the app reads only
that chat, so a message to another number or email of yours (easy to do when picking
yourself by a nickname in Messages) is never seen. One command per line; several on a line
work with semicolons (`y 4 5; skip 6`), but put `edit`, `note` and `remind` last, since
their text runs to the end of the line:

| Reply | Does |
|---|---|
| `y 4 5` (or `yes`, `ok`) | approve drafts #4 and #5 |
| `y all` | approve every draft the latest digest listed |
| `skip 6` (or `n`) | skip draft #6 |
| `edit 4 Happy birthday!!` | change draft #4's text. It goes back to draft and the confirmation shows the new text; `y 4` then approves exactly that |
| `note Maya: started a new job` | a note for Maya: a name (or nickname) and a colon, or their number (`note 7 …`). Two Mayas: it asks for the number |
| `drafts` / `reminders` / `due` / `help` | text you back a list: drafts waiting (then `y #` approves them), open reminders, who's due a message, or the commands |
| `remind Maya: 2w ask about the job` | a follow-up reminder: `3d`, `2w`, `1m`, `tomorrow`, `fri`, `jan 15`, `12/20`, `2027-01-15` |
| `done 3` | mark reminder 3 done |
| `snooze 4` / `snooze 4 2w` | no reach-out reminder for #4 for a week / two weeks |
| `called 4` / `saw 4` | log a call / a catch-up in person |
| `sent 7` | you sent message #7 on WhatsApp (one-tap send) |
| `archive 4` / `keep 4` | the monthly tidy-up: archive #4, or keep them (only people it suggested) |

Within 15 minutes you get a `Carmen: ...` text saying what was done (`crm replies` applies
them right away; `crm replies --list` shows what replies did). A draft is only approved
if a digest in the last week showed it and its text hasn't changed since; edited drafts
need the app. Messages that aren't commands are ignored.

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
make restart   # after merging a PR: pull, rebuild, restart the app and the menu bar icon
make status    # is it running, which version, the menu bar icon and the daily job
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
- **What `make restart` does**, in order:
  1. Gets the latest from GitHub (`git pull --ff-only`), but only on `main`. On another
     branch, offline, or with local changes in the way, it says so and restarts with
     what's there. `SKIP_PULL=1 make restart` skips this step.
  2. `make down`, then `make up` (sync, rebuild, start). A database upgrade happens
     here if the new code has one, with a backup first.
  3. Restarts the menu bar icon so it runs the new code, if you installed it with
     `make menubar`. It doesn't install it if you haven't.
  4. Checks that the daily job still runs this folder's code on its own Python. It picks
     up new code by itself on its next 5-minute check. If a new dependency means it
     needs `ops/install-daily.sh` again, it says so.
  5. Prints the version now running, e.g. `Now running: 3bf481a Merge pull request #29`.

Run `crm open` (or click the menu bar icon) and the app opens already logged in. You can
also open http://127.0.0.1:8765/app/ and paste `crm api-token`. Either way you stay logged
in for 30 days, through restarts. So far it has:

- **The menu** down the left: Today, Drafts and Reach out (with how many drafts wait
  and how many people and reminders are due), then People (Contacts, Connections, Tags),
  Dates (Calendar, Events, Holidays) and Insight (Report); Settings, Help, Log out and the
  Dry run / Sending paused pill at the bottom. **Find someone** (or ⌘K, Ctrl K elsewhere)
  jumps to anyone, a group chat or a page as you type. On a phone the menu is a bar along
  the bottom: Today, Drafts, People, Calendar and **More** for the rest.
- **Long lists** (over 10) come in pages: **Show** 10, 25, 50, 100 or All per page (remembered
  for each list), **Prev** and **Next**, and from three pages up **« First** and **Last »**.
- **Today:** four counts at the top (drafts to review, reminders due, people to reach
  out to, dates this week; each opens its page), then **Needs you**: the next three drafts
  to approve, edit or skip right there, and reminders due. Beside it: what's on today,
  the coming week, and who it's been longest since.
- **Drafts:** tabs for To review, Approved, Needs attention (failed / unknown), Sent and
  Skipped. Each draft can be approved, edited, redrafted, rerolled (pool or tag), switched to
  another tag's message, skipped or unskipped; an unknown send can be marked sent or not.
  Approved messages due today have **Send now**. On a wide window the list is on the
  left and the one you pick opens beside it: ↑↓ (or J K) to move, **A** to approve, **S**
  to skip.
- **Bulk approve / skip** by holiday, tag and source, always with a preview first.
- **Check for new drafts** (the same as `crm plan`).
- **Contacts:** a table of everyone: photo, name and a line about them, tags, last in
  touch, their **rhythm** (Slipping, On rhythm, Snoozed or No rhythm) and messages over the
  last 7 or 30 days or 3, 6 or 12 months. Search (names, numbers, notes, tags), show People,
  Group chats or Everyone, filter by tag, and click Name, Last in touch or Messages to sort.
  Tick people (or the box at the top for everyone shown) and a bar appears along the
  bottom: **Add a tag**, **Take a tag off**, **Set how often to reach out** (or go by their
  tags, or never), or **Put in a circle**. On a phone the table keeps the name, the rhythm
  and last in touch. Adding a
  group chat lists your Messages group chats (searchable by name, member or number);
  pick one and its id and name are filled in.
- **A contact's page:** who they are stays down the left (photo, about, tags, **Message /
  Note / Remind**, their rhythm, details, keep in touch, Edit, Merge, Archive), beside five
  tabs: **Overview** (waiting to send, write a message, notes, reminders and how you met),
  **Activity**, **Timeline**, **Messages & dates** (occasions and their messages) and **People & gifts**
  (family, gift ideas, connections). Edit their details and tags (tap one of your tags to
  add it, or type a new one; New contact works the same way), add, edit and remove
  occasions, see what's waiting to send and their history, and **Write a message**: save it as a draft,
  approve it for a later date, or send it now. Every send shows the exact text and asks
  first, and the menu says when sending is paused or in dry run.
  Their personal holiday messages are listed and written there too.
- **Calendar:** the month (or a week) with ‹ › and **Today**; birthdays, anniversaries and
  other dates, holidays, events, messages going out, reminders and who's due, each kind a
  pill you can turn off. Click an item to open it (an event, a holiday, the person), or a
  day for everything on it: beside the month on a wide window, below it otherwise. A busy
  day scrolls inside its square, and the list beside the month scrolls too.
- **Holidays:** the ones in the next two months are cards (who gets them, how many days
  ahead they're drafted, when they go, the greeting); the rest of the year is a table
  below. Add one (same date every year, a weekday
  rule, or a date per year); on its page, edit the name, greeting, days ahead and date
  rule, add or remove listed dates, give it to tags, exclude or include people, see who
  gets it, and write its messages (personal, tag, pool) or import a pool.
- **Tags:** a card for each tag: a few of its people, how often to reach out (or Off),
  who's slipping, messages in the last 30 days and the holidays it gives. Its page has
  three tabs: **Members** (how often to reach out, who in it is due now, and adding and
  removing people), **Holidays** (the holidays it gives: **Give a holiday** or × to take
  one back, and its holiday messages, written only for those holidays) and **Report** (its
  own numbers over 3, 6 or 12 months: who you're in touch with, messages month by month,
  the usual gap, who's slipping, and each member, with a page size like any list). Rename or delete it at the top. Create
  one with its first members.
- **Reach out:** who's past how often you want to talk, most overdue first. Each person
  has a bar: the line is their interval (or their usual gap, when that's what they're
  past), the bar how long it's been. **Write** opens their page at the message box;
  **Called**, **Saw them** and **Snooze a week** are beside it. Your reminders, how many
  people have no rhythm yet, and recent notes sit on the right.

  **Only in touch around holidays?** Someone whose days in touch over the last year were
  nearly all (80% or more) within 2 days of a holiday (any on the Holidays page, including
  ones you add) or their own birthday or anniversary, across at least 2 of them, is nudged
  in between: once it's been 90 days, but not in the 2 weeks before one of those (you'll
  likely be in touch then anyway). Their row says why ("Only in touch around Christmas, New
  Year and their birthday: 4 of 4 days this year"), and so does Keep in touch on their page
  before they're due. For them this replaces the usual rhythm, which a few holiday texts
  would get wrong ("usually every 6 days"). Snooze, Off and tags with reminders off still apply.
- **Editing a written message** lists the unsent drafts that still use the old wording,
  with a **Redraft them** button (the terminal prints the matching `crm redraft` ids).
- **Report:** **People**, **By tag** or **Compare** at the top, with the period (3 to 24
  months) and, for People, a tag. People opens with four tiles (in touch, slipping, how
  often you start, messages a month), then the month-by-month chart beside Messages or
  WhatsApp (and calls, when this Mac has call history), then everyone, longest silence
  first; click any column header to sort by it (again to reverse). The table has
  messages sent and received, months in touch, a monthly trend, each person's usual
  rhythm, last in touch with a **slipping** marker. **By tag** has the median gap and
  who's slipping for each tag. Each contact's page says their rhythm ("usually every
  9 days; it's been 30 days") above a 12-month activity chart (with a table view).
  **Compare** puts up to 3 people or group chats as lines, messages or calls a month
  (each keeps its colour while you change the others; a contact's Activity tab has a
  **Compare … with others** link). The By tag view ranks tags by messages in bars; someone
  with two tags counts in both, so they don't add up to your total. Every chart has
  **As a table**.
- **Conversation patterns** on each contact's page: who starts conversations, typical
  reply time each way, messages by hour and weekday, kinds of messages (photos, links,
  reactions, ...), sent vs received, a plain summary, and **Describe with Ollama** when a
  local model is set up. Report has a **You start** column.
- **Import contacts:** Contacts → Import from Contacts (.vcf): choose an exported vCard
  file, narrow it (name, birthday, messaged recently), untick anyone, add tags, import.
  What each number and email is (Mobile, Home, Work) comes in too; for someone you
  already have, it only names numbers of theirs that have no name yet.
- **Settings** (bottom of the menu): its sections are listed down the left (along the top on
  a phone) and shown one at a time: Appearance (theme, accent colour, font, text size), Dates
  and times, Lists, Reach-out reminders, Daily run, Phone, Export (your contacts as a .vcf),
  Tidy-up, Clean up and Start over. Links elsewhere open the right section.
- **Help** (bottom of the menu, sections down the left like Settings, one at a time): how a message goes from draft to sent, each page, approving by
  reply, the menu bar icon, privacy, what to do when something goes wrong, and the
  commands used most.

Working on the UI: run `crm serve`, then `cd web && npm run dev` and open
http://127.0.0.1:5173/app/ for hot reload. `npm run lint` checks the code and `npm test`
runs the web app's tests (Vitest; `npx vitest` re-runs them on every save).

### Events and the timeline

**Events** (the menu, or `crm event`) are the parties, dinners and weddings you go to: the
day, where, a description (what it was, who else came, what you talked about; shown on
its page and its card in the list), and who was there. On an event's page tick **Met here** for people
you met there, and add a line about anyone ("talked about her new job"). A future event is
fine too: its page says **Who's going** (and "Meeting them there") until the day has
passed, then **Who was there**. Give it a start and end time if you like; the calendar
shows it. Being at a past event with someone counts as being in touch, the same as a
logged catch-up, so their reach-out reminder waits. The Events page shows them as cards,
**Coming up** (soonest first) or **Past** (newest first), each with a few faces.

**Labels and tags.** Give an event **labels** of its own (Work, Family, Wedding; in New
event or Edit, or `crm event label 3 Work`): tap one you've used before or type a new one.
They show on its card, page and the calendar, **Label** on the Events page shows only
those, and search finds them. Labels aren't contact tags and do nothing for the people
there. Tags work with events the other way round. In **Add people** (or New event), pick a
**Tag** and **Select everyone tagged …** to add everyone with it (untick anyone who isn't
coming; `crm event with 3 --tag "Book club"` adds them all; group chats, you and archived
people are left out). **Tag everyone** on an event gives everyone there (or **only the
people you met there**) a contact tag, made if new and named after the event to start
("Tech Conf 2026"), so the crowd becomes one you can message, keep up with or give a
holiday (`crm event tag 3 "Tech Conf 2026" --met`). You're left out.

**Import from Calendar** (the Events page, or `crm event import`) reads the events in
this Mac's Calendar app that start between two days (30 days back to 30 ahead to start
with; about half a minute for two months). It shows each one with its time, place and
calendar, and which attendees are your contacts (by email, or the only contact with that
name). Turn calendars off (Birthdays, Holidays…; remembered on that browser), tick what
you want and **Import**. Each comes in once: an event already imported is marked, never
added twice (a repeating event comes in once for each day it's in the range asked). Its
notes are never read. Add anyone who isn't matched on the event's page afterwards.

**Message after:** add one on the event's page ("So good to see you at {event}, {first}!";
also `{last}` and `{name}`), and the day after the event the daily run drafts it for
everyone there, labelled "After <event>". Approve, change or skip each one in Drafts like
any other message. Each person's status shows next to their name on the event. Someone
added later gets theirs at the next run (or **Draft now**); taking them off, removing the
message or deleting the event drops drafts that haven't gone out. You aren't sent one.

Each person's **Timeline** tab (`crm timeline 4`) puts everything about them in one list,
newest first: events, messages Carmen sent or skipped, notes, catch-ups, calls, how much
you texted each month (counts only), gifts given, reminders done, milestones (when you met
too) and when they were added. Click a type to hide it (remembered on that browser), or search.

**How you met** (on Overview, `crm connect met 7 --where UW --when 2019`): where, when (a
year, a month or the day, as much as you remember), who introduced you if anyone, and
anything else. With the whole date, **Make it an event**: you give it a name ("Orientation
week") and a description (the note is filled in to start), and it's added on that day, at
that place, with them marked as met there. Add **who else was there**: people the
description names are offered to add with one click (nobody's added just for being
mentioned), or pick from everyone (`--make-event "Orientation week" --about "…" --with 4 9`); it
then shows on the timeline as that
event. Who introduced you is the same as **Met through** on Connections.

### Placeholders in messages

A holiday message (personal, tag or pool) and an occasion's template can use:

| Placeholder | Becomes | From |
|---|---|---|
| `{first}` `{last}` `{name}` | Maya · Chen · Maya Chen | their name (a nickname wins for `{first}`) |
| `{label}` `{greeting}` | Christmas · Merry Christmas | the occasion or holiday |
| `{years}` `{nth}` | 30 · 30th | the birth or wedding year, on a birthday or anniversary |
| `{partner}` | Sam | Family: their partner's first name (two: "Sam and Lee") |
| `{kids}` | Ava, Leo and Mia | Family: their children's first names |
| `{age}` | 29 | their age that day, from their birthday's year |
| `{years_known}` | 7 | whole years since you met (How you met: when) |
| `{met_at}` | UW | where you met (How you met: where, or the event's place) |
| `{term}` | bro | what you call them (their page → Edit → What you call them, or a tag's page for everyone in it); with several, a different one on different days |

"Merry Christmas, {first}, {partner} and {kids}!" becomes "Merry Christmas, Maya, Sam and
Ava, Leo and Mia!". **Nobody gets a blank:** a message that needs something they don't have
isn't used for them. A pool picks one of its other messages; a personal or tag message, or
a pool where nothing fits, falls back to the default greeting, and the draft says what's
missing ("…needs {partner}, which isn't known for them"). Add it (Family, the birthday's
year, How you met) and **Redraft**. All of it comes from what you've put in Carmen, never
from your messages.

**What you call them** is set by you, never guessed from a name: up to five words per
person ("bro", or "sis, queen"), on their page under Edit, or for everyone in a tag on the
tag's page (**What you call them → Call everyone in …**, or `crm tag call brothers bro`).
**If they have their own** says what happens to people who already have words: **Keep
theirs** (the default), **Add to theirs** (`--add`: "bro, king" + "fam" becomes "bro, king,
fam", no repeats; anyone it would take past 5 words is left as they are, and named) or
**Replace theirs** (`--replace`). To call only some of them, tick them in Members first: the
box becomes **Call the N ticked people**, and they get it even if they had their own
(Replace theirs, or Add to theirs; `crm tag call family sis --only 4 9`). A group chat can have one too ("fam"). Improve's Personalize is
told it, so its suggestions use your word rather than inventing a nickname.

### A tag's own pool

A tag can have **several messages for a holiday**, for variety: write another one for the
same tag (on the holiday's page, or **Write one** on the tag's page). Each person in the tag
gets one, picked like the holiday's pool: the one they've gone longest without (so a
different one each year until they've had them all), then one fewer people in their tags
are getting this year, so people in the tag mostly get different ones. Placeholders are
filled in for each person (`{first}` is their nickname if they have one), and a message
needing something they don't have isn't picked for them. **Reroll** on a tag draft picks
another of that tag's messages; rerolling again goes through them in order (wrapping round), so
you see every one that fits them before any comes back. It stays in that tag and that holiday's
messages for that year, even if they've since joined another tag (switch tags with **Choose**).
The same goes for the holiday's pool. To add several at once, **Import several** (on the tag's page, or
on the holiday's page with **For: Everyone with …**) takes one per line, like the pool's import
(`crm message import Christmas fam.txt --tag family`). Messages for a specific year replace the every-year ones
that year. A personal message still wins over the tag's, and the tag's over the holiday's pool.

### Improve: suggestions from Ollama

**Improve** on a draft (or **Improve…** under the box when writing one) asks the model on
your Mac for suggestions. Nothing changes until you press **Use this** on one.

- **Fix typos:** spelling and grammar only; what changed is struck out and highlighted.
  Casual writing ("u", "lol", lowercase) is left alone. **Keep mine** closes it.
- **3 versions**, **Shorter**, **Warmer:** rewordings that keep their name and your tone.
- **Personalize:** two versions, each adding one sentence from something Carmen knows,
  with **Used:** saying what (their partner, kids, how you met, their age on a birthday,
  and if allowed their about line, a reminder due soon, a recent catch-up or event together).
  Read them first: a small model like llama3.2:3b sometimes gets a fact wrong; an 8B model
  (`ollama pull llama3.1:8b`) writes better but is slower.

It sends the draft and those facts, never anything from Messages, gift ideas or notes
about them. **Settings → Suggestions** sets what Personalize may use (everything, only
family and how you met, or off), **Match my style**, and whether **default drafts are reworded** as they're made (off unless you
turn it on). On someone's page, **Edit → Keep their about line, reminders and catch-ups out
of Improve suggestions** limits them to family and how you met.

**Match my style** (off to start): 3 versions, Shorter, Warmer and Personalize are shown up
to five messages you've sent through Carmen (newest first, from the last two years), so
they sound like you: your capitals, punctuation, emoji and words. Every name in them is
hidden first, and a suggestion that borrows a name or place from one is dropped. Carmen's
built-in greetings, messages to people kept out of Improve and anything in Messages are
never used. The footer says how many it was shown. A small model can overdo it ("l8r"),
so read before you pick.

Setup: install [Ollama](https://ollama.com), `ollama pull llama3.2:3b`, put
`CRM_OLLAMA_MODEL=llama3.2:3b` in `.env`, then `make restart`. The demo has no Ollama, so
Improve says so there. From the terminal: `crm improve 12 --mode personal`.

### Ask: questions about your people

**Ask** (sidebar → Insight; on a phone, More) takes a question in your own words and the
model on this Mac answers it by looking things up in Carmen: "Who should I reach out to?",
"What's coming up this week?", "Who haven't I talked to in two months?", "What should I get
Maya for her birthday?", "Who's in my family tag?". The chip at the top says which model is
answering, on this Mac.

- **Starters from today:** before you ask, it offers questions from your data ("2 people are
  due: who first?", "Maya turns 32 on Tuesday: gift ideas?", "3 birthdays this week: whose?").
- **While it works** it shows each step as it happens ("Reading your question", "Checked
  who's due", "Reading Maya Chen's page", "Writing the answer").
- **People as rows:** everyone the answer names gets a row with their photo, why they came
  up ("Due · 40 days", "Birthday Tue (turns 32, 2 gift ideas)") and one next step: **Review
  draft** when one is waiting for them, otherwise **Write a message**. These only open their
  page; Ask itself still changes nothing.
- **Show what it saw:** what each look-up gave the model, word for word. That's all it was
  given, so a wrong answer can be checked against it.
- **Ask next:** two or three follow-up chips from the answer ("How did I meet May?", "What
  gift ideas do I have for Maya?"). Typed follow-ups work too ("and her husband?": it's told
  the last few questions and answers); **Start over** forgets them.
- **Copy** copies the answer. **Not right?** keeps the question, answer, what it saw and an
  optional note on this Mac (the ask_feedback table, migration 0043; nothing leaves it), listed
  at the bottom of the page and by `crm ask --feedback`; Remove (or `crm ask --clear-feedback`)
  deletes them. Nothing else you ask is saved.
- **About one person or tag:** the **About** menu next to the box focuses the conversation:
  Everyone, Someone… (pick a person) or a tag. It reads their page (or the tag) first, and the
  starters change ("When did I last talk to May?"). A contact's page has **Ask about May**;
  ⌘K (Ctrl K) offers **Ask Carmen: "…"** for whatever you typed (first when it looks like a
  question, last otherwise).

- **About Carmen itself:** "How do I pause all sending?", "A send says unknown, what do I do?",
  "Which command sets a time zone for a tag?", "How many messages did I send this month?". It
  answers from Carmen's own help (written to match Help, each answer linking to its Help section
  or page as a chip), the commands as `crm help` has them (each in a box with **Copy**), and the
  Report's numbers (counts and dates, never notes). A question like "how do I…", "which command…"
  or "the daily run didn't…" reads Help first, before the model answers. It won't name a command
  that doesn't exist: if a model does anyway, the answer says so.

From the terminal: `crm ask "who should I reach out to?"` (`--show` also lists the steps, what
it looked up and the follow-ups; `--about 4` or `--tag family` focuses it). A question about
Carmen ends with where to read more: "More: Help → Sending on WhatsApp (/help?section=whatsapp)".

It has ten read-only look-ups: find someone, one person's page, who's due, what's coming
up (up to 90 days), a tag's people, who you've lost touch with, your tags, how to do something
in Carmen, a crm command, and the Report. **It can't
send, write, draft or change anything**: a request like "text Maya happy birthday" gets a
fixed answer pointing to her page, without going to the model. **It never sees what your
messages say**, only when you were in touch, so it can't say what you talked about.

What it can see: names, nicknames, tags, family, how you met, what you call them, dates,
when you were last in touch and how often you mean to be. For people not kept out of
Improve, and unless Settings → Suggestions says "Only family and how you met", also their
about line, open reminders, gift ideas and latest note. Same rules as Improve: only to
Ollama on this Mac, never a cloud model or another machine, never in the demo.

Setup: Ask needs a model that can use tools. `ollama pull qwen3:8b` (about 5 GB) and put
`CRM_OLLAMA_ASK_MODEL=qwen3:8b` in `.env`, then `make restart`. It answers in about 5 to 20
seconds (longer when it looks up several people) and gets dates, lists and "not recorded"
right. Without it Ask uses `CRM_OLLAMA_MODEL`: llama3.2:3b answers in a second or two and
picks the right look-up, but often gets dates and details wrong, or guesses to fill a gap. A model with no tools (gemma3) is refused with a message
saying so. It can be wrong whatever the model: check their page before acting on it.

### Photos

Click the circle at the top of someone's page to give them a photo (a JPEG, PNG, HEIC, GIF
or TIFF), or drag a picture from Finder or Photos onto the top of their page (it lights up:
"Drop to use as …"). Before it's saved, choose which part shows: drag the picture inside the
frame, zoom with the slider, scroll or a pinch, nudge with the arrow keys (+ and − zoom);
the circle is what lists show. **Adjust** reframes the photo they have; **Change** picks
another; **Remove** takes it away. (A HEIC can only be framed in Safari; elsewhere use it as
it is, and lists show its middle.) People without one show their initials in a colour of
their own. Photos show on the contacts list, their page, draft cards, the Today page and
the connections graph.

To bring in the pictures you already have in the Contacts app: **Contacts → Import →
Photos from the Contacts app**. Each card's picture goes to the person here with one of its
numbers or emails. People without a photo get one, and photos that came from Contacts
before are refreshed (run it again after changing a picture there), but a photo you chose
yourself is never replaced. **Check first** says what would change without changing
anything. Contacts is asked card by card, so it takes about 15 seconds per 300 cards; it
opens Contacts in the background if it isn't open. In Terminal: `crm contact photo
--from-contacts` (`--dry-run` to check).

Each photo is kept small (at most 512 pixels across, as a JPEG) and encrypted with the rest
of Carmen, and deleted when you replace or remove it. Merging two contacts keeps the kept
one's photo, or brings the other's if it had none. Photos never leave this Mac: not in
texts, the digest, the menu bar or exports.

### Connections

The **Connections** page draws who you met through whom and who knows whom, with you in
the middle. Add to it from anyone's page (**Connections** tab) or **Add a connection**:

- **Met through**: "You met Sam through Jo", with where or when ("2021, Jo's birthday")
  or one of your events. One per person; it can't go round in a circle. Where and when you
  met (with or without someone introducing you) go on the **How you met** card on Overview.
- **Links**: two people who know each other: **family**, **friends**, **close friends**,
  **work together**, **acquaintances** or **other**, with a note. One of them can be
  **you**: pick **You** under Who ("You and Sam: close friends"). Someone can have both: you met Sam through Jo, *and* you and Sam are friends.
  Partners, parents and children linked under People & gifts → Family (yours too) show as family on
  their own.
- **Edit** by a link on someone's page changes how they know each other or the note in
  place (an emptied note is removed), no need to remove it and add it again. Family links
  are edited under Family.

People are picked from a dropdown: click it for everyone, or type to narrow it.

On the graph people are ovals, group chats squares (#) and events diamonds (◆), each with
the name inside. An arrow is an introduction, coloured lines are links (orange family,
green friends, thick pink close friends, blue work, thin teal acquaintances, grey other), dotted lines join a group chat or an event to its people, and faint lines
join you to people you know directly (no introduction, and you haven't said how). Events
show when two of your people on the graph were there, or you met someone at one. Click
someone to see their links, who introduced you (and at which event), and their events;
click an event for who was there. Or click a **circle** on the right to light it up with a
shaded area around it: a **family** (everyone joined by family links, however many steps
apart: "Your family" is the one you're in, others take a surname most of them share, like
"The Okafor family"), everyone one person introduced you to, a group chat, an event, or a
**tag** with two or more people on the graph. Families are always shaded softly, with their
name above (**Shade families** turns that off). **Show** hides group chats or events.

You can make circles of your own too ("Uni friends", "Book club"): **New circle** under
Your circles (a name, then pick people), or **Add to a circle** on someone's People & gifts,
where the circles they're in show with × to take them out. Yours are listed first under
**Yours**; **Edit** renames one, changes who's in it or deletes it (its people stay). Their
people show on the graph even before you've linked them. From the terminal:
`crm circle new "Uni friends" 4 7 9`, `crm circle add 1 12`, `crm circle remove 1 12`,
`crm circle rename 1 "College"`, `crm circle delete 1`, `crm circle list`.

**Message** beside one of your circles writes the same note to everyone in it: each person
gets their own draft, with `{first}`, `{last}`, `{name}` and `{circle}` filled in for them
("Ramen on Friday, {first}?"), on the day (and at the time) you pick, labelled with the
circle's name. A preview shows how it reads for the first of them. Nothing goes until you
approve each draft in Drafts, as with any other message; archived people are left out.
From the terminal: `crm circle message 1 "Ramen on Friday, {first}?" --on 2026-12-18 --at 6pm`.

**Group chat** beside one of your circles (two or more people) is for talking to them all
at once. If you already have a Messages group with exactly them (by any of their numbers
or emails), it's listed: **Add it to Carmen** makes it a contact, or open the one you
added. Otherwise **Open in Messages** opens a new message with them filled in: write the
first message and send it there, which makes the group, then **Check again** to add it.
Carmen never makes a group or sends anything itself. From the terminal: `crm circle chat 1`.

A group chat takes an attachment like a person does (a photo, video, audio file or PDF,
sent before the text); an SMS group has the SMS limits (no PDFs, audio and video under
about 1 MB).

To move around: drag the background, or use the arrow keys (click the graph first). To
zoom: scroll, pinch, double-click, the **+ − Fit** buttons, or + and − (0 fits everything
again). Drag people to arrange them (**Reset** puts them back). Search a name and press
Enter to go to them, or pick a tag (both at the top). **Key**, at the bottom left of the
graph, says what the shapes and lines mean (open it once and it stays open). **Spacing**, above the graph, packs people closer together (**Dense**:
bigger names, less room) or spreads them out (**Spread out**: more room between them, zoom in
to read the names); it's remembered, and puts dragged people back. Switching glides
everyone to their new place (instantly if your Mac is set to Reduce motion).

**Suggestions** are pairs who might know each other because they're in the same group
chat (from its members, never its messages), were at the same event (of up to 15 of your
people), or share a tag (of up to 25 people, so a big "Friends" tag doesn't pair everyone).
**Link them** links them as friends, or as the tag suggests: a tag with work, colleague,
office, team or job in its name means work; family, cousin or relative means family; close,
best or bff means close friends (change it on either page); **Not related**
stops suggesting them. On the Connections page they come one at a time on the right
("1 of 14", **Next** for the following one); on someone's page, five at a time (**Show
more**, **Show all**) in a list that scrolls. The graph draws dashed lines for the first 20. You and archived people are left out. `crm connect` does all of
this in Terminal. Connections never leave this Mac: not in texts, the digest, the menu
bar or exports.

### iMessage or SMS: picked for you

You don't have to choose iMessage or SMS for each person. Each sync (and each import)
looks at how your messages with them went, counts only, never the text:

1. **Lately:** with at least 3 messages in the last 90 days, the one used most recently. A
   friend who moved to Android switches to SMS as soon as their texts come in green.
2. **This year:** otherwise, the one used most over the last 12 months, so one SMS
   fallback on a bad connection doesn't switch an iPhone friend to SMS.
3. **Last:** otherwise, the one used last. Never messaged at all: iMessage.

RCS (green bubbles with typing dots) counts as SMS, since that's what Messages sends them
as. An email can only take iMessage. Their page shows what was picked and why, for example
"auto: iMessage (120 of 130 messages this year)"; Edit → **Send with** sets it yourself
("SMS (set by you)"), and **Auto (from Messages history)** hands it back. `crm contact edit 4 --service sms` or
`--service auto` does the same.

**Mostly on WhatsApp?** People with at least 5 WhatsApp messages in the last 12 months, and
more than on Messages, are suggested for one-tap WhatsApp sends (below): on their page
("Most of your messages with Maya this year were on WhatsApp"), on Contacts and after an
import (**Review** lists them all to tick), and in `crm contact whatsapp`. Nothing switches
until you say so, and **Keep on Messages** stops suggesting them.

### Time zones

Someone with a time zone gets their messages at your daily run time **there**; without one,
at your time, which can be the middle of the night if they're abroad. To set many at once:

- **People abroad with none:** Contacts shows them. Where their number's country has one
  zone (Nigeria → Lagos, UK → London), **Review and set** does them all. Where it has
  several (US, Canada, Australia, Brazil, Mexico), each country gets its own box: pick the
  zone once for its people, untick anyone it doesn't fit, **Set for N**. `crm contact zones`
  lists them, with a command for each country.
- **Anyone you pick:** tick them on Contacts → **Set time zone** (or None: your daily run
  time). It replaces what they had. `crm contact zone America/Chicago 4 9 12`, or with a city:
  `crm contact zone Lagos 4 9 12`.
- **Everyone in a tag:** the tag's page → **Time zone**. People who already have one keep it
  unless you tick **Also change people who have their own**; tick people in Members first to
  set it for just them. `crm tag zone uk-friends Europe/London` (`--replace`, `--only 4 9`).

The box lists common zones (or a country's own) and **Other…** for any name, like
Europe/Lisbon. Each says its offset from UTC right now and the time there ("New York (US
Eastern) — America/New_York UTC-5 (12:31 PM there)"), and so does their page. One person's is on their page under Edit.

**Or type a city.** Under every time zone box, "Or type a city" finds it: "Lagos", "Porto",
"sao paulo". The same name in different zones shows each, biggest first, with the time there
now: "Portland" lists Portland, Oregon (US Pacific) and Portland, Maine (US Eastern). Add the
state, region or country to narrow it ("Portland, Maine", "Portland ME", "London, Ontario").
The one you pick goes in the box. In the Terminal, a city works wherever a zone does
(`crm contact zone "Portland, Maine" 4`, `crm tag zone family Lagos`, `crm contact edit 4
--timezone Accra`); when two places of that name are both big, it asks which.

Cities are looked up **on this Mac**, from a list built into Carmen: the 34,000 places with
over 15,000 people, from [GeoNames](https://www.geonames.org) (CC BY 4.0). Nothing is sent to
a map or location service. A smaller town: type the nearest bigger city, or use Other….

### Which number or email messages go to

Someone with several numbers or emails (their page → Edit → Other numbers and emails) gets
a **Messages go to** choice under their name, e.g. their Apple ID email for iMessage. The
one you pick becomes their main handle; the others still count as being in touch. An email
can't take SMS, so a contact set to SMS goes back to iMessage when you pick an email.
`crm contact edit 4 --send-to maya@example.com` does the same.

**What each one is.** Name their numbers and emails like the Contacts app does: on their
page → Edit → **What each one is**, one box for each (Mobile, iPhone, Home, Work, Main,
School, Other, or your own words, like "Lagos line"); a number added in the same edit can
be named right away, and an empty box takes the name off. New contact has a **What it is**
box for the first one. Their page then says "Sends to Mobile: +1 206…", and Messages go to
lists them by name. A name stays with its number: when it becomes the one messages go to,
or moves to them in a merge; a number you take off loses its name. Importing from the
Contacts app or a vCard brings the names in (Apple's own, or the card's Mobile, Home,
Work), and importing again names any of theirs that have none, never changing one you set.
`crm contact numbers 4` lists them; `crm contact numbers 4 +12065550101 Mobile` names one
(`--clear` takes it off); `crm contact add … --label Mobile`; `crm contact show numbers`.

### Sending on WhatsApp (one tap)

WhatsApp has no way for another app to send for you (and automating it breaks its terms),
so for people you talk to there, sending is one tap:

1. On the contact: Edit → Send with → **WhatsApp (one tap)**, or
   `crm contact edit 4 --send-via whatsapp`. Their main handle must be a phone number.
2. Drafts are made and approved as usual. The daily run doesn't send them: from their day,
   approved ones wait in **Drafts → WhatsApp**, in the digest ("To send on WhatsApp", with a
   wa.me link per message), in the menu bar count, and in `crm whatsapp`.
3. **Send on WhatsApp** opens WhatsApp with the message filled in, to them. Press send, then
   come back and answer "Did it send?" (or **Mark sent**, `crm whatsapp sent 7`, or reply
   `sent 7` to the digest).

They wait until you send or skip them: a late one is never marked failed. Spreading doesn't
apply.

**A text when it's time.** The digest comes at your daily run time, which can be hours after
the moment that matters where they are. So Carmen texts you (CRM_MY_HANDLE, like the digest)
when a WhatsApp message is due **there**:

- a message with its own send time, or its holiday's (New Year's at 00:00): that time on its
  day, in their time zone if they have one. A New Year's message to Lagos (UTC+1) reaches
  you at midnight Lagos time, which is 6 PM on Dec 31 in Chicago;
- someone with a time zone and no time of their own: your daily run time, their time;
- anyone else: no extra text, it's in the morning digest as before.

```
📱 Carmen: time to send on WhatsApp

#12 Ade Okafor · New Year (12:00 AM in Lagos)
https://wa.me/234…?text=Happy%20New%20Year…

Tap a link and press send. Reply “sent 12” after, or Carmen marks it sent once WhatsApp
shows you messaged them.
```

Several due at once come in one text. Each is texted once; a nudge missed by more than 6
hours (the Mac was asleep) isn't sent late, and the next digest lists the message. Once
WhatsApp shows you sent them something within 12 hours of the nudge, it's marked sent (counts
only, no text read); **Not sent after all** undoes it. Its day counts where they are too, so
Drafts → WhatsApp shows it and `sent 12` works while it's still the 31st for you. The draft
says when the text will come ("Carmen texts you to send it at Dec 31, 6:00 PM").

Settings → **Daily run**: **WhatsApp messages: text me when it's time** (on, or off: digest
only) and, when that's late at night for you (10 PM to 7 AM), **Text me anyway** or **Text me
the evening before, at 9 PM**. The Mac has to be awake then: if it might be asleep, run
`sudo pmset schedule wake "12/31/2026 16:55:00"` once yourself (5 minutes before, your time),
as for a holiday's own time above. Nothing is texted while sending is paused. Marked sent by mistake: Sent → **Not sent after all**, or
`crm whatsapp undo 7`. Nothing goes anywhere until you open a link: the app link opens
WhatsApp directly; "Open in WhatsApp Web" (for a computer without the app) puts the message
in a whatsapp.com address.

### On your phone

Over [Tailscale](https://tailscale.com/download), a private network of only your own
devices; the app is never on the open internet, and the Mac still does all the sending.

1. Install Tailscale on the Mac and your phone, signed in to the same account.
2. In the Tailscale admin console → DNS: turn on **MagicDNS** and **HTTPS certificates**.
3. `crm phone on`. It prints the address: `https://<your-mac>.<tailnet>.ts.net/app/`.
4. On the phone (Tailscale connected), open that address in Safari. On the Mac, make a
   pairing code (Settings → Phone, or `crm phone pair`) and type it on the phone. It works
   once, for 10 minutes; the phone then stays logged in for 30 days.

`crm phone status` shows the address again; `crm phone off` stops it and logs every phone
out. Settings → Phone → **Log out all the others** ends every login but the one you're using.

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

## Tidying up (monthly)

The first daily run of each month makes a short list (also **Suggestions**, from the
Contacts page, the menu bar icon or the digest's "Tidy up" section; `crm tidy`):

- **Archive?** People with no message either way, call or logged catch-up for longer than
  your cutoff (Settings → Tidy-up, default 1 year). People with a birthday or anniversary,
  or a **protected** tag (a checkbox on the tag's page, or `crm tag edit family
  --protected`), have a longer one (default 3 years, or never). Nobody with an open
  follow-up reminder or a message waiting is suggested.
- **Add?** Numbers and emails you've been messaging that aren't contacts: one-to-one, both
  ways, no short codes, at least 10 messages in 3 months (Settings) or clearly more than
  before. Hints: messages on a holiday, or around the same date two years running (maybe a
  birthday). From Messages counts and dates only (it needs Full Disk Access, like the
  daily run). **Look up names in the Contacts app** fills in names, only when you click it.

**Archive** keeps everything (messages, notes, family, gifts) but stops drafts and reach-out
reminders and takes them out of lists, the calendar, reports and digests; their unsent
messages are skipped. **Unarchive** (on their page, or Suggestions → Archived) brings them
back. **Keep** starts their clock again from today. **Not this one** never asks about that
number again. Nothing is ever deleted by a suggestion.

## Demo mode

`make demo` (or `crm demo`) runs the app on made-up people at http://127.0.0.1:8767 and
opens it logged in. It's for trying things out, showing the app, and screenshots:

- its own folder (`~/.personal-crm-demo`, or `CRM_DEMO_HOME`), with a plain database of
  made-up people, activity, reminders, family, gift ideas, connections, two events, two
  circles and messages in every state, plus someone suggested for WhatsApp (Noor) and
  someone you only text around holidays (Kofi) (an existing demo keeps what it had: `crm demo
  --reset` gets the new ones)
- its own API token, kept in that folder: never your Keychain token
- always dry run, and the digest is never texted to anyone
- it never reads Messages, WhatsApp, call history, the Contacts app or Calendar, and never runs
  Tailscale; anything that would is refused
- a **Demo** badge in the menu

It runs next to your real app (port 8765) without touching it. `crm --demo <command>`
runs any command on the demo's data; `crm demo --reset` starts it over. Ctrl-C stops it.

## Cleaning up and starting over

**Settings → Clean up** (or `crm cleanup`) deletes in bulk: skipped, draft and failed
messages whose day has passed, sent messages older than a year (only the app's record, not
your Messages history), finished reminders, holidays nobody gets, and tags with no one in
them. Skipped and draft messages still to come are kept on purpose: they remember what you
decided, and deleted, the next plan would draft them again (skip them instead). To delete
several holidays you choose, use **Holidays → Delete several…**.

**Settings → Start over** has three steps, from mild to total:
- **Reset all settings:** appearance, formats and the daily run time back to the defaults.
- **Delete all contacts…** (`crm reset contacts`): every contact with their occasions,
  messages (sent history too), notes, reminders, family and gift ideas. Holidays, written
  messages, tags and settings stay.
- **Delete everything…** (`crm reset everything`): an empty database, as on the first day,
  with the default holidays. Phone access goes off and everyone is logged out.

Both deletes ask you to type DELETE and copy the database first, next to it in
`~/.personal-crm` (`crm.db.before-deleting-contacts-<date-time>` or
`crm.db.before-reset-<date-time>`), still encrypted with the same Keychain key. To undo,
stop the web app (`make down`), put the copy back as `crm.db`, and `make up`.

## Local API

`crm serve` runs it at http://127.0.0.1:8765 (interactive docs at `/docs`). Every request
needs the `X-CRM-Token` header (`crm api-token`). It does what the CLI does, with the same
rules and error messages; errors come back as `{"detail": "..."}` with 400, or 404 for
an unknown id or name.

| Area | Endpoints |
|---|---|
| Outbox | `GET /outbox` (with `tag_choices` and notes), `PATCH /outbox/{id}`, `POST /outbox/{id}/approve` · `skip` · `unskip` · `redraft` · `reroll` · `choose` · `resolve` · `send` (approved and due: sends now), `POST /outbox/bulk` (`preview: true` lists without changing), `GET /status` (paused, dry run) |
| Web login | `GET` / `POST` / `DELETE /session` (the web app's cookie; scripts use the header) |
| Contacts | `GET /contacts` (with tags), `GET /contacts/stale`, `GET /contacts/{id}` (tags, occasions with next dates, last contact, recent messages, `handles`: each number and email with its `label`, `main` and `kind`), `POST /contacts` (can take `tags`, `nickname`, `wants_personal`, `handle_labels`: `{"+12065550101": "Mobile"}`), `PATCH /contacts/{id}` (`tags` replaces the list; `handle_labels` names the ones given, "" takes a name off), `DELETE /contacts/{id}?confirm=true` |
| Occasions | `GET /occasions` (`?contact_id=`), `GET` / `PATCH` / `DELETE /occasions/{id}`, `POST /contacts/{id}/occasions` (`{"kind": "holiday", "holiday": "Christmas"}` or `{"kind": "birthday", "date": "MM-DD"}`) |
| One-off messages | `POST /contacts/{id}/messages` (`{"body": "...", "send_on": "YYYY-MM-DD", "label": "..."}`; a draft) |
| Planning | `POST /plan` (optional `{"today": "YYYY-MM-DD"}`): the new drafts and holiday warnings |
| Holidays | `GET /holidays`, `GET /holidays/{name or id}`, `POST /holidays`, `PATCH` / `DELETE /holidays/{name or id}`, `POST /holidays/{h}/tags`, `DELETE /holidays/{h}/tags/{tag}`, `POST /holidays/{h}/exclusions`, `DELETE /holidays/{h}/exclusions/{contact id}` |
| Tags | `GET /tags`, `GET` / `POST /tags/{tag}/contacts`, `DELETE /tags/{tag}/contacts/{contact id}`, `PATCH` / `DELETE /tags/{tag}` |
| Events | `GET /events` (`?q=`, `?label=`), `GET /events/labels`, `POST /events` (can take `labels`, and `tags`: everyone with them is added), `GET` / `PATCH` / `DELETE /events/{id}` (`labels` replaces the list), `POST /events/{id}/people` (`contact_ids` and/or `tags`, `met`), `POST /events/{id}/people/remove`, `PATCH /events/{id}/people/{contact id}`, `POST /events/{id}/tag` (`{"tag", "met_only"}`: give everyone there a contact tag), `POST /events/{id}/follow-ups`, `POST /events/calendar/preview` · `import` |
| Messages | `GET /messages`, `POST /messages`, `POST /messages/import`, `PATCH` / `DELETE /messages/{id}`; changes return `stale_drafts` to redraft |
| Ask | `POST /ask` (`{"question", "history": [{"question", "answer"}], "about": {"contact_id"} or {"tag"}}`): `{answer, looked_up: [{tool, args, label, result}], people: [{id, name, due, occasion, drafts, …}], follow_ups, about, model, links: [{label, to}], commands}`; reads only. `POST /ask/stream` (same body): one JSON object a line, `{"type": "step", "label", "done"}` as it works, then `{"type": "answer", …}` (or `{"type": "error", "detail"}`). `GET /ask/starters?contact_id=|tag=`: `{starters, about}`. `GET/POST /ask/feedback`, `DELETE /ask/feedback/{id}`, `DELETE /ask/feedback`: answers marked "Not right?". `GET /status` says whether it's set up (`ask`, `ask_model`) |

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
| `events.csv` | Every event: day, times, place, notes, message after, who was there (who you met, your line about them) and its labels |
