# Changelog

What each version added. Details of every feature are in the [Guide](docs/GUIDE.md) and
[Commands](docs/COMMANDS.md).

## v6 (in progress)

- **What each number and email is:** name a person's numbers and emails (Mobile, iPhone,
  Home, Work, Main, School, Other, or your own words) on their page → Edit, or New contact;
  their page says "Sends to Mobile: +1 206…" and Messages go to lists them by name. Names
  stay with their number when it becomes the main one or moves in a merge. Importing from
  the Contacts app or a vCard brings them in, and importing again fills in the missing ones
  (an unlabelled number in Contacts stays unnamed). `crm contact numbers`, `contact add
  --label`, `contact show numbers`. Migration 0046.
- **Labels and tags on events, and picking tags from a list:** an event can have labels of
  its own (Work, Family, Wedding) to find it by: on its card, page and the calendar, a
  **Label** filter on the Events page, and `crm event label`, `unlabel`, `labels`,
  `list --label`. **Add people** (and New event) can pick a **Tag** and select everyone
  with it (`crm event with 3 --tag "Book club"`); **Tag everyone** gives everyone there,
  or only the people you met there, a contact tag (`crm event tag 3 "Tech Conf 2026"
  --met`). New contact and Edit offer your tags to tap instead of a comma-separated box.
  `events.csv` gains a labels column. Migration 0045.
