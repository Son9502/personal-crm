import { useContext } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router'
import { StatusContext } from '../status.ts'

/** Help: how the app works, each page, approving by reply, the menu bar icon, privacy,
 *  what to do when something goes wrong, and the commands used most. Static text, one
 *  section at a time like Settings (?section=); each new feature adds its section here. */

const SECTIONS = [
  ['how', 'How it works'],
  ['pages', 'The pages'],
  ['reply', 'Approving by reply'],
  ['whatsapp', 'Sending on WhatsApp'],
  ['improve', 'Improve (suggestions)'],
  ['ask', 'Ask'],
  ['tidy', 'Tidying up'],
  ['phone', 'On your phone'],
  ['menubar', 'The menu bar icon'],
  ['privacy', 'Privacy'],
  ['trouble', 'When something goes wrong'],
  ['commands', 'Commands'],
] as const
type Section = typeof SECTIONS[number][0]
const isSection = (v: string | null): v is Section => SECTIONS.some(([id]) => id === v)

function Cmd({ children }: { children: string }) {
  return <code className="cmd">{children}</code>
}

function Faq({ q, children }: { q: string; children: React.ReactNode }) {
  return (
    <details className="faq">
      <summary>{q}</summary>
      <div className="faq-body">{children}</div>
    </details>
  )
}

