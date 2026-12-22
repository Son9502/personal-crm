# Security and privacy

[README](../README.md) · [Commands](COMMANDS.md) · [Guide](GUIDE.md) · [Security](SECURITY.md) · [Changelog](../CHANGELOG.md)

What the app reads, what it stores, and how it's locked down.

- **Encrypted at rest:** SQLCipher with a random 256-bit key stored in the macOS Keychain
  (`personal-crm` / `db-key`). The DB file is `chmod 600` and its folder `700`.
- **Attachments are encrypted too:** a photo, video, audio file or PDF on a message is kept in `media.db`, a second
  SQLCipher database with the same key (`chmod 600`), not as a file. For a send it's written
  to `~/Pictures/Carmen`, in a folder of its own for that try (folders `700`, file `600`),
  under the name you gave it (made safe for a file name; the recipient sees it), because
  Messages only sends files it can read there, and deleted once Messages' database shows it went (Messages keeps its own
  copy, like any file you send). A copy whose send was never confirmed is deleted after a
  day. Files are checked by their bytes, not their name: photos (JPEG, PNG, GIF, HEIC; at
  most 20 MB), videos (MP4, MOV; 100 MB), audio (M4A, MP3, WAV, AAC, CAF, AMR; 25 MB) and
  PDFs (25 MB). The web app serves them back only with the session or token, `no-store`.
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
- **LLM is opt-in and local** (Ollama). Rewording default drafts is off unless you turn it
  on (Settings → Suggestions); then only first name, occasion and notes are sent. **Improve**
  sends only when you ask: the draft, first name and occasion, and for Personalize a few facts
  (family, what you call them, how you met, and, if Settings allows and the contact isn't marked private, the
  about line, a reminder due soon, a recent catch-up or event). Never message text, gift
  ideas or notes about the person. With **Match my style** on (off by default), also up to
  five messages you sent through Carmen, with every contact's and family member's name
  hidden, never ones to a private contact. All of it goes only to Ollama on this Mac: an Ollama cloud model (`…-cloud`) or a `CRM_OLLAMA_URL` on
  another machine is refused (drafts keep their text, and the daily digest says why)
  unless you set `CRM_OLLAMA_ALLOW_REMOTE=1`.
- **Activity is counts only:** `sync-stats` stores how many messages you sent and received
  per contact per day and per month. Message text is never read, with one exception
  below. A person's activity
  counts all their numbers and emails (`--also`), and people you add are synced straight
  away (when Messages history can be read). Picking iMessage or SMS uses the same
  metadata: how many messages went each way (`handle.service`) in the last 90 days and 12
  months, stored as two yearly counts per person.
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
- **Contact photos are encrypted** in media.db with message attachments (the same Keychain
  key), shrunk to a small JPEG first. The web app is told not to cache them, so they're never
  in the browser's cache on disk. Pictures from the Contacts app are only read when you ask
  (Photos from the Contacts app, `crm contact photo --from-contacts`), go to a private
  temporary folder (0700) and are deleted straight after. Never in texts, the digest, the
  menu bar or exports.
- **Connections stay in the database**: who introduced you to whom, where and when you met,
  and who knows whom
  are never in the texted digest, the menu bar, `crm export` or anything sent. Suggestions
  use only who's in a group chat (already counted for patterns), who was at an event and
  your own tags, never message text.
- **The Calendar app is read only when you ask** (Events → Import from Calendar, or
  `crm event import`), over Apple events, so macOS asks you once. Only each event's title,
  start and end, all day or not, location, calendar name, id and attendees' names and
  emails are asked for; never its notes, description or alarms. Nothing is saved until
  you import, and then only the events you pick. Demo mode refuses it, and tests can't
  reach the real Calendar app (`conftest.py` blocks it).
- **Full Disk Access goes to a private Python** (`~/.personal-crm/runtime`), not the shared
  one, so other scripts can't read your files through it. The daily log is owner-only and
  trimmed to the last 30 runs.
- **Backups:** see below. Turn on FileVault.
