# Commands

[README](../README.md) · [Commands](COMMANDS.md) · [Guide](GUIDE.md) · [Security](SECURITY.md) · [Changelog](../CHANGELOG.md)

Every command, with examples, grouped by task. `crm help` lists them; `crm help <command>`
shows one in detail.

```bash
crm demo                                    # try it all on made-up people (port 8767)
crm --demo report                           # any command, on the demo's data
crm help                                    # all commands, grouped by task
crm help occasion add                       # details and examples for one command
crm --version                               # which version of Carmen this is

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
crm contact numbers 4 +12065550101 Mobile             # what each one is (Home, Work…; --clear); numbers 4 lists them
crm occasion add 1 birthday 1990-06-02     # or MM-DD; add --lead-days 7 for more notice
crm occasion add 1 holiday Christmas       # any name from crm holiday list
crm occasion add 1 custom 06-01 --label Graduation --template "Congrats, {first}!"
crm contact list / crm occasion list --contact 1
crm contact edit 1 --handle +12065550100   # same contact, history kept
crm contact edit 1 --nickname Rob           # {first} in messages becomes "Rob"
crm contact edit 1 --call "bro, king"       # {term}: one of these (a different one on different days)
crm tag call brothers bro                   # everyone in a tag without one (--replace: everyone)
crm tag call family fam --add               # added to people's own words ("bro" → "bro, fam"; over 5 skipped)
crm tag call family sis --only 4 9          # just these people in it
crm occasion edit 2 --date 06-03           # pending messages for the old date are skipped
crm contact remove 1                        # asks first; deletes their messages too
crm contact me                              # which contact is you (found from CRM_MY_HANDLE)
crm contact me 4                            # mark #4 as you (--not: it isn't you)
crm contact photo 4 ~/Pictures/jo.jpg       # their photo (JPEG, PNG, HEIC, GIF, TIFF); no file: which they have
crm contact photo 4 --save jo.jpg           # write it out (--remove: take it away)
crm contact photo --from-contacts           # pictures from the Contacts app (--dry-run: just say)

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
crm message add Christmas "Merry Christmas, {first} {last}! 🎄" --tag coworkers   # a second: one each, like a pool
crm message add Christmas "Merry Christmas, {first}! 🎄" --pool   # add several for variety
crm message add Christmas "Merry Christmas, {first}, {partner} and {kids}!" --tag family
#   {partner} {kids} {age} {nth} {years_known} {met_at} {term} come from family, their birthday, how you met
#   and what you call them;
#   someone without one gets another pool message or the default (the draft says why)
crm message import Christmas christmas.txt # a pool from a file, one message per line
crm message import Christmas fam.txt --tag family   # or that tag's own messages
crm reroll 12                              # swap a pool (or tag) draft for the next in the same pool (again: the one after)
crm message list --holiday Christmas
crm contact edit 4 --wants-personal        # flag their drafts until a personal one is written
crm redraft 12                             # re-pick after adding or editing messages
crm message choose 12 friends              # someone in two tags: pick which tag's message

# holidays: same day every year, nth weekday of a month, or a date listed per year
# (crm holiday edit "New Year" --send-at midnight: its messages go then, not at the daily run)
crm holiday list                            # soonest first; --sort name or --sort id
crm holiday add "Labor Day" --rule "1st mon sep"
crm holiday add Diwali --listed 2026-11-08 2027-10-29
crm holiday edit Easter --add-date 2036-04-13   # crm plan warns when dates run out
crm holiday edit Christmas --greeting "Happy holidays"
crm holiday edit Christmas --lead-days 7    # default for everyone who gets it
crm holiday edit Christmas --send-at 6pm    # spread out after 6 PM, like the daily run
crm holiday edit "New Year" --send-at midnight --exact   # everyone at exactly midnight

crm plan                     # draft anything coming up within each occasion's lead_days
crm outbox --status draft    # review
crm edit 4 "Merry Christmas, Alex! Miss you"
crm ask "who should I reach out to?"   # a question, answered by Ollama on this Mac looking things up
crm ask "what's coming up next week?" --show   # also the steps, what it looked up and follow-ups; it never sends or changes anything
crm ask "how do I pause sending?"        # about Carmen too: answers from Help and `crm help`, with where to read more
crm ask "when did we last talk?" --about 4     # about one person (or --tag family): reads their page first
crm ask --feedback           # answers you marked "Not right?" (kept on this Mac); --clear-feedback removes them
crm improve 4                # suggestions from Ollama on this Mac: fix typos (the default)
crm improve 4 --mode versions   # or shorter, warmer, personal; nothing changes until you crm edit
crm contact edit 4 --private    # keep their about line, reminders and catch-ups out of Personalize
crm approve 4 5 6            # nothing sends until approved
crm approve --holiday Christmas --source pool   # in bulk: shows them, asks first
crm skip --holiday Halloween --tag coworkers     # bulk skip works the same way
crm send-due                 # sends approved messages whose date has arrived

# a one-off message, not for an occasion (still needs approval)
crm write 4 "Congrats on the new job!"            # draft for today; prints its id
crm write 4 "Good luck tomorrow" --on 2026-12-03 --label Interview
crm write 4 "Break a leg tonight!" --at 5pm          # at 5 PM, not with the daily run
crm write 4 "Merry Christmas!" --attach ~/Desktop/card.jpg   # the attachment goes first, then the text
crm attach 12 ~/Desktop/card.jpg   # a photo, video, audio file or PDF on any unsent message, group chats too (back to draft)
crm attach 12 ~/Desktop/invite.pdf
crm attach 12 ~/Desktop/voice.m4a
crm attach 12 --remove
crm write 4 --attach ~/Desktop/card.jpg   # no text: just the file
crm approve 12
crm send-now 12              # send it now instead of at the next run
crm send-at 12 midnight      # any message: its own time on its day (their time zone, if set)
crm send-at 12 default       # back to the holiday's time or the daily run time

# WhatsApp, one tap at a time (see the Guide)
crm contact edit 4 --send-via whatsapp   # their approved messages wait for you to send
crm contact whatsapp         # people you mostly WhatsApp who still go through Messages: switch them (asks first)
crm contact whatsapp --keep 4 9   # keep those on Messages and stop suggesting them
crm contact edit 4 --send-to maya@example.com   # which of their numbers/emails messages go to
crm contact zones            # time zones for people abroad, from their number's country (asks first)
crm contact zone America/Chicago 4 9 12      # one zone for these people (none: clear it)
crm contact zone "Portland, Maine" 4         # or a city, looked up on this Mac (asks which when two are big)
crm tag zone uk-friends Europe/London        # everyone in a tag without one (--replace, --only 4 9)
crm tag zone lagos-crew Lagos                # a city works here too, and in crm contact edit 4 --timezone Accra
crm whatsapp                 # what to send today, each with a link that opens WhatsApp
crm whatsapp sent 12         # you sent it; crm whatsapp undo 12 if not
crm settings set whatsapp_nudges off   # no "time to send" texts for WhatsApp messages (on: text me when it's due there)
crm settings set nudge_night before    # late-night ones at 9 PM the evening before (send: anyway)
crm send-test                # really texts you (CRM_MY_HANDLE) to check Messages works

# the monthly tidy-up (see the Guide: Tidying up)
crm tidy                     # this month's suggestions: archive? / add?
crm tidy archive 4           # or keep 4; crm tidy unarchive 4; crm tidy archived
crm tidy add +12065550101 "Sam Lee"   # or: crm tidy not +12065550101
crm tag edit family --protected       # the longer cutoff before suggesting to archive them
crm tag edit coworkers --no-reach-out # no "it's been a while" reminders for them
crm settings set reach_out off        # ...or for anyone (your follow-up reminders stay)

# cleaning up (see the Guide: Cleaning up and starting over)
crm cleanup                  # what can be deleted in bulk, with counts
crm cleanup skipped done_reminders   # delete those kinds (asks first)
crm reset contacts           # delete every contact (type DELETE; a copy is made first)
crm reset everything         # start over with an empty database (same)

# when sending goes wrong
crm outbox --status failed   # errors are shown under each message
crm retry 4                  # try a failed message again
crm unskip 4                 # bring back a skipped message as a draft
crm verify                   # check Messages for what really happened (needs Full Disk Access)
crm resolve 4 sent           # settle an 'unknown' message yourself
crm contact edit 4 --service sms   # Android contact: send as SMS via your iPhone (usually picked for you)
crm contact edit 4 --service auto  # back to picking iMessage or SMS from your history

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
crm timeline 4                                        # everything about them by date (--only note, --limit 0)
crm connect met 7 --through 4 --note "2021, Jo's birthday"   # who introduced you (--event 3, --clear)
crm connect met 7 --where UW --when 2019-09-23 --make-event "Orientation" --about "Same floor" --with 4   # where and when you met (2019 or 2019-09 too); the event's name, description and who else was there
crm connect link 7 9 --as work                        # they know each other: family, friends, close, work, acquaintances, other
crm connect link me 7 --note "best friends"           # how you know someone (me: you)
crm connect list 7                                    # someone's connections; no id: the whole picture
crm connect suggest                                   # pairs in the same group chat or event; crm connect not 7 9
crm circle new "Book club" 4 7 9                      # a circle you name (add, remove, rename, delete, list)
crm circle message 1 "Ramen on Friday, {first}?"      # a draft each for everyone in it (--on, --at, --label)
crm circle chat 1                                     # your group chat with exactly them, or a link to start one
open "$(crm circle chat 1 --link)"                    # Messages opens with them filled in; you send the first one
crm event add "Jo's party" --on 2026-12-05 --time 7pm --until 11pm --with 4 5 --met 9   # (--at, --notes)
crm event edit 3 --message "So good to see you at {event}, {first}!"   # drafted for everyone there the day after
crm event follow-up 3                                 # draft that message now, once it's over
crm event import                                      # from the Calendar app (--from, --to, --calendar NAME, --yes)
crm event list                                        # newest first (--search jo); crm event show 3
crm event with 3 7 --met                              # add people (without, met 3 7 [--not], note 3 7 "...")
crm event with 3 --tag "Book club"                    # add everyone with a contact tag (also on add: --tag)
crm event tag 3 "Tech Conf 2026" --met                # give everyone there (--met: only who you met) a contact tag
crm event label 3 Work "Birthday party"               # the event's own labels (unlabel 3 Work; add --label Work)
crm event list --label Work                           # only events with a label; crm event labels: every label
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

## CSV format

| column | example | notes |
|---|---|---|
| name | Alex Kim | |
| nickname | Jo | optional; `{first}` uses it instead of the first word of the name |
| kind | person / group | |
| handle | +12065550101, email, or chat id | groups use the id from `crm chats` |
| birthday | 1995-03-14 or 03-14 | year enables `{years}`, `{nth}` and `{age}` in templates |
| anniversary | 2021-09-18 | |
| holidays | Christmas;New Year | any names from `crm holiday list` (case doesn't matter) |
| tags | family;close-friends | made if new; they also get holidays given to those tags |
| notes | College roommate | private, encrypted; sent to the LLM only for rewording (if on) or Personalize (if allowed) |