- **Type a city for a time zone, and WhatsApp texts when it's time:** every time zone box
  (and `crm contact zone`, `crm tag zone`, `--timezone`) takes a city, looked up on this Mac
  from a built-in list of 34,000 places (GeoNames); "Portland" shows both Portlands with the
  time there. And Carmen texts you when a WhatsApp message is due where they are (a New
  Year's message to Lagos at midnight Lagos time, not the next morning), with the link, then
  marks it sent once WhatsApp shows you messaged them. Settings → Daily run turns the texts off
  or moves late-night ones to 9 PM the evening before. Migration 0044.
- **Open source, closed contributions:** CONTRIBUTING.md (bug reports and forks welcome, pull requests
  aren't taken), a security policy for private reports (`.github/SECURITY.md`), and a workflow that
  closes pull requests from outside with a note.
- **Tests for the web app:** `cd web && npm test` runs Vitest over the Connections layout and
  spacing, the Calendar's links, the circle message preview and the date and time formats
  (50 tests, in any time zone); CI runs them on every push. A Calendar chip with no one to
  open no longer links to a missing page.
- **More web app tests: Calendar days and chart scales** (93 in all). The Calendar ignores
  an impossible `?day=` (like 2026-02-31) instead of jumping to March. Every chart now
  pick the top of their y-axis the same way, so the half-way line is always a whole number
  (no more "2.5 messages").
- **Tests for time zones on screen** (118 web app tests): the time where someone is, a
  draft's "their time (… here)" line and a holiday's send time, checked across offsets,
  clock changes and both time formats.
- **Smoke tests in a real browser:** `pytest -m smoke` opens every page of the built web app
  in headless Chromium (desktop and phone) against a fresh demo, and walks the main
  journeys: logging in, ⌘K, the Calendar, the Report, approving a draft. A page with a
  script error, a server error or something wider than a phone fails. CI runs them too.
- **Tests for hooks and components** (149 web app tests): talking to the server, busy and
  error handling, pages of a list, a draft's buttons (approve, edit, skip, WhatsApp) and the
  Events page, in a pretend browser with a fake server. Nothing in the app changed.
- **iMessage or SMS, picked more carefully:** from the last 90 days when you've talked
  lately, otherwise from the last 12 months, so one SMS fallback no longer switches an
  iPhone friend and a switch to Android is picked up quickly. **RCS now counts as SMS**:
  before, someone whose last text was RCS was set to "rcs", which Messages couldn't send
  (migration 0038 fixes those). Email handles stay on iMessage. Each contact's page says
  why: "auto: iMessage (120 of 130 messages this year)".
- **WhatsApp suggested, not guessed:** people you mostly talk to on WhatsApp (5 or more
  messages in a year, more than on Messages) are suggested for one-tap sends on their page,
  on Contacts, after an import and in `crm contact whatsapp`. Nothing switches until you
  say so; **Keep on Messages** stops suggesting them.
- **Reach out: people you only talk to around holidays** (and their birthday or
  anniversary) are nudged in between, 90 days after you were last in touch, never in the 2
  weeks before one of those. Before, a few holiday texts made a nonsense rhythm ("usually
  every 6 days") that flagged them right after New Year.
- **How you met, and a Timeline tab:** each person's Overview has a **How you met** card:
  where, when (a year, a month or the day), who introduced you if anyone, and a note. With
  the whole date, **Make it an event** asks you for its name and a description, then adds it
  that day, at that place, with them marked as met there, and anyone else you say was there
  (people the description names are offered, never added on their own). It's on their
  timeline, which is now its own tab (Overview was getting long). `crm connect met` takes
  `--where`, `--when` and `--make-event NAME --about TEXT --with IDS`. Migration 0039.
- **Events have a description:** what was called Notes is now **Description**, shown under its
  own heading on the event's page and in two lines on the Events list.
- **"Not Found" after an update now says what to do:** when the page is newer than the
  running server (rebuilt, not restarted), saving says to restart it (`make restart`).
- **The demo shows both:** Noor is suggested for WhatsApp, Kofi only texts around holidays,
  and contact pages say how many messages this year were iMessage or SMS (`crm demo --reset`
  to see them). Smoke tests check all three; web app tests cover the holiday line on Reach
  out and Keep in touch (169 web app tests, 59 smoke tests).
- **A tag's page in three tabs:** Members (keep in touch, who in it is due now, its
  people), Holidays (give it a holiday or take one back right there, and its messages: the
  holiday list now has only the holidays it gives) and **Report**, the tag's own numbers
  (in touch, messages month by month, the usual gap, who's slipping, each member). Reach out
  and the Report open on a tag from a link (`?tag=`).
- **First and Last in long lists:** from three pages up, **« First** and **Last »** sit
  either side of Prev and Next.
- **Edit a connection in place:** **Edit** by a link on someone's page changes how they
  know each other or its note, instead of removing it and adding it again.
- **The connections graph glides** between Dense, Normal and Spread out (and when a new link
  moves people), zooming to fit as it goes; Reduce motion makes it jump as before.
  (199 web app tests, 68 smoke tests.)
- **Attachments to group chats:** a photo, video, audio file or PDF goes to a group chat
  like to a person (by the chat's id, the file first, then the text once Messages shows
  it went). An SMS group gets the SMS limits.
- **A group chat with a circle:** **Group chat** beside one of your circles lists the
  Messages groups you have with exactly them (**Add it to Carmen**), or opens Messages
  with them filled in so you can start one; you send its first message, then **Check
  again** finds it. Carmen never makes a group itself. `crm circle chat`.
- **Chats name members by any of their numbers or emails**, not only the main one; and
  the demo never looks in your real Messages for chats.
- **More placeholders, from what Carmen knows:** `{partner}`, `{kids}` ("Ava, Leo and Mia"),
  `{age}`, `{nth}` ("30th"), `{years_known}` and `{met_at}`, from Family, their birthday's
  year and How you met. A message that needs one someone doesn't have isn't used for them:
  a pool picks another, otherwise the default is used and the draft says what's missing.
  Also fixed: `{first}` and `{last}` in holiday and birthday drafts now follow a first or
  last name you set by hand.
- **Improve:** suggestions for a draft from Ollama on your Mac: **Fix typos** (changes
  highlighted), **3 versions**, **Shorter**, **Warmer** and **Personalize** (one sentence from
  what Carmen knows, saying what it used). Nothing changes until you pick one. Settings →
  Suggestions sets what Personalize may use; a contact can be kept private. `crm improve`.
- **Match my style** (Settings → Suggestions, off to start): Improve's rewordings are shown
  up to five messages you sent through Carmen, names hidden, so they sound like you.
- **A tag's own pool:** a tag can have several messages for a holiday; each person in it gets
  one (the one they've gone longest without, different ones for tagmates where it can), with
  placeholders filled in for them. **Reroll** works on tag drafts, and **Import several** adds a
  tag's messages one per line (`crm message import … --tag`).
- **What you call them:** a `{term}` placeholder from a few words you set per person ("bro", "sis,
  queen"), for everyone in a tag, or for the people you tick in it (`crm tag call`). Never guessed; someone without one never
  gets a message that needs it. Personalize uses it too.
- **Time zones in bulk:** tick people on Contacts → Set time zone; a tag's page sets one for
  everyone in it (or the people ticked); countries with several zones are grouped so you
  pick once for all their people. `crm contact zone`, `crm tag zone`. Zones show their UTC
  offset and the time there ("America/New_York UTC-5 (12:31 PM there)").
- **What you call them, added to theirs:** setting words for a tag can now **Add to theirs**
  ("bro, king" + "fam" = "bro, king, fam", no repeats) instead of only keeping or replacing
  people's own; anyone it would take past 5 words is left as they are and named
  (`crm tag call family fam --add`).
- **Fixed: rerolling a tag or pool draft over and over showed only two messages,** taking
  turns. It now goes through every message that fits them, in order, then starts again.
- **Ask Carmen:** questions in your own words ("who should I reach out to?", "what should I
  get Maya?"), answered by the model on this Mac looking things up with read-only tools.
  Links to the people it names, follow-ups, `crm ask`. It never sees what messages say and
  can't send or change anything. Best with a tool-using model (`CRM_OLLAMA_ASK_MODEL=qwen3:8b`).
- **Ask, more:** starters from today ("2 people are due: who first?"); each step shown while it
  works; the people in an answer as rows with why they came up and one next step (Review draft
  or Write a message); **Show what it saw**; follow-up chips; Copy; **Not right?** keeps the
  answer on this Mac (migration 0043, `crm ask --feedback`); the model shown at the top; and
  **ask about one person or tag** (the About menu, **Ask about …** on their page, `crm ask
  --about` / `--tag`). ⌘K offers **Ask Carmen** for what you typed.
- **Ask about Carmen itself:** how to do something ("how do I pause sending?"), what to do when
  something goes wrong, which `crm` command does what (from the CLI's own help, each with Copy)
  and the Report's numbers, with links to the right Help section or page. A made-up command is
  flagged in the answer.
- **Changed: default drafts are no longer reworded by themselves** when Ollama is set up.
  Turn **Reword default drafts** on in Settings → Suggestions to get that back.

## v5: Carmen, send times, photos, events, connections and a new look

- **Renamed Carmen** (the app, web app, menu bar, digest and docs). The repo, the `crm`
  command, the `~/.personal-crm` folder and the Keychain item keep their names.

- **Choose where someone's messages go:** with several numbers or emails, pick one on their
  page (or `crm contact edit 4 --send-to …`), e.g. their Apple ID email for iMessage.
- **Report:** sort by any column (click its header; again to reverse), averages (how often
  you start, messages and calls a month per person), and a Graph view of messages and calls
  month by month.
- **A readable texted digest:** a header, spaced-out sections, the message on its own line,
  dates in your date format, and the reply commands once at the bottom. Text `drafts`,
  `reminders`, `due` or `help` to get a list back.
- **More replies to the digest:** `edit 4 <new text>` (then `y 4` approves the new text),
  `note Maya: …` and `remind Maya: 2w …`, by name, nickname or number.
- **Reach-out reminders can be turned off** for everyone (Settings), a tag's people (the tag
  page) or one person; someone's own interval keeps theirs on.
- **A holiday's own send time:** e.g. New Year's at midnight, in each person's time zone;
  the holiday page offers a one-off command to wake the Mac beforehand (you run it).
- **A message's own send time:** "Set time" on a draft, a time on a new message, or
  `crm send-at 12 6pm`. It goes at that time on its day (their time, if they have a time
  zone), even after 9 PM, instead of with the daily run, and stays approved. The digest,
  Today and the outbox show the time.
- **Time zones for people abroad, in one go:** Contacts offers to set them for people whose
  number is from a country with one time zone (Nigeria: Lagos, UK: London, …), so their
  messages stop arriving at your time; or `crm contact zones`. Countries with several time
  zones are listed to set on each person's page.
- **A holiday's send time is spread out** like the daily run: with Christmas at 6 PM and
  a 30-minute spread, each person gets theirs at their own minute between 6:00 and 6:30
  (their time, if they have a time zone), and the Mac is kept awake while they go. Tick
  **All at exactly** (or `--exact`) for New Year's at midnight; holidays that already had
  a time stay exact.
- **Photos on messages:** add a photo when writing a message or on any draft (or
  `crm attach 12 card.jpg`). It goes before the text, like a caption, for iMessage and SMS
  (big photos are shrunk for SMS). Photos are kept encrypted, and a photo only counts as
  sent once Messages shows it went: if it fails, nothing is sent; if the text fails after
  it, a retry sends only the text.
- **Photo sends that take a while:** a card being sent says "sending" (not "timed out")
  and updates itself; Carmen waits up to 90 seconds for Messages to confirm a photo; if it
  confirms later, the text follows within 5 minutes (it waited for the next day before);
  and a run slowed by photos goes round again for messages whose minute came meanwhile.
- **Videos, audio files and PDFs too:** attach a video (MP4, MOV; up to 100 MB), an audio
  file such as a voice memo (M4A, MP3, WAV, AAC; 25 MB) or a PDF (25 MB) the same way
  (`crm attach 12 invite.pdf`, or **Attach a file** on a card). The card plays the video or
  audio, or opens the PDF. Over SMS, a PDF and audio or video over about 1 MB are refused
  (carriers drop them); photos are still shrunk. `crm photo` is now `crm attach`;
  `--photo` still works on `crm write`. Schema v30.
- **Attachments keep their name:** they see "Party invite.pdf", not a made-up name (each
  send goes from a folder of its own in `~/Pictures/Carmen`). The card shows the name too.
- **Just the attachment:** a message can be a file with no text (leave the text empty when
  writing, or `crm write 4 --attach card.jpg`). It counts as sent once Messages confirms
  the file. Clearing the text of a message with an attachment works the same way.
- **Easier video and audio buttons:** big Play / Pause, back to the start, back and
  forward 10 seconds, a bar to jump anywhere, the time, and full screen for a video.
- **One menu bar icon at a time:** starting another (`crm menubar`, or `make menubar`
  while one runs) says it's already running instead of adding a second ✉.
- **Approve and send now** on drafts due today or yesterday (e.g. back to draft after
  adding a file): one confirm, then it's approved and sent.
- **Ids in the web app:** a small #12 beside contacts, holidays and tags, for `crm` commands.
- **Old skipped messages are erased:** the daily run deletes skipped messages 30 days
  after their day (Settings → Tidy-up: never, 1 week, 30 days, 90 days, 1 year). Skipped
  messages still to come are always kept, so they aren't drafted again.
- **Adding people to a tag from a list:** like importing contacts, with a search bar,
  filters (in touch lately, people or group chats, no tags yet, has a birthday), select
  all and nobody ticked to start (you aren't listed). Also for a new tag; tick members
  to remove several.
- **Contacts: show people, group chats, or everyone but you.**
- **About:** a contact's notes are now their About line ("college roommate, met through
  Jo"), shown under the name and in the Contacts list.
- **The contact that's you:** found from your own number (`CRM_MY_HANDLE`), or **This is
  me** on a contact's page (`crm contact me 4`). You get a "you" badge and come first; no
  drafts (your birthday shows as yours, with nothing to send), reach-out reminders,
  tidy-up or duplicate suggestions, and you aren't in the Report. You can still write to
  yourself. Schema v31.
- **A couple's anniversary shows once** on the calendar and Today: "Sam and Ana's
  anniversary" (or "Your anniversary with Sam"). Each still gets their own message.
- **A timeline on each contact's page** (the Timeline tab, which replaces History; also
  `crm timeline 4`): everything about them by date, newest first, with year headings.
  Messages Carmen sent or skipped, your notes, logged catch-ups, calls from this Mac,
  texting per month (counts only), gifts given, reminders done, milestones (a birthday or
  anniversary with a year) and when they were added or archived. Turn types on and off
  (remembered on that browser) and search it.
- **Events** (the Events page, `crm event`): a party, a dinner, a wedding, with the day,
  an optional start and end time, place, notes, and who's going or was there. Mark who
  you **met there** (or will be meeting) and add a line about anyone. Before an event its
  page says "Who's going", after it "Who was there"; the timeline says "Going to" or "At".
  Being at a past event with someone counts as being in touch for reach-out reminders and
  the tidy-up; events show on the calendar (with their time), on each person's timeline,
  in `crm calendar`, and in the export (`events.csv`). Merging two contacts moves their
  events.
- **A message after an event:** give an event a message ("So good to see you at {event},
  {first}!") and the day after it a draft is made for everyone there (not you, not
  archived people), labelled "After <event>", to approve in Drafts as usual. Anyone added
  later gets theirs at the next run, or **Draft now**; taking someone off, removing the
  message or deleting the event drops drafts that haven't gone out. Schema v33.
- **Import events from the Calendar app** (Events → Import from Calendar, or `crm event
  import`): pick the days, see each event with its time, place, calendar and which
  attendees are your contacts, turn calendars off, tick and import. Each comes in once.
  Only the title, times, location, calendar and attendees are read, never notes.
- **Connections** (the Connections page, a Connections tab on each person, `crm connect`):
  say who introduced you to someone (met through, with where or when, or the event), and
  link people who know each other as family, friends, close friends, work together,
  acquaintances or other, yourself included ("you and Sam: close friends"); partners and
  family from Family & gifts count too, yours included. The graph puts you in the middle:
  people are ovals, group chats squares and events diamonds, each with the name inside,
  and lines for introductions, links, group chats and events (the event you met someone at
  shows when you click them); click someone for their links, a circle (people one person
  introduced you to, a group chat or an event) to light it up, drag, zoom (scroll, pinch,
  double-click, the + − Fit buttons or the keys), search and filter by tag. People are
  picked from a dropdown you can type in. **Suggestions** come from people in the same
  group chat (members only, never messages), at the same small event, or with the same tag
  (of up to 25 people; a tag like "Coworkers" suggests work): Link them or Not related.
  Merging contacts moves their connections. Stays on this Mac: never in texts, the digest,
  the menu bar or exports. Schema v35.
- **Contact photos**: a photo for each person or group chat, on the contacts list, their
  page, draft cards, the Today page (on today, reminders, longest since in touch, coming
  up) and the connections graph's panel; people without one get their initials in a colour
  of their own. Click the photo on their page, or **drop a picture** on the top of it, and
  choose which part shows (drag, zoom, arrow keys) before it's saved; **Adjust** reframes
  one you have. A JPEG, PNG, HEIC, GIF or TIFF, or **bring them in from the Contacts app** (Import contacts → Photos from the
  Contacts app, or `crm contact photo --from-contacts`): each card's picture goes to the
  person with one of its numbers or emails, filling gaps and refreshing earlier ones from
  Contacts, never replacing one you chose; **Check first** shows what would change. Each is
  kept as a small JPEG (at most 512 pixels across), encrypted in media.db with message
  attachments, and cleaned up when replaced or removed. Merging keeps a photo. Never in
  texts, the digest, the menu bar or exports. `crm contact photo` sets, saves or removes
  one. Schema v36.
- **More charts on the Report:** the Graph view adds a bar splitting your messages between
  Messages and WhatsApp (calls listed under it), and **Compare people**: pick up to 3 people
  or group chats and see their messages (or calls) month by month as lines, with a table
  view. A contact's Activity tab links to it ("Compare Sam with others"). The By tag view
  adds **Messages by tag**, ranked bars (someone with two tags counts in both). Every chart
  has hover details and a table view.
- **A new menu:** the pages move from the top bar to a sidebar, grouped (People, Dates,
  Insight), with how many drafts wait and how many people and reminders are due beside
  Drafts and Reach out. **Find someone** (⌘K) jumps to anyone, a group chat or a page as
  you type. On a phone: a tab bar along the bottom (Today, Drafts, People, Calendar, More).
- **New page layouts:** **Today** opens with four counts, then the next drafts to approve
  right there and reminders due, beside what's on today, the week ahead and who it's been
  longest since. **Drafts** on a wide window: the list on the left, the one you pick beside
  it (↑↓ or J K, A to approve, S to skip). **A contact's page**: who they are stays down
  the left (photo, about, tags, Message / Note / Remind, rhythm, details, keep in touch),
  with four tabs instead of seven: Overview (now with notes, reminders and the timeline),
  Activity, Messages & dates, People & gifts. Old links to the merged tabs still work.
- **Families and tags as circles** on the Connections page: everyone joined by family
  links (however many steps apart) is one circle ("Your family", "The Okafor family"),
  shaded softly on the graph with its name; every tag with two or more people on the
  graph is a circle too. Click any circle to light it up and shade it. **Shade families**
  turns the soft shading off.
- **Circles you name yourself** ("Uni friends", "Book club"): **New circle** on the
  Connections page, or **Add to a circle** on someone's People & gifts. They're listed first
  under Your circles (Edit renames, changes who's in it or deletes it), light up and shade
  like the others, and put their people on the graph even with no link yet. Merging moves
  them; `crm circle` (new, add, remove, rename, delete, list) does it from the terminal.
- **New layouts for Contacts, Reach out and Tags.** **Contacts** is a table (photo, tags,
  last in touch, rhythm, messages; click a column to sort) where you can tick people and
  tag them, set how often to reach out or put them in a circle all at once. **Reach out**
  shows each person as a bar against their usual gap, with **Write** beside Called, Saw
  them and Snooze; reminders and who has no rhythm yet are on the right. **Tags** are cards
  with a few faces, the reach-out rhythm, who's slipping and messages in the last 30 days.
- **New layouts for Calendar, Events, Holidays, Report and Settings.** The **Calendar**
  has the month as its title with ‹ › and Today, the kinds as pills, and on a wide window
  the day you click beside the month. **Events** are cards (the day as a little calendar
  page, when and where, a few faces) under **Coming up** and **Past**. **Holidays** in the
  next two months are cards (who gets them, how far ahead they're drafted, when they go);
  the rest are a table. **Settings** lists its sections down the left and shows one at a
  time (a row along the top on a phone), and so does **Help**. **Report** picks People or By
  tag with a switch.
- **Calendar items open.** Click an event (or a holiday, or the person) in a day's square to
  open it; a busy day shows everything and scrolls inside its square instead of "+N more".
- **Connections spacing.** Dense, Normal or Spread out, remembered.
- **New layouts for Report and Connections.** **Report** has People, By tag and Compare at
  the top; People opens with four tiles (in touch, slipping, how often you start, messages
  a month), the month-by-month chart beside Messages or WhatsApp, then the table.
  **Connections** has its search, Show, Tag and Add at the top, a bigger graph with the key
  and zoom on it, and on the right whoever you clicked, then suggestions one at a time
  (Link, Not related, Next), then your circles.
- **Message a circle.** **Message** beside one of your circles (or `crm circle message`)
  writes the same note to everyone in it: a draft each, with `{first}`, `{last}`, `{name}`
  and `{circle}` filled in, to approve in Drafts like any other.
- **The demo has connections, events and circles** (`crm demo --reset` to get them in an
  existing demo), and the README's screenshots and tour show the new layouts, Today and
  Connections included.
- **`crm --version`** shows which version you have (5.0.0); the package and the web app carry
  the same number.

## v4: WhatsApp, tidying up, bulk changes

- **Staying logged in:** web app logins survive restarts (30 days; only a hash is kept).
  `crm open` and the menu bar open the app already logged in, with a one-time link.
- **WhatsApp one-tap send:** for people you talk to on WhatsApp, approved messages wait
  for you with a link that opens WhatsApp with the message filled in; you press send.
- **Monthly tidy-up:** suggestions to archive people you've lost touch with and to add
  people you message who aren't contacts. Archiving keeps everything and can be undone.
- **Bulk changes:** import with everyone ticked or no one; clean up old messages, finished
  reminders, unused holidays and empty tags; delete several holidays; delete all contacts
  or start over (always copying the database first).
- **`make restart` does it all:** pulls, rebuilds, restarts the web app and the menu bar
  icon, and checks the daily job.
- **Demo mode:** `crm demo` runs the whole app on made-up people, with its own data and
  token, never sending and never reading anything real.

## v3: plan ahead and know people

- **Help and Settings pages:** theme, accent colour, font, text size, date and time
  formats, results per page, the daily run time.
- **Calendar:** birthdays, anniversaries, holidays, messages, reminders and who's due, by
  month or week.
- **Contacts-app import and merging duplicates.**
- **Family and gift ideas:** partners, children, parents; relatives' birthdays in the
  digest; gift-idea nudges two weeks and one week before a birthday.
- **Calls count as being in touch** (counts and times from macOS call history only).
- **Local time and international numbers:** people abroad get their message at your
  daily run time in their time zone.
- **The web app on your phone** over Tailscale (your own devices only), with pairing codes.
- **Spreading the day's messages** over a window instead of all at once.

## v2: use it every day, and keep in touch

- **Web app** (React + TypeScript) for drafts, contacts, holidays, tags and messages.
- **Approve by reply:** answer the daily digest text (`y 4 5`, `skip 6`).
- **Menu bar icon** with what's waiting.
- **Activity from Messages and WhatsApp** (counts and dates only): reports, each person's
  usual rhythm, who's slipping, conversation patterns.
- **Notes, follow-up reminders and reach-out reminders.**
- **vCard import.**

## v1: holidays, tags and message variety

- **Holidays** (fixed dates, rules like "4th Thursday of November", or listed dates) and
  **tags** that give holidays to everyone in them.
- **Message variety:** personal, per-tag and pooled messages, with rerolls and an optional
  local LLM (Ollama) to reword them.
- **Sending safety:** a never-send-twice claim before each send, a delivery check against
  Messages, a cap per run, a pause switch.
- **Export** to plain CSV and a readable backup; the **local API**.

## v0: the core

Contacts, birthdays and anniversaries, drafting ahead of time, approving, and sending
through Messages from the command line, with an encrypted database and the key in the
Keychain.