export default function Help() {
  const status = useContext(StatusContext)
  const mode = status.paused ? 'Sending is paused (CRM_PAUSE=1): drafts are still made, nothing is sent.'
    : status.dry_run ? 'Dry run (CRM_DRY_RUN=1): sends are only printed, nothing really goes out.'
      : 'Live: approved messages are really sent.'
  const [params, setParams] = useSearchParams()
  const hash = useLocation().hash.slice(1)   // old links: /help#trouble
  const asked = params.get('section') ?? hash
  const section: Section = isSection(asked) ? asked : 'how'
  const go = (id: Section) => { setParams({ section: id }, { replace: true }); window.scrollTo(0, 0) }

  return (
    <main className="page help">
      <div className="page-head">
        <div>
          <h1>Help</h1>
          <p className="muted">How Carmen works, and what to do when it doesn't. Right now: {mode}</p>
        </div>
      </div>

      <div className="settings-layout">
        <nav className="settings-nav" aria-label="Help sections">
          {SECTIONS.map(([id, title]) => (
            <button key={id} type="button" className={section === id ? 'on' : ''}
              aria-current={section === id ? 'page' : undefined} onClick={() => go(id)}>{title}</button>
          ))}
        </nav>
        <div className="settings-body">

      {section === 'how' && (
      <section id="how" className="card stack">
        <h2>How it works</h2>
        <ol className="steps">
          <li><strong>Occasions</strong>: birthdays, anniversaries, holidays (given to people directly or
            through a <Link to="/tags">tag</Link>) and custom dates.</li>
          <li><strong>Drafts</strong>: a few days before each one (3 by default; each occasion and holiday
            can change it) a draft is written: your personal message, else a tag's (write several for a tag
            and each person in it gets one, like a pool), else one from the holiday's pool, else the default
            template. Besides {'{first}'} and {'{greeting}'}, messages can say
            {' {partner}'}, {'{kids}'}, {'{age}'}, {'{nth}'}, {'{years_known}'}, {'{met_at}'} and {'{term}'}, filled in from
            their family, birthday, how you met and what you call them (“bro”, “sis”: set on their page, or for a whole
            tag); someone without one gets another message, never a blank.</li>
          <li><strong>You approve</strong>: in <Link to="/drafts">Drafts</Link>, by replying to the digest
            text, or with <Cmd>crm approve</Cmd>. Nothing is ever sent without it, and editing an approved
            message sends it back to draft.</li>
          <li><strong>Sent on the day</strong> by the daily run, from your own number through Messages.
            A greeting more than a day late isn't sent (it's marked missed). Approved messages due today
            also have <strong>Send now</strong>.</li>
        </ol>
        <p><strong>The daily run</strong> (every morning at the time in <Link to="/settings?section=daily-run">Settings</Link>, 9:05 unless
          you changed it; or when the Mac wakes): reads Messages,
          WhatsApp and your call history (times and counts only), checks the last week's sends were delivered, acts on your replies,
          makes new drafts, sends what's approved and due (at most 25 a run; someone with a time zone gets theirs
          at that time where they live, never after 9 PM there; set it on their page, which suggests one from a
          foreign number; and with “Spread the day's messages” in Settings, each one at its own minute in that
          window), then texts you a digest:
          new drafts, reminders due, who to reach out to, family birthdays this week, and gift ideas two weeks
          and one week before someone’s birthday.</p>
      </section>
      )}

      {section === 'pages' && (
      <section id="pages" className="card stack">
        <h2>The pages</h2>
        <p>They're in the menu down the left (on a phone, the bar along the bottom, with the rest under More).
          The numbers by Drafts and Reach out are what's waiting on you. <strong>Find someone</strong> (⌘K, or
          Ctrl K) opens anyone, a group chat or a page as you type. Lists of more than 10 come in pages, with
          Prev and Next (and First and Last from three pages up) and how many to show per page.</p>
        <dl className="defs">
          <dt><Link to="/today">Today</Link></dt>
          <dd>Four counts (drafts, reminders, people to reach out to, dates this week), then what needs you: the next
            drafts to approve right there and reminders due; beside it, what's on today, the week ahead and who it's
            been longest since.</dd>
          <dt><Link to="/drafts">Drafts</Link></dt>
          <dd>Everything waiting, by tab: To review, Approved, Needs attention (failed or unknown sends),
            Sent, Skipped. Approve, edit, redraft, reroll, skip; approve or skip many at once with Bulk approve / skip.
            On a wide window the list is on the left and the one you pick opens beside it: ↑↓ or J K to move, A to approve,
            S to skip.</dd>
          <dt><Link to="/reach-out">Reach out</Link></dt>
          <dd>Who's due a message (past their tag's or their own interval, or well past their usual
            rhythm), each with a bar: the line is the gap, the bar how long it's been. Write to them, mark that you
            called or saw someone, or snooze them for a week. Your follow-up reminders are beside the list.
            Reach-out reminders can be turned off for everyone (<Link to="/settings?section=reach-out">Settings</Link>), for a tag (its
            page), or for one person (their page → Keep in touch → Off).</dd>
          <dt><Link to="/calendar">Calendar</Link></dt>
          <dd>Month or week (‹ › and Today at the top; the day you click shows beside it on a wide window): birthdays, anniversaries and other dates (with ages when you know the year),
            holidays and how many people get them, events, messages going out and their status, follow-up reminders,
            and who's due a message (today, or the day they will be). Click an item to open it (an event, a holiday,
            the person), or a day for everything on it, with links; a busy day scrolls inside its square. The pills
            hide kinds you don't want. Weeks start on Sunday or Monday (Settings).</dd>
          <dt><Link to="/events">Events</Link></dt>
          <dd>Cards for what’s coming up and what’s past. Parties, dinners, weddings: the day and time, where, your notes, and who’s going (before it) or
            who was there (after). Tick <strong>Met here</strong> for people you met there, and add a line about
            anyone. Being at a past event with someone counts as being in touch; events show on the calendar and
            on each person’s timeline. A <strong>Message after</strong> is drafted for everyone there the day
            after, to approve in Drafts. <Link to="/events/import">Import from Calendar</Link> brings in events from
            this Mac’s Calendar app (title, time, place and attendees who are your contacts; never notes), each
            only once. <strong>Labels</strong> (Work, Family) are an event’s own, to find it by (<strong>Label</strong>{' '}
            on the Events page). To add everyone with a tag, pick the <strong>Tag</strong> in Add people and select
            everyone tagged with it; <strong>Tag everyone</strong> gives everyone there (or only who you met) a
            contact tag, so the crowd from a conference becomes one you can keep up with.</dd>
          <dt><Link to="/contacts">Contacts</Link></dt>
          <dd>Everyone in a table: photo, tags, last in touch, rhythm (slipping or on rhythm) and messages; click a
            column to sort. Tick people to tag them, set how often to reach out, put them in a circle or give them
            one time zone, all at once (a tag’s page can do the time zone for everyone in it too). Any time zone box takes a
            city too (“Lagos”, “Portland, Maine”), looked up on this Mac from a list of 34,000 cities. People abroad
            without one are offered theirs from their number’s country; where it has several (US, Australia,
            Brazil…), pick one for that country’s people at once. Each has their photo (or initials). Click the photo
            on someone’s page (or drop a picture on the top of it) to add or change it, choosing which part shows;
            photos also show on drafts and Today; <Link to="/contacts/import">Import</Link> → Photos from the
            Contacts app brings in the pictures you have there (never over one you chose). Photos are kept small
            and encrypted, and never leave this Mac. A contact's page has who they are down the left (photo, about,
            tags, Message / Note / Remind, their rhythm, details, keep in touch, Edit and the rest), and five tabs:
            Overview (waiting to send, write a message, notes, reminders, and how you met: where, when, through whom,
            and Make it an event, named and described by you), Activity (chart and conversation patterns), Timeline (everything about them by
            date: messages, notes, catch-ups, events, calls, texting per month, gifts, milestones; filter by type and
            search), Messages &amp; dates (occasions and their messages),
            and People &amp; gifts (family, gift ideas, connections). <strong>Family:</strong> link a partner, children,
            parents or anyone else (another contact, or just a name and birthday for a child without a phone);
            partners can share an anniversary so both get a message; gift ideas show in the digest before their
            birthday, and stay once given so you don’t repeat one. <Link to="/contacts/import">Import</Link> straight from the Contacts app
            or a vCard file (only fills gaps; Who: everyone, only people you don’t have yet, or only people you
            already have, to just add their missing birthdays, or what each number is).{' '}
            <strong>What each one is:</strong> Edit names their numbers and emails (Mobile, Home, Work, or your own
            words); “Sends to” and “Messages go to” show them by name.{' '}
            <Link to="/contacts/duplicates">Find duplicates</Link> suggests people who look the same (name, nickname,
            initial, typo, birthday) and merges two into one after showing what moves; “Merge with…” on a
            person’s page does it by hand.</dd>
          <dt><Link to="/connections">Connections</Link></dt>
          <dd>Who you met through whom, and who knows whom, as a graph with you in the middle. On someone’s
            page (People &amp; gifts) say who introduced you, how you know them (pick <strong>You</strong>), and link
            people as family, friends, close friends, work together, acquaintances or other; partners and family
            from their family show too. People are ovals, group chats (#) squares and events (◆) diamonds. Click a person for their links and events, a
            circle (a family, everyone introduced by one person, a group chat, an event or a tag) to light it up and shade
            it; families are shaded softly all the time (Shade families turns it off). Make your own circles
            (“Uni friends”) with <strong>New circle</strong>, or <strong>Add to a circle</strong> on someone’s People
            &amp; gifts; Edit renames one or changes who’s in it, and <strong>Message</strong> writes the same note to
            everyone in it (a draft each, with {'{first}'} filled in, to approve in Drafts); <strong>Group chat</strong>
            finds your Messages group with exactly them, or opens Messages with them filled in so you can start
            one (you send its first message; Carmen never makes the group). <strong>Spacing</strong> (above the graph) packs people
            closer (Dense) or spreads them out (Spread out), gliding there; the choice is remembered. Edit by a link on
            someone’s page changes its kind or note. <strong>Key</strong>, at the
            bottom left of the graph, says what the shapes and lines mean. Drag to
            arrange; scroll, pinch, double-click or + / − to zoom; arrow keys move; 0 fits it all. Suggestions come from people in the same group chat (its members, never its messages), at
            the same small event, or with the same tag (“Coworkers” suggests work), one at a time on the right:
            <strong>Link</strong>, <strong>Not related</strong> or <strong>Next</strong>. Never in texts,
            the digest, the menu bar or exports.</dd>
          <dt><Link to="/holidays">Holidays</Link></dt>
          <dd>The next two months’ holidays as cards (who gets them, when they’re drafted and sent), then the rest
            of the year. On a holiday's page: its date rule, who gets it (tags,
            people, exclusions), and its messages (personal, tag, pool).</dd>
          <dt><Link to="/tags">Tags</Link></dt>
          <dd>Groups of people, as cards with who's in each, its reach-out rhythm, who's slipping and messages in
            the last 30 days. A tag's page has three tabs: Members (how often to reach out, who's due, its people),
            Holidays (give it a holiday or take one back, and its holiday messages for those holidays) and Report
            (its own numbers: in touch, messages month by month, the usual gap, who's slipping, each member).</dd>
          <dt><Link to="/report">Report</Link></dt>
          <dd>People, By tag or Compare at the top, with the period (and a tag). People: tiles for who you're in
            touch with, who's slipping, how often you start and messages a month; the month-by-month chart and
            Messages or WhatsApp; then everyone, longest silence first, with messages each way (Messages and WhatsApp,
            with a WhatsApp column when there's any), calls that connected (when this Mac has call history),
            usual rhythm, slipping, who starts. A call counts as being in touch, like a message. Compare puts up to 3
            people side by side month by month; By tag ranks tags by messages.</dd>
          <dt><Link to="/ask">Ask</Link></dt>
          <dd>Questions in your own words (“who should I reach out to?”, “what should I get Maya?”), answered by the
            model on this Mac looking things up in Carmen. See Ask below.</dd>
          <dt><Link to="/settings">Settings</Link></dt>
          <dd>Sections down the left, one at a time. Theme (light, dark or follow the Mac), accent colour, font, text size, date and time format, the first day of the week,
            results per page, when the daily run happens, downloading your contacts as a .vcf file, and pairing your
            phone.</dd>
        </dl>
      </section>
      )}

      {section === 'reply' && (
      <section id="reply" className="card stack">
        <h2>Approving by reply</h2>
        <p>Reply to the digest text from your phone, <strong>in the same conversation the digest arrived in</strong>
          (the app reads only that one; a message to another number or email of yours is never seen), one command
          per line. Several on one line work with semicolons (<Cmd>y 4 5; skip 6</Cmd>), but put <Cmd>edit</Cmd>,
          {' '}<Cmd>note</Cmd> and <Cmd>remind</Cmd> last: their text runs to the end of the line.</p>
        <table className="data-table small">
          <tbody>
            <tr><td><Cmd>y 4 5</Cmd></td><td>approve drafts #4 and #5 (also yes, ok)</td></tr>
            <tr><td><Cmd>y all</Cmd></td><td>approve every draft the latest digest listed</td></tr>
            <tr><td><Cmd>skip 6</Cmd></td><td>skip draft #6 (also n, no)</td></tr>
            <tr><td><Cmd>edit 4 Happy birthday!!</Cmd></td><td>change draft #4's text; it goes back to draft, then <Cmd>y 4</Cmd> approves the new text</td></tr>
            <tr><td><Cmd>note Maya: new job</Cmd></td><td>a note for Maya (a name and a colon, or their number: <Cmd>note 7 …</Cmd>)</td></tr>
            <tr><td><Cmd>drafts</Cmd></td><td>texts you back the drafts waiting (then <Cmd>y #</Cmd> approves them); also <Cmd>reminders</Cmd>, <Cmd>due</Cmd> and <Cmd>help</Cmd></td></tr>
            <tr><td><Cmd>remind Maya: 2w ask about it</Cmd></td><td>a reminder: 3d, 2w, tomorrow, fri, jan 15, 12/20</td></tr>
            <tr><td><Cmd>done 3</Cmd></td><td>mark reminder 3 done</td></tr>
            <tr><td><Cmd>snooze 4</Cmd></td><td>no reach-out reminder for contact #4 for a week (<Cmd>snooze 4 2w</Cmd>)</td></tr>
            <tr><td><Cmd>called 4</Cmd></td><td>log a call with contact #4 (<Cmd>saw 4</Cmd>: in person)</td></tr>
            <tr><td><Cmd>sent 7</Cmd></td><td>you sent message #7 on WhatsApp (one-tap send)</td></tr>
            <tr><td><Cmd>archive 4</Cmd></td><td>the monthly tidy-up: archive #4 (<Cmd>keep 4</Cmd>: keep them)</td></tr>
          </tbody>
        </table>
        <p>It's checked every 15 minutes (or run <Cmd>crm replies</Cmd>), and you get a short
          "Carmen: …" text back. A draft is only approved if a digest from the last week showed it to you
          and its text hasn't changed since; otherwise approve it here. <Cmd>crm replies --list</Cmd> shows
          what was done.</p>
      </section>
      )}

      {section === 'whatsapp' && (
      <section id="whatsapp" className="card stack">
        <h2>Sending on WhatsApp</h2>
        <p>WhatsApp can't be sent to automatically (not without breaking its rules), so it's one tap instead.
          On a contact, Edit → Send with → <strong>WhatsApp (one tap)</strong>. Their approved messages aren't sent by
          the daily run: on their day they wait in <Link to="/drafts?tab=whatsapp">Drafts → WhatsApp</Link> (and in
          the digest, and the menu bar icon's count). <strong>Send on WhatsApp</strong> opens WhatsApp with the
          message filled in, to them; press send there, then come back and say it sent. They wait until you do
          (or skip them); a late one is never dropped.</p>
        <p><strong>Texts when it's time.</strong> For someone with a time zone, or a message with its own time
          (New Year's at midnight), Carmen texts you the link when it's due where they are: a midnight message to
          Lagos reaches you at midnight Lagos time (6 PM on the 31st in Chicago), not in the next morning's digest.
          Tap the link, press send, and reply <Cmd>sent 7</Cmd>, or let Carmen mark it sent once WhatsApp shows you
          messaged them. <Link to="/settings?section=daily-run">Settings → Daily run</Link> turns these texts off, or
          sends late-night ones (10 PM to 7 AM for you) at 9 PM the evening before. The Mac has to be awake then.</p>
        <p className="muted small">Needs a phone number with its country code, or one from your country. Best from
          your phone (the app over Tailscale). Group chats can't: WhatsApp has no link for them. Marked sent by
          mistake? Sent → <strong>Not sent after all</strong>, or <Cmd>crm whatsapp undo 7</Cmd>.</p>
      </section>
      )}

      {section === 'improve' && (
      <section id="improve" className="card stack">
        <h2>Improve: suggestions from the model on this Mac</h2>
        <p><strong>Improve</strong> on a draft (or <strong>Improve…</strong> under Write a message) asks a model running
          on this Mac for: <strong>Fix typos</strong> (spelling and grammar only, your style kept, the changes
          highlighted), <strong>3 versions</strong>, <strong>Shorter</strong>, <strong>Warmer</strong>, or
          <strong> Personalize</strong>: your message plus one thing Carmen knows about them (their partner’s or kids’
          names, how you met, their age on a birthday, their about line, a reminder, a recent call or event), with
          <strong> Used: …</strong> saying which. Nothing changes until you press <strong>Use this</strong>; on an
          approved draft that sends it back to draft.</p>
        <p><strong>Set it up once:</strong> install Ollama from ollama.com, run <Cmd>ollama pull llama3.2:3b</Cmd>, add
          {' '}<Cmd>CRM_OLLAMA_MODEL=llama3.2:3b</Cmd> to <code>.env</code>, then <Cmd>make restart</Cmd>. A bigger model
          (8B, if your Mac has the memory) writes better versions; small ones get things wrong, so read before you use.</p>
        <p className="muted small">It only goes to Ollama on this Mac (never a cloud model unless
          CRM_OLLAMA_ALLOW_REMOTE=1), and never with anything from Messages, gift ideas or dated notes. Settings →
          Suggestions chooses what Personalize may use, whether to <strong>match your style</strong> (it’s shown up to
          five messages you’ve sent through Carmen, with every name hidden, so versions sound like you) and whether
          new default drafts are reworded automatically (both off unless you turn them on). Editing someone, “Keep … out of Improve suggestions” leaves out their about line,
          reminders and catch-ups. In Terminal: <Cmd>crm improve 12 --mode personal</Cmd>.</p>
      </section>
      )}

      {section === 'ask' && (
      <section id="ask" className="card stack">
        <h2>Ask: questions about your people</h2>
        <p><strong>Ask</strong> (under Insight) takes a question in your own words: “Who should I reach out to?”,
          “What’s coming up this week?”, “Who haven’t I talked to in two months?”, “What should I get Maya?”, “How did
          I meet Tomi?”. The model on this Mac looks things up in Carmen (who’s due, what’s coming up, one person’s
          page, a tag, who you’ve lost touch with) and answers in a sentence or two, with links to the people it
          names and what it checked. Ask a follow-up (“and her husband?”) and it remembers the last few questions;
          <strong> Start over</strong> forgets them. In Terminal: <Cmd>crm ask "who should I reach out to?"</Cmd>.</p>
        <p><strong>What you see:</strong> questions to start with, from today (who’s due, this week’s birthdays); each
          step while it works; everyone it names as a row with why they came up (“Due · 40 days”, “Birthday Tue”) and
          one next step (<strong>Review draft</strong> or <strong>Write a message</strong>, which only open their page);
          {' '}<strong>Show what it saw</strong>, word for word what each look-up gave it; follow-up chips;
          {' '}<strong>Copy</strong>; and <strong>Not right?</strong>, which keeps that answer on this Mac to look back at
          (listed at the bottom of Ask, and by <Cmd>crm ask --feedback</Cmd>).</p>
        <p><strong>About Carmen itself:</strong> “How do I pause all sending?”, “A send says unknown, what do I do?”,
          “Which command sets a time zone for a tag?”, “How many messages did I send this month?”. It answers from this
          help, the commands as <Cmd>crm help</Cmd> has them (each with <strong>Copy</strong>) and the Report, with a
          link to the right section or page. It won’t name a command that doesn’t exist.</p>
        <p><strong>About one person or tag:</strong> the <strong>About</strong> menu next to the box focuses it on someone
          or a tag (it reads their page first). Their page has <strong>Ask about …</strong>, and ⌘K offers
          {' '}<strong>Ask Carmen</strong> for whatever you type.</p>
        <p><strong>It only looks things up.</strong> It can’t send, write, draft or change anything: ask it to (“text
          Maya happy birthday”) and it says where to do it instead. It never sees what your messages say, only when
          you were in touch, so it can’t tell you what you talked about.</p>
        <p><strong>Set it up once:</strong> Ask needs a model that can use tools. With Ollama installed, run
          {' '}<Cmd>ollama pull qwen3:8b</Cmd>, add <Cmd>CRM_OLLAMA_ASK_MODEL=qwen3:8b</Cmd> to <code>.env</code>, then
          {' '}<Cmd>make restart</Cmd>. It answers in about 5 to 20 seconds and gets the details right. Without it, Ask
          uses Improve’s model (<code>CRM_OLLAMA_MODEL</code>): llama3.2:3b is quicker, but it often gets dates and
          details wrong and fills gaps with guesses. Some models (gemma3) can’t look
          things up at all, and Ask says so.</p>
        <p className="muted small">The same privacy as Improve: only to Ollama on this Mac, never a cloud model, never
          anything from Messages, WhatsApp or your drafts. It can see names, tags, family, how you met, dates, when you
          were last in touch and how often you mean to be; and, for people not marked “Keep … out of Improve
          suggestions” (and unless Settings → Suggestions says “Only family and how you met”), their about line, open
          reminders, gift ideas and latest note. Nothing you ask is saved, except answers you mark “Not right?”. It can
          be wrong: check their page.</p>
      </section>
      )}

      {section === 'tidy' && (
      <section id="tidy" className="card stack">
        <h2>Tidying up</h2>
        <p>Once a month, <Link to="/suggestions">Suggestions</Link> lists people you’ve lost touch with (archive
          them?) and people you message who aren’t contacts (add them?). <strong>Archive</strong> keeps everything but
          stops drafts and reminders and takes them out of lists; <strong>Unarchive</strong> brings them back. People
          with a birthday, an anniversary or a protected tag wait longer. Cutoffs are in <Link to="/settings?section=tidy-up">Settings</Link> →
          Tidy-up. Nothing is ever deleted.</p>
      </section>
      )}

      {section === 'phone' && (
      <section id="phone" className="card stack">
        <h2>On your phone</h2>
        <p>Over <strong>Tailscale</strong>, a private network of only your own devices (never the open internet).
          Install it on the Mac and phone with the same account; in its admin console turn on MagicDNS and HTTPS
          certificates; run <code>crm phone on</code>; then on the phone open the address it prints and enter a
          pairing code from <Link to="/settings?section=phone">Settings</Link> → Phone. Only your Tailscale login gets in, and the
          Mac still does the sending. The phone stays logged in for 30 days. Pages are along the bottom: Today, Drafts,
          People, Calendar, and More for the rest. <code>crm phone off</code>
          stops it and logs every phone out.</p>
      </section>
      )}

      {section === 'menubar' && (
      <section id="menubar" className="card stack">
        <h2>The menu bar icon</h2>
        <p>Turn it on with <Cmd>make menubar</Cmd> (off: <Cmd>make menubar-off</Cmd>). It shows counts
          only, never names.</p>
        <dl className="defs">
          <dt><code>✉ 3</code></dt><dd>3 drafts waiting for you.</dd>
          <dt><code>!</code></dt><dd>a send failed or needs checking (Drafts → Needs attention).</dd>
          <dt><code>⏸</code></dt><dd>sending is paused.</dd>
          <dt><code>?</code></dt><dd>it couldn't read the database; open the menu for why.</dd>
        </dl>
        <p>Its menu opens the right page, starts the web app if it isn't running, and says when the daily
          run last ran (and if it's late).</p>
      </section>
      )}

      {section === 'privacy' && (
      <section id="privacy" className="card stack">
        <h2>Privacy</h2>
        <ul>
          <li><strong>Everything stays on this Mac</strong>, in an encrypted database whose key is in your
            Keychain. This page is only reachable from this Mac.</li>
          <li><strong>Read from Messages and WhatsApp:</strong> when messages were sent and received, which
            way, and with whom. <strong>Never their text</strong>, never WhatsApp names or group chats.</li>
          <li><strong>Read from your call history</strong> (phone calls through your iPhone, FaceTime): when, which
            way, how long, and the number or email. <strong>Never the name or place</strong> macOS stores with a
            call (SQLite refuses those columns), never group FaceTime calls. <code>CRM_CALLS=0</code> turns it off.</li>
          <li><strong>The one exception:</strong> your replies to the digest, in your chat with yourself
            only, after a recent digest. Only the command is stored (<code>approve 4 5</code>), never the
            text.</li>
          <li><strong>Stored:</strong> contacts, dates, your notes and messages, counts, and your settings.
            Exports (<Cmd>crm export</Cmd>, and the .vcf download in Settings) are not encrypted: keep them
            somewhere safe.</li>
          <li><strong>The optional local model</strong> (Ollama), only on this Mac: Improve’s suggestions,
            rewording default drafts if you turn it on, and Ask’s answers. It never sees anything from Messages or
            WhatsApp; see Improve and Ask for what each may use.</li>
          <li><strong>Losing the Keychain key means losing the database.</strong> Back it up (docs/GUIDE.md → Backups and key loss).</li>
        </ul>
      </section>
      )}

      {section === 'trouble' && (
      <section id="trouble" className="card stack">
        <h2>When something goes wrong</h2>
        <Faq q="A send says “unknown”">
          <p>Messages didn't answer in time, so it may or may not have gone. It's never retried on its own
            (so nobody gets it twice). Check Messages, then mark it in <Link to="/drafts?tab=attention">Needs
            attention</Link>, or <Cmd>crm resolve 12 sent</Cmd> / <Cmd>crm resolve 12 failed</Cmd>. The
            daily run also settles it when it finds the message.</p>
        </Faq>
        <Faq q="A send failed">
          <p>The error is on the draft in <Link to="/drafts?tab=attention">Needs attention</Link>. Common
            ones: "Not Delivered" (try SMS: <Cmd>crm contact edit 4 --service sms</Cmd>), a missed day
            (more than a day late, so it wasn't sent). Retry with <Cmd>crm retry 12</Cmd>.</p>
        </Faq>
        <Faq q="Nobody has any activity, or last in touch is out of date">
          <p>Reading Messages needs Full Disk Access. Run <Cmd>crm sync-stats</Cmd> in Terminal: if it can't
            read Messages, give Terminal (or VS Code) Full Disk Access in System Settings → Privacy &amp;
            Security. For the daily run, it's the job's own Python that needs it:
            <Cmd>~/.personal-crm/runtime/bin/python</Cmd>.</p>
        </Faq>
        <Faq q="The daily run didn't run">
          <p>Check <Cmd>tail -40 ~/.personal-crm/daily.log</Cmd> (each run starts with a dated line) and
            <Cmd>launchctl list | grep personal-crm</Cmd>. It runs once a day at or after the time in
            <Link to="/settings?section=daily-run">Settings</Link>; <Cmd>crm settings</Cmd> shows when it last ran. Run it now with
            <Cmd>crm run-daily</Cmd>, or reinstall the job with <Cmd>ops/install-daily.sh</Cmd> (needed once if
            it was set up before the daily run time setting existed).</p>
        </Faq>
        <Faq q="The web app won't start, or shows old pages">
          <p><Cmd>make status</Cmd> and <Cmd>make logs</Cmd> say why. After pulling changes,
            <Cmd>make restart</Cmd> rebuilds it. If the menu bar icon couldn't start it, the reason is in
            <Cmd>~/.personal-crm/menubar.log</Cmd>.</p>
        </Faq>
        <Faq q="My reply to the digest did nothing">
          <p><Cmd>crm replies --list</Cmd> shows what was read and done. Nothing listed: the reply wasn't a
            command, or came more than a week after the digest. Acted on but no "crm:" text back: Messages
            was slow to send it; the command still happened.</p>
        </Faq>
        <Faq q="Someone isn't getting a holiday message">
          <p>On the holiday's page, "Who gets it" lists everyone and why (direct, a tag, or excluded). A
            holiday whose date changes each year needs this year's date listed, or no draft is made.</p>
        </Faq>
        <Faq q="I want to stop all sending for a while">
          <p>Put <Cmd>CRM_PAUSE=1</Cmd> in <code>.env</code> (remove it to resume). Drafts are still made;
            nothing is sent. Restart the web app and the menu bar icon to see it.</p>
        </Faq>
      </section>
      )}

      {section === 'commands' && (
      <section id="commands" className="card stack">
        <h2>Commands</h2>
        <p className="muted small">In Terminal, from the project folder. <Cmd>crm help</Cmd> lists everything;
          <Cmd>crm help &lt;command&gt;</Cmd> gives details and examples.</p>
        <table className="data-table small">
          <tbody>
            <tr><td><Cmd>make up</Cmd> / <Cmd>make down</Cmd> / <Cmd>make restart</Cmd></td><td>start, stop, rebuild the web app</td></tr>
            <tr><td><Cmd>make menubar</Cmd></td><td>the menu bar icon, now and at every login</td></tr>
            <tr><td><Cmd>crm outbox</Cmd></td><td>what's waiting and its status</td></tr>
            <tr><td><Cmd>crm approve 4 5</Cmd> / <Cmd>crm skip 6</Cmd></td><td>approve or skip drafts</td></tr>
            <tr><td><Cmd>crm plan</Cmd></td><td>make any drafts due now</td></tr>
            <tr><td><Cmd>crm due</Cmd></td><td>who to reach out to</td></tr>
            <tr><td><Cmd>crm calendar</Cmd></td><td>the next two weeks, day by day (<Cmd>--days 30</Cmd> for more)</td></tr>
            <tr><td><Cmd>crm report</Cmd></td><td>who you're in touch with</td></tr>
            <tr><td><Cmd>crm sync-stats</Cmd></td><td>read Messages and WhatsApp now</td></tr>
            <tr><td><Cmd>crm run-daily</Cmd></td><td>do the whole daily run now</td></tr>
            <tr><td><Cmd>crm export</Cmd></td><td>everything to CSV and a .vcf (unencrypted)</td></tr>
            <tr><td><Cmd>crm settings</Cmd></td><td>see or change settings (<Cmd>crm settings set daily_run_time 8:30</Cmd>)</td></tr>
          </tbody>
        </table>
      </section>
      )}
        </div>
      </div>
    </main>
  )
}
